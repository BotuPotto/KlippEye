---
paths:
  - "backend/**/*.py"
  - "notifier/**/*.py"
  - "scripts/**/*.py"
  - "tests/backend/**/*.py"
  - "tests/notifier/**/*.py"
---

# Python: backend, notifier, scripts

- Standard library first; the notifier uses nothing else. `numpy` and `cv2` are passed in or imported behind a guard
  (`HAS_CV2`): the backend starts without them.
- Comments and docstrings say why, in plain English. A behaviour added in a release is marked with it (`# 1.130: …`).
- An optional helper fails soft (`except Exception: # a help only`) and never gets in the way of the monitor.
- Files are written with `atomic.write_text` (`write_json_atomic` uses it), private ones with mode 600. Never a plain
  `open(path, "w")` on a file that holds settings or labels: a power cut would leave it half written.
- `CONFIG_SPEC` and `CONFIG_GROUPS` (`backend/monitor_config.py`) hold literals only: the browser tests' mock reads them
  with `ast.literal_eval`, `frontend/tools/i18n.py` as text.
- The service is made of parts. `klippeye_backend.py` loads `monitor.py` and `routes_*.py` with `_load_part`, which sets
  `host` (the service's own names, read when used). A part writes `host.NAME` for what belongs to the service, and a
  route file writes `monitor.NAME` for what belongs to the monitor. ruff knows both as builtins. A new route of the
  monitor, the camera or the updates goes in its `routes_*.py` with `@bp.route`.
- A test reads and patches a name where the code reads it: `<service>.monitor.detector`,
  `<service>.routes_updates.new_release_to_run`. `MOONRAKER_URL`, `DATA_DIR` and `AI_CONFIG_PATH` are on the service.
- KlippEye asks Moonraker as a program of the Raspberry: `_access_guard` judges the browser's `Host`, `Origin` and
  `Sec-Fetch-Site`, and they are not passed on (`PROXY_REQUEST_SKIP`; `to_moonraker` in `scripts/web_front.py`). Moonraker
  refuses a page that is not at its own address, and does it more with every release.
- A new or changed route is described in `docs/API.md`. The mock may answer only routes that exist
  (`tests/test_mock_routes.py`).
- At start the service runs `scripts/repair.sh`, which puts back every program file that differs from the last commit.
  With uncommitted work, start it from a copy, or give it a data folder (`KLIPPEYE_DATA=<folder>`) with an empty file
  `no-repair` in it.
- The notifier's `__version__` is the number of its protocol, not a release: a test pins it.
