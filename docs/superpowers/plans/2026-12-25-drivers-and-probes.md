# Motor drivers and scanning probes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Set up TMC Autotune and calibrate the scanning probes (Cartographer, Beacon, Klipper's eddy) from the dashboard.

**Architecture:** Two cards on Control / Calibration, shown only where the plugin or the probe is. The motor list comes from
the plugin's own file through one new backend route; the choices are written in the config by the code that already saves the
input shaper, made general. The probe card sends the plugins' commands and reads their status objects and console lines; the
precision tests are kept by `backend/tune_results.py`.

**Tech Stack:** Python standard library and Flask (backend), React 18 without JSX (`h()`), ES2020, Playwright tests against
`tests/ui/mock_server.py`, plain `check(name, cond, details)` tests.

**Spec:** `docs/superpowers/specs/2026-12-25-drivers-and-probes-design.md` (read it whole: it has the plugins' facts, the
commands, the console lines and what is left out). The approved pictures are in the Claude Design canvas «KlippEye, TMC
Autotune e sonde».

| # | Task | Release | Status |
|---|---|---|---|
| 1 | Motor drivers: TMC Autotune | 1.204.0 | done (1.204.0, branch claude/motor-drivers) |
| 2 | Probe card: Cartographer | 1.205.0 | done (1.205.0, branch claude/probe-cartographer) |
| 3 | Probe card: Beacon and Klipper's eddy probes | 1.206.0 | done (1.206.0, branch claude/probe-beacon-eddy) |

## Global Constraints

- `CLAUDE.md` sections 3, 4 and 5 and `frontend/DESIGN.md` hold: tokens only, every layer a `Layer` in `Presence` with its
  enter and leaving rules, all 13 languages, `/ponytail` for code, `/humanizer` for texts.
- Never name another printer interface, anywhere. The plugins' names are fine.
- The look is the approved mockup's. The Italian texts of the tables below are the approved ones: do not reword them. The
  English text is the key; write the other 11 languages.
- No poll of its own in a new card (`tests/ui/traffic_test.py` is near its limit): read once, or when `busy` or
  `capabilities` change, or from `printerSnapshot`.
- Nothing is sent to the printer at mount. What moves or restarts it: a tap, then a question (`ConfirmDialog` or the review
  sheet). Locked by `lockReason` and `busy`, checked again at the confirm (`refusedBusy`). A guest has no buttons.
- A number typed by a person or read from Klipper may be missing or a string: the card never shows NaN.
- JavaScript within ES2020; phone from 320 px wide.
- A new check's name starts with the release (`"1.204.0: …"`, then `"... "`).
- Each task: `VERSION`, `CHANGELOG.md`, `docs/FEATURES.md` with `docs/FUNZIONI.md`, `docs/API.md` for a route, the built
  page, this table's row, `docs/superpowers/STATUS.md`.

## Review Focus

- The section to change is in an included file, or in Klipper's own block, or the file ends without a newline: nothing else in
  the file changes and no section is written twice (task 1).
- Klipper restarts, or the emergency stop is pressed, in the middle of a run: no dialog stays stuck, no button stays locked
  (task 2).
- The page is reloaded, or a second device opens, during Cartographer's search: the search's dialog comes back; a guest never
  sees a dialog with commands (task 2).
- `best=infmm`, a noisy threshold, a threshold that passes the first look and fails the check: the chart and the words stay
  right (task 2).
- Klipper refuses the command (`!! Must home x and y`, `!! Nozzle temperature must be below 150C`): its words are shown next
  to the step, and the step can be started again (tasks 2 and 3).

---

### Task 1: Motor drivers: TMC Autotune (1.204.0)

**Files:**
- Create: `backend/motor_database.py`, `frontend/src/app/50c-config-sections.js`, `frontend/src/app/44e-motor-drivers.js`,
  `frontend/src/css/44e-motor-drivers.css`
- Modify: `backend/klippeye_backend.py` (route, next to `/api/tune/results`), `frontend/src/app/57b-shaper.js` (its writer
  moves out), `13-capabilities.js`, `19-layout.js`, `44c-phase-correction.js`, `71-desktop-pages.js`, `99-main.js`,
  `tests/ui/mock_server.py`
- Test: `tests/backend/test_motor_database.py`, `tests/backend/test_services.py` (the route), `tests/ui/motor_drivers_test.py`

**Interfaces:**
- Consumes: `configFilesApi`, `configVersionsApi.keep`, `DropdownSelect`, `Layer`, `Presence`, `refusedBusy`,
  `printerSnapshot`, `onRestartKlipper` (as `ShaperCard` gets it).
- Produces:
  - `motor_database.find(klipper_path) -> str | None`; `motor_database.read(path) -> list[dict]` with
    `{"id", "resistance", "inductance", "torque", "current", "steps"}`, sorted by id, an alias that is not deprecated with its
    motor's values.
  - `GET /api/tune/motors` -> `{"installed": bool, "motors": [...]}` (a guest may read it: the prefix is already allowed).
  - `planConfigSections(sections)` -> `[{ path, before, next }]`, `saveConfigSections(sections)` -> `[path]`, with
    `sections = [{ name: "autotune_tmc stepper_x", values: { motor: "…", voltage: 48 } }]`. `saveShaperSetting` uses the second.
  - `capabilities.drivers`: `[{ stepper, chip, object, family, tune, stall, homing }]`: `family` `"xy"`, `"z"` or the
    stepper; `tune` `null` or `{ motor, goal, voltage }`; `stall` `null` or the options to carry over (`{ sgt }`,
    `{ sg4_thrs }` or both); `homing` `{ speed, rotation }`. `capabilities.phaseSteppers`: names, `[]` without phase
    correction. `capabilities.ownMotors`: the `[motor_constants]` of the person's config, in the route's shape.
  - `phaseLink.calibrate`: a function while the phase card can open its Calibrate dialog, else `null`.

**Texts** (English key → approved Italian):

| English | Italian |
|---|---|
| Motor drivers | Driver dei motori |
| To set up | Da impostare |
| {n} motors · {on} of {total} motors | {n} motori · {on} di {total} motori |
| TMC Autotune tunes each driver for the motor it drives. Choose the printer's motors. | TMC Autotune regola ogni driver sul motore che comanda. Scegli i motori della stampante. |
| Choose the motor | Scegli il motore |
| Until you save, the drivers use the values in printer.cfg. | Finché non salvi, i driver usano i valori di printer.cfg. |
| Motor: {names} | Motore: {names} |
| The model is printed on the motor's label. Not in the list? Add its [motor_constants] section to printer.cfg. | Il modello è scritto sull'etichetta del motore. Non è in elenco? Aggiungi la sua sezione [motor_constants] a printer.cfg. |
| How it should work | Come deve lavorare |
| Auto · Quiet · Performance | Auto · Silenzioso · Prestazioni |
| Here it means performance. / Here it means quiet. | Qui vuol dire prestazioni. / Qui vuol dire silenzioso. |
| Less noise, less force at high speed. | Meno rumore, meno forza alle velocità alte. |
| More force at high speed, a little more noise. | Più forza alle velocità alte, un po' più di rumore. |
| Voltage at the driver (V) | Tensione al driver (V) |
| The one of the supply wired to the driver: usually 24, sometimes 48. | Quella dell'alimentatore collegato al driver: di solito 24, a volte 48. |
| The same motor on {names} | Lo stesso motore su {names} |
| The voltage must be from 10 to 60. | La tensione deve essere tra 10 e 60. |
| At {v} V and {a} A Klipper would stop with this motor. Check the voltage. | Con questo motore a {v} V e {a} A Klipper si fermerebbe. Controlla la tensione. |
| To save: {names} | Da salvare: {names} |
| Review and save | Rivedi e salva |
| What changes | Cosa cambia |
| {motor} at {v} V | {motor} a {v} V |
| {names}, {goal} mode | {names}, modalità {goal} |
| CoolStep off on {names} | CoolStep spento su {names} |
| Phase correction needs it | Lo chiede la correzione di fase |
| Homing without endstops: {names} | Homing senza endstop: {names} |
| No change: the sensitivity stays {n} | Non cambia: resta la sensibilità {n} |
| Homing speed of {names}: {n} mm/s | Velocità di homing di {names}: {n} mm/s |
| With Autotune it should be above {min} mm/s | Con Autotune conviene più di {min} mm/s |
| From now on Autotune decides | Da ora decide Autotune |
| The drivers can run hotter: check that the fan reaches them. | I driver possono scaldare di più: controlla che la ventola li raggiunga. |
| At the first homing keep a hand on the emergency stop. | Al primo homing tieni la mano sull'arresto di emergenza. |
| Klipper restarts. The version before stays in Config. | Klipper si riavvia. La versione di prima resta in Config. |
| Lines written in {file} | Righe scritte in {file} |
| Save and restart | Salva e riavvia |
| The drivers of {names} changed: the phase correction must be calibrated again. | I driver di {names} sono cambiati: la correzione di fase va calibrata di nuovo. |

- [ ] **Step 1: the motor list.** Tests first, in `tests/backend/test_motor_database.py`, on a temporary Klipper folder whose
  `klippy/extras/autotune_tmc.py` is a symlink to another folder with a small `motor_database.cfg` (two motors, a good alias,
  a deprecated one, inline comments): `find` follows the link; `plugins/` wins over `extras/`; without the file `None`; `read`
  gives the numbers as numbers, the alias with its motor's values, no deprecated alias, a motor with a broken number left out.
  Then the module (`configparser.RawConfigParser(strict=False, inline_comment_prefixes=("#", ";"))`).
- [ ] **Step 2: the route.** In `test_services.py`: with the plugin `{"installed": True, "motors": […]}`; Moonraker down, or
  no plugin, `{"installed": False, "motors": []}` with 200; a guest may read it. Klipper's folder is `klipper_path` of
  Moonraker's `/printer/info`. Describe it in `docs/API.md`, add it to the mock.
- [ ] **Step 3: the live values.** `/api/printer?with=` (`printer_extras`) also lets through a driver, `^tmc\d{4} .+$`, with
  `run_current` and `temperature`, and `profile_problems` of `phase_correction`. The dashboard asks for the drivers only while
  the card is on the page (`printerSnapshot`, as the chart does with its sensors): no request of its own, nothing more on
  the other pages. Tests: in `test_services.py` next to those of `with=`, and in the browser test.
- [ ] **Step 4: the config writer.** Move `writeShaperSection`, `readConfigFresh`, `includedConfigFiles` and
  `findIncludedShaper` out of `57b-shaper.js` into `50c-config-sections.js`, by section name instead of `input_shaper`. Several
  sections in one call share the file's text, so two of them in the same file are one write. The header match allows more
  than one space inside the name. `saveShaperSetting` becomes a call of it: `tests/ui/shaper_test.py` passes unchanged.
- [ ] **Step 5: capabilities.** `driversFrom(settings)` as in Interfaces, in the order X and Y, Z, extruders, the others.
  Klipper gives option names in lower case (`driver_sgthrs`). A stepper is homed on its driver when its `endstop_pin` names a
  `tmc…:virtual_endstop`. No drivers: `[]`.
- [ ] **Step 6: the browser test, written before the card.** `tests/ui/motor_drivers_test.py`, phone 390 and desktop 1280,
  with `X` and `Y` TMC5160 (X and Y homed on their driver, `driver_SGT: 2`, `driver_TBL: 2`), `Z`, `Z1`, `Z2` TMC2209, the
  extruder TMC2240 with a temperature, phase correction present. Checks, at least:
  - no plugin and no section: no card, and one request for the motors, not repeated; no TMC section: no card and no request;
  - the three rows, their chips, «To set up»; a guest sees them and has no button;
  - the dialog: a search finds a motor by part of its model; the figures under it; what Auto means for X (performance) and
    for a Z motor of 0.5 Nm (quiet); 5 V refused; a motor that would stop Klipper refused with the reason;
  - «The same motor» off: the row splits;
  - the review: the four kinds of line of the spec, the right file name; the text saved in `printer.cfg` is exactly the old
    one plus the sections (`motor`, `voltage: 48`, `semin: 0`, `sgt: 2` for X), before Klipper's block; the version kept; one
    restart;
  - a section that is already in an included file, with `tbl: 2`: changed there, `tbl` kept, nothing in `printer.cfg`;
  - a print starts while the sheet is open: nothing is written, the reason is shown;
  - after: motor, mode, current and temperature in the rows, «6 motors» in green; `profile_problems` on X: the note, and
    «Calibrate» opens the phase dialog;
  - 320 px, light page and a wide font: nothing sticks out or is cut.
- [ ] **Step 7: the card and its two layers** in `44e-motor-drivers.js`. Names: `stepper_x` «X», `stepper_z1` «Z1», the
  extruder's word already used by the dashboard; joined with `Intl.ListFormat(LOCALE)`. Model names: the part before the
  first dash is the brand (three letters or fewer in capitals, else the first letter), the rest in capitals, a dash's place
  taken by a space after the brand only; the person's own motors as they wrote them. New voltage: 24, or the group's own.
- [ ] **Step 8: place it**: layout ids `drivers` (and its title), `99-main.js`, `71-desktop-pages.js`.
- [ ] **Step 9: 13 languages, docs, version, build**, then `ruff check .`, the tests above, `tests/ui/shaper_test.py`,
  `phase_correction_test.py`, `layout_test.py`, `desktop_test.py`, `radii_test.py`, `a11y_test.py`, `traffic_test.py`,
  `narrow_test.py`, `tests/test_colours.py`, `test_look.py`, `test_layers.py`, `test_mock_routes.py`, `test_docs.py`,
  `frontend/tools/i18n.py check`. Commit.

### Task 2: Probe card: Cartographer (1.205.0)

**Files:**
- Create: `frontend/src/app/44f-probe.js`, `frontend/src/css/44f-probe.css`
- Modify: `backend/tune_results.py`, `backend/klippeye_backend.py` (`/api/tune/results`), `13-capabilities.js`, `19-layout.js`,
  `71-desktop-pages.js`, `99-main.js`, `tests/ui/mock_server.py`
- Test: `tests/backend/test_tune_results.py`, `tests/ui/probe_card_test.py`

**Interfaces:**
- Consumes: `useSaveConfig().confirm` as `onSaveConfig`, `klipper.emergencyStop` as `onEmergencyStop`, `sendLongGcode`,
  `refusedBusy`, `onConsoleStore`, `ManualProbeSheet` (opens by itself), `.timelapse-steps`.
- Produces:
  - `tune_results.parse_probe(entries) -> list[dict]`: `entries` are Moonraker's console records (`message`, `time`); a result
    is `{"tool": "probe", "kind": "probe", "method": "touch" | "probe", "range": 0.004, "samples": 5, "time": <the
    record's>}`. `/api/tune/results?kind=probe` reads the console only, not the log, and keeps the last 20 as the others.
  - `capabilities.scanProbe`: `null` or `{ kind, point: [x, y], touchMax, … }`; for `"cartographer"` also `scan: [names]`,
    `touch: { name: { threshold, speed } }`.
  - `parseTouchRun(lines)` -> `null` or `{ from, to, speed, limit, checks, tries: [{ threshold, range, ok }], promising,
    verified: { threshold, range, count } | null, done: { threshold, speed } | null, failed: { from, to } | null, error }` of the
    last «Starting touch calibration» in the lines (`range` is `null` for `inf`).
  - `ProbeCard({ capabilities, lockReason, homedAxes, hotend, z, busy, onSaveConfig, onEmergencyStop })`, whose steps, rows and
    commands come from one description per kind, so task 3 adds two descriptions and no second card.

**Texts:**

| English | Italian |
|---|---|
| Probe (exists) · Scan · Touch · Paper | Sonda · Scansione · Tocco · Foglio |
| Measures the bed without touching it | Misura il piatto senza toccarlo |
| Threshold {n}, {speed} mm/s | Soglia {n}, {speed} mm/s |
| Never calibrated | Mai calibrata |
| Until Klipper restarts, then «default» again. | Finché Klipper non si riavvia, poi torna «default». |
| Precision of the touch / Precision of the scan | Precisione del tocco / Precisione della scansione |
| Good · Acceptable · Poor | Buona · Accettabile · Scarsa |
| {n} touches on the same spot, {when} / {n} measurements on the same spot, {when} | {n} tocchi nello stesso punto, {when} / {n} misure nello stesso punto, {when} |
| Calibrate the probe | Calibra la sonda |
| Done · To do · To save (states of a step) | Fatta · Da fare · Da salvare |
| The probe learns how far the bed is. Without paper: do the touch first. | La sonda impara a che distanza è il piatto. Senza foglio: fai prima il tocco. |
| Finds the threshold at which the probe feels the nozzle touch the bed. | Trova la soglia con cui la sonda sente l'ugello toccare il piatto. |
| Nozzle below {max} °C (now {n} °C) | Ugello sotto i {max} °C (ora {n} °C) |
| Nozzle and bed must be clean | Ugello e piatto devono essere puliti |
| Writes the calibrations in printer.cfg and restarts Klipper. | Scrive le calibrazioni in printer.cfg e riavvia Klipper. |
| Model name | Nome del modello |
| Start · Again | Avvia · Rifai |
| Looking for the threshold | Ricerca della soglia |
| Difference between the touches (mm) | Differenza tra i tocchi (mm) |
| limit {n} mm · threshold tried | limite {n} mm · soglia provata |
| {n} looks good. Now {count} touches to check it. | La {n} promette bene. Ora {count} tocchi di verifica. |
| Stay near the printer. Once started, the search stops only like this: | Resta vicino alla stampante. Una volta partita, la ricerca si ferma solo così: |
| Threshold found: {n} | Soglia trovata: {n} |
| {count} test touches, all within {mm} mm. | {count} tocchi di prova, tutti entro {mm} mm. |
| Later · Save and restart | Più tardi · Salva e riavvia |
| No threshold found | Nessuna soglia trovata |
| None from {from} to {to} is steady enough. Clean the nozzle and the bed, then try higher. | Nessuna tra {from} e {to} è abbastanza costante. Pulisci ugello e piatto, poi prova più in alto. |
| Try up to {n} | Prova fino a {n} |

- [ ] **Step 1: the precision tests in the backend.** Tests first, with the exact messages of the spec: touch and probe, one
  message with several lines, with and without `// `, the sample count from the line before, a result with no line before
  (`samples: None`), the console's time kept, the same console read twice kept once. Then `parse_probe` and the route.
- [ ] **Step 2: `parseTouchRun`, tested from the page** (`P.pg.evaluate`) with the spec's lines: a whole good search; `inf`; a
  noisy threshold (no column); one that looks good and fails the check, then the next; not found; two searches in the same
  console (the last counts); an `!!` line after the start.
- [ ] **Step 3: capabilities**: `scanProbe`, `point` and `touchMax` as in the spec.
- [ ] **Step 4: the browser test, written before the card**: `tests/ui/probe_card_test.py`. At least: no probe, no card and no
  extra request; the two rows and their models, a change of model sends `CARTOGRAPHER_SCAN_MODEL LOAD=…`; never calibrated:
  «Calibrate» is the main button and there is no «Verify»; the exact scripts sent for scan with paper, scan with touch,
  touch, verify, with the printer homed, homed only in X and Y, not homed, and with Z at 0.2; touch locked at 180 °C with the
  reason; the paper test's sheet over the dialog; Klipper's refusal next to the step; the search live from the console, after
  a reload, found, not found and tried again, stopped by the emergency stop (one request, the dialog goes); «Save and
  restart» sends one `SAVE_CONFIG`; «Save» closed with nothing to save; the verdicts at 0.010, 0.0101, 0.025 and 0.0251; a
  guest; a print; 320 px, light page, wide font.
- [ ] **Step 5: the card** from the approved mockup, its dialog and the search's.
- [ ] **Step 6: place it, 13 languages, docs, version, build, the same tests as task 1's last step.** Commit.

### Task 3: Probe card: Beacon and Klipper's eddy probes (1.206.0)

**Files:** `frontend/src/app/44f-probe.js`, `13-capabilities.js`, `tests/ui/mock_server.py`, `tests/ui/probe_card_test.py`, docs.

**Interfaces:**
- Consumes: the descriptions of task 2.
- Produces: `scanProbe` for `"beacon"` (`scan: [names]`, `contact`: `default_probe_method` is `contact`) and for `"eddy"`
  (`chip`, `calibrated`: the section has `calibrate`, `tap`: `tap_threshold` or 0, `canTap`, `homesZ`, `drive`).

**Texts:**

| English | Italian |
|---|---|
| Contact | Contatto |
| Precision of the contact | Precisione del contatto |
| The probe learns how far the bed is. With contact it does it alone, without paper. | La sonda impara a che distanza è il piatto. Con il contatto fa da sola, senza foglio. |
| Writes the calibration in printer.cfg and restarts Klipper. | Scrive la calibrazione in printer.cfg e riavvia Klipper. |
| Coil current | Corrente della bobina |
| A few seconds, with the probe 20 mm from the bed. | Pochi secondi, con la sonda a 20 mm dal piatto. |
| With paper the first time, then with touch too. | Con il foglio la prima volta, poi anche con il tocco. |
| Three tries in a row: guess, refine, verify. | Tre prove di fila: stima, affina, verifica. |
| After each step Klipper saves and restarts. | A ogni passo Klipper salva e si riavvia. |
| Current {n}, calibrated | Corrente {n}, calibrata |
| Threshold {n} | Soglia {n} |
| Put the toolhead by hand over the middle of the bed, about 20 mm up. | Porta a mano la testina sopra il centro del piatto, a circa 20 mm. |
| This printer homes Z with this probe: the first scan needs a few commands typed by hand. They are in Klipper's guide on eddy probes. | Questa stampante fa l'homing di Z con questa sonda: la prima scansione chiede qualche comando scritto a mano. Sono nella guida di Klipper sulle sonde eddy. |

- [ ] **Step 1: the browser test** for each kind, with the exact scripts of the spec: Beacon with contact and with paper, its
  model menu (`BEACON_MODEL_SELECT NAME=…`), contact locked above 180 °C; eddy: each step's script, `G1 Z5` before each of the
  three tries, «Save and restart» in place of «Start» when Klipper has something to save, touch absent without its command,
  the scan's touch closed without a threshold, the Z endstop case (step 1 without moves, step 2 closed with the reason).
- [ ] **Step 2: the two descriptions.** Whether the coil current was ever calibrated is told by the raw config
  (`configfile=config`, read when the dialog opens): the parsed settings show the default 15 either way.
- [ ] **Step 3: 13 languages, docs, version, build, tests.** Commit.
