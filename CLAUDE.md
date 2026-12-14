# KlippEye: notes for Claude

Read this first, every session. It holds what KlippEye is, the rules, how work is done here, the design system, the
owner's setup and where each topic stands. A new chat starts from it with no other memory: keep it true and complete.
The longer documents it points to are the source of detail: `docs/FEATURES.md` (every page and setting),
`docs/GUIDE.md` (how a user installs and uses it), `docs/API.md`, `CONTRIBUTING.md`, `frontend/README.md`,
`frontend/NOTES-it.md` (older design notes, Italian), `ml/README.md`, `tests/README.md`, `android/README.md`,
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
| Backend | `backend/klippeye_backend.py` (+ modules in `backend/`) | Flask app served by waitress on **port 8085** (`SERVER_THREADS = 12`). Serves the dashboard, proxies Moonraker's API (`proxy_moonraker`), the camera, the AI monitor, settings, access control (`access.py`), recordings, print reviews, MQTT (`mqtt_bridge.py`), HTTPS relay (`https_relay.py`), printer functions/macros (`printer_macros.py`), the AI services (`ai_services.py`). |
| Web front | `scripts/web_front.py` | Optional nginx site that puts KlippEye on **port 80** (`klippeye web main`); `/websocket` and the file uploads go straight to Moonraker after nginx asks KlippEye (`auth_request` to `/api/auth/check`, 1.133.1: password and guests); `restore` gives port 80 back. |
| Notifier | `notifier/klippeye_notifier.py` | Separate systemd service, standard library only. Reads Moonraker and the backend; sends notifications (ntfy, and Firebase for the app); the **automatic pause / cancel** on AI verdicts, only when the owner switched them on (N verdicts in a row, defect filters, once per print). Reads the dashboard's settings from Moonraker's database (namespace `klippeye`). |
| Dashboard | `frontend/src/` → `frontend/klippeye_frontend.html` | One self-contained HTML page (React 18 without JSX, `h()` = `React.createElement`), built by `python3 frontend/build.py` (no npm, no network). Phone layout below 1100 px, desktop layout from 1100 px. |
| Android app | `android/` | A full-screen WebView on the dashboard with push notifications, downloads, addresses (home / VPN), HTTPS pinning, in-app updates. Own version in `android/VERSION`; GitHub builds the APK, uploads it to the release `app-v<version>` and writes `apk/version.json` (never by hand); the Raspberry downloads the APK from there the first time a phone asks (1.197.0). |
| Install / update | `scripts/install.sh`, `scripts/repair.sh`, `scripts/klippeye`, `systemd/` | Install once as the normal user (never root); `repair.sh` runs at every start and fixes a damaged install; the `klippeye` command (diagnose, benchmark, web, …). Updates come through **Moonraker's update manager** (git): channel **stable** (tagged releases) or **dev** (every commit of `main`). The service must keep the name `klippeye`. |
| Local model | `models/base/` (+ `ml/` to train it) | MobileNetV3-Small, ONNX, run by OpenCV DNN on the Pi. |
| CI | `.github/workflows/` | `tests.yml` (Tests, ~1 h: backend/notifier/app CI/frontend build, local model training chain, Android compile, install & updates on a simulated Raspberry, dashboard in the browser), `release.yml` (tags `vX.Y.Z` after a merge whose tests pass on main), `app.yml` (APK). The install and update test (`tests/e2e/`) is a job of `tests.yml`, so a release waits for it (1.155.0). |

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
| `klippeye_backend.py` | the service: settings (`CONFIG_SPEC`, `MonitorConfig`), access guard, Moonraker proxy, all `/api/*` routes, the monitor (`LightDetector`), `LocalAi`, startup |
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
| `texts.py` | the backend's texts in 13 languages, from the dashboard's dictionaries (`bt`, `btn`; 1.196.3) |
| `ai_verdict.py` | the AI monitor's pure rules: the prompt, the verdict's reading and downgrades, the boxes of the views (1.196.3) |

**Rules written twice (change both)**:
- `backend/printer_lights.py` ↔ `frontend/src/app/13-capabilities.js` (`deriveParts`);
- `backend/camera_snapshot.py` ↔ `frontend/src/app/16-settings.js` (the default snapshot);
- `--oui-dur-exit` in `00-tokens.css` ↔ `LAYER_EXIT_MS` in `app/22-motion.js`;
- `guess_z_moves` in `backend/camera_calibration.py` ↔ `guessZMoves` in `frontend/src/app/13-capabilities.js`;
- `CONFIG_SPEC` (backend) ↔ its translations and the settings page (`59a-detector-settings.js`);
- the monitor's `stats["status"]` lines (`klippeye_backend.py`, `monitor_core.py`) ↔ `DETECTOR_STATUS_TEXTS` in
  `app/55-ai-monitor.js` (`tests/backend/test_status_texts.py` checks them).

## 2. The AI monitor (the core; read the code before changing it)

The loop is `LightDetector.loop` in `backend/klippeye_backend.py`: while a **real** print runs (`real_print_check`:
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
   writes `local_only` and `local_reason` in `last_analysis`) and the notifier (`AiVerdict.local`, `LOCAL_MAY_ACT`)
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
   OpenRouter, Meta, Together, Fireworks, any OpenAI-compatible «custom»; backups, per-service quotas/429), prompt `build_ai_prompt` (neutral, says what is and is not a problem, «when in
   doubt CONTINUE», never an empty bed from one picture, JSON only), with the picture of a minute before when allowed.
   A PAUSE/CANCEL is looked at **again** 40 s later on a new picture, by another service when there is one
   (`confirm_stop`; the local model sure on the new picture can hold it). An unreadable answer is never a stop, and
   it does not end the chain (1.149.0): any failure of one question (`_ask_ai` catches everything) or a reply with no
   verdict (`parsed` None) moves on to the next service; «answer not readable» is written only when none gave one. The
   action is read from the first word (`normalize_action`). One analysis at a time (`_ai_busy`: an alarm during one is dropped).
   `apply_min_confidence` and `distrust_empty_bed` can downgrade. A question while the toolhead hides the part is put
   off (`_put_off_when_hidden`, the rest starts when it goes). Results → `record_alert` (alert history with pictures,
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
  `gh api -X PUT repos/BotuPotto/KlippEye/pulls/<n>/merge -f merge_method=merge`.
- **CI**: watch it after every push and fix failures yourself. «Tests» takes ~1 h («Dashboard in the browser» is the
  slow job, split in two halves since 1.179.0, `UI_SHARD` in `tests/ui/run_all.sh`). A job cancelled because a newer commit replaced it is not a failure. A random failure: find why, make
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
- `CONFIG_SPEC` in the backend is read as plain data by the tests' mock server (`ast.literal_eval`): literals only.
- Dashboard JS stays within **ES2020** (Android WebView). Texts in `tx()`; same English word, two meanings: `txc()`.
- ruff settings in `pyproject.toml`.

## 5. Design system (the dashboard; follow it for every new piece)

The look is **Samsung One UI 9, dark**, with the KlippEye logo's colours. Everything comes from the tokens in
`frontend/src/css/00-tokens.css` and a few components; the light page (1.108, `05-light.css`, `<html data-mode=
"light">`) redefines the same tokens. The accent colour can be changed in Settings → Appearance (`accentTokens()`
keeps it readable).

- **Meaning of colour** (the same on every page):
  | Meaning | Look |
  |---|---|
  | selection / active state | soft accent (`--oui-accent-soft`, text `--oui-accent-text`) |
  | main action | filled accent pill (`oui-btn--primary`, dark text `--oui-on-accent`) |
  | neutral action | glass pill (`oui-btn`) |
  | danger | red (`oui-btn--danger`, `--oui-danger-soft`, `oui-tile--danger`) |
  | status | `--oui-ok` / `--oui-warn` / `--oui-danger`; heat `--oui-heat`, cool `--oui-cool` |
- **Surfaces**: translucent «glass» (white at low alpha) over a dark backdrop with pools of the logo's dark violet;
  thin outlines (`--oui-stroke`); radii (1.133): cards 28 px, tiles 22 px, fields 16 px, small boxes 12 px, rows 8 px,
  bars and chart marks 3 px, buttons are pills; no other value (the previews of the other looks in Appearance excepted).
  **Concentric corners (1.158.0, rule R1)**: a rounded box inside a rounded box has radius = outer radius − border − gap.
  A surface with a small gap writes `--oui-r-in` once (`calc(var(--oui-r-tile) - var(--oui-bw) - var(--oui-pad))`, see the
  comment in `00-tokens.css`) and the rounded boxes right inside it use `var(--oui-r-in, <own radius>)`; when the gap is wide
  (the result would be under half the outer radius) the surface writes nothing and the child keeps its own radius. Done for
  `.oui-menu` / `.oui-menu__item` and `.file-card` / its preview; `tests/ui/radii_test.py` measures every nested corner on
  the pages, layers and settings pages (phone 390, desktop 1280) and fails for a new one that is off by more than 1 px.
  Floating bars (top bar, the floating tab bar) carry the only soft shadow; layers (dialogs, sheets, menus) use blur +
  dim and **no** shadow. Wells (`oui-well`: console, camera, code, previews) are inset and dark on both themes.
- **Colours**: accent `#b79cff` (light violet of the logo), backdrop violet `#7a5cff`. **Never write a colour by hand**:
  use `--oui-*` variables (only the editor's syntax colours are exceptions). Text contrast ≥ 4.5:1 (`--oui-text-3`
  was raised for this).
- **Type**: system font; the wordmark only in Outfit («Klipp» text colour, «Eye» accent); monospace only for console,
  logs, code and technical values; numbers `tabular-nums`; no ALL-CAPS labels; text never under 12 px
  (`a11y_test.py` checks every page and menu page). Sizes (1.133): 12, 13, 14, 15, 17, 20, 24, 28, 34, 48 px only;
  form fields stay 16 px (iOS zooms on a smaller one). No `text-transform: uppercase` anywhere (1.158.0).
- **Dropdowns (1.159.0, rule R2)**: the top bar's printer switch (`.app-header__switch`) has no outline, the owner's choice (1.163.3), checked by `dropdown_test.py`. One component, `useDropdown` + `DropdownMenu` + `MenuItem` in `app/21-dropdown.js`, and
  `DropdownSelect` (a choice field that opens it: `options` [{id, label}], `value`, `onChange`) for a pick from a list. It flips upward
  when there is no room, arrows / Home / End / Enter work, Escape and Tab give the focus back to the trigger, more than 10 items
  adds a search field (`MENU_SEARCH_FROM`), 150 ms (`--oui-dur-fast`). A new menu uses it; never a second one. Native `<select>`
  stay only where tests and many call sites rely on them (AI services and models, other settings): moving them is not done.
  Test `tests/ui/dropdown_test.py`.
- **Components** (use them, do not invent classes): `Card` (with `cardId` it can fold to its header), `CardHeader`,
  `SectionTitle`, `PageTitle`, `ConfirmDialog`, `Presence`, `Collapse`, `HelpButton`, `Icons.*` (stroke SVG icons)
  in `src/app/20-ui-primitives.js` / `22-motion.js`; CSS components in `15-surfaces.css`, `16-controls.css`:
  `oui-card(--flush, __head)`, `oui-tile(--warn/--danger/--ok)`, `oui-list(__row)`, `oui-well`,
  `oui-btn(--primary/--danger/--danger-soft/--accent-soft/--quiet/--sm/--block/--icon)`, `oui-btn-row`,
  `oui-chip(.is-selected)`, `oui-segmented`, `oui-field(--num)`, `oui-badge(--ok/--warn/--danger/--info)`, `oui-dot`,
  `oui-progress(__bar)`, `oui-check`, `oui-switch`. Settings pages use `SettingsGroup` (title, note, help).
  **Uploads** (1.160.0, R3, `app/20b-uploads.js`, `css/49b-uploads.css`): `useUploads({ send, onSettled })` (one row per file, two at a time,
  the File kept for «Retry», rows clear 4 s after all succeed), `UploadRows`, `useFileDrop` + `UploadAnswer` (the answer before the drop;
  a browser gives the name and size only after the drop, so a real drag shows the count), `sendFormWithProgress` (XMLHttpRequest:
  fetch has no upload progress). Used by the print files card (`FilesCard`, root `gcodes`) and the config card. Every new upload goes
  through them; `configFilesApi.uploadTracked` is the call.
  **Small motions** (1.161.0, R4, `app/22-motion.js`, end of `css/22-motion.css`, test `tests/ui/micro_motion_test.py`): `MorphButton`
  (`done`, `icon`/`doneIcon`, `label`/`doneLabel`) for a button that changes state (the Copy buttons): its width is animated with the
  spring by the web animations API (the one width animation, like `Collapse` animates a height), the icon pops in; use it for any
  Copy → Copied or Save → Saved button. `TextSetting` has a floating label (`set-field--float`, `is-floated` when focused or filled;
  still a real `<label>`, the input stays 16 px, the placeholder shows once the label has moved); other `set-field` labels stay above
  their field. The guided set-up's steps are dots joined by `setup__line` (fill 450 ms, then the next dot grows: `transition-delay`
  = `--oui-dur-bar`). A removed row: `useRowExit(items, keyOf, prefix, always)` keeps a row that left the list for one exit and
  `rowExitRef` plays it (slide, fade, height and gap close; a tile of a multi-column grid only shrinks and fades), but only for a
  removal the person asked for: call `markRowExit(prefix + key)` before the API call (queue, history, files); upload rows always
  exit. A reload or a filter just changes the list. The photo viewer's picture follows a drag (pointer events, turned back when the
  stage is turned 90 degrees) and springs home; it does not close on a drag. Not done: the alert history has no delete to animate,
  and the calibration page has no stepper (its steps are stacked sections), so only the set-up has the step line.
- **Laws (1.162.0, R5, test `tests/ui/laws_test.py`)**: a row wider than its box scrolls and lets the next button peek (`.oui-segmented`
  scrolls by itself; no other list of the dashboard scrolls sideways: chips wrap); every layer dims and blurs what is behind (the guide,
  `.help-overlay`, was the one that did not; full-screen views are opaque); a warning about one thing sits next to that thing (the
  notification service line is above the automatic-action switches; page-wide states stay on top: connection, Klipper state, service not
  answering); forms open with what is known (heater window: current target, else the last one set on this device `ke_last_temp_*`, else the
  first material; macro form: last values `ke_macro_last_*`, else the macro's defaults; calibration marker temperatures: first material);
  steps in a sequence are joined by a line (timelapse install, phone notifications, `.cal-flow` of the calibration); long lists show the
  common few and the rest behind «More» (AI keys: `AI_COMMON_SERVICES` + services with a key or in use). Left alone, and why: the
  schedule dialog (already starts in an hour with quick choices), materials (new one starts at 200/60), the macro picker (has search),
  fine adjustments of the monitor (already folded), page-wide status lines in settings.
- **Inline styles** only for values that come from data (a bar's width, a level's colour); everything else is a class.
  The compiled Tailwind in `vendor/` keeps only classes in use: a new class with no rule does nothing — write it in
  `src/css/` (the browser tests fail on a class with no rule).
- **Motion** (1.134, chosen by the owner after demos: «Mac» feel, the current look): things that arrive or move use
  the spring `--oui-spring` (`linear()` of a spring, response 0.55 s, damping 0.8: a barely visible bounce) over
  `--oui-dur-spring` 550 ms; `--oui-ease` (no bounce) stays for small changes and is the spring's fallback;
  `--oui-ease-in` for exits; linear only for fades; durations 100–550 ms (`--oui-dur-press` 100, `-fast` 150, `-base`
  250, `-slow` 350, `-exit` 150, `-bar` 450, `-spring` 550). Dialogs grow out of the tapped point (`oui-pop` from
  scale 0.6; a MutationObserver in `app/22-motion.js` sets their transform-origin) and shrink back into it; every new
  dialog/sheet is wrapped in `Presence` (or is a `ConfirmDialog`). Tab change (1.194.0, every look): the marker stretches
  (placed by `left`/`right`, the edge on the side it goes to moves faster: `data-dir` from `useMoveDirection`,
  `app/33-bottom-nav.js`), the new page's cards rise from below one after another (45 ms apart), progress bars grow in. Home's cards slide to new places
  (`useCardMorph`, keyed by `data-slot`). 1.134.1: the side menu, its pages and rows, and `Collapse` use the spring
  too; a folded card animates its height (`Card` + `foldCard` in `app/20-ui-primitives.js`: the height at the
  chevron's tap → the new one, content kept by `is-folding` while it folds, folding at half the spring's time).
  1.134.2: the full-screen camera, console and photo grow from the tap like dialogs (`GROW_FROM_TAP` in
  `app/22-motion.js`); the guide / AI panel (`.help-overlay`, `.help-sheet`) and the guided set-up enter and leave like
  the other layers; the notification invite and the connection strip slide in. Every layer added since must get an
  enter rule and a `[data-presence="leaving"]` rule in `css/22-motion.css` (`motion_test.py` checks a few of them).
  Only opacity and transforms are animated, plus `Collapse` heights, a card's fold and the tab markers' edges. 1.192.0: a pressed control's
  transform uses `var(--oui-press-dur) var(--oui-press-ease)` (the spring at rest, `--oui-dur-press` with `--oui-ease` on
  `:active`), so it goes down fast and springs back; a new pressable control uses the same pair. Menu items fade in
  half a stagger apart.
  1.195.0: the phone's settings menu (`.drawer`) floats 10 px from the edges with every corner rounded (opaque, the owner's
  choice), slides in with the spring, follows a finger dragging it left and springs back (`SettingsDrawer`, `back_test.py`);
  `.drawer--full` (a page open) is full screen and square. 1.196.0: a swipe that changes page draws the new page at once
  (`flushSync`), puts it on the side the finger left and springs it in (`useTabSwipe`, `tab_swipe_test.py`).
  `prefers-reduced-motion` makes every duration 1 ms. Nothing animates at rest (`tests/ui/motion_test.py`).
  Rejected by the owner: a view of all pages at once, full redesigns (three demos, 17 Nov), Dock magnification.
  The markers' `left`/`right` is the one layout animation besides `Collapse` and a card's fold. These motions came with the
  look «Night» (1.193.0, from the owner's video of 11 Dec) and went to every look in 1.194.0.
- **Looks** (Settings → Appearance, `LOOKS` in `app/19-layout.js`, `css/90-looks.css`): since 1.194.0 they have names of
  our own (the owner's ask): Classic (`oneui`, the default), Crystal (`glass`), Tint (`material`), Carbon (`hyperos`), Line
  (`studio`), Cloud (`soft`), Smoke (`fluent`), Aurora, Night. The ids stay (stored in the settings); never name a
  product in a look's label or text.
- **Home follows the moment** (1.134; the computer too since 1.163.0): `homeMoment` (alarm / pause / heat / print / idle) and
  `HOME_MOMENTS` in `app/99-main.js` filter the cards; the order and hidden cards stay the person's (Settings →
  Appearance → Cards; since 1.188.0 kept on the Raspberry in the dashboard setting `layout`, per phone / computer, no tablet); an alarm puts the camera first and dims the rest except the print card. 1.163.0: cards that exist
  for one moment only (`HOME_ONLY`, `app/45b-home-cards.js`): `next` (idle), `filament` (pause), `speed` (print); the AI
  strip under the camera (`AiStrip`, card `ai`); heaters folded while printing. On the computer `DesktopDevicePage`
  follows the moment and puts the cards set aside at the end of the side column. The «finished» moment (`done`, 1.167.0: `DoneCard`, dismissed with the
  one key `ke_done_dismissed`) follows a print for 30 minutes. The camera can go into
  a small window above the tab bar (`CameraMini`, `cameraMiniStore` in `app/41-camera.js`); on a phone full screen and
  the small window are in the «⋮» menu next to the light (`CameraMoreMenu`, 1.134.1).
- **A WebRTC camera is a clean picture** (1.134.1): a `/webcam…` WebRTC page is loaded from the dashboard's own origin
  (`CameraMedia`) so `cleanCameraPage` can take away its player's controls and play it muted; the backend's `/webcam`
  proxy passes POST (the page's signalling) and `/webcam2…`, and a guest may POST there (`access.guest_may`). A camera
  with an absolute address stays as it is (another origin).
- **Layouts**: phone below **1100 px** (pages + floating tab bar; never scroll sideways; fits 320–360 px wide: five tabs,
  brand, AI badge and three round buttons); desktop from 1100 px (`useIsDesktop()`, `is-wide`, `desk-*` classes in
  `70-desktop.css`): the same cards arranged in columns, fixed-height pages with columns scrolling on their own, files
  and config with a detail panel / in-page editor, a console bar at the bottom. A change to the phone layout must not
  change the desktop one and vice versa.
  The card layout editor (Settings → Appearance → Cards, `LayoutEditor`) shows the computer's two columns one under the
  other below 600 px (1.195.1), so the names fit on a phone; a drag picks the column nearest the pointer's height.
- **Texts in the page**: short, plain, the user's words (`/humanizer`); explanations go in a setting's note or the help
  button, not on buttons. Every text in `tx()` with its 13 translations.
- **Where these rules come from**: R1 to R5 above are the owner's rules of 1 Dec, from five videos he sent
  (`docs/superpowers/plans/2026-12-01-look-and-notes.md` has the full text); the rest is from 1.133 and 1.134.

## 6. The owner's setup (for measuring and testing; part of the base model's training since 1.135.0)

- Printer: a **VzBot** (CoreXY, Z moves the bed), close **fisheye** camera on the frame, calibrated with the «markers» method
  (the 6 blobs of filament, no «detail»). Raspberry Pi with **32-bit** Raspberry Pi OS Bookworm (`getconf LONG_BIT` = 32; Python 3.11, OpenCV 4.6),
  dashboard `http://raspberrypi.local:8085`. No onnxruntime package exists for it.
- The owner's **Windows PC** can be linked to the session (desktop app). Downloads folder: `C:\Users\coroz\Downloads`.
  The **built-in browser** runs there: it drives Colab and can open the Pi's dashboard (each site needs the owner's
  approval). `klippeye-data.zip` there holds the owner's judged recordings (16 Nov 2026: 14 prints, 9 fine, 5 failed);
  newer ones can be zipped from the dashboard's recordings API (`/api/recordings`, `/api/recordings/<id>`,
  `/api/recordings/<id>/frames/<n>.jpg`) with a small script run in the page.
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
   the line «read CLAUDE.md sections 3 to 5 first: /ponytail for code, /humanizer for texts, 13 languages, the design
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
- **Missing features** (`docs/superpowers/plans/2026-12-01-missing-features.md`, the owner's list of 1 Dec): 13 tasks
  (pad labels at 320 px, last hand colours, Klipper config warnings, Moonraker announcements, «finished» moment on Home,
  web manifest, PID button, all cameras at once, more notification services, other Moonraker address / several
  printers, installs without apt, more languages, 3D G-code) and three optional ones for later (tap count, power off
  after a print, bed slingers). All 13 tasks are done (1.164.2 to 1.175.0; task 10, other address / several printers,
  merged in 1.175.0 with the owner's yes). Left from task 10: with Moonraker on another machine, the config editor,
  logs, shaper files and macros need the printer's files on this Raspberry (they would have to go through Moonraker's
  file API). O1 to O3 start only when he names them.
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
- Free quotas (Nov 2026, published pages): Groq qwen3.8-27b 1,000/day but 200k tokens/day (~60 to 100 calls with
  pictures); Gemini 3.8 Flash 20/day; Flash-Lite 500/day; Gemma 4 31B (same key) 14,400/day. Advised chain: Gemma 4 →
  Gemini 3.8 Flash → Groq → Claude Haiku 5.5 (paid).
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
- CI's Chromium has no hyphenation dictionaries and draws text in DejaVu Sans, wider than local fonts. To reproduce,
  add an init script to `tests/ui/lib.py`'s `Page` with `*{font-family:"DejaVu Sans" !important;hyphens:none !important}`
  (it breaks the Outfit brand check; ignore that one). Never clamp a name that must stay whole.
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
- After updating: run the camera check from the calibration page once (an old «moved» state switches masks and zones off
  until a good look); on port 80, run `klippeye web main` once.
- On GitHub (Claude can push, open and merge PRs, but cannot delete branches or read or set secrets: the proxy blocks it): delete the secret `VZBOT_CHIAVE_PASSWORD`, decide where the app's
  signing key lives (`android/README.md`, «Signing»), delete the branch `secure-name` and, if he wants, the stale ones
  (`calibrate-without-printing`, `shaper-v2`, `visual-pass`, `model-trial`, `claude/nifty-ritchie-8f6i6g`,
  `phase-2b-notifications`, `phase-6c-gcode-files`).
- Someone who never saw KlippEye should follow the install chapter on a real Raspberry. (The owner approved the Italian
  guide's tone on 1 Dec.)
- Not KlippEye: the Logitech C920 case (claude.ai chat, Fusion 360 script `C920_M12_progetto.py`) needs the lens holder
  holes and the sensor's position measured on the real board.

### Open PRs
Check with `gh api "repos/BotuPotto/KlippEye/pulls?state=open" --jq '.[]|"\(.number) \(.head.ref) \(.title)"'`; a
stacked PR says «Built on #N» on its first line. Update this line in any PR that opens or closes others. At the time of writing: none (1.196.0 merged on 14 Dec).
