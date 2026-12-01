# KlippEye: notes for Claude

Read this first, every session. It holds what KlippEye is, the rules, how work is done here, the design system, the
owner's setup and where each topic stands. A new chat starts from it with no other memory: keep it true and complete.
The longer documents it points to are the source of detail: `docs/FEATURES.md` (every page and setting),
`docs/GUIDE.md` (how a user installs and uses it), `docs/API.md`, `CONTRIBUTING.md`, `frontend/README.md`,
`frontend/NOTES-it.md` (older design notes, Italian), `ml/README.md`, `tests/README.md`, `android/README.md`,
`CHANGELOG.md` (every release, newest first: the history of all the work).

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
| Android app | `android/` | A full-screen WebView on the dashboard with push notifications, downloads, addresses (home / VPN), HTTPS pinning, in-app updates. Own version in `android/VERSION`; GitHub builds and publishes the APK into `apk/` (never by hand). |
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
| `notify_channels.py` | the notification channels (ntfy topic, …) |
| `mqtt_bridge.py`, `mqtt_client.py` | Home Assistant / MQTT (standard-library client) |
| `https_relay.py` | the optional HTTPS entrance |
| `atomic.py` | the one safe way to write a file (1.133.1) |

**Rules written twice (change both)**:
- `backend/printer_lights.py` ↔ `frontend/src/app/13-capabilities.js` (`deriveParts`);
- `backend/camera_snapshot.py` ↔ `frontend/src/app/16-settings.js` (the default snapshot);
- `--oui-dur-exit` in `00-tokens.css` ↔ `LAYER_EXIT_MS` in `app/22-motion.js`;
- `guess_z_moves` in `backend/camera_calibration.py` ↔ `guessZMoves` in `frontend/src/app/13-capabilities.js`;
- `CONFIG_SPEC` (backend) ↔ its translations and the settings page (`59a-detector-settings.js`).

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
   **Owner's rule (24 Nov, 1.141.0)**: the automatic pause / cancel acts on the local model's verdict alone only when the
   online AI is switched off or no service in the chain can answer (quota used, no key). `_local_verdict` writes
   `local_only` and `local_reason` («off» / «unavailable») in `last_analysis`; the notifier (`AiVerdict.local`,
   `LOCAL_MAY_ACT`) acts on those two reasons only; otherwise it sends the notice and leaves the print alone. A
   local-only verdict never counts towards the confirmations of an online one.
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
  English ones: change both. Every user-facing text gets **all 9 dashboard languages** (`frontend/src/i18n/
  {it,de,fr,es,pt,pl,ru,uk,zh}.json`, keyed by the English text): `tx()` in the dashboard, `bt()` for backend messages,
  `CONFIG_SPEC` labels and help texts too. `python3 frontend/tools/i18n.py check` must pass.
- **Skills**:
  - **`/ponytail`** whenever writing code: the smallest complete change; no speculative options, layers or config;
    reuse what the codebase has; one test that fails without the change; a `shortcut:` comment for a known limit.
  - **`/humanizer`** for every text people read: `CHANGELOG.md`, README/LEGGIMI, `docs/`, dashboard strings and help
    texts, settings notes, PR bodies, PR/issue comments. Plain, specific, short sentences; no inflated claims, no
    dashes as connectors, no filler, no bold labels everywhere.
  - **`/ponytail-review`**, **`/ponytail-audit`** when the owner asks for a review or audit: numbered findings in plain
    English, each with a concrete failing case; «Must fix / Should fix / Nice to have».
- **Graphify (code graph)**: at the start of a session check whether the Graphify tools are available
  (`list_repositories`). When `BotuPotto/KlippEye` is indexed and queryable, use them for the code's structure before
  grep or reading whole files: `graphify_find` (where a symbol is), `graphify_callers`, `graphify_impact`
  (with `include_risk=true` before a change: what it affects and which tests cover it), `graphify_tests_for`,
  `graphify_file_neighbors` (a file's dependencies and the dashboard pages calling a route), `query_graph`
  (`skeleton=true` to locate cheaply). Each answer carries `commitSha`: equal to `git rev-parse HEAD` → trust it;
  otherwise read the files changed since. Use plain text search for literal strings, config values and translations.
  `recall` / `remember` keep durable notes for the workspace (30 Nov: one status note saved; notes need the owner's «Accept
  candidate» in Graphify's Memory page before `recall` returns them); the Free
  plan indexes only README.md among the documents, so this file is not in the graph.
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
  `git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit`, the message ending with the session's
  attribution lines. Open a PR with `gh api repos/BotuPotto/KlippEye/pulls --input pr.json` (title, head, base `main`,
  body ending once with the attribution lines); merge with
  `gh api -X PUT repos/BotuPotto/KlippEye/pulls/<n>/merge -f merge_method=merge`.
- **CI**: watch it after every push and fix failures yourself. «Tests» takes ~1 h («Dashboard in the browser» is the
  slow job). A job cancelled because a newer commit replaced it is not a failure. A random failure: find why, make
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
5. Check locally: `ruff check .`; `python3 tests/backend/test_backend.py` (~10 min, run it in the background); the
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
  **Uploads** (1.160.0, `app/20b-uploads.js`, `css/49b-uploads.css`): `useUploads({ send, onSettled })` (one row per file, two at a time,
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
  dialog/sheet is wrapped in `Presence` (or is a `ConfirmDialog`). Tab change: the marker slides, the new page's cards
  come from the side of the tab (`--oui-page-dx`) one after another (35 ms apart). Home's cards slide to new places
  (`useCardMorph`, keyed by `data-slot`). 1.134.1: the side menu, its pages and rows, and `Collapse` use the spring
  too; a folded card animates its height (`Card` + `foldCard` in `app/20-ui-primitives.js`: the height at the
  chevron's tap → the new one, content kept by `is-folding` while it folds, folding at half the spring's time).
  1.134.2: the full-screen camera, console and photo grow from the tap like dialogs (`GROW_FROM_TAP` in
  `app/22-motion.js`); the guide / AI panel (`.help-overlay`, `.help-sheet`) and the guided set-up enter and leave like
  the other layers; the notification invite and the connection strip slide in. Every layer added since must get an
  enter rule and a `[data-presence="leaving"]` rule in `css/22-motion.css` (`motion_test.py` checks a few of them).
  Only opacity and transforms are animated, plus `Collapse` heights and a card's fold.
  `prefers-reduced-motion` makes every duration 1 ms. Nothing animates at rest (`tests/ui/motion_test.py`).
  Rejected by the owner: a view of all pages at once, full redesigns (three demos, 17 Nov), Dock magnification.
- **Home follows the moment** (1.134, phone only): `homeMoment` (alarm / pause / heat / print / idle) and
  `HOME_MOMENTS` in `app/99-main.js` filter the cards; the order and hidden cards stay the person's (Settings →
  Appearance → Cards); an alarm puts the camera first and dims the rest except the print card. The camera can go into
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
- **Texts in the page**: short, plain, the user's words (`/humanizer`); explanations go in a setting's note or the help
  button, not on buttons. Every text in `tx()` with its 9 translations.
- **Owner's rules of 1 Dec** (from five videos he sent; full text and the task list in
  `docs/superpowers/plans/2026-12-01-look-and-notes.md`; they win over older lines of this section where they differ):
  concentric radii (inner = outer − border − gap, with a floor; a large gap keeps the inner element's own radius);
  dropdowns that look clickable, flip upward at the edge, work with the keyboard, search past 10 items, open in about
  150 ms; uploads that answer the drag, show honest progress (percent, time left, speed), retry in place, one row and bar
  per file; small motions that morph, float, fill, fly out and spring back instead of swapping; laws: let the next card
  peek, dim the background, warnings inline where they apply (not banners), fill in what is known, a line joins steps,
  few options up front.

## 6. The owner's setup (for measuring and testing; part of the base model's training since 1.135.0)

- Printer: a **VzBot** (CoreXY, Z moves the bed), close **fisheye** camera on the frame, calibrated with the «markers» method
  (the 6 blobs of filament, no «detail»). Raspberry Pi with **32-bit** Raspberry Pi OS Bookworm (`getconf LONG_BIT` = 32; Python 3.11, OpenCV 4.6),
  dashboard `http://raspberrypi.local:8085`. No onnxruntime package exists for it.
- The owner's **Windows PC** can be linked to the session (desktop app). Downloads folder: `C:\Users\coroz\Downloads`.
  The **built-in browser** runs there: it drives Colab and can open the Pi's dashboard (each site needs the owner's
  approval). `klippeye-data.zip` there holds the owner's judged recordings (16 Nov 2026: 14 prints, 9 fine, 5 failed);
  newer ones can be zipped from the dashboard's recordings API (`/api/recordings`, `/api/recordings/<id>`,
  `/api/recordings/<id>/frames/<n>.jpg`) with a small script run in the page.
- Measuring a model on the owner's prints: `python3 ml/evaluate.py --model <folder> --data <unzipped>/klippeye
  --box <x,y,w,h> --json out.json`; read the **«monitor»** row (the monitor's real rule). The bed box is `bed_view` in
  `GET /api/local_model` (about `0.15,0.36,0.70,0.61` on 16 Nov). Current base model **20261118-2036** (1.135.0, threshold 0.90,
  temperature 2.965, levels 80/90; the previous one, 20261116-1408, is in git history). Box `0,0.368,1,0.632`, 9 kept-out
  prints (4 failed, 2.5 h): «monitor» 0 false/h, 1 of 4 (before 10.5/h, 3 of 4); «+ motion» 0/h, 2 of 4 (before
  4.8/h, 2 of 4). Kept-out recording prefixes, never to train on: the list is the file `models/base/kept-out.txt` (1.150.0; `ml/datasets.py
  --klippeye` skips them): 20261113-164121, 20261115-011215, 20261116-160817, 20261116-175000, 20261113-144408,
  20261114-001218, 20261114-151534, 20261114-232613, 20261118-160816.

## 7. Colab (training the base model)

- Free GPU (T4) limited per day: when used up the runtime is cut or no GPU is given → wait for the next day.
- In the built-in browser open `https://colab.research.google.com/github/BotuPotto/KlippEye/blob/<branch>/ml/KlippEye_local_model.ipynb`,
  confirm «Esegui comunque». Add **one-line** code cells (Colab auto-indents typed lines): Escape, `b`, type,
  Shift+Enter; cells queue, so all steps can be typed at once. Outputs cut by `tail` show only at the end.
  1. `!git clone -q https://github.com/BotuPotto/KlippEye -b <branch> && pip install -q -r KlippEye/ml/requirements.txt roboflow huggingface_hub && nvidia-smi -L`
  2. `%cd KlippEye`
  3. `import os; from google.colab import userdata; os.environ["ROBOFLOW_API_KEY"]=userdata.get("ROBOFLOW_API_KEY")`
  4. `!mkdir -p ml/data/bambu-timelapses && cp models/base/bambu-failed.txt ml/data/bambu-timelapses/failed.txt && python ml/download.py --bambu --model '' 2>&1 | tail -20`
  5. `!python ml/datasets.py --auto ml/data --hard-cases 0.3 --paste 0.2 --mine models/base --out ml/work 2>&1 | tail -25`
  6. `!python ml/train.py --manifest ml/work/manifest.csv --out ml/out/model2 --epochs 15 --workers 2 2>&1 | grep -v Warning | tail -40`
  7. zip `ml/out/model2` with `ml/data/CREDITS.md` and a contact sheet of 40 pasted pictures (`ml/contact_sheet.py`),
     then `files.download` → it lands in the Downloads folder (maybe first under a `.tmp` name).
- `--model ''`: Bambu timelapses are filtered by hand (`failed.txt`, from `models/base/bambu-failed.txt`).
- The data chain: `download.py` (Roboflow datasets of `ml/sources.json` + Bambu timelapses on Hugging Face, licence
  filter) → `datasets.py` (manifest with weights; `--hard-cases` draws purge lines/blobs/strands/brims on fine pictures;
  `--paste` pastes public spaghetti and clean bed pieces; `--mine` weighs the current model's mistakes) → `train.py`
  (MobileNetV3-Small, temperature scaling baked into the head, threshold for ≤3% false alarms, levels, ONNX tidied for
  OpenCV 4.6) → `evaluate.py`.

## 8. Topics (status; update at the end of each piece of work)

### Local model (base model training)
- `--paste` (public spaghetti on fine pictures + clean bed pieces as counterweight) comes with #182 (branch
  `paste-failures`) but the shipped model was trained without it (the patches looked fake). `--paste 0.2` gives ~660 + 660 pictures (20% of ~3,300 whole fine pictures).
- **The data is ready** (17 Nov, CPU run): `MyDrive/klippeye-training/prepared.zip` in the owner's Google Drive (7.3 GB,
  `ml/data` + `ml/work`, manifest paths relative; 47,972 pictures: 28,234 failed / 19,738 fine, 658 pasted failures +
  658 clean pieces, 4,403 look-alikes). Do **not** redo steps 4–5 of section 7. On 17 Nov Colab gave a GPU only in the evening, on 18 Nov none.
- Resume with a T4: Escape, ctrl+shift+p, «tipo di runtime», T4, «Salva», run a cell. Allocation can take minutes. If
  «Nessun backend con GPU disponibile» / «Impossibile connettere al backend GPU» appears, press «Annulla» / «Chiudi»,
  never «Connetti» / «Connetti senza GPU» (that is a CPU runtime). Retry every ~3 h (`send_later`). With a GPU, one-line
  cells, never ctrl+F10 (the notebook's own cells follow):
  1. `from google.colab import drive; drive.mount('/content/drive')`: the owner must click «Connetti a Google Drive».
  2. `!git clone -q https://github.com/BotuPotto/KlippEye -b paste-failures && pip install -q -r KlippEye/ml/requirements.txt && nvidia-smi -L`
  3. `%cd /content/KlippEye`
  4. `!unzip -q /content/drive/MyDrive/klippeye-training/prepared.zip && wc -l ml/work/manifest.csv` (47,973 lines)
  5. step 6 of section 7 **without** `| tail -40` (each epoch shows) and with
     `--checkpoint /content/drive/MyDrive/klippeye-training/ckpt.pt` (on `paste-failures`: saved after every epoch,
     resumed when it exists). 17 Nov: the free runtime was cut after 1 h 30 min of training with no one touching the
     page, and the run was lost. During training click inside the notebook every ~20 min (`send_later`); if it is cut
     anyway, reconnect and run the same cells again. Then step 7; copy `model2.zip` to the Drive folder too.
  Close the Colab tab whenever nothing runs (the owner's request: an idle page wastes the free quota).
  Measure with `C:\Users\coroz\Downloads\klippeye-data.zip` (section 6). Afterwards tell the owner he can delete
  `klippeye-training` from Drive.
- **18 Nov: trained on Kaggle, not shipped.** Colab gave no GPU (daily limit) so `ml/KlippEye_kaggle.ipynb` (branch
  `paste-failures`; «Save & Run All» runs in the background up to 12 h, 30 GPU h a week, T4 x2, 55 min for 15 epochs)
  trained from `prepared.zip` (Drive id in the notebook's first cell, typed in Kaggle, never committed). Model
  20261118-1834 on the owner's 14 prints, bed box: «monitor» row 0 false asks in 3.7 h but **2 of 5** failures caught
  (base 20261116-1408: 0.27/h, 3 of 5); at its own threshold 2 of 5 (base 4 of 5). Worse, so `models/base` stays.
  On the larger set `klippeye-misura.zip` (owner's Downloads, split zip, join with `zip -s 0`; 38 labelled prints,
  16 failed, 11.9 h of fine prints) with the calibration's bed box `0,0.368,1,0.632` (the monitor's real view; the
  0.15,… box above is older): the two curves are about the same. Base: 0.95 → 0.42/h, 6 of 16; 0.90 → 3.8/h, 8;
  0.86 → 9.0/h, 9; «monitor» 6.1/h, 7 of 16. New: 0.95 → 0.6/h, 5; 0.80 → 4.7/h, 8; 0.70 → 8.7/h, 11; «monitor»
  1.0/h, 5 of 16. No clear gain, and the pasted pieces are wrong, so not shipped.
  Why: the contact sheet shows the pasted pieces are **round patches** cut around the boxes, often not spaghetti at
  all (black or white discs, pieces of another scene): the model learns «a foreign round patch», which never happens
  on a real printer. Next try: paste only the spaghetti's own pixels (a mask from the colour/edges inside the box, or
  skip boxes whose patch does not look like strands), check the sheet **before** training, then train on Kaggle again.
  Colab's own rule: no second account to get round its limits (FAQ), Kaggle is a separate service and is fine.
- **23 Nov: 20261118-2036 shipped in 1.135.0 as a trial** (Kaggle, no `--paste`, `--klippeye` with 10 of the owner's
  prints, failed Bambu last pictures). Ask the owner after some prints how the monitor behaves; if worse (missed
  failures), restore 20261116-1408 from git (`git show <commit>:models/base/model.onnx`) in a patch release.
- **Next**: train (section 7) → measure against `models/base` on the owner's recordings → look at the contact sheet
  (pasted pieces must not look fake) → ship only if better (new `models/base/*`, `CREDITS.md`, measurements in
  `models/base/README.md`, CHANGELOG). Few pasted pictures → raise `--paste`. Distillation only if not enough.

- Known limit (audit 17 Nov): `ml/train.py` picks the epoch, the temperature and the threshold on the same pictures
  kept aside, and writes its «measured» from them too: optimistic. Only `ml/evaluate.py` on the owner's prints decides.

### Online AI calls and the owner's false alarms (18 Nov)
- The owner's close fisheye: the base model scores fine prints 80–90 on the «bed» view (empty bed at the start already
  66–92; the front of the bed alone 7–29): the view's edges (frame rails, gantry, the calibrated outline wider than the
  plate) fool it. Rejected after measuring on 19 judged recordings: covering the toolhead/gantry (inpaint, grey, black,
  bed colour, history background: false asks 6.1 → 12.2/h), a view cut to the objects' area + 20/40 mm (worse: the
  toolhead fills the crop), a per-print relative threshold (no gain), a heavier model on the phone (same unfamiliar scene).
- **Done in 1.134.3** (the retrained model of 18 Nov was worse and not shipped, so the simulation on `models/base` stood):
  `docs/superpowers/specs/2026-11-18-online-calls-design.md` and `docs/superpowers/plans/2026-11-18-online-calls.md`:
  `BLEND_MAX` 0.6 → 0.25 (personal layer; at 0.4+ the monitor went blind), online «fine» kept 10 min instead of 6 h.
  Simulated: 2.3–3.3 false online calls/h, failures asked about in ~100 s (before 4.7/h, 312 s). Re-run the simulation
  with any new base model (it needs the owner's data, below).
- The simulation needs the owner's data again (the session's scratchpad is gone): on the Pi
  `cd ~/printer_data/klippeye && zip -r -s 25m ~/klippeye-misura.zip camera.json machine_shape.json recordings reviews`,
  uploaded in parts (30 MB limit). Bed box from the calibration then: `0,0.368,1,0.632`. `recordings/*/session.json`
  keeps the objects (`zone`), `frames.jsonl` the toolhead positions (`live`, `live2`) and motion triggers (`trig`).
- Free quotas (Nov 2026, from published pages): Groq qwen3.8-27b 1,000/day but 200k tokens/day (~60–100 calls with
  pictures); Gemini 3.8 Flash 20/day; Flash-Lite 500/day; Gemma 4 31B (same Gemini key) 14,400/day. Advised chain:
  Gemma 4 → Gemini 3.8 Flash → Groq → Claude Haiku 5.5 (paid, Console credit; Pro does not include API calls).

### Camera calibration: bed slingers (remind the owner now and then)
- 1.132.3 refuses bed slingers with the camera on the frame (`bed_moves_in_y`); a camera on the bed works.
- **Plan**: (1) option «the bed moves in Y»; (2) second set of points = a fixed detail **on the bed** (clip, corner,
  screw) tapped with the bed at several Y: `camera_model.fit_offset` (removed in 1.136.0 with the «detail» method; it is in git history, the commit before 7070fda: bring it back if this plan starts) with base `(0, -y, 0)` (the unknown offset is where
  the detail is on the bed), nozzle points at `(x, 0, z)`; (3) after calibration shift everything on the bed by the
  current Y (`frame_point`, `print_zone` outlines, bed box, part, the local model's bed view); toolhead masks at Y = 0;
  (4) a calibration page step + 9 translations; (5) tests with simulated cameras like `test_calibration_auto.py`
  (before: 3 of 8 wrong calibrations rated «good»; target: all right). Cannot be tried on the owner's printer.
  A reminder is due on 19 Nov 18:00 (Rome): a new chat schedules it itself (`send_later`), it does not carry over.

### Code audit (17 Nov, 1.133.1)
- Fixed: port-80 auth for Moonraker's WebSocket and uploads, streamed uploads (with a length, never chunked too), one
  safe write (`atomic.py`) everywhere settings or labels are written, the hidden-part threshold, `repair.sh` speed,
  dead code. Read and found sound: access, proxy, monitor loop, second look, notifier auto actions, ai_services,
  camera maths and moves, install.sh, the Android WebView bridge.
- Lesson: a JS name used only through a spread (`...NAME`) looks unused to a naive search; build and load the page
  (or run the browser tests) before calling dashboard code dead.

### AI monitor
- Audited 16–17 Nov (releases 1.132.1–1.132.5): personal view at height 0, logs path test, false alarms follow the
  calibration, embedding cache trimmed, bed slingers refused, unconfirmed stops not learned, put-off questions not
  lost, prompt for every camera, exposure shift keeps blacks.
- Known trade-off: marks outside the parts in the first minutes count as purge and are hidden for the whole print.
- Not checked yet: the purge comparison when the bed moves in Z between heating and the start (the 12% cap should
  switch it off; not simulated).

### Dashboard look
- 17 Nov: analysis and demos (phone and computer) of an optimised look in claude.ai artifacts; the owner likes the
  current style and wants it refined, not replaced. 1.133.0/1.133.1 (#171) did: type scale, radii, «Nozzle» / «Bed» on
  the heater tiles, «See the layers» and «More details» as light buttons under Pause / Cancel (one `MoreDetailsButton`).
- Tests that measure a layer or a panel must wait for its animation to end (`getAnimations()`, finite ones only: the
  progress sweep and the AI badge loop forever): the 550 ms spring made `lights_test` and `editor_test` read half-grown
  boxes in CI (1.134.0).
- CI's headless Chromium has no hyphenation dictionaries: text that fits only by hyphenating (`hyphens: auto`) passes
  locally and fails there. Check narrow tables with DejaVu Sans and `hyphens: none` (the shaper table, 1.133.1).
- CI draws text in DejaVu Sans, wider than most local fonts: a `-webkit-line-clamp: 2` name still needed 3 lines (fan names, 1.154.0) and a 6-figure grid at 1280 px was 5 px short (1.155.0). To reproduce, add an init script to `tests/ui/lib.py`'s `Page` that injects `*{font-family:"DejaVu Sans" !important;hyphens:none !important}` (it also breaks the Outfit brand-name check, ignore that one), and never clamp a name that must stay whole.
- 1 Dec, 1.159.0 (task 3): dropdowns (R2) in one component, see «Dropdowns» in section 5. Left: the native selects (AI services/models,
  camera files), the 44 px touch area only for the menu triggers.
- 1 Dec, 1.158.0 (task 2 of the plan `docs/superpowers/plans/2026-12-01-look-and-notes.md`): concentric radii and their test, uppercase
  labels gone, about 100 hand-written colours of the CSS moved onto tokens (new `--oui-white`, `--oui-black`, `*-rgb`, `--oui-blue`, …).
  Left: about 95 one-off colours in the CSS (odd rgba tints, gradients; the editor's syntax colours and `90-looks.css` previews stay on
  purpose) and the hand-written colours in the JS (`frontend/src/app`), not touched.
- 1.163.0 (task 7, approved by the owner on 1 Dec): `AiStrip` under the camera (`app/55-ai-monitor.js`,
  card id `ai`; states off / blind / paused / waiting / watching from `/api/print/detector/status`, levels from `/api/local_model`; a tap
  opens the AI panel, there is no AI card on the System page), `PrintBigFigures` (Ends at, Time left; the speed / flow row lost «Ends at»,
  the Remaining figure is gone, the computer's card has four small figures), heaters folded while printing (`Card` `foldState`, `CardHeader`
  `summary`; the saved fold is untouched). Test `tests/ui/home_task7_test.py`.

### Home by moment and motion (17 Nov, 1.134.0)
- The owner keeps the current look; wanted Home to change with the moment (shown only when useful) and macOS-like
  motion. Approved moment table (demo): idle = next in queue, heat for a material, movement, recent files; heating =
  big temperatures, time left, cancel; printing = camera, print card, Z-offset, speed/flow, light; paused = resume,
  filament change, park, temperatures; finished = «how did it go», reprint / next, cool down; alarm = the monitor's
  picture, pause / it's fine.
- 1.134.0 did it with the cards Home already has. 1.163.0 added the cards of the moment (`app/45b-home-cards.js`, `HOME_ONLY` in
  `app/99-main.js`): `next` (queue + 3 newest files, idle), `filament` (load / unload / park behind a confirmation, pause, only with the
  printer's functions), `speed` (speed and flow, printing); on the computer `DesktopDevicePage` follows the moment and puts the cards it sets
  aside at the end of the side column (`desk-aside`). Not done yet: the «finished» moment (Klipper keeps `complete` for hours, so hiding cards
  there would hide them until the next print).

### Camera change (23 Nov)
- The owner's old camera stopped working: he is mounting a new one (other quality, maybe other position) and will
  calibrate it with the 6 blobs. The old camera's recordings stay as the training and measuring data (sections 3 and 6).
- **The new camera is the independent test**, as if it were another user's camera: its recordings are **never trained
  on**, only used to measure the base model and the monitor (`ml/evaluate.py`, `scripts/replay.py`). The old
  measurements (bed box `0,0.368,1,0.632`, thresholds, kept-out prints) are valid for the old camera only.
- **30 Nov: first measurement of the new camera** (5 judged prints of 24 Nov, 1.6 h, 2 failed; the data is the owner's, never
  committed). The motion layer gives **20 to 100 false alarms/h** (by cooldown). With this wide front fisheye the watched volume
  (bed up to the nozzle + `WATCH_ABOVE_MM` 40) projects over the rear rail, the light strip and the frame, where 1 to 2 px of
  jitter and exposure changes move high-contrast edges: 96 to 100% of the persistent changed pixels are above the bed plane, 70 to
  97% within 3 px of a background edge. Without that noise it sees 0 of 2 failures (they fall inside the expected zone). Local
  model 20261118-2036 on the bed view: 0 to 0.7 asks/h, 0 of 2 failures at its threshold (fine prints score 0.58 to 0.95, failed
  0.74 to 0.82). The calibration overlay is correct; the stored «moved» watch state was written 30 Nov, after these prints.
  Proposals simulated by replay, **not done** (waiting for about 10 more judged prints with the new camera): `WATCH_ABOVE_MM` ~10
  with a lower score threshold (~7 false/h, 1 of 2), ignore pixels near strong background edges (~9/h, 1 of 2), or sensitivity
  45 to 60 (7 to 15/h, 1 to 2 of 2, slower).

### Full audit (24 Nov)
- Report: `docs/audits/2026-11-24-full-audit.md`, commit audited f0552fb, proofs in `docs/audits/2026-11-24-proofs/`
  (each command becomes the failing test of its fix). 22 Must, 65 Should, 80 Nice (the Nice ones not verified one by one).
  Every Must and Should was reproduced or confirmed by a verifier who did not write it; none dropped.
- Section 8 of the report: 19 fix PRs in order (dashboard actions that move or restart the printer first). The owner let
  Claude choose the order (24 Nov). **Done:** every Must and Should fixed in #189 to #211 plus #212 (a test race), released
  as v1.157.1 (30 Nov). Left from the audit: the 80 «Nice» findings not gone through one by one, the hostile frame inside
  the app's page (PR 15), the replay's motion rest and the loop's state as a pure function (PR 11 notes).
- Two questions for the owner in the report: whether the automatic pause should wait for the online second look (answered
  24 Nov: only the local model's own verdict is limited, see section 2) and whether the old app's key `android/chiave/vzbot.p12`
  can go (answered 24 Nov: yes; the file and its references are removed in PR 15, the old GitHub secret is deleted on GitHub).
- Fixes: plan `docs/superpowers/plans/2026-11-24-audit-fixes.md`, one PR per task. **All of them (#189 to #211) are merged (30 Nov).** PR 1 (dashboard actions, 1.138.0, test
  `tests/ui/dashboard_actions_test.py`) open as #189, branch `fix-dashboard-actions`.
  PR 2 (calibration: no moves during a print, right Z guess, 1.139.0, test in `tests/backend/test_calibration_auto.py`) open as #190,
  branch `fix-calibration-print-moves`, built on #189 (merge it first).
  PR 3 (scheduled prints: a late print is missed, 1.140.0, test in `tests/backend/test_print_schedule.py`) open as #191,
  branch `fix-scheduled-late`, built on #190 (merge #189, #190, then it).
  PR 4 (notifier: queue prints, announced automatic pauses, local-only pauses by the owner's rule, 1.141.0, tests in
  `tests/notifier/test_watcher.py`) open as #192, branch `fix-notifier-queue`, built on #191 (merge #189, #190, #191, then it).
  PR 5 (install and repair scripts, 1.142.0) open as #193, branch `fix-install-scripts`, built on #192.
  PR 6 (printer macros file: a macro of the person's own is never wrapped, a linked printer.cfg stays a link, 1.143.0, tests
  in `tests/backend/test_backend.py`) open as #194, branch `fix-macros-file`, built on #193 (merge #189 to #193 first, in order).
  PR 7 (false-alarm memory and personal layer files: damaged npz never stops the backend, one atomic file, refresh outside the
  lock, recordings of a split print labelled, 1.144.0, tests in `tests/backend/test_personal_layer.py` and `test_backend.py`) open as
  #195, branch `fix-personal-files`, built on #194 (merge #189 to #194 first, in order).
  PR 8 (dashboard settings sync: a save puts only its own changes on top of the Raspberry's copy, 1.145.0, test
  `tests/ui/settings_sync_test.py`) open as #196, branch `fix-settings-sync`, built on #195 (merge #189 to #195 first, in order).
  PR 9 (config editor never overwrites newer text, 1.146.0) open as #197, branch `fix-config-editor`, built on #196.
  PR 10 (access and network: password survives a failed read, port 80 checks the real request and the camera, no webcam self-loop,
  quoted file names, throttle, HTTPS relay one request per connection, slicer test, logout race, 1.147.0, tests in
  `tests/backend/test_access_network.py`) open as #198, branch `fix-access-network`, built on #197 (merge #189 to #197 first, in order).
  After it merges, people on port 80 run `klippeye web main` to get the new nginx file (findings 9 and 43 need it).
  PR 11 (monitor loop: no crash without a model, photos read with a size and time limit, the status says «no picture from the
  camera» / «Moonraker does not answer», the global-change streak follows the background, the replay leaves the purge out,
  1.148.0, tests in `tests/backend/test_monitor_loop.py`) open as #199, branch `fix-monitor-loop`, built on #198 (merge #196 to #198
  first, in order). Done in 1.157.0 (#210): a push message when the monitor is blind. Done in 1.157.1 (#211, branch `monitor-structure`, built on #210): structure
  proposal 1 in the small form that keeps behaviour exactly (`monitor_core.prepare_check` joins the toolhead mask and the
  purge marks for the loop and the replay; `monitor_core.ask_rule` is the «asks by itself» rule for `_local_look` and
  `ml/evaluate.py`; replay and evaluate outputs identical before and after on a synthetic recording and 200 random series)
  and proposal 6 (dead code: `load_ai_config`, `shaper_pulses`, `/api/macros/run`, `/api/camera/calibration/template/<kind>`).
  Not done from them: the replay still has no `ml/evaluate.py` motion rest and the loop's state (cooldown, false-alarm
  memory) is not a pure function, because changing them changes the numbers of section 6; the `method` parameter of the
  calibration options (a test pins its 400 for «detail»); the notifier's own `__version__` «1.7» (a test pins it, it is
  the notifier's protocol number); unnamed «unused parameters» and payload keys.
  PR 12 (online AI chain: any failure of one question is a service that did not answer, an unreadable answer tries the backup,
  the action is read from the first word, one analysis at a time, AI keys saved under one lock, 1.149.0, tests «1.149.0: …» in
  `tests/backend/test_backend.py`) open as #200, branch `fix-online-ai`, built on #199 (merge #197 to #199 first, in order).
  PR 13 (training chain: kept-out prints skipped by `ml/datasets.py` from `models/base/kept-out.txt`, a print recorded and answered
  counts once, licence allow-list, a cut download fetched again, `evaluate.py --trained`, 1.150.0, tests «1.150.0: …» in
  `ml/tests/test_tools.py`) open as #201, branch `fix-training-chain`, built on #200 (merge #198 to #200 first, in order).
  PR 15 (Android app 1.9.0: the bridge answers only the dashboard's origin, a pinned certificate means https only, the signing
  password only on its workflow steps, actions pinned, `vzbot.p12` removed, 1.151.0, tests «1.151.0: …» in `tests/app/app_ci_test.py`
  and `AddressesTest`) open as #202, branch `fix-android`, built on #201 (merge #198 to #201 first, in order). Not done: a hostile
  frame inside the dashboard's page (needs `addWebMessageListener`); the signing key is still public, encrypted, and moving it into
  a secret waits for the owner (`android/README.md`, «Signing»).
  PR 16 (MQTT says offline when Klipper is down, one MQTT client id per machine, a wrong sure / doubt pair in `monitor.json`
  put right, 1.152.0, tests in `tests/backend/test_backend.py`) open as #203, branch `fix-mqtt-settings`, built on #202 (merge #198 to #202 first, in order).
  PR 17 (dashboard small fixes: back and Escape close a ConfirmDialog, components list read again when Klipper is back, whole-word
  light names and pca outputs, «Clear console» off the phone's clock, print metadata read again at a new print, camera photo
  watchdog, a late update answer not shown as failed, G-code viewer memo, «no app published» by a flag, 1.153.0, test
  `tests/ui/small_fixes_test.py`) open as #204, branch `fix-dashboard-small`, built on #203 (merge #199 to #203 first, in order).
  Not done from its list: the hand-made dialogs without a back handler (finding 54, second half).
  PR 18 (look: the tab bar and page titles translated, a 44 px touch area for the fold arrow, fan − / +, header buttons, AI badge, «?»
  buttons and file menu, the brand name whole at 360 to 389 px, fan names on two lines, the strip and the last temperatures when the
  Raspberry or Moonraker does not answer, 1.154.0, test `tests/ui/look_small_test.py`) open as #205, branch `fix-look-small`, built on #204
  (merge #199 to #204 first, in order). Not checked: the real Pi's timing (finding 78 was PARTLY confirmed; the fix reacts to the backend's
  error answer and to a failed read, tested on the mock only), the header's «Ready» pill on the computer while the Pi is down, and the
  pictures on the owner's phone (the audit's list of 10). The hit areas are tested with elementFromPoint, not with a thumb.
  PR 19 (tests and CI: the End-to-end workflow is a job of Tests so a release waits for it and `e2e.yml` is gone, `tests/ui/run_all.sh`
  runs every `*_test.py` (five were left out, about 4 more minutes), seven checks that could not fail made real and three removed, a
  skipped check is a failure when `GITHUB_ACTIONS` is set, 1.155.0, test in `tests/app/release_test.py`) open as #206, branch `fix-tests-ci`,
  built on #205 (merge #199 to #205 first, in order). Not checked: the workflow change and the new skip guards on GitHub itself (read
  against the last green runs: nginx, sudo, kotlinc and cryptography are there on `ubuntu-24.04`; the `e2e` job is the old file's steps
  unchanged). The «Nice» test findings not looked at one by one: only the ones the audit named, plus the constant `True` checks found by grep.
  PR 20 (Pause, Resume and Cancel wait up to 5 minutes, no raw error, 1.155.1) open as #207, branch `fix-print-actions-slow`, built on #206.
  PR 14 (calibration fit: a weak prior `PRIOR_PX` 350 on the lens terms, a guard against a lens curve that folds before the picture's far
  corner, a delta starts with no gantry bar, a bed corner / correction / camera check describes the false alarms again, the camera watch
  says «unknown» when fewer than half of the matches share the movement, 1.156.0, tests «1.156.0: …» in `tests/backend/test_calibration_auto.py`,
  `test_bed_and_shift.py`, `test_backend.py`) open as #208, branch `fix-calibration-prior`, built on #207 (merge #201 to #207 first, in order).
  Measured 30 Nov: simulated fisheyes, 1 px of tap noise, worst bed error (median) 400 to 4,000 px before, 4 to 11 px after; tap RMS +0.15 px.
  The new camera's 12 taps (rms 2.77 px, fisheye 1920x1080): with the prior 2.82 px, still «good», the bed corners move 0 to 42 px (the ones at the
  picture's edge; centre ones 0 to 1 px). Not checked: the overlay on the owner's printer. The fold guard adds nothing once the prior is in (0 fits
  refused in the synthetic runs; without the prior it refuses about half and the rest stay wrong). The stored «moved» look of the new camera
  (shift 240 px, 135 degrees, 25 of 63 matches, none still) was never applied as a correction (`small()` needs 48 px and 3 degrees) but switched
  `usable()` off; with the new rule it would be «unknown». Whether the camera really moved cannot be told without its reference picture.
  PR 21 (finding 54, second half: the phone's back button and Escape close every hand-made dialog and sheet; `useBackHandler` added to the
  power, file action, config action / name / move, temperature, position, bed screws, macro picker, macro parameter, update, print
  confirmation, photo viewer and editor layers, and one capture-phase Escape listener in `app/15a-back.js` runs the same handlers
  (it leaves alone an open `.oui-menu`, `.console-suggest` and the code editor), 1.156.1, test `tests/ui/dialogs_back_test.py`) open
  as #209, branch `fix-dialogs-back`, built on #208 (merge #201 to #208 first, in order). Not checked: a real phone's back button
  (`window.klippeyeBack` called from the page), and layers opened only from rare states (the update dialog, the config name sheet).

### Owner's notes of 23 Nov (to do, in this order)
1. Release 1.135.1 (#184): plainer texts, guide, no benchmark of other models. Done when merged.
2. Calibration: take out the automatic «detail» method (the owner uses the 6 blobs); bed corners as dots to drag by
   hand; check how an adaptive mesh sizes the watched area; whether the monitor should watch the whole rectangle
   when there is no calibration (measure before changing).
   Status: detail removed and bed corners draggable in 1.136.0. Adaptive per-print view: the motion monitor already
   follows the objects, and the model crop was measured worse on 18 Nov; re-measure with the new camera. The
   no-calibration rectangle: measured 1 Dec on the new camera only (5 prints, 2 failed, 1.6 h): the whole rectangle and the
   outer band differ by a few percent (34.0 against 35.3 false/h as recorded; the masks matter far more, 4.7/h with them),
   no clear gain, `border` stays 25, no code change (`docs/superpowers/specs/2026-12-01-no-calibration-rectangle.md`). To re-run
   on the old camera's 38 prints when the owner's PC is on (`klippeye-misura.z01..zip`, `klippeye-data.zip`).
3. Install and uninstall: ask at install whether KlippEye is the main interface (port 80) or the secondary one (8085);
   a real `uninstall` command (instead of «undo install») that removes everything without manual steps.
   Status: done in 1.137.0 (#187): `--web` / `--no-web` or a question, a re-run keeps the choice; `klippeye uninstall`
   (`--yes`, `--keep-data`), backups moved to `printer_data/klippeye-backup-<date>`, links and data inside the program
   folder kept, the macros include removed without restarting Klipper (kept while another file includes it).
   Owner, 1 Dec: items 2, 4 and 5 are to be done now (tasks 8 to 10 of `docs/superpowers/plans/2026-12-01-look-and-notes.md`).
4. Later: how the learning on the Pi can give per-printer gains like the owner's prints gave the base model; other
   libraries than OpenCV (32-bit Pi, no onnxruntime).
   Status 1 Dec: studied, no code change (`docs/superpowers/specs/2026-12-01-per-printer-learning.md`). New camera, 5 prints (2 failed),
   leave one print out: personal layer, head fine-tune, Platt and a fine-only threshold give no gain (false asks already 0.7/h; the
   weak side is recall, and one failed print does not carry over to another); the head fine-tune is worse. Keep `BLEND` 0.25. Runtimes:
   only OpenCV DNN is in apt; onnxruntime has no armv7 wheel anywhere; tflite-runtime 2.14.0 (PyPI) and ncnn (piwheels) install but are
   not apt; no speed problem shown (benchmark a Pi 3 first). Next supported step: per-printer motion masks from «false» marks, after the
   about 10 new prints. To re-run on the old camera's 38 prints when the owner's PC is on (the spec says how).
   After 3: the full audit, plan in `docs/superpowers/plans/2026-11-23-full-audit.md` (the owner's request of 23 Nov:
   every line, the look of every page, structure and logic), then 4 and 5. Status 30 Nov: the audit and its fixes are
   done (v1.157.1); 4 and 5 are next, after the new camera's measurement.
5. Last: read and rewrite all the documentation for a generic user, in English and Italian, with pictures, in current
   writing rules.
   Status 1 Dec: done in 1.163.1 (branch `docs-rewrite`): README, `GUIDE`/`GUIDA`, `FEATURES`/`FUNZIONI` updated for the 1.158 to
   1.163 look and Home changes, a «what leaves the Raspberry» part (chapter 10), pictures retaken in both languages with three
   new ones (`home-idle`, `ai-strip`, `files`, in `tests/ui/docs_screenshots.py`), `tests/test_docs.py` checks links, pictures,
   anchors and the English/Italian headings.
   Part 2 (1.163.2, branch `docs-rewrite-2`): the install chapter, the AI monitor chapter (second look as a list, bold labels
   turned into headings) and the reference's AI monitor part rewritten in both languages; `API.md`, `CONTRIBUTING.md`,
   `android/README.md`, `ml/README.md`, `tests/README.md`, `frontend/README.md` read and cleaned (no owner-specific wording, no
   dashes); `frontend/NOTES-it.md` marked as history; five help texts changed in all 9 languages. No new picture was needed.
   Still to check: a native Italian reader should read `GUIDA.md`, `FUNZIONI.md` and `ml/LEGGIMI.md` for tone, and someone who
   never saw KlippEye should follow the install chapter on a real Raspberry.

### Missing features (owner's list of 1 Dec)
- Plan `docs/superpowers/plans/2026-12-01-missing-features.md`: 16 tasks (pad labels at 320 px, last hand colours, Klipper config
  warnings, Moonraker announcements, «finished» moment, tap count, web manifest, PID button, all cameras at once, power off after a
  print, more notification services, other Moonraker address / several printers, installs without apt, more languages, bed slingers,
  3D G-code). Its status table says which is next; a new chat takes the first `todo`.

### Waiting for the owner (30 Nov)
- About 10 more judged prints with the new camera (zipped from the Pi as in «Online AI calls», `klippeye-nuova.zip` in his
  Downloads; the PC has no shell for Claude, he runs `ssh`/`scp` himself) before choosing the motion-layer fix of «Camera change».
- After updating to 1.157.1: run the camera check from the calibration page (the stored «moved» watch state switches masks and
  zones off until a good look) and, on port 80, `klippeye web main` once.
- GitHub: delete the secret `VZBOT_CHIAVE_PASSWORD` once `KLIPPEYE_CHIAVE_PASSWORD` is confirmed; where to keep the app's
  signing key (`android/README.md`, «Signing»). Claude cannot touch secrets (the proxy blocks the API).
- Whether the automatic pause may act on the local model alone when the online services are used up but «Pause by itself»
  (`local_alone`) is off: today that setting still gates the «unavailable» case.
- The Logitech C920 case (claude.ai chat, Fusion 360 script `C920_M12_progetto.py`): the lens holder holes and the sensor's
  position still to measure on the real board.

### Branches left on GitHub (checked 30 Nov)
- `secure-name` (12 Nov, never a PR, not in main: a DuckDNS name with a Let's Encrypt certificate for the HTTPS relay):
  dropped by the owner on 1 Dec. He deletes the branch himself (the proxy refuses Claude's `git push --delete` and the API).
- `calibrate-without-printing`, `shaper-v2`, `visual-pass`: one commit each after their PR merged; their content is in main
  by another way (CHANGELOG has it). `model-trial`, `claude/nifty-ritchie-8f6i6g`: CLAUDE.md only, stale. `phase-2b-notifications`,
  `phase-6c-gcode-files`: old, superseded. All safe to delete when the owner wants.

### Open PRs
None besides this one. #213 to #224 were merged on 1 Dec (1.158.0 to 1.163.3: the look of the owner's videos, the new Home, the two measurements of tasks 8 and 9, the documentation, and the top bar without the switch's outline). #189–#212 are merged (v1.157.1).
