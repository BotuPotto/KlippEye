# Full audit, 17 Dec 2026

The owner asked for a complete audit of the repository: code, organisation, the look, the animations and the logic,
with a plan to fix what is found. Release audited: 1.198.8 (`main` at 20feb0a). Fix plan:
`docs/superpowers/plans/2026-12-17-full-audit-fixes.md`.

## How it was checked

- Five reviewers read one area each, in full where a mistake costs most: the AI monitor and its helpers; every HTTP
  route and the access layer; the notifier, install and update scripts, CI and the tests; the dashboard's code and CSS;
  the Android app and `ml/`. The controller then re-read the code of every Must finding and of the main Should ones
  (marked «checked» below). Graphify was available and indexed.
- Run: `ruff check .` (clean), `bash -n` on every shell script (clean), `python3 frontend/build.py` (the committed page
  equals the rebuild), `python3 frontend/tools/i18n.py check` (3215 texts, none missing),
  `tests/notifier/test_watcher.py`, `tests/test_mock_routes.py`, `ml/tests/test_tools.py` (all pass).
- Reproduced by hand: the notifier with a broken `notifier.json` (exit 2, restarted every 10 s); the nginx auth check
  without the internal header (401); `web_front.py main` with the moved site second (the new location is not copied);
  pull-to-refresh over the config editor (the edits are lost); request counts and CPU at 6× throttle in Chromium.
- The look: every tab at 390 px (phone) and 1440 px (desktop) during a print, against the UI tests' mock, Italian.
- Load assumed: one Raspberry, one to three phones or tabs open, the monitor checking every 3 s during prints, months
  without a restart. Security is judged as for any Klipper owner who installs it at home, sometimes reachable through a
  VPN or a forwarded port, with the optional password and guest link.

Not run: the 1 h test suites, the Android build, a real nginx, Moonraker or Raspberry, training. Not read in full: the
internals of camera calibration (points, markers, nozzle finder), the shaper, bed-mesh, recordings, timelapse and G-code
viewer pages, the notifier's text tables and its Google signing code, `ml/train.py` beyond its rules.

## What KlippEye is, in two lines

A Flask service on the printer's Raspberry Pi that serves a one-page React dashboard, proxies Moonraker, and watches
prints with a camera (motion detection, a local model, online AI services). A separate notifier sends alerts and can
pause or cancel a print; an Android app wraps the dashboard.

## Findings

Numbered across the three groups. «Checked»: the controller read the code again and agrees.

### Must fix

**1. The monitor stays blind when the internet is down or an AI key stops working** (checked)
- Where: `backend/klippeye_backend.py` `_online_ai_usable` (2521), `_ask_ai_once` (2689-2711), `_analyse_with_ai`
  (2843-2846).
- Problem: only a 429 answer marks a service as used up. A network error (status 0) or a 401/403 leaves it «usable».
  Case: online AI on, the home router is down, spaghetti starts. The local model is sure twice, the question goes
  online, every service fails, «AI error 0» lands in the history and the function returns. `_local_verdict` never runs,
  the notifier reads nothing, no notice, no pause, for the whole print. This breaks the owner's rule of 1 Dec (no
  service can answer: the local model judges alone).
- Fix: on status 0, 401 or 403 set `self.ai_quota[quota_key]` as the 429 path does, so the next sure looks take the
  «unavailable» path. Test: a chain whose endpoint refuses the connection, then three sure looks give a local PAUSE with
  `local_reason="unavailable"`.

**2. With the password on and KlippEye on port 80, the backend cannot read its own camera** (checked)
- Where: `scripts/web_front.py:139-145` puts `auth_request` on every camera location; `fetch_picture` (1971),
  `webcam_proxy` (1368) and `api_print_snapshot` (4776) call `http://127.0.0.1/webcam…` with no credential.
- Problem: nginx asks `/api/auth/check`, which answers 401 without a cookie or the internal header. The monitor shows
  «no picture from the camera», calibration fails, the notifier's photo fails, and the camera on port 8085 breaks too.
  Nothing tests this pair of settings.
- Fix: send `{access.HEADER_INTERNAL: ACCESS.internal_token()}` on these three requests, only when the URL starts with
  `_camera_origin()` (never to an outside address). Test that `fetch_picture` sends it for a local path and not for
  `http://10.x`.

**3. A guest can make the Raspberry fetch any address** (checked)
- Where: `backend/access.py:255` lets guests read `/api/camera/snapshot`; `klippeye_backend.py:4318-4335` fetches
  `?url=` as given.
- Problem: `GET /api/camera/snapshot?url=http://admin:admin@192.168.1.30/snap.jpg` returns a picture from a LAN camera
  the guest should never see; `?url=http://192.168.1.50/cm?cmnd=Power%20off` switches a smart plug; the error text
  (status, type, size) is a port scanner.
- Fix: in `guest_may`, allow `/api/camera/snapshot` only without `url` in the arguments. Guests never use it: only
  Settings → Camera → Try does.

**4. The Kaggle notebook trains on the kept-out prints** (checked)
- Where: `ml/KlippEye_kaggle.ipynb`, clone cell: `git clone … -b paste-failures`.
- Problem: `paste-failures` is an unmerged branch from 23 Nov, older than `models/base/kept-out.txt` (1.150.0). Its
  `ml/datasets.py --klippeye` has no kept-out filter, so following the notebook as written puts all 9 kept-out prints
  into the manifest. The rule «never train on them» breaks. Whether the shipped model 20261118-2036 left them out
  cannot be proven from the repository: the filter came after it.
- Fix: clone `main` as the Colab notebook does. The owner deletes the branch `paste-failures` (add it to the list of
  stale branches).

**5. Pull-to-refresh reloads the page over unsaved config edits** (checked)
- Where: `frontend/src/app/34-page-behaviors.js:214-227` (`window.location.reload()`); the same at
  `30-klipper-state.js:146` and `56-system.js:473,509,547`.
- Problem: the editor holds the page with `holdPage` (`51-config-editor.js:560`), but only `reloadIfAnswering`
  (`15-live.js:160`) reads `pageHolds`. Case: on a phone, open printer.cfg, type, drag down from the editor's top bar:
  the page reloads and the edits are gone. Also after a restart from the power menu with the desktop editor dirty.
- Fix: one `reloadPage()` that returns early while `pageHolds.size`, used by all five reloads; no pull while a layer
  of `TAB_SWIPE_LAYERS` is open.

**6. Anyone on the network can fill the Pi's memory without logging in**
- Where: no `MAX_CONTENT_LENGTH` and no size check anywhere; waitress accepts bodies up to 1 GiB.
- Problem: with the password on, `POST /api/auth/login` (public) with a 1 GB JSON body makes `get_json()` load it all:
  swap or the OOM killer while Klipper prints. The same through `/login`, a guest `POST /webcam/…`
  (`request.get_data()`, 1380) and chunked proxy bodies (1158).
- Fix: in `_access_guard`, refuse a `content_length` over 8 MB, or a body with no length, except on the streamed upload
  paths (`/server/files/upload`, `/api/files`, the personal import with its own 64 MB cap).

**7. A CANCEL that was never looked at again can cancel a print the person paused** (checked)
- Where: `klippeye_backend.py:2869-2906`, `ai_verdict.py` `confirm_stop`, `notifier/klippeye_notifier.py:1147`.
- Problem: during the 40 s second look, a paused print (or a failed Moonraker query) gives `again = None`, so the first
  CANCEL stands with `confirmed=None`, and the notifier allows the automatic cancel on a paused print. Case: the owner
  sees something odd and pauses to look; with automatic cancel on and one confirmation, the print he is looking at is
  cancelled.
- Fix: when the second look could not be made, lower CANCEL to PAUSE (the careful half); on «paused», record the alert
  and return as the «ended» branch does.

### Should fix

#### The AI monitor

**8. Counters carry over from one print to the next** (checked)
- Where: `_follow_print` (2040-2055), `monitor_core.py:192-203`.
- Problem: a new print clears the peak and the views, not `local_state["sure_run"]`/`["doubt_run"]`/`["next"]` nor
  `FrameJudge.trigger_count`. Case: online AI off, print A ends with `sure_run=2`; on print B the first «sure» look (the
  first layer often looks like one) makes 3 and proposes a pause at once.
- Fix: pop those keys and set `trigger_count = 0` in the «new print» branch.

**9. A print that starts during the rest after an alarm inherits the old print**
- Where: `klippeye_backend.py:2186-2208`: the cooldown `continue`s before print_stats is read.
- Problem: after an automatic cancel, the queue starts the next print within the rest (90 s, or 600 s if set). Print B
  keeps print A's verdict badge, purge marks (hidden areas), `print_real_at` (the 5-minute warm-up is skipped), the old
  background (instant motion triggers), and its pictures go into print A's recording.
- Fix: read print_stats and call `_follow_print`, `recorder.observe` and `reviews.observe` before the cooldown branch;
  a new filename or a drop in `total_duration` also counts as a new print. No test covers the move between prints.

**10. The notifier's defect filter ignores the confidence**
- Where: notifier 1111-1121 against `ai_verdict.py:263-274`.
- Problem: the owner turns off «empty bed». The AI answers spaghetti 30 %, empty bed 90 %, PAUSE. The backend keeps the
  PAUSE because of the empty bed; the notifier counts the 30 % spaghetti and pauses. The filter is bypassed.
- Fix: the backend writes `min_confidence` into the analysis; the notifier counts a defect only at or above it.

**11. A stop with no defect details is never checked against the minimum confidence**
- Where: `ai_verdict.py:256-261`; help text at `klippeye_backend.py:739-741`.
- Problem: `{"action":"PAUSE","summary":"strings"}` twice passes the second look and pauses with no confidence at all,
  against the setting's own help text («if no defect reaches it, the verdict becomes CONTINUE»).
- Fix: no defects means CONTINUE when a minimum is set. One test.

**12. Alarms raised by the local model are linked to the wrong recording frame, or to none**
- Where: `klippeye_backend.py:2295-2296`, `recorder.py:200-208, 235-241`: `last_trigger` is set only by motion.
- Problem: a «local_sure» question at minute 30 is attached to the motion trigger of minute 25, or not at all when
  there was none in the last 10 minutes. Labelling and the precision page lose it.
- Fix: a `recorder.note_ask(now)` for every question and for `_local_verdict`; `live_triggers` stays as it is (the
  replay compares against it).

**13. A question put off while the toolhead hides the part loses the local model's opinion**
- Where: 2283-2304, 2602-2625: when it finally goes, `local_state["at"] != now`, so `local` is None.
- Problem: the model was sure at 90 %; after a 6 s wait the prompt says «the local check noticed a change… usually
  harmless» and leaves the 90 % out. That pushes the AI towards CONTINUE exactly when the model was sure.
- Fix: keep the `local` dict of the original look with `ask_waiting` and use it when the question goes.

**14. The Home strip makes the Pi parse every recording once a minute per tab**
- Where: `55-ai-monitor.js:490` (polls `/api/local_model` every 60 s) → `personal.info()` → `labelled_prints.prints_of`.
- Problem: `prints_of` reads every recording's `frames.jsonl` before checking for a label. 2 GB of recordings took 0.4 s
  in the container; several times that on a Pi, per open tab, per minute, during prints. The strip needs two numbers.
- Fix: read the frames only for labelled prints; put `local_doubt`/`local_sure` into `/api/print/detector/status` and
  drop that poll.

#### Access, routes and the web front

**15. Guests get past the query checks and can read the printer's configuration**
- Where: `access.py:281-286` reads the first value; Moonraker takes the last one and also accepts typed keys.
- Problem: `/server/files/list?root=gcodes&root:str=config` lists the config folder; the same for `directory` and
  `database/item?namespace=`; and the `/printer/objects/` prefix lets a guest read
  `/printer/objects/query?configfile=config`, the whole printer.cfg. The guest text says they cannot.
- Fix: refuse guests when a query key repeats or holds `:`; refuse `configfile` in `/printer/objects/*`.

**16. Long answers tie up waitress's 12 threads**
- Problem: each MJPEG viewer on port 8085 holds a thread while the page is open (3 cameras × 4 tabs = all 12, and every
  API call waits, the notifier's too); `api_print_snapshot` (guest-readable) relays with `stream=True` instead of
  `fetch_picture`, so a stream address never ends; `/app/KlippEye.apk` (public) waits up to 120 s on its lock.
- Fix: `fetch_picture` in `api_print_snapshot`; a semaphore of 4 on streamed camera answers (503 when full); 503 at once
  when the APK lock is busy.

**17. `web_front.py main` forgets plugin pages when the moved site is not the first file** (reproduced)
- Where: `scripts/web_front.py:294-300`: `moved` is overwritten by `moved = []` inside the loop.
- Fix: rename the inner list; a test with the moved site second.

**18. nginx `include` lines copied into the site get no password check**
- Where: `web_front.py:115-117, 144-145`.
- Problem: with the password on, a Wobblescope include (`location /wobblescope/ { proxy_pass …:7140 }`) is open on
  port 80 without a cookie, POST included (a test moves the printer).
- Fix: `auth_request /_klippeye_auth;` once at server level, `auth_request off;` in `location /` and in the auth
  location. This also deletes the per-block insertion code.

**19. The login page and access refusals speak 10 of the 13 languages**
- Where: `ACCESS_TEXT`, `klippeye_backend.py:162-315` (nl, cs, ja, tr missing; the comment at 528 says so).
- Fix: build these texts with `bt()` from the dashboard dictionaries and delete `ACCESS_TEXT`.

#### Notifier, install and CI

**20. A damaged `notifier.json` stops the notifier for good, automatic pause included** (reproduced)
- Where: `notifier/klippeye_notifier.py:2266-2270`.
- Problem: a typo in the file gives «Cannot read notifier.json», exit 2, and systemd restarts it every 10 s for ever.
  No alert, no automatic pause, no warning on the dashboard. Later reads already keep the old channels.
- Fix: on a failed first read, log it and start with the defaults as for a missing file. One test.

**21. Running `install.sh` again can remove a working install** (checked)
- Where: `scripts/install.sh:351-358` (`stop_new_units`), called at 685 after a 40 s wait.
- Problem: on a re-run that changes the unit or `server.json`, the backend restarts; a 32-bit Pi on an SD card can take
  more than 40 s to import OpenCV and numpy and run the repair. The script then disables and deletes both units.
- Fix: remove units only on a first install; on a re-run warn and keep them; wait 90 s.

**22. A failed automatic action that is not an `OSError` is never reported**
- Where: notifier `act` (1419-1428) catches only `OSError`; `http_json` can raise `IncompleteRead`, `BadStatusLine`.
- Problem: Moonraker drops the connection during `POST /printer/print/cancel`: no «failed, over to you» notice, the
  latch stays set, the person thinks the print was stopped.
- Fix: in `do()`, any exception from `act` becomes `report_action(kind, False)`.

**23. CI tests newer libraries than the Pi runs**
- Where: `.github/workflows/tests.yml:32,60,137`, unpinned `pip install flask waitress numpy opencv…`.
- Problem: Bookworm has Flask 2.2, Werkzeug 2.2, numpy 1.24, OpenCV 4.6; CI installs Flask 3 and numpy 2. Code that
  needs the new ones passes CI and fails on the Pi; a new pip release can break CI with no code change.
- Fix: pin the Bookworm versions in one requirements file used by every job.

#### The Android app

**24. Most bridge calls do not ask for the secret, so a camera frame can change the alerts** (checked)
- Where: `DashboardBridge.kt` (`notifySetup`, `notifyState`, `getAddresses` and the others check only
  `fromDashboard()`, which looks at the top page, not the calling frame).
- Problem: the «web page» camera puts a user-set address in an iframe. A compromised LAN camera page calls
  `KlippEyeApp.notifySetup(…)` with its own ntfy server: the real alerts stop, its texts ring on the alarm channel;
  `notifyState()` returns the topic, the read secret of the owner's alerts.
- Fix: require the secret on every call but `appInfo`; user-agent level 11; the dashboard sends it
  (`14-native-app.js`).

**25. The app dies when Android kills the WebView's renderer**
- Where: no `onRenderProcessGone` in `MainActivity.kt`.
- Problem: hours of MJPEG on a low-memory phone; the renderer is killed, the whole process crashes, and the ntfy
  listener in the same process stops until the app is opened again.
- Fix: override it, destroy and recreate the WebView, load the dashboard again.

**26. The WebView is not paused when the app goes to the background** (plausible: check on a phone)
- Where: `MainActivity.onPause`/`onResume` (717-730) do not call `webView.onPause()`/`onResume()`.
- Problem: if the page is not told it is hidden, every poller and the camera stream go on with the phone in a pocket:
  battery, and traffic on the Pi.
- Fix: call them (and `pauseTimers`/`resumeTimers`); measure with the app in the background.

#### Training data

**27. The kept-out guard exists only in one of the ways to build a dataset**
- Where: `ml/datasets.py:336-345`; `--folders`, `--frames`, `--classes`, `--yolo` have none.
- Fix: before writing the manifest, look for `/recordings/<id>/` or `/reviews/<id>/` in each row and stop with an
  error when `is_kept_out(id)`.

**28. `evaluate.py` cannot tell which prints were trained on**
- Where: `ml/evaluate.py:146, 168-169, 214`; the Colab cell always passes `--trained`.
- Fix: mark each print `trained = not is_kept_out(id)`, report the kept-out rows on their own, drop `--trained`.

#### The dashboard

**29. Thumbnails break for files in folders and names with `#`, `%`, `?` or spaces** (checked)
- Where: `largestThumbnailUrl` (`45-print-progress.js:81-85`, used at 45:241, `48b-queue.js:177`,
  `49-file-actions.js:287`, `71-desktop-pages.js:310`) and `47-files.js:111`. `jobThumbnail` in `47b-history.js:162`
  does it right.
- Fix: one helper `(filename, meta)` with the file's folder and `encodeRemotePath`, used in all six places.

**30. The idle traffic is over its own limit on real setups, and data is read twice**
- Measured, idle Home: phone with the bare mock 5.0 req/s (the limit); desktop 5.55; phone with queue, Spoolman, power
  and timelapse 5.35; desktop with them 6.2. `traffic_test.py` tests only the bare phone.
- Read twice: temperatures from `/api/printer` every 1 s and from `objects/query` every 2 s (`43a-temperatures.js:114`);
  `manual_probe` every 2.5 s on every page (`44a-bed-tools.js:226,514`); `/api/print/detector/status` and
  `/api/print/last_analysis` every 4 s as two calls.
- Fix (first steps): put `manual_probe` and the chart's sensors into the `/api/printer` snapshot; one AI status call;
  `traffic_test.py` on desktop and on a mock with those components.

**31. Eight polls use `setInterval` instead of `startPolling`** (DESIGN.md forbids it)
- Where: `41-camera.js:278`, `44a-bed-tools.js:205,421,541`, `45a-print-review.js:53`, `48a-tune.js:115`,
  `59r-home-automation.js:30`, `56-system.js:457`.
- Problem: they go on in a hidden tab and can overlap on a slow Pi; `useTuneStatus` runs twice on desktop.
- Fix: `startPolling(read, ms)` at each site.

**32. Dialogs are not dialogs for the keyboard and screen readers; 35 layers are built by hand**
- Problem: no focus trap, no first focus, no focus return anywhere; 15 dialog cards without `role="dialog"`,
  including `ConfirmDialog` (Cancel print, Save config, Start the queue). The overlay, backdrop click, scroll lock and
  back handler are copied 35 times, so each fix is 35 fixes.
- Fix: one `Layer({ kind, onClose, label })` in `20-ui-primitives.js` that wraps `Presence`, sets the role and the
  focus; move the layers to it file by file.

**33. Spoolman spools with no weight show «0 g left» and a false warning**
- Where: `48c-spoolman.js:50, 199, 202, 211`: `Number(null) === 0`.
- Problem: «The file needs 12 g, the spool has 0 g left.»
- Fix: null or undefined is unknown.

**34. MJPEG and WebRTC cameras go on streaming in a hidden tab**
- Where: `41-camera.js:523-540` and the WebRTC iframe (the snapshot mode stops, 562).
- Fix: show the last frame while `pageIsHidden`, restore the address on resume.

**35. Two native browser dialogs**
- Where: `51-config-editor.js:364` (restart Klipper during a print?) and `54-logs.js:235` (an alert).
- Problem: unstyled, outside the design system, and they block the page's script while open.
- Fix: `ConfirmDialog` with the editor's z-index (as at 727) and a toast.

**36. Visible texts that are not translated** (checked in part)
- `"Update"`, `"{n} update"` and `"{n} behind"` in the updates card and its dialog (`56-system.js:231, 397, 739`):
  seen on screen in Italian. `"BUSY..."` (467). `"Home X/Y/XY/Z"` (`44-movement.js:351-356`), `"Homing G28"`
  (`58-bed-mesh.js:611`), `"Endstop"`, `"Probe"` (`57a-endstops.js:74-75`), `"Live"` (`44b-z-offset.js:118`),
  `"Console"` (`70-desktop-shell.js:113`, `46-console.js:743`) although `tx("Console")` exists, `"Editor"`,
  `"Manual probe"`, the default `"Camera N"`. «Home» as the tab name and Klipper's tool names may stay English on
  purpose (the owner chose that for the «Calibrate» menu).
- Fix: `tx()` for the rest; `i18n.py check -v` fails on a new literal outside an allow-list.

**37. On desktop, the speed and flow controls appear twice during a print** (seen on screen)
- Where: `71-desktop-pages.js:240-264`: the print moment «sets aside» the Tune card but the desktop still shows it
  under «Set aside for now», below «Speed and flow», with the same two rows.
- Fix: leave out cards that are set aside when the moment's own card already shows the same controls (or drop the
  «Set aside» group: the phone drops those cards).

**38. The phone's file grid breaks names and offers Print during a print** (seen on screen)
- Where: `47-files.js` (`FileCard`, three columns at 390 px).
- Problem: names wrap in three lines inside words («Benchy_0. / 2mm_PLA. / gcode»); the «Print» buttons stay active
  during a print and only Moonraker's refusal stops it.
- Fix: two columns below about 420 px; while a print runs, the button adds to the queue when the queue exists,
  otherwise it is disabled with the reason.

#### Tests

**39. Fixed waits in the UI tests: 643 `wait_for_timeout`, about 11 minutes, and the random failures**
- Fix: wait for a selector or a condition in `tests/ui/lib.py`'s helpers; start with `configfiles_test`, `motion_test`,
  `desktop_test`, `phase_correction_test`, `klipper_state_test`.

**40. A 1,675-line frozen copy of the old detector costs 44 s per run**
- Where: `tests/backend/fixtures/vzbot_brain_original.py`, used by `brain.py` and `test_settings_detector.py:289-296`.
- Fix: keep its results as constants in the test and delete the copy.

**41. The UI mock can drift from the backend: only route paths are compared**
- Where: `tests/test_mock_routes.py:25-30`.
- Fix: compare the HTTP methods too, and flag `/api/` routes the dashboard calls that the mock lacks.

#### Code that should not exist, or should be smaller

**42. Old routes and compatibility code** (the owner's rule of 17 Dec: none)
- `/api/print/analyze` with `PRINT_ANALYSIS_PROMPT` (about 110 lines, 4785-4956, one test only);
  `/api/print/detector/start`, `/stop`, `/config` («kept for whoever uses it»); `/api/print/alerts` (returns a server
  path), `last_alert_img`; the Italian `"osservazione"` fallback (2728); `MonitorConfig.load` reading a flat old file
  (853) and the `"formato"` key (916); the notifier's string and nested forms of `analysis` (1192-1236); `/api/gcode`'s
  `OPTIONS`, `?script=` and plain-text branches. `/api/health` stays (guests and the CLI may use it: check first).
- Fix: delete them, with `docs/API.md` and the tests that pin them.

**43. `klippeye_backend.py` is 5,338 lines and does every job**
- Fix: move the monitor (1835-3095: alert history, picture fetching, `LightDetector`, `LocalAi`, `effective_config`)
  to `backend/monitor.py` and `CONFIG_SPEC`/`MonitorConfig` (676-925) to `backend/monitor_config.py` (point the mock's
  `ast` reader at it); the routes of the monitor, the camera and the updates as Flask blueprints. The service file keeps
  start-up, access and the Moonraker proxy. Do it after the monitor fixes above, in its own release, with no change of
  behaviour.

**44. The same geometry written four times**: `_part_box`, `_bed_box`, `_part_places`, `_part_hidden` (2318-2351,
2577-2640) repeat the «objects / z / bed / usable» checks and the outline → clamp → box step; `recorder_id_ok`
(3743) repeats `recorder.ID_RE`. Fix: one `_outlines(objects, z)` helper.

**45. The same polled store is copied four times** (`42a-devices.js:93`, `43a-temperatures.js:140`, `48b-queue.js:70`,
`48d-schedule.js:61`). Fix: one `polledStore(read, ms)`.

**46. `59-settings.js` (1,312 lines) holds seven settings pages and the shared widgets.** DESIGN.md says one page per
`59x` file. Fix: move the pages out.

### Nice to have

**47.** `/api/logs/analyze` and `/api/print/analyze` accept GET with side effects: a page elsewhere opens the address
and the Pi sends its logs to the AI service and spends quota. POST only.
**48.** `access.json` and `notifier.json` are read, changed and written without one lock: «log out everywhere» can be
undone by a guest-password save from another tab; two channel saves can lose one. Hold the lock over the whole step.
**49.** `/api/auth/status` is public and shows `allowed_hosts` and `network_checks`: only to a logged-in admin.
**50.** A guest can fill the live connection's object list (300, never pruned): drop names Klipper does not return.
**51.** `jsonify(detector.stats)` while the monitor thread adds keys: a rare 500. `dict(detector.stats)`.
**52.** A KlippEye macro with a helper section cannot be edited after a restart («already exists»):
`printer_macros.set_macro` should treat every section of its own entries as its own.
**53.** `config_versions` creates a folder for any path, no overall cap: accept only existing config files.
**54.** MQTT: print actions wait 10 s (the proxy allows up to 300 s), so a pause with parking is reported as failed;
`read_packet` accepts 268 MB: cap at 64 KB.
**55.** `personal_layer.import_zip` reads `labels.json` without a size check (admin only).
**56.** An automatic cancel that takes longer than 90 s is reported as failed and can be sent twice: treat the timeout
as «not known» and wait for the state; clear `ai_levels` after a failed action.
**57.** The notifier reads the action with a substring check, looser than the backend's first-word rule: use the same
rule (safe today because the backend writes a clean action).
**58.** A verdict published while the notifier restarts is dropped: on the first verdict, notify (never act) when it is
under a minute old and not CONTINUE.
**59.** `pacman -Sy --needed` is a partial upgrade on Arch: `pacman -S --needed`.
**60.** `klippeye update` resets to the newest `main` commit even on the stable channel: read the channel, use the
latest tag on stable (check how Moonraker leaves a stable checkout first).
**61.** `cancel-in-progress` also cancels Tests on `main`, so a release whose run was cancelled is never tagged:
cancel only pull requests.
**62.** CI downloads pip packages, Chromium and torch in every job, runs the Android and model jobs on every PR, and
splits the UI tests in two fixed halves: pip and Playwright caches, path filters, four shards.
**63.** `actions/checkout` leaves the write token in `.git/config` while Gradle runs in `app.yml`:
`persist-credentials: false` and push with the token only in the last step; pin `setup-android` in `tests.yml`.
**64.** `repair.sh` waits on any running git process when an old lock exists, and skips the repair: judge by the lock's
age only.
**65.** The Python floor says 3.7 but nothing checks it; Bookworm has 3.11: raise it to 3.9 and ruff's target.
**66.** The AI precision page counts the local model's own verdicts with the online AI's: skip `local_alone`.
**67.** The camera check returns «changed» every 10 minutes and starts a refresh of the personal layer and the false
alarm memory; with a flapping state this re-embeds thousands of examples mid-print: return True only on a real change.
**68.** Android: ntfy resumes all topics from one time (a server that was away loses messages, and a restart rings the
last one again): keep the time per server. The listener retries every 5 to 60 s with no network: wait for a network
callback. Cleartext is allowed to every host while the comment says «at home»: fix the comment or the rule. Links to
another port of the same host stay in the window: compare the origin. The release build runs with the signing password
and unpinned Gradle dependencies: dependency verification, or sign in a separate step.
**69.** ML: `paste()` gives the pasted picture the piece's group, so near-copies of training pictures land in
validation (optimistic numbers); the Bambu «doubtful» filter uses the model being replaced; the Bambu licence is
written by hand and duplicates are counted; `model.json` keeps no git commit, seed, manifest hash or dataset versions;
`evaluate.py` leaves out the false-alarm memory and the personal layer without saying so.
**70.** The dashboard: dialog z-index values written by hand (about 30, plus four `zIndex: 10002` in JS) and
`ConfigVersionsDialog` outside `Presence`; `.drawer` animates width/top/left and the Aurora look animates a background
for ever under blurred cards; four pulses ignore reduced motion; the print's end time is always `HH:MM DD/MM` (wrong
for en-US, ja, zh); 28 px reset buttons next to the −/+ of Tune; two quick taps on two logs open the slower one;
Tailwind's purge keeps unused rules such as `.uppercase`; three colours written in JS (`18-printer-brand.js:120`,
`19-layout.js:291`) and the accent palette twice; the Extruder's «Wipe» macro drawn as a large empty tile.

## Decisions to keep, and the owner's calls

- Kept, decided before: one page with all 13 languages (6.3 MB, 2.1 MB compressed, 1.7 s to load at 6× throttle);
  the Tune field always writes a point (it is typed into); `docs/superpowers/plans/2026-12-14-repo-structure.md`
  findings 2 and 9, and the Android findings 20 and 21 of 14 Dec.
- The owner's call: the encrypted signing key in the public repo (already on his list); every Pi clones `android/`,
  `tests/`, `docs/` and `ml/` (about 120 MB on the card, 90 MB of download; sparse checkout would need testing with
  Moonraker's updater); `web_front.py` runs as root from a folder the service user can write (fine on Raspberry Pi OS,
  where the user has sudo anyway); whether the shipped model 20261118-2036 saw the kept-out prints (finding 4).

## Verdict

The design is careful and most of the hard parts hold: token signing, path checks, atomic writes, the notifier's
once-per-print latch, the APK checks, no `innerHTML` anywhere, reduced motion honoured. Fix first the three ways the
monitor can fail silently or act wrongly (1, 7, 8-9), the two guest holes (3, 15) and the camera behind the password
(2); then the rest in the order of the plan.
