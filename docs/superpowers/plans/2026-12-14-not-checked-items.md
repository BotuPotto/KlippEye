# The audit's «not checked» items: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix what the second pass of the 14 Dec structure audit found in the parts it had left unchecked: the Android app, the dashboard's CSS, `ml/LEGGIMI.md`, and the HTTPS pin the dashboard gives the app.

**Architecture:** One dashboard/docs release first (KlippEye 1.197.3), because the app's new bridge rule needs a dashboard that already speaks it; then three app releases (1.10.0 security, 1.10.1 robustness, 1.10.2 tidy-up and languages), each also a KlippEye patch release so the changelog and the page stay in step.

**Tech Stack:** Kotlin Android app (`android/`, Gradle, JUnit unit tests run by CI with `testDebugUnitTest`), React-without-JSX dashboard (`frontend/src/`), Flask backend.

**Spec:** the audit findings: Android app audit (numbers below are its finding numbers; its text is copied into each task) and the controller's notes of 14 Dec on CSS, docs, the APK weight and shallow clones (in the status table's notes).

| Task | What | Status |
|---|---|---|
| 1. Dashboard and docs: HTTPS pin only with nginx, the bridge secret, dead CSS, `ml/LEGGIMI.md` | Android 1, 7 (dashboard half) | done (1.197.3, branch claude/adoring-heisenberg-l3386v) |
| 2. App 1.10.0, security: install check, pinned fallback, bridge secret, localhost, ntfy over http, intent flags, downloads, content access | Android 2, 3, 7, 8, 11, 13, 14, 15 | done (1.197.4 / app 1.10.0, branch claude/adoring-heisenberg-l3386v) |
| 3. App 1.10.1, robustness: ntfy ids per server, error page, changed certificate, configuration changes, keyboard, listener restarts, one search | Android 4, 5, 6, 9, 10, 12, 16 | done (1.197.5 / app 1.10.1, branch claude/adoring-heisenberg-l3386v) |
| 4. App 1.10.2, tidy-up: files split, dead code, shared helpers, 13 languages | Android 17, 18, 19, 22 | done (1.197.6 / app 1.10.2, branch claude/adoring-heisenberg-l3386v) |

Not done, and why:
- Android 20 (first pin is trust on first use over http): there is no other channel for the fingerprint; the design is reasonable.
- Android 21 (lint never fails, targetSdk 34, `ACTION_VIEW` install): raising targetSdk turns on edge-to-edge and needs its own work; `PackageInstaller` sessions are a bigger change than the gain today.
- Shallow clones: `git clone --depth 1` leaves Moonraker without a tag to describe (it shows an «inferred» version), so the guides keep the full clone. The 48 MB of old APKs in history leave only by rewriting history, which is the owner's call.

## Global Constraints

- Read CLAUDE.md sections 3 and 4 and `frontend/DESIGN.md` first: /ponytail for code, /humanizer for texts, 13 languages for any dashboard text, section 4's steps.
- Each task: bump `VERSION` (patch: 1.197.3, 1.197.4, 1.197.5, 1.197.6), a short section at the top of `CHANGELOG.md` from the user's point of view, `python3 frontend/build.py` and commit the page. Tasks 2 to 4 also bump `android/VERSION` (1.10.0, 1.10.1, 1.10.2) and say in the changelog «Android app 1.10.x. Update it from Settings → Updates → Android app once KlippEye is updated.»
- App texts: every new string in `android/tools/strings_source.py` for all its languages (13 after task 4), then the tool that writes `res/values-*`.
- The bridge keeps its old method shapes for old dashboards; field and preference names stay as they are (stored on phones).
- New check names start with the release (`"1.197.3: …"`); Kotlin tests are JUnit in `android/app/src/test/java/com/klippeye/app/`.
- `ruff check .`, `bash tests/run_all.sh --no-ui` pass; Android: `cd android && ./gradlew --no-daemon assembleDebug testDebugUnitTest` (needs JDK 17 and the Android SDK; if the container has none, say so in the report: CI's «Android app compiles» job runs it).
- Never name or compare with other printer UIs or apps.

## Review Focus

- A dashboard older than 1.197.3 talking to app 1.10.0: `setCertificate`, `setAddresses`, `switchPrinter` without the secret must be refused with the existing `refused` answer, never crash; everything else keeps working.
- A phone already stuck on a pin to port 443 (finding 1): after the person saves Addresses once, the 1.197.3 dashboard must send "" and the app must load over http again.
- The update APK with the right hash but another package name, a lower version code, or another signer: refused, file deleted, the dashboard shows the «damaged» message.
- ntfy: a phone upgraded from 1.9.0 keeps its last id for the main server (no replay of old alerts on the first start).
- Rotation, dark mode switch and split screen during an update download: the download goes on and its progress still reaches the page.

---

### Task 1: Dashboard and docs (KlippEye 1.197.3)

**Files:**
- Modify: `frontend/src/app/16-settings.js` (`tellAppCertificate`), `frontend/src/app/14-native-app.js` (the secret), the three callers of `setCertificate` / `setAddresses` / `switchPrinter`.
- Modify: `frontend/src/css/53-ai-views.css`, `54-logs.css`, `65-settings.css` (dead rules).
- Modify: `ml/LEGGIMI.md` (translate the current `ml/README.md`).
- Test: a UI test next to the existing app-bridge tests (`grep -ln "setCertificate\|nativeBridge" tests/ui/*.py`).

**Interfaces:**
- Produces: when the app's user agent says `KlippEyeApp/10` or more, the page reads `window.__klippeyeSecret` (a string the app writes into the main frame after each load) and passes it as the **last** argument of `setCertificate(fp, secret)`, `setAddresses(local, external, secret)`, `switchPrinter(json, secret)`. Below level 10 the calls stay as they are.

- [ ] **Step 1:** UI test `"1.197.3: the app is told the certificate only when nginx serves HTTPS"`: with a fake bridge recording calls and `/api/https` mocked as `{running: true, nginx: false, fingerprint: "AA"}`, `setCertificate` gets `""`; with `nginx: true` it gets `"AA"`. Second check: with user agent `KlippEyeApp/10` and `window.__klippeyeSecret = "s"`, each of the three calls receives `"s"` last. Run it: fails.
- [ ] **Step 2:** `tellAppCertificate`: `info.running && info.nginx && info.fingerprint`. Add the secret argument at level ≥ 10 (one helper in `14-native-app.js`, used by the three callers).
- [ ] **Step 3:** Delete the rules of `ai-summary__title`, `logs-key__form`, `logs-saved`, `set-command` (check once more with grep over `frontend/src/app` and `tests/ui` that nothing names them).
- [ ] **Step 4:** Rewrite `ml/LEGGIMI.md` as the Italian translation of today's `ml/README.md` (same sections and order; /humanizer).
- [ ] **Step 5:** Test passes; VERSION 1.197.3, CHANGELOG, build, commit.

### Task 2: App 1.10.0, security (KlippEye 1.197.4)

**Files:** `android/app/src/main/java/com/klippeye/app/{AppInstaller,AppUpdate,MainActivity,Addresses,PushSettings}.kt`, `android/app/src/main/res/xml/network_security_config.xml`, `android/README.md`, `android/VERSION`, tests in `AddressesTest.kt`, `AppUpdateTest.kt`.

**Interfaces:**
- Consumes: task 1's secret argument.
- Produces: user agent level `KlippEyeApp/10`; `AppInstaller.sameApp(archivePackage: String, archiveCode: Long, archiveSigners: Set<String>, ownPackage: String, wantedCode: Long, ownSigners: Set<String>): Boolean` (pure, signers as SHA-256 hex strings).

- [ ] **Step 1: failing JUnit tests**: `sameApp` false for another package, another code, other signers, true when all match; `Addresses.isPrivate("localhost")` and `("x.localhost")` false (finding 8); `PushSettings.ntfyOf` refuses `http://ntfy.example.org` and accepts `http://192.168.1.5` and any `https://` (finding 11).
- [ ] **Step 2 (finding 2):** before `installIntent`, read the archive with `getPackageArchiveInfo` (`GET_SIGNING_CERTIFICATES`, `GET_SIGNATURES` below API 28), compare with `sameApp`; on false delete the file and report `DAMAGED`. Fix the README sentence on signatures.
- [ ] **Step 3 (finding 3):** in `handleLoadError`, resolve `find(candidates[next].host)` on `Dispatchers.IO` and load only a non-null result; otherwise show the failure.
- [ ] **Step 4 (finding 7):** after each main-frame `onPageFinished`, write a fresh random secret into `window.__klippeyeSecret` with `evaluateJavascript`; `setCertificate`, `setAddresses`, `switchPrinter` accept the call only when the last argument equals it (keep the old overloads, which now answer `refused`). Raise the user agent level to 10.
- [ ] **Step 5 (13, 14, 15):** `flags = 0` before `FLAG_ACTIVITY_NEW_TASK` for `intent://`; downloads use `Addresses.sameOrigin(target, currentUrl)`; `allowContentAccess = false`.
- [ ] **Step 6:** tests pass; `android/VERSION` 1.10.0, VERSION 1.197.4, CHANGELOG, build, commit.

### Task 3: App 1.10.1, robustness (KlippEye 1.197.5)

**Files:** `MainActivity.kt`, `PushSettings.kt`, `Certificates.kt`, `AndroidManifest.xml`, `res/values/themes.xml`, `android/tools/strings_source.py` (+ generated `res/values-*`), tests.

- [ ] **Step 1: failing JUnit tests**: the last-id key is per server (`PushSettings.lastIdKey(server)`), and the main server reads the old `ultimo_id` once (finding 4).
- [ ] **Step 2 (4):** store and send `since=` per server.
- [ ] **Step 3 (5):** the failure branch of `handleLoadError` shows the splash again (`showSplash`), so Retry and Addresses are reachable.
- [ ] **Step 4 (6):** `isKlippEye` catches `SSLHandshakeException` / `CertificateException`, remembers «certificate changed» for that host, and the failure screen says: «The Raspberry's certificate changed: open Addresses and save to accept it again.» (new string, all app languages).
- [ ] **Step 5 (9):** `configChanges` adds `uiMode|screenLayout|smallestScreenSize|density`; the pending update's values go into `onSaveInstanceState` and resume in `onCreate`.
- [ ] **Step 6 (10):** drop `windowFullscreen` from the theme, `windowSoftInputMode="adjustResize"` on the activity; the camera's full screen keeps hiding the bars with `WindowInsetsControllerCompat`. Not checkable here: say in the changelog what the owner should look at on the phone (the console field above the keyboard, no white flash at start).
- [ ] **Step 7 (12, 16):** `onStartCommand` returns early when `byServer()` equals the last map; `KEY_CONNECTED` written only when it changes; one connection-search `Job`, cancelled before a new one.
- [ ] **Step 8:** tests pass; `android/VERSION` 1.10.1, VERSION 1.197.5, CHANGELOG, build, commit.

### Task 4: App 1.10.2, tidy-up and languages (KlippEye 1.197.6)

**Files:** new `DashboardBridge.kt`, `Downloads.kt`, `NtfyListenerService.kt` (with `BootReceiver`), `MainActivity.kt`, `PushSettings.kt`, `Addresses.kt`, `Printers.kt`, `Certificates.kt`, `AndroidManifest.xml`, `android/tools/strings_source.py`, `res/values-{nl,cs,ja,tr}/`, `android/README.md`.

- [ ] **Step 1 (17):** move `DashboardBridge` and the download code out of `MainActivity.kt`, `NtfyListenerService` and `BootReceiver` out of `PushSettings.kt`; no behaviour change (the manifest's class names stay the same package).
- [ ] **Step 2 (18, 19):** delete `Addresses.NONE` / `AddressPair.empty` (fix the test), the unused `ACCESS_WIFI_STATE` / `ACCESS_NETWORK_STATE`, `usesCleartextTraffic`; one `preferences(context)` helper; ~~`hostOf` / `schemeOf` use `Addresses.origin`~~ (dropped: strict URI parsing rejected URLs the WebView accepts). Keep `OLD_FOLDER` and `OLD_TOPIC` (phones on old versions may still exist).
- [ ] **Step 3 (22):** Dutch, Czech, Japanese and Turkish strings in `strings_source.py` (from the dashboard's `nl/cs/ja/tr.json` where the text exists there), generated folders committed.
- [ ] **Step 4:** `assembleDebug testDebugUnitTest` pass; `android/VERSION` 1.10.2, VERSION 1.197.6, CHANGELOG, build, commit.
