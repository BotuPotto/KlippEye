/* ============================================================================
   40 · PRINTER STATUS
   One poll of the backend's /api/printer snapshot feeds everything the Home tab
   shows live: heater temperatures, toolhead position, which axes are homed and
   the live Z offset.
   ========================================================================== */

/** A heater is drawn "hot" (red) from this temperature, current or target. */
const HOT_THRESHOLD_C = 50;
const isHot = (heater) => heater.cur >= HOT_THRESHOLD_C || heater.target >= HOT_THRESHOLD_C;

const heaterFromSnapshot = (data) => {
  const source = data || {};
  return { cur: source.temperature ?? source.cur ?? null, target: source.target ?? null }; // 1.201.6: null until read: «–», never 0.0°
};

/** Toolhead position [x, y, z] from a snapshot, or null when unavailable. */
function positionFromSnapshot(snapshot) {
  const raw = snapshot.raw || {};
  const toolhead = raw.toolhead || snapshot.toolhead || {};
  const position = toolhead.position || (raw.gcode_move && raw.gcode_move.gcode_position);
  return position ? { x: position[0], y: position[1], z: position[2] } : null;
}

/** The live Z offset (G-code offset on Z, "homing_origin"), or `fallback` when the snapshot has none. */
function zOffsetFromSnapshot(snapshot, fallback) {
  const gcodeMove = (snapshot.raw && snapshot.raw.gcode_move) || {};
  const origin = gcodeMove.homing_origin;
  return Array.isArray(origin) && typeof origin[2] === "number" ? origin[2] : fallback;
}

/** 1.154.0: two reads in a row that fail (the Raspberry is off, or Moonraker is: the backend then answers with an error) put up
 * the strip of the watchdog (app/15-live.js) at once, not after its 15 s; a good read takes it down. */
let printerReadFailures = 0;
function printerRead(good) {
  printerReadFailures = good ? 0 : printerReadFailures + 1;
  const strip = document.getElementById("live-banner");
  if (!good && printerReadFailures >= 2 && !strip) liveBanner("unreachable");
  else if (good && strip && strip.dataset.state === "unreachable") liveBanner(null);
  return printerReadFailures >= 2;
}

function usePrinterStatus() {
  const [status, setStatus] = useState({
    hotend: { cur: null, target: null },
    bed: { cur: null, target: null },
    position: null, // { x, y, z } once the printer has reported one
    homedAxes: undefined, // e.g. "xyz" or "xy" once known
    zOffset: 0, // the live G-code Z offset (baby stepping), mm
    phaseLive: null, // 1.185.0: the phase correction plugin's progress and state from the same read, null without the plugin
    busy: undefined, // 1.185.0: true while Klipper's idle_timeout says Printing; undefined while unknown
    silent: false, // 1.201.6: true while the printer does not answer (the strip is up): the computer's pill says so
  });
  const pollRef = useRef(noop);

  useEffect(() => {
    let cancelled = false;
    const poll = async () => {
      try {
        const snapshot = await backendApi.printer();
        if (cancelled) return;
        if (snapshot.error) throw new Error(snapshot.error); // the backend could not read Moonraker: not a reading, the last one stays
        printerSnapshot.publish(snapshot);
        const toolhead = (snapshot.raw && snapshot.raw.toolhead) || snapshot.toolhead || {};
        const position = positionFromSnapshot(snapshot);
        setStatus((previous) => ({
          hotend: heaterFromSnapshot(snapshot.extruder),
          bed: heaterFromSnapshot(snapshot.heater_bed),
          position: position || previous.position,
          homedAxes: typeof toolhead.homed_axes === "string" ? toolhead.homed_axes.toLowerCase() : previous.homedAxes,
          zOffset: zOffsetFromSnapshot(snapshot, previous.zOffset),
          phaseLive: (snapshot.raw && snapshot.raw.phase_correction) || null, // 1.185.0: the phase card follows it
          busy: snapshot.raw && snapshot.raw.idle_timeout ? snapshot.raw.idle_timeout.state === "Printing" : previous.busy, // Klipper runs a command: a measurement, a print
          silent: false,
        }));
        printerRead(true);
      } catch (e) {
        // the same object while it stays silent: no redraw
        if (!cancelled && printerRead(false)) setStatus((previous) => (previous.silent ? previous : { ...previous, silent: true }));
      }
    };
    pollRef.current = poll;
    const stopPolling = startPolling(poll, POLL_MS.printerStatus);
    return () => {
      cancelled = true;
      stopPolling();
    };
  }, []);

  // `refresh()` asks again right away, e.g. after a command whose effect the screen should show at once.
  return { ...status, refresh: () => pollRef.current() };
}
