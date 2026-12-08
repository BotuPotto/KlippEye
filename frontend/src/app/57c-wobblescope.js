/* ============================================================================
   57c · INPUT SHAPER: WOBBLESCOPE (1.182.0)
   Wobblescope is a service on its own port that records resonance tests with several accelerometers. KlippEye starts
   its test (POST /api/wobblescope/tests, a narrow proxy of the backend) and follows the session until it is sealed;
   it cannot analyse it: the analysis runs in Wobblescope's page. So when the test ends the card offers «Analyse in
   Wobblescope»; the person saves the result there and it appears in the list here, drawn with the same chart as the
   other tools. «Save» writes type, frequency and damping ratio like the other tools (saveAndApplyShaper).
   The plugin is not polled at rest: its chips and results are read when the tool opens (and by «Refresh»), the session
   every WOBBLE_POLL_MS only while a test runs.
   ========================================================================== */

const WOBBLE_PARAMS_KEY = "ke_wobblescope_params"; // { mode, off: [chips left out], x: {FREQ_START…}, y: {…} }
const WOBBLE_POLL_MS = 3000;
const WOBBLE_FIELDS = SHAKETUNE_FIELDS.slice(0, 4); // the settings a test may override: frequencies, sweep speed, acceleration per Hz

/** Wobblescope's answer to a call (through the backend); an Error whose message is why it did not answer or refused. */
async function wobbleApi(path, body) {
  const response = await fetchFresh("/api/wobblescope/" + path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!response.ok) {
    const error = new Error(await responseError(response));
    error.status = response.status;
    throw error;
  }
  return response.json();
}

const wobbleDate = (when) => (when ? new Date(when).toLocaleString(LOCALE, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "");

/** The chips and the saved results of Wobblescope: null while not read, {failed} (the reason) when it does not answer. Read once, again by `reload`. */
function useWobbleOverview() {
  const [state, setState] = useState(null);
  const load = async () => {
    try {
      const [chips, results] = await Promise.all([wobbleApi("chips"), wobbleApi("results")]);
      // shortcut: the chip list's shape is read from the Rust source (ChipsSnapshot.list.chips[].section), not from a real reply; both nestings are accepted
      const sections = (chips.chips || (chips.list || {}).chips || []).map((one) => one.section);
      const next = { chips: sections, results: (results.results || []).filter((one) => !one.unusable) };
      setState((was) => (JSON.stringify(was) === JSON.stringify(next) ? was : next));
    } catch (problem) {
      setState({ failed: problem.message || String(problem) });
    }
  };
  useEffect(() => {
    load();
  }, []);
  return { state, reload: load };
}

/** A saved result as the chart reads it ({layout, data} from the backend) for an axis and a chip; null data while it loads. */
function useWobbleResult(id, axis, chip) {
  const key = id ? id + "/" + (axis || "") + "/" + chip : null;
  const [state, setState] = useState({ key: null });
  useEffect(() => {
    if (!key) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const response = await fetchFresh("/api/wobblescope_result/" + encodeURIComponent(id) + "?chip=" + chip + (axis ? "&axis=" + axis : ""));
        if (!response.ok) throw new Error(await responseError(response));
        const body = await response.json();
        if (!cancelled) setState({ key, ...body });
      } catch (problem) {
        if (!cancelled) setState({ key, error: problem.message || String(problem) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [key]);
  return state.key === key ? state : { key };
}

/** Wobblescope measures (its test started from here, analysed in its page); its saved results are drawn and a choice is saved with its damping. */
function WobblescopeBody({ lockReason, homedAxes, onGcode, guest, setSaved, wait, setWait, pageUrl, sealed, setSealed }) {
  const { state, reload } = useWobbleOverview();
  const [params, setParams] = useState(() => storage.getJson(WOBBLE_PARAMS_KEY) || {});
  const [openParams, setOpenParams] = useState(null);
  const [confirm, setConfirm] = useState(null); // the axis to measure, while asking
  const [stopping, setStopping] = useState(false); // the emergency stop, while asking
  const [resultId, setResultId] = useState(null);
  const [axis, setAxis] = useState(null);
  const [chip, setChip] = useState(0);
  const [pick, setPick] = useState(null); // "best" | "performance"
  const [asking, setAsking] = useState(false);
  const [saving, setSaving] = useState(false);
  const run = wait && wait.tool === "wobblescope" ? wait : null;
  const failed = state && state.failed;
  const chips = state && !failed ? state.chips : [];
  const picked = chips.filter((name) => !(params.off || []).includes(name));
  const mode = params.mode === "pulse" ? "pulse" : "sweep";
  const homed = ["x", "y", "z"].every((name) => (homedAxes || "").includes(name));
  const reason =
    lockReason ||
    shaperWaitReason(wait) ||
    (!homed ? tx("Home the printer first: Wobblescope does not home it.") : null) ||
    (state && !failed && picked.length === 0 ? tx("Choose at least one chip.") : null);
  const results = state && !failed ? state.results : [];
  const shownId = (results.find((one) => one.id === resultId) || results[0] || {}).id || null;
  const loaded = useWobbleResult(shownId, axis, chip);
  const data = loaded.data || null;
  const axes = loaded.layout ? Object.keys(loaded.layout) : [];
  const chipNames = (loaded.layout && data && loaded.layout[data.axis]) || [];
  const find = (name) => (data && name ? data.shapers.find((one) => one.name === name) || null : null);
  const choices = data
    ? [{ id: "best", type: data.recommended, freq: (find(data.recommended) || {}).freq, damping: data.damping }].concat(data.performance ? [{ id: "performance", type: data.performance, freq: (find(data.performance) || {}).freq, damping: data.damping }] : [])
    : [];
  const chosen = choices.find((one) => one.id === pick) || choices[0] || null;
  const choiceLabel = (one) =>
    (one.id === "performance"
      ? tx("For performance: {shaper} at {freq}", { shaper: shaperName(one.type), freq: formatHz(one.freq) })
      : data.performance
        ? tx("For low vibrations: {shaper} at {freq}", { shaper: shaperName(one.type), freq: formatHz(one.freq) })
        : tx("Best shaper: {shaper} at {freq}", { shaper: shaperName(one.type), freq: formatHz(one.freq) })) + (one.damping ? " · ζ " + shaperNumber(one.damping, 3) : "");

  useEffect(() => setPick(null), [shownId, data && data.axis, chip]);
  useEffect(() => (sealed ? reload() : undefined), [sealed]); // the card saw the test end: the results may have a new one

  const changeParams = (next) => {
    storage.set(WOBBLE_PARAMS_KEY, JSON.stringify(next));
    setParams(next);
  };
  const toggleChip = (name) => changeParams({ ...params, off: (params.off || []).includes(name) ? params.off.filter((one) => one !== name) : (params.off || []).concat(name) });
  const measure = async (which) => {
    setConfirm(null);
    setOpenParams(null);
    if (reason) return toast.notice(reason);
    if (await refusedBusy()) return;
    const overrides = {};
    WOBBLE_FIELDS.forEach((field) => {
      const value = shaperParamValue(params[which], field.key, {});
      if (typeof value === "number") overrides[field.key.toLowerCase()] = value;
    });
    try {
      const started = await wobbleApi("tests", { chips: picked, kind: "axes", axes: [which], mode, overrides });
      setSealed(null);
      setWait({ since: Date.now(), tool: "wobblescope", id: started.id });
      toast.notice(tx("Measuring the {axis} axis: the printer shakes for a minute or two, then the graph appears here.", { axis: which.toUpperCase() }), 8000);
    } catch (problem) {
      // 504: the start timed out, the test may be running: lock like a started one (no id to follow) until the person says it did not start
      if (problem.status === 504) setWait({ since: Date.now(), tool: "wobblescope", id: null });
      toast.notice(problem.message || String(problem), 6000);
    }
  };
  const stop = async () => {
    setStopping(false);
    try {
      await wobbleApi("tests/" + encodeURIComponent(run.id) + "/emergency-stop", {});
    } catch (problem) {
      toast.notice(problem.message || String(problem), 6000);
    }
  };
  const save = async () => {
    setAsking(false);
    if (!chosen || lockReason) return lockReason && toast.notice(lockReason);
    setSaving(true);
    try {
      const path = await saveAndApplyShaper(data.axis, chosen.type, chosen.freq, chosen.damping, onGcode);
      setSaved((was) => ({ ...was, [data.axis]: { type: chosen.type, freq: chosen.freq } }));
      toast.notice(tx("{shaper} at {freq} for {axis} saved in {file}, and in use already.", { shaper: shaperName(chosen.type), freq: formatHz(chosen.freq), axis: data.axis.toUpperCase(), file: path }), 6000);
    } catch (problem) {
      toast.notice(tx("Could not save: ") + (problem.message || String(problem)), 6000);
    } finally {
      setSaving(false);
    }
  };
  const confirmParams = confirm
    ? WOBBLE_FIELDS.map((field) => [field.key, shaperParamValue(params[confirm], field.key, {})])
        .filter(([, value]) => typeof value === "number")
        .map(([key, value]) => key + "=" + value)
        .join(" ")
    : "";
  const analyse = pageUrl && sealed && sealed.outcome !== "Failed";

  return h(
    React.Fragment,
    null,
    state === null && h("div", { className: "oui-well shaper-empty" }, tx("Loading...")),
    failed && h("div", { className: "oui-well shaper-empty", "data-wobblescope-failed": "1" }, tx("Wobblescope does not answer") + ": " + failed),
    run &&
      h(
        "div",
        { className: "oui-well shaper-wobble__bar", "data-wobblescope-running": run.id || "unknown" },
        h("span", null, run.id ? tx("Wobblescope is measuring: the printer shakes. This line changes when the test ends.") : tx("Wobblescope did not answer in time. The test may have started: look at Wobblescope's page before you start another.")),
        !guest && run.id && h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--danger", "data-wobblescope-stop": "1", onClick: () => setStopping(true) }, h(Icons.Stop, { size: 16 }), tx("Emergency stop")),
        !guest && !run.id && h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-wobblescope-unlock": "1", onClick: () => setWait(null) }, tx("It did not start")),
      ),
    !run &&
      sealed &&
      h(
        "div",
        { className: "oui-well shaper-wobble__bar", "data-wobblescope-sealed": sealed.outcome || "" },
        h("span", null, sealed.outcome === "Failed" ? tx("The test failed. Wobblescope's page says why.") : sealed.outcome === "Incomplete" ? tx("The test ended early: part of the data is missing. Wobblescope's page shows what was recorded.") : tx("The test is done. The analysis runs in Wobblescope's page: analyse it there and save the result, then it appears here.")),
        analyse && h("a", { className: "oui-btn oui-btn--sm", href: pageUrl, target: "_blank", rel: "noopener", "data-wobblescope-analyse": "1" }, tx("Analyse in Wobblescope")),
      ),
    state &&
      !failed &&
      results.length === 0 &&
      h("div", { className: "oui-well shaper-empty", "data-wobblescope-empty": "1" }, tx("No saved result yet: measure below, analyse the test in Wobblescope and save the result there.")),
    results.length > 0 &&
      h(
        "div",
        { className: "shaper-toolbar" },
        h(DropdownSelect, { className: "shaper-file", label: tx("Saved result"), value: shownId || "", options: results.map((one) => ({ id: one.id, label: one.label || wobbleDate(one.created_at) || one.id })), onChange: (id) => (setResultId(id), setAxis(null), setChip(0)), "data-wobblescope-result": "1" }),
        axes.length > 1 &&
          h(
            "div",
            { className: "oui-segmented oui-segmented--sm", role: "group", "aria-label": tx("Axis") },
            axes.map((name) => h("button", { key: name, type: "button", className: cx(data && data.axis === name && "is-selected"), "aria-pressed": Boolean(data && data.axis === name), "data-wobblescope-axis": name, onClick: () => (setAxis(name), setChip(0)) }, name.toUpperCase())),
          ),
        chipNames.length > 1 && h(DropdownSelect, { className: "shaper-file", label: tx("Chip"), value: String(chip), options: chipNames.map((name, index) => ({ id: String(index), label: name })), onChange: (index) => setChip(Number(index)) }),
        h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--icon", "aria-label": tx("Refresh"), title: tx("Refresh"), "data-wobblescope-refresh": "1", onClick: reload }, h(Icons.Refresh, { size: 16 })),
      ),
    loaded.error && h("div", { className: "oui-well shaper-empty", "data-wobblescope-error": "1" }, loaded.error),
    data && h(ShaperChart, { data, selected: chosen ? chosen.type : null, onSelect: (name) => setPick(name === data.performance && name !== data.recommended ? "performance" : "best") }),
    data &&
      h(
        "div",
        { className: "shaper-advice", "data-wobblescope-advice": data.axis },
        h("div", { className: "shaper-advice__title" }, tx("Recommended filters")),
        h(
          "div",
          { className: "shaper-tune__choices", role: "group", "aria-label": tx("Shaper to save") },
          choices.map((one) => h("button", { key: one.id, type: "button", className: cx("oui-chip", chosen && chosen.id === one.id && "is-selected"), "aria-pressed": Boolean(chosen && chosen.id === one.id), "data-wobblescope-choice": one.id, onClick: () => setPick(one.id) }, choiceLabel(one))),
        ),
      ),
    !guest &&
      chips.length > 0 &&
      h(
        "div",
        { className: "shaper-wobble__setup" },
        h(
          "div",
          { className: "shaper-wobble__row", role: "group", "aria-label": tx("Chips that record") },
          chips.map((name) => h("button", { key: name, type: "button", className: cx("oui-chip", picked.includes(name) && "is-selected"), "aria-pressed": picked.includes(name), "data-wobblescope-chip": name, onClick: () => toggleChip(name) }, name)),
        ),
        h(
          "div",
          { className: "oui-segmented oui-segmented--sm", role: "group", "aria-label": tx("Test mode") },
          ["sweep", "pulse"].map((name) => h("button", { key: name, type: "button", className: cx(mode === name && "is-selected"), "aria-pressed": mode === name, "data-wobblescope-mode": name, onClick: () => changeParams({ ...params, mode: name }) }, name === "sweep" ? tx("Sweep") : tx("Pulse"))),
        ),
      ),
    h(
      "div",
      { className: "shaper-actions" },
      !guest && state && !failed && h(ShaperMeasureButtons, { fields: WOBBLE_FIELDS, params, defaults: {}, openParams, onToggle: (name) => setOpenParams((was) => (was === name ? null : name)), onMeasure: setConfirm, disabledReason: reason }),
      chosen &&
        !guest &&
        h(
          "button",
          { type: "button", className: "oui-btn oui-btn--sm oui-btn--primary", "data-wobblescope-save": chosen.id, disabled: Boolean(lockReason) || saving, title: lockReason || undefined, onClick: () => setAsking(true) },
          h(Icons.Save, { size: 16 }),
          tx("Save {shaper} at {freq} in printer.cfg", { shaper: shaperName(chosen.type), freq: formatHz(chosen.freq) }),
        ),
    ),
    !guest && reason && state && !failed && h("div", { className: "oui-caption", "data-wobblescope-lock": "1" }, reason),
    openParams && !guest && h(ShaperParams, { axis: openParams, params: params[openParams], defaults: {}, fields: WOBBLE_FIELDS, note: tx("Empty: the value Wobblescope reads from printer.cfg."), onChange: (values) => changeParams({ ...params, [openParams]: values }) }),
    createPortal(
      h(ConfirmDialog, {
        open: Boolean(confirm),
        icon: h(Icons.Refresh),
        title: confirm ? tx("Measure the {axis} axis?", { axis: confirm.toUpperCase() }) : "",
        subtitle: tx("Resonance measurement"),
        message:
          tx("Wobblescope moves the toolhead to the test point and the printer shakes loudly for a minute or two: keep the bed clear. When it ends, analyse the test in Wobblescope and save the result there.") +
          " " +
          tx("Chips: {chips}. Mode: {mode}.", { chips: picked.join(", "), mode: mode === "sweep" ? tx("Sweep") : tx("Pulse") }) +
          (confirmParams ? " " + tx("With: {settings}", { settings: confirmParams }) : ""),
        confirmLabel: tx("Measure"),
        onConfirm: () => measure(confirm),
        onCancel: () => setConfirm(null),
      }),
      document.body,
    ),
    createPortal(
      h(ConfirmDialog, {
        open: stopping,
        tone: "danger",
        icon: h(Icons.Stop),
        title: tx("Emergency stop?"),
        subtitle: tx("Resonance measurement"),
        message: tx("The test stops at once, like the emergency stop button: Klipper goes into shutdown and needs a firmware restart before the printer moves again."),
        confirmLabel: tx("Emergency stop"),
        onConfirm: stop,
        onCancel: () => setStopping(false),
      }),
      document.body,
    ),
    h(ShaperSaveDialog, { open: asking && Boolean(chosen), chosen, axis: data ? data.axis : "x", onConfirm: save, onCancel: () => setAsking(false) }),
  );
}
