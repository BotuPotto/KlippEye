"""The browser tests' mock server answers only /api/ routes the backend really has (a route renamed in the backend would
leave the mock answering for a page that no longer works). Plain regex, no import: the mock reads sys.argv.
Usage: python3 tests/test_mock_routes.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" and not cond else ""))


def rules(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        # <conv:name> and <name> both become <>: only the shape of the path matters
        return {re.sub(r"<[^>]*>", "<>", r) for r in re.findall(r'@app\.route\(\s*"([^"]+)"', f.read())}


backend = rules("backend/klippeye_backend.py")
mock = rules("tests/ui/mock_server.py")
extra = sorted(r for r in mock if r.startswith("/api/") and r not in backend)
ok("1.196.2: every /api/ route of the mock exists in the backend", not extra, extra)

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
