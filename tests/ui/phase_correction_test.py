"""1.178.0: calibrate and verify from the dashboard (the G-code, the dialog, the progress strip).
1.177.0: the phase correction card on the Control page (Calibration on the computer): its state from the plugin's status
object, the switch (behind a dialog), the reasons next to the motor that is off, and one read at rest.
Usage: phase_correction_test.py <html> <outdir> <port>"""
import sys, os, copy, json, urllib.request
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)

STATUS = {"enabled": True, "active": {"stepper_x": True, "stepper_y": True}, "profile_ok": True, "profile_problems": {}, "profile_error": None,
          "broken": False, "saved": 1796000000.0, "progress": None, "last_run": None,
          "speeds": {"max_speed": 300, "sec_per_speed": {"calibration": 10, "verify": 6},
                     "defaults": {"stepper_x": {"un": 0.7071}, "stepper_y": {"un": 0.7071}}},
          "settings": {"values": {}, "accel_chips": ["adxl345"]}}
PAGES = [{"id": "phase_correction", "path": "/server/phase-correction/", "port": 80}]
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
def fixture(name): return open(os.path.join(FIXTURES, name)).read()
OLD, NEW = "verify-20261205-210649", "verify-20261206-090000"   # both motors / stepper_x only (tests/ui/fixtures/build_phase_reports.py)
REPORTS = {"phase_correction/" + OLD + ".json": fixture(OLD + ".json"), "phase_correction/" + OLD + ".png": "png",
           "phase_correction/" + NEW + ".json": fixture(NEW + ".json"), "phase_correction/calibration-20261204-100000.json": "{}"}
TABLES = {k: v for k, v in json.loads(fixture(OLD + ".json"))["tables_id"].items()}
def status(**kw):
    s = copy.deepcopy(STATUS); s.update(kw); return s
def start(b, width, **kw):
    mock.reset(); mock.set(**kw)
    P = Page(b, mock, width, 844 if width < 1000 else 900); P.goto("controllo", 2200); return P
def text(P): return P.pg.locator(".phase-card").inner_text()
def sent(): return [g for g in mock.gcode() if g.startswith("PHASE_CORRECTION")]

with sync_playwright() as p:
    b = p.chromium.launch()
    for width in (390, 1280):
        tag = f"[{width}] "
        P = start(b, width)
        ok("1.177.0: " + tag + "no plugin, no card", P.pg.locator(".phase-card").count() == 0)
        P.close()

        P = start(b, width, phase_correction=status(), plugin_pages=PAGES)
        t = text(P)
        ok("1.177.0: " + tag + "badge says on, 2 of 2 motors", P.pg.locator("[data-phase-badge]").inner_text() == "Attiva · 2 di 2 motori", P.pg.locator("[data-phase-badge]").inner_text())
        ok("1.177.0: " + tag + "the panel button shows when its page exists", P.pg.locator(".phase-card [data-plugin-page=phase_correction]").count() == 1)
        ov = P.pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ok("1.177.0: " + tag + "no horizontal overflow", ov <= 0, ov)
        P.shot(f"{out}/phase_{width}.png")
        P.reqs.clear(); P.pg.wait_for_timeout(10000)
        reads = [r for r in P.reqs if r["u"].startswith("/printer/objects/query?phase_correction")]
        ok("1.177.0: " + tag + "at rest no read repeats", len(reads) == 0, len(reads))
        P.close()

        P = start(b, width, phase_correction=status())
        reads = [r for r in P.reqs if r["u"].startswith("/printer/objects/query?phase_correction")]
        ok("1.177.0: " + tag + "one read when the card opens", len(reads) == 1, len(reads))
        ok("1.177.0: " + tag + "no panel button without its page", P.pg.locator(".phase-card [data-plugin-page]").count() == 0)
        P.pg.locator("[data-phase-switch]").click(); P.pg.wait_for_timeout(500)
        ok("1.177.0: " + tag + "Turn off asks first and sends nothing yet", P.pg.locator(".confirm-card").count() == 1 and sent() == [], sent())
        P.pg.locator(".confirm-card .oui-btn:not(.oui-btn--primary)").click(); P.pg.wait_for_timeout(500)
        ok("1.177.0: " + tag + "Cancel sends nothing", sent() == [])
        P.pg.locator("[data-phase-switch]").click(); P.pg.wait_for_timeout(500)
        P.pg.locator(".confirm-card .oui-btn--primary").click(); P.pg.wait_for_timeout(2200)
        ok("1.177.0: " + tag + "Turn off sends PHASE_CORRECTION_DISABLE", sent() == ["PHASE_CORRECTION_DISABLE"], sent())
        reads = [r for r in P.reqs if r["u"].startswith("/printer/objects/query?phase_correction")]
        ok("1.177.0: " + tag + "one more read after the switch", len(reads) == 2, len(reads))
        ok("1.177.0: " + tag + "badge says off", P.pg.locator("[data-phase-badge]").inner_text() == "Spenta", P.pg.locator("[data-phase-badge]").inner_text())
        P.pg.locator("[data-phase-switch]").click(); P.pg.wait_for_timeout(500)
        P.pg.locator(".confirm-card .oui-btn--primary").click(); P.pg.wait_for_timeout(2200)
        ok("1.177.0: " + tag + "Turn on sends PHASE_CORRECTION_ENABLE with no FORCE", sent()[-1:] == ["PHASE_CORRECTION_ENABLE"], sent())
        P.close()

        P = start(b, width, phase_correction=status(active={"stepper_x": True, "stepper_y": False}, profile_ok=False, profile_problems={"stepper_y": ["mres 2->3"]}))
        ok("1.177.0: " + tag + "badge counts 1 of 2", P.pg.locator("[data-phase-badge]").inner_text() == "Attiva · 1 di 2 motori", P.pg.locator("[data-phase-badge]").inner_text())
        y = P.pg.locator("[data-phase-motor=stepper_y]").inner_text(); x = P.pg.locator("[data-phase-motor=stepper_x]").inner_text()
        ok("1.177.0: " + tag + "the Y motor says it is off and why, next to it", "mres 2->3" in y and "mres" not in x, (x, y))
        P.close()

        P = start(b, width, phase_correction=status(broken=True))
        ok("1.177.0: " + tag + "broken is a danger tile", P.pg.locator(".phase-card .oui-tile--danger[data-phase-broken]").count() == 1)
        P.close()

        P = start(b, width, phase_correction=status(), printing=True)
        sw = P.pg.locator("[data-phase-switch]")
        ok("1.177.0: " + tag + "while printing the switch is disabled with the reason", sw.is_disabled() and "Non disponibile durante una stampa" in text(P), text(P))
        P.close()

        P = start(b, width, phase_correction=status(saved=None, enabled=False, active={"stepper_x": False, "stepper_y": False}), plugin_pages=PAGES)
        ok("1.177.0: " + tag + "not calibrated: says so, no switch", "Non ancora calibrata" in text(P) and P.pg.locator("[data-phase-switch]").count() == 0, text(P))
        ok("1.177.0: " + tag + "not calibrated: the panel button is there to calibrate", P.pg.locator(".phase-card [data-plugin-page=phase_correction]").count() == 1)
        P.close()

        P = start(b, width, phase_silent=True)
        ok("1.177.0: " + tag + "a plugin that does not answer: one plain line", P.pg.locator(".phase-card [data-phase-silent]").count() == 1 and "non risponde" in text(P) and P.pg.locator(".confirm-card, [data-phase-switch]").count() == 0, text(P))
        P.close()

        P = start(b, width, phase_correction=status(progress={"mode": "calibration", "stepper": "stepper_x", "index": 1, "total": 10}))
        ok("1.177.0: " + tag + "a measurement runs: switch disabled with the reason", P.pg.locator("[data-phase-switch]").is_disabled() and "misura" in P.pg.locator("[data-phase-lock]").inner_text(), text(P))
        P.close()

        P = start(b, width, phase_correction=status(active={"stepper_x": True, "stepper_y": False}, profile_problems={"stepper_y": ["mres 2->3"]}))
        P.pg.evaluate("() => { document.documentElement.setAttribute('data-mode', 'light'); }"); P.pg.wait_for_timeout(300)
        ratio = P.pg.evaluate("""() => {
          const lum = (c) => { const m = c.match(/[\\d.]+/g).map(Number); const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
          const fg = lum(getComputedStyle(document.querySelector('.phase-motor__off')).color);
          const bg = lum(getComputedStyle(document.documentElement).getPropertyValue('--oui-bg').trim() ? (() => { const d = document.createElement('div'); d.style.color = getComputedStyle(document.documentElement).getPropertyValue('--oui-bg'); document.body.appendChild(d); const c = getComputedStyle(d).color; d.remove(); return c; })() : 'rgb(255,255,255)');
          return (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05); }""")
        ok("1.177.0: " + tag + "the off motor's text reads on the light page (>= 4.5:1)", ratio >= 4.5, ratio)
        P.close()

        P = start(b, width, phase_correction=status(), role="guest")
        ok("1.177.0: " + tag + "a guest sees the state, no switch", P.pg.locator("[data-phase-badge]").count() == 1 and P.pg.locator("[data-phase-switch]").count() == 0)
        P.close()

    # 1.178.0: the G-code of a run (pure), exposed as window.phaseCommand
    P = start(b, 390, phase_correction=status())
    def cmd(kind, choice, st=None): return P.pg.evaluate("([k, c, s]) => { try { return window.phaseCommand(k, c, s); } catch (e) { return 'ERR ' + e.message; } }", [kind, choice, st or STATUS])
    ok("1.178.0: nothing changed sends the bare command", cmd("calibrate", {}) == "PHASE_CORRECTION_CALIBRATE", cmd("calibrate", {}))
    ok("1.178.0: one motor, quick, limit 150", cmd("calibrate", {"stepper": "stepper_y", "points": "quick", "limit": "150"}) == "PHASE_CORRECTION_CALIBRATE STEPPER=stepper_y SPEEDS=20,32.1,51.4,82.5,132.3,212.1 MAX_SPEED=150", cmd("calibrate", {"stepper": "stepper_y", "points": "quick", "limit": "150"}))
    ok("1.178.0: lowest 100", cmd("calibrate", {"stepper": "stepper_y", "points": "quick", "limit": "150", "lowest": "100"}) == "PHASE_CORRECTION_CALIBRATE STEPPER=stepper_y SPEEDS=100,116.2,135.1,157,182.5,212.1 MAX_SPEED=150", cmd("calibrate", {"stepper": "stepper_y", "points": "quick", "limit": "150", "lowest": "100"}))
    r = cmd("calibrate", {"stepper": "stepper_y", "points": "quick", "limit": "150", "lowest": "250"})
    ok("1.178.0: a lowest speed above the top is refused with the reason", r.startswith("ERR ") and "212.1" in r, r)
    capped = cmd("calibrate", {"points": "quick", "limit": "250"}, status(speeds={"max_speed": 300, "defaults": {"stepper_x": {"un": 0.5}, "stepper_y": {"un": 0.5}}}))
    want = "PHASE_CORRECTION_CALIBRATE SPEEDS=" + ",".join(('%.1f' % (20 * 14 ** (i / 5))).rstrip('0').rstrip('.') for i in range(6)) + " MAX_SPEED=250"
    ok("1.178.0: the top motor speed is capped at 280", capped == want, (capped, want))
    r = cmd("calibrate", {"limit": "150"})
    want = "PHASE_CORRECTION_CALIBRATE SPEEDS=" + ",".join(('%.1f' % (20 * (212.13 / 20) ** (i / 11))).rstrip('0').rstrip('.') for i in range(12)) + " MAX_SPEED=150"
    ok("1.178.0: a limit change alone sends SPEEDS up to the computed top (212.1) and MAX_SPEED", r == want and "212.1 MAX_SPEED=150" in r, (r, want))
    ok("1.178.0: verify with repeats 5 and the sweep", cmd("verify", {"repeats": "5", "sweep": True}) == "PHASE_CORRECTION_VERIFY REPEATS=5 SWEEP=1", cmd("verify", {"repeats": "5", "sweep": True}))
    r = cmd("verify", {"limit": "150", "sweep": True})
    ok("1.184.1: the fine sweep is refused under a lowered limit (the plugin's docs do not say it follows MAX_SPEED)", r.startswith("ERR ") and "sweep" in r.lower(), r)
    ok("1.178.0: verify afterwards is a second line", cmd("calibrate", {"verifyAfter": True, "model": "static"}) == "PHASE_CORRECTION_CALIBRATE MODEL=static\nPHASE_CORRECTION_VERIFY", cmd("calibrate", {"verifyAfter": True, "model": "static"}))
    P.close()

    for width in (390, 1280):
        tag = f"[{width}] "
        P = start(b, width, phase_correction=status())
        ok("1.178.0: " + tag + "Calibrate and Verify buttons", P.pg.locator("[data-phase-calibrate]").count() == 1 and P.pg.locator("[data-phase-verify]").count() == 1)
        P.pg.locator("[data-phase-calibrate]").click(); P.pg.wait_for_timeout(700)
        d = P.pg.locator("[data-phase-dialog]")
        ok("1.178.0: " + tag + "the dialog opens with the estimate (12 points x 2 motors x 10 s = about 4 min)", d.count() == 1 and "circa 4 min" in d.inner_text(), d.inner_text() if d.count() else "")
        P.shot(f"{out}/phase_dialog_{width}.png")
        ok("1.178.0: " + tag + "the lowest speed starts at 20, the limit at the printer's 300", P.pg.locator("[data-phase-lowest]").input_value() == "20" and P.pg.locator("[data-phase-limit]").input_value() == "300")
        P.pg.locator("[data-phase-lowest]").fill("100"); P.pg.wait_for_timeout(200)
        P.pg.locator("[data-phase-lowest]").fill("300"); P.pg.wait_for_timeout(200)
        ok("1.178.0: " + tag + "a lowest speed above the top shows the reason and blocks Start", P.pg.locator("[data-phase-problem]").count() == 1 and P.pg.locator("[data-phase-start]").is_disabled(), P.pg.locator("[data-phase-dialog]").inner_text())
        P.pg.locator("[data-phase-lowest]").fill("20")
        P.pg.locator("[data-phase-start]").click(); P.pg.wait_for_timeout(600)
        ok("1.178.0: " + tag + "Start asks first, sends nothing yet, says what moves", P.pg.locator(".confirm-card").count() == 1 and "300 mm/s" in P.pg.locator(".confirm-card").inner_text() and sent() == [], P.pg.locator(".confirm-card").inner_text() if P.pg.locator(".confirm-card").count() else "")
        P.pg.locator(".confirm-card .oui-btn--primary").click(); P.pg.wait_for_timeout(800)
        ok("1.178.0: " + tag + "homed: the script is the bare command", mock.gcode()[-1:] == ["PHASE_CORRECTION_CALIBRATE"], mock.gcode()[-3:])
        ok("1.184.1: " + tag + "before the first progress the card says it is starting and Calibrate is locked", P.pg.locator("[data-phase-starting]").count() == 1 and P.pg.locator("[data-phase-calibrate]").is_disabled(), text(P))
        P.close()

        P = start(b, width, phase_correction=status(), homed="")
        P.pg.locator("[data-phase-verify]").click(); P.pg.wait_for_timeout(700)
        P.pg.locator("[data-phase-start]").click(); P.pg.wait_for_timeout(600)
        P.pg.locator(".confirm-card .oui-btn--primary").click(); P.pg.wait_for_timeout(800)
        ok("1.178.0: " + tag + "not homed: the script starts with G28", mock.gcode()[-1:] == ["G28\nPHASE_CORRECTION_VERIFY"], mock.gcode()[-3:])
        P.close()

        P = start(b, width, phase_correction=status())
        P.pg.locator("[data-phase-calibrate]").click(); P.pg.wait_for_timeout(700)
        mock.set(printing=True); P.pg.wait_for_timeout(5000)
        ok("1.178.0: " + tag + "a print starts while the dialog is open: Start is refused with the reason", P.pg.locator("[data-phase-start]").is_disabled() and "durante una stampa" in P.pg.locator("[data-phase-dialog]").inner_text(), P.pg.locator("[data-phase-dialog]").inner_text())
        P.pg.evaluate("() => window.klippeyeBack()"); P.pg.wait_for_timeout(700)
        ok("1.178.0: " + tag + "back closes the dialog", P.pg.locator("[data-phase-dialog]").count() == 0)
        P.close()

        P = start(b, width, phase_correction=status(progress={"mode": "calibration", "stepper": "stepper_x", "index": 6, "total": 24, "speed": 40, "eta": 480}))
        run = P.pg.locator("[data-phase-run]")
        ok("1.178.0: " + tag + "the strip shows point, speed and time left", run.count() == 1 and "Punto 6 di 24" in run.inner_text() and "40 mm/s" in run.inner_text() and "circa 8 min" in run.inner_text(), run.inner_text() if run.count() else "")
        ok("1.178.0: " + tag + "while it runs Calibrate and Verify are disabled", P.pg.locator("[data-phase-calibrate]").is_disabled())
        P.reqs.clear(); P.pg.wait_for_timeout(5300)
        reads = [r for r in P.reqs if r["u"].startswith("/printer/objects/query?phase_correction")]
        ok("1.185.0: " + tag + "it follows the 1 s printer read: no timer of its own while progress is set", len(reads) == 0, len(reads))
        P.pg.locator("[data-phase-stop]").click(); P.pg.wait_for_timeout(600)
        ok("1.178.0: " + tag + "Stop asks first", P.pg.locator(".confirm-card").count() == 1 and not [r for r in P.reqs if r["u"] == "/printer/phase_correction/stop"])
        P.pg.locator(".confirm-card .oui-btn--primary").click(); P.pg.wait_for_timeout(600)
        ok("1.178.0: " + tag + "Stop posts to the plugin's stop endpoint", [r for r in P.reqs if r["u"] == "/printer/phase_correction/stop" and r["m"] == "POST"] != [], [r["u"] for r in P.reqs][-5:])
        mock.set(phase_correction=status(progress=None, last_run={"mode": "calibration", "started": 1796000100, "finished": 1796000900, "ok": False, "error": "boom", "stopped": True}))
        P.pg.wait_for_timeout(2600)
        ok("1.178.0: " + tag + "the run ends: the strip says it was stopped", "fermata" in text(P) and P.pg.locator("[data-phase-run]").count() == 0, text(P))
        P.reqs.clear(); P.pg.wait_for_timeout(5000)
        reads = [r for r in P.reqs if r["u"].startswith("/printer/objects/query?phase_correction")]
        ok("1.178.0: " + tag + "polling stops when progress is null", len(reads) == 0, len(reads))
        mock.set(phase_correction=status(progress=None, last_run={"mode": "verify", "started": 1796001000, "finished": 1796001500, "ok": False, "error": "boom", "stopped": False}))
        P.pg.evaluate("() => 0"); P.close()

        P = start(b, width, phase_correction=status(last_run={"mode": "verify", "started": 5, "ok": True, "stopped": False}))
        ok("1.178.0: " + tag + "an old last_run is not shown as news", P.pg.locator("[data-phase-result]").count() == 0)
        P.close()

        P = start(b, width, phase_correction=status())
        mock.set(phase_correction=status(progress={"mode": "calibration", "stepper": "stepper_x", "index": 2, "total": 12, "speed": 30, "eta": 300}))
        P.pg.wait_for_timeout(2200)
        ok("1.185.0: " + tag + "a run started elsewhere shows its progress and locks the buttons", P.pg.locator("[data-phase-run]").count() == 1 and "Punto 2 di 12" in P.pg.locator("[data-phase-run]").inner_text() and P.pg.locator("[data-phase-calibrate]").is_disabled(), text(P))
        mock.set(phase_correction=status(progress=None, last_run={"mode": "calibration", "started": 1796002000, "finished": 1796002500, "ok": True, "stopped": False}))
        P.pg.wait_for_timeout(2600)
        ok("1.185.0: " + tag + "the card reloads and shows the result", P.pg.locator("[data-phase-run]").count() == 0 and P.pg.locator("[data-phase-result]").count() == 1 and not P.pg.locator("[data-phase-calibrate]").is_disabled(), text(P))
        P.close()

        P = start(b, width, phase_correction=status())
        mock.set(phase_correction=status(progress={"mode": "calibration", "stepper": "stepper_x", "index": 2, "total": 12}, last_run={"mode": "calibration", "started": 1796003000}))
        P.pg.wait_for_timeout(2200)
        mock.set(phase_correction=status(progress=None, last_run={"mode": "calibration", "started": 1796003000, "finished": 1796003500, "ok": True, "stopped": False}))
        P.pg.wait_for_timeout(2600)
        ok("1.185.0: " + tag + "a run whose last_run starts with it shows the result once finished", P.pg.locator("[data-phase-run]").count() == 0 and P.pg.locator("[data-phase-result]").count() == 1, text(P))
        P.close()

        P = start(b, width)
        asked = json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())["printer_with"]
        ok("1.185.0: " + tag + "no phase_correction is asked when the plugin is missing", asked and all("phase_correction" not in w for w in asked) and "idle_timeout" in asked[-1], asked[-3:])
        P.close()

        P = start(b, width, phase_correction=status(), role="guest")
        ok("1.178.0: " + tag + "a guest has no start button", P.pg.locator("[data-phase-calibrate], [data-phase-verify]").count() == 0)
        P.close()

        P = start(b, width, phase_correction=status(saved=None, enabled=False, active={"stepper_x": False, "stepper_y": False}))
        ok("1.178.0: " + tag + "not calibrated: Calibrate yes, Verify no", P.pg.locator("[data-phase-calibrate]").count() == 1 and P.pg.locator("[data-phase-verify]").count() == 0)
        P.close()

        P = start(b, width, phase_correction=status(results_root="config", results_path="phase_correction", tables_id=TABLES), phase_reports=REPORTS)
        ok("1.179.0: " + tag + "one read of the results folder when the card opens", len([r for r in P.reqs if r["u"].startswith("/server/files/directory?path=config/phase_correction")]) == 1)
        x, y = P.pg.locator("[data-phase-report-motor=stepper_x]"), P.pg.locator("[data-phase-report-motor=stepper_y]")
        ok("1.179.0: " + tag + "each motor shows its newest verification", x.get_attribute("data-phase-report") == NEW + ".json" and y.get_attribute("data-phase-report") == OLD + ".json", [x.get_attribute("data-phase-report"), y.get_attribute("data-phase-report")])
        want = json.loads(fixture(NEW + ".json"))["by_arm"]["on"]["stepper_x"]
        pct = lambda v: ("\u2212" if v < 0 else "+") + str(abs(round(v * 100)))
        tot = want["disp_harm"]["total"]
        line = x.locator("[data-phase-total]").inner_text()
        ok("1.179.0: " + tag + "motor vibration with its interval", line.endswith("%s %% (da %s a %s)" % (pct(tot["change"]), pct(tot["ci"][0]), pct(tot["ci"][1]))), line)
        ok("1.179.0: " + tag + "all vibration", x.locator("[data-phase-band-total]").inner_text().endswith(pct(want["disp_band"]["total"]["change"]) + " %"), x.locator("[data-phase-band-total]").inner_text())
        worst = x.locator("[data-phase-worst]").inner_text()
        ok("1.179.0: " + tag + "the weakest speed", "20 mm/s (%s %%)" % pct(want["disp_harm"]["worst"]["change"]) in worst, worst)
        ok("1.179.0: " + tag + "the chart has an off line, an on line and the interval band", x.locator("[data-phase-line=off]").count() == 1 and x.locator("[data-phase-line=on]").count() == 1 and x.locator("[data-phase-band]").count() == 1)
        box = x.locator(".phase-chart__svg").bounding_box(); card = P.pg.locator(".phase-card").bounding_box()
        ok("1.179.0: " + tag + "the chart fits the card", box and box["width"] > 150 and box["x"] + box["width"] <= card["x"] + card["width"] + 1, [box, card])
        ok("1.179.0: " + tag + "tables that match are not marked", x.locator("[data-phase-older]").count() == 0 and y.locator("[data-phase-older]").count() == 0)
        ok("1.179.0: " + tag + "a calibration older than the verification is not an estimate", P.pg.locator("[data-phase-estimate-only]").count() == 0)
        y.locator("[data-phase-picture]").click(); P.pg.wait_for_timeout(900)
        ok("1.179.0: " + tag + "the picture opens in the photo viewer", P.pg.locator(".photo-viewer img[src*='" + OLD + ".png']").count() == 1)
        P.pg.keyboard.press("Escape"); P.pg.wait_for_timeout(500)
        ok("1.179.0: " + tag + "a report without a picture has no button", x.locator("[data-phase-picture]").count() == 0)
        P.shot(f"{out}/phase_reports_{width}.png")
        P.reqs.clear(); P.pg.wait_for_timeout(8000)
        ok("1.179.0: " + tag + "at rest the folder is not read again", len([r for r in P.reqs if r["u"].startswith("/server/files/directory")]) == 0)
        ov = P.pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ok("1.179.0: " + tag + "no horizontal overflow with the reports", ov <= 0, ov)
        P.close()

        bad = dict(TABLES, stepper_y="ffffffffff")
        P = start(b, width, phase_correction=status(results_root="config", results_path="phase_correction", tables_id=bad), phase_reports=REPORTS)
        ok("1.179.0: " + tag + "a report made with other tables is marked", P.pg.locator("[data-phase-report-motor=stepper_y] [data-phase-older]").count() == 1 and P.pg.locator("[data-phase-report-motor=stepper_x] [data-phase-older]").count() == 0)
        P.close()

        newer = dict(REPORTS, **{"phase_correction/calibration-20261207-100000.json": "{}"})
        P = start(b, width, phase_correction=status(results_root="config", results_path="phase_correction", tables_id=TABLES), phase_reports=newer)
        ok("1.179.0: " + tag + "a calibration newer than every verification is an estimate, not verified", P.pg.locator("[data-phase-estimate-only]").count() == 1, text(P))
        P.close()

        P = start(b, width, phase_correction=status(results_root="config", results_path="phase_correction", tables_id=TABLES), phase_reports=REPORTS, phase_list_status=503)
        ok("1.179.0: " + tag + "a folder read that fails says so, not «no report yet»", P.pg.locator("[data-phase-failed]").count() == 1 and P.pg.locator("[data-phase-no-report]").count() == 0)
        P.close()

        P = start(b, width, phase_correction=status(results_root="config", results_path="phase_correction", tables_id=TABLES))
        ok("1.179.0: " + tag + "no reports: the card says so", P.pg.locator("[data-phase-no-report]").count() == 1 and P.pg.locator("[data-phase-report]").count() == 0)
        P.close()
    b.close()
print("%d failed" % len(FAILS)); sys.exit(1 if FAILS else 0)
