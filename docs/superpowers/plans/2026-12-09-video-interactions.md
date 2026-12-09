# Interactions from the owner's videos: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bring into the dashboard the three interactions the owner chose from the mockups of 9 Dec: hold to cancel a print, a shake on a wrong password with a spinner that turns into a check, and a swipe between the phone's pages.

**Architecture:** Each is a small addition to the components that already exist: a `HoldButton` next to `MorphButton` in `app/22-motion.js`, one shared shake class in `css/22-motion.css` (the camera light's shake moves to it), a `busy` state on `MorphButton`, and a touch hook for the phone's pages next to pull-to-refresh in `app/34-page-behaviors.js`. The backend's sign-in page gets CSS only (its CSP allows no script).

**Tech Stack:** React 18 without JSX (`h()`), ES2020, plain CSS on the `--oui-*` tokens, Python UI tests with Playwright (`tests/ui/`), backend tests in `tests/backend/test_backend.py`.

**Spec:** the owner's choice of 9 Dec 2026 («2,3 e 5 mi piacciono, integrali») from the mockup canvas «KlippEye – mockup interazioni» (claude.ai artifact 7cRSoZw5sLw8foneWHTQ6f): board 2 «Tieni premuto per annullare», board 3 «Trema se sbagli, spunta se va», board 5 «Swipe tra le schede». The mockups' behaviour is copied in each task below.

## Status

| Task | What | Status |
|---|---|---|
| 1 | Hold to cancel a print | done (1.189.0, branch ccr-5164b1a8-lhxk4f) |
| 2 | Shake on a wrong password, spinner then check | done (1.190.0, branch ccr-5164b1a8-lhxk4f) |
| 3 | Swipe between the phone's pages | done (1.191.0, branch ccr-5164b1a8-lhxk4f) |

## Global Constraints

- Read CLAUDE.md sections 3 to 5 first: /ponytail for code, /humanizer for texts, 13 languages, the design system, section 4's steps.
- One task = one release (minor bump: 1.189.0, 1.190.0, 1.191.0 in order), one PR, one `CHANGELOG.md` section, `python3 frontend/build.py` committed with the sources.
- Every new user-facing text in `tx()` with all 13 translations; `python3 frontend/tools/i18n.py check` passes.
- Only opacity and transforms are animated; durations from the tokens (`--oui-dur-*`); `prefers-reduced-motion` must still make them 1 ms (the token rule in `00-tokens.css` does it if the token is used).
- No hand-written colours: `--oui-*` variables (the backend's sign-in page keeps its own variables, it does not load the dashboard's CSS).
- New UI test check names start with the release (`"1.189.0: …"`).
- Nothing that moves, pauses or cancels the real printer outside the tests' mock.

## Review Focus

- A finger that rests on «Cancel print» while the page scrolls (pointercancel) must not cancel: the hold stops and nothing is sent. Test in task 1.
- A keyboard or screen-reader press of «Cancel print» (click with `detail === 0`) must still open today's confirmation, never cancel at once. Test in task 1.
- A sideways drag on a slider, the bed mesh, the camera, the G-code viewer, the editor or a row that scrolls sideways (`.oui-segmented`) must not change page. Test in task 3.
- A swipe that starts at the screen's very edge (Android's back gesture) must not change page. Test in task 3.
- A mostly vertical scroll must stay a scroll (and pull-to-refresh must still work). Test in task 3.

---

### Task 1: Hold to cancel a print

**Files:**
- Modify: `frontend/src/app/22-motion.js` (add `HoldButton` after `MorphButton`)
- Modify: `frontend/src/css/22-motion.css` (end: `.oui-hold`, its fill and hint)
- Modify: `frontend/src/app/45-print-progress.js:511` (phone print card) and `frontend/src/app/71-desktop-pages.js:94` (desktop) to use it
- Modify: the UI tests that click «Annulla stampa» and expect the dialog (grep `Annulla stampa` and `Cancel print` in `tests/ui/`): they reach the dialog with the keyboard (`focus()` + `press("Enter")`)
- Create: `tests/ui/hold_cancel_test.py`
- i18n: the 13 files for the new texts

**Interfaces:**
- Produces: `HoldButton({ holdMs, onHold, onPress, hint, className, children })` in `app/22-motion.js`. `onHold()` runs once when a pointer has been held for `holdMs`; `onPress()` runs for a click with `event.detail === 0` (keyboard, screen reader); a pointer released earlier shows `hint` (a short text) next to the button for 3 s and runs nothing. Constant `HOLD_CANCEL_MS = 1300` in `45-print-progress.js`.

Behaviour (mockup board 2): pointer down → a filled layer (`--oui-danger-strong`) grows from the left over the button with `transform: scaleX()`, linear over `holdMs` (a timer, like the progress bar: say so in a CSS comment); the label reads «Hold…»; pointer up, leave or cancel before the end → the fill goes back with `--oui-ease-in` over `--oui-dur-exit` and the hint shows under the button row (`role="status"`); at the end → `navigator.vibrate && navigator.vibrate(20)`, `onHold()`. `touch-action: none` and no context menu on the button, `user-select: none`. Guests: the button stays as it is today (the backend refuses guest commands).

- [ ] **Step 1: Write the failing test** `tests/ui/hold_cancel_test.py` (copy the start-up of `dashboard_actions_test.py`: `fresh(b, printing=True)`, record `**/printer/gcode/script` requests):
  - `"1.189.0: a short tap on Cancel print sends nothing"`: `click()` the button; after 500 ms no request with `CANCEL_PRINT`, no `.confirm-card`.
  - `"... and says to hold it"`: the hint text «Tieni premuto per annullare la stampa» is visible.
  - `"... holding it 1.5 s cancels without a dialog"`: `mouse.move` to its centre, `mouse.down()`, wait 1500 ms, `mouse.up()`; one `CANCEL_PRINT` request, no `.confirm-card`.
  - `"... a hold cut short by pointercancel sends nothing"`: `mouse.down()`, after 400 ms dispatch `pointercancel` on the button, wait 1500 ms; no request.
  - `"... Enter opens the confirmation"`: `focus()` + `keyboard.press("Enter")` → `.confirm-card` appears.
  - `"... the same on the computer"`: at 1280 × 800 the desktop button holds the same way.
- [ ] **Step 2:** Build (`python3 frontend/build.py`) and run `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers python3 tests/ui/hold_cancel_test.py frontend/klippeye_frontend.html /tmp/hold 9950`: FAIL lines.
- [ ] **Step 3:** Implement `HoldButton` and its CSS; use it on both buttons with `onHold: controls.cancelPrint`, `onPress: controls.askCancel`, `hint: tx("Hold to cancel the print")`.
- [ ] **Step 4:** Update the older tests that expect a click to open the dialog; build; run the new test and those tests: PASS.
- [ ] **Step 5:** VERSION 1.189.0, CHANGELOG, `docs/FEATURES.md` + `docs/FUNZIONI.md` (and `docs/GUIDE.md` / `docs/GUIDA.md` where they say a confirmation opens), status row of this plan → `done (1.189.0, branch <name>)`, build, `ruff check .`, `bash tests/run_all.sh --no-ui`, commit.

### Task 2: Shake on a wrong password, spinner then check

**Files:**
- Modify: `frontend/src/css/22-motion.css` (shared shake) and `frontend/src/css/41-camera.css:66-70` (the light button's own shake removed, it uses the shared one)
- Modify: `frontend/src/app/41-camera.js:471` (`data-fail` → the shared attribute)
- Modify: `frontend/src/app/22-motion.js` (`MorphButton` gets `busy`)
- Modify: `frontend/src/app/59d-access-settings.js` (`accessPost` returns the backend's `error` code; the main and guest password groups)
- Modify: `backend/klippeye_backend.py` (`LOGIN_PAGE`, `_login_page`)
- Test: `tests/backend/test_backend.py` (sign-in page), `tests/ui/settings_test.py` or a new `tests/ui/password_feedback_test.py`

**Interfaces:**
- Consumes: nothing from task 1.
- Produces: class `oui-shake` with `data-shake="odd" | "even"` (flip it on each failure so the animation plays again; no attribute = still), keyframes from today's `light-shake-a/-b` over `--oui-dur-slow`. `MorphButton({ busy, done, … })`: `busy` shows the spinner of `css/21-primitives.css` in place of the icon and sets `aria-busy`; `done` as today. `accessPost(url, body)` → `{ ok, message, error }`.

Behaviour (mockup board 3): in Settings → Access, «Change the password» / «Turn on the password» and the guest password's main button become `MorphButton`s: spinner while the request runs, then for 2 s a check and «Done» on success; on a refusal the field that is wrong shakes and gets the danger outline (`error === "password"`: the current / main password field; a problem from `newPasswordProblem`: the new password field), the message stays as today. The sign-in page `/login`: when it comes back with an error, the form shakes once on load and the password field has the `--bad` outline; `@media (prefers-reduced-motion: reduce)` turns the shake off. No spinner there: its CSP allows no script, and the browser replaces the page with the next one anyway.

- [ ] **Step 1: Failing tests:**
  - backend: `"1.190.0: the sign-in page shakes after a wrong password"`: POST `/login` with a wrong password → body contains `class="bad"` on the form and `@keyframes`; `"... and not on the first look"`: GET `/login` (password on, not logged in) → no `class="bad"`.
  - UI: `"1.190.0: a wrong current password shakes its field"`: mock `/api/auth/password` with 401 `{error:"password"}`, press the button → the current field's wrapper has `data-shake`; `"... and the button showed the spinner while waiting"`: hold the route 600 ms, the button has `aria-busy="true"` meanwhile; `"... a good one shows a check"`: 200 → the button shows «Fatto» and `.oui-morph__icon svg`; `"1.190.0: the camera light still shakes when it does not follow"` (keep the existing light test green, adapted to the new attribute).
- [ ] **Step 2:** Run them: FAIL.
- [ ] **Step 3:** Implement as above.
- [ ] **Step 4:** Build; run the tests, `tests/ui/micro_motion_test.py`, `tests/ui/motion_test.py` and the light button's test: PASS.
- [ ] **Step 5:** VERSION 1.190.0, CHANGELOG, docs where Access is described, status row, build, ruff, `--no-ui` suite, commit.

### Task 3: Swipe between the phone's pages

**Files:**
- Modify: `frontend/src/app/34-page-behaviors.js` (new hook `useTabSwipe`)
- Modify: `frontend/src/app/99-main.js` (call it on the phone with `tab` and `selectTab`; the tab order is `TAB_IDS`)
- Modify: `frontend/src/app/33-bottom-nav.js` (the pill follows the finger through a CSS variable)
- Modify: `frontend/src/css/20-layout.css` / `css/22-motion.css` (page offset while dragging, the pill's position)
- Modify: drag surfaces that need it get `data-no-swipe` (sliders of fans and heaters, bed mesh, camera, G-code viewer, image viewer, shaper charts, calibration frames, config editor: check each `pointerdown`/`touchstart` user in `app/`)
- Create: `tests/ui/tab_swipe_test.py` (touch helper as in `back_test.py:88-100`)

**Interfaces:**
- Consumes: nothing from tasks 1 and 2.
- Produces: `useTabSwipe({ enabled, tab, tabs, onSelect })` in `app/34-page-behaviors.js`; it sets `--swipe-dx` (px) on `.app-main` and `--swipe-at` (fractional tab index) on `.bottom-nav` while a finger drags, and removes them at the end.

Behaviour (mockup board 5), phone layout only, touch only (`touchstart` / `touchmove` / `touchend` on `window`, like pull-to-refresh, so a mouse never changes page):
- a gesture starts only with one finger, not within 24 px of the left or right edge, not on `SWIPE_IGNORE` of `59-settings.js` (move it to `34-page-behaviors.js` and share it) nor on `[data-no-swipe]`, an `input[type=range]`, or inside an element that scrolls sideways (`scrollWidth > clientWidth` with `overflow-x` auto/scroll), and not while a layer is open (`body:has(.modal, .confirm-overlay, .sheet-overlay, .screen)`, the rule the tab bar already uses);
- it is decided after 10 px: mostly sideways (|dx| > 1.5 × |dy|) → a swipe (then `preventDefault` on move, the page does not scroll); otherwise it is left alone for the rest of the touch (scroll, pull-to-refresh);
- while dragging: the page moves by `dx × 0.35`, the tab bar's pill by `dx / pageWidth` of a tab (none past the first or last tab: rubber band of `dx × 0.15`);
- on release: |dx| > 25 % of the width, or > 60 px in under 300 ms → `onSelect(next)` (the existing page change and its side entry play); otherwise the page and pill spring back (`--oui-spring`, `--oui-dur-spring`).

- [ ] **Step 1: Failing test** `tests/ui/tab_swipe_test.py`, phone 390 × 844 with `has_touch=True`, page File:
  - `"1.191.0: a swipe to the left goes to the next page"` (File → Config);
  - `"... to the right goes back"` (Config → File);
  - `"... a short drag springs back"` (60 px slow: same page, no `--swipe-dx` left on `.app-main`);
  - `"... a mostly vertical drag does not change page"`;
  - `"... a swipe from the screen's edge does not change page"` (start at x = 8);
  - `"... a swipe on a slider does not change page"` (Control page, a fan or speed slider);
  - `"... a swipe on a row that scrolls sideways does not change page"` (`.oui-segmented` made wider than its box);
  - `"... Home has no page before it"` (swipe right on Home stays on Home);
  - `"... not on the computer"` (1280 × 800: nothing happens).
- [ ] **Step 2:** Build and run it: FAIL.
- [ ] **Step 3:** Implement `useTabSwipe`, the CSS variables and the `data-no-swipe` marks.
- [ ] **Step 4:** Build; run the new test, `back_test.py`, `settings_test.py` (its swipe that closes the menu), `motion_test.py`, `traffic_test.py`, `laws_test.py`: PASS.
- [ ] **Step 5:** VERSION 1.191.0, CHANGELOG, `docs/GUIDE.md` / `docs/GUIDA.md` and FEATURES/FUNZIONI (the tab bar paragraph), retake the guide pictures if one shows the tab bar mid-swipe (none should), status row, build, ruff, `--no-ui` suite, commit.
