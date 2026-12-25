"""1.205.0: the probe card (Cartographer) on the Control page (Calibration on the computer): the rows and models, the last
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
STICKS = """(root) => { const out = []; const box = document.querySelector(root).getBoundingClientRect();
  for (const el of document.querySelectorAll(root + ' *')) { const r = el.getBoundingClientRect(); if (!r.width || el.closest('svg') || el.closest('.tries__labels, .tries__col')) continue;
    if (r.right > box.right + 1 || r.left < box.left - 1) out.push('out ' + el.className);
    if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible' && !el.matches('input, pre')) out.push('cut ' + el.className); }
  for (const el of document.querySelectorAll(root + ' .tries__labels span, ' + root + ' .tries__value')) { const r = el.getBoundingClientRect(); if (el.textContent && (r.right > box.right || r.left < box.left)) out.push('figure out ' + el.textContent); }
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth) out.push('page scrolls sideways');
  return out; }"""

HINT = "Klipper carica da solo «default». Un altro modello va scelto qui dopo ogni riavvio."
PAPER = "CARTOGRAPHER_SCAN_CALIBRATE METHOD=manual MODEL=default"
WITH_TOUCH = "CARTOGRAPHER_SCAN_CALIBRATE METHOD=touch MODEL=default"
TOUCH = "CARTOGRAPHER_TOUCH_CALIBRATE MODEL=default"
MOVE = "G1 X150 Y160 F6000"
def j(*lines): return "\n".join(lines)
# (homed, z) -> the script of each button, as the table of the design has it
CASES = {
    "homed": (("xyz", 15.3), [j("G90", MOVE, "G1 Z5 F600", PAPER), WITH_TOUCH, TOUCH, j("G90", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G90", MOVE, "PROBE_ACCURACY")]),
    "XY only": (("xy", 15.3), [PAPER, j("CARTOGRAPHER_TOUCH_HOME", WITH_TOUCH), TOUCH, j("CARTOGRAPHER_TOUCH_HOME", "G90", "G1 Z10 F600", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G28", "G90", "G1 Z10 F600", MOVE, "PROBE_ACCURACY")]),
    "not homed": (("", 15.3), [j("G28 X Y", PAPER), j("G28 X Y", "CARTOGRAPHER_TOUCH_HOME", WITH_TOUCH), j("G28 X Y", TOUCH),
                               j("G28 X Y", "CARTOGRAPHER_TOUCH_HOME", "G90", "G1 Z10 F600", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G28", "G90", "G1 Z10 F600", MOVE, "PROBE_ACCURACY")]),
    "Z at 0.2": (("xyz", 0.2), [j("G90", "G1 Z10 F600", MOVE, "G1 Z5 F600", PAPER), j("G90", "G1 Z10 F600", WITH_TOUCH), j("G90", "G1 Z10 F600", TOUCH),
                                j("G90", "G1 Z10 F600", MOVE, "CARTOGRAPHER_TOUCH_ACCURACY"), j("G90", "G1 Z10 F600", MOVE, "PROBE_ACCURACY")]),
}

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
    for name, ((homed, z), expected) in CASES.items():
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
        if name == "homed":
            ok("... the questions", all(t in a for a, t in zip(asks, ("Calibrare la scansione? | Klipper chiede la prova del foglio al centro del piatto", "L'ugello tocca il centro del piatto, poi la sonda misura da sola.",
                                                                  "Calibrare il tocco? | L'ugello tocca il centro del piatto molte volte, per qualche minuto.", "Verificare la sonda? | L'ugello tocca il centro del piatto 5 volte.",
                                                                  "La sonda misura il centro del piatto 10 volte."))), asks)
        if name == "XY only":
            ok("... paper with Z not homed: bring the nozzle near first", "L'ugello parte dall'altezza che ha adesso: prima avvicinalo al piatto a mano." in asks[0], asks[0])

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
    mock.set(mp={"is_active": False, "z_position": 0.0, "z_position_lower": None, "z_position_upper": None}, pending={"cartographer scan_model default": {"z_offset": "0"}})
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
    ok("... the emergency stop in the dialog, at once, and the step runs no more", [a[0] for a in state()["actions"]].count("printer/emergency_stop") == 1 and stop.count() == 0, (state()["actions"], stop.count()))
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
        ok("... %s mm is «%s»" % (mm, word), word in d and figure in d and "Precisione del tocco" in d and "5 tocchi nello stesso punto, oggi alle " in d, d)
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

    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
