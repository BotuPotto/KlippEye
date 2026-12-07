"""1.177.0: the phase correction card on the Control page (Calibration on the computer): its state from the plugin's status
object, the switch (behind a dialog), the reasons next to the motor that is off, and one read at rest.
Usage: phase_correction_test.py <html> <outdir> <port>"""
import sys, os, copy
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
          "broken": False, "saved": 1796000000.0, "progress": None, "last_run": None}
PAGES = [{"id": "phase_correction", "path": "/server/phase-correction/", "port": 80}]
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
        ok("1.177.1: " + tag + "not calibrated: the panel button is there to calibrate", P.pg.locator(".phase-card [data-plugin-page=phase_correction]").count() == 1)
        P.close()

        P = start(b, width, phase_silent=True)
        ok("1.177.1: " + tag + "a plugin that does not answer: one plain line", P.pg.locator(".phase-card [data-phase-silent]").count() == 1 and "non risponde" in text(P) and P.pg.locator(".confirm-card, [data-phase-switch]").count() == 0, text(P))
        P.close()

        P = start(b, width, phase_correction=status(progress={"mode": "calibration", "stepper": "stepper_x", "index": 1, "total": 10}))
        ok("1.177.1: " + tag + "a measurement runs: switch disabled with the reason", P.pg.locator("[data-phase-switch]").is_disabled() and "misura" in P.pg.locator("[data-phase-lock]").inner_text(), text(P))
        P.close()

        P = start(b, width, phase_correction=status(active={"stepper_x": True, "stepper_y": False}, profile_problems={"stepper_y": ["mres 2->3"]}))
        P.pg.evaluate("() => { document.documentElement.setAttribute('data-mode', 'light'); }"); P.pg.wait_for_timeout(300)
        ratio = P.pg.evaluate("""() => {
          const lum = (c) => { const m = c.match(/[\\d.]+/g).map(Number); const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
          const fg = lum(getComputedStyle(document.querySelector('.phase-motor__off')).color);
          const bg = lum(getComputedStyle(document.documentElement).getPropertyValue('--oui-bg').trim() ? (() => { const d = document.createElement('div'); d.style.color = getComputedStyle(document.documentElement).getPropertyValue('--oui-bg'); document.body.appendChild(d); const c = getComputedStyle(d).color; d.remove(); return c; })() : 'rgb(255,255,255)');
          return (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05); }""")
        ok("1.177.1: " + tag + "the off motor's text reads on the light page (>= 4.5:1)", ratio >= 4.5, ratio)
        P.close()

        P = start(b, width, phase_correction=status(), role="guest")
        ok("1.177.0: " + tag + "a guest sees the state, no switch", P.pg.locator("[data-phase-badge]").count() == 1 and P.pg.locator("[data-phase-switch]").count() == 0)
        P.close()
    b.close()
print("%d failed" % len(FAILS)); sys.exit(1 if FAILS else 0)
