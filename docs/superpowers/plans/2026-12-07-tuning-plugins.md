# Tuning plugins (phase correction, Shake&Tune, Wobblescope) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Use three Klipper plugins from the dashboard when they are installed: klipper-phase-correction (status,
switch, calibration and verification with their settings, reports, notifications), Shake&Tune and Wobblescope (the
input shaper card measures with any of the three tools and saves type, frequency and damping in `printer.cfg`; belts
and speeds to avoid). Each part stays hidden when its plugin is missing.

**Architecture:** The backend learns about the plugins from what is already there: Klipper's objects and config through
Moonraker, the console and `klippy.log` for Shake&Tune's results (kept in a small file because the console forgets),
Wobblescope's HTTP API on `127.0.0.1:7140` through a narrow backend proxy, and the nginx site files for the plugins' own
pages. The dashboard adds one card (phase correction, on Control) and grows the input shaper card and the maintenance
and motion settings. Each task is one branch from `origin/main`, one release, one PR.

**Tech Stack:** Python 3.11 standard library + Flask/waitress (backend), standard library only (notifier), React 18
without JSX (`h()`), ES2020, Playwright UI tests against `tests/ui/mock_server.py`, plain `check(name, cond, details)`
tests.

**Spec:** the owner's choices of 7 Dec 2026 in the chat (items 1, 2, 4, 5, 6, 7, 8, 9 of the list of integrations;
item 6 rewritten as «the input shaper card detects Shake&Tune and Wobblescope, lets me choose which tool measures besides
Klipper's SHAPER_CALIBRATE, takes each tool's parameters, shows graphs and results, and saves shaper_freq, shaper_type
and damping_ratio in printer.cfg»), the plugins' own documentation (klipper-phase-correction `docs/*.md`, Shake&Tune
`docs/macros/*.md`, Wobblescope `README.md` and `crates/daemon/src/api/mod.rs`), and `CLAUDE.md`.

## What the plugins offer (read once, from their repositories, 7 Dec 2026)

- **Phase correction** (`[phase_correction]` in `printer.cfg`): status object `phase_correction` (fields in its
  `docs/status.md`: `enabled`, `active{stepper:bool}`, `profile_ok`, `profile_problems{stepper:[str]}`, `profile_error`,
  `broken`, `saved`, `progress{mode,stepper,index,total,speed,dir,elapsed,eta}|null`, `last_run{mode,stepper,started,
  finished,ok,error,stopped,report,warnings}|null`, `results_root`, `results_path`, `speeds{calibration,verify,max_speed,
  sec_per_speed{calibration,verify},defaults{stepper:{calibration,verify,period_mm,un}}}`, `settings{values,accel_chips}`,
  `checks{numpy,accelerometer}`). Commands `PHASE_CORRECTION_CALIBRATE`, `_VERIFY`, `_ENABLE`, `_DISABLE`; all are
  refused by the plugin while a print runs or is paused. Stop: `POST /printer/phase_correction/stop` (a Klipper
  endpoint Moonraker forwards). Reports `calibration-*.json` and `verify-*.json` (+ `.png`) in
  `<results_root>/<results_path>` (default `config` / `phase_correction`).
  Verify report: `by_arm.on.<stepper>.disp_harm.{cells:[{speed,off_um,on_um,change,ci:[lo,hi]}], total:{change,ci,
  off_um,on_um}, worst:{speed,change}, best, overall}`; `disp_band` the same for all vibration ≥ 20 Hz; `meta.time`.
- **Shake&Tune** (`[shaketune]`): macros `AXES_SHAPER_CALIBRATION`, `COMPARE_BELTS_RESPONSES`,
  `CREATE_VIBRATIONS_PROFILE` with the parameters in its docs; PNG graphs in `config/ShakeTune_results/{input_shaper,
  belts,vibrations}/`; the numbers only in the console: `X axis frequency profile generation...`, then
  `    -> Best shaper: MZV @ 54.2 Hz (with a damping ratio of 0.080)` or the two lines `-> For performance: …` /
  `-> For low vibrations: …`; `Belts estimated similarity: 93.4%`, `Mechanical health: …`;
  `Lowest vibrations speeds (N ranges sorted from best to worse):` then `1: 92.0 to 118.0 mm/s` lines.
- **Wobblescope** (own service, port 7140): `GET /api/status`, `GET /api/chips`, `POST /api/tests`
  `{chips:[section], kind:"axes"|"belts", axes:["x","y"], mode:"sweep"|"pulse", overrides:{freq_start,freq_end,
  hz_per_sec,accel_per_hz,sweeping_accel,sweeping_period,move_speed}}`, `POST /api/tests/{id}/emergency-stop`,
  `GET /api/sessions/{id}`, `GET /api/results`, `GET /api/results/{id}`. **The analysis runs in the browser** (WebAssembly):
  the service stores raw sessions, and a result exists only after the person saves it in Wobblescope's page. A saved
  result (`ResultRecord`) has `axes:[{axis, analysis:{per_chip:[{chip, datasets:[[i,{name,freq_bins,psd_x,psd_y,psd_z,
  psd_sum}]], recommendation:{best,for_performance,all:[…],settings}}]}, snippets}]`, `fit_params`, `selection`.
  Only input shaper results are stored; belts and vibrations are not.

## How to run it (the owner's choice: subagents)

As `CLAUDE.md` section 7: first `todo` row, one implementer subagent per task, one reviewer, PR, CI green, merge, next.
In the task's own commit set its row to `done (<version>, branch <name>)`.

| # | Task | Owner's item | Status |
|---|---|---|---|
| 1 | Plugins' pages: find them and open them | 9 | done (1.176.0, branch plugin-pages) |
| 2 | Phase correction card: state and switch | 1 | done (1.177.0, branch phase-card) |
| 3 | Phase correction: calibrate and verify with settings | 2 | done (1.178.0, branch phase-run) |
| 4 | Phase correction: the reports | 4 | done (1.179.0, branch phase-reports) |
| 5 | Phase correction: notifications | 5 | done (1.180.0, branch phase-notify) |
| 6 | Input shaper card: choose the tool, Shake&Tune, save the damping | 6 | done (1.181.0, branch shaper-tools) |
| 7 | Input shaper card: Wobblescope | 6 | done (1.182.0, branch wobblescope) |
| 8 | Belts in maintenance | 7 | done (1.183.0, branch belts-maintenance) |
| 9 | Speeds to avoid in motion settings | 8 | done (1.184.0, branch speeds-to-avoid) |

## Global Constraints

- Never name or compare with other printer interfaces or companion apps, anywhere (the plugins' own names are data).
- The printer is real: a measurement, `G28`, enabling or disabling the correction run only from a button the person
  pressed, behind a `ConfirmDialog` that says what moves; every measurement button is disabled with the reason while a
  print runs or is paused, or while another measurement runs.
- A guest (`access.guest_may`) never starts, stops, switches or saves anything; the Wobblescope proxy refuses a guest's POST.
- Every user-facing text in `tx()` (dashboard) or `bt()` (backend) with all 13 translations; `python3 frontend/tools/i18n.py check` passes.
- Code, comments, commits, PRs, docs in English; `docs/GUIDE.md` ↔ `docs/GUIDA.md`, `docs/FEATURES.md` ↔ `docs/FUNZIONI.md` change together.
- No new dependency (Shake&Tune's and Wobblescope's data are read as files, console text and JSON); the notifier stays standard library only.
- Files the backend writes go through `atomic.write_text` / `write_json_atomic`.
- A plugin that is not installed hides its part completely; a plugin that does not answer shows one plain line, never an error dialog.
- Dashboard: tokens only, the components and rules R1 to R5 of `CLAUDE.md` section 5, `Presence` on every new layer
  with enter and `[data-presence="leaving"]` rules, text ≥ 12 px, ES2020, phone and desktop layouts both checked.
- Light on the Pi: no polling at rest. Phase correction status is read when its card opens and after a Klipper
  restart; every 2 s only while `progress` is not null; `tests/ui/traffic_test.py` (idle ≤ 5.0 req/s) still passes.
- Long commands (a calibration takes ~12 min) are sent with `fireGcode`: the HTTP answer may time out while Klipper
  keeps running it; the card follows `progress`, not the answer.

## Review Focus

1. Plugin missing or Klipper not ready: no card, no button, no error; the mock has each plugin off by default and every task tests that.
2. A print starts while a phase correction dialog is open: «Start» is refused with the reason (tasks 2, 3 test it).
3. The console no longer has Shake&Tune's lines (Klipper restarted, `klippy.log` rotated): the result seen earlier is
   still shown from `tune_results.json` (task 6 tests it).
4. Wobblescope answers 401/403 (Moonraker's trusted clients) or is down: one line «Wobblescope does not answer» with its
   reason, the other tools still work (task 7 tests it).
5. `printer.cfg` with `[input_shaper]` in `SAVE_CONFIG`'s block, or in an included file: the damping is written in the
   same place as type and frequency, never a second section (task 6 tests both).

---

### Task 1: Plugins' pages: find them and open them

**Why:** the phase correction panel and Wobblescope's page live on the web server; their address depends on the
install (port 80 with KlippEye's site, the moved page's port, `/server/phase-correction/` or the older
`/phase-correction/`, Wobblescope also on `:7140`). Nobody should have to type it.

**Files:**
- Modify: `scripts/web_front.py` (new `plugin_pages()`), `backend/klippeye_backend.py` (route), `frontend/src/app/56-system.js` (a «Plugin pages» card)
- Create: `frontend/src/app/13b-plugin-pages.js`
- Test: `tests/backend/test_access_network.py`, `tests/ui/plugin_pages_test.py`, `tests/ui/mock_server.py`

**Interfaces:**
- Produces: `web_front.plugin_pages() -> [{"id": "phase_correction"|"wobblescope", "path": str, "port": int}]`;
  `GET /api/plugin_pages` → `{"pages": [...]}` (guests may read); dashboard `usePluginPages()` → `{phase_correction: url|null, wobblescope: url|null}`
  and `PluginPageButton({ id, label })` (renders nothing when the url is null).

- [ ] **Step 1: Failing test** in `test_access_network.py`: with a temporary nginx dir holding a moved site on 81 with
  `location /phase-correction/ { alias …; }` and KlippEye's site with the Wobblescope include block,
  `plugin_pages()` returns `phase_correction` at `/phase-correction/` port 80 when KlippEye's site has it, else port 81;
  `/server/phase-correction/` wins over `/phase-correction/` when both exist; `wobblescope` at `/wobblescope/` from the
  include; no nginx dir → `[]`. Check `"<release>: plugin pages found in the nginx sites"`.
- [ ] **Step 2:** run `python3 tests/backend/test_access_network.py`; expect FAIL (no function).
- [ ] **Step 3:** implement with `kept_locations` and `ports_in` (reads files, no root needed); the route adds
  `wobblescope` at port 7140 path `/` when no nginx path exists and `GET http://127.0.0.1:7140/api/status` answers within 1 s.
- [ ] **Step 4:** UI test: mock `plugin_pages` flag; System page shows «Phase correction panel» and «Wobblescope»
  buttons, each opening `location.protocol//location.hostname:<port><path>` (`:80` left out) in a new tab
  (`target=_blank`, `rel=noopener`); with an empty list the card is absent. Check how `android/…/MainActivity.java`
  treats a same-host link on another port and say it in the GUIDE (no app change in this task).
- [ ] **Step 5:** translations, FEATURES/FUNZIONI, release minor, PR.

### Task 2: Phase correction card: state and switch

**Files:**
- Create: `frontend/src/app/44c-phase-correction.js`, `frontend/src/css/44c-phase-correction.css`
- Modify: `frontend/src/app/13-capabilities.js` (`phaseCorrection: hasSection("phase_correction")`), the Control page list of cards (`99-main.js`, `HOME`/Control card ids), `tests/ui/mock_server.py`
- Test: `tests/ui/phase_correction_test.py`

**Interfaces:**
- Produces: `usePhaseCorrection(active)` → `{status, reload}` (status = the `phase_correction` object or null), read by
  tasks 3 and 4; `PhaseCorrectionCard({ capabilities, lockReason, homedAxes })`, card id `phase`.

- [ ] **Step 1: Failing test.** Mock flag `phase_correction` serves the object (fixture copied from the field list
  above: two motors, enabled, `active` both true, `profile_ok` true, `saved` a time). Checks: Control shows the card
  only with the flag; the header badge says «On · 2 of 2 motors»; with `active.stepper_y` false and
  `profile_problems.stepper_y = ["mres 2->3"]` the card says the Y motor is off and why, next to that motor (rule R5);
  `broken` shows as a danger tile; «Turn off» sends `PHASE_CORRECTION_DISABLE`, «Turn on» sends
  `PHASE_CORRECTION_ENABLE` (no `FORCE`); both disabled with the reason while `print_stats.state` is `printing`; with
  no `saved` the card says «Not calibrated yet» and no switch; the panel button of task 1 shows when its url exists;
  at rest no request repeats (count `/printer/objects/query?phase_correction` over 10 s: one).
- [ ] **Step 2:** run `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers python3 tests/ui/phase_correction_test.py …`; expect FAIL.
- [ ] **Step 3:** implement: one query `phase_correction` when the card mounts and after Klipper's `ready`; after a
  switch, one query 1 s later.
- [ ] **Step 4:** test passes; `traffic_test.py`, `a11y_test.py`, `laws_test.py`, `radii_test.py` pass.
- [ ] **Step 5:** translations, FEATURES/FUNZIONI and a GUIDE/GUIDA section «Phase correction», release minor, PR.

### Task 3: Phase correction: calibrate and verify with settings

**Decision (from the plugin's docs, see the answer to the owner of 7 Dec):** every setting is an optional G-code
parameter, so the dashboard offers the common ones and sends only what the person changed. Offered:
- Calibrate: motor (all / one of `steppers`), speed points (quick 6 / standard 12 / fine 15, log-spaced from the
  lowest motor speed to the highest one the toolhead limit allows: `MAX_SPEED / un` with `un` from `speeds.defaults`),
  lowest motor speed (owner's ask of 7 Dec: he never prints below 100 mm/s; default 20, raised freely, at least 2 and
  below the highest; its note says these are motor speeds, that a motor runs slower than the toolhead in accelerations
  and diagonal moves, and that below the lowest point the correction keeps the lowest measured values), toolhead
  speed limit (`MAX_SPEED`, default `speeds.max_speed`), Z height (`Z_HEIGHT`), acceleration (`ACCEL`),
  accelerometer (`ACCEL_CHIP`, from `settings.accel_chips`, only with two or more), model (`MODEL=table|static`),
  «Verify afterwards» (one script `PHASE_CORRECTION_CALIBRATE …\nPHASE_CORRECTION_VERIFY …`: Klipper stops the script
  at an error, so the verification runs only after a good calibration).
- Verify: motor, repeats (`REPEATS` 2 to 10, default 3), speed points and lowest speed as above (default 10, as the
  plugin's own verification), fine sweep (`SWEEP=1`; it has its own range, so the speed fields hide), toolhead limit.
- Not offered (experimental or for testers): `WARM`, `SPLIT`, `AXES`, `JOINT`, `ARMS`, `RAW`, `HARMONICS`,
  `CENTER_X/Y`, `TRAVEL_SPEED`, `PHASE_CORRECTION_SETTINGS` (saved defaults), LIVE, CALIBRATE_LUT.
- Estimated time: points × motors × `sec_per_speed.calibration` (or `.verify` × repeats), shown before «Start».

**Files:**
- Modify: `frontend/src/app/44c-phase-correction.js` (dialog + run strip), `tests/ui/mock_server.py`
- Test: `tests/ui/phase_correction_test.py`

**Interfaces:**
- Consumes: `usePhaseCorrection` (task 2).
- Produces: `phaseCommand(kind: "calibrate"|"verify", choice, status) -> string` (pure, exported for the test page).

- [ ] **Step 1: Failing tests.** `phaseCommand` cases: nothing changed → `"PHASE_CORRECTION_CALIBRATE"`; motor Y,
  quick, limit 150 with `un` 0.7071 → `"PHASE_CORRECTION_CALIBRATE STEPPER=stepper_y SPEEDS=20,32.1,51.4,82.5,132.3,212.1 MAX_SPEED=150"`
  (log-spaced from 20 mm/s, one decimal; the top motor speed is `150 / 0.7071` = 212.1, capped at 280); the same with
  lowest speed 100 → `SPEEDS=100,116.2,135.1,157,182.5,212.1`; lowest 250 with top 212.1 → refused with the reason; verify with repeats 5 and sweep
  → `"PHASE_CORRECTION_VERIFY REPEATS=5 SWEEP=1"`. UI: the dialog shows the estimate; not homed → the script starts
  with `G28`; while `progress` is set the card shows «Point 6 of 24 · 40 mm/s · about 8 min left» and polls every 2 s,
  and stops polling when it is null; «Stop after this point» posts `/printer/phase_correction/stop` behind a confirm;
  when `last_run` changes the strip says finished / stopped / failed with `error`; «Start» refused while printing.
- [ ] **Step 2:** run; expect FAIL.
- [ ] **Step 3:** implement with `ConfirmDialog` (what moves: the whole bed must be clear, speeds up to N mm/s) inside
  `Presence`; fields remember nothing between openings (they start from the printer's defaults each time).
- [ ] **Step 4:** tests pass; `dialogs_back_test.py` (back closes the dialog, never stops a run) passes.
- [ ] **Step 5:** translations, GUIDE/GUIDA (what each setting means, in a few lines), release minor, PR.

### Task 4: Phase correction: the reports

**Files:**
- Create: `frontend/src/app/44d-phase-reports.js`
- Modify: `44c-phase-correction.js` (opens it), `tests/ui/mock_server.py` (two `verify-*.json` from `web/demo/verify.json`
  of the plugin's repository, rebuilt with `by_arm` by a small script kept in `tests/ui/fixtures/`)
- Test: `tests/ui/phase_correction_test.py`

**Interfaces:**
- Consumes: `status.results_root`, `status.results_path`, `status.tables_id`.
- Produces: `PhaseReports({ status })`: lists `/server/files/list?root=<results_root>&path=<results_path>`… via the
  existing Moonraker file helpers in `12-api.js`, newest first.

- [ ] **Step 1: Failing test.** Checks: the card shows per motor the newest verification: «Motor vibration −84 %
  (−88 to −80)», «all vibration −42 %», the weakest speed; a chart of off and on per speed (log speed axis, two lines,
  the CI as a band); a report whose `tables_id` differs from the status is marked «older tables»; a calibration report
  newer than every verification shows «estimate, not verified»; the PNG opens in the photo viewer; no reports → the
  card says «No report yet».
- [ ] **Step 2:** run; expect FAIL.
- [ ] **Step 3:** implement; the chart is SVG with the tokens (`--oui-chart-*`) like `57b-shaper.js`.
- [ ] **Step 4:** test passes, desktop layout too (`desktop_test.py`).
- [ ] **Step 5:** translations, release minor, PR.

### Task 5: Phase correction: notifications

**Files:**
- Modify: `notifier/klippeye_notifier.py` (`snapshot` query adds `phase_correction=last_run,profile_ok,profile_problems,broken,enabled,active`;
  a watcher that compares with the previous snapshot), `DASH_EVENTS` + the notifications settings page, translations
- Test: `tests/notifier/test_watcher.py`, `tests/ui/notifications_test.py`

**Interfaces:**
- Produces: events `phase_done` («Phase correction: calibration finished, motor vibration −84 %» / «… failed: <error>» /
  «… stopped») and `phase_off` («Phase correction switched off for stepper_y: mres 2->3» or `broken`).

- [ ] **Step 1: Failing tests:** a `last_run` whose `finished` changes sends one `phase_done` (the verify percentage
  read from the report's `by_arm` when `report` is a verify file, else none); the same `last_run` again sends nothing;
  `profile_ok` true → false sends one `phase_off` naming the motor and the problem; `broken` null → text sends one;
  an answer without `phase_correction` sends nothing and logs nothing; the two events have their switches (on by default).
- [ ] **Step 2:** run `python3 tests/notifier/test_watcher.py`; expect FAIL.
- [ ] **Step 3:** implement (the first snapshot after start only records the state, never sends).
- [ ] **Step 4:** tests pass.
- [ ] **Step 5:** translations, release minor, PR.

### Task 6: Input shaper card: choose the tool, Shake&Tune, save the damping

**Decision:** the card gets a tool switch (`oui-segmented`) above the measure buttons: «Klipper» always (when it can
measure today), «Shake&Tune» when `configfile.settings` has `shaketune` or the command `AXES_SHAPER_CALIBRATION` is
registered, «Wobblescope» when task 7 is done and `/api/plugin_pages` or `/api/wobblescope/status` finds it. The choice
is kept on this device (`ke_shaper_tool`). Each tool has its own parameter fields and results view; «Save» writes
`shaper_type_<axis>`, `shaper_freq_<axis>` and `damping_ratio_<axis>` in the same `[input_shaper]` place as today and
sends `SET_INPUT_SHAPER … DAMPING_RATIO_<axis>=…`.

**Files:**
- Create: `backend/tune_results.py`
- Modify: `backend/klippeye_backend.py` (routes), `frontend/src/app/57b-shaper.js`, `tests/ui/mock_server.py`
- Test: `tests/backend/test_tune_results.py` (new, plain script), `tests/ui/shaper_test.py` (existing; add checks)

**Interfaces:**
- Produces: `tune_results.parse(lines: list[str]) -> list[dict]` with dicts
  `{"tool":"shaketune","kind":"shaper","axis":"x","best":{"type":"mzv","freq":54.2},"performance":{…}|None,"damping":0.08,"time":float}`,
  `{"tool":"shaketune","kind":"belts","similarity":93.4,"health":str,"time":…}`,
  `{"tool":"shaketune","kind":"vibrations","good_speeds":[[92.0,118.0],…],"symmetry":88.1,"time":…}`;
  `tune_results.Store(data_dir).merge(found) -> list` (keeps the last 20 per kind in `tune_results.json`);
  `GET /api/tune/results?kind=` → `{"results":[…], "pngs":{kind:[file names, newest first]}}` reading the PNG names from
  `<config>/ShakeTune_results/<subfolder>/` (the `result_folder` of `[shaketune]` when set). Tasks 8 and 9 read the same route.
  Frontend: `saveShaperSetting(axis, type, freq, damping)` (damping optional: left out → the line is not touched).

- [ ] **Step 1: Failing backend tests** with the console lines quoted at the top of this plan: one axis with «Best
  shaper», one with «For performance» + «For low vibrations» (best = low vibrations, performance kept); belts and
  vibrations lines; a line without the axis header before it is ignored; `merge` twice with the same lines stores one;
  after the console is empty the stored result is still returned.
- [ ] **Step 2:** run `python3 tests/backend/test_tune_results.py`; expect FAIL.
- [ ] **Step 3:** implement; the route reads the console lines and `klippy.log` with the existing `_shaper_console_lines` and `_shaper_log_lines`.
- [ ] **Step 4: Failing UI checks** in `shaper_test.py`: without Shake&Tune no switch; with the mock's `shaketune` flag
  the switch shows two tools; Shake&Tune's fields are `FREQ_START`, `FREQ_END`, `HZ_PER_SEC`, `ACCEL_PER_HZ`, `SCV`,
  `MAX_SMOOTHING`, `Z_HEIGHT` (empty = its own default) and «Measure X» sends `AXES_SHAPER_CALIBRATION AXIS=X`
  (+ the filled ones); the results view shows the newest PNG of that axis and the recommendations as choices;
  «Save» with MZV 54.2 Hz ζ 0.080 writes `shaper_type_x: mzv`, `shaper_freq_x: 54.2`, `damping_ratio_x: 0.080` into
  the mock `printer.cfg` (the existing write path, a plain section and the `SAVE_CONFIG` block both) and sends
  `SET_INPUT_SHAPER SHAPER_TYPE_X=mzv SHAPER_FREQ_X=54.2 DAMPING_RATIO_X=0.080`; Klipper's own result saves its
  damping too (0.1 in «SHAPER_CALIBRATE» mode, the measured one in the other).
- [ ] **Step 5:** implement; run all of `shaper_test.py`, `a11y_test.py`, `laws_test.py`.
- [ ] **Step 6:** translations, GUIDE/GUIDA input shaper section, FEATURES/FUNZIONI, release minor, PR.

### Task 7: Input shaper card: Wobblescope

**Decision:** KlippEye starts Wobblescope's test and shows its progress, but cannot analyse it (the analysis is
WebAssembly in Wobblescope's page). When the test ends the card offers «Analyse in Wobblescope» (task 1's link, opening
the session); the person saves the result there; KlippEye then lists Wobblescope's saved results, draws them with the
existing chart (one dataset per chip and axis) and saves the chosen recommendation like task 6.

**Files:**
- Create: `backend/wobblescope.py`
- Modify: `backend/klippeye_backend.py` (route), `frontend/src/app/57b-shaper.js`, `tests/ui/mock_server.py`
- Test: `tests/backend/test_wobblescope.py` (new), `tests/ui/shaper_test.py`

**Interfaces:**
- Produces: `/api/wobblescope/<path>` forwarding to `http://127.0.0.1:7140/api/<path>` only for `GET status`,
  `GET chips`, `GET results`, `GET results/<id>`, `GET sessions/<id>`, `POST tests`, `POST tests/<id>/emergency-stop`
  (anything else 404; POST refused for a guest; 4 s timeout; a 401/403 or refused connection → 502 with
  `{"error": bt(…)}`). `wobblescope.to_shaper_data(record: dict, axis: str, chip_index: int) -> dict` in the shape
  `shaper_data.read` returns (`freq`, `psd` per axis, `shapers` with `name, freq, vibrs, smoothing, max_accel`,
  `recommended`, `performance`, `damping`).

- [ ] **Step 1: Failing backend tests:** a fixture `tests/backend/fixtures/wobblescope_result.json` written from the
  Rust types quoted at the top (`ResultRecord` v3 with one axis, one chip, a short PSD); `to_shaper_data` returns the
  PSD arrays, the shapers of `recommendation.all`, `best` as recommended, `for_performance` as performance and the
  damping of `fit_params`; the proxy refuses `DELETE`, `GET settings` and a guest's `POST tests`; a down service gives 502 with the reason.
  `shortcut:` comment on the fixture: written from the types, replace it with a real reply from the owner's Pi when he sends one.
- [ ] **Step 2:** run; expect FAIL.
- [ ] **Step 3:** implement with `urllib.request` (standard library).
- [ ] **Step 4: Failing UI checks:** the Wobblescope fields are chips (from `GET chips`, all ticked), mode sweep/pulse,
  `freq_start`, `freq_end`, `hz_per_sec`, `accel_per_hz`; «Measure» posts `{chips, kind:"axes", axes:["x"], mode, overrides}`
  with only the filled overrides; the card shows the running test and an «Emergency stop» behind a confirm; when the
  session is sealed it shows «Analyse in Wobblescope»; the results list shows saved results; choosing one draws the chart
  and «Save» writes the three values as task 6; Wobblescope down → one line with the reason and the other tools still work.
- [ ] **Step 5:** implement; run `shaper_test.py`, `traffic_test.py` (poll the session every 3 s only while a test runs).
- [ ] **Step 6:** translations, GUIDE/GUIDA, release minor, PR.

### Task 8: Belts in maintenance

**Decision:** the maintenance card shows a «Belts» line when Shake&Tune is installed: the last belt result
(similarity %, mechanical health, date, the PNG) and «Measure the belts» (`COMPARE_BELTS_RESPONSES`, behind a confirm,
not while printing, `G28` first when not homed). A suggested reminder «Check the belts» every 200 printing hours can be
added with one tap; its «Done» is also set when a new belt result arrives. Wobblescope stores no belt numbers, so with
Wobblescope alone the line only links to its page.

**Files:**
- Modify: `frontend/src/app/47d-maintenance.js`, `tests/ui/mock_server.py`
- Test: `tests/ui/maintenance_test.py`

- [ ] **Step 1: Failing test:** with the mock's belt result the line shows «93.4 % alike», the date and the PNG; the
  measure button sends `COMPARE_BELTS_RESPONSES`; «Add a reminder» adds `{name: "Check the belts", every: {hours: 200}}`
  once (a second tap does nothing); a newer belt result than the reminder's `last.at` sets it done; without Shake&Tune the line is absent.
- [ ] **Step 2:** run; expect FAIL. **Step 3:** implement. **Step 4:** test passes.
- [ ] **Step 5:** translations, release minor, PR.

### Task 9: Speeds to avoid in motion settings

**Decision:** Settings → Motion shows, when a Shake&Tune vibrations profile exists, «Speeds with the least vibration»
(the ranges, best first), the symmetry and the PNG, with «Make a new profile» (`CREATE_VIBRATIONS_PROFILE` with
`MAX_SPEED`, `SPEED_INCREMENT`, `SIZE`, `Z_HEIGHT`, `ACCEL`, empty = its default; behind a confirm; not while printing).
It is advice for the slicer: nothing is written to the printer.

**Files:**
- Modify: the motion settings page (find it with `graphify_find` on `MotionSettings` or text search for its title), `tests/ui/mock_server.py`
- Test: `tests/ui/settings_test.py`

- [ ] **Step 1: Failing test:** the mock's vibrations result shows «92–118 mm/s» first; the button sends
  `CREATE_VIBRATIONS_PROFILE MAX_SPEED=200` when only that field is filled; without a result the section shows only the
  button; without Shake&Tune it is absent.
- [ ] **Step 2:** run; expect FAIL. **Step 3:** implement. **Step 4:** test passes.
- [ ] **Step 5:** translations, FEATURES/FUNZIONI, release minor, PR.
