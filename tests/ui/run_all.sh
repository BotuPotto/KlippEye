#!/bin/bash
# Runs every browser test of the dashboard against frontend/klippeye_frontend.html (Playwright + Chromium).
# Usage: bash tests/ui/run_all.sh [output folder]   (screenshots and logs go to the output folder, default /tmp/klippeye-ui)
# UI_SHARD=k/n runs only the k-th of n parts that take about the same time (CI runs them side by side, see tests.yml).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
HTML="$HERE/../../frontend/klippeye_frontend.html"
OUT="${1:-/tmp/klippeye-ui}"
mkdir -p "$OUT"
# Every *_test.py of this folder runs (a new test is picked up by itself; before 1.155.0 a hand-written list left five out).
# SKIP: tests that must not run here, with the reason next to each name. None for now.
SKIP=""
# The tests that take two minutes or more in CI, with their minutes; any other counts as one. These numbers only make the
# parts even: with a wrong one a part takes longer, no test is left out. Each test prints its seconds, to update them.
SLOW="narrow_test:14 settings_test:6 klipper_state_test:5 phase_correction_test:5 traffic_test:4 shaper_test:4 a11y_test:4 \
home_cards_test:4 commands_test:4 lights_test:4 radii_test:3 software_test:3 visual_test:3 camcal_test:2 queue_test:2 \
editor_test:2 watchdog_test:2 notifications_test:2 \
probe_card_test:9 motor_drivers_test:4"
SHARD="${UI_SHARD:-1/1}"
# the longest first, each to the part that has the fewest minutes so far
TESTS="$(for f in "$HERE"/*_test.py; do
  t="$(basename "$f" .py)"
  case " $SKIP " in *" $t "*) continue;; esac
  m=" $SLOW"; m="${m##* $t:}"; m="${m%% *}"
  echo "${m:-1} $t"
done | LC_ALL=C sort -k1,1nr -k2 | awk -v k="${SHARD%/*}" -v n="${SHARD#*/}" '
  { p = 1; for (i = 2; i <= n; i++) if (sum[i] < sum[p]) p = i; sum[p] += $1; if (p == k) print $2 }')"
[ -n "$TESTS" ] || { echo "no test in part $SHARD"; exit 1; }
failed=0
i=0
for t in $TESTS; do
  i=$((i+1)); began=$SECONDS
  if (cd "$HERE" && timeout 1200 python3 "$t.py" "$HTML" "$OUT/$t" $((9910+i*3)) > "$OUT/$t.log" 2>&1) && ! grep -q "^FAIL " "$OUT/$t.log"; then
    echo "ok    $t  $((SECONDS-began)) s"
  else
    echo "FAIL  $t  (log: $OUT/$t.log)"; grep -E "^FAIL" "$OUT/$t.log" | head -5
    if [ -n "${GITHUB_ACTIONS:-}" ]; then   # annotations: readable on the pull request page without downloading the logs
      lines="$(grep -E "^FAIL |Traceback|Error" "$OUT/$t.log" | head -3 | cut -c1-600 | tr '\n' ' ' )"
      echo "::error title=$t::${lines:-exit code without FAIL lines, see the log}"
    fi
    failed=$((failed+1))
  fi
done
echo "$failed failed"
exit $((failed > 0))
