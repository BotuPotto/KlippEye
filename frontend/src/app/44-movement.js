/* ============================================================================
   44 · MOVEMENT
   Jog pad (XY rings with 10 mm and 1 mm steps), Z buttons, homing buttons and
   the live X/Y/Z read-out. 1.31: the Z arrows follow the part that moves (the bed,
   or the toolhead: Settings → Motion, automatic from Klipper's configuration), and
   the pad and the Z buttons may also have 50 and 100 mm steps (at most four). Tapping an axis in the read-out opens a "go to
   position" dialog; the centre button homes everything (long press = PARK).
   Under the home row: motors off (M84) and the "Calibrate" menu (44a).
   ========================================================================== */

const LONG_PRESS_MS = 600;
const VIBRATE_MS = 50;
const GREEN = "log--ok";

/* ---------------------------------------------------------------------------
   Commands
   ------------------------------------------------------------------------- */
const feedrateFor = (axis) => (axis === "Z" ? FEEDRATE.z : FEEDRATE.xy);

/** Relative move of `delta` mm on one axis. */
const jogGcode = (axis, delta) => `G91\nG1 ${axis}${signed(delta)} F${feedrateFor(axis)}\nG90`;
/** Absolute move to `target` mm on one axis. */
const goToGcode = (axis, target) => `G90\nG1 ${axis}${target} F${feedrateFor(axis)}`;

/**
 * Motion actions. `echo(lines)` writes lines to the console view,
 * each line being { msg, color }.
 */
function useMotion(echo, capabilities) {
  const limits = (capabilities && capabilities.axisLimits) || DEFAULT_AXIS_LIMITS;
  const { settings } = useSettings();
  const zMoves = settings.motion.zMoves === "auto" ? (capabilities && capabilities.zMoves) || null : settings.motion.zMoves; // 1.139.0: null until Klipper's answer is read: the Z arrows stay off, a guess could invert them
  const xySteps = MOTION_BASE_STEPS.concat(settings.motion.xyExtra);
  const zSteps = MOTION_BASE_STEPS.concat(settings.motion.zExtra);
  const parkCommand = usePrinterFunctions().park.command; // Settings → Printer functions ("" = no park)
  const [positionDialog, setPositionDialog] = useState({ open: false, axis: null, value: "" });
  // Where the "go to position" dialog starts. As in the original dashboard this is NOT the live
  // read-out: it is the last position this page commanded (homing or a go-to), initially the
  // centre of the bed.
  const [commandedByPage, setCommanded] = useState(null);
  const commanded = commandedByPage || centrePosition(limits);

  const jog = (axis, delta) => {
    runGcode(jogGcode(axis, delta), `${axis}${signed(delta)}mm`);
  };

  const homeAxes = (axes) => {
    const gcode = axes === "XY" ? "G28 X Y" : `G28 ${axes}`;
    echo([{ msg: `${gcode} - Homing ${axes}`, color: GREEN }]);
    const axis = axes.toLowerCase();
    const centre = centrePosition(limits);
    setCommanded(axes === "XY" ? centre : (position) => ({ ...(position || centre), [axis]: centre[axis] }));
    runGcode(gcode, `⌖ ${gcode}`);
  };
  const homeAll = () => {
    setCommanded(centrePosition(limits));
    echo([{ msg: tx("G28 - Homing all axes"), color: GREEN }]);
    runGcode("G28", "⌖ G28");
  };
  const park = parkCommand
    ? () => {
        echo([{ msg: parkCommand.split("\n")[0] + " - " + tx("Park"), color: GREEN }]);
        runGcode(parkCommand, tx("Park"));
      }
    : null;
  const motorsOff = () => {
    echo([{ msg: tx("M84 - Motors off"), color: GREEN }]);
    runGcode("M84", tx("M84 - Motors disabled"));
  };

  const openPositionDialog = (axis) => setPositionDialog({ open: true, axis, value: String(commanded[axis.toLowerCase()]) });
  const closePositionDialog = () => setPositionDialog({ open: false, axis: null, value: "" });
  const setPositionValue = (value) => setPositionDialog((d) => ({ ...d, value }));

  const goToPosition = () => {
    const requested = parseFloat(positionDialog.value);
    const axis = positionDialog.axis;
    if (isNaN(requested) || !axis) return;
    const target = clamp(requested, limits[axis][0], limits[axis][1]);
    const gcode = goToGcode(axis, target);
    setCommanded((position) => ({ ...position, [axis.toLowerCase()]: target }));
    echo([{ msg: `> ${gcode.replace("\n", " ")}`, color: "log--input" }]);
    closePositionDialog();
    runGcode(gcode, `${axis} → ${target}mm`);
  };

  return { jog, homeAxes, homeAll, park, motorsOff, positionDialog, openPositionDialog, closePositionDialog, setPositionValue, goToPosition, zMoves, xySteps, zSteps };
}

/* ---------------------------------------------------------------------------
   Jog pad geometry (SVG 280 × 280, centre at 140,140)
   ------------------------------------------------------------------------- */
const PAD_CENTER = 140;
const PAD_RING_FROM = 40; // the home button sits inside (1.191.1: 44 before, the rings are thicker)
const PAD_RING_TO = 139;
const PAD_RING_GAP = 3;
/** The rings of the pad, one per step (smallest inside): { from, to, step, className }. */
function padRings(steps) {
  const width = (PAD_RING_TO - PAD_RING_FROM + PAD_RING_GAP) / steps.length;
  return steps.map((step, index) => ({
    from: PAD_RING_FROM + index * width,
    to: PAD_RING_FROM + (index + 1) * width - PAD_RING_GAP,
    step,
    className: (index % 2 === 0 ? "jog-ring-inner" : "jog-ring-outer") + " cursor-pointer",
  }));
}
/** Quadrants of each ring: which axis and direction a tap on it moves. */
const PAD_QUADRANTS = [
  { axis: "Y", sign: 1, a0: 225, a1: 315 },
  { axis: "X", sign: 1, a0: 315, a1: 405 },
  { axis: "Y", sign: -1, a0: 45, a1: 135 },
  { axis: "X", sign: -1, a0: 135, a1: 225 },
];
/** The step of each ring written on the diagonal gaps: +step up-right, −step down-left. 1.191.1 (the owner's choice): each
 * number is written across its gap (turned square to the diagonal), so it takes little room along the diagonal and the
 * numbers of two rings never touch; 1.187.2 had dropped the signs and alternated the gaps instead. */
function padStepLabels(rings, scale = 1) {
  // 1.133: in units of the 280-unit pad, drawn at about 0.85 on a 390 px phone: 12 px or more from there up
  // 1.164.2: `scale` is how much the pad is drawn at (0.72 on a 320 px phone): grow the label so it stays 12 px or more
  const size = Math.max(rings.length > 3 ? 14.5 : rings.length > 2 ? 15 : 15.5, 12.5 / scale);
  return rings.flatMap((ring) => {
    const middle = (ring.from + ring.to) / 2;
    const up = polar(middle, -45);
    const down = polar(middle, 135);
    const text = formatNumber(ring.step);
    return [
      { x: up.x, y: up.y, size, text: "+" + text, key: text + "+" },
      { x: down.x, y: down.y, size, text: "\u2212" + text, key: text + "-" },
    ];
  });
}
/** Axis letters drawn on the pad, as offsets from its centre (in the gap after the first ring). */
function padAxisLabels(rings) {
  const at = rings.length > 1 ? (rings[0].to + rings[1].from) / 2 : rings[0].to + 3;
  return [
    { text: "Y", dx: 0, dy: -at },
    { text: "-Y", dx: 0, dy: at },
    { text: "X", dx: at, dy: 0 },
    { text: "-X", dx: -at - 5, dy: 0 },
  ];
}

/** 1.115: the cuts between the quadrants are real gaps (what lies behind shows through), as wide as the step written in
 * them; their sides are parallel, so a gap is as wide near the centre as at the edge. */
const PAD_CUT = 34; // 1.191.1: wide enough for «+100» written across the gap (16 before); wider where the pad is drawn smaller
// than on a 390 px phone (0.85), as the numbers grow to stay 12 px

const polar = (radius, degrees) => {
  const radians = (degrees * Math.PI) / 180;
  return { x: PAD_CENTER + radius * Math.cos(radians), y: PAD_CENTER + radius * Math.sin(radians) };
};

/** SVG path of a ring segment between two radii and two angles, its straight sides `cut` / 2 inside the two angles'
 * lines (parallel to them: the gap between two segments is `cut` wide all along). */
function ringSegmentPath(innerRadius, outerRadius, startDeg, endDeg, cut = 0) {
  let end = endDeg;
  while (end < startDeg) end += 360;
  const largeArc = end - startDeg > 180 ? 1 : 0;
  const inset = (radius) => (Math.asin(Math.min(1, cut / 2 / radius)) * 180) / Math.PI;
  const a = polar(innerRadius, startDeg + inset(innerRadius));
  const b = polar(outerRadius, startDeg + inset(outerRadius));
  const c = polar(outerRadius, end - inset(outerRadius));
  const d = polar(innerRadius, end - inset(innerRadius));
  return `M ${a.x} ${a.y} L ${b.x} ${b.y} A ${outerRadius} ${outerRadius} 0 ${largeArc} 1 ${c.x} ${c.y} L ${d.x} ${d.y} A ${innerRadius} ${innerRadius} 0 ${largeArc} 0 ${a.x} ${a.y} Z`;
}

function JogPad({ onJog, onHomeAll, onPark, steps = MOTION_BASE_STEPS }) {
  const rings = padRings(steps);
  const padRef = useRef(null);
  const [scale, setScale] = useState(1);
  useLayoutEffect(() => {
    // the pad is scaled by CSS (a transform: no resize event for it), so measure on mount and on a window resize
    const measure = () => {
      const width = padRef.current ? padRef.current.getBoundingClientRect().width : 0;
      if (width > 0) setScale(width / 280);
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);
  const pressTimer = useRef(null);
  const wasLongPress = useRef(false);
  const stopTimer = () => {
    if (pressTimer.current) {
      clearTimeout(pressTimer.current);
      pressTimer.current = null;
    }
  };
  const keyHeld = useRef(false); // 1.201.17: Enter and Space press the home button as a finger does, hold included
  const pointerHomed = useRef(false); // the click that follows a finger's release is not a second press
  const press = () => {
    wasLongPress.current = false;
    pointerHomed.current = false;
    stopTimer();
    if (onPark) pressTimer.current = window.setTimeout(() => {
      wasLongPress.current = true;
      onPark();
      try {
        navigator.vibrate && navigator.vibrate(VIBRATE_MS);
      } catch (err) {}
    }, LONG_PRESS_MS);
  };
  const release = () => {
    stopTimer();
    if (!wasLongPress.current) onHomeAll();
    wasLongPress.current = false;
  };
  const isKey = (e) => e.key === "Enter" || e.key === " ";
  const gestures = {
    onKeyDown: (e) => {
      if (!isKey(e)) return;
      e.preventDefault();
      if (e.repeat) return;
      keyHeld.current = true;
      press();
    },
    onKeyUp: (e) => {
      if (!isKey(e)) return;
      e.preventDefault();
      if (!keyHeld.current) return; // pressed somewhere else (a dialog that closed on this key)
      keyHeld.current = false;
      release();
    },
    onBlur: () => {
      if (!keyHeld.current) return; // a finger's hold goes on: its release must still know it was held
      keyHeld.current = false;
      stopTimer();
    },
    // a screen reader's activate comes as a click with no pointer and no key
    onClick: (e) => {
      if (e.detail === 0 && !pointerHomed.current) onHomeAll();
      pointerHomed.current = false;
    },
    onPointerDown: (e) => {
      press();
      try {
        e.currentTarget.setPointerCapture?.(e.pointerId);
      } catch (err) {}
    },
    onPointerUp: (e) => {
      try {
        e.currentTarget.releasePointerCapture?.(e.pointerId);
      } catch (err) {}
      pointerHomed.current = true;
      release();
    },
    onPointerCancel: () => {
      stopTimer();
      wasLongPress.current = false;
    },
    onPointerLeave: () => {
      stopTimer();
      wasLongPress.current = false;
    },
    onContextMenu: (e) => e.preventDefault(),
  };

  const ringSegments = (ring) =>
    PAD_QUADRANTS.map((q) =>
      h("path", {
        key: `ring${ring.step}-${q.axis}${q.sign}`,
        d: ringSegmentPath(ring.from, ring.to, q.a0, q.a1, PAD_CUT * Math.max(1, 0.85 / scale)),
        className: ring.className,
        "data-jog": q.axis + (q.sign > 0 ? "+" : "-") + ring.step,
        role: "button",
        tabIndex: 0,
        "aria-label": q.axis + " " + (q.sign > 0 ? "+" : "\u2212") + formatNumber(ring.step),
        onClick: () => onJog(q.axis, q.sign * ring.step),
        onKeyDown: (e) => {
          if (e.key !== "Enter" && e.key !== " ") return;
          e.preventDefault();
          if (!e.repeat) onJog(q.axis, q.sign * ring.step);
        },
      }),
    );

  return h(
    "div",
    { ref: padRef, className: "jog-pad relative w-[280px] h-[280px] shrink-0" },
    h(
      "svg",
      { width: "280", height: "280", viewBox: "0 0 280 280", className: "absolute inset-0 w-full h-full select-none" },
      rings.map(ringSegments),
      padStepLabels(rings, scale).map((label) =>
        h(
          "text",
          {
            key: label.key,
            x: String(label.x),
            y: String(label.y),
            textAnchor: "middle",
            dominantBaseline: "central",
            className: "jog-ring-num",
            style: { fontSize: label.size + "px" },
            transform: `rotate(45 ${label.x} ${label.y})`,
          },
          label.text,
        ),
      ),
    ),
    padAxisLabels(rings).map((label) =>
      h(
        "div",
        {
          key: label.text,
          className: "absolute left-1/2 top-1/2 pointer-events-none select-none",
          style: { transform: `translate(-50%, -50%) translate(${label.dx}px, ${label.dy}px)` },
        },
        h("span", { className: "pad-axis" }, label.text),
      ),
    ),
    h(
      "button",
      {
        ...gestures,
        className:
          "jog-home absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full flex items-center justify-center select-none touch-manipulation",
        "aria-label": tx("Home all - long press PARK"),
      },
      h(Svg, { size: 26, strokeWidth: "2", stroke: "currentColor" }, h("path", { d: HOUSE_PATH }), h("path", { d: "M9 21V14H15V21" })),
    ),
  );
}

/**
 * The Z buttons, the biggest step at the ends. The arrows show where the part that moves goes: on a printer whose bed moves
 * (most CoreXY) ↑ brings the bed up, towards the nozzle (Z−); where the toolhead moves (Voron 2.4, i3 style) ↑ lifts the
 * toolhead (Z+). 1.31
 */
function zButtons(steps, zMoves) {
  const upSign = zMoves === "toolhead" ? 1 : -1;
  const biggest = steps[steps.length - 1];
  const up = steps.slice().reverse().map((step) => ({ label: "↑ " + formatNumber(step), delta: upSign * step, big: step >= 10 && step === biggest }));
  const down = steps.map((step) => ({ label: "↓ " + formatNumber(step), delta: -upSign * step, big: step >= 10 && step === biggest }));
  return { up, down };
}

function ZControls({ onJog, steps = MOTION_BASE_STEPS, zMoves = null }) {
  const { up, down } = zButtons(steps, zMoves);
  const compact = steps.length > 2;
  const button = (spec) =>
    h("button", { key: spec.label, disabled: !zMoves, onClick: () => onJog("Z", spec.delta), title: "Z" + signed(spec.delta), "data-z": signed(spec.delta), className: cx("z-btn", spec.big && "z-btn--big", compact && "z-btn--compact") }, spec.label);
  return h(
    "div",
    { className: "flex flex-col items-center gap-2 z-controls", "data-z-moves": zMoves || "" },
    h("div", { className: "oui-label mb-1 z-controls__title" }, "Z", h("span", { className: "z-controls__part" }, zMoves === "toolhead" ? tx("toolhead") : zMoves === "bed" ? tx("bed") : "")),
    up.map(button),
    h("div", { className: "z-divider" }),
    down.map(button),
  );
}

/* ---------------------------------------------------------------------------
   Live X / Y / Z read-out
   Each axis letter is blue (the home button's colour) once homed, grey otherwise; the value
   shows "-" until the axis is homed.
   ------------------------------------------------------------------------- */
const AXES = ["X", "Y", "Z"];

function PositionReadout({ position, homedAxes, onPickAxis }) {
  const value = (axis) => (position ? position[axis.toLowerCase()] : null); // 1.201.6: «–» until read
  const isHomed = (axis) => (homedAxes || "").includes(axis.toLowerCase());
  const axisState = (axis) => (homedAxes === undefined ? "" : isHomed(axis) ? "is-homed" : "is-unhomed");

  return h(
    "div",
    { className: "position-readout" },
    h(
      "div",
      { className: "grid grid-cols-3 gap-2" },
      AXES.map((axis) =>
        h(
          "button",
          { key: axis, onClick: () => onPickAxis(axis), className: cx("axis-tile", axisState(axis)), title: tx("Tap to move ") + axis },
          h("span", { id: `pos${axis}Label`, className: "axis-tile__name" }, axis + ":"),
          h("span", { className: "axis-tile__value" }, position && !isHomed(axis) ? "-" : formatNumber(value(axis), 1)),
        ),
      ),
    ),
    h("div", { className: "oui-caption text-center mt-2 ui-hint" }, tx("Tap X/Y/Z to move to a position")),
  );
}

const HOME_BUTTONS = [
  { axes: "X" },
  { axes: "Y" },
  { axes: "XY" },
  { axes: "Z" },
];

/** Motors off, and the calibration menu when the printer has something to offer there. */
function MovementActions({ motion, bedTools, lockReason }) {
  return h(
    "div",
    { className: "movement-actions" },
    h("button", { className: "oui-btn", disabled: Boolean(lockReason), title: lockReason || tx("Disable the motors (M84)"), onClick: motion.motorsOff }, h(Icons.Power), tx("Motors off")),
    bedTools.tools.length > 0 && h(BedToolsMenuButton, { bedTools }),
  );
}

function MovementCard({ position, homedAxes, motion, bedTools, lockReason }) {
  return h(
    Card,
    { cardId: "movement" },
    h(CardHeader, { title: tx("Motion") }),
    h(PositionReadout, { position, homedAxes, onPickAxis: motion.openPositionDialog }),
    h(
      "div",
      { className: "flex items-center gap-6 justify-center my-3" },
      h(JogPad, { onJog: motion.jog, onHomeAll: motion.homeAll, onPark: motion.park, steps: motion.xySteps }),
      h(ZControls, { onJog: motion.jog, steps: motion.zSteps, zMoves: motion.zMoves }),
    ),
    h(
      "div",
      { className: "grid grid-cols-4" },
      HOME_BUTTONS.map((spec) =>
        h("button", { key: spec.axes, onClick: () => motion.homeAxes(spec.axes), className: "home-btn" }, h(Icons.House, { size: 18 }), h("span", null, tx("Home {axes}", { axes: spec.axes }))),
      ),
    ),
    h(MovementActions, { motion, bedTools, lockReason }),
  );
}

/* ---------------------------------------------------------------------------
   "Go to position" dialog
   ------------------------------------------------------------------------- */
function PositionDialog({ dialog, onChange, onClose, onConfirm }) {
  const inputRef = useRef(null);
  useEffect(() => {
    if (!dialog.open) return;
    const timer = setTimeout(() => inputRef.current && inputRef.current.focus(), 100);
    return () => clearTimeout(timer);
  }, [dialog.open]);

  if (!dialog.open) return null;
  return h(
    Layer,
    { className: "modal", label: tx("Set ") + dialog.axis + tx(" - Go to position"), onClose: onClose },
    h(
      "div",
      { className: "modal-card", onClick: (e) => e.stopPropagation() },
      h("div", { className: "dialog-title mb-4" }, tx("Set "), dialog.axis, tx(" - Go to position")),
      h("input", {
        ref: inputRef,
        autoFocus: true,
        type: "number",
        step: "0.1",
        inputMode: "decimal",
        value: dialog.value,
        onChange: (e) => onChange(e.target.value),
        onKeyDown: (e) => e.key === "Enter" && onConfirm(),
        className: "oui-field oui-field--num modal-input",
      }),
      h("div", { className: "oui-caption mt-2" }, tx("Enter an absolute position in mm")),
      h(
        "div",
        { className: "oui-btn-row mt-5" },
        h("button", { onClick: onClose, className: "oui-btn" }, tx("Cancel")),
        h("button", { onClick: onConfirm, className: "oui-btn oui-btn--primary" }, tx("Go")),
      ),
    ),
  );
}
