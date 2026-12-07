/* ============================================================================
   44c · PHASE CORRECTION CARD (1.177.0)
   The klipper-phase-correction plugin's state (its `phase_correction` status object) and the switch that turns the
   correction on or off. Read once when the card opens and again when the printer's capabilities are read anew (Klipper
   restarted); never polled. The measurement and the other tools come with later releases.
   ========================================================================== */

/** The plugin's status object, or null while not read or when it does not answer. `again` changes when Klipper restarts. */
function usePhaseCorrection(active, again) {
  const [status, setStatus] = useState(null);
  const [read, setRead] = useState(false); // a read has ended: a null status then means the plugin did not answer
  const reload = () =>
    moonraker
      .queryObjects("phase_correction")
      .then((all) => all.phase_correction || null)
      .catch(() => null)
      .then((found) => {
        setStatus(found);
        setRead(true);
      });
  useEffect(() => {
    if (active) reload();
  }, [active, again]);
  return { status, reload, read };
}

const phaseMotorName = (stepper) => String(stepper).replace(/^stepper_/, "").toUpperCase();

function PhaseCorrectionCard({ capabilities, lockReason }) {
  const present = Boolean(capabilities && capabilities.phaseCorrection);
  const { status, reload, read } = usePhaseCorrection(present, capabilities);
  const guest = useAccessRole() === "guest";
  const [asking, setAsking] = useState(false);
  if (!present) return null;
  const motors = status ? Object.keys(status.active || {}) : [];
  const on = motors.filter((name) => status.active[name]).length;
  const problems = (status && status.profile_problems) || {};
  const turnOn = status && !status.enabled;
  const reason = lockReason || (status && status.progress ? tx("A measurement is running") : null);
  const send = () => {
    setAsking(false);
    if (reason) return toast.notice(reason);
    fireGcode(turnOn ? "PHASE_CORRECTION_ENABLE" : "PHASE_CORRECTION_DISABLE");
    window.setTimeout(reload, 1000);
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
    status &&
      h(
        "div",
        { className: "oui-btn-row phase-actions" },
        status.saved && !guest && h("button", { type: "button", className: cx("oui-btn", turnOn && "oui-btn--primary"), disabled: Boolean(reason), "data-phase-switch": "1", onClick: () => setAsking(true) }, turnOn ? tx("Turn on") : tx("Turn off")),
        h(PluginPageButton, { id: "phase_correction", label: tx("Phase correction panel") }),
      ),
    status && status.saved && !guest && reason && h("div", { className: "oui-caption", "data-phase-lock": "1" }, reason),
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
