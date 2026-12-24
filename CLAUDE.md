# KlippEye: notes for Claude

Read this first, every session. It holds what KlippEye is, the rules, how work is done here, the owner's setup and where each topic stands. A new chat starts from it with no other memory: keep it true and complete.
The longer documents it points to are the source of detail: `docs/FEATURES.md` (every page and setting),
`docs/GUIDE.md` (how a user installs and uses it), `docs/API.md`, `CONTRIBUTING.md`, `frontend/README.md`,
`frontend/DESIGN.md` (the design system and the dashboard's engineering notes), `ml/README.md`, `tests/README.md`, `android/README.md`,
`CHANGELOG.md` (every release, newest first: the history of all the work), `ml/TRAINING-NOTES.md` (training runbook).

**At the start of a session**: read this file whole; check the open PRs and their CI (section 8, «Open PRs»); if the
owner asks to go on with a plan, see section 7; check whether Graphify is available (section 3). Talk to the owner in
Italian.

## 1. What KlippEye is

A dashboard and AI print monitor for **Klipper** printers, made to run on the printer's Raspberry Pi next to
**Moonraker**, for **any** Klipper printer (not only the owner's). Free software, GPL-3.0, public repository
`BotuPotto/KlippEye`. One release number (`VERSION`) for the backend, the dashboard and the notifier.

### The parts

| Part | Where | What it does |
|---|---|---|
| Backend | `backend/klippeye_backend.py` (+ modules in `backend/`) | Flask app served by waitress on **port 8085** (`SERVER_THREADS = 12`). `klippeye_backend.py` keeps start-up, the access guard (`access.py`), the Moonraker proxy and the other routes; the AI monitor is `monitor.py` (settings in `monitor_config.py`) and its routes, the camera's and the updates' are Blueprints in `routes_monitor.py`, `routes_camera.py` and `routes_updates.py` (1.198.23). Also: recordings, print reviews, MQTT (`mqtt_bridge.py`), HTTPS relay (`https_relay.py`), printer functions/macros (`printer_macros.py`), the AI services (`ai_services.py`). |
| Web front | `scripts/web_front.py` | Optional nginx site that puts KlippEye on **port 80** (`klippeye web main`); `/websocket` and the file uploads go straight to Moonraker after nginx asks KlippEye (`auth_request` to `/api/auth/check`, 1.133.1: password and guests); `restore` gives port 80 back. |
| Notifier | `notifier/klippeye_notifier.py` | Separate systemd service, standard library only. Reads Moonraker and the backend; sends notifications (ntfy, and Firebase for the app); the **automatic pause / cancel** on AI verdicts, only when the owner switched them on (N verdicts in a row, defect filters, once per print). Reads the dashboard's settings from Moonraker's database (namespace `klippeye`). |
| Dashboard | `frontend/src/` → `frontend/klippeye_frontend.html` | One self-contained HTML page (React 18 without JSX, `h()` = `React.createElement`), built by `python3 frontend/build.py` (no npm, no network). Phone layout below 1100 px, desktop layout from 1100 px. |
| Android app | `android/` | A full-screen WebView on the dashboard with push notifications, downloads, addresses (home / VPN), HTTPS pinning, in-app updates. Own version in `android/VERSION`; GitHub builds the APK, uploads it to the release `app-v<version>` and writes `apk/version.json` (never by hand); the Raspberry downloads the APK from there the first time a phone asks (1.197.0). |
| Install / update | `scripts/install.sh`, `scripts/repair.sh`, `scripts/klippeye`, `systemd/` | Install once as the normal user (never root); `repair.sh` runs at every start and fixes a damaged install; the `klippeye` command (diagnose, benchmark, web, …). Updates come through **Moonraker's update manager** (git): channel **stable** (tagged releases) or **dev** (every commit of `main`). The service must keep the name `klippeye`. |
| Local model | `models/base/` (+ `ml/` to train it) | MobileNetV3-Small, ONNX, run by OpenCV DNN on the Pi. |
| CI | `.github/workflows/` | `tests.yml` (Tests, ~1 h, every job installs the Pi's package versions pinned in `ci/requirements-pi.txt`: backend/notifier/app CI/frontend build (three times, with the versions of Debian 11, 12 and 13: `ci/requirements-debian11.txt`, `-pi.txt`, `-debian13.txt`), local model training chain, Android compile, install & updates on a simulated Raspberry, dashboard in the browser), `release.yml` (tags `vX.Y.Z` after a merge whose tests pass on main), `app.yml` (APK). The install and update test (`tests/e2e/`) is a job of `tests.yml`, so a release waits for it (1.155.0). |

On a printer: program in `~/klippeye`, the person's data in `~/printer_data/klippeye/` (settings `monitor.json`,
`ai.json` mode 600 with the AI keys, recordings, alerts, `personal/`, `camera.json`, …). Updates replace only the program.

### What the dashboard does (details: `docs/FEATURES.md`)

Pages on the phone: **Home** (camera, print card, heaters, fans, devices), **Control** (movement, Z-offset, leveling,
bed mesh, input shaper, endstops/probe, extruder, tune, spools/Spoolman, multi-material), **Files** (print files, queue,
scheduled prints, history, maintenance, timelapse, G-code viewer, print checks), **Config** (configuration files, editor
with versions, undo/redo, comment toggling), **System** (host, MCU, services, logs with AI analysis, updates, AI
monitor). Top bar: printer name/logo, AI badge, power menu, save config, emergency stop. **Settings** (side menu): your
printers, printer functions (lights, filament change), macros, motion and Z-offset, materials, camera (several cameras,
calibration), AI monitor (services, thresholds, recordings), notifications (channels, rules), appearance (theme dark /
light / as the device, accent colour, cards and page order), language, addresses, access (password, guest link),
Home Assistant / MQTT, updates, guided set-up. A help button (`HelpButton`) next to settings opens the guide's section.

### Backend modules (`backend/`)

| Module | What it is |
|---|---|
| `klippeye_backend.py` | the service: start-up, the access guard and the access routes, the Moonraker proxy, the other `/api/*` routes (settings pages, logs, files, schedule, macros, notifications, HTTPS, web, MQTT), the camera calibration's glue (`camera_cal`). It loads the four files below with `_load_part` (1.198.23) |
| `monitor.py` | the AI monitor: alert history, picture fetching, `LightDetector`, `LocalAi`, `effective_config`, the labels and what the monitor learns from them (1.198.23) |
| `monitor_config.py` | `CONFIG_SPEC`, `CONFIG_GROUPS`, `MonitorConfig`: the monitor's settings (literals only, 1.198.23) |
| `routes_monitor.py`, `routes_camera.py`, `routes_updates.py` | Blueprints: the monitor's routes (settings, status, alerts, local model, reviews, recordings); the camera's (photo, calibration); the update channel, diagnosis and version (1.198.23) |
| `access.py` | optional password, signed tokens, guest role, host and origin checks |
| `ai_services.py` | the online AI services (Groq, Gemini, OpenAI, Anthropic, Mistral, OpenRouter, Meta, Together, Fireworks, custom), keys, chains, model lists |
| `ai_precision.py` | how often the AI's verdict matched the real state of the print |
| `monitor_core.py` | `FrameJudge`: the motion detection (also used by `scripts/replay.py`) |
| `local_model.py` | the local model (OpenCV DNN) |
| `personal_layer.py`, `labelled_prints.py` | the per-printer layer and the prints the person judged |
| `false_alarms.py` | the false-alarm memory |
| `recorder.py`, `print_review.py` | recordings of the monitor; «How did the print go?» |
| `camera_calibration.py`, `camera_model.py`, `camera_watch.py`, `camera_markers.py`, `nozzle_finder.py`, `homing_safety.py` | camera calibration: flow, maths, «has the camera moved», printed markers, finding the nozzle tip, homing with markers on the bed |
| `print_zone.py`, `machine_masks.py`, `purge_marks.py` | watched / expected zones, toolhead and gantry masks, purge marks |
| `camera_snapshot.py` | where the single photo is taken from |
| `moonraker_live.py` | one live connection to Moonraker |
| `printer_macros.py`, `macro_catalog.py`, `printer_lights.py` | the macros KlippEye writes (`klippeye_macros.cfg`), the printer's macros with parameters, the lights |
| `printer_paths.py`, `printers_peek.py` | where the printer keeps its files; other printers |
| `config_versions.py` | earlier versions of the config files |
| `print_schedule.py` | prints that start at a chosen time |
| `shaper_data.py`, `shaper_fit.py` | input shaper results and fitting |
| `wobblescope.py` | the proxy to the Wobblescope plugin's local server (fixed host, whitelisted paths, no guest POST) |
| `tune_results.py` | Shake&Tune's results read from the console and kept in `tune_results.json`, and the names of its graphs |
| `notify_channels.py` | the notification channels (ntfy topic, …) |
| `mqtt_bridge.py`, `mqtt_client.py` | Home Assistant / MQTT (standard-library client) |
| `https_relay.py` | the optional HTTPS entrance |
| `atomic.py` | the one safe way to write a file (1.133.1) |
| `texts.py` | the texts of the backend and the notifier in 13 languages, from the dashboard's dictionaries (`bt`, `btn`; 1.196.3) |
| `ai_verdict.py` | the AI monitor's pure rules: the prompt, the verdict's reading and downgrades, the boxes of the views (1.196.3) |

**Rules written twice (change both)**:
- `normalize_action` in `backend/ai_verdict.py` ↔ `Watcher._level` in `notifier/klippeye_notifier.py` (the verdict's first word);
- `backend/printer_lights.py` ↔ `frontend/src/app/13-capabilities.js` (`deriveParts`);
- `gcode_name` in `backend/printer_lights.py` ↔ `gcodeName` in `frontend/src/app/13-capabilities.js` (the word Klipper knows a section by);
- `backend/camera_snapshot.py` ↔ `frontend/src/app/16-settings.js` (the default snapshot);
- `--oui-dur-exit` in `00-tokens.css` ↔ `LAYER_EXIT_MS` in `app/22-motion.js`;
- `print_fraction` in `backend/printers_peek.py` ↔ `printFraction` in `app/45-print-progress.js`;
- `remaining_seconds` in `backend/printers_peek.py` ↔ `estimateRemainingSeconds` in `app/45-print-progress.js`;
- `guess_z_moves` in `backend/camera_calibration.py` ↔ `guessZMoves` in `frontend/src/app/13-capabilities.js`;
- `PRINTER_TEMP_OBJECT` (backend) ↔ `TEMP_OBJECT` in `frontend/src/app/43a-temperatures.js`;
- `moonraker_error` (`klippeye_backend.py`) ↔ `moonrakerError` in `app/12-api.js` (Moonraker's own words in a refusal);
- `CONFIG_SPEC` (`monitor_config.py`) ↔ its translations and the settings page (`59a-detector-settings.js`);
- the monitor's `stats["status"]` lines (`klippeye_backend.py`, `monitor.py`, `monitor_core.py`) ↔ `DETECTOR_STATUS_TEXTS` in
  `app/55-ai-monitor.js` (`tests/backend/test_status_texts.py` checks them).

## 2. The AI monitor (the core; read the code before changing it)

The loop is `LightDetector.loop` in `backend/monitor.py`: while a **real** print runs (`real_print_check`, in `ai_verdict.py`:
warm-up seconds, minimum progress, hotend at temperature), one check every `check_interval` (3 s):

1. **Motion detection** (`backend/monitor_core.py`, `FrameJudge.judge`): background = median of 7 pictures over
   `reference_seconds` (60 s), brightness aligned, «the whole picture changed» (> `global_change`%) ignored until the
   background has followed it (`global_streak_max`, 13 checks at the defaults, 1.148.0); only what changed in **all** the last `persist_checks` checks counts (`_persistent`, a point hidden by the
   toolhead does not break the chain). With a calibrated camera and known objects it watches the whole bed **outside**
   the expected zone of the part, and the part already printed (half weight) (`_zone_score`, `print_zone.py`);
   otherwise the outer band of the watched rectangle. `trigger_count` suspicious checks in a row → trigger, then rest
   `cooldown` s. While the local model has a doubt the thresholds are lower (`boost`).
2. **Masks** (joined by `monitor_core.prepare_check`, also used by `scripts/replay.py`, 1.157.1): the toolhead and the gantry along their path between the two positions read around the snapshot
   (`machine_masks.py`, needs the calibration); the **purge marks** found by comparing the bed before the print with the
   first real check (`purge_marks.py`; at most 12% of the bed, else not trusted).
3. **Local model** (`_local_look`, `local_judge`, `local_model.py`; the «asks by itself» rule below is `monitor_core.ask_rule`,
   shared with `ml/evaluate.py`, 1.157.1): views = the **bed** (with a calibrated camera,
   `bed_rect` of `_bed_box`, instead of the whole picture), the **part** (closer look), the last **change** (5 min);
   the highest view's score counts. Purge covered by the empty bed. Looks every `local_every` s by itself and at once on
   a new change. Rules: a motion trigger goes online only if the model is at least «in doubt» (`local_filter`); by
   itself two «sure» in a row, or three «in doubt», ask the online AI; **first 5 minutes of a print** (`LOCAL_WARMUP_S`):
   three «sure», «in doubt» alone does not ask. Online AI off: three «sure» propose a pause (`_local_verdict`).
   **Owner's rules (24 Nov and 1 Dec, 1.141.0 and 1.164.0)**: while an online service can answer, a verdict of the local
   model alone never pauses or cancels (notice only). When the online AI is switched off («off») or no service in the
   chain can answer, no key or quota used up («unavailable»), three «sure» looks make a verdict (`_local_verdict`
   writes `local_only` and `local_reason` in `last_analysis`; while nobody can answer, a motion alarm asks nothing, starts no
   rest and keeps the runs, 1.201.3) and the notifier (`AiVerdict.local`, `LOCAL_MAY_ACT`)
   treats it as an online verdict: the automatic pause / cancel act only if the person switched them on. There is no
   other switch (`local_alone` was removed in 1.164.0). A local-only verdict never counts towards the confirmations of
   an online one.
   Levels: `local_doubt` / `local_sure` follow the model's own levels (`model.json` "levels") while the settings are
   at the defaults 35/80 (`effective_config`).
4. **Personal layer** (`personal_layer.py`, optional `personal_learning`): logistic layer on the embeddings, trained on
   the owner's answers to «How did the print go?» and labelled recordings; copies of the examples kept apart
   (`personal/kept/`, at most 4000, deleting recordings loses nothing); trained again when the model or the view
   changes (`personal_stale`, `personal_view` = the bed at height 0); blended with the base score at weight `BLEND`
   0.25 (1.134.3; it grew to 0.6 before, and at 0.4+ the monitor stopped asking about real failures).
5. **False-alarm memory** (`false_alarms.py`): alarms marked «false» (until forgotten) and scenes the online AI called
   fine **from the start** (10 min since 1.134.3, 6 h before; a stop not confirmed is never learned). Keyed by `memory_version()` (model version +
   view): refreshed after a new model or a calibration change (`_view_changed`).
6. **Online AI** (`call_ai_analysis`): the chain of services (`ai_services.py`: Groq, Gemini, OpenAI, Anthropic, Mistral,
   OpenRouter, Meta, Together, Fireworks, any OpenAI-compatible «custom»; backups, per-service quotas/429; a service is left alone 10 min at once on 404, 401, 403 or no connection, at
   the second failure in a row otherwise, `_count_failure`), prompt `build_ai_prompt` (the prompt and the verdict rules named below live in `ai_verdict.py`; neutral, says what is and is not a problem, «when in
   doubt CONTINUE», never an empty bed from one picture, JSON only), with the picture of a minute before when allowed.
   A PAUSE/CANCEL is looked at **again** 40 s later on a new picture, by another service when there is one
   (`confirm_stop`; the local model sure on the new picture can hold it). An unreadable answer is never a stop, and
   it does not end the chain (1.149.0): any failure of one question (`_ask_ai` catches everything) or a reply with no
   verdict (`parsed` None) moves on to the next service; «answer not readable» is written only when none gave one. The
   action is read from the first word (`normalize_action`). One analysis at a time (`_ai_busy`: an alarm during one is dropped).
   `apply_min_confidence` and `distrust_empty_bed` can downgrade. A question while the toolhead hides the part is put
   off (`_put_off_when_hidden`, the rest starts when it goes; asked anyway after `HIDDEN_WAIT_S`). Results → `record_alert` (alert history with pictures,
   the person marks right/false) and `last_analysis` (read by the notifier and the dashboard).
7. **Camera calibration** (`camera_calibration.py` flow, `camera_model.py` maths): pairs (machine point → pixel),
   fisheye or pinhole with radial distortion, DLT start + Levenberg–Marquardt. Method: only «markers» (the 6 blobs of
   filament or the printed pyramids; the «detail» method was removed in 1.136.0). The camera's moves are watched and corrected (`camera_watch`). **Bed slingers with the camera on the frame
   are refused** (`bed_moves_in_y`, 1.132.3).
8. **Recordings** (`recorder.py`): small pictures + score of every check, and the purge marks once (`purge.png`, 1.148.0:
   the replay leaves them out as the live monitor does), for measuring (`scripts/replay.py`,
   `ml/evaluate.py`); size limit `record_max_mb`, oldest deleted first.

## 3. Rules (always)

- **No other printer UIs.** Never name, compare with or reference other printer web interfaces or companion apps
  anywhere: code, comments, commits, PRs, docs, chat with the owner. (Real names of services and repositories that
  KlippEye has to talk to, like a plugin's git address or a systemd service name, are data, not references.)
- **Languages**: talk to the owner in **Italian**. Code, comments, commit messages, PR titles and bodies, logs and docs
  are in **English**. The Italian docs (`docs/GUIDA.md`, `docs/FUNZIONI.md`, `ml/LEGGIMI.md`) are translations of the
  English ones: change both. Every user-facing text gets **all 13 dashboard languages** (`frontend/src/i18n/
  {it,de,fr,es,pt,pl,ru,uk,zh,nl,cs,ja,tr}.json`, keyed by the English text): `tx()` in the dashboard, `bt()` for backend messages,
  `CONFIG_SPEC` labels and help texts too. `python3 frontend/tools/i18n.py check` must pass.
- **Skills**:
  - **`/ponytail`** whenever writing code: the smallest complete change; no speculative options, layers or config;
    reuse what the codebase has; one test that fails without the change; a `shortcut:` comment for a known limit.
  - **`/humanizer`** for every text people read: `CHANGELOG.md`, README/LEGGIMI, `docs/`, dashboard strings and help
    texts, settings notes, PR bodies, PR/issue comments. Plain, specific, short sentences; no inflated claims, no
    dashes as connectors, no filler, no bold labels everywhere.
  - **`/ponytail-review`**, **`/ponytail-audit`** when the owner asks for a review or audit: numbered findings in plain
    English, each with a concrete failing case; «Must fix / Should fix / Nice to have».
  - **superpowers**: `writing-plans` for a new plan (saved in `docs/superpowers/plans/`), `subagent-driven-development`
    to run one (section 7), `systematic-debugging` for a failing test or CI job, `verification-before-completion`
    before saying something works.
- **Graphify (code graph)**: at the start of a session check whether the Graphify tools are available
  (`list_repositories`). When `BotuPotto/KlippEye` is indexed and queryable, use them for the code's structure before
  grep or reading whole files: `graphify_find` (where a symbol is), `graphify_callers`, `graphify_impact`
  (with `include_risk=true` before a change: what it affects and which tests cover it), `graphify_tests_for`,
  `graphify_file_neighbors` (a file's dependencies and the dashboard pages calling a route), `query_graph`
  (`skeleton=true` to locate cheaply). Each answer carries `commitSha`: equal to `git rev-parse HEAD` → trust it;
  otherwise read the files changed since. Use plain text search for literal strings, config values and translations.
  `recall` / `remember` keep workspace notes (a note needs the owner's «Accept candidate» in Graphify's Memory page before
  `recall` returns it); the Free plan indexes only README.md among the documents, so this file is not in the graph.
- **Universality**: KlippEye is for every Klipper printer. The base model in `models/base/` is trained on **public,
  varied data**, under licences that let the model be shared (`ml/download.py` drops ShareAlike / NonCommercial /
  NoDerivatives / private ones; `models/base/CREDITS.md` lists the sources). Since 1.135.0 (the owner's choice, 23 Nov:
  he is the only user for now) 10 of the owner's judged prints are in its training too; 9 others stay kept out for
  measuring and must never be trained on. No text, prompt or default may assume the owner's printer or camera.
- **No compatibility code**: KlippEye is not distributed yet (the owner's Raspberry and phone are the only installs), so no
  code, test or text is kept or added only for older releases, data or apps. Once it is distributed, a change that
  breaks an installed release needs a migration.
- **Lightness on the Pi**: the Pi runs Klipper; KlippEye must never slow it. OpenCV uses at most 2 cores, always one
  left free (`opencv_threads`), the service runs at Nice 10; no new dependency that is not in Raspberry Pi OS's apt
  (32-bit included: onnxruntime is not available there).
- **Secrets**: never ask the owner for passwords or API keys. The Roboflow key is in Colab's secrets
  (`ROBOFLOW_API_KEY`); for the Pi use an SSH key. Never commit keys (the repo is public).
- **Safety of actions**: the printer is real. Nothing that moves it, pauses it or restarts it without the owner asking.
- **Git**: Claude branches, commits, pushes and opens PRs. The owner allowed Claude to **merge PRs once CI is fully
  green**, in the right order (a stacked PR after the one it is built on); otherwise say the merge order. No
  force-push (merge instead). Commit before ending a turn, with
  `git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit`, the message ending with the attribution lines
  the session's system reminder gives (they change with the session; copy them from there). Open a PR with `gh api repos/BotuPotto/KlippEye/pulls --input pr.json` (title, head, base `main`,
  body ending once with the attribution lines); merge with
  `gh api -X PUT repos/BotuPotto/KlippEye/pulls/<n>/merge -f merge_method=merge`; GitHub then deletes its branch by itself.
- **CI**: watch it after every push and fix failures yourself. «Tests» takes ~1 h («Dashboard in the browser» is the
  slow job, split in four parts since 1.198.20, `UI_SHARD` in `tests/ui/run_all.sh`). A job cancelled because a newer commit replaced it is not a failure. A random failure: find why, make
  the test deterministic, do not just rerun.
- **Honesty**: before saying something works, run it (tests, a simulation, a measurement); say what was not checked.

## 4. How a change is made

1. Branch from `origin/main`, or from the open PR it builds on (say so at the top of the PR body, with the merge order).
2. Read the code it touches and its callers; make the change (`/ponytail`); add one test that fails without it (check it
   fails first when cheap). Tests are plain scripts with `check(name, condition, details)`; new check names start with
   the release (`"1.132.4: …"`, then `"... "` for the following ones).
3. Bump `VERSION` (patch for fixes, minor for features) and add a section at the top of `CHANGELOG.md` (`/humanizer`,
   from the user's point of view: what changes for them and why).
4. `python3 frontend/build.py` and commit the page with the sources, even when only the version changed (CI checks the
   committed page equals a rebuild).
5. Check locally: `ruff check .`; `python3 tests/backend/test_backend.py` (~10 min, run it in the background; its six parts `tests/backend/test_*.py` listed in it can run alone); the
   tests of the area (`tests/backend/test_personal_layer.py`, `test_calibration_auto.py`, `test_ai_services.py`,
   `test_bed_and_shift.py`, `ml/tests/test_tools.py`, `ml/tests/smoke_train.py` needs torch); everything but the
   browser: `bash tests/run_all.sh --no-ui`. Changes to `scripts/`, `systemd/` or updates need `tests/e2e/`.
   Cloud sessions: use the personal environment «KlippEye» (17 Nov); its setup script installs OpenCV, Flask, Pillow
   and `playwright==1.63.0` (the version of the Chromium in `/opt/pw-browsers`). Run the browser tests with
   `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers bash tests/ui/run_all.sh`. `settings_test` «a stream that does not
   come» fails in the container on main too (the stream address does not answer the same way there); CI passes it.
6. If a page shown in the guides changed, retake the pictures (`tests/ui/docs_screenshots.py`).
7. Push, open the PR (what and why, how it was measured, the tests; `/humanizer`), watch CI until green, merge.

### Code conventions

- Python: standard library first; `numpy`/`cv2` passed in or imported guarded (`HAS_CV2`): the backend starts without
  them. Comments and docstrings in plain English say **why**; a behaviour added in a release is marked with it
  (`# 1.130: …`). Optional helpers fail soft (`except Exception: # a help only`), never in the way of the monitor.
  Writes are atomic: `atomic.write_text` (`backend/atomic.py`: own temp name, fsync, `os.replace`; `write_json_atomic` uses
  it), private files mode 600. Never a plain `open(path, "w")` on a file that holds settings or labels.
- `CONFIG_SPEC` and `CONFIG_GROUPS` (`backend/monitor_config.py`) are read as plain data (the mock server with `ast.literal_eval`, `i18n.py` by text): literals only.
- The service loads `monitor.py` and `routes_*.py` with `_load_part` (`klippeye_backend.py`): the part runs with `host` (the service's own names, read when used) already set, so what a part needs from the service is written `host.NAME` and the monitor's names in the route files `monitor.NAME` (ruff knows both as builtins). A new route of those areas goes in its `routes_*.py` with `@bp.route`. The tests read and patch a name where the code reads it: `<service>.monitor.detector`, `<service>.routes_updates.new_release_to_run`, while `MOONRAKER_URL`, `DATA_DIR`, `AI_CONFIG_PATH` stay on the service.
- Dashboard JS stays within **ES2020** (Android WebView). Texts in `tx()`; same English word, two meanings: `txc()`.
- ruff settings in `pyproject.toml`.

## 5. Design system (the dashboard)

The whole design system, the layout of `frontend/src/` and the behaviours that are easy to break are in
**`frontend/DESIGN.md`**: read it before any dashboard change. The three rules a change breaks most often:
1. **Tokens only**: never write a colour, radius, size or duration by hand; use the `--oui-*` variables and the
   `oui-*` components (a new class needs a rule in `src/css/`).
2. **All 13 languages** for every text, through `tx()` (section 3).
3. **Every layer** (dialog, sheet, menu) is a `Layer` (`app/20-ui-primitives.js`: role, focus, Escape, backdrop; a
   `ConfirmDialog` is one), shown through `Presence`, with an enter and a `[data-presence="leaving"]` rule in
   `css/22-motion.css`. The exceptions (full-screen views, the macro prompt) are listed in `frontend/DESIGN.md`.

## 6. The owner's setup (for measuring and testing; part of the base model's training since 1.135.0)

- Printer: a **VzBot** (CoreXY, Z moves the bed), close **fisheye** camera on the frame, calibrated with the «markers» method
  (the 6 blobs of filament, no «detail»). Raspberry Pi with **32-bit** Raspberry Pi OS Bookworm (`getconf LONG_BIT` = 32; Python 3.11, OpenCV 4.6),
  dashboard `http://raspberrypi.local:8085`. No onnxruntime package exists for it.
- The owner's **Windows PC** can be linked to the session (desktop app). Downloads folder: `C:\Users\coroz\Downloads`.
  The **built-in browser** runs there: it drives Colab and can open the Pi's dashboard (each site needs the owner's
  approval). `klippeye-data.zip` there holds the owner's judged recordings (16 Nov 2026: 14 prints, 9 fine, 5 failed);
  newer ones can be zipped from the dashboard's recordings API (`/api/recordings`, `/api/recordings/<id>`,
  `/api/recordings/<id>/frames/<n>.jpg`) with a small script run in the page.
- **His Chrome** (the Claude extension, signed in): a cloud session gets no tools for it (seen on 24 Dec, and the official
  pages list only the extension's own side panel, the desktop app, the terminal and VS Code). For work in his Chrome he starts the
  session in the Claude app on the PC with «Runs on: Local», or asks in the side panel.
- **Commands on his PC from a cloud session** work since 24 Dec: with «Let cloud sessions use this computer» on (Claude app,
  Settings > Code > Remote Control), `list_computer_folders` and `request_computer_folder` attach his Downloads folder to
  the session in progress. It has Windows PowerShell 5.1, no git and no `gh`, and he approves every command. One with a
  `(`, a letter outside ASCII or words like `using` and `class` can be refused before he sees it: write plain pipelines.
- **What GitHub refuses to the container** (deleting a branch, secrets, the repository's settings) goes through that PC:
  `gh`'s zip from its releases in a new folder in Downloads, checked against its checksums, `GH_CONFIG_DIR` inside that
  folder, `gh auth login --web --clipboard` in a window of its own (he types the code on GitHub's page), and at the end
  `gh auth logout` and the folder deleted. Try a command that deletes on a pretend `gh` here first.
- **The camera changed on 23 Nov** (section 8): the numbers below are for the old camera.
- Measuring a model on the owner's prints: `python3 ml/evaluate.py --model <folder> --data <unzipped>/klippeye
  --box <x,y,w,h> --json out.json`; read the **«monitor»** row (the monitor's real rule). The bed box is `bed_view` in
  `GET /api/local_model` (about `0.15,0.36,0.70,0.61` on 16 Nov). Current base model **20261118-2036** (1.135.0, threshold 0.90,
  temperature 2.965, levels 80/90; the previous one, 20261116-1408, is in git history). It is still the model in use;
  the measurements that follow are on the old camera. Box `0,0.368,1,0.632`, 9 kept-out
  prints (4 failed, 2.5 h): «monitor» 0 false/h, 1 of 4 (before 10.5/h, 3 of 4); «+ motion» 0/h, 2 of 4 (before
  4.8/h, 2 of 4). Kept-out recording prefixes, never to train on: the list is the file `models/base/kept-out.txt` (1.150.0; `ml/datasets.py
  --klippeye` skips them): 20261113-164121, 20261115-011215, 20261116-160817, 20261116-175000, 20261113-144408,
  20261114-001218, 20261114-151534, 20261114-232613, 20261118-160816.

## 7. Running a plan with subagents

The owner wants plans run with subagents (1 Dec). A plan lives in `docs/superpowers/plans/`, its status table at the top
is the record that survives between chats.

1. Read the plan and its spec. Take the first `todo` task (the owner may name another).
2. Use `superpowers:subagent-driven-development`: the controller (this chat) never writes the task's code itself. Per task:
   one implementer subagent with the task brief (`scripts/task-brief` of that skill), the plan's Global Constraints and
   the line «read CLAUDE.md sections 3 and 4 and `frontend/DESIGN.md` first: /ponytail for code, /humanizer for texts, 13 languages, the design
   system, section 4's steps»; then one reviewer subagent on the diff (`scripts/review-package`), fix rounds until clean. Give models explicitly
   (sonnet for implementers and reviewers, opus for the final review of a large task); never two implementers at once
   (one working tree). The skill's ledger is under `.superpowers/sdd/` (git-ignored, gone with the container).
3. Each task is one branch from `origin/main`, one release, one PR, following section 4. In the task's own commit set
   its row to `done (<version>, branch <name>)` (no PR number needed) and update section 8 if a topic's status changed.
4. Watch CI, merge when green (section 3, Git), then the next task. Between tasks schedule a check-in with `send_later`
   when CI runs long, so the work goes on if the chat is idle; the owner's standing order is to continue by himself after
   usage limits reset.
5. Stop and ask the owner only for what the plan marks (a merge that waits for his yes) or for an action on the real
   printer outside the tests. Optional tasks (`O1`, `O2`, …) start only when the owner asks for that task by name.

## 8. Where things stand (update at the end of each piece of work)

Status only. The history of every change is in `CHANGELOG.md` and in the plans; do not copy it here.

### Plans
- **Full audit of 22 Dec** (`docs/audits/2026-12-22-full-audit.md`, plan `docs/superpowers/plans/2026-12-22-full-audit-fixes.md`):
  105 findings (81 to 105 came while fixing), most of them seen on a simulated printer with the real Klipper and Moonraker (5 Must: the cameras page never
  saves on a real Moonraker, the local model never judges alone while the picture moves, five AI services with retired
  models, a saved input shaper undone by SAVE_CONFIG, «Time left» cut on every phone). All 20 tasks done (1.201.2 to
  1.201.21, app 1.10.5), final-review fixes 1.201.22. O1 (hide the command buttons from guests): not wanted
  (owner, 24 Dec), the notice «Guests can only look» is enough. The small things left on purpose are listed at the end of the plan. Not checked: a real Raspberry, phone, iPhone or
  screen reader; Home Assistant itself (a real mosquitto broker was used); real answers of the AI services; the dashboard
  inside the app (the simulated Android's web view stops at start with any page).
- **Full audit of 17 Dec** (`docs/audits/2026-12-17-full-audit.md`, plan `docs/superpowers/plans/2026-12-17-full-audit-fixes.md`):
  70 findings (7 Must: the monitor blind when the online AI is unreachable, an unconfirmed CANCEL on a paused print, the
  camera behind the password on port 80, a guest SSRF, unlimited request bodies, the Kaggle notebook on a branch without
  the kept-out filter, pull-to-refresh over unsaved edits). 13 tasks and one optional (O1, the backend split); approved
  by the owner on 18 Dec; tasks 1 to 13 done (1.198.9 to 1.198.21, app 1.10.4), final-review fixes 1.198.22, O1 (the backend split into `monitor.py`, `monitor_config.py` and three route files) done in 1.198.23; left as the owner's call: waitress's 1 GiB body limit (SECURITY.md).
- **Missing features** (`docs/superpowers/plans/2026-12-01-missing-features.md`, the owner's list of 1 Dec): 13 tasks
  (pad labels at 320 px, last hand colours, Klipper config warnings, Moonraker announcements, «finished» moment on Home,
  web manifest, PID button, all cameras at once, more notification services, other Moonraker address / several
  printers, installs without apt, more languages, 3D G-code) and three optional ones for later (tap count, power off
  after a print, bed slingers). All 13 tasks are done (1.164.2 to 1.175.0; task 10, other address / several printers,
  merged in 1.175.0 with the owner's yes). Left from task 10: with Moonraker on another machine, the config editor,
  logs, shaper files and macros need the printer's files on this Raspberry (they would have to go through Moonraker's
  file API). O1 to O3 start only when he names them.
- **The audit's «not checked» items** (`docs/superpowers/plans/2026-12-14-not-checked-items.md`): all 4 tasks done
  (1.197.3 to 1.197.6, app 1.10.0 to 1.10.2: HTTPS pin and bridge secret, app security, robustness, tidy-up and the app's
  13 languages). Not done on purpose: Android findings 20 and 21, see the plan. Not checked on a phone: the keyboard over
  the console field, rotation and split screen during an update, the signer check on Android 9 to 10 and 14. The APK as a release asset worked
  for real on 15 Dec (app-v1.10.0 to 1.10.2; the downloaded file matched `apk/version.json`).
- **Removing the compatibility with old releases** (`docs/superpowers/plans/2026-12-17-remove-old-release-compat.md`,
  the owner's words of 17 Dec: not distributed yet, only his Raspberry installed): all 6 tasks done (1.198.3 to 1.198.8,
  app 1.10.3: install scripts and Italian commands, old data and formats in the backend, the notifier's Italian words,
  the dashboard's migrations and version gates, the app's old bridge calls, the docs). Kept on purpose: the Firebase
  channel and its public-topic refusal, the waitress fallback to Flask, the `vzbot` printer logo, second-printer
  instances (`--instance`), and the notifier's `__version__` (its protocol number).
- **Repository structure** (`docs/superpowers/plans/2026-12-14-repo-structure.md`, the audit of 14 Dec): all 6 tasks done
  (1.196.1 to 1.197.1: housekeeping, UI test pairs merged, `texts.py` and `ai_verdict.py` out of the backend,
  `test_backend.py` split by area, the APK as a release asset, this file slimmer with `frontend/DESIGN.md`). Not done on
  purpose: findings 2 (signing key) and 9 (one language per page), see the plan.
- **Tuning plugins** (`docs/superpowers/plans/2026-12-07-tuning-plugins.md`, the owner's items of 7 Dec): all 9 tasks done
  (1.176.0 to 1.184.0, final-review fixes 1.184.1). Not checked on a real printer: Shake&Tune's console wording and graph
  names, Wobblescope's replies, the phase-correction plugin's verify sweep under a lowered speed limit (refused for now).
- **Tuning fixes** (`docs/superpowers/plans/2026-12-08-tuning-fixes.md`, the owner's notes of 8 Dec): all 4 tasks done
  (1.185.0 to 1.187.1: live cards, the phase dialog's points and speeds, the panel's home link served by KlippEye, the
  look). Not reproduced in the container: the panel that sometimes needs a second open; check it on the Pi.
- **Interface audit of 8 Dec** (`docs/audits/2026-12-08-ui-audit.md`, plan `2026-12-08-ui-audit-fixes.md`): 17 findings
  with pictures (pad numbers overlapping with 50/100 steps, card order kept per address and lost when the phone turns,
  monitor status lines in English, mixed decimal separators, …). All 6 tasks done (1.187.2 to 1.188.4). The «Calibrate»
  menu stays in English (owner, 9 Dec). 1.191.1, the owner's choice: the pad's numbers are signed again (+ up-right,
  − down-left), written across their gap, with wider gaps and thicker rings. Not checked on the Pi: the card layout carried over from an old phone on two
  addresses; the soft look's disabled main button in a browser.
- **Interactions from the owner's videos of 9 Dec** (`2026-12-09-video-interactions.md`, chosen from a mockup canvas): hold
  Cancel print (1.189.0), shake on a wrong password with spinner then check (1.190.0), swipe between the phone's pages
  (1.191.0, which also stops a hold when the finger slides off). Not checked on a real phone: TalkBack, how the fill and
  shake look, and whether a swipe can start on the Home camera (an iframe takes the touch).
- **Look and notes of 1 Dec** (`2026-12-01-look-and-notes.md`): done in 1.158.0 to 1.163.3, plus 1.164.0 (the local
  model judges alone when the online AI is out of quota).
- **Full audit of 24 Nov** (`docs/audits/2026-11-24-full-audit.md`, fixes `2026-11-24-audit-fixes.md`): every Must and
  Should fixed (v1.157.1). Left: the 80 «Nice» findings not gone through one by one; a hostile frame inside the app's
  page (needs `addWebMessageListener`); the replay has no motion rest and the loop's state is not a pure function
  (changing them changes the numbers of section 6); the calibration options' `method` parameter (a test pins its 400
  for «detail»); the notifier's `__version__` «1.7» is its protocol number (a test pins it).

### Local model
- Base model **20261118-2036** shipped in 1.135.0 as a trial. Ask the owner after some prints how the monitor behaves;
  if it misses failures, restore 20261116-1408 from git in a patch release.
- Retraining: the data is ready on the owner's Drive; the pasted spaghetti of `--paste` looked fake, so the next try
  pastes only the strands' own pixels and checks the contact sheet before training. Runbook, Colab and Kaggle steps and
  the runs tried so far: `ml/TRAINING-NOTES.md`.
- `ml/train.py` picks the epoch, temperature and threshold on the same pictures it reports: optimistic. Only
  `ml/evaluate.py` on the owner's prints decides.

### The new camera (since 23 Nov)
- The old camera broke; the new one (wide front fisheye, calibrated with the 6 blobs) is the **independent test**: its
  recordings are never trained on, only measured. Everything measured before 23 Nov (bed box `0,0.368,1,0.632`,
  thresholds, the numbers of section 6) is for the old camera.
- 30 Nov, 5 judged prints (1.6 h, 2 failed): the motion layer gives 20 to 100 false alarms/h, because the watched volume
  (bed up to the nozzle + `WATCH_ABOVE_MM` 40) covers the rear rail, the light strip and the frame; the local model
  gives 0 to 0.7 asks/h and catches 0 of 2. Fixes simulated, **not done**: `WATCH_ABOVE_MM` ~10 with a lower score
  threshold (~7/h, 1 of 2), ignore pixels near strong background edges (~9/h, 1 of 2), sensitivity 45 to 60 (7 to 15/h).
  Choose after about 10 more judged prints.
- 1 Dec studies on the same 5 prints, no code change: the whole rectangle without calibration is no better than the
  outer band (`docs/superpowers/specs/2026-12-01-no-calibration-rectangle.md`); per-printer learning (personal layer,
  head fine-tune, Platt) gives no gain and only OpenCV DNN is in apt (`2026-12-01-per-printer-learning.md`). Re-run the
  same evening on the old camera's 19 recordings: the rectangle again no gain at a matched false-alarm rate; per-printer
  learning catches more on the old camera (blend 1.0: 2 of 4 kept-out failures, no extra asks; head fine-tune on failed
  examples: 4 of 4 at 1.2 asks/h), so the two cameras disagree. `BLEND` stays 0.25 until the full simulation with about
  10 new-camera prints (the spec lists the candidates).

### Getting the owner's data
- On the Pi: `cd ~/printer_data/klippeye && zip -r -s 25m ~/klippeye-misura.zip camera.json machine_shape.json
  recordings reviews`; he copies it with `scp pi@raspberrypi.local:~/klippeye-misura.zip C:\Users\coroz\Downloads\`
  run on Windows (the PC has no shell for Claude). Upload limit 30 MB per part. On the PC: `klippeye-misura.z01..zip`
  (38 old-camera prints), `klippeye-data.zip`, `klippeye-nuova.zip` (new camera).
- `recordings/*/session.json` keeps the objects (`zone`), `frames.jsonl` the toolhead positions (`live`, `live2`) and
  the motion triggers (`trig`). The data is the owner's: never commit it.

### Online AI services
- Free quotas (published pages): Groq qwen3.8-27b 10 a minute, 100 a day, 8K tokens a minute, 200K tokens a day
  (22 Dec 2026); Gemini 3.8 Flash 20/day, Flash-Lite 500/day, Gemma 4 31B (same key) 14,400/day (Nov 2026). Advised
  chain: Gemma 4 → Gemini 3.8 Flash → Groq → Claude Haiku 5.5 (paid). GPT-4o mini ends on 14 January 2027.
- `PROVIDERS` «room»: tokens added to the answer's room for models that think first (3000; 2000 for
  Fireworks, which refuses over 4096 without a stream; 0 for Groq, whose free plan counts the room asked, and for «custom»).
- Tried and rejected on the old camera (18 Nov): covering the toolhead or gantry for the local model, a view cut to the
  objects, a per-print threshold, a heavier model.

### Monitor: known limits
- Marks outside the parts in the first minutes count as purge and stay hidden for the whole print.
- Not simulated: the purge comparison when the bed moves in Z between heating and the start (the 12% cap should switch it off).

### Bed slingers with the camera on the frame (optional task O3)
- Refused since 1.132.3 (`bed_moves_in_y`); a camera on the bed works. The way to do it: (1) option «the bed moves in Y»;
  (2) a second set of points, a fixed detail **on the bed** tapped at several Y, fitted with `camera_model.fit_offset`
  (removed in 1.136.0, in git history before 7070fda) with base `(0, -y, 0)`, nozzle points at `(x, 0, z)`; (3) after
  calibration everything on the bed shifts by the current Y (`frame_point`, `print_zone` outlines, bed box, part, the
  local model's bed view), toolhead masks at Y = 0; (4) a calibration step + 9 translations; (5) simulated-camera tests
  like `test_calibration_auto.py`. Cannot be tried on the owner's printer.

### Lessons (things that went wrong once)
- A test that measures a layer or panel waits for its animation (`getAnimations()`, finite ones only: the progress sweep
  and the AI badge loop forever).
- CI's Chromium has no hyphenation dictionaries and draws text in DejaVu Sans, wider than local fonts. A check that
  something fits opens its `Page` (`tests/ui/lib.py`) with `wide_font=True`, which draws the page that way (it breaks the
  Outfit brand check; ignore that one). Never clamp a name that must stay whole.
- CI's browser is older than the local one (Chromium 141, `playwright` 1.56.0 in `tests.yml`, against 1.63.0): when the
  focused box becomes disabled it sends no `blur` or `focusout`. Old phones do the same, so a box that sends its value on
  leaving must not wait for that event when it is locked.
- The service started from a checkout with uncommitted work puts the program files back (`scripts/repair.sh`): start it
  from a copy.
- A JS name used only through a spread (`...NAME`) looks unused to a search: build and load the page before calling
  dashboard code dead.
- `tests/ui/traffic_test.py` sits near its 5.0 req/s idle limit: a new card must not poll; read once or on a WebSocket event.
- Left on purpose in the look: native `<select>` for AI services and models and camera files; the 44 px touch area only
  on menu triggers; colours in `90-looks.css` and the editor's syntax.

### Waiting for the owner
- About 10 more judged prints with the new camera (then the motion-layer fix and the per-printer candidates above).
- Not tried on real hardware (missing-features plan): after the first update, check that KlippEye restarts by itself
  with the printer idle (1.175.0); real Telegram, Discord, Pushover, Gotify and encrypted e-mail (STARTTLS/SSL) sends
  (tested only against fakes); the 3D G-code view with a large file on a phone; install on a real Arch or Fedora system.
- The nl, cs, ja and tr translations (1.173.0) are machine-made: a native reader should check the tone.
- After updating to 1.201.22: on port 80 run `klippeye web main` once (the site file changed: `/printer/` goes through
  KlippEye); with HTTPS on, the certificate is new: accept it in the browser, and in the app open Addresses and save;
  install app 1.10.5 when it asks (a printer removed with an older app keeps notifying: add it and remove it again). Run
  the camera check from the calibration page once (an old «moved» state switches masks and zones off until a good look).
- On GitHub: check that `KLIPPEYE_CHIAVE_PASSWORD` is random (else a new key with the workflow's `new_key`), and decide where
  the app's signing key lives (`android/README.md`, «Signing»). The 262 old branches and the secret
  `VZBOT_CHIAVE_PASSWORD` were deleted on 24 Dec from his PC. 254 of the branches were wholly in main; he has the other 8 in a
  git bundle, `secure-name` among them (a DuckDNS name with a Let's Encrypt certificate, the only work found nowhere else).
- Someone who never saw KlippEye should follow the install chapter on a real Raspberry. (The owner approved the Italian
  guide's tone on 1 Dec.)
- Not KlippEye: the Logitech C920 case (claude.ai chat, Fusion 360 script `C920_M12_progetto.py`) needs the lens holder
  holes and the sensor's position measured on the real board.

### Open PRs
Check with `gh api "repos/BotuPotto/KlippEye/pulls?state=open" --jq '.[]|"\(.number) \(.head.ref) \(.title)"'`; a
stacked PR says «Built on #N» on its first line. Update this line in any PR that opens or closes others. At the time of writing (24 Dec, 1.201.22): none is open besides the one of this note.
