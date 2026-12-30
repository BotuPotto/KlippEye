"""Settings -> Printer functions (1.18.0, roadmap phase 5b): what the buttons that use the printer's own macros do.
The mock printer is the VzBot: a neopixel strip LUCI driven by a klipper-led_effect effect and switched by LUCI_ON / LUCI_OFF,
a CLEAN_NOZZLE macro, no park / load / unload macros.
Usage: functions_test.py <html> <outdir> <port>"""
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


def stored():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/db").read())["db"].get("klippeye/settings") or {}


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


def fresh(b, tab="controllo", reset=True, **st):
    if reset: mock.reset()
    if st: mock.set(**st)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    to_tab(P, tab)
    return P


def to_tab(P, tab):
    P.pg.goto(mock.base + "/")
    P.pg.evaluate("(t) => localStorage.setItem('ke_current_tab', t)", tab)
    P.pg.reload(); P.pg.wait_for_timeout(2200)


def body(P):
    return P.pg.locator(".drawer__body").inner_text()


def open_page(P):
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.locator('.set-entry[data-page="functions"]').click(); P.settle(700)


def group(P, fid):
    return P.pg.locator('[data-fold="%s"]' % fid)


def unfold(P, fid):
    """1.56: every function is a row that opens; opens it (if closed)."""
    head = P.pg.locator('[data-fold="%s"] > .fn-fold__head' % fid)
    head.scroll_into_view_if_needed()
    if head.get_attribute("aria-expanded") != "true":
        head.click(); P.settle(450)


with sync_playwright() as p:
    b = p.chromium.launch()

    # ------------------------------------------------------------------ what is found by itself
    P = fresh(b)
    buttons = P.pg.locator("[data-function]").evaluate_all("els => els.map(e => e.dataset.function)")
    ok("Automatic: only what the printer has gets a button (CLEAN_NOZZLE -> Wipe; no park / load / unload macros)", buttons == ["wipe"], buttons)
    P.pg.locator('[data-function="wipe"]').click(); P.settle(500)
    ok("... and the button runs the macro that was found", wait_until(lambda: "CLEAN_NOZZLE" in state()["gcode_log"]), state()["gcode_log"][-3:])
    to_tab(P, "home")
    ok("the light button is there (LUCI_ON / LUCI_OFF found)", P.pg.locator(".light-btn").count() == 1)
    mock.set(light=0); P.settle(2500)
    ok("the light button reads the strip and its effect: off when the effect stops (whoever stopped it)", "is-on" not in (P.pg.locator(".light-btn").get_attribute("class") or ""))
    mock.set(light=1); P.settle(2500)
    ok("... on as soon as the effect runs again (switched from another interface, a screen on the printer, the console...)", "is-on" in (P.pg.locator(".light-btn").get_attribute("class") or ""))

    # ------------------------------------------------------------------ the page
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    entry = P.pg.locator('.set-entry[data-page="functions"]')
    ok("the menu has 'Funzioni della stampante', marked 'Da controllare'", entry.count() == 1 and "Da controllare" in entry.inner_text(), entry.inner_text() if entry.count() else "")
    entry.click(); P.settle(700)
    text = body(P)
    ok("the page asks to check; every function is a closed row with what it does in a few words", "controlla ogni funzione" in text and P.pg.locator('.fn-fold__head[aria-expanded="true"]').count() == 0
       and P.pg.locator("[data-fold]").count() == 7 and "LUCI_ON / LUCI_OFF" in group(P, "light-m-luci-on").inner_text() and "CLEAN_NOZZLE" in P.pg.locator('[data-summary="wipe"]').inner_text()
       and "non trovata" in P.pg.locator('[data-summary="park"]').inner_text(), text[:900])
    cut = P.pg.evaluate("() => [...document.querySelectorAll('.fn-fold__summary')].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent)")
    ok("1.208.1: ... and those words are never cut on a phone", not cut, cut)
    P.shot(out + "/functions_page.png")
    unfold(P, "light-m-luci-on")
    ok("... the light opened: what it found, read on neopixel LUCI and its effect", "neopixel LUCI" in group(P, "light-m-luci-on").inner_text() and "del suo effetto" in group(P, "light-m-luci-on").inner_text(), group(P, "light-m-luci-on").inner_text())
    now = P.pg.locator('[data-now="light-m-luci-on"]').inner_text()
    ok("1.208.2: ... the sentence starts with a capital, and one effect is «1 effetto»", now.startswith("Comandata") and "(1 effetto)" in group(P, "light-m-luci-on").inner_text(), now)
    P.pg.set_viewport_size({"width": 320, "height": 844}); P.settle(300)
    icon = P.pg.evaluate("() => { const s = document.querySelector('[data-create=\"light\"] svg'); return [s.clientWidth, s.clientHeight]; }")
    ok("1.208.2: a button's icon keeps its size beside a long label (320 px)", icon == [16, 16], icon)
    P.pg.set_viewport_size({"width": 390, "height": 844}); P.settle(300)
    unfold(P, "park"); unfold(P, "wipe")
    ok("... park: nothing found, the button is not shown; wipe: CLEAN_NOZZLE", "Niente trovato" in P.pg.locator('[data-now="park"]').inner_text() and "CLEAN_NOZZLE" in P.pg.locator('[data-now="wipe"]').inner_text())

    # park -> macro PARK_TEST
    group(P, "park").locator(".oui-chip", has_text="Macro").click(); P.settle(300)
    said = [P.pg.locator('[data-now="park"]').inner_text(), P.pg.locator('[data-summary="park"]').inner_text()]
    ok("1.208.2: «Macro» with no macro yet: it says that nothing is chosen (it was «Esegue la macro .»)", said == ["Ancora niente di scelto: il pulsante non compare.", "Macro · ancora da scegliere"], said)
    field = P.pg.locator('[data-macro="park"]')
    field.fill("park_test"); field.blur(); P.settle(600)
    ok("park -> macro: typed in lower case, kept as PARK_TEST, saved in the shared settings", wait_until(lambda: stored().get("functions", {}).get("park") == {"mode": "macro", "macro": "PARK_TEST", "gcode": ""}), stored().get("functions"))
    ok("... the page says it runs PARK_TEST", "PARK_TEST" in P.pg.locator('[data-now="park"]').inner_text())

    # 1.69: the arrow lists Klipper's macros (all of them, even with a name already written) and a tap chooses one
    P.pg.locator('[data-macro-pick="park"]').click(); P.settle(400)
    names = [t.strip() for t in P.pg.locator('[data-macro-list="park"] .oui-menu__title').all_inner_texts()]
    ok("1.69: the arrow opens Klipper's macros, all of them", len(names) >= 3 and "CLEAN_NOZZLE" in names, names)
    P.pg.locator('[data-macro-list="park"] .oui-menu__item', has_text="CLEAN_NOZZLE").click(); P.settle(600)
    ok("... a tap on one writes it and saves it", P.pg.locator('[data-macro="park"]').input_value() == "CLEAN_NOZZLE" and wait_until(lambda: stored().get("functions", {}).get("park", {}).get("macro") == "CLEAN_NOZZLE"), stored().get("functions", {}).get("park"))
    field.fill("PARK_TEST"); field.blur(); P.settle(600)
    ok("... the row's few words follow", "Macro · PARK_TEST" in P.pg.locator('[data-summary="park"]').inner_text(), P.pg.locator('[data-summary="park"]').inner_text())

    # load -> G-code written in the editor
    unfold(P, "load")
    group(P, "load").locator(".oui-chip", has_text="G-code").click(); P.settle(300)
    P.pg.locator('[data-edit-gcode="load"]').click(); P.settle(600)
    ok("G-code: the dashboard's editor opens over the page", P.pg.locator(".screen--editor .cm-editor").count() == 1 and P.pg.locator(".editor-save").count() >= 1)
    ok("... with only 'Salva' (no 'Salva e riavvia': this text is not a file)", P.pg.locator(".editor-save", has_text="riavvia").count() == 0)
    P.pg.evaluate("(t) => { const v = CM.EditorView.findFromDOM(document.querySelector('.screen--editor .cm-editor')); v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: t } }); }", "M109 S220\nG1 E50 F300")
    P.pg.locator(".editor-save").first.click(); P.settle(900)
    ok("... saving keeps the G-code in the settings and closes the editor", wait_until(lambda: stored().get("functions", {}).get("load", {}).get("gcode") == "M109 S220\nG1 E50 F300") and P.pg.locator(".editor-save").count() == 0, stored().get("functions", {}).get("load"))

    # unload -> create a macro
    unfold(P, "unload")
    P.pg.locator('[data-create="unload"]').scroll_into_view_if_needed()
    P.pg.locator('[data-create="unload"]').click(); P.settle(800)
    ok("create a macro: the proposed KLIPPEYE_UNLOAD_FILAMENT opens in the editor", "KLIPPEYE_UNLOAD_FILAMENT" in P.pg.evaluate("() => CM.EditorView.findFromDOM(document.querySelector('.screen--editor .cm-editor')).state.doc.toString()"))
    P.pg.locator(".editor-save").first.click(); P.settle(1200)
    ok("... saved by the backend into klippeye_macros.cfg, and the function now uses it", wait_until(lambda: "KLIPPEYE_UNLOAD_FILAMENT" in state()["pm_macros"]) and wait_until(lambda: stored().get("functions", {}).get("unload", {}).get("macro") == "KLIPPEYE_UNLOAD_FILAMENT"), (state()["pm_macros"].keys(), stored().get("functions", {}).get("unload")))
    ok("... the page says Klipper must restart, with the button", wait_until(lambda: P.pg.locator('[data-restart="1"]').count() == 1), body(P)[:400])
    mock.set(restart_refuse=500)
    P.pg.locator('[data-restart="1"]').click()
    ok("1.201.8: «Restart Klipper now» refused: it says so and the button stays", wait_until(lambda: "Non riuscito: refused (mock)" in P.pg.evaluate("() => document.body.innerText")) and wait_until(lambda: P.pg.locator('[data-restart="1"]').count() == 1), body(P)[-400:])
    mock.set(restart_refuse=0)
    P.pg.locator('[data-restart="1"]').click(); P.settle(500)
    ok("... 'Riavvia Klipper adesso' restarts Klipper", wait_until(lambda: any("firmware_restart" in str(a) for a in state()["actions"])), state()["actions"][-3:])

    # 1.209.0: pause at a layer: the two macros
    unfold(P, "layerpause")
    make = P.pg.locator('[data-create="layer_pause"]')
    ok("1.209.0: «Pausa a un layer» is a row among the buttons; without the macros it offers to create them", "Le macro mancano" in group(P, "layerpause").inner_text() and make.count() == 1, group(P, "layerpause").inner_text())
    make.scroll_into_view_if_needed()
    make.click(); P.settle(800)
    ok("... the proposed SET_PAUSE_AT_LAYER opens in the editor", "SET_PAUSE_AT_LAYER" in P.pg.evaluate("() => CM.EditorView.findFromDOM(document.querySelector('.screen--editor .cm-editor')).state.doc.toString()"))
    P.pg.locator(".editor-save").first.click(); P.settle(1200)
    ok("... saved into klippeye_macros.cfg", wait_until(lambda: "SET_PAUSE_AT_LAYER" in state()["pm_macros"]), list(state()["pm_macros"]))
    again = P.pg.locator('[data-fold="layerpause"] button', has_text="Apri nell'editor")
    ok("1.209.0: KlippEye's own macros can be opened again in the editor", wait_until(lambda: again.count() == 1) and "Crea le macro" not in group(P, "layerpause").inner_text(), group(P, "layerpause").inner_text())
    if again.count():
        again.scroll_into_view_if_needed()
        again.click(); P.settle(800)
        ok("... with the saved text", "made by KlippEye" in P.pg.evaluate("() => CM.EditorView.findFromDOM(document.querySelector('.screen--editor .cm-editor')).state.doc.toString()"))
        P.pg.locator(".editor-save").first.click(); P.settle(1200)

    # wipe -> off
    group(P, "wipe").locator(".oui-chip", has_text="Non usata").click(); P.settle(400)
    ok("wipe -> Off", wait_until(lambda: stored().get("functions", {}).get("wipe", {}).get("mode") == "off"))

    # the filament change
    fil = group(P, "filament")
    unfold(P, "filament")
    ok("filament: no sensor in this printer (the switch says so and is off)", "Nessun sensore del filamento" in fil.inner_text())
    ok("1.143.0: filament: the printer's macros are not offered as announcers (Klipper would not start), the note says what to do", fil.locator(".fn-wraps-fold").count() == 0 and fil.locator('[data-wrap]').count() == 0 and "{action_respond_info(" in fil.inner_text() and "Una macro tua non si può annunciare" in fil.inner_text(), fil.inner_text()[:600])
    ph = P.pg.locator('[data-phrases="1"]')
    ph.fill("Cambio filamento!\n  M600 in corso  "); ph.blur(); P.settle(700)
    ok("filament: console lines kept one per line, trimmed (the notification service reads them)", wait_until(lambda: stored().get("functions", {}).get("filament", {}).get("phrases") == ["Cambio filamento!", "M600 in corso"]), stored().get("functions", {}).get("filament"))

    # confirm
    P.pg.locator('[data-reviewed="1"]').scroll_into_view_if_needed()
    P.pg.locator('[data-reviewed="1"]').click(); P.settle(600)
    ok("'Va tutto bene': reviewed, the reminder goes away", wait_until(lambda: stored().get("functions", {}).get("reviewed") is True) and P.pg.locator(".fn-review").count() == 0)
    P.shot(out + "/functions_done.png")
    P.pg.click('button[aria-label="Indietro"]'); P.settle(500)
    ok("... and the menu line no longer says 'Da controllare'", "Da controllare" not in P.pg.locator('.set-entry[data-page="functions"]').inner_text(), P.pg.locator('.set-entry[data-page="functions"]').inner_text())
    P.close()

    # ------------------------------------------------------------------ the buttons follow the settings
    P = fresh(b, reset=False)
    buttons = P.pg.locator("[data-function]").evaluate_all("els => els.map(e => e.dataset.function)")
    ok("Control page: park (PARK_TEST), load (G-code), unload (the created macro); wipe off", buttons == ["park", "load", "unload"], buttons)
    P.pg.locator('[data-function="load"]').click(); P.settle(600)
    ok("... load sends the G-code written in the editor", wait_until(lambda: "M109 S220\nG1 E50 F300" in state()["gcode_log"]), state()["gcode_log"][-3:])
    P.pg.locator('[data-function="park"]').click(); P.settle(600)
    ok("... park sends PARK_TEST", wait_until(lambda: "PARK_TEST" in state()["gcode_log"]), state()["gcode_log"][-3:])
    P.close()

    # ------------------------------------------------------------------ the light switched directly on the strip
    P = fresh(b, "home", reset=False)
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.locator('.set-entry[data-page="functions"]').click(); P.settle(700)
    item = P.pg.locator('[data-light-item="m-luci-on"]')
    unfold(P, "light-m-luci-on")
    ok("1.37: the light found by itself is in the list (LUCI_ON / LUCI_OFF, read on neopixel LUCI)", item.count() == 1 and "LUCI_ON / LUCI_OFF" in item.inner_text() and "neopixel LUCI" in item.inner_text(), item.inner_text() if item.count() else "")
    group(P, "light-m-luci-on").locator(".oui-chip", has_text="Uscita").click(); P.settle(300)
    item.locator('[data-light-select="object"]').click(); P.settle(300); P.pg.locator('.oui-menu [data-value="neopixel LUCI"]').click(); P.settle(600)
    ok("light -> Output: neopixel LUCI, switched with Klipper's commands", "Comandata direttamente su neopixel LUCI" in P.pg.locator('[data-now="light-m-luci-on"]').inner_text(), P.pg.locator('[data-now="light-m-luci-on"]').inner_text())
    ok("... the list is now the person's (kept in the shared settings)", wait_until(lambda: stored().get("functions", {}).get("lights", {}).get("configured") is True and stored()["functions"]["lights"]["items"][0]["mode"] == "object"), stored().get("functions", {}).get("lights"))
    P.pg.click('.drawer button[aria-label="Chiudi"]'); P.settle(600)
    mock.set(light=1); P.settle(2200)
    P.pg.locator(".light-btn").click(); P.settle(1200)
    log = state()["gcode_log"]
    ok("... the button stops the effects on the strip and sets it to 0 (no macro needed)", any('STOP_LED_EFFECTS LEDS="neopixel:LUCI"' in g and "SET_LED LED=LUCI RED=0" in g for g in log), log[-3:])
    P.close()

    # ------------------------------------------------------------------ everything off
    P = fresh(b, "home")
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.locator('.set-entry[data-page="functions"]').click(); P.settle(700)
    unfold(P, "light-m-luci-on")
    P.pg.locator('[data-light-item="m-luci-on"] button[aria-label^="Rimuovi"]').click(); P.settle(400)
    P.pg.locator(".confirm-card").get_by_role("button", name="Rimuovi", exact=True).click(); P.settle(600)
    P.pg.click('.drawer button[aria-label="Chiudi"]'); P.settle(600)
    ok("the only light removed: no light button", P.pg.locator(".light-btn").count() == 0)
    overflow = P.pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    ok("no horizontal scrolling", overflow <= 0, overflow)
    P.close()
    # 1.201.13: a macro's name typed and the menu closed with Escape is kept
    P = fresh(b)
    open_page(P); unfold(P, "park")
    group(P, "park").locator(".oui-chip", has_text="Macro").click(); P.settle(300)
    P.pg.locator('[data-macro="park"]').fill("MY_PARK")
    P.pg.wait_for_timeout(1500); P.take_reqs()
    P.pg.keyboard.press("Escape")
    ok("1.201.13: a macro field typed, then Escape: saved", wait_until(lambda: (stored().get("functions", {}).get("park") or {}).get("macro") == "MY_PARK"), stored().get("functions", {}).get("park"))
    P.pg.wait_for_timeout(1500)
    writes = [r for r in P.take_reqs() if r["m"] == "POST" and "MY_PARK" in str(r["b"])]
    ok("... with one write to Moonraker", len(writes) == 1, len(writes))
    P.close()

    # 1.201.22: a console line of the filament change typed and the menu closed with Escape is kept
    P = fresh(b)
    open_page(P); unfold(P, "filament")
    P.pg.locator('[data-phrases="1"]').fill("Filamento finito sul serio")
    P.pg.keyboard.press("Escape")
    ok("1.201.22: a console line typed, then Escape: saved", wait_until(lambda: (stored().get("functions", {}).get("filament") or {}).get("phrases") == ["Filamento finito sul serio"]), stored().get("functions", {}).get("filament"))
    P.close()

    P = fresh(b, layer_macros=True)
    open_page(P); unfold(P, "layerpause")
    ok("1.209.0: a printer with the macros: the row says so, nothing to create or open", "La stampante ha le macro" in group(P, "layerpause").inner_text() and group(P, "layerpause").locator(".fn-fold__body button").count() == 0, group(P, "layerpause").inner_text())
    P.ctx.close()
    b.close()

print("\nFAILS:", FAILS if FAILS else "none")
sys.exit(1 if FAILS else 0)
