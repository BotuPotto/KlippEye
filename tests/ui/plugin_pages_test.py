"""1.176.0: the plugins' pages (phase correction panel, Wobblescope) on the System page.
Usage: plugin_pages_test.py <html> <outdir> <port>"""
import sys, os
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" else ""))

PAGES = [{"id": "phase_correction", "path": "/server/phase-correction/", "port": 80}, {"id": "wobblescope", "path": "/", "port": 7140}]

with sync_playwright() as p:
    b = p.chromium.launch()
    for width in (390, 1280):
        tag = f"[{width}] "
        mock.reset(); mock.set(plugin_pages=PAGES)
        P = Page(b, mock, width, 844 if width < 1000 else 800); P.goto("sistema", 1800)
        host = P.pg.evaluate("() => location.protocol + '//' + location.hostname")
        a = P.pg.locator("[data-plugin-page=phase_correction]"); w = P.pg.locator("[data-plugin-page=wobblescope]")
        ok("1.176.0: " + tag + "two buttons with the pages' names", a.inner_text() == "Pannello correzione di fase" and w.inner_text() == "Wobblescope", (a.inner_text(), w.inner_text()))
        ok("1.176.0: " + tag + "port 80 is left out, another port stays", a.get_attribute("href") == host + "/server/phase-correction/" and w.get_attribute("href") == host + ":7140/", (a.get_attribute("href"), w.get_attribute("href")))
        ok("1.176.0: " + tag + "they open in a new tab without the opener", a.get_attribute("target") == "_blank" and "noopener" in a.get_attribute("rel"))
        reads = [r for r in P.reqs if r["u"].startswith("/api/plugin_pages")]
        ok("1.176.0: " + tag + "the list is read once", len(reads) == 1, len(reads))
        ov = P.pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ok("1.176.0: " + tag + "no horizontal overflow", ov <= 0, ov)
        P.pg.screenshot(path=f"{out}/plugin_pages_{width}.png")
        P.close()
        mock.reset()
        P = Page(b, mock, width, 844 if width < 1000 else 800); P.goto("sistema", 1800)
        ok("1.176.0: " + tag + "with an empty list the card is absent", P.pg.locator("[data-plugin-page]").count() == 0 and "Pagine dei plugin" not in P.pg.inner_text("body"))
        P.close()
    b.close()
print("%d failed" % len(FAILS)); sys.exit(1 if FAILS else 0)
