#!/usr/bin/env python3
"""Runs the parts of the backend tests one after another and adds up their totals; a part can also run alone."""
import os, re, subprocess, sys  # noqa: E401
HERE, PASS, FAIL = os.path.dirname(os.path.abspath(__file__)), 0, 0
for part in ("settings_detector", "monitor_ai", "app_access", "recorder_masks", "services", "local_model"):
    run = subprocess.Popen([sys.executable, os.path.join(HERE, "test_%s.py" % part)] + sys.argv[1:], stdout=subprocess.PIPE, text=True)
    out = run.communicate()[0]; print(out, end="")  # noqa: E702
    got = re.findall(r"^(\d+) PASS, (\d+) FAIL$", out, re.M)
    PASS += int(got[-1][0]) if got else 0
    FAIL += int(got[-1][1]) if got else 1
    FAIL += bool(run.returncode and got and got[-1][1] == "0")   # crashed after printing its totals
print("\nTOTAL: %d PASS, %d FAIL" % (PASS, FAIL)); sys.exit(1 if FAIL else 0)  # noqa: E702
