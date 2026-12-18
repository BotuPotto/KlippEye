#!/bin/bash
# Runs the automatic tests of KlippEye. Usage: bash tests/run_all.sh [--quick] [--no-ui]
#   backend   tests/backend/test_backend.py   (runs the six parts test_settings_detector, test_monitor_ai, test_app_access,
#             test_recorder_masks, test_services, test_local_model: Flask test client, real OpenCV on synthetic
#             pictures, fake Moonraker; `brain.py` is what they share; each part also runs alone)
#             tests/backend/test_ai_services.py (the AI services, keys and models; no network)
#             tests/backend/test_tune_results.py (Shake&Tune results kept; no network)
#             tests/backend/test_wobblescope.py (the Wobblescope proxy and its results; a fake service)
#   notifier  tests/notifier/                 (pure logic + integration with a fake Moonraker and a fake Google; the other services against fake servers)
#   app CI    tests/app/app_ci_test.py        (the steps of the Android build workflow, with fake Android tools)
#   frontend  rebuilds frontend/klippeye_frontend.html from frontend/src and checks it is the committed one
#   i18n      frontend/tools/i18n.py check: every text of the dashboard has its Italian translation
#   paths     tests/test_no_fixed_paths.py: no fixed home folder (/home/<user>) in the program
#   colours   tests/test_colours.py: no hex or rgb() colour written by hand in the dashboard's sources
#   look      tests/test_look.py: the purge, no layout animation, reduced-motion rules of the look
#   layers    tests/test_layers.py: every layer is a `Layer`, no z-index by hand in the dashboard's sources
#   docs      tests/test_docs.py: links, pictures and anchors of the documents exist; the Italian ones follow the English
#   ui        tests/ui/run_all.sh             (browser tests, Playwright + Chromium; skipped with --no-ui)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
QUICK=""; UI=1
for a in "$@"; do case "$a" in --quick) QUICK="--quick";; --no-ui) UI=0;; esac; done
failed=0
step() {
  local name="$1"; shift
  echo; echo "=== $name"
  local log; log="$(mktemp)"
  if "$@" 2>&1 | tee "$log"; [ "${PIPESTATUS[0]}" = 0 ]; then echo "=== ok"
  else
    echo "=== FAILED"; failed=$((failed+1))
    if [ -n "${GITHUB_ACTIONS:-}" ]; then   # readable on the pull request page without downloading the logs
      lines="$(grep -E "^ *FAIL |^Traceback|^[A-Za-z]*Error: " "$log" | head -4 | cut -c1-500 | tr '\n' ' ')"
      echo "::error title=$name::${lines:-exit code without FAIL lines, see the log}"
    fi
  fi
  rm -f "$log"
}
step "frontend build is reproducible" bash -c "cp '$ROOT/frontend/klippeye_frontend.html' /tmp/klippeye-committed.html && python3 '$ROOT/frontend/build.py' /tmp/klippeye-rebuilt.html >/dev/null && cmp /tmp/klippeye-committed.html /tmp/klippeye-rebuilt.html"
step "dashboard translations" python3 "$ROOT/frontend/tools/i18n.py" check
step "no fixed home folders" python3 "$HERE/test_no_fixed_paths.py"
step "no hand-written colours" python3 "$HERE/test_colours.py"
step "the look: purge, motion" python3 "$HERE/test_look.py"
step "layers and z-index tokens" python3 "$HERE/test_layers.py"
step "documents: links and translations" python3 "$HERE/test_docs.py"
step "mock routes match the backend" python3 "$HERE/test_mock_routes.py"
step "backend" python3 "$HERE/backend/test_backend.py" $QUICK
step "backend: AI services" python3 "$HERE/backend/test_ai_services.py"
step "backend: more printers" python3 "$HERE/backend/test_printers_peek.py"
step "backend: access and network" python3 "$HERE/backend/test_access_network.py"
step "backend: the monitor loop" python3 "$HERE/backend/test_monitor_loop.py"
step "backend: scheduled prints" python3 "$HERE/backend/test_print_schedule.py"
step "backend: the monitor's status lines" python3 "$HERE/backend/test_status_texts.py"
step "backend: Shake&Tune results" python3 "$HERE/backend/test_tune_results.py"
step "backend: Wobblescope" python3 "$HERE/backend/test_wobblescope.py"
step "backend: the local model's personal layer" python3 "$HERE/backend/test_personal_layer.py"
step "backend: the macro catalogue" python3 "$HERE/backend/test_macro_catalog.py"
step "backend: calibration found by itself" python3 "$HERE/backend/test_calibration_auto.py"
step "backend: the bed and a camera that moved a little" python3 "$HERE/backend/test_bed_and_shift.py"
step "backend: room for Klipper, the local model timed" python3 "$HERE/backend/test_pi_load.py"
step "local model: tools" python3 "$ROOT/ml/tests/test_tools.py"
step "notifier: logic" python3 "$HERE/notifier/test_watcher.py"
step "notifier: Telegram, Discord, e-mail, Pushover, Gotify" python3 "$HERE/notifier/test_services.py"
step "notifier: integration" python3 "$HERE/notifier/test_integration.py" "$ROOT/frontend/klippeye_frontend.html" 9701
step "app CI" python3 "$HERE/app/app_ci_test.py"
step "release tags" python3 "$HERE/app/release_test.py"
[ "$UI" = 1 ] && step "ui" bash "$HERE/ui/run_all.sh"
echo; echo "$failed group(s) failed"
exit $((failed > 0))
