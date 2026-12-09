"""1.191.0: a swipe sideways changes the phone's page (Home, Control, Files, Config, System), the pill follows the finger,
and it never starts on a slider, a row that scrolls sideways, the screen's edge, or on the computer.
Usage: tab_swipe_test.py <html> <outdir> <port>"""
import os
import sys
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


# one finger: from (sx, sy) to (ex, ey) in 8 steps over `ms`; the target is the element under the start point, or `sel`'s centre
TOUCH = """([sx, sy, ex, ey, ms, sel]) => new Promise((done) => {
  let el = sel ? document.querySelector(sel) : document.elementFromPoint(sx, sy);
  if (sel) { const r = el.getBoundingClientRect(); sx = r.left + r.width / 2; sy = r.top + r.height / 2; ex = sx + ex; ey = sy + ey; }
  const mk = (type, x, y) => { const t = new Touch({ identifier: 1, target: el, clientX: x, clientY: y });
    return new TouchEvent(type, { bubbles: true, cancelable: true, touches: type === 'touchend' ? [] : [t], changedTouches: [t] }); };
  el.dispatchEvent(mk('touchstart', sx, sy));
  const prevented = [];
  let i = 0;
  const step = () => { i++; const e = mk('touchmove', sx + (ex - sx) * i / 8, sy + (ey - sy) * i / 8); el.dispatchEvent(e); prevented.push(e.defaultPrevented);
    if (i < 8) return setTimeout(step, ms / 8);
    window.__dx = document.querySelector('.app-main') && document.querySelector('.app-main').style.getPropertyValue('--swipe-dx');
    window.__at = document.querySelector('.bottom-nav') && document.querySelector('.bottom-nav').style.getPropertyValue('--swipe-at');
    el.dispatchEvent(mk('touchend', ex, ey)); done(prevented); };
  setTimeout(step, 0);
})"""


def swipe(P, sx, sy, ex, ey, ms=200, sel=None):
    r = P.pg.evaluate(TOUCH, [sx, sy, ex, ey, ms, sel])
    P.pg.wait_for_timeout(900)
    return r


def active(P):
    return P.pg.evaluate("() => (document.querySelector('.bottom-nav__tab.is-active') || {}).dataset.tab")


def fresh(b, tab, vw=390, vh=844):
    mock.reset()
    P = Page(b, mock, vw, vh)
    P.goto(tab, 2200)
    return P


with sync_playwright() as b0:
    b = b0.chromium.launch()
    P = fresh(b, "files")
    pg = P.pg
    swipe(P, 300, 200, 80, 200)
    ok("1.191.0: a swipe to the left goes to the next page", active(P) == "config", active(P))
    swipe(P, 80, 200, 300, 200)
    ok("... to the right goes back", active(P) == "files", active(P))
    swipe(P, 200, 200, 140, 200, 600)
    ok("... a short drag springs back", active(P) == "files" and pg.evaluate("() => document.querySelector('.app-main').style.getPropertyValue('--swipe-dx')") == ""
       and pg.evaluate("() => document.querySelector('.bottom-nav').style.getPropertyValue('--swipe-at')") == "")
    r = swipe(P, 200, 200, 190, 20)
    ok("... a mostly vertical drag does not change page", active(P) == "files" and not any(r), (active(P), r))
    r = swipe(P, 8, 200, 300, 200)
    ok("... a swipe from the screen's edge does not change page", active(P) == "files" and not any(r), active(P))
    r = swipe(P, 300, 200, 80, 200)
    ok("... the page moves with the finger and the pill follows it (sideways moves are not left to scroll)",
       active(P) == "config" and all(r) and pg.evaluate("() => window.__dx") not in ("", None) and pg.evaluate("() => window.__at") not in ("", None), (r, pg.evaluate("() => [window.__dx, window.__at]")))
    swipe(P, 300, 200, 80, 200)
    swipe(P, 300, 200, 80, 200)
    swipe(P, 300, 200, 80, 200)
    ok("... System has no page after it", active(P) == "sistema", active(P))
    P.close()

    P = fresh(b, "home")
    pg = P.pg
    ok("... (Home has a slider to try)", pg.locator(".slider, input[type=range]").count() > 0)
    pg.locator(".slider, input[type=range]").first.scroll_into_view_if_needed()
    sel = ".slider" if pg.locator(".slider").count() else "input[type=range]"
    swipe(P, 0, 0, -120, 0, 200, sel)
    ok("... a swipe on a slider does not change page", active(P) == "home", active(P))
    pg.evaluate("() => { const s = document.querySelector('.oui-segmented'); if (s) { s.style.width = '120px'; s.firstElementChild.style.minWidth = '400px'; s.style.overflowX = 'auto'; s.style.display = 'flex'; } }")
    if pg.locator(".oui-segmented").count():
        pg.locator(".oui-segmented").first.scroll_into_view_if_needed()
        swipe(P, 0, 0, -150, 0, 200, ".oui-segmented")
        ok("... a swipe on a row that scrolls sideways does not change page", active(P) == "home", active(P))
    else:
        ok("... a swipe on a row that scrolls sideways does not change page", False, "no .oui-segmented on Home")
    P.close()

    P = fresh(b, "home")
    swipe(P, 100, 200, 330, 200)
    ok("... Home has no page before it", active(P) == "home", active(P))
    P.close()

    P = fresh(b, "files", 1280, 800)
    swipe(P, 900, 400, 300, 400)
    ok("... not on the computer", P.pg.evaluate("() => localStorage.getItem('ke_current_tab')") == "files" and P.pg.locator(".header-tabs .is-active").inner_text().strip().lower().startswith("file"))
    P.close()

print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
