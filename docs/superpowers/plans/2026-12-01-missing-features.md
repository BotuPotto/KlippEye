# Missing features Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close 13 of the 16 items the owner collected on 1 Dec 2026 from earlier chats: two leftovers of the look, eight
missing features, four universality gaps, two Home and usage items. Three more (tap count, power off after a print, bed slingers) are optional and wait at the end.

**Architecture:** Each task is one branch from `origin/main`, one release (`VERSION` + `CHANGELOG.md`), one PR. Task
order runs from small and safe to large. Tasks do not depend on each other's code unless an Interfaces block says so,
so a new chat can pick up the first unchecked task in the status table.

**Tech Stack:** Python 3.11 standard library + Flask/waitress (backend), standard library only (notifier), React 18
without JSX (`h()`), ES2020, Playwright UI tests against `tests/ui/mock_server.py`, plain `check(name, cond, details)` tests.

**Spec:** the owner's list of 1 Dec (two screenshots in the chat of that day, summarised item by item in each task's
«Why»), `CLAUDE.md` (rules, design system) and, for task O3, the bed slinger plan in `CLAUDE.md` section 8
«Bed slingers with the camera on the frame».

## How to run it (the owner's choice: subagents)

Run it with `superpowers:subagent-driven-development`, from any chat, the way `CLAUDE.md` section «Running a plan» says:

1. Read `CLAUDE.md`, then this file. The ledger of the run is `.superpowers/sdd/<plan>/progress.md` (git-ignored, lost
   with the container); the status table below is the record that survives, so keep it true.
2. Take the first task whose status is `todo`. One task = one branch from `origin/main` = one PR = one release.
3. Dispatch one implementer subagent per task with the task's brief (`scripts/task-brief` of the skill), then one
   reviewer subagent on its diff; fix rounds until the review is clean; then the PR, CI green, merge, next task.
   One implementer at a time: they share the working tree.
4. Every task follows `CLAUDE.md` section 4 (failing test first, `VERSION`, `CHANGELOG.md` with `/humanizer`,
   `python3 frontend/build.py`, local tests). Check names start with the task's release (`<release>` below means the
   new `VERSION`).
5. In the task's own commit set its row to `done (<version>, branch <name>)`. Task 10 waits for the owner's yes before merging.

| # | Task | Owner's item | Status |
|---|---|---|---|
| 1 | Pad step labels at least 12 px on a 320 px phone | look 2 | done (1.164.2, branch pad-labels-320) |
| 2 | The last hand-written colours onto tokens | look 1 | done (1.164.3, branch colour-tokens) |
| 3 | Klipper's configuration warnings | features 1 | done (1.165.0, branch config-warnings) |
| 4 | Moonraker announcements | features 6 | done (1.166.0, branch announcements) |
| 5 | «Finished» moment on Home | Home 13 | done (1.167.0, branch home-done) |
| 6 | Web manifest (install the dashboard as an app) | features 2 | done (1.168.0, branch web-manifest) |
| 7 | PID calibration button | features 4 | done (1.169.0, branch pid-button) |
| 8 | All cameras at once | features 7 | done (1.170.0, branch camera-grid) |
| 9 | More notification services | features 3 | done (1.171.0, branch more-notify) |
| 10 | Moonraker on another address, several printers on one Raspberry | universality 10 | done (1.175.0, branch multi-instance) |
| 11 | Install on systems without apt | universality 11 | done (1.172.0, branch install-no-apt) |
| 12 | More dashboard languages | universality 12 | done (1.173.0, branch more-languages) |
| 13 | 3D G-code viewer | features 8 (low priority) | done (1.174.0, branch gcode-3d) |

Optional, for later (the owner set them aside on 1 Dec; do not start them unless he asks):

| # | Task | Owner's item |
|---|---|---|
| O1 | Tap count of the 10 common actions | Home 14 |
| O2 | Power off after a print | features 5 |
| O3 | Bed slingers with the camera on the frame | universality 9 |

## Global Constraints

- Never name or compare with other printer interfaces or companion apps, anywhere.
- The printer is real: nothing moves, heats, pauses, powers off or restarts it unless the person pressed a button for
  exactly that, behind a `ConfirmDialog`. Never during a print unless the action is a print action.
- A guest (`access.guest_may`) never runs an action, changes a setting or reads a secret.
- Every user-facing text in `tx()` (dashboard) or `bt()` (backend) with all 9 translations; `python3 frontend/tools/i18n.py check` passes.
- Code, comments, commits, PRs, docs in English; `docs/GUIDE.md` ↔ `docs/GUIDA.md`, `docs/FEATURES.md` ↔ `docs/FUNZIONI.md` change together; `tests/test_docs.py` passes.
- No new dependency outside Raspberry Pi OS apt (32-bit included); the notifier stays standard library only.
- Settings files with secrets are written with `atomic.write_text` / `write_json_atomic`, mode 600.
- Dashboard: tokens only (`--oui-*`), components of `CLAUDE.md` section 5, `Presence` on every new layer with enter
  and `[data-presence="leaving"]` rules, text ≥ 12 px, sizes from the scale, ES2020, phone and desktop layouts both checked.
- Light on the Pi: no new polling faster than the existing ones; `tests/ui/traffic_test.py` (idle ≤ 5.0 req/s) still passes.
- `CONFIG_SPEC` holds literals only.

## Review Focus

1. Moonraker without the component a task reads (no `[power]`, announcements off, an old Moonraker): the card or option
   is hidden, never an error. Tasks 3, 4, 7 and O2 each test a 404 / missing key from the mock.
2. A print starts while a delayed action waits (power off, PID dialog open): the action is cancelled. Task 7 and O2 test it.
3. A secret typed in the dashboard (bot token, SMTP password) never comes back in a GET and never reaches a guest. Task 9 tests it.
4. A phone with no network but the Raspberry: the manifest, icons and new cards load from the Raspberry only. Task 6 tests that every URL in the manifest is relative.
5. Two KlippEye instances on one Raspberry: they must not share a data folder, a port or a notifier outbox. Task 10 tests it.

---

### Task 1: Pad step labels at least 12 px on a 320 px phone

**Why:** the movement pad's step labels are about 11 px on a 320 px phone (`frontend/src/app/44-movement.js:126`,
`shortcut:` comment), under the 12 px floor.

**Files:**
- Modify: `frontend/src/app/44-movement.js` (`padStepLabels`)
- Test: `tests/ui/a11y_test.py`

- [ ] **Step 1: Failing test.** In `a11y_test.py` add, at viewport 320×640 on the Control page: for every text element
  inside the pad (`.move-pad text`), `getBoundingClientRect().height`-based rendered font size ≥ 12 (use
  `getComputedStyle(el).fontSize` × the SVG's `getScreenCTM().a`). Check name `"<release>: pad step labels at 320 px are 12 px or more"`.
- [ ] **Step 2:** run `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers python3 tests/ui/a11y_test.py frontend/klippeye_frontend.html /tmp/a11y 9950`; expect FAIL near 11.
- [ ] **Step 3:** in `padStepLabels(rings)`, take the drawn scale as a parameter `padStepLabels(rings, scale)` (pad's
  rendered width / 280, measured by the caller with a `ResizeObserver` already used by the pad if there is one, else
  `useLayoutEffect`) and set `size = Math.max(base, 12.5 / scale)`; remove the `shortcut:` line.
- [ ] **Step 4:** test passes; run `look_small_test.py` and `narrow_test.py` too (labels must still fit their gaps).
- [ ] **Step 5:** release patch, commit, PR.

### Task 2: The last hand-written colours onto tokens

**Why:** about 95 one-off colours stay in `frontend/src/css` and more in `frontend/src/app/*.js`; the rule is tokens only.

**Files:**
- Modify: `frontend/src/css/00-tokens.css`, `05-light.css`, the CSS and JS files the scan lists
- Create: `tests/test_colours.py`

- [ ] **Step 1: Failing test** `tests/test_colours.py`: scan `frontend/src/css/*.css` and `frontend/src/app/*.js` for
  `#[0-9a-fA-F]{3,8}\b`, `rgba?\(` and `hsla?\(` outside `var(` definitions in `00-tokens.css` / `05-light.css`.
  Allowed files: `90-looks.css` (previews of other looks) and the editor's syntax colours (the file and the block
  named in the test with a comment). Check `"<release>: no hand-written colour outside the tokens"` with the list of hits.
- [ ] **Step 2:** run `python3 tests/test_colours.py`; expect FAIL with about 95 + the JS hits.
- [ ] **Step 3:** move each hit onto an existing token; add a token only when no existing one is within the same
  meaning (name it by meaning, `--oui-<meaning>`, with its light value in `05-light.css`). JS colours become
  `"var(--oui-…)"` strings; a colour computed from data (a heat ramp) uses `color-mix()` on tokens.
- [ ] **Step 4:** `python3 tests/test_colours.py` passes; `visual_test.py`, `theme_mode_test.py`, `colors_test.py`, `radii_test.py` pass; compare `docs_screenshots.py` pictures before/after by eye on both themes.
- [ ] **Step 5:** release patch, commit, PR with before/after pictures of the pages that changed most.

### Task 3: Klipper's configuration warnings

**Why:** after a Klipper update, deprecated or wrong options are reported in `configfile.warnings` and nobody shows them.

**Files:**
- Create: `frontend/src/app/53b-config-warnings.js`
- Modify: the Config page file that renders the files list (find it with `graphify_file_neighbors` on `53-config*.js`), `tests/ui/mock_server.py`
- Test: `tests/ui/config_warnings_test.py`

**Interfaces:**
- Produces: `ConfigWarnings()` component; reads `printer.objects.query?configfile=warnings` (already on the live
  connection if subscribed; else one query when the Config page opens and after a restart).

- [ ] **Step 1: Failing test.** Mock flag `config_warnings` returns
  `[{"type":"deprecated_option","message":"Option 'max_accel_to_decel' in section 'printer' is deprecated.","section":"printer","option":"max_accel_to_decel"}]`.
  Checks: the Config page shows one warning row with the message; the row names the file that holds `[printer]`
  (from `configfile.settings` / the include list) and a «Open» button opens the editor on that section; with no
  warnings the card is absent; with a Moonraker answer lacking `warnings` the card is absent.
- [ ] **Step 2:** run, expect FAIL (no card).
- [ ] **Step 3:** implement `ConfigWarnings` inside the Config page, above the files list (warning next to what it is
  about, rule R5); a badge with the count on the Config tab label when the list is not empty.
- [ ] **Step 4:** test passes; `configfiles_test.py`, `editor_test.py`, `traffic_test.py` pass.
- [ ] **Step 5:** 9 translations, FEATURES/FUNZIONI line, release minor, PR.

### Task 4: Moonraker announcements

**Why:** Moonraker publishes announcements (`/server/announcements/list`, `dismiss`); the dashboard never shows them.

**Files:**
- Create: `frontend/src/app/62b-announcements.js`
- Modify: the System page file, `backend/access.py` (guests may read the list, not dismiss), `tests/ui/mock_server.py`
- Test: `tests/ui/announcements_test.py`

**Interfaces:**
- Produces: `Announcements()` card on the System page; `POST /server/announcements/dismiss?entry_id=<id>` through the existing proxy (no `wake_time`: dismissed for good).

- [ ] **Step 1: Failing test.** Mock returns two entries (one `priority: "high"`), and 404 when flag `no_announcements` is set.
  Checks: the System page shows two rows with title, date, a «Read» link (opens `url` in a new tab) and «Dismiss»;
  «Dismiss» sends the POST and the row leaves with `markRowExit`; a high-priority entry also shows a dot on the System
  tab; with 404 the card is absent; a guest sees the rows and no «Dismiss».
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement; read the list once when the System page opens and on the `notify_announcement_update`
  WebSocket event (no new polling).
- [ ] **Step 4:** test passes; `access_test.py`, `traffic_test.py` pass.
- [ ] **Step 5:** translations, FEATURES/FUNZIONI, release minor, PR.

### Task 5: «Finished» moment on Home

**Why:** the moment after a print («how did it go», reprint, cool down) was left out because Klipper keeps `complete` for hours.

**Decision:** the moment `done` lasts from the end of the print until the first of: 30 minutes after `end_time`
(`/server/history/list?limit=1&order=desc`), a new print, a heater target set by hand, or a tap on «Done» on its card.
After that Home is `idle`.

**Files:**
- Modify: `frontend/src/app/99-main.js` (`homeMoment`, `HOME_MOMENTS`, `HOME_ONLY`), `frontend/src/app/45b-home-cards.js`
- Test: `tests/ui/home_moments_test.py`

**Interfaces:**
- Produces: `homeMoment(printStatus, status, badge, lastJob, now)` returning `"done"` as above; card id `done` in `HOME_ONLY = { …, done: ["done"] }`.

- [ ] **Step 1: Failing test.** Mock state `complete`, history `end_time` = now − 5 min. Checks: Home shows the `done`
  card with the file name and duration, «How did it go?» (opens the existing print review), «Print again» (asks
  with `ConfirmDialog`, then starts the same file), «Cool down» (sets both targets to 0 after a confirm), «Done»
  (Home goes back to idle and stays there after a reload: `ke_done_dismissed_<job_id>` in localStorage). With
  `end_time` = now − 31 min Home is idle. `cancelled` and `error` show the card too, with «Print again» only.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement; `HOME_MOMENTS.done = ["done", "camera", "heaters", "temps", "next"]`; desktop: `DesktopDevicePage` follows the same moment.
- [ ] **Step 4:** test passes; `home_task7_test.py`, `traffic_test.py` pass (the history read is once per job end, not polled).
- [ ] **Step 5:** translations, GUIDE/GUIDA Home section + picture `home-done` in `docs_screenshots.py`, release minor, PR.

### Task 6: Web manifest (install the dashboard as an app)

**Why:** on iPhone and on Android without the APK the dashboard cannot be added as an app with its icon and full screen.

**Files:**
- Modify: `backend/klippeye_backend.py` (two routes), `frontend/build.py` or the page head template, `backend/access.py` (public routes)
- Test: `tests/backend/test_backend.py`, `tests/ui/app_test.py`

**Interfaces:**
- Produces: `GET /manifest.webmanifest` (JSON: `name` = printer name or «KlippEye», `short_name`, `start_url: "./"`,
  `scope: "./"`, `display: "standalone"`, `background_color`/`theme_color` from the dark tokens' hex values written
  once in the backend with a comment pointing to `00-tokens.css`, `icons` 192 and 512 PNG and a maskable 512);
  `GET /icons/<name>.png` from `frontend/icons/` (new folder, PNGs made once from the logo and committed).

- [ ] **Step 1: Failing tests.** Backend: the manifest answers 200 with `Content-Type: application/manifest+json`,
  every `src` and `start_url` is relative, a guest and a person without a token both get it (it is public, like the
  page). UI: the page head has `<link rel="manifest" href="manifest.webmanifest">`, `apple-touch-icon`,
  `<meta name="theme-color">` (changes with the light theme), `apple-mobile-web-app-capable`.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement. No service worker (the dashboard needs the Raspberry anyway; say so in the guide).
- [ ] **Step 4:** tests pass; `web_address_test.py` passes on port 80 paths.
- [ ] **Step 5:** GUIDE/GUIDA «Add to the home screen» for iPhone and Android, release minor, PR.

### Task 7: PID calibration button

**Why:** PID tuning needs typing `PID_CALIBRATE` in the console.

**Files:**
- Modify: `frontend/src/app/43-heaters.js` (heater menu), new dialog in the same file or `43b-pid.js`
- Test: `tests/ui/pid_test.py`

- [ ] **Step 1: Failing test.** Checks: each heater tile's menu has «Calibrate PID» when the heater's
  `configfile.settings.<heater>.control == "pid"`, absent for `watermark` / MPC; the dialog opens with the target
  filled (hotend: first material's temperature; bed: its bed temperature), fan question for the hotend only
  (`PID_CALIBRATE` runs with the part fan as set, so the dialog says to set it first); «Start» sends
  `PID_CALIBRATE HEATER=extruder TARGET=215` through the existing G-code call; while printing the menu item is
  disabled with the reason; after Klipper reports the result (console line `pid_Kp=…`), the dialog shows the three
  values and «Save to config» (runs `SAVE_CONFIG` behind the existing restart confirmation).
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement with `ConfirmDialog` + `Presence`; the dialog stays open showing the heater's live temperature; «Stop» sends `TURN_OFF_HEATERS` behind a confirm.
- [ ] **Step 4:** test passes; `dialogs_back_test.py` (back closes it without stopping the calibration) passes.
- [ ] **Step 5:** translations, FEATURES/FUNZIONI, release minor, PR.

### Task 8: All cameras at once

**Why:** with several cameras only one is visible at a time.

**Files:**
- Modify: `frontend/src/app/41-camera.js` (`CameraMoreMenu`), `41a-cameras.js`
- Test: `tests/ui/cameras_test.py`

**Decision:** a «All cameras» choice in the camera card's ⋮ menu (only with 2+ cameras) shows a grid: 1 column on a
phone, 2 on the desktop; each tile is a snapshot stream at the camera's own fps capped at 5 when more than one is shown
(the Pi's load); tapping a tile makes it the single camera again. The choice is kept on this device (`ke_camera_grid`).

- [ ] **Step 1: Failing test** with the mock's second webcam: grid shows 2 tiles with names; each tile requests its own snapshot URL; tapping the second goes back to single view on it; the choice survives a reload; with 1 camera the menu item is absent.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement; WebRTC cameras in the grid use their snapshot URL (one live stream at a time).
- [ ] **Step 4:** test passes; `camera_full_test.py`, `traffic_test.py` pass.
- [ ] **Step 5:** translations, GUIDE/GUIDA camera section, release minor, PR.

### Task 9: More notification services

**Why:** only ntfy and the app's Firebase exist; Telegram, Discord, e-mail, Pushover and Gotify are asked for.

**Files:**
- Modify: `notifier/klippeye_notifier.py` (`make_senders` and one `*Sender` + `*_ready` per service), `backend/notify_channels.py` (settings, secrets, test send), the notifications settings page
- Test: `tests/notifier/test_watcher.py`, `tests/backend/test_backend.py`, `tests/ui/notifications_test.py`

**Interfaces:**
- Produces: in `notifier.json` keys `telegram {token, chat_id}`, `discord {webhook}`, `email {host, port, tls, user, password, to}`, `pushover {app_token, user_key}`, `gotify {server, app_token}`; each `XSender(config).send(notice)` raising `SendError`; `make_senders` loops over all seven.

- [ ] **Step 1: Failing tests.** Per service, against a local fake HTTP server (and `smtplib` against a local
  `smtpd`-like socket server in the test): the request carries title, text, priority and the picture when the service
  takes one (Telegram `sendPhoto`, Discord multipart, Pushover `attachment`, e-mail attachment); a 4xx is a `SendError`
  with the service's message; backend `GET` of the channel settings returns `"token": "set"` instead of the value;
  a guest gets 403; «Send a test» works per service.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement with `urllib` and `smtplib` only; settings page uses «More services» (rule R5: ntfy first, the rest folded).
- [ ] **Step 4:** tests pass.
- [ ] **Step 5:** translations, GUIDE/GUIDA notifications chapter (one short part per service: where to get the token), release minor, PR.

### Task 10: Moonraker on another address, several printers on one Raspberry

**Why:** the backend and notifier use `http://127.0.0.1:7125` fixed (`MOONRAKER_URL`), so a Moonraker on another machine
or a second printer on the same Raspberry cannot be watched.

**Decision:** (a) `install.sh --moonraker http://host:port` writes `moonraker_url` into
`printer_data/klippeye/server.json`; backend and notifier read it at start, default unchanged. (b) A second printer:
`install.sh --instance <name> --data <printer_data path> --port <port>` makes services `klippeye-<name>` and
`klippeye-notifier-<name>`, own data folder, own port; the first install keeps the name `klippeye` (the update
manager entry). Updates of extra instances: one Moonraker update-manager entry per instance, `managed_services`
listing that instance's two services.

**Files:**
- Modify: `backend/klippeye_backend.py` (`MOONRAKER_URL` read once at start), `notifier/klippeye_notifier.py` (`moonraker_url` default from the same file), `scripts/install.sh`, `scripts/repair.sh`, `scripts/klippeye` (`--instance` on every command), `systemd/` templates
- Test: `tests/backend/test_backend.py`, `tests/e2e/` (two instances on the simulated Raspberry)

- [ ] **Step 1: Failing tests.** Backend started with a `server.json` pointing at a mock on port 7999 reads from it;
  e2e: install a second instance with `--instance b --data /tmp/pd-b --port 8086`; both answer on their ports, write
  only under their own data folder, have separate notifier outboxes; `klippeye --instance b uninstall --yes` removes
  only `b`.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement; camera and webcam proxy use the same base address.
- [ ] **Step 4:** tests pass; whole `tests/e2e/` passes.
- [ ] **Step 5:** GUIDE/GUIDA install chapter, release minor, PR. Ask the owner before merging (it touches installs).

### Task 11: Install on systems without apt

**Why:** `install.sh` needs apt and systemd; Klipper also runs on Arch and Fedora based systems.

**Decision:** support `pacman` and `dnf` for the packages (OpenCV, numpy, Flask, waitress, Pillow, requests: a map from
the apt names); systemd stays required (Moonraker's update manager needs it); without systemd or a known package
manager the script stops at once with the list of packages to install by hand and the command to run afterwards.

**Files:**
- Modify: `scripts/install.sh`, `scripts/repair.sh`
- Test: `tests/e2e/` (a fake `pacman` and `dnf` on PATH that log their arguments)

- [ ] **Step 1: Failing test:** with only fake `pacman` on PATH the install calls `pacman -S --needed --noconfirm` with the mapped names; with `dnf` the same; with none it exits 1 and prints the package list.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement one function `install_packages` with the map; the rest of the script unchanged.
- [ ] **Step 4:** whole `tests/e2e/` passes (Debian path unchanged).
- [ ] **Step 5:** GUIDE/GUIDA «Other systems», release minor, PR.

### Task 12: More dashboard languages

**Why:** 10 languages today (English + 9).

**Decision:** add Dutch (`nl`), Czech (`cs`), Japanese (`ja`) and Turkish (`tr`); the owner may change the list before
the task starts. Docs stay English and Italian.

**Files:**
- Create: `frontend/src/i18n/{nl,cs,ja,tr}.json`
- Modify: `frontend/tools/i18n.py` (language list), the language setting, backend `bt()` languages, `CLAUDE.md` («all 9» becomes «all 13»)
- Test: `python3 frontend/tools/i18n.py check`, `tests/ui/a11y_test.py` (Japanese text fits; no clipped buttons at 360 px)

- [ ] **Step 1:** extend the checker's list; it fails with 3012 missing per new language.
- [ ] **Step 2:** translate in batches of about 300 keys per subagent, keeping `{placeholders}`, «» quotes, units and the plain style.
- [ ] **Step 3:** checker passes; UI tests pass in `ja` for `look_small_test.py` and `narrow_test.py`.
- [ ] **Step 4:** release minor, PR. Note in the PR that native readers should check the tone.

### Task 13: 3D G-code viewer

**Why:** the G-code viewer shows the layers from above only. Low priority.

**Decision:** a «3D» switch in the existing viewer (`49a-gcode-viewer.js`) draws the already parsed moves with a
canvas 2D orthographic projection (no WebGL library, no new file in `vendor/`): drag rotates (yaw, pitch), pinch or
wheel zooms, layers above the chosen one hidden, the current layer in the accent colour, others dimmed. Above
300,000 segments it draws every n-th layer while dragging and all on release.

**Files:**
- Modify: `frontend/src/app/49a-gcode-viewer.js`
- Test: `tests/ui/gcodeviewer_test.py`

- [ ] **Step 1: Failing test:** the switch exists; after a drag of 100 px the canvas pixels differ from before; the layer slider hides higher layers in 3D too; frame time on the mock's file under 50 ms (`performance.now()` around one draw).
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** test passes; `gcodeview_test.py` passes.
- [ ] **Step 5:** translations, FEATURES/FUNZIONI, release minor, PR.

## Optional tasks (later, only when the owner asks)

### Task O1: Tap count of the 10 common actions

**Why:** a number for how many taps the common actions take, so later changes cannot make them longer unnoticed.

**Files:**
- Create: `tests/ui/taps_test.py`, `docs/superpowers/specs/2026-12-taps.md` (the table, written by the test's first run)

- [ ] **Step 1:** write `taps_test.py` on a 390×844 phone against the mock; each action starts from Home after a reload
  and counts `click`/`fill` calls through a wrapper `tap(locator)`. The ten actions: start the newest file; pause;
  resume; set the hotend to 210 °C; preheat for the first material; home all axes; move Z +1 mm; Z-offset −0.05;
  switch the light on; open the camera full screen. Each ends by checking the effect in the mock's request log.
- [ ] **Step 2:** run once, write the counts into `BUDGET = {…}` in the test and into the spec table; the check is
  `taps <= BUDGET[action]` named `"<release>: <action> in at most N taps"`.
- [ ] **Step 3:** where an action takes more than 3 taps, list it in the spec with the reason and one proposal; no app
  change in this task (proposals go to the owner).
- [ ] **Step 4:** add the test to `run_all.sh` if it is not picked up by the glob; run it twice (deterministic).
- [ ] **Step 5:** release patch (tests only change `VERSION` because the page is rebuilt), PR with the table.

### Task O2: Power off after a print

**Why:** the printer's power device cannot switch off by itself at the end of a print.

**Files:**
- Modify: `notifier/klippeye_notifier.py` (the watcher already follows print states), `frontend/src/app/42a-devices.js` (setting per device), the notifier settings in Moonraker's database (`klippeye` namespace)
- Test: `tests/notifier/test_watcher.py`, `tests/ui/devices_test.py`

**Interfaces:**
- Produces: setting `power_off_after_print = {"device": "<name>", "below_c": 50, "wait_min": 5}` (null = off) in the dashboard settings the notifier already reads.

- [ ] **Step 1: Failing tests.** Notifier with a fake Moonraker: print `complete` → waits `wait_min`, then until the
  extruder is below `below_c`, then `POST /machine/device_power/device?device=<name>&action=off` once; a new print
  started during the wait cancels it; `cancelled`/`error` prints do not switch off; a device with
  `locked_while_printing` is still never switched off while printing; a notice «The printer will switch off…» is sent
  when the wait starts and «Switched off» after. UI: the devices card shows «Switch off after a print» per device
  (only for devices of type that Moonraker can switch), with the two numbers.
- [ ] **Step 2:** run, expect FAIL.
- [ ] **Step 3:** implement in the notifier (it runs without the dashboard open); log every decision.
- [ ] **Step 4:** tests pass; `tests/notifier/*` all pass.
- [ ] **Step 5:** translations, GUIDE/GUIDA, release minor, PR.

### Task O3: Bed slingers with the camera on the frame

**Why:** refused since 1.132.3 (`bed_moves_in_y`). The 5-step plan is in `CLAUDE.md` section 8 «Bed slingers
with the camera on the frame»; follow it exactly (option, points on the bed at several Y with `camera_model.fit_offset` brought back
from git history, shifting everything on the bed by the current Y, calibration page step, simulated-camera tests).

**Files:** `backend/camera_model.py`, `backend/camera_calibration.py`, `backend/print_zone.py`, `backend/machine_masks.py`, `frontend/src/app/59f-camera-calibration.js`, `tests/backend/test_calibration_auto.py`

- [ ] **Step 1: Failing test:** 8 simulated bed-slinger cameras with 1 px tap noise; every calibration rated «good» has a worst bed error under 15 px at Y = 0, Y = mid and Y = max.
- [ ] **Step 2:** run, expect FAIL (refused today).
- [ ] **Step 3:** implement the five steps; the monitor's bed view and zones follow `toolhead.position[1]` read with the snapshot.
- [ ] **Step 4:** tests pass; all calibration tests pass; the CoreXY path is unchanged (same numbers on the existing synthetic cameras).
- [ ] **Step 5:** translations, GUIDE/GUIDA calibration chapter, release minor, PR. Note that it was never tried on a real bed slinger.

