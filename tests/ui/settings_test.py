"""The settings menu (side panel behind the menu button): opening and closing, every page, how the settings are kept and shared,
what each one does to the camera / Z-offset card / addresses, the wrong values that must not get in, narrow and wide screens.
Usage: settings_test.py <html> <outdir> <port>"""
import sys, os, io, re, json, time, urllib.request
from playwright.sync_api import sync_playwright
from PIL import Image
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []



def back_if(P):
    """The menu's arrow back, when there is one (1.65: on a computer the menu is one panel, a page has no arrow back to the list)."""
    if P.pg.locator('.drawer button[aria-label="Indietro"]').count():
        P.pg.click('.drawer button[aria-label="Indietro"]')

def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""))


NOW_MS = lambda: int(time.time() * 1000)
buf = io.BytesIO(); Image.new("RGB", (32, 18), (40, 120, 200)).save(buf, "PNG"); PNG = buf.getvalue()


def db():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/db").read())


def stored():
    return db()["db"].get("klippeye/settings")


def db_write(key, value):
    req = urllib.request.Request(mock.base + "/server/database/item", data=json.dumps({"namespace": "klippeye", "key": key, "value": value}).encode(), headers={"content-type": "application/json"}, method="POST")
    urllib.request.urlopen(req).read()


CUR = [None]  # the page whose browser is kept running while we wait (the requests of the page are answered by this process)


def wait_until(fn, timeout=4.0, step=0.1):
    """Waits for fn() to be true, letting the browser go on meanwhile (time.sleep would stop the answers to its requests)."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn(): return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    try: return bool(fn())
    except Exception: return False


def camera_routes(P):
    P.cam = []  # every request for the camera, with its query
    P.pg.on("request", lambda r: P.cam.append(r.url) if "/webcam" in r.url else None)
    # the camera is another address of the Raspberry: answer it with a small picture (as a camera would)
    P.pg.route("**/webcam/**", lambda route: route.fulfill(status=200, body=PNG, content_type="image/png") if route.request.resource_type == "image" else route.fulfill(status=200, body="<html><body style='background:#123'>cam</body></html>", content_type="text/html"))


def fresh(b, w=390, h=844, wait=1400, reset=True, init=None, locale="it-IT", **state):
    if reset: mock.reset()
    if state: mock.set(**state)
    P = Page(b, mock, w, h, locale=locale)
    camera_routes(P)
    if init: P.ctx.add_init_script(init)
    CUR[0] = P
    P.goto("home", wait)
    return P


def settings_now(P):
    return P.pg.evaluate("() => { const v = localStorage.getItem('ke_settings'); return v ? JSON.parse(v).settings : null; }")


def pick_host_fn():
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "frontend", "src", "app", "16-settings.js")).read()
    m = re.search(r"const hostName = .*?function pickCameraHost.*?\n}\n", src, re.S)
    return m.group(0)


def open_menu(P):
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)


def close_menu(P):
    P.pg.click('.drawer button[aria-label="Chiudi"]'); P.pg.wait_for_selector(".drawer", state="detached"); P.settle(100)


def choice(pg, title):
    """The row of a choice (camera method, address to use) by its exact title: 'Pagina web' is also in the text of the WebRTC row."""
    return pg.locator(".set-choice", has=pg.locator(".set-switch__title", has_text=re.compile("^" + re.escape(title) + "$"))).first


def go(P, name):
    """Opens a page of the menu; 1.19: camcal / detector / localmodel / recordings are inside "Monitor IA"; 1.60: the Z-offset steps
    are on Motion's page, name and logo on Appearance's."""
    name = {"zoffset": "motion", "printer": "appearance"}.get(name, name)
    for _ in range(2):
        if P.pg.locator('.set-entry[data-page="%s"]' % name).count() or P.pg.locator('.set-entry[data-page="ai"]').count():
            break
        back_if(P); P.settle(400)
    if not P.pg.locator('.set-entry[data-page="%s"]' % name).count() and name in ("camcal", "detector", "localmodel", "recordings"):
        P.pg.click('.set-entry[data-page="ai"]'); P.settle(600)
    if name == "camera":  # 1.59: Telecamera lists the cameras; the main one has its page
        if not P.pg.locator('.set-entry[data-page="camera"]').count():
            back_if(P); P.settle(400)
        P.pg.click('.set-entry[data-page="camera"]'); P.settle(450)
        P.pg.click('.set-entry[data-page="camera-main"]'); P.settle(450)
        return
    P.pg.click('.set-entry[data-page="%s"]' % name); P.settle(450)


def back(P):
    back_if(P); P.settle(450)


def switch(P, title):
    return P.pg.locator(".set-switch", has=P.pg.locator(".set-switch__title", has_text=title)).first


def checked(P, title):
    return switch(P, title).get_attribute("aria-checked") == "true"


def type_into(loc, text):
    loc.click(); loc.press("Control+A")
    if text: loc.type(text)
    else: loc.press("Delete")


def overflow(P):
    return P.pg.evaluate("() => { const b = document.querySelector('.drawer__body'); return { page: document.documentElement.scrollWidth - document.documentElement.clientWidth, body: b ? b.scrollWidth - b.clientWidth : 0 }; }")


DEFAULTS = None

with sync_playwright() as p:
    b = p.chromium.launch()

    # ============================================================================================ the menu itself
    P = fresh(b)
    pg = P.pg
    ok("the menu button is in the top bar", pg.locator('.app-header button[aria-label="Impostazioni"]').count() == 1)
    ok("the menu is not there until the button is pressed", pg.locator(".drawer").count() == 0)
    open_menu(P)
    box = pg.locator(".drawer").bounding_box()
    ok("it slides in from the left, at most 420 px wide and never covering the whole page (1.195: floating 10 px from the edges)", box["x"] == 10 and box["y"] == 10 and box["width"] <= 420 and box["width"] <= 390 - 40, box)
    ok("it is a dialog with a name (1.198.16: the role is on the layer around the panel)", pg.locator(".drawer-overlay").get_attribute("role") == "dialog" and pg.locator(".drawer-overlay").get_attribute("aria-label") == "Impostazioni")
    titles = pg.locator(".set-entry .oui-row__name").all_inner_texts()
    ok("the guided set-up first, then the pages in five groups (1.60: printer / camera and AI / notifications and appearance / go to / system)", titles == ["Configurazione guidata", "Le tue stampanti", "Funzioni della stampante", "Macro", "Movimento e Z-offset", "Materiali", "Telecamera", "Monitor IA", "Notifiche", "Aspetto", "Lingua", "Indirizzi", "Accesso", "Home Assistant / MQTT", "Aggiornamenti"], titles)
    summaries = pg.locator(".set-entry__meta").all_inner_texts()
    ok("each page says what it is set to now (addresses not set: the address of this page)", summaries[1] == "Solo questa" and summaries[2] in ("Tutte le macro", "1 gruppo") and summaries[3] == "Z: automatico • XY 1·10 • Z 1·10 mm • Z-offset 0,01 · 0,025 · 0,05 · 0,1" and summaries[4] == "PLA · PETG · ABS · ASA · TPU" and summaries[5] == "WebRTC" and summaries[6] == "Se vede un problema: solo una notifica" and summaries[7] == "7 su 7 attive" and summaries[8] == "KlippEye • Ordine predefinito" and summaries[10] == "Automatico (l'indirizzo di questa pagina)", summaries)
    ok("the page behind cannot scroll while it is open", pg.evaluate("() => document.body.style.overflow") == "hidden")
    ok("the state line says the Raspberry keeps the settings", wait_until(lambda: "Salvate sul Raspberry" in pg.locator(".set-status").first.inner_text()), pg.locator(".set-status").first.inner_text())
    P.shot_vp(f"{out}/menu_home_390.png")
    close_menu(P)
    ok("the X closes it and the page scrolls again", pg.evaluate("() => document.body.style.overflow") == "")
    open_menu(P); pg.mouse.click(380, 400); pg.wait_for_selector(".drawer", state="detached")
    ok("a tap on the strip of page that stays visible closes it", pg.locator(".drawer").count() == 0)
    open_menu(P); pg.keyboard.press("Escape"); pg.wait_for_selector(".drawer", state="detached")
    ok("Escape closes it", pg.locator(".drawer").count() == 0)
    open_menu(P); go(P, "camera"); pg.keyboard.press("Escape"); P.settle(300)
    ok("Escape inside a page goes back one level (main camera -> the cameras)", pg.locator('.set-entry[data-page="camera-main"]').count() == 1 and pg.locator(".drawer").count() == 1)
    pg.keyboard.press("Escape"); P.settle(300)
    ok("... then to the list of groups, then closes", pg.locator(".set-entry").count() == 15 and pg.locator(".drawer").count() == 1)
    pg.keyboard.press("Escape"); pg.wait_for_selector(".drawer", state="detached")
    open_menu(P)
    TOUCH = """([sx, ex]) => { const el = document.querySelector('.drawer'); const mk = (type, x) => { const e = new Event(type, { bubbles: true, cancelable: true }); const t = [{ identifier: 1, clientX: x, clientY: 300, target: el }]; e.touches = type === 'touchend' ? [] : t; e.changedTouches = t; return e; }; el.dispatchEvent(mk('touchstart', sx)); el.dispatchEvent(mk('touchend', ex)); }"""
    pg.evaluate(TOUCH, [250, 230]); P.settle(300)
    ok("a short swipe does nothing", pg.locator(".drawer").count() == 1)
    pg.evaluate(TOUCH, [300, 120]); pg.wait_for_selector(".drawer", state="detached")
    ok("a swipe to the left closes it", pg.locator(".drawer").count() == 0)
    open_menu(P); go(P, "camera"); close_menu(P); open_menu(P)
    ok("it always opens on the list of groups", pg.locator(".set-entry").count() == 15)
    close_menu(P)
    for tab in ("controllo", "files", "config", "sistema"):
        P.goto(tab, 700)
        if pg.locator('.app-header button[aria-label="Impostazioni"]').count() != 1:
            ok("the menu button is on every page (%s)" % tab, False); break
    else:
        ok("the menu button is on every page", True)
    P.goto("home", 900)
    P.close()

    # ============================================================================================ how the settings are kept and shared
    P = fresh(b)
    pg = P.pg
    ok("first start: the Raspberry gets the settings (a first copy stamped 0: any choice made anywhere wins over it)", wait_until(lambda: stored() is not None) and stored()["_t"] == 0 and stored()["camera"]["method"] == "webrtc", stored())
    DEFAULTS = {k: v for k, v in stored().items() if k != "_t"}
    ok("... and the page keeps a copy of its own", pg.evaluate("() => JSON.parse(localStorage.getItem('ke_settings')).settings.camera.method") == "webrtc")
    open_menu(P); go(P, "notifications")
    switch(P, "Stampa completata").click()
    ok("a change is written to the Raspberry within a moment", wait_until(lambda: stored()["notifications"]["complete"] is False), stored())
    ok("... as one write (no storm of requests)", sum(1 for r in P.reqs if r["m"] == "POST" and "/server/database/item" in r["u"]) <= 3, [r["u"] for r in P.reqs if r["m"] == "POST"])
    ok("... and the page's own copy follows (nothing waiting to be sent)", wait_until(lambda: pg.evaluate("() => JSON.parse(localStorage.getItem('ke_settings')).dirty") is False))
    P2 = fresh(b, reset=False)
    pg2 = P2.pg
    ok("ANOTHER DEVICE (empty browser) starts with the same settings", wait_until(lambda: settings_now(P2)["notifications"]["complete"] is False), settings_now(P2)["notifications"])
    open_menu(P2); go(P2, "notifications")
    ok("... and the menu shows it", not checked(P2, "Stampa completata") and checked(P2, "Stampante in pausa"))
    P2.pg.reload(); P2.pg.wait_for_timeout(1200)
    ok("reload: still the same", settings_now(P2)["notifications"]["complete"] is False)
    # a change made elsewhere reaches this device when its menu opens
    other = dict(stored()); other["notifications"] = dict(other["notifications"], paused=False); other["_t"] = NOW_MS() + 5000
    db_write("settings", other)
    close_menu(P); open_menu(P); go(P, "notifications")
    ok("a change made on another device arrives when the menu is opened", wait_until(lambda: not checked(P, "Stampante in pausa")), settings_now(P)["notifications"])
    # an older copy on the Raspberry does not overwrite a newer one here
    before = stored()["_t"]
    switch(P, "Filamento esaurito").click(); wait_until(lambda: stored()["notifications"]["runout"] is False)
    ok("the stamp grows with every change", stored()["_t"] > before)
    P2.close(); P.close()

    # the Raspberry cannot be reached / does not accept the settings
    for mode, expect in (("no_route", "HTTP 404"), ("refuse", "Forbidden"), ("down", "HTTP 502")):
        P = fresh(b, db_mode=mode)
        pg = P.pg
        open_menu(P)
        ok("[%s] the state line says 'solo su questo dispositivo' and why" % mode, wait_until(lambda: "Solo su questo dispositivo" in pg.locator(".set-status").first.inner_text()) and expect in pg.locator(".set-status").first.inner_text(), pg.locator(".set-status").first.inner_text())
        go(P, "camera"); choice(pg, "MJPEG").click(); P.settle(300)
        ok("[%s] the change still works here at once" % mode, settings_now(P)["camera"]["method"] == "mjpeg")
        wait_until(lambda: False, 1.2)
        pg.reload(); pg.wait_for_timeout(1200)
        ok("[%s] ... and is still there after a reload (kept by this browser)" % mode, settings_now(P)["camera"]["method"] == "mjpeg")
        if mode == "down":
            mock.set(db_mode="ok")
            open_menu(P)
            ok("[down] the Raspberry is back: what was changed meanwhile is sent to it when the menu opens", wait_until(lambda: (stored() or {}).get("camera", {}).get("method") == "mjpeg", 5), stored())
        ok("[%s] no errors in the page" % mode, not [e for e in P.errors if "pageerror" in e], P.errors[:3])
        P.close()

    # damaged documents
    GARBAGE = {"camera": {"method": "hack", "urls": {"webrtc": "javascript:alert(1)", "mjpeg": 5, "adaptive": "ftp://x/y", "iframe": "http://ok.example/cam"}, "fps": "999", "flipH": "yes"},
               "network": {"localIp": "<script>", "externalIp": "10.1.2.3:99999", "route": "sideways"}, "zOffset": {"steps": ["x", 5, 0.0004, "0,2"]},
               "notifications": {"complete": "no", "error": 0}, "ai": {"autoPause": "true", "autoCancel": 1, "confirmations": 7, "minConfidence": 60, "defects": {"empty_bed": 0, "spaghetti": False}}, "_t": NOW_MS() + 9999}
    mock.reset(); db_write("settings", GARBAGE)
    P = Page(b, mock, 390, 844); camera_routes(P); CUR[0] = P; P.goto("home", 1600)
    s = settings_now(P)
    ok("a damaged document: wrong method / address / numbers become defaults", s["camera"]["method"] == "webrtc" and s["camera"]["urls"]["webrtc"] == "/webcam/webrtc" and s["camera"]["urls"]["mjpeg"] == "/webcam/?action=stream" and s["camera"]["urls"]["adaptive"] == "/webcam/?action=snapshot" and s["camera"]["fps"] == 30 and s["camera"]["flipH"] is False, s["camera"])
    ok("... an address that is fine is kept", s["camera"]["urls"]["iframe"] == "http://ok.example/cam")
    ok("... addresses of the Raspberry that are not addresses become the defaults", s["network"] == {"localIp": "", "externalIp": "", "route": "auto"}, s["network"])
    ok("... step sizes with nothing usable become the defaults", s["zOffset"]["steps"] == [0.01, 0.025, 0.05, 0.1], s["zOffset"])
    ok("... switches that are not real booleans are ignored (notifications on, automatic actions OFF)", all(s["notifications"].values()) and s["ai"]["autoPause"] is False and s["ai"]["autoCancel"] is False and s["ai"]["confirmations"] == 1 and s["ai"]["defects"] == {"spaghetti": False, "empty_bed": True}, s["ai"])
    src = P.pg.locator(".camera-frame iframe").get_attribute("src")
    ok("... and the page shows the camera as usual", src == P.pg.evaluate("location.origin") + "/webcam/webrtc", src)  # 1.134.1: from the dashboard's own address
    ok("... without errors", not P.errors, P.errors[:3])
    P.close()
    mock.reset()

    # ============================================================================================ camera
    P = fresh(b)
    pg = P.pg
    frame = lambda: pg.locator(".camera-frame")
    ok("default camera: the WebRTC page of the printer, exactly as before the menu existed", pg.locator(".camera-frame iframe.camera-frame__video").get_attribute("src") == P.pg.evaluate("location.origin") + "/webcam/webrtc")
    open_menu(P); go(P, "camera")
    P.shot_vp(f"{out}/menu_camera_390.png")
    methods = pg.locator(".set-choice .set-switch__title").all_inner_texts()
    ok("four methods webcam page", methods == ["WebRTC", "MJPEG", "MJPEG adattivo", "Pagina web"], methods)
    ok("the chosen one is ticked", pg.locator('.set-choice[aria-checked="true"] .set-switch__title').inner_text() == "WebRTC")
    choice(pg, "MJPEG").click(); P.settle(300)
    ok("MJPEG: the picture is an <img> of the stream (no iframe any more)", frame().locator("img.camera-img").get_attribute("src") == "http://127.0.0.1/webcam/?action=stream" and frame().locator("iframe").count() == 0, frame().inner_html()[:300])
    ok("... with its own address field, filled with the default", pg.locator(".set-field__input").first.input_value() == "/webcam/?action=stream")
    P.cam.clear()
    # the stream fails: the note, and another try later
    STREAM = lambda url: "action=stream" in url
    pg.route(STREAM, lambda route: route.abort())
    choice(pg, "WebRTC").click(); P.settle(200); choice(pg, "MJPEG").click(); P.settle(900)
    ok("a stream that does not come: the picture says so", frame().locator(".camera-note").count() == 1 and "non raggiungibile" in frame().locator(".camera-note").inner_text(), frame().inner_html()[:200])
    count = lambda: len([u for u in P.cam if "action=stream" in u])
    tries = count()
    wait_until(lambda: count() > tries, 5)
    ok("... and it tries again by itself", tries >= 1 and count() > tries, (tries, count()))
    pg.unroute(STREAM)
    # adaptive
    choice(pg, "MJPEG adattivo").click(); P.settle(300)
    ok("MJPEG adaptive: two pictures lie on top of each other", frame().locator(".camera-snaps__img").count() == 2 and frame().locator("iframe").count() == 0)
    P.cam.clear(); P.settle(2000)
    snaps = [u for u in P.cam if "action=snapshot" in u]
    ok("... 5 photos a second at most (default): about ten in two seconds, each with its own '_' so none is cached", 5 <= len(snaps) <= 12 and len(set(snaps)) == len(snaps) and all("_=" in u for u in snaps), (len(snaps), snaps[:3]))
    ok("... the front picture alternates and exactly one is in front", frame().locator(".camera-snaps__img.is-front").count() == 1)
    ok("... no 'non raggiungibile' while pictures arrive", frame().locator(".camera-note").count() == 0)
    ok("... the number of photos a second can be changed", pg.locator(".set-stepper__value").inner_text().strip().startswith("5"))
    for _ in range(4): pg.locator('.set-stepper button[aria-label="Meno foto"]').click()
    P.settle(300); P.cam.clear(); P.settle(2200)
    snaps = [u for u in P.cam if "action=snapshot" in u]
    ok("... 1 photo a second: two or three in two seconds", 1 <= len(snaps) <= 4 and settings_now(P)["camera"]["fps"] == 1, (len(snaps), settings_now(P)["camera"]["fps"]))
    ok("... the minus button stops at 1", pg.locator('.set-stepper button[aria-label="Meno foto"]').is_disabled())
    for _ in range(40):
        if not pg.locator('.set-stepper button[aria-label="Più foto"]').is_disabled(): pg.locator('.set-stepper button[aria-label="Più foto"]').click()
    ok("... and the plus button at 30", settings_now(P)["camera"]["fps"] == 30 and pg.locator('.set-stepper button[aria-label="Più foto"]').is_disabled(), settings_now(P)["camera"]["fps"])
    for _ in range(25): pg.locator('.set-stepper button[aria-label="Meno foto"]').click()
    ok("... 25 steps back down: 5 again", settings_now(P)["camera"]["fps"] == 5 and pg.locator(".set-stepper__value").inner_text().strip().startswith("5"))
    # web page
    choice(pg, "Pagina web").click(); P.settle(300)
    field = pg.locator(".set-field__input").first
    type_into(field, "http://192.168.9.9:8081/stream.html"); P.settle(1300)
    ok("Pagina web: any address, the page is shown as an iframe at exactly that address", frame().locator("iframe").get_attribute("src") == "http://192.168.9.9:8081/stream.html", frame().inner_html()[:200])
    ok("... the address is kept for this method only", settings_now(P)["camera"]["urls"]["iframe"] == "http://192.168.9.9:8081/stream.html" and settings_now(P)["camera"]["urls"]["webrtc"] == "/webcam/webrtc")
    type_into(field, "due parole"); P.settle(1200)
    ok("a wrong address: the field says so, nothing is changed", pg.locator(".set-field__error").count() == 1 and settings_now(P)["camera"]["urls"]["iframe"] == "http://192.168.9.9:8081/stream.html", pg.locator(".set-field__error").all_inner_texts())
    pg.locator(".drawer__title").click(); P.settle(300)
    ok("... and leaving the field puts the last good address back", field.input_value() == "http://192.168.9.9:8081/stream.html" and pg.locator(".set-field__error").count() == 0)
    type_into(field, "javascript:alert(1)"); P.settle(1200); pg.locator(".drawer__title").click(); P.settle(200)
    ok("an address with another protocol (javascript:) never gets in", settings_now(P)["camera"]["urls"]["iframe"] == "http://192.168.9.9:8081/stream.html")
    type_into(field, "webcam2/live"); P.settle(1300)
    ok("a path without the first slash gets it", settings_now(P)["camera"]["urls"]["iframe"] == "/webcam2/live" and frame().locator("iframe").get_attribute("src") == "http://127.0.0.1/webcam2/live", frame().locator("iframe").get_attribute("src"))
    ok("a path that is not the default offers to go back to the default", pg.locator("button:has-text(\"Ripristina l'indirizzo predefinito\")").count() == 1)
    pg.locator("button:has-text(\"Ripristina l'indirizzo predefinito\")").click(); P.settle(400)
    ok("... and does", settings_now(P)["camera"]["urls"]["iframe"] == "/webcam/webrtc" and pg.locator("button:has-text(\"Ripristina l'indirizzo predefinito\")").count() == 0)
    # flips
    choice(pg, "WebRTC").click(); P.settle(300)
    media = lambda: frame().locator("iframe, img.camera-img, .camera-snaps__img").first
    tf = lambda: media().evaluate("e => getComputedStyle(e).transform")
    ok("no flip: the picture is as it comes", tf() == "none")
    switch(P, "Specchia").click(); P.settle(300)
    ok("Specchia: mirrored left to right", tf() == "matrix(-1, 0, 0, 1, 0, 0)", tf())
    switch(P, "Capovolgi").click(); P.settle(300)
    ok("+ Capovolgi: turned half way round", tf() == "matrix(-1, 0, 0, -1, 0, 0)", tf())
    switch(P, "Specchia").click(); P.settle(300)
    ok("only Capovolgi: upside down", tf() == "matrix(1, 0, 0, -1, 0, 0)", tf())
    choice(pg, "MJPEG").click(); P.settle(300)
    ok("the flip holds for the MJPEG picture too", frame().locator("img.camera-img").evaluate("e => getComputedStyle(e).transform") == "matrix(1, 0, 0, -1, 0, 0)")
    choice(pg, "MJPEG adattivo").click(); P.settle(500)
    ok("... and for both pictures of the adaptive one", frame().locator(".camera-snaps__img").evaluate_all("els => els.map(e => getComputedStyle(e).transform)") == ["matrix(1, 0, 0, -1, 0, 0)"] * 2)
    switch(P, "Capovolgi").click()
    choice(pg, "WebRTC").click(); P.settle(300)
    # reload button
    pg.evaluate("() => { document.querySelector('.camera-frame iframe').__mark = 1; }")
    back(P)  # 1.59: on the list of the cameras
    pg.locator('button:has-text("Ricarica la telecamera")').click(); P.settle(400)
    ok("'Ricarica la telecamera' loads the picture afresh (a new iframe)", pg.evaluate("() => document.querySelector('.camera-frame iframe').__mark") is None)
    pg.locator('.set-entry[data-page="camera-main"]').click(); P.settle(450)
    # import from the printer
    pg.locator('button:has-text("Importa dalla stampante")').click(); pg.wait_for_selector(".set-choice:has-text('Piatto')")
    rows = pg.locator(".set-group", has=pg.locator(".set-group__label", has_text="Dalla stampante")).locator(".set-choice")
    names = [r.locator(".set-switch__title").inner_text() for r in rows.all()]
    ok("import: the cameras configured on the printer are listed", names == ["KlippEye", "Piatto", "Go2rtc"], names)
    ok("... the one this dashboard cannot show is dimmed and says so", rows.nth(2).is_disabled() and "non supportato" in rows.nth(2).inner_text() and not rows.nth(0).is_disabled(), rows.nth(2).inner_text())
    rows.nth(1).click(); P.settle(400)
    s = settings_now(P)["camera"]
    ok("... choosing one sets the method, the address and the flip as the printer has them", s["method"] == "mjpeg" and s["urls"]["mjpeg"] == "/webcam2/?action=stream" and s["flipH"] is True and s["flipV"] is False, s)
    ok("... and the camera card follows", frame().locator("img.camera-img").get_attribute("src") == "http://127.0.0.1/webcam2/?action=stream")
    P.shot_vp(f"{out}/menu_camera_import_390.png")
    mock.set(webcams=[])
    back(P); close_menu(P); open_menu(P); go(P, "camera")
    pg.locator('button:has-text("Importa dalla stampante")').click(); P.settle(700)
    ok("import with no camera on the printer: says so", "non ha telecamere configurate" in pg.locator(".set-group__note--warn").inner_text(), pg.locator(".set-group__note").all_inner_texts())
    pg.route("**/server/webcams/list", lambda route: route.abort())
    pg.locator('button:has-text("Importa dalla stampante")').click(); P.settle(900)
    ok("import when Moonraker does not answer: says so", "Impossibile leggere" in pg.locator(".set-group__note--warn").inner_text(), pg.locator(".set-group__note").all_inner_texts())
    ok("no errors in the page", not [e for e in P.errors if "pageerror" in e], P.errors[:3])
    ok("nothing was sent to the printer by the camera settings", mock.gcode() == [], mock.gcode())
    P.close()

    # the camera panel of the wide layout follows too
    P = fresh(b, 1440, 900)
    pg = P.pg
    ok("[1440] camera panel: WebRTC iframe by default", pg.locator(".desk-camera iframe.desk-camera__video").get_attribute("src") == P.pg.evaluate("location.origin") + "/webcam/webrtc")
    open_menu(P); go(P, "camera"); choice(pg, "MJPEG").click(); P.settle(300)
    ok("[1440] ... and the MJPEG picture when chosen", pg.locator(".desk-camera img.desk-camera__video").get_attribute("src") == "http://127.0.0.1/webcam/?action=stream")
    choice(pg, "MJPEG adattivo").click(); P.settle(700)
    ok("[1440] ... and the adaptive one fills the panel", pg.locator(".desk-camera .camera-snaps.desk-camera__video").count() == 1 and pg.locator(".desk-camera .camera-snaps__img").count() == 2)
    bb, pb = pg.locator(".camera-snaps").bounding_box(), pg.locator(".desk-camera").bounding_box()
    ok("[1440] ... the same size as the panel", abs(bb["width"] - pb["width"]) <= 3 and abs(bb["height"] - pb["height"]) <= 3, (bb, pb))
    P.shot_vp(f"{out}/menu_camera_1440.png", 900)
    P.close()

    # ============================================================================================ addresses
    P = fresh(b)
    pg = P.pg
    open_menu(P); go(P, "network")
    P.shot_vp(f"{out}/menu_network_390.png")
    inputs = pg.locator(".set-field__input")
    ok("a new installation: the two addresses are empty (1.22: no one else's addresses), with an example", inputs.nth(0).input_value() == "" and inputs.nth(1).input_value() == "" and "192.168" in (inputs.nth(0).get_attribute("placeholder") or ""))
    ok("the line at the bottom says which one the camera uses now (none set: the address of this page)", "indirizzo di questa pagina: 127.0.0.1" in pg.locator(".set-status").first.inner_text(), pg.locator(".set-status").first.inner_text())
    type_into(inputs.nth(0), "192.168.1.17"); inputs.nth(0).press("Enter"); P.settle(400)
    type_into(inputs.nth(0), "999.1.1.1"); P.settle(1200)
    ok("not an address: the field turns red and says why, nothing is saved", pg.locator(".set-field__error").count() == 1 and "valido" in pg.locator(".set-field__error").inner_text() and settings_now(P)["network"]["localIp"] == "192.168.1.17" and wait_until(lambda: stored()["network"]["localIp"] == "192.168.1.17"), pg.locator(".set-field__error").all_inner_texts())
    pg.locator(".drawer__title").click(); P.settle(300)
    ok("... leaving it puts the last good one back", inputs.nth(0).input_value() == "192.168.1.17")
    type_into(inputs.nth(0), "192.168.1.5")
    ok("typing: nothing happens while the typing goes on (the camera would reload at every key)", settings_now(P)["network"]["localIp"] == "192.168.1.17")
    P.settle(1300)
    ok("... a moment after the last key it is taken and sent to the Raspberry", settings_now(P)["network"]["localIp"] == "192.168.1.5" and wait_until(lambda: stored()["network"]["localIp"] == "192.168.1.5"), stored()["network"])
    type_into(inputs.nth(0), "http://192.168.1.50/"); inputs.nth(0).press("Enter"); P.settle(400)
    ok("Enter takes it at once, and 'http://' and the slash are dropped", settings_now(P)["network"]["localIp"] == "192.168.1.50" and inputs.nth(0).input_value() == "192.168.1.50", (settings_now(P)["network"], inputs.nth(0).input_value()))
    type_into(inputs.nth(1), "10.9.8.7"); close_menu(P)
    ok("closing the menu straight after typing does not lose the value", wait_until(lambda: settings_now(P)["network"]["externalIp"] == "10.9.8.7" and stored()["network"]["externalIp"] == "10.9.8.7", 4), settings_now(P)["network"])
    ok("... the camera now uses it (the page is not on the home network)", pg.locator(".camera-frame iframe").get_attribute("src") == "http://10.9.8.7/webcam/webrtc", pg.locator(".camera-frame iframe").get_attribute("src"))
    open_menu(P); go(P, "network")
    choice(pg, "Sempre locale").click(); P.settle(300)
    ok("'Sempre locale': the camera uses the local address", pg.locator(".camera-frame iframe").get_attribute("src") == "http://192.168.1.50/webcam/webrtc")
    ok("... and the line says so", "locale 192.168.1.50" in pg.locator(".set-status").first.inner_text())
    choice(pg, "Sempre esterno").click(); P.settle(300)
    ok("'Sempre esterno': the external one", pg.locator(".camera-frame iframe").get_attribute("src") == "http://10.9.8.7/webcam/webrtc")
    ok("the choices carry the address they stand for", choice(pg, "Sempre locale").inner_text().count("192.168.1.50") == 1)
    P.shot_vp(f"{out}/menu_network_after_390.png")
    type_into(inputs.nth(1), "10.9.8.7:8080"); inputs.nth(1).press("Enter"); P.settle(300)
    ok("... and the camera goes to that port", pg.locator(".camera-frame iframe").get_attribute("src") == "http://10.9.8.7:8080/webcam/webrtc", pg.locator(".camera-frame iframe").get_attribute("src"))
    # which address for which page (the rule, tried on addresses the browser could be at)
    PICK_SRC = pick_host_fn()
    PICK = "([src, host, local, ext, route]) => { const pick = new Function(src + '; return pickCameraHost;')(); const r = pick({ network: { localIp: local, externalIp: ext, route } }, host); return r.side + ' ' + r.host; }"
    cases = [("192.168.1.17", "192.168.1.17", "172.25.10.20", "auto", "local 192.168.1.17"), ("172.25.10.20", "192.168.1.17", "172.25.10.20", "auto", "external 172.25.10.20"),
             ("192.168.77.5", "192.168.1.17", "172.25.10.20", "auto", "local 192.168.1.17"), ("172.25.9.9", "192.168.1.17", "172.25.10.20", "auto", "external 172.25.10.20"),
             ("10.0.0.5", "10.0.0.5", "172.25.10.20", "auto", "local 10.0.0.5"), ("10.0.3.9", "10.0.0.5", "172.25.10.20", "auto", "local 10.0.0.5"),
             ("klippeye.local", "klippeye.local", "172.25.10.20", "auto", "local klippeye.local"), ("klippeye.local", "192.168.1.17", "172.25.10.20", "auto", "external 172.25.10.20"),
             ("KLIPPEYE.LOCAL", "klippeye.local", "172.25.10.20", "auto", "local klippeye.local"), ("localhost", "192.168.1.17", "172.25.10.20", "auto", "external 172.25.10.20"),
             ("203.0.113.9", "192.168.1.17", "172.25.10.20", "auto", "external 172.25.10.20"), ("172.25.10.20", "192.168.1.17", "172.25.10.20", "local", "local 192.168.1.17"),
             ("192.168.1.17", "192.168.1.17", "172.25.10.20", "external", "external 172.25.10.20"), ("192.168.1.17", "192.168.1.17:8080", "172.25.10.20", "auto", "local 192.168.1.17:8080"),
             # 1.22: addresses not set -> the address of the page
             ("192.168.3.4", "", "", "auto", "same 192.168.3.4"), ("pi.local", "", "", "auto", "same pi.local"), ("10.1.1.1", "", "", "local", "local 10.1.1.1"),
             ("172.25.9.9", "192.168.1.17", "", "auto", "same 172.25.9.9"), ("192.168.1.17", "", "172.25.10.20", "auto", "external 172.25.10.20")]
    got = [pg.evaluate(PICK, [PICK_SRC] + list(c[:4])) for c in cases]
    bad = [(c, g) for c, g in zip(cases, got) if g != c[4]]
    ok("which address the camera is asked at, for %d addresses the browser could be at" % len(cases), not bad, bad)
    P.close()

    # ============================================================================================ Z-offset
    P = fresh(b, printing=True)
    pg = P.pg
    zcard = pg.locator(".oui-card:has(.oui-card-title:text-is('Z-offset'))").first
    chips = lambda: zcard.locator(".zoffset-steps .oui-chip").all_inner_texts()
    ok("the card offers the four default steps", chips() == ["0,01", "0,025", "0,05", "0,1"], chips())
    open_menu(P); go(P, "zoffset")
    P.shot_vp(f"{out}/menu_zoffset_390.png")
    slots = pg.locator(".set-grid .set-field__input")
    vals = lambda: [slots.nth(i).input_value() for i in range(4)]
    leave = lambda: (pg.locator(".drawer__title").click(), P.settle(400))
    steps_now = lambda: settings_now(P)["zOffset"]["steps"]
    ok("four fields with the current steps", vals() == ["0.01", "0.025", "0.05", "0.1"], vals())
    # (a field that is left puts the steps in order, so the changes are made from the last field to the first)
    type_into(slots.nth(3), ""); type_into(slots.nth(2), "1"); type_into(slots.nth(1), "0.2"); type_into(slots.nth(0), "0,02"); P.settle(1300)
    ok("the steps typed (a comma works as a decimal point, an empty field is dropped)", steps_now() == [0.02, 0.2, 1], steps_now())
    ok("... and the card behind shows exactly those", chips() == ["0,02", "0,2", "1"], chips())
    ws = zcard.locator(".zoffset-steps .oui-chip").evaluate_all("els => els.map(e => Math.round(e.getBoundingClientRect().width))")
    ok("... three chips share the width of the row", max(ws) - min(ws) <= 1 and sum(ws) > 200, ws)
    ok("... saved on the Raspberry", wait_until(lambda: stored()["zOffset"]["steps"] == [0.02, 0.2, 1]), stored()["zOffset"])
    leave()
    ok("the 'così appaiono nella card' preview shows them", pg.locator(".set-preview .oui-chip").all_inner_texts() == ["0,02", "0,2", "1"])
    BAD = "Ogni valore va da 0,001 a 1 mm."
    for text, problem in (("abc", BAD), ("0", BAD), ("2", BAD), ("0.0004", BAD), ("0.2", "Due valori sono uguali.")):
        type_into(slots.nth(0), text); P.settle(1100)
        ok("a wrong step (%r): says '%s' and nothing is saved" % (text, problem), pg.locator(".set-field__error").count() == 1 and pg.locator(".set-field__error").inner_text() == problem and steps_now() == [0.02, 0.2, 1], (pg.locator(".set-field__error").all_inner_texts(), steps_now()))
    leave()
    ok("leaving the field puts the saved step back and the message goes", vals() == ["0.02", "0.2", "1", ""] and pg.locator(".set-field__error").count() == 0, vals())
    type_into(slots.nth(0), "0.5"); leave()
    ok("typed out of order: they are put in order when the field is left", vals() == ["0.2", "0.5", "1", ""] and steps_now() == [0.2, 0.5, 1], (vals(), steps_now()))
    type_into(slots.nth(0), "0.123456"); leave()
    ok("a step with more than three decimals is rounded to three (the offset has three)", steps_now() == [0.123, 0.5, 1] and vals() == ["0.123", "0.5", "1", ""], (vals(), steps_now()))
    type_into(slots.nth(0), "0.2"); leave()
    close_menu(P)
    # end to end: the step chosen on the card is the one that is sent
    zcard.locator(".zoffset-steps .oui-chip:text-is('0,5')").click(); zcard.locator("button:has-text('Alza')").click(); P.settle(1700)
    sent = [g for g in mock.gcode() if g.startswith("SET_GCODE_OFFSET")]
    ok("a custom step is what the Alza button sends (0.5 mm)", sent == ["SET_GCODE_OFFSET Z_ADJUST=+0.5 MOVE=1"], sent)
    ok("... and the step chosen is remembered", "is-selected" in zcard.locator(".zoffset-steps .oui-chip:text-is('0,5')").get_attribute("class"))
    open_menu(P); go(P, "zoffset")
    type_into(slots.nth(1), ""); leave(); close_menu(P)
    ok("the step in use taken out of the list: the card goes back to the first one", chips() == ["0,2", "1"] and "is-selected" in zcard.locator(".zoffset-steps .oui-chip").first.get_attribute("class") and zcard.locator(".zoffset-steps .oui-chip.is-selected").count() == 1, chips())
    open_menu(P); go(P, "zoffset")
    ok("a non-default list offers 'Ripristina' ...", pg.locator("button:has-text('Ripristina 0,01')").count() == 1)
    pg.locator("button:has-text('Ripristina 0,01')").click(); P.settle(500)
    ok("... which puts 0.01, 0.025, 0.05, 0.1 back (in the fields too)", steps_now() == [0.01, 0.025, 0.05, 0.1] and vals() == ["0.01", "0.025", "0.05", "0.1"] and pg.locator("button:has-text('Ripristina 0,01')").count() == 0, (steps_now(), vals()))
    for _ in range(3): type_into(slots.nth(0), ""); leave()
    ok("fields emptied one by one: the steps get fewer", steps_now() == [0.1] and vals() == ["0.1", "", "", ""], (steps_now(), vals()))
    type_into(slots.nth(0), ""); P.settle(1100)
    ok("the last one emptied: 'Scrivi almeno un valore.' and the step stays", pg.locator(".set-field__error").inner_text() == "Scrivi almeno un valore." and steps_now() == [0.1])
    leave()
    ok("... leaving the field puts it back", vals() == ["0.1", "", "", ""] and pg.locator(".set-field__error").count() == 0)
    P.close()

    # ============================================================================================ notifications
    P = fresh(b, phase_correction={})
    pg = P.pg
    open_menu(P); go(P, "notifications")
    ok("1.180.0: with the phase correction plugin installed, its two notifications appear", pg.locator(".set-switch").count() == 9, pg.locator(".set-switch").count())
    P.close()
    P = fresh(b)
    pg = P.pg
    open_menu(P); go(P, "notifications")
    P.shot_vp(f"{out}/menu_notifications_390.png")
    rows = pg.locator(".set-switch")
    ok("seven notifications, with the exact texts of the notifications", rows.count() == 7 and [r.locator(".set-switch__detail").inner_text() for r in rows.all()] == [
        "Stampante in errore! Riavviala.", "Stampa completata!", "Stampa annullata!", "Stampante in pausa!", "Filamento esaurito: cambia la bobina!",
        "Difetti di stampa rilevati: controlla e metti in pausa la stampa!", "Difetti gravi rilevati: controlla e annulla la stampa"], [r.locator(".set-switch__detail").inner_text() for r in rows.all()])
    ok("all on at first", all(r.get_attribute("aria-checked") == "true" for r in rows.all()))
    ok("no sign of the service yet: the line says so and what to do", "non risulta ancora attivo" in pg.locator(".set-status").first.inner_text() and "klippeye status" in pg.locator(".set-status").first.inner_text(), pg.locator(".set-status").first.inner_text())
    switch(P, "Stampante in pausa").click(); switch(P, "IA: difetti gravi").click(); P.settle(300)
    ok("a switch moves at once", not checked(P, "Stampante in pausa") and not checked(P, "IA: difetti gravi") and checked(P, "Stampa completata"))
    ok("... and the Raspberry gets it", wait_until(lambda: stored()["notifications"]["paused"] is False and stored()["notifications"]["ai_cancel"] is False and stored()["notifications"]["complete"] is True), stored()["notifications"])
    back(P)
    ok("the list says how many are on", pg.locator('.set-entry[data-page="notifications"] .set-entry__meta').inner_text() == "5 su 7 attive")
    go(P, "notifications")
    ok("language of the notifications: this device's (Italiano) at first, and the Raspberry has it", choice(pg, "Italiano").get_attribute("aria-checked") == "true" and stored()["language"] == "it", stored().get("language"))
    choice(pg, "English").click(); P.settle(300)
    ok("English: the list shows the texts the phones will get, the page stays Italian", pg.locator(".set-switch__detail").first.inner_text() == "Printer error! Restart it." and pg.locator(".set-switch__title").first.inner_text() == "Stampante in errore", pg.locator(".set-switch__detail").first.inner_text())
    ok("... and the Raspberry gets it", wait_until(lambda: stored()["language"] == "en"), stored().get("language"))
    P.goto("home", 1400)
    db_write("notifier", {"version": "1.1", "seen": int(time.time()) - 10})
    open_menu(P); go(P, "notifications")
    ok("the service is there: version and 'poco fa'", wait_until(lambda: "Servizio delle notifiche attivo" in pg.locator(".set-status").first.inner_text()) and "versione 1.1" in pg.locator(".set-status").first.inner_text() and "poco fa" in pg.locator(".set-status").first.inner_text(), pg.locator(".set-status").first.inner_text())
    ok("... in green", "set-status--ok" in pg.locator(".set-status").first.get_attribute("class"))
    close_menu(P)
    db_write("notifier", {"version": "1.1", "seen": int(time.time()) - 1500})
    open_menu(P); go(P, "notifications")
    ok("not seen for 25 minutes: 'non risponde da 25 min fa' in amber, with the command that checks", wait_until(lambda: "non risponde" in pg.locator(".set-status").first.inner_text()) and "25 min" in pg.locator(".set-status").first.inner_text() and "klippeye status" in pg.locator(".set-status").first.inner_text() and "set-status--warn" in pg.locator(".set-status").first.get_attribute("class"), pg.locator(".set-status").first.inner_text())
    P.close()

    # ============================================================================================ AI monitor
    P = fresh(b)
    pg = P.pg
    open_menu(P); go(P, "ai")
    P.shot_vp(f"{out}/menu_ai_390.png")
    chosen = lambda title: choice(pg, title).get_attribute("aria-checked") == "true"
    chips = lambda label: pg.locator('.set-chips[aria-label="%s"]' % label)
    selected = lambda label: chips(label).locator(".oui-chip.is-selected").inner_text()
    backend_got = lambda key: [e[key] for e in json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())["brain_cfg_log"] if key in e][-1:]
    ok("1.207.0: at first the Raspberry watches the print, and a problem is only told", chosen("Il Raspberry") and chosen("Solo una notifica"))
    ok("1 verdict, the automatic confidence (the backend's one threshold), both defects count at first", selected("Controlli di fila") == "1 controllo" and wait_until(lambda: selected("Fiducia minima dell'IA") == "Automatico") and all(checked(P, t) for t in ("Spaghetti", "Pezzo staccato dal piatto")))
    ok("the service not being there is said (it does the work)", "non risulta ancora attivo" in pg.locator('[data-service="missing"]').inner_text())  # 1.162.0: the line sits with the automatic actions
    choice(pg, "Pausa automatica").click(); P.settle(200)
    ok("automatic pause: on at once, no question asked", chosen("Pausa automatica") and pg.locator(".confirm-overlay").count() == 0 and wait_until(lambda: stored()["ai"]["autoPause"] is True and stored()["ai"]["autoCancel"] is False), stored()["ai"])
    choice(pg, "Pausa e annullamento automatici").click(); pg.wait_for_selector(".confirm-overlay"); P.settle(400)
    ok("automatic cancel: asks first, with the warning", "Annullare le stampe da solo?" in pg.locator(".confirm-card").inner_text() and "non si recupera" in pg.locator(".confirm-card").inner_text())
    cx_, cy_ = pg.locator(".confirm-card").bounding_box()["x"] + 40, pg.locator(".confirm-card").bounding_box()["y"] + 40
    ok("... the question lies above the menu", pg.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('.confirm-card')", [cx_, cy_]))
    P.shot_vp(f"{out}/menu_ai_confirm_390.png")
    pg.locator(".confirm-card button:has-text('Annulla')").click(); P.settle(400)
    ok("'Annulla': the pause stays, nothing saved", chosen("Pausa automatica") and stored()["ai"]["autoCancel"] is False)
    choice(pg, "Pausa e annullamento automatici").click(); pg.wait_for_selector(".confirm-overlay"); pg.locator(".confirm-card button:has-text('Attiva')").click(); P.settle(500)
    ok("'Attiva': on, and sent to the Raspberry", chosen("Pausa e annullamento automatici") and wait_until(lambda: stored()["ai"]["autoCancel"] is True and stored()["ai"]["autoPause"] is True), stored()["ai"])
    choice(pg, "Solo una notifica").click(); P.settle(300)
    ok("back to a notification only: no question", chosen("Solo una notifica") and pg.locator(".confirm-overlay").count() == 0 and wait_until(lambda: stored()["ai"]["autoCancel"] is False and stored()["ai"]["autoPause"] is False), stored()["ai"])
    choice(pg, "Pausa automatica").click()
    chips("Controlli di fila").locator(".oui-chip", has_text="2 di fila").click(); chips("Fiducia minima dell'IA").locator(".oui-chip", has_text="90%").click(); switch(P, "Pezzo staccato dal piatto").click(); P.settle(1500)
    ok("verdicts in a row, defects: each one is a choice that is kept (shared settings)", wait_until(lambda: stored()["ai"]["confirmations"] == 2 and stored()["ai"]["defects"] == {"spaghetti": True, "empty_bed": False}), stored()["ai"])
    ok("1.19: the ONE confidence threshold is the backend's (ai_min_confidence), with a warning when it is far over the measured one", wait_until(lambda: backend_got("ai_min_confidence") == [90], 4)
       and "può passare inosservata" in pg.locator(".fn-confidence").inner_text(), pg.locator(".drawer__body").inner_text()[:600])
    ok("... and the chips show the choice", selected("Controlli di fila") == "2 di fila" and selected("Fiducia minima dell'IA") == "90%")
    choice(pg, "L'IA online").click(); P.settle(300)
    ok("1.207.0: the online AI watches: how often it looks, how long the free plan lasts, no checks in a row", wait_until(lambda: backend_got("ai_watch") == [True], 4) and selected("Ogni quanto guarda l'IA online") == "1 min"
       and pg.locator("[data-free-hours]").get_attribute("data-free-hours") == "2" and chips("Controlli di fila").count() == 0 and "serve solo mentre nessun servizio può rispondere" in pg.locator("[data-watch-rest]").inner_text(), pg.locator(".drawer__body").inner_text()[:900])
    chips("Ogni quanto guarda l'IA online").locator(".oui-chip", has_text="5 min").click()
    ok("... every five minutes: five times as long", wait_until(lambda: backend_got("ai_every") == [300] and pg.locator("[data-free-hours]").get_attribute("data-free-hours") == "8", 4), pg.locator("[data-watch-every]").inner_text())
    back(P)
    ok("the list shows what happens on a problem", pg.locator('.set-entry[data-page="ai"] .set-entry__meta').inner_text() == "Se vede un problema: pausa automatica", pg.locator('.set-entry[data-page="ai"] .set-entry__meta').inner_text())
    close_menu(P)
    db_write("notifier", {"version": "1.1", "seen": int(time.time()) - 5, "lastAction": {"kind": "pause", "ok": True, "at": int(time.time()) - 60}})
    open_menu(P); go(P, "ai")
    ok("the last automatic action of the service is reported", wait_until(lambda: "Ultima azione automatica: stampa messa in pausa" in pg.locator(".drawer__body").inner_text()), pg.locator(".drawer__body").inner_text()[:400])
    P.close()

    # ============================================================================================ restore
    P = fresh(b)
    pg = P.pg
    open_menu(P); go(P, "notifications"); switch(P, "Stampa completata").click(); back(P); go(P, "camera"); choice(pg, "MJPEG").click(); back(P); back(P); P.settle(300)
    pg.locator('button:has-text("Ripristina i valori iniziali")').click(); pg.wait_for_selector(".confirm-overlay"); pg.locator(".confirm-card button:has-text('Annulla')").click(); P.settle(400)
    ok("restore: 'Annulla' changes nothing", settings_now(P)["camera"]["method"] == "mjpeg" and settings_now(P)["notifications"]["complete"] is False)
    pg.locator('button:has-text("Ripristina i valori iniziali")').click(); pg.wait_for_selector(".confirm-overlay"); pg.locator(".confirm-card button:has-text('Ripristina')").click(); P.settle(600)
    ok("restore: everything is back to the start, here and on the Raspberry", settings_now(P) == DEFAULTS and wait_until(lambda: {k: v for k, v in stored().items() if k != "_t"} == DEFAULTS), (settings_now(P), stored()))
    ok("... the camera too", pg.locator(".camera-frame iframe").get_attribute("src") == pg.evaluate("location.origin") + "/webcam/webrtc")
    P.close()

    # ============================================================================================ the Android app (addresses)
    WV = "Mozilla/5.0 (Linux; Android 13; Pixel 7 Build/TQ3A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0 Mobile Safari/537.36"

    def app_init(version, refuse=""):
        """What the app is to the page: its user agent, and the bridge (here it only records what it is told)."""
        agent = "Object.defineProperty(navigator,'userAgent',{get:()=>%s});" % json.dumps(WV + (" KlippEyeApp/%d" % version))
        bridge = ("window.__app = { calls: [], pair: { local: '192.168.1.17', external: '172.25.10.20' } };"
                  "window.KlippEyeApp = { saveUrl() {}, setAddresses(l, e) { window.__app.calls.push([l, e]); const refuse = %s; if (refuse) return refuse; window.__app.pair = { local: l, external: e }; return 'ok'; },"
                  " getAddresses() { return JSON.stringify(window.__app.pair); } };") % json.dumps(refuse)
        return agent + bridge

    calls = lambda P: P.pg.evaluate("() => window.__app ? window.__app.calls : null")
    app_note = lambda P: P.pg.locator(".drawer__body .set-group__note, .drawer__body .set-status").last.inner_text()

    P = fresh(b)
    open_menu(P); go(P, "network")
    ok("browser: the note says the app takes these addresses", "si collega a questi stessi indirizzi" in app_note(P) and "set-group__note--warn" not in P.pg.locator(".drawer__body .set-group__note").last.get_attribute("class"), app_note(P))
    ok("browser: there is no bridge to talk to and no klippeyeSetAddresses", P.pg.evaluate("() => typeof window.KlippEyeApp + ' ' + typeof window.klippeyeSetAddresses") == "undefined undefined")
    P.close()

    P = fresh(b, init=app_init(4))
    pg = P.pg
    ok("an app that takes the addresses, first start (nothing stored yet, 1.22: no addresses set): the app is told the address it reached the dashboard at", wait_until(lambda: calls(P) == [["127.0.0.1", "127.0.0.1"]]), calls(P))
    open_menu(P); go(P, "network")
    ok("... and the menu says the app will use them (green)", wait_until(lambda: "userà questi indirizzi" in app_note(P)) and "set-status--ok" in pg.locator(".drawer__body .set-status").last.get_attribute("class"), app_note(P))
    inputs = pg.locator(".set-field__input")
    type_into(inputs.nth(0), "192.168.1.50"); inputs.nth(0).press("Enter"); P.settle(400)
    ok("a new local address in the menu: the app has it at once (also as the external one, until that is set)", calls(P)[-1] == ["192.168.1.50", "192.168.1.50"] and len(calls(P)) == 2, calls(P))
    ok("... and the menu still says it will use them", "userà questi indirizzi" in app_note(P), app_note(P))
    type_into(inputs.nth(1), "http://10.9.8.7:8080/"); inputs.nth(1).press("Enter"); P.settle(400)
    ok("an address typed with http:// and a port: the app gets the plain address", calls(P)[-1] == ["192.168.1.50", "10.9.8.7"], calls(P))
    type_into(inputs.nth(1), "999.9.9.9"); P.settle(1300)
    ok("a wrong address is not sent to the app", len(calls(P)) == 3, calls(P))
    inputs.nth(1).press("Enter"); P.settle(300)
    back(P); go(P, "camera"); choice(pg, "MJPEG").click(); P.settle(300)
    ok("a setting that is not an address changed: the app is not told again", len(calls(P)) == 3, calls(P))
    ok("the addresses reached the Raspberry too (one document for everybody; the dashboard keeps the port, for a camera on another one)", wait_until(lambda: stored()["network"]["localIp"] == "192.168.1.50" and stored()["network"]["externalIp"] == "10.9.8.7:8080"), stored()["network"])
    P.close()

    P = fresh(b, init=app_init(4, refuse="L'IP esterno deve essere di una rete privata (ZeroTier, VPN)"))
    pg = P.pg
    wait_until(lambda: calls(P))
    open_menu(P); go(P, "network")
    type_into(pg.locator(".set-field__input").nth(1), "8.8.8.8"); pg.locator(".set-field__input").nth(1).press("Enter"); P.settle(400)
    ok("an address the app refuses (not a private network): the menu says so, in amber", "non ha accettato" in app_note(P) and "set-group__note--warn" in pg.locator(".drawer__body .set-group__note").last.get_attribute("class"), app_note(P))
    ok("... while the dashboard itself keeps the address (the camera may well be there)", settings_now(P)["network"]["externalIp"] == "8.8.8.8")
    P.close()

    # the page of a device that has not asked the Raspberry yet must not tell the app the defaults
    P = fresh(b, init=app_init(4), db_mode="down")
    wait_until(lambda: False, 1.5)
    ok("the Raspberry does not answer and nothing is stored here: the app is told nothing (its own addresses stay)", calls(P) == [], calls(P))
    open_menu(P); go(P, "network")
    ok("... the menu waits instead of claiming anything", "riceve appena sono noti" in app_note(P), app_note(P))
    pg = P.pg
    type_into(pg.locator(".set-field__input").nth(0), "192.168.1.60"); pg.locator(".set-field__input").nth(0).press("Enter"); P.settle(400)
    ok("... once the person changes an address the app gets the pair", calls(P) == [["192.168.1.60", "192.168.1.60"]], calls(P))
    P.close()

    mock.reset()
    other = json.loads(json.dumps(DEFAULTS)); other["network"] = {"localIp": "192.168.1.60", "externalIp": "172.25.9.9", "route": "auto"}; other["camera"]["method"] = "mjpeg"; other["_t"] = NOW_MS() - 1000
    db_write("settings", other)
    P = fresh(b, reset=False, init=app_init(4))
    ok("a device that opens with the Raspberry's settings: the app gets THOSE addresses and never the defaults", wait_until(lambda: calls(P) == [["192.168.1.60", "172.25.9.9"]]), calls(P))
    P.close()

    # the app's own "Indirizzi" window (shown when it cannot connect) tells the page through klippeyeSetAddresses
    mock.reset()
    other2 = json.loads(json.dumps(DEFAULTS)); other2["camera"]["method"] = "mjpeg"; other2["zOffset"]["steps"] = [0.02, 0.2]; other2["_t"] = NOW_MS() - 1000
    db_write("settings", other2)
    P = fresh(b, reset=False, init=app_init(4))
    ok("klippeyeSetAddresses exists in the app", P.pg.evaluate("() => typeof window.klippeyeSetAddresses") == "function")
    P.pg.evaluate("() => window.klippeyeSetAddresses('10.0.0.9', '172.25.1.1')"); P.settle(300)
    ok("... it sets both addresses here", settings_now(P)["network"]["localIp"] == "10.0.0.9" and settings_now(P)["network"]["externalIp"] == "172.25.1.1", settings_now(P)["network"])
    ok("... on the Raspberry too, with all the OTHER settings as they were (not the defaults of a page that had not asked)", wait_until(lambda: stored()["network"]["localIp"] == "10.0.0.9" and stored()["camera"]["method"] == "mjpeg" and stored()["zOffset"]["steps"] == [0.02, 0.2]), stored())
    ok("... and the app ends with the new pair (not with the Raspberry's old one)", calls(P)[-1] == ["10.0.0.9", "172.25.1.1"] and P.pg.evaluate("() => window.__app.pair.local") == "10.0.0.9", calls(P))
    P.pg.evaluate("() => window.klippeyeSetAddresses('999.1.1.1', '172.25.1.1')"); P.settle(300)
    P.pg.evaluate("() => window.klippeyeSetAddresses('', null)"); P.settle(300)
    ok("wrong addresses given to klippeyeSetAddresses change nothing", settings_now(P)["network"]["localIp"] == "10.0.0.9" and stored()["network"]["localIp"] == "10.0.0.9")
    P.close()

    # ============================================================================================ looks: narrow and wide screens, every page
    for w, h in ((390, 844), (360, 740), (320, 640), (1440, 900)):
        P = fresh(b, w, h, printing=True)
        pg = P.pg
        open_menu(P)
        bad = []
        for name in ("home", "camera", "network", "zoffset", "notifications", "ai", "detector", "software"):
            if name != "home": go(P, name)
            if name == "camera":
                choice(pg, "MJPEG adattivo").click(); P.settle(300)
            ov = overflow(P)
            small = pg.evaluate("""() => Array.from(document.querySelectorAll('.drawer button, .drawer input')).filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.height < 34 || r.width < 34) && !e.matches('.oui-btn--sm'); }).map(e => (e.getAttribute('aria-label') || e.textContent || e.className).slice(0, 30))""")
            clipped = pg.evaluate("""() => Array.from(document.querySelectorAll('.drawer .set-switch__title, .drawer .set-switch__detail, .drawer .oui-row__name, .drawer .oui-row__meta, .drawer .set-group__note, .drawer .set-field__label')).filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent.slice(0, 30))""")
            if ov["page"] > 0 or ov["body"] > 0 or small or clipped: bad.append((name, ov, small, clipped))
            P.shot_vp(f"{out}/menu_{name}_{w}.png", h)
            if name != "home": back(P)
        ok("[%d] every page of the menu: no sideways overflow, buttons big enough to touch, no clipped text" % w, not bad, bad)
        box = pg.locator(".drawer").bounding_box()
        if w >= 1100:  # 1.65: on a computer one panel in the middle of the screen
            ok("[%d] the menu is a panel in the middle, inside the screen" % w, box["x"] > 0 and box["y"] > 0 and abs(box["x"] * 2 + box["width"] - w) <= 2 and box["y"] + box["height"] <= h and box["width"] > 700, box)
        else:
            ok("[%d] the menu fits the screen" % w, box["x"] == 10 and box["width"] <= min(420, w - 40) + 0.5 and box["y"] == 10 and box["y"] + box["height"] <= h - 10 + 1, box)
        close_menu(P)
        hdr = pg.evaluate("() => { const r = document.querySelector('.app-header__actions').getBoundingClientRect(); const m = document.querySelector('.header-btn--menu').getBoundingClientRect(); return { right: r.right, vw: innerWidth, menu: [m.left, m.right], page: document.documentElement.scrollWidth - document.documentElement.clientWidth }; }")
        ok("[%d] the top bar still fits with the new button" % w, hdr["right"] <= w and hdr["page"] <= 0 and hdr["menu"][0] >= 0, hdr)
        ok("[%d] no errors in the page" % w, not [e for e in P.errors if "pageerror" in e], P.errors[:3])
        P.close()

    # ============================================================================================ language
    P = fresh(b)
    pg = P.pg
    open_menu(P)
    meta = lambda: pg.locator('.set-entry[data-page="language"] .set-entry__meta').inner_text()
    ok("language: an Italian device gets the Italian page, and the list says it follows the device", pg.evaluate("() => document.documentElement.lang") == "it" and meta() == "Automatica (Italiano)", meta())
    go(P, "language")
    titles = pg.locator(".set-choice .set-switch__title").all_inner_texts()
    ok("... fifteen choices: automatic (selected), English and the 13 languages", titles == ["Automatico", "English", "Italiano", "Español", "Deutsch", "Français", "Português (Brasil)", "Polski", "简体中文", "Русский", "Українська", "Nederlands", "Čeština", "日本語", "Türkçe"] and choice(pg, "Automatico").get_attribute("aria-checked") == "true", titles)
    ok("... the automatic one names the device's language", "Italiano" in choice(pg, "Automatico").inner_text())
    choice(pg, "English").click(); pg.wait_for_load_state("load"); P.settle(1500)
    ok("choosing English reloads the page in English", pg.evaluate("() => document.documentElement.lang") == "en" and pg.locator('.app-header button[aria-label="Settings"]').count() == 1)
    ok("... the choice stays on this device only (the notifications' language, shared, does not change)", pg.evaluate("() => localStorage.getItem('ke_lang')") == "en" and (settings_now(P) or {}).get("language") == "it", (pg.evaluate("() => localStorage.getItem('ke_lang')"), (settings_now(P) or {}).get("language")))
    pg.click('button[aria-label="Settings"]'); pg.wait_for_selector(".drawer"); P.settle(450)
    titles = pg.locator(".set-entry .oui-row__name").all_inner_texts()
    ok("... the menu is in English", titles == ["Guided set-up", "Your printers", "Printer functions", "Macros", "Motion and Z-offset", "Materials", "Camera", "AI monitor", "Notifications", "Appearance", "Language", "Addresses", "Access", "Home Assistant / MQTT", "Updates"] and meta() == "English", (titles, meta()))
    go(P, "language"); choice(pg, "Automatic").click(); pg.wait_for_load_state("load"); P.settle(1500)
    ok("back to automatic: Italian again, and nothing kept", pg.evaluate("() => document.documentElement.lang") == "it" and pg.evaluate("() => localStorage.getItem('ke_lang')") is None)
    open_menu(P); go(P, "language"); choice(pg, "Español").click(); pg.wait_for_load_state("load"); P.settle(1500)
    ok("1.86: choosing Español reloads the page in Spanish", pg.evaluate("() => document.documentElement.lang") == "es" and pg.locator('.app-header button[aria-label="Ajustes"]').count() == 1)
    pg.click('button[aria-label="Ajustes"]'); pg.wait_for_selector(".drawer"); P.settle(450)
    ok("... the menu is in Spanish", "Configuración guiada" in pg.locator(".drawer").inner_text() and meta() == "Español", meta())
    go(P, "language"); choice(pg, "Automático").click(); pg.wait_for_load_state("load"); P.settle(1500)
    ok("... and back to automatic: Italian", pg.evaluate("() => document.documentElement.lang") == "it")
    ok("no errors in the page", not P.errors, P.errors[:3])
    P.close()

    P = fresh(b, locale="en-US")
    pg = P.pg
    words = pg.evaluate("() => document.body.innerText")
    italian = [w for w in (" della ", " degli ", "Stampante", "Ventol", "Temperatura", "Impostazioni", " non ", "Caricamento") if w in words]
    ok("an English device gets the English page, with no Italian text on it", pg.evaluate("() => document.documentElement.lang") == "en" and not italian, italian)
    for tab in ("controllo", "files", "config", "sistema"):
        P.goto(tab, 900)
        words = pg.evaluate("() => document.body.innerText")
        italian = [w for w in (" della ", " degli ", "Stampante", "Ventol", "Temperatura", "Impostazioni", " non ", "Caricamento", " il ", " di ") if w in words]
        ok("... the %s page too" % tab, not italian, (italian, [l for l in words.splitlines() if any(w.strip() in l for w in italian)][:6]))
    ok("no errors in the page", not P.errors, P.errors[:3])
    P.close()

    # ============================================================================================ 1.184.0: speeds with the least vibration
    SPEEDS = [{"message": m, "time": 1700000100 + i, "type": "response"} for i, m in enumerate(["Lowest vibrations speeds (2 ranges sorted from best to worse):", "1: 92.0 to 118.0 mm/s", "2: 40.0 to 55.5 mm/s"])]
    P = fresh(b, wait=1000)
    open_menu(P); go(P, "motion")
    ok("1.184.0: without Shake&Tune the section is absent", P.pg.locator("[data-speeds-make]").count() == 0 and "least vibration" not in P.pg.locator(".drawer").inner_text())
    P.close()
    P = fresh(b, wait=1000, shaketune=True)
    open_menu(P); go(P, "motion")
    ok("1.184.0: Shake&Tune without a profile: only the button, no ranges", P.pg.locator("[data-speeds-make]").count() == 1 and P.pg.locator("[data-speeds]").count() == 0)
    P.close()
    P = fresh(b, wait=1000, shaketune=True, console_extra=SPEEDS, tune_pngs={"vibrations": ["vibrations_profile_20261207_101500.png"]})
    open_menu(P); go(P, "motion")
    ok("1.184.0: the ranges show, best first, with the graph", wait_until(lambda: P.pg.locator("[data-speeds] .oui-list__row").count() == 2) and P.pg.locator("[data-speeds] .oui-list__row").first.inner_text() == "92–118 mm/s" and P.pg.locator("[data-speeds-graph]").count() == 1, P.pg.locator(".drawer").inner_text())
    tops = P.pg.evaluate("() => ['SIZE', 'Z_HEIGHT'].map((k) => document.querySelector('[data-speeds-field=' + k + ']').getBoundingClientRect().top)")
    ok("1.187.1: two fields of a row line up whatever their labels take", abs(tops[0] - tops[1]) <= 1, tops)
    type_into(P.pg.locator('[data-speeds-field="MAX_SPEED"]'), "200")
    P.pg.locator("[data-speeds-make]").click()
    wait_until(lambda: P.pg.locator(".confirm-card").count() == 1)
    ok("1.184.0: the button asks first and sends nothing yet", P.pg.locator(".confirm-card").count() == 1 and mock.gcode() == [], mock.gcode())
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.184.0: «Make a new profile» sends the command with only the filled field", wait_until(lambda: mock.gcode() == ["CREATE_VIBRATIONS_PROFILE MAX_SPEED=200"]), mock.gcode())
    ok("1.184.0: ... and the result is looked for (the wait is kept)", "ke_shaper_wait" in P.pg.evaluate("() => Object.keys(localStorage).join()"))
    mock.set(level_busy_until=time.time() + 3600)
    P.pg.locator("[data-speeds-make]").click()
    ok("1.184.1: ... a second tap while Klipper runs a command is refused with the reason, asking nothing", wait_until(lambda: P.pg.locator(".toast").filter(has_text="in corso una misura").count() > 0) and P.pg.locator(".confirm-card").count() == 0, mock.gcode())
    mock.set(level_busy_until=0.0)
    ok("no errors in the page", not P.errors, P.errors[:3])
    P.close()
    P = fresh(b, wait=1000, shaketune=True, homed="")
    open_menu(P); go(P, "motion")
    wait_until(lambda: not P.pg.locator("[data-speeds-make]").is_disabled())
    P.pg.locator("[data-speeds-make]").click(); wait_until(lambda: P.pg.locator(".confirm-card").count() == 1)
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.184.0: not homed: G28 goes first", wait_until(lambda: mock.gcode() == ["G28\nCREATE_VIBRATIONS_PROFILE"]), mock.gcode())
    P.close()
    P = fresh(b, wait=1000, shaketune=True, printing=True)
    open_menu(P); go(P, "motion")
    ok("1.184.0: during a print the button is off, with the reason", wait_until(lambda: P.pg.locator("[data-speeds-make]").count() == 1 and P.pg.locator("[data-speeds-make]").is_disabled()) and "durante una stampa" in P.pg.locator(".drawer").inner_text())
    P.close()

    # ============================================================================================ nothing else is touched
    P = fresh(b)
    pg = P.pg
    P.reqs.clear()
    open_menu(P)
    for name in ("camera", "network", "zoffset", "notifications", "ai", "detector", "software"):
        go(P, name); back(P)
    close_menu(P); P.settle(800)
    other = [r for r in P.reqs if r["m"] != "GET" and "/server/database/item" not in r["u"]]
    ok("looking at every page of the menu sends nothing to the printer (no G-code, no commands)", not other and mock.gcode() == [], (other, mock.gcode()))
    ok("... and reads only the settings, the service's key, the notification channels and the update channel", all("/server/database/item" in r["u"] or r["u"].split("?")[0].startswith(POLL_PATHS + ("/api/update/channel", "/api/ai/config", "/api/ai/models", "/api/local_model", "/api/notifications/channels", "/server/webcams/list", "/server/info")) or r["u"].startswith("EXT") for r in P.reqs if r["m"] == "GET"), [r["u"] for r in P.reqs if r["m"] == "GET" and "/server/database/item" not in r["u"] and not r["u"].split("?")[0].startswith(POLL_PATHS)][:5])
    ok("no errors in the page", not P.errors, P.errors[:3])
    P.close()
    # ============================================================================================ 1.201.13: materials
    P = fresh(b)
    open_menu(P); go(P, "materials")
    row = P.pg.locator('.material-row[data-material="0"]')
    row.locator('[data-material-field="name"]').fill("Mine")
    P.pg.wait_for_timeout(1500); P.take_reqs()
    P.pg.keyboard.press("Escape")
    ok("1.201.13: a material typed, then Escape: saved", wait_until(lambda: (stored() or {}).get("materials", [{}])[0].get("name") == "Mine"), (stored() or {}).get("materials", [{}])[0])
    P.pg.wait_for_timeout(1500)
    writes = [r for r in P.take_reqs() if r["m"] == "POST" and "Mine" in str(r["b"])]
    ok("... with one write to Moonraker", len(writes) == 1, len(writes))
    P.close()
    P = fresh(b)
    open_menu(P); go(P, "materials")
    row = P.pg.locator('.material-row[data-material="0"]')
    row.locator('[data-material-field="name"]').fill("Renamed")
    row.locator('[data-material-field="hotend"]').click()
    P.settle(600)
    ok("1.201.13: rename a material, tap its temperature: the field keeps the focus", P.pg.evaluate("() => document.activeElement.getAttribute('data-material-field')") == "hotend", P.pg.evaluate("() => document.activeElement.outerHTML.slice(0, 120)"))
    row.locator('[data-material-field="hotend"]').fill("210,5")
    row.locator('[data-material-field="bed"]').click()
    ok("1.201.13: «210,5» in a material is 210.5", wait_until(lambda: (stored() or {}).get("materials", [{}])[0].get("hotend") == 210.5), (stored() or {}).get("materials", [{}])[0])
    P.settle(500)
    ok("1.201.13: ... shown with a comma, and the box asks for a keyboard that has one", row.locator('[data-material-field="hotend"]').input_value() == "210,5" and row.locator('[data-material-field="hotend"]').get_attribute("inputmode") == "decimal" and row.locator('[data-material-field="bed"]').get_attribute("inputmode") == "decimal", row.locator('[data-material-field="hotend"]').input_value())
    mock.set(ext_target=0)
    close_menu(P)
    wait_until(lambda: "/ 0°" in P.pg.locator('.heater-tile').first.inner_text())
    P.pg.locator('.heater-tile').first.click()
    P.pg.wait_for_selector(".temp-preset")
    chip = P.pg.locator(".temp-preset").first.inner_text()
    ok("1.201.13: ... and in the temperature window", "210,5°" in chip, chip)
    close = P.pg.locator(".modal-input")
    ok("1.201.13: ... whose number box, with the heater off, holds it", close.input_value() == "210.5" and close.get_attribute("inputmode") == "decimal", (close.input_value(), close.get_attribute("inputmode")))
    close.press("Enter")
    ok("1.201.13: ... and it is sent as typed", wait_until(lambda: "M104 T0 S210.5" in mock.gcode()), mock.gcode()[-3:])
    mock.set(ext_target=0)
    wait_until(lambda: "/ 0°" in P.pg.locator('.heater-tile').first.inner_text())
    P.settle(600)
    P.pg.locator('.heater-tile').first.click()
    P.pg.wait_for_selector(".modal-input")
    ok("1.201.13: ... and remembered as sent", P.pg.locator(".modal-input").input_value() == "210.5", P.pg.locator(".modal-input").input_value())
    P.close()

    # ====================================================================================== 1.201.14: the MQTT line of the menu
    line = lambda pg: pg.locator('.set-entry[data-page="homeauto"] .set-entry__meta').inner_text()
    for mqtt, want in ((dict(enabled=False), "Spenta"), (dict(enabled=True, host="broker", running={"connected": True}), "Connesso"), (dict(enabled=True, host="broker", running={"connected": False, "error": "refused"}), "Scollegato")):
        P = fresh(b, mqtt=mqtt)
        pg = P.pg
        open_menu(P)
        before = line(pg)
        go(P, "homeauto"); wait_until(lambda: pg.locator("[data-mqtt-status]").count() == 1); back_if(P); P.settle(600)
        ok("1.201.14: «Home Assistant / MQTT» in the menu says its own state (%s)" % want, before == "" and wait_until(lambda: line(pg) == want), (before, line(pg)))
        P.close()

    # 1.201.14: a state already known is asked once more when the menu opens
    P = fresh(b, mqtt=dict(enabled=True, host="broker", running={"connected": True}))
    pg = P.pg
    open_menu(P); go(P, "homeauto"); wait_until(lambda: pg.locator("[data-mqtt-status]").count() == 1); back_if(P); P.settle(600)
    pg.keyboard.press("Escape"); P.settle(600)
    mock.set(mqtt=dict(enabled=True, host="broker", running={"connected": False, "error": "refused"}))
    P.take_reqs(); open_menu(P)
    ok("1.201.14: the broker dropped: the menu, opened again, says «Scollegato»", wait_until(lambda: line(pg) == "Scollegato"), line(pg))
    P.settle(1000)
    asked = [r["u"] for r in P.take_reqs() if r["u"].startswith("/api/mqtt")]
    ok("... with one request", len(asked) == 1, asked)
    P.close()

    b.close()

print("FAILS:", FAILS if FAILS else "none")
sys.exit(1 if FAILS else 0)
