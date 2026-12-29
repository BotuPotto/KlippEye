/* ============================================================================
   43b · PID CALIBRATION (1.169.0)
   «Calibrate PID» in the temperature window of a heater whose control is "pid": heats to a target (after a
   confirmation), shows the live temperature while Klipper cycles around it, reads the three values from Klipper's
   answer in the console and offers «Save to config» (the header's SAVE_CONFIG confirmation).
   ========================================================================== */

const PID_HEATER = { hotend: "extruder", bed: "heater_bed" }; // Klipper's names
const PID_FALLBACK_TARGET = { hotend: 200, bed: 60 };
const PID_RESULT = /pid_Kp=([\d.]+)\s+pid_Ki=([\d.]+)\s+pid_Kd=([\d.]+)/;
const PID_SILENT_MS = 8000; // Klipper answered but no result line came

/**
 * Whether Klipper tunes this heater by PID (configfile.settings.<heater>.control == "pid"), read when the temperature
 * window opens. A guest, a Klipper that does not answer or a heater with no such key: false, never an error.
 */
function usePidSupported(kind, active) {
  const guest = useAccessRole() === "guest";
  const [supported, setSupported] = useState(false);
  useEffect(() => {
    setSupported(false);
    if (!active || guest) return undefined;
    let cancelled = false;
    moonraker
      .configfile("settings")
      .then((file) => {
        const section = (file.settings || {})[PID_HEATER[kind]];
        if (!cancelled) setSupported(Boolean(section) && section.control === "pid");
      })
      .catch(noop);
    return () => {
      cancelled = true;
    };
  }, [kind, active, guest]);
  return supported;
}

/**
 * The state of the calibration: phase null | "ask" | "running" | "done" | "error". `printing` closes the window that waits
 * for «Start» (a print began meanwhile); `onSaveConfig` is useSaveConfig().open; `onEmergencyStop` is klipper.emergencyStop
 * (PID_CALIBRATE holds Klipper's G-code queue, so only an emergency stop can end it early).
 */
function usePidCalibration({ printing, onSaveConfig, onEmergencyStop }) {
  const { settings } = useSettings();
  const [state, setState] = useState({ open: false, kind: "hotend", phase: null, target: "", values: null, error: "" });
  const [askStart, setAskStart] = useState(false);
  const [askStop, setAskStop] = useState(false);
  const live = useRef({ phase: null, since: 0, clock: 0, run: 0 });
  live.current.phase = state.phase;
  const patch = (changes) => setState((now) => ({ ...now, ...changes }));

  /** `current`: the heater's present target, used when there is no material to start from. */
  const begin = (kind, current) => {
    if (live.current.phase === "running") return patch({ open: true }); // a run is on: show it, never start over
    const first = (settings.materials || [])[0];
    const known = (first && first[kind]) || (current > 0 && current) || PID_FALLBACK_TARGET[kind];
    setState({ open: true, kind, phase: "ask", target: String(known), values: null, error: "" });
  };
  const close = () => {
    setAskStart(false);
    setState((now) => (now.phase === "running" ? { ...now, open: false } : { ...now, open: false, phase: null }));
  };
  const fail = (message) => live.current.phase === "running" && (live.current.run++, patch({ open: true, phase: "error", error: message }));

  // The newest console time, so a run knows which lines are its own; then Klipper's result or its «!!» line.
  useEffect(
    () =>
      onConsoleStore((store) => {
        const mine = live.current;
        if (mine.phase === "running") {
          const found = store.map((item) => (item.time || 0) > mine.since && PID_RESULT.exec(item.message || "")).find(Boolean);
          const error = consoleErrorSince(store, mine.since);
          if (found) patch({ open: true, phase: "done", values: { kp: found[1], ki: found[2], kd: found[3] } });
          else if (error) fail(error.message);
        }
        for (const item of store) mine.clock = Math.max(mine.clock, item.time || 0);
      }),
    [],
  );

  // A print that starts while the window waits for «Start» cancels it.
  useEffect(() => {
    if (printing && state.open && state.phase === "ask") close();
  }, [printing]);

  const start = async () => {
    setAskStart(false);
    if (printing || live.current.phase !== "ask") return;
    const mine = live.current;
    const run = ++mine.run;
    mine.since = mine.clock;
    patch({ phase: "running" });
    const target = parseDecimal(state.target) || 0;
    const sent = await sendLongGcode("PID_CALIBRATE HEATER=" + PID_HEATER[state.kind] + " TARGET=" + target);
    if (run !== mine.run) return; // stopped, or finished by the console already
    if (!sent.ok) fail(sent.message);
    else if (sent.finished) setTimeout(() => run === mine.run && fail(tx("Klipper did not report the result. Look at the console.")), PID_SILENT_MS);
  };
  const stop = () => {
    setAskStop(false);
    live.current.run++;
    onEmergencyStop();
    setState((now) => ({ ...now, open: false, phase: null }));
  };
  const save = () => {
    close();
    onSaveConfig();
  };

  return { ...state, askStart, askStop, begin, close, setTarget: (target) => patch({ target }), ask: () => setAskStart(true), cancelAsk: () => setAskStart(false), start, askToStop: () => setAskStop(true), cancelStop: () => setAskStop(false), stop, save };
}

/** The window, the start question and the stop question. `heater` is the live { cur, target } of the heater. */
function PidDialogs({ pid, heater }) {
  const spec = HEATERS[pid.kind];
  const running = pid.phase === "running";
  const target = parseDecimal(pid.target) || 0;
  return h(
    React.Fragment,
    null,
    h(
      Presence,
      null,
      pid.open &&
        h(
          Layer,
          { className: "modal", "data-pid-dialog": "", label: tx("Calibrate PID") + " · " + spec.label.toLowerCase(), onClose: () => pid.close() },
          h(
            "div",
            { className: "modal-card", onClick: (e) => e.stopPropagation() },
            h(
              "div",
              { className: "flex items-center justify-between mb-5" },
              h("span", { className: "dialog-title" }, tx("Calibrate PID") + " · " + spec.label.toLowerCase()),
              h("button", { className: "dialog-close", onClick: pid.close, "aria-label": tx("Close") }, "✕"),
            ),
            pid.phase === "ask" &&
              h(
                React.Fragment,
                null,
                h("p", { className: "dialog-text mb-4" }, tx("Klipper heats to the target and holds it for a few minutes while it measures. Stay near the printer.")),
                pid.kind === "hotend" && h("p", { className: "dialog-text mb-4", "data-pid-fan": "" }, tx("The test runs with the part fan as it is now. Set the fan the way you print before you start.")),
                h(
                  "div",
                  { className: "mb-6" },
                  h("label", { className: "oui-label mb-2 block", htmlFor: "pid-target" }, tx("Target temperature")),
                  h(
                    "div",
                    { className: "flex items-center gap-3" },
                    h("input", { id: "pid-target", type: "number", inputMode: "decimal", "data-pid-target": "", value: pid.target, onChange: (e) => pid.setTarget(e.target.value), className: "oui-field oui-field--num modal-input" }),
                    h("span", { className: "dialog-unit" }, "°C"),
                  ),
                ),
                h(
                  "div",
                  { className: "oui-btn-row" },
                  h("button", { className: "oui-btn", onClick: pid.close }, tx("Cancel")),
                  h("button", { className: "oui-btn oui-btn--primary", "data-pid-start": "", disabled: target <= 0, onClick: pid.ask }, tx("Start")),
                ),
              ),
            running &&
              h(
                React.Fragment,
                null,
                h("div", { className: "oui-value mb-2", "data-pid-live": "" }, formatNumber(heater.cur, 1), "° / ", formatNumber(target), "°"),
                h("p", { className: "dialog-text mb-6" }, tx("Calibrating. It takes a few minutes. Closing this window does not stop it.")),
                h("div", { className: "oui-btn-row" }, h("button", { className: "oui-btn oui-btn--danger", "data-pid-stop": "", onClick: pid.askToStop }, tx("Stop"))),
              ),
            pid.phase === "done" &&
              h(
                React.Fragment,
                null,
                h(
                  "div",
                  { className: "oui-list mb-4 pid-result", "data-pid-result": "" },
                  [["Kp", pid.values.kp], ["Ki", pid.values.ki], ["Kd", pid.values.kd]].map(([name, value]) =>
                    h("div", { key: name, className: "oui-list__row" }, h("span", null, name), h("span", { className: "oui-value" }, value)),
                  ),
                ),
                h("p", { className: "dialog-text mb-6" }, tx("Klipper uses these values until it restarts. Save to config writes them to printer.cfg and restarts Klipper.")),
                h(
                  "div",
                  { className: "oui-btn-row" },
                  h("button", { className: "oui-btn", onClick: pid.close }, tx("Close")),
                  h("button", { className: "oui-btn oui-btn--primary", "data-pid-save": "", onClick: pid.save }, tx("Save to config")),
                ),
              ),
            pid.phase === "error" &&
              h(
                React.Fragment,
                null,
                h("div", { className: "oui-tile oui-tile--danger oui-notice mb-6", "data-pid-error": "" }, tx("Calibration failed: ") + pid.error),
                h("div", { className: "oui-btn-row" }, h("button", { className: "oui-btn", onClick: pid.close }, tx("Close"))),
              ),
          ),
        ),
    ),
    h(ConfirmDialog, {
      open: pid.askStart,
      icon: h(Icons.Power),
      title: tx("Calibrate PID"),
      subtitle: spec.label,
      message: capitalize(tx("The {heater} will heat to {target}°C and stay there for a few minutes. Start?", { heater: spec.label.toLowerCase(), target: formatNumber(target) })), // many languages begin with the heater
      confirmLabel: tx("Start"),
      onConfirm: pid.start,
      onCancel: pid.cancelAsk,
    }),
    h(ConfirmDialog, {
      open: pid.askStop,
      tone: "danger",
      icon: h(Icons.Power),
      title: tx("Stop the calibration?"),
      subtitle: spec.label,
      message: tx("Klipper shuts down at once and the heaters turn off. The printer needs a firmware restart afterwards."),
      confirmLabel: tx("Stop"),
      onConfirm: pid.stop,
      onCancel: pid.cancelStop,
    }),
  );
}
