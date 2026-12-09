"""1.188.0 (audit of 8 Dec, findings 2 and 9): the order of the cards is kept on the Raspberry, not in one address's storage.
A phone turned sideways is still a phone (no tablet layout); another address of the same dashboard (localhost for
127.0.0.1) shows the same order; a layout kept only on the device is sent up once; «Usual order, everything shown» asks first.
Against the mock. Usage: layout_store_test.py <html> <outdir> <port>"""
import json
import os
import sys
import time
import urllib.request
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


def wait_until(fn, timeout=6.0, step=0.15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    return bool(fn())


def order(P):
    return [e.get_attribute("data-card") for e in P.pg.locator(".app-main [data-card]").all() if e.get_attribute("data-card") != "next"]


def stored_layout():
    try:
        raw = json.loads(urllib.request.urlopen(mock.base + "/server/database/item?namespace=klippeye&key=settings").read())
        return raw["result"]["value"].get("layout")
    except Exception:
        return None


def open_appearance(P):
    P.pg.click('button[aria-label="Impostazioni"]')
    P.pg.wait_for_selector(".drawer")
    P.settle(450)
    P.pg.locator('.set-entry[data-page="appearance"]').click()
    P.settle(600)


class Other:
    """The same mock, reached at another address."""
    base = "http://localhost:%d" % port


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    pg = P.pg
    open_appearance(P)
    for _ in range(3):
        pg.locator('[data-layout-page="home"] [data-layout-card="movement"]').get_by_role("button", name="Su: Movimento e Z-offset").click()
    pg.locator('[data-layout-page="home"] [data-layout-card="camera"] [role=switch]').click()
    ok("the editor offers phone and computer, no tablet", [e.inner_text().split(" ·")[0] for e in pg.locator(".set-chips").first.locator(".oui-chip").all()] == ["Telefono", "Computer"])
    pg.click('.drawer button[aria-label="Chiudi"]')
    P.settle(600)
    first = lambda: order(P)
    ok("setup: movement moved up, camera hidden", wait_until(lambda: first() == ["movement", "heaters", "temps"]), first())
    ok("1.188.0: the layout is saved on the Raspberry", wait_until(lambda: bool(stored_layout()) and "phone" in stored_layout()), stored_layout())

    pg.set_viewport_size({"width": 844, "height": 390})
    pg.wait_for_timeout(1500)
    ok("1.188.0: the phone turned sideways (844 px) shows the same order", wait_until(lambda: first() == ["movement", "heaters", "temps"]), first())

    Q = Page(b, mock, 390, 844)
    Q.mock = Other
    CUR[0] = Q
    Q.goto("home", 2400)
    ok("1.188.0: another address of the dashboard (localhost) shows the same order", wait_until(lambda: order(Q) == ["movement", "heaters", "temps"], 8), order(Q))
    Q.close()

    # «Usual order, everything shown» asks first
    CUR[0] = P
    pg.set_viewport_size({"width": 390, "height": 844})
    pg.wait_for_timeout(800)
    open_appearance(P)
    pg.locator(".layout-reset").click()
    P.settle(500)
    ok("1.188.0: «Usual order, everything shown» asks first", pg.locator(".confirm-card").count() == 1 and bool(stored_layout()))
    pg.locator(".confirm-card .oui-btn").first.click()
    P.settle(500)
    ok("... cancelling changes nothing", pg.locator(".confirm-card").count() == 0 and bool(stored_layout()) and pg.locator('[data-layout-page="home"] [data-layout-card="camera"] .is-on').count() == 0)
    pg.locator(".layout-reset").click()
    P.settle(500)
    pg.locator(".confirm-card .oui-btn--danger").click()
    P.settle(500)
    ok("... confirming brings the usual order back, on the Raspberry too", wait_until(lambda: not stored_layout()) and pg.locator('[data-layout-page="home"] [data-layout-card="camera"] .is-on').count() == 1, stored_layout())
    ok("1.188.0: the Cards note says what Home hides in a print", "Durante una stampa" in pg.locator(".drawer").inner_text())
    P.close()

    # a layout kept only on this device (an older release) is sent up once
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.ctx.add_init_script("""try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('ke_layout', JSON.stringify({ collapsed: {}, devices: { phone: { home: { columns: { main: ['temps', 'camera'] }, hidden: ['spool'] } }, tablet: { home: { hidden: ['camera'] } } } })); } } catch (e) {}""")
    P.goto("home", 2400)
    ok("1.188.0: an older layout kept only here still shows", wait_until(lambda: order(P) == ["temps", "camera", "heaters", "movement"]), order(P))
    ok("... is sent to the Raspberry once, without the tablet's", wait_until(lambda: bool(stored_layout()) and "tablet" not in stored_layout() and stored_layout()["phone"]["home"]["hidden"] == ["spool"]), stored_layout())
    ok("... and dropped from this device", wait_until(lambda: not P.pg.evaluate("() => JSON.parse(localStorage.getItem('ke_layout') || '{}').devices || null")))
    P.close()

    # the Raspberry has the computer's layout, this device only an older tablet one: both are kept
    mock.reset()
    value = {"language": "it", "_t": 5, "layout": {"computer": {"home": {"hidden": ["fans"]}}}}
    urllib.request.urlopen(urllib.request.Request(mock.base + "/server/database/item", data=json.dumps({"namespace": "klippeye", "key": "settings", "value": value}).encode(), headers={"content-type": "application/json"}, method="POST")).read()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.ctx.add_init_script("""try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('ke_layout', JSON.stringify({ collapsed: {}, devices: { tablet: { home: { columns: { main: ['temps', 'camera'] } } } } })); } } catch (e) {}""")
    P.goto("home", 2400)
    ok("1.188.0: the Raspberry has the computer's layout, the device an older one: the device's still shows (a tablet one becomes the phone's)", wait_until(lambda: order(P) == ["temps", "camera", "heaters", "movement"]), order(P))
    ok("... and both are kept on the Raspberry", wait_until(lambda: set((stored_layout() or {}).keys()) == {"phone", "computer"}), stored_layout())
    P.close()
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
