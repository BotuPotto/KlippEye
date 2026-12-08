# Tuning cards: the owner's notes of 8 Dec, implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** fix the five problems the owner found on 8 Dec in the phase correction and input shaper cards (plan
`2026-12-07-tuning-plugins.md`, releases 1.176.0 to 1.184.1).

**Architecture:** the cards learn of changes from the dashboard's existing 1 s printer read (`/api/printer`, served from
the backend's live Moonraker copy) instead of timers of their own; the phase dialog builds the speed list from a point
count and a top test speed; the backend serves the phase panel's files on KlippEye's own address so its «Printer» link
lands on KlippEye; one design pass over the new cards.

**Tech Stack:** Flask backend, React 18 without JSX (`h()`), the committed page built by `python3 frontend/build.py`,
plain `check()` test scripts, Playwright UI tests.

**Spec:** the owner's message of 8 Dec (Italian), copied here because there is no other spec:
1. In the phase correction card the run settings lack the number of points (with the speeds it gives) and the top test
   and verify speed (not only the printer's top speed, but the one actually used to place the points).
2. The phase and input shaper cards often do not update live; the page has to be reloaded.
3. «Printer» in the phase panel goes back to the other interface, not to KlippEye.
4. Opening the phase panel fails about half the time and has to be done twice (browser and app both).
5. Some elements do not follow the design rules set so far (the owner asked Claude to check them all).

The plugin's own documentation (`docs/calibration.md` of github.com/tetsu97/klipper-phase-correction, read 8 Dec):
`SPEEDS=` motor mm/s, at most 15, positive; `MAX_SPEED=` toolhead mm/s above 10, faster points skipped; VERIFY
`SWEEP=1` (16 to 120 mm/s) or `SWEEP=FROM:TO:STEP` in motor mm/s, at most 200 speeds. The panel is static files
(`web/index.html`) put in the nginx site of the other interface with `location ^~ /server/phase-correction/ { alias
<web>/; }`; its «Printer» link is `href="/"`; it opens `ws(s)://<host>/websocket` and reads `/server/files/...`.

## Global Constraints

- Read CLAUDE.md sections 3 to 5 first: /ponytail for code, /humanizer for texts, every user-facing text in all 13
  languages (`python3 frontend/tools/i18n.py check`), the design system, section 4's steps (VERSION, CHANGELOG, rebuilt
  page committed, `ruff check .`).
- One task = one branch, one release, one PR. Task 1 branches from `origin/main`; each next task branches from the
  previous task's branch (they touch the same files) and its PR says «Built on #N».
- Releases: Task 1 1.185.0, Task 2 1.186.0, Task 3 1.187.0, Task 4 1.187.1.
- No new polling: `tests/ui/traffic_test.py` stays under its idle limit; a card reads once, then follows the 1 s printer
  read.
- Nothing moves the printer without the person's confirm; a guest starts nothing.
- Never name other printer interfaces in code, comments, commits, PRs or docs (the plugin's paths and file names are data).

## Review Focus

1. The phase plugin is missing: no extra object is asked of Moonraker, the cards stay hidden (Task 1 test).
2. A measurement started from the console or the plugin's panel, not from the card: the card shows its progress and
   locks its buttons within about a second (Task 1 test).
3. A lowered toolhead limit: no point of the list, and no sweep speed, is above what the limit allows (Task 2 test).
4. KlippEye not on port 80 (`klippeye web main` never run): the panel button keeps the address that works today (Task 3 test).
5. A path like `/server/phase-correction/../../etc/passwd` is refused (Task 3 test).

---

### Task 1: The cards follow the live printer read

**Files:**
- Modify: `backend/klippeye_backend.py` (`api_printer`, about line 1330)
- Modify: `frontend/src/app/40-printer-status.js`, `frontend/src/app/12-api.js` (`backendApi.printer`), `frontend/src/app/99-main.js`
- Modify: `frontend/src/app/44c-phase-correction.js`, `frontend/src/app/57b-shaper.js`, `frontend/src/app/47d-maintenance.js`, `frontend/src/app/59-settings.js`
- Test: `tests/backend/test_backend.py`, `tests/ui/phase_correction_test.py`, `tests/ui/shaper_test.py`

**Interfaces:**
- Produces: `GET /api/printer?with=phase_correction,idle_timeout`: `raw` also holds `phase_correction` with the fields
  `enabled, saved, broken, progress, last_run` and `idle_timeout` with `state`. Only these two names are accepted in
  `with` (others ignored). Without `with`, the answer is unchanged.
- Produces: `usePrinterStatus()` returns also `phaseLive` (that object or null) and `busy` (true when
  `idle_timeout.state === "Printing"`, undefined while unknown). 99-main passes them to the cards that need them.
- Produces: `useBusyEnded(busy, callback)`: calls `callback` once on each change of `busy` from true to false.

- [ ] **Step 1: Backend test.** In test_backend.py, with the mock Moonraker: `check("1.185.0: /api/printer?with=phase_correction,idle_timeout returns both objects", ...)`, `check("... an unknown name in with is ignored", ...)`, `check("... without with the answer has no phase_correction", ...)`. Run them, see them fail.
- [ ] **Step 2: Backend.** `api_printer` adds the whitelisted names to the `objects` it queries (with the field lists above) and to the fallback URL.
- [ ] **Step 3: Dashboard read.** `backendApi.printer()` sends `with=` built from the capabilities (`phase_correction` only when `capabilities.phaseCorrection`; `idle_timeout` always). `usePrinterStatus` exposes `phaseLive` and `busy`.
- [ ] **Step 4: Phase card.** Shows `progress` from `phaseLive` (no 2 s timer, no `PHASE_WAIT_MS` polling); reloads its full status (the reports need it) when `enabled`, `saved`, `broken` or `last_run.started` of `phaseLive` change. «Starting…» stays until `progress` appears or 90 s pass. The lock reason includes `busy`.
- [ ] **Step 5: Shaper, belts, speeds profile.** Reload their results with `useBusyEnded(busy, reload)` and when the card opens; remove the 60 s reload loop of 1.184.1 (`ke_shaper_wait` stays only as Wobblescope's lock). `refusedBusy()` at the tap and confirm stays as it is.
- [ ] **Step 6: UI tests.** phase_correction_test: the mock printer read starts returning a `progress` (a run started from the console): `check("1.185.0: a run started elsewhere shows its progress and locks the buttons", ...)`; the mock's `last_run.started` changes: `check("... the card reloads and shows the result", ...)`. shaper_test: `idle_timeout` goes Printing → Ready: `check("1.185.0: the shaper card reloads its results when Klipper stops being busy", ...)`. Without the plugin: `check("1.185.0: no phase_correction is asked when the plugin is missing", ...)` (the read's URL has no `phase_correction`). Run phase_correction, shaper, maintenance, settings and traffic tests.
- [ ] **Step 7:** VERSION 1.185.0, CHANGELOG, build, commit, set this task's row below to done.

### Task 2: Phase runs: number of points and top test speed

**Files:**
- Modify: `frontend/src/app/44c-phase-correction.js` (`PHASE_POINTS`, `phaseTop`, `phaseCommand`, `phaseEstimate`, `PhaseRunDialog`)
- Modify: `frontend/src/css/` (the file holding `.phase-form`) only if a new class is needed
- Test: `tests/ui/phase_correction_test.py`

**Interfaces:**
- Consumes: `phaseCommand(kind, choice, status)` (window.phaseCommand, called by the tests).
- Produces: `choice.points` is now a number (2 to 15; default 12 for calibrate, 10 for verify, the plugin's defaults);
  new `choice.highest` (motor mm/s; default `phaseTop(status, choice)`, the highest the toolhead limit allows, at most 280);
  `phaseSpeeds(kind, choice, status) -> number[]` (the list the dialog shows and `SPEEDS=` sends).

- [ ] **Step 1: Tests (fail first).** `check("1.186.0: 8 points from 30 to 200 give SPEEDS with 8 values, 30 first and 200 last", ...)`; `check("... the top test speed cannot be above what the toolhead limit allows", ...)` (a problem message, Start disabled); `check("... 16 points is refused (the plugin takes at most 15)", ...)`; `check("... the fine sweep with a lowered limit sends SWEEP=<lowest>:<highest>:2", ...)` (no refusal any more); `check("... the default choice still sends a bare PHASE_CORRECTION_CALIBRATE", ...)`; `check("... the dialog lists the speeds it will measure", ...)`.
- [ ] **Step 2:** Dialog fields, in this order: Motor; (verify) Fine sweep; Number of points (number field, 2–15; hidden for the sweep); Lowest motor speed; Highest test speed (motor mm/s, hint: the highest the toolhead limit allows is N); Toolhead speed limit; then the rest as today. Under the speed fields a line «Speeds: 20 · 29 · 42 · … mm/s» (or for the sweep «From A to B mm/s, every 2 mm/s, N speeds»). The presets quick/standard/fine go away; the estimate uses the real count.
- [ ] **Step 3:** `phaseCommand`: `SPEEDS=` from `phaseSpeeds` whenever the count, lowest or highest differ from the defaults or the limit is lowered; the sweep sends `SWEEP=FROM:TO:2` when lowest/highest differ from 16/120 or the limit is lowered (at most 200 speeds, else a problem); remove the 1.184.1 sweep refusal and its text.
- [ ] **Step 4:** Run phase_correction_test, i18n check; VERSION 1.186.0, CHANGELOG, build, commit, set the row.

### Task 3: The phase panel on KlippEye's address

**Files:**
- Modify: `scripts/web_front.py` (`plugin_pages`: also return the panel's `alias` directory as `dir`)
- Modify: `backend/klippeye_backend.py` (new route; `api_plugin_pages`)
- Test: `tests/backend/test_backend.py` (or the existing web_front tests), `tests/ui/plugin_pages_test.py`

**Interfaces:**
- Produces: `GET /server/phase-correction/<path>` (and `/phase-correction/<path>`) on the backend: the file from the
  panel's directory found in the nginx sites (`send_from_directory`, so `..` is refused), 404 when no panel is
  installed. The route must win over the Moonraker proxy for these two paths only.
- Produces: `/api/plugin_pages` gives the phase panel on KlippEye's own site (port 80, path `/server/phase-correction/`)
  when KlippEye's site is in place (`web_front.status()["main"]`); otherwise as today.

- [ ] **Step 1: Tests (fail first).** `check("1.187.0: the panel's index.html is served at /server/phase-correction/", ...)` with a fake nginx dir (`KLIPPEYE_NGINX_DIR`) whose moved site has the `alias`; `check("... ../ outside the panel's folder is refused", ...)`; `check("... with KlippEye on port 80 the panel button points to port 80", ...)`; `check("... without KlippEye's site the button keeps the moved site's port", ...)`.
- [ ] **Step 2:** Implement. Its «Printer» link (`href="/"`) then opens KlippEye.
- [ ] **Step 3: The failed first load (spec item 4).** Load the panel through the new route in Playwright twice in a row and on a fresh page; note in the report what the first load does (requests that hang, the WebSocket). Fix only a cause found in KlippEye's part (the route, the button, the site); a cause inside the plugin's page is written in the report, not patched.
- [ ] **Step 4:** Run the tests; VERSION 1.187.0, CHANGELOG (say that `klippeye web main` is not needed again), build, commit, set the row.

### Task 4: Design pass over the tuning cards

**Files:**
- Modify: the CSS and JS of the phase card and reports (`44c`, `44d`), shaper card and tools (`57b`, `57c`), belts line (`47d`), speeds group (`59-settings.js`), plugin page buttons (`13b`), and their CSS files
- Test: `tests/ui/` (extend `laws_test.py` or the card's own test for each fix)

- [ ] **Step 1:** Screenshot every state of these cards and their dialogs (no plugin / not calibrated / running / result / reports; each shaper tool; Wobblescope running; belts; speeds) at 390 px and 1280 px, dark and light, with the mock server. Check each against CLAUDE.md section 5: tokens only, radii and R1, type sizes, no ALL-CAPS, the components (`ConfirmDialog`, `DropdownSelect`, `oui-*` classes, `Icons.*`, `MorphButton`), dialogs in `Presence` with enter/leave rules, layers dimmed and blurred, R5 laws (warnings next to their thing, forms open with what is known, «More» for long lists). Write the list of deviations in the report, each with its file:line.
- [ ] **Step 2:** Fix every deviation with the house component or token; one check per fix that fails without it.
- [ ] **Step 3:** Run the UI tests of the cards touched plus radii, laws, a11y, motion; retake the guide pictures if a page in them changed (`tests/ui/docs_screenshots.py`); VERSION 1.187.1, CHANGELOG, build, commit, set the row.

## Status

| # | Task | Owner's item | Status |
|---|---|---|---|
| 1 | The cards follow the live printer read | 2 | done (1.185.0, branch cards-live) |
| 2 | Phase runs: number of points and top test speed | 1 | done (1.186.0, branch phase-points) |
| 3 | The phase panel on KlippEye's address | 3, 4 | done (1.187.0, branch panel-home) |
| 4 | Design pass over the tuning cards | 5 | done (1.187.1, branch cards-look) |
