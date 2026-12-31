/* ============================================================================
   45 · PRINT PROGRESS
   Polls Klipper for the running job and shows file, progress, elapsed and
   remaining time, layer, thumbnail and the PAUSA / CANCELLA STAMPA buttons.
   The card only appears while a job is running or paused.
   1.30 (roadmap 6b part 1): when it ends (clock time), live speed
   and volumetric flow, and under «More details» the estimates one by one (file,
   filament, slicer), filament used, height, speed and flow factors; «Exclude an
   object» (Klipper's exclude_object) with a map of the objects on the bed.
   ========================================================================== */

const CONTROL_LOCK_MS = 1500;
const CANCEL_TOAST_MS = 3000;
const HOLD_CANCEL_MS = 1300; // how long Cancel print is held

/** The one duration text: "45 s", "21 min", "1 h 05 min", "2 d 3 h" from 48 h on; "--:--" when unknown. */
function formatDuration(seconds) {
  if (seconds === null || seconds === undefined || isNaN(seconds) || seconds <= 0) return "--:--";
  const total = Math.max(1, Math.round(seconds));
  if (total < 60) return total + " " + tx("s");
  const minutes = Math.floor(total / 60);
  if (total < 3600) return minutes + " " + tx("min");
  if (total >= 172800) return Math.floor(total / 86400) + " " + tx("d") + " " + Math.floor((total % 86400) / 3600) + " " + tx("h");
  return Math.floor(total / 3600) + " " + tx("h") + " " + String(minutes % 60).padStart(2, "0") + " " + tx("min");
}

/** 1.201.6: a figure's text with its numbers big and the rest (units, «tomorrow», AM) in <small>. A unit stays on its
 * number's line, so a long figure wraps between its parts instead of being cut. */
function figureParts(text) {
  const parts = String(text).replace(/(\d) (?=\D)/g, "$1\u00a0").split(/(\d+(?:[.,:/]\d+)*)/);
  if (parts.length < 2) return text; // «--:--», «–»
  return parts.map((part, i) => (i % 2 || !part ? part : h("small", { key: i }, part)));
}

/** How much of the print is done, 0-1 (1.201.5, Moonraker's own formula): the file position between the first and the last
 * byte of G-code, so the slicer's header and pictures do not count; without those bytes Klipper's own progress.
 * `shown` (display_status) is only for when virtual_sdcard gives nothing.
 * Written twice: print_fraction in backend/printers_peek.py. */
function printFraction(sdcard, meta, shown) {
  const sd = sdcard || {};
  const start = meta ? meta.gcode_start_byte : null;
  const end = meta ? meta.gcode_end_byte : null;
  let value = sd.progress || 0;
  if (!sd.progress && shown) value = shown;
  else if (Number.isFinite(start) && Number.isFinite(end) && end > start && Number.isFinite(sd.file_position)) value = (sd.file_position - start) / (end - start);
  return clamp(value || 0, 0, 1);
}

/** The remaining time by each method, in seconds (null when it does not apply): file (progress), filament, slicer. */
/** A time estimate worth showing (positive and finite), else null. */
const usableEstimate = (value) => (value > 0 && isFinite(value) ? value : null);

function remainingEstimates(printDuration, progress, filamentUsed, meta) {
  const usable = usableEstimate;
  const out = { file: null, filament: null, slicer: null };
  if (progress >= 1) return out; // 1.201.14: the file is read (the end macro runs): nothing says how long is left
  if (progress > 0.02 && printDuration > 30) out.file = usable((printDuration / progress) * (1 - progress));
  if (meta && meta.filament_total && filamentUsed > 0 && meta.filament_total > filamentUsed) out.filament = usable((printDuration / filamentUsed) * (meta.filament_total - filamentUsed));
  if (meta && meta.estimated_time) out.slicer = usable(meta.estimated_time - printDuration);
  return out;
}

/**
 * Remaining time in seconds, as the average of the available estimates
 * (progress-based, filament-based, slicer estimate); null when none applies. The slicer's counts less as the print goes
 * on (weight 1 - progress, 1.201.9): near the end it keeps all the slicer's error, the other two go to zero with the print.
 * Written twice: remaining_seconds in backend/printers_peek.py.
 */
function estimateRemainingSeconds(printDuration, progress, filamentUsed, meta) {
  const parts = remainingEstimates(printDuration, progress, filamentUsed, meta);
  // never 0: alone, the slicer's estimate is its own figure
  const estimates = [[parts.file, 1], [parts.filament, 1], [parts.slicer, Math.max(0.01, 1 - (progress || 0))]].filter(([value]) => value !== null);
  if (estimates.length > 0) return estimates.reduce((sum, [value, weight]) => sum + value * weight, 0) / estimates.reduce((sum, [, weight]) => sum + weight, 0);
  if (progress > 0 && printDuration > 0) {
    const fallback = (printDuration / progress) * (1 - progress);
    // 1.33.1: this called a helper that only exists inside remainingEstimates: after a finished print (progress 100 %, a
    // duration) every poll stopped here, the status never loaded and the tools waited for it for ever
    if (usableEstimate(fallback)) return fallback;
  }
  return null;
}

/** "12/340", "12/-", "-/340" or "-/-". */
function layerText(printInfo, displayMessage, meta, progress) {
  let current = null;
  let total = null;
  if (printInfo) {
    current = printInfo.current_layer || printInfo.currentLayer || null;
    total = printInfo.total_layer || printInfo.totalLayer || null;
  }
  if (meta && !total) total = meta.layer_count || null;
  if (!current && displayMessage) {
    const match = displayMessage.match(/layer\s*(\d+)\s*\/\s*(\d+)/i);
    if (match) {
      current = parseInt(match[1]);
      if (!total) total = parseInt(match[2]);
    }
  }
  if (!current && total && progress > 0) current = Math.round(total * progress);
  if (current && total) return current + "/" + total;
  if (current) return current + "/-";
  if (total) return "-/" + total;
  return "-/-";
}

/** URL of the largest thumbnail Moonraker extracted from the G-code file `filename` (its path under gcodes), or null.
 * Moonraker gives the thumbnail's path relative to the file's folder; each segment is encoded (`#`, `%`, `?`, spaces). */
function thumbnailUrl(filename, meta) {
  if (!meta || !meta.thumbnails || meta.thumbnails.length === 0) return null;
  const best = meta.thumbnails.slice().sort((a, b) => (b.width || 0) - (a.width || 0))[0];
  if (!best.relative_path) return null;
  const folder = String(filename || "").includes("/") ? filename.split("/").slice(0, -1).join("/") + "/" : "";
  return "/server/files/gcodes/" + encodeRemotePath(folder + best.relative_path);
}

/**
 * The metadata of a file does not change while it is the current one: the last answer is kept until the name changes or a
 * print starts (1.153.0: a file sliced again under the same name has other times, layers and thumbnail).
 */
const printMetadataCache = { filename: "", meta: null, running: false };

async function fetchFileMetadata(filename) {
  if (!filename) return null;
  if (printMetadataCache.filename === filename && printMetadataCache.meta) return printMetadataCache.meta;
  try {
    const response = await fetchFresh("/server/files/metadata?filename=" + encodeURIComponent(filename));
    if (!response.ok) return null;
    const meta = (await response.json()).result || null;
    if (meta) {
      printMetadataCache.filename = filename;
      printMetadataCache.meta = meta;
    }
    return meta;
  } catch (e) {
    return null;
  }
}

const PRINT_STATUS_QUERY =
  "print_stats=state,filename,print_duration,total_duration,filament_used,info&virtual_sdcard=progress,file_position,is_active&display_status=progress,message" +
  "&gcode_move=speed_factor,extrude_factor,speed,gcode_position&motion_report=live_velocity,live_extruder_velocity&exclude_object=objects,excluded_objects,current_object" +
  "&gcode_macro%20SET_PRINT_STATS_INFO" + // 1.209.0: what was asked of the pause at a layer (Klipper answers {} without it)
  "&toolhead=estimated_print_time"; // 1.212.0: with total_duration, when this print started, as that macro counts it

/** Raw print_stats / virtual_sdcard / display_status / file metadata, or null. */
async function fetchPrintObjects() {
  try {
    const response = await fetchFresh("/printer/objects/query?" + PRINT_STATUS_QUERY);
    if (!response.ok) {
      const fallback = await fetchFresh("/printer/objects/query?print_stats");
      if (!fallback.ok) return null;
      const status = ((await fallback.json()).result || {}).status || {};
      return { stats: status.print_stats || {}, sdcard: {}, display: {}, meta: null };
    }
    const status = ((await response.json()).result || {}).status || {};
    const stats = status.print_stats || {};
    const running = stats.state === "printing" || stats.state === "paused";
    if (running && !printMetadataCache.running) printMetadataCache.meta = null;
    printMetadataCache.running = running;
    return {
      stats,
      sdcard: status.virtual_sdcard || {},
      display: status.display_status || {},
      move: status.gcode_move || {},
      motion: status.motion_report || {},
      exclude: status.exclude_object || null,
      layerMacro: status["gcode_macro SET_PRINT_STATS_INFO"],
      clock: (status.toolhead || {}).estimated_print_time,
      meta: stats.filename ? await fetchFileMetadata(stats.filename) : null,
    };
  } catch (e) {
    return null;
  }
}

const IDLE_PRINT_STATUS = {
  loaded: false, // true once Klipper has answered at least once
  printing: false,
  state: "-",
  filename: "-",
  pct: 0,
  time: "--:--",
  remaining: "--:--",
  layer: "-/-",
  thumbnail: null,
  eta: null, // the clock time it should end ("14:32", "tomorrow 02:10")
  speed: null, // { live, requested } mm/s
  flow: null, // mm³/s
  factors: { speed: null, flow: null }, // M220 / M221, %
  estimates: { file: null, filament: null, slicer: null }, // remaining, formatted
  totalTime: "--:--",
  slicerTotal: null,
  filament: null, // { used, total } m, { usedG, totalG } g
  height: null, // { now, total } mm
  objects: [], // exclude_object: [{ name, polygon, center, excluded, current }]
  layerPause: null, // 1.209.0: { next, at } asked of the pause at a layer; null without its macro
  layerNow: null, // the layer Klipper was told (print_stats.info), and of how many
  layerTotal: null,
  tellsLayers: false,
  axisLimits: DEFAULT_AXIS_LIMITS,
};

/** "14:32", or "tomorrow 02:10" / "05/11 02:10" (in the device's format) when it ends another day. */
function formatEndTime(secondsFromNow, now = Date.now()) {
  if (secondsFromNow === null || !isFinite(secondsFromNow)) return null;
  const end = new Date(now + secondsFromNow * 1000);
  const time = end.toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" });
  const today = new Date(now);
  const days = Math.round((new Date(end.getFullYear(), end.getMonth(), end.getDate()) - new Date(today.getFullYear(), today.getMonth(), today.getDate())) / 86400000);
  if (days === 0) return time;
  if (days === 1) return tx("tomorrow {time}", { time });
  return end.toLocaleDateString(LOCALE, { day: "2-digit", month: "2-digit" }) + " " + time;
}

/** The objects of exclude_object, each with whether it is excluded or being printed now. */
function excludeObjects(exclude) {
  if (!exclude || !Array.isArray(exclude.objects)) return [];
  const excluded = new Set(exclude.excluded_objects || []);
  return exclude.objects
    .filter((object) => object && object.name)
    .map((object) => ({
      name: object.name,
      polygon: Array.isArray(object.polygon) ? object.polygon : [],
      center: Array.isArray(object.center) ? object.center : null,
      excluded: excluded.has(object.name),
      current: exclude.current_object === object.name,
    }));
}

/** 1.209.0: what the variables of the macro around SET_PRINT_STATS_INFO ask; another shape counts as nothing asked.
 * 1.212.0: nor does what another print left asked (the macro's own rule, on two times of one answer). */
function layerPauseOf(macro, clock, duration = 0) {
  if (!macro || !Object.keys(macro).length) return null;
  const at = macro.pause_at_layer;
  if (typeof macro.started === "number" && typeof clock === "number" && Math.abs(clock - duration - macro.started) > 5 + 0.02 * duration) return { next: false, at: null };
  return {
    next: Boolean(macro.pause_next_layer) && macro.pause_next_layer.enable === true,
    at: at && at.enable === true && Number.isInteger(at.layer) && at.layer > 0 ? at.layer : null,
  };
}

function usePrintStatus(capabilities) {
  const [status, setStatus] = useState(IDLE_PRINT_STATUS);
  const caps = useRef(capabilities);
  caps.current = capabilities;

  useEffect(() => {
    let cancelled = false;
    const poll = async () => {
      const data = await fetchPrintObjects();
      if (!data || cancelled) return;
      try {
        applyPrintObjects(data);
      } catch (error) {
        // a value nobody expected must not stop the status for good: what is sure is still known
        console.error("print status", error);
        const state = (data.stats && data.stats.state) || "standby";
        const filename = (data.stats && data.stats.filename) || "";
        setStatus((previous) => ({ ...previous, loaded: true, state, printing: (state === "printing" || state === "paused") && !!filename }));
      }
    };
    const applyPrintObjects = (data) => {
      const { stats, sdcard, display, meta, move = {}, motion = {}, exclude, layerMacro, clock } = data;
      const info = stats.info || {};
      const state = stats.state || "standby";
      const filename = stats.filename || sdcard.file_path || "";
      const progress = printFraction(sdcard, meta, display.progress);
      const pct = Math.round(progress * 100);
      const printDuration = stats.print_duration || 0;
      const filamentUsed = stats.filament_used || 0;
      const remaining = estimateRemainingSeconds(printDuration, progress, filamentUsed, meta);
      const parts = remainingEstimates(printDuration, progress, filamentUsed, meta);
      const diameter = (caps.current && caps.current.filamentDiameter) || 1.75;
      const number = (value) => (typeof value === "number" && isFinite(value) ? value : null);
      const speedFactor = number(move.speed_factor);
      const liveSpeed = number(motion.live_velocity);
      const liveExtrude = number(motion.live_extruder_velocity);
      const position = Array.isArray(move.gcode_position) ? move.gcode_position : null;
      setStatus((previous) => ({
        loaded: true,
        printing: (state === "printing" || state === "paused" || !!sdcard.is_active) && !!filename,
        state,
        filename: filename ? filename.split("/").pop() : "-",
        filePath: filename || "", // 1.49: the whole path (the G-code viewer opens it)
        pct,
        time: formatDuration(printDuration),
        remaining: remaining ? formatDuration(remaining) : "--:--",
        layer: layerText(stats.info, display.message, meta, progress),
        thumbnail: meta ? thumbnailUrl(filename, meta) : previous.thumbnail,
        eta: remaining ? formatEndTime(remaining) : null,
        speed: liveSpeed !== null || number(move.speed) !== null ? { live: liveSpeed, requested: number(move.speed) !== null ? (move.speed / 60) * (speedFactor || 1) : null } : null,
        flow: liveExtrude !== null ? Math.max(0, liveExtrude) * Math.PI * (diameter / 2) ** 2 : null,
        factors: { speed: speedFactor !== null ? Math.round(speedFactor * 100) : null, flow: number(move.extrude_factor) !== null ? Math.round(move.extrude_factor * 100) : null },
        estimates: { file: parts.file ? formatDuration(parts.file) : null, filament: parts.filament ? formatDuration(parts.filament) : null, slicer: parts.slicer ? formatDuration(parts.slicer) : null },
        totalTime: formatDuration(stats.total_duration || 0),
        slicerTotal: meta && meta.estimated_time ? formatDuration(meta.estimated_time) : null,
        filament: filamentUsed || (meta && meta.filament_total)
          ? {
              used: filamentUsed / 1000,
              total: meta && meta.filament_total ? meta.filament_total / 1000 : null,
              totalG: (meta && filamentGrams(meta)) || null,
              usedG: meta && filamentGrams(meta) && meta.filament_total ? (filamentGrams(meta) * filamentUsed) / meta.filament_total : null,
            }
          : null,
        height: position ? { now: position[2], total: meta && meta.object_height ? meta.object_height : null } : null,
        objects: excludeObjects(exclude),
        layerPause: layerPauseOf(layerMacro, clock, stats.total_duration),
        layerNow: number(info.current_layer),
        layerTotal: number(info.total_layer) || null,
        tellsLayers: number(info.current_layer) !== null || number(info.total_layer) !== null,
        axisLimits: (caps.current && caps.current.axisLimits) || DEFAULT_AXIS_LIMITS,
      }));
    };
    const stopPolling = startPolling(poll, POLL_MS.printProgress);
    return () => {
      cancelled = true;
      stopPolling();
    };
  }, []);

  return status;
}

/**
 * Why actions that move the machine or query its sensors must wait, or null when they may go ahead.
 * Until Klipper has answered once the printer might be printing, so that counts as busy too.
 */
const printLockReason = (printStatus) => (printStatus.printing ? tx("Not available during a print") : !printStatus.loaded ? tx("Waiting for the printer status") : null);

/**
 * PAUSA/RIPRENDI and CANCELLA STAMPA (with confirmation); each ignores taps for 1.5 s after. 1.201.8: from the tap to Klipper's answer
 * or the print's new state the button says `pausing` / `cancelling` and is disabled (Klipper busy heating answers late).
 */
function usePrintControls(state) {
  const [confirmingCancel, setConfirmingCancel] = useState(false);
  const [pauseSent, setPauseSent] = useState(""); // the word the Pause / Resume button shows while its command is out
  const [cancelSent, setCancelSent] = useState(false);
  const { commands } = usePrinterCapabilities();
  // 1.201.22: Klipper answers «ok» to a command it does not know (no [pause_resume], no macro): say why, send nothing
  const missing = (command) => {
    if (!Object.keys(commands).length || command in commands) return false; // no list yet: it goes out
    toast.notice(MISSING_TEXTS.pause_resume(), 5000);
    return true;
  };
  const printing = state === "printing" || state === "paused";
  useEffect(() => {
    if (!printing) setCancelSent(false);
  }, [printing]);
  const pauseQuiet = useRef(0); // taps before this moment are ignored
  const pauseAsk = useRef(0); // which command the button waits for
  const cancelLocked = useRef(false);
  const lockFor = (ref) => {
    ref.current = true;
    setTimeout(() => (ref.current = false), CONTROL_LOCK_MS);
  };
  const pauseDone = () => {
    pauseAsk.current += 1;
    pauseQuiet.current = Date.now() + CONTROL_LOCK_MS;
    setPauseSent("");
  };
  useEffect(() => {
    if (pauseSent) pauseDone(); // the new state: the command arrived, whether or not Klipper has answered
  }, [state]);

  const togglePause = async () => {
    const command = state === "paused" ? "RESUME" : "PAUSE";
    if (pauseSent || Date.now() < pauseQuiet.current || missing(command)) return;
    const mine = ++pauseAsk.current;
    setPauseSent(state === "paused" ? tx("Resuming…") : tx("Pausing…"));
    await sendOrTell(() => sendGcode(command));
    if (mine === pauseAsk.current) pauseDone(); // any answer frees it, a «still working» one too
  };

  const cancelPrint = async () => {
    setConfirmingCancel(false);
    if (cancelSent || cancelLocked.current || missing("CANCEL_PRINT")) return;
    cancelLocked.current = true;
    setCancelSent(true);
    if (await sendOrTell(() => sendGcode("CANCEL_PRINT"))) toast.notice(tx("CANCEL_PRINT sent"), CANCEL_TOAST_MS);
    setCancelSent(false);
    lockFor(cancelLocked);
  };

  return { pausing: pauseSent, cancelling: cancelSent ? tx("Cancelling…") : "", confirmingCancel, askCancel: () => setConfirmingCancel(true), dismissCancel: () => setConfirmingCancel(false), togglePause, cancelPrint };
}

/* ---------------------------------------------------------------------------
   UI
   ------------------------------------------------------------------------- */
function PrintStat({ label, value }) {
  return h("div", { className: "print-stat" }, h("div", { className: "oui-caption" }, label), h("div", { className: "print-stat__value" }, value));
}

const fmt1 = (value) => formatNumber(Math.round(value * 10) / 10);

/** 1.163.0: the two figures to read from a distance: when the print ends (clock time) and how long is left. */
function PrintBigFigures({ status, className }) {
  const big = (label, value, name) => h("div", { className: "print-big__item", "data-big": name }, h("div", { className: "oui-caption" }, label), h("div", { className: "print-big__value" }, figureParts(value)));
  return h("div", { className: cx("print-big", className), "data-print-big": "1" }, big(tx("Ends at"), status.eta || "--:--", "eta"), big(tx("Time left"), status.remaining, "left"));
}

/** 1.30: the live figures: the speed now, the volumetric flow now (1.163.0: «Ends at» is one of the two big figures). */
function PrintLiveStats({ status, className }) {
  const speed = status.speed && status.speed.live !== null ? Math.round(status.speed.live) + " mm/s" : "–";
  const flow = status.flow !== null ? fmt1(status.flow) + " mm³/s" : "–";
  return h(
    "div",
    { className: cx("print-live", className), "data-print-live": "1" },
    h(PrintStat, { label: tx("Speed"), value: speed }),
    h(PrintStat, { label: tx("Flow"), value: flow }),
  );
}

/** 1.30: everything else, behind «More details»: the estimates one by one, filament, height, the factors. */
function PrintDetails({ status }) {
  const row = (label, value, key) => value !== null && value !== undefined && h("div", { key: key || label, className: "print-details__row" }, h("span", { className: "print-details__label" }, label), h("span", { className: "print-details__value" }, value));
  const e = status.estimates || {};
  const f = status.filament;
  const height = status.height;
  return h(
    "div",
    { className: "print-details", "data-print-details": "1" },
    h(
      "div",
      { className: "print-details__list" },
      row(tx("Remaining by the file"), e.file),
      row(tx("Remaining by the filament"), e.filament),
      row(tx("Remaining by the slicer"), e.slicer),
      row(tx("Slicer's estimate (whole print)"), status.slicerTotal),
      row(tx("Total time (with pauses)"), status.totalTime),
      f && row(tx("Filament"), fmt1(f.used) + (f.total ? " / " + fmt1(f.total) : "") + " m" + (f.usedG !== null && f.totalG ? " • " + Math.round(f.usedG) + " / " + Math.round(f.totalG) + " g" : "")),
      height && row(tx("Height"), fmt1(height.now) + (height.total ? " / " + fmt1(height.total) : "") + " mm"),
      status.speed && row(tx("Speed now / requested"), (status.speed.live !== null ? Math.round(status.speed.live) : "–") + " / " + (status.speed.requested !== null ? Math.round(status.speed.requested) : "–") + " mm/s"),
      status.factors.speed !== null && row(tx("Speed factor"), status.factors.speed + "%"),
      status.factors.flow !== null && row(tx("Flow factor"), status.factors.flow + "%"),
    ),
  );
}

/** 1.133: the light button that shows or hides PrintDetails, under Pause / Cancel (phone) or next to them (computer). */
function MoreDetailsButton({ more, setMore }) {
  return h(
    "button",
    { type: "button", className: cx("oui-btn oui-btn--quiet oui-btn--sm print-more", more && "is-open"), "aria-expanded": more, "data-print-more": "1", onClick: () => setMore(!more) },
    tx("More details"),
    h(Icons.Chevron, { size: 14 }),
  );
}

/** 1.30: «Exclude an object»: the button, when Klipper knows the objects of the print (exclude_object). */
function ExcludeObjectButton({ status }) {
  const [open, setOpen] = useState(false);
  const objects = status.objects || [];
  if (objects.length < 2) return null;
  const left = objects.filter((o) => !o.excluded).length;
  return h(
    React.Fragment,
    null,
    h("button", { type: "button", className: "oui-btn oui-btn--sm print-exclude-btn", "data-exclude-open": objects.length, onClick: () => setOpen(true) }, tx("Exclude an object ({left} of {count} printing)", { left, count: objects.length })),
    h(Presence, null, open && h(ExcludeObjectDialog, { status, onClose: () => setOpen(false) })),
  );
}

/** The map of the objects on the bed (seen from above, front at the bottom) and their list; one is chosen, then confirmed. */
function ExcludeObjectDialog({ status, onClose }) {
  const [chosen, setChosen] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  useBackHandler(() => {
    if (chosen) setChosen(null);
    else onClose();
    return true;
  });
  const objects = status.objects || [];
  const [x0, x1] = status.axisLimits.X;
  const [y0, y1] = status.axisLimits.Y;
  const width = x1 - x0;
  const height = y1 - y0;
  const point = ([x, y]) => (x - x0) + "," + (y1 - y); // SVG y down: the back of the bed at the top
  const exclude = async () => {
    setBusy(true);
    try {
      const response = await sendGcode("EXCLUDE_OBJECT NAME=" + chosen);
      if (!response.ok) throw new Error(await errorMessageOf(response));
      toast.notice(tx("«{name}» excluded: it is not printed any more", { name: chosen }), CANCEL_TOAST_MS);
      setChosen(null);
      onClose();
    } catch (error) {
      setProblem(tx("Not excluded: ") + (error && error.message ? error.message : ""));
    }
    setBusy(false);
  };
  return h(
    Layer,
    { className: "confirm-overlay", label: tx("Exclude an object"), back: false, onClose: onClose },
    h(
      "div",
      { className: "confirm-card exclude-card", "data-exclude-dialog": "1", onClick: (event) => event.stopPropagation() },
      h("div", { className: "dialog-head" }, h("div", null, h("div", { className: "dialog-title" }, tx("Exclude an object")), h("div", { className: "dialog-sub" }, tx("The object chosen is not printed any more; the others go on.")))),
      h(
        "svg",
        { className: "exclude-map", viewBox: "0 0 " + width + " " + height, role: "img", "aria-label": tx("The objects on the bed") },
        h("rect", { className: "exclude-map__bed", x: 0, y: 0, width, height, rx: Math.max(width, height) * 0.02 }),
        objects.map((object) =>
          object.polygon.length > 2
            ? h("polygon", {
                key: object.name,
                points: object.polygon.map(point).join(" "),
                className: cx("exclude-map__object", object.excluded && "is-excluded", object.current && "is-current", chosen === object.name && "is-chosen"),
                "data-object": object.name,
                onClick: () => !object.excluded && setChosen(object.name),
              })
            : object.center && h("circle", { key: object.name, cx: object.center[0] - x0, cy: y1 - object.center[1], r: Math.max(width, height) * 0.02, className: cx("exclude-map__object", object.excluded && "is-excluded", chosen === object.name && "is-chosen"), onClick: () => !object.excluded && setChosen(object.name) }),
        ),
      ),
      h(
        "div",
        { className: "exclude-list" },
        objects.map((object) =>
          h(
            "button",
            {
              key: object.name,
              type: "button",
              disabled: object.excluded,
              className: cx("exclude-list__row", chosen === object.name && "is-chosen"),
              "data-object-row": object.name,
              onClick: () => setChosen(object.name),
            },
            h("span", { className: "exclude-list__name" }, breakableName(object.name)),
            h("span", { className: cx("oui-badge", object.excluded ? "" : object.current ? "oui-badge--info" : "oui-badge--ok") }, object.excluded ? tx("excluded") : object.current ? tx("printing now") : tx("printing")),
          ),
        ),
      ),
      chosen && h("p", { className: "dialog-text exclude-warn", role: "alert" }, tx("Exclude «{name}»? From now on it is not printed; it cannot be put back in this print.", { name: chosen })),
      problem && h("p", { className: "set-field__error", role: "alert" }, problem),
      h(
        "div",
        { className: "oui-btn-row" },
        h("button", { type: "button", className: "oui-btn", onClick: onClose }, tx("Close")),
        h("button", { type: "button", className: "oui-btn oui-btn--danger", disabled: !chosen || busy, "data-exclude-confirm": "1", onClick: exclude }, chosen ? tx("Exclude it") : tx("Choose an object")),
      ),
    ),
  );
}

/** 1.209.0: «Pause at a layer»: the button, which says what is set, and its dialog. */
function LayerPauseButton({ status, className }) {
  const [open, setOpen] = useState(false);
  const pause = status.layerPause || { next: false, at: null };
  const label = pause.next ? tx("Pause at the next layer") : pause.at !== null ? tx("Pause at layer {layer}", { layer: pause.at }) : tx("Pause at a layer");
  return h(
    React.Fragment,
    null,
    h("button", { type: "button", className, "data-layer-pause-open": "1", onClick: () => setOpen(true) }, label),
    h(Presence, null, open && h(LayerPauseDialog, { status, onClose: () => setOpen(false) })),
  );
}

/** The two commands are Klipper macros (backend/printer_macros.py, or the person's own of the same names). */
function LayerPauseDialog({ status, onClose }) {
  const { commands } = usePrinterCapabilities();
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = "SET_PAUSE_AT_LAYER" in commands && "SET_PAUSE_NEXT_LAYER" in commands;
  const pause = status.layerPause || { next: false, at: null };
  const now = status.layerNow;
  const total = status.layerTotal;
  const layer = /^\d+$/.test(typed) ? Number(typed) : 0;
  const good = layer > (now || 0) && (total === null || layer <= total);
  const send = async (...lines) => {
    setBusy(true);
    if (await sendOrTell(() => sendGcode(lines.join("\n")))) onClose();
    else setBusy(false);
  };
  const setNext = () => send("SET_PAUSE_AT_LAYER ENABLE=0", "SET_PAUSE_NEXT_LAYER ENABLE=1");
  const setAt = (event) => {
    event.preventDefault();
    if (good && !busy) send("SET_PAUSE_NEXT_LAYER ENABLE=0", "SET_PAUSE_AT_LAYER ENABLE=1 LAYER=" + layer);
  };
  const takeAway = () => send(...[pause.next && "SET_PAUSE_NEXT_LAYER ENABLE=0", pause.at !== null && "SET_PAUSE_AT_LAYER ENABLE=0"].filter(Boolean));
  return h(
    Layer,
    { className: "confirm-overlay", label: tx("Pause at a layer"), onClose },
    h(
      "div",
      { className: "confirm-card", "data-layer-pause": "1", onClick: (event) => event.stopPropagation() },
      h("div", { className: "dialog-head" }, h("div", null, h("div", { className: "dialog-title" }, tx("Pause at a layer")), h("div", { className: "dialog-sub" }, tx("The print stops when that layer begins, before it is printed.")))),
      !ready
        ? h(
            "div",
            { className: "layer-pause" },
            h("p", { className: "dialog-text" }, tx("This needs two macros in Klipper, and your printer does not have them yet.")),
            h("button", { type: "button", className: "oui-btn oui-btn--block", "data-layer-pause-settings": "1", onClick: () => (onClose(), lightSettingsLink.open("functions")) }, tx("Open Printer functions")),
          )
        : h(
            "div",
            { className: "layer-pause" },
            now !== null && h("p", { className: "dialog-text", "data-layer-now": "1" }, total === null ? tx("Now at layer {layer}", { layer: now }) : tx("Now at layer {layer} of {total}", { layer: now, total })),
            !status.tellsLayers && h("div", { className: "set-status set-status--warn", role: "alert", "data-layer-warn": "1" }, h("span", { className: "set-status__dot" }), tx("This file has not told Klipper any layer so far. Without it the pause does not come.")),
            h("button", { type: "button", className: "oui-btn oui-btn--block", "data-layer-next": "1", disabled: busy || pause.next, onClick: setNext }, tx("At the next layer")),
            h(
              "form",
              { className: "layer-pause", onSubmit: setAt },
              h(
                "label",
                { className: "set-field" },
                h("span", { className: "set-field__label" }, tx("Layer number")),
                h("input", { className: "oui-field set-field__input", type: "number", inputMode: "numeric", min: (now || 0) + 1, max: total || undefined, step: 1, value: typed, "data-layer-number": "1", onChange: (event) => setTyped(event.target.value) }),
              ),
              h("button", { type: "submit", className: "oui-btn oui-btn--primary oui-btn--block", "data-layer-at": "1", disabled: busy || !good }, tx("Pause at this layer")),
            ),
            (pause.next || pause.at !== null) && h("button", { type: "button", className: "oui-btn oui-btn--danger-soft oui-btn--block", "data-layer-off": "1", disabled: busy, onClick: takeAway }, tx("Take the pause away")),
          ),
      h("div", { className: "oui-btn-row" }, h("button", { type: "button", className: "oui-btn", onClick: onClose }, tx("Close"))),
    ),
  );
}

function PrintProgressCard({ status, controls, monitor }) {
  const [thumbBroken, setThumbBroken] = useState(false);
  const [more, setMore] = useState(false);
  useEffect(() => setThumbBroken(false), [status.thumbnail]);
  const showThumb = !!status.thumbnail && !thumbBroken;

  return h(
    Card,
    { className: "md:col-span-2" },
    h(CardHeader, { title: status.state === "paused" ? tx("Paused") : tx("Printing") }, h("span", { className: "oui-badge oui-badge--info print-pct" }, status.pct + "%")),
    h(
      "div",
      { className: "flex items-center gap-4 mb-4" },
      h(
        "div",
        { className: "print-thumb" },
        h("img", {
          className: cx("w-full h-full", !showThumb && "hidden"),
          src: showThumb ? status.thumbnail : undefined,
          alt: "",
          onError: () => setThumbBroken(true),
        }),
        !showThumb && h(PrintPlaceholder),
      ),
      h(
        "div",
        { className: "flex-1 min-w-0" },
        h("div", { className: "print-file" }, status.filename),
        h("div", { className: cx("oui-progress", status.state === "printing" && "oui-progress--live"), ...progressAria(status.pct, tx("Progress")) }, h("div", { className: "oui-progress__bar", style: progressStyle(status.pct) })),
      ),
    ),
    h(PrintBigFigures, { status }),
    h(
      "div",
      { className: "grid grid-cols-2 mb-4" },
      h(PrintStat, { label: tx("Time"), value: status.time }),
      h(PrintStat, { label: tx("Layer"), value: status.layer }),
    ),
    h(PrintLiveStats, { status, className: "grid grid-cols-2 mb-4" }),
    h(AiAlarmQuestion, { monitor }),
    h(ExcludeObjectButton, { status }),
    h(
      "div",
      { className: "oui-btn-row" },
      h("button", { onClick: controls.togglePause, disabled: Boolean(controls.pausing), className: "oui-btn" }, controls.pausing || (status.state === "paused" ? tx("Resume") : tx("Pause"))),
      h(HoldButton, { holdMs: HOLD_CANCEL_MS, onHold: controls.cancelPrint, onPress: controls.askCancel, hint: tx("Hold to cancel the print"), disabled: Boolean(controls.cancelling), className: "oui-btn oui-btn--danger-soft" }, controls.cancelling || tx("Cancel print")),
    ),
    h("div", { className: "print-links" }, h(GcodeViewButton, { status }), h(LayerPauseButton, { status, className: "oui-btn oui-btn--quiet oui-btn--sm" }), h(MoreDetailsButton, { more, setMore })),
    h(Collapse, { open: more }, h(PrintDetails, { status })),
  );
}

function CancelPrintDialog({ open, onConfirm, onCancel }) {
  return h(ConfirmDialog, {
    open,
    tone: "danger",
    icon: h(Icons.CancelCircle),
    title: tx("Cancel print"),
    subtitle: tx("Cannot be undone"),
    message: [
      tx("The current print will be "),
      h("b", { key: "warn" }, tx("stopped immediately")),
      tx(". The file stays. The heaters switch off only if the printer's CANCEL_PRINT macro does it. Confirm?"),
    ],
    confirmLabel: tx("Cancel print"),
    cancelLabel: tx("Back"), // 1.68: «Cancel print» confirms, «Back» leaves it printing
    onConfirm,
    onCancel,
  });
}
