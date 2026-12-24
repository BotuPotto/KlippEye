/* ============================================================================
   57b · INPUT SHAPER GRAPHS (1.80, redrawn in 1.89)
   What Klipper's resonance measurement (SHAPER_CALIBRATE, with an accelerometer)
   found, drawn as an axis frequency profile: the vibrations at each frequency
   (all axes together and each one), what is left with the shaper Klipper
   recommends (and with the one chosen), the two bands (below the green one the
   vibrations do not matter, above the orange one they show in the prints), the
   peaks, and each shaper's response (dotted, 0 to 100 % on the right).
   Under it Klipper's recommendation and a table with each shaper's frequency,
   vibrations, smoothing and highest acceleration: the figures SHAPER_CALIBRATE
   wrote in the console (backend/shaper_data.py finds them there or in
   klippy.log; without them it works them out from the file as Klipper does).
   «Measure X/Y» each have their settings (empty: Klipper's own); «Save» writes
   the chosen shaper in the printer's config, applies it at once and asks to restart Klipper (1.201.7).
   The files are the ones Klipper leaves in /tmp: they go away when the
   Raspberry restarts.
   1.181.0: a switch above chooses the tool that measures: Klipper's SHAPER_CALIBRATE (everything above) or, when it is
   installed, Shake&Tune (its macro with its own settings; its graph and its recommendations read from the console and
   kept by the backend, /api/tune/results). «Save» writes type, frequency and damping ratio in the same place.
   1.182.0: and Wobblescope (57c-wobblescope.js), when its page is found: the same switch, the same wait and save.
   ========================================================================== */

const SHAPER_CHART_HEIGHT = 260;
const SHAPER_PAD = { left: 40, right: 14, top: 14, bottom: 24 };
const SHAPER_POLL_MS = 15000;
const SHAPER_COLORS = { zv: "var(--oui-chart-2)", mzv: "var(--oui-chart-4)", zvd: "var(--oui-chart-6)", ei: "var(--oui-chart-5)", "2hump_ei": "var(--oui-chart-3)", "3hump_ei": "var(--oui-chart-7)" };
const SHAPER_PSD_COLORS = { sum: "var(--oui-violet)", x: "var(--oui-danger)", y: "var(--oui-ok)", z: "var(--oui-blue)" };
const SHAPER_AFTER_COLORS = ["var(--oui-cool)", "var(--oui-ok)", "var(--oui-warn)"]; // low vibrations, performance, the one chosen
const SHAPER_NAMES = { zv: "ZV", mzv: "MZV", zvd: "ZVD", ei: "EI", "2hump_ei": "2HUMP_EI", "3hump_ei": "3HUMP_EI" };
const SHAPER_PARAMS_KEY = "ke_shaper_params";
const SHAPER_MODE_KEY = "ke_shaper_mode"; // 1.90: Klipper's result or the shapers fitted with the measured damping
const SHAPER_TOOL_KEY = "ke_shaper_tool"; // 1.181.0: the tool that measures, kept on this device
const SHAKETUNE_PARAMS_KEY = "ke_shaketune_params";
const SHAKETUNE_WAIT_MS = 3600000; // 1.184.1: a Shake&Tune run's numbers are looked for this long (they come in the console when it ends); the lock is Klipper's own state, not this timer
const WOBBLESCOPE_WAIT_MS = 1800000; // 1.182.0: a Wobblescope test is followed until its session is sealed (or this long); its emergency stop stays there meanwhile
const SHAPER_WAIT_KEY = "ke_shaper_wait"; // { since, known }: a run was sent, its result is looked for; locks only a Wobblescope test (its run is a separate process, not a Klipper command)
const SHAPER_CONFIG_FILE = "printer.cfg";
const SHAPER_AUTOSAVE_MARK = /^#\*#\s*<-+\s*SAVE_CONFIG\s*-+>/;

const shaperName = (name) => SHAPER_NAMES[name] || String(name || "").toUpperCase();
const shaperColor = (name) => SHAPER_COLORS[name] || "var(--oui-text-3)";
const formatHz = (value) => (Math.round(value * 10) / 10).toLocaleString(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " Hz";
const shaperNumber = (value, digits) => Number(value).toLocaleString(LOCALE, { minimumFractionDigits: digits, maximumFractionDigits: digits });
const SUPERSCRIPT = { "-": "⁻", 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹" };
const superscript = (n) => String(n).split("").map((c) => SUPERSCRIPT[c] || c).join("");

/** The settings of a measurement, Klipper's names: empty ones are not sent (Klipper uses [resonance_tester]'s or its own). */
const SHAPER_MEASURE_FIELDS = [
  { key: "FREQ_START", label: () => tx("Start frequency"), unit: "Hz", fallback: (d) => d.freq_start },
  { key: "FREQ_END", label: () => tx("End frequency"), unit: "Hz", fallback: (d) => d.freq_end },
  { key: "HZ_PER_SEC", label: () => tx("Sweep speed"), unit: "Hz/s", fallback: (d) => d.hz_per_sec },
  { key: "ACCEL_PER_HZ", label: () => tx("Acceleration per Hz"), unit: "mm/s²/Hz", fallback: (d) => d.accel_per_hz },
  { key: "MAX_SMOOTHING", label: () => tx("Max smoothing"), unit: "", fallback: (d) => d.max_smoothing },
];

/** 1.181.0: Shake&Tune's settings, its macro's names; empty ones are not sent (the macro has its own defaults). */
const SHAKETUNE_FIELDS = [
  { key: "FREQ_START", label: () => tx("Start frequency"), unit: "Hz" },
  { key: "FREQ_END", label: () => tx("End frequency"), unit: "Hz" },
  { key: "HZ_PER_SEC", label: () => tx("Sweep speed"), unit: "Hz/s" },
  { key: "ACCEL_PER_HZ", label: () => tx("Acceleration per Hz"), unit: "mm/s²/Hz" },
  { key: "SCV", label: () => tx("Square corner velocity"), unit: "mm/s" },
  { key: "MAX_SMOOTHING", label: () => tx("Max smoothing"), unit: "" },
  { key: "Z_HEIGHT", label: () => tx("Measuring height (Z)"), unit: "mm" },
];

/** A setting's value as typed: a number above zero, the end above the start; null when empty, false when not valid. */
function shaperParamValue(params, key, defaults) {
  const raw = String((params || {})[key] || "")
    .trim()
    .replace(",", ".");
  if (!raw) return null;
  const value = Number(raw);
  if (!Number.isFinite(value) || value <= 0) return false;
  if (key === "FREQ_END" || key === "FREQ_START") {
    const start = key === "FREQ_START" ? value : Number(String((params || {}).FREQ_START || "").replace(",", ".")) || defaults.freq_start;
    const end = key === "FREQ_END" ? value : Number(String((params || {}).FREQ_END || "").replace(",", ".")) || defaults.freq_end;
    if (start && end && end <= start) return false;
  }
  return value;
}

/** The command for a measurement of `axis` with the settings typed (the valid ones). */
function shaperMeasureCommand(axis, params, defaults, macro, fields) {
  const extra = (fields || SHAPER_MEASURE_FIELDS).map((field) => [field.key, shaperParamValue(params, field.key, defaults)])
    .filter(([, value]) => typeof value === "number")
    .map(([key, value]) => key + "=" + value);
  return [(macro || "SHAPER_CALIBRATE") + " AXIS=" + axis.toUpperCase()].concat(extra).join(" ");
}

/** The measurement files, newest first; null while not read yet. */
function useShaperFiles() {
  const [files, setFiles] = useState(null);
  const [error, setError] = useState(null);
  const load = async () => {
    try {
      const response = await fetchFresh("/api/shaper/files");
      if (!response.ok) throw new Error(await responseError(response));
      const list = (await response.json()).files || [];
      setFiles((previous) => (JSON.stringify(previous) === JSON.stringify(list) ? previous : list));
      setError(null);
    } catch (problem) {
      setError(problem.message || String(problem));
      setFiles((previous) => previous || []);
    }
  };
  useEffect(() => startPolling(load, SHAPER_POLL_MS), []);
  return { files, error, reload: load };
}

function useShaperData(name, query) {
  const key = name ? name + query : null;
  const [state, setState] = useState({ key: null, data: null, error: null });
  useEffect(() => {
    if (!key) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const response = await fetchFresh("/api/shaper/data?name=" + encodeURIComponent(name) + query);
        if (!response.ok) throw new Error(await responseError(response));
        const data = await response.json();
        if (!cancelled) setState({ key, data, error: null });
      } catch (problem) {
        if (!cancelled) setState({ key, data: null, error: problem.message || String(problem) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [key]);
  return state.key === key ? state : { key, data: null, error: null };
}

/** The measurement's date, from the file's own name (calibration_data_x_20261109_221500.csv) or its time. */
function shaperFileDate(file) {
  const match = /_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})\.csv$/i.exec(file.name || "");
  const date = match ? new Date(+match[1], +match[2] - 1, +match[3], +match[4], +match[5], +match[6]) : new Date((file.modified || 0) * 1000);
  return date.toLocaleString(LOCALE, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

/* ---- writing the shaper in the config ------------------------------------------------------------------------ */

/**
 * Writes `values` in the [input_shaper] found between lines `from` and `to` (Klipper's own block, the lines after
 * SAVE_CONFIG's mark, when `autosave`): a setting already there gets its new value, the others are added at the end
 * of the section. False when the section is not there.
 */
function writeShaperSection(lines, from, to, values, autosave) {
  const read = (line) => (autosave ? line.replace(/^#\*#\s?/, "") : line);
  const header = /^\s*\[\s*input_shaper\s*\]\s*([#;].*)?$/i;
  let start = -1;
  for (let index = from; index < to; index += 1)
    if (header.test(read(lines[index]))) {
      start = index;
      break;
    }
  if (start < 0) return false;
  let end = start + 1;
  while (end < to && !isSectionHeader(read(lines[end]))) end += 1;
  let last = end - 1;
  while (last > start && !read(lines[last]).trim()) last -= 1;
  const left = { ...values };
  const line = (key) => (autosave ? "#*# " + key + " = " : key + ": ") + left[key];
  for (let index = start + 1; index <= last; index += 1) {
    const key = configLineKey(read(lines[index]));
    if (key && Object.prototype.hasOwnProperty.call(left, key)) {
      lines[index] = line(key);
      delete left[key];
    }
  }
  lines.splice(last + 1, 0, ...Object.keys(left).map(line));
  return true;
}

/** A config file as it is now (not the copy the dashboard keeps: Klipper or someone else may have changed it). */
async function readConfigFresh(path) {
  configFileCache.delete(path);
  return configFilesApi.read(path);
}

/** The files an [include …] line names (a * or ? in the name: the matching files of that folder, in order). */
async function includedConfigFiles(folder, pattern) {
  const path = joinPath(folder, pattern.replace(/^\.\//, ""));
  const name = path.split("/").pop();
  if (!/[*?[]/.test(name)) return [path];
  const match = new RegExp("^" + name.replace(/[.+^${}()|\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".") + "$");
  try {
    const { files } = await configFilesApi.listDirectory(parentPath(path));
    return files
      .map((file) => file.path)
      .filter((one) => match.test(one.split("/").pop()))
      .sort();
  } catch (error) {
    return [];
  }
}

/** The first file printer.cfg includes (or includes in turn) with an [input_shaper], with `values` written in it. */
async function findIncludedShaper(lines, folder, values, seen, depth) {
  if (depth > 5) return null;
  for (const one of lines) {
    const match = /^\s*\[\s*include\s+([^\]]+?)\s*\]/i.exec(one);
    if (!match) continue;
    for (const path of await includedConfigFiles(folder, match[1])) {
      if (seen.has(path)) continue;
      seen.add(path);
      let text;
      try {
        text = await readConfigFresh(path);
      } catch (error) {
        continue;
      }
      const own = text.split("\n");
      if (writeShaperSection(own, 0, own.length, values, false)) return { path, text, next: own.join("\n") };
      const deeper = await findIncludedShaper(own, parentPath(path), values, seen, depth + 1);
      if (deeper) return deeper;
    }
  }
  return null;
}

/**
 * 1.89: writes the shaper of `axis` (type and frequency; 1.181.0 the damping ratio too, when known) where Klipper reads it, so it does not refuse to start over a
 * clash: Klipper's own block at the end of printer.cfg when it has an [input_shaper] (SAVE_CONFIG wrote it); else the
 * [input_shaper] of printer.cfg; else the included file that has one; else a new [input_shaper] in printer.cfg, before
 * Klipper's block. The file's version before is kept (Config › versions). Resolves to the file written.
 */
async function saveShaperSetting(axis, type, freq, damping) {
  const values = { ["shaper_type_" + axis]: type, ["shaper_freq_" + axis]: Number(freq).toFixed(1) };
  if (damping > 0) values["damping_ratio_" + axis] = Number(damping).toFixed(3); // the same section as the type: never a second one
  const write = async (path, before, next) => {
    if (next !== before) {
      await configVersionsApi.keep(path, before);
      await configFilesApi.save(path, next);
    }
    return path;
  };
  const text = await readConfigFresh(SHAPER_CONFIG_FILE);
  const lines = text.split("\n");
  const found = lines.findIndex((line) => SHAPER_AUTOSAVE_MARK.test(line));
  const mark = found < 0 ? lines.length : found;
  if (found >= 0 && writeShaperSection(lines, mark + 1, lines.length, values, true)) return write(SHAPER_CONFIG_FILE, text, lines.join("\n"));
  if (writeShaperSection(lines, 0, mark, values, false)) return write(SHAPER_CONFIG_FILE, text, lines.join("\n"));
  const included = await findIncludedShaper(lines.slice(0, mark), "", values, new Set([SHAPER_CONFIG_FILE]), 0);
  if (included) return write(included.path, included.text, included.next);
  const head = lines.slice(0, mark);
  while (head.length && !head[head.length - 1].trim()) head.pop();
  const section = ["[input_shaper]"].concat(Object.keys(values).map((key) => key + ": " + values[key]));
  const tail = found >= 0 ? [""].concat(lines.slice(mark)) : [""];
  return write(SHAPER_CONFIG_FILE, text, (head.length ? head.concat([""]) : []).concat(section, tail).join("\n"));
}

/** 1.181.0: writes the choice in the config and applies it at once; resolves to the file written and whether Klipper took it. */
async function saveAndApplyShaper(axis, type, freq, damping, onGcode) {
  const path = await saveShaperSetting(axis, type, freq, damping);
  const name = axis.toUpperCase();
  const applied = await onGcode("SET_INPUT_SHAPER SHAPER_TYPE_" + name + "=" + type + " SHAPER_FREQ_" + name + "=" + Number(freq).toFixed(1) + (damping > 0 ? " DAMPING_RATIO_" + name + "=" + Number(damping).toFixed(3) : ""));
  return { path, applied };
}

/* ---- the chart ------------------------------------------------------------------------------------------------- */

const SHAPER_LAST_TICK_W = 56; // the last label «50 Hz» is end-aligned: a tick closer than this would touch it

/** Round steps for the vibrations' scale: { ticks, exponent } (the numbers shown are the ticks / 10^exponent). */
function psdTicks(top) {
  const exponent = top > 0 ? Math.floor(Math.log10(top)) : 0;
  const scaled = top / Math.pow(10, exponent);
  const step = scaled > 5 ? 2 : scaled > 2.5 ? 1 : scaled > 1.2 ? 0.5 : 0.25;
  const ticks = [];
  const count = Math.max(1, Math.ceil(scaled / step - 1e-9)); // the last tick at or above the top: nothing goes past it
  for (let index = 0; index <= count; index += 1) ticks.push(index * step);
  return { ticks, exponent, digits: step === 0.25 ? 2 : step === 0.5 ? 1 : 0 };
}

/** The series the legend can hide or show. */
function shaperSeries(data, applied) {
  const series = [];
  if (data.psd.sum) series.push({ id: "sum", label: "X+Y+Z", color: SHAPER_PSD_COLORS.sum, kind: "psd", values: data.psd.sum });
  ["x", "y", "z"].forEach((name) => data.psd[name] && series.push({ id: name, label: name.toUpperCase(), color: SHAPER_PSD_COLORS[name], kind: "psd-axis", values: data.psd[name] }));
  const total = data.psd.sum || data.psd[data.axis] || [];
  applied
    .filter(({ shaper }) => shaper.response)
    .forEach(({ shaper, color }) =>
      series.push({ id: "after-" + shaper.name, label: tx("With {shaper} applied", { shaper: shaperName(shaper.name) }), color, kind: "after", values: total.map((value, i) => value * (shaper.response[i] || 0)) }),
    );
  data.shapers.filter((shaper) => shaper.response).forEach((shaper) => series.push({ id: "shaper-" + shaper.name, label: shaperName(shaper.name), color: shaperColor(shaper.name), kind: "response", values: shaper.response, shaper: shaper.name }));
  return series;
}

function ShaperChart({ data, selected, onSelect }) {
  const [boxRef, width] = useWidth();
  const clipId = useMemo(() => "shaper-clip-" + Math.random().toString(36).slice(2), []);
  const [pointer, setPointer] = useState(null); // index of the frequency under the pointer
  const [hidden, setHidden] = useState(() => new Set());
  const freq = data.freq;
  // what is left with the two recommended shapers (low vibrations, performance), each once
  const applied = [data.recommended, data.performance]
    .map((name, index) => ({ name, color: SHAPER_AFTER_COLORS[index] }))
    .filter((one, index, all) => one.name && all.findIndex((other) => other.name === one.name) === index)
    .map((one) => ({ shaper: data.shapers.find((item) => item.name === one.name), color: one.color }))
    .filter((one) => one.shaper);
  const series = shaperSeries(data, applied);
  const psdSeries = series.filter((one) => one.kind !== "response");
  // the scale: the highest vibration of all axes together, +5 % (it does not move when lines are hidden)
  const top = Math.max(1e-9, ...(data.psd.sum || psdSeries.flatMap((one) => one.values)));
  const { ticks, exponent, digits } = psdTicks(top * 1.05);
  const scaleTop = Math.max(ticks[ticks.length - 1], 1e-9) * Math.pow(10, exponent);
  const fMax = Math.min(200, Math.ceil(freq[freq.length - 1] / 25) * 25);
  const plotW = Math.max(0, width - SHAPER_PAD.left - SHAPER_PAD.right);
  const plotH = SHAPER_CHART_HEIGHT - SHAPER_PAD.top - SHAPER_PAD.bottom;
  const bottom = SHAPER_PAD.top + plotH;
  const x = (f) => SHAPER_PAD.left + (f / fMax) * plotW;
  const yPsd = (value) => SHAPER_PAD.top + (1 - value / scaleTop) * plotH;
  const yResponse = (value) => SHAPER_PAD.top + (1 - Math.min(1, value)) * plotH;
  const line = (values, y) => values.map((value, i) => (i ? "L" : "M") + x(freq[i]).toFixed(1) + " " + y(value).toFixed(1)).join("");
  const freqTicks = [];
  const tickStep = plotW / (fMax / 25) < 44 ? 50 : 25;
  for (let f = 0; f <= fMax; f += tickStep) freqTicks.push(f);
  if (freqTicks[freqTicks.length - 1] !== fMax) freqTicks.push(fMax); // the «… Hz» end label is always there
  const move = (event) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const f = ((event.clientX - rect.left - SHAPER_PAD.left) / plotW) * fMax;
    if (f < freq[0] - 1 || f > freq[freq.length - 1] + 1) return setPointer(null);
    let best = 0;
    for (let i = 1; i < freq.length; i++) if (Math.abs(freq[i] - f) < Math.abs(freq[best] - f)) best = i;
    setPointer(best);
  };
  const toggle = (id) =>
    setHidden((was) => {
      const next = new Set(was);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const chosen = data.shapers.find((shaper) => shaper.name === selected);
  const cursorX = pointer !== null ? x(freq[pointer]) : 0;
  const total = data.psd.sum || data.psd[data.axis] || [];
  const bands = data.bands || null;
  const psdText = (value) => shaperNumber(value / Math.pow(10, exponent), 2) + (exponent ? "×10" + superscript(exponent) : "");
  const resonance = data.resonance || {};
  const title =
    tx("Axis frequency profile") +
    (resonance.freq ? " (ω0=" + formatHz(resonance.freq) + (resonance.damping ? ", ζ=" + shaperNumber(resonance.damping, 3) : "") + ")" : "");
  const shown = (one) => !hidden.has(one.id);
  return h(
    "div",
    { className: "shaper-chart", "data-axis": data.axis },
    h("div", { className: "shaper-chart__title", "data-shaper-title": "1" }, title, exponent !== 0 && h("span", { className: "shaper-chart__scale", "data-shaper-exponent": exponent }, " ×10" + superscript(exponent))),
    h(
      "div",
      { className: "shaper-chart__plot", ref: boxRef },
      width > 0 &&
        h(
          "svg",
          {
            className: "shaper-chart__svg",
            width,
            height: SHAPER_CHART_HEIGHT,
            "data-no-swipe": "",
            role: "img",
            "aria-label": tx("Vibrations of the {axis} axis by frequency", { axis: String(data.axis || "").toUpperCase() }),
            onPointerMove: move,
            onPointerDown: move,
            onPointerLeave: () => setPointer(null),
          },
          h("defs", null, h("clipPath", { id: clipId }, h("rect", { x: SHAPER_PAD.left, y: SHAPER_PAD.top - 1, width: plotW, height: plotH + 2 }))),
          bands && h("rect", { className: "shaper-chart__band is-relax", x: SHAPER_PAD.left, width: plotW, y: yPsd(bands.relax), height: Math.max(0, bottom - yPsd(bands.relax)) }),
          bands && h("rect", { className: "shaper-chart__band is-warning", x: SHAPER_PAD.left, width: plotW, y: yPsd(bands.warning), height: Math.max(0, yPsd(bands.relax) - yPsd(bands.warning)) }),
          ticks.map((value) =>
            h(
              "g",
              { key: "p" + value },
              h("line", { className: "shaper-chart__grid", x1: SHAPER_PAD.left, x2: width - SHAPER_PAD.right, y1: yPsd(value * Math.pow(10, exponent)), y2: yPsd(value * Math.pow(10, exponent)) }),
              h("text", { className: "shaper-chart__tick", x: SHAPER_PAD.left - 6, y: yPsd(value * Math.pow(10, exponent)) + 4, textAnchor: "end" }, shaperNumber(value, digits)),
            ),
          ),
          freqTicks.map((f) => h("line", { key: "fg" + f, className: "shaper-chart__grid is-vertical", x1: x(f), x2: x(f), y1: SHAPER_PAD.top, y2: bottom })),
          freqTicks.filter((f) => f === fMax || x(fMax) - x(f) >= SHAPER_LAST_TICK_W).map((f) => h("text", { key: "f" + f, className: "shaper-chart__tick", x: x(f), y: SHAPER_CHART_HEIGHT - 6, textAnchor: f === 0 ? "start" : f === fMax ? "end" : "middle" }, f + (f === fMax ? " Hz" : ""))),
          bands && h("line", { className: "shaper-chart__band-line is-relax", x1: SHAPER_PAD.left, x2: width - SHAPER_PAD.right, y1: yPsd(bands.relax), y2: yPsd(bands.relax), "data-shaper-band": "relax" }),
          bands && h("line", { className: "shaper-chart__band-line is-warning", x1: SHAPER_PAD.left, x2: width - SHAPER_PAD.right, y1: yPsd(bands.warning), y2: yPsd(bands.warning), "data-shaper-band": "warning" }),
          h(
            "g",
            { clipPath: "url(#" + clipId + ")", "data-shaper-clip": "1" },
          series
            .filter((one) => one.kind === "response" && shown(one))
            .map((one) =>
              h("path", {
                key: one.id,
                className: cx("shaper-chart__shaper", selected === one.shaper && "is-selected"),
                d: line(one.values, yResponse),
                stroke: one.color,
                "data-shaper": one.shaper,
                onClick: () => onSelect(one.shaper),
              }),
            ),
          series
            .filter((one) => one.kind !== "response" && shown(one))
            .map((one) => h("path", { key: one.id, className: cx("shaper-chart__line", "is-" + one.kind), d: line(one.values, yPsd), stroke: one.color, "data-series": one.id })),
          ),
          shown(series[0] || {}) &&
            (data.peaks || []).map((one, index) =>
              h(
                "g",
                { key: "k" + index, className: cx("shaper-chart__peak", bands && one.value > bands.warning && "is-strong"), "data-shaper-peak": index + 1 },
                h("path", { d: "M" + (x(one.freq) - 4) + " " + (Math.max(SHAPER_PAD.top, yPsd(one.value)) - 4) + "l8 8m0 -8l-8 8" }),
                h("text", { x: x(one.freq) + 7, y: Math.max(SHAPER_PAD.top + 6, yPsd(one.value) - 5), textAnchor: "start" }, index + 1),
              ),
            ),
          pointer !== null && h("line", { className: "shaper-chart__cursor", x1: cursorX, x2: cursorX, y1: SHAPER_PAD.top, y2: bottom }),
        ),
      pointer !== null &&
        h(
          "div",
          { className: cx("shaper-chart__tip", cursorX > width / 2 && "is-left"), style: { left: cursorX + "px" } },
          h("div", { className: "shaper-chart__tip-freq" }, formatHz(freq[pointer])),
          h("div", null, tx("Vibrations: {value}", { value: psdText(total[pointer] || 0) })),
          chosen && h("div", null, tx("{shaper} lets through {percent}", { shaper: shaperName(chosen.name), percent: Math.round(((chosen.response || [])[pointer] || 0) * 100) + "%" })),
        ),
    ),
    h(
      "div",
      { className: "shaper-legend", role: "group", "aria-label": tx("Lines shown") },
      series.map((one) =>
        h(
          "button",
          { key: one.id, type: "button", className: cx("shaper-legend__item", "is-" + one.kind, hidden.has(one.id) && "is-off"), "aria-pressed": !hidden.has(one.id), "data-shaper-legend": one.id, onClick: () => toggle(one.id) },
          h("span", { className: "shaper-legend__key", style: { "--key": one.color } }),
          one.label,
        ),
      ),
      bands && h("span", { className: "shaper-legend__item is-region", "data-shaper-region": "relax" }, h("span", { className: "shaper-legend__swatch is-relax" }), tx("Relax region")),
      bands && h("span", { className: "shaper-legend__item is-region", "data-shaper-region": "warning" }, h("span", { className: "shaper-legend__swatch is-warning" }), tx("Warning region")),
    ),
  );
}

/* ---- the card -------------------------------------------------------------------------------------------------- */

function ShaperParams({ axis, params, defaults, onChange, fields, note }) {
  const values = params || {};
  return h(
    "div",
    { id: "shaper-params-" + axis, className: "oui-well shaper-params", "data-shaper-params-panel": axis },
    h("div", { className: "shaper-params__title" }, tx("Measurement settings for {axis}", { axis: axis.toUpperCase() })),
    h(
      "div",
      { className: "shaper-params__grid" },
      (fields || SHAPER_MEASURE_FIELDS).map((field) => {
        const fallback = field.fallback ? field.fallback(defaults) : null;
        const value = shaperParamValue(values, field.key, defaults);
        const id = "shaper-" + axis + "-" + field.key.toLowerCase();
        return h(
          "label",
          { key: field.key, className: "shaper-params__field", htmlFor: id },
          h("span", { className: "shaper-params__label" }, field.label() + (field.unit ? " (" + field.unit + ")" : "")),
          h("input", {
            id,
            className: "oui-field",
            type: "text",
            inputMode: "decimal",
            autoComplete: "off",
            value: values[field.key] || "",
            placeholder: fallback === null || fallback === undefined ? (fields ? tx("default") : tx("none")) : String(fallback),
            "aria-invalid": value === false ? "true" : undefined,
            "data-shaper-param": field.key,
            onChange: (event) => onChange({ ...values, [field.key]: event.target.value }),
          }),
          h("span", { className: "shaper-params__key" }, field.key + (value === false ? " · " + tx("not valid: the default is used") : "")),
        );
      }),
    ),
    h(
      "div",
      { className: "shaper-params__foot" },
      h("span", { className: "oui-caption" }, note || tx("Empty: Klipper's default (shown in grey).")),
      h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-shaper-params-reset": axis, disabled: !Object.values(values).some((one) => String(one || "").trim()), onClick: () => onChange({}) }, tx("Defaults")),
    ),
  );
}

/** «Measure X» / «Measure Y» each with the button that opens their settings (a dot when one is changed). */
function ShaperMeasureButtons({ fields, params, defaults, openParams, onToggle, onMeasure, disabledReason }) {
  return ["x", "y"].map((name) => {
    const custom = fields.some((field) => typeof shaperParamValue(params[name], field.key, defaults) === "number");
    return h(
      "div",
      { key: name, className: "shaper-measure" },
      h(
        "button",
        { type: "button", className: "oui-btn oui-btn--sm shaper-measure__main", "data-shaper-measure": name, disabled: Boolean(disabledReason), title: disabledReason || undefined, onClick: () => onMeasure(name) },
        h(Icons.Refresh, { size: 16 }),
        tx("Measure {axis}", { axis: name.toUpperCase() }),
        custom && h("span", { className: "shaper-measure__dot", "aria-hidden": "true" }),
      ),
      h(
        "button",
        {
          type: "button",
          className: cx("oui-btn oui-btn--sm shaper-measure__more", openParams === name && "is-open"),
          "aria-expanded": openParams === name,
          "aria-controls": "shaper-params-" + name,
          "aria-label": tx("Measurement settings for {axis}", { axis: name.toUpperCase() }) + (custom ? " · " + tx("changed") : ""),
          "data-shaper-params": name,
          onClick: () => onToggle(name),
        },
        h(Icons.Chevron, { size: 16 }),
      ),
    );
  });
}

/** Klipper's own measurement: its files, the chart and the table (the card's body until 1.181.0). */
function ShaperKlipperBody({ capabilities, lockReason, homedAxes, onGcode, guest, saved, onSave, busy }) {
  const { files, error: listError, reload } = useShaperFiles();
  useBusyEnded(busy, reload); // 1.185.0: the measurement's file is there when Klipper stops being busy
  const axes = files ? Array.from(new Set(files.map((file) => file.axis))).sort() : [];
  const [axis, setAxis] = useState(null);
  const [fileName, setFileName] = useState(null);
  const [selected, setSelected] = useState(null);
  const [confirm, setConfirm] = useState(null); // the axis to measure, while asking
  const [asking, setAsking] = useState(false); // «Save»: asking first
  const [saving, setSaving] = useState(false);
  const [openParams, setOpenParams] = useState(null);
  const [params, setParams] = useState(() => storage.getJson(SHAPER_PARAMS_KEY) || {});
  const shownAxis = axis && axes.includes(axis) ? axis : axes[0] || null;
  const axisFiles = (files || []).filter((file) => file.axis === shownAxis);
  const file = axisFiles.find((one) => one.name === fileName) || axisFiles[0] || null;
  const shaper = (capabilities && capabilities.shaper) || { canMeasure: true, current: null };
  const defaults = shaper.defaults || { freq_start: 5, freq_end: 133.33, hz_per_sec: 1, accel_per_hz: 60, max_smoothing: null };
  const scv = (capabilities && capabilities.tune && capabilities.tune.scv) || 5;
  const [mode, setMode] = useState(() => (storage.get(SHAPER_MODE_KEY) === "klipper" ? "klipper" : "measured"));
  const maxSmoothing = defaults.max_smoothing;
  const { data: raw, error } = useShaperData(file && file.name, "&scv=" + scv + "&mode=" + mode + (maxSmoothing ? "&max_smoothing=" + maxSmoothing : ""));
  const analysis = raw && raw.analysis;
  // what the chart and the table show: the shapers of the analysis chosen, the two recommendations
  const data = analysis
    ? { ...raw, shapers: analysis.shapers, recommended: analysis.low_vibrations ? analysis.low_vibrations.name : null, performance: analysis.performance ? analysis.performance.name : null }
    : null;
  const current = shownAxis ? saved[shownAxis] || (shaper.current ? shaper.current[shownAxis] : null) : null;
  const find = (name) => (data && name ? data.shapers.find((one) => one.name === name) || null : null);
  const recommended = find(data && data.recommended);
  const fastest = find(data && data.performance);
  const chosenName = (find(selected) && selected) || (recommended && recommended.name) || (data && data.shapers[0] && data.shapers[0].name) || null;
  const chosen = find(chosenName);
  const changeMode = (next) => {
    storage.set(SHAPER_MODE_KEY, next);
    setMode(next);
  };
  const homed = ["x", "y", "z"].every((name) => (homedAxes || "").includes(name));
  const inUse = (one) => current && current.type === one.name && Math.abs(current.freq - one.freq) < 0.05 + one.freq * 0.02;

  useEffect(() => setSelected(null), [file && file.name]);

  const changeParams = (which, values) =>
    setParams((was) => {
      const next = { ...was, [which]: values };
      storage.set(SHAPER_PARAMS_KEY, JSON.stringify(next));
      return next;
    });
  const measure = async (which) => {
    setConfirm(null);
    setOpenParams(null);
    if (lockReason) return toast.notice(lockReason); // 1.138.0: a print may have started since the dialog opened
    if (await refusedBusy()) return;
    const started = () => toast.notice(tx("Measuring the {axis} axis: the printer shakes for a minute or two, then the graph appears here.", { axis: which.toUpperCase() }), 8000);
    onGcode((homed ? "" : "G28\n") + shaperMeasureCommand(which, params[which], defaults), started);
  };
  const save = async () => {
    setAsking(false);
    if (!chosen || !shownAxis) return;
    if (lockReason) return toast.notice(lockReason);
    setSaving(true);
    // 1.181.0: the damping the shapers were fitted with: SHAPER_CALIBRATE's 0.1, or the one measured on the curve
    await onSave(shownAxis, chosen.name, chosen.freq, analysis.mode === "measured" ? analysis.damping : 0.1);
    setSaving(false);
  };
  const confirmParams = confirm ? shaperMeasureCommand(confirm, params[confirm], defaults).split(" ").slice(2).join(" ") : "";

  return h(
    React.Fragment,
    null,
    axes.length > 0 &&
      h(
        "div",
        { className: "shaper-toolbar" },
        h(
          "div",
          { className: "oui-segmented oui-segmented--sm", role: "group", "aria-label": tx("Axis") },
          axes.map((name) => h("button", { key: name, type: "button", className: cx(shownAxis === name && "is-selected"), "aria-pressed": shownAxis === name, "data-shaper-axis": name, onClick: () => setAxis(name) }, name.toUpperCase())),
        ),
        axisFiles.length > 1
          ? h(DropdownSelect, { className: "shaper-file", label: tx("Measurement"), value: file ? file.name : "", options: axisFiles.map((one) => ({ id: one.name, label: shaperFileDate(one) })), onChange: setFileName })
          : file && h("span", { className: "oui-caption shaper-date" }, shaperFileDate(file)),
      ),
    files === null && h("div", { className: "oui-well shaper-empty" }, tx("Loading...")),
    files !== null &&
      axes.length === 0 &&
      h(
        "div",
        { className: "oui-well shaper-empty", "data-shaper-empty": "1" },
        listError ? listError : shaper.canMeasure ? tx("No measurement yet: measure an axis below. Klipper keeps the results until the Raspberry restarts.") : tx("No measurement: it needs an accelerometer and the [resonance_tester] section in printer.cfg."),
      ),
    error && h("div", { className: "oui-well shaper-empty" }, error),
    file && !raw && !error && h("div", { className: "oui-well shaper-empty", "data-shaper-busy": "1" }, tx("Calculating the shapers...")),
    raw &&
      raw.measured_available &&
      h(
        "div",
        { className: "shaper-mode" },
        h(
          "div",
          { className: "oui-segmented oui-segmented--sm", role: "group", "aria-label": tx("Damping ratio used") },
          h("button", { type: "button", className: cx(mode === "measured" && "is-selected"), "aria-pressed": mode === "measured", "data-shaper-mode": "measured", onClick: () => changeMode("measured") }, tx("Measured (ζ = {value})", { value: shaperNumber(raw.resonance.damping || 0.1, 3) })),
          h("button", { type: "button", className: cx(mode !== "measured" && "is-selected"), "aria-pressed": mode !== "measured", "data-shaper-mode": "klipper", onClick: () => changeMode("klipper") }, tx("SHAPER_CALIBRATE (ζ = {value})", { value: shaperNumber(0.1, 1) })),
        ),
        h(
          "span",
          { className: "oui-caption", "data-shaper-settings": "1" },
          tx("Square corner velocity: {value} mm/s", { value: shaperNumber(raw.scv, 1) }),
          " · ",
          raw.analysis.max_smoothing
            ? tx("Allowed smoothing: {value}", { value: shaperNumber(raw.analysis.max_smoothing, 3) })
            : tx("Allowed smoothing: default (={value})", { value: shaperNumber(raw.analysis.max_smoothing_computed || 0, 3) }),
        ),
      ),
    data && h(ShaperChart, { data, selected: chosenName, onSelect: setSelected }),
    data &&
      h(
        "div",
        { className: "shaper-advice", "data-shaper-advice": analysis.source },
        h("div", { className: "shaper-advice__title" }, tx("Recommended filters")),
        recommended && fastest && h("div", { "data-shaper-advice-for": "performance" }, tx("For performance: {shaper} at {freq}", { shaper: shaperName(fastest.name), freq: formatHz(fastest.freq) })),
        recommended && fastest && h("div", { "data-shaper-advice-for": "low_vibrations" }, tx("For low vibrations: {shaper} at {freq}", { shaper: shaperName(recommended.name), freq: formatHz(recommended.freq) })),
        recommended && !fastest && h("div", { "data-shaper-advice-for": "best" }, tx("Best shaper: {shaper} at {freq}", { shaper: shaperName(recommended.name), freq: formatHz(recommended.freq) })),
        raw.resonance && raw.resonance.damping && h("div", { "data-shaper-advice-for": "damping" }, tx("Estimated damping ratio ζ = {value}", { value: shaperNumber(raw.resonance.damping, 3) })),
        h(
          "div",
          { className: "oui-caption shaper-advice__source", "data-shaper-source": analysis.source },
          analysis.mode === "measured"
            ? tx("The shapers fitted again with the damping ratio measured on the curve (ζ = {value}) and the printer's square corner velocity: what suits this printer. SHAPER_CALIBRATE uses ζ = {klipper}, so its result can differ.", { value: shaperNumber(analysis.damping, 3), klipper: shaperNumber(0.1, 1) })
            : analysis.source === "console"
              ? tx("SHAPER_CALIBRATE's own result, from the console: «for low vibrations» is the shaper it recommends.")
              : analysis.source === "computed"
                ? tx("SHAPER_CALIBRATE's result, worked out again from the file with Klipper's own method (its messages are no longer in the console or in klippy.log).")
                : tx("Klipper's messages about this measurement are no longer in the console or in klippy.log: the figures are worked out from the file the way Klipper does, and may differ slightly."),
          " ",
          fastest && tx("«For performance»: the shaper allowing the highest acceleration among those leaving less than 5 % of the vibrations."),
        ),
      ),
    data &&
      h(
        "div",
        { className: "shaper-table-box" },
        h(
          "table",
          { className: "shaper-table" },
          h("caption", { className: "shaper-table__caption" }, tx("The shapers Klipper tried: choose one to save it")),
          h(
            "thead",
            null,
            h(
              "tr",
              null,
              h("th", { scope: "col" }, tx("Type")),
              h("th", { scope: "col" }, tx("Frequency"), h("span", { className: "shaper-table__unit" }, "Hz")),
              h("th", { scope: "col" }, tx("Vibrations"), h("span", { className: "shaper-table__unit" }, "%")),
              h("th", { scope: "col" }, tx("Smoothing")),
              h("th", { scope: "col" }, tx("Max accel"), h("span", { className: "shaper-table__unit" }, "mm/s²")),
            ),
          ),
          h(
            "tbody",
            null,
            data.shapers.map((one) =>
              h(
                "tr",
                { key: one.name, className: cx("shaper-row", chosenName === one.name && "is-selected"), "data-shaper-row": one.name, onClick: () => setSelected(one.name) },
                h(
                  "th",
                  { scope: "row" },
                  h(
                    "button",
                    { type: "button", className: "shaper-row__pick", "aria-pressed": chosenName === one.name, onClick: (event) => (event.stopPropagation(), setSelected(one.name)) },
                    h("span", { className: "shaper-row__key", style: { background: shaperColor(one.name) } }),
                    shaperName(one.name),
                  ),
                  inUse(one) && h("span", { className: "oui-badge shaper-row__tag" }, tx("in use")),
                ),
                h("td", { className: "shaper-row__freq" }, shaperNumber(one.freq, 1)),
                h("td", { "data-vibrations": one.vibrations }, shaperNumber(one.vibrations, 1)),
                h("td", { "data-smoothing": one.smoothing }, one.smoothing === null || one.smoothing === undefined ? "—" : shaperNumber(one.smoothing, 3)),
                h("td", { "data-max-accel": one.max_accel }, one.max_accel === null || one.max_accel === undefined ? "—" : Math.round(one.max_accel).toLocaleString(LOCALE)),
              ),
            ),
          ),
        ),
      ),
    data &&
      h(
        "div",
        { className: "oui-caption shaper-note" },
        tx("Vibrations: what a shaper leaves (fewer is better). Smoothing: how much it rounds the corners (less is better). Max accel: the highest acceleration that keeps the smoothing low. Below the green line the vibrations do not matter; above the orange one they show in the prints."),
      ),
    h(
      "div",
      { className: "shaper-actions" },
      shaper.canMeasure &&
        !guest &&
        h(ShaperMeasureButtons, { fields: SHAPER_MEASURE_FIELDS, params, defaults, openParams, onToggle: (name) => setOpenParams((was) => (was === name ? null : name)), onMeasure: askFree(setConfirm), disabledReason: lockReason }),
      chosen &&
        !guest &&
        h(
          "button",
          { type: "button", className: "oui-btn oui-btn--sm oui-btn--primary", "data-shaper-save": chosen.name, disabled: Boolean(lockReason) || saving || !shownAxis, title: lockReason || undefined, onClick: () => setAsking(true) },
          h(Icons.Save, { size: 16 }),
          tx("Save {shaper} at {freq} in printer.cfg", { shaper: shaperName(chosen.name), freq: formatHz(chosen.freq) }),
        ),
    ),
    h(Collapse, { open: Boolean(openParams && shaper.canMeasure && !guest) }, openParams && h(ShaperParams, { axis: openParams, params: params[openParams], defaults, onChange: (values) => changeParams(openParams, values) })),
    createPortal(
      h(ConfirmDialog, {
        open: Boolean(confirm),
        icon: h(Icons.Refresh),
        title: confirm ? tx("Measure the {axis} axis?", { axis: confirm.toUpperCase() }) : "",
        subtitle: tx("Resonance measurement"),
        message:
          (homed ? "" : tx("The printer first homes its axes. ")) +
          tx("The toolhead goes to the middle of the bed and the printer shakes loudly for a minute or two: keep the bed clear. Then choose a shaper below and save it.") +
          (confirmParams ? " " + tx("With: {settings}", { settings: confirmParams }) : ""),
        confirmLabel: tx("Measure"),
        onConfirm: () => measure(confirm),
        onCancel: () => setConfirm(null),
      }),
      document.body,
    ),
    h(ShaperSaveDialog, { open: asking && Boolean(chosen), chosen: chosen && { type: chosen.name, freq: chosen.freq }, axis: shownAxis || "x", onConfirm: save, onCancel: () => setAsking(false) }),
  );
}


/* ---- Shake&Tune (1.181.0) --------------------------------------------------------------------------------------- */

/** Shake&Tune's results and graph names from the backend: null while not read, {failed} when it does not answer. Read once, again by `reload`. */
function useTuneResults() {
  const [state, setState] = useState(null);
  const load = async () => {
    try {
      const response = await fetchFresh("/api/tune/results?kind=shaper");
      if (!response.ok) throw new Error(await responseError(response));
      const next = await response.json();
      setState((was) => (JSON.stringify(was) === JSON.stringify(next) ? was : next));
    } catch (problem) {
      setState((was) => was || { failed: problem.message || String(problem), results: [], pngs: {}, folder: null });
    }
  };
  useEffect(() => {
    load();
  }, []);
  return { state, reload: load };
}

/** The newest graph of `axis` in Shake&Tune's file names (an axis letter between separators); any newest one when no name says an axis. */
function shakeTuneGraph(names, axis) {
  const says = (name, letter) => new RegExp("(^|[_\\-.])" + letter + "([_\\-.]|$)", "i").test(name);
  const own = names.find((name) => says(name, axis));
  return own || (names.some((name) => says(name, "x") || says(name, "y")) ? null : names[0] || null);
}

const newestTuneTime = (results) => Math.max(0, ...results.map((one) => one.time || 0));
const shaperWaitMs = (wait) => (wait.tool === "wobblescope" ? WOBBLESCOPE_WAIT_MS : SHAKETUNE_WAIT_MS);
const shaperWaitReason = (wait) => (wait && wait.tool === "wobblescope" ? tx("A measurement is running: wait for its result.") : null);

/** 1.182.0: the question before «Save»: where the choice is written and, when its damping ratio is known, that it goes with it. */
function ShaperSaveDialog({ open, chosen, axis, onConfirm, onCancel }) {
  return createPortal(
    h(ConfirmDialog, {
      open,
      icon: h(Icons.Save),
      title: chosen ? tx("Save {shaper} at {freq} for {axis}?", { shaper: shaperName(chosen.type), freq: formatHz(chosen.freq), axis: axis.toUpperCase() }) : "",
      subtitle: tx("Input shaper"),
      message:
        tx("KlippEye writes it in [input_shaper] where Klipper reads it (printer.cfg, or the file it includes with that section), keeping a copy of the file first. It is applied at once. Until Klipper restarts, its next SAVE_CONFIG writes the old values back, so KlippEye then asks to restart it.") +
        (chosen && chosen.damping ? " " + tx("The damping ratio ({value}) is saved with it.", { value: shaperNumber(chosen.damping, 3) }) : ""),
      confirmLabel: tx("Save"),
      onConfirm,
      onCancel,
    }),
    document.body,
  );
}

/** Shake&Tune measures (AXES_SHAPER_CALIBRATION with its own settings); its graph and recommendations are shown, a choice is saved with its damping. */
function ShakeTuneBody({ lockReason, homedAxes, onGcode, guest, onSave, wait, setWait, busy }) {
  const { state, reload } = useTuneResults();
  const [axis, setAxis] = useState("x");
  const [params, setParams] = useState(() => storage.getJson(SHAKETUNE_PARAMS_KEY) || {});
  const [openParams, setOpenParams] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [asking, setAsking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [pick, setPick] = useState(null); // "best" | "performance"
  const homed = ["x", "y", "z"].every((name) => (homedAxes || "").includes(name));
  const latest = state ? state.results.filter((one) => one.kind === "shaper" && one.axis === axis).pop() : null;
  const choices = latest ? [{ id: "best", ...latest.best, damping: latest.damping }].concat(latest.performance ? [{ id: "performance", ...latest.performance }] : []) : [];
  const chosen = choices.find((one) => one.id === pick) || choices[0] || null;
  const graph = state && state.folder !== null && state.folder !== undefined ? shakeTuneGraph((state.pngs || {}).shaper || [], axis) : null;
  const graphUrl = graph ? phaseFileUrl("config", [state.folder, "input_shaper"].filter((part) => part && part !== ".").join("/"), graph) : null;
  const reason = lockReason || shaperWaitReason(wait);
  const choiceLabel = (one) =>
    (one.id === "performance" ? tx("For performance: {shaper} at {freq}", { shaper: shaperName(one.type), freq: formatHz(one.freq) }) : latest.performance ? tx("For low vibrations: {shaper} at {freq}", { shaper: shaperName(one.type), freq: formatHz(one.freq) }) : tx("Best shaper: {shaper} at {freq}", { shaper: shaperName(one.type), freq: formatHz(one.freq) })) +
    (one.damping ? " · ζ " + shaperNumber(one.damping, 3) : "");

  useEffect(() => setPick(null), [axis]);
  useBusyEnded(busy, reload, Boolean(wait)); // its numbers come in the console when the run ends
  useEffect(() => {
    if (wait && state && !state.failed && wait.known !== undefined && newestTuneTime(state.results) !== wait.known) setWait(null); // a newer result arrived
  }, [state]);

  const changeParams = (which, values) =>
    setParams((was) => {
      const next = { ...was, [which]: values };
      storage.set(SHAKETUNE_PARAMS_KEY, JSON.stringify(next));
      return next;
    });
  const measure = async (which) => {
    setConfirm(null);
    setOpenParams(null);
    if (reason) return toast.notice(reason);
    if (await refusedBusy()) return;
    setWait({ since: Date.now(), known: state && !state.failed ? newestTuneTime(state.results) : undefined });
    const started = () => toast.notice(tx("Measuring the {axis} axis: the printer shakes for a minute or two, then the graph appears here.", { axis: which.toUpperCase() }), 8000);
    if (!(await onGcode((homed ? "" : "G28\n") + shaperMeasureCommand(which, params[which], {}, "AXES_SHAPER_CALIBRATION", SHAKETUNE_FIELDS), started))) setWait(null);
  };
  const save = async () => {
    setAsking(false);
    if (!chosen || lockReason) return lockReason && toast.notice(lockReason);
    setSaving(true);
    await onSave(axis, chosen.type, chosen.freq, chosen.damping);
    setSaving(false);
  };
  const confirmParams = confirm ? shaperMeasureCommand(confirm, params[confirm], {}, "AXES_SHAPER_CALIBRATION", SHAKETUNE_FIELDS).split(" ").slice(2).join(" ") : "";

  return h(
    React.Fragment,
    null,
    h(
      "div",
      { className: "shaper-toolbar" },
      h(
        "div",
        { className: "oui-segmented oui-segmented--sm", role: "group", "aria-label": tx("Axis") },
        ["x", "y"].map((name) => h("button", { key: name, type: "button", className: cx(axis === name && "is-selected"), "aria-pressed": axis === name, "data-shaketune-axis": name, onClick: () => setAxis(name) }, name.toUpperCase())),
      ),
    ),
    state === null && h("div", { className: "oui-well shaper-empty" }, tx("Loading...")),
    state && state.failed && h("div", { className: "oui-well shaper-empty", "data-shaketune-failed": "1" }, state.failed),
    state && !state.failed && !latest && h("div", { className: "oui-well shaper-empty", "data-shaketune-empty": "1" }, tx("No Shake&Tune result for this axis yet: measure it below. Its numbers are read from Klipper's console and kept here.")),
    graphUrl && h(ZoomablePhoto, { src: graphUrl, title: tx("Shake&Tune graph for {axis}", { axis: axis.toUpperCase() }), className: "shaper-tune__graph" }),
    latest &&
      h(
        "div",
        { className: "shaper-advice", "data-shaketune-advice": axis },
        h("div", { className: "shaper-advice__title" }, tx("Recommended filters")),
        h(
          "div",
          { className: "shaper-tune__choices", role: "group", "aria-label": tx("Shaper to save") },
          choices.map((one) => h("button", { key: one.id, type: "button", className: cx("oui-chip", chosen && chosen.id === one.id && "is-selected"), "aria-pressed": Boolean(chosen && chosen.id === one.id), "data-shaketune-choice": one.id, onClick: () => setPick(one.id) }, choiceLabel(one))),
        ),
      ),
    h(
      "div",
      { className: "shaper-actions" },
      !guest && h(ShaperMeasureButtons, { fields: SHAKETUNE_FIELDS, params, defaults: {}, openParams, onToggle: (name) => setOpenParams((was) => (was === name ? null : name)), onMeasure: askFree(setConfirm), disabledReason: reason }),
      chosen &&
        !guest &&
        h(
          "button",
          { type: "button", className: "oui-btn oui-btn--sm oui-btn--primary", "data-shaketune-save": chosen.id, disabled: Boolean(lockReason) || saving, title: lockReason || undefined, onClick: () => setAsking(true) },
          h(Icons.Save, { size: 16 }),
          tx("Save {shaper} at {freq} in printer.cfg", { shaper: shaperName(chosen.type), freq: formatHz(chosen.freq) }),
        ),
    ),
    !guest && reason && h("div", { className: "oui-caption", "data-shaketune-lock": "1" }, reason),
    h(Collapse, { open: Boolean(openParams && !guest) }, openParams && h(ShaperParams, { axis: openParams, params: params[openParams], defaults: {}, fields: SHAKETUNE_FIELDS, note: tx("Empty: Shake&Tune's own default."), onChange: (values) => changeParams(openParams, values) })),
    createPortal(
      h(ConfirmDialog, {
        open: Boolean(confirm),
        icon: h(Icons.Refresh),
        title: confirm ? tx("Measure the {axis} axis?", { axis: confirm.toUpperCase() }) : "",
        subtitle: tx("Resonance measurement"),
        message:
          (homed ? "" : tx("The printer first homes its axes. ")) +
          tx("The toolhead goes to the middle of the bed and the printer shakes loudly for a minute or two: keep the bed clear. Then choose a shaper below and save it.") +
          (confirmParams ? " " + tx("With: {settings}", { settings: confirmParams }) : ""),
        confirmLabel: tx("Measure"),
        onConfirm: () => measure(confirm),
        onCancel: () => setConfirm(null),
      }),
      document.body,
    ),
    h(ShaperSaveDialog, { open: asking && Boolean(chosen), chosen, axis, onConfirm: save, onCancel: () => setAsking(false) }),
  );
}

/** The input shaper card: the tool that measures (a switch, only when there is a choice) and its body. A third tool is one more entry of `tools`. */
function ShaperCard({ capabilities, lockReason, homedAxes, onGcode, onRestartKlipper, busy }) {
  const guest = useAccessRole() === "guest";
  const shaper = (capabilities && capabilities.shaper) || { canMeasure: true, current: null };
  const pageUrl = usePluginPages().wobblescope; // 1.182.0: where Wobblescope's page is served; none: not installed
  const tools = [{ id: "klipper", label: "Klipper", body: ShaperKlipperBody }]
    .concat(shaper.shaketune ? [{ id: "shaketune", label: "Shake&Tune", body: ShakeTuneBody }] : [])
    .concat(pageUrl ? [{ id: "wobblescope", label: "Wobblescope", body: WobblescopeBody }] : []);
  const [toolId, setToolId] = useState(() => storage.get(SHAPER_TOOL_KEY));
  const tool = tools.find((one) => one.id === toolId) || tools[0];
  const [saved, setSaved] = useState({}); // what this page wrote, until Klipper restarts and says it
  // 1.201.7: every tool's «Save». Klipper keeps the values it read at start (and a measurement's own pick) and writes them
  // back at its next SAVE_CONFIG: the restart is offered at once, never during a print
  const [askRestart, setAskRestart] = useState(false);
  const locked = useRef(lockReason); // read when the file is written, not when «Save» was tapped
  locked.current = lockReason;
  const savedLine = useRef(""); // the question's first sentence: what was just saved
  const onScreen = useRef(true);
  useEffect(() => {
    onScreen.current = true;
    return () => (onScreen.current = false);
  }, []);
  useEffect(() => {
    if (lockReason) setAskRestart(false);
  }, [lockReason]);
  const saveShaper = async (axis, type, freq, damping) => {
    try {
      const { path, applied } = await saveAndApplyShaper(axis, type, freq, damping, onGcode);
      setSaved((was) => ({ ...was, [axis]: { type, freq } }));
      const values = { shaper: shaperName(type), freq: formatHz(freq), axis: axis.toUpperCase(), file: path };
      if (locked.current) return toast.notice(tx("{shaper} at {freq} for {axis} saved in {file}. Restart Klipper after the print, before saving anything else: until then SAVE_CONFIG writes the old values back.", values), 12000);
      const line = applied ? tx("{shaper} at {freq} for {axis} saved in {file}, and in use already.", values) : tx("{shaper} at {freq} for {axis} saved in {file}.", values);
      // the page was swiped away while the file was written: nothing is left to ask with
      if (!onScreen.current) return toast.notice(line + " " + tx("Restart Klipper before saving anything else: until then SAVE_CONFIG writes the old values back."), 12000);
      savedLine.current = line;
      setAskRestart(true); // no notice over the question: the question says it
    } catch (problem) {
      toast.notice(tx("Could not save: ") + (problem.message || String(problem)), 6000);
    }
  };
  // 1.181.0: a Shake&Tune run in progress locks both tools, across a tool switch and a reload, until its result or SHAKETUNE_WAIT_MS
  const [wait, setWaitState] = useState(() => {
    const kept = storage.getJson(SHAPER_WAIT_KEY);
    return kept && Date.now() - kept.since < shaperWaitMs(kept) ? kept : null;
  });
  const setWait = (next) => (storage.set(SHAPER_WAIT_KEY, JSON.stringify(next)), setWaitState(next));
  // 1.182.0: the end of a Wobblescope test is watched here, not in its body, so the lock goes whichever tool is open
  const [sealed, setSealed] = useState(null); // the summary of the Wobblescope session that just ended
  const followed = wait && wait.tool === "wobblescope" ? wait.id : null;
  useEffect(() => {
    if (!followed) return undefined;
    return startPolling(async () => {
      const response = await fetchFresh("/api/wobblescope/sessions/" + encodeURIComponent(followed));
      if (!response.ok) return; // 404: not sealed yet, the test still runs; any other answer: look again at the next tick
      setSealed((await response.json()).summary || {});
      setWait(null);
    }, WOBBLE_POLL_MS);
  }, [followed]);
  useEffect(() => {
    if (!wait) return undefined;
    const timer = window.setTimeout(() => setWait(null), Math.max(0, shaperWaitMs(wait) - (Date.now() - wait.since)));
    return () => window.clearTimeout(timer);
  }, [wait]);
  return h(
    Card,
    { cardId: "shaper", className: "shaper-card" },
    h(
      CardHeader,
      { title: tx("Input shaper") },
      (shaper.current || Object.keys(saved).length > 0) &&
        h(
          "span",
          { className: "oui-badge shaper-current", "data-shaper-current": "1" },
          ["x", "y"]
            .map((name) => [name, saved[name] || (shaper.current ? shaper.current[name] : null)])
            .filter(([, one]) => one)
            .map(([name, one]) => name.toUpperCase() + " " + shaperName(one.type) + " " + formatHz(one.freq))
            .join(" · "),
        ),
    ),
    tools.length > 1 &&
      h(
        "div",
        { className: "shaper-tool" },
        h(
          "div",
          { className: "oui-segmented oui-segmented--sm", role: "group", "aria-label": tx("Tool that measures") },
          tools.map((one) =>
            h(
              "button",
              {
                key: one.id,
                type: "button",
                className: cx(tool.id === one.id && "is-selected"),
                "aria-pressed": tool.id === one.id,
                "data-shaper-tool": one.id,
                onClick: () => (storage.set(SHAPER_TOOL_KEY, one.id), setToolId(one.id)),
              },
              one.label,
            ),
          ),
        ),
      ),
    h(tool.body, { key: tool.id, capabilities, lockReason: tool.id === "klipper" ? lockReason || shaperWaitReason(wait) : lockReason, homedAxes, onGcode, guest, saved, onSave: saveShaper, wait, setWait, pageUrl, sealed, setSealed, busy }),
    createPortal(
      h(ConfirmDialog, {
        open: askRestart,
        icon: h(Icons.RotateCw),
        title: tx("Restart Klipper now?"),
        subtitle: tx("Input shaper"),
        message: savedLine.current + " " + tx("Klipper still holds the old values: its next SAVE_CONFIG (a bed mesh, a Z-offset) would write them back. A restart reads the new ones. It turns the heaters off, the axes must be homed again and anything not yet saved with SAVE_CONFIG is lost."),
        confirmLabel: tx("Restart"),
        cancelLabel: tx("Later"),
        onConfirm: () => {
          setAskRestart(false);
          onRestartKlipper(false);
        },
        onCancel: () => setAskRestart(false),
      }),
      document.body,
    ),
  );
}
