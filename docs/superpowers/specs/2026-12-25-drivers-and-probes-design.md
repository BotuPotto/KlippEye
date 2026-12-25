# Motor drivers (TMC Autotune) and scanning probes: design

Approved by the owner on 25 December 2026, on 13 mockups (Claude Design canvas «KlippEye, TMC Autotune e sonde»): «Vanno
bene, implementa pure». LED Effect stays out for now.

Two new cards. Phone: Control page, `probe` after `endstops`, `drivers` before `phase`. Computer: Calibration page, right
column, `probe`, `drivers`, `macros`, `endstops`. Each shows only on a printer that has the plugin or the probe; KlippEye
installs nothing. A guest looks and has no buttons.

Facts below were read in the plugins' code: klipper_tmc_autotune 9 Dec 2026, klipper-phase-correction 0.16.1 of 18 Dec,
cartographer3d-plugin 8 Dec, beacon_klipper 16 Oct, Klipper 30 Jun 2026.

## 1. Motor drivers

### What the plugin does

- `[autotune_tmc <stepper>]` with `motor` (required), `tuning_goal` `auto` | `silent` | `performance` (`autoswitch` is
  experimental: never offered), `voltage` (24 unless set, up to 60), `sgt`, `sg4_thrs`, `semin` and more. It needs
  `[<stepper>]` and a `[tmc2130|2208|2209|2240|2660|5160 <stepper>]` section. Values are read at Klipper's start.
- `auto` means performance for `stepper_x`, `stepper_y`, `stepper_x1`, `stepper_y1`, `dual_carriage`, `stepper_a`, `_b`,
  `_c`; for the others silent when the motor's holding torque is above 0.3 Nm, performance when it is not.
- The motors are in `motor_database.cfg` (210 `[motor_constants <id>]`, 33 `[motor_alias <id>]` with `motor:` and
  `deprecated:`), next to the real file behind `klippy/extras/autotune_tmc.py` (`klippy/plugins/` on Kalico, tried first).
  A person can add `[motor_constants <id>]` to `printer.cfg`: resistance, inductance, holding_torque, max_current,
  steps_per_revolution.
- It writes these driver fields at every start, over what `[tmc…]` says: `pwm_freq hstrt hend sg4_thrs sg4_filt_en sgthrs
  pwm_autoscale pwm_autograd pwm_grad pwm_ofs pwm_reg pwm_lim tpwmthrs en_pwm_mode en_spreadcycle tpfd tbl toff tcoolthrs
  sgt faststandstill small_hysteresis semin semax seup sedn seimin sfilt iholddelay irundelay thigh vhighfs vhighchm
  multistep_filt slope_control`. In `[tmc…]` they are `driver_<FIELD>`, and `stealthchop_threshold`,
  `coolstep_threshold`, `high_velocity_threshold` set three of them.
- So the sensitivity of sensorless homing is lost unless it goes to the autotune section: `driver_SGTHRS` (TMC2209) and
  `driver_SG4_THRS` (TMC2240) become `sg4_thrs`, `driver_SGT` (the others, TMC2240 too) becomes `sgt`. Its guide asks for
  a `homing_speed` above `rotation_distance` on those axes.
- It stops Klipper at start when `ceil(374 * resistance * run_current / voltage) >= 255` or
  `ceil(holding_torque / (2 * max_current) * 2 * pi * 12.5e6 * 1.46 / (voltage * 256 * steps_per_revolution)) > 255`.
- Phase correction wants CoolStep off on its motors (`semin: 0`), and by itself turns its correction off for a motor whose
  driver changed: `profile_problems` in its status names it.

### The card

- Shown when the printer has at least one of those TMC sections and the plugin is there: an `autotune_tmc` section in the
  config, or the plugin's file on the Raspberry (`GET /api/tune/motors`, asked once when the card mounts).
- One row per group of drivers. A family is X with Y (`stepper_x*`, `stepper_y*`, `dual_carriage`, `stepper_a|b|c`), Z
  (`stepper_z*`), each extruder, each other stepper. In a family the drivers with the same chip, motor, mode and voltage
  are one row: «X and Y», «Z, Z1 and Z2».
- Row without a motor: the chip under the name, «Choose the motor». With one: the model under the name, on the right the
  mode it really runs (Quiet or Performance), under it the run current, and the temperature when the driver gives it (only
  the TMC2240 does), live from the snapshot the page already reads: no poll of its own.
- Badge: «To set up» with none, «{on} of {total} motors», «{n} motors» in green with all.
- A tap opens the motor's dialog: model (list with search: brand and model, under it rated current, step angle, torque),
  how it should work (Auto, Quiet, Performance, a line says what Auto means here), supply voltage, and for a group «The same
  motor on X and Y» (off: only the first one is set and the row splits). «Done» keeps the choice in the card, unsaved.
- With unsaved choices: «To save: X and Y» and «Review and save», which opens the sheet «What changes»: motor, voltage and
  mode; CoolStep off where phase correction works; the sensitivity of sensorless homing that stays; the homing speed when
  it is not above `rotation_distance`; the person's own `driver_*` lines that no longer count; the warnings; the lines
  written and the file they go to. «Save and restart» writes and restarts Klipper.
- After: when phase correction reports a problem on a motor that has autotune, a note says the correction must be calibrated
  again, with «Calibrate» (the phase card's own dialog).
- Locked during a print and while Klipper is busy, with the reason, as the other cards.

### What is written

For each stepper, where Klipper reads it, with the same rules as the shaper's save (its section in Klipper's own block, in
`printer.cfg`, in an included file, else a new section before Klipper's block; the version before is kept):

- always `motor` and `voltage`; `tuning_goal` when it is not `auto`, or when the section already has one;
- `semin: 0` when the stepper is in `[phase_correction] steppers` (default `stepper_x, stepper_y`);
- `sgt` / `sg4_thrs` only in a new section of a stepper homed on its driver (`endstop_pin: tmc…_<stepper>:virtual_endstop`),
  with the value of today. An existing section keeps every other option it has.

The voltage must be from 10 to 60, and a motor that would stop Klipper (the two formulas) cannot be chosen: the dialog says
why.

## 2. Scanning probes

One card, «Probe», for the first of these the printer has:

| Kind | Found by |
|---|---|
| Cartographer | `[cartographer]` and the command `CARTOGRAPHER_TOUCH_CALIBRATE` |
| Beacon | `[beacon]` and the command `BEACON_CALIBRATE` |
| Klipper's eddy probes | `[probe_eddy_current <name>]` and the command `PROBE_EDDY_CURRENT_CALIBRATE` |

### The card

- A row per way of measuring: Cartographer «Scan» and «Touch» (threshold and speed), Beacon «Scan», eddy «Scan» (drive
  current) and «Touch» (threshold; only when Klipper has `PROBE_EDDY_CURRENT_TAP_CALIBRATE`). «Never calibrated» where so.
- Cartographer and Beacon keep several models (one per plate). With more than one, or with models and none loaded, a menu
  on the row uses another at once. At every start Cartographer's plugin loads only the model called `default`: with
  another name nothing is loaded after a restart (`current_model: "none"`). The menu says so, the calibration dialog says it under
  «Model name» while that name is not `default`, and with none loaded the row says to choose one. «Calibrated» means a model in use.
  Beacon loads `default_model_name` of `[beacon]` (`default` when it is not there). `BEACON_MODEL_SELECT` compares names as
  they are written, so they come from the raw config and the pending items, not from the parsed settings. A guest cannot read
  the raw config and gets the lower-case names of the settings (they only decide between the two empty-row texts).
- The last precision test: the range in mm, a verdict (up to 0.010 mm Good, which is Cartographer's own limit; up to 0.025
  Acceptable, what Klipper's guide asks at least; above, Poor), a bar with the two marks, how many measurements and when. It
  comes from the console through the backend, which keeps it (`tune_results.json`), so it is there after a reload and on
  every device.
- «Calibrate» and, once calibrated, «Verify».

### Calibrate

A dialog with numbered steps, each with its state: Done, To do, Running, To save.

| | Step | Command | Before it |
|---|---|---|---|
| Cartographer | Scan, with paper or touch | `CARTOGRAPHER_SCAN_CALIBRATE METHOD=manual\|touch MODEL=<name>` | X and Y homed; touch needs a touch model |
| | Touch | `CARTOGRAPHER_TOUCH_CALIBRATE MODEL=<name>` | X and Y homed; nozzle below the limit |
| | Save | `SAVE_CONFIG` | something to save |
| Beacon | Scan, with contact (chosen first) or paper | `BEACON_AUTO_CALIBRATE MODEL_NAME=<name>` or `BEACON_CALIBRATE MODEL_NAME=<name>` | X and Y homed, at the middle of the bed; contact: nozzle below the limit and clean |
| | Save | `SAVE_CONFIG` | something to save |
| Eddy | Coil current | `LDC_CALIBRATE_DRIVE_CURRENT CHIP=<name>` | sensor about 20 mm above the middle of the bed |
| | Scan, with paper or touch | `PROBE_EDDY_CURRENT_CALIBRATE CHIP=<name>` (`MANUAL_METHOD=tap`) | homed, 5 mm above the middle; touch needs `tap_threshold` |
| | Touch | `PROBE_EDDY_CURRENT_TAP_CALIBRATE TAP=guess`, then `refine`, then `verify`, in one script | homed, 5 mm up before each; scan saved; `position_min` of `[stepper_z]` below 0 (`minimum_z_position` of `[printer]` on a delta) |

- «Start» asks first: what will happen, clean nozzle and bed, stay near the printer. Missing homing goes first in the same
  script (`G28 X Y`, or `G28` where Z is needed). With Z homed below 10 mm the nozzle goes up to 10 before it moves in X and
  Y. Cartographer's scan with touch and its touch precision need Z homed, and on a new printer `G28 Z` needs the scan model
  that is not there yet: they send `CARTOGRAPHER_TOUCH_HOME`. The paper test with Z not homed starts from the height the
  nozzle has, and the question says so. While a step runs or Klipper is busy, no paper test is open and nothing locks the card,
  the dialog has the emergency stop. A short loss of the connection does not forget a run while Klipper is busy. Each
  eddy step needs a restart before the next: its button becomes «Save and restart» when Klipper has something to
  save, the other steps are closed until then, and there is no «Save» step. Whether the coil current was calibrated is told
  by `reg_drive_current` in the raw config (the settings show 15 either way). With `MANUAL_METHOD=tap` the command answers at
  once and the measuring starts right after.
- With paper Klipper opens its paper test: the dashboard's own sheet for it comes up by itself, over this dialog.
- The nozzle's limit is `UNSAFE_max_touch_temperature` of `[cartographer touch]` (150) and `contact_max_hotend_temperature`
  of `[beacon]` (180). The eddy probe's steps that touch the bed ask for a clean nozzle and bed and set no limit.
- An eddy probe that is also the Z endstop cannot home before its first calibration. The coil current then runs without
  moving, with the toolhead put in place by hand; the first scan stays closed and says that Klipper's guide on eddy probes
  has the few commands to type.
- Cartographer's search for the threshold takes minutes and has no gentle stop: it has a dialog of its own, with a column
  for each threshold tried (how far apart the touches were), the limit, what is happening, and the emergency stop, which
  acts at the first tap. It is drawn from the console, so it comes back after a reload while Klipper is still busy. At the
  end: the threshold and the check, «Save and restart» or «Later». Not found: the plugin's own advice as a button (from the
  highest tried to half as much again).

Cartographer's lines (each may be one message with several lines, no `//` in front):

```
Starting touch calibration (speed=2, range=500-5000)
Screening: 3 samples within 0.010mm range. Verification: 10 samples within 0.020mm range
Screening 500: ✗ best=0.142mm (5 samples)          (✓ when it passes; best=infmm when no group was found)
Threshold 600 triggered prior to movement.          (noise: no figure for that one)
Threshold 1273 looks promising, verifying with 10 touch samples...
Verification 1273: ✓ (10 samples)\n  maximum …, minimum …, range 0.005900,\n  …
Threshold 1273 failed to find consistent samples on sample 3.
Threshold 1273 verified: 0.006mm median range across 10 samples
Calibration complete: threshold=1273, speed=2
Failed to find reliable threshold in range 500-5000.\nTry increasing MAX:\n…START=5000 MAX=7500
```

### Verify

At the middle of the bed (`zero_reference_position` of `[bed_mesh]`, else the middle of its mesh, else of the axes), after a
question: Cartographer with a touch model `CARTOGRAPHER_TOUCH_ACCURACY`, else `PROBE_ACCURACY`; Beacon and eddy
`PROBE_ACCURACY` (Beacon's always measures without contact, so its tile is the scan's). The answer is one message: `touch accuracy results:\nmaximum …, minimum …, range 0.004000,\naverage …`, or
`probe accuracy results: maximum …, range …`, after a line `… accuracy at X:… (samples=5 …`.

## 3. Left out, on purpose

LED Effect (the owner). Removing autotune from a motor and typing a motor's data in the dashboard: Config and its earlier
versions do it. Removing models, Cartographer's temperature calibration, backlash and offsets, other eddy plugins, several
probes at once. None of it can be tried on the owner's printer unless he has the hardware.
