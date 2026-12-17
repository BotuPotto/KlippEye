# Removing the compatibility with old releases: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** delete every piece of code, test and text that exists only so that installations, data, apps or dashboards of
older KlippEye releases keep working.

**Architecture:** five removals, one per area (install scripts, backend data, notifier, dashboard, Android app), then
the docs. Each task is one branch from `origin/main`, one patch release, one PR, merged when CI is green, in order.

**Tech Stack:** bash, Python 3 (Flask backend, standard-library notifier), React without JSX, Kotlin.

**Spec:** the owner's words of 17 Dec 2026: «per ora solo io uso klippeye, ancora non l'ho distribuita, quindi non
esistono installazioni precedenti» and «la pulizia falla su tutto il codice». The only installation is the owner's
Raspberry; on 17 Dec it was reinstalled with `scripts/install.sh` from 1.197.6 (its systemd unit is now the current
template: `repair.sh --quiet`, `Nice=10`, no `ripara.conf` drop-in).

## Status

| Task | Status |
|---|---|
| 1. Install and command scripts | done (1.198.3, branch claude/nice-franklin-p4xytd) |
| 2. Backend: old data and old formats | done (1.198.4, branch claude/nice-franklin-p4xytd) |
| 3. Notifier | done (1.198.5, branch claude/nice-franklin-p4xytd) |
| 4. Dashboard | done (1.198.6, branch claude/nice-franklin-p4xytd) |
| 5. Android app | done (1.198.7, app 1.10.3, branch claude/nice-franklin-p4xytd) |
| 6. Docs and CLAUDE.md | done (1.198.8, branch claude/nice-franklin-p4xytd) |

## Global Constraints

- CLAUDE.md sections 3 and 4 apply: `/ponytail` for code, `/humanizer` for texts, English in code and docs, patch
  release per task with a CHANGELOG section, `python3 frontend/build.py` and the rebuilt page committed.
- Remove, never replace: no new compatibility code, no «if old then» branch, no migration of a migration.
- Code that serves a current feature stays even when an old release introduced it. Kept on purpose:
  the Firebase notification channel (a feature of the app), the waitress fallback to Flask's server (installs without
  apt, guide chapter 2 «Other systems»), the `vzbot` printer logo and brand (a printer, not an old name), the refusal of
  the public Firebase topic in `backend/notify_channels.py` (`PUBLIC_FIREBASE_TOPICS`: a security check), the
  second-printer instances (`--instance`), the old-version guard of the *other printers* menu only if it serves a
  printer running another release today (it does not: one printer).
- A test that only pins removed behaviour is deleted with it; a test of a behaviour that stays is kept and must pass.
- A dashboard text that disappears is removed from all 13 `frontend/src/i18n/*.json` files;
  `python3 frontend/tools/i18n.py check` must pass and report 0 unused.
- The owner's data must survive the update from the release before each task: see «Owner's data» below for what his
  Raspberry holds. A migration whose old data the owner does not have is removed; one whose old data he has stays and
  is reported to the controller.
- Comments that only say «before 1.x it was …» about removed code go; comments that explain current behaviour stay.

## Owner's data (17 Dec, read on his Raspberry)

Filled in by the controller from the owner's read-only check (old file names in `~`, `~/printer_data/config`, the
data folder and `alerts/`; the top-level keys of `ai.json`; old field names in `alerts/history.jsonl`; the keys of
Moonraker's `klippeye` database namespace). Task 2 and task 4 decide each migration from this section.

What the check found on 17 Dec:
- Data folder and `alerts/`: no `brain.json`, `allarmi`, `storico.jsonl`, `riparazioni.log`, `ripristino.json`,
  `non-riparare`, `.avvio-non-attivabile`, no `adesso`/`prima` pictures. `alerts/history.jsonl` has 0 lines with the
  1.1.x field names (`esito`, `action_originale`).
- `ai.json` top-level keys: `custom_base`, `keys`, `logs`, `monitor`, `monitor_backups`, `second_opinion`, `version`:
  the current shape, nothing of the pre-1.27 `{provider, api_key, model}`.
- Moonraker's `klippeye` namespace: `notifier` (`applied`, `lastAction`, `seen`, `version`) and `settings` (`_t`, `ai`,
  `camera`, `functions`, `language`, `layout`, `macros`, `materials`, `motion`, `network`, `notifications`, `notify`,
  `printer`, `printers`, `setup`, `zOffset`): `setup` is there (the pre-1.22 path is unused).
- The home folder still holds files of the prototype before KlippEye: `vzbot_ai_config.json` (already adopted: `ai.json`
  exists, so `_adopt_old_files` does nothing), `VzBot_Brain.py`, `vzbot_frontend_original.html`, `vzbot-notifier`,
  `service-account-vzbot.json.bak`, `.copiato-da-vzbot`. No code reads them once `ai.json` exists; the owner deletes them.

Decision: every data migration of task 2 and task 4 is removed; none of the old data is on the owner's Raspberry.

## Review Focus

1. The owner's Raspberry updating from the previous release through Moonraker: the service starts, the self-repair runs,
   every setting, AI key and notification channel is still there. Each task's PR body says how this was checked
   (`tests/e2e/` update scenarios).
2. `/usr/local/bin/klippeye-notifiche` left on the owner's Pi after task 1: it calls a script that no longer exists.
   Nothing in KlippEye may call it (benchmark's process list included); the owner removes it by hand.
3. The minute after an update when the page is newer than the service (CLAUDE.md, second printer): the dashboard must not
   break on a field the current backend always sends.
4. The phone app 1.10.x with the cleaned dashboard: the bridge's current shape (with the secret) still works.
5. `klippeye help` and the guide's command table list only the commands that exist.

---

### Task 1: Install and command scripts

**Files:** delete `scripts/ripara.sh`, `scripts/klippeye-notifiche`; modify `scripts/install.sh`, `scripts/repair.sh`,
`scripts/klippeye`, `scripts/benchmark.py`, `scripts/diagnose.py` (if it names removed files), `backend/klippeye_backend.py`
(only the code that calls `repair.sh --enable-at-start` and `REPAIR_MARK_LEGACY`), `tests/e2e/e2e_test.py`,
`tests/e2e/README.md`.

Remove:
- `install.sh`: writing and removing the `klippeye-notifiche` command; the `ripara.conf`/`repair.conf` drop-in
  clean-up; the old template placeholders (`@UTENTE@`, `@CODICE@`, `@DATI@`) and the `GESTITO-DA-KLIPPEYE` marker;
  `KLIPPEYE_BRAIN_URL`.
- `repair.sh`: the renames of `riparazioni.log`, `ripristino.json`, `non-riparare`, `.avvio-non-attivabile`; the
  Italian options (`--silenzioso`, `--attiva-avvio`); `--enable-at-start` and `enable_at_start()` (the drop-in for
  1.0.x/1.1.0 services) together with its caller in the backend.
- `klippeye`: the Italian command names, `KLIPPEYE_BRAIN_URL`, the fallbacks to `non-riparare` and `riparazioni.log`.
- `benchmark.py`: `klippeye-notifiche` in the KlippEye process names.

- [ ] **Step 1:** delete the e2e checks that pin the removed behaviour (`[blackout] the old name scripts/ripara.sh`,
  the old drop-in and old-log-name checks around lines 1119 to 1282, `klippeye-notifiche` in the install and undo
  checks); keep every other check.
- [ ] **Step 2:** add one e2e check `"1.198.x: no old script names"`: after `[install]`, neither
  `scripts/ripara.sh` nor `<bin>/klippeye-notifiche` exists. Run `python3 tests/e2e/e2e_test.py -k install`: FAIL.
- [ ] **Step 3:** make the removals above.
- [ ] **Step 4:** `python3 tests/e2e/setup.py && python3 tests/e2e/e2e_test.py`: every scenario passes;
  `bash -n scripts/*.sh scripts/klippeye`; `ruff check .`.
- [ ] **Step 5:** CHANGELOG (the owner already removed `/usr/local/bin/klippeye-notifiche` on 17 Dec). Commit, PR.

### Task 2: Backend, old data and old formats

**Files:** `backend/klippeye_backend.py`, `backend/ai_services.py`, `backend/ai_verdict.py`, `backend/false_alarms.py`,
`backend/access.py` (help line only), their tests in `tests/backend/`, `tests/ui/mock_server.py` where it serves an old
shape.

Remove, each unless «Owner's data» shows the old data on his Pi:
- `_migrate_data_names()` (`brain.json`, `allarmi`, `storico.jsonl`) and `_adopt_old_files()` (`vzbot_ai_config.json`,
  `vzbot_calibration_selected.json`);
- `_ALERT_KEYS_1_1` and `_english_alert()` (1.1.x alert history), the `adesso|prima` picture names;
- the old «Calibrations» choice (before 1.33, «THE OLD "CALIBRATIONS" CHOICE» block) and its route;
- `ai_services.py`: the pre-1.27 file shape `{"provider", "api_key", "model"}`, the pre-1.27 POST shapes and the legacy
  answer fields (`configured`, `provider`, `model`, `key_preview`) once task 4 no longer reads them (task 2 ships first:
  keep the fields the current dashboard reads, see Interfaces);
- the `ai_model` of Monitor thresholds before 1.27;
- `false_alarms.py`: deleting the items file of before 1.144.0;
- `ai_verdict.py`: Italian action words of releases before 1.6.0;
- the frame lookup for alarms recorded before 1.26.1;
- the `"error": "old"` answer for a KlippEye older than 1.61 (route at line ~4397);
- `lower_priority()` and its call (the unit sets `Nice=10`; the owner's unit has it since 17 Dec).

**Interfaces:**
- Produces: the `/api/ai/*` answers keep every field `frontend/src/app/59l-ai-services.js` reads today; task 4 lists
  the legacy fields it stops reading, and task 4's PR removes them from the backend too.

- [ ] **Step 1:** delete the backend tests that pin removed behaviour (`tests/backend/test_settings_detector.py`,
  `test_ai_services.py`, `test_monitor_ai.py`, `test_services.py`, `test_app_access.py`, `test_pi_load.py`: only the
  checks named after an old release's format); keep the rest.
- [ ] **Step 2:** add one check `"1.198.x: an old brain.json is not adopted"` in `test_settings_detector.py`: with a
  `brain.json` and no `monitor.json` in the data folder, the backend starts on defaults and `brain.json` is untouched.
  Run: FAIL.
- [ ] **Step 3:** make the removals.
- [ ] **Step 4:** `python3 tests/backend/test_backend.py` and `ruff check .` pass;
  `python3 tests/e2e/e2e_test.py -k update` passes.
- [ ] **Step 5:** CHANGELOG, build, commit, PR.

### Task 3: Notifier

**Files:** `notifier/klippeye_notifier.py`, `tests/notifier/test_watcher.py`, `tests/notifier/test_integration.py`.

Remove the Italian verdict words (`CONTINUA`, `PAUSA`, `CANCELLA`: «before 1.6.0») from the action reading, and any
other reading of a backend answer shape older than the current backend. The Firebase channel stays (a feature).

- [ ] **Step 1:** delete the watcher and integration checks that feed Italian verdicts or old answer shapes.
- [ ] **Step 2:** add `"1.198.x: an Italian verdict word is not an action"`: a `last_analysis` with action `"PAUSA"`
  gives no pause notice. Run: FAIL.
- [ ] **Step 3:** remove. Step 4: `python3 tests/notifier/test_watcher.py`, `test_integration.py`, `test_services.py`
  pass. Step 5: CHANGELOG, commit, PR.

### Task 4: Dashboard

**Files:** under `frontend/src/app/`: `17-backend.js`, `59a-detector-settings.js`, `59b-software-settings.js`,
`59d-access-settings.js`, `59i-notification-channels.js`, `59l-ai-services.js`, `11-utils.js`, `16-settings.js`,
`53-ai-views.js`, `55-ai-monitor.js`, `57-calibration.js`, `31b-printers.js`, `45-print-progress.js`,
`51a-config-versions.js`, `59-settings.js`, `59c-app-update.js`, `59e-recordings.js`, `59f-camera-calibration.js`;
`frontend/src/i18n/*.json`; `tests/ui/*` that serve old shapes; the backend fields named in task 2's Interfaces.

Remove: the «service older than 1.0 / 1.2.0 / 1.61 / 1.104 / 1.171» branches and their texts; the `vz_` storage-key
move; the copy of the last analysis kept before 1.25; settings saved before 1.5.0 and 1.22 (unless «Owner's data» shows
them); the old «Calibrations» choice reader; the Italian verdict words in `53-ai-views.js`; the toast for an app before
1.6.0; the colours comment of the editor before 1.41 if no code depends on it. Rewrite the «Android app» note in
Settings → Updates (`59b-software-settings.js`): it says «GitHub builds the app when you upload the android/ folder; it
reaches the Raspberry with «Update KlippEye»», which is a developer's view and stale since 1.197.0 (the Raspberry
downloads the APK from the release the first time a phone asks); the new note says what the user does, in 13 languages.

- [ ] **Step 1:** delete the UI test checks that serve an old backend (`tests/ui/mock_server.py` old shapes and the
  checks using them).
- [ ] **Step 2:** no new test: the task removes branches that the current backend never reaches, so no behaviour
  changes. The guard is Step 4: the browser suite and `i18n.py check` reporting 0 unused texts.
- [ ] **Step 3:** remove, clean the 13 language files, rebuild.
- [ ] **Step 4:** `python3 frontend/tools/i18n.py check` (0 missing; the summary line says 0 unused); browser tests
  `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers bash tests/ui/run_all.sh`; `tests/test_docs.py`.
- [ ] **Step 5:** CHANGELOG, commit, PR.

### Task 5: Android app

**Files:** `android/app/src/main/java/com/klippeye/app/DashboardBridge.kt`, `AppInstaller.kt`, `Notifications.kt`,
`PushSettings.kt`, `android/VERSION`, `android/README.md`, the app's unit tests.

Remove: the bridge methods' shape of dashboards older than 1.197.3 (the `refused` path); the cache folder
`aggiornamenti` of app 1.7 and before; the one-time unsubscribe from `PushSettings.OLD_TOPIC` and its preference
`vecchio_tolto`. Bump `android/VERSION` (patch).

- [ ] **Step 1:** delete the unit tests of the removed paths; Step 2: `cd android && ./gradlew testDebugUnitTest
  assembleDebug` passes (CI's «Android app compiles» job); Step 3: CHANGELOG («Android app 1.10.3»), commit, PR.

### Task 6: Docs and CLAUDE.md

**Files:** `android/README.md` (bridge line 145), `docs/GUIDE.md`, `docs/GUIDA.md`, `docs/API.md` (legacy AI fields),
`CONTRIBUTING.md`, `tests/README.md`, `CLAUDE.md` (section 8: this plan done; section 3: no compatibility code for
old releases until KlippEye is distributed).

- [ ] **Step 1:** `grep -rn -E "before 1\.[0-9]|older than 1\.|still work|old name" docs *.md android ml tests --include=*.md`
  finds only CHANGELOG and plans/audits.
- [ ] **Step 2:** `python3 tests/test_docs.py` passes. Step 3: CHANGELOG, commit, PR.
