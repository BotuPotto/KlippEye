/* ============================================================================
   44e · MOTOR DRIVERS CARD (1.204.0)
   TMC Autotune: which motor each driver drives. One row for the drivers that are
   set alike, a dialog to choose the motor, and a sheet that says what changes
   before it is written in the config (50c) and Klipper restarts. The motors come
   from the plugin's own file (/api/tune/motors), the current and the temperature
   from the 1 s read of the printer (no timer of its own).
   ========================================================================== */

const DRIVER_VOLTAGE = { standard: 24, min: 10, max: 60 };
/** The steppers TMC Autotune's «auto» means performance for; for the others it depends on the motor's torque. */
const AUTO_PERFORMANCE_STEPPERS = /^(stepper_(x1?|y1?|a|b|c)|dual_carriage)$/;
/** The driver fields TMC Autotune writes at every start (its sensitivities aside: they are carried over). */
const AUTOTUNE_FIELDS = "pwm_freq hstrt hend sg4_filt_en pwm_autoscale pwm_autograd pwm_grad pwm_ofs pwm_reg pwm_lim tpwmthrs en_pwm_mode en_spreadcycle tpfd tbl toff tcoolthrs faststandstill small_hysteresis semin semax seup sedn seimin sfilt iholddelay irundelay thigh vhighfs vhighchm multistep_filt slope_control".split(" ");
const AUTOTUNE_THRESHOLDS = ["stealthchop_threshold", "coolstep_threshold", "high_velocity_threshold"];

const driverName = (stepper) => {
  const extruder = /^extruder(\d*)$/.exec(stepper);
  if (extruder) return tx("Extruder") + (extruder[1] ? " " + extruder[1] : "");
  return /^stepper_/.test(stepper) ? stepper.slice(8).toUpperCase() : stepper.split(" ").pop();
};
const joinNames = (names) => new Intl.ListFormat(LOCALE, { type: "conjunction" }).format(names);
const driverNames = (drivers) => joinNames(drivers.map((driver) => driverName(driver.stepper)));
const driverMode = (goal) => (goal === "silent" ? txc("motor driver", "Quiet") : goal === "performance" ? txc("motor driver", "Performance") : goal === "auto" ? txc("motor driver", "Auto") : goal); // another goal: the config's word
/** The mode a driver really runs in; «auto» when it cannot be told (a motor whose torque is not known). */
const realMode = (driver, goal, motor) =>
  goal !== "auto" ? goal : AUTO_PERFORMANCE_STEPPERS.test(driver.stepper) ? "performance" : motor && motor.torque > 0 ? (motor.torque > 0.3 ? "silent" : "performance") : "auto";

const findMotor = (motors, id) => motors.find((one) => one.id === id) || motors.find((one) => one.id.toLowerCase() === String(id).toLowerCase());
/** «ldo-42sth48-2504ac» as «LDO 42STH48-2504AC»; a person's own motor as they wrote it. */
function motorName(id, motor) {
  if (motor && motor.own) return id; // as the section writes it: a guest has only the lower-case name
  const dash = String(id).indexOf("-");
  if (dash < 0) return String(id).toUpperCase();
  const brand = id.slice(0, dash);
  return (brand.length <= 3 ? brand.toUpperCase() : brand[0].toUpperCase() + brand.slice(1)) + " " + id.slice(dash + 1).toUpperCase();
}
const motorDecimals = (value, least) => Number(value).toLocaleString(LOCALE, { minimumFractionDigits: least, maximumFractionDigits: 2 });
const motorFigures = (motor) =>
  [motor.current > 0 && motorDecimals(motor.current, 1) + " A", motor.steps > 0 && motorDecimals(360 / motor.steps, 0) + "°", motor.torque > 0 && motorDecimals(motor.torque, 2) + " Nm"].filter(Boolean).join(" · ");

/** TMC Autotune stops Klipper at start over overvoltage_vth, and when PWM_OFS or PWM_GRAD do not fit their 8 bits (the
 *  TMC2660 has neither). */
function motorWouldStop(motor, driver, volts) {
  // a TMC2240's overvoltage_vth, in the chip's steps of 9.732 mV, must be above the supply
  const overvoltage = driver.chip === "TMC2240" && driver.tune && driver.tune.overvoltage;
  if (overvoltage > 0 && Math.ceil(overvoltage / 0.009732) * 0.009732 <= volts) return true;
  if (driver.chip === "TMC2660") return false;
  const current = driver.current > 0 ? driver.current : motor.current;
  return Math.ceil((374 * motor.resistance * current) / volts) >= 255 || Math.ceil(((motor.torque / (2 * motor.current)) * 2 * Math.PI * 12.5e6 * 1.46) / (volts * 256 * motor.steps)) > 255;
}

/** The motor of one row: `drivers` are the row's, `onDone(drivers, choice)` keeps the choice (nothing is written here). */
function MotorDialog({ drivers, motors, initial, onDone, onCancel }) {
  const [motorId, setMotorId] = useState(initial ? (findMotor(motors, initial.motor) || { id: initial.motor }).id : "");
  const [goal, setGoal] = useState(initial ? initial.goal : "auto");
  const [voltage, setVoltage] = useState(String(initial ? initial.voltage : DRIVER_VOLTAGE.standard));
  const [same, setSame] = useState(true);
  const chosen = same ? drivers : drivers.slice(0, 1);
  const names = driverNames(drivers);
  const motor = findMotor(motors, motorId);
  const volts = Number(voltage);
  const stopped = motor && chosen.find((driver) => motorWouldStop(motor, driver, volts));
  const problem = !(volts >= DRIVER_VOLTAGE.min && volts <= DRIVER_VOLTAGE.max)
    ? tx("The voltage must be from 10 to 60.")
    : stopped
      ? tx("At {v} V and {a} A Klipper would stop with this motor. Check the voltage.", { v: formatNumber(volts), a: motorDecimals(stopped.current > 0 ? stopped.current : motor.current, 1) })
      : null;
  const means = realMode(drivers[0], "auto", motor);
  const hint = {
    auto: means === "performance" ? tx("Here it means performance.") : means === "silent" ? tx("Here it means quiet.") : null,
    silent: tx("Less noise, less force at high speed."),
    performance: tx("More force at high speed, a little more noise."),
  }[goal];
  const title = tx("Motor: {names}", { names });
  const list = motorId && !motor ? [{ id: motorId }, ...motors] : motors;
  return h(
    Layer,
    { className: "modal", label: title, onClose: onCancel, "data-drv-dialog": "1" },
    h(
      "div",
      { className: "modal-card", onClick: (e) => e.stopPropagation() },
      h("div", { className: "flex items-center justify-between gap-3 mb-5" }, h("span", { className: "dialog-title" }, title), h("button", { className: "dialog-close", onClick: onCancel, "aria-label": tx("Close") }, h(Icons.Close, { size: 16 }))),
      h(
        "div",
        { className: "phase-form" },
        h(
          PhaseField,
          { label: tx("Model"), hint: [motor && motorFigures(motor) && motorFigures(motor) + ".", tx("The model is printed on the motor's label. Not in the list? Add its [motor_constants] section to printer.cfg.")].filter(Boolean).join(" ") },
          h(DropdownSelect, {
            value: motorId,
            label: tx("Model"),
            placeholder: tx("Choose the motor"),
            onChange: setMotorId,
            "data-drv-model": "1",
            options: list.map((one) => ({ id: one.id, label: h("span", { className: "drv-option" }, h("span", null, motorName(one.id, one)), h("span", { className: "drv-option__sub" }, motorFigures(one))) })),
          }),
        ),
        h(
          PhaseField,
          { label: tx("How it should work"), hint },
          h(
            "div",
            { className: "oui-segmented drv-goal" },
            ["auto", "silent", "performance"].map((id) => h("button", { key: id, type: "button", className: cx(goal === id && "is-selected"), "aria-pressed": goal === id, "data-drv-goal": id, onClick: () => setGoal(id) }, driverMode(id))),
          ),
        ),
        h(
          PhaseField,
          { label: tx("Voltage at the driver (V)"), hint: tx("The one of the supply wired to the driver: usually 24, sometimes 48.") },
          h("input", { type: "number", inputMode: "decimal", className: "oui-field set-field__input", "aria-label": tx("Voltage at the driver (V)"), value: voltage, min: DRIVER_VOLTAGE.min, max: DRIVER_VOLTAGE.max, "data-drv-voltage": "1", onChange: (e) => setVoltage(e.target.value) }),
        ),
        drivers.length > 1 &&
          h(
            "button",
            { type: "button", role: "switch", "aria-checked": same, className: cx("drv-same", same && "is-on"), "data-drv-same": "1", onClick: () => setSame(!same) },
            h("span", null, tx("The same motor on {names}", { names })),
            h("span", { className: "oui-switch" }, h("span", { className: "oui-switch__knob" })),
          ),
      ),
      problem && h("div", { className: "set-field__error drv-problem", "data-drv-problem": "1" }, problem),
      h(
        "div",
        { className: "oui-btn-row" },
        h("button", { className: "oui-btn", onClick: onCancel }, tx("Cancel")),
        h("button", { className: "oui-btn oui-btn--primary", "data-drv-done": "1", disabled: !motorId || Boolean(problem), onClick: () => onDone(chosen, { motor: motorId, goal, voltage: volts }) }, tx("Done")),
      ),
    ),
  );
}

/** The items of `list` that answer the same `key`, in their order. */
function groupedBy(list, key) {
  const groups = new Map();
  list.forEach((one) => groups.set(key(one), (groups.get(key(one)) || []).concat(one)));
  return [...groups.values()];
}

/** The lines of «What changes»: [{ icon, title, sub }]. `written`: what goes in each stepper's section. */
function driverChanges(changed, choices, written, motors, config) {
  const rows = [];
  const row = (icon, title, sub) => rows.push({ icon, title, sub });
  const isNew = (driver) => written[driver.stepper].isNew;
  for (const drivers of groupedBy(changed, (d) => JSON.stringify([choices[d.stepper].motor, choices[d.stepper].goal, choices[d.stepper].voltage]))) {
    const choice = choices[drivers[0].stepper];
    row(Icons.Chip, tx("{motor} at {v} V", { motor: motorName(choice.motor, findMotor(motors, choice.motor)), v: formatNumber(choice.voltage) }), tx("{names}, {goal} mode", { names: driverNames(drivers), goal: driverMode(choice.goal) }));
  }
  const coolstep = changed.filter((d) => written[d.stepper].values.semin !== undefined);
  if (coolstep.length) row(Icons.Wave, tx("CoolStep off on {names}", { names: driverNames(coolstep) }), tx("Phase correction needs it"));
  const stallText = (d) => String(d.stall.sg4_thrs !== undefined ? d.stall.sg4_thrs : d.stall.sgt);
  for (const drivers of groupedBy(changed.filter((d) => d.stall && isNew(d)), stallText))
    row(Icons.House, tx("Homing without endstops: {names}", { names: driverNames(drivers) }), tx("No change: the sensitivity stays {n}", { n: stallText(drivers[0]) }));
  const slow = changed.filter((d) => d.stall && d.homing.speed > 0 && d.homing.speed <= d.homing.rotation);
  for (const drivers of groupedBy(slow, (d) => d.homing.speed + " " + d.homing.rotation))
    row(Icons.House, tx("Homing speed of {names}: {n} mm/s", { names: driverNames(drivers), n: formatNumber(drivers[0].homing.speed) }), tx("With Autotune it should be above {min} mm/s", { min: formatNumber(drivers[0].homing.rotation) }));
  // the person's own lines of [tmc…], read from the config as it is written
  const own = new Set();
  for (const driver of changed.filter(isNew)) {
    const section = Object.keys(config).find((name) => name.toLowerCase() === driver.object.toLowerCase());
    for (const option of Object.keys(config[section] || {})) {
      if (option.startsWith("driver_") && AUTOTUNE_FIELDS.includes(option.slice(7).toLowerCase())) own.add("driver_" + option.slice(7).toUpperCase());
      else if (AUTOTUNE_THRESHOLDS.includes(option)) own.add(option);
    }
  }
  if (own.size) row(Icons.Doc, own.size === 1 ? tx("{names} no longer counts", { names: [...own][0] }) : tx("{names} no longer count", { names: joinNames([...own]) }), tx("From now on Autotune decides"));
  return rows;
}

/** «What changes»: `plan` from planConfigSections, `rows` the lines that say it. */
function DriverReview({ plan, rows, sensorless, reason, saving, onSave, onCancel }) {
  return h(
    Layer,
    { className: "sheet-overlay sheet-overlay--params", label: tx("What changes"), onClose: saving ? noop : onCancel, "data-drv-review": "1" },
    h(
      "div",
      { className: "sheet-card sheet-card--column", onClick: (e) => e.stopPropagation() },
      h("div", { className: "sheet-header sheet-header--bar" }, h("span", { className: "dialog-title" }, tx("What changes")), h("button", { className: "dialog-close", disabled: saving, onClick: onCancel, "aria-label": tx("Close") }, h(Icons.Close, { size: 16 }))),
      h(
        "div",
        { className: "drv-sheet" },
        h(
          "div",
          { className: "oui-list" },
          rows.map((one, i) => h("div", { key: i, className: "oui-row", "data-drv-change": "1" }, h("span", { className: "oui-row__icon" }, h(one.icon, { size: 20 })), h("div", { className: "oui-row__text" }, h("div", { className: "drv-change" }, one.title), h("div", { className: "oui-caption" }, one.sub)))),
        ),
        h("div", { className: "oui-tile oui-tile--warn drv-note" }, h("div", null, tx("The drivers can run hotter: check that the fan reaches them.")), sensorless && h("div", null, tx("At the first homing keep a hand on the emergency stop."))),
        h("p", { className: "oui-caption drv-foot" }, tx("Klipper restarts. The version before stays in Config.")),
        plan.map((file) =>
          h(
            "div",
            { key: file.path, className: "drv-lines" },
            h("div", { className: "set-field__label" }, tx("Lines written in {file}", { file: file.path })),
            h("pre", { className: "oui-well drv-code", "data-drv-lines": file.path, tabIndex: 0 }, file.sections.map((one) => ["[" + one.name + "]", ...Object.keys(one.written).map((key) => key + ": " + one.written[key])].join("\n")).join("\n\n")),
          ),
        ),
      ),
      reason && h("div", { className: "oui-caption drv-locked", "data-drv-lock": "1" }, reason),
      h("div", { className: "sheet-footer" }, h("button", { className: "oui-btn", disabled: saving, onClick: onCancel }, tx("Cancel")), h("button", { className: "oui-btn oui-btn--primary", "data-drv-save": "1", disabled: saving || Boolean(reason), onClick: onSave }, tx("Save and restart"))),
    ),
  );
}

function MotorDriversCard({ capabilities, lockReason, phaseLive, busy, onRestartKlipper, onSaveConfig }) {
  const drivers = capabilities.drivers || [];
  const present = drivers.length > 0;
  const guest = useAccessRole() === "guest";
  const [database, setDatabase] = useState(null); // /api/tune/motors
  const [config, setConfig] = useState({}); // the config as written: the own motors' names, the own driver_ lines
  const [edits, setEdits] = useState({}); // stepper -> choice, not saved yet
  const [editing, setEditing] = useState(null); // the drivers of the row whose dialog is open
  const [review, setReview] = useState(null); // { sections, plan, rows, sensorless }
  const [saving, setSaving] = useState(false);
  const [live, setLive] = useState({});
  const canCalibrate = useSyncExternalStore(phaseLink.subscribe, phaseLink.snapshot);
  const shown = present && (drivers.some((d) => d.tune) || Boolean(database && database.installed));

  // asked again after a restart of Klipper: TMC Autotune may have been installed with the page open
  useEffect(() => {
    if (!present) return;
    fetchJson("/api/tune/motors").then(setDatabase, () => {});
  }, [present, capabilities]);
  useEffect(() => {
    if (shown && !guest) moonraker.configfile("config").then((all) => setConfig(all.config || {}), () => {});
  }, [shown, guest, capabilities]);
  useEffect(() => {
    if (!shown) return undefined;
    printerSnapshot.drivers = drivers.map((d) => d.object);
    const stop = printerSnapshot.subscribe((snapshot) => {
      const next = Object.fromEntries(printerSnapshot.drivers.map((object) => [object, (snapshot.raw && snapshot.raw[object]) || {}]));
      setLive((was) => (JSON.stringify(was) === JSON.stringify(next) ? was : next));
    });
    return () => {
      printerSnapshot.drivers = [];
      stop();
    };
  }, [shown, capabilities]);
  if (!shown) return null;

  const written = Object.fromEntries(Object.keys(config).map((name) => [name.toLowerCase(), name]));
  // offered only with the name as written: Klipper is case sensitive, a lower-cased `motor:` would not start it. A guest,
  // who reads no config and chooses nothing, keeps them as they are
  const own = (capabilities.ownMotors || []).filter((one) => guest || written["motor_constants " + one.id]).map((one) => (guest ? one : { ...one, id: written["motor_constants " + one.id].slice(16) }));
  const listed = (database && database.motors) || [];
  const motors = own.filter((one) => !listed.some((other) => other.id.toLowerCase() === one.id.toLowerCase())).concat(listed);
  const choiceOf = (driver) => edits[driver.stepper] || driver.tune;
  const rows = groupedBy(drivers, (d) => {
    const c = choiceOf(d);
    return JSON.stringify([d.family, d.chip, c && c.motor, c && c.goal, c && c.voltage]);
  });
  const count = drivers.filter(choiceOf).length;
  const changed = drivers.filter((d) => edits[d.stepper]);
  const reason = lockReason || (busy ? tx("The printer is busy") : null);
  const problems = (phaseLive && phaseLive.profile_problems) || {};
  const recalibrate = drivers.filter((d) => d.tune && problems[d.stepper]);

  const done = (chosen, choice) => {
    setEditing(null);
    setEdits((was) => {
      const next = { ...was };
      for (const driver of chosen) {
        const t = driver.tune;
        if (t && t.motor === choice.motor && t.goal === choice.goal && t.voltage === choice.voltage) delete next[driver.stepper];
        else next[driver.stepper] = choice;
      }
      return next;
    });
  };
  const openReview = async () => {
    const sections = changed.map((driver) => {
      const { motor, goal, voltage } = edits[driver.stepper];
      const values = { motor, voltage };
      if (goal !== "auto") values.tuning_goal = goal;
      if (capabilities.phaseSteppers.includes(driver.stepper)) values.semin = 0;
      return { name: "autotune_tmc " + driver.stepper, values, ifThere: goal === "auto" ? { tuning_goal: "auto" } : {}, ifNew: driver.stall || {} };
    });
    try {
      const plan = await planConfigSections(sections);
      const inFiles = plan.flatMap((file) => file.sections);
      const bySteppers = Object.fromEntries(changed.map((d, i) => {
        const found = inFiles.find((one) => one.name === sections[i].name);
        return [d.stepper, { values: found.written, isNew: found.isNew }];
      }));
      setReview({ sections, plan, rows: driverChanges(changed, edits, bySteppers, motors, config), sensorless: changed.some((d) => d.stall) });
    } catch (error) {
      toast.notice(error.message || String(error), 6000);
    }
  };
  // the files are read again: what is written goes into them as they are now
  const save = async () => {
    if (reason) return toast.notice(reason);
    setSaving(true);
    try {
      if (await refusedBusy()) return;
      await saveConfigSections(review.sections);
      // what waits for SAVE_CONFIG (a probe's calibration, a mesh) is only in Klipper's memory: a plain restart would lose it
      const waiting = (await moonraker.configfile("save_config_pending")).save_config_pending;
      if (waiting === undefined) throw new Error(tx("Klipper does not answer")); // an HTTP error: fetchJson does not throw
      setReview(null);
      setEdits({});
      if (waiting) onSaveConfig();
      else onRestartKlipper(false);
    } catch (error) {
      toast.notice(error.message || String(error), 6000);
    } finally {
      setSaving(false);
    }
  };

  const rowOf = (group) => {
    const choice = choiceOf(group[0]);
    const motor = choice && findMotor(motors, choice.motor);
    const values = (field) => [...new Set(group.map((d) => (live[d.object] || {})[field]).filter((v) => typeof v === "number" && Number.isFinite(v)))];
    const reading = [values("run_current").map((v) => formatNumber(v, 2) + " A").join(" / "), values("temperature").map((v) => Math.round(v) + " °C").join(" / ")].filter(Boolean).join(" · ");
    return h(
      guest ? "div" : "button",
      { key: group[0].stepper, className: "oui-list__row drv-row", "data-drv-row": group[0].stepper, ...(guest ? {} : { type: "button", disabled: Boolean(reason), onClick: () => setEditing(group) }) },
      h("span", { className: "drv-row__main" }, h("span", { className: "drv-row__name" }, driverNames(group)), h("span", { className: "oui-caption drv-row__model" }, choice ? motorName(choice.motor, motor) : group[0].chip)),
      choice
        ? h("span", { className: "drv-row__side" }, h("span", null, driverMode(realMode(group[0], choice.goal, motor))), reading && h("span", { className: "oui-caption oui-num" }, reading))
        : !guest && h("span", { className: "drv-row__pick" }, tx("Choose the motor")),
      !guest && h("span", { className: "drv-row__go", "aria-hidden": "true" }, h(Icons.Forward, { size: 16 })),
    );
  };

  return h(
    Card,
    { cardId: "drivers", className: "drivers-card" },
    h(
      CardHeader,
      { title: tx("Motor drivers") },
      h("span", { className: cx("oui-badge", count === drivers.length && "oui-badge--ok"), "data-drv-badge": "1" }, !count ? tx("To set up") : count < drivers.length ? tx("{on} of {total} motors", { on: count, total: drivers.length }) : count === 1 ? tx("1 motor") : tx("{n} motors", { n: count })),
    ),
    !count && h("p", { className: "drv-intro" }, tx("TMC Autotune tunes each driver for the motor it drives. Choose the printer's motors.")),
    h("div", { className: "oui-list" }, rows.map(rowOf)),
    recalibrate.length > 0 &&
      h(
        "div",
        { className: "oui-tile oui-tile--warn drv-after", "data-drv-recalibrate": "1" },
        h("span", null, tx("The drivers of {names} changed: the phase correction must be calibrated again.", { names: driverNames(recalibrate) })),
        !guest && canCalibrate && h("button", { type: "button", className: "oui-btn oui-btn--sm", disabled: Boolean(reason), onClick: () => phaseLink.calibrate && phaseLink.calibrate() }, tx("Calibrate")),
      ),
    !guest && changed.length > 0 &&
      h(
        "div",
        { className: "drv-save" },
        h("div", { className: "oui-caption" }, tx("To save: {names}", { names: driverNames(changed) })),
        h("button", { type: "button", className: "oui-btn oui-btn--primary oui-btn--block", "data-drv-open-review": "1", disabled: Boolean(reason), onClick: openReview }, tx("Review and save")),
      ),
    !count && h("div", { className: "oui-caption drv-foot" }, tx("Until you save, the drivers use the values in printer.cfg.")),
    !guest && reason && h("div", { className: "oui-caption drv-foot", "data-drv-lock": "1" }, reason),
    createPortal(h(Presence, null, editing && h(MotorDialog, { key: editing[0].stepper, drivers: editing, motors, initial: choiceOf(editing[0]), onDone: done, onCancel: () => setEditing(null) })), document.body),
    createPortal(h(Presence, null, review && h(DriverReview, { ...review, reason, saving, onSave: save, onCancel: () => setReview(null) })), document.body),
  );
}
