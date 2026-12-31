---
paths:
  - "backend/camera_calibration.py"
  - "backend/camera_snapshot.py"
  - "backend/klippeye_backend.py"
  - "backend/monitor.py"
  - "backend/monitor_config.py"
  - "backend/monitor_core.py"
  - "backend/notify_channels.py"
  - "backend/print_review.py"
  - "backend/printer_macros.py"
  - "backend/printer_lights.py"
  - "backend/printers_peek.py"
  - "notifier/klippeye_notifier.py"
  - "frontend/src/app/12-api.js"
  - "frontend/src/app/13-capabilities.js"
  - "frontend/src/app/16-settings.js"
  - "frontend/src/app/16a-printer-functions.js"
  - "frontend/src/app/22-motion.js"
  - "frontend/src/app/43a-temperatures.js"
  - "frontend/src/app/45-print-progress.js"
  - "frontend/src/app/45a-print-review.js"
  - "frontend/src/app/55-ai-monitor.js"
  - "frontend/src/app/59a-detector-settings.js"
  - "frontend/src/app/59i-notification-channels.js"
  - "frontend/src/css/00-tokens.css"
  - "frontend/src/css/22-motion.css"
  - "android/app/src/main/java/com/klippeye/app/Notifications.kt"
  - ".github/workflows/tests.yml"
  - "ci/release.py"
---

# Rules written in two places

The dashboard, the services and the app cannot share code, so these are written twice. Change both sides in the same
commit. The last column is the test that compares them; where it is empty, nothing but this list will tell you.

| One side | The other | What | Compared by |
|---|---|---|---|
| `backend/printer_lights.py` | `deriveParts` in `13-capabilities.js`; `detectLights`, `resolveLightItem`, `lightCommands`, `lightIsOn` in `16a-printer-functions.js` | which lights the printer has, their commands, whether they are on | |
| the variables of `layer_pause` in `backend/printer_macros.py` | `layerPauseOf`, `LayerPauseDialog` in `45-print-progress.js`; `tests/ui/mock_server.py` | what is asked of the pause at a layer, the two commands; the macro's rule for what another print left asked (5 s plus 2 % of `total_duration`) | |
| `gcode_name` in `backend/printer_lights.py` | `gcodeName` in `13-capabilities.js` | the word Klipper knows a section by | |
| `backend/camera_snapshot.py` | `defaultSnapshot` in `16-settings.js` | the address of the single photo | `tests/backend/test_services.py` |
| `print_fraction` in `backend/printers_peek.py` | `printFraction` in `45-print-progress.js` | how far the print is | |
| `remaining_seconds` in `backend/printers_peek.py` | `estimateRemainingSeconds` in `45-print-progress.js` | the time left | the same cases in `tests/backend/test_printers_peek.py` and `tests/ui/print_info_test.py` |
| `guess_z_moves` in `backend/camera_calibration.py` | `guessZMoves` in `13-capabilities.js` | what moves in Z | `tests/backend/test_calibration_auto.py` |
| `PRINTER_TEMP_OBJECT` in `backend/klippeye_backend.py` | `TEMP_OBJECT` in `43a-temperatures.js` | the heaters and sensors of the chart | |
| `moonraker_error` in `backend/klippeye_backend.py` | `moonrakerError` in `12-api.js` | Moonraker's own words in a refusal | |
| `CONFIG_SPEC` in `backend/monitor_config.py` | the page in `59a-detector-settings.js` and the dictionaries | the monitor's settings, labels and helps | `frontend/tools/i18n.py check` (the texts) |
| `stats["status"]` in `klippeye_backend.py`, `monitor.py`, `monitor_core.py` | `DETECTOR_STATUS_TEXTS` in `55-ai-monitor.js` | the monitor's status lines | `tests/backend/test_status_texts.py` |
| the values of `DEFECTS` in `backend/ai_verdict.py` | `AI_DEFECTS` in `16-settings.js`; `DASH_DEFECTS` in the notifier | the defects a person can leave out | |
| `PROBLEMS` in `backend/print_review.py` | `REVIEW_PROBLEMS` in `45a-print-review.js` | the answers to «How did the print go?», ids and order | |
| `SERVICES` in `backend/notify_channels.py` | `NOTIFY_SERVICES` in `59i-notification-channels.js`; `SENDERS` in the notifier | the notification services and their fields | |
| `MESSAGES` in `notifier/klippeye_notifier.py` | the default texts in `16-settings.js` | the words of each notification | `tests/notifier/test_watcher.py` |
| `KIND_CHANNEL`, `KIND_NTFY` in `notifier/klippeye_notifier.py` | `channelFor`, `kindFromPriority` in `Notifications.kt` | the Android channel of each notification | |
| `--oui-dur-exit` in `00-tokens.css` | `LAYER_EXIT_MS` in `22-motion.js` | how long a layer takes to leave | |
| `PILLS` in `22-motion.js` | the lists under «the same marker» in `22-motion.css` | what has a marker that slides to the new choice | `tests/test_look.py` |
| `paths-ignore` in `.github/workflows/tests.yml` | `NO_TESTS` in `ci/release.py` | the notes that start no tests | `tests/app/release_test.py` |
