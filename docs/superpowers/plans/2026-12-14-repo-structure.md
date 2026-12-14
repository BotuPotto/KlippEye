# Repository structure fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the findings of the repository structure audit of 14 Dec 2026 (chat report, findings 1 to 12) with the smallest changes that work.

**Architecture:** Six independent tasks, one release and one PR each, run in order on the branch `claude/adoring-heisenberg-l3386v` (restarted from `origin/main` after each merge). No behaviour of the dashboard changes except task 5 (where the Raspberry gets the APK from).

**Tech Stack:** Python 3 (backend, CI scripts, tests as plain scripts with `check()`), GitHub Actions, bash.

**Spec:** the audit report of 14 Dec 2026 (in the chat; summary in the table below).

## Status

| Task | Finding | Status |
|---|---|---|
| 1. Housekeeping: one logo folder, audit proofs out, CI skips notes-only changes | 7, 8, 10, 12 | done (1.196.1, branch claude/adoring-heisenberg-l3386v) |
| 2. UI tests: pairs merged, mock routes checked against the backend | 4, 6 | done (1.196.2, branch claude/adoring-heisenberg-l3386v) |
| 3. Backend: texts and the AI verdict rules out of `klippeye_backend.py` | 3 | done (1.196.3, branch claude/adoring-heisenberg-l3386v) |
| 4. `test_backend.py` split by area, check names in English | 5, 12 | done (1.196.4, branch claude/adoring-heisenberg-l3386v) |
| 5. The APK as a GitHub release asset, not a file in git | 1 | done (1.197.0, branch claude/adoring-heisenberg-l3386v) |
| 6. CLAUDE.md slimmer: the design system in `frontend/DESIGN.md` (with what is still true of `NOTES-it.md`) | 11, 12 | done (1.197.1, branch claude/adoring-heisenberg-l3386v) |

Not done, and why (decided while planning, after reading the code):
- Finding 2 (signing key in the repo): by design. `ci/app_ci.py` refuses a password shorter than `MIN_PASSWORD` and asks for `openssl rand -base64 24`; with a random password of that length the encrypted key cannot be brute-forced. Moving it to a secret would not take it out of git history. The owner checks the password was random (guide at the end of the work).
- Finding 9 (one language per page): `txIn(lang, text)` translates notification texts into the shared language at run time, so the page needs the other dictionaries; the page is already gzip-compressed with an ETag, so a phone downloads it once per update. The gain does not pay the risk.
- Finding 12, `scripts/klippeye-notifiche` and `android/chiave/`: the first is already the deprecation path (a wrapper of `klippeye`), the second keeps its name on purpose (comment in `app.yml`: forks build from it).

## Global Constraints

- Read CLAUDE.md sections 3 to 5 first: /ponytail for code, /humanizer for texts, 13 languages for any user-facing text, section 4's steps.
- Each task: bump `VERSION` (patch), a short section at the top of `CHANGELOG.md` from the user's point of view («Nothing changes for you: …» when that is the truth), `python3 frontend/build.py` and commit the page.
- New check names start with the release (`"1.196.1: …"`).
- `ruff check .` passes; `bash tests/run_all.sh --no-ui` passes; UI tests touched run with `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers`.
- Code, comments, commit messages in English. Commit with `git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit`, message ending with the session's attribution lines.
- Every file moved or deleted: grep the whole tree (docs, tests, workflows, CLAUDE.md, READMEs) for its path and fix every reference.

## Review Focus

- A deleted or moved file still named somewhere (a doc link, a workflow `paths:`, `CLAUDE.md`): `tests/test_docs.py` catches doc links only; grep for the rest.
- Check counts: a split or merged test file must run the same checks as before (count the `check(` calls that pass before and after).
- The Raspberry without internet (task 5): the dashboard must say why the app cannot be downloaded, never serve a half file.
- A Raspberry still on an old version during task 5's change-over: `apk/version.json` without the new field and the APK file still in git must keep working.
- CI skipped for a change that needed it (task 1): the ignored paths must be only files no test reads.

---

### Task 1: Housekeeping (release 1.196.1)

**Files:**
- Delete: `android/tools/assets/` (4 files, identical to `frontend/tools/assets/`)
- Modify: `android/tools/make_icons.py` (`LOGO`, `LOGO_MONO` → `os.path.join(ROOT, "..", "frontend", "tools", "assets", …)`), `android/tools/make_notification_icon.py` (docstring path), `android/README.md` (line ~218: the logo is in `frontend/tools/assets/`)
- Delete: `docs/audits/2026-11-24-proofs/`, `docs/audits/2026-12-08-ui-proofs/`
- Modify: `docs/audits/2026-11-24-full-audit.md`, `docs/audits/2026-12-08-ui-audit.md`: every link into a proofs folder becomes a permalink `https://github.com/BotuPotto/KlippEye/blob/0b65be5/<path>` (pictures: `https://raw.githubusercontent.com/BotuPotto/KlippEye/0b65be5/<path>`); one line at the top of each: «The proofs were removed from the tree on 14 Dec 2026; the links point to the last commit that had them.»
- Modify: `pyproject.toml` (drop `"docs/audits/*-proofs"` from `extend-exclude`)
- Modify: `.gitignore` (the Italian comment of the Android block in English, same meaning)
- Modify: `.github/workflows/tests.yml`: `paths-ignore: ['CLAUDE.md', 'docs/superpowers/**', 'docs/audits/**']` under both `pull_request:` and `push:`

- [ ] **Step 1:** `md5sum` the two asset folders; they must match before deleting.
- [ ] **Step 2:** Make the moves above; `python3 android/tools/make_icons.py` and `python3 android/tools/make_notification_icon.py` run and `git status` shows no change under `android/app/src/main/res` (same logo in, same icons out).
- [ ] **Step 3:** `grep -rn "proofs/\|android/tools/assets\|tools/assets" --exclude-dir=.git .` shows only the permalinks and `frontend/tools/assets`.
- [ ] **Step 4:** `python3 tests/test_docs.py` and `ruff check .` pass (ruff now also lints nothing new: the proofs are gone).
- [ ] **Step 5:** Check `tests/test_docs.py` does not read any ignored path (its `DOCS` list: README, docs/GUIDE…, no CLAUDE.md, no plans, no audits).
- [ ] **Step 6:** VERSION 1.196.1, CHANGELOG, build, commit.

### Task 2: UI tests (release 1.196.2)

**Files:**
- Merge `tests/ui/light_test.py` into `tests/ui/lights_test.py`; `tests/ui/notify_test.py` into `tests/ui/notifications_test.py`; `tests/ui/layout_store_test.py` into `tests/ui/layout_test.py`; `tests/ui/narrow_small_test.py` into `tests/ui/narrow_test.py`
- Rename `tests/ui/gcodeview_test.py` → `tests/ui/files_search_test.py` (it tests the file search and order, not the viewer), `tests/ui/home_task7_test.py` → `tests/ui/home_cards_test.py`
- Create: `tests/test_mock_routes.py`; Modify: `tests/run_all.sh` (one `step "mock routes match the backend" python3 "$HERE/test_mock_routes.py"`), `tests/README.md`

**Interfaces:** none for later tasks.

- [ ] **Step 1:** Before merging, run each pair and note its PASS count: `cd tests/ui && PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers python3 <t>.py ../../frontend/klippeye_frontend.html /tmp/ui-<t> 9950`.
- [ ] **Step 2:** Merge: the second file's body runs after the first's in one `main` (or one top-level flow, as the file does now), with one mock server start; keep every check; the docstring tells both stories in one paragraph. The merged file's PASS count = sum of the two.
- [ ] **Step 3:** Fix every reference to the old names (`grep -rn "light_test\|notify_test\|layout_store_test\|narrow_small_test\|gcodeview_test\|home_task7_test"`: CLAUDE.md, tests/README.md, plans may keep historical names).
- [ ] **Step 4: Write `tests/test_mock_routes.py`.** It reads `@app.route("<rule>"` from `backend/klippeye_backend.py` and from `tests/ui/mock_server.py` with a regex (no import: the mock reads `sys.argv`), turns `<conv:name>` into `<>` in both, and checks (plain `check(name, ok, detail)` style):
  - `"1.196.2: every /api/ route of the mock exists in the backend"`: mock rules starting with `/api/` minus backend rules = empty; the detail lists the extra ones.
  A mock route with no backend twin found now is either a backend route registered another way (grep `add_url_rule` and the catch-all proxy) or dead mock code: delete the dead ones, add a short named allow-list with a comment for the others.
- [ ] **Step 5:** Run it; break it on purpose once (add a fake `@app.route("/api/nope")` to a copy) to see it fail.
- [ ] **Step 6:** VERSION 1.196.2, CHANGELOG, build, commit.

### Task 3: Backend texts and AI verdict rules in their own modules (release 1.196.3)

**Files:**
- Create: `backend/texts.py`: `LANGUAGES`, `LANGUAGE_NAMES`, `I18N_DIR` (from `__file__`: `../frontend/src/i18n`), `_I18N`, `_dictionary(lang)`, `btn(text)`, `bt(text, lang="en", **values)`, moved as they are from `klippeye_backend.py` lines ~323–367. `LANG_COOKIE` and `_lang()` stay in the backend (they need Flask's `request`).
- Create: `backend/ai_verdict.py`: the pure helpers of the monitor section, moved as they are with their constants: `same_place`, `bed_rect`, `crop_rect`, `started_by_progress`, `largest_side`, `empty_bed_doubt`, `distrust_empty_bed`, `part_hint`, `confirm_stop`, `normalize_action`, `build_ai_prompt`, `apply_min_confidence`, `real_print_check`, plus the constants only they use (`BED_MARGIN`, `CROP_MARGIN`, `CROP_MIN`, `EMPTY_BED_*`, `AI_DEFECT_KEYS`, `AI_CONFIRM_DELAY_S` if not used elsewhere — keep a constant in the backend if the backend uses it too, and import it from the new module there). It imports `from texts import bt, LANGUAGE_NAMES`.
- Modify: `backend/klippeye_backend.py`: `from texts import LANGUAGES, LANGUAGE_NAMES, bt, btn  # noqa: E402` and `from ai_verdict import (...)  # noqa: E402` with every moved name, so `kb.<name>` keeps working for the tests and the rest of the file. Fix the section markers: «end CAMERA CALIBRATION» goes right after the calibration routes (before PRINTER FUNCTIONS).
- Modify: CLAUDE.md, the backend modules table: two rows (`texts.py`: the backend's texts in 13 languages, from the dashboard's dictionaries; `ai_verdict.py`: the AI monitor's pure rules: the prompt, the verdict's reading and downgrades, the boxes of the views).
- Test: `tests/backend/test_status_texts.py` or a new check in `tests/backend/test_monitor_loop.py`: `"1.196.3: the AI verdict rules live in ai_verdict.py and the backend uses the same functions"`: `kb.build_ai_prompt is ai_verdict.build_ai_prompt` (and the same for `normalize_action`, `bt`).

**Interfaces:** Produces `backend/texts.py` and `backend/ai_verdict.py` (task 4 may import them in tests).

- [ ] **Step 1:** Write the identity check; run it: fails (`No module named ai_verdict`).
- [ ] **Step 2:** Move the code (cut and paste, no rewrite); grep tests and scripts for monkeypatching of a moved name (`kb.<name> =`, `setattr(kb, "<name>"`): a patched name that a function still in the backend calls keeps working (the import binds it in the backend's namespace); a patched name used inside `ai_verdict.py` must be patched there instead: fix the test.
- [ ] **Step 3:** `grep -rn "klippeye_backend" scripts ml tests` for code that reads these functions by parsing the file (`ast`, regex on the source): `tests/ui/mock_server.py` reads `CONFIG_SPEC` only; check nothing else.
- [ ] **Step 4:** `ruff check .`, `python3 tests/backend/test_backend.py` (background, ~10 min), `test_monitor_loop.py`, `test_status_texts.py`, `scripts/replay.py --help` all pass.
- [ ] **Step 5:** `tests/e2e/` copies the program tree: run `python3 tests/e2e/e2e_test.py` (or the CI job's command) and check the new files are installed (they are in `backend/`, copied whole).
- [ ] **Step 6:** VERSION 1.196.3, CHANGELOG, build, commit.

### Task 4: `test_backend.py` split by area (release 1.196.4)

**Files:**
- Create: `tests/backend/brain.py`: what every part needs: `ROOT`, `tmp()`, `check()` with the PASS/FAIL counters and `finish()` (prints `"%d PASS, %d FAIL"` and exits 1 on a failure), `load_brain(...)`, the fakes it uses (moved from the top of `test_backend.py`, lines 1–96).
- Split `tests/backend/test_backend.py` into files named by area, cutting at its existing `print("== …")` sections: `test_settings.py` (settings, API), `test_detector.py` (detector, anti false alarms, recorder, replay, masks, zones), `test_monitor_ai.py` (AI requests, 1.102 / 1.104 sections, false-alarm memory, local model routes), `test_app_logos_updates.py` (Android app routes, logos, page, update channel), `test_services.py` (web server, shaper, config versions, guest, benchmark, live connection, HTTPS, web front, uploads, logs, MQTT). Each file starts with `from brain import *` and rebuilds the objects it uses (a `b_ai = load_brain(...)` the section needed from an earlier one).
- Keep `tests/backend/test_backend.py` as a 10-line runner that runs the parts one after another (so CI's command and CLAUDE.md's `python3 tests/backend/test_backend.py` stay valid) and passes `--quick` on.
- Translate every Italian check name and `print("== …")` title to English (same meaning).
- Modify: `tests/run_all.sh` header comment, `tests/README.md`, CLAUDE.md section 4 step 5 (one line: the parts can run alone).

- [ ] **Step 1:** On main, run `python3 tests/backend/test_backend.py > /tmp/before.log` and keep the PASS count (762 checks expected; note the exact number).
- [ ] **Step 2:** Split; each part runs alone and passes.
- [ ] **Step 3:** `python3 tests/backend/test_backend.py`: total PASS = the number of step 1, 0 FAIL. A section that needed an earlier section's state and was given a fresh one must still check the same thing.
- [ ] **Step 4:** `grep -c "check(" tests/backend/test_*.py` total ≥ before; `grep -rn "test_backend.py"` references fixed where they meant a part.
- [ ] **Step 5:** VERSION 1.196.4, CHANGELOG, build, commit.

### Task 5: The APK as a GitHub release asset (release 1.197.0)

**Files:**
- Modify: `ci/app_ci.py`: `publish` writes `apk/version.json` with a new field `"asset": "https://github.com/<owner>/<repo>/releases/download/app-v<version>/KlippEye.apk"` (owner/repo from `GITHUB_REPOSITORY`, default `BotuPotto/KlippEye`); `read_published` accepts a version.json with `asset` and no local APK as published; `save` commits only `apk/version.json` and runs `git rm --cached --ignore-unmatch apk/KlippEye.apk` (the change-over: the old file leaves git at the first new app release).
- Modify: `.github/workflows/app.yml`: a step before «Save in the repository»: `gh release create "app-v$VERSION" apk/KlippEye.apk --title "Android app $VERSION" --notes "The APK of the Android app; the Raspberry downloads it from here." --latest=false` (env `GH_TOKEN: ${{ github.token }}`); the header comment says where the APK goes.
- Modify: `.gitignore`: `apk/KlippEye.apk`.
- Modify: `backend/klippeye_backend.py`, section ANDROID APP:
  - `read_apk_info()`: when `apk/KlippEye.apk` is missing but `version.json` is valid and has `asset` (an `https://github.com/` address), returns available with `size` and `sha256` from version.json (the file is checked when downloaded).
  - `app_apk()`: when the local file is missing, `_downloaded_apk(info)` gets the asset once into `DATA_DIR/app/KlippEye-<version>.apk` (stream with `requests`, timeout 30 s, at most `size` bytes, temp name + `os.replace`, under `_apk_lock`), checks size and SHA-256 against version.json, deletes older `KlippEye-*.apk` there, then serves it. A failure: 503 `{"ok": False, "error": bt("The app could not be downloaded from GitHub: {why}", _lang(), why=…)}`; a wrong fingerprint deletes the file and says so. The downloaded file is reused while it matches.
  - The local `apk/KlippEye.apk` (old Raspberry trees, the e2e test) still wins when present: nothing changes for them.
- Modify: 13 dictionaries for the new texts (`python3 frontend/tools/i18n.py check`).
- Modify: `android/README.md` («How the APK is made»), `docs/FEATURES.md` + `docs/FUNZIONI.md` where they say the APK is in the repository, `tests/e2e/e2e_test.py` only if it breaks.
- Test: `tests/app/app_ci_test.py`: `"1.197.0: publish writes the asset address"`, `"... decide: version.json with asset and no APK file -> already published"`, `"... save commits version.json only and drops a tracked APK"` (in the existing fake git repo of the test). `tests/backend/test_backend.py` (or its app part after task 4): with a fake HTTP server serving the APK bytes: `"1.197.0: no local APK, asset given -> /app/KlippEye.apk downloads, checks and serves it"`, `"... a wrong fingerprint -> 503, nothing kept"`, `"... GitHub not reachable -> 503 with the reason"`, `"... the second request is served from the kept copy"`.

- [ ] **Step 1:** Write the CI checks; run `python3 tests/app/app_ci_test.py`: the new ones fail.
- [ ] **Step 2:** Implement `ci/app_ci.py`; checks pass.
- [ ] **Step 3:** Write the backend checks (point `asset` at the fake server: the backend accepts `https://github.com/` addresses only, so the test sets a module constant `APK_ASSET_PREFIX` to the fake server's address); they fail.
- [ ] **Step 4:** Implement the backend; checks pass; the Android unit tests are untouched (the phone still downloads `/app/KlippEye.apk` from the Raspberry).
- [ ] **Step 5:** `bash tests/run_all.sh --no-ui`, `python3 tests/e2e/e2e_test.py` pass.
- [ ] **Step 6:** VERSION 1.197.0, CHANGELOG («The app's file no longer travels with every update of KlippEye: the Raspberry downloads it from GitHub the first time a phone asks for it»), build, commit.

### Task 6: CLAUDE.md slimmer (release 1.197.1)

**Files:**
- Create: `frontend/DESIGN.md`: CLAUDE.md section 5 moved as it is, plus anything in `frontend/NOTES-it.md` that is still true and not already in section 5, `frontend/README.md` or `docs/` (in English).
- Delete: `frontend/NOTES-it.md`.
- Modify: CLAUDE.md: section 5 becomes 5 lines (where the design system is, the three rules a change breaks most often: tokens only, 13 languages, `Presence` for layers); the list of longer documents at the top names `frontend/DESIGN.md` instead of `frontend/NOTES-it.md`; section 7's brief line says «sections 3, 4 and `frontend/DESIGN.md`»; section 8 «Plans» gets this plan's line.
- Modify: every reference to `NOTES-it.md` (`grep -rn "NOTES-it"`).

- [ ] **Step 1:** Diff NOTES-it.md against section 5 and frontend/README.md; list what is only in NOTES-it and still true (check each against the code: a class name, a file, a value).
- [ ] **Step 2:** Write DESIGN.md (/humanizer), trim CLAUDE.md, delete NOTES-it.md.
- [ ] **Step 3:** `python3 tests/test_docs.py` passes; `wc -c CLAUDE.md` smaller by at least 12 KB.
- [ ] **Step 4:** VERSION 1.197.1, CHANGELOG, build, commit.
