# Full audit of 17 Dec: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix what the full audit of 17 Dec found: the monitor's silent failures, the guest holes, the camera behind the
password, the notifier and install traps, the dashboard bugs, load and dialogs, the app's bridge, the training-data
guard, CI and dead code.

**Architecture:** One task = one branch from `origin/main`, one patch release, one PR (CLAUDE.md sections 4 and 7). The
monitor comes first (it can miss a failure or cancel a good print), then access, then the rest by risk. Pure refactors
come last and change no behaviour.

**Tech Stack:** Flask backend (`backend/`), standard-library notifier, bash install scripts, React-without-JSX dashboard
(`frontend/src/`), Kotlin app (`android/`), Python training tools (`ml/`), GitHub Actions.

**Spec:** `docs/audits/2026-12-17-full-audit.md` (finding numbers below are its numbers; read each finding there before
its task).

| Task | What | Findings | Status |
|---|---|---|---|
| 1. Monitor verdicts: AI unreachable, unconfirmed CANCEL, confidence rules | backend + notifier | 1, 7, 10, 11, 57 | done (1.198.9, branch claude/bold-maxwell-gwsyiq) |
| 2. Monitor between prints: counters, the rest after an alarm, recordings, the put-off question, the Home strip | backend + dashboard | 8, 9, 12, 13, 14, 66, 67 | done (1.198.10, branch claude/bold-maxwell-gwsyiq) |
| 3. Access: the camera behind the password, guests, body size, threads, locks | backend | 2, 3, 6, 15, 16, 19, 47, 48, 49, 51 | done (1.198.11, branch claude/bold-maxwell-gwsyiq) |
| 4. Web front and small backend limits | `scripts/web_front.py`, backend | 17, 18, 50, 52, 53, 54, 55 | done (1.198.12, branch claude/bold-maxwell-gwsyiq) |
| 5. Notifier and install | notifier, `scripts/` | 20, 21, 22, 56, 58, 59, 60, 64 | done (1.198.13, branch claude/bold-maxwell-gwsyiq) |
| 6. Dashboard bugs | dashboard | 5, 29, 33, 35, 36, part of 70 (end time, log race) | done (1.198.14, branch claude/bold-maxwell-gwsyiq) |
| 7. Dashboard load | dashboard (+ `/api/printer`) | 30, 31, 34, 45 | done (1.198.15, branch claude/bold-maxwell-gwsyiq) |
| 8. Dialogs: one `Layer`, focus, roles, z-index tokens | dashboard | 32, part of 70 (z-index, versions dialog) | done (1.198.16, branch claude/bold-maxwell-gwsyiq) |
| 9. The look: desktop duplicates, file grid, motion, touch, colours | dashboard | 37, 38, rest of 70 | done (1.198.17, branch claude/bold-maxwell-gwsyiq) |
| 10. Android app 1.10.4: bridge secret everywhere, renderer, background | app + dashboard | 24, 25, 26, 68 | done (1.198.18, branch claude/bold-maxwell-gwsyiq) |
| 11. Training data guard | `ml/` | 4, 27, 28, 69 | done (1.198.19, branch claude/bold-maxwell-gwsyiq) |
| 12. CI and tests | `.github/`, `tests/` | 23, 39, 40, 41, 61, 62, 63, 65 | done (1.198.20, branch claude/bold-maxwell-gwsyiq) |
| 13. Dead code and duplicates | backend, notifier, dashboard | 42, 44, 46 | done (1.198.21, branch claude/bold-maxwell-gwsyiq) |
| Final review of the whole branch | all | 13 findings (internal token past nginx, `/api/gcode`, rule pairs, rest after an alarm, reloads, status line, docs, kept-out guard, GET body) | done (1.198.22, branch tf) |
| O1. Split `klippeye_backend.py` (optional, only when the owner names it) | backend | 43 | done (1.198.23, branch claude/bold-maxwell-gwsyiq) |

Owner actions (not tasks): delete the branch `paste-failures` (with the other stale branches of CLAUDE.md section 8);
say whether the model 20261118-2036 may have seen the kept-out prints (finding 4: if unsure, the next retraining is the
answer); the signing key and the size of the Pi's clone (the audit's «owner's call» list).

## Global Constraints

- Read CLAUDE.md sections 3 and 4 and `frontend/DESIGN.md` first: /ponytail for code, /humanizer for texts, 13 languages
  for any user-facing text (`tx()`, `bt()`, `CONFIG_SPEC`), the design system's tokens and `Presence`, section 4's steps.
- Each task: the next patch release in `VERSION` (task 1 is 1.198.9, then one up per task), a section at the top of
  `CHANGELOG.md` from the user's point of view, `python3 frontend/build.py` and the page committed, the task's row set to
  `done (<version>, branch <name>)` in its own commit.
- Tests are plain scripts with `check(name, condition, details)`; new names start with the release (`"1.198.9: …"`).
  Each fix gets one test that fails without it; run it red first when cheap.
- No compatibility code: nothing is kept only for older releases or data (only the owner's Pi is installed).
- Nothing that moves, pauses or restarts the real printer. The Pi stays light: no new polling, no new dependency outside
  Raspberry Pi OS's apt (32-bit included).
- Rules written twice change on both sides (CLAUDE.md section 1), and the monitor's status lines keep
  `DETECTOR_STATUS_TEXTS` in step (`tests/backend/test_status_texts.py`).
- Changes to `scripts/` or `systemd/` run `tests/e2e/`; dashboard changes run the UI tests of the area
  (`PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers`); Android: `cd android && ./gradlew --no-daemon testDebugUnitTest` when a
  JDK is there, otherwise say so (CI's job runs it).
- Never name or compare with other printer UIs or apps.

## Review Focus

- The internet goes down in the middle of a print with the online AI on (task 1): three sure looks must give a local
  verdict marked «unavailable»; when the connection is back, the next question goes online again.
- A print queued right after an automatic cancel (task 2): the new print starts clean (no old badge, purge, warm-up or
  recording) even inside the rest.
- The password on, port 80 on, the camera through nginx (task 3): the monitor, calibration and the notifier's photo get
  pictures; a browser without the cookie still gets 401 on `/webcam/`.
- A guest with crafted query strings (task 3): repeated keys, `key:str` forms and `configfile` are refused; the guest
  dashboard (files to print, history, camera, temperatures) still works.
- A dirty config editor and every reload path (task 6): pull-to-refresh, Klipper back after a restart, an update that
  ends: the edits are never thrown away without the editor's own question.

---

### Task 1: Monitor verdicts

**Files:** `backend/klippeye_backend.py` (`_ask_ai_once`, the second look in `_analyse_with_ai`), `backend/ai_verdict.py`
(`confirm_stop`, `apply_min_confidence`), `notifier/klippeye_notifier.py` (`_level`, the confidence filter);
tests in `tests/backend/test_ai_services.py` (or the area's `test_*.py`) and `tests/notifier/test_watcher.py`.

**Interfaces:**
- Produces: `last_analysis["min_confidence"]` (int, the setting in force when the verdict was made), read by the notifier.

- [ ] **Step 1: failing tests.** (a) A chain whose only service refuses the connection, then three «sure» looks: the
  verdict is a local PAUSE with `local_reason == "unavailable"`; the same with a 401 answer. (b) `confirm_stop(first,
  None)` with a CANCEL returns PAUSE, `confirmed` None. (c) `apply_min_confidence` with a minimum set and no defects
  returns CONTINUE. (d) Notifier: defects `[spaghetti 30 % detected, empty_bed 90 % detected]`, empty bed filtered out,
  `min_confidence` 50: no automatic action. (e) Notifier: action `"CONTINUE (do not cancel)"` is level 0.
- [ ] **Step 2:** on status 0, 401 or 403 in `_ask_ai_once`, set `self.ai_quota[quota_key] = time.time() +
  AI_QUOTA_PAUSE_S` as the 429 path does.
- [ ] **Step 3:** second look not made (paused, query failed, no picture): CANCEL becomes PAUSE; «paused» records the
  alert and returns like the «ended» branch.
- [ ] **Step 4:** no defects and a minimum set: CONTINUE; correct the help text if it says otherwise.
- [ ] **Step 5:** write `min_confidence` into `last_analysis`; the notifier counts a defect only when `detected` and
  `confidence >= min_confidence`; the action level comes from the first word as in `normalize_action`.
- [ ] **Step 6:** tests pass; `python3 tests/backend/test_backend.py` in the background; release, changelog, build, commit.

### Task 2: Monitor between prints

**Files:** `backend/klippeye_backend.py` (`_follow_print`, `loop`'s cooldown branch, the put-off question,
`_local_verdict`), `backend/monitor_core.py` (`FrameJudge`), `backend/recorder.py`, `backend/labelled_prints.py`,
`backend/ai_precision.py`, `backend/camera_calibration.py` (`maybe_check`), `frontend/src/app/55-ai-monitor.js`
(AiStrip); tests in the backend area and `tests/ui/monitor_card_test.py`.

**Interfaces:**
- Produces: `recorder.note_ask(now: float) -> None`; `/api/print/detector/status` gains `local_doubt` and `local_sure`.

- [ ] **Step 1: failing tests.** (a) After a print that ends with `sure_run == 2`, a new print's first «sure» look does not
  propose a pause; `trigger_count` is 0. (b) A new filename inside the cooldown clears `last_analysis`, the purge and
  `print_real_at`, and starts a new recording. (c) A `local_sure` question with no motion trigger links its alert to the
  frame of the question. (d) A question put off 6 s keeps the local score in the prompt. (e) `prints_of` does not open
  `frames.jsonl` of an unlabelled recording. (f) The precision table skips `local_alone`. (g) `maybe_check` returns True
  only when the watch state or `shift_fix` changed.
- [ ] **Step 2:** `_follow_print`: also pop `sure_run`, `doubt_run`, `next`; `trigger_count = 0`.
- [ ] **Step 3:** read print_stats and call `_follow_print`, `recorder.observe`, `reviews.observe` before the cooldown
  branch; a new filename or a drop of `total_duration` is a new print.
- [ ] **Step 4:** `recorder.note_ask` for every question and local verdict (leave `live_triggers` alone); keep the
  original `local` dict with `ask_waiting`.
- [ ] **Step 5:** labelled-only reads in `prints_of`; the two levels in the detector status; AiStrip stops polling
  `/api/local_model` (check `traffic_test.py` still passes).
- [ ] **Step 6:** precision skips `local_alone`; `maybe_check` change test; release, changelog, build, commit.

### Task 3: Access

**Files:** `backend/klippeye_backend.py` (`fetch_picture`, `webcam_proxy`, `api_print_snapshot`, `_access_guard`,
`ACCESS_TEXT`, `/api/auth/status`, the APK route, `access_*` routes, `/api/logs/analyze`), `backend/access.py`
(`guest_may`), `backend/notify_channels.py`, `backend/texts.py`, `docs/API.md`, `SECURITY.md`; tests in
`tests/backend/` (access area) and `tests/ui/access_test.py`.

**Interfaces:**
- Produces: `guest_may(method, path, args, raw_query="")` (the raw query string, to see repeated and typed keys); a
  helper `local_headers(url) -> dict` that returns the internal header only for URLs under `_camera_origin()`.

- [ ] **Step 1: failing tests.** (a) `fetch_picture("http://127.0.0.1/webcam/?action=snapshot")` sends `X-KlippEye-Token`;
  `http://10.0.0.5/x` does not. (b) Guest: `/api/camera/snapshot?url=…` refused, without `url` allowed;
  `/server/files/list?root=gcodes&root:str=config`, `?root=gcodes&root=config`, `/printer/objects/query?configfile`
  refused; `/printer/objects/query?extruder` allowed. (c) A 9 MB JSON to `/api/auth/login` gets 413 before any parsing;
  an upload to `/server/files/upload` is not limited. (d) `/api/auth/status` without login has no `allowed_hosts`.
  (e) GET `/api/logs/analyze` is refused. (f) The login page in nl, cs, ja, tr is translated.
- [ ] **Step 2:** `local_headers` on the three camera requests (finding 2).
- [ ] **Step 3:** `guest_may` (findings 3, 15).
- [ ] **Step 4:** the 8 MB limit in `_access_guard` with the upload exceptions (finding 6).
- [ ] **Step 5:** `api_print_snapshot` through `fetch_picture`; a semaphore of 4 on streamed camera answers (503 when
  full); the APK lock `acquire(timeout=0)` → 503 (finding 16). `dict(detector.stats)` (51).
- [ ] **Step 6:** `ACCESS_TEXT` replaced by `bt()` texts (19); the lock held over load → change → save for `access.json`
  and `notifier.json` (48); `allowed_hosts`/`network_checks` only for an admin (49); POST only for the two analyze
  routes (47), the dashboard already uses POST.
- [ ] **Step 7:** `docs/API.md` and `SECURITY.md` (+ their Italian pages if any) say what changed; release, commit.

### Task 4: Web front and small limits

**Files:** `scripts/web_front.py`, `backend/moonraker_live.py`, `backend/printer_macros.py`,
`backend/config_versions.py`, `backend/klippeye_backend.py` (`_mqtt_print_action`), `backend/mqtt_client.py`,
`backend/personal_layer.py`; tests in `tests/backend/` and `tests/e2e/`.

- [ ] **Step 1: failing tests.** (a) `web_front.py main` with the moved site second copies the new plugin location.
  (b) The generated site has `auth_request` at server level and `auth_request off;` in `location /` and the auth
  location; an included block is covered. (c) `live.want` drops names Klipper did not return. (d) A KlippEye macro with
  a helper section can be saved again after a restart. (e) `config_versions` refuses a path that is not an existing
  config file. (f) `read_packet` refuses a packet over 64 KB. (g) `import_zip` refuses an oversized `labels.json`.
- [ ] **Step 2:** rename the inner `moved` list; server-level `auth_request` and delete the per-block insertion.
- [ ] **Step 3:** the other fixes, one each; the MQTT print action waits `PRINT_ACTION_WAIT`.
- [ ] **Step 4:** `tests/e2e/` for the web front; release, changelog, commit.

### Task 5: Notifier and install

**Files:** `notifier/klippeye_notifier.py`, `scripts/install.sh`, `scripts/repair.sh`, `scripts/klippeye`; tests in
`tests/notifier/test_watcher.py`, `tests/e2e/`.

- [ ] **Step 1: failing tests.** (a) `main` with `{"ntfy": {` in `notifier.json` keeps running with the defaults and logs
  the error. (b) `act` raising `http.client.IncompleteRead` sends the «failed» notice. (c) A cancel that times out is not
  sent a second time while the state still says printing. (d) The first verdict after a start, PAUSE, 20 s old, is
  notified and not acted on. (e) e2e: a re-run of `install.sh` whose backend answers late keeps both units.
- [ ] **Step 2:** fix each (findings 20, 22, 56, 58); `install.sh`: remove units only when `FIRST_INSTALL=1`, wait 90 s
  (21); `pacman -S --needed` (59); `repair.sh` judges the lock by its age (64).
- [ ] **Step 3 (60):** find how Moonraker leaves a stable-channel checkout (branch or detached tag) in its source; on
  stable, `klippeye update` resets to the latest `v*` tag; on dev, as today.
- [ ] **Step 4:** e2e and notifier tests; release, changelog, commit.

### Task 6: Dashboard bugs

**Files:** `frontend/src/app/15-live.js`, `34-page-behaviors.js`, `30-klipper-state.js`, `56-system.js`,
`45-print-progress.js`, `47-files.js`, `48b-queue.js`, `49-file-actions.js`, `71-desktop-pages.js`, `48c-spoolman.js`,
`51-config-editor.js`, `54-logs.js`, `44-movement.js`, `58-bed-mesh.js`, `57a-endstops.js`, `44b-z-offset.js`,
`70-desktop-shell.js`, `46-console.js`, `frontend/tools/i18n.py`, `src/i18n/*.json`; tests in `tests/ui/`.

**Interfaces:**
- Produces: `reloadPage()` in `15-live.js` (no reload while `pageHolds.size`); `thumbnailUrl(filename, meta)` in
  `45-print-progress.js`, replacing `largestThumbnailUrl`.

- [ ] **Step 1: failing UI tests.** (a) A dirty editor, then a pull past the threshold: no reload, the text stays.
  (b) A file `parts/cube #2.gcode` shows its thumbnail on Files, Home, the queue and the desktop detail. (c) A Spoolman
  spool with `remaining_weight: null` shows no «0 g» and no warning. (d) Restart from the editor during a print opens the
  dashboard's confirm, not the browser's. (e) Two quick taps on two logs open the second one. (f) `i18n.py check -v`
  fails on a new visible literal outside its allow-list.
- [ ] **Step 2:** `reloadPage()` at the five reload sites; no pull while a swipe layer is open (finding 5).
- [ ] **Step 3:** `thumbnailUrl` at the six sites (29); Spoolman null (33); `ConfirmDialog` and a toast for the two
  native dialogs (35); the log race (70).
- [ ] **Step 4:** `tx()` for the texts of finding 36 (ask nothing: keep «Home» and Klipper's tool names English, add
  them to the allow-list); the end time with `toLocaleTimeString`/`toLocaleDateString(LOCALE)` as in `48d-schedule.js`.
- [ ] **Step 5:** `i18n.py check` passes; area UI tests; release, changelog, build, commit.

### Task 7: Dashboard load

**Files:** `backend/klippeye_backend.py` (`/api/printer` snapshot), `frontend/src/app/43a-temperatures.js`,
`44a-bed-tools.js`, `55-ai-monitor.js`, the eight `setInterval` sites of finding 31, `41-camera.js`, `42a-devices.js`,
`48b-queue.js`, `48d-schedule.js`, `11-utils.js` (or wherever `startPolling` lives), `tests/ui/traffic_test.py`,
`tests/ui/mock_server.py`.

**Interfaces:**
- Produces: `polledStore(read: () => Promise, ms: number) -> { use(): value }` next to `startPolling`.

- [ ] **Step 1: failing test.** `traffic_test.py` also on desktop 1440 px and on a mock with queue, Spoolman, power and
  timelapse on, each at most 5.0 req/s idle.
- [ ] **Step 2:** `manual_probe` and the chart's sensors in the `/api/printer` snapshot, their own polls removed; one call
  for detector status and last analysis.
- [ ] **Step 3:** `startPolling` at the eight sites; `polledStore` replaces the four copies.
- [ ] **Step 4:** MJPEG and WebRTC show the last frame while hidden and come back on resume.
- [ ] **Step 5:** traffic and area tests pass; release, changelog, build, commit.

### Task 8: Dialogs

**Files:** `frontend/src/app/20-ui-primitives.js`, `22-motion.js`, every file with a hand-built overlay (grep
`e.target === e.currentTarget`), `51a-config-versions.js`, `frontend/src/css/00-tokens.css`, the CSS files with
z-index; `frontend/DESIGN.md`; tests `tests/ui/a11y_test.py`, `dialogs_back_test.py`.

**Interfaces:**
- Produces: `Layer({ kind: "modal" | "sheet" | "confirm", open, onClose, label, children })`: `Presence`,
  `role="dialog"`, `aria-modal`, `aria-label`, first focus, Tab kept inside, focus given back, scroll lock, back
  handler, backdrop close. `--oui-z-page`, `--oui-z-layer`, `--oui-z-screen`, `--oui-z-over-screen`, `--oui-z-menu`.

- [ ] **Step 1: failing tests.** Cancel print with the keyboard: focus moves into the dialog, Tab stays inside, Escape
  closes and focus returns to the button; every open layer has `role="dialog"`; the versions dialog has a leaving
  animation.
- [ ] **Step 2:** `Layer`; `ConfirmDialog` built on it.
- [ ] **Step 3:** move the 35 layers to it, file by file (no visual change: compare `tests/ui` signatures).
- [ ] **Step 4:** z-index tokens; `ConfigVersionsDialog` in `Presence`; DESIGN.md says «every layer is a `Layer`».
- [ ] **Step 5:** UI tests pass; release, changelog, build, commit.

### Task 9: The look

**Files:** `frontend/src/app/71-desktop-pages.js`, `47-files.js`, `48-extruder.js`, `frontend/src/css/` (`47-files.css`,
`65-settings.css`, `16-controls.css`, `90-looks.css`, `22-motion.css`, `48a-tune.css`, `64a-shaper.css`),
`18-printer-brand.js`, `19-layout.js`, `frontend/tools/tailwind_purge.py`; `tests/ui/docs_screenshots.py` if a guide's page
changed.

- [ ] **Step 1: failing UI tests.** (a) Desktop, printing: «Speed» appears once. (b) Phone 390 px: file cards in two
  columns, no name broken inside a word. (c) Printing: the file's Print button adds to the queue when the queue exists,
  otherwise is disabled with the reason. (d) The tune reset and shaper pick have a 44 px touch area.
- [ ] **Step 2:** findings 37 and 38.
- [ ] **Step 3 (70):** the drawer and progress bars move with transforms; the Aurora layer moves with a transform; the
  four pulses stop under reduced motion; the colours in JS read the tokens; one accent palette; the purge keeps only
  classes found in `className` strings; the Extruder's macro buttons drawn as buttons, not as large tiles.
- [ ] **Step 4:** retake the guide pictures if a shown page changed; release, changelog, build, commit.

### Task 10: Android app 1.10.4

**Files:** `android/app/src/main/java/com/klippeye/app/{DashboardBridge,MainActivity,NtfyListenerService,PushSettings}.kt`,
`android/app/src/main/res/xml/network_security_config.xml`, `android/README.md`, `android/VERSION`,
`frontend/src/app/14-native-app.js`; JUnit tests in `android/app/src/test/java/com/klippeye/app/`.

**Interfaces:**
- Consumes: the page secret of app 1.10.0 (`window.__klippeyeSecret`).
- Produces: user-agent level `KlippEyeApp/11`; every bridge call but `appInfo` takes the secret as its last argument.

- [ ] **Step 1: failing tests.** JUnit: `PushSettings` keeps the last message time per server; a same-host other-port URL
  is not the same origin. UI test: at level 11 the dashboard passes the secret to `notifySetup`, `notifyState`,
  `getAddresses`, `saveUrl`, `updateApp`.
- [ ] **Step 2:** the secret on every call (finding 24), both sides.
- [ ] **Step 3:** `onRenderProcessGone` recreates the WebView (25); `webView.onPause()`/`onResume()` with
  `pauseTimers`/`resumeTimers` (26).
- [ ] **Step 4 (68):** time per ntfy server; wait for a network callback at the longest back-off; the cleartext comment
  says what is allowed; `Addresses.sameOrigin` in `shouldOverrideUrlLoading`; `persist-credentials: false` and Gradle
  dependency verification, or signing in its own step, in `app.yml`.
- [ ] **Step 5:** `android/VERSION` 1.10.4 and the changelog line «Android app 1.10.4. Update it from Settings → Updates →
  Android app once KlippEye is updated.»; release, build, commit.

### Task 11: Training data guard

**Files:** `ml/KlippEye_kaggle.ipynb`, `ml/KlippEye_local_model.ipynb`, `ml/datasets.py`, `ml/evaluate.py`,
`ml/hard_cases.py`, `ml/download.py`, `ml/train.py`, `ml/README.md`, `ml/LEGGIMI.md`, `ml/TRAINING-NOTES.md`; tests
`ml/tests/test_tools.py`.

- [ ] **Step 1: failing tests.** (a) A manifest whose rows hold `/recordings/20261113-164121/` from `--folders` stops
  with an error. (b) `evaluate.py` on a folder with one kept-out and one other print reports them apart, without
  `--trained`. (c) `paste()` gives the new row the target's group.
- [ ] **Step 2:** the Kaggle notebook clones `main` (finding 4); the manifest guard (27); `evaluate.py` per print (28).
- [ ] **Step 3 (69):** the paste group; `--model ''` by default for the Bambu filter; the licence read from the dataset's
  README and duplicates not counted; `model.json` writes git commit, seed, manifest SHA-256 and dataset versions;
  `evaluate.py`'s «monitor» row says what it leaves out.
- [ ] **Step 4:** the docs in English and Italian; `ml/tests/test_tools.py` passes; release, changelog, commit.

### Task 12: CI and tests

**Files:** `.github/workflows/tests.yml`, `app.yml`, `release.yml`, a new `ci/requirements-pi.txt`,
`tests/backend/fixtures/vzbot_brain_original.py` (deleted), `tests/backend/brain.py`,
`tests/backend/test_settings_detector.py`, `tests/test_mock_routes.py`, `tests/ui/lib.py` and the five slowest UI tests,
`pyproject.toml`, `scripts/install.sh` (the Python floor).

- [ ] **Step 1:** `ci/requirements-pi.txt` with Bookworm's versions (flask 2.2.2, werkzeug 2.2.2, numpy 1.24.2,
  requests 2.28.1, opencv-python-headless closest to 4.6) used by every job (23); the full suite passes on them.
- [ ] **Step 2:** the old detector's results as constants in `test_settings_detector.py`, the 1,675-line copy deleted
  (40); `test_mock_routes.py` compares methods and the `/api/` routes the dashboard calls (41).
- [ ] **Step 3:** helpers in `tests/ui/lib.py` that wait for a condition; the fixed waits of `configfiles_test`,
  `motion_test`, `desktop_test`, `phase_correction_test`, `klipper_state_test` replaced (39). Each test still passes
  three runs in a row.
- [ ] **Step 4 (61, 62, 63, 65):** cancel only pull requests; pip and Playwright caches; path filters for the app and
  model jobs; four UI shards; `persist-credentials: false` where the token is not needed; pin `setup-android`; the
  Python floor 3.9 in `install.sh` and ruff's target.
- [ ] **Step 5:** CI green, the run time written in the PR; release, changelog, commit.

### Task 13: Dead code and duplicates

**Files:** `backend/klippeye_backend.py`, `notifier/klippeye_notifier.py`, `docs/API.md`, the tests that pin the removed
routes, `frontend/src/app/59-settings.js` and new `59x` files.

- [ ] **Step 1:** grep the whole tree (frontend, notifier, app, scripts, tests, docs) for each item of finding 42 before
  removing it; `/api/health` stays if anything calls it. Delete the rest with their tests and API docs.
- [ ] **Step 2:** one `_outlines(objects, z)` for the four geometry helpers; `recorder.ID_RE` used in place of
  `recorder_id_ok` (44). The monitor's tests and a replay of one recording give the same numbers before and after.
- [ ] **Step 3:** the seven pages of `59-settings.js` in their own files, the shared widgets in one (46). No visual
  change (UI signatures).
- [ ] **Step 4:** release, changelog, build, commit.

### Task O1 (optional): split `klippeye_backend.py`

Only when the owner names it. `backend/monitor.py` (the monitor, 1835-3095), `backend/monitor_config.py`
(`CONFIG_SPEC`, `MonitorConfig`; the mock's `ast` reader points at it), blueprints for the monitor, camera and update
routes. No change of behaviour: the full backend, notifier and UI suites pass unchanged.
