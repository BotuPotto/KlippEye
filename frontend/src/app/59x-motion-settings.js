/* ============================================================================
   59x · SETTINGS: MOTION AND Z-OFFSET
   The steps of the pad and of the Z buttons, and the Z-offset card.
   ========================================================================== */

/* ---- Z-offset ---- */
const parseStepText = (text) => {
  const number = parseDecimal(text);
  return Number.isFinite(number) && number >= Z_STEP_MIN && number <= Z_STEP_MAX ? Math.round(number * 1000) / 1000 : null;
};

/** One line for the menu: what Z moves and the steps. */
function motionSummary(motion) {
  const z = motion.zMoves === "bed" ? tx("Z moves the bed") : motion.zMoves === "toolhead" ? tx("Z moves the toolhead") : tx("Z: automatic");
  return z + " • XY " + MOTION_BASE_STEPS.concat(motion.xyExtra).join("·") + " • Z " + MOTION_BASE_STEPS.concat(motion.zExtra).join("·") + " mm";
}

/** 1.184.0: Shake&Tune's vibrations profile: the speed ranges with the least vibration, for the slicer (nothing is written to the printer). */
const VIBRATIONS_FIELDS = [
  { key: "MAX_SPEED", label: () => tx("Highest speed"), unit: "mm/s" },
  { key: "SPEED_INCREMENT", label: () => tx("Speed step"), unit: "mm/s" },
  { key: "SIZE", label: () => tx("Size of the figure"), unit: "mm" },
  { key: "Z_HEIGHT", label: () => tx("Measuring height (Z)"), unit: "mm" },
  { key: "ACCEL", label: () => tx("Acceleration"), unit: "mm/s²" },
];

function SpeedsToAvoid({ lockReason, homedAxes, busy }) {
  const guest = useAccessRole() === "guest";
  const caps = usePrinterCapabilities();
  const tune = Boolean(caps.shaper && caps.shaper.shaketune);
  const [state, setState] = useState(null); // null: not read; { failed } or { results, pngs, folder }
  const [params, setParams] = useState({});
  const [asking, setAsking] = useState(false);
  const [wait, setWaitState] = useState(() => {
    const kept = storage.getJson(SHAPER_WAIT_KEY); // the lock of the input shaper card: a profile shakes the printer too
    return kept && Date.now() - kept.since < shaperWaitMs(kept) ? kept : null;
  });
  const setWait = (next) => (storage.set(SHAPER_WAIT_KEY, JSON.stringify(next)), setWaitState(next));
  const load = async () => {
    try {
      const response = await fetchFresh("/api/tune/results?kind=vibrations");
      if (!response.ok) throw new Error(await responseError(response));
      setState(await response.json());
    } catch (problem) {
      setState((was) => was || { failed: true });
    }
  };
  useEffect(() => {
    if (tune) load();
  }, [tune]);
  useBusyEnded(busy, load, Boolean(wait)); // 1.185.0
  const result = state && state.results ? state.results.filter((one) => one.kind === "vibrations").pop() : null;
  const time = result ? result.time : 0;
  useEffect(() => {
    if (!wait) return undefined;
    const timer = window.setTimeout(() => setWait(null), Math.max(0, shaperWaitMs(wait) - (Date.now() - wait.since)));
    return () => window.clearTimeout(timer);
  }, [Boolean(wait)]);
  useEffect(() => {
    if (wait && wait.vibrationsKnown !== undefined && time !== wait.vibrationsKnown) setWait(null); // a newer profile arrived
  }, [time]);
  if (!tune) return null;
  const values = VIBRATIONS_FIELDS.map((field) => [field.key, shaperParamValue(params, field.key, {})]);
  const invalid = values.some(([, value]) => value === false);
  const homed = ["x", "y", "z"].every((name) => (homedAxes || "").includes(name));
  const reason = lockReason || (!state ? tx("Waiting for the printer status") : null); // the lock needs the result known at the tap
  const make = async () => {
    setAsking(false);
    if (reason || invalid || (await refusedBusy())) return;
    setWait({ since: Date.now(), vibrationsKnown: time });
    const started = () => toast.notice(tx("Making the profile: the printer moves for several minutes, then the result appears here."), 8000);
    const script = (homed ? "" : "G28\n") + "CREATE_VIBRATIONS_PROFILE" + values.filter(([, value]) => typeof value === "number").map(([key, value]) => " " + key + "=" + value).join("");
    if (!(await runGcode(script, started))) setWait(null);
  };
  const number = (value) => value.toLocaleString(LOCALE, { maximumFractionDigits: 1 });
  const ranges = result ? result.good_speeds.map(([from, to]) => number(from) + "–" + number(to) + " mm/s") : [];
  const graph = result && state.folder !== null && state.folder !== undefined ? ((state.pngs || {}).vibrations || [])[0] : null;
  const graphUrl = graph ? phaseFileUrl("config", [state.folder, "vibrations"].filter((part) => part && part !== ".").join("/"), graph) : null;
  return h(
    SettingsGroup,
    { title: tx("Speeds with the least vibration"), note: tx("Advice for the slicer: nothing is written to the printer. Empty fields use Shake&Tune's own values.") },
    state && state.failed && h("div", { className: "oui-caption" }, tx("Shake&Tune's vibrations profile could not be read.")),
    ranges.length > 0 && h("div", { className: "oui-list", "data-speeds": "1" }, ranges.map((text, index) => h("div", { key: index, className: "oui-list__row" }, text))),
    result && result.symmetry !== null && result.symmetry !== undefined && h("div", { className: "oui-caption", "data-speeds-symmetry": "1" }, tx("Symmetry: {percent} %", { percent: number(result.symmetry) })),
    graphUrl && h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-speeds-graph": "1", onClick: () => openPhoto(graphUrl, tx("Shake&Tune vibrations graph")) }, tx("Open the picture")),
    !guest &&
      h(
        React.Fragment,
        null,
        h(
          "div",
          { className: "set-grid" },
          VIBRATIONS_FIELDS.map((field) =>
            h(
              "label",
              { key: field.key, className: "set-field" },
              h("span", { className: "set-field__label" }, field.label() + " (" + field.unit + ")"),
              h("input", {
                className: cx("oui-field", "oui-field--num", "set-field__input", shaperParamValue(params, field.key, {}) === false && "is-invalid"),
                "data-speeds-field": field.key,
                value: params[field.key] || "",
                inputMode: "decimal",
                placeholder: "—",
                autoCapitalize: "off",
                autoCorrect: "off",
                spellCheck: false,
                onChange: (event) => setParams({ ...params, [field.key]: event.target.value }),
              }),
            ),
          ),
        ),
        h("div", { className: "oui-btn-row" }, h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-speeds-make": "1", disabled: Boolean(reason) || invalid, onClick: askFree(() => setAsking(true)) }, tx("Make a new profile"))),
        reason && h("div", { className: "oui-caption" }, reason),
      ),
    createPortal(
      h(ConfirmDialog, {
        open: asking,
        icon: h(Icons.Refresh),
        title: tx("Make a vibrations profile?"),
        subtitle: tx("Resonance measurement"),
        message: (homed ? "" : tx("The printer first homes its axes. ")) + tx("The toolhead moves over its whole speed range and the printer shakes loudly for several minutes: keep the bed clear."),
        confirmLabel: tx("Make"),
        onConfirm: make,
        onCancel: () => setAsking(false),
      }),
      document.body,
    ),
  );
}

/** 1.31: the Motion card: which way the Z arrows go, and the steps of the pad and of the Z buttons. */
function MotionPage({ lockReason, homedAxes, busy }) {
  const { settings, update } = useSettings();
  const capabilities = usePrinterCapabilities();
  const motion = settings.motion;
  const guess = capabilities.zMoves;
  const guessText = guess === "toolhead" ? tx("the toolhead") : guess === "bed" ? tx("the bed") : tx("not known yet");
  const steps = (key, title, note) =>
    h(
      SettingsGroup,
      { title, note },
      h(
        "div",
        { className: "oui-list" },
        MOTION_BASE_STEPS.map((step) => h(SwitchRow, { key: step, title: "± " + step + " mm", detail: tx("always there"), checked: true, disabled: true, onChange: noop })),
        MOTION_EXTRA_STEPS.map((step) =>
          h(SwitchRow, {
            key: step,
            title: "± " + step + " mm",
            checked: motion[key].includes(step),
            onChange: (on) => update((draft) => (draft.motion[key] = cleanExtraSteps(on ? draft.motion[key].concat(step) : draft.motion[key].filter((s) => s !== step)))),
          }),
        ),
      ),
    );
  return h(
    React.Fragment,
    null,
    h(
      SettingsGroup,
      { title: tx("What Z moves"), help: ["motion", "z"], note: tx("The Z arrows show where the part that moves goes. Bed: ↑ brings the bed up, towards the nozzle (Z−). Toolhead: ↑ lifts the toolhead (Z+).") },
      h(ChoiceRows, {
        label: tx("What Z moves"),
        value: motion.zMoves,
        onChange: (id) => update((draft) => (draft.motion.zMoves = id)),
        options: [
          { id: "auto", label: tx("Automatic"), detail: tx("From Klipper's configuration: {part}.", { part: guessText }) },
          { id: "bed", label: tx("The bed"), detail: tx("VzBot, Voron Trident, RatRig V-Core, most CoreXY") },
          { id: "toolhead", label: tx("The toolhead"), detail: tx("Voron 2.4, Prusa, Ender and other i3-style printers") },
        ],
      }),
    ),
    steps("xyExtra", tx("Steps of the X / Y pad"), tx("One ring of the pad for each step, the smallest inside: at most four.")),
    steps("zExtra", tx("Steps of the Z buttons"), tx("An ↑ and a ↓ button for each step.")),
    h(SpeedsToAvoid, { lockReason, homedAxes, busy }),
  );
}

function ZOffsetPage() {
  const { settings, update } = useSettings();
  const steps = settings.zOffset.steps;
  const pad = (list) => Array.from({ length: Z_STEP_SLOTS }, (unused, index) => (index < list.length ? String(list[index]) : ""));
  const [slots, setSlots] = useState(() => pad(steps));
  const parsed = slots.filter((text) => text.trim() !== "").map(parseStepText);
  const problem = parsed.length === 0 ? tx("Write at least one value.") : parsed.includes(null) ? tx("Every value goes from 0.001 to 1 mm.") : new Set(parsed).size !== parsed.length ? tx("Two values are the same.") : "";
  const timer = useRef(0);
  const typed = useCommitOnLeave((values) => update((draft) => (draft.zOffset.steps = values))); // 1.201.22: the menu closed before the pause

  // another device changed the steps: take them (our own change, sorted, must not shuffle the fields while typing)
  const ours = problem ? null : cleanZSteps(parsed).join("|");
  const theirs = steps.join("|");
  useEffect(() => {
    if (ours !== theirs) setSlots(pad(steps));
  }, [theirs]);

  const edit = (index, text) => {
    const next = slots.slice();
    next[index] = text;
    setSlots(next);
    const values = next.filter((item) => item.trim() !== "").map(parseStepText);
    clearTimeout(timer.current);
    const valid = values.length > 0 && !values.includes(null) && new Set(values).size === values.length;
    typed.type(valid ? values : null);
    if (valid) timer.current = setTimeout(typed.save, SETTINGS_TYPING_MS);
  };
  useEffect(() => () => clearTimeout(timer.current), []);
  const isDefault = steps.join("|") === SETTINGS_DEFAULTS.zOffset.steps.join("|");
  return h(
    React.Fragment,
    null,
    h(
      SettingsGroup,
      { title: tx("Steps of the Z-offset card"), help: ["zoffset", "what"], note: tx("How many millimetres the nozzle moves at each tap of Raise / Lower. Leave a field empty to have fewer than four.") },
      h(
        "div",
        { className: "set-grid" },
        slots.map((text, index) =>
          h(
            "label",
            { key: index, className: "set-field" },
            h("span", { className: "set-field__label" }, tx("Step ") + (index + 1)),
            h("input", {
              className: cx("oui-field", "oui-field--num", "set-field__input", text.trim() !== "" && parseStepText(text) === null && "is-invalid"),
              value: text,
              inputMode: "decimal",
              placeholder: "—",
              autoCapitalize: "off",
              autoCorrect: "off",
              spellCheck: false,
              onChange: (event) => edit(index, event.target.value),
              onBlur: () => {
                clearTimeout(timer.current);
                typed.type(null);
                if (!problem) {
                  update((draft) => (draft.zOffset.steps = parsed));
                  setSlots(pad(cleanZSteps(parsed)));
                } else setSlots(pad(steps));
              },
              onKeyDown: (event) => event.key === "Enter" && event.currentTarget.blur(),
            }),
          ),
        ),
      ),
      problem && h("p", { className: "set-field__error", role: "alert" }, problem),
    ),
    h(
      SettingsGroup,
      { title: tx("How they look in the card") },
      h("div", { className: "set-preview" }, steps.map((value) => h("span", { key: value, className: "oui-chip" }, formatNumber(value)))),
      !isDefault && h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm set-inline-btn", onClick: () => update((draft) => (draft.zOffset.steps = SETTINGS_DEFAULTS.zOffset.steps.slice())) }, h(Icons.RotateCcw, { size: 16 }), tx("Restore {steps}", { steps: SETTINGS_DEFAULTS.zOffset.steps.map((value) => formatNumber(value)).join(" · ") })),
    ),
  );
}
