# Full audit of 22 Dec: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix what the full audit of 22 Dec found, so that every page and every command does on a real Moonraker and
Klipper what it says, the monitor judges when nobody else can, and the look and the texts have no rough edges left.

**Architecture:** One task = one patch release = one PR (CLAUDE.md sections 4 and 7), all from the session's branch,
which restarts from `main` after each merge. The five Must findings and the mock's honesty come first, then the areas
by risk. Documents and leftover code come last and change no behaviour.

**Tech Stack:** Flask backend (`backend/`), standard-library notifier, bash install scripts, React-without-JSX dashboard
(`frontend/src/`), Kotlin app (`android/`), Python training tools (`ml/`), GitHub Actions.

**Spec:** `docs/audits/2026-12-22-full-audit.md`. The finding numbers below are its numbers: read each finding there
before its task.
Findings 81 to 105 came later, while the tasks were being done: 81 to 84, 92 and 94 to 105 joined the task of their area, 85
to 91 and 93 are task 20.

| Task | What | Findings | Status |
|---|---|---|---|
| 1. Cameras and Moonraker's real addresses | dashboard, backend, mock | 1, 14, 15, 16, 17, 67 | done (1.201.2, branch claude/optimistic-cannon-4arvod) |
| 2. The monitor when nobody answers | backend, Home's badge | 2, 6, 7, 9, part of 63 | done (1.201.3, branch claude/optimistic-cannon-4arvod) |
| 3. AI services as they are today | backend, settings page, docs | 3, 8 | done (1.201.4, branch claude/optimistic-cannon-4arvod) |
| 4. Progress and weights | dashboard, notifier, backend | 31, 32 | done (1.201.5, branch claude/optimistic-cannon-4arvod) |
| 5. Print card and Home | dashboard | 5, 33, 34, 35, 53, 54, 73, 94 | done (1.201.6, branch claude/optimistic-cannon-4arvod) |
| 6. Shaper, calibration, macros, names with spaces | dashboard, backend | 4, 25, 26, 27, 28 | done (1.201.7, branch claude/optimistic-cannon-4arvod) |
| 7. Commands say what happened | dashboard, backend | 21, 22, 23, 24, 29, 30, 39, 68 | done (1.201.8, branch claude/optimistic-cannon-4arvod) |
| 8. MQTT and notifier | backend, notifier, dictionaries | 20, 46, 64, 65, 96, 103 | done (1.201.9, branch claude/optimistic-cannon-4arvod) |
| 9. What the monitor learns | backend, recordings page | 10, 11, 12, 13, rest of 63 | done (1.201.10, branch claude/optimistic-cannon-4arvod) |
| 10. Port 80 and HTTPS | `scripts/web_front.py`, backend | 18, 19, 58, 60, 66, 83 | done (1.201.11, branch claude/optimistic-cannon-4arvod) |
| 11. Debian 11 and 13, recovery | backend, `ml/`, scripts, CI | 57, 59, 78 | done (1.201.12, branch claude/optimistic-cannon-4arvod) |
| 12. Forms keep what is typed | dashboard | 40, 41, 69, 92 | done (1.201.13, branch claude/optimistic-cannon-4arvod) |
| 13. Pages that tell the truth, lightness | dashboard | 36, 37, 38, 42, 43, 44, 45, 70, 98, 104, 105 | done (1.201.14, branch claude/optimistic-cannon-4arvod) |
| 14. Languages | dashboard, backend, `i18n.py` | 47, 48, 49, 50, 71, 81, 97, 101 | done (1.201.15, branch claude/optimistic-cannon-4arvod) |
| 15. The look | dashboard CSS | 51, 52, 55, 56, 72, 74, 95, 99, 100, 102 | done (1.201.16, branch claude/optimistic-cannon-4arvod) |
| 16. Keyboard and screen readers | dashboard | 75, 84 | done (1.201.17, branch claude/optimistic-cannon-4arvod) |
| 17. Android app 1.10.5 | app, dashboard | 76, «zoom» of 71 | done (1.201.18, branch claude/optimistic-cannon-4arvod) |
| 18. Documents and `ml/` runbooks | docs | 61, 62, 77, 80 | done (1.201.19, branch claude/optimistic-cannon-4arvod) |
| 19. Leftover code | dashboard | 79, 82 | done (1.201.20, branch claude/optimistic-cannon-4arvod) |
| 20. Printers different from the owner's | dashboard, backend | 85, 86, 87, 88, 89, 90, 91, 93 | done (1.201.21, branch claude/optimistic-cannon-4arvod) |
| Final review of the whole change | all | | done (1.201.22, branch claude/optimistic-cannon-4arvod) |
| O1. Hide the command buttons from guests (optional) | dashboard | «owner's call» | not wanted (owner, 24 Dec): the notice «Guests can only look» is enough |

## Global Constraints

- Read CLAUDE.md sections 3 and 4 and `frontend/DESIGN.md` first: /ponytail for code, /humanizer for texts, 13 languages
  for any user-facing text (`tx()`, `bt()`, `CONFIG_SPEC`), the design system's tokens and `Presence`, section 4's steps.
- Each task: the next patch release in `VERSION` (task 1 is 1.201.2, then one up per task), a section at the top of
  `CHANGELOG.md` from the user's point of view, `python3 frontend/build.py` and the page committed, the task's row set to
  `done (<version>, branch <name>)` in its own commit.
- Tests are plain scripts with `check(name, condition, details)`; new names start with the release (`"1.201.2: …"`, then
  `"... "`). Each fix gets one test that fails without it; run it red first when cheap.
- A finding marked «read» was found in the code, not seen failing. Confirm it before changing anything; when it is
  wrong, leave the code alone and say so in the report.
- The mock (`tests/ui/mock_server.py`) must answer as Moonraker does. Moonraker's and Klipper's sources are the
  reference, never what the mock did before.
- No compatibility code: nothing is kept only for older releases or data (only the owner's Pi is installed).
- Nothing that moves, pauses or restarts the real printer. The Pi stays light: no new polling, no new dependency outside
  Raspberry Pi OS's apt (32-bit included), OpenCV on at most 2 cores.
- Dashboard JavaScript stays within ES2020, without regular-expression lookbehind (task 13 adds the check).
- Rules written twice change on both sides (CLAUDE.md section 1). The monitor's status lines keep
  `DETECTOR_STATUS_TEXTS` in step (`tests/backend/test_status_texts.py`).
- Every word that goes keeps the dictionaries clean: `python3 frontend/tools/i18n.py check` passes with no unused key.
- Changes to `scripts/` or `systemd/` run `tests/e2e/`; dashboard changes run the UI tests of the area
  (`PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers`). Known here and on `main`: two checks of `settings_test` («a stream that
  does not come») and the IPv6 checks of `test_services` fail in the container; CI passes them.
- Never name or compare with other printer UIs or apps.

## Review Focus

- The internet or the AI service dies during a failing, moving print (task 2): three sure looks give a local PAUSE
  within about a minute although each look also triggers the motion layer, and when the service is back the next
  question goes online.
- The page opened with the printer off, or while Klipper restarts (tasks 5 and 13): dashes for what is not known, no
  invented value, cards that say what is wrong and offer «Retry».
- Long figures (task 5): «2 d 3 h», «tomorrow 02:10», a 12-hour clock, German and Russian at 320 to 430 px: nothing cut.
- A command that Klipper refuses, or that takes longer than the proxy waits (task 7): Klipper's own words for the first,
  «still working» for the second, never a second send, never a success message for a refusal.
- A file without `gcode_start_byte` or without metadata (task 4): Moonraker's own progress, always between 0 and 100 %.

---

### Task 1: Cameras and Moonraker's real addresses

**Files:**
- Create: `tests/moonraker_endpoints.txt`
- Modify: `frontend/src/app/59p-cameras-settings.js` (`webcamsApi`), `59v-camera-settings.js` (`pick`), `12-api.js`,
  `47-files.js` (`responseError`), `32-save-config.js`, `99-main.js`, `46-console.js`, `50-config-files.js`,
  `42-fans.js` (l. 77), `49-file-actions.js` (l. 125), `56-system.js` (`isBusyError`, `friendlyUpdateError`,
  `postOrThrow`), `57a-endstops.js` (l. 14); `backend/klippeye_backend.py` (`proxy_moonraker`, `_schedule_start_print`,
  `_klipper_gcode`, `/api/gcode`), `backend/access.py` (the guest list's `/server/files/content`);
  `tests/ui/mock_server.py`
- Test: `tests/test_mock_routes.py`, `tests/ui/cameras_test.py`, `camera_settings_test.py`, `configfiles_test.py`,
  `console_test.py`, `dashboard_actions_test.py`, the backend tests of the proxy (`grep -ln proxy_moonraker tests/backend`)

**Interfaces:**
- Produces: `moonraker_error(data) -> str` in `klippeye_backend.py`; `moonrakerError(json) -> string` in `12-api.js`,
  used by `errorMessageOf` and `responseError`; the list `tests/moonraker_endpoints.txt`, one `METHOD[,METHOD] /path` per
  line, its first line naming Moonraker's commit.

- [ ] **Step 1: the list.** From Moonraker's source (`register_endpoint(...)` with its request types, plus what it
  registers from Klipper's webhooks: `/printer/info`, `emergency_stop`, `gcode/script`, `gcode/help`, `objects/list`,
  `objects/query`, `objects/subscribe`, `query_endstops/status`), the file roots (`/server/files/<root>/…`,
  `/server/files/upload`, `/server/files/klippy.log`, `moonraker.log`), `/websocket`, `/klippysocket`, the timelapse
  plugin's `/machine/timelapse/*`, the phase-correction plugin's `/server/phase-correction/…` and
  `/printer/phase_correction/stop`.
- [ ] **Step 2: failing tests.** (a) `test_mock_routes.py`: every `/server`, `/machine`, `/printer` and `/access` route
  and method of the mock, and every such address written in the dashboard, the backend, the notifier and `scripts/`, is in
  the list; every websocket `method` too (JSON-RPC name = the path with dots; an endpoint with several request types has
  `get_`, `post_` or `delete_` before its last part). Red today with exactly `/machine/save_config`,
  `/machine/files/upload`, `/server/files/content`, `/printer/config`, `/server/webcams/post_item`,
  `/server/webcams/delete_item` and `server.gcode_store.subscribe`. (b) Cameras: switching one off sends
  `POST /server/webcams/item`, removing one `DELETE /server/webcams/item?uid=…`, no «Not saved». (c) Backend: a Moonraker
  that answers 400 with `"message": "Unknown"` and a traceback holding `…exceptions.ServerError: Extrude below minimum
  temp\nSee the 'min_extrude_temp' config option for details\n\n\nThe above exception…` reaches the page as those two
  lines; a 200 answer passes unchanged; `/api/gcode` answers 400 with the text (today 200 «ok»). (d) SAVE_CONFIG refused:
  one request, «Failed: » with Klipper's words, no restart ring; answered 502: the ring; while printing the dialog says
  «A print is running: it will fail!» in the danger tone. (e) Opening a config file asks one address and gets no 404; a
  refused save shows the server's own text. (f) With the websocket open the console reads `/server/gcode_store` at most
  every 3 s. (g) An update error that quotes `~/printer_data/…` is shown as it is, «Klippy is printing» as «a
  print is running». (h) Importing a camera turned by 180° sets both flips; by 90° says that it can be added as another
  camera; every import ends with a message.
- [ ] **Step 3: backend.** `moonraker_error`: `error.message`; when that is «Unknown», the text of `error.traceback`
  after the last `ServerError: ` up to the first blank line. `proxy_moonraker` uses it on answers of 400 and above that
  are JSON; `_schedule_start_print`, `_klipper_gcode` and `/api/gcode` use it too, and `/api/gcode` passes the status on.
- [ ] **Step 4: dashboard.** The right addresses; `moonrakerError` with the same rule, for direct answers (port 80).
  `50-config-files.js` reads only `/server/files/config/<path>` and saves only through `/server/files/upload`. The console
  sends no subscription: its socket is live once open. `42-fans.js` asks only `configfile=settings`. SAVE_CONFIG: one
  request; a 4xx is a refusal; an answer, a 5xx or a cut connection is «sent» and calls `onRestart()`; `SaveConfigDialog`
  gets the print's state; `moonraker.saveConfig` goes.
- [ ] **Step 5: the words.** `/Klippy is printing|currently updating/i` in `56-system.js`, `/currently in use|is loaded/i`
  in `49-file-actions.js`.
- [ ] **Step 6: the mock** serves the real addresses, drops the invented ones, and can answer a command with «Unknown» and
  a traceback.
- [ ] **Step 7:** the tests of the area pass; release, changelog, build, commit.

### Task 2: The monitor when nobody answers

**Files:** `backend/monitor.py` (`_local_look`, `_ask_chain`, `_put_off_when_hidden`, the loop's «real_print check err»),
`frontend/src/app/55-ai-monitor.js` (`headerBadgeFor`, `describeDetector`, `stripKind`),
`frontend/src/app/59h-ai-monitor-settings.js` (`lookingText`); tests in `tests/backend/test_local_model.py`,
`test_monitor_ai.py`, `test_monitor_loop.py`, `tests/ui/ai_alarm_test.py`, `tests/ui/local_model_test.py`.

- [ ] **Step 1: failing tests.** (a) No service can answer, every look triggers the motion layer at score 95: a local
  PAUSE after three looks, the trigger starts no rest, no question is asked. The same with the online AI switched off.
  (b) The service answers again: the next doubt asks online. (c) A chain whose services all answer 404: `_online_ai_usable()`
  is false at once; with 400, 500, a timeout or an unreadable answer it is false after the second failure in a row, and a
  success in between starts the count again. (d) A question put off for the toolhead is asked after `HIDDEN_WAIT_S`
  (this changes the pinned check «a question that waited longer than 90 s is dropped»). (e) The badge and the strip with
  the status «AI: the print is not complete…» do not say «waiting for a print»; «Idle (state=paused)» is still a pause.
  (f) One «real_print check err» line for the same error repeated, one more after a recovery. (g) The AI page says that
  the whole bed is watched when the calibrated zone is on and the masks are off.
- [ ] **Step 2: `_local_look`.** One branch, `alone = not self._online_ai_usable()`, in place of the two for «off» and
  «unavailable»: a trigger that nobody is asked about starts no rest and clears no count; three «sure» looks outside a
  rest give `_local_verdict`. The rest after a verdict stays (pinned near l. 238 of `test_local_model.py`).
- [ ] **Step 3: `_ask_chain`.** 404 rests the service at once, like 401, 403 and a refused connection; any other failure
  rests it at the second in a row (one read timeout alone does not: pinned at l. 217). Same key and pause as today
  (`ai_quota`, `AI_QUOTA_PAUSE_S`).
- [ ] **Step 4: `_put_off_when_hidden`** asks after the wait, by the same path as «the head moved away».
- [ ] **Step 5: the badge.** Patterns anchored to the start of the monitor's own lines; a line that starts with «AI: » is
  never idle.
- [ ] **Step 6:** `python3 tests/backend/test_backend.py` in the background; release, changelog, build, commit.

### Task 3: AI services as they are today

**Files:** `backend/ai_services.py` (`PROVIDERS`, `SEES`, `chat`), `scripts/diagnose.py` (`SECRET_PATTERNS`),
`frontend/src/app/59l-ai-services.js`, `tests/ui/mock_server.py` (l. ~1833), `docs/GUIDE.md` (l. ~348), `docs/GUIDA.md`
(l. ~361), CLAUDE.md section 8 («Online AI services»); tests in `tests/backend/test_ai_services.py`,
`test_settings_detector.py`, `tests/ui/ai_services_test.py`, `ai_backups_test.py`.

Values read on the services' own pages on 22 Dec:

| Service | Changes |
|---|---|
| openai | `gpt-6-luna` for both; `max_completion_tokens` in place of `max_tokens`; no temperature |
| openrouter | monitor `google/gemma-4-31b-it:free`; logs unchanged |
| meta | name «Meta», base `https://api.meta.ai/v1`, key page `https://dev.meta.ai`, `muse-ember-1.1` for both, not free |
| together | `Qwen/Qwen3.5-9B` for both |
| fireworks | `accounts/fireworks/models/glm-5p3-flash` for both; key page `https://app.fireworks.ai/settings/users/api-keys` |
| groq, gemini, anthropic, mistral | unchanged |

- [ ] **Step 1: failing tests.** (a) `chat` for OpenAI sends `max_completion_tokens`, no `max_tokens`, no `temperature`.
  (b) A service that answers 400 «Use 'max_completion_tokens' instead» is asked again with that name (custom services
  too). (c) The room for the answer: `max_tokens` + 3000 for every service but Groq and custom, where it stays the number
  asked. (d) `sees_pictures` is True for `google/gemma-4-31b-it:free`, `gpt-6-luna`, `muse-ember-1.1`,
  `Qwen/Qwen3.5-9B`, `accounts/fireworks/models/glm-5p3-flash` and `accounts/fireworks/models/kimi-k3`, not True for
  `glm-5` and `deepseek-v4p1-flash`. (e) `diagnose.py` hides a key that starts with `LLM`.
- [ ] **Step 2:** the table, a key `"limit"` and a key `"room"` in `PROVIDERS` (default 3000), `chat` reads both.
- [ ] **Step 3:** the settings page drops its check for a service older than 1.104; the tests and the mock name the new
  models; the guide's examples too, in both languages; CLAUDE.md's quotas (Groq free: 10 a minute, 100 a day, 8K tokens a
  minute, 200K a day; GPT-4o mini ends on 14 January 2027).
- [ ] **Step 4:** release, changelog (say that no real call was made: no keys here), build, commit.

### Task 4: Progress and weights

**Files:** `frontend/src/app/45-print-progress.js` (`applyPrintObjects`), `47-files.js` (`formatFilamentWeight`,
`orderedFiles`), `71-desktop-pages.js` (l. ~327), `notifier/klippeye_notifier.py` (`printer_info`,
`PrinterReader.snapshot`), `backend/mqtt_bridge.py` (`PRINT_OBJECTS`, `build_state`), `backend/printers_peek.py`,
`backend/ai_verdict.py` (`real_print_check`), `backend/monitor.py`, `backend/klippeye_backend.py`; tests
in `tests/ui/print_info_test.py`, `tests/ui/files_search_test.py`, `tests/notifier/test_watcher.py` and
`test_integration.py`, `tests/backend/test_services.py`, `test_printers_peek.py`, `test_monitor_ai.py`.

**Interfaces:**
- Produces: `print_fraction(virtual_sdcard, metadata) -> float` in `backend/printers_peek.py` (standard library only),
  used by the MQTT bridge and by the notifier, which puts `../backend` on its path (task 8 imports `texts.py` the same
  way); `printFraction(sdcard, meta) -> number` in `45-print-progress.js` (a rule written twice: add it to CLAUDE.md's
  list); `filamentGrams(meta) -> number` in `47-files.js`.

- [ ] **Step 1: failing tests**, the same cases for the Python and the JavaScript rule: header of 1000 bytes, body to 11000:
  position 1000 → 0, 6000 → 0.5, 11500 → 1; no `gcode_start_byte` → `virtual_sdcard.progress`; `gcode_end_byte` equal to
  the start → `virtual_sdcard.progress`; position before the start → 0. Weights: `filament_weight_total` 4.2 → «4g»;
  only `filament_weights` [2, 3] → «5g»; only `filament_total` 1000 mm → 2.98 g → «3g», in the row, in the desktop panel
  and in the order «by weight». The monitor: 120 s into a print, nozzle at its target, a file whose first 10 % is the
  slicer's header, Klipper still at the first command: the real print has not started; at 2 % of the G-code it has; with
  the slicer's M73 that percentage still decides.
- [ ] **Step 2:** the formula (Moonraker's own): `(file_position - start) / (end - start)` within 0 and 1 when both
  bytes are known and `end > start`, else `virtual_sdcard.progress`. The notifier and the bridge also ask for
  `file_position` and read `/server/files/metadata?filename=` once per file. The same number in every place: the page, the
  notifications, MQTT, the other printers' cards, the monitor.
- [ ] **Step 3:** grams: the slicer's total, else the sum of its tools, else length × the section of a 1.75 mm filament
  × 1.24 g/cm³.
- [ ] **Step 4:** the estimates that use the progress (time left in the page, `{remaining}` in the notifier) start from
  the new number; release, changelog, build, commit.

### Task 5: Print card and Home

**Files:** `frontend/src/app/45-print-progress.js` (`PrintBigFigures`, `PrintProgressCard`), `css/45-print-progress.css`,
`47b-history.js` and its CSS (Statistics), `70-desktop-shell.js` (`printerStatePill`), `99-main.js`,
`40-printer-status.js`, `43-heaters.js`, `css/43-heaters.css`, `44-movement.js` (`PositionReadout`), `43a-temperatures.js`,
`45b-home-cards.js`, `45a-print-review.js`; tests in `tests/ui/home_cards_test.py`, `print_info_test.py`,
`history_test.py`, `desktop_test.py`, `temps_test.py`, `narrow_test.py`, `klipper_state_test.py`.

**Interfaces:**
- Produces: `figureParts(text) -> nodes` in `45-print-progress.js` (numbers as they are, everything else in `<small>`),
  used by Statistics too; `printerStatePill(printStatus, klipperState)`.

- [ ] **Step 1: failing tests.** (a) «45 s», «21 min», «3 h 47 min», «2 d 3 h», «14:32», «2:32 PM», «tomorrow 02:10» in
  the two big figures at 320, 360, 390 and 430 px, in Italian, US English, German, Russian and Japanese: `scrollWidth <=
  clientWidth`, no ellipsis. The same for the tiles of Statistics. (b) Paused: the card's title is «Paused». (c) Klipper
  in shutdown, startup, error or disconnected: the computer's top bar says so (danger for error and shutdown, neutral for
  the others), never «Ready». (d) Before the first reading the heaters show «–», the position «–», the badge of the bed
  and nozzle no 0.0°. (e) «How did it go?» shows only when a review waits. (f) The temperature chart in US English: no two
  labels of the time axis overlap; after a restart of Moonraker the line does not start from the zeros of its empty
  store. (g) A target of 205° stays on the reading's row at 390 px, for nozzle and bed. (h) Home opened at 390 px: the sum of
  the layout shifts stays under 0.05 during a print and under 0.1 at rest.
- [ ] **Step 2: figures.** The units smaller, 28 px on phones and 24 px at 320, less padding; sizes only from the
  design system's list.
- [ ] **Step 3: states and unknown values.** `cur` and `target` are null until read; `formatNumber` of null is «–»; the
  position tile the same; the pill reads the Klipper watch (`30-klipper-state.js`) that the page already has.
- [ ] **Step 4: the finished card.** The button follows the review's state (`usePrintReview` already reads it: share it,
  no second request); the space above it from the tokens.
- [ ] **Step 5: the chart.** Ticks further apart when their labels are wider; the leading samples that are all zero in
  every series are left out.
- [ ] **Step 6: the opening.** Home draws its cards when the print's state is known, or after 800 ms; «Next prints» keeps its
  place while its files are read.
- [ ] **Step 7:** retake the guide's pictures of Home at the end of the plan, not here; release, changelog, build, commit.

### Task 6: Shaper, calibration, macros, names with spaces

**Files:** `frontend/src/app/57b-shaper.js` (both dialogs, `saveAndApplyShaper` and its callers), `57c-wobblescope.js`,
`42-fans.js` (`fanGcode`, `stripFanPrefix`), `42a-devices.js`, `43a-temperatures.js` (`tempTargetGcode`),
`16a-printer-functions.js`, `13-capabilities.js`; `backend/printer_lights.py`, `backend/camera_calibration.py` (`jog`,
`_keep_motors`, `restore_idle`), `backend/routes_camera.py`, `backend/printer_macros.py` (`TEMPLATES`, the filament-change
wrapper, `set_wraps`), `backend/klippeye_backend.py` (`MACRO_MESSAGES`), `docs/GUIDE.md`, `docs/FEATURES.md` and their
Italian; tests in `tests/ui/shaper_test.py`, `peripherals_test.py`, `lights_test.py`, `temps_test.py`,
`tests/backend/test_calibration_auto.py`, `test_macro_catalog.py`, `test_services.py`.

**Interfaces:**
- Produces: `gcodeName(kind, name) -> string` in `13-capabilities.js` and `gcode_name(kind, name) -> str` in
  `printer_lights.py` (a rule written twice: add it to CLAUDE.md's list).

- [ ] **Step 1: failing tests.** (a) After «Save» of a shaper a dialog asks «Restart Klipper now?» and says why; «Restart»
  sends one restart, «Later» none; while printing there is no such question and the message says to restart after the
  print, before saving anything else. All three tools (Klipper, Shake&Tune, Wobblescope). (b) `gcodeName("fan_generic",
  "Chamber fan")` is `fan`; `("heater_generic", "chamber heater")` `heater`; `("output_pin", "Case light")` `Case`;
  `("temperature_fan", "mcu fan")` `mcu`; a one-word name unchanged; the same table in Python. (c) A refused jog of the
  calibration is followed by `G90`. (d) Twenty minutes without a calibration request put the idle timeout back; leaving
  the page does it at once. (e) No `G1 E` of `KLIPPEYE_UNLOAD_FILAMENT` or `KLIPPEYE_LOAD_FILAMENT` is longer than 45 mm
  with a length of 80 or 300, and they add up to the length. (f) The macros KlippEye writes hold no `RESPOND`; the
  filament change is still recognised by the notifier (`FILAMENT_TAG`).
- [ ] **Step 2: names.** Klipper registers the last word for `fan_generic`, `heater_generic`, `led` and its relatives,
  `filament_switch_sensor`, `filament_motion_sensor`, extruders; the second word of the section for `output_pin`,
  `pwm_tool`, `pwm_cycle_time`, `servo`, `temperature_fan`. Check both lists in Klipper's `extras/` before writing them.
- [ ] **Step 3: the shaper.** The dialog reuses the restart the page already has (`restartKlipper` of the Klipper watch);
  the two texts lose «no restart needed» and say that Klipper writes its old values back at the next SAVE_CONFIG until it
  restarts. After a measurement the same dialog covers Klipper's own pending pick.
- [ ] **Step 4: calibration.** `jog` sends `G90` when its script is refused; one daemon `threading.Timer` restarted at
  each action, 20 minutes; a small POST when the page is left.
- [ ] **Step 5: macros.** Moves of at most 45 mm in a Jinja loop; `{action_respond_info("…")}` in place of `RESPOND` in the
  templates, in the wrapper and in the advice given for the person's own macros.
- [ ] **Step 6:** release, changelog (macros already written: save them again from the page), build, commit.

### Task 7: Commands say what happened

**Files:** `frontend/src/app/12-api.js`, `46-console.js` (`sendFromConsole`), every caller of `fireGcode`, `onGcode` and
`sendBackendGcode` (`grep -n "fireGcode(\|onGcode(\|sendBackendGcode(" frontend/src/app/*.js`), `45-print-progress.js`
(`usePrintControls`), `42-fans.js` (`FanSlider`, `FanControl`), `43-heaters.js` (`useTemperatureDialog`),
`48b-queue.js`, `20-ui-primitives.js`, `59h-ai-monitor-settings.js`, `30-klipper-state.js` (emergency stop),
`59g-printer-functions.js` (l. 463), `47d-maintenance.js`, `45b-home-cards.js`, `42a-devices.js`,
`59f-camera-calibration.js` (`ShapeHandles`); `backend/print_schedule.py`, `backend/klippeye_backend.py`
(`_schedule_start_print`); docs of the queue; tests in the UI files of each area and
`tests/backend/test_print_schedule.py`.

**Interfaces:**
- Produces: `runGcode(script, done = "") -> Promise<boolean>` in `12-api.js`: sends once; shows `done` when Klipper
  answers, or after `GCODE_SAID_MS` (700) while it is still working; a refusal shows «Failed: » and Klipper's words, also
  after `done`; a proxy timeout is not a refusal (`sendLongGcode`'s rule). `onGcode(script, done)` has the same signature
  and also echoes the lines in the console, without an invented «ok». `fireGcode` stays only for what must be silent (the
  prompt's `action:prompt_end`).

- [ ] **Step 1: failing tests.** (a) Extrude, a macro, a mesh action, a pin, park, home, «Turn off the heaters», the
  vibration profile, refused with 400: «Failed: » with the words, no success message, no «ok» in the console. (b) The same
  commands accepted: one request each and the success message; one answered after 3 s: the message within a second, no
  second one. (c) Pause, Resume and Cancel: the button is disabled and says «Pausing…» (and so on) until the answer or
  the new state, a second tap sends nothing. (d) The fan slider: `pointercancel` during a drag, then a tap elsewhere:
  nothing sent. The number box: typing 80 and Enter sends one command, leaving it empty sends none. (e) The temperature
  window: an empty box, letters or a number over the heater's `max_temp` keep «Set» disabled; a refusal is shown. (f) The
  queue with `automatic_transition` off (Moonraker's default): no «Add and print», no «Running»; «Print the next one» is
  disabled while a job prints and starts one job when idle; with it on, today's texts. (g) A scheduled print whose start
  times out is «started»; one refused is «missed» with the reason. (h) «Learn now», «Import» and «Forget» show their
  message, and any script error on a page fails its test. (i) Emergency stop is sent in the same tick as the confirm. (j)
  «Restart Klipper now» and maintenance «Remove» refused: a message. (k) «Cool down» asks when the print's state cannot be
  read. (l) A pin's slider dragged twice keeps the last value; the calibration's size dots end on the last value sent.
  (m) The queue's «Down» while another row leaves moves the row that was tapped.
- [ ] **Step 2: `runGcode`** and the callers. The heaters and lights that went through `/api/gcode` use it too.
- [ ] **Step 3: the fan, the temperature window** (the same check as `TempTargetDialog`: one function for both).
- [ ] **Step 4: the queue.** `automatic_transition` from `/server/config` (`result.config.job_queue`), read once with the
  components. Moonraker's rule: with it off the queue is always «paused» and `start` prints one job, only when the
  printer is free; adding a job never starts a print. The guide says how to switch it on in `moonraker.conf`.
- [ ] **Step 5: the schedule.** `ReadTimeout` on the start counts as started.
- [ ] **Step 6: the rest** of finding 68; `toast.error` and `toast.success` become `toast.action` and `toast.notice`; the
  UI tests' page helper (`tests/ui/lib.py`) fails on a page error.
- [ ] **Step 7:** `traffic_test.py`; release, changelog, build, commit.

### Task 8: MQTT and notifier

**Files:** `backend/mqtt_client.py`, `backend/mqtt_bridge.py`, `backend/texts.py`, `notifier/klippeye_notifier.py`
(`MESSAGES`, `HEATER_NAMES`, `message_text`, `fill`, the senders), `frontend/src/i18n/*.json`, `frontend/tools/i18n.py`
(`backend_texts`); tests in `tests/backend/test_services.py`, `tests/notifier/test_watcher.py`, `test_services.py`,
`tests/ui/mqtt_test.py`.

**Interfaces:**
- Consumes: `texts.bt`, `texts.btn`, `texts.LANGUAGES` (standard library only: the notifier imports them from
  `../backend`).
- Consumes from task 4: `print_fraction`, and the file's metadata in the notifier and in MQTT's status.
- Produces: `remaining_seconds(print_duration, fraction, filament_used, metadata)` in `backend/printers_peek.py`, the twin of
  `estimateRemainingSeconds`; `MESSAGES`, one table of English texts `{key: btn("…")}`; `message_text(config, language, key)` unchanged for
  its callers.

- [ ] **Step 1: failing tests.** (a) A retained «pause» delivered at the subscription does nothing; the same message not
  retained pauses once. (b) A broker that stops answering: after one and a half keep-alives the client closes and
  connects again. (c) While a pause waits for its macro the client still answers and a light command goes through; a
  second pause waits its turn. (d) Every message in Dutch, Czech, Japanese and Turkish differs from the English one; the
  ten languages of today keep their words. (e) Telegram, Discord and Pushover answering 400 or 413 to a photo get the
  text alone; 401 does not. (f) An e-mail has `Date` and `Message-ID`. (g) A Chinese text that ends with «：» and has
  nothing after it loses the colon. (h) The time left in a notification and on MQTT is the one Home shows.
- [ ] **Step 2: MQTT.** The retain bit reaches `on_message`, which ignores retained commands; PINGRESP counts as life;
  pause and resume run in one worker thread.
- [ ] **Step 3: the texts.** Move the ten languages' sentences that the dictionaries lack into them, word for word; write
  the missing Dutch, Czech, Japanese and Turkish ones; delete the tables. Where the two differ today, the dictionary wins.
  `i18n.py` reads the notifier too. When the dictionaries cannot be read the English text goes out.
- [ ] **Step 4: the time left.** One rule for the notifier and MQTT, the page's.
- [ ] **Step 5:** the senders; release, changelog, build, commit.

### Task 9: What the monitor learns

**Files:** `backend/routes_monitor.py` (`api_recording_label`, `api_print_review_answer`), `backend/recorder.py`
(`set_label`), `backend/labelled_prints.py` (`_json_lines`), `backend/print_zone.py` (`objects_from_gcode`),
`backend/camera_markers.py` (`iter_extrusions`), `backend/personal_layer.py` (`train`),
`frontend/src/app/59e-recordings.js` (`RecordingDetail`); tests in `tests/backend/test_personal_layer.py`,
`test_recorder_masks.py`, `test_bed_and_shift.py`, `tests/ui/recordings_test.py`.

- [ ] **Step 1: failing tests.** (a) Through the route: label «ok», then `null`: the copies under `rec/<id>/` are gone and
  the layer trains again. (b) `outcome: "failed"` without `failed_at` on a review linked to a recording: the recording is
  «failed» with `failed_at` None and gives no example at all; «failed before this part» still means the whole part. (c)
  `frames.jsonl` with half a last line: the print is found with its other pictures. (d) A hollow 100 mm square drawn with
  four moves gives one object at least 98 mm wide and deep. (e) The layer's «measured» numbers come from prints that were
  not in the training: with two prints whose pictures are copies of each other, none of the held-out print's keys is in
  the training part. (f) The detail of an ended recording is read once, a running one every 30 s.
- [ ] **Step 2:** (a) forget the copies whenever the label has no outcome; (b) `set_label(sid, "failed", None)` accepted;
  a moment outside the recording is still refused.
- [ ] **Step 3: the zone.** Points every 5 mm (`GRID_MM`) along each extruding move. Time a 100 MB file before and after:
  no more than a third slower, memory unchanged.
- [ ] **Step 4: the layer.** Hold out whole prints (the key's `rec/<id>/` or `rev/<id>/`), one in five and at least one;
  with fewer than three prints say «not measured» instead of a number.
- [ ] **Step 5:** `ml/tests/test_tools.py` and `scripts/replay.py` still read a failed print without a moment; release,
  changelog, build, commit.

### Task 10: Port 80 and HTTPS

**Files:** `scripts/web_front.py` (`site_text`, `main`, `restore`), `backend/klippeye_backend.py`
(`PROXY_REQUEST_SKIP`, `_https_settings`, `_https_apply`), `backend/https_relay.py` (`ensure_certificate`),
`frontend/src/app/31b-printers.js` (`KLIPPEYE_PORT`), `59d-access-settings.js`; tests in
`tests/backend/test_services.py`, `test_access_network.py`, `tests/e2e/e2e_test.py`, `tests/ui/web_address_test.py`.

- [ ] **Step 1: failing tests.** (a) The proxy sends Moonraker no `X-Forwarded-For`, `X-Real-IP` or `X-Forwarded-Proto`;
  the generated site sends none to Moonraker either, and still sends `X-Forwarded-For` to KlippEye. (b) In the generated
  site every copied location and every block towards Moonraker sets `Cookie $klippeye_cookie`; with a real nginx, a request
  with `a=1; klippeye_session=x; b=2` arrives as `a=1; b=2`. (c) Without `/proc/net/if_inet6` the site has no `[::]`
  line, also with HTTPS. (d) `restore` after a plugin added an `include` to the moved page: the include stays and the page
  listens on 80 again. (e) A certificate made now is valid at most 825 days and has `serverAuth`; one with less than 60
  days left, or with more than 825, is made again at the start; a good one is kept. (f) `https.json` holding `[]` or
  `"x"`: the service starts with HTTPS off. (g) A KlippEye on port 8086: the page's links and commands name 8086.
- [ ] **Step 2: the site.** A `map $http_cookie $klippeye_cookie` that takes `klippeye_session` out, used where the token
  is already cleared. IPv6 lines only when the kernel has IPv6.
- [ ] **Step 3: `restore`** puts the kept copy's `listen` lines back into the present file, one by one; when the file is
  gone or the number of lines differs it copies the kept one, as today.
- [ ] **Step 4: the certificate.** 800 days, `extendedKeyUsage=serverAuth`; `ensure_certificate` checks the dates; behind
  nginx a new certificate runs `web main` again, as `api_https_set` does.
- [ ] **Step 5: the port** from `/api/web`'s `port` in the three places that assume 8085.
- [ ] **Step 6:** e2e and a real nginx when there is one; release, changelog (port 80: run `klippeye web main` once),
  build, commit.

### Task 11: Debian 11 and 13, recovery

**Files:** `backend/klippeye_backend.py` (l. 905 and 2265, `send_from_directory`), `backend/wobblescope.py` (l. 43),
`backend/local_model.py`, `models/base/model.onnx`, `ml/onnx_tidy.py` (new) and the export in `ml/`, `scripts/klippeye`
(`update`), `ci/requirements-debian11.txt`, `ci/requirements-debian13.txt` (new), `.github/workflows/tests.yml`,
`release.yml`; tests in `tests/backend/test_local_model.py`, `test_wobblescope.py`, `ml/tests/test_tools.py`,
`tests/e2e/e2e_test.py`.

**Interfaces:**
- Produces: `onnx_tidy.portable(src: str, dst: str) -> None`: HardSigmoid written as Add, Clip and Mul with the limits as
  attributes, opset 10.

- [ ] **Step 1: failing tests.** (a) The app's icons and a plugin's page with Flask 1.1.2: 200. (b)
  `models/base/model.onnx` has no HardSigmoid node; on the pictures of `ml/tests` the logit and the embedding of the new
  file equal the old one's to four decimals with OpenCV 4.6. (c) A `socket.timeout` from Wobblescope reads «did not
  answer in time» on Python 3.9. (d) e2e, the damaged git of the `blackout` scenario: `klippeye update --force` ends with
  a working checkout on the channel's version, the person's data untouched; without `--force` the message names the
  damage and that command; without internet it still says so.
- [ ] **Step 2: the model.** The tool, the same weights and the same `version` in `model.json`; `local_model.py` asks for
  the outputs `logit` and `embedding` by name when they are there. The export in `ml/` runs the tool.
- [ ] **Step 3: `update --force`.** When the fetch fails and the repository is damaged (`git rev-parse HEAD` or
  `git fsck --connectivity-only` fails): `git clone --no-checkout` of the same address and branch in a folder next to it,
  its `.git` takes the place of the damaged one only when the clone is complete, then the usual reset.
- [ ] **Step 4: CI.** The backend and notifier job also runs with the versions of Debian 11 (Python 3.9, Flask 1.1.2,
  numpy 1.19.5, OpenCV 4.5.1) and Debian 13 (Python 3.13, Flask 3.1, numpy 2.2, OpenCV 4.10). `release.yml` pins
  `actions/checkout` to the commit `tests.yml` uses.
- [ ] **Step 5:** release, changelog, build, commit.

### Task 12: Forms keep what is typed

**Files:** `frontend/src/app/59t-settings-widgets.js`, `47b-history.js` (`HistoryNote`), `59n-notify.js`
(`NotifyTextField`), `46-console.js` (the filters), `59g-printer-functions.js` (`MacroField`), `59s-materials.js`, `59d-access-settings.js`,
`44b-z-offset.js`, `59k-setup-guide.js`, `51-config-editor.js`, `49a-gcode-viewer.js`; tests in `tests/ui/history_test.py`,
`notifications_test.py`, `console_test.py`, `macros_test.py`, `settings_test.py`, `access_test.py`, `zoffset_test.py`,
`setup_test.py`, `editor_test.py`, `gcodeviewer_test.py`.

**Interfaces:**
- Produces: `useCommitOnLeave(commit)` in `59t-settings-widgets.js`: the rule `TextSetting` already has (save on blur and
  when the field leaves the page), used by the five fields.

- [ ] **Step 1: failing tests.** (a) A note typed in the history, then Escape, or the phone's back: saved once; the same
  for a notification text, a console filter, a macro field, a material. (b) Rename a material and tap its temperature:
  the field keeps the focus. (c) Enter in each password field sends the form. (d) «210,5» in a material and in an
  offset is 210.5. (e) Two quick Z-offset steps send their sum. (f) Escape while typing in the guided set-up, or with a
  question open, does not close it. (g) A file renamed or deleted from the desktop's list: the open editor follows the
  new name, or says that the file is gone and does not write it again. (h) The arrow keys in the G-code viewer stop at the
  last layer. (i) «Confirm print» with six warnings and the maintenance dialog at 320 x 568 and 844 x 390: the card stays
  inside the screen and its last button can be scrolled into view and pressed.
- [ ] **Step 2:** the shared rule and the five fields; the key of a material row without its name.
- [ ] **Step 3:** the password fields inside a `<form>`; one number reader for a decimal comma
  (`parseDecimal(text)` in `11-utils.js`).
- [ ] **Step 4:** the other items; finding 92: every `.confirm-card` at most as tall as the screen less its margins, and
  scrolling inside, as `.modal-card` does (`css/30-dialogs.css`); release, changelog, build, commit.

### Task 13: Pages that tell the truth, lightness

**Files:** `frontend/src/app/56-system.js` (`HostCard`, `UpdatesCard`, `McuCard`), `31a-power-menu.js`,
`20b-uploads.js` (`useUploads`), `59-settings.js` (`settingsSummary`), `47b-history.js`, `47-files.js` (l. 20),
`16a-printer-functions.js` (l. 23), `20-ui-primitives.js` (`ToastHost`), `41-camera.js` (lights), `58-bed-mesh.js`,
`46-console.js` (websocket retry); tests in `tests/ui/software_test.py`, `klipper_state_test.py`, `upload_test.py`,
`watchdog_test.py`, `settings_test.py`, `history_test.py`, `traffic_test.py`, `a11y_test.py`, `tests/test_look.py` (or a
new small check for the syntax).

- [ ] **Step 1: failing tests.** (a) Moonraker down: Host and Updates show the reason and «Retry»; a retry that works
  shows the card. (b) An MCU that Klipper reports as lost (shutdown with «Lost communication with MCU», or an object with
  no `mcu_version`) is not «Connected». (c) While printing, the power menu warns for Klipper, firmware, the klipper
  service, restart and shutdown of the Raspberry, not for Moonraker, KlippEye, the camera or the notifier. (d) During an
  upload the page does not reload (`holdPage`); after it, it may. (e) «Home Assistant / MQTT» in the menu shows its own
  state: off, connected, or not connected. (f) An open history page asks for one job every 30 s, and for the list only
  when that job changed. (g) No regular-expression lookbehind in `frontend/src/app/*.js`. (h) A toast is inside a
  `role="status"` region that is there before the message. (i) Two lights: one request each 1.5 s, also in full screen.
  (j) The mesh page reads the mesh when it opens and when Klipper says it changed, not whole every 2.5 s. (k) On port
  8085 the websocket that does not exist is tried again at most every 60 s. (l) With 400 files the Files page draws 60 and
  offers the others; sorting by print time asks one request for each folder. (m) With 300 configuration files or 400 timelapse
  videos the page at rest builds no date formatter (count them in the test).
- [ ] **Step 2:** the fixes in that order. The two split rules without lookbehind keep the same results on the examples of
  their tests; `printer_lights.py` and `printer_macros.py` hold the same rule: keep them equal.
- [ ] **Step 3:** `traffic_test.py` with the numbers lowered to what is measured now; release, changelog, build, commit.

### Task 14: Languages

**Files:** `frontend/src/app/53-ai-markdown.js`, `53-ai-views.js`, `54-logs.js`, `56-system.js`, `59a-detector-settings.js`,
`59b-software-settings.js`, `59v-camera-settings.js`, `57-calibration.js`, `43a-temperatures.js` (l. 490), `45-print-progress.js`, `71-desktop-pages.js`, `46-console.js`,
`59d-access-settings.js`, `48d-schedule.js` (l. 98), `59g-printer-functions.js`, `59k-setup-guide.js`,
`59m-macro-settings.js`, `59w-network-settings.js` (`ZeroTierGuide`), `59j-help.js`; `backend/klippeye_backend.py` (l. 1267, `LOGS_PROMPT_ONE`, `LOGS_PROMPT_ALL`,
`api_logs_analyze`); `frontend/tools/i18n.py`, `src/i18n/*.json`; tests in `tests/ui/tools_test.py`, `numbers_test.py`,
`schedule_test.py`, `settings_test.py`, `tests/backend/test_services.py`.

- [ ] **Step 1: failing tests.** (a) `i18n.py check` knows «avviso», «avvisi», «nota», «note», «voce», «voci»,
  «precedente», «predefinito», «foto/s», «ESITO» as Italian and reads literals in single quotes and templates too: red
  with the places of finding 47. (b) In German: the log report's chips, colours and counts are there, in German; the
  print card says the German word for «Layer»; no English «Console», «Download», «Password» twice, «default: », « PARAM».
  (c) A log date of 5 October in US English starts with 10. (d) «API key not set» in German opens the key's
  instructions. (e) In US English the schedule's shortcuts say «Tonight 11:00 PM» and «Tomorrow 7:00 AM». (f) The
  network guide names «Member Devices» and «Authorize». (g) The help's «Home Assistant» chapter says in a whole sentence
  that commands (pause, resume, lights) work only when switched on (today it shows a switch's caption). (h) One job waiting in
  the queue is written in the singular. (i) In German an endstop that is not pressed says «Offen» and the heaters' table says «Leistung».
- [ ] **Step 2: the log report.** The prompt asks for the fixed words `ERROR`, `WARNING`, `INFO` at the start of each
  point and for the text in the person's language; the page translates the words. The backend answers `configured: false`
  as today and the page reads that, not the words. All its errors go through `bt()`.
- [ ] **Step 3: the words** through `tx()` in 13 languages; units with the languages' own forms (`formatUptime`, «5 min»,
  «3 pkg»). «Home», «Files» and «Host» stay as they are (1.198.14).
- [ ] **Step 4: the dates.** The log list sends the timestamp; the page writes it with `LOCALE`.
- [ ] **Step 5: ZeroTier** as it is today (docs.zerotier.com, 22 Dec): log in at central.zerotier.com, name an
  organization and choose the free plan (10 devices, one network); the network is already there: «Networks», open it,
  copy the 16-character Network ID; `zerotier-cli join`; «Member Devices», the device, the three dots, «Authorize»; its
  address is the «ZT IP» on the same page.
- [ ] **Step 6:** finding 71's other lines (the button at the top, decimal separators in the two lists, the group colour's
  name that matches what it is); release, changelog, build, commit.

### Task 15: The look

**Files:** `frontend/src/css/00-tokens.css`, `90-looks.css`, `70-desktop.css`, `47c-timelapse.css` (l. 73), `41a-cameras.css`,
`42-fans.css`, `45-print-progress.css`, `48b-queue.css`, `65-settings.css` and the files of finding 72; `59-settings.js`,
`59o-appearance.js` (the previews of the looks), `56-system.js` (`UpdatesCard`), `49-file-actions.js` (l. 226), `50b-config-files-card.js`,
`15-live.js` (the pill), `frontend/src/index.html`, `19-layout.js` (the first paint); tests in `tests/ui/theme_mode_test.py`, `desktop_test.py`, `visual_test.py`, `look_small_test.py`,
`narrow_test.py`, `radii_test.py`, `tests/test_look.py`, `tests/test_colours.py`.

- [ ] **Step 1: failing tests.** (a) In the 14 looks, dark and light: the third text colour on the brightest point of the
  page's own background and on the cards is at least 4.5; the status colours as text on their soft background too (a
  test with the painted pixels, one page per look). (b) At 1100 px while printing, in Italian, Spanish and Russian, the
  state and the last tab do not overlap. (c) In every look a warning bar and a danger bar have their own colour, not the
  accent. (d) The timelapse save bar's background is opaque. (e) Every `var(--oui-…)` used in the CSS and in the
  JavaScript exists. (f) On the computer, number fields have no native arrows. (g) No button's text is wider than its
  box in German at 360 and 1100 px. (h) With «Light» chosen, and with «As the device» on a light device, `data-mode` is on
  `<html>` before `<body>` exists. (i) The name in the phone's top bar is whole at every width from 320 to 700 px. (j) During a
  print no text of the AI strip and no button of the queue covers another at 320, 360 and 390 px, in 13 languages.
- [ ] **Step 2: contrast.** The third text colour per look, by the smallest change of lightness; the status colours only
  in light mode where they fail.
- [ ] **Step 3: the rest of finding 72**, one by one, with the tokens; the pictures before and after go in the report.
- [ ] **Step 4: the first paint.** Mode and look read in the head of the page; the logo while the page loads, after 400 ms.
- [ ] **Step 5: finding 74**: the two names that do not exist (`--oui-line`, `--oui-text-1`) become `--oui-stroke` and
  `--oui-text`; the rule written twice once.
- [ ] **Step 6:** release, changelog, build, commit.

### Task 16: Keyboard and screen readers

**Files:** `frontend/src/app/20-ui-primitives.js` (`SectionTitle`, `CardHeader`), `42-fans.js` (`FanLockBar`,
`FanSlider`), `44-movement.js` (`JogPad`), `59m-macro-settings.js` (`ColorWheel`), `59f-camera-calibration.js` (`Loupe`),
`45-print-progress.js`, `58-bed-mesh.js`, `57-calibration.js` (`ParamDialog`), `45b-home-cards.js`, `48e-mmu.js`,
`51-config-editor.js`, the CSS of the three fields without focus; tests in `tests/ui/a11y_test.py`,
`dialogs_back_test.py`.

- [ ] **Step 1: failing tests.** With the keyboard only: (a) every focusable field shows a visible focus; (b) the fan's
  lock toggles with Space and holds the same rule as the finger; (c) the pad's home button homes with Enter, the ring's
  arrows move with Enter and have names («X +10»); (d) the colour wheel follows the arrow keys; (e) the magnifier opens
  and closes with Enter and Escape. By name: (f) progress bars have `role="progressbar"`, `aria-valuenow` and a name; the
  fan slider `role="slider"` with its value; the 3D mesh an image's name; each macro field its label; the print's
  «Recent files» button its name. (g) Card titles are `h2`; buttons of the multi-material list are buttons in a list.
- [ ] **Step 2:** the fixes; nothing looks different except the focus ring. Fan, pad and home keep every rule of the
  finger (hold times, locks).
- [ ] **Step 3:** release, changelog, build, commit.

### Task 17: Android app 1.10.5

**Files:** `android/app/src/main/java/com/klippeye/app/MainActivity.kt` (`setUpWebView`, `shouldOverrideUrlLoading`),
`PushSettings.kt`, `Printers.kt`, `NtfyListenerService.kt`, `android/VERSION`, `android/README.md`;
`frontend/src/app/52-image-viewer.js`, `59j-help.js` (l. 277); tests: the app's unit tests, `tests/ui/app_test.py`.

- [ ] **Step 1: failing tests** (JVM, run by CI). (a) Removing a printer forgets its topics. (b) Two printers on the same
  ntfy server with different tokens: each topic is read with its own. In the page: (c) inside the app the image viewer has
  no «Open in a new tab»; (d) the guide's camera chapter does not speak of two fingers when the app cannot zoom.
- [ ] **Step 2:** the connections are grouped by server and token. Pinch to zoom stays off in the app: only the text
  changes, and the full-screen camera has its own zoom.
- [ ] **Step 3:** `android/VERSION` 1.10.5 and its code; `apk/version.json` is GitHub's, never by hand; release,
  changelog, build, commit. Not checked here: no Android SDK, so CI compiles and runs the unit tests.

### Task 18: Documents and `ml/` runbooks

**Files:** `docs/GUIDE.md`, `docs/GUIDA.md`, `docs/FEATURES.md`, `docs/FUNZIONI.md`, `README.md`, `SECURITY.md`,
 the dashboard's texts that say what leaves the Raspberry, `CONTRIBUTING.md`, `frontend/DESIGN.md`,
`android/README.md`, `ml/README.md`, `ml/LEGGIMI.md`, `ml/TRAINING-NOTES.md`, `ml/KlippEye_local_model.ipynb`,
`ml/KlippEye_kaggle.ipynb`, `.github/ISSUE_TEMPLATE/feature_request.md`, `systemd/`'s description of the notifier; tests in `tests/test_docs.py`.

- [ ] **Step 1: failing tests.** (a) Every service of the notifier (`notify_channels.py`) and every provider group (AI,
  Firebase, MQTT, GitHub for the app) is named in the guide's list of what leaves the Raspberry, in both languages, with
  «a picture» for the four that get it. (b) No document says that no picture leaves with the local model only, without the
  exception of the notifications.
- [ ] **Step 2:** the texts of findings 61, 62 and 80; the English first, then the Italian.
- [ ] **Step 3: `ml/`.** The training notes start from the current model (`train.py` refuses the file they name); the
  notebook linked from the English README is in English and describes today's rule for doubtful pictures; the Italian one
  is linked from the Italian page.
- [ ] **Step 4:** the guide's pictures again (`tests/ui/docs_screenshots.py`), both languages: tasks 5, 7, 14 and 15
  changed the pages; look at every one. Release, changelog, build, commit.

### Task 19: Leftover code

**Files:** `frontend/src/app/19-layout.js` (l. 60 to 130), `16a-printer-functions.js`, `frontend/build.py` («sviluppo»),
the files whose header comments name old pages, the hidden empty blocks of finding 79; the tests that pin what goes.

- [ ] **Step 1:** check each item against `docs/superpowers/plans/2026-12-17-remove-old-release-compat.md` («kept on
  purpose») and against the owner's only install; list what goes and why.
- [ ] **Step 2:** delete; `python3 -m vulture` and a search for each name first (a name used only through a spread looks
  unused: build and load the page).
- [ ] **Step 3:** every UI test; release, changelog, build, commit.

### Task 20: Printers different from the owner's

**Files:** `frontend/src/app/42-fans.js` (`CONTROLLABLE_FANS`, `fanLabel`, `fanGcode`), `43a-temperatures.js` (`TEMP_OBJECT`,
`tempTargetGcode`, the highest temperatures), `43-heaters.js`, `45b-home-cards.js` («Cool down»), `13-capabilities.js`
(`axisLimitsFrom`, `loadCapabilities`), `41-camera.js` (`CameraWebRtc`), `49-file-actions.js`, `47b-history.js`,
`71-desktop-pages.js` and `48c-spoolman.js` (the file's materials), `62c-host-warnings.js`, `30-klipper-state.js`,
`scripts/diagnose.py`, `scripts/install.sh`, `backend/klippeye_backend.py` (`PRINTER_TEMP_OBJECT`,
`printer_extras`), `backend/printer_macros.py` (load and unload), `docs/FEATURES.md` and its Italian; tests in `tests/ui/peripherals_test.py`, `temps_test.py`, `cameras_test.py`, `tests/backend/test_services.py`,
`test_macro_catalog.py`.

- [ ] **Step 1: failing tests.** (a) `fan_generic Chamber fan` has its slider and sends `SET_FAN_SPEED FAN=fan SPEED=…`; a
  `heater_fan` has none; `fan_generic electronics_compartment_fan` is not called «Part Fan». (b) `heater_generic Chamber
  heater` and `temperature_sensor Electronics box` are in the temperatures card; the heater refuses more than its
  `max_temp` and «Set» sends `SET_HEATER_TEMPERATURE HEATER=heater TARGET=…`; `printer_extras` takes both names. (c) With
  `axis_minimum` -100 and `axis_maximum` 100, «X» to -50 sends `G1 X-50` and 200 becomes 100. (d) The nozzle's two
  commands hold `T0`; «Cool down» sends `TURN_OFF_HEATERS`; the load and unload macros read the extruder in use. (e) The
  WebRTC page answers 502: «Camera not reachable…» and no frame; it answers again: the frame is there in a few seconds. (f) `filament_type`
  `["PLA","PETG","PLA"]` (a text, as Moonraker sends it) reads «PLA, PETG» in the four places, and the spool card says
  nothing when its spool is one of them. (g) `missing_klippy_requirements: ["pause_resume"]`: the System page says that Pause
  and Cancel do not work without `[pause_resume]`, with the dot on the tab; a Moonraker warning with line breaks shows no
  «<br/>». (h) Moonraker answers 401 to everything: a banner says to add the address to `trusted_clients`, and goes when
  it answers again; KlippEye's own 401 still opens the sign-in page.
- [ ] **Step 2: fans and names.** A `fan_generic` can be changed unless it is shown as «Hotend Fan» or «Drivers Fan»;
  `heater_fan` and `controller_fan` stay read-only (Klipper refuses `SET_FAN_SPEED` for them). Both rules for the
  temperatures take a name with spaces and still hide the ones that start with `_`.
- [ ] **Step 3: limits.** From Klipper's `toolhead.axis_minimum` and `axis_maximum`, for every kinematics.
- [ ] **Step 4: the camera.** Only for a page of the dashboard's own address: asked once before the frame is opened, again
  every `CAMERA_RETRY_MS` while it does not answer, never while it works.
- [ ] **Step 5: materials.** One helper turns Moonraker's text (a name, or a JSON list) into its different names.
- [ ] **Step 6: what printer.cfg lacks.** Three rows in the card of Moonraker's warnings, the same line in `diagnose.py` and in
  «Before you start» of the guide.
- [ ] **Step 7: a Moonraker that refuses.** A state of its own in the watch and its banner, a line in `diagnose.py` and at the end
  of the install.
- [ ] **Step 8:** release, changelog, documents, build, commit.

### Final review

- [ ] The whole suite, the install test, the simulated printer: each finding from 1 to 91 checked again where it was seen.
- [ ] One review of the whole change by a fresh reviewer (opus); its fixes in one last release.
- [ ] CLAUDE.md section 8: this plan's line, the open PRs line, what was not checked on real hardware.

## Left on purpose

Small things seen while working and left as they are: each needs a rare coincidence, or changes nothing on a print. None moves
the printer by itself or hides a monitor that does not see.

**Monitor and learning**
- With 3 to 9 judged prints, «right N%» can rest on a single print kept out for the test.
- A print split in two by a restart, or recorded from the middle, counts as two.
- An alert that arrives while an ended recording is open shows when it is opened again.

**Commands and pages**
- What Klipper answers more than 10 s after a command (a G28 that fails late) is only in the console.
- On port 80, when Moonraker restarts while the tab is hidden, a queue already on screen keeps the old setting until the page is left.
- With Moonraker frozen, not stopped, the System cards say «Loading» for about 27 s.
- An old print deleted from elsewhere leaves an open history at its next change.
- The editor follows a rename only when it is made from the same page; a file deleted and put back stays «deleted» in its open editor.
- A browser set in English drops a comma typed in a number box.
- A number typed in Tune goes out on Enter or when its box loses the focus: a swipe to another page with the box still in focus drops it.
- Escape with «Delete the key?» open goes back a page instead of closing the question.
- A negative length in the filament macros does not move, and does not say so.
- Two arrow keys held together on a fan slider can send a second command. A finger still on the slider when the fans lock sends its value when lifted.
- A camera page of the printer that sends the browser elsewhere, or takes over 8 s, reads «Camera not reachable».

**MQTT**
- A light pressed during a long pause holds the reading of MQTT up to 15 s.

**Installation, port 80 and HTTPS**
- `klippeye web main` run for a second printer serves the first one.
- A location that comes from an nginx `include` file is copied without being checked.
- With another program on port 443, `klippeye web main` runs again at each start.
- A power cut between the last two steps of an update leaves git without its index: `klippeye update --force` puts it right.
- A personal model made with an older `ml/train.py` does not load on Debian 11.

**App**
- Removing a printer in the very moment it answers can leave «connected» on it until the next start.
- «Restore the initial values» also empties the app's list of printers.
- Two messages of one topic in the same second can show the first one again, once, after a restart.

**Texts, look and tests**
- `i18n.py` would refuse a new English text made only of «note»; one Portuguese form («está a pôr») slips through its rule.
- At 320 px, in Dutch with the look Phosphor, two tab names are 1 px apart.
- The check that every figure fits its box runs in 5 of the 14 languages. Moving a newly trained model into place (`ml/train.py`) has no test.
