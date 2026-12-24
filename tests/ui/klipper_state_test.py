"""The Klipper state panel ('Klipper reports: ...') and the header's power menu.
Usage: klipper_state_test.py <html> <outdir> <port> [--repro]   (--repro: only print, never fail)"""
import sys, os, re, json, time, urllib.request
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
REPRO = "--repro" in sys.argv
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []

SHUT_MSG = "MCU 'mcu' shutdown: Timer too close\nOnce the underlying issue is corrected, use the\n\"FIRMWARE_RESTART\" command to reset the firmware,\nreload the config, and restart the host software.\nPrinter is shutdown"
CFG_ERR = "Option 'sensor_pin' in section 'extruder' must be specified\nOnce the underlying issue is corrected, use the\n\"RESTART\" command to reload the config"

BANNER = """() => { const b = document.querySelector('.klipper-state'); if (!b) return null;
  const q = (s) => b.querySelector(s);
  return { tone: b.dataset.tone, loading: b.classList.contains('is-loading'), role: b.getAttribute('role'), title: q('.klipper-state__title').innerText,
           message: q('.klipper-state__message') ? q('.klipper-state__message').innerText : null,
           text: q('.klipper-state__text') ? q('.klipper-state__text').innerText : null,
           buttons: [...b.querySelectorAll('.klipper-state__actions button')].map((x) => x.innerText.trim()) }; }"""
SAMPLER = """() => { window.__samples = []; window.__mark = 'alive'; setInterval(() => { const b = document.querySelector('.klipper-state');
  window.__samples.push(b ? [b.dataset.tone, b.classList.contains('is-loading'), b.querySelector('.klipper-state__title').innerText,
    b.querySelector('.klipper-state__message') ? b.querySelector('.klipper-state__message').innerText : ''] : null); }, 40); }"""


def ok(name, cond, extra=""):
    if not cond and not REPRO: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" else ""))


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())


def fresh(w=390, h=844, wait=1800, tab="home", **st):
    mock.reset()
    if st: mock.set(**st)
    P = Page(b, mock, w, h)
    P.goto(tab, wait)
    P.pg.evaluate(SAMPLER)
    return P


def banner(P): return P.pg.evaluate(BANNER)
def errs(P):
    # the browser logs every 502 / 503 answer: Moonraker saying "no Klipper" is what these tests provoke on purpose
    return [e for e in P.errors if ("pageerror" in e or "console.error" in e) and not re.search(r"status of (502|503)", e)]


def wait_for(P, pred, limit):
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            if pred(): return round(time.time() - t0, 1)
        except Exception:
            pass
        P.pg.wait_for_timeout(100)
    return None


def reloaded(P): return P.pg.evaluate("() => window.__mark") is None
def click(P, text, exact=True):
    P.pg.get_by_role("button", name=text, exact=exact).first.click()
def actions(): return [tuple(a) for a in state()["actions"]]
def samples(P): return P.pg.evaluate("() => window.__samples")


with sync_playwright() as p:
    b = p.chromium.launch()

    # ------------------------------------------------------------ 1. all well: no panel, light traffic
    P = fresh(wait=1500)
    P.take_reqs(); P.pg.wait_for_timeout(9000)
    infos = [r for r in P.take_reqs() if r["u"].startswith("/printer/info")]
    ok("[ready] no panel", banner(P) is None)
    ok("[ready] Klipper asked only now and then (<= 4 times in 9 s)", len(infos) <= 4, len(infos))
    ok("[ready] no page errors", not errs(P), errs(P)[:2]); P.close()

    # ------------------------------------------------------------ 2. shutdown / error at start-up
    P = fresh(webhooks="shutdown", webhooks_msg=SHUT_MSG)
    bn = banner(P)
    ok("[shutdown] panel shown with the orange tone and its title", bn and bn["tone"] == "warn" and bn["title"] == "Klipper segnala: SHUTDOWN" and not bn["loading"], bn)
    ok("[shutdown] Klipper's own message, line breaks included", bn and bn["message"] == SHUT_MSG, bn and bn["message"])
    ok("[shutdown] restart and log buttons", bn and bn["buttons"] == ["Riavvia firmware", "Riavvia Klipper", "Log di Klipper", "Log di Moonraker"], bn and bn["buttons"])
    ok("[shutdown] announced as an alert", bn and bn["role"] == "alert")
    P.shot_vp(f"{out}/shutdown_phone.png"); P.close()
    P = fresh(webhooks="error", webhooks_msg=CFG_ERR)
    bn = banner(P)
    ok("[error] red tone, title ERROR", bn and bn["tone"] == "error" and bn["title"] == "Klipper segnala: ERROR", bn)
    P.shot_vp(f"{out}/error_phone.png"); P.close()
    P = fresh(webhooks="startup", webhooks_msg="Printer is not ready\nThe klippy host software is attempting to connect.  Please\nretry in a few moments.")
    bn = banner(P)
    ok("[startup] blue tone, ring, message", bn and bn["tone"] == "info" and bn["loading"] and "attempting to connect" in (bn["message"] or ""), bn)
    P.shot_vp(f"{out}/startup_phone.png"); P.close()

    # ------------------------------------------------------------ 3. Firmware restart that works: ring, then the page reloads
    P = fresh(webhooks="shutdown", webhooks_msg=SHUT_MSG)
    click(P, "Riavvia firmware"); P.idle()
    bn = banner(P)
    ok("[restart ok] the ring appears at once", bn and bn["loading"] and bn["title"] == "Riavvio del firmware...", bn)
    ok("[restart ok] the old message is gone while it restarts", bn and bn["message"] is None, bn)
    P.pg.screenshot(path=f"{out}/restarting_phone.png")
    t = wait_for(P, lambda: reloaded(P), 20)
    ok("[restart ok] when Klipper is ready again the page reloads", t is not None, t)
    P.idle()
    P.pg.wait_for_timeout(1500)   # the wait is what is tested: nothing may appear or be sent meanwhile
    ok("[restart ok] and no panel after it", banner(P) is None)
    ok("[restart ok] one request to Moonraker's endpoint, no G-code on top", [a for a in actions() if a[0].startswith(("printer/", "gcode:"))] == [("printer/firmware_restart", "")], actions())
    P.close()

    # ------------------------------------------------------------ 4. Klipper restart that fails: the panel comes back with the NEW error
    P = fresh(webhooks="shutdown", webhooks_msg=SHUT_MSG, restart_result="error", restart_result_msg=CFG_ERR)
    click(P, "Riavvia Klipper"); P.idle()
    ok("[restart fails] ring while restarting", (banner(P) or {}).get("loading") is True, banner(P))
    t = wait_for(P, lambda: (banner(P) or {}).get("tone") == "error" and not (banner(P) or {}).get("loading"), 20)
    bn = banner(P)
    ok("[restart fails] the panel is back, red, with the new error", t is not None and bn["message"] == CFG_ERR and bn["title"] == "Klipper segnala: ERROR", bn)
    ok("[restart fails] with the restart buttons again", bn and "Riavvia firmware" in bn["buttons"], bn and bn["buttons"])
    P.idle()
    seen = samples(P)
    after_click = [s for s in seen[seen.index(next(s for s in seen if s and s[1])) :]] if any(s and s[1] for s in seen) else []
    ok("[restart fails] the old message never showed again once the ring was up", all(not (s and s[3] == SHUT_MSG) for s in after_click), [s for s in after_click if s and s[3] == SHUT_MSG][:1])
    P.pg.wait_for_timeout(1500)   # the wait is what is tested: nothing may appear or be sent meanwhile
    ok("[restart fails] the page did not reload", not reloaded(P))
    ok("[restart fails] ring phases seen: loading then error", any(s and s[1] for s in seen) and any(s and s[0] == "error" and not s[1] for s in seen))
    P.shot_vp(f"{out}/restart_failed_phone.png")
    ok("[restart fails] no page errors", not errs(P), errs(P)[:2]); P.close()

    # ------------------------------------------------------------ 5. the endpoint refuses: G-code is the fallback; if that fails too, it says so
    P = fresh(webhooks="shutdown", webhooks_msg=SHUT_MSG, restart_refuse=500)
    click(P, "Riavvia firmware")
    t = wait_for(P, lambda: reloaded(P), 20)
    ok("[endpoint refuses] the G-code fallback restarts it anyway", t is not None and ("gcode:FIRMWARE_RESTART", "") in actions(), (t, actions()))
    P.close()
    P = fresh(webhooks="shutdown", webhooks_msg=SHUT_MSG, restart_refuse=500, gcode_refuse=True)
    click(P, "Riavvia firmware"); P.idle()
    bn = banner(P)
    P.pg.wait_for_timeout(1500)   # the wait is what is tested: nothing may appear or be sent meanwhile
    ok("[all refused] no ring, the old panel stays", bn and not bn["loading"] and bn["message"] == SHUT_MSG, bn)
    ok("[all refused] it says why", "Riavvio non riuscito" in " ".join(P.pg.locator(".toast").all_inner_texts()), P.pg.locator(".toast").all_inner_texts())
    ok("[all refused] nothing restarted", not reloaded(P)); P.close()

    # ------------------------------------------------------------ 6. Moonraker has no Klipper (disconnected)
    P = fresh(disconnected=True)
    bn = banner(P)
    ok("[disconnected] right after: ring + title 'Moonraker segnala: DISCONNECTED'", bn and bn["loading"] and bn["title"] == "Moonraker segnala: DISCONNECTED" and bn["tone"] == "neutral", bn)
    t = wait_for(P, lambda: not (banner(P) or {"loading": True})["loading"], 40)
    bn = banner(P)
    ok("[disconnected] after a while the explanation and the way out", t is not None and "klippy_uds_address" in (bn["text"] or "") and bn["buttons"] == ["Riavvia il servizio Klipper", "Log di Moonraker"], (t, bn))
    P.shot_vp(f"{out}/disconnected_phone.png")
    click(P, "Riavvia il servizio Klipper"); P.idle()
    ok("[disconnected] restart of the service shows the ring", (banner(P) or {}).get("loading") is True and "servizio Klipper" in banner(P)["title"], banner(P))
    t = wait_for(P, lambda: reloaded(P), 25)
    ok("[disconnected] and the page reloads when Klipper is back", t is not None and ("services/restart", "klipper") in actions(), (t, actions())); P.close()

    # ------------------------------------------------------------ 7. emergency stop, console line, Moonraker away
    P = fresh()
    P.pg.locator("button[aria-label='Arresto di emergenza']").click()
    t = wait_for(P, lambda: banner(P) is not None, 5)
    bn = banner(P)
    ok("[emergency stop] the panel appears within 2 s with Klipper's own message", t is not None and t <= 2 and bn and "M112" in (bn["message"] or ""), (t, bn))
    P.close()
    mock.reset(); P = Page(b, mock, 390, 844)
    sockets = []; P.pg.route_web_socket("**/websocket", lambda ws: sockets.append(ws)); P.goto("home")
    P.pg.route("**/server/gcode_store*", lambda r: r.fulfill(json={"result": {"gcode_store": []}}))   # the stored console would show the line too
    P.take_reqs(); wait_for(P, lambda: any(r["u"].startswith("/printer/info") for r in P.take_reqs()), 8)   # just after a read: the next is 4 s away
    mock.set(webhooks="shutdown", webhooks_msg=SHUT_MSG)
    sockets[-1].send(json.dumps({"jsonrpc": "2.0", "method": "notify_gcode_response", "params": ["!! Printer is shutdown"]}))   # as Moonraker does
    t = wait_for(P, lambda: banner(P) is not None, 8)
    ok("[console line] a shutdown line asks Klipper at once (panel within 2.5 s)", t is not None and t <= 2.5, t); P.close()
    P = fresh()
    mock.set(moonraker_down=True); P.pg.wait_for_timeout(7000)
    ok("[Moonraker away, nobody asked] no panel (it says nothing about Klipper)", banner(P) is None, banner(P))
    mock.set(moonraker_down=False); P.pg.wait_for_timeout(5000)
    ok("[Moonraker back] still no panel, no reload", banner(P) is None and not reloaded(P)); P.close()
    mock.reset(); P = Page(b, mock, 390, 844)
    sockets = []; P.pg.route_web_socket("**/websocket", lambda ws: sockets.append(ws)); P.goto("home")
    mock.set(moonraker_down=True); P.take_reqs(); sockets[-1].close(); P.pg.wait_for_timeout(10000)
    n = sum(r["u"].startswith("/printer/info") for r in P.take_reqs())
    # 6 s at 500 ms, then every 4 s; the reconnects that fail must not start the quick rhythm again
    ok("1.201.11: an open connection that drops: a quick look for 6 s, once", 8 <= n <= 15, n)
    mock.set(moonraker_down=False); P.close()

    # ------------------------------------------------------------ 8. SAVE_CONFIG restarts Klipper: ring, no reload, capabilities read again
    P = fresh()
    P.pg.locator("button[aria-label='Salva configurazione']").click(); P.idle()
    P.pg.get_by_role("button", name="Salva", exact=True).click(); P.idle()
    bn = banner(P)
    ok("[SAVE_CONFIG] ring at once", bn and bn["loading"] and bn["title"].startswith("Salvataggio e riavvio"), bn)
    P.take_reqs()
    t = wait_for(P, lambda: banner(P) is None, 20)
    ok("[SAVE_CONFIG] gone when Klipper is back", t is not None, t)
    P.idle()
    P.pg.wait_for_timeout(1500)   # the wait is what is tested: nothing may appear or be sent meanwhile
    ok("[SAVE_CONFIG] the page did not reload", not reloaded(P))
    ok("[SAVE_CONFIG] capabilities read again", any(r["u"].startswith("/printer/gcode/help") for r in P.take_reqs()))
    P.close()

    # ------------------------------------------------------------ 9. the power menu
    P = fresh()
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    sheet = P.pg.locator(".sheet-overlay--power")
    ok("[menu] opens", sheet.count() == 1)
    names = P.pg.locator(".svc-row__name").all_inner_texts()
    ok("[menu] services listed (klipper_mcu left out, sorted)", names == ["KlipperScreen", "Crowsnest", "Klipper", "Moonraker", "Sonar"], names)
    states = P.pg.locator(".svc-row__state").all_inner_texts()
    ok("[menu] states in Italian", states[0].startswith("in errore") and states[1].startswith("attivo") and states[4].startswith("fermo"), states)
    ok("1.188.3: [menu] a sub-state that repeats the state is not shown: no «attivo • running»", all("•" not in t and "running" not in t and "dead" not in t for t in states), states)
    P.close()
    P = fresh(services={"klipper": ["active", "running"], "moonraker": ["active", "running"], "crowsnest": ["active", "exited"], "sonar": ["activating", "auto-restart"], "a": ["activating", "start-pre"], "b": ["deactivating", "stop-sigterm"], "c": ["reloading", "reload"]})
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    states = P.pg.locator(".svc-row__state").all_inner_texts()
    ok("1.188.3: [menu] a sub-state that adds meaning is shown, translated (exited, auto-restart)", "attivo • terminato" in states and "in avvio • si riavvia" in states and "in avvio" in states and "in arresto" in states and "reloading" not in " ".join(states) and "in avvio • in avvio" not in states, states)
    P.close()
    P = fresh()
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    ok("[menu] Moonraker has no stop button, a stopped service offers start", P.pg.locator("button[aria-label='Ferma Moonraker']").count() == 0 and P.pg.locator("button[aria-label='Avvia Sonar']").count() == 1 and P.pg.locator("button[aria-label='Ferma Sonar']").is_disabled())
    sections = P.pg.locator(".power-sheet__label").all_text_contents()
    ok("[menu] sections Klipper / Servizi / Raspberry", sections == ["Klipper", "Servizi", "Raspberry"], sections)
    P.pg.screenshot(path=f"{out}/menu_phone.png")
    P.pg.locator("button[aria-label='Riavvia Crowsnest']").click(); P.idle()
    ok("[menu] a service restarts at once when nothing prints", ("services/restart", "crowsnest") in actions() and P.pg.locator(".confirm-overlay").count() == 0, actions())
    ok("[menu] the sheet closes after the action", P.pg.locator(".sheet-overlay--power").count() == 0)
    P.pg.evaluate("() => { document.querySelector('iframe').dataset.mark = 'old'; }")
    t = wait_for(P, lambda: P.pg.evaluate("() => document.querySelector('iframe').dataset.mark") is None, 12)
    ok("[menu] restarting the camera service loads the camera view again", t is not None, t)
    ok("[menu] no page errors", not errs(P), errs(P)[:2]); P.close()

    P = fresh()
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    P.pg.locator("button[aria-label='Ferma Sonar']").is_disabled()
    P.pg.locator("button[aria-label='Avvia Sonar']").click(); P.idle()
    ok("[menu] start of a stopped service", ("services/start", "sonar") in actions(), actions())
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    P.pg.locator("button[aria-label='Ferma Crowsnest']").click(); P.idle()
    ok("[menu] stop of a service", ("services/stop", "crowsnest") in actions(), actions())
    P.close()

    # a print is running: asked first
    P = fresh(printing=True)
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    click(P, "Riavvia Klipper", exact=False); P.idle()
    ok("[menu, printing] asks first and says the print will fail", P.pg.locator(".confirm-card").count() == 1 and "andrà persa" in P.pg.locator(".confirm-card").inner_text(), P.pg.locator(".confirm-card").all_inner_texts())
    P.pg.screenshot(path=f"{out}/confirm_printing_phone.png")
    click(P, "Annulla"); P.idle()
    P.pg.wait_for_timeout(1500)   # the wait is what is tested: nothing may appear or be sent meanwhile
    ok("[menu, printing] cancel: nothing sent", [a for a in actions() if a[0].startswith("printer/")] == [])
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    click(P, "Riavvia Klipper", exact=False); P.idle()
    P.pg.locator(".confirm-card").get_by_role("button", name="Riavvia", exact=True).click(); P.idle()
    ok("[menu, printing] confirmed: restart goes out, ring shows", ("printer/restart", "") in actions() and (banner(P) or {}).get("loading") is True, (actions(), banner(P)))
    P.close()

    # Moonraker restarting itself: its answer is cut, the ring waits, the page reloads
    P = fresh()
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    P.pg.locator("button[aria-label='Riavvia Moonraker']").click(); P.idle()
    bn = banner(P)
    ok("[Moonraker restart] ring 'Riavvio di Moonraker' (the cut answer is no failure)", bn and bn["loading"] and bn["title"] == "Riavvio di Moonraker...", bn)
    t = wait_for(P, lambda: reloaded(P), 30)
    ok("[Moonraker restart] reloads once Moonraker and Klipper are back", t is not None, t); P.close()

    # the Raspberry
    P = fresh()
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    click(P, "Riavvia il Raspberry", exact=False); P.idle()
    ok("[Raspberry reboot] always asks first", P.pg.locator(".confirm-card").count() == 1 and ("reboot", "") not in actions())
    P.pg.locator(".confirm-card").get_by_role("button", name="Riavvia", exact=True).click(); P.idle()
    wait_for(P, lambda: "Raspberry" in (banner(P) or {}).get("text", ""), 10)   # the ring first says it waits for Klipper
    bn = banner(P)
    ok("[Raspberry reboot] ring while the machine is away, with the right words", bn and bn["loading"] and bn["title"] == "Riavvio del Raspberry..." and "Raspberry" in (bn["text"] or ""), bn)
    P.pg.screenshot(path=f"{out}/reboot_phone.png")
    t = wait_for(P, lambda: reloaded(P), 40)
    ok("[Raspberry reboot] reloads when everything is back", t is not None, t); P.close()

    P = fresh()
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    click(P, "Spegni il Raspberry", exact=False); P.idle()
    P.pg.locator(".confirm-card").get_by_role("button", name="Spegni", exact=True).click(); P.idle()
    wait_for(P, lambda: (banner(P) or {}).get("title") == "Il Raspberry si sta spegnendo", 10)
    bn = banner(P)
    ok("[Raspberry shutdown] says it is shutting down, no ring", bn and not bn["loading"] and bn["title"] == "Il Raspberry si sta spegnendo", bn)
    ok("[Raspberry shutdown] request sent", ("shutdown", "") in actions())
    P.pg.screenshot(path=f"{out}/shutdown_host_phone.png"); P.close()

    # Klipper away: its controls are not offered, the services are
    P = fresh(disconnected=True)
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    sections = P.pg.locator(".power-sheet__label").all_text_contents()
    ok("[menu, no Klipper] the Klipper section is hidden", sections == ["Servizi", "Raspberry"], sections); P.close()

    # a restart in progress: its entries are greyed out
    P = fresh(webhooks="shutdown", webhooks_msg=SHUT_MSG)
    click(P, "Riavvia Klipper"); P.idle()
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    ok("[menu, restarting] Klipper entries disabled", P.pg.get_by_role("button", name="Riavvia Klipper", exact=False).first.is_disabled())
    P.close()

    # ------------------------------------------------------------ 1.201.6: the computer's top bar follows Klipper first
    for st, text, tone in (({"webhooks": "shutdown", "webhooks_msg": SHUT_MSG}, "Fermo", "danger"), ({"webhooks": "error", "webhooks_msg": "Option x is not valid"}, "Errore", "danger"),
                           ({"webhooks": "startup"}, "Avvio", "info"), ({"disconnected": True}, "Scollegato", "info")):
        P = fresh(1280, 900, **st)
        pill = P.pg.locator(".header-state")
        P.until("() => document.querySelector('.header-state') && !/Pronta/.test(document.querySelector('.header-state').innerText)", timeout=8000)
        got = (pill.inner_text() if pill.count() else "", pill.get_attribute("class") if pill.count() else "")
        ok("1.201.6: top bar with Klipper %s" % list(st.values())[0], got[0] == text and "oui-badge--" + tone in got[1], got)
        P.close()

    # 1.201.6: Moonraker (or KlippEye) stops answering with the page open: not «Ready» while the strip is up
    P = fresh(1280, 900)
    pill = lambda: (P.pg.locator(".header-state").inner_text(), P.pg.locator(".header-state").get_attribute("class"))
    strip = lambda: P.pg.locator("#live-banner[data-state=unreachable]").count()
    mock.set(moonraker_down=True)
    wait_for(P, strip, 12); P.pg.wait_for_timeout(300)
    ok("1.201.6: top bar with the printer silent", strip() == 1 and pill()[0] == "Scollegato" and "oui-badge--info" in pill()[1], (strip(), pill()))
    mock.set(moonraker_down=False)
    wait_for(P, lambda: not strip() and pill()[0] == "Pronta", 12)
    ok("... and back by itself when it answers", not strip() and pill()[0] == "Pronta", (strip(), pill()))
    P.close()

    # ------------------------------------------------------------ 10. layouts
    for w, h_, tag in ((360, 780, "360"), (390, 844, "390"), (1440, 900, "wide")):
        P = fresh(w, h_, webhooks="shutdown", webhooks_msg=SHUT_MSG)
        hdr = P.pg.evaluate("() => { const r = document.querySelector('.app-header__bar'); const kids = [...document.querySelectorAll('.app-header__actions > button')].map(b => b.getBoundingClientRect()); return { w: r.scrollWidth, cw: r.clientWidth, actions: kids.length, right: Math.max(...kids.map(k => k.right)), left: Math.min(...kids.map(k => k.left)), brandRight: document.querySelector('.app-header__brand').getBoundingClientRect().right }; }")
        ok(f"[header {tag}] 3 round buttons fit beside the brand", hdr["actions"] == 3 and hdr["w"] <= hdr["cw"] and hdr["left"] >= hdr["brandRight"] + 4 and hdr["right"] <= w, hdr)
        P.shot_vp(f"{out}/header_{tag}.png", vh=h_)
        P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
        P.pg.screenshot(path=f"{out}/menu_{tag}.png")
        ok(f"[menu {tag}] fits the screen", P.pg.evaluate("() => { const c = document.querySelector('.sheet-overlay--power .sheet-card').getBoundingClientRect(); return c.top >= 0 && c.bottom <= innerHeight && c.left >= 0 && c.right <= innerWidth; }"))
        ok(f"[page {tag}] no page errors", not errs(P), errs(P)[:2]); P.close()

    # ------------------------------------------------------------ 1.201.14: the System page with Moonraker away, a board lost
    card = lambda P, title: P.pg.locator(".sys-grid .oui-card", has_text=title)
    P = fresh(tab="sistema", wait=3000, moonraker_down=True)
    texts = [card(P, t).first.inner_text() for t in ("Host", "Aggiornamenti")]
    ok("1.201.14: Moonraker down: Host and Updates say why and offer «Riprova»", all("Moonraker non risponde" in t and "Riprova" in t for t in texts), texts)
    text = card(P, "MCU e firmware").inner_text()
    ok("... with no list of boards: no row and no badge, only «not known yet»", card(P, "MCU e firmware").locator(".mcu-row").count() == 0 and "non ancora noto" in text and "Scollegato" not in text and "Connesso" not in text, text)
    mock.set(moonraker_down=False)
    card(P, "Host").first.locator("[data-retry]").evaluate("e => e.click()")
    ok("... a retry that works shows the cards", wait_for(P, lambda: "CPU" in card(P, "Host").first.inner_text() and "moonraker" in card(P, "Aggiornamenti").first.inner_text(), 12) is not None, [card(P, t).first.inner_text() for t in ("Host", "Aggiornamenti")])
    P.close()
    P = fresh(tab="sistema", wait=3000, no_update_manager=True)
    text = card(P, "Aggiornamenti").first.inner_text()
    ok("1.201.14: without [update_manager] the Updates card says so, with no retry that cannot help", "[update_manager]" in text and "Riprova" not in text and "Caricamento" not in text, text)
    P.close()
    lost = "Lost communication with MCU 'EBBCan'\nOnce the underlying issue is corrected, use the\n\"FIRMWARE_RESTART\" command"
    for st, label in ((dict(webhooks="shutdown", webhooks_msg=lost), "Klipper says it lost EBBCan"), (dict(mcu_silent=["mcu EBBCan"]), "EBBCan reports no version")):
        P = fresh(tab="sistema", wait=3000, **st)
        rows = card(P, "MCU e firmware").locator(".mcu-row").all_inner_texts()
        ok("1.201.14: %s: it is not «Connected», the other board is" % label, len(rows) == 2 and "Scollegato" in rows[1] and "Connesso" in rows[0] and "Scollegato" not in rows[0], rows)
        P.close()

    P = fresh(tab="sistema", wait=3000, webhooks="startup", mcu_silent=["mcu EBBCan"])
    board = card(P, "MCU e firmware").locator(".mcu-row").nth(1)
    wait_for(P, lambda: "Scollegato" in board.inner_text(), 8)
    mock.set(webhooks="ready", mcu_silent=[])
    ok("1.201.14: Klipper ready again: the boards are read again", wait_for(P, lambda: "Connesso" in board.inner_text(), 15) is not None, board.inner_text())
    P.close()

    # ------------------------------------------------------------ 1.201.14: the power menu warns only for what stops a print
    P = fresh(printing=True, services={name: ["active", "running"] for name in ("klipper", "moonraker", "klippeye", "klippeye-notifier", "crowsnest")})
    warns = {}
    rows = ("Riavvia Klipper", "Riavvia firmware", "Riavvia il Raspberry", "Spegni il Raspberry")   # their words; the services' buttons have only a name
    services = ("Riavvia Klipper", "Riavvia Moonraker", "Riavvia Servizio KlippEye", "Riavvia Crowsnest", "Riavvia Notifiche KlippEye")
    for label, row_of_sheet in [(x, True) for x in rows] + [(x, False) for x in services]:
        P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
        sheet = P.pg.locator(".sheet-overlay--power")
        (sheet.get_by_text(label, exact=True) if row_of_sheet else sheet.locator("button[aria-label='%s']" % label)).click()
        P.idle()
        warns[label if row_of_sheet else "service: " + label] = "andrà persa" in P.pg.locator(".confirm-card").inner_text()
        click(P, "Annulla"); P.idle()
    quiet = [k for k, v in warns.items() if not v]
    ok("1.201.14: printing: the warning is for Klipper, firmware, its service and the Raspberry only", quiet == ["service: " + name for name in services[1:]], warns)
    P.close()

    # ------------------------------------------------------------ 1.201.21: a Moonraker that asks for a login
    for w, h in ((390, 844), (1440, 900)):
        P = fresh(w, h, wait=2600, moonraker_refuses=True)
        got = lambda: banner(P)
        wait_for(P, lambda: got() and "trusted_clients" in str(got()["text"]), 8)
        one = got() or {}
        ok("1.201.21: %d: a Moonraker that refuses is named, with what to add" % w,
           one.get("tone") == "warn" and "trusted_clients" in str(one.get("text")) and "127.0.0.1" in str(one.get("text")) and not one.get("buttons") and P.pg.locator(".auth-screen").count() == 0, one)
        mock.set(moonraker_refuses=False)
        ok("... and the banner goes when Moonraker lets it in", wait_for(P, lambda: banner(P) is None, 8) is not None, banner(P))
        P.close()
    # ------------------------------------------------------------ 1.201.22: the Raspberry as a second board, a named instance
    P = fresh(printing=True, services={name: ["active", "running"] for name in ("klipper", "klipper-voron", "klipper_mcu", "klipper-mcu", "moonraker")})
    P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
    sheet = P.pg.locator(".sheet-overlay--power")
    offered = sheet.locator(".svc-row__name").all_inner_texts()
    ok("1.201.22: Klipper's own helper is not offered, in either spelling", offered == ["Klipper", "Klipper-voron", "Moonraker"], offered)
    sheet.locator("button[aria-label='Riavvia Klipper-voron']").click(); P.idle()
    ok("... restarting an instance with a name during a print warns", "andrà persa" in P.pg.locator(".confirm-card").inner_text(), P.pg.locator(".confirm-card").inner_text())
    P.close()

    # ------------------------------------------------------------ 1.201.22: the print's state not read yet
    def unread(st):
        mock.reset()
        if st: mock.set(**st)
        P = Page(b, mock, 390, 844)
        P.pg.route("**/printer/objects/query?print_stats*", lambda r: r.abort())
        P.goto("home", 2000)
        P.pg.locator("button[aria-label='Alimentazione e servizi']").click(); P.idle()
        return P
    P = unread({})
    P.pg.locator(".sheet-overlay--power").get_by_text("Riavvia Klipper", exact=True).click(); P.idle()
    card_ = P.pg.locator(".confirm-card")
    ok("1.201.22: the print's state not read yet: «Klipper restart» asks first", card_.count() == 1 and "Non riesco a sapere" in card_.inner_text() and not actions(), (card_.count() and card_.inner_text(), actions()))
    P.close()
    P = unread(dict(webhooks="shutdown", webhooks_msg="Lost communication with MCU 'mcu'"))
    P.pg.locator(".sheet-overlay--power").get_by_text("Riavvia Klipper", exact=True).click(); P.idle()
    ok("... Klipper known to be off: it restarts without a question, as before", wait_for(P, lambda: actions(), 6) is not None and P.pg.locator(".confirm-card").count() == 0, (actions(), P.pg.locator(".confirm-card").count()))
    P.close()

    # ------------------------------------------------------------ 1.201.22: the computer's Updates card
    P = fresh(1440, 900, tab="sistema", wait=3000, moonraker_down=True)
    updates = P.pg.locator(".desk-system .oui-card").filter(has_text="Aggiornamenti").first
    ok("1.201.22: computer, Moonraker down: the Updates card offers «Riprova»", "Riprova" in updates.inner_text(), updates.inner_text())
    mock.set(moonraker_down=False)
    if updates.locator("[data-retry]").count():
        updates.locator("[data-retry]").evaluate("e => e.click()")
    check_ = updates.locator("[data-update-check]")
    ok("... and it loads", wait_for(P, lambda: check_.count() == 1, 12) is not None, updates.inner_text())
    held = []
    P.pg.route("**/machine/update/status*", lambda r: held.append(r))   # the check reads it again: held, the check goes on
    if check_.count():
        check_.click()
        ok("... while «Check» runs it says so and «Update all» waits", wait_for(P, lambda: "Controllo" in check_.inner_text() and updates.get_by_role("button", name="Aggiorna tutto").is_disabled(), 8) is not None, updates.inner_text())
        wait_for(P, lambda: held, 20)
    for r in held: r.continue_()
    P.close()

    b.close()
print("\nFAILS:", FAILS if FAILS else "none")
sys.exit(1 if FAILS else 0)
