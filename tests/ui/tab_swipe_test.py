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
    el.dispatchEvent(mk('touchend', ex, ey));
    setTimeout(() => { const m = document.querySelector('.app-main'); window.__after = m ? new DOMMatrix(getComputedStyle(m).transform).m41 : null; }, 60);
    done(prevented); };
  setTimeout(step, 0);
})"""


# explicit points [[x, y], ...]; reports the pull-to-refresh state after the first move, then ends with `end` (touchend or touchcancel)
POINTS = """([pts, end]) => new Promise((done) => {
  const el = document.elementFromPoint(pts[0][0], pts[0][1]);
  const mk = (type, x, y) => { const t = new Touch({ identifier: 1, target: el, clientX: x, clientY: y });
    return new TouchEvent(type, { bubbles: true, cancelable: true, touches: type === 'touchend' || type === 'touchcancel' ? [] : [t], changedTouches: [t] }); };
  el.dispatchEvent(mk('touchstart', pts[0][0], pts[0][1]));
  const out = {};
  pts.slice(1).forEach((p, i) => setTimeout(() => { el.dispatchEvent(mk('touchmove', p[0], p[1]));
    if (i === 0) out.pulling = document.body.classList.contains('is-pulling') || document.querySelector('.pull-refresh').classList.contains('is-dragging');
    if (i === pts.length - 2) { out.ready = document.querySelector('.pull-refresh').classList.contains('is-ready'); out.dx = document.querySelector('.app-main').style.getPropertyValue('--swipe-dx'); out.at = document.querySelector('.bottom-nav').style.getPropertyValue('--swipe-at');
      el.dispatchEvent(mk(end, p[0], p[1])); done(out); } }, 30 * (i + 1)));
})"""


# one finger drags 300 → 220 (a swipe), a second lands, both lift
SECOND_FINGER = """() => {
  const el = document.elementFromPoint(300, 300);
  const t = (id, x) => new Touch({ identifier: id, target: el, clientX: x, clientY: 300 });
  const ev = (type, touches, changed) => new TouchEvent(type, { bubbles: true, cancelable: true, touches, changedTouches: changed });
  el.dispatchEvent(ev('touchstart', [t(1, 300)], [t(1, 300)]));
  el.dispatchEvent(ev('touchmove', [t(1, 260)], [t(1, 260)]));
  el.dispatchEvent(ev('touchmove', [t(1, 220)], [t(1, 220)]));
  el.dispatchEvent(ev('touchstart', [t(1, 220), t(2, 100)], [t(2, 100)]));
  el.dispatchEvent(ev('touchend', [t(1, 220)], [t(2, 100)]));
  el.dispatchEvent(ev('touchend', [], [t(1, 220)]));
}"""


def gesture(P, js, arg):
    """1.207.3: starts a gesture in the page, then waits for the result it leaves there. One evaluate() for the whole gesture stopped
    this test once: Playwright calls a navigation any error of the browser it does not know, and only wait_for_function asks again."""
    P.pg.evaluate("(arg) => { window.__gesture = null; (" + js + ")(arg).then((r) => { window.__gesture = [r]; }); }", arg)
    r = P.pg.wait_for_function("() => window.__gesture === undefined ? 'gone' : window.__gesture").json_value()
    assert r != "gone", "the page loaded again in the middle of a gesture"
    return r[0]


def drag(P, pts, end="touchend"):
    r = gesture(P, POINTS, [pts, end])
    P.pg.wait_for_timeout(900)
    return r


def swipe(P, sx, sy, ex, ey, ms=200, sel=None):
    r = gesture(P, TOUCH, [sx, sy, ex, ey, ms, sel])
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
    left_in = pg.evaluate("() => window.__after")
    swipe(P, 80, 200, 300, 200)
    ok("... to the right goes back", active(P) == "files", active(P))
    right_in = pg.evaluate("() => window.__after")
    ok("1.196: the new page slides in from the side the finger left (from the right after a swipe left, from the left after a swipe right)", left_in > 5 and right_in < -5, (left_in, right_in))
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

    P = fresh(b, "files")
    pg = P.pg
    # pull to refresh still works (this file touches its move handler)
    r = drag(P, [[200, 100], [200, 140], [200, 200], [200, 260]])
    ok("... a vertical pull from the top of the page still reaches «release to refresh»", r["ready"] is True and r["dx"] == "", r)
    P.close()
    P = fresh(b, "files")
    pg = P.pg
    r = drag(P, [[200, 100], [210, 140], [220, 200], [230, 260]])
    ok("... a slightly diagonal pull (more down than across) still pulls and keeps the page", r["ready"] is True and r["dx"] == "" and active(P) == "files", (r, active(P)))
    P.close()
    P = fresh(b, "files")
    pg = P.pg
    r = drag(P, [[300, 200], [260, 212], [200, 220], [120, 225]])
    ok("... a diagonal swipe at the top of the page does not start a pull to refresh", r["pulling"] is False and pg.evaluate("() => !document.body.classList.contains('is-pulling')") and active(P) == "config", (r, active(P)))
    r = drag(P, [[300, 200], [250, 205], [200, 205], [150, 205]], "touchcancel")
    ok("... a cancelled touch leaves no offset and stays on the page", active(P) == "config" and r["dx"] != "" and pg.evaluate("() => [document.querySelector('.app-main').style.getPropertyValue('--swipe-dx'), document.querySelector('.bottom-nav').style.getPropertyValue('--swipe-at')]") == ["", ""], (r, active(P)))
    pg.click('button[aria-label="Impostazioni"]'); pg.wait_for_selector(".drawer"); P.settle(500)
    swipe(P, 300, 300, 100, 300)
    ok("... with a layer open (the settings menu) a swipe does not change page", active(P) == "config" and pg.evaluate("() => localStorage.getItem('ke_current_tab')") == "config", active(P))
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

    mock.reset(); mock.set(printing=True)
    P = Page(b, mock, 390, 844); P.goto("home", 2200)
    P.pg.locator(".oui-hold").first.scroll_into_view_if_needed()
    swipe(P, 0, 0, -150, 0, 200, ".oui-hold")
    ok("... a swipe on the hold button of Cancel print does not change page", active(P) == "home", active(P))
    P.close()

    # a second finger in the middle of a swipe: the page springs back, nothing stays on the body
    P = fresh(b, "home")
    pg = P.pg
    pg.evaluate(SECOND_FINGER)
    pg.wait_for_timeout(1500)
    left = pg.evaluate("() => [document.body.className, document.querySelector('.app-main').style.getPropertyValue('--swipe-dx')]")
    ok("... a second finger during a swipe leaves the page and the body clean, on the same page", left == ["", ""] and active(P) == "home", (left, active(P)))
    P.close()

    # the full-screen camera is a layer: a swipe on it must not change the page behind it
    P = fresh(b, "home")
    pg = P.pg
    pg.locator(".camera-more").first.click()
    pg.locator(".camera-full-open").first.click()
    ok("... (the full-screen camera opens)", pg.wait_for_selector(".camera-full", timeout=3000) is not None)
    P.settle(600)
    swipe(P, 300, 400, 80, 400)
    ok("... a swipe on the full-screen camera does not change page and leaves it open", active(P) == "home" and pg.locator(".camera-full").count() == 1, (active(P), pg.locator(".camera-full").count()))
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
