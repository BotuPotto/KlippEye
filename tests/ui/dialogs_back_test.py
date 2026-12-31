"""1.156.1: the phone's back button (window.klippeyeBack) and Escape close the hand-made dialogs and sheets, not only the
confirmations (1.153.0): the power sheet, the temperature dialog, the file's action sheet and the print confirmation.
Escape also closes a layer that only had the back button (the file's details). Against the mock.
Usage: dialogs_back_test.py <html> <outdir> <port>"""
import os
import sys
import time
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit
atexit.register(mock.stop)
FAILS = []


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def wait_until(fn, timeout=4.0, step=0.1, pg=None):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        pg.wait_for_timeout(int(step * 1000))
    try:
        return bool(fn())
    except Exception:
        return False


def fresh(b, tab="home"):
    mock.reset()
    P = Page(b, mock, 390, 844)
    P.goto(tab, 2200)
    return P


def long_press(pg, text):
    pg.locator(".file-card", has_text=text).first.scroll_into_view_if_needed()   # 1.198.17: two columns, the card can be below the fold
    box = pg.locator(".file-card", has_text=text).first.bounding_box()
    pg.mouse.move(box["x"] + 40, box["y"] + 40)
    pg.mouse.down()
    pg.wait_for_selector(".sheet-overlay--actions")   # held until the menu is there: a slow page can see a timed release before its own 500 ms timer
    pg.mouse.up()


# name -> (how to open it, selector of the layer)
LAYERS = [
    ("the power sheet", "home", lambda pg: pg.click("button[aria-label='Alimentazione e servizi']"), ".sheet-overlay--power"),
    ("the temperature dialog", "home", lambda pg: pg.locator(".heater-tile").first.click(), ".modal-card"),
    ("the file's action sheet", "files", lambda pg: long_press(pg, "Bracket"), ".sheet-overlay--actions"),
    ("the confirmation (1.153.0)", "home", lambda pg: pg.click('button[aria-label="Salva configurazione"]'), ".confirm-card"),
]

with sync_playwright() as p:
    b = p.chromium.launch()
    for how in ("back", "Escape"):
        for name, tab, opener, sel in LAYERS:
            P = fresh(b, tab)
            pg = P.pg
            opener(pg)
            opened = wait_until(lambda: pg.locator(sel).count() == 1, pg=pg)
            pg.wait_for_timeout(600)  # the early-click guard and the spring
            if how == "back":
                answer = pg.evaluate("() => window.klippeyeBack()")
            else:
                pg.keyboard.press("Escape")
                answer = True
            closed = wait_until(lambda: pg.locator(sel).count() == 0, pg=pg)
            ok("1.156.1: %s opens, and %s closes it" % (name, how), opened and answer is True and closed, (opened, answer, closed))
            P.close()

    # Escape for a layer that only had the back button: the file's details sheet
    P = fresh(b, "files")
    pg = P.pg
    long_press(pg, "Bracket")
    pg.wait_for_selector(".sheet-overlay--actions")
    pg.wait_for_timeout(600)
    pg.locator(".file-action").first.click()
    opened = wait_until(lambda: pg.locator(".sheet-overlay--details").count() == 1, pg=pg)
    pg.wait_for_timeout(500)
    pg.keyboard.press("Escape")
    ok("1.156.1: Escape closes the file's details sheet", opened and wait_until(lambda: pg.locator(".sheet-overlay--details").count() == 0, pg=pg), opened)
    P.close()
    b.close()

print("\n%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
