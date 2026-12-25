"""1.205.0: the probe card (Cartographer; 1.206.0: Beacon and Klipper's eddy probes) on the Control page (Calibration on the computer): the rows and models, the last
precision test, the dialog that calibrates it, the exact scripts it sends, the search for the touch threshold followed in
the console, the locks and a guest.
Usage: probe_card_test.py <html> <outdir> <port>"""
import sys, os, re, json, time, urllib.request
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:900]) if (extra != "" and not cond) else ""), flush=True)

# the plugin's own lines (made with its macro and formatter)
HEAD = ["Screening: 5 samples within 0.010mm range. Verification: 10 samples within 0.020mm range\n"]
def screen(*pairs): return ["Screening %d: %s best=%smm (7 samples)\n" % (t, "✓" if r != "inf" and float(r) <= 0.010 else "✗", r) for t, r in pairs]
def verification(t): return ["Verification %d: ✓ (10 samples)\n  maximum 0.055691, minimum 0.045264, range 0.010427,\n  average 0.050480, median 0.050432,\n  standard deviation 0.003033\n" % t]
SAVED = ["Touch model 'default' has been saved for the current session.\nThe <a class=\"command\">SAVE_CONFIG</a> command will update the printer config file and restart the printer.\n"]
START = ["Starting touch calibration (speed=2, range=500-5000)\n"] + HEAD
PROMISING = ["Threshold 1158 looks promising, verifying with 10 touch samples...\n"]
FOUND = (START + screen((500, "0.128"), (600, "0.128"), (720, "0.065"), (792, "0.022"), (871, "0.011"), (958, "0.016"), (1053, "0.013"), (1158, "0.006"))
         + PROMISING + verification(1158) + ["Threshold 1158 verified: 0.011mm median range across 10 samples\n", "Calibration complete: threshold=1158, speed=2\n"] + SAVED)
NOISY = (START + screen((500, "0.065"), (550, "0.111"), (1060, "0.005"))
         + ["Threshold 1060 looks promising, verifying with 10 touch samples...\n", "Threshold 1060 failed to find consistent samples on sample 1.\n",
            "Threshold 1100 triggered prior to movement.\n"] + screen((1272, "0.010"))
         + ["Threshold 1272 looks promising, verifying with 10 touch samples...\n"] + verification(1272)
         + ["Threshold 1272 verified: 0.010mm median range across 10 samples\n", "Calibration complete: threshold=1272, speed=2\n"] + SAVED)
NOT_FOUND = (["Starting touch calibration (speed=2, range=500-1200)\n"] + HEAD + screen((500, "0.070"), (550, "inf"), (665, "0.201"), (1157, "0.047"))
             + ["Failed to find reliable threshold in range 500-1200.\nTry increasing MAX:\n<a class=\"command\">CARTOGRAPHER_TOUCH_CALIBRATE START=1200 MAX=1800</a>\n"])

def status(scan="default", touch="default", scans=None, touches=None):
    one = lambda cur, models: {"current_model": cur or "none", "models": ", ".join(models if models is not None else ([cur] if cur else []))}
    return {"scan": one(scan, scans), "touch": one(touch, touches)}
def printer(carto=None, sections=None, **kw):
    base = {"cartographer": {"serial": "x"}, "bed_mesh": {"zero_reference_position": [150, 160], "mesh_min": [30, 30], "mesh_max": [320, 320]},
            "cartographer scan_model default": {}, "cartographer scan_model pei": {},
            "cartographer touch_model default": {"threshold": 1273, "speed": 2.0}, "cartographer touch_model pei": {"threshold": 900, "speed": 3.0}}
    base.update(sections or {})
    return dict({"sections": base, "carto": status() if carto is None else carto, "extra_commands": ["CARTOGRAPHER_TOUCH_CALIBRATE"], "ext_t": 27.0, "ext_target": 0.0}, **kw)

def state(): return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())
def scripts(): return mock.gcode() if isinstance(mock.gcode(), list) else mock.gcode().get("log", [])
def store(): return json.loads(urllib.request.urlopen(mock.base + "/server/gcode_store").read())["result"]["gcode_store"]
def say(*messages):
    """These lines in Klipper's console, after the ones there."""
    last = max(e["time"] for e in store())
    mock.set(console_extra=state()["console_extra"] + [{"message": m, "time": last + 1 + i, "type": "response"} for i, m in enumerate(messages)])
def start(b, width=390, role=None, wide_font=False, light=False, **kw):
    mock.reset()
    if role: kw["role"] = role
    mock.set(**kw)
    P = Page(b, mock, width, 844 if width < 1000 else 900, wide_font=wide_font)
    if light: P.ctx.add_init_script("localStorage.setItem('ke_layout', JSON.stringify({mode: 'light'}))")
    P.goto("controllo", 2600); return P
def card(P): return P.pg.locator(".probe-card")
def text(P, sel): return P.pg.locator(sel).inner_text().replace("\n", " | ")
def sent(P): return [json.loads(r["b"])["script"] for r in P.reqs if r["m"] == "POST" and r["u"] == "/api/gcode" and r["b"]] + [json.loads(r["b"])["script"] for r in P.reqs if r["m"] == "POST" and r["u"] == "/printer/gcode/script" and r["b"]]
def asked(P, what): return [r for r in P.reqs if what in r["u"]]
def open_dialog(P): P.pg.locator("[data-probe-open]").click(); P.pg.locator("[data-probe-calibrate]").wait_for(); P.idle()
def confirm_text(P): return text(P, ".confirm-card")
def confirm(P): P.pg.locator(".confirm-card .oui-btn--primary").click(); P.pg.wait_for_timeout(400)
def press(P, step, method=None):
    if method: P.pg.locator("[data-probe-step=%s] [data-probe-method=%s]" % (step, method)).click(); P.idle()
    P.pg.locator("[data-probe-start=%s]" % step).click(); P.pg.locator(".confirm-card").wait_for(); P.idle()
def run(P, step, method=None):
    press(P, step, method); confirm(P)
def disabled(P, sel): return P.pg.locator(sel).is_disabled()
def search(P): return P.pg.locator("[data-probe-search]")
def mode(P): return search(P).get_attribute("data-probe-search") if search(P).count() == 1 else None
def tries(P): return P.pg.evaluate("() => [...document.querySelectorAll('[data-probe-try]')].map(e => [Number(e.dataset.probeTry), e.classList.contains('is-good'), e.innerText.trim()])")

HINT = "Klipper carica da solo «default». Un altro modello va scelto qui dopo ogni riavvio."
PAPER = "CARTOGRAPHER_SCAN_CALIBRATE METHOD=manual MODEL=default"
WITH_TOUCH = "CARTOGRAPHER_SCAN_CALIBRATE METHOD=touch MODEL=default"
TOUCH = "CARTOGRAPHER_TOUCH_CALIBRATE MODEL=default"
MOVE = "G1 X150 Y160 F6000"
def j(*lines): return "\n".join(lines)
LIFT = ["G90", "G1 Z10 F600"]
# (homed, z) -> the script of each button, as the table of the design has it
CASES = {
    "homed": (("xyz", 15.3), [j("G90", MOVE, "G1 Z5 F600", PAPER), WITH_TOUCH, TOUCH, j("G90", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G90", MOVE, "PROBE_ACCURACY")]),
    "XY only": (("xy", 15.3), [PAPER, j("CARTOGRAPHER_TOUCH_HOME", WITH_TOUCH), TOUCH, j("CARTOGRAPHER_TOUCH_HOME", "G90", "G1 Z10 F600", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G28", "G90", "G1 Z10 F600", MOVE, "PROBE_ACCURACY")]),
    "not homed": (("", 15.3), [j("G28 X Y", PAPER), j("G28 X Y", "CARTOGRAPHER_TOUCH_HOME", WITH_TOUCH), j("G28 X Y", TOUCH),
                               j("G28 X Y", "CARTOGRAPHER_TOUCH_HOME", "G90", "G1 Z10 F600", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G28", "G90", "G1 Z10 F600", MOVE, "PROBE_ACCURACY")]),
    "Z at 0.2": (("xyz", 0.2), [j("G90", "G1 Z10 F600", MOVE, "G1 Z5 F600", PAPER), j("G90", "G1 Z10 F600", WITH_TOUCH), j("G90", "G1 Z10 F600", TOUCH),
                                j("G90", "G1 Z10 F600", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G90", "G1 Z10 F600", MOVE, "PROBE_ACCURACY")]),
    "only Z": (("z", 15.3), [j("G28 X Y", "G90", MOVE, "G1 Z5 F600", PAPER), j("G28 X Y", WITH_TOUCH), j("G28 X Y", TOUCH),
                             j("G28 X Y", "G90", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G28", "G90", "G1 Z10 F600", MOVE, "PROBE_ACCURACY")]),
    "only Z, at 0.2": (("z", 0.2), [j(*LIFT, "G28 X Y", MOVE, "G1 Z5 F600", PAPER), j(*LIFT, "G28 X Y", WITH_TOUCH), j(*LIFT, "G28 X Y", TOUCH),
                                    j(*LIFT, "G28 X Y", *LIFT, MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j(*LIFT, "G28", *LIFT, MOVE, "PROBE_ACCURACY")]),
}
BY_DIALOG = ("not homed", "Z at 0.2")   # how the card fills the script in; every combination is asked of the page's function

with sync_playwright() as p:
    b = p.chromium.launch()

    # no Cartographer's commands: no card, nothing asked
    P = start(b)
    ok("1.205.0: no probe: no card and no request", card(P).count() == 0 and not asked(P, "kind=probe") and not asked(P, "query?cartographer"), [r["u"] for r in P.reqs if "probe" in r["u"] or "cartographer" in r["u"]])
    P.close()

    for width in (390, 1280):
        tag = "[%d] " % width
        P = start(b, width, **printer())
        rows = text(P, ".probe-card .oui-list")
        ok("... " + tag + "the two rows and their models, nothing sent at mount", "Scansione | Misura il piatto senza toccarlo" in rows and "Tocco | Soglia 1273, 2 mm/s" in rows and "default" in rows and not sent(P), (rows, sent(P)))
        ok("... " + tag + "one model each: its name, no menu; no tile without a test", P.pg.locator("[data-probe-model]").count() == 0 and P.pg.locator("[data-probe-result]").count() == 0)
        ok("... " + tag + "calibrated: «Calibra» and «Verifica», neither the main button", not P.pg.locator(".probe-card .oui-btn--primary").count() and P.pg.locator("[data-probe-verify]").count() == 1)
        P.close()

    two = status(scans=["default", "pei"], touches=["default", "pei"])
    P = start(b, **printer(two))
    P.pg.locator("[data-probe-model=scan]").click(); P.idle()
    ok("... the menu says the model is for now", "Finché Klipper non si riavvia, poi torna «default»." in text(P, ".oui-menu"), text(P, ".oui-menu"))
    mock.set(carto=status(scan="pei", scans=["default", "pei"], touches=["default", "pei"]))
    P.pg.locator(".oui-menu__item[data-value=pei]").click(); P.idle()
    ok("... a change of model sends CARTOGRAPHER_SCAN_MODEL LOAD=…", sent(P) == ["CARTOGRAPHER_SCAN_MODEL LOAD=pei"], sent(P))
    ok("... no hint about restarts on the rows", "dopo ogni riavvio" not in text(P, ".probe-card"), text(P, ".probe-card"))
    open_dialog(P)
    ok("... in the dialog, under a name that is not default: to be chosen again after a restart", HINT in text(P, "[data-probe-calibrate]"), text(P, "[data-probe-calibrate]"))
    P.pg.locator("[data-probe-name]").fill("default")
    ok("... and not under «default»", HINT not in text(P, "[data-probe-calibrate]"))
    P.close()

    P = start(b, **printer(status(None, None, ["pei"], [])))
    ok("... models and none loaded: the menu is there and the row says to choose", P.pg.locator("[data-probe-model=scan]").count() == 1 and "Nessun modello in uso: scegline uno." in text(P, "[data-probe-row=scan]"), text(P, ".probe-card"))
    P.close()

    P = start(b, **printer(status(None, None)))
    ok("... never calibrated: «Calibra» is the main button and there is no «Verifica»", "Mai calibrata" in text(P, "[data-probe-row=scan]") and "oui-btn--primary" in P.pg.locator("[data-probe-open]").get_attribute("class") and P.pg.locator("[data-probe-verify]").count() == 0, text(P, ".probe-card"))
    open_dialog(P)
    ok("... without a touch model the scan with touch is closed", disabled(P, "[data-probe-step=scan] [data-probe-method=scanTouch]") and not disabled(P, "[data-probe-start=scan]"))
    ok("... nothing to save: «Salva» is closed", disabled(P, "[data-probe-calibrate] [data-probe-save]"))
    d = text(P, "[data-probe-calibrate]")
    ok("... the steps: texts, ticks, states", all(t in d for t in ("Calibra la sonda", "La sonda impara a che distanza è il piatto. Senza foglio: fai prima il tocco.", "Da fare", "Ugello sotto i 150 °C (ora 27 °C)",
                                                                "Ugello e piatto devono essere puliti", "Scrive le calibrazioni in printer.cfg e riavvia Klipper.", "Nome del modello")), d)
    P.shot_vp(out + "/calibrate_new.png")
    P.pg.locator("[data-probe-name]").fill("Pei Liscio_2!")
    ok("... the model's name in lower case, letters, digits, _ and -", P.pg.locator("[data-probe-name]").input_value() == "peiliscio_2")
    run(P, "scan")
    ok("... and it is the one written", sent(P) and sent(P)[-1].endswith("METHOD=manual MODEL=peiliscio_2"), sent(P))
    P.close()

    # the exact scripts
    for name in BY_DIALOG:
        (homed, z), expected = CASES[name]
        got, asks = [], []
        for i, (step, method, verify_status) in enumerate((("scan", "scanPaper", None), ("scan", "scanTouch", None), ("touch", None, None), (None, None, status()), (None, None, status(touch=None)))):
            P = start(b, homed=homed, toolhead_z=z, **printer(verify_status))
            if step:
                open_dialog(P); press(P, step, method)
            else:
                P.pg.locator("[data-probe-verify]").click(); P.pg.locator(".confirm-card").wait_for(); P.idle()
            asks.append(confirm_text(P))
            ok("... %s: nothing sent before the answer" % name, not sent(P), sent(P)) if i == 0 else None
            confirm(P)
            got.append(sent(P)[0] if len(sent(P)) == 1 else sent(P))
            P.close()
        ok("... the scripts, %s" % name, got == expected, got)
        homes = [("La stampante prima esegue l'homing." in a) for a in asks]
        ok("... «The printer homes first» where something is homed, %s" % name, homes == [("G28" in e or "TOUCH_HOME" in e) for e in expected], homes)
        if name == "Z at 0.2":
            ok("... the questions", all(t in a for a, t in zip(asks, ("Calibrare la scansione? | Klipper chiede la prova del foglio al centro del piatto", "L'ugello tocca il centro del piatto, poi la sonda misura da sola.",
                                                                  "Calibrare il tocco? | L'ugello tocca il centro del piatto molte volte, per qualche minuto.", "Verificare la sonda? | L'ugello tocca il centro del piatto 15 volte o più.",
                                                                  "La sonda misura il centro del piatto 10 volte."))), asks)
        if name == "not homed":
            ok("... paper with Z not homed: bring the nozzle near first", "L'ugello parte dall'altezza che ha adesso: prima avvicinalo al piatto a mano." in asks[0], asks[0])

    # «Again»: the model that will be written is there, its saved Z offset goes back to the start
    OFFSET = "L'offset Z salvato in questo modello riparte da capo: controlla il primo strato."
    P = start(b, **printer())
    open_dialog(P)
    said = []
    for step, method in (("scan", "scanPaper"), ("scan", "scanTouch"), ("touch", None)):
        press(P, step, method); said.append(confirm_text(P)); P.pg.locator(".confirm-card .oui-btn:not(.oui-btn--primary)").click(); P.idle()
    ok("... a model already there: the question ends with the Z offset", all(a.split(" | Annulla")[0].endswith(OFFSET) for a in said), said)
    P.pg.locator("[data-probe-name]").fill("nuovo"); press(P, "scan")
    ok("... a new name: nothing said of it", "offset" not in confirm_text(P), confirm_text(P))
    P.close()

    # a hot nozzle
    P = start(b, **printer(ext_t=180.0))
    open_dialog(P)
    ok("... at 180 °C the touch is locked, with the reason", disabled(P, "[data-probe-start=touch]") and "Ugello sotto i 150 °C (ora 180 °C)" in text(P, "[data-probe-step=touch]") and "is-ok" not in P.pg.locator("[data-probe-step=touch] .probe-tick").first.get_attribute("class") and not disabled(P, "[data-probe-start=scan]"), text(P, "[data-probe-step=touch]"))
    P.close()
    P = start(b, **printer(ext_t=180.0, sections={"cartographer touch": {"unsafe_max_touch_temperature": 200}}))
    open_dialog(P)
    ok("... the limit of [cartographer touch]", not disabled(P, "[data-probe-start=touch]") and "sotto i 200 °C" in text(P, "[data-probe-step=touch]"))
    P.close()

    # the paper test: its command has answered, the sheet comes a moment later and lies over the dialog
    P = start(b, **printer())
    open_dialog(P); press(P, "scan")
    P.pg.evaluate("""() => { window.__open = 0; new MutationObserver(() => { const b = document.querySelector('[data-probe-start=scan]'); if (b && !b.disabled) window.__open++; }).observe(document.body, { subtree: true, attributes: true, childList: true }); }""")
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    P.poll(lambda: sent(P))
    P.pg.evaluate("() => { window.__open = 0; }")
    P.pg.wait_for_timeout(500)
    mock.set(mp={"is_active": True, "z_position": 5.0, "z_position_lower": None, "z_position_upper": None})
    P.pg.locator("[data-calibration=manual-probe]").wait_for(); P.pg.wait_for_timeout(2500)
    ok("... between the answer and the paper test the step stays running", P.pg.evaluate("() => window.__open") == 0 and disabled(P, "[data-probe-start=scan]"), P.pg.evaluate("() => window.__open"))
    ok("... the paper test is open: no stop button in the dialog below", P.pg.locator("[data-probe-calibrate] [data-probe-stop]").count() == 0)
    accept = P.pg.locator("[data-calibration=manual-probe] .oui-btn--primary")
    accept.click(trial=True, timeout=3000)
    ok("... the paper test's sheet lies over the dialog and answers", accept.is_enabled())
    P.shot_vp(out + "/paper.png")
    sheet = P.pg.locator("[data-calibration=manual-probe]")
    mock.set(gcode_fail={"ACCEPT": "Probe still moving"})
    accept.click(); P.pg.wait_for_timeout(600)
    mock.set(gcode_fail={}, mp={"is_active": False, "z_position": 5.0, "z_position_lower": None, "z_position_upper": None})
    P.pg.wait_for_timeout(2000)
    ok("... «Accept» refused: the sheet is not closed at the first look without a paper test", sheet.count() == 1)
    mock.set(mp={"is_active": True, "z_position": 5.0, "z_position_lower": None, "z_position_upper": None})
    P.poll(lambda: accept.is_enabled() and "In corso" in text(P, "[data-probe-step=scan]"))   # the sheet and the card both see it again
    mock.set(mp_points=99, pending={"cartographer scan_model default": {"z_offset": "0"}})   # one height only: «Accept» ends it
    accept.click(); began = time.time()
    P.poll(lambda: sheet.count() == 0, 15000)
    ok("... «Accept» taken: the sheet is gone at once, the dialog's stop is in reach", time.time() - began < 3, time.time() - began)
    P.poll(lambda: "Da salvare" in text(P, "[data-probe-step=scan]"), 20000)
    ok("... the paper test over: the state is read again, the step is «Da salvare», «Salva» opens", not disabled(P, "[data-probe-calibrate] [data-probe-save]") and "Rifai" in text(P, "[data-probe-step=scan]"), text(P, "[data-probe-calibrate]"))
    P.pg.locator("[data-probe-calibrate] [data-probe-save]").click(); P.poll(lambda: "SAVE_CONFIG" in sent(P))
    ok("... «Salva» sends one SAVE_CONFIG", sent(P).count("SAVE_CONFIG") == 1, sent(P))
    P.close()

    # Klipper refuses: its words next to the step, which can be started again
    P = start(b, **printer(gcode_fail={"CARTOGRAPHER_TOUCH_CALIBRATE": "Nozzle temperature must be below 150C"}))
    open_dialog(P); run(P, "touch"); P.idle()
    ok("... a refusal next to the step, no search dialog, «Avvia» again", "Nozzle temperature must be below 150C" in text(P, "[data-probe-step=touch]") and search(P).count() == 0 and not disabled(P, "[data-probe-start=touch]"), (text(P, "[data-probe-calibrate]"), search(P).count()))
    mock.set(gcode_fail={})
    run(P, "scan")
    ok("... another start takes the words away", P.pg.locator("[data-probe-error]").count() == 0)
    P.close()

    # a «!!» already in the console at the confirm, which the page has not read yet, is not this run's
    P = start(b, **printer(level_busy_until=0.0, gcode_delay={"CARTOGRAPHER_TOUCH_CALIBRATE": 8}))
    open_dialog(P); press(P, "touch")
    full = re.compile(r"/server/gcode_store\?count=(?!1$)")
    P.pg.route(full, lambda route: route.abort())
    say("!! Nozzle temperature must be below 150C")
    confirm(P); search(P).wait_for()
    P.pg.unroute(full); P.pg.wait_for_timeout(4000)
    ok("... an older «!!» read after the confirm is not this run's: the search stays", mode(P) == "running" and P.pg.locator("[data-probe-error]").count() == 0, (mode(P), P.pg.locator("[data-probe-error]").all_inner_texts()))
    P.close()

    # a section the plugin takes away waits with no value: nothing to save
    P = start(b, pending={"cartographer touch_model default": None}, **printer(status(touch=None)))
    open_dialog(P)
    d = text(P, "[data-probe-step=touch]")
    ok("... a removed section is not «Da salvare»", "Da fare" in d and "Da salvare" not in d and disabled(P, "[data-probe-calibrate] [data-probe-save]"), d)
    closed = P.pg.locator("[data-probe-method=scanTouch]")
    ok("... the closed method is dimmed", closed.evaluate("e => getComputedStyle(e).opacity") == "0.4", closed.evaluate("e => getComputedStyle(e).opacity"))
    P.close()

    # the request ends in the 10 s timeout while Klipper goes on; a «!!» line comes later
    P = start(b, **printer(gcode_502=["CARTOGRAPHER_SCAN_CALIBRATE"]))
    open_dialog(P); press(P, "scan")
    mock.set(level_busy_until=time.time() + 600)
    confirm_btn = P.pg.locator(".confirm-card .oui-btn--primary")
    mock.set(level_busy_until=0.0); confirm_btn.click(); P.poll(lambda: sent(P)); mock.set(level_busy_until=time.time() + 600)
    P.pg.wait_for_timeout(4000)
    ok("... a timeout is not the end: the step stays locked while Klipper is busy, with the stop button", disabled(P, "[data-probe-start=scan]") and P.pg.locator("[data-probe-calibrate] [data-probe-stop]").count() == 1 and "Resta vicino alla stampante." in text(P, "[data-probe-calibrate]"), text(P, "[data-probe-calibrate]"))
    ok("... the step that runs says «In corso»", "In corso" in text(P, "[data-probe-step=scan]") and "Da fare" not in text(P, "[data-probe-step=scan]"), text(P, "[data-probe-step=scan]"))
    say("!! Must home x and y before calibration")
    P.poll(lambda: P.pg.locator("[data-probe-step=scan] [data-probe-error]").count() == 1)
    mock.set(level_busy_until=0.0)
    P.poll(lambda: not disabled(P, "[data-probe-start=scan]"))
    ok("... the console's «!!» next to the step, without the «!!», and the step can be started again", text(P, "[data-probe-step=scan] [data-probe-error]") == "Must home x and y before calibration" and not disabled(P, "[data-probe-start=scan]") and P.pg.locator("[data-probe-stop]").count() == 0)
    P.close()

    # the emergency stop while a step runs
    P = start(b, **printer(gcode_delay={"CARTOGRAPHER_SCAN_CALIBRATE": 6}))
    open_dialog(P); run(P, "scan", "scanTouch")
    stop = P.pg.locator("[data-probe-calibrate] [data-probe-stop]")
    stop.wait_for()
    stop.click(); P.pg.wait_for_timeout(1500)
    ok("... the emergency stop in the dialog, at once; the dialog goes, Klipper's own panel is behind it", [a[0] for a in state()["actions"]].count("printer/emergency_stop") == 1 and P.pg.locator("[data-probe-calibrate]").count() == 0, (state()["actions"], text(P, "body")[:300]))
    P.close()

    # the search, live
    P = start(b, **printer(gcode_502=["CARTOGRAPHER_TOUCH_CALIBRATE"]))
    open_dialog(P); press(P, "touch")
    confirm_btn = P.pg.locator(".confirm-card .oui-btn--primary")
    confirm_btn.click(); P.poll(lambda: sent(P)); mock.set(level_busy_until=time.time() + 600)
    search(P).wait_for()
    ok("... the search's dialog is up while it runs, before the console says anything", mode(P) == "running" and "Ricerca della soglia" in text(P, "[data-probe-search]") and P.pg.locator("[data-probe-search] .dialog-close").count() == 0, mode(P))
    say(*FOUND[:4])
    P.poll(lambda: len(tries(P)) == 2)
    say(*FOUND[4:11])
    P.poll(lambda: len(tries(P)) == 8 and "promette" in text(P, "[data-probe-search]"))
    d = text(P, "[data-probe-search]")
    ok("... live: the columns, the limit, what happens", tries(P)[0] == [500, False, "0,128"] and tries(P)[-1] == [1158, True, "0,006"] and "La 1158 promette bene. Ora 10 tocchi di verifica." in d and "limite 0,010 mm" in d and "soglia provata" in d
       and "Differenza tra i tocchi (mm)" in d and "Resta vicino alla stampante. Una volta partita, la ricerca si ferma solo così:" in d, (tries(P), d))
    P.pg.keyboard.press("Escape"); P.pg.wait_for_timeout(400)
    ok("... Escape does not close it", search(P).count() == 1)
    P.shot_vp(out + "/search.png")
    P.pg.reload(); search(P).wait_for(timeout=15000); P.poll(lambda: len(tries(P)) == 8)
    ok("... after a reload it comes back from the console", mode(P) == "running" and len(tries(P)) == 8, (mode(P), tries(P)))
    mock.set(pending={"cartographer touch_model default": {"threshold": "1158", "speed": "2.0"}})
    say(*FOUND[11:])
    mock.set(level_busy_until=0.0)
    P.poll(lambda: mode(P) == "found", 20000); P.pg.wait_for_timeout(500)
    d = text(P, "[data-probe-search]")
    ok("... found: the threshold and its check", "Soglia trovata: 1158" in d and "10 tocchi di prova, tutti entro 0,011 mm." in d and "Più tardi" in d and "Salva e riavvia" in d, d)
    P.shot_vp(out + "/found.png")
    P.pg.locator("[data-probe-search] [data-probe-save]").click(); P.poll(lambda: "SAVE_CONFIG" in sent(P))
    P.pg.wait_for_timeout(600)
    ok("... «Salva e riavvia» sends one SAVE_CONFIG and closes", sent(P).count("SAVE_CONFIG") == 1 and search(P).count() == 0, sent(P))
    P.close()

    # not found, and tried again higher; a search on this page, its request still out
    P = start(b, **printer(gcode_delay={"CARTOGRAPHER_TOUCH_CALIBRATE": 3}))
    open_dialog(P); run(P, "touch"); search(P).wait_for()
    say(*NOT_FOUND)
    P.poll(lambda: mode(P) == "failed", 20000); P.pg.wait_for_timeout(3500)
    d = text(P, "[data-probe-search]")
    ok("... not found: the words and the next range", "Nessuna soglia trovata" in d and "Nessuna tra 500 e 1200 è abbastanza costante. Pulisci ugello e piatto, poi prova più in alto." in d and "Prova fino a 1800" in d, d)
    t = tries(P)
    heights = P.pg.evaluate("() => [...document.querySelectorAll('.tries__bar')].map(e => e.offsetHeight)")
    ok("... best=infmm: a full column without a figure; a tall one cut, its figure still said", t[1] == [550, False, ""] and heights[1] == heights[2] == 132 and t[2][2] == "0,201", (t, heights))
    P.shot_vp(out + "/not_found.png")
    P.pg.locator("[data-probe-more]").click(); P.pg.locator(".confirm-card").wait_for(); P.idle()
    confirm(P)
    ok("... «Try up to» asks and sends START and MAX", sent(P)[-1] == TOUCH + " START=1200 MAX=1800", sent(P))
    P.close()

    # «Try up to» refused, the calibration dialog not open (a second device): the card says why
    P = start(b, **printer(level_busy_until=time.time() + 600, gcode_fail={"CARTOGRAPHER_TOUCH_CALIBRATE": "Nozzle temperature must be below 150C"}))
    say(*START); search(P).wait_for(timeout=15000)
    say(*NOT_FOUND[1:]); mock.set(level_busy_until=0.0)
    P.poll(lambda: mode(P) == "failed", 20000); P.pg.wait_for_timeout(3500)
    P.pg.locator("[data-probe-more]").click(); P.pg.locator(".confirm-card").wait_for(); P.idle()
    confirm(P); P.idle()
    ok("... a refusal with no calibration dialog open shows on the card", card(P).locator("[data-probe-error]").count() == 1 and "Nozzle temperature must be below 150C" in text(P, ".probe-card"), text(P, ".probe-card"))
    P.close()

    # «!!» in the middle of the search, and a restart of Klipper: the dialog goes
    P = start(b, **printer(level_busy_until=time.time() + 600))
    say(*START, *screen((500, "0.128"))); search(P).wait_for(timeout=15000)
    ok("... a second device sees the running search", mode(P) == "running")
    say("!! Probe triggered prior to movement")
    P.poll(lambda: search(P).count() == 0)
    ok("... a «!!» closes it", search(P).count() == 0)
    say(*START)
    search(P).wait_for(timeout=15000)
    say("// Klipper state: Shutdown")
    P.poll(lambda: search(P).count() == 0)
    ok("... so does a restart of Klipper", search(P).count() == 0)
    P.close()

    P = start(b, **printer(level_busy_until=time.time() + 600))
    say(*START, *screen((500, "0.128"))); search(P).wait_for(timeout=15000)
    P.pg.locator("[data-probe-search] [data-probe-stop]").click(); P.pg.wait_for_timeout(1500)
    ok("... the emergency stop: one request, the dialog goes", [a[0] for a in state()["actions"]].count("printer/emergency_stop") == 1 and search(P).count() == 0, (state()["actions"], search(P).count()))
    P.close()

    # a short loss of the connection (Wi-Fi, a phone waking up): the run is not forgotten
    def away(P):
        before = len(asked(P, "/printer/gcode/help"))
        P.ctx.set_offline(True); P.pg.wait_for_timeout(6000); P.ctx.set_offline(False)
        P.poll(lambda: len(asked(P, "/printer/gcode/help")) > before, 20000); P.pg.wait_for_timeout(1500)
        return len(asked(P, "/printer/gcode/help")) > before
    def running(P): return "In corso" in text(P, "[data-probe-step=scan]") and P.pg.locator("[data-probe-calibrate] [data-probe-stop]").count() == 1
    P = start(b, **printer(gcode_502=["CARTOGRAPHER_SCAN_CALIBRATE"]))
    open_dialog(P); run(P, "scan", "scanTouch"); mock.set(level_busy_until=time.time() + 600)
    P.poll(lambda: running(P))
    read_again = away(P)
    ok("... the connection lost and back during a scan: «In corso» and the stop are there", read_again and running(P), (read_again, text(P, "[data-probe-calibrate]")))
    P.close()

    P = start(b, **printer(gcode_502=["CARTOGRAPHER_TOUCH_CALIBRATE"]))
    open_dialog(P); run(P, "touch"); mock.set(level_busy_until=time.time() + 600)
    search(P).wait_for(); P.pg.wait_for_timeout(2000)
    read_again = away(P)
    say(*NOT_FOUND); mock.set(level_busy_until=0.0)
    P.poll(lambda: mode(P) == "failed", 20000)
    ok("... lost and back during a search that finds nothing: «No threshold found» opens", read_again and mode(P) == "failed", (read_again, mode(P)))
    P.close()

    # … and one that ends while the connection is down still says how it ended
    for lines, end, button in ((NOT_FOUND, "failed", "Prova fino a 1800"), (FOUND[1:], "found", "Salva e riavvia")):
        P = start(b, **printer(gcode_502=["CARTOGRAPHER_TOUCH_CALIBRATE"]))
        open_dialog(P); run(P, "touch"); mock.set(level_busy_until=time.time() + 600)
        search(P).wait_for()
        if end == "found": say(FOUND[0])
        P.pg.wait_for_timeout(2000)
        P.ctx.set_offline(True)
        say(*lines); mock.set(level_busy_until=0.0)
        read_again = away(P)
        P.poll(lambda: mode(P) == end, 15000); P.pg.wait_for_timeout(1500)
        ok("... a search that ends while the connection is down: «%s»" % end, read_again and mode(P) == end and button in text(P, "[data-probe-search]"), (read_again, mode(P)))
        P.close()

    # a refused touch leaves nothing behind: an older search in the console stays closed when the connection comes back
    P = start(b, **printer(gcode_fail={"CARTOGRAPHER_TOUCH_CALIBRATE": "Nozzle temperature must be below 150C"}))
    say(*NOT_FOUND); P.pg.wait_for_timeout(3000)
    before = search(P).count()
    open_dialog(P); run(P, "touch"); P.idle()
    read_again = away(P)
    ok("... a refused touch, the connection lost and back: the older search does not open", before == 0 and read_again and search(P).count() == 0, (before, read_again, mode(P)))
    P.close()

    P = start(b, **printer())
    open_dialog(P)
    ok("... nothing moves: no stop button", P.pg.locator("[data-probe-stop]").count() == 0)
    mock.set(level_busy_until=time.time() + 600)
    P.poll(lambda: P.pg.locator("[data-probe-calibrate] [data-probe-stop]").count() == 1)
    ok("... a second device with the dialog open while Klipper is busy has the stop", P.pg.locator("[data-probe-calibrate] [data-probe-stop]").count() == 1, text(P, "[data-probe-calibrate]"))
    P.close()

    P = start(b, **printer())
    open_dialog(P); press(P, "scan")
    P.pg.route("**/api/gcode", lambda route: route.abort())
    P.pg.route("**/printer/gcode/script", lambda route: route.abort())
    confirm(P); P.poll(lambda: P.pg.locator("[data-probe-step=scan] [data-probe-error]").count() == 1)
    words = text(P, "[data-probe-step=scan]")
    ok("... a request that got lost is said in the dashboard's words", "Non riuscito: stampante non raggiungibile" in words, words)
    P.close()

    # the parser, from the page
    P = start(b, **printer())
    def parse(lines): return P.pg.evaluate("(l) => parseTouchRun(l)", lines)
    r = parse(FOUND)
    ok("... parse: a good search", r["limit"] == 0.01 and r["checks"] == 10 and len(r["tries"]) == 8 and r["tries"][-1] == {"threshold": 1158, "range": 0.006, "ok": True}
       and r["verified"] == {"threshold": 1158, "range": 0.011, "count": 10} and r["done"] == {"threshold": 1158} and r["failed"] is None and r["error"] is None, r)
    r = parse(NOISY)
    ok("... parse: a noisy threshold has no column; one that fails the check is not good, the next one is", [(t["threshold"], t["ok"]) for t in r["tries"]] == [(500, False), (550, False), (1060, False), (1272, True)] and r["done"]["threshold"] == 1272, r)
    r = parse(NOT_FOUND)
    ok("... parse: inf is no number; not found", r["tries"][1] == {"threshold": 550, "range": None, "ok": False} and r["failed"] == {"from": 500, "to": 1200} and r["done"] is None, r)
    r = parse(FOUND + NOT_FOUND)
    ok("... parse: of two searches the last", r["failed"] == {"from": 500, "to": 1200} and r["done"] is None, r)
    r = parse(["// " + line for line in START] + ["!! Must home x and y"])
    ok("... parse: «!!» after the start, «// » accepted", r["error"] == "Must home x and y", r)
    ok("... parse: no start, no search", parse(screen((500, "0.1"))) is None)
    P.close()

    # the verdicts and the tile
    def result(mm, samples=5, method="touch"):
        return [{"message": "%s accuracy at X:150.000 Y:160.000 Z:10.000 (samples=%d retract=1.000 lift_speed=5.0)" % (method, samples), "time": time.time() - 1, "type": "response"},
                {"message": "%s accuracy results:\nmaximum 1.0, minimum 1.0, range %.6f,\naverage 1.0" % (method, mm), "time": time.time(), "type": "response"}]
    for mm, word, figure in ((0.010, "Buona", "0,010 mm"), (0.0101, "Accettabile", "0,0101 mm"), (0.025, "Accettabile", "0,025 mm"), (0.0251, "Scarsa", "0,0251 mm")):
        P = start(b, console_extra=result(mm), **printer())
        P.pg.locator("[data-probe-result]").wait_for()
        d = text(P, "[data-probe-result]")
        ok("... %s mm is «%s»" % (mm, word), word in d and figure in d and "Precisione del tocco" in d and "5 misure nello stesso punto, oggi alle " in d, d)
        P.close()
    P = start(b, console_extra=result(0.006, 10, "probe")[1:], **printer())
    P.pg.locator("[data-probe-result]").wait_for()
    d = text(P, "[data-probe-result]")
    ok("... a scan's test without its count: the date only", "Precisione della scansione" in d and "misure" not in d and "oggi alle" in d, d)
    P.close()
    # the result of «Verify» shows when the run ends
    P = start(b, **printer())
    P.pg.locator("[data-probe-verify]").click(); P.pg.locator(".confirm-card").wait_for(); P.idle()
    mock.set(console_extra=result(0.004))
    confirm(P); P.pg.locator("[data-probe-result]").wait_for(timeout=15000)
    ok("... after «Verifica» the test shows", "0,004 mm" in text(P, "[data-probe-result]"))
    P.close()

    # a guest: rows and the last test, no button, never a dialog
    P = start(b, role="guest", console_extra=result(0.004), level_busy_until=time.time() + 600, **printer(two))
    say(*START, *screen((500, "0.128")))
    P.pg.wait_for_timeout(6000)
    ok("... a guest: rows and test, no button, no dialog", "Soglia 1273" in text(P, ".probe-card") and "0,004 mm" in text(P, ".probe-card") and card(P).locator("button:not(.oui-card__fold)").count() == 0 and search(P).count() == 0 and P.pg.locator("[role=dialog]").count() == 0, (card(P).inner_html()[:600], search(P).count()))
    P.close()

    # a print, or Klipper busy
    P = start(b, printing=True, **printer(two))
    ok("... during a print everything is locked, with the reason", disabled(P, "[data-probe-open]") and disabled(P, "[data-probe-verify]") and disabled(P, "[data-probe-model=scan]") and "Non disponibile durante una stampa" in text(P, ".probe-card"), text(P, ".probe-card"))
    P.close()
    P = start(b, **printer())
    open_dialog(P); press(P, "touch")
    P.pg.route("**/api/printer?*", lambda route: route.abort())
    mock.set(level_busy_until=time.time() + 600)
    confirm(P); P.pg.wait_for_timeout(800)
    ok("... Klipper busy at the confirm, before the page knows: nothing sent", not sent(P), sent(P))
    P.close()

    # 320 px, the light page, the wide font
    long = status(scan="pei_liscio_da_una_parte", scans=["default", "pei_liscio_da_una_parte"], touches=["default", "pei"])
    P = start(b, 320, light=True, wide_font=True, console_extra=result(0.0251, 100), **printer(long))
    card(P).scroll_into_view_if_needed(); card(P).screenshot(path=out + "/card_320.png", animations="disabled")
    ok("... 320 px: nothing cut or out of the card", P.pg.evaluate(STICKS, ".probe-card") == [], P.pg.evaluate(STICKS, ".probe-card"))
    open_dialog(P); P.shot_vp(out + "/calibrate_320.png", 700)
    ok("... 320 px: nothing cut or out of the dialog", P.pg.evaluate(STICKS, "[data-probe-calibrate] .modal-card") == [], P.pg.evaluate(STICKS, "[data-probe-calibrate] .modal-card"))
    P.close()
    P = start(b, 320, light=True, wide_font=True, level_busy_until=time.time() + 600, **printer())
    many = [(500 + 100 * i, "0.%03d" % max(5, 160 - 5 * i)) for i in range(34)]
    say(*START, *screen(*many)); search(P).wait_for(timeout=15000); P.idle()
    P.shot_vp(out + "/search_320.png", 700)
    ok("... 320 px, many thresholds: 32 columns, nothing out of the dialog", len(tries(P)) == 32 and P.pg.evaluate(STICKS, "[data-probe-search] .modal-card") == [], (len(tries(P)), P.pg.evaluate(STICKS, "[data-probe-search] .modal-card")))
    P.close()

    # the pictures to look at
    for width in (390, 1280):
        P = start(b, width, console_extra=result(0.004), **printer(status("pei", "pei", ["default", "pei"], ["default", "pei"]), sections={"cartographer touch_model pei": {"threshold": 1273, "speed": 2}}))
        P.pg.locator("[data-probe-result]").wait_for(); P.idle()
        card(P).scroll_into_view_if_needed(); card(P).screenshot(path=out + "/card_%d.png" % width, animations="disabled")
        P.shot_vp(out + "/page_%d.png" % width, P.vh)
        P.close()
        P = start(b, width, **printer(status(touch=None)))
        open_dialog(P); P.shot_vp(out + "/calibrate_%d.png" % width, P.vh)
        P.close()

    # 1.206.0: Beacon and Klipper's eddy probes
    def beacon(model="default", saved=("default",), sections=None, beacon_settings=None, **kw):
        return dict({"twist_kind": "klipper", "extra_commands": ["BEACON_CALIBRATE"], "beacon": {"model": model},
                     "sections": dict({"beacon": beacon_settings or {}, "bed_mesh": {"zero_reference_position": [150, 160]}}, **{"beacon model " + n.lower(): {} for n in saved}, **(sections or {})),
                     "raw_sections": {"beacon model " + n: {"model_coef": "1"} for n in saved}, "ext_t": 27.0, "ext_target": 0.0}, **kw)
    EDDY = "probe_eddy_current My_Eddy"
    def eddy(drive=True, scan=True, tap=0, can_tap=True, homes_z=False, low=-1, **kw):
        section = {"reg_drive_current": 15}
        if scan: section["calibrate"] = "0.05:3200000.0"
        if tap: section["tap_threshold"] = tap
        return dict({"twist_kind": "klipper", "extra_commands": ["PROBE_EDDY_CURRENT_CALIBRATE"] + (["PROBE_EDDY_CURRENT_TAP_CALIBRATE"] if can_tap else []),
                     "sections": {EDDY.lower(): section, "stepper_z": {"position_min": low}, "bed_mesh": {"zero_reference_position": [150, 160]}},
                     "raw_sections": {EDDY: {"reg_drive_current": "15"} if drive else {}}, "z_pin": "probe:z_virtual_endstop" if homes_z else "^PA1", "ext_t": 27.0, "ext_target": 0.0}, **kw)
    def states(P): return [P.pg.locator("[data-probe-step=%s] .oui-badge" % i).inner_text() if P.pg.locator("[data-probe-step=%s] .oui-badge" % i).count() else "" for i in ("coil", "scan", "touch")]
    def press_verify(P):
        P.pg.locator("[data-probe-verify]").click(); P.pg.locator(".confirm-card").wait_for(); P.idle()
    def take(P, button):
        """Confirms, gives back what went out, and waits for the run to be over."""
        before = len(sent(P))
        said = confirm_text(P)
        confirm(P); P.poll(lambda: len(sent(P)) > before and not disabled(P, button), 15000)
        return sent(P)[-1], said

    P = start(b, **beacon(model=None, saved=()))
    ok("1.206.0: Beacon: its card, one row «Scan», never calibrated", "Beacon" in text(P, ".probe-card") and "Mai calibrata" in text(P, "[data-probe-row=scan]") and P.pg.locator("[data-probe-row]").count() == 1 and P.pg.locator("[data-probe-verify]").count() == 0 and not sent(P), text(P, ".probe-card"))
    open_dialog(P)
    d = text(P, "[data-probe-calibrate]")
    ok("... its steps: contact first, the limit and clean, «Save», the model's name", all(t in d for t in ("La sonda impara a che distanza è il piatto. Con il contatto fa da sola, senza foglio.", "Contatto", "Foglio", "Ugello sotto i 180 °C (ora 27 °C)",
       "Ugello e piatto devono essere puliti", "Scrive la calibrazione in printer.cfg e riavvia Klipper.", "Nome del modello")) and P.pg.locator("[data-probe-method=scanTouch]").get_attribute("aria-pressed") == "true", d)
    P.pg.locator("[data-probe-method=scanPaper]").click()
    d = text(P, "[data-probe-step=scan]")
    ok("... with paper there is no limit and no «clean» line", "Ugello" not in d, d)
    ok("... the model's name starts from «default»", P.pg.locator("[data-probe-name]").input_value() == "default")
    P.close()

    P = start(b, **beacon(ext_t=180.0, beacon_settings={"default_model_name": "Plate"}, model=None, saved=()))
    open_dialog(P)
    ok("... at 180 °C contact is locked, paper is not", disabled(P, "[data-probe-start=scan]") and "(ora 180 °C)" in text(P, "[data-probe-step=scan]"), text(P, "[data-probe-step=scan]"))
    P.pg.locator("[data-probe-method=scanPaper]").click()
    ok("... with paper «Start» is open, the name is default_model_name", not disabled(P, "[data-probe-start=scan]") and P.pg.locator("[data-probe-name]").input_value() == "Plate", P.pg.locator("[data-probe-name]").input_value())
    press(P, "scan"); script, said = take(P, "[data-probe-start=scan]")
    ok("... Beacon: never calibrated, nothing said of a Z offset", "offset" not in said, said)
    ok("... a name from the plugin goes in the command as it is", script.endswith("MODEL_NAME=Plate"), script)
    P.close()
    P = start(b, ext_t=180.0, **{k: v for k, v in beacon(beacon_settings={"contact_max_hotend_temperature": 200}).items() if k != "ext_t"})
    open_dialog(P)
    ok("... the limit of [beacon]", not disabled(P, "[data-probe-start=scan]") and "sotto i 200 °C" in text(P, "[data-probe-step=scan]"))
    P.close()

    P = start(b, **beacon(model="PEI", saved=("default", "PEI", "pei"), pending={"beacon model New": {"model_coef": "1"}, "beacon model default": None}))
    P.pg.locator("[data-probe-model=scan]").click(); P.idle()
    names = [e.strip() for e in P.pg.locator(".oui-menu__item").all_inner_texts()]
    ok("... the menu has the names as written, the new one, not the removed one", names == ["PEI", "pei", "New"] and "poi torna «default»" in text(P, ".oui-menu"), (names, text(P, ".oui-menu")))
    P.pg.locator(".oui-menu__item[data-value=pei]").click(); P.idle()
    ok("... BEACON_MODEL_SELECT with the name as written", sent(P) == ["BEACON_MODEL_SELECT NAME=pei"], sent(P))
    open_dialog(P)
    ok("... the name is the model in use, «Save» is open", P.pg.locator("[data-probe-name]").input_value() == "PEI" and not disabled(P, "[data-probe-calibrate] [data-probe-save]") and "Da salvare" in text(P, "[data-probe-step=scan]"), text(P, "[data-probe-calibrate]"))
    P.close()

    P = start(b, role="guest", **beacon(model="default", saved=("default", "pei")))
    asked_config = [r["u"] for r in P.reqs if "configfile=config," in r["u"] and "beacon" in r["u"]]
    ok("... a guest: the row and its model, no menu, `config` is not asked", "default" in text(P, "[data-probe-row=scan]") and P.pg.locator("[data-probe-model]").count() == 0 and not asked_config, asked_config)
    P.close()

    BM = "BEACON_CALIBRATE MODEL_NAME=default"
    BC = "BEACON_AUTO_CALIBRATE MODEL_NAME=default"
    UP = ["G90"]
    PA = "PROBE_ACCURACY"
    BEACON_CASES = {   # contact, paper, «Verify»
        "homed": (("xyz", 15.3), [j(*UP, MOVE, BC), j(*UP, MOVE, "G1 Z5 F600", BM), j(*UP, MOVE, PA)]),
        "XY only": (("xy", 15.3), [j(*UP, MOVE, BC), j(*UP, MOVE, BM), j("G28", *LIFT, MOVE, PA)]),
        "not homed": (("", 15.3), [j("G28 X Y", *UP, MOVE, BC), j("G28 X Y", *UP, MOVE, BM), j("G28", *LIFT, MOVE, PA)]),
        "Z at 0.2": (("xyz", 0.2), [j(*LIFT, MOVE, BC), j(*LIFT, MOVE, "G1 Z5 F600", BM), j(*LIFT, MOVE, PA)]),
        "only Z": (("z", 15.3), [j("G28 X Y", *UP, MOVE, BC), j("G28 X Y", *UP, MOVE, "G1 Z5 F600", BM), j("G28", *LIFT, MOVE, PA)]),
        "only Z, at 0.2": (("z", 0.2), [j(*LIFT, "G28 X Y", MOVE, BC), j(*LIFT, "G28 X Y", MOVE, "G1 Z5 F600", BM), j(*LIFT, "G28", "G1 Z10 F600", MOVE, PA)]),
    }
    for name in BY_DIALOG:
        (homed, z), expected = BEACON_CASES[name]
        P = start(b, homed=homed, toolhead_z=z, **beacon())
        got, asks = [], []
        open_dialog(P)
        for method in ("scanTouch", "scanPaper"):
            press(P, "scan", method); script, said = take(P, "[data-probe-start=scan]"); got.append(script); asks.append(said)
        P.pg.locator("[data-probe-calibrate] .dialog-close").click(); P.idle()
        press_verify(P); script, said = take(P, "[data-probe-verify]"); got.append(script); asks.append(said)
        ok("... Beacon's scripts, %s" % name, got == expected, got)
        homes = [("La stampante prima esegue l'homing." in a) for a in asks]
        ok("... «The printer homes first», %s" % name, homes == [("G28" in e) for e in expected], homes)
        if name == "Z at 0.2":
            ok("... Beacon's questions", all(t in a for a, t in zip(asks, ("L'ugello tocca il centro del piatto, poi la sonda misura da sola.", "Klipper chiede la prova del foglio", "La sonda misura il centro del piatto 10 volte."))), asks)
        if name == "not homed":
            ok("... Beacon's paper with Z not homed: bring the nozzle near first", "prima avvicinalo al piatto a mano" in asks[1], asks[1])
        P.close()

    P = start(b, **eddy(drive=False, scan=False))
    ok("... eddy: its card, «Scan» only (no threshold yet: «Touch» never calibrated)", "Eddy" in text(P, ".probe-card") and "Mai calibrata" in text(P, "[data-probe-row=scan]") and "Mai calibrata" in text(P, "[data-probe-row=touch]") and P.pg.locator("[data-probe-verify]").count() == 0 and not sent(P), text(P, ".probe-card"))
    open_dialog(P)
    d = text(P, "[data-probe-calibrate]")
    ok("... three steps, no «Save», no model's name, the line about restarts", all(t in d for t in ("Corrente della bobina", "Pochi secondi, con la sonda a 20 mm dal piatto.", "Con il foglio la prima volta, poi anche con il tocco.",
       "Tre prove di fila: stima, affina, verifica.", "A ogni passo Klipper salva e si riavvia.")) and P.pg.locator("[data-probe-step=save]").count() == 0 and P.pg.locator("[data-probe-name]").count() == 0 and states(P) == ["Da fare"] * 3, (d, states(P)))
    ok("... without a threshold the scan's touch is closed; without a scan the touch is", disabled(P, "[data-probe-method=scanTouch]") and disabled(P, "[data-probe-start=touch]") and not disabled(P, "[data-probe-start=coil]") and not disabled(P, "[data-probe-start=scan]"))
    ok("... the touch says nothing of position_min when it is below 0", "position_min" not in d, d)
    P.close()

    P = start(b, **eddy(tap=1719.265))
    rows = text(P, ".probe-card .oui-list")
    ok("... calibrated: the current and the threshold, no badge, «Verify»", "Corrente 15, calibrata" in rows and "Soglia 1719" in rows and "1719," not in rows and P.pg.locator(".probe-card .oui-list .oui-badge").count() == 0 and P.pg.locator("[data-probe-verify]").count() == 1, rows)
    open_dialog(P)
    ok("... all three done, the scan's touch is open", states(P) == ["Fatta"] * 3 and not disabled(P, "[data-probe-method=scanTouch]"), states(P))
    P.close()

    P = start(b, **eddy(can_tap=False))
    ok("... without its command there is no touch", P.pg.locator("[data-probe-row=touch]").count() == 0)
    open_dialog(P)
    ok("... nor its step or the scan's method", P.pg.locator("[data-probe-step=touch]").count() == 0 and P.pg.locator("[data-probe-method]").count() == 0 and not disabled(P, "[data-probe-start=scan]"))
    P.close()

    P = start(b, **eddy(low=0))
    open_dialog(P)
    ok("... position_min at 0: the touch is closed and says why", disabled(P, "[data-probe-start=touch]") and "position_min in [stepper_z] deve essere sotto 0, per esempio -1." in text(P, "[data-probe-step=touch]"), text(P, "[data-probe-step=touch]"))
    P.close()

    # no [stepper_z]: a delta keeps the lowest point in [printer], a generic_cartesian in the [carriage …] of the z axis
    def without_z(low, sections, **kw):
        k = eddy(tap=kw.pop("tap", 126.5), **kw)
        k["sections"].update(dict(sections, stepper_z=None))
        return k
    for tag, sections, words in (("delta, -5", {"printer": {"minimum_z_position": -5}}, None),
                                 ("delta, 0", {"printer": {"minimum_z_position": 0}}, "minimum_z_position in [printer] deve essere sotto 0, per esempio -1."),
                                 ("carriage z, -1", {"carriage z": {"position_min": -1}}, None),
                                 ("a carriage with axis: z, 0", {"carriage main": {"axis": "z", "position_min": 0}}, "position_min in [carriage main] deve essere sotto 0, per esempio -1.")):
        P = start(b, **without_z(-1, sections))
        open_dialog(P)
        step = text(P, "[data-probe-step=touch]")
        ok("... the touch, %s" % tag, disabled(P, "[data-probe-start=touch]") == bool(words) and (words in step if words else "sotto 0" not in step), step)
        P.close()
    P = start(b, homed="", **without_z(-1, {"carriage z": {"endstop_pin": "probe:z_virtual_endstop"}}, drive=False, scan=False, tap=0))
    open_dialog(P); press(P, "coil"); script, said = take(P, "[data-probe-start=coil]")
    ok("... a [carriage z] that homes on the probe: the coil step sends no move", script == "LDC_CALIBRATE_DRIVE_CURRENT CHIP=My_Eddy", script)
    P.close()

    P = start(b, homed="", **eddy(drive=False, scan=False, homes_z=True))
    ok("... a Z endstop never calibrated: no «Verify»", P.pg.locator("[data-probe-verify]").count() == 0)
    open_dialog(P)
    d = text(P, "[data-probe-calibrate]")
    ok("... step 1 by hand, step 2 closed with the reason", "Porta a mano la testina sopra il centro del piatto, a circa 20 mm." in text(P, "[data-probe-step=coil]") and disabled(P, "[data-probe-start=scan]")
       and "Questa stampante fa l'homing di Z con questa sonda" in text(P, "[data-probe-step=scan]"), d)
    press(P, "coil"); script, said = take(P, "[data-probe-start=coil]")
    ok("... and it sends no move", script == "LDC_CALIBRATE_DRIVE_CURRENT CHIP=My_Eddy" and "Porta a mano la testina" in said and "homing" not in said, (script, said))
    P.close()

    for waiting, option in (("coil", "reg_drive_current"), ("scan", "calibrate"), ("touch", "tap_threshold")):
        P = start(b, pending={EDDY: {option: "1"}}, **eddy(tap=126.5))
        open_dialog(P)
        saver = "[data-probe-step=%s] [data-probe-save]" % waiting
        others = [i for i in ("coil", "scan", "touch") if i != waiting]
        ok("... %s to save: «Save and restart» in place of «Start», the others closed" % waiting, P.pg.locator(saver).count() == 1 and text(P, saver) == "Salva e riavvia" and P.pg.locator("[data-probe-start=%s]" % waiting).count() == 0
           and "Da salvare" in text(P, "[data-probe-step=%s]" % waiting) and all(disabled(P, "[data-probe-start=%s]" % i) for i in others), text(P, "[data-probe-calibrate]"))
        P.pg.locator(saver).click(); P.poll(lambda: "SAVE_CONFIG" in sent(P)); P.idle()
        ok("... %s: one SAVE_CONFIG, the dialog closes" % waiting, sent(P) == ["SAVE_CONFIG"] and P.pg.locator("[data-probe-calibrate]").count() == 0, sent(P))
        P.close()

    def tap(*there): return j(*there, *[line for one in ("guess", "refine", "verify") for line in ("G1 Z5 F600", "PROBE_EDDY_CURRENT_TAP_CALIBRATE TAP=" + one)])
    LDC = "LDC_CALIBRATE_DRIVE_CURRENT CHIP=My_Eddy"
    EC = "PROBE_EDDY_CURRENT_CALIBRATE CHIP=My_Eddy"
    Z20 = "G1 Z20 F600"
    def eddy_case(there, coil): return [j(*coil, LDC), j(*there, "G1 Z5 F600", EC), j(*there, "G1 Z5 F600", EC + " MANUAL_METHOD=tap"), tap(*there), j(*there, PA)]
    HOMED_LOW = [*LIFT, MOVE]
    UNHOMED = ["G28", *LIFT, MOVE]
    EDDY_CASES = {   # coil, scan with paper, scan with touch, touch, «Verify»
        "homed": (("xyz", 15.3), eddy_case([*UP, MOVE], [*UP, Z20, MOVE])),
        "XY only": (("xy", 15.3), eddy_case(UNHOMED, ["G28", *UP, Z20, MOVE])),
        "not homed": (("", 15.3), eddy_case(UNHOMED, ["G28", *UP, Z20, MOVE])),
        "Z at 0.2": (("xyz", 0.2), eddy_case(HOMED_LOW, [*UP, Z20, MOVE])),
        "only Z": (("z", 15.3), eddy_case(UNHOMED, ["G28", *UP, Z20, MOVE])),
        "only Z, at 0.2": (("z", 0.2), eddy_case([*LIFT, "G28", "G1 Z10 F600", MOVE], [*LIFT, "G28", Z20, MOVE])),
    }
    # every combination of homed axes and height (with Z not homed, at both heights)
    WHATS = {"cartographer": (CASES, ["scanPaper", "scanTouch", "touch", "verifyTouch", "verifyScan"]), "beacon": (BEACON_CASES, ["scanTouch", "scanPaper", "verifyScan"]),
             "eddy": (EDDY_CASES, ["coil", "scanPaper", "scanTouch", "tap", "verifyScan"])}
    P = start(b, **printer())
    for kind, (cases, whats) in WHATS.items():
        wrong = []
        for name, ((homed, z), expected) in cases.items():
            for height in ((z,) if "z" in homed else (15.3, 0.2)):
                at = {"xy": "xy" in homed, "z": "z" in homed, "low": height < 10, "point": [150, 160], "model": "default", "from": None, "chip": "My_Eddy", "stuck": False}
                got = P.pg.evaluate("([k, whats, at]) => whats.map((w) => probeScript(k, w, at).join('\\n'))", [kind, whats, at])
                if got != expected: wrong.append((name, height, got))
        ok("... every combination of homed axes and height, %s" % kind, not wrong, wrong)
    P.close()

    for name in BY_DIALOG:
        (homed, z), expected = EDDY_CASES[name]
        P = start(b, homed=homed, toolhead_z=z, **eddy(tap=126.5))
        got, asks = [], []
        open_dialog(P)
        for step, method in (("coil", None), ("scan", "scanPaper"), ("scan", "scanTouch"), ("touch", None)):
            press(P, step, method); script, said = take(P, "[data-probe-start=%s]" % step); got.append(script); asks.append(said)
        P.pg.locator("[data-probe-calibrate] .dialog-close").click(); P.idle()
        press_verify(P); script, said = take(P, "[data-probe-verify]"); got.append(script); asks.append(said)
        ok("... eddy's scripts, %s" % name, got == expected, got)
        ok("... no search dialog for eddy's touch, %s" % name, search(P).count() == 0)
        homes = [("La stampante prima esegue l'homing." in a) for a in asks]
        ok("... «The printer homes first», eddy, %s" % name, homes == [("G28" in e) for e in expected], homes)
        if name == "Z at 0.2":
            ok("... eddy's questions", all(t in a for a, t in zip(asks, ("Calibrare la corrente della bobina? | La sonda si ferma a 20 mm sopra il centro del piatto per pochi secondi.", "Klipper chiede la prova del foglio",
               "L'ugello tocca il centro del piatto, poi la sonda misura da sola.", "Calibrare il tocco? | L'ugello tocca il centro del piatto circa sette volte. Ugello e piatto devono essere puliti. Resta vicino alla stampante: se l'ugello continua a spingere sul piatto, usa l'arresto di emergenza.",
               "La sonda misura il centro del piatto 10 volte."))), asks)
        P.close()

    # a hot nozzle does not lock the eddy probe; a refusal is said next to the step
    P = start(b, gcode_fail={"G90": "Unable to detect tap: no contact"}, **dict(eddy(tap=126.5), ext_t=250.0))
    open_dialog(P)
    ok("... eddy: clean without a limit", not disabled(P, "[data-probe-start=touch]") and "Ugello e piatto devono essere puliti" in text(P, "[data-probe-step=touch]") and "sotto i" not in text(P, "[data-probe-step=touch]"), text(P, "[data-probe-step=touch]"))
    run(P, "touch"); P.idle()
    ok("... a refused touch: Klipper's words next to the step", "Unable to detect tap: no contact" in text(P, "[data-probe-step=touch]") and search(P).count() == 0, text(P, "[data-probe-calibrate]"))
    P.close()

    # Beacon's names are case sensitive: what is typed keeps its capitals
    P = start(b, **beacon(model="PEI", saved=("PEI",)))
    open_dialog(P)
    box = P.pg.locator("[data-probe-name]")
    box.press("End"); box.press("Backspace"); box.press_sequentially("I")
    ok("... Beacon: a capital typed stays", box.input_value() == "PEI", box.input_value())
    box.fill("Plate A_2!")
    press(P, "scan"); script, said = take(P, "[data-probe-start=scan]")
    ok("... Beacon: a new name has no saved Z offset", "offset" not in said, said)
    ok("... and goes in the command; spaces and signs do not", script.endswith("MODEL_NAME=PlateA_2"), script)
    P.close()

    # the scan with touch answers at once; Klipper is busy a moment later, for about a minute
    P = start(b, **eddy(tap=126.5))
    open_dialog(P); press(P, "scan", "scanTouch")
    confirm(P); P.poll(lambda: sent(P)); mock.set(level_busy_until=time.time() + 600)
    P.pg.wait_for_timeout(5000)
    ok("... eddy's scan with touch, answered and then busy: «In corso», everything closed, the emergency stop", "In corso" in text(P, "[data-probe-step=scan]")
       and all(disabled(P, "[data-probe-start=%s]" % i) for i in ("coil", "scan", "touch")) and P.pg.locator("[data-probe-calibrate] [data-probe-stop]").count() == 1, text(P, "[data-probe-calibrate]"))
    mock.set(pending={EDDY: {"calibrate": "1"}}, level_busy_until=0.0)
    P.poll(lambda: P.pg.locator("[data-probe-step=scan] [data-probe-save]").count() == 1, 20000)
    ok("... and over: «Save and restart», no stop button", P.pg.locator("[data-probe-step=scan] [data-probe-save]").count() == 1 and P.pg.locator("[data-probe-stop]").count() == 0, text(P, "[data-probe-calibrate]"))
    P.close()

    # two probes on one printer: the card of the first, Cartographer, Beacon, eddy
    every = {"carto": status(), "beacon": {"model": "default"}, "raw_sections": {EDDY: {}},
             "sections": {"cartographer": {}, "beacon": {}, EDDY.lower(): {}}}
    for title, commands in (("Cartographer", ["CARTOGRAPHER_TOUCH_CALIBRATE", "BEACON_CALIBRATE", "PROBE_EDDY_CURRENT_CALIBRATE"]), ("Beacon", ["BEACON_CALIBRATE", "PROBE_EDDY_CURRENT_CALIBRATE"])):
        P = start(b, extra_commands=commands, **every)
        head = text(P, ".probe-card")
        ok("... two probes: the card says %s" % title, card(P).count() == 1 and title in head and "Eddy" not in head, head)
        P.close()

    # a guest with an eddy probe
    P = start(b, role="guest", **eddy(tap=126.5))
    queries = [r["u"] for r in P.reqs if "configfile=" in r["u"] and "save_config_pending" in r["u"]]
    rows = text(P, ".probe-card")
    ok("... a guest, eddy: the rows from the settings, no button, `config` not asked", "Corrente 15, calibrata" in rows and "Soglia" in rows and card(P).locator("button:not(.oui-card__fold)").count() == 0
       and queries and not any("config," in u for u in queries), (rows, queries))
    P.close()

    # 320 px, the wide font, the longest texts; the pictures
    for tag, kw in (("beacon", beacon(model="pei_liscio_da_una_parte", saved=("default", "pei_liscio_da_una_parte"))), ("eddy", eddy(drive=False, scan=False, homes_z=True, low=0)), ("eddy_save", eddy(tap=126.5, pending={EDDY: {"calibrate": "1"}}))):
        P = start(b, 320, light=True, wide_font=True, **kw)
        card(P).scroll_into_view_if_needed(); card(P).screenshot(path=out + "/card_%s_320.png" % tag, animations="disabled")
        sticks = P.pg.evaluate(STICKS, ".probe-card")
        open_dialog(P); P.shot_vp(out + "/calibrate_%s_320.png" % tag, P.vh)
        sticks += P.pg.evaluate(STICKS, "[data-probe-calibrate] .modal-card")
        ok("... 320 px, %s: nothing cut or out" % tag, sticks == [], sticks)
        P.close()
    for width in (390, 1280):
        for tag, kw in (("beacon", beacon(model=None, saved=())), ("eddy", eddy(tap=0))):
            P = start(b, width, console_extra=result(0.004, 10, "probe"), **kw)
            P.pg.locator("[data-probe-result]").wait_for(); P.idle()
            card(P).scroll_into_view_if_needed(); card(P).screenshot(path=out + "/card_%s_%d.png" % (tag, width), animations="disabled")
            open_dialog(P); P.shot_vp(out + "/calibrate_%s_%d.png" % (tag, width), P.vh)
            P.close()

    # the search's chart: up to four columns, a label each
    P = start(b, level_busy_until=time.time() + 600, **printer())
    say(*START, *screen((500, "0.128"), (600, "0.065"))); search(P).wait_for(timeout=15000)
    P.poll(lambda: len(tries(P)) == 2)
    labels = P.pg.locator(".tries__labels span").all_inner_texts()
    ok("... two columns: both thresholds labelled", labels == ["500", "600"], labels)
    P.close()

    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
