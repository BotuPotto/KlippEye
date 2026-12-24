# KlippEye tests

```bash
bash tests/run_all.sh            # everything (well over two hours, most of it the browser tests)
bash tests/run_all.sh --no-ui    # without the browser tests
bash tests/run_all.sh --quick    # skips the two slow detector runs at the real 3-second rhythm
```

| Folder | What it checks | Needs |
|---|---|---|
| `backend/` | settings, endpoints, access/password, self-repair, AI monitor detector with real OpenCV on synthetic pictures, against a fake Moonraker and camera (`fakes.py`). `test_backend.py` runs the parts `test_settings_detector.py`, `test_monitor_ai.py`, `test_app_access.py`, `test_recorder_masks.py`, `test_services.py` and `test_local_model.py` (they share `brain.py`); each part also runs alone | flask, requests, numpy, opencv |
| `notifier/` | notification logic (`test_watcher.py`) and the whole service against a fake Moonraker and a fake Google that verifies the RS256 sign-in (`test_integration.py`) | cryptography, playwright (for the stand-in) |
| `app/` | the steps of the Android build workflow (`ci/app_ci.py`) with fake Android tools; when a release gets its tag (`ci/release.py`, `release_test.py`) | Java (`keytool`), git |
| `ui/` | the dashboard in Chromium: every page, settings, editor, motion, offline/resume, access with the real backend | playwright + Chromium, pillow |
| `e2e/` | install, updates, rollback, recover, update channel, undo, power cuts and the Android app on a simulated Raspberry with a real Moonraker and a local "GitHub" ([e2e/README.md](e2e/README.md)); not part of `run_all.sh` | git, a Moonraker checkout (`e2e/setup.py`), playwright for two scenarios |

`test_mock_routes.py` (no browser) checks that every `/api/` route of the browser tests' mock server (`ui/mock_server.py`) exists in the backend (`klippeye_backend.py` and the Blueprints in `routes_*.py`). The backend tests read the monitor's names through `<service>.monitor` and the update routes' through `<service>.routes_updates`: a part of the service is a module of its own.

The tests also run on GitHub for every pull request (`.github/workflows/tests.yml`). CI installs `ci/requirements-pi.txt` (the backend job also runs with `requirements-debian11.txt` and `-debian13.txt`, each with its own Python), the
versions Raspberry Pi OS (Bookworm) gives the printer, so a test that passes on a newer Flask or numpy than the Pi has cannot hide a break.
On GitHub the browser tests run in eight parts side by side, so a pull request takes about 20 minutes. `ui/run_all.sh` keeps the
parts even with a list of the slowest tests and their minutes: when a test grows past two minutes, add it there.
The browser tests wait for what an action starts (`P.idle()`, `P.until()` in `ui/lib.py`) and not for a fixed time.
A few test names are still in Italian, from the project's first releases.
`test_settings_detector.py` keeps the results of the detector's first version as constants and checks that the current one
still gives them with the default values.

The end-to-end test runs on its own (`python3 tests/e2e/setup.py` once, then `python3 tests/e2e/e2e_test.py`) and on GitHub
as the `e2e` job of the Tests workflow (`.github/workflows/tests.yml`), so a release waits for it too.

## Tools

`python3 tests/e2e/simprinter.py start` runs a printer with the real Klipper and Moonraker and this checkout's KlippEye, to
try a change on ([e2e/README.md](e2e/README.md#a-simulated-printer-to-try-things-on)).

Two scripts in `tests/ui/` are not tests but use the same mock:

- `settings_audit.py` opens every settings page and reports what reads badly: text cut off
  or running out of its box, controls on top of each other, text too pale on its background, a page that scrolls
  sideways. It covers every language by default; `--langs`, `--looks` and `--modes` choose others.
  Run it after changing the settings pages (`--help` for the options).
- `docs_screenshots.py` takes the pictures of the guides (`docs/images`) in English and Italian. Run it after changing a page
  shown there: `cd tests/ui && python3 docs_screenshots.py ../../frontend/klippeye_frontend.html ../../docs/images 9910`.
