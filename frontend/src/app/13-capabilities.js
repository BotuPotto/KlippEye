/* ============================================================================
   13 · PRINTER CAPABILITIES
   What this particular printer can do, read once from Klipper: which config
   sections exist ([screws_tilt_adjust], [axis_twist_compensation], ...), which
   G-code commands are registered (CARTOGRAPHER_AXIS_TWIST_COMPENSATION,
   Z_OFFSET_APPLY_PROBE, QUERY_PROBE, ...) and what drives the Z endstop.
   Features use it to offer only what the machine understands.
   ========================================================================== */

const CAPABILITIES_RETRY_MS = 5000;

/** Cartographer's own, fully automatic axis twist calibration (scan + touch). Klipper's stock
 *  AXIS_TWIST_COMPENSATION_CALIBRATE needs the paper test at each point (a manual probe session): since 1.33.1 the
 *  dashboard drives it too (44a-bed-tools.js, ManualProbeSheet), when there is no Cartographer. */
const CARTOGRAPHER_TWIST_COMMAND = "CARTOGRAPHER_AXIS_TWIST_COMPENSATION";
const KLIPPER_TWIST_COMMAND = "AXIS_TWIST_COMPENSATION_CALIBRATE";
/** Config sections that provide a Z probe (the last, `probe_eddy_current <name>`, is matched by prefix). */
const PROBE_SECTIONS = ["probe", "bltouch", "smart_effector", "cartographer", "scanner", "beacon"];

/**
 * While Klipper cannot be asked (it is starting, or the page just opened) nothing is hidden:
 * every feature is offered and Klipper has the last word. `known` turns true on the first answer.
 */
const UNKNOWN_CAPABILITIES = {
  known: false,
  screwsTilt: true,
  screwLayout: [],
  twistCommand: CARTOGRAPHER_TWIST_COMMAND,
  twistNeedsConfig: false,
  twistManual: false,
  twistAxes: ["X", "Y"],
  twistSamples: 3,
  probe: true,
  heaterBed: true,
  chamberHeater: null, // 1.212.0: unknown is none: no command goes to a heater not seen
  bedMesh: true,
  zOffsetApply: "Z_OFFSET_APPLY_PROBE",
  axisLimits: DEFAULT_AXIS_LIMITS,
  maxTemp: DEFAULT_MAX_TEMP,
  filamentDiameter: 1.75,
  nozzleDiameter: null, // 1.83: [extruder] nozzle_diameter, for the checks before a print
  zMoves: null, // not known yet
  quadGantry: false,
  zTilt: false,
  bedScrews: false,
  bedScrewLayout: [],
  tune: {},
  macros: [],
  commands: {},
  lights: [],
  sensors: [],
  drivers: [],
  phaseSteppers: [],
  ownMotors: [],
  scanProbe: null,
  shaper: { canMeasure: true, current: null },
};

/** Klipper objects that can be a light, and the command that switches each kind. */
const LIGHT_KINDS = ["output_pin", "led", "neopixel", "dotstar", "pca9533", "pca9632"];

/** 1.201.7: the one word Klipper knows a section's object by in its commands: «fan_generic Chamber fan» is FAN=fan, «output_pin
 *  Case light» is PIN=Case. The same as gcode_name in backend/printer_lights.py (a rule written twice). */
const SECOND_WORD_KINDS = ["output_pin", "pwm_tool", "pwm_cycle_time", "servo", "temperature_fan"];
function gcodeName(kind, name) {
  const words = String(name).trim().split(/\s+/);
  return words[SECOND_WORD_KINDS.includes(kind) ? 0 : words.length - 1];
}

/**
 * The parts of the printer that "Printer functions" (59g-printer-functions.js) can use, read from Klipper:
 *   macros:  every [gcode_macro] (the names as commands, upper case), sorted;
 *   lights:  [{ object: "neopixel LUCI", kind, name, effects: ["led_effect IDLE", ...], dim, color, white }]: the outputs that
 *            may drive a light, each with the klipper-led_effect effects drawn on it (an effect running = the light is on),
 *            whether its brightness can be set (a PWM pin, any LED) and its colour (LEDs; `white`: a white channel);
 *   sensors: the filament sensors ("filament_switch_sensor runout", "filament_motion_sensor ...");
 *   chamberHeater: the first [heater_generic] named «chamber» or «enclosure», or null (1.212.0).
 */
function deriveParts(configfile, commands, objects) {
  const settings = configfile.settings || {};
  const macros = Object.keys(settings)
    .filter((name) => name.startsWith("gcode_macro "))
    .map((name) => name.slice(12).toUpperCase())
    .filter((name) => !name.startsWith("_"))
    .sort();
  // 1.198.22: only `settings` (lower-case names), as backend/printer_lights.py reads it; a guest cannot ask for `config`
  const rawSection = (name) => settings[Object.keys(settings).find((key) => key.toLowerCase() === name.toLowerCase())] || {};
  const lights = objects
    .filter((object) => LIGHT_KINDS.includes(object.split(" ")[0]) && object.includes(" "))
    .map((object) => {
      const [kind, ...rest] = object.split(" ");
      const name = rest.join(" ");
      const target = (kind + ":" + name).toLowerCase();
      const effects = objects.filter((other) => other.startsWith("led_effect ") && String(rawSection(other).leds || "").toLowerCase().split(/[\s,]+/).some((led) => led.replace(/\(.*$/, "") === target));
      // 1.37: what can be set besides on / off: the brightness (a PWM pin, any LED) and the colour (LEDs; a white channel)
      const section = settings[object.toLowerCase()] || settings[object] || {};
      const isPin = kind === "output_pin";
      const white = !isPin && (/w/i.test(String(section.color_order || "")) || Boolean(section.white_pin));
      return { object, kind, name, effects, dim: isPin ? section.pwm === true || String(section.pwm).toLowerCase() === "true" : true, color: !isPin, white };
    });
  const sensors = objects.filter((object) => object.startsWith("filament_switch_sensor ") || object.startsWith("filament_motion_sensor "));
  const chamberHeater = objects.find((object) => /^heater_generic .*(chamber|enclosure)/i.test(object)) || null;
  return { macros, commands, lights, sensors, chamberHeater };
}

/** "bed" or "toolhead": which part Z moves, from Klipper's configuration. */
function guessZMoves(settings) {
  if ("quad_gantry_level" in settings) return "toolhead";
  const kinematics = String((settings.printer || {}).kinematics || "").toLowerCase();
  if ("z_tilt" in settings || "z_tilt_ng" in settings || ["corexy", "hybrid_corexy"].includes(kinematics)) return "bed";
  return "toolhead";
}

/** The travel of each axis, as Klipper itself says it (toolhead.axis_minimum / axis_maximum): right for every kinematics. */
function axisLimitsFrom(toolhead) {
  const out = {};
  ["X", "Y", "Z"].forEach((axis, index) => {
    const min = Number((toolhead.axis_minimum || [])[index]);
    const max = Number((toolhead.axis_maximum || [])[index]);
    out[axis] = Number.isFinite(max) && Number.isFinite(min) && max > min ? [min, max] : DEFAULT_AXIS_LIMITS[axis];
  });
  return out;
}

/** "screw1: x, y" and "screw1_name: front left" of [screws_tilt_adjust] or [bed_screws], in their order. */
function screwLayoutOf(section) {
  return Object.keys(section || {})
    .filter((key) => /^screw\d+$/.test(key))
    .sort((a, b) => parseInt(a.slice(5)) - parseInt(b.slice(5)))
    .map((id) => {
      const place = Array.isArray(section[id]) ? section[id] : String(section[id] || "").split(",").map(Number);
      return { id, name: section[id + "_name"] || id, x: place[0], y: place[1] };
    });
}

/** The printer.cfg values the Tune card (48a-tune.js) goes back to, with Klipper's own defaults for what is not written. */
function tuneDefaultsFrom(settings) {
  const read = (section, option, fallback) => {
    const value = Number((settings[section] || {})[option]);
    return (settings[section] || {})[option] !== undefined && Number.isFinite(value) ? value : fallback;
  };
  const accel = read("printer", "max_accel", null);
  return {
    pa: read("extruder", "pressure_advance", 0),
    smooth: read("extruder", "pressure_advance_smooth_time", 0.04),
    velocity: read("printer", "max_velocity", null),
    accel,
    scv: read("printer", "square_corner_velocity", 5),
    mcr: read("printer", "minimum_cruise_ratio", 0.5),
    a2d: read("printer", "max_accel_to_decel", accel === null ? null : accel / 2),
    retractLength: read("firmware_retraction", "retract_length", 0),
    retractSpeed: read("firmware_retraction", "retract_speed", 20),
    unretractExtra: read("firmware_retraction", "unretract_extra_length", 0),
    unretractSpeed: read("firmware_retraction", "unretract_speed", 10),
  };
}

/** The highest temperatures Klipper accepts ([extruder] and [heater_bed] max_temp). */
function maxTempFrom(settings) {
  const read = (section, fallback) => (Number.isFinite(Number((settings[section] || {}).max_temp)) ? Number(settings[section].max_temp) : fallback);
  return { hotend: read("extruder", DEFAULT_MAX_TEMP.hotend), bed: read("heater_bed", DEFAULT_MAX_TEMP.bed) };
}

/** 1.204.0: the drivers TMC Autotune can tune, X and Y first, then Z, the extruders and the others. `object` is Klipper's
 *  name in its own case (the 1 s read asks for it), `stepper` the section autotune takes. */
function driversFrom(settings, objects) {
  // Klipper lets the pin be written with spaces, and takes ^ ~ ! in front of it
  const pinOf = (section) => String(section.endstop_pin || "").replace(/\s+/g, "").replace(/^[\^~!]+/, "").toLowerCase();
  const rank = (name) => (/^(stepper_[xyabc]\d*|dual_carriage)$/.test(name) ? 0 : /^stepper_z\d*$/.test(name) ? 1 : /^extruder\d*$/.test(name) ? 2 : 3);
  const number = (value) => (Number.isFinite(Number(value)) ? Number(value) : null);
  return Object.keys(settings)
    .map((key) => /^(tmc(?:2130|2208|2209|2240|2660|5160)) (.+)$/.exec(key))
    .filter((match) => match && settings[match[2]])
    .map(([key, chip, name]) => {
      const object = objects.find((one) => one.toLowerCase() === key) || key;
      const stepper = object.slice(chip.length + 1);
      const tmc = settings[key];
      const section = settings[name];
      const tune = settings["autotune_tmc " + name];
      // the sensitivity of the homing without endstops, which autotune would overwrite: it goes to its section. The driver
      // may be the endstop of another section (a [carriage …] of a generic_cartesian)
      const pin = chip + "_" + name.split(/\s+/).pop() + ":virtual_endstop";
      const endstop = Object.values(settings).find((one) => pinOf(one) === pin);
      let stall = null;
      if (endstop) {
        stall = {};
        if (tmc.driver_sgthrs !== undefined) stall.sg4_thrs = tmc.driver_sgthrs;
        if (tmc.driver_sgt !== undefined) stall.sgt = tmc.driver_sgt;
        if (Number(tmc.driver_sg4_thrs) > 0) stall.sg4_thrs = tmc.driver_sg4_thrs;
        if (!Object.keys(stall).length) stall = null;
      }
      return {
        stepper,
        chip: chip.toUpperCase(),
        object,
        family: rank(name) === 0 ? "xy" : rank(name) === 1 ? "z" : stepper,
        current: number(tmc.run_current),
        tune: tune ? { motor: String(tune.motor), goal: String(tune.tuning_goal || "auto").toLowerCase(), voltage: number(tune.voltage) || 24, overvoltage: number(tune.overvoltage_vth) } : null,
        stall,
        homing: { speed: number((endstop || section).homing_speed), rotation: number(section.rotation_distance) },
      };
    })
    .sort((a, b) => rank(a.stepper.toLowerCase()) - rank(b.stepper.toLowerCase()) || a.stepper.localeCompare(b.stepper));
}

/** 1.204.0: the person's own [motor_constants], as the route gives TMC Autotune's (Klipper lists their names in lower case). */
function ownMotorsFrom(settings) {
  return Object.keys(settings)
    .filter((key) => key.startsWith("motor_constants "))
    .map((key) => {
      const s = settings[key];
      return { id: key.slice(16), own: true, resistance: Number(s.resistance), inductance: Number(s.inductance), torque: Number(s.holding_torque), current: Number(s.max_current), steps: Number(s.steps_per_revolution) };
    });
}

/** 1.205.0: the scanning probe the Probe card (44f) sets up, or null: its kind, the first of Cartographer, Beacon and Klipper's
 *  eddy probe (1.206.0) the printer has; where on the bed it is tried (as Klipper picks it: the bed mesh's zero reference, else
 *  the middle of the mesh, else of the axes); and what printer.cfg says of it. An eddy probe's name is the object's, in its
 *  own case. */
function scanProbeFrom(settings, commands, limits, objects) {
  const eddy = objects.find((one) => one.startsWith("probe_eddy_current "));
  const kind =
    settings.cartographer && "CARTOGRAPHER_TOUCH_CALIBRATE" in commands ? "cartographer" : settings.beacon && "BEACON_CALIBRATE" in commands ? "beacon" : eddy && "PROBE_EDDY_CURRENT_CALIBRATE" in commands ? "eddy" : null;
  if (!kind) return null;
  const mesh = settings.bed_mesh || {};
  const pair = (value) => (Array.isArray(value) ? value : String(value || "").split(",")).map((n) => Number.parseFloat(n));
  const zero = pair(mesh.zero_reference_position);
  const corners = [pair(mesh.mesh_min), pair(mesh.mesh_max)];
  const point = [0, 1].map((i) => (Number.isFinite(zero[i]) ? zero[i] : Number.isFinite(corners[0][i] + corners[1][i]) ? (corners[0][i] + corners[1][i]) / 2 : (limits["XY"[i]][0] + limits["XY"[i]][1]) / 2));
  const models = (prefix) => Object.keys(settings).filter((key) => key.startsWith(prefix)).map((key) => [key.slice(prefix.length), settings[key]]);
  if (kind === "cartographer")
    return {
      kind,
      point,
      defaultModel: "default", // the only one the plugin loads by itself
      touchMax: Number((settings["cartographer touch"] || {}).unsafe_max_touch_temperature) || 150,
      touch: Object.fromEntries(models("cartographer touch_model ").map(([name, section]) => [name, { threshold: section.threshold, speed: section.speed }])),
    };
  if (kind === "beacon")
    return {
      kind,
      point,
      defaultModel: String(settings.beacon.default_model_name || "default"),
      touchMax: Number(settings.beacon.contact_max_hotend_temperature) || 180,
      scan: models("beacon model ").map(([name]) => name), // lower case: all a guest, who cannot read `config`, has
    };
  const section = settings[eddy.toLowerCase()] || {};
  const z = zSection(settings);
  const lowest = z ? { option: "position_min", section: z } : { option: "minimum_z_position", section: "printer" }; // a delta has no Z section
  return {
    kind,
    point,
    section: eddy,
    chip: eddy.split(/\s+/).pop(),
    calibrated: section.calibrate !== undefined,
    drive: Number(section.reg_drive_current) || 15,
    tap: Number(section.tap_threshold) || 0,
    canTap: "PROBE_EDDY_CURRENT_TAP_CALIBRATE" in commands,
    homesZ: homesZOnProbe(settings),
    belowZero: Number((z ? settings[z] : settings.printer || {})[lowest.option]) < 0, // the nozzle must be able to press on the bed
    lowest,
  };
}

/** The section Klipper reads Z from: [stepper_z], else the [carriage …] of the z axis (lookup_z_endstop_config). */
function zSection(settings) {
  if (settings.stepper_z) return "stepper_z";
  return Object.keys(settings).find((key) => key.startsWith("carriage ") && String(settings[key].axis || key.split(/\s+/).pop()).toLowerCase() === "z") || null;
}

/** Z is homed on the probe ("probe:z_virtual_endstop") or on a physical switch. */
function homesZOnProbe(settings) {
  return String((settings[zSection(settings)] || {}).endstop_pin || "").replace(/\s+/g, "").includes("probe:z_virtual_endstop");
}

/**
 * `configfile` is Klipper's config object (`settings`: every section, parsed); `commands` the map
 * of registered G-code commands.
 */
function deriveCapabilities(configfile, commands, toolhead) {
  const settings = configfile.settings || {};
  const hasSection = (name) => name in settings;
  const registered = (name) => name in commands;

  const zHomesOnProbe = homesZOnProbe(settings);

  // Cartographer registers the twist command even without [axis_twist_compensation], where it only prints a reminder.
  const cartographerTwist = registered(CARTOGRAPHER_TWIST_COMMAND);
  const twistConfigured = hasSection("axis_twist_compensation");
  const twistSection = settings.axis_twist_compensation || {};
  const nativeTwist = !cartographerTwist && twistConfigured && registered(KLIPPER_TWIST_COMMAND);

  // The screws of [screws_tilt_adjust]: "screw1: x, y" and "screw1_name: front left".
  const screwLayout = screwLayoutOf(settings.screws_tilt_adjust);

  // The command that writes the live Z offset into the config: for the probe or for the endstop, never the other.
  const applyCommand = zHomesOnProbe ? "Z_OFFSET_APPLY_PROBE" : "Z_OFFSET_APPLY_ENDSTOP";

  return {
    known: true,
    screwsTilt: hasSection("screws_tilt_adjust") && registered("SCREWS_TILT_CALCULATE"),
    screwLayout,
    twistCommand: cartographerTwist && twistConfigured ? CARTOGRAPHER_TWIST_COMMAND : nativeTwist ? KLIPPER_TWIST_COMMAND : null,
    twistNeedsConfig: cartographerTwist && !twistConfigured,
    // 1.33.1: Klipper's own calibration (no Cartographer): the paper test at each point; Y only with its options in the config
    twistManual: nativeTwist,
    twistAxes: nativeTwist ? ["X"].concat(twistSection.calibrate_start_y !== undefined ? ["Y"] : []) : ["X", "Y"],
    twistSamples: 3, // AXIS_TWIST_COMPENSATION_CALIBRATE's default SAMPLE_COUNT
    heaterBed: hasSection("heater_bed"), // 1.201.6: no tile or card for a part that is not there
    bedMesh: hasSection("bed_mesh"),
    probe: registered("QUERY_PROBE") || PROBE_SECTIONS.some(hasSection) || Object.keys(settings).some((name) => name.startsWith("probe_eddy_current ")),
    zOffsetApply: registered(applyCommand) ? applyCommand : null,
    axisLimits: axisLimitsFrom(toolhead),
    maxTemp: maxTempFrom(settings),
    // 1.30: the filament's diameter, for the volumetric flow of the print card ([extruder] filament_diameter)
    filamentDiameter: Number((settings.extruder || {}).filament_diameter) > 0 ? Number(settings.extruder.filament_diameter) : 1.75,
    nozzleDiameter: Number((settings.extruder || {}).nozzle_diameter) > 0 ? Number(settings.extruder.nozzle_diameter) : null,
    // 1.31: what Z moves, as the camera calibration guesses it (backend/camera_calibration.py guess_z_moves): a gantry that
    // goes up and down (quad_gantry_level) moves the toolhead; z_tilt or a CoreXY moves the bed; else the toolhead (i3 style)
    zMoves: guessZMoves(settings),
    // 1.32: the leveling tools of the "Calibrate" menu, and the printer.cfg values of the Tune card
    quadGantry: hasSection("quad_gantry_level") && registered("QUAD_GANTRY_LEVEL"),
    zTilt: (hasSection("z_tilt") || hasSection("z_tilt_ng")) && registered("Z_TILT_ADJUST"),
    phaseCorrection: hasSection("phase_correction"), // 1.177.0: the klipper-phase-correction plugin
    phaseSteppers: hasSection("phase_correction") ? String(settings.phase_correction.steppers || "stepper_x,stepper_y").split(/[\s,]+/).filter(Boolean) : [],
    ownMotors: ownMotorsFrom(settings),
    bedScrews: hasSection("bed_screws") && registered("BED_SCREWS_ADJUST"),
    bedScrewLayout: screwLayoutOf(settings.bed_screws),
    tune: tuneDefaultsFrom(settings),
    // 1.80: the input shaper graphs: a measurement needs [resonance_tester] (an accelerometer); the shaper printer.cfg sets
    shaper: {
      canMeasure: hasSection("resonance_tester") && registered("SHAPER_CALIBRATE"),
      current: shaperInUse(settings.input_shaper),
      shaketune: hasSection("shaketune") || registered("AXES_SHAPER_CALIBRATION"), // 1.181.0: the Shake&Tune plugin
      defaults: shaperMeasureDefaults(settings.resonance_tester), // 1.89: what a measurement uses without settings
    },
  };
}

/** The shaper of each axis printer.cfg sets ([input_shaper] shaper_type_x / shaper_freq_x…), or null without one. */
function shaperInUse(section) {
  if (!section) return null;
  const axis = (name) => {
    const freq = Number(section["shaper_freq_" + name]);
    if (!(freq > 0)) return null;
    return { type: String(section["shaper_type_" + name] || section.shaper_type || "mzv").toLowerCase(), freq };
  };
  return { x: axis("x"), y: axis("y") };
}

/** 1.89: [resonance_tester]'s sweep, with Klipper's own values for what it does not say (max_smoothing: no limit). */
function shaperMeasureDefaults(section) {
  const read = (option, fallback) => {
    const value = Number((section || {})[option]);
    return (section || {})[option] !== undefined && Number.isFinite(value) && value > 0 ? Math.round(value * 100) / 100 : fallback;
  };
  return { freq_start: read("min_freq", 5), freq_end: read("max_freq", 133.33), hz_per_sec: read("hz_per_sec", 1), accel_per_hz: read("accel_per_hz", 60), max_smoothing: read("max_smoothing", null) };
}

/** Loads the capabilities; resolves null when Klipper does not answer (not ready yet). */
async function loadCapabilities() {
  try {
    const [configfile, commands, objects, status] = await Promise.all([moonraker.configfile("settings"), moonraker.gcodeCommands(), moonraker.objectsList().catch(() => []), moonraker.queryObjects("toolhead=axis_minimum,axis_maximum")]);
    return Object.keys(configfile.settings || {}).length === 0 ? null : { ...deriveCapabilities(configfile, commands, status.toolhead || {}), ...deriveParts(configfile, commands, objects), drivers: driversFrom(configfile.settings, objects), scanProbe: scanProbeFrom(configfile.settings, commands, axisLimitsFrom(status.toolhead || {}), objects) };
  } catch (error) {
    return null;
  }
}

/**
 * The capabilities, shared by every part of the page (UNKNOWN_CAPABILITIES until Klipper answers; asked again every few
 * seconds until it does, and again after every restart of Klipper). The first component that needs them starts the loading.
 */
const capabilitiesStore = (() => {
  let current = UNKNOWN_CAPABILITIES;
  let started = false;
  let timer = null;
  const listeners = new Set();
  const attempt = async () => {
    const loaded = await loadCapabilities();
    if (loaded) {
      current = loaded;
      listeners.forEach((listener) => listener());
    } else timer = setTimeout(attempt, CAPABILITIES_RETRY_MS);
  };
  return {
    get: () => current,
    subscribe(listener) {
      listeners.add(listener);
      if (!started) {
        started = true;
        attempt();
        // a restart may have changed the config (SAVE_CONFIG, an edited printer.cfg): read it again when Klipper is back
        onKlipperReady(() => {
          clearTimeout(timer);
          attempt();
        });
      }
      return () => listeners.delete(listener);
    },
    /** Read again now (after KlippEye wrote macros and Klipper restarted). */
    reload() {
      clearTimeout(timer);
      return attempt();
    },
  };
})();

function usePrinterCapabilities() {
  const [capabilities, setCapabilities] = useState(capabilitiesStore.get);
  useEffect(() => {
    const update = () => setCapabilities(capabilitiesStore.get());
    const stop = capabilitiesStore.subscribe(update);
    update();
    return stop;
  }, []);
  return capabilities;
}
