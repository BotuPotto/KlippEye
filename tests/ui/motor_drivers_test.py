"""1.204.0: the motor drivers card (TMC Autotune) on the Control page (Calibration on the computer): the rows, the motor's
dialog, the sheet «What changes», what is written in the config, the lock and the note for phase correction.
Usage: motor_drivers_test.py <html> <outdir> <port>"""
import sys, os, re, json, urllib.request
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:700]) if (extra != "" and not cond) else ""), flush=True)

def motor(id, r=1.2, t=0.55, i=2.5, steps=200): return {"id": id, "resistance": r, "inductance": 0.0015, "torque": t, "current": i, "steps": steps}
MOTORS = sorted([motor("ldo-36sth20-1004ahg", 2.1, 0.10, 1.0), motor("ldo-42sth48-1684ac", 1.65, 0.50, 1.68), motor("ldo-42sth48-2004mah", 1.6, 0.44, 2.0, 400),
                 motor("ldo-42sth48-2504ac"), motor("moons-high-resistance", 60, 0.4, 1.0)] + [motor("moons-ms17hd6p420%d" % n) for n in range(9)], key=lambda m: m["id"])

def stepper(speed, rotation, home=None): return dict({"homing_speed": speed, "rotation_distance": rotation}, **({"endstop_pin": home} if home else {}))
def printer(extra=None, live=True):
    settings = {"stepper_x": stepper(40, 40, "tmc5160_stepper_x:virtual_endstop"), "stepper_y": stepper(40, 40, "tmc5160_stepper_y:virtual_endstop"),
                "stepper_z": stepper(10, 8), "stepper_z1": stepper(10, 8), "stepper_z2": stepper(10, 8), "extruder": {"rotation_distance": 22.7},
                "tmc5160 stepper_x": {"run_current": 1.6, "driver_sgt": 2, "driver_tbl": 2}, "tmc5160 stepper_y": {"run_current": 1.6, "driver_sgt": 2},
                "tmc2209 stepper_z": {"run_current": 0.8, "driver_sgthrs": 0}, "tmc2209 stepper_z1": {"run_current": 0.8, "driver_sgthrs": 0},
                "tmc2209 stepper_z2": {"run_current": 0.8, "driver_sgthrs": 0}, "tmc2240 extruder": {"run_current": 0.6, "driver_sgt": 0, "driver_sg4_thrs": 0}}
    settings.update(extra or {})
    raw = {"tmc5160 stepper_x": {"run_current": "1.6", "driver_sgt": "2", "driver_tbl": "2"}, "tmc5160 stepper_y": {"run_current": "1.6", "driver_sgt": "2"}}
    live = {k: {"run_current": v["run_current"], "temperature": 47.2 if "2240" in k else None} for k, v in settings.items() if k.startswith("tmc")} if live else {}
    return {"tmc": settings, "tmc_config": raw, "tmc_live": live}

PHASE = {"enabled": True, "active": {"stepper_x": True, "stepper_y": True}, "profile_ok": True, "profile_problems": {}, "broken": False, "saved": 1796000000.0,
         "progress": None, "last_run": None, "speeds": {"max_speed": 300, "defaults": {}}, "settings": {"values": {}, "accel_chips": []}}
BODY = """[printer]
kinematics: corexy

[tmc5160 stepper_x]
run_current: 1.6
driver_SGT: 2
driver_TBL: 2
"""
AUTOSAVE = """#*# <---------------------- SAVE_CONFIG ---------------------->
#*# DO NOT EDIT THIS BLOCK OR BELOW. The contents are auto-generated.
#*#
#*# [extruder]
#*# control = pid
"""
def section(name): return "[autotune_tmc %s]\nmotor: ldo-42sth48-2504ac\nvoltage: 48\nsemin: 0\nsgt: 2\n" % name

def state(): return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())
def cfg(path): f = state()["cfg"]["files"].get(path); return None if f is None else f["content"]
def with_files(files):
    tree = state()["cfg"]
    for path, text in files.items(): tree["files"][path] = {"size": len(text), "modified": 1700000000, "content": text}
    return tree
def start(b, width, files=None, role=None, wide_font=False, touch=False, **kw):
    mock.reset()
    if files: kw["cfg"] = with_files(files)
    if role: kw["role"] = role
    mock.set(**kw)
    P = Page(b, mock, width, 844 if width < 1000 else 900, wide_font=wide_font, touch=touch); P.goto("controllo", 2600); return P
def card(P): return P.pg.locator(".drivers-card")
def rows(P): return [r.replace("\n", " | ") for r in P.pg.locator("[data-drv-row]").all_inner_texts()]
def badge(P): return P.pg.locator("[data-drv-badge]").inner_text()
def asked(P): return [r for r in P.reqs if r["u"].startswith("/api/tune/motors")]
def restarts(P): return [r for r in P.reqs if r["m"] == "POST" and r["u"].startswith("/printer/restart")]
def open_row(P, name): P.pg.locator("[data-drv-row=%s]" % name).click(); P.idle()
def pick(P, query):
    P.pg.locator("[data-drv-model]").click(); P.idle()
    P.pg.locator(".oui-menu__search").fill(query); P.idle()
    P.pg.locator(".oui-menu__item:not([hidden])").first.click(); P.idle()
def voltage(P, v): P.pg.locator("[data-drv-voltage]").fill(str(v)); P.idle()
def done(P): P.pg.locator("[data-drv-done]").click(); P.idle()
def choose(P, name, query, v=None):
    open_row(P, name); pick(P, query)
    if v is not None: voltage(P, v)
    done(P)
def review(P): P.pg.locator("[data-drv-open-review]").click(); P.pg.locator("[data-drv-review]").wait_for(); P.idle()
def changes(P): return [r.replace("\n", " | ") for r in P.pg.locator("[data-drv-change]").all_inner_texts()]

with sync_playwright() as p:
    b = p.chromium.launch()
    for width in (390, 1280):
        tag = "[%d] " % width
        P = start(b, width, **printer())
        P.pg.wait_for_timeout(2500)   # a wait is what is tested: no second request may follow
        ok("1.204.0: " + tag + "no plugin and no section: no card", card(P).count() == 0)
        ok("... " + tag + "one request for the motors, not repeated", len(asked(P)) == 1, len(asked(P)))
        P.close()

        P = start(b, width, motor_db=MOTORS)
        ok("... " + tag + "no TMC section: no card and no request", card(P).count() == 0 and not asked(P), len(asked(P)))
        P.close()

        P = start(b, width, files={"printer.cfg": BODY + "\n" + AUTOSAVE}, motor_db=MOTORS, phase_correction=PHASE, **printer())
        r = rows(P)
        ok("... " + tag + "three rows with their chips", [x.split(" | ")[:2] for x in r] == [["X e Y", "TMC5160"], ["Z, Z1 e Z2", "TMC2209"], ["Estrusore", "TMC2240"]] and all("Scegli il motore" in x for x in r), r)
        ok("... " + tag + "«Da impostare», the intro and the note on printer.cfg", badge(P) == "Da impostare" and "TMC Autotune regola" in card(P).inner_text() and "Finché non salvi" in card(P).inner_text(), card(P).inner_text())
        P.shot_vp(out + "/empty_%d.png" % width, P.vh)
        card(P).scroll_into_view_if_needed(); card(P).screenshot(path=out + "/card_empty_%d.png" % width, animations="disabled")
        ok("... " + tag + "the drivers ride on the 1 s read", "tmc2240%20extruder" in "".join(x["u"] for x in P.reqs if x["u"].startswith("/api/printer")))

        open_row(P, "stepper_x")
        dialog = P.pg.locator("[data-drv-dialog]")
        ok("... " + tag + "the dialog: its title, Done waits for a motor", "Motore: X e Y" in dialog.inner_text() and P.pg.locator("[data-drv-done]").is_disabled(), dialog.inner_text())
        P.pg.locator("[data-drv-model]").click(); P.idle()
        P.pg.locator(".oui-menu__search").fill("42sth48"); P.idle()
        items = P.pg.locator(".oui-menu__item:not([hidden])").all_inner_texts()
        ok("... " + tag + "a search finds a motor by part of its model, its figures under it", len(items) == 3 and "LDO 42STH48-2504AC" in items[2] and "2,5 A · 1,8° · 0,55 Nm" in items[2] and "0,9°" in items[1], items)
        P.shot_vp(out + "/list_%d.png" % width, P.vh)
        P.pg.locator(".oui-menu__item:not([hidden])").nth(2).click(); P.idle()
        ok("... " + tag + "the figures under the model; auto on X means performance", "2,5 A · 1,8° · 0,55 Nm. Il modello" in dialog.inner_text() and "Qui vuol dire prestazioni." in dialog.inner_text(), dialog.inner_text())
        voltage(P, 5)
        ok("... " + tag + "5 V refused", "La tensione deve essere tra 10 e 60." in dialog.inner_text() and P.pg.locator("[data-drv-done]").is_disabled(), dialog.inner_text())
        voltage(P, 48); pick(P, "high")
        ok("... " + tag + "a motor that would stop Klipper is refused with the reason", "Con questo motore a 48 V e 1,6 A Klipper si fermerebbe. Controlla la tensione." in dialog.inner_text() and P.pg.locator("[data-drv-done]").is_disabled(), dialog.inner_text())
        pick(P, "2504ac")
        P.shot_vp(out + "/dialog_%d.png" % width, P.vh)
        done(P)
        ok("... " + tag + "«Done» keeps the choice, unsaved", badge(P) == "2 di 6 motori" and "Da salvare: X e Y" in card(P).inner_text() and cfg("printer.cfg") == BODY + "\n" + AUTOSAVE, card(P).inner_text())

        open_row(P, "stepper_z"); pick(P, "1684ac")
        ok("... " + tag + "auto for a Z motor of 0.5 Nm means quiet", "Qui vuol dire silenzioso." in dialog.inner_text(), dialog.inner_text())
        ok("... " + tag + "24 V for a new one", P.pg.locator("[data-drv-voltage]").input_value() == "24")
        P.pg.locator("[data-drv-same]").click(); P.idle()
        done(P)
        r = rows(P)
        ok("... " + tag + "«The same motor» off: the row splits", [x.split(" | ")[0] for x in r] == ["X e Y", "Z", "Z1 e Z2", "Estrusore"] and "LDO 42STH48-1684AC | Silenzioso" in r[1], r)
        P.close()

        # the review and the save, X and Y
        P = start(b, width, files={"printer.cfg": BODY + "\n" + AUTOSAVE}, motor_db=MOTORS, phase_correction=PHASE, **printer())
        choose(P, "stepper_x", "2504ac", 48)
        card(P).scroll_into_view_if_needed(); card(P).screenshot(path=out + "/card_edited_%d.png" % width, animations="disabled")
        review(P)
        c = changes(P)
        ok("... " + tag + "the review: motor, CoolStep, homing, its speed, the own line", c == ["LDO 42STH48-2504AC a 48 V | X e Y, modalità Auto", "CoolStep spento su X e Y | Lo chiede la correzione di fase",
           "Homing senza endstop: X e Y | Non cambia: resta la sensibilità 2", "Velocità di homing di X e Y: 40 mm/s | Con Autotune conviene più di 40 mm/s", "driver_TBL non conta più | Da ora decide Autotune"], c)
        sheet = P.pg.locator("[data-drv-review]").inner_text()
        ok("... " + tag + "the warnings, the restart and the file", all(t in sheet for t in ("I driver possono scaldare di più", "tieni la mano sull'arresto di emergenza", "Klipper si riavvia. La versione di prima resta in Config.", "Righe scritte in printer.cfg")), sheet)
        ok("... " + tag + "the lines it writes", P.pg.locator("[data-drv-lines]").inner_text() == section("stepper_x") + "\n" + section("stepper_y").rstrip("\n"), P.pg.locator("[data-drv-lines]").inner_text())
        ok("... " + tag + "nothing written yet", cfg("printer.cfg") == BODY + "\n" + AUTOSAVE and not restarts(P))
        P.shot_vp(out + "/review_%d.png" % width, P.vh)
        P.pg.locator("[data-drv-save]").click()
        P.poll(lambda: restarts(P))
        expected = BODY + "\n" + section("stepper_x") + "\n" + section("stepper_y") + "\n" + AUTOSAVE
        ok("... " + tag + "printer.cfg is the old one plus the sections, before Klipper's block", cfg("printer.cfg") == expected, repr(cfg("printer.cfg")))
        ok("... " + tag + "the version before is kept; one restart", state().get("versions_log") == ["printer.cfg"] and len(restarts(P)) == 1, (state().get("versions_log"), len(restarts(P))))
        P.close()

        # a section already in an included file: changed there
        included = "[autotune_tmc stepper_x]\nmotor: ldo-42sth48-2504ac\ntbl: 2\ntuning_goal: silent\n\n[autotune_tmc stepper_y]\nmotor: ldo-42sth48-2504ac\ntbl: 2\n"
        main = "[include drivers.cfg]\n[printer]\nkinematics: corexy\n"
        tuned = {"autotune_tmc stepper_x": {"motor": "ldo-42sth48-2504ac", "tuning_goal": "silent", "voltage": 24}, "autotune_tmc stepper_y": {"motor": "ldo-42sth48-2504ac", "tuning_goal": "silent", "voltage": 24}}
        P = start(b, width, files={"printer.cfg": main, "drivers.cfg": included}, **printer(tuned))   # no plugin file: the sections show the card
        ok("... " + tag + "with a section the card shows without the plugin's file", card(P).count() == 1 and rows(P)[0].startswith("X e Y | LDO 42STH48-2504AC | Silenzioso | 1,60 A"), rows(P))
        P.close()
        P = start(b, width, files={"printer.cfg": main, "drivers.cfg": included}, motor_db=MOTORS, **printer(tuned))
        open_row(P, "stepper_x")
        P.pg.locator("[data-drv-goal=auto]").click(); voltage(P, 48); done(P)
        review(P)
        c = changes(P)
        ok("... " + tag + "an existing section: no homing line for the sensitivity, no own lines", not any("sensibilità" in x or "driver_" in x for x in c), c)
        ok("... " + tag + "the review names the included file", "Righe scritte in drivers.cfg" in P.pg.locator("[data-drv-review]").inner_text())
        P.pg.locator("[data-drv-save]").click()
        P.poll(lambda: restarts(P))
        expected = "[autotune_tmc stepper_x]\nmotor: ldo-42sth48-2504ac\ntbl: 2\ntuning_goal: auto\nvoltage: 48\n\n[autotune_tmc stepper_y]\nmotor: ldo-42sth48-2504ac\ntbl: 2\nvoltage: 48\n"
        ok("... " + tag + "changed there, tbl kept, a written goal set back to auto; nothing in printer.cfg", cfg("drivers.cfg") == expected and cfg("printer.cfg") == main, (cfg("drivers.cfg"), cfg("printer.cfg")))
        P.close()

        # a print starts while the sheet is open
        P = start(b, width, files={"printer.cfg": BODY}, motor_db=MOTORS, **printer())
        choose(P, "stepper_x", "2504ac")
        review(P)
        mock.set(printing=True)
        P.poll(lambda: "durante una stampa" in P.pg.locator("[data-drv-review]").inner_text())
        ok("... " + tag + "a print starts: the reason shows and Save is locked", "Non disponibile durante una stampa" in P.pg.locator("[data-drv-review]").inner_text() and P.pg.locator("[data-drv-save]").is_disabled(), P.pg.locator("[data-drv-review]").inner_text())
        ok("... " + tag + "nothing is written", cfg("printer.cfg") == BODY and not restarts(P))
        P.close()

        # Klipper busy at the confirm, before the page knows
        P = start(b, width, files={"printer.cfg": BODY}, motor_db=MOTORS, **printer())
        choose(P, "stepper_x", "2504ac")
        review(P)
        P.pg.route("**/api/printer?*", lambda route: route.abort())
        mock.set(level_busy_until=4000000000)
        P.pg.locator("[data-drv-save]").click(); P.idle()
        ok("... " + tag + "Klipper busy at the confirm: nothing written", cfg("printer.cfg") == BODY and not restarts(P), cfg("printer.cfg"))
        P.close()

        # after: the values, the badge, the note for phase correction
        all_tuned = {("autotune_tmc " + n): {"motor": m, "tuning_goal": "auto", "voltage": v} for n, m, v in
                     [("stepper_x", "ldo-42sth48-2504ac", 48), ("stepper_y", "ldo-42sth48-2504ac", 48), ("stepper_z", "ldo-42sth48-1684ac", 24),
                      ("stepper_z1", "ldo-42sth48-1684ac", 24), ("stepper_z2", "ldo-42sth48-1684ac", 24), ("extruder", "ldo-36sth20-1004ahg", 24)]}
        P = start(b, width, motor_db=MOTORS, phase_correction=dict(PHASE, profile_problems={"stepper_x": ["tbl 2->1"], "stepper_y": ["tbl 2->1"]}), **printer(all_tuned))
        r = rows(P)
        ok("... " + tag + "motor, mode, current and temperature", r == ["X e Y | LDO 42STH48-2504AC | Prestazioni | 1,60 A", "Z, Z1 e Z2 | LDO 42STH48-1684AC | Silenzioso | 0,80 A", "Estrusore | LDO 36STH20-1004AHG | Prestazioni | 0,60 A · 47 °C"], r)
        ok("... " + tag + "«6 motori» in green, no intro", badge(P) == "6 motori" and "oui-badge--ok" in P.pg.locator("[data-drv-badge]").get_attribute("class") and "Finché non salvi" not in card(P).inner_text(), badge(P))
        note = P.pg.locator("[data-drv-recalibrate]")
        ok("... " + tag + "the phase correction must be calibrated again", "I driver di X e Y sono cambiati: la correzione di fase va calibrata di nuovo." in note.inner_text(), card(P).inner_text())
        card(P).scroll_into_view_if_needed(); card(P).screenshot(path=out + "/card_after_%d.png" % width, animations="disabled")
        P.shot_vp(out + "/after_%d.png" % width, P.vh)
        P.pg.locator(".phase-card .oui-card__head button").last.click(); P.idle()   # folded: the dialog still opens
        note.locator("button").click(); P.idle()
        ok("... " + tag + "«Calibrate» opens the phase dialog", P.pg.locator("[data-phase-dialog]").is_visible())
        P.close()

        P = start(b, width, motor_db=MOTORS, printing=True, **printer(all_tuned))
        ok("... " + tag + "while printing the rows are locked, with the reason", P.pg.locator("[data-drv-row=stepper_x]").is_disabled() and "Non disponibile durante una stampa" in card(P).inner_text(), card(P).inner_text())
        P.close()

        P = start(b, width, role="guest", motor_db=MOTORS, **printer(all_tuned))
        ok("... " + tag + "a guest sees the rows and has no button", len(rows(P)) == 3 and card(P).locator("button.drv-row, .drv-row__go, [data-drv-open-review]").count() == 0, card(P).inner_html()[:400])
        P.close()

    # 1.206.1: the keyboard of a phone makes the app's window lower (460 px are left of 816). That closed the list at once, so no
    # motor could be chosen there
    P = start(b, 393, files={"printer.cfg": BODY}, motor_db=MOTORS, touch=True, **printer())
    model, search = P.pg.locator("[data-drv-model]"), P.pg.locator(".oui-menu__search")
    def window(height): P.pg.set_viewport_size({"width": 393, "height": height}); P.settle(400)   # time for the list to close, if it does
    def seen(): return P.pg.evaluate("() => { const m = document.querySelector('.oui-menu'); if (!m) return [0, 0, 0]; const r = m.getBoundingClientRect(); return [r.top, r.bottom, innerHeight] }")
    def fits(): return P.poll(lambda: 0 <= seen()[0] <= seen()[1] - 240 and seen()[1] <= seen()[2])
    def typing(): return search.count() == 1 and search.evaluate("e => e === document.activeElement")
    window(816)
    open_row(P, "stepper_x")
    model.tap(); P.idle()
    ok("1.206.1: a finger opens the list of motors, without the keyboard", fits() and not typing(), (seen(), typing()))
    if seen()[1]: search.tap()
    window(460)
    ok("... the search opens the keyboard: the list stays, in the part of the window that is left", fits() and typing(), seen())
    P.pg.screenshot(path=out + "/list_keyboard.png")
    if seen()[1]: search.fill("2504ac"); P.pg.locator(".oui-menu__item:visible").tap(); P.idle()
    window(816)
    ok("... and the motor found is chosen with a tap", "LDO 42STH48-2504AC" in model.inner_text() and not seen()[1], model.inner_text())
    P.pg.locator("[data-drv-voltage]").tap(); window(460); P.settle(700)   # the dialog has scrolled to the box that is typed in
    model.tap(); P.idle()
    window(816)
    ok("... opened while the keyboard of the voltage closes, the list stays too", fits(), seen())
    P.close()

    # Klipper's own block has the section, and the file ends without a newline: nothing else changes
    saved = "[printer]\nkinematics: corexy\n\n#*# <---------------------- SAVE_CONFIG ---------------------->\n#*# [autotune_tmc stepper_x]\n#*# motor = ldo-42sth48-1684ac\n#*# voltage = 24"
    P = start(b, 390, files={"printer.cfg": saved}, motor_db=MOTORS, **printer({"autotune_tmc stepper_x": {"motor": "ldo-42sth48-1684ac", "voltage": 24}}))
    open_row(P, "stepper_x"); pick(P, "2504ac"); voltage(P, 48); done(P)
    review(P); P.pg.locator("[data-drv-save]").click(); P.poll(lambda: restarts(P))
    ok("... a section in Klipper's block is changed there, the file without a newline kept", cfg("printer.cfg") == saved.replace("1684ac\n#*# voltage = 24", "2504ac\n#*# voltage = 48"), repr(cfg("printer.cfg")))
    P.close()

    # a person's own motor, written as they wrote it
    own = {"motor_constants my-motor": {"resistance": 1.0, "inductance": 0.001, "holding_torque": 0.4, "max_current": 2.0, "steps_per_revolution": 200}}
    k = printer(own); k["tmc_config"]["motor_constants My-Motor"] = {"resistance": "1.0"}
    P = start(b, 390, files={"printer.cfg": BODY}, motor_db=MOTORS, **k)
    choose(P, "stepper_z", "My-Motor")
    review(P)
    ok("... a person's own motor is named and written as they wrote it", "My-Motor a 24 V" in changes(P)[0] and "motor: My-Motor" in P.pg.locator("[data-drv-lines]").inner_text(), (changes(P), P.pg.locator("[data-drv-lines]").inner_text()))
    P.close()

    # a guest reads no config: an own motor is still named as the section writes it, with its real mode
    P = start(b, 390, role="guest", motor_db=MOTORS, **printer(dict(own, **{"autotune_tmc stepper_z": {"motor": "My-Motor", "voltage": 24}})))
    r = rows(P)
    ok("... a guest sees a person's own motor by its name and its real mode", any("My-Motor | Silenzioso" in x for x in r), r)
    P.close()

    P = start(b, 390, motor_db=MOTORS, **printer({"autotune_tmc stepper_z": {"motor": "ldo-42sth48-1684ac", "tuning_goal": "autoswitch"}}))
    r = rows(P)
    open_row(P, "stepper_z")
    selected = P.pg.locator(".drv-goal .is-selected").count()
    done(P)
    ok("... another goal is shown as the config words it, and «Done» keeps it", any("autoswitch" in x for x in r) and selected == 0 and P.pg.locator("[data-drv-open-review]").count() == 0, (r, selected))
    P.close()

    # a hand-written file: CRLF, comments on the header, on a value and before the next section
    hand = "[autotune_tmc stepper_x] # X\r\nmotor: ldo-42sth48-1684ac ; the old one\r\nvoltage: 24  # PSU 2\r\n# --- Y ---\r\n\r\n[printer]\r\nkinematics: corexy\r\n"
    P = start(b, 390, files={"printer.cfg": hand}, motor_db=MOTORS, **printer({"autotune_tmc stepper_x": {"motor": "ldo-42sth48-1684ac", "voltage": 24}}))
    open_row(P, "stepper_x"); pick(P, "2504ac"); P.pg.locator("[data-drv-goal=performance]").click(); voltage(P, 48); done(P)
    review(P); P.pg.locator("[data-drv-save]").click(); P.poll(lambda: restarts(P))
    new = cfg("printer.cfg")
    ok("... CRLF: a header with a comment is found, no second section", new.count("[autotune_tmc stepper_x]") == 1, repr(new))
    ok("... a changed line keeps its comment, a new one goes before the next section's comment",
       new.startswith("[autotune_tmc stepper_x] # X\r\nmotor: ldo-42sth48-2504ac ; the old one\r\nvoltage: 48  # PSU 2\r\ntuning_goal: performance\n# --- Y ---\r\n"), repr(new))
    P.close()

    # 320 px, the light page, a wide font
    for name, extra in (("empty", None), ("after", all_tuned)):
        P = start(b, 320, files={"printer.cfg": BODY}, wide_font=True, motor_db=MOTORS, phase_correction=dict(PHASE, profile_problems={"stepper_x": ["tbl 2->1"]}), **printer(extra))
        P.pg.evaluate("() => document.documentElement.setAttribute('data-mode', 'light')"); P.idle()
        sticks = P.pg.evaluate(STICKS, ".drivers-card")
        ok("... 320 px, light, wide font: the %s card sticks out nowhere" % name, sticks == [], sticks)
        card(P).scroll_into_view_if_needed(); card(P).screenshot(path=out + "/card_%s_320_light.png" % name, animations="disabled")
        open_row(P, "stepper_x")
        if extra is None: pick(P, "2004mah")
        P.pg.locator("[data-drv-goal=performance]").click(); voltage(P, 48)
        sticks = P.pg.evaluate(STICKS, "[data-drv-dialog] .modal-card")
        ok("... 320 px: the dialog too (%s)" % name, sticks == [], sticks)
        P.shot_vp(out + "/dialog_%s_320_light.png" % name, 700)
        done(P); review(P)
        sticks = P.pg.evaluate(STICKS, "[data-drv-review] .sheet-card")
        ok("... 320 px: the sheet too (%s)" % name, sticks == [], sticks)
        P.shot_vp(out + "/review_%s_320_light.png" % name, 700)
        P.close()

    # A2: values that wait for SAVE_CONFIG (a probe's calibration) are not thrown away by the restart
    P = start(b, 390, files={"printer.cfg": BODY}, motor_db=MOTORS, pending={"probe": {"z_offset": "1.2"}}, **printer())
    choose(P, "stepper_x", "2504ac"); review(P); P.pg.locator("[data-drv-save]").click()
    P.poll(lambda: "SAVE_CONFIG" in mock.gcode() or restarts(P)); P.idle()
    ok("... something waits for SAVE_CONFIG: one SAVE_CONFIG, no restart, the sections in the file", mock.gcode().count("SAVE_CONFIG") == 1 and not restarts(P) and "[autotune_tmc stepper_x]" in cfg("printer.cfg"), (mock.gcode(), len(restarts(P)), cfg("printer.cfg")))
    P.close()

    # … and when that read gets an HTTP error, nothing restarts: the sheet stays for another try
    P = start(b, 390, files={"printer.cfg": BODY}, motor_db=MOTORS, pending={"probe": {"z_offset": "1.2"}}, **printer())
    choose(P, "stepper_x", "2504ac"); review(P)
    failed = []
    def bad_gateway(route):
        if failed: return route.continue_()
        failed.append(1); route.fulfill(status=502, content_type="application/json", body='{"error": "Moonraker did not answer in time"}')
    P.pg.route(re.compile(r"query\?configfile=save_config_pending$"), bad_gateway)
    P.pg.locator("[data-drv-save]").click()
    P.poll(lambda: "Klipper non risponde" in P.pg.locator("body").inner_text() or restarts(P))
    ok("... the read of what waits fails: no restart, no SAVE_CONFIG, the words said, the sheet stays", failed and "Klipper non risponde" in P.pg.locator("body").inner_text()
       and not restarts(P) and "SAVE_CONFIG" not in mock.gcode() and P.pg.locator("[data-drv-review]").count() == 1, (failed, mock.gcode(), len(restarts(P))))
    if not restarts(P):
        P.pg.locator("[data-drv-save]").click(); P.poll(lambda: "SAVE_CONFIG" in mock.gcode())
    ok("... pressed again, it goes through", mock.gcode().count("SAVE_CONFIG") == 1 and not restarts(P), (mock.gcode(), len(restarts(P))))
    P.close()

    # B3: while the files are written the sheet cannot be closed
    P = start(b, 390, files={"printer.cfg": BODY}, motor_db=MOTORS, **printer())
    choose(P, "stepper_x", "2504ac"); review(P)
    held = []
    P.pg.route("**/server/files/upload", lambda route: held.append(route))
    P.pg.locator("[data-drv-save]").click(); P.poll(lambda: held)
    sheet = P.pg.locator("[data-drv-review]")
    closers = sheet.locator(".sheet-footer .oui-btn:not(.oui-btn--primary), .dialog-close")
    locked = [closers.nth(i).is_disabled() for i in range(closers.count())]
    P.pg.keyboard.press("Escape"); P.pg.mouse.click(5, 5); P.pg.wait_for_timeout(600)
    ok("... while saving «Cancel», ✕, Escape and the tap beside do nothing", locked == [True, True] and sheet.count() == 1, (locked, sheet.count()))
    for route in held: route.continue_()
    P.poll(lambda: restarts(P) and sheet.count() == 0)
    ok("... and the save goes on to the end", len(restarts(P)) == 1 and sheet.count() == 0)
    P.close()

    # B4: indented options are Klipper's options too; a deeper line continues the value above
    hand = "[autotune_tmc stepper_x]\n  motor: ldo-42sth48-1684ac\n  tuning_goal: silent\n  extra: 1\n    voltage: 99\n  voltage: 24\n\n[printer]\nkinematics: corexy\n"
    P = start(b, 390, files={"printer.cfg": hand}, motor_db=MOTORS, **printer({"autotune_tmc stepper_x": {"motor": "ldo-42sth48-1684ac", "voltage": 24, "tuning_goal": "silent"}}))
    open_row(P, "stepper_x"); pick(P, "2504ac"); P.pg.locator("[data-drv-goal=auto]").click(); voltage(P, 48); done(P)
    review(P); P.pg.locator("[data-drv-save]").click(); P.poll(lambda: restarts(P))
    new = cfg("printer.cfg")
    ok("... indented options are changed where they are, with their indentation", new.startswith("[autotune_tmc stepper_x]\n  motor: ldo-42sth48-2504ac\n  tuning_goal: auto\n  extra: 1\n    voltage: 99\n  voltage: 48\n\n"), repr(new))
    P.close()

    # B5: a TMC2240 with overvoltage_vth stops Klipper when the supply reaches it
    P = start(b, 390, motor_db=MOTORS, **printer({"autotune_tmc extruder": {"motor": "ldo-36sth20-1004ahg", "voltage": 24, "overvoltage_vth": 24.8}}))
    open_row(P, "extruder"); voltage(P, 25)
    words = P.pg.locator("[data-drv-dialog]").inner_text()
    ok("... 25 V over overvoltage_vth 24.8 is refused", "Con questo motore a 25 V e 0,6 A Klipper si fermerebbe." in words and P.pg.locator("[data-drv-done]").is_disabled(), words)
    voltage(P, 24.8)
    ok("... 24.8 V is not", not P.pg.locator("[data-drv-done]").is_disabled(), P.pg.locator("[data-drv-dialog]").inner_text())
    P.close()

    # B7: the plugin installed with the page open: Klipper restarts, the card asks for the motors again
    P = start(b, 390, **printer())
    mock.set(motor_db=MOTORS)
    P.ctx.set_offline(True); P.pg.wait_for_timeout(6000); P.ctx.set_offline(False)
    P.poll(lambda: card(P).count() == 1, 20000)
    ok("... TMC Autotune installed with the page open: the card comes without a reload", card(P).count() == 1, len(asked(P)))
    P.close()

    # A3: a generic_cartesian homes X on its driver from [carriage x]; Klipper takes a space after the colon
    P = start(b, 390, files={"printer.cfg": BODY}, motor_db=MOTORS, **printer({"stepper_x": {"rotation_distance": 40}, "carriage x": {"endstop_pin": "tmc5160_stepper_x: virtual_endstop", "homing_speed": 40}}))
    choose(P, "stepper_x", "2504ac"); review(P)
    c, lines = changes(P), P.pg.locator("[data-drv-lines]").inner_text()
    ok("... an endstop in [carriage x]: its sensitivity goes in the new section, with that section's homing speed",
       "sgt: 2" in lines.split("\n\n")[0] and "Homing senza endstop: X e Y | Non cambia: resta la sensibilità 2" in c and any(x.startswith("Velocità di homing di X e Y: 40 mm/s") for x in c), (c, lines))
    P.close()

    b.close()

print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
