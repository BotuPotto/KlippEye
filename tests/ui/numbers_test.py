"""Release 1.188.2 (UI audit, findings 4 and 5): numbers shown as text use the language's decimal separator
and every duration is written by the one formatDuration ("21 min", not "21:00"). Italian, against the mock.
Usage: numbers_test.py <html> <outdir> <port>"""
import os
import re
import sys
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit
atexit.register(mock.stop)
FAILS = []
DOT = re.compile(r"\d\.\d")


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def text(P, selector="body"):
    return re.sub(r"\S+\.gcode", "", P.pg.locator(selector).first.inner_text())  # a file name keeps its dots


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    mock.set(printing=True, z_offset=0.125)
    P = Page(b, mock, 390, 844)
    P.goto("home", 2600)
    home = text(P)
    ok("1.188.2: the print card writes 21 min, not 21:00", "21 min" in home and "21:00" not in home, home[:400])
    ok("1.188.2: the heaters have no decimal point in Italian", re.search(r"\d,\d\s*°", home) is not None and not DOT.search(home), DOT.findall(home))
    P.goto("control", 2000)
    control = text(P)
    ok("1.188.2: the Z-offset reads 0,125", "0,125" in control, control[:300])
    ok("1.188.2: the Control page has no decimal point", not DOT.search(control), DOT.findall(control))
    P.goto("files", 2000)
    files = text(P)
    ok("1.188.2: the files page has no decimal point", not DOT.search(files), DOT.findall(files))
    ok("1.188.2: no page error", not P.errors, P.errors[:3])
    b.close()

print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
