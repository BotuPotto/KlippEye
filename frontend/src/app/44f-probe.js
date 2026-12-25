/* ============================================================================
   44f · PROBE CARD (1.205.0)
   A scanning probe (Cartographer, Beacon, Klipper's eddy): what it is
   calibrated with, the last precision test, and a dialog that calibrates it
   step by step. One description per kind (PROBE_KINDS). The probe's state is
   read when the card opens and when a run ends, the search for Cartographer's
   touch threshold is followed in the console's lines (no timer of its
   own), and every script goes out after a question.
   ========================================================================== */

/** The verdict of a precision test (mm): up to 0.010 is Cartographer's own limit, up to 0.025 what Klipper's guide asks at least. */
const PROBE_LIMITS = { good: 0.01, acceptable: 0.025, scale: 0.035 };
const PROBE_CHART = { height: 132, top: 0.15, columns: 32 };
/** After an answer the run stays until this many snapshots came: the one already on its way may be older than the answer. */
const PROBE_SNAPSHOTS = 2;
/** After a run is over, how long its «!!» line and its last console lines can still arrive. */
const PROBE_LINES_MS = 5000;

const probeStrip = (line) => String(line).replace(/<\/?a\b[^>]*>/g, "").trim();
const probeWords = (line) => probeStrip(line).replace(/^(!!|\/\/)\s*/, "");
const probeFigure = (mm) => Number(mm).toLocaleString(LOCALE, { minimumFractionDigits: 3, maximumFractionDigits: 4 });
const probeLift = ["G90", "G1 Z10 F600"];
const probeMove = (at) => "G1 X" + Number(at.point[0].toFixed(2)) + " Y" + Number(at.point[1].toFixed(2)) + " F6000";

/** Cartographer's scripts. `at`: { xy, z (homed), low (Z under 10, or not known), point, model, from, chip, stuck }. */
function cartographerScript(what, at) {
  const move = probeMove(at);
  const lift = at.z && at.low ? probeLift : []; // before anything moves in X and Y
  const homeXy = at.xy ? [] : ["G28 X Y"];
  const touchHome = at.z ? [] : ["CARTOGRAPHER_TOUCH_HOME"];
  if (what === "touch") return [...lift, ...homeXy, "CARTOGRAPHER_TOUCH_CALIBRATE MODEL=" + at.model + (at.from ? " START=" + at.from + " MAX=" + Math.floor(at.from * 1.5) : "")];
  if (what === "scanTouch") return [...lift, ...homeXy, ...touchHome, "CARTOGRAPHER_SCAN_CALIBRATE METHOD=touch MODEL=" + at.model];
  if (what === "scanPaper") return [...lift, ...homeXy, ...(at.z ? [...(lift.length ? [] : ["G90"]), move, "G1 Z5 F600"] : []), "CARTOGRAPHER_SCAN_CALIBRATE METHOD=manual MODEL=" + at.model];
  const touch = what === "verifyTouch";
  const home = touch ? [...homeXy, ...touchHome] : at.xy && at.z ? [] : ["G28"];
  const homedZ = at.z && (touch || at.xy); // else Z was just homed, and is low
  return [...(home.length ? lift : []), ...home, "G90", ...(!homedZ || at.low ? ["G1 Z10 F600"] : []), move, touch ? "CARTOGRAPHER_TOUCH_ACCURACY" : "PROBE_ACCURACY"];
}

/** To the middle of the bed for Beacon and the eddy probe, with all the homing they need first; then Z at `height`, else at
 *  10 when a homing or a low Z asks for it. */
function probeHomeAndGo(at, height) {
  const home = at.xy && at.z ? [] : ["G28"];
  const lift = home.length && at.z && at.low ? probeLift : []; // before anything moves in X and Y
  const rise = height || (home.length || at.low ? "G1 Z10 F600" : null);
  return [...lift, ...home, ...(lift.length ? [] : ["G90"]), ...(rise ? [rise] : []), probeMove(at)];
}

/** Beacon calibrates where the nozzle is, and needs only X and Y homed. */
function beaconScript(what, at) {
  if (what === "verifyScan") return [...probeHomeAndGo(at), "PROBE_ACCURACY"];
  const lift = at.z && at.low ? probeLift : [];
  const there = [...lift, ...(at.xy ? [] : ["G28 X Y"]), ...(lift.length ? [] : ["G90"]), probeMove(at)];
  if (what === "scanTouch") return [...there, "BEACON_AUTO_CALIBRATE MODEL_NAME=" + at.model];
  return [...there, ...(at.z ? ["G1 Z5 F600"] : []), "BEACON_CALIBRATE MODEL_NAME=" + at.model];
}

/** Klipper's eddy probe. `stuck`: it is the Z endstop and has no calibration, so Z cannot home and nothing moves. */
function eddyScript(what, at) {
  if (what === "verifyScan") return [...probeHomeAndGo(at), "PROBE_ACCURACY"];
  if (what === "coil") return [...(at.stuck ? [] : probeHomeAndGo(at, "G1 Z20 F600")), "LDC_CALIBRATE_DRIVE_CURRENT CHIP=" + at.chip];
  const there = probeHomeAndGo(at);
  if (what === "tap") return [...there, ...["guess", "refine", "verify"].flatMap((one) => ["G1 Z5 F600", "PROBE_EDDY_CURRENT_TAP_CALIBRATE TAP=" + one])];
  return [...there, "G1 Z5 F600", "PROBE_EDDY_CURRENT_CALIBRATE CHIP=" + at.chip + (what === "scanTouch" ? " MANUAL_METHOD=tap" : "")];
}

const eddyStuck = (probe) => probe.kind === "eddy" && probe.homesZ && !probe.calibrated;

/** The state of each way and step, from what `query` read: { id: { current, models, values, pending } }, or null. */
function cartographerState(all, probe) {
  const plugin = all.cartographer;
  if (!plugin) return null;
  const pending = (all.configfile || {}).save_config_pending_items || {};
  return Object.fromEntries(
    PROBE_KINDS.cartographer.ways.map((way) => {
      const said = plugin[way.id] || {};
      const current = said.current_model && said.current_model !== "none" ? said.current_model : null;
      const models = String(said.models || "").split(",").map((one) => one.trim()).filter(Boolean);
      const values = (current && (pending[way.section + current] || (probe[way.id] || {})[current])) || {};
      return [way.id, { current, models, values, pending: Object.keys(pending).some((key) => key.startsWith(way.section) && pending[key]) }]; // a removed section waits as null
    }),
  );
}

/** Beacon's model names as they are written: BEACON_MODEL_SELECT tells «PEI» from «pei». */
function beaconState(all, probe) {
  if (!all.beacon) return null;
  const { config, save_config_pending_items: pending = {} } = all.configfile || {};
  const prefix = "beacon model ";
  const waiting = Object.keys(pending).filter((key) => key.startsWith(prefix) && pending[key]);
  const saved = config ? Object.keys(config).filter((key) => key.startsWith(prefix) && pending[key] !== null) : probe.scan.map((name) => prefix + name);
  const models = [...new Set([...saved, ...waiting])].map((key) => key.slice(prefix.length));
  return { scan: { current: all.beacon.model || null, models, values: {}, pending: waiting.length > 0 } };
}

/** The eddy probe has no models: each step is done or not, and waits for its own SAVE_CONFIG. */
function eddyState(all, probe) {
  if (!all.configfile) return null;
  const { config = {}, save_config_pending_items: pending = {} } = all.configfile;
  const step = (done, option) => ({ current: done, models: [], values: {}, pending: Boolean((pending[probe.section] || {})[option]) });
  return {
    coil: step(Boolean((config[probe.section] || {}).reg_drive_current), "reg_drive_current"), // the settings have 15 either way
    scan: step(probe.calibrated, "calibrate"),
    touch: step(probe.tap > 0, "tap_threshold"),
  };
}

const probePending = "save_config_pending,save_config_pending_items";

/*
 * `ways`: the card's rows. `steps(probe)`: the dialog's; a method is [script, label, the way it needs done, what it asks:
 * "cold" (the nozzle's limit, and clean) or "clean"]; `closed` shuts a step, `why` says so. `models`: it keeps named models,
 * saved by a step of its own. `query(raw)`: what is read; `raw` is "config," where `config` may be asked.
 */
const PROBE_KINDS = {
  cartographer: {
    title: "Cartographer",
    lowers: true, // the plugin lowers a model's name; Beacon tells «PEI» from «pei»
    query: () => "cartographer&configfile=" + probePending,
    state: cartographerState,
    models: true,
    search: true, // its touch has a search for the threshold, and its own precision test
    saveText: () => tx("Writes the calibrations in printer.cfg and restarts Klipper."),
    ways: [
      { id: "scan", name: () => tx("Scan"), sub: () => tx("Measures the bed without touching it"), section: "cartographer scan_model ", load: "CARTOGRAPHER_SCAN_MODEL LOAD=" },
      {
        id: "touch",
        name: () => tx("Touch"),
        sub: (values) => Number(values.threshold) > 0 && Number(values.speed) > 0 && tx("Threshold {n}, {speed} mm/s", { n: Number(values.threshold), speed: formatNumber(Number(values.speed)) }),
        section: "cartographer touch_model ",
        load: "CARTOGRAPHER_TOUCH_MODEL LOAD=",
      },
    ],
    steps: () => [
      { id: "scan", name: tx("Scan"), text: tx("The probe learns how far the bed is. Without paper: do the touch first."), methods: [["scanPaper", tx("Paper")], ["scanTouch", tx("Touch"), "touch"]] },
      { id: "touch", name: tx("Touch"), text: tx("Finds the threshold at which the probe feels the nozzle touch the bed."), methods: [["touch", null, null, "cold"]] },
    ],
    script: cartographerScript,
  },
  beacon: {
    title: "Beacon",
    query: (raw) => "beacon=model&configfile=" + raw + probePending,
    state: beaconState,
    models: true,
    saveText: () => tx("Writes the calibration in printer.cfg and restarts Klipper."),
    ways: [{ id: "scan", name: () => tx("Scan"), sub: () => tx("Measures the bed without touching it"), load: "BEACON_MODEL_SELECT NAME=" }],
    steps: () => [
      { id: "scan", name: tx("Scan"), text: tx("The probe learns how far the bed is. With contact it does it alone, without paper."), methods: [["scanTouch", tx("Contact"), null, "cold"], ["scanPaper", tx("Paper")]] },
    ],
    script: beaconScript,
  },
  eddy: {
    title: "Eddy",
    query: (raw) => "configfile=" + raw + probePending,
    state: eddyState,
    ways: [
      { id: "scan", name: () => tx("Scan"), sub: (values, probe) => tx("Current {n}, calibrated", { n: probe.drive }) },
      { id: "touch", name: () => tx("Touch"), sub: (values, probe) => tx("Threshold {n}", { n: formatNumber(probe.tap, 0) }), only: "canTap" },
    ],
    steps: (probe) => [
      {
        id: "coil",
        name: tx("Coil current"),
        text: eddyStuck(probe) ? tx("Put the toolhead by hand over the middle of the bed, about 20 mm up.") : tx("A few seconds, with the probe 20 mm from the bed."),
        methods: [["coil"]],
      },
      {
        id: "scan",
        name: tx("Scan"),
        text: tx("With paper the first time, then with touch too."),
        methods: [["scanPaper", tx("Paper")], ...(probe.canTap ? [["scanTouch", tx("Touch"), "touch", "clean"]] : [])],
        closed: eddyStuck(probe),
        why: eddyStuck(probe) && tx("This printer homes Z with this probe: the first scan needs a few commands typed by hand. They are in Klipper's guide on eddy probes."),
      },
      ...(probe.canTap
        ? [
            {
              id: "touch",
              name: tx("Touch"),
              text: tx("Three tries in a row: guess, refine, verify."),
              methods: [["tap", null, null, "clean"]],
              closed: !probe.calibrated || !probe.belowZero,
              why: !probe.belowZero && tx("{option} in [{section}] must be below 0, for example -1.", probe.lowest),
            },
          ]
        : []),
    ],
    script: eddyScript,
  },
};

/** The question before each script. */
const PROBE_QUESTIONS = {
  scanPaper: () => [tx("Calibrate the scan?"), tx("Klipper asks for the paper test at the middle of the bed, then the probe measures by itself. Stay near the printer.")],
  scanTouch: () => [tx("Calibrate the scan?"), tx("The nozzle touches the middle of the bed, then the probe measures by itself. Nozzle and bed must be clean. Stay near the printer.")],
  touch: () => [tx("Calibrate the touch?"), tx("The nozzle touches the middle of the bed many times, for a few minutes. Nozzle and bed must be clean. Stay near the printer: only the emergency stop ends the search.")],
  verifyTouch: () => [tx("Verify the probe?"), tx("The nozzle touches the middle of the bed 15 times or more.")],
  verifyScan: () => [tx("Verify the probe?"), tx("The probe measures the middle of the bed 10 times.")],
  coil: (stuck) => [tx("Calibrate the coil current?"), stuck ? tx("Put the toolhead by hand over the middle of the bed, about 20 mm up.") : tx("The probe stops 20 mm above the middle of the bed for a few seconds.")],
  tap: () => [tx("Calibrate the touch?"), tx("The nozzle touches the middle of the bed about seven times. Nozzle and bed must be clean. Stay near the printer: if the nozzle keeps pushing on the bed, use the emergency stop.")],
};

/** The last search for the touch threshold in these console lines (messages may hold several), or null. */
function parseTouchRun(lines) {
  let run = null;
  for (const raw of lines.join("\n").split("\n")) {
    const text = probeStrip(raw).replace(/^\/\/\s*/, "");
    let m;
    if (/^Starting touch calibration \(/.test(text)) {
      run = { limit: PROBE_LIMITS.good, checks: null, tries: [], promising: null, verified: null, done: null, failed: null, error: null };
      continue;
    }
    if (/^Klipper state:/.test(text)) run = null; // a restart or a shutdown: that search is gone
    if (!run || run.done || run.failed || run.error !== null) continue;
    const range = (value) => (value === "inf" ? null : Number(value));
    if (text.startsWith("!!")) run.error = probeWords(text);
    else if ((m = /^Screening: \d+ samples within ([\d.]+)mm range\. Verification: (\d+)/.exec(text))) [run.limit, run.checks] = [Number(m[1]), Number(m[2])];
    else if ((m = /^Screening (\d+): (✓|✗) best=(inf|[\d.]+)mm/.exec(text))) run.tries.push({ threshold: Number(m[1]), range: range(m[3]), ok: m[2] === "✓" });
    else if ((m = /^Threshold (\d+) looks promising, verifying with (\d+)/.exec(text))) [run.promising, run.checks] = [Number(m[1]), Number(m[2])];
    else if ((m = /^(?:Threshold (\d+) (?:failed to find|triggered prior to movement on sample)|Verification (\d+): ✗)/.exec(text))) {
      const failed = run.tries.find((one) => one.threshold === Number(m[1] || m[2]));
      if (failed) failed.ok = false;
      run.promising = null;
    } else if ((m = /^Threshold (\d+) verified: ([\d.]+)mm median range across (\d+)/.exec(text))) run.verified = { threshold: Number(m[1]), range: Number(m[2]), count: Number(m[3]) };
    else if ((m = /^Calibration complete: threshold=(\d+)/.exec(text))) run.done = { threshold: Number(m[1]) };
    else if ((m = /^Failed to find reliable threshold in range (\d+)-(\d+)/.exec(text))) run.failed = { from: Number(m[1]), to: Number(m[2]) };
  }
  return run;
}

window.parseTouchRun = parseTouchRun; // the browser tests call it from the page
window.probeScript = (kind, what, at) => PROBE_KINDS[kind].script(what, at); // and this one

/** The thresholds tried: how far apart the touches were (mm), against what is allowed. */
function ProbeTries({ search }) {
  const tries = search.tries.slice(-PROBE_CHART.columns);
  const top = Math.min(PROBE_CHART.top, Math.max(search.limit, ...tries.map((one) => one.range || 0)));
  const height = (mm) => (mm === null ? PROBE_CHART.height : Math.max(4, (Math.min(mm, top) / top) * PROBE_CHART.height));
  const figures = tries.map((one) => (one.range === null ? -1 : one.range));
  const tallest = figures.indexOf(Math.max(...figures));
  const best = tries.map((one) => one.ok).lastIndexOf(true);
  const every = tries.length <= 4 ? 1 : tries.length <= 8 ? 2 : Math.ceil(tries.length / 4);
  const dense = tries.length > 16 && "is-dense";
  return h(
    "div",
    { className: "tries", "data-probe-chart": "1" },
    h("div", { className: "set-field__label" }, tx("Difference between the touches (mm)")),
    h(
      "div",
      { className: cx("tries__plot", dense), style: { height: PROBE_CHART.height + "px" } },
      h("div", { className: "tries__limit", style: { bottom: (Math.min(search.limit, top) / top) * PROBE_CHART.height + "px" } }),
      tries.map((one, i) =>
        h(
          "div",
          { key: one.threshold, className: cx("tries__col", one.ok && "is-good"), "data-probe-try": one.threshold },
          h("span", { className: "tries__value oui-num" }, one.range !== null && (i === tallest || i === best) ? probeFigure(one.range) : ""),
          h("span", { className: "tries__bar", style: { height: height(one.range) + "px" } }),
        ),
      ),
    ),
    h("div", { className: cx("tries__labels oui-num", dense) }, tries.map((one, i) => h("span", { key: one.threshold }, (tries.length - 1 - i) % every === 0 ? one.threshold : ""))),
    h("div", { className: "tries__legend" }, h("span", { className: "tries__key" }, tx("limit {n} mm", { n: probeFigure(search.limit) })), h("span", null, tx("threshold tried"))),
  );
}

/** The only way to stop a step that runs: the dialog covers the header's button. */
function ProbeStop({ text, onStop }) {
  return h(
    "div",
    { className: "probe-stop" },
    h("p", { className: "oui-caption probe-stay" }, text),
    h("button", { type: "button", className: "oui-btn oui-btn--danger-soft oui-btn--block", "data-probe-stop": "1", onClick: onStop }, h(Icons.Emergency), tx("Emergency stop")),
  );
}

/** The search's dialog: live while it runs (only the emergency stop closes it), then what it found. */
function ProbeSearch({ search, running, reason, onStop, onClose, onSave, onMore }) {
  const { done, failed, verified, promising, checks } = search || {};
  const title = running ? tx("Looking for the threshold") : done ? tx("Threshold found: {n}", { n: done.threshold }) : tx("No threshold found");
  const more = failed && Math.floor(failed.to * 1.5);
  const says = running
    ? !search
      ? tx("Starting...")
      : promising !== null && tx("{n} looks good. Now {count} touches to check it.", { n: promising, count: checks })
    : done
      ? verified && tx("{count} test touches, all within {mm} mm.", { count: verified.count, mm: probeFigure(verified.range) })
      : tx("None from {from} to {to} is steady enough. Clean the nozzle and the bed, then try higher.", { from: failed.from, to: failed.to });
  return h(
    Layer,
    { className: "modal probe-dialog", label: title, onClose: running ? noop : onClose, "data-probe-search": running ? "running" : done ? "found" : "failed" },
    h(
      "div",
      { className: "modal-card", onClick: (e) => e.stopPropagation() },
      h("div", { className: "flex items-center justify-between gap-3 mb-5" }, h("span", { className: "dialog-title" }, title), !running && h("button", { type: "button", className: "dialog-close", onClick: onClose, "aria-label": tx("Close") }, h(Icons.Close, { size: 18 }))),
      says && h("p", { className: "dialog-text probe-says" }, says),
      search && h(ProbeTries, { search }),
      running
        ? h(ProbeStop, { text: tx("Stay near the printer. Once started, the search stops only like this:"), onStop })
        : done
          ? h("div", { className: "oui-btn-row" }, h("button", { type: "button", className: "oui-btn", onClick: onClose }, tx("Later")), h("button", { type: "button", className: "oui-btn oui-btn--primary", "data-probe-save": "1", disabled: Boolean(reason), onClick: onSave }, tx("Save and restart")))
          : h("button", { type: "button", className: "oui-btn oui-btn--primary oui-btn--block", "data-probe-more": "1", disabled: Boolean(reason), onClick: () => onMore(failed.to) }, tx("Try up to {n}", { n: more })),
    ),
  );
}

/** «Calibrate the probe»: the kind's steps, then for a probe with models «Save» and the model's name. */
function ProbeCalibrate({ kind, steps, state, run, running, stopText, reason, hotend, touchMax, defaultModel, name, onName, onStart, onSave, onStop, onClose }) {
  const [method, setMethod] = useState({});
  const waiting = Object.values(state).some((one) => one.pending);
  const badge = (id, way) =>
    running === id ? h("span", { className: "oui-badge" }, txc("probe step", "Running")) : way.pending ? h("span", { className: "oui-badge oui-badge--info" }, tx("To save")) : way.current ? h("span", { className: "oui-badge oui-badge--ok" }, txc("probe step", "Done")) : h("span", { className: "oui-badge oui-badge--warn" }, tx("To do"));
  const step = (id, number, title, state, ...children) =>
    h(
      "li",
      { key: id, className: "timelapse-step", "data-probe-step": id },
      h("span", { className: "timelapse-step__number", "aria-hidden": "true" }, number),
      h("div", { className: "timelapse-step__body" }, h("div", { className: "probe-step__head" }, h("span", { className: "timelapse-step__title" }, title), state), ...children),
    );
  const tick = (ok, text) => h("div", { className: cx("probe-tick", ok && "is-ok") }, ok ? h(Icons.Check, { size: 16 }) : h(Icons.Warning, { size: 16 }), h("span", null, text));
  const title = tx("Calibrate the probe");
  return h(
    Layer,
    { className: "modal probe-dialog probe-dialog--steps", label: title, onClose, "data-probe-calibrate": "1" },
    h(
      "div",
      { className: "modal-card", onClick: (e) => e.stopPropagation() },
      h("div", { className: "flex items-center justify-between gap-3 mb-5" }, h("span", { className: "dialog-title" }, title), h("button", { type: "button", className: "dialog-close", onClick: onClose, "aria-label": tx("Close") }, h(Icons.Close, { size: 18 }))),
      h(
        "ol",
        { className: "timelapse-steps" },
        steps.map((one, i) => {
          const way = state[one.id];
          // a method that needs another way done is closed until it is
          const open = one.methods.filter(([, , needs]) => !needs || state[needs].current);
          const chosen = open.some(([what]) => what === method[one.id]) ? method[one.id] : one.methods[0][0];
          const checks = one.methods.find(([what]) => what === chosen)[3];
          const known = Number.isFinite(hotend);
          const hot = checks === "cold" && known && hotend >= touchMax;
          // without a «Save» step each step saves, and the next one waits for it
          const saves = !kind.models && way.pending;
          const held = !kind.models && !saves && waiting;
          return step(
            one.id,
            i + 1,
            one.name,
            badge(one.id, way),
            h("div", { key: "text", className: "oui-caption" }, one.text),
            checks && h(React.Fragment, { key: "ticks" }, checks === "cold" && tick(!hot, tx("Nozzle below {max} °C (now {n} °C)", { max: touchMax, n: known ? Math.round(hotend) : "–" })), tick(false, tx("Nozzle and bed must be clean"))),
            one.why && h("div", { key: "why", className: "oui-caption probe-why" }, one.why),
            run && run.step === one.id && run.error && h("div", { key: "error", className: "set-field__error probe-error", "data-probe-error": "1" }, run.error),
            h(
              "div",
              { key: "row", className: "probe-step__row" },
              one.methods.length > 1 &&
                h(
                  "div",
                  { className: "oui-segmented" },
                  one.methods.map(([what, label]) => h("button", { key: what, type: "button", disabled: !open.some((each) => each[0] === what), className: cx(chosen === what && "is-selected"), "aria-pressed": chosen === what, "data-probe-method": what, onClick: () => setMethod({ ...method, [one.id]: what }) }, label)),
                ),
              saves
                ? h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--primary probe-step__go", "data-probe-save": "1", disabled: Boolean(reason), onClick: onSave }, tx("Save and restart"))
                : h("button", { type: "button", className: "oui-btn oui-btn--sm probe-step__go", "data-probe-start": one.id, disabled: Boolean(reason) || hot || Boolean(one.closed) || held || (kind.models && !name), onClick: () => onStart(one.id, chosen) }, way.current || way.pending ? tx("Again") : tx("Start")),
            ),
          );
        }),
        kind.models &&
          step(
            "save",
            steps.length + 1,
            tx("Save"),
            null,
            h("div", { key: "text", className: "oui-caption" }, kind.saveText()),
            h("div", { key: "row", className: "probe-step__row" }, h("button", { type: "button", className: "oui-btn oui-btn--sm probe-step__go", "data-probe-save": "1", disabled: Boolean(reason) || !waiting, onClick: onSave }, tx("Save"))),
          ),
      ),
      kind.models
        ? h(
            React.Fragment,
            null,
            h(
              "label",
              { className: "probe-name" },
              h("span", null, tx("Model name")),
              h("input", { type: "text", className: "probe-name__input", value: name, maxLength: 40, autoCapitalize: "off", autoComplete: "off", spellCheck: false, "data-probe-name": "1", onChange: (e) => onName((kind.lowers ? e.target.value.toLowerCase() : e.target.value).replace(/[^A-Za-z0-9_-]/g, "")) }),
              h(Icons.Forward, { size: 16 }),
            ),
            name && name !== defaultModel && h("div", { className: "oui-caption probe-lock" }, tx("Klipper loads «{name}» by itself. Any other model must be chosen here after each restart.", { name: defaultModel })),
          )
        : h("div", { className: "oui-caption probe-lock" }, tx("After each step Klipper saves and restarts.")),
      reason && h("div", { className: "oui-caption probe-lock", "data-probe-lock": "1" }, reason),
      stopText && h(ProbeStop, { text: stopText, onStop }),
    ),
  );
}

/** The last precision test: the range, its verdict and where it falls. */
function ProbeResult({ result }) {
  const touch = result.method === "touch";
  const [tone, verdict] = result.range <= PROBE_LIMITS.good ? ["ok", tx("Good")] : result.range <= PROBE_LIMITS.acceptable ? ["warn", tx("Acceptable")] : ["danger", tx("Poor")];
  const at = (mm) => Math.min(mm / PROBE_LIMITS.scale, 1) * 100 + "%";
  const date = new Date(result.time * 1000);
  const when = date.toDateString() === new Date().toDateString() ? tx("today at {time}", { time: date.toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" }) }) : formatWhen(result.time);
  return h(
    "div",
    { className: "oui-tile probe-result", "data-probe-result": "1" },
    h("div", { className: "probe-result__head" }, h("span", { className: "oui-caption" }, touch ? tx("Precision of the touch") : tx("Precision of the scan")), h("span", { className: "oui-badge oui-badge--" + tone, "data-probe-verdict": "1" }, verdict)),
    h("div", { className: "probe-result__value oui-num" }, probeFigure(result.range) + " mm"),
    h(
      "div",
      { className: "spread", "aria-hidden": "true" },
      h(
        "div",
        { className: "spread__track" },
        h("span", { className: "spread__zone is-ok", style: { width: at(PROBE_LIMITS.good) } }),
        h("span", { className: "spread__zone is-warn", style: { width: at(PROBE_LIMITS.acceptable - PROBE_LIMITS.good) } }),
        h("span", { className: "spread__zone is-danger" }),
        h("span", { className: "spread__mark", style: { left: at(result.range) } }),
      ),
      h("div", { className: "spread__ticks oui-num" }, [PROBE_LIMITS.good, PROBE_LIMITS.acceptable].map((mm) => h("span", { key: mm, style: { left: at(mm) } }, probeFigure(mm)))),
    ),
    h("div", { className: "oui-caption" }, result.samples ? tx("{n} measurements on the same spot, {when}", { n: result.samples, when }) : when),
  );
}

function ProbeCard({ capabilities, lockReason, homedAxes, hotend, z, busy, entries, onSaveConfig, onEmergencyStop }) {
  const probe = capabilities.scanProbe;
  const kind = probe && PROBE_KINDS[probe.kind];
  const present = Boolean(kind);
  const guest = useAccessRole() === "guest";
  const [status, setStatus] = useState(null); // what `kind.query` read
  const [result, setResult] = useState(null); // the last precision test
  const [dialog, setDialog] = useState(false); // «Calibrate the probe»
  const [ask, setAsk] = useState(null); // { step, what, from }: the question before a script
  const [run, setRun] = useState(null); // { step, since, answered, after, error, closed }: what this page started
  const [manual, setManual] = useState(false); // Klipper's paper test is open
  const [seen, setSeen] = useState(false); // the search's dialog was up: it then says how it ended
  const [stopped, setStopped] = useState(false);
  const [named, setNamed] = useState(null); // the model's name, once typed
  const sending = useRef(false);

  const reload = () => {
    if (!present) return;
    moonraker.queryObjects(kind.query(guest ? "" : "config,")).then(
      setStatus,
      () => {}, // what the card knew stays
    );
    fetchJson("/api/tune/results?kind=probe").then(
      (answer) => setResult((answer.results || []).reduce((last, one) => (!last || one.time > last.time ? one : last), null)),
      () => {},
    );
  };
  // also runs after a short loss of the connection: a busy Klipper keeps its run, and `seen` stays so that a search that
  // ended meanwhile says how (after a restart the console's «Klipper state:» takes the search away)
  useEffect(() => {
    setAsk(null);
    setStopped(false);
    if (busy !== true) setRun(null);
    reload();
  }, [capabilities, guest]);
  useBusyEnded(busy, reload);
  useEffect(() => {
    if (!present) return undefined;
    return printerSnapshot.subscribe((snapshot) => {
      setManual(Boolean(snapshot.raw && snapshot.raw.manual_probe && snapshot.raw.manual_probe.is_active));
      setRun((was) => (was && was.answered && was.after < PROBE_SNAPSHOTS ? { ...was, after: was.after + 1 } : was));
    });
  }, [present]);

  const active = Boolean(run && !run.closed && (!run.answered || run.after < PROBE_SNAPSHOTS || busy || manual));
  const wasActive = useRef(false);
  useEffect(() => {
    if (wasActive.current && !active) reload();
    wasActive.current = active;
  }, [active]);
  const over = Boolean(run && !run.closed && !active);
  useEffect(() => {
    if (!over) return undefined;
    const timer = window.setTimeout(() => setRun((was) => was && { ...was, closed: true }), PROBE_LINES_MS);
    return () => window.clearTimeout(timer);
  }, [over]);

  // the console's lines, all or since this page's run started (a live line has no time of the Raspberry's: its number)
  const lines = (since) => (entries || []).filter((one) => !one.isCommand && (!since || (one.time ? one.time > since.time : one.seq > since.seq))).map((one) => one.msg);
  const mine = run && !run.closed ? lines(run.since).find((line) => /^\s*!!/.test(line)) : null;
  useEffect(() => {
    if (mine) setRun((was) => was && { ...was, error: probeWords(mine) });
  }, [mine]);

  const searches = Boolean(present && kind.search);
  const ownSearch = searches && run && run.step === "touch";
  const search = searches && !guest ? parseTouchRun(lines(ownSearch ? run.since : null)) : null;
  const ended = Boolean(search && (search.done || search.failed));
  const unfinished = Boolean(search && !ended && search.error === null);
  const running = !guest && !stopped && (ownSearch && !run.closed ? !run.error && !ended && (!search || search.error === null) : busy === true && !lockReason && unfinished);
  useEffect(() => {
    if (running) setSeen(true);
  }, [running]);
  // a refused run leaves no search of its own: an older one in the console must not open once `run` is gone
  useEffect(() => {
    if (run && run.error && !search) setSeen(false);
  }, [run && run.error]);

  if (!present) return null;

  const reason = lockReason || (active || manual ? tx("A measurement is running") : busy ? tx("The printer is busy") : null);
  const state = status && kind.state(status, probe);
  const ways = state ? kind.ways.filter((way) => !way.only || probe[way.only]).map((way) => ({ ...way, ...state[way.id] })) : [];
  const calibrated = Boolean(state && (kind.models ? ways.some((way) => way.current) : state.scan.current));
  const current = kind.models ? ways.find((way) => way.current) : null;
  const name = named !== null ? named : current ? current.current : probe.defaultModel;

  const xy = ["x", "y"].every((axis) => (homedAxes || "").includes(axis));
  const zHomed = (homedAxes || "").includes("z");
  const scriptOf = (what, from) => kind.script(what, { xy, z: zHomed, low: !(z >= 10), point: probe.point, model: name, from, chip: probe.chip, stuck: eddyStuck(probe) });
  const tooHot = (what) => hotend >= probe.touchMax && kind.steps(probe).some((one) => one.methods.some((each) => each[0] === what && each[3] === "cold"));

  /** The tap on a button: the question, unless something runs. */
  const tap = async (step, what, from) => {
    if (reason) return toast.notice(reason);
    if (await refusedBusy()) return;
    setAsk({ step, what, from });
  };
  const start = async () => {
    const { step, what, from } = ask;
    setAsk(null);
    if (reason) return toast.notice(reason);
    if (tooHot(what)) return toast.notice(tx("Nozzle below {max} °C (now {n} °C)", { max: probe.touchMax, n: Math.round(hotend) }));
    if (sending.current) return;
    sending.current = true;
    try {
      // the page's newest time may be older than lines it got live: Moonraker says its newest, else the page's
      const [measuring, newest] = await Promise.all([refusedBusy(), fetchJson("/server/gcode_store?count=1").catch(() => null)]);
      if (measuring) return;
      const last = (((newest && newest.result) || {}).gcode_store || []).slice(-1)[0];
      const since = { time: (last && last.time) || (entries || []).reduce((max, one) => Math.max(max, one.time || 0), 0), seq: consoleEchoSeq };
      setStopped(false);
      setSeen(false); // «Try up to» comes from the last search's dialog
      setRun({ step, since, answered: false, after: 0, error: "", closed: false });
      sendLongGcode(scriptOf(what, from).join("\n")).then((sent) =>
        setRun((was) => (was && was.since === since ? { ...was, answered: true, ...(sent.ok ? {} : { error: failureText(probeWords(sent.message)), closed: true }) } : was)),
      );
    } finally {
      sending.current = false;
    }
  };
  const stop = () => {
    onEmergencyStop();
    setStopped(true);
    setSeen(false);
    setDialog(false); // Klipper's own panel, with the restart, is behind it
    setRun(null);
  };
  const save = async () => {
    if (reason) return toast.notice(reason);
    if (await refusedBusy()) return;
    setSeen(false);
    setDialog(false);
    onSaveConfig();
  };
  const use = async (way, model) => {
    if (reason) return toast.notice(reason);
    if (await refusedBusy()) return;
    if (await runGcode(way.load + model)) reload();
  };

  const question = ask && PROBE_QUESTIONS[ask.what](eddyStuck(probe));
  const script = ask ? scriptOf(ask.what, ask.from) : [];
  const homes = script.some((line) => line.startsWith("G28") || line === "CARTOGRAPHER_TOUCH_HOME");
  // a new model starts with its Z offset at the start: the one saved for this name is gone
  const replaces = Boolean(ask && kind.models && ask.step !== "verify" && state && state[ask.step].models.includes(name));
  const searchUp = running || (seen && ended && !stopped);
  const verifyWhat = kind.search && ways.some((way) => way.id === "touch" && way.current) ? "verifyTouch" : "verifyScan";

  const rowOf = (way) =>
    h(
      "div",
      { key: way.id, className: "oui-list__row drv-row", "data-probe-row": way.id },
      h(
        "span",
        { className: "drv-row__main" },
        h("span", { className: "drv-row__name" }, way.name()),
        h("span", { className: "oui-caption" }, way.current ? way.sub(way.values, probe) : way.models.length ? tx("No model in use: choose one.") : tx("Never calibrated")),
      ),
      !guest && (way.models.length > 1 || (way.models.length > 0 && !way.current))
        ? h(DropdownSelect, {
            className: "probe-model",
            value: way.current,
            label: way.name() + ": " + tx("Model"),
            placeholder: tx("Model"),
            note: tx("Until Klipper restarts, then «{name}» again.", { name: probe.defaultModel }),
            disabled: Boolean(reason),
            "data-probe-model": way.id,
            options: way.models.map((one) => ({ id: one, label: one })),
            onChange: (model) => use(way, model),
          })
        : kind.models && way.current && h("span", { className: "oui-badge probe-name__tag" }, way.current),
    );

  return h(
    Card,
    { cardId: "probe", className: "probe-card" },
    h(CardHeader, { title: tx("Probe") }, h("span", { className: "oui-badge" }, kind.title)),
    h("div", { className: "oui-list" }, ways.map(rowOf)),
    result && h(ProbeResult, { result }),
    !guest &&
      state &&
      h(
        "div",
        { className: "oui-btn-row phase-actions" },
        h("button", { type: "button", className: cx("oui-btn", !calibrated && "oui-btn--primary"), disabled: Boolean(reason), "data-probe-open": "1", onClick: askFree(() => setDialog(true)) }, tx("Calibrate")),
        calibrated && h("button", { type: "button", className: "oui-btn", disabled: Boolean(reason), "data-probe-verify": "1", onClick: () => tap("verify", verifyWhat) }, tx("Verify")),
      ),
    run && run.error && !dialog && h("div", { className: "set-field__error probe-error", "data-probe-error": "1" }, run.error),
    !guest && reason && h("div", { className: "oui-caption probe-lock", "data-probe-lock": "1" }, reason),
    // on the body: a folded card would hide them
    !guest &&
      createPortal(
        h(
          React.Fragment,
          null,
          h(
            Presence,
            null,
            dialog &&
              state &&
              h(ProbeCalibrate, {
                kind,
                steps: kind.steps(probe),
                state,
                run,
                running: active ? run && run.step : null,
                reason,
                hotend,
                touchMax: probe.touchMax,
                defaultModel: probe.defaultModel,
                name,
                onName: setNamed,
                stopText: (active || busy === true) && !manual && !lockReason ? tx("Stay near the printer.") : null,
                onStart: tap,
                onSave: save,
                onStop: stop,
                onClose: () => setDialog(false),
              }),
          ),
          h(Presence, null, searchUp && h(ProbeSearch, { search, running, reason, onStop: stop, onClose: () => setSeen(false), onSave: save, onMore: (from) => tap("touch", "touch", from) })),
          h(ConfirmDialog, {
            open: Boolean(ask),
            icon: h(Icons.Wave),
            title: question ? question[0] : "",
            message: question ? [question[1], ask.what === "scanPaper" && !zHomed && !script.includes("G28") && tx("The nozzle starts from the height it has now: bring it near the bed by hand first."), homes && tx("The printer homes first."), replaces && tx("The Z offset saved in this model starts again: check the first layer.")].filter(Boolean).join(" ") : "",
            confirmLabel: ask && ask.step === "verify" ? tx("Verify") : tx("Start"),
            onConfirm: start,
            onCancel: () => setAsk(null),
          }),
        ),
        document.body,
      ),
  );
}
