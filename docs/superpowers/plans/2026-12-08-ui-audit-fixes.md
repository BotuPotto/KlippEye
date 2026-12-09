# Interface audit of 8 Dec: fix plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** fix the findings of `docs/audits/2026-12-08-ui-audit.md` (the numbers below are its findings), most visible
first: the pad's overlapping numbers and the card order that resets.

**Architecture:** small changes in the dashboard (`frontend/src/`), one in the layout store that moves the card layout
from the browser's storage to the Raspberry's settings, and one backend ↔ dashboard test for the monitor's status lines.
Nothing new on the Pi; no new polling.

**Tech Stack:** React 18 without JSX (`h()`), the committed page built by `python3 frontend/build.py`, plain `check()`
test scripts, Playwright UI tests against `tests/ui/mock_server.py`.

**Spec:** the owner's message of 8 Dec (Italian): «check the whole interface, in code and on screen, in every case:
errors, inconsistencies, overlaps and any other graphic error, like the numbers of the movement crown overlapping in the
photo; also redundancies, logic and working errors. The order of the cards often resets even when I change it.»

## Global Constraints

- Read CLAUDE.md sections 3 to 5 first: /ponytail for code, /humanizer for texts, every user-facing text in all 13
  languages (`python3 frontend/tools/i18n.py check`), the design system, section 4's steps (VERSION, CHANGELOG, rebuilt
  page committed, `ruff check .`).
- One task = one branch from `origin/main` (after the previous task's merge), one release, one PR.
- Releases: Task 1 1.187.2, Task 2 1.188.0, Task 3 1.188.1, Task 4 1.188.2, Task 5 1.188.3, Task 6 1.188.4.
- A change to the phone layout must not change the desktop one and vice versa (except where a task says so).
- The audit's scripts (`docs/audits/2026-12-08-ui-proofs/sweep.py`, `layers.py`) are run again at the end of each task
  on the pages it touched; the finding's picture must be clean.

## Status

| # | Task | Findings | Status |
|---|---|---|---|
| 1 | Pad step numbers that do not overlap | 1 | done (1.187.2, branch claude/klippeye-interface-audit-mdsagn) |
| 2 | The card layout kept on the Raspberry; no «tablet» kind | 2, 9 | done (1.188.0, branch claude/klippeye-interface-audit-mdsagn) |
| 3 | The monitor's status lines all translated | 3 | done (1.188.1, branch claude/klippeye-interface-audit-mdsagn) |
| 4 | One way to write numbers and durations | 4, 5 | done (1.188.2, branch claude/klippeye-interface-audit-mdsagn) |
| 5 | Texts: services, shaper axes (Calibrate menu left in English, owner 9 Dec) | 6, 7, 8 | done (1.188.3, branch claude/klippeye-interface-audit-mdsagn) |
| 6 | Narrow screens and small looks | 10 to 17 | done (1.188.4, branch claude/klippeye-interface-audit-mdsagn) |

## Task 1: pad step numbers (finding 1)

Files: `frontend/src/app/44-movement.js` (`padStepLabels`), `frontend/src/css/` (only if the label class needs it),
`tests/ui/motion_steps_test.py`.

- [ ] **Step 1: failing test.** In `motion_steps_test.py`, with xy steps 1/10, 1/10/50 and 1/10/50/100, at 320, 390 and
  1280 px: no two `.jog-ring-num` bounding boxes intersect (`"1.187.2: …"`). Run it: it fails with four steps.
- [ ] **Step 2: change.** The label is the step without a sign. With one or two rings both labels stay on the up-right
  and down-left gaps as now. From three rings, ring i writes its number on the up-right gap when i is even and on the
  down-left gap when i is odd, so two labels on a gap are two rings apart. Keep the 12 px minimum (`12.5 / scale`).
- [ ] **Step 3:** test passes; `tests/ui/a11y_test.py` and `motion_test.py` still pass; picture at 390 and 1280.
- [ ] **Step 4:** VERSION, CHANGELOG («the numbers on the pad no longer overlap with the 50 and 100 steps»), build, PR.

## Task 2: the card layout on the Raspberry (findings 2 and 9)

Files: `frontend/src/app/19-layout.js`, `frontend/src/app/59o-appearance.js`, the settings sync
(`useSettingsSync`, `createSettingsStore` in `app/16-settings.js`), `frontend/src/app/99-main.js` (`HOME_HALF`),
`tests/ui/settings_sync_test.py`, a new check in `tests/ui/app_test.py` or a new `tests/ui/layout_store_test.py`.

- [ ] **Step 1: failing tests.** (a) A layout saved at 390 px shows the same order at 844 × 390. (b) A layout saved on
  `127.0.0.1` shows the same order on `localhost` (same mock). (c) «Usual order, everything shown» asks first.
- [ ] **Step 2: no tablet.** `layoutDeviceNow()`: computer from 1100 px, else phone. Remove `tablet` from
  `LAYOUT_DEVICES`, `LAYOUT_DEFAULTS`, the 1.66 migration copy and the Appearance chips; a saved `devices.tablet` is
  ignored. `HOME_HALF` and the `md:` grid of `HomePage` go.
- [ ] **Step 3: on the Raspberry.** The `devices` part of the layout (order and hidden cards per kind of device) moves to
  the dashboard settings in Moonraker's database, through the same sync that keeps other settings
  (only what changed on top of the Raspberry's copy, 1.145.0). Folded cards, hints, accent, look and mode stay on the
  device. On first load, a local layout with an order and no copy on the Raspberry is sent up once.
- [ ] **Step 4:** the full reset goes through a `ConfirmDialog`; the Cards note says «During a print Home shows only
  the cards that matter then» (13 languages).
- [ ] **Step 5:** tests pass; `settings_test.py`, `desktop_test.py`, `home_moments_test.py`, `laws_test.py`; VERSION
  minor; CHANGELOG; docs (`docs/FEATURES.md`, `docs/FUNZIONI.md`, guides where Appearance is described).

## Task 3: the monitor's status lines (finding 3)

Files: `frontend/src/app/55-ai-monitor.js` (`DETECTOR_STATUS_TEXTS`, the `.slice(0, 30)`), its CSS,
`tests/backend/test_backend.py` (or a small new test file in `tests/`).

- [ ] **Step 1: failing test.** Read `backend/klippeye_backend.py`, collect every string or f-string assigned to
  `stats["status"]` (replace `{…}` by a sample value), read the patterns of `DETECTOR_STATUS_TEXTS` from the source,
  and check each line matches one. It fails today for «scanning», «stopped», «cooldown 12s», «idle (state=…)», «local
  model: …», the «AI: …» lines.
- [ ] **Step 2:** a pattern and a `tx()` text (13 languages) for each; the model's or service's own words inside an «AI:»
  line stay as they are. The panel shows the whole line on one line with a CSS ellipsis, no slice.
- [ ] **Step 3:** CHANGELOG notes the rule written twice in CLAUDE.md section 1 («Rules written twice»).

## Task 4: numbers and durations (findings 4 and 5)

Files: `frontend/src/app/11-utils.js`, `45-print-progress.js`, `20b-uploads.js`, `47-files.js`, `47b-history.js`,
`44b-z-offset.js`, `43-heaters.js`, `71-desktop-pages.js`, other `toFixed` shown as text.

- [ ] **Step 1: failing test.** In Italian on the mock: the print card, the Z-offset card, the heaters and a file card show
  no number with a «.» decimal point; the print card's elapsed time is «21 min», not «21:00».
- [ ] **Step 2:** `formatNumber(value, digits)` in `11-utils.js` (`toLocaleString(LOCALE, {minimumFractionDigits,
  maximumFractionDigits})`); every number shown as text uses it (values in inputs and G-code stay with «.»).
- [ ] **Step 3:** one `formatDuration(seconds)` («45 s», «21 min», «1 h 05 min», «2 d 3 h» from 48 h on); the uploads,
  files and history use it; their own functions are deleted. Unit words through `tx()`.

## Task 5: texts (findings 6, 7, 8)

- [ ] Services (`31a-power-menu.js`): the sub-state is shown only when it differs in meaning from the state
  (`exited`, `auto-restart`, `start-pre`…), translated with `txc("service", …)`. Test in `tests/ui/peripherals_test.py`
  or the power menu's test: «attivo • running» no longer appears.
- [ ] ~~«Calibrate» menu~~ dropped: the owner wants it left in English (9 Dec). Was: (`44a-bed-tools.js`): `tx("Bed screws")` / `tx("Axis twist")` as titles, the Klipper section
  names as the small text.
- [ ] Shaper chart (`57b-shaper.js`): the «×10³» multiplier beside the chart's title, not on the axis; an X label is
  skipped when it would touch the next one. Test: the audit's overlap check finds nothing in `.shaper-chart` at 320 and
  390.

## Task 6: narrow screens and small looks (findings 10 to 17)

- [ ] Next prints: under 360 px the «Print» button is icon-only (`aria-label` kept). Test at 320: the name box is at
  least 150 px.
- [ ] Settings title: one-word titles fit at 320 px (17 px under 360 px).
- [ ] `word-break: break-all` → `overflow-wrap: anywhere` for inline code and file names.
- [ ] Desktop file detail at 800 px high: the actions visible without scrolling the column.
- [ ] `oui-btn--primary:disabled` faded like the other disabled buttons.
- [ ] History statistics: no value cut at 320 px (two columns under 360 px).
- [ ] The editor's search panel (`.cm-search`) styled with the dashboard's tokens, labels 13 px; `a11y_test.py` opens it.
- [ ] Notes inside the «AI for the logs» panel at 4.5:1 or more (`--oui-text-2` on a nested surface).
