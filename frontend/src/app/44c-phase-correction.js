/* ============================================================================
   44c · PHASE CORRECTION CARD (1.177.0)
   The klipper-phase-correction plugin's state (its `phase_correction` status object) and the switch that turns the
   correction on or off. Read once when the card opens and again when the printer's capabilities are read anew (Klipper
   restarted) or when the 1 s printer read says it changed (1.185.0: `phaseLive`, no timer of its own). 1.178.0: Calibrate and Verify with their
   settings, the progress strip and the stop. 1.179.0: the reports (44d-phase-reports.js). The other tools come with later releases.
   ========================================================================== */

/** The plugin's status object, or null while not read or when it does not answer. `again` changes when Klipper restarts. */
function usePhaseCorrection(active, again) {
  const [status, setStatus] = useState(null);
  const [read, setRead] = useState(false); // a read has ended: a null status then means the plugin did not answer
  const reload = () =>
    moonraker
      .queryObjects("phase_correction")
      .then((all) => all.phase_correction || null)
      .catch(() => undefined) // 1.184.1: a failed read mid-run keeps what the card knew (the Stop button stays)
      .then((found) => {
        setStatus((was) => (found === undefined ? was : found));
        setRead(true);
      });
  useEffect(() => {
    if (active) reload();
  }, [active, again]);
  return { status, reload, read };
}


const BUSY_MIN_MS = 5000; // a shorter busy spell is a jog or a homing, not a measurement
const BUSY_RETRY_MS = [10000, 30000]; // the numbers can come after Klipper is ready: look again, while `again` says a result is awaited

/** 1.185.0: `callback` once each time `busy` goes from true to false after at least BUSY_MIN_MS (Klipper ended a command: a measurement's result is there),
 *  and twice more, 10 s and 30 s later, while `again` is true at that moment. */
function useBusyEnded(busy, callback, again) {
  const was = useRef(busy);
  const since = useRef(0);
  const latest = useRef({ callback, again });
  latest.current = { callback, again };
  const timers = useRef([]);
  useEffect(() => {
    if (busy === true && was.current !== true) since.current = Date.now();
    if (was.current === true && busy === false && Date.now() - since.current >= BUSY_MIN_MS) {
      latest.current.callback();
      timers.current.forEach(window.clearTimeout);
      timers.current = BUSY_RETRY_MS.map((ms) => window.setTimeout(() => latest.current.again && latest.current.callback(), ms));
    }
    was.current = busy;
  }, [busy]);
  useEffect(() => () => timers.current.forEach(window.clearTimeout), []);
}


/** 1.184.1: true (and a notice) while Klipper runs a command, a measurement of any tool or device included: `idle_timeout` says Printing, as the bed tools read it.
 *  Read at the tap that opens a measuring dialog and at its confirm, never polled. A read that fails does not block (a print is locked by `lockReason`). */
async function refusedBusy() {
  const status = await moonraker.queryObjects("idle_timeout=state").catch(() => ({}));
  const busy = String((status.idle_timeout || {}).state || "") === "Printing";
  if (busy) toast.notice(tx("A measurement is running"));
  return busy;
}


/** `open(...)` after `refusedBusy()` said no: the tap of a measuring button. */
const askFree = (open) => async (...args) => {
  if (!(await refusedBusy())) open(...args);
};

/* ---- 1.178.0: the G-code of a run. Every setting is an optional parameter of the plugin's command: only what the person
   changed from the printer's default is sent. ---- */
const PHASE_POINTS = { calibrate: 12, verify: 10 }; // the plugin's defaults; it takes 2 to 15
const PHASE_POINTS_MAX = 15;
const PHASE_LOWEST = { calibrate: 20, verify: 10 }; // the plugin's lowest motor speed (mm/s): its calibrate list starts at 20, its verify list at 10
const PHASE_SWEEP = { from: 16, to: 120, step: 2 }; // the plugin's SWEEP=1, in motor mm/s (its limit of 200 speeds is out of reach below the 280 cap)
const PHASE_TOP_CAP = 280; // the highest motor speed the plugin measures (mm/s)
const PHASE_REPEATS = 3;
const phaseNumber = (n) => String(Number(n.toFixed(1))); // 157, not 157.0
const phaseText = (n) => formatNumber(Number(phaseNumber(n))); // the same for the screen: "157,5" in Italian
const phaseFloor = (n) => String(Math.floor(n * 10 + 1e-6) / 10); // the top speed rounds down, never past what the limit allows
const phaseMotors = (status, stepper) => (stepper && stepper !== "all" ? [stepper] : Object.keys((status && status.active) || {}));

/** The default of each field, from the status (the printer's own values; nothing assumed when it does not give one). */
function phaseDefaults(status) {
  const speeds = (status && status.speeds) || {};
  const values = (status && status.settings && status.settings.values) || {};
  return { limit: speeds.max_speed, zHeight: values.z_height, accel: values.accel, chip: values.accel_chip, model: values.model || "table" };
}

/** The highest motor speed: the toolhead limit divided by the motor's `un`, never above the plugin's cap (the lowest for several motors). */
function phaseTop(status, choice) {
  const limit = Number(choice.limit) || phaseDefaults(status).limit;
  const defaults = (status && status.speeds && status.speeds.defaults) || {};
  const tops = phaseMotors(status, choice.stepper).map((name) => limit / ((defaults[name] && defaults[name].un) || 1));
  return Math.min(PHASE_TOP_CAP, ...tops.filter(Number.isFinite)); // no limit known: the plugin's cap
}

/** 1.187.1: with the three speed fields empty and the limit not lowered the plugin picks the speeds itself: its config's list, else its own default list
 *  per motor (both in its status, in motor mm/s), without what the limit forbids; the sweep's default range comes from the motor's electrical period
 *  (20 to 150 Hz every 2.5 Hz). Null when the status does not give them (then the dialog's own list is shown and sent). */
function phasePlain(kind, choice, status) {
  const empty = ["points", "lowest", "highest"].every((name) => choice[name] === undefined || choice[name] === "" || choice[name] === null);
  const limit = phaseDefaults(status).limit;
  if (!empty || !limit || (choice.limit !== undefined && choice.limit !== "" && Number(choice.limit) !== Number(limit))) return null;
  const sweep = kind === "verify" && Boolean(choice.sweep);
  const key = kind === "verify" ? "verify" : "calibration";
  const given = status.speeds[key];
  const defaults = status.speeds.defaults || {};
  const lists = {};
  for (const name of phaseMotors(status, choice.stepper)) {
    const d = defaults[name];
    if (!d) return null;
    const un = d.un || 1;
    if (sweep) {
      if (!d.period_mm) return null;
      const step = 2.5 * d.period_mm;
      const high = Math.min(150 * d.period_mm, limit / un);
      lists[name] = { low: 20 * d.period_mm, high, step, count: Math.floor((high - 20 * d.period_mm) / step + 1e-9) + 1 };
    } else {
      const list = (Array.isArray(given) && given.length ? given : d[key]) || null;
      if (!list) return null;
      lists[name] = list.filter((v) => v * un <= limit + 1e-6);
      if (!lists[name].length) return null;
    }
  }
  return Object.keys(lists).length ? lists : null;
}

/** 1.186.0: the speeds of a run, from the point count, the lowest and the highest motor speed (an empty field is the default).
 *  `sweep` is the fine sweep (a range, every PHASE_SWEEP.step). Throws the reason when they cannot be. */
function phaseRange(kind, choice, status) {
  const sweep = kind === "verify" && Boolean(choice.sweep);
  const plain = phasePlain(kind, choice, status);
  if (plain) {
    const all = Object.values(plain);
    const first = all[0];
    if (sweep) return { sweep, plain, low: first.low, high: first.high, step: first.step, count: first.count, cap: phaseTop(status, choice) };
    const flat = [].concat(...all);
    return { sweep, plain, low: Math.min(...flat), high: Math.max(...flat), count: Math.max(...all.map((list) => list.length)), total: all.reduce((sum, list) => sum + list.length, 0), cap: phaseTop(status, choice) };
  }
  const set = (name) => (choice[name] === undefined || choice[name] === "" || choice[name] === null ? undefined : Number(choice[name]));
  const cap = phaseTop(status, choice);
  const low = set("lowest") === undefined ? (sweep ? PHASE_SWEEP.from : PHASE_LOWEST[kind]) : set("lowest");
  const high = set("highest") === undefined ? (sweep ? Math.min(PHASE_SWEEP.to, cap) : cap) : set("highest");
  const count = sweep ? Math.floor((high - low) / PHASE_SWEEP.step) + 1 : set("points") === undefined ? PHASE_POINTS[kind] : set("points");
  if (!sweep && !(Number.isInteger(count) && count >= 2 && count <= PHASE_POINTS_MAX)) throw new Error(tx("The number of points must be from 2 to {n}.", { n: PHASE_POINTS_MAX }));
  if (high > cap + 1e-9) throw new Error(tx("The highest speed is above what the toolhead limit allows ({top} mm/s).", { top: formatNumber(phaseFloor(cap)) }));
  if (!(low >= 2 && low < high)) throw new Error(tx("The lowest speed must be at least 2 and below {top} mm/s.", { top: phaseText(high) }));
  return { sweep, low, high, count, cap };
}

/** The motor speeds a run measures (what the dialog lists and `SPEEDS=` sends; the sweep's are every 2 mm/s). */
function phaseSpeeds(kind, choice, status) {
  const { sweep, plain, low, high, count, step } = phaseRange(kind, choice, status);
  if (plain && !sweep) return Object.values(plain)[0];
  if (sweep) return Array.from({ length: count }, (_, i) => low + i * (step || PHASE_SWEEP.step));
  return Array.from({ length: count }, (_, i) => Number(i === count - 1 ? phaseFloor(high) : phaseNumber(low * Math.pow(high / low, i / (count - 1)))));
}

/** The lines of speeds the dialog shows: one list, or one per motor when the plugin's own lists differ (same motors, same list: one line). */
const phaseLists = (range, speeds) => {
  const lists = range.plain ? Object.values(range.plain) : [speeds];
  return lists.filter((list, i) => lists.findIndex((other) => other.join() === list.join()) === i);
};

/** `PHASE_CORRECTION_CALIBRATE ...` or `..._VERIFY ...` (with a second line for «Verify afterwards»). Throws the reason when the speeds cannot be. */
function phaseCommand(kind, choice, status) {
  const set = (name) => (choice[name] === undefined || choice[name] === "" || choice[name] === null ? undefined : choice[name]);
  const differs = (name, standard) => set(name) !== undefined && String(set(name)) !== String(standard);
  const defaults = phaseDefaults(status);
  const parts = [];
  if (set("stepper") && choice.stepper !== "all") parts.push("STEPPER=" + choice.stepper);
  const { sweep, plain, low, high, count } = phaseRange(kind, choice, status);
  const lowered = differs("limit", defaults.limit);
  const topNow = phaseTop(status, { stepper: choice.stepper }); // the highest with the printer's own limit
  // a lowered limit must never be exceeded: the list is built here, not left to the plugin
  if (plain) {
    // the plugin's own lists: the bare command, as before
  } else if (sweep) {
    if (low !== PHASE_SWEEP.from || high !== PHASE_SWEEP.to || lowered) parts.push("SWEEP=" + [phaseNumber(low), phaseFloor(high), PHASE_SWEEP.step].join(":"));
  } else if (count !== PHASE_POINTS[kind] || low !== PHASE_LOWEST[kind] || Math.abs(high - topNow) > 1e-9 || lowered) parts.push("SPEEDS=" + phaseSpeeds(kind, choice, status).join(","));
  if (kind === "verify" && differs("repeats", PHASE_REPEATS)) parts.push("REPEATS=" + choice.repeats);
  if (sweep && parts.every((part) => !part.startsWith("SWEEP="))) parts.push("SWEEP=1");
  if (lowered) parts.push("MAX_SPEED=" + choice.limit);
  if (kind === "calibrate") {
    if (differs("zHeight", defaults.zHeight)) parts.push("Z_HEIGHT=" + choice.zHeight);
    if (differs("accel", defaults.accel)) parts.push("ACCEL=" + choice.accel);
    if (differs("chip", defaults.chip)) parts.push("ACCEL_CHIP=" + choice.chip);
    if (differs("model", defaults.model)) parts.push("MODEL=" + choice.model);
  }
  const line = "PHASE_CORRECTION_" + kind.toUpperCase() + (parts.length ? " " + parts.join(" ") : "");
  if (kind === "calibrate" && choice.verifyAfter) return line + "\n" + phaseCommand("verify", { stepper: choice.stepper, limit: choice.limit }, status);
  return line;
}

/** Seconds a run takes, from the plugin's own seconds per speed point; null when it cannot be told. */
function phaseEstimate(kind, choice, status) {
  const per = (status && status.speeds && status.speeds.sec_per_speed) || {};
  const motors = phaseMotors(status, choice.stepper).length;
  const repeats = Number(choice.repeats) || PHASE_REPEATS;
  const verify = (points) => points * motors * (per.verify || 0) * repeats;
  const range = phaseRange(kind, choice, status);
  const count = range.total ? range.total / motors : range.count; // the plugin's own lists can differ per motor
  if (kind === "verify") return per.verify && !choice.sweep ? verify(count) : null; // the sweep has its own repeats
  if (!per.calibration) return null;
  return count * motors * per.calibration + (choice.verifyAfter ? verify(PHASE_POINTS.verify) : 0);
}
window.phaseCommand = phaseCommand; // the browser tests call it from the page
const phaseMinutes = (seconds) => Math.max(1, Math.round(seconds / 60));

const PHASE_WAIT_MS = 90000; // how long after Start the card looks for the run's progress
const phaseMotorName = (stepper) => String(stepper).replace(/^stepper_/, "").toUpperCase();

const phaseStartChoice = (status) => ({ stepper: "all", points: "", lowest: "", highest: "", limit: String(phaseDefaults(status).limit || ""), zHeight: String(phaseDefaults(status).zHeight || ""), accel: String(phaseDefaults(status).accel || ""), chip: phaseDefaults(status).chip || "", model: phaseDefaults(status).model, repeats: String(PHASE_REPEATS), sweep: false, verifyAfter: false });

/** A labelled field of the run dialog. */
const PhaseField = ({ label, hint, children }) => h("div", { className: "set-field" }, h("span", { className: "set-field__label" }, label), children, hint && h("span", { className: "set-field__hint" }, hint));

/** The dialog of one run: `kind` calibrate | verify, `status` the plugin's, `reason` why it cannot start now, `onStart(command)`. */
function PhaseRunDialog({ kind, status, reason, homed, onStart, onCancel }) {
  const [choice, setChoice] = useState(() => phaseStartChoice(status));
  const [asking, setAsking] = useState(false);
  const set = (patch) => setChoice((now) => ({ ...now, ...patch }));
  const calibrate = kind === "calibrate";
  let command = "";
  let problem = "";
  try {
    command = phaseCommand(kind, choice, status);
  } catch (e) {
    problem = e.message;
  }
  const seconds = problem ? null : phaseEstimate(kind, choice, status);
  let range = null;
  let speeds = [];
  try {
    range = phaseRange(kind, choice, status);
    speeds = phaseSpeeds(kind, choice, status);
  } catch (e) {
    range = null; // the problem line says why
  }
  const cap = phaseTop(status, choice);
  const motors = Object.keys(status.active || {});
  const chips = (status.settings && status.settings.accel_chips) || [];
  const number = (name, data, props) => h("input", { type: "number", inputMode: "decimal", className: "oui-field set-field__input", value: choice[name], [data]: "1", onChange: (e) => set({ [name]: e.target.value }), ...props });
  const toggle = (name, label, data) => h("label", { className: "oui-list__row phase-check" }, h("input", { type: "checkbox", className: "oui-check", checked: choice[name], [data]: "1", onChange: (e) => set({ [name]: e.target.checked }) }), h("span", null, label));
  const sweep = !calibrate && choice.sweep;
  const speed = Number(choice.limit) || phaseDefaults(status).limit;
  return h(
    React.Fragment,
    null,
    h(
      Layer,
      { className: "modal", "data-phase-dialog": "1", back: !asking, label: calibrate ? tx("Calibrate the phase correction") : tx("Verify the phase correction"), onClose: () => onCancel() },
        h(
          "div",
          { className: "modal-card", onClick: (e) => e.stopPropagation() },
          h("div", { className: "flex items-center justify-between gap-3 mb-5" }, h("span", { className: "dialog-title" }, calibrate ? tx("Calibrate the phase correction") : tx("Verify the phase correction")), h("button", { className: "dialog-close", onClick: onCancel, "aria-label": tx("Close") }, h(Icons.Close, { size: 16 }))),
          h(
            "div",
            { className: "phase-form" },
            h(PhaseField, { label: tx("Motor") }, h(DropdownSelect, { value: choice.stepper, onChange: (stepper) => set({ stepper }), label: tx("Motor"), options: [{ id: "all", label: tx("All motors") }, ...motors.map((name) => ({ id: name, label: phaseMotorName(name) }))] })),
            !calibrate && toggle("sweep", tx("Fine sweep"), "data-phase-sweep"),
            !sweep && h(PhaseField, { label: tx("Number of points"), hint: tx("From 2 to {n}.", { n: PHASE_POINTS_MAX }) }, number("points", "data-phase-points", { min: 2, max: PHASE_POINTS_MAX, step: 1, placeholder: String(range ? range.count : PHASE_POINTS[kind]) })),
            h(PhaseField, { label: tx("Lowest motor speed (mm/s)"), hint: tx("These are motor speeds. A motor runs slower than the toolhead in accelerations and diagonal moves. Below the lowest point the correction keeps the lowest measured values.") }, number("lowest", "data-phase-lowest", { min: 2, placeholder: String(range ? range.low : sweep ? PHASE_SWEEP.from : PHASE_LOWEST[kind]) })),
            h(PhaseField, { label: tx("Highest test speed (mm/s)"), hint: tx("The highest the toolhead limit allows is {n} mm/s.", { n: formatNumber(phaseFloor(cap)) }) }, number("highest", "data-phase-highest", { min: 2, placeholder: String(range ? phaseFloor(range.high) : phaseFloor(cap)) })),
            range && h("div", { className: "oui-caption oui-num", "data-phase-speeds": "1" }, sweep ? tx("From {from} to {to} mm/s, every {step} mm/s, {n} speeds", { from: phaseText(range.low), to: phaseText(range.high), step: phaseText(range.step || PHASE_SWEEP.step), n: range.count }) : phaseLists(range, speeds).map((list) => tx("Speeds: {list} mm/s", { list: list.map(phaseText).join(" · ") })).join("\n")),
            h(PhaseField, { label: tx("Toolhead speed limit (mm/s)") }, number("limit", "data-phase-limit", { min: 1 })),
            !calibrate && h(PhaseField, { label: tx("Repeats") }, number("repeats", "data-phase-repeats", { min: 2, max: 10 })),
            calibrate && h(PhaseField, { label: tx("Z height (mm)") }, number("zHeight", "data-phase-z", { min: 0 })),
            calibrate && h(PhaseField, { label: tx("Acceleration (mm/s²)") }, number("accel", "data-phase-accel", { min: 1 })),
            calibrate && chips.length >= 2 && h(PhaseField, { label: tx("Accelerometer") }, h(DropdownSelect, { value: choice.chip, onChange: (chip) => set({ chip }), label: tx("Accelerometer"), options: chips.map((id) => ({ id, label: id })) })),
            calibrate && h(PhaseField, { label: tx("Model") }, h(DropdownSelect, { value: choice.model, onChange: (model) => set({ model }), label: tx("Model"), options: [{ id: "table", label: tx("Table") }, { id: "static", label: tx("Static") }] })),
            calibrate && toggle("verifyAfter", tx("Verify afterwards"), "data-phase-after"),
          ),
          problem && h("div", { className: "set-field__error", "data-phase-problem": "1" }, problem),
          seconds !== null && h("p", { className: "dialog-text", "data-phase-estimate": "1" }, tx("Estimated time: about {n} min", { n: phaseMinutes(seconds) })),
          reason && h("div", { className: "oui-caption", "data-phase-lock": "1" }, reason),
          h("div", { className: "oui-btn-row" }, h("button", { className: "oui-btn", onClick: onCancel }, tx("Cancel")), h("button", { className: "oui-btn oui-btn--primary", "data-phase-start": "1", disabled: Boolean(reason || problem), onClick: () => setAsking(true) }, tx("Start"))),
        ),
    ),
    h(ConfirmDialog, {
      open: asking,
      icon: h(Icons.Refresh, { size: 22 }),
      title: calibrate ? tx("Start the calibration?") : tx("Start the verification?"),
      subtitle: tx("Phase correction"),
      message: tx("The whole bed must be clear. The toolhead moves at speeds up to {n} mm/s. Stay near the printer.", { n: phaseText(speed) }) + (homed ? "" : " " + tx("The printer homes first.")),
      confirmLabel: tx("Start"),
      onConfirm: () => onStart((homed ? "" : "G28\n") + command),
      onCancel: () => setAsking(false),
    }),
  );
}

/** 1.204.0: the motor drivers card asks for a calibration with this card's own dialog: `calibrate` is a function while it can open. */
const phaseLink = (() => {
  const listeners = new Set();
  const link = {
    calibrate: null,
    set(calibrate) {
      link.calibrate = calibrate;
      listeners.forEach((listener) => listener());
    },
    subscribe: (listener) => (listeners.add(listener), () => listeners.delete(listener)),
    snapshot: () => Boolean(link.calibrate),
  };
  return link;
})();

function PhaseCorrectionCard({ capabilities, lockReason, homedAxes, phaseLive, busy }) {
  const present = Boolean(capabilities && capabilities.phaseCorrection);
  const { status, reload, read } = usePhaseCorrection(present, capabilities);
  const guest = useAccessRole() === "guest";
  const [asking, setAsking] = useState(false);
  const [run, setRun] = useState(null); // "calibrate" | "verify" while the run dialog is open
  const [stopping, setStopping] = useState(false);
  const [waiting, setWaiting] = useState(false); // a run was just sent: look for its progress for a while
  const seen = useRef(null); // the last run the card knew when it first read: only a newer one is news
  const progress = phaseLive && phaseLive.progress;
  const running = Boolean(progress);
  // 1.185.0: the full status (the reports need it) is read again when the live one says the plugin's state or last run changed
  const liveKey = phaseLive ? [phaseLive.enabled, phaseLive.saved, phaseLive.broken, Boolean(progress)].concat(phaseLive.last_run ? [phaseLive.last_run.started, phaseLive.last_run.finished, phaseLive.last_run.ok, phaseLive.last_run.stopped] : []).join("|") : "";
  const keyWas = useRef(liveKey);
  useEffect(() => {
    if (keyWas.current && liveKey !== keyWas.current) reload();
    keyWas.current = liveKey;
  }, [liveKey]);
  useEffect(() => {
    if (running) setWaiting(false);
  }, [running]);
  useEffect(() => {
    if (!waiting) return undefined;
    const timer = window.setTimeout(() => setWaiting(false), PHASE_WAIT_MS); // homing comes first: the plugin may need a while
    return () => window.clearTimeout(timer);
  }, [waiting]);
  const openRef = useRef(null);
  const canCalibrate = Boolean(present && status && !guest);
  useEffect(() => {
    if (!canCalibrate) return undefined;
    phaseLink.set(() => openRef.current("calibrate"));
    return () => phaseLink.set(null);
  }, [canCalibrate]);
  if (!present) return null;
  const motors = status ? Object.keys(status.active || {}) : [];
  const on = motors.filter((name) => status.active[name]).length;
  const problems = (status && status.profile_problems) || {};
  const turnOn = status && !status.enabled;
  const reason = lockReason || (running || waiting ? tx("A measurement is running") : busy ? tx("The printer is busy") : null); // 1.184.1: also between Start and the first progress (homing comes first); 1.185.0: and while Klipper is busy with anything
  const homed = ["x", "y", "z"].every((axis) => (homedAxes || "").includes(axis));
  const lastKey = status && status.last_run ? String(status.last_run.started) : "";
  if (status && seen.current === null) seen.current = lastKey;
  const news = status && status.last_run && lastKey !== seen.current ? status.last_run : null;
  const send = () => {
    setAsking(false);
    if (reason) return toast.notice(reason);
    runGcode(turnOn ? "PHASE_CORRECTION_ENABLE" : "PHASE_CORRECTION_DISABLE");
  };
  const open = async (kind) => {
    if (!(await refusedBusy())) setRun(kind);
  };
  openRef.current = open;
  const start = async (script) => {
    setRun(null);
    if (reason) return toast.notice(reason);
    if (await refusedBusy()) return;
    setWaiting(true); // the answer can time out while Klipper keeps going: the card follows `progress`
    runGcode(script).then((ok) => ok || setWaiting(false));
  };
  const stop = () => {
    setStopping(false);
    fetch("/printer/phase_correction/stop", { method: "POST" })
      .then((response) => response.ok || Promise.reject(new Error("HTTP " + response.status)))
      .catch((problem) => toast.notice(tx("Could not stop the measurement: ") + (problem.message || String(problem)), 6000));
  };
  return h(
    Card,
    { cardId: "phase", className: "phase-card" },
    h(
      CardHeader,
      { title: tx("Phase correction") },
      status && status.saved && h("span", { className: cx("oui-badge", status.enabled && on > 0 && "oui-badge--ok"), "data-phase-badge": "1" }, status.enabled ? tx("On · {on} of {total} motors", { on, total: motors.length }) : tx("Off")),
    ),
    read && !status && h("div", { className: "oui-well phase-empty", "data-phase-silent": "1" }, tx("The phase correction plugin does not answer.")),
    status && status.broken && h("div", { className: "oui-tile oui-tile--danger", "data-phase-broken": "1" }, tx("The plugin reports a fault with the correction."), typeof status.broken === "string" ? " " + status.broken : ""),
    status && !status.saved && h("div", { className: "oui-well phase-empty", "data-phase-uncalibrated": "1" }, tx("Not calibrated yet")),
    progress &&
      h(
        "div",
        { className: "oui-tile phase-run", "data-phase-run": "1" },
        h("span", null, [tx("Point {index} of {total}", { index: progress.index, total: progress.total }), progress.speed != null && phaseText(Number(progress.speed)) + " mm/s", progress.eta > 0 && tx("about {n} min left", { n: phaseMinutes(progress.eta) })].filter(Boolean).join(" · ")),
        !guest && h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-phase-stop": "1", onClick: () => setStopping(true) }, tx("Stop after this point")),
      ),
    waiting && !progress && h("div", { className: "oui-tile", "data-phase-starting": "1" }, tx("Starting...")),
    news && !progress && h("div", { className: cx("oui-tile", !news.ok && !news.stopped && "oui-tile--danger"), "data-phase-result": "1" }, news.stopped ? tx("The measurement was stopped.") : news.ok ? tx("The measurement finished.") : tx("The measurement failed.") + (news.error ? " " + news.error : "")),
    status &&
      status.saved &&
      h(
        "div",
        { className: "oui-list" },
        motors.map((name) =>
          h(
            "div",
            { key: name, className: "oui-list__row phase-motor", "data-phase-motor": name },
            h("span", { className: "phase-motor__name" }, phaseMotorName(name)),
            h("span", { className: cx("oui-caption", status.enabled && !status.active[name] && "phase-motor__off") }, status.active[name] ? tx("On") : status.enabled ? tx("Off") + (problems[name] ? ": " + problems[name].join(", ") : "") : tx("Off")),
          ),
        ),
      ),
    status && h(PhaseReports, { status }),
    status &&
      h(
        "div",
        { className: "oui-btn-row phase-actions" },
        !guest && h("button", { type: "button", className: cx("oui-btn", !status.saved && "oui-btn--primary"), disabled: Boolean(reason), "data-phase-calibrate": "1", onClick: () => open("calibrate") }, tx("Calibrate")),
        status.saved && !guest && h("button", { type: "button", className: "oui-btn", disabled: Boolean(reason), "data-phase-verify": "1", onClick: () => open("verify") }, tx("Verify")),
        status.saved && !guest && h("button", { type: "button", className: cx("oui-btn", turnOn && "oui-btn--primary"), disabled: Boolean(reason), "data-phase-switch": "1", onClick: () => setAsking(true) }, turnOn ? tx("Turn on") : tx("Turn off")),
        h(PluginPageButton, { id: "phase_correction", label: tx("Phase correction panel"), className: "oui-btn" }),
      ),
    status && !guest && reason && h("div", { className: "oui-caption", "data-phase-lock": "1" }, reason),
    // on the body: a folded card would hide it, and the motor drivers card opens it too
    createPortal(h(Presence, null, run && status && h(PhaseRunDialog, { key: run, kind: run, status, reason, homed, onStart: start, onCancel: () => setRun(null) })), document.body),
    h(ConfirmDialog, {
      open: stopping,
      icon: h(Icons.Refresh, { size: 22 }),
      title: tx("Stop the measurement?"),
      subtitle: tx("Phase correction"),
      message: tx("Klipper finishes the point it is on, then the measurement ends."),
      confirmLabel: tx("Stop after this point"),
      onConfirm: stop,
      onCancel: () => setStopping(false),
    }),
    h(ConfirmDialog, {
      open: asking,
      icon: h(Icons.Refresh, { size: 22 }),
      title: turnOn ? tx("Turn on the phase correction?") : tx("Turn off the phase correction?"),
      subtitle: tx("Phase correction"),
      message: turnOn ? tx("The motors follow the profile saved by the last calibration from now on, until you turn it off.") : tx("The motors go back to their normal steps. The saved profile is kept."),
      confirmLabel: turnOn ? tx("Turn on") : tx("Turn off"),
      onConfirm: send,
      onCancel: () => setAsking(false),
    }),
  );
}
