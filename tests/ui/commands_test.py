"""1.201.8: a command says what happened. A refusal shows Klipper's words and no success message, an accepted command is
sent once and says so (also while Klipper is still working), Pause / Resume / Cancel wait visibly, the fan and the
temperature window send only what was meant. Against the mock.
Usage: commands_test.py <html> <outdir> <port>"""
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
NO = "Klipper dice no (mock)"
REFUSED = "Non riuscito: " + NO
MACROS = ["LOAD_FILAMENT", "UNLOAD_FILAMENT", "PARK"]


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())


def fresh(b, tab="controllo", w=390, h=844, wait=2400, wide=False, **st):
    mock.reset()
    if st:
        mock.set(**st)
    P = Page(b, mock, w, h, wide_font=wide)
    P.goto(tab, wait)
    return P


SHOWN = ".toast:not(.toast--notice), .toast--notice.is-visible"   # the small pill stays on the page, faded out


def toasts(P):
    return " | ".join(P.pg.locator(SHOWN).all_inner_texts())


def seen(P, ms):
    """Every message shown in the next `ms` ms."""
    all_ = set()
    end = time.time() + ms / 1000.0
    while time.time() < end:
        all_.update(P.pg.locator(SHOWN).all_inner_texts())
        P.pg.wait_for_timeout(100)
    return " | ".join(all_)


def extrude(P):
    P.pg.get_by_role("button", name="Estrudi").click()


def macro(P):
    P.pg.locator('[data-macro-card="all"] .macro-run, [data-macro-card="all"] .macro-split-run').first.click()


def mesh(P):
    P.pg.locator('.mesh-card [data-profile="adaptive"]').get_by_role("button", name="Carica").click()


def pin(P):
    P.pg.locator('[data-pin="relay"] [role=switch]').click()


def home(P):
    P.pg.locator(".home-btn").first.click()


def park(P):
    pad = P.pg.locator(".jog-pad").first
    pad.scroll_into_view_if_needed()
    box = pad.bounding_box()
    P.pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    P.pg.mouse.down()
    P.pg.wait_for_timeout(900)
    P.pg.mouse.up()


def cool(P):
    P.pg.locator("[data-cool-down]").click()


def vibrations(P):
    if not P.pg.locator("[data-speeds-make]").count():
        P.pg.locator(".header-btn--menu").click()
        P.pg.wait_for_selector(".drawer")
        P.pg.wait_for_timeout(450)
        P.pg.locator('.set-entry[data-page="motion"]').click()
    P.pg.locator("[data-speeds-make]").click()
    P.pg.locator(".confirm-card .oui-btn--primary").click()


# name, the tab, the command Klipper gets, the tap, what a success says, extra mock state
COMMANDS = [
    ("extrude", "controllo", "G91", extrude, "Estrudi 5 mm", {}),
    ("a macro", "controllo", None, macro, None, {}),
    ("a mesh action", "controllo", "BED_MESH_PROFILE", mesh, "adaptive", {"mesh": True}),
    ("a pin", "controllo", "SET_PIN", pin, None, {"extra_devices": True}),
    ("park", "home", "PARK", park, "Parcheggia", {"extra_commands": MACROS}),
    ("home", "home", "G28", home, "G28", {}),
    ("turn off the heaters", "home", "TURN_OFF_HEATERS", cool, "Riscaldatori spenti", {"extra_temps": True}),
    ("the vibration profile", "home", "CREATE_VIBRATIONS_PROFILE", vibrations, "Creo il profil", {"shaketune": True}),
]

with sync_playwright() as p:
    b = p.chromium.launch()

    for name, tab, cmd, tap, said, st in COMMANDS:
        P = fresh(b, tab, **st)
        before = len(mock.gcode())
        if cmd is None:   # the first macro of the card, whatever its name: found by sending it once
            tap(P)
            P.pg.wait_for_timeout(600)
            cmd = mock.gcode()[before].split()[0]
            said = cmd
            P.pg.wait_for_timeout(2500)
            before = len(mock.gcode())
        P.pg.route("**/server/gcode_store**", lambda r: r.abort())   # the next read would replace what the page wrote itself
        P.pg.wait_for_timeout(600)
        mock.set(gcode_fail={cmd.upper(): NO})
        tap(P)
        shown = seen(P, 1500)
        ok("1.201.8: %s refused: «Failed: » with Klipper's words" % name, REFUSED in shown, (shown, mock.gcode()[before:]))
        ok("... and no success message", not said or said not in shown.replace(REFUSED, ""), shown)
        ok("... and no «ok» nobody said in the console", "ok" not in P.pg.locator(".log-msg.log--dim").all_inner_texts(), P.pg.locator(".log-msg").all_inner_texts()[-4:])
        mock.set(gcode_fail={})
        P.pg.wait_for_timeout(4500)   # the refusal's message is gone
        before = len(mock.gcode())
        tap(P)
        shown = seen(P, 1200)
        P.until("() => true")
        sent = [g for g in mock.gcode()[before:] if g.upper().startswith(cmd.upper())]
        ok("... accepted: one request" + (" and the success message" if said else ""), len(sent) == 1 and (not said or said in shown) and "Non riuscito" not in shown, (mock.gcode()[before:], shown))
        P.close()

    # Klipper still working: the message within a second, one request
    P = fresh(b, gcode_delay={"G91": 3})
    before = len(mock.gcode())
    extrude(P)
    t0 = time.time()
    P.pg.locator(".toast", has_text="Estrudi 5 mm").first.wait_for(timeout=2500)
    ok("1.201.8: answered after 3 s: the message within a second", time.time() - t0 < 1.5, time.time() - t0)
    shown = seen(P, 4500)
    ok("... no second message once the answer is in, one request", P.pg.locator(".toast", has_text="Estrudi 5 mm").filter(visible=True).count() == 0 and len(mock.gcode()) == before + 1, (shown, mock.gcode()[before:]))
    P.close()

    # ------------------------------------------------------------------ Pause, Resume, Cancel
    for w, wide_w in ((320, 700), (1440, 900)):
        P = fresh(b, "home", w, wide_w, wide=True, printing=True, gcode_delay={"PAUSE": 3, "RESUME": 3, "CANCEL_PRINT": 3})
        pg = P.pg
        pause = pg.get_by_role("button", name="Pausa", exact=True).first.element_handle()
        cancel = pg.locator("button.oui-hold", has_text="Annulla stampa").first.element_handle()
        pause.click()
        pg.wait_for_timeout(300)
        ok("1.201.8: %d px: Pause says «Pausa…» and is disabled" % w, pause.inner_text().strip() == "Pausa…" and pause.is_disabled(), pause.inner_text())
        pause.click(force=True)
        pg.wait_for_timeout(200)
        ok("... its text fits", pause.evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
        mock.set(print_state="paused", paused=True)
        ok("... the new state ends the wait: «Riprendi»", P.until("e => e.textContent.trim() === 'Riprendi' && !e.disabled", pause, 6000), pause.inner_text())
        ok("... one PAUSE only", mock.gcode().count("PAUSE") == 1, mock.gcode())
        pg.wait_for_timeout(2500)
        pause.click()
        pg.wait_for_timeout(300)
        ok("... Resume says «Riprendo…»", pause.inner_text().strip() == "Riprendo…" and pause.is_disabled() and pause.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), pause.inner_text())
        ok("... the answer ends the wait", P.until("e => !e.disabled", pause, 6000), pause.inner_text())
        cancel.focus()
        pg.keyboard.press("Enter")
        pg.locator(".confirm-card .oui-btn--danger").click()
        pg.wait_for_timeout(400)
        ok("... Cancel says «Annullo…» and is disabled", "Annullo…" in cancel.inner_text() and cancel.is_disabled() and cancel.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), cancel.inner_text())
        ok("... the answer ends the wait, one CANCEL_PRINT", P.until("e => !e.disabled", cancel, 6000) and mock.gcode().count("CANCEL_PRINT") == 1, mock.gcode())
        P.close()

    # ------------------------------------------------------------------ the fan
    P = fresh(b, "home")
    pg = P.pg
    lock = pg.locator(".fan-lock").first
    lock.scroll_into_view_if_needed()
    lock.click()
    slider = pg.locator(".fan-row .slider").first
    slider.scroll_into_view_if_needed()
    box = slider.bounding_box()
    before = len(mock.gcode())
    slider.dispatch_event("pointerdown", {"clientX": box["x"] + 20, "clientY": box["y"] + 5, "pointerId": 1, "bubbles": True})
    slider.dispatch_event("pointermove", {"clientX": box["x"] + 60, "clientY": box["y"] + 5, "pointerId": 1, "bubbles": True})
    slider.dispatch_event("pointercancel", {"pointerId": 1, "bubbles": True})
    pg.mouse.click(10, 300)
    pg.wait_for_timeout(600)
    ok("1.201.8: a drag the browser interrupts, then a tap elsewhere: nothing sent", mock.gcode()[before:] == [], mock.gcode()[before:])
    field = pg.locator(".fan-value__input").first
    pg.locator(".fan-value").first.click(position={"x": 66, "y": 20})
    ok("1.208.2: a tap on the «%» of a fan's box writes in it", field.evaluate("(e) => e === document.activeElement"))
    pg.keyboard.type("80")
    pg.wait_for_timeout(400)
    ok("... typing 80 sends nothing yet", mock.gcode()[before:] == [], mock.gcode()[before:])
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(600)
    ok("... Enter sends one command", len(mock.gcode()[before:]) == 1, mock.gcode()[before:])
    before = len(mock.gcode())
    field.fill("")
    field.blur()
    pg.wait_for_timeout(600)
    ok("... an empty box left: nothing sent", mock.gcode()[before:] == [], mock.gcode()[before:])
    # 1.201.16: the 10 s lock disables the box; a number half typed then must not go out («8» meaning to type 80)
    for silent in (False, True):
        if silent:  # an older Chromium (141 does) says nothing when the box that has the focus gets disabled
            pg.evaluate("() => ['blur', 'focusout'].forEach((name) => addEventListener(name, (e) => e.target.disabled && e.stopImmediatePropagation(), true))")
        if not field.is_enabled():
            lock.click()
        field.click()
        pg.keyboard.type("8")
        pg.wait_for_function("e => e.disabled", arg=field.element_handle(), timeout=14000)
        pg.wait_for_timeout(600)
        ok("1.201.16: the lock fires with «8» half typed%s: nothing is sent, the box shows the fan's speed again" % (", in a browser that does not tell" if silent else ""), field.is_disabled() and mock.gcode()[before:] == [] and field.input_value() != "8", (mock.gcode()[before:], field.input_value()))

    def faster(route):
        answer = route.fetch()
        body = answer.json()
        for name, fan in body["result"]["status"].items():
            if name == "fan":
                fan["speed"] = 0.73
        route.fulfill(response=answer, json=body)
    pg.route("**/printer/objects/query*", faster)
    ok("... and follows the printer again", P.until("e => e.value === '73'", field.element_handle(), 15000), field.input_value())
    P.close()

    # ------------------------------------------------------------------ the temperature window
    P = fresh(b, "home")
    pg = P.pg
    pg.locator(".heater-tile").first.click()
    field = pg.locator(".modal-input")
    button = pg.locator(".modal-card").get_by_role("button", name="Imposta")
    before = len(mock.gcode())
    for value, label in (("", "an empty box"), ("999", "a number over max_temp"), ("-1", "a negative one")):
        field.fill(value)
        ok("1.201.8: %s keeps «Set» disabled" % label, button.is_disabled())
    field.fill("")
    field.press_sequentially("abc")
    ok("... letters too", button.is_disabled())
    field.press("Enter")
    ok("... and Enter sends nothing", mock.gcode()[before:] == [] and pg.locator(".modal-card").count() == 1, mock.gcode()[before:])
    mock.set(gcode_fail={"M104": NO})
    field.fill("200")
    button.click()
    shown = seen(P, 1200)
    ok("... a refusal is shown", REFUSED in shown, (shown, mock.gcode()[before:]))
    P.close()

    # ------------------------------------------------------------------ the emergency stop: in the same tick as the confirm
    P = fresh(b, "home")
    pg = P.pg
    pg.evaluate("() => { window.__sent = []; const f = window.fetch; window.fetch = (u, o) => (window.__sent.push(String(u)), f(u, o)); }")
    sent = pg.evaluate("""() => { document.querySelector('button[aria-label="Arresto di emergenza"]').click();
            const ask = document.querySelector('.confirm-card .oui-btn--danger'); if (ask) ask.click(); return window.__sent.filter((u) => u.includes('emergency_stop')); }""")
    ok("1.201.8: the emergency stop is sent at once", len(sent) == 1, sent)
    P.close()

    # ------------------------------------------------------------------ «Cool down» with a print state that cannot be read
    P = fresh(b, "home", extra_temps=True)
    pg = P.pg
    pg.route("**/printer/objects/query?print_stats", lambda r: r.abort())
    before = len(mock.gcode())
    pg.locator("[data-cool-down]").click()
    pg.wait_for_timeout(800)
    ok("1.201.8: the print's state unknown: «Cool down» asks first", pg.locator(".confirm-card").count() == 1 and mock.gcode()[before:] == [], mock.gcode()[before:])
    said = pg.locator(".confirm-card").inner_text()
    ok("... and does not claim that one is running", "Una stampa è in corso" not in said and "forse" in said.lower(), said)
    P.close()

    # ------------------------------------------------------------------ a print button after a proxy that gave up, or never reached Moonraker
    late = lambda r: r.fulfill(status=502, content_type="application/json", body='{"error": "Moonraker did not answer in time"}')
    P = fresh(b, "home", printing=True)
    pg = P.pg
    pg.route("**/printer/gcode/script", late)
    pause = pg.get_by_role("button", name="Pausa", exact=True).first.element_handle()
    cancel = pg.locator("button.oui-hold", has_text="Annulla stampa").first.element_handle()
    pause.click()
    ok("1.201.8: Pause frees itself when the answer is «no answer in time»", P.until("e => !e.disabled && e.textContent.trim() === 'Pausa'", pause, 3000), pause.inner_text())
    cancel.focus()
    pg.keyboard.press("Enter")
    pg.locator(".confirm-card .oui-btn--danger").click()
    pg.wait_for_timeout(600)
    ok("... Cancel too", not cancel.is_disabled() and "Annulla stampa" in cancel.inner_text(), cancel.inner_text())
    P.close()

    # ------------------------------------------------------------------ a refused bed tool, a light Moonraker cannot be reached for
    P = fresh(b, "home")
    pg = P.pg
    mock.set(gcode_fail={"SCREWS_TILT_CALCULATE": NO}, gcode_delay={"SCREWS_TILT_CALCULATE": 0.4})
    pg.locator(".oui-card:has(.oui-card-title:text-is('Movimento')) button:has-text('Calibra')").first.click()
    pg.locator(".oui-menu__item:has-text('Screws tilt')").click()
    shown = seen(P, 1500)
    ok("1.201.8: a bed tool refused: no «started»", NO in shown and "avviato" not in shown, shown)
    P.close()
    P = fresh(b, "home", extra_lights=True)
    pg = P.pg
    pg.route("**/printer/gcode/script", lambda r: r.fulfill(status=502, content_type="application/json", body='{"error": "Moonraker is not reachable"}'))
    pg.locator(".light-btn").first.click()
    shown = seen(P, 1500)
    ok("1.201.8: a light Moonraker cannot be reached for: in the person's language", "Non riuscito: stampante non raggiungibile" in shown, shown)
    P.close()

    # ------------------------------------------------------------------ a pin's slider dragged twice
    P = fresh(b, "controllo", extra_devices=True, extra_lights=True)
    pg = P.pg
    bar = pg.locator('[data-pin="caselight"] input[type=range]')
    bar.scroll_into_view_if_needed()
    bar.fill("30")
    pg.wait_for_timeout(1500)
    mock.set(gcode_delay={"SET_PIN": 20})   # the second value is not read back yet when the first drag's ten seconds are over
    bar.fill("70")
    pg.wait_for_timeout(9200)
    ok("1.201.8: a pin's slider dragged twice keeps the last value", bar.input_value() == "70", bar.input_value())
    P.close()
    # ------------------------------------------------------------------ 1.201.22: a printer whose Klipper has no PAUSE / RESUME / CANCEL_PRINT
    MISSING = "manca [pause_resume]"
    for w, h in ((390, 844), (1440, 900)):
        P = fresh(b, "home", w, h, printing=True, no_pause_resume=True)
        pg = P.pg
        pause = pg.get_by_role("button", name="Pausa", exact=True).first
        cancel = pg.locator("button.oui-hold", has_text="Annulla stampa").first
        pause.click()
        shown = seen(P, 1200)
        ok("1.201.22: %d: Pause says why at once, sends nothing and does not change" % w, MISSING in shown and "PAUSE" not in mock.gcode() and pause.inner_text().strip() == "Pausa" and not pause.is_disabled(), (shown, mock.gcode()))
        P.pg.wait_for_timeout(4500)
        cancel.focus()
        pg.keyboard.press("Enter")
        pg.locator(".confirm-card .oui-btn--danger").click()
        shown = seen(P, 1200)
        ok("... Cancel too: no «sent»", MISSING in shown and "CANCEL_PRINT inviato" not in shown and "CANCEL_PRINT" not in mock.gcode() and not cancel.is_disabled(), (shown, mock.gcode()))
        mock.set(print_state="paused", paused=True)
        resume = pg.locator("button.oui-btn", has_text="Riprendi").first
        resume.wait_for(timeout=8000)
        P.pg.wait_for_timeout(3500)
        resume.click()
        shown = seen(P, 1200)
        ok("... Resume too", MISSING in shown and "RESUME" not in mock.gcode() and resume.inner_text().strip() == "Riprendi", (shown, mock.gcode()))
        P.close()
    P = fresh(b, "home", printing=True, caps_down=True)
    P.pg.get_by_role("button", name="Pausa", exact=True).first.click()
    ok("1.201.22: the list of commands not read yet: PAUSE goes out as before", P.until("() => true") and seen(P, 800) is not None and mock.gcode().count("PAUSE") == 1, mock.gcode())
    P.close()

    # ------------------------------------------------------------------ 1.201.22: a refused button tapped twice is not said to be done
    P = fresh(b, "controllo", gcode_fail={"CLEAN_NOZZLE": NO})
    button = P.pg.locator('[data-macro-card="all"] :is(.macro-run, .macro-split-run)', has_text="Clean nozzle").first
    button.evaluate("e => { e.click(); e.click(); }")
    shown = seen(P, 1500)
    ok("1.201.22: a refused macro tapped twice: only the refusal", REFUSED in shown and "CLEAN_NOZZLE" not in shown.replace(REFUSED, ""), (shown, mock.gcode()))
    P.close()

    # ------------------------------------------------------------------ 1.201.22: Escape in the fan's number box
    P = fresh(b, "home")
    pg = P.pg
    pg.locator(".fan-lock").first.scroll_into_view_if_needed()
    pg.locator(".fan-lock").first.click()
    field = pg.locator(".fan-value__input").first
    old = field.input_value()
    before = len(mock.gcode())
    field.click()
    pg.keyboard.type("8")
    pg.keyboard.press("Escape")
    shown = field.input_value()
    field.evaluate("e => e.blur()")
    pg.wait_for_timeout(1000)
    ok("1.201.22: the fan's box, Escape: the old number back, nothing sent now or on leaving", shown == old and field.input_value() == old and mock.gcode()[before:] == [], (old, shown, mock.gcode()[before:]))
    P.close()

    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
