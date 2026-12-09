"""1.189.0: «Cancel print» is held, not tapped. A short tap sends nothing and says to hold it, a hold of 1.3 s cancels with no dialog,
a pointercancel (a finger that starts to scroll) cancels nothing, and a keyboard press still opens the confirmation. Phone and computer.
Usage: hold_cancel_test.py <html> <outdir> <port>"""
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
CUR = [None]


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def wait_until(fn, timeout=5.0, step=0.15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    try:
        return bool(fn())
    except Exception:
        return False


def fresh(b, tab="home", wait=2200, **st):
    mock.reset()
    if st:
        mock.set(**st)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto(tab, wait)
    return P


def cancels():
    return [g for g in mock.gcode() if g.startswith("CANCEL_PRINT")]


def tests(P, label, sel):
    pg = P.pg
    btn = pg.locator(sel).first
    btn.scroll_into_view_if_needed()
    n = len(cancels())
    btn.click()
    pg.wait_for_timeout(500)
    ok("1.189.0: %sa short tap on Cancel print sends nothing" % label, len(cancels()) == n and pg.locator(".confirm-card").count() == 0, mock.gcode()[-3:])
    ok("... %sand says to hold it" % label, pg.get_by_text("Tieni premuto per annullare la stampa").first.is_visible())
    pg.wait_for_timeout(3300)
    box = btn.bounding_box()
    pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    pg.mouse.down()
    pg.wait_for_timeout(400)
    btn.dispatch_event("pointercancel")
    pg.wait_for_timeout(1500)
    pg.mouse.up()
    ok("... %sa hold cut short by pointercancel sends nothing" % label, len(cancels()) == n, mock.gcode()[-3:])
    pg.mouse.down()
    pg.wait_for_timeout(1500)
    pg.mouse.up()
    pg.wait_for_timeout(500)
    ok("... %sholding it 1.5 s cancels without a dialog" % label, len(cancels()) == n + 1 and pg.locator(".confirm-card").count() == 0, mock.gcode()[-3:])
    btn.focus()
    pg.keyboard.press("Enter")
    ok("... %sEnter opens the confirmation" % label, wait_until(lambda: pg.locator(".confirm-card").count() == 1) and len(cancels()) == n + 1)


PTR = "(el, a) => el.dispatchEvent(new PointerEvent(a.type, { bubbles: true, pointerId: a.id, isPrimary: a.id === 1, button: 0 }))"


def two_fingers_and_unmount(P):
    pg = P.pg
    btn = pg.locator(".desk-print .oui-hold").first
    n = len(cancels())
    btn.evaluate(PTR, {"type": "pointerdown", "id": 1})
    pg.wait_for_timeout(500)
    btn.evaluate(PTR, {"type": "pointerdown", "id": 2})
    btn.evaluate(PTR, {"type": "pointerup", "id": 2})
    pg.wait_for_timeout(1500)
    ok("1.189.0: ... a second finger does not leave a hold running", len(cancels()) == n, mock.gcode()[-3:])
    btn.evaluate(PTR, {"type": "pointerdown", "id": 1})
    pg.wait_for_timeout(400)
    pg.locator(".header-tabs button", has_text="File").click()
    pg.wait_for_timeout(1500)
    ok("... a page change in the middle of a hold cancels nothing", len(cancels()) == n, mock.gcode()[-3:])


with sync_playwright() as p:
    b = p.chromium.launch()
    P = fresh(b, printing=True)
    tests(P, "", ".oui-hold")
    P.close()
    mock.reset()
    mock.set(printing=True)
    P = Page(b, mock, 1280, 800)
    CUR[0] = P
    P.goto("home", 2200)
    tests(P, "the same on the computer: ", ".desk-print .oui-hold")
    P.close()
    mock.reset()
    mock.set(printing=True)
    P = Page(b, mock, 1280, 800)
    CUR[0] = P
    P.goto("home", 2200)
    two_fingers_and_unmount(P)
    P.close()
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
