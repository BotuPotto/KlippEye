# KlippEye: notes for Claude

Read this file whole at the start of every session: a new chat has no other memory. It holds the rules, how a change is
made and where everything else is written. It stays under 200 lines: a fact about one area goes in that area's note, the
state of a topic in `docs/superpowers/STATUS.md`, what a release changed in `CHANGELOG.md`.

**At the start of a session**: check the open PRs and their CI (section 8); if the owner asks to go on with a plan, see
section 7; check whether Graphify is available (section 3). Talk to the owner in Italian.

| To know about | Read |
|---|---|
| one area, before changing it | its note in `.claude/rules/`: `ai-monitor.md`, `backend.md`, `dashboard.md`, `local-model.md`, `plans.md`, `written-twice.md`. A note loads by itself when a file of its area is opened (Read, `cat`, `head`, `sed -n`), not when you only search: open it yourself then |
| what is open, what the owner decided, what waits for the owner, what was never tried | `docs/superpowers/STATUS.md` |
| every page and setting; installing and using KlippEye; the routes | `docs/FEATURES.md`; `docs/GUIDE.md`; `docs/API.md` |
| how the repository is organised, how a release is made | `CONTRIBUTING.md` |
| the look and the engineering of the dashboard; its build and translations | `frontend/DESIGN.md`; `frontend/README.md` |
| the tests; install, updates and the simulated printer | `tests/README.md`; `tests/e2e/README.md` |
| the local model's tools; its training runbook; the app | `ml/README.md`; `ml/TRAINING-NOTES.md`; `android/README.md` |

## 1. What KlippEye is

A dashboard and AI print monitor for Klipper printers, made to run on the printer's Raspberry Pi next to Moonraker, for
**any** Klipper printer (not only the owner's). Free software, GPL-3.0, public repository `BotuPotto/KlippEye`. One
release number (`VERSION`) for the backend, the dashboard and the notifier.

| Part | Where | What the code does not say at once |
|---|---|---|
| Backend | `backend/` | Flask under waitress, port 8085. `klippeye_backend.py` is the service; the first docstring line of every other file says what it is |
| Dashboard | `frontend/src/` | `python3 frontend/build.py` (no npm, no network) builds it into `frontend/klippeye_frontend.html`, the page the Raspberry serves, committed with the sources. React 18 without JSX (`h()`). Phone layout below 1100 px, desktop layout from 1100 px |
| Notifier | `notifier/klippeye_notifier.py` | a service of its own, standard library only. Reads Moonraker, the backend and the dashboard's settings (Moonraker's database, namespace `klippeye`). The only part that pauses or cancels a print by itself |
| Android app | `android/` | a WebView on the dashboard with push notifications and its own version (`android/VERSION`). GitHub builds the APK and writes `apk/version.json`, never by hand |
| Install, update | `scripts/`, `systemd/` | installed as the normal user, never root. `repair.sh` runs at every start and puts back program files that differ from the last commit. Updates come through Moonraker's update manager (git): channel stable (tagged releases) or dev (every commit of `main`). The service must keep the name `klippeye` |
| Port 80 | `scripts/web_front.py` | optional nginx site (`klippeye web main`; `restore` gives the port back). `/websocket` and the uploads go straight to Moonraker after nginx asks KlippEye (`auth_request`): the password and the guest rules hold there too |
| Local model | `models/base/`, `ml/` | MobileNetV3-Small in ONNX, run by OpenCV DNN on the Pi; `ml/` trains and measures it on a computer |
| CI | `.github/workflows/`, `ci/` | `tests.yml` (about 20 minutes, on a pull request and again on `main` after the merge), `release.yml` (tags `vX.Y.Z` once they pass on `main`), `app.yml` (the APK) |

On a printer the program is in `~/klippeye` and the person's data in `~/printer_data/klippeye/` (`monitor.json`,
`ai.json` with the AI keys and mode 600, recordings, alerts, `personal/`, `camera.json`, …). Updates replace only the program.

## 2. The AI monitor

The core of KlippEye: read its note and the code before changing it. The person chooses who watches a print
(`LightDetector.loop` in `backend/monitor.py`). The Raspberry, the default: one check every 3 s with motion detection, masks
of toolhead, gantry and purge, local model, memory of false alarms, and the online AI when in doubt. Or the online AI: one
picture a minute, told at the first look that sees a problem and acted on only when a second look 20 s later agrees, with
the Raspberry taking over while no service can answer. The verdict goes to the alert history and to `last_analysis`, read
by the notifier and the dashboard.

What the owner decided: from the factory the monitor only notifies, and a verdict pauses or cancels only if the person
switched that on. While an online service can answer, the local model alone never pauses or cancels, it only notifies. With
the online AI off or no service able to answer, three «sure» looks of the local model are a verdict: a pause, never a
cancel. When in doubt the print goes on.

The words of the question to the online AI and the numbers around it (90% and 70%, 5 mm, 85%) were measured on judged
pictures: measure again before changing one (`ml/try_decision.py`; the results are in the note).

## 3. Rules (always)

- **No other printer UIs.** Never name, compare with or reference other printer web interfaces or companion apps
  anywhere: code, comments, commits, PRs, docs, chat with the owner. (Real names of services and repositories that
  KlippEye has to talk to, like a plugin's git address or a systemd service name, are data, not references.)
- **Languages.** Talk to the owner in Italian. Code, comments, commit messages, PR titles and bodies, logs and docs are in
  English. The Italian docs (`docs/GUIDA.md`, `docs/FUNZIONI.md`, `ml/LEGGIMI.md`) are translations of the English ones:
  change both. Every text a user sees gets all 13 dashboard languages (`frontend/src/i18n/<lang>.json`, keyed by the
  English text): `tx()` in the dashboard, `bt()` in the backend, the labels and help texts of `CONFIG_SPEC` too.
  `python3 frontend/tools/i18n.py check` must pass.
- **Skills.** `/ponytail` whenever writing code: the smallest complete change; no speculative options, layers or config;
  reuse what the codebase has; one test that fails without the change; a `shortcut:` comment for a known limit.
  `/humanizer` for every text people read (`CHANGELOG.md`, README/LEGGIMI, `docs/`, dashboard strings and help texts, PR
  bodies, PR and issue comments): plain, specific, short sentences; no inflated claims, no dashes as connectors, no
  filler, no bold labels everywhere. `/ponytail-review` and `/ponytail-audit` when the owner asks for a review or an
  audit: numbered findings in plain English, each with a concrete failing case, as Must fix, Should fix, Nice to have.
  From superpowers: `writing-plans` for a new plan, `subagent-driven-development` to run one (section 7),
  `systematic-debugging` for a failing test or CI job, `verification-before-completion` before saying something works.
- **Graphify (code graph).** When its tools are available and `BotuPotto/KlippEye` is in `list_repositories`, use them for
  the code's structure before grep or reading whole files: `graphify_find`, `graphify_callers`, `graphify_impact`
  (`include_risk=true` before a change), `graphify_tests_for`, `graphify_file_neighbors` (also the pages that call a
  route), `query_graph` (`skeleton=true` to locate cheaply). Trust an answer whose `commitSha` is `git rev-parse HEAD`;
  otherwise read the files changed since. Use plain search for literal strings, config values and translations. Of the
  documents only README.md is indexed. `recall` returns a `remember` note only after the owner's «Accept candidate».
- **Universality.** KlippEye is for every Klipper printer: no text, prompt or default may assume the owner's printer or
  camera. The base model is trained on public, varied data under licences that let it be shared, plus 10 of the owner's
  judged prints by the owner's choice; the recordings kept out for measuring are never trained on (`local-model.md`).
- **No compatibility code.** KlippEye is not distributed yet (the owner's Raspberry and phone are the only installs): no
  code, test or text is kept or added only for older releases, data or apps. Once it is distributed, a change that breaks
  an installed release needs a migration.
- **Lightness on the Pi.** The Pi runs Klipper and KlippEye must never slow it: OpenCV on at most 2 cores with one always
  free (`opencv_threads`), the services at Nice 10, no new dependency that is not in Raspberry Pi OS's apt (32-bit
  included: onnxruntime is not there).
- **Secrets.** Never ask the owner for passwords or API keys. The Roboflow key is in Colab's secrets
  (`ROBOFLOW_API_KEY`); for the Pi use an SSH key. Never commit keys: the repository is public.
- **Safety of actions.** The printer is real. Nothing that moves it, pauses it or restarts it without the owner asking.
- **Git.** Claude branches, commits, pushes and opens PRs, and may merge a PR once its CI is fully green, a stacked one
  after the one it is built on; otherwise say the merge order. No force-push: merge instead. Commit before ending a turn
  with `git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit`, the message ending with the attribution
  lines of the session's system reminder (they change with the session). Open a PR with `gh api
  repos/BotuPotto/KlippEye/pulls --input pr.json` (title, head, base `main`, body ending once with the attribution
  lines), merge it with `gh api -X PUT repos/BotuPotto/KlippEye/pulls/<n>/merge -f merge_method=merge`. GitHub then
  deletes its branch by itself.
- **CI.** Watch it after every push and fix failures yourself. A job cancelled because a newer commit replaced it is not a
  failure. For a random failure find why and make the test deterministic, do not just run it again.
- **Honesty.** Before saying something works, run it (tests, a simulation, a measurement); say what was not checked.

## 4. How a change is made

1. Branch from `origin/main`, or from the open PR it builds on (say so at the top of the PR body, with the merge order).
2. Read the area's note, the code it touches and its callers. Make the change, with one test that fails without it (see it
   fail first when cheap). Tests are plain scripts with `check(name, condition, details)`; a new check's name starts with
   the release (`"1.132.4: …"`, then `"... "` for the following ones).
3. Bump `VERSION` (patch for fixes, minor for features) and add a section at the top of `CHANGELOG.md`: what changes for
   the user and why. Notes, tests and CI alone need no release, and notes alone start no tests.
4. `python3 frontend/build.py`, and commit the page with the sources even when only the version changed: CI compares it
   with a rebuild.
5. Check locally: `ruff check .`, the tests of the area, then `bash tests/run_all.sh --no-ui` in the background
   (everything but the browser; `test_backend.py` alone takes about 10 minutes).
6. If a page shown in the guides changed, take its pictures again (`tests/ui/docs_screenshots.py`).
7. Push, open the PR (what and why, how it was measured, the tests), watch CI until green, merge.
8. In the same PR bring the notes up to date: `docs/superpowers/STATUS.md` for the state of a topic, the area's note for a
   fact that changed, this file only for a rule or the way of working.

| A change in | Tests of the area (`python3 …`) |
|---|---|
| the AI monitor, masks, recordings | `tests/backend/`: `test_settings_detector.py`, `test_monitor_ai.py`, `test_monitor_loop.py`, `test_recorder_masks.py`, `test_status_texts.py` |
| the local model, what the person taught it | `tests/backend/`: `test_local_model.py`, `test_personal_layer.py`; `ml/tests/test_tools.py`, `ml/tests/smoke_train.py` (needs torch) |
| the online AI services, the question they get | `tests/backend/`: `test_ai_services.py`, `test_monitor_ai.py`; `ml/tests/test_tools.py` for `ml/try_decision.py` |
| the camera and its calibration | `tests/backend/`: `test_calibration_auto.py`, `test_bed_and_shift.py`, `test_recorder_masks.py`; `tests/ui/camcal_test.py` |
| access, guests, HTTPS, port 80 | `tests/backend/`: `test_app_access.py`, `test_access_network.py`; `tests/ui/access_test.py` |
| macros, lights, MQTT, shaper, files, other routes | `tests/backend/`: `test_services.py` and the module's own (`test_macro_catalog.py`, `test_print_schedule.py`, …); `tests/test_mock_routes.py` |
| notifications | `tests/notifier/`: `test_watcher.py`, `test_services.py` |
| the dashboard | `tests/`: `test_colours.py`, `test_look.py`, `test_layers.py`; the page's `tests/ui/*_test.py` (`dashboard.md` says how to run one) |
| `scripts/`, `systemd/`, updates, the app | `tests/e2e/e2e_test.py -k <scenario>`; `tests/app/app_ci_test.py` |
| documents and notes | `tests/test_docs.py` |

The fakes of the tests do not answer everything as Klipper and Moonraker do, and the worst findings of the last audit came
from there. Try what talks to them on the real ones too: `python3 tests/e2e/simprinter.py start` runs both, on a
simulated board, with this checkout's KlippEye (`tests/e2e/README.md`).

## 5. The dashboard

Read `frontend/DESIGN.md` before any change. The three rules a change breaks most often:

1. Tokens only: never write a colour, radius, size or duration by hand; use the `--oui-*` variables and the `oui-*`
   components (a new class needs a rule in `frontend/src/css/`).
2. All 13 languages for every text, through `tx()` (section 3).
3. Every layer (dialog, sheet, menu) is a `Layer` (`app/20-ui-primitives.js`: role, focus, Escape, backdrop; a
   `ConfirmDialog` is one), shown through `Presence`, with an enter and a `[data-presence="leaving"]` rule in
   `css/22-motion.css`. The exceptions are listed in `frontend/DESIGN.md`.

## 6. The owner's setup

- The printer is a VzBot (CoreXY, the bed moves in Z) with a fisheye camera on the frame, calibrated with the 6 blobs of
  filament. The Raspberry has 32-bit Raspberry Pi OS Bookworm (Python 3.11, OpenCV 4.6); the dashboard is at
  `http://raspberrypi.local:8085`. The recordings, and measuring a model on them: `.claude/rules/local-model.md`.
- The owner's Windows PC can be attached to a cloud session: with «Let cloud sessions use this computer» on (Claude app,
  Settings > Code > Remote Control), `list_computer_folders` and `request_computer_folder` attach its Downloads folder. It
  has Windows PowerShell 5.1, no git and no `gh`, and the owner approves every command. One with a `(`, a letter outside
  ASCII or words like `using` and `class` can be refused before the owner sees it: write plain pipelines.
- The built-in browser of the Claude app runs on that PC too: it drives Colab and can open the Pi's dashboard, with the
  owner's approval for each site. The owner's own Chrome gives a cloud session no tools: for work there the owner starts
  the session in the Claude app with «Runs on: Local», or asks in the extension's side panel.
- What GitHub refuses to the container (deleting a branch, secrets, the repository's settings) goes through that PC: `gh`'s
  zip from its releases in a new folder in Downloads, checked against its checksums, `GH_CONFIG_DIR` inside that folder,
  `gh auth login --web --clipboard` in a window of its own (the owner types the code on GitHub's page), and at the end
  `gh auth logout` and the folder deleted. Try a command that deletes on a pretend `gh` here first.
- Cloud sessions run in the personal environment «KlippEye»; its setup script installs OpenCV, Flask, Pillow and the
  `playwright` that matches the Chromium in `/opt/pw-browsers`.

## 7. Running a plan

The owner wants plans run with subagents, one task at a time, each with its own release and PR. The steps are in
`.claude/rules/plans.md`; the plans are in `docs/superpowers/plans/`. Optional tasks (`O1`, `O2`, …) start only when the
owner asks for that task by name. Stop and ask only for what the plan marks, or for an action on the real printer.

## 8. Where things stand

`docs/superpowers/STATUS.md`. For the open PRs: `gh api "repos/BotuPotto/KlippEye/pulls?state=open" --jq
'.[]|"\(.number) \(.head.ref) \(.title)"'`; a stacked PR says «Built on #N» on its first line.
