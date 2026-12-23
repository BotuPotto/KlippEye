"""Settings -> Notifications -> where they arrive (1.20.0, roadmap phase 5c): notifications without a Firebase of your own,
through the free ntfy app, paired by a QR code. Usage: notifications_test.py <html> <outdir> <port>
The same file also holds the checks of the former notify_test.py (release 1.38.0, roadmap 6b part 9): Settings -> Notifications sets the texts of the notifications (placeholders), the pause's delay and notifications of your own (started, progress, time left, layer, console line, temperature), saved in the shared settings the notification service reads."""
import sys, os, json, time, urllib.request
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
CUR = [None]


def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""))


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())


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


# The KlippEye app 1.3.0 (KlippEyeApp/6), played by a fake bridge that behaves like PushSettings.kt
APP = """(() => {
  const ua = navigator.userAgent + ' KlippEyeApp/%d';
  Object.defineProperty(navigator, 'userAgent', { get: () => ua });
  const s = { permission: false, askPermission: true, battery: false, receive: false, chosen: false, mode: '', firebaseBuilt: true, ntfyTopic: '', firebaseTopic: '', connected: false, lastMessageAt: 0, lastTitle: '' };
  const mode = () => (s.firebaseTopic && (s.receive || !s.chosen)) ? 'firebase' : (s.receive && s.ntfyTopic ? 'ntfy' : '');
  const state = () => { s.mode = mode(); s.connected = s.mode === 'ntfy'; return JSON.stringify(s); };
  window.__app = { s, setups: [] };
  window.KlippEyeApp = {
    appInfo: () => JSON.stringify({ version: '1.3.0', code: 10300, canInstall: true }),
    notifySetup: (json) => { const d = JSON.parse(json); window.__app.setups.push(d);
      if ('ricevi' in d) { s.receive = d.ricevi; s.chosen = true; }
      if ('ntfy' in d) s.ntfyTopic = d.ntfy ? d.ntfy.topic : '';
      if ('firebaseTopic' in d) s.firebaseTopic = d.firebaseTopic || '';
      return state(); },
    notifyState: () => state(),
    askNotificationPermission: () => { s.permission = true; },
    askBatteryExemption: () => { s.battery = true; },
    openNotificationSettings: () => { window.__app.settingsOpened = true; },
  };
})();"""


def open_notifications(b, width=390, height=844, app=0, page=True, **st):
    mock.reset()
    if st: mock.set(**st)
    P = Page(b, mock, width, height)
    CUR[0] = P
    if app: P.pg.add_init_script(APP % app)
    P.pg.goto(mock.base + "/"); P.pg.wait_for_timeout(2200)
    if not page: return P
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.locator('.set-entry[data-page="notifications"]').click(); P.settle(900)
    return P


def body(P):
    return P.pg.locator(".drawer__body").inner_text()


with sync_playwright() as p:
    b = p.chromium.launch()

    P = open_notifications(b)
    text = body(P).lower()
    ok("nothing set up: the page says no channel is on, and offers ntfy first", P.pg.locator('[data-ntfy="off"]').count() == 1 and "nessun canale è attivo" in text and "dove arrivano" in text and P.pg.locator("[data-ntfy-on]").count() == 1, text[:700])
    ok("... the group comes before the choice of which notifications", text.index("dove arrivano") < text.index("quali notifiche ricevere"), text[:400])
    P.shot(out + "/off.png")

    P.pg.locator("[data-ntfy-on]").click(); P.settle(900)
    st = state()
    ok("turned on with one tap: the backend is asked to turn ntfy on and to open this dashboard from the notification", st["ntfy_posts"] and st["ntfy_posts"][0].get("enabled") is True and st["ntfy_posts"][0].get("click") == mock.base + "/", st["ntfy_posts"])
    topic = st["ntfy"]["topic"]
    ok("1.58: on, the page says so and offers the test; pairing and the other choices are folded", P.pg.locator('[data-ntfy="on"]').is_visible() and P.pg.locator("[data-ntfy-test]").is_visible()
       and P.pg.locator("[data-ntfy-pair]:not([open])").count() == 1 and P.pg.locator("[data-ntfy-more]:not([open])").count() == 1 and not P.pg.locator("svg.nt-qr").is_visible())
    P.pg.locator("[data-ntfy-pair] > summary").click(); P.settle(300)
    ok("... the pairing shows the two steps, the private topic and the QR code that subscribes the ntfy app", P.pg.locator('[data-ntfy="on"]').count() == 1 and P.pg.locator(".nt-steps > li").count() == 2
       and P.pg.locator('[data-ntfy-topic="%s"]' % topic).count() == 1 and P.pg.locator('svg.nt-qr[data-qr="ntfy://ntfy.sh/%s?display=KlippEye"]' % topic).count() == 1, body(P)[:900])
    ok("... the QR code is drawn (black squares on white), big enough to scan", P.pg.locator("svg.nt-qr path").get_attribute("d").count("h1v1h-1z") > 200 and P.pg.locator("svg.nt-qr").bounding_box()["width"] >= 180)
    ok("... the links of the app stores are there (Google Play, F-Droid, App Store)", P.pg.locator(".nt-links a").count() == 3)
    P.shot(out + "/on.png")

    P.pg.locator("[data-ntfy-test]").click()
    ok("test notification: the result is shown per channel", wait_until(lambda: P.pg.locator('[data-test-result="ok"]').count() == 1) and "ntfy: inviata" in body(P) and state()["ntfy_tests"] == 1, body(P)[-600:])
    mock.set(ntfy_test_fail="ntfy not reachable (timed out)")
    P.pg.locator("[data-ntfy-test]").click()
    ok("... and when it fails, why (in plain words)", wait_until(lambda: P.pg.locator('[data-test-result="failed"]').count() == 1) and "NON inviata (ntfy not reachable" in body(P), body(P)[-600:])

    P.pg.locator("[data-ntfy-more] > summary").click(); P.settle(300)
    P.pg.locator("[data-ntfy-new]").click(); P.settle(400); P.pg.locator(".confirm-card .oui-btn--danger").click(); P.settle(900)
    ok("a new address (after a confirmation): another topic, another QR code", state()["ntfy"]["topic"] != topic and P.pg.locator('svg.nt-qr[data-qr*="%s"]' % state()["ntfy"]["topic"]).count() == 1)

    P.pg.locator(".nt-own summary").click(); P.settle(300)
    P.pg.locator("[data-ntfy-server]").fill("ftp://bad"); P.pg.locator("[data-ntfy-save-server]").click(); P.settle(700)
    ok("own server: a wrong address is refused and the reason is shown", "deve iniziare con http" in body(P), body(P)[-500:])
    P.pg.locator("[data-ntfy-server]").fill("http://192.168.1.9:8080"); P.pg.locator("[data-ntfy-save-server]").click(); P.settle(900)
    ok("... a home server over http: the QR code tells the app to use http", P.pg.locator('svg.nt-qr[data-qr$="&secure=false"]').count() == 1 and "192.168.1.9:8080" in body(P))

    P.pg.locator("[data-ntfy-off]").click(); P.settle(900)
    ok("turned off: back to the button, the topic is kept for next time", P.pg.locator("[data-ntfy-on]").count() == 1 and state()["ntfy"]["topic"] != "" and state()["ntfy"]["enabled"] is False)
    P.close()

    # on the phone's own browser: a button that opens the ntfy app directly
    P = open_notifications(b, ntfy={"enabled": True, "server": "https://ntfy.sh", "topic": "klippeye-abcdefghijklmnop", "has_token": False, "click": ""}, firebase_on=True)
    ok("Firebase set up too: both shown as on", P.pg.locator('[data-firebase="on"]').count() == 1 and P.pg.locator('[data-ntfy="on"]').count() == 1)
    P.pg.locator("[data-ntfy-test]").click()
    ok("... the test reports both channels", wait_until(lambda: P.pg.locator(".nt-results li").count() == 2), body(P)[-500:])
    P.close()

    # the notification service has not shown up: the page says which command installs it
    P = open_notifications(b)
    ok("no sign of the service: the command that installs it is shown", wait_until(lambda: "bash /home/x/klippeye/scripts/install.sh" in body(P), 10) or P.pg.locator('[data-service="missing"]').count() == 0, body(P)[:500])
    P.close()

    # ================================================================== the KlippEye app 1.3.0: the guided procedure
    P = open_notifications(b, app=6, page=False)
    ok("app: the dashboard tells the app what the Raspberry says, as soon as it opens (no channel yet)", wait_until(lambda: P.pg.evaluate("() => window.__app.setups.length") >= 1) and P.pg.evaluate("() => window.__app.setups[0]") == {"ntfy": None, "firebaseTopic": ""}, P.pg.evaluate("() => window.__app.setups"))
    invite = P.pg.locator("[data-notify-invite]")
    ok("app, first time: an invitation to receive the notifications on this phone", invite.count() == 1 and "Vuoi ricevere le notifiche" in invite.inner_text(), invite.count())
    P.shot(out + "/app_invite.png")
    invite.locator("button", has_text="Imposta").click(); P.settle(900)
    text = body(P).lower()
    ok("... 'Imposta' opens Notifications on the procedure 'Questo telefono', before the ntfy app's", P.pg.locator(".nt-phone-step").count() == 5 and text.index("questo telefono") < text.index("altri telefoni"), text[:600])
    ok("... and the invitation does not come back", P.pg.locator("[data-notify-invite]").count() == 0 and P.pg.evaluate("() => localStorage.getItem('ke_notify_invite_closed')") == "1")
    cur = lambda: P.pg.locator(".nt-phone-step.is-current").get_attribute("data-phone-step")
    ok("step 1 is the current one: allow the notifications", cur() == "1" and P.pg.locator('[data-phone-action="permission"]').count() == 1)
    P.shot(out + "/app_steps_start.png")
    P.pg.locator('[data-phone-action="permission"]').click(); P.settle(1800)
    ok("permission given -> step 2: make the private address", wait_until(lambda: cur() == "2") and P.pg.locator('[data-phone-step="1"]').get_attribute("data-done") == "1")
    P.pg.locator('[data-phone-action="channel"]').click(); P.settle(1200)
    topic = state()["ntfy"]["topic"]
    ok("... the Raspberry turns ntfy on and the app gets the topic", topic and wait_until(lambda: P.pg.evaluate("() => window.__app.s.ntfyTopic") == topic) and cur() == "3", (topic, P.pg.evaluate("() => window.__app.s")))
    P.pg.locator('[data-phone-action="receive"]').click(); P.settle(1800)
    ok("'Ricevi qui': the app listens to ntfy (no ntfy app), the page says it is connected", P.pg.evaluate("() => window.__app.s.receive") is True and wait_until(lambda: P.pg.locator('[data-phone="on"]').count() == 1) and "collegato" in body(P) and cur() == "4", body(P)[:400])
    ok("... step 4 explains the small fixed notification and the battery", "KlippEye in ascolto" in body(P) and "batteria" in body(P))
    P.pg.locator('[data-phone-action="battery"]').click(); P.settle(1800)
    ok("battery allowed -> step 5: the test", wait_until(lambda: cur() == "5"))
    n = state()["ntfy_tests"]
    P.pg.locator('[data-phone-action="proof"]').click(); P.settle(1500)
    ok("test: the Raspberry sends it and the page waits for it on this phone", state()["ntfy_tests"] == n + 1 and "In attesa" in body(P))
    P.pg.evaluate("() => { window.__app.s.lastMessageAt = Date.now(); }")
    ok("... the app says it arrived: 'Arrivata su questo telefono', every step done", wait_until(lambda: P.pg.locator('[data-proof="arrived"]').count() == 1, 6) and P.pg.locator('.nt-phone-step[data-done="1"]').count() == 5)
    P.shot(out + "/app_steps_done.png")
    P.pg.click('.drawer button[aria-label="Indietro"]'); P.settle(400)
    P.pg.locator('.set-entry[data-page="notifications"]').click(); P.settle(900)
    ok("1.58: coming back with everything set up: the steps are folded, the test is at hand", P.pg.locator('[data-phone-steps="folded"]:not([open])').count() == 1 and P.pg.locator('[data-phone-action="proof-quick"]').is_visible() and not P.pg.locator('[data-phone-action="battery"]').is_visible())
    P.pg.locator('[data-phone-action="stop"]').click(); P.settle(1500)
    ok("'Non ricevere su questo telefono': the app stops listening", P.pg.evaluate("() => window.__app.s.receive") is False and wait_until(lambda: P.pg.locator('[data-phone="off"]').count() == 1))
    P.close()

    # the maintainer's installation: Firebase set up on the Raspberry -> the app subscribes to the Firebase topic it is given
    P = open_notifications(b, app=6, firebase_on=True)
    ok("Firebase on the Raspberry: the app receives the Firebase topic, and receives without any step (as with app 1.2.0)", wait_until(lambda: P.pg.evaluate("() => window.__app.s.firebaseTopic") == "klippeye-fb-secret0000000000") and wait_until(lambda: P.pg.locator('[data-phone="on"]').count() == 1) and "Firebase" in body(P), body(P)[:400])
    ok("... no invitation, and only three steps (no private address, no battery)", P.pg.locator("[data-notify-invite]").count() == 0 and P.pg.locator(".nt-phone-step").count() == 3)
    P.close()

    # a WebView that is not the KlippEye app (no marker in its user agent)
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.pg.add_init_script("Object.defineProperty(navigator, 'userAgent', { get: () => 'Mozilla/5.0 (Linux; Android 13; Pixel 7 Build/TQ3A; wv) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36' });")
    P.pg.goto(mock.base + "/"); P.pg.wait_for_timeout(2200)
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.locator('.set-entry[data-page="notifications"]').click(); P.settle(900)
    ok("1.198.7: another WebView: the page says it is not open in the KlippEye app", P.pg.locator('[data-phone="old-app"]').count() == 1 and "non è aperta nell'app KlippEye" in body(P), body(P)[:300])
    P.close()

    # a browser: Firebase is not mentioned when it is not set up, the KlippEye app is
    P = open_notifications(b)
    ok("browser: no word about Firebase when it is not set up; a hint about the KlippEye app", P.pg.locator("[data-firebase]").count() == 0 and "Firebase" not in body(P) and P.pg.locator("[data-app-hint]").count() == 1)
    P.close()

    # ================================================================== 1.171.0: Telegram, Discord, e-mail, Pushover, Gotify
    P = open_notifications(b)
    more = P.pg.locator("[data-nt-more]")
    ok("1.171.0: the other services wait behind «More services (5)», after ntfy", more.count() == 1 and more.get_attribute("data-nt-more") == "5" and P.pg.locator("[data-nt-service]").count() == 0
       and P.pg.evaluate("() => !!(document.querySelector('[data-ntfy-on]').compareDocumentPosition(document.querySelector('[data-nt-more]')) & Node.DOCUMENT_POSITION_FOLLOWING)"), body(P)[-500:])
    more.click(); P.settle(400)
    ok("... opened: the five services, folded, in a fixed order", [P.pg.locator("[data-nt-service]").nth(i).get_attribute("data-nt-service") for i in range(P.pg.locator("[data-nt-service]").count())] == ["telegram", "discord", "email", "pushover", "gotify"]
       and P.pg.locator("[data-nt-service][open]").count() == 0 and P.pg.locator("[data-nt-more]").count() == 0)
    tg = P.pg.locator('[data-nt-service="telegram"]')
    tg.locator("summary").click(); P.settle(300)
    ok("... Telegram open: where to get the token, the two fields, Save (no test before it is set up)", "@BotFather" in tg.inner_text() and tg.locator("[data-nt-field]").count() == 2 and tg.locator("[data-nt-test]").count() == 0, tg.inner_text())
    tg.locator('[data-nt-field="chat_id"]').fill("xyz"); tg.locator("[data-nt-save]").click(); P.settle(700)
    ok("... a value the Raspberry refuses: the reason is shown in that form", "non è valido: chat_id" in tg.inner_text() and P.pg.locator(".drawer__body > * > .set-field__error, .set-group > .set-field__error").count() == 0, tg.inner_text())
    tg.locator('[data-nt-field="token"]').fill("123456:ABC-def_ghi"); tg.locator('[data-nt-field="chat_id"]').fill("-100200"); tg.locator("[data-nt-save]").click(); P.settle(900)
    ok("... saved: token and chat sent, the form stays in place and open, marked on", state()["service_posts"][-1] == ["telegram", {"token": "123456:ABC-def_ghi", "chat_id": "-100200"}] and tg.locator("summary .oui-badge").count() == 1
       and P.pg.locator("[data-nt-service]").first.get_attribute("data-nt-service") == "telegram" and tg.get_attribute("open") is not None, state()["service_posts"])
    ok("... the token field is empty again, saying a token is saved; the «no channel» warning is gone", tg.locator('[data-nt-field="token"]').input_value() == "" and "Salvato" in tg.locator('[data-nt-field="token"]').get_attribute("placeholder")
       and P.pg.locator('[data-ntfy="off"]').count() == 0)
    tg.locator('[data-nt-field="chat_id"]').fill("-100300"); tg.locator("[data-nt-save]").click(); P.settle(700)
    ok("... saved again without typing the token: the token is not sent (the saved one stays)", state()["service_posts"][-1] == ["telegram", {"chat_id": "-100300"}], state()["service_posts"][-1])
    tg.locator("[data-nt-test]").click()
    ok("... «Send a test» tests Telegram alone and says so in its form", wait_until(lambda: tg.locator('[data-test-result="ok"]').count() == 1) and state()["service_tests"] == ["telegram"] and "Telegram: inviata" in tg.inner_text(), tg.inner_text())
    em = P.pg.locator('[data-nt-service="email"]')
    em.locator("summary").click(); P.settle(300)
    ok("... e-mail: six fields with the encryption as three chips, STARTTLS first and chosen", em.locator("[data-nt-field]").count() == 5 and em.locator(".oui-chip").count() == 3 and em.locator(".oui-chip.is-selected").inner_text() == "STARTTLS")
    em.locator(".oui-chip", has_text="Nessuna").click()
    ok("1.171.0 review: encryption «none»: a note says the password travels in the clear", "in chiaro" in em.locator('[data-nt-warn="tls"]').inner_text(), em.inner_text())
    em.locator(".oui-chip", has_text="SSL/TLS").click()
    ok("... gone with SSL/TLS", em.locator("[data-nt-warn]").count() == 0)
    em.locator('[data-nt-field="host"]').fill("smtp.example.org"); em.locator('[data-nt-field="to"]').fill("me@example.org"); em.locator("[data-nt-save]").click(); P.settle(700)
    ok("... e-mail saved with its choices; an empty password is not sent", state()["service_posts"][-1] == ["email", {"host": "smtp.example.org", "port": "", "tls": "ssl", "user": "", "to": "me@example.org"}], state()["service_posts"][-1])
    P.close()
    P = open_notifications(b, 320, 640, notify_services={"gotify": {"server": "https://g.example.org", "app_token": "t"}})
    ok("... a service set up is shown up front, the others (4) behind «More services»", [P.pg.locator("[data-nt-service]").nth(i).get_attribute("data-nt-service") for i in range(P.pg.locator("[data-nt-service]").count())] == ["gotify"] and P.pg.locator("[data-nt-more]").get_attribute("data-nt-more") == "4")
    P.pg.locator("[data-nt-more]").click(); P.pg.locator('[data-nt-service="email"] summary').click(); P.settle(400)
    P.pg.locator('[data-nt-service="telegram"] summary').click(); P.settle(300)
    ok("1.171.0 review: «Remove» only once something is saved", P.pg.locator('[data-nt-service="telegram"] [data-nt-remove]').count() == 0)
    P.close()
    P = open_notifications(b, notify_services={"telegram": {"token": "123:abc"}})
    tg = P.pg.locator('[data-nt-service="telegram"]')
    ok("... a half-saved service (token, no chat) stays behind «More services»", tg.count() == 0)
    P.pg.locator("[data-nt-more]").click(); tg.locator("summary").click(); P.settle(300)
    tg.locator("[data-nt-remove]").click(); P.pg.locator(".confirm-card .oui-btn--danger").click(); P.settle(700)
    ok("... but can be removed, so the saved token goes", state()["service_posts"][-1] == ["telegram", {"remove": True}] and "telegram" not in state()["notify_services"], state()["service_posts"])
    P.close()
    P = open_notifications(b, 320, 640, notify_services={"gotify": {"server": "https://g.example.org", "app_token": "t"}})
    P.pg.locator("[data-nt-more]").click(); P.pg.locator('[data-nt-service="email"] summary').click(); P.settle(400)
    wide = P.pg.evaluate("() => document.documentElement.scrollWidth")
    ok("... 320 px with the e-mail form open: no horizontal scroll", wide <= 320, wide)
    P.shot(out + "/services.png")
    gf = P.pg.locator('[data-nt-service="gotify"]')
    gf.locator("summary").click(); gf.locator("[data-nt-remove]").click(); P.settle(500)
    asked = "Gotify" in P.pg.locator(".confirm-card .dialog-text").inner_text()
    P.pg.locator(".confirm-card .oui-btn--danger").click(); P.settle(700)
    ok("... «Remove» (after a confirmation dialog) clears the service", state()["service_posts"][-1] == ["gotify", {"remove": True}] and "gotify" not in state()["notify_services"] and asked and not P.dialogs, (state()["service_posts"], P.dialogs))
    P.close()

    # narrow screen: nothing spills out
    P = open_notifications(b, 320, 640, ntfy={"enabled": True, "server": "https://ntfy.sh", "topic": "klippeye-abcdefghijklmnop", "has_token": False, "click": ""})
    wide = P.pg.evaluate("() => document.documentElement.scrollWidth")
    ok("320 px: no horizontal scroll", wide <= 320, wide)
    P.shot(out + "/narrow.png")
    P.close()
    # 1.201.13: a text typed and the menu closed with Escape or the phone's back is saved
    for close, label in ((lambda pg: pg.keyboard.press("Escape"), "Escape"), (lambda pg: pg.evaluate("() => window.klippeyeBack()"), "the phone's back")):
        P = open_notifications(b)
        P.pg.locator('[data-notify-kind="complete"] .notify-kind__edit').click()
        P.pg.locator('[data-notify-text="complete"]').fill("Done: " + label)
        P.pg.wait_for_timeout(1500); P.take_reqs()
        close(P.pg)
        saved = lambda: ((json.loads(urllib.request.urlopen(mock.base + "/__mock/db").read())["db"].get("klippeye/settings") or {}).get("notify") or {}).get("texts", {}).get("complete")
        ok("1.201.13: a notification text typed, then %s: saved" % label, wait_until(lambda: saved() == "Done: " + label), saved())
        P.pg.wait_for_timeout(1500)
        writes = [r for r in P.take_reqs() if r["m"] == "POST" and "Done: " in str(r["b"])]
        ok("... with one write to Moonraker", len(writes) == 1, len(writes))
        P.close()

    b.close()



def part_notify():
    CUR = [None]


    def ok(name, cond, extra=""):
        if not cond:
            FAILS.append(name)
        print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


    def stored():
        db = json.loads(urllib.request.urlopen(mock.base + "/__mock/db").read())["db"]
        return (db.get("klippeye/settings") or {}).get("notify") or {}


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


    with sync_playwright() as p:
        b = p.chromium.launch()
        mock.reset()
        P = Page(b, mock, 390, 844)
        CUR[0] = P
        P.goto("home", 2200)
        pg = P.pg
        pg.click('button[aria-label="Impostazioni"]')
        pg.wait_for_selector(".drawer")
        P.settle(450)
        pg.locator('.set-entry[data-page="notifications"]').click()
        P.settle(800)

        row = pg.locator('[data-notify-kind="complete"]')
        ok("each notification has 'Cambia il testo'", pg.locator(".notify-kind__edit").count() == 7)
        row.locator(".notify-kind__edit").click()
        field = row.locator("textarea")
        ok("... the usual text shown in grey (in the language of the notifications)", field.get_attribute("placeholder") == "Stampa completata!", field.get_attribute("placeholder"))
        field.fill("{file} pronto in {elapsed}!")
        field.blur()
        ok("a text of yours is saved for the service", wait_until(lambda: stored().get("texts", {}).get("complete") == "{file} pronto in {elapsed}!"), stored())
        ok("... and shown under the switch", "{file} pronto in {elapsed}!" in row.locator(".set-switch").inner_text())
        field.fill("")
        field.blur()
        ok("emptied: the usual text again", wait_until(lambda: "complete" not in stored().get("texts", {})), stored())

        paused = pg.locator('[data-notify-kind="paused"]')
        paused.locator(".notify-kind__edit").click()
        paused.get_by_role("button", name="Subito").click()
        ok("the pause: announced at once", wait_until(lambda: stored().get("pauseDelay") == 0), stored())
        err = pg.locator('[data-notify-kind="error"]')
        err.locator(".notify-kind__edit").click()
        ok("the error explains {message}", "{message}" in err.inner_text())

        # your own
        pg.locator('[data-add-rule="progress"]').scroll_into_view_if_needed()
        pg.locator('[data-add-rule="progress"]').click()
        ok("'Avanzamento raggiunto' added at 50 %", wait_until(lambda: len(stored().get("rules", [])) == 1 and stored()["rules"][0]["kind"] == "progress" and stored()["rules"][0]["value"] == 50), stored())
        rule = pg.locator('[data-rule-kind="progress"]')
        num = rule.locator("input.set-field__input").first
        num.fill("75")
        num.press("Enter")
        ok("... changed to 75 %", wait_until(lambda: stored()["rules"][0]["value"] == 75), stored()["rules"])
        num.fill("150")
        num.press("Enter")
        P.settle(500)
        ok("150 % is refused", stored()["rules"][0]["value"] == 75)
        ok("its text: the service's default shown in grey", rule.locator("textarea").get_attribute("placeholder") == "{file}: {progress}% completato")
        rule.locator(".set-switch", has_text="Importante").click()
        ok("'Importante': an alarm", wait_until(lambda: stored()["rules"][0]["high"] is True))
        pg.locator('[data-add-rule="line"]').click()
        line = pg.locator('[data-rule-kind="line"]')
        ok("a console line with no words yet says it never goes out", wait_until(lambda: line.count() == 1) and "non parte mai" in line.inner_text())
        lf = line.locator("input.set-field__input").first
        lf.fill("CAMBIO COLORE")
        lf.press("Enter")
        ok("... the words saved", wait_until(lambda: stored()["rules"][1] == {"id": stored()["rules"][1]["id"], "kind": "line", "value": "CAMBIO COLORE", "text": "", "on": True, "high": False}), stored()["rules"])
        pg.locator('[data-add-rule="temp"]').click()
        temp = pg.locator('[data-rule-kind="temp"]')
        temp.get_by_role("button", name="Ugello").click()
        ok("a temperature: the nozzle", wait_until(lambda: stored()["rules"][2]["value"] == "extruder"), stored()["rules"])
        pg.screenshot(path=out + "/rules.png", full_page=True)
        temp.locator('button[aria-label^="Rimuovi"]').click()
        ok("removing one", wait_until(lambda: [r["kind"] for r in stored()["rules"]] == ["progress", "line"]))
        ok("the placeholders are listed", "{remaining}" in pg.locator(".notify-placeholders").inner_text())
        ok("no horizontal overflow in the menu", pg.evaluate("() => { const b = document.querySelector('.drawer__body'); return b.scrollWidth <= b.clientWidth; }"))
        P.close()
        b.close()



part_notify()
print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
