"""The block «Android app» of the Updates page: what the backend offers (/api/app/version), what the app says about itself
(window.KlippEyeApp.appInfo), the update through the app (updateApp -> window.klippeyeAppUpdate events), an older app, a browser.
The Android app is played by a small fake bridge injected before the page starts.
Usage: app_test.py <html> <outdir> <port>"""
import sys, os, json, time, urllib.request
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
SHA = "ab" * 32
OFFER = {"available": True, "version": "1.0.1", "code": 10001, "size": 8650000, "sha256": SHA, "built": "2026-10-22T21:15:07Z", "url": "/app/KlippEye.apk"}


def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:700]) if (extra != "" and not cond) else ""), flush=True)


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())


CUR = [None]


def ws_refuses(ws):
    def on_message(msg):
        try: data = json.loads(msg)
        except Exception: return
        if isinstance(data, dict) and "id" in data:
            ws.send(json.dumps({"jsonrpc": "2.0", "id": data["id"], "error": {"code": -32601, "message": "Method not found"}}))
    ws.on_message(on_message)


def wait_until(fn, timeout=4.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn(): return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    try: return bool(fn())
    except Exception: return False


def bridge(level=5, version="1.0.0", code=10000, can_install=True, save=True, update_raises=False, info_raw=None):
    """The script that makes the page believe it runs inside the app (user agent marker + window.KlippEyeApp)."""
    info = info_raw if info_raw is not None else json.dumps(json.dumps({"version": version, "code": code, "canInstall": can_install}))
    members = []
    if level >= 5:
        members.append("appInfo: () => %s" % info)
        members.append("updateApp: (p, v, s, z) => { window.__bridge.updates.push([p, v, s, z]); %s }" % ("throw new Error('no');" if update_raises else ""))
    if save and level >= 3:
        members.append("saveUrl: (u, n) => { window.__bridge.saves.push([u, n]); }")
    return """(() => {
      const ua = navigator.userAgent + ' KlippEyeApp/%d';
      Object.defineProperty(navigator, 'userAgent', { get: () => ua });
      window.__bridge = { updates: [], saves: [] };
      window.KlippEyeApp = { %s };
    })();""" % (level, ", ".join(members))


def fresh(b, w=390, h=844, wait=1400, app=None, script=None, **st):
    mock.reset()
    mock.set(services={"klipper": ["active", "running"], "moonraker": ["active", "running"], "klippeye": ["active", "running"], "klippeye-notifier": ["active", "running"]},
             **({"app_apk": app} if app is not None else {}), **st)
    P = Page(b, mock, w, h)
    CUR[0] = P
    P.pg.route("https://raw.githubusercontent.com/**", lambda route: route.fulfill(status=200, body="1.0.0\n", content_type="text/plain", headers={"access-control-allow-origin": "*"}))
    P.pg.route_web_socket("**/websocket", ws_refuses)
    if script: P.pg.add_init_script(script)
    P.goto("home", wait)
    return P


def open_software(P):
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.click('.set-entry[data-page="software"]'); P.settle(600)


def block(P):
    """The text and the controls of the group "App Android"."""
    return P.pg.locator(".set-group", has=P.pg.locator(".set-group__label", has_text="App Android"))


def block_text(P):
    return block(P).inner_text()


def buttons(P):
    return [t.strip() for t in block(P).locator("button").all_inner_texts()]


def emit(P, event):
    P.pg.evaluate("(e) => window.klippeyeAppUpdate && window.klippeyeAppUpdate(e)", event)
    P.settle(150)


def updates(P):
    return P.pg.evaluate("() => window.__bridge.updates")


with sync_playwright() as p:
    b = p.chromium.launch()
    P = fresh(b)
    head = P.pg.evaluate("""() => ({ manifest: document.querySelector('link[rel=manifest]')?.getAttribute('href'), touch: document.querySelector('link[rel=apple-touch-icon]')?.getAttribute('href') || '',
        theme: document.querySelector('meta[name=theme-color]')?.getAttribute('content'), capable: document.querySelector('meta[name=apple-mobile-web-app-capable]')?.getAttribute('content'),
        mobile: document.querySelector('meta[name=mobile-web-app-capable]')?.getAttribute('content') })""")
    ok("1.168.0: the head links the manifest (relative), the touch icon and says the page may run as an app", head["manifest"] == "manifest.webmanifest" and head["touch"] and head["theme"] == "#040507" and head["capable"] == "yes" and head["mobile"] == "yes", head)
    man = P.pg.evaluate("() => fetch('manifest.webmanifest').then(r => r.json())")
    ok("1.168.0: the manifest opens in the page's own folder, standalone", man["start_url"] == "./" and man["display"] == "standalone", man)
    P.close()

    # ====================================================================================== a browser
    P = fresh(b, app=OFFER)
    pg = P.pg
    open_software(P)
    ok("browser: the group exists on the page", block(P).count() == 1)
    ok("browser: it says what the Raspberry has", wait_until(lambda: "Sul Raspberry" in block_text(P) and "1.0.1 • 8,2 MB" in block_text(P)), block_text(P))
    ok("browser: no installed version is shown (a browser has no app)", "App installata" not in block_text(P))
    ok("browser: the app is announced as ready, with one download button", "L'app Android 1.0.1 è pronta" in block_text(P) and buttons(P) == ["Scarica l'app"], (block_text(P), buttons(P)))
    ok("browser: it explains how to install", "dal telefono" in block_text(P) and "consentire" in block_text(P))
    with pg.expect_download() as info:
        block(P).locator("button", has_text="Scarica l'app").click()
    ok("browser: the button downloads KlippEye-1.0.1.apk from the backend", info.value.suggested_filename == "KlippEye-1.0.1.apk" and state()["app_apk_downloads"] >= 1, (info.value.suggested_filename, state()["app_apk_downloads"]))
    ok("browser: no console error", P.errors == [], P.errors)
    P.close()

    # ====================================================================================== nothing offered
    for label, kwargs, expect in (
        ("nothing published yet", dict(app=None), "non c'è ancora nessuna app"),
        ("1.153.0: nothing published, the reason in English", dict(app={"available": False, "none": True, "reason": "no app published"}), "non c'è ancora nessuna app"),
        ("the backend says the file is not whole", dict(app={"available": False, "reason": "l'APK non corrisponde a versione.json (impronta diversa)"}), "non è completa (l'APK non corrisponde a versione.json (impronta diversa))"),
        ("the app route answers 404", dict(app_apk_status=404), "non risponde"),
        ("the backend fails (500)", dict(app_apk_status=500), "non risponde"),
        ("the backend answers nonsense", dict(app={"available": True, "version": "x"}), "non risponde"),
    ):
        P = fresh(b, **kwargs)
        open_software(P)
        ok("offer: %s -> a clear line, no button" % label, wait_until(lambda: expect in block_text(P)) and buttons(P) == [], (block_text(P), buttons(P)))
        P.close()

    # ====================================================================================== the app of release 5
    P = fresh(b, app=OFFER, script=bridge())
    pg = P.pg
    ok("app: the user agent carries the marker", pg.evaluate("() => /KlippEyeApp\\/5/.test(navigator.userAgent)"))
    pg.click('button[aria-label="Impostazioni"]'); pg.wait_for_selector(".drawer"); P.settle(500)
    entry = pg.locator('.set-entry[data-page="software"]')
    ok("app: the menu list announces the waiting app (badge + summary)", wait_until(lambda: entry.locator(".set-entry__badge").count() == 1 and "app da aggiornare" in entry.locator(".set-entry__meta").inner_text()), entry.inner_text())
    pg.click('.set-entry[data-page="software"]'); P.settle(600)
    ok("app: installed and offered versions are shown", wait_until(lambda: "App installata" in block_text(P) and "1.0.0" in block_text(P) and "1.0.1 • 8,2 MB" in block_text(P)), block_text(P))
    ok("app: 'Disponibile l'app 1.0.1 (hai la 1.0.0)' and the button", "Disponibile l'app 1.0.1 (hai la 1.0.0)" in block_text(P) and buttons(P) == ["Aggiorna l'app"], (block_text(P), buttons(P)))
    ok("app: the note says Android asks for confirmation", "Android ti chiede conferma" in block_text(P) and "Installa app sconosciute" not in block_text(P))
    P.shot(out + "/app_waiting.png", tall=False)
    block(P).locator("button", has_text="Aggiorna l'app").click(); P.settle(300)
    ok("app: the button calls updateApp once, with path, version, sha256 and size as text", updates(P) == [["/app/KlippEye.apk", "1.0.1", SHA, "8650000"]], updates(P))
    ok("app: while waiting for the app it says it is starting", "Avvio dell'aggiornamento" in block_text(P) and buttons(P) == [], block_text(P))
    emit(P, {"stato": "scarico", "fatto": 0, "totale": 8650000})
    ok("app: download 0 %", "Download dell'app 1.0.1… 0 %" in block_text(P), block_text(P))
    emit(P, {"stato": "scarico", "fatto": 3633000, "totale": 8650000})
    bar = block(P).locator(".oui-progress__bar")
    ok("1.201.17: the download's bar has role, name and value", not P.pg.evaluate(BARS_SAID)[1], P.pg.evaluate(BARS_SAID))
    ok("app: download 42 %: text and bar", "42 %" in block_text(P) and abs(bar.evaluate("e => parseFloat(e.style.transform.replace('scaleX(', '')) * 100") - 42) < 1 and block(P).locator("[role=progressbar]").get_attribute("aria-valuenow") == "42", (block_text(P), bar.evaluate("e => e.style.transform")))
    P.shot(out + "/app_downloading.png", tall=False)
    emit(P, {"stato": "scarico", "fatto": 99999999, "totale": 8650000})
    ok("app: a progress beyond the total stops at 100 %", "100 %" in block_text(P))
    emit(P, {"stato": "boh"}); emit(P, None); emit(P, "testo"); emit(P, {"stato": "scarico", "fatto": "x", "totale": "y"})
    ok("app: unknown or broken events are ignored (the page does not crash)", P.errors == [] and "Download dell'app" in block_text(P), (P.errors, block_text(P)))
    emit(P, {"stato": "permesso"})
    ok("app: Android asks for the install permission -> instructions and a retry button", "Consenti da questa fonte" in block_text(P) and "Auto Blocker" in block_text(P) and buttons(P) == ["Riprova"], (block_text(P), buttons(P)))
    P.shot(out + "/app_permission.png", tall=False)
    emit(P, {"stato": "installazione"})
    ok("app: the installer is open -> what to do, and a retry button", "Conferma l'installazione" in block_text(P) and "riapri KlippEye" in block_text(P) and buttons(P) == ["Riprova"], (block_text(P), buttons(P)))
    block(P).locator("button", has_text="Riprova").click(); P.settle(300)
    ok("app: 'Riprova' asks the app again", len(updates(P)) == 2 and updates(P)[1] == updates(P)[0], updates(P))
    emit(P, {"stato": "errore", "messaggio": "il file scaricato è rovinato (impronta diversa): riprova"})
    ok("app: an error shows its reason and offers a retry", "Aggiornamento non riuscito: il file scaricato è rovinato" in block_text(P) and buttons(P) == ["Riprova"], block_text(P))
    P.shot(out + "/app_error.png", tall=False)
    emit(P, {"stato": "errore", "messaggio": "x" * 800})
    ok("app: a very long error is cut", len(block_text(P)) < 700, len(block_text(P)))
    # leaving the page and coming back forgets the progress (the app goes on by itself)
    pg.click('.drawer button[aria-label="Indietro"]'); P.settle(500)
    ok("app: the listener is removed when the page is left", pg.evaluate("() => window.klippeyeAppUpdate === undefined"))
    pg.click('.set-entry[data-page="software"]'); P.settle(600)
    ok("app: back on the page it starts again from the button", buttons(P) == ["Aggiorna l'app"], buttons(P))
    ok("app: no page error during the whole update", P.errors == [], P.errors)
    P.close()

    # the app never answers
    P = fresh(b, app=OFFER, script=bridge())
    open_software(P)
    block(P).locator("button", has_text="Aggiorna l'app").click()
    ok("app: no answer from the app within 12 s -> an error, not an endless wait", wait_until(lambda: "l'app non ha risposto" in block_text(P), 13.0), block_text(P))
    ok("... with a retry button", buttons(P) == ["Riprova"], buttons(P))
    P.close()

    # the bridge refuses
    P = fresh(b, app=OFFER, script=bridge(update_raises=True))
    open_software(P)
    block(P).locator("button", has_text="Aggiorna l'app").click(); P.settle(300)
    ok("app: a bridge that throws -> an error that says so", "l'app non ha accettato la richiesta" in block_text(P) and buttons(P) == ["Riprova"], block_text(P))
    P.close()

    # same version / newer app / Android does not allow installs yet
    P = fresh(b, app=OFFER, script=bridge(version="1.0.1", code=10001))
    open_software(P)
    ok("app: same version -> 'L'app è aggiornata', no button, no badge", wait_until(lambda: "L'app è aggiornata" in block_text(P)) and buttons(P) == [], (block_text(P), buttons(P)))
    pg = P.pg
    pg.click('.drawer button[aria-label="Indietro"]'); P.settle(500)
    entry = pg.locator('.set-entry[data-page="software"]')
    ok("app: ... and the menu list has no badge", entry.locator(".set-entry__badge").count() == 0 and "app da aggiornare" not in entry.inner_text(), entry.inner_text())
    P.close()

    P = fresh(b, app=OFFER, script=bridge(version="1.2.0", code=10200))
    open_software(P)
    ok("app: newer than the Raspberry -> says to update KlippEye first, no button", wait_until(lambda: "più nuova di quella sul Raspberry" in block_text(P)) and buttons(P) == [], (block_text(P), buttons(P)))
    P.close()

    P = fresh(b, app=OFFER, script=bridge(can_install=False))
    open_software(P)
    ok("app: Android has not allowed installs yet -> the note announces the permission", wait_until(lambda: "Installa app sconosciute" in block_text(P)), block_text(P))
    P.close()

    P = fresh(b, app=None, script=bridge())
    open_software(P)
    ok("app: nothing on the Raspberry -> installed version shown, no update button", wait_until(lambda: "App installata" in block_text(P) and "non c'è ancora nessuna app" in block_text(P)) and buttons(P) == [], (block_text(P), buttons(P)))
    P.close()

    P = fresh(b, app=OFFER, script=bridge(info_raw="'non json'"))
    open_software(P)
    ok("app: appInfo answers nonsense -> treated as an old app, no crash", wait_until(lambda: "non è aperta nell'app KlippEye" in block_text(P)) and P.errors == [], (block_text(P), P.errors))
    P.close()

    # ====================================================================================== 1.197.3: certificate and secret
    REC = ("window.__calls = []; window.__klippeyeSecret = 's3'; const ua = navigator.userAgent + ' KlippEyeApp/%d'; Object.defineProperty(navigator, 'userAgent', { get: () => ua });"
           "window.KlippEyeApp = { setCertificate: (...a) => window.__calls.push(['c', ...a]), setAddresses: (...a) => window.__calls.push(['a', ...a]) };")
    for level, web, want in ((10, {"https": True, "main": False}, ["c", "", "s3"]), (10, {"https": True, "main": True}, ["c", "AB:" * 30 + "AB:CD", "s3"])):
        mock.reset(); mock.set(web={"nginx": True, "main": web["main"], "https": web["https"], "moved": [], "sites": {}})
        P = Page(b, mock, 390, 844)
        P.pg.add_init_script(REC % level)
        P.goto("home", 1500)
        calls = P.pg.evaluate("() => window.__calls")
        ok("1.197.3: level %d, nginx %s: setCertificate gets %s" % (level, web["main"], want[1:]), [c for c in calls if c[0] == "c"] == [want], calls)
        adr = [c for c in calls if c[0] == "a"]
        ok("1.197.3: setAddresses gets the secret last", adr != [] and adr[0][-1] == "s3", calls)
        P.close()
    # ====================================================================================== 1.198.18: the secret on every call
    ALL = ("window.__calls = []; window.__klippeyeSecret = 's4'; const ua = navigator.userAgent + ' KlippEyeApp/%d'; Object.defineProperty(navigator, 'userAgent', { get: () => ua });"
           "window.KlippEyeApp = Object.fromEntries(['saveUrl', 'getAddresses', 'updateApp', 'notifySetup', 'notifyState', 'askNotificationPermission', 'askBatteryExemption', 'openNotificationSettings']"
           ".map(n => [n, (...a) => { window.__calls.push([n, ...a]); return '{}'; }]));"
           "window.KlippEyeApp.appInfo = () => JSON.stringify({ version: '1.0.0', code: 10000, canInstall: true });")
    for level, secret in ((11, "s4"), (10, None)):
        P = fresh(b, app=OFFER, script=ALL % level)
        open_software(P)
        block(P).locator("button", has_text="Aggiorna l'app").click(); P.settle(300)
        P.pg.click('.drawer button[aria-label="Indietro"], .drawer button[aria-label="Chiudi"]'); P.settle(500)
        P.pg.locator('.set-entry[data-page="notifications"]').click(); P.settle(900)
        for action in ("permission", "battery"):
            if P.pg.locator('[data-phone-action="%s"]' % action).count(): P.pg.locator('[data-phone-action="%s"]' % action).click(); P.settle(300)
        calls = P.pg.evaluate("() => window.__calls")
        names = {c[0] for c in calls}
        want = {"notifyState", "notifySetup", "updateApp", "askNotificationPermission"}
        ok("1.198.18: level %d, every call it makes is there (%s)" % (level, sorted(want - names)), want <= names, calls)
        ok("1.198.18: level %d, the secret is the last argument of every call but appInfo" % level,
           all((c[-1] == "s4") if secret else (c[-1] != "s4") for c in calls), calls)
        P.close()
    # ====================================================================================== layout
    for vw, vh in ((360, 740), (1280, 800)):
        P = fresh(b, vw, vh, app={**OFFER, "version": "1.0.12", "code": 10012}, script=bridge())
        pg = P.pg
        open_software(P)
        wait_until(lambda: "Disponibile l'app" in block_text(P))
        block(P).locator("button", has_text="Aggiorna l'app").click(); P.settle(300)
        emit(P, {"stato": "scarico", "fatto": 5000000, "totale": 8650000})
        o = pg.evaluate("() => { const b = document.querySelector('.drawer__body'); return { page: document.documentElement.scrollWidth - document.documentElement.clientWidth, body: b.scrollWidth - b.clientWidth }; }")
        ok("[%dpx] app block during a download: nothing sticks out sideways" % vw, o["page"] <= 0 and o["body"] <= 0, o)
        emit(P, {"stato": "permesso"})
        o = pg.evaluate("() => { const b = document.querySelector('.drawer__body'); return { page: document.documentElement.scrollWidth - document.documentElement.clientWidth, body: b.scrollWidth - b.clientWidth }; }")
        ok("[%dpx] app block asking for the permission: nothing sticks out sideways" % vw, o["page"] <= 0 and o["body"] <= 0, o)
        P.shot(out + "/app_%d.png" % vw, tall=False)
        ghosts = pg.evaluate(GHOST_JS)
        unknown = [c for c in ghosts["unknown"] if c != "position-readout" and not c.startswith(("is-", "has-"))]
        ok("[%dpx] every class used has a style" % vw, unknown == [], unknown)
        buttons_ok = pg.evaluate("() => [...document.querySelectorAll('.set-group button, .set-group a')].filter(e => e.offsetParent && e.getBoundingClientRect().height < 34).length")
        ok("[%dpx] buttons are at least 34 px tall" % vw, buttons_ok == 0, buttons_ok)
        P.close()
    # ====================================================================================== 1.201.18: printers taken out, the guide
    def printers(t, *hosts):
        return {"_t": t, "printers": [{"id": "p%d" % i, "name": "", "host": h} for i, h in enumerate(hosts)]}
    app11 = """(() => {
      const ua = navigator.userAgent + ' KlippEyeApp/11';
      Object.defineProperty(navigator, 'userAgent', { get: () => ua });
      window.__klippeyeSecret = 's3cret';
      window.__setups = [];
      window.KlippEyeApp = { notifySetup: (json, secret) => { window.__setups.push([JSON.parse(json), secret]); return '{}'; }, notifyState: () => '{}' };
    })();"""
    # this device's copy is older than the Raspberry's: two printers were taken out elsewhere while the app was closed
    old = printers(1000, "192.168.1.50", "Voron.local", "pi3.local:9000")
    seed = "try { if (!localStorage.getItem('ke_settings')) localStorage.setItem('ke_settings', %s); } catch (e) {}" % json.dumps(json.dumps({"t": 1000, "dirty": False, "settings": old}))
    forgot = lambda P: P.pg.evaluate("() => window.__setups.filter(s => s[0].forget)")
    P = fresh(b, script=app11 + seed, db={"klippeye/settings": printers(2000, "192.168.1.50")})
    ok("1.201.18: a printer removed elsewhere is told to the app once, with the secret, and only the removed ones",
       wait_until(lambda: forgot(P)) and forgot(P) == [[{"forget": ["voron.local", "pi3.local:9000"]}, "s3cret"]], forgot(P))
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.click('.set-entry[data-page="printers"]'); P.settle(600)
    P.pg.locator('.printer-row[data-printer="192.168.1.50"] button[aria-label^="Rimuovi"]').click(); P.settle(600)
    ok("... and one removed on this page too", forgot(P)[1:] == [[{"forget": ["192.168.1.50"]}, "s3cret"]], forgot(P))
    P.pg.fill("[data-printer-address]", "192.168.1.60"); P.pg.click("[data-printer-add]"); P.settle(600)
    ok("... adding one forgets nothing", len(forgot(P)) == 2, forgot(P))
    ok("... no console error", P.errors == [], P.errors)
    P.close()

    P = fresh(b, script=app11, db={"klippeye/settings": printers(2000, "voron.local", "voron.local:8085")})
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.click('.set-entry[data-page="printers"]'); P.settle(600)
    P.pg.locator('.printer-row[data-printer="voron.local"] button[aria-label^="Rimuovi"]').click(); P.settle(600)
    ok("1.201.18: a printer still listed with its port written is not forgotten", P.pg.locator(".printer-row[data-printer]").count() == 1 and forgot(P) == [], (forgot(P), P.pg.locator(".printer-row[data-printer]").count()))
    P.close()

    P = fresh(b, script=app11)
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.click('.set-entry[data-page="ai"]'); P.settle(600)
    P.pg.click('.set-entry[data-page="camcal"]'); P.settle(600)
    P.pg.click('[data-help^="camcal"]'); P.pg.wait_for_selector(".help-sheet"); P.settle(450)
    guide = P.pg.locator('.help-sheet [data-help-section="tap"]').inner_text()
    ok("1.201.18: the guide's camera chapter does not ask to zoom with two fingers, which the app cannot", "due dita" not in guide and "vista ingrandita" in guide, guide)
    P.close()

    b.close()

print("\nFAILS:", FAILS if FAILS else "none")
print("ALLDONE" if not FAILS else "ALLDONE_WITH_FAILURES")
sys.exit(1 if FAILS else 0)
