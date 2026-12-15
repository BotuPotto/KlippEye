"""Releases 1.50.0 / 1.51.0 (roadmap 6e parts 1 and 2): cards that fold down to their title (the chevron, kept on this device), and
Settings → Appearance: the order of the cards of Home and Control, the hidden ones, "open them all", the usual order
back; the hints (the small texts that explain a page) shown or hidden. Against the mock.
Usage: layout_test.py <html> <outdir> <port>
The same file also holds the checks of the former layout_store_test.py (1.188.0, audit of 8 Dec, findings 2 and 9): the order of the cards is kept on the Raspberry, not in one address's storage. A phone turned sideways is still a phone; another address of the same dashboard shows the same order; a layout kept only on the device is sent up once; «Usual order, everything shown» asks first."""
import os
import sys
import time
import json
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
    return [e.get_attribute("data-card") for e in P.pg.locator(".app-main [data-card]").all() if e.get_attribute("data-card") != "next"]  # 1.163.0: «next» is the idle card


def errs(P):
    return [e for e in P.errors if "pageerror" in e or "console.error" in e]


def open_appearance(P):
    P.pg.click('button[aria-label="Impostazioni"]')
    P.pg.wait_for_selector(".drawer")
    P.settle(450)
    P.pg.locator('.set-entry[data-page="appearance"]').click()
    P.settle(600)


def close_menu(P):
    P.pg.click('.drawer button[aria-label="Chiudi"]')
    P.settle(600)


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    pg = P.pg
    ok("Home in the usual order: camera, heaters, temperatures, movement", wait_until(lambda: order(P) == ["camera", "heaters", "temps", "movement"]), order(P))
    heaters = pg.locator('[data-card="heaters"]')
    h0 = heaters.bounding_box()["height"]
    heaters.locator(".oui-card__fold").click()
    ok("the chevron folds a card down to its title", wait_until(lambda: "is-collapsed" in heaters.get_attribute("class") and heaters.bounding_box()["height"] < h0 / 2 and not heaters.locator(".heater-tile").first.is_visible()), (h0, heaters.bounding_box()))  # 1.134.1: the content stays while it folds
    pg.reload()
    pg.wait_for_timeout(2400)
    ok("... it stays folded on this device", wait_until(lambda: "is-collapsed" in pg.locator('[data-card="heaters"]').get_attribute("class")))

    open_appearance(P)
    ok("Settings → Appearance: Home's cards in order", [e.get_attribute("data-layout-card") for e in pg.locator('[data-layout-page="home"] [data-layout-card]').all()] == ["done", "camera", "ai", "next", "filament", "speed", "heaters", "temps", "spool", "movement", "mmu"])
    ok("... '1 card è richiusa'", "1 card è richiusa" in pg.locator(".drawer").inner_text())
    pg.locator('[data-layout-page="home"] [data-layout-card="movement"]').get_by_role("button", name="Su: Movimento e Z-offset").click()
    pg.locator('[data-layout-page="home"] [data-layout-card="movement"]').get_by_role("button", name="Su: Movimento e Z-offset").click()
    pg.locator('[data-layout-page="home"] [data-layout-card="movement"]').get_by_role("button", name="Su: Movimento e Z-offset").click()
    pg.locator('[data-layout-page="home"] [data-layout-card="camera"] [role=switch]').click()
    pg.screenshot(path=out + "/appearance.png", full_page=True)
    pg.get_by_role("button", name="Riaprile tutte").click()
    close_menu(P)
    ok("Home: movement moved up three places (before the heaters), camera hidden", wait_until(lambda: order(P) == ["movement", "heaters", "temps"]), order(P))
    ok("... and the folded card open again", "is-collapsed" not in pg.locator('[data-card="heaters"]').get_attribute("class"))
    pg.reload()
    pg.wait_for_timeout(2400)
    ok("the order stays on this device", wait_until(lambda: order(P) == ["movement", "heaters", "temps"]), order(P))

    # Control
    pg.locator('.bottom-nav__tab[data-tab="controllo"]').click()
    P.settle(1200)
    ok("Control in the usual order", wait_until(lambda: [c for c in order(P) if not c.startswith("macro:")][:5] == ["console", "extruder", "tune", "endstops", "bedmesh"]), order(P))
    open_appearance(P)
    pg.locator(".set-chips .oui-chip", has_text="Controllo").click(); P.settle(300)
    pg.locator('[data-layout-page="control"] [data-layout-card="bedmesh"]').get_by_role("button", name="Su: Mappa dell'altezza / mesh").click()
    pg.locator('[data-layout-page="control"] [data-layout-card="console"] [role=switch]').click()
    close_menu(P)
    ok("Control: no console, bed mesh before endstops", wait_until(lambda: "console" not in order(P) and order(P).index("bedmesh") > order(P).index("tune")) and pg.locator(".endstops-card").count() == 1, order(P))

    open_appearance(P)
    pg.get_by_role("button", name="Ordine predefinito, tutto visibile").click()
    pg.locator(".confirm-card .oui-btn--danger").click()  # 1.188.0: it asks first
    P.settle(500)
    close_menu(P)
    ok("'Ordine predefinito, tutto visibile' brings everything back", wait_until(lambda: "console" in order(P)))
    ok("no horizontal overflow", pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))
    ok("no page errors", not errs(P), errs(P)[:2])
    P.close()

    # 1.51: the hints
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    ok("the hints show by default ('Tocca per modificare')", P.pg.locator(".ui-hint", has_text="Tocca per modificare").first.is_visible())
    open_appearance(P)
    P.pg.locator('[data-setting="hints"] [role=switch]').click()
    close_menu(P)
    ok("'Mostra i suggerimenti' off: they hide", wait_until(lambda: not P.pg.locator(".ui-hint").first.is_visible()) and P.pg.locator(".heater-tile").first.is_visible())
    P.pg.reload()
    P.pg.wait_for_timeout(2400)
    ok("... and stay hidden on this device", not P.pg.locator(".ui-hint").first.is_visible())
    P.close()

    # 1.66: drag and drop, a layout per kind of device, the 1.50 layout carried over
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.ctx.add_init_script("""try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('ke_layout', JSON.stringify({ collapsed: {}, order: { home: ['temps', 'camera'] }, hidden: { home: ['spool'] } })); } } catch (e) {}""")
    P.goto("home", 2400)
    pg = P.pg
    ok("the order and hidden cards of 1.50 become the phone's layout", wait_until(lambda: order(P) == ["temps", "camera", "heaters", "movement"]), order(P))
    open_appearance(P)
    ok("the editor starts on this kind of device (the phone), marked", "Telefono · questo" in pg.locator(".layout-board").locator("xpath=..").inner_text() and pg.locator('[data-layout-device="phone"]').count() == 1)
    grip = pg.locator('[data-layout-card="movement"] .layout-row__grip')
    target = pg.locator('[data-layout-card="temps"]')
    pg.locator(".layout-board").scroll_into_view_if_needed(); P.settle(300)
    g = grip.bounding_box(); t = target.bounding_box()
    pg.mouse.move(g["x"] + g["width"] / 2, g["y"] + g["height"] / 2)
    pg.mouse.down()
    for k in range(1, 9):
        pg.mouse.move(g["x"] + g["width"] / 2, g["y"] + (t["y"] + 6 - g["y"]) * k / 8)
        pg.wait_for_timeout(30)
    ok("... dragging shows where the card would go", pg.locator(".layout-drop").count() == 1 and pg.locator(".layout-row.is-dragging").count() == 1)
    pg.mouse.up()
    ok("a card dragged by its handle to the top", wait_until(lambda: [e.get_attribute("data-layout-card") for e in pg.locator('[data-layout-page="home"] [data-layout-card]').all()][0] == "movement"))
    pg.locator(".set-chips .oui-chip", has_text="Computer").click(); P.settle(300)
    ok("the computer's layout: two columns, the usual one", pg.locator('[data-layout-device="computer"] [data-layout-column]').count() == 2 and [e.get_attribute("data-layout-card") for e in pg.locator('[data-layout-column="main"] [data-layout-card]').all()] == ["done", "camera", "ai", "print", "temps"])
    ok("... the print card always stays (no switch)", pg.locator('[data-layout-card="print"] [role=switch]').count() == 0)
    names = pg.evaluate("""() => [...document.querySelectorAll('[data-layout-column] .layout-row__name')].map(e => Math.round(e.getBoundingClientRect().width))""")
    cols = [pg.locator('[data-layout-column="%s"]' % c).bounding_box() for c in ("main", "side")]
    ok("1.195.1: on a phone the computer's two columns are one under the other, every card name readable", cols[1]["y"] > cols[0]["y"] + cols[0]["height"] - 1 and min(names) > 120, (names, cols))
    g = pg.locator('[data-layout-card="ai"] .layout-row__grip').bounding_box(); t = pg.locator('[data-layout-column="side"] [data-layout-card]').nth(1).bounding_box()
    pg.mouse.move(g["x"] + 10, g["y"] + 10); pg.mouse.down()
    for k in range(1, 11):
        pg.mouse.move(g["x"] + 10, g["y"] + 10 + (t["y"] + 6 - g["y"] - 10) * k / 10); pg.wait_for_timeout(30)
    pg.mouse.up(); P.settle(300)
    side_ids = [e.get_attribute("data-layout-card") for e in pg.locator('[data-layout-column="side"] [data-layout-card]').all()]
    ok("... a card dragged down lands in the side column below", "ai" in side_ids[:3], side_ids)
    pg.locator('[data-layout-card="ai"]').get_by_role("button", name="Nell'altra colonna: Striscia monitor IA").click(); P.settle(300)
    g = pg.locator('[data-layout-card="print"] .layout-row__grip').bounding_box(); t = pg.locator('[data-layout-card="camera"]').bounding_box()
    pg.mouse.move(g["x"] + 10, g["y"] + 10); pg.mouse.down()
    for k in range(1, 11):
        pg.mouse.move(g["x"] + 10, g["y"] + 10 + (t["y"] + 6 - g["y"] - 10) * k / 10); pg.wait_for_timeout(30)
    pg.mouse.up(); P.settle(300)
    main_ids = [e.get_attribute("data-layout-card") for e in pg.locator('[data-layout-column="main"] [data-layout-card]').all()]
    ok("... and a card dragged up inside the main column stays there", "print" in main_ids and main_ids.index("print") < main_ids.index("camera"), main_ids)
    pg.locator('[data-layout-card="temps"]').get_by_role("button", name="Nell'altra colonna: Temperature").click(); P.settle(300)
    pg.locator('[data-layout-column="side"] [data-layout-card="fans"] [role=switch]').click(); P.settle(300)
    ok("temperatures to the side column, fans hidden, on the computer", [e.get_attribute("data-layout-card") for e in pg.locator('[data-layout-column="side"] [data-layout-card]').all()][-1] == "temps")
    close_menu(P)
    ok("... the phone keeps its own layout", wait_until(lambda: order(P) == ["movement", "temps", "camera", "heaters"]), order(P))
    P.pg.set_viewport_size({"width": 1440, "height": 900}); P.vw = 1440
    P.pg.wait_for_timeout(1500)
    side = lambda: [e.get_attribute("class").split("desk-slot--")[1] for e in P.pg.locator(".desk-side .desk-slot").all()]
    ok("on the computer: the temperatures in the side column, at the end; no fans", wait_until(lambda: side()[-1] == "temps" and "fans" not in side()) and P.pg.locator(".desk-device__main .temp-card").count() == 0, side())
    ok("no page errors", not errs(P), errs(P)[:3])
    P.close()

    # 1.63: no "Vai a" any more (history and timelapse are on the Files page)
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    P.pg.click('button[aria-label="Impostazioni"]')
    P.pg.wait_for_selector(".drawer")
    P.settle(600)
    ok("1.63: no 'Vai a' group in the menu", P.pg.locator('[data-group="pages"]').count() == 0 and P.pg.locator('[data-page^="go-"]').count() == 0)
    ok("1.110: 'Aspetto e lingua': appearance, language; the notifications with the camera and the monitor",
       [e.get_attribute("data-page") for e in P.pg.locator('[data-group="yours"] [data-page]').all()] == ["appearance", "language"]
       and [e.get_attribute("data-page") for e in P.pg.locator('[data-group="watch"] [data-page]').all()] == ["camera", "ai", "notifications"])
    search = P.pg.locator("[data-settings-search]")
    search.fill("soglie")
    P.settle(300)
    found = [e.get_attribute("data-found") for e in P.pg.locator("[data-found]").all()]
    ok("1.110: the search finds a page inside another one (Monitor thresholds, in AI monitor) and hides the groups",
       found == ["detector"] and "in Monitor IA" in P.pg.locator('[data-found="detector"]').inner_text() and P.pg.locator('[data-group="printer"]').count() == 0, found)
    search.fill("tema scuro")
    P.settle(300)
    ok("... by words a person would use (theme, dark: Appearance)", [e.get_attribute("data-found") for e in P.pg.locator("[data-found]").all()] == ["appearance"])
    search.fill("velocita")
    P.settle(300)
    ok("... without accents too", "motion" in [e.get_attribute("data-found") for e in P.pg.locator("[data-found]").all()])
    search.fill("zzzz")
    P.settle(300)
    ok("... nothing found: said", "nessun risultato" in P.pg.locator('[data-group="found"]').inner_text().lower())
    search.fill("soglie")
    P.settle(300)
    P.pg.locator('[data-found="detector"]').click()
    P.settle(800)
    ok("... a result opens its page", P.pg.locator(".drawer__title").inner_text() == "Soglie del monitor")
    P.close()

    # computer: the cards fold there too
    mock.reset()
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    P.goto("home", 2400)
    fans = P.pg.locator('[data-card="fans"]')
    fans.locator(".oui-card__fold").click()
    ok("desktop: the fans fold too", wait_until(lambda: "is-collapsed" in fans.get_attribute("class")))
    P.pg.screenshot(path=out + "/desktop.png")
    P.close()
    b.close()



def part_layout_store():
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



part_layout_store()
print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
