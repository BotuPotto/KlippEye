/* ============================================================================
   62c · MOONRAKER AND RASPBERRY WARNINGS (1.198.0)
   Moonraker reports its own problems in /server/info: `warnings` (an unknown option, a section that points to a plugin
   no longer there) and `failed_components`. The Raspberry's firmware reports under-voltage, a capped speed and heat in
   `throttled_state` (/machine/proc_stats, and `notify_cpu_throttled` when it changes, see app/46-console.js). Nothing
   showed them. /server/info is the same answer `moonrakerComponents` already asks for (app/12-api.js), read again when
   Klipper comes back; proc_stats is read once at the start and with the System page. Never polled by this file.
   The System page lists them; a Moonraker warning or a problem happening now puts the dot on the System tab.
   Moonraker's own texts are shown as it writes them (English).
   ========================================================================== */
let hostWarnings = { moonraker: [], failed: [], missing: [], throttled: 0 };
const hostWarningListeners = new Set();
const setHostWarnings = (change) => {
  hostWarnings = { ...hostWarnings, ...change };
  hostWarningListeners.forEach((listener) => listener());
};

/** Called with /server/info's `result`. */
function noteServerInfo(result) {
  const strings = (list) => (Array.isArray(list) ? list.filter((item) => typeof item === "string" && item.trim()) : []);
  setHostWarnings({
    moonraker: strings(result && result.warnings).map((text) => text.replace(/<br\s*\/?>/gi, "\n")), // Moonraker writes its line breaks so
    failed: strings(result && result.failed_components),
    // Moonraker empties the list while Klipper is away and fills it once it is ready
    missing: result && result.klippy_state === "ready" ? strings(result.missing_klippy_requirements) : [],
  });
}

/** Called with a `throttled_state` ({ bits, flags }), null away from a Raspberry. */
function noteThrottled(state) {
  const bits = state && Number.isInteger(state.bits) ? state.bits : 0;
  if (bits !== hostWarnings.throttled) setHostWarnings({ throttled: bits });
}

const useHostWarnings = () => useSyncExternalStore((listener) => (hostWarningListeners.add(listener), () => hostWarningListeners.delete(listener)), () => hostWarnings);

onKlipperReady(() => moonrakerComponents()); // after the forgetting listener of app/30-klipper-state.js: Moonraker may have restarted
// 1.201.21: Moonraker says «ready» a few round trips to Klipper before it fills missing_klippy_requirements: read once more.
const REQUIREMENTS_LATE_MS = 3000;
let requirementsTimer = 0;
onKlipperReady(() => {
  clearTimeout(requirementsTimer);
  // not through moonrakerComponents: a second read that fails must not lose the component list
  requirementsTimer = setTimeout(() => fetchResult("/server/info").then((info) => info && noteServerInfo(info)), REQUIREMENTS_LATE_MS);
});

/** Mounted once by the application. */
function useHostWarningsWatch() {
  useEffect(() => {
    moonrakerComponents();
    fetchResult("/machine/proc_stats").then((proc) => proc && noteThrottled(proc.throttled_state));
  }, []);
}

// 1.201.21: the sections printing needs and printer.cfg lacks (Moonraker's missing_klippy_requirements)
const MISSING_TEXTS = {
  pause_resume: () => tx("printer.cfg has no [pause_resume]: Pause, Resume and Cancel do not work."),
  virtual_sdcard: () => tx("printer.cfg has no [virtual_sdcard]: files cannot be printed."),
  display_status: () => tx("printer.cfg has no [display_status]: the slicer's progress and messages do not arrive."),
};

// The firmware's bits (Moonraker's proc_stats): 0-3 happening now, 16-19 happened since the Raspberry started.
const THROTTLE_TEXTS = [
  [0, () => tx("Under-voltage now: the Raspberry's power supply is too weak.")],
  [1, () => tx("The Raspberry's processor speed is capped now.")],
  [2, () => tx("The Raspberry is throttled now.")],
  [3, () => tx("The Raspberry is hot and limits its speed now.")],
  [16, () => tx("There was an under-voltage since the Raspberry started: the power supply is too weak.")],
  [17, () => tx("The processor speed was capped since the Raspberry started.")],
  [18, () => tx("The Raspberry was throttled since it started.")],
  [19, () => tx("The Raspberry got hot and limited its speed since it started.")],
];

/** The rows to show: [{ id, text, meta, now }]; `now` puts the dot on the System tab. */
function hostWarningRows(state) {
  const rows = state.moonraker.map((text, index) => ({ id: "moonraker-" + index, text, meta: "Moonraker", now: true }));
  state.failed.forEach((name) => rows.push({ id: "failed-" + name, text: tx("Moonraker could not load the component «{name}».", { name }), meta: "Moonraker", now: true }));
  state.missing.forEach((name) => MISSING_TEXTS[name] && rows.push({ id: "missing-" + name, text: MISSING_TEXTS[name](), meta: "printer.cfg", now: true }));
  THROTTLE_TEXTS.forEach(([bit, text]) => {
    if (!(state.throttled & (1 << bit))) return;
    const power = bit === 0 || (bit === 16 && !(state.throttled & 1)); // the hint once, on the first under-voltage row
    rows.push({ id: "throttled-" + bit, text: text(), meta: power ? tx("Use a stronger power supply or a shorter, thicker cable.") : "", now: bit < 16 });
  });
  return rows;
}

/** On the System page; absent when there is nothing to say. */
function HostWarnings() {
  const rows = hostWarningRows(useHostWarnings());
  if (!rows.length) return null;
  return h(
    Card,
    { "data-host-warnings": "1" },
    h(CardHeader, { title: tx("Warnings from Moonraker and the Raspberry") }),
    h(
      "div",
      { className: "oui-list" },
      rows.map((row) =>
        h(
          "div",
          { key: row.id, className: "oui-row", "data-host-warning": row.id },
          h("span", { className: "oui-row__icon cfg-warn__icon" }, h(Icons.Warning, { size: 20 })),
          h("span", { className: "oui-row__text" }, h("span", { className: "oui-row__name host-warning__text" }, row.text), row.meta && h("span", { className: "oui-row__meta" }, row.meta)),
        ),
      ),
    ),
  );
}
