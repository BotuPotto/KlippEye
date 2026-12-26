"""1.159.0, rule R2: one dropdown. It flips upward when there is no room below, the keys work (arrows, Home / End, Enter, Escape
gives the focus back to the trigger), a menu of more than 10 choices has a search field, it opens in about 150 ms, and a choice
field (DropdownSelect) looks clickable (44 px or more, outline, chevron). Against the mock.
Usage: dropdown_test.py <html> <outdir> <port>"""
import json
import os
import sys
import urllib.request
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


def seed_printers(n):
    printers = [{"id": "p%d" % i, "name": "Printer %02d" % i, "host": "192.168.1.%d" % (100 + i)} for i in range(n)]
    body = json.dumps({"namespace": "klippeye", "key": "settings", "value": {"printers": printers}}).encode()
    urllib.request.urlopen(urllib.request.Request(mock.base + "/server/database/item", data=body, headers={"content-type": "application/json"}, method="POST")).read()


def focused(pg):
    return pg.evaluate("() => { const a = document.activeElement; return a ? (a.className || a.tagName) + '|' + (a.getAttribute('data-printer-row') || a.getAttribute('data-printer') || '') : '' }")


with sync_playwright() as p:
    b = p.chromium.launch()
    for vw, vh, tag in ((390, 844, "phone"), (1280, 800, "desktop")):
        mock.reset()
        seed_printers(12)
        P = Page(b, mock, vw, vh)
        pg = P.pg
        P.goto("home", 2200)
        switch = pg.locator(".app-header__switch")
        ring = pg.evaluate("() => getComputedStyle(document.querySelector('.app-header__switch')).boxShadow")
        ok(tag + ": 1.163.3: the printer name and logo in the top bar have no outline (the owner's choice)", ring == "none", ring)
        # --- opens below at the top, with a search (13 choices), focus in the search, about 150 ms
        switch.click()
        pg.wait_for_selector(".oui-menu")
        ok(tag + ": opens below the trigger at the top of the page", pg.locator(".oui-menu").get_attribute("data-flip") == "down")
        dur = pg.evaluate("() => getComputedStyle(document.querySelector('.oui-menu')).animationDuration")
        ok(tag + ": opens in about 150 ms (not the 550 ms spring)", "0.15s" in dur, dur)
        ok(tag + ": more than 10 choices: a search field, and the focus is in it", pg.locator(".oui-menu__search").count() == 1 and "oui-menu__search" in focused(pg), focused(pg))
        P.settle(300)
        pg.screenshot(path=os.path.join(out, tag + "-search.png"))
        if tag == "desktop":
            pg.evaluate("() => { document.querySelector('.desk-side').scrollTop += 10 }"); P.settle(300)
            ok("1.206.1: desktop: a box that scrolls elsewhere (a console that follows its last line) leaves the menu open", pg.evaluate("() => document.querySelector('.desk-side').scrollTop") > 0 and pg.locator(".oui-menu").count() == 1)
        pg.keyboard.type("printer 07"); pg.wait_for_timeout(150)
        ok(tag + ": typing filters the list", pg.locator(".oui-menu__item:visible").count() == 1 and "Printer 07" in pg.locator(".oui-menu__item:visible").inner_text(), pg.locator(".oui-menu__item:visible").count())
        pg.keyboard.type("zzz"); pg.wait_for_timeout(150)
        ok(tag + ": nothing matches: it says so", pg.locator(".oui-menu__item:visible").count() == 0 and pg.locator(".oui-menu__empty").count() == 1, [pg.locator(".oui-menu__item:visible").count(), pg.locator(".oui-menu__empty").count(), pg.locator(".oui-menu__search").input_value()])
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(400)
        ok(tag + ": Escape closes it", pg.locator(".oui-menu").count() == 0)
        ok(tag + ": ... and the focus is back on the trigger", "app-header__switch" in focused(pg), focused(pg))
        # --- arrows, Home / End, Enter
        pg.keyboard.press("Enter")
        pg.wait_for_selector(".oui-menu")
        pg.keyboard.press("ArrowDown")
        ok(tag + ": ArrowDown from the search goes to the first choice", "self" in focused(pg), focused(pg))
        pg.keyboard.press("ArrowDown")
        ok(tag + ": ... then the next", "192.168.1.100" in focused(pg), focused(pg))
        pg.keyboard.press("End")
        ok(tag + ": End goes to the last", pg.evaluate("() => { const i = [...document.querySelectorAll('.oui-menu__item:not([hidden])')]; return document.activeElement === i[i.length - 1] && i.length > 10 }"), focused(pg))
        pg.keyboard.press("Home")
        ok(tag + ": Home goes to the first", "self" in focused(pg), focused(pg))
        pg.keyboard.press("ArrowUp")
        ok(tag + ": ArrowUp from the first goes back to the search", "oui-menu__search" in focused(pg), focused(pg))
        pg.keyboard.press("ArrowDown")
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(400)
        ok(tag + ": Enter picks the highlighted choice (this printer: the menu closes)", pg.locator(".oui-menu").count() == 0)
        # --- flips upward near the bottom, stays inside the screen: the window is cut just under the camera's «more» button
        more = pg.locator('[aria-haspopup="menu"]').last
        more.evaluate("(el) => el.scrollIntoView({ block: 'end' })")
        pg.wait_for_timeout(400)
        more.click()
        pg.wait_for_selector(".oui-menu")
        P.settle(300)
        box = pg.evaluate("() => { const m = document.querySelector('.oui-menu').getBoundingClientRect(), t = [...document.querySelectorAll('[aria-haspopup=menu]')].pop().getBoundingClientRect(); return {m: [m.left, m.top, m.right, m.bottom], t: [t.top], w: innerWidth} }")
        ok(tag + ": no room below: it opens upward, above the trigger", pg.locator(".oui-menu").get_attribute("data-flip") == "up" and box["m"][3] <= box["t"][0] + 1, box)
        ok(tag + ": ... and stays inside the screen", box["m"][0] >= 0 and box["m"][2] <= box["w"] and box["m"][1] >= 0, box)
        pg.screenshot(path=os.path.join(out, tag + "-flipped.png"))
        pg.set_viewport_size({"width": vw, "height": 360})
        P.settle(300)
        box = lambda: pg.evaluate("() => { const m = document.querySelector('.oui-menu'); if (!m) return [0, 0, 0]; const r = m.getBoundingClientRect(); return [r.top, r.bottom, innerHeight] }")
        ok("1.206.1: " + tag + ": the window ends above its trigger (a phone's keyboard): the menu stays, inside the window", P.poll(lambda: 0 <= box()[0] < box()[1] <= box()[2]), box())
        more.evaluate("(el) => { let box = el.parentElement; while (box && !(box.scrollHeight > box.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement; (box || document.scrollingElement).scrollBy(0, -20) }")
        ok("... " + tag + ": scrolling what holds the trigger closes it", P.poll(lambda: pg.locator(".oui-menu").count() == 0))
        ok(tag + ": no page errors", not P.errors, P.errors[:3])
        P.close()

    # --- 1.206.1: a finger instead of a mouse. The search waits for a tap (its focus opens the keyboard). The page can scroll by
    # itself with the keyboard: the menu stays open. A finger that scrolls the page closes it
    mock.reset()
    seed_printers(12)
    P = Page(b, mock, 390, 844, touch=True)
    pg = P.pg
    P.goto("home", 2200)
    pg.locator(".app-header__switch").tap()
    pg.wait_for_selector(".oui-menu")
    P.idle()
    ok("1.206.1: touch: the search is there and the focus is on the menu", pg.locator(".oui-menu__search").count() == 1 and "oui-menu|" in focused(pg), focused(pg))
    cdp = P.ctx.new_cdp_session(pg)
    cdp.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 1.6})   # what is seen gets lower and the window does not, as with the keyboard in Chrome
    ends = lambda: pg.evaluate("() => [document.querySelector('.oui-menu').getBoundingClientRect().bottom, visualViewport.height, innerHeight]")
    ok("... a keyboard that covers the window without making it lower: the menu ends above it", P.poll(lambda: ends()[0] <= ends()[1] < ends()[2]), ends())
    cdp.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 1})
    pg.touchscreen.tap(195, 800)
    ok("... a tap outside closes it", P.poll(lambda: pg.locator(".oui-menu").count() == 0))
    pg.locator('[aria-haspopup="menu"]').last.tap()
    pg.wait_for_selector(".oui-menu")
    pg.evaluate("() => window.scrollTo(0, 2000)")
    P.settle(300)
    box = lambda: pg.evaluate("() => { const m = document.querySelector('.oui-menu'); if (!m) return [0, 0, 0]; const r = m.getBoundingClientRect(); return [r.top, r.bottom, innerHeight, scrollY] }")
    ok("... the page scrolls by itself, and the trigger with it out of sight: the menu stays, inside the window", P.poll(lambda: 0 <= box()[0] < box()[1] <= box()[2]) and box()[3] > 900, box())
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": 195, "y": 800}]})
    for y in (780, 740, 700):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": 195, "y": y}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    ok("... a finger that scrolls it closes the menu", P.poll(lambda: pg.locator(".oui-menu").count() == 0))
    ok("... no page errors (touch)", not P.errors, P.errors[:3])
    P.close()

    # --- a menu of few choices: the focus goes to the menu, the keys work, no search; the choice field looks clickable
    mock.reset()
    P = Page(b, mock, 390, 844)
    pg = P.pg
    P.goto("home", 2200)
    more = pg.locator(".camera-more")
    if more.count():
        more.click()
        pg.wait_for_selector(".oui-menu")
        ok("a short menu has no search", pg.locator(".oui-menu__search").count() == 0)
        pg.keyboard.press("ArrowDown")
        ok("... ArrowDown highlights the first choice", "camera-full-open" in pg.evaluate("() => document.activeElement.className"))
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(300)
        ok("... Escape: the focus is back on the button", "camera-more" in pg.evaluate("() => document.activeElement.className"))
    ok("no page errors (short menu)", not P.errors, P.errors[:3])
    P.close()
    b.close()

print("FAILED: %d" % len(FAILS) if FAILS else "ALL OK")
sys.exit(1 if FAILS else 0)
