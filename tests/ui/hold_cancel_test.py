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
    r = pg.evaluate("""(sel) => { const btn = document.querySelector(sel), hint = btn.querySelector('.oui-hold__hint'), h = hint.getBoundingClientRect(), c = btn.closest('.oui-card, .desk-print').getBoundingClientRect(), s = getComputedStyle(hint);
      return { inside: h.top >= c.top && h.bottom <= c.bottom && h.left >= c.left && h.right <= c.right, clear: h.bottom <= btn.getBoundingClientRect().top, alpha: (s.backgroundColor.match(/[\\d.]+/g) || [])[3] || '1' }; }""", sel)
    ok("1.208.5: %sthe hint is over the button, inside its card, on a solid surface" % label, r == {"inside": True, "clear": True, "alpha": "1"}, r)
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


def finger_slides_off(b):
    """A real touch (CDP): the button captures the finger, so neither pointerleave nor pointercancel fires when it slides away."""
    mock.reset()
    mock.set(printing=True)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, locale="it-IT")
    ctx.add_init_script("try { localStorage.setItem('ke_setup_offered', '1'); localStorage.setItem('klippeye.updates.auto','0'); } catch (e) {}")
    pg = ctx.new_page()
    watch_errors(pg)
    pg.route_web_socket("**/websocket", lambda ws: None)
    pg.goto(mock.base + "/")
    pg.wait_for_timeout(2500)
    btn = pg.locator(".oui-hold").first
    btn.scroll_into_view_if_needed()
    pg.wait_for_timeout(300)
    bx = btn.bounding_box()
    x, y = bx["x"] + bx["width"] / 2, bx["y"] + bx["height"] / 2
    cdp = ctx.new_cdp_session(pg)
    n = len(cancels())
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for i in range(1, 6):
        pg.wait_for_timeout(60)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x - 20 * i, "y": y - 40 * i}]})
    pg.wait_for_timeout(1600)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    pg.wait_for_timeout(600)
    ok("1.191.0: a finger that slides 200 px off Cancel print and stays down cancels nothing", len(cancels()) == n, mock.gcode()[-3:])
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    pg.wait_for_timeout(1700)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    pg.wait_for_timeout(500)
    ok("... a finger that stays put for 1.7 s still cancels", len(cancels()) == n + 1, mock.gcode()[-3:])
    ctx.close()


with sync_playwright() as p:
    b = p.chromium.launch()
    finger_slides_off(b)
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
