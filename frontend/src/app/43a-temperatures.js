/* ============================================================================
   43a · TEMPERATURES: EVERY SENSOR AND THE CHART (1.43, roadmap 6d part 2)
   Every heater and sensor Klipper has
   (nozzles, bed, heater_generic, temperature_sensor, temperature_fan; a name
   starting with _ stays hidden), each with its temperature, target and power,
   and a chart of the last minutes: the temperature as a line, the target as a
   dashed line of the same colour. A tap on a name hides or shows its lines (kept
   on this device); a tap on a target changes it. The history starts with what
   Moonraker kept (/server/temperature_store, a sample a second for 20 minutes)
   and goes on with a reading every TEMP_POLL_MS while the card is on screen.
   ========================================================================== */

const TEMP_TICK_MIN_PX = 52; // room a clock time (12:34) needs under the chart
const TEMP_POLL_MS = 2000;
const TEMP_KEEP_MS = 20 * 60 * 1000; // what is kept (Moonraker keeps 20 minutes too)
const TEMP_GAP_MS = 10000; // back on screen after longer than this: Moonraker's history is read again
const TEMP_RANGES = [5, 10, 20]; // minutes the chart can show
const TEMP_HIDDEN_KEY = "ke_temp_hidden";
const TEMP_RANGE_KEY = "ke_temp_range";
/** The series colours, in a fixed order (the dark steps of a palette checked for colour blindness): a sensor keeps its colour. */
const TEMP_COLORS = [1, 2, 3, 4, 5, 6, 7, 8].map((i) => "var(--oui-chart-" + i + ")");

/* ---------------------------------------------------------------------------
   Which objects, and their names
   ------------------------------------------------------------------------- */
// Rule written twice: PRINTER_TEMP_OBJECT in backend/klippeye_backend.py (what /api/printer?with= accepts); change both.
const TEMP_OBJECT = /^(extruder\d*|heater_bed|heater_generic .+|temperature_sensor .+|temperature_fan .+)$/; // a name may have spaces
const isTempObject = (name) => TEMP_OBJECT.test(name) && !/^\S+ _/.test(name);
/** Has a target (and a power): the heaters and the temperature fans. */
const hasTarget = (name) => /^(extruder\d*|heater_bed|heater_generic |temperature_fan )/.test(name);
const hasPower = (name) => /^(extruder\d*|heater_bed|heater_generic )/.test(name);

/** "Nozzle", "Nozzle 2", "Bed", "Chamber" (from "temperature_sensor chamber"). */
function tempLabel(name) {
  if (name === "extruder") return tx("Nozzle");
  const nozzle = name.match(/^extruder(\d+)$/);
  if (nozzle) return tx("Nozzle") + " " + (Number(nozzle[1]) + 1);
  if (name === "heater_bed") return tx("Bed");
  const own = name.split(" ").slice(1).join(" ").replace(/_/g, " ");
  return own.charAt(0).toUpperCase() + own.slice(1);
}

/** The order of the list and of the colours: nozzles, bed, other heaters, fans, sensors (each by name). */
function tempOrder(names) {
  const rank = (name) => (/^extruder/.test(name) ? 0 : name === "heater_bed" ? 1 : /^heater_generic/.test(name) ? 2 : /^temperature_fan/.test(name) ? 3 : 4);
  return names.slice().sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}

/** The G-code that sets the target of `name` to `value` °C (0 switches it off). */
function tempTargetGcode(name, value) {
  const target = Math.max(0, Number(value) || 0); // decimals as typed (205.5)
  if (name === "extruder") return "M104 T0 S" + target; // T0: without it Klipper heats the extruder in use
  if (name === "heater_bed") return "M140 S" + target;
  const known = gcodeName(name.split(" ")[0], name.replace(/^\S+ /, ""));
  if (/^temperature_fan /.test(name)) return "SET_TEMPERATURE_FAN_TARGET TEMPERATURE_FAN=" + known + " TARGET=" + target;
  return "SET_HEATER_TEMPERATURE HEATER=" + known + " TARGET=" + target;
}

/* ---------------------------------------------------------------------------
   The history: one store for the whole page (the chart keeps it when the
   card leaves the screen and comes back)
   { names, times: [ms], data: { name: { temp: [], target: [], power: [] } }, latest: { name: { temp, target, power } }, maxTemp: { name } }
   ------------------------------------------------------------------------- */
const tempHistory = (() => {
  const listeners = new Set();
  let state = { names: [], times: [], data: {}, latest: {}, maxTemp: {}, ready: false, error: null };
  let users = 0;
  let stopPolling = null;
  let lastSample = 0;
  const emit = () => listeners.forEach((fn) => fn());
  const set = (next) => {
    state = next;
    emit();
  };

  const trim = (times, data) => {
    const first = times.findIndex((time) => time >= times[times.length - 1] - TEMP_KEEP_MS);
    if (first <= 0) return;
    times.splice(0, first);
    Object.values(data).forEach((series) => ["temp", "target", "power"].forEach((key) => series[key].splice(0, first)));
  };

  /** Moonraker's own history (a sample a second), ending now. */
  async function load() {
    const names = tempOrder((await moonraker.objectsList()).filter(isTempObject));
    let stored = {};
    try {
      const response = await fetchFresh("/server/temperature_store?include_monitors=false");
      if (response.ok) stored = (await response.json()).result || {};
    } catch (error) {}
    const length = Math.max(0, ...names.map((name) => ((stored[name] || {}).temperatures || []).length));
    const now = Date.now();
    const times = Array.from({ length }, (_, index) => now - (length - 1 - index) * 1000);
    const data = {};
    for (const name of names) {
      const entry = stored[name] || {};
      const pad = (list) => {
        const values = Array.isArray(list) ? list.slice(-length) : [];
        return Array(length - values.length).fill(null).concat(values);
      };
      data[name] = { temp: pad(entry.temperatures), target: pad(entry.targets), power: pad(entry.powers) };
    }
    // 1.201.6: after a restart Moonraker's store starts with zeros: not readings, not drawn
    let empty = 0;
    while (empty < length && names.every((name) => !data[name].temp[empty])) empty++;
    times.splice(0, empty);
    for (const name of names) for (const list of Object.values(data[name])) list.splice(0, empty);
    let maxTemp = state.maxTemp;
    try {
      const settings = (await moonraker.configfile("settings")).settings || {};
      maxTemp = {};
      for (const name of names) {
        const section = settings[name.toLowerCase()] || settings[name]; // Klipper lists them in lower case
        if (section && section.max_temp) maxTemp[name] = Number(section.max_temp);
      }
    } catch (error) {}
    printerSnapshot.sensors = names.filter((name) => name !== "extruder" && name !== "heater_bed"); // these two are in every snapshot
    set({ ...state, names, times, data, maxTemp, ready: true, error: null });
  }

  /** One reading from the printer snapshot (the same read as the heaters' tiles; 1.198.15: no read of its own). */
  async function sample(snapshot) {
    const { names } = state;
    const status = snapshot.raw || {};
    if (!names.length || (printerSnapshot.sensors.length && !printerSnapshot.sensors.some((name) => status[name]))) return; // the sensors of a new list come with the next read
    const now = Date.now();
    if (now - lastSample > TEMP_GAP_MS && lastSample) return load().then(() => (lastSample = Date.now()));
    lastSample = now;
    const times = state.times.concat(now);
    const data = {};
    const latest = {};
    for (const name of names) {
      const reading = status[name] || {};
      const series = state.data[name] || { temp: Array(state.times.length).fill(null), target: Array(state.times.length).fill(null), power: Array(state.times.length).fill(null) };
      const pick = (value) => (typeof value === "number" && isFinite(value) ? value : null);
      latest[name] = { temp: pick(reading.temperature), target: pick(reading.target), power: pick(reading.power) };
      data[name] = { temp: series.temp.concat(latest[name].temp), target: series.target.concat(latest[name].target), power: series.power.concat(latest[name].power) };
    }
    trim(times, data);
    set({ ...state, times, data, latest });
  }

  return {
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    snapshot: () => state,
    /** A card on screen: reading starts (and stops when the last one leaves). */
    use() {
      users++;
      if (users === 1) {
        let loading = null;
        const start = async () => {
          try {
            if (!state.ready || Date.now() - lastSample > TEMP_GAP_MS) await load();
            lastSample = Date.now();
          } catch (error) {
            set({ ...state, error: error.message || tx("Error") });
          }
        };
        let lastTry = 0;
        const look = (snapshot) => {
          if (loading) return;
          if (!state.ready) {
            if (Date.now() - lastTry < TEMP_POLL_MS - 200) return; // not read yet: a new try every TEMP_POLL_MS
            lastTry = Date.now();
            loading = start().finally(() => (loading = null));
          } else if (Date.now() - lastSample >= TEMP_POLL_MS - 200) loading = sample(snapshot).catch(noop).finally(() => (loading = null)); // a reading every TEMP_POLL_MS
        };
        loading = start().finally(() => (loading = null));
        stopPolling = printerSnapshot.subscribe(look);
      }
      return () => {
        users--;
        if (users === 0 && stopPolling) {
          stopPolling();
          stopPolling = null;
          printerSnapshot.sensors = [];
        }
      };
    },
  };
})();

function useTempHistory() {
  useEffect(() => tempHistory.use(), []);
  return useSyncExternalStore(tempHistory.subscribe, tempHistory.snapshot);
}

/** A small per-device store: the hidden series and the minutes shown. */
function useTempView() {
  const [hidden, setHidden] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(TEMP_HIDDEN_KEY) || "[]");
    } catch (e) {
      return [];
    }
  });
  const [range, setRange] = useState(() => {
    try {
      const minutes = Number(localStorage.getItem(TEMP_RANGE_KEY));
      return TEMP_RANGES.includes(minutes) ? minutes : 10;
    } catch (e) {
      return 10;
    }
  });
  const remember = (key, value) => {
    try {
      localStorage.setItem(key, typeof value === "string" ? value : JSON.stringify(value));
    } catch (e) {}
  };
  return {
    hidden,
    range,
    toggle(name) {
      const next = hidden.includes(name) ? hidden.filter((one) => one !== name) : hidden.concat(name);
      setHidden(next);
      remember(TEMP_HIDDEN_KEY, next);
    },
    setRange(minutes) {
      setRange(minutes);
      remember(TEMP_RANGE_KEY, String(minutes));
    },
  };
}

/* ---------------------------------------------------------------------------
   The chart
   ------------------------------------------------------------------------- */
const TEMP_CHART_HEIGHT = 210;
const TEMP_PAD = { left: 34, right: 10, top: 10, bottom: 22 };

/** The width of an element, followed as it changes. */
function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return undefined;
    setWidth(element.clientWidth);
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(() => setWidth(element.clientWidth));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

/** The index of the last time at or before `time` (times sorted). */
function indexAt(times, time) {
  let low = 0;
  let high = times.length - 1;
  if (high < 0) return -1;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (times[middle] <= time) low = middle;
    else high = middle - 1;
  }
  return low;
}

const tickTime = (time) => new Date(time).toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" });

function TemperatureChart({ history, view, colors }) {
  const [boxRef, width] = useWidth();
  const [pointer, setPointer] = useState(null); // the time under the pointer, or null
  const { times, data } = history;
  const shown = history.names.filter((name) => !view.hidden.includes(name));
  const end = times.length ? times[times.length - 1] : Date.now();
  const start = end - view.range * 60000;
  const first = Math.max(0, indexAt(times, start));
  let top = 0;
  for (const name of shown) {
    const series = data[name];
    if (!series) continue;
    for (let i = first; i < times.length; i++) {
      if (series.temp[i] > top) top = series.temp[i];
      if (series.target[i] > top) top = series.target[i];
    }
  }
  const step = top + 10 > 150 ? 50 : 25;
  const yMax = Math.max(step * 2, Math.ceil((top + 10) / step) * step);
  const plotW = Math.max(0, width - TEMP_PAD.left - TEMP_PAD.right);
  const plotH = TEMP_CHART_HEIGHT - TEMP_PAD.top - TEMP_PAD.bottom;
  // 1.69: back to time running left to right (now on the right), with the clock time under each mark
  const x = (time) => TEMP_PAD.left + ((time - start) / (end - start)) * plotW;
  const y = (value) => TEMP_PAD.top + (1 - value / yMax) * plotH;
  const path = (values) => {
    if (!values) return "";
    let d = "";
    let pen = false;
    for (let i = first; i < times.length; i++) {
      const value = values[i];
      if (value === null || value === undefined) {
        pen = false;
        continue;
      }
      d += (pen ? "L" : "M") + x(times[i]).toFixed(1) + " " + y(value).toFixed(1);
      pen = true;
    }
    return d;
  };
  const ticks = [];
  for (let value = 0; value <= yMax; value += step) ticks.push(value);
  // 1.75: the marks sit on round clock times (every 1, 2 or 4 minutes) and slide to the left with the lines; on a narrow
  // chart one mark in two. A time too close to an edge to be read whole is left out.
  let tickStep = (view.range / 5) * 60000;
  // 1.201.6: further apart when the clock's words are wider («12:00 PM»): about 7 px a character at 12 px, and a gap
  const tickPx = Math.max(TEMP_TICK_MIN_PX, tickTime(end).length * 7 + 8);
  while (plotW > 0 && (plotW / (end - start)) * tickStep < tickPx) tickStep *= 2;
  const tickTimes = [];
  for (let time = Math.ceil(start / tickStep) * tickStep; time <= end; time += tickStep) {
    const px = x(time);
    if (px - TEMP_PAD.left >= tickPx / 2 - 4 && width - TEMP_PAD.right - px >= tickPx / 2 - 4) tickTimes.push(time);
  }
  const at = pointer !== null ? indexAt(times, pointer) : -1;
  const move = (event) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const px = event.clientX - rect.left;
    if (px < TEMP_PAD.left || !times.length) return setPointer(null);
    setPointer(Math.min(end, start + ((px - TEMP_PAD.left) / plotW) * (end - start)));
  };
  const tooltipLeft = at >= 0 ? x(times[at]) : 0;
  return h(
    "div",
    { className: "temp-chart", ref: boxRef, "data-samples": times.length, "data-end": end },
    width > 0 &&
      h(
        "svg",
        {
          className: "temp-chart__svg",
          "data-no-swipe": "",
          width,
          height: TEMP_CHART_HEIGHT,
          role: "img",
          "aria-label": tx("Temperatures of the last {count} minutes", { count: view.range }),
          onPointerMove: move,
          onPointerDown: move,
          onPointerLeave: () => setPointer(null),
        },
        ticks.map((value) =>
          h(
            "g",
            { key: "y" + value },
            h("line", { className: "temp-chart__grid", x1: TEMP_PAD.left, x2: width - TEMP_PAD.right, y1: y(value), y2: y(value) }),
            h("text", { className: "temp-chart__tick", x: TEMP_PAD.left - 6, y: y(value) + 4, textAnchor: "end" }, value + "°"),
          ),
        ),
        tickTimes.map((time) =>
          h(
            "g",
            { key: "x" + time },
            h("line", { className: "temp-chart__grid temp-chart__grid--time", x1: x(time), x2: x(time), y1: TEMP_PAD.top, y2: TEMP_PAD.top + plotH }),
            h("text", { className: "temp-chart__tick", "data-time": time, x: x(time), y: TEMP_CHART_HEIGHT - 6, textAnchor: "middle" }, tickTime(time)),
          ),
        ),
        shown.map((name) =>
          data[name] && hasTarget(name)
            ? h("path", { key: "t" + name, className: "temp-chart__target", d: path(data[name].target), stroke: colors[name], "data-series-target": name })
            : null,
        ),
        shown.map((name) => (data[name] ? h("path", { key: "v" + name, className: "temp-chart__line", d: path(data[name].temp), stroke: colors[name], "data-series": name }) : null)),
        at >= 0 && h("line", { className: "temp-chart__cursor", x1: tooltipLeft, x2: tooltipLeft, y1: TEMP_PAD.top, y2: TEMP_PAD.top + plotH }),
        at >= 0 &&
          shown.map((name) =>
            data[name] && data[name].temp[at] !== null && data[name].temp[at] !== undefined ? h("circle", { key: "c" + name, className: "temp-chart__dot", cx: tooltipLeft, cy: y(data[name].temp[at]), r: 4, fill: colors[name] }) : null,
          ),
      ),
    at >= 0 &&
      h(
        "div",
        { className: cx("temp-chart__tip", tooltipLeft > width / 2 && "is-left"), style: { left: tooltipLeft + "px" } },
        h("div", { className: "temp-chart__tip-time" }, new Date(times[at]).toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit", second: "2-digit" })),
        shown.map((name) => {
          const series = data[name];
          if (!series || series.temp[at] === null || series.temp[at] === undefined) return null;
          const target = series.target[at];
          return h(
            "div",
            { key: name, className: "temp-chart__tip-row" },
            h("span", { className: "temp-key", style: { background: colors[name] } }),
            h("span", { className: "temp-chart__tip-name" }, tempLabel(name)),
            h("b", null, formatNumber(series.temp[at], 1) + "°"),
            hasTarget(name) && target > 0 ? h("span", { className: "temp-chart__tip-target" }, "/ " + Math.round(target) + "°") : null,
          );
        }),
      ),
  );
}

/* ---------------------------------------------------------------------------
   The list and the target editor
   ------------------------------------------------------------------------- */
/** The number typed in a temperature window («215», «60,5»); null for an empty box, letters, below 0 or over the heater's max. */
function tempTargetNumber(text, max) {
  const number = parseDecimal(text);
  return isFinite(number) && number >= 0 && (!max || number <= max) ? number : null;
}

function TempTargetDialog({ name, value, max, onClose }) {
  const [text, setText] = useState(value > 0 ? String(value) : "");
  const number = tempTargetNumber(text, max);
  const valid = number !== null;
  const send = (target) => {
    runGcode(tempTargetGcode(name, target));
    onClose();
  };
  return h(
    Layer,
    { className: "confirm-overlay", label: tempLabel(name), onClose: onClose },
    h(
      "div",
      { className: "confirm-card temp-target", onClick: (e) => e.stopPropagation() },
      h("div", { className: "dialog-title" }, tempLabel(name)),
      h("div", { className: "dialog-sub" }, max ? tx("Target, up to {max} °C", { max }) : tx("Target")),
      h(
        "form",
        {
          className: "temp-target__form",
          onSubmit: (event) => {
            event.preventDefault();
            if (valid) send(number);
          },
        },
        h("input", { className: "oui-field temp-target__input", type: "number", inputMode: "decimal", step: "any", min: 0, max: max || undefined, value: text, autoFocus: true, "aria-label": tx("Target"), onChange: (event) => setText(event.target.value) }),
        h("span", { className: "temp-target__unit" }, "°C"),
      ),
      max && !valid && text !== "" && h("div", { className: "oui-caption temp-target__error" }, tx("From {min} to {max}", { min: 0, max })),
      h(
        "div",
        { className: "oui-btn-row" },
        h("button", { type: "button", className: "oui-btn", onClick: () => send(0) }, tx("Switch off")),
        h("button", { type: "button", className: "oui-btn oui-btn--primary", disabled: !valid, onClick: () => send(number) }, tx("Set")),
      ),
    ),
  );
}

function TemperatureRow({ name, reading, color, hidden, onToggle, onEdit }) {
  const fmt = (value) => (value === null || value === undefined ? "--" : formatNumber(value, 1) + "°");
  const targetText = reading.target > 0 ? formatNumber(reading.target) + "°" : tx("off");
  return h(
    "div",
    { className: cx("temp-row", hidden && "is-hidden"), "data-temp": name },
    h(
      "button",
      { type: "button", className: "temp-row__name", "aria-pressed": !hidden, title: hidden ? tx("Show in the chart") : tx("Hide from the chart"), onClick: onToggle },
      h("span", { className: "temp-key", style: { background: hidden ? "transparent" : color, borderColor: color } }),
      h("span", { className: "temp-row__label" }, tempLabel(name)),
    ),
    h("span", { className: "temp-row__power" }, hasPower(name) && reading.power !== null && reading.power !== undefined ? Math.round(reading.power * 100) + "%" : ""),
    h("span", { className: "temp-row__value" }, fmt(reading.temp)),
    hasTarget(name)
      ? h("button", { type: "button", className: "temp-row__target", "aria-label": targetText + ", " + tx("Change the target of {name}", { name: tempLabel(name) }), onClick: onEdit }, targetText)
      : h("span", { className: "temp-row__target temp-row__target--none" }),
  );
}

/**
 * 1.75: the snowflake in the card's title: every heater off at once (Klipper's TURN_OFF_HEATERS). While a print runs it
 * asks first (the print would go on with cold heaters).
 */
async function coolDown(ask) {
  const status = await moonraker.queryObjects("print_stats").catch(() => ({}));
  const state = (status.print_stats || {}).state;
  if (!state) return ask("unknown"); // it might be printing
  if (state === "printing" || state === "paused") return ask("printing");
  sendCoolDown();
}
function sendCoolDown() {
  runGcode("TURN_OFF_HEATERS", tx("Heaters off"));
}

function TemperatureCard({ onEditTemperature }) {
  const history = useTempHistory();
  const view = useTempView();
  const [editing, setEditing] = useState(null);
  const [askingCool, setAskingCool] = useState(false);
  const colors = {};
  history.names.forEach((name, index) => (colors[name] = TEMP_COLORS[index % TEMP_COLORS.length]));
  const latest = (name) => {
    if (history.latest[name]) return history.latest[name];
    const series = history.data[name];
    const last = history.times.length - 1;
    return series && last >= 0 ? { temp: series.temp[last], target: series.target[last], power: series.power[last] } : {};
  };
  const edit = (name) => {
    // the nozzle and the bed keep the dialog of the heater tiles (with its presets)
    if (name === "extruder" && onEditTemperature) return onEditTemperature("hotend", latest(name).target || 0);
    if (name === "heater_bed" && onEditTemperature) return onEditTemperature("bed", latest(name).target || 0);
    setEditing(name);
  };
  // the dialog sits next to the card, not in it: a card's glass (backdrop-filter) would hold a fixed overlay inside it
  return h(
    React.Fragment,
    null,
    h(
    Card,
    { cardId: "temps", className: "temp-card" },
    h(
      CardHeader,
      { title: tx("Temperatures") },
      h(
        "div",
        { className: "temp-tools" },
        h(
          "div",
          { className: "oui-segmented oui-segmented--sm temp-ranges", role: "group", "aria-label": tx("Minutes shown") },
          TEMP_RANGES.map((minutes) => h("button", { key: minutes, type: "button", className: cx(view.range === minutes && "is-selected"), "aria-pressed": view.range === minutes, "data-range": minutes, onClick: () => view.setRange(minutes) }, minutes + " " + tx("min"))),
        ),
        h("button", { type: "button", className: "oui-btn oui-btn--icon oui-btn--sm temp-cool", "aria-label": tx("Turn every heater off"), title: tx("Turn every heater off"), "data-cool-down": "1", onClick: () => coolDown(setAskingCool) }, h(Icons.Snowflake, { size: 18 })),
      ),
    ),
    history.error && !history.ready
      ? h("div", { className: "oui-caption" }, history.error)
      : !history.ready
        ? h("div", { className: "oui-caption" }, tx("Loading..."))
        : h(
            React.Fragment,
            null,
            h(TemperatureChart, { history, view, colors }),
            h(
              "div",
              { className: "temp-list" },
              h("div", { className: "temp-row temp-row--head", "aria-hidden": "true" }, h("span", null, tx("Sensor")), h("span", null, tx("Power")), h("span", null, tx("Now")), h("span", null, tx("Target"))),
              history.names.map((name) => h(TemperatureRow, { key: name, name, reading: latest(name), color: colors[name], hidden: view.hidden.includes(name), onToggle: () => view.toggle(name), onEdit: () => edit(name) })),
            ),
            h("div", { className: "oui-caption temp-hint ui-hint" }, tx("Tap a name to hide or show its lines; tap a target to change it. Dashed: the target.")),
          ),
    ),
    h(Presence, null, editing && h(TempTargetDialog, { name: editing, value: latest(editing).target, max: history.maxTemp[editing], onClose: () => setEditing(null) })),
    h(ConfirmDialog, {
      open: askingCool,
      tone: "danger",
      icon: h(Icons.Snowflake),
      title: tx("Turn every heater off?"),
      subtitle: askingCool === "unknown" ? undefined : tx("A print is running"),
      message: askingCool === "unknown" ? tx("A print may be running. Every heater goes off.") : tx("The nozzle and the bed cool down while the print goes on: it will most likely fail."),
      confirmLabel: tx("Turn off"),
      onConfirm: () => {
        setAskingCool(false);
        sendCoolDown();
      },
      onCancel: () => setAskingCool(false),
    }),
  );
}
