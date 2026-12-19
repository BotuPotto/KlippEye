"""1.163.0: Home and the print card. The AI strip under the camera, the print card's two big figures, the heaters folded while a
job prints, the cards of the moment (next prints, filament and park in a pause, speed and flow), the cards in Settings →
Appearance → Cards, and on the computer the cards the moment sets aside going to the side column.
Usage: home_cards_test.py <html> <outdir> <port>"""
import sys, os, re
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []


def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:500]) if (extra != "" and not cond) else ""), flush=True)


def start(b, w=390, h=844, wait=2600, **st):
    mock.reset()
    if st: mock.set(**st)
    P = Page(b, mock, w, h)
    P.goto("home", wait)
    return P


SLOTS = "() => [...document.querySelectorAll('[data-slot]')].map(e => e.dataset.slot)"
DESK_SLOTS = "() => [...document.querySelectorAll('.desk-device__main > *, .desk-side .desk-slot')].map(e => (e.className.match(/desk-slot--(\\w+)/) || [])[1] || (e.matches('.home-ai') ? 'ai' : (e.matches('.desk-camera') ? 'camera' : (e.matches('.desk-print') ? 'print' : e.getAttribute('data-card') || e.className.split(' ')[0]))))"
LOCAL = {"available": True, "levels": {"doubt": 35, "sure": 80}, "last": {}}
QUEUE = [{"filename": "Vase_0.2mm_PLA.gcode", "job_id": "0000000001", "time_added": 1.0}]
PRINTER_MACROS = ["LOAD_FILAMENT", "UNLOAD_FILAMENT", "PARK"]

with sync_playwright() as p:
    b = p.chromium.launch()

    # ---------------------------------------------------------------- the AI strip: its states
    P = start(b, printing=True, detector_status="scanning", has_analysis=False, local_model=LOCAL, detector_extra={"local": {"score": 62.0}})
    P.settle(4800)  # the monitor is read every 4 s
    slots = P.pg.evaluate(SLOTS)
    ok("1.163.0: the strip sits right under the camera", slots.index("ai") == slots.index("camera") + 1, slots)
    strip = P.pg.locator("[data-ai-strip]")
    ok("... watching, with the local model's last score", strip.get_attribute("data-ai-strip") == "watching" and P.pg.locator("[data-ai-strip-score]").get_attribute("data-ai-strip-score") == "62", strip.inner_text())
    marks = P.pg.evaluate("() => { const bar = document.querySelector('.home-ai__bar').getBoundingClientRect(); return ['doubt', 'sure'].map(k => { const m = document.querySelector('.home-ai__mark[data-mark=' + k + ']').getBoundingClientRect(); return Math.round(((m.left + m.width / 2) - bar.left) / bar.width * 100); }); }")
    ok("... the doubt and sure levels are marked on the bar (35 and 80)", abs(marks[0] - 35) <= 1 and abs(marks[1] - 80) <= 1, marks)
    fill = P.pg.evaluate("() => { const f = document.querySelector('.home-ai__fill'); return Math.round(f.getBoundingClientRect().width / f.parentElement.getBoundingClientRect().width * 100); }")
    ok("... the bar is filled to the score and coloured as «in doubt»", abs(fill - 62) <= 2 and "home-ai__fill--warn" in P.pg.locator(".home-ai__fill").get_attribute("class"), fill)
    ok("... no verdict badge when the online AI has not spoken", P.pg.locator("[data-ai-strip-verdict]").count() == 0)
    P.pg.locator("[data-ai-strip]").click(); P.settle(700)
    ok("... a tap opens the AI monitor", P.pg.locator("[data-ai-panel]").count() == 1)
    P.close()

    for name, state, kind in [("off", {"detector_enabled": False}, "off"),
                              ("blind", {"detector_status": "no picture from the camera"}, "blind"),
                              ("paused", {"printing": True, "paused": True, "detector_status": "idle (state=paused)"}, "paused"),
                              ("waiting", {"detector_status": "idle (state=standby)"}, "waiting")]:
        P = start(b, has_analysis=False, local_model=LOCAL, **state)
        P.settle(4800)
        got = P.pg.locator("[data-ai-strip]").get_attribute("data-ai-strip")
        ok("1.163.0: the strip says «%s»" % name, got == kind, got)
        if name == "blind": ok("... blind: it gives the reason", "camera" in P.pg.locator("[data-ai-strip]").inner_text().lower(), P.pg.locator("[data-ai-strip]").inner_text())
        if name == "off": ok("... off: no score bar", P.pg.locator("[data-ai-strip-score]").count() == 0)
        P.close()

    P = start(b, printing=True, detector_status="scanning", has_analysis=True, analysis_action="PAUSE", local_model=LOCAL, detector_extra={"local": {"score": 85.0}})
    P.settle(4800)
    ok("1.163.0: the last online verdict is on the strip", P.pg.locator("[data-ai-strip-verdict]").get_attribute("data-ai-strip-verdict") == "PAUSE")
    ok("... a score above «sure» is red", "home-ai__fill--danger" in P.pg.locator(".home-ai__fill").get_attribute("class"))
    ok("... in an alarm the strip stays bright", P.pg.locator("[data-slot=ai].home-dim").count() == 0)
    P.close()

    # ---------------------------------------------------------------- the print card's two big figures
    P = start(b, printing=True, wait=3000)
    eta = P.pg.locator("[data-big=eta] .print-big__value").inner_text()
    left = P.pg.locator("[data-big=left] .print-big__value").inner_text()
    ok("1.163.0: «Ends at» is a clock time", re.match(r"^\d\d:\d\d$", eta) is not None or "dom" in eta.lower() or "/" in eta or "domani" in eta.lower(), eta)
    ok("... «Time left» is a duration", re.search(r"\d", left) is not None and left != "--:--", left)
    sizes = P.pg.evaluate("() => [document.querySelector('.print-big__value'), document.querySelector('.print-stat__value')].map(e => parseFloat(getComputedStyle(e).fontSize) + '|' + getComputedStyle(e).fontVariantNumeric)")
    ok("... large tabular numbers (34 px), bigger than the other figures", sizes[0].startswith("34|") and "tabular-nums" in sizes[0] and float(sizes[1].split("|")[0]) < 34, sizes)
    card = P.pg.locator("[data-slot=print]").inner_text()
    ok("... the rest of the card is as before: Time, Layer, Speed, Flow, Pause, Cancel", all(w in card for w in ("Tempo", "Layer", "Velocità", "Flusso", "Pausa", "Annulla stampa")) and "Rimanente" not in card, card)
    P.close()

    # ---------------------------------------------------------------- the heaters folded while printing
    P = start(b, printing=True, wait=3000)
    heaters = P.pg.locator("[data-slot=heaters] .oui-card")
    ok("1.163.0: the heaters are folded while a job prints", "is-collapsed" in heaters.get_attribute("class") and not heaters.locator(".heater-tile").first.is_visible())
    summary = heaters.locator("[data-card-summary]").inner_text()
    ok("... the temperatures are in the header line", "215" in summary and "220" in summary and "60" in summary, summary)
    ok("... the person's own fold is untouched", P.pg.evaluate("() => (JSON.parse(localStorage.getItem('ke_layout') || '{}').collapsed || {}).heaters") in (None, False))
    heaters.locator(".oui-card__fold").click(); P.settle(900)
    ok("... one tap opens it", "is-collapsed" not in heaters.get_attribute("class") and heaters.locator(".heater-tile").first.is_visible())
    mock.set(printing=False, paused=False); P.settle(5200)
    ok("... when the job ends it is as before (open, no summary)", "is-collapsed" not in P.pg.locator("[data-slot=heaters] .oui-card").get_attribute("class") and P.pg.locator("[data-card-summary]").count() == 0)
    P.close()
    P = start(b)
    ok("... outside a print it is open as today", "is-collapsed" not in P.pg.locator("[data-slot=heaters] .oui-card").get_attribute("class"))
    P.close()

    # ---------------------------------------------------------------- new cards by moment: idle
    P = start(b, queue_on=True, queue=QUEUE, wait=3200)
    idle = P.pg.evaluate(SLOTS)
    ok("1.163.0: idle: the next prints card is there, speed and filament are not", "next" in idle and "speed" not in idle and "filament" not in idle, idle)
    ok("... next in the queue is named", "Vase_0.2mm_PLA.gcode" in P.pg.locator("[data-home-queue]").inner_text())
    rows = P.pg.locator("[data-home-recent]")
    ok("... the newest files are listed", 1 <= rows.count() <= 3, rows.count())
    path = rows.first.get_attribute("data-home-recent")
    rows.first.locator("button").click(); P.settle(700)
    ok("... reprinting asks first (the print window)", P.pg.locator(".confirm-card").count() == 1 and not any(r["u"].endswith("/printer/print/start") for r in P.reqs), [r["u"] for r in P.reqs][-3:])
    P.pg.locator(".confirm-card .oui-btn--primary").click(); P.settle(700)
    ok("... confirmed: the print starts with that file", any(r["u"].endswith("/printer/print/start") and path in (r["b"] or "") for r in P.reqs), [r for r in P.reqs if "print/start" in r["u"]])
    P.close()
    P = start(b, queue_on=True, queue=QUEUE, wait=3200)
    P.pg.locator("[data-home-queue-start]").click(); P.settle(700)
    ok("... starting the queue asks first", P.pg.locator(".confirm-card").count() == 1 and "START" not in mock_log() if False else P.pg.locator(".confirm-card").count() == 1)
    P.pg.locator(".confirm-card .oui-btn--primary").click(); P.settle(900)
    ok("... confirmed: the queue starts", "START" in __import__("json").loads(__import__("urllib.request", fromlist=["x"]).urlopen(mock.base + "/__mock/state").read())["queue_log"])
    P.close()

    # ---------------------------------------------------------------- paused: filament and park, only with the macros
    P = start(b, printing=True, paused=True, extra_commands=PRINTER_MACROS, wait=3200)
    paused = P.pg.evaluate(SLOTS)
    ok("1.163.0: paused: filament and park are there, next and speed are not", "filament" in paused and "next" not in paused and "speed" not in paused, paused)
    ok("... load, unload and park", P.pg.locator("[data-home-function]").evaluate_all("els => els.map(e => e.dataset.homeFunction)") == ["load", "unload", "park"])
    before = len(mock.gcode())
    P.pg.locator("[data-home-function=park]").click(); P.settle(700)
    ok("... a tap asks first, nothing moves yet", P.pg.locator(".confirm-card").count() == 1 and len(mock.gcode()) == before)
    P.pg.locator(".confirm-card .oui-btn--primary").click(); P.settle(700)
    ok("... confirmed: the printer's own PARK runs", any(g.startswith("PARK") for g in mock.gcode()[before:]), mock.gcode()[before:])
    P.close()
    P = start(b, printing=True, paused=True, wait=3200)
    ok("... a printer without those macros has no filament buttons", P.pg.locator("[data-home-function]").count() == 0 and P.pg.locator("[data-slot=filament] .oui-card").count() == 0)
    P.close()

    # ---------------------------------------------------------------- printing: speed and flow
    P = start(b, printing=True, wait=3200)
    printing = P.pg.evaluate(SLOTS)
    ok("1.163.0: printing: speed and flow on Home, next and filament not", "speed" in printing and "next" not in printing and "filament" not in printing, printing)
    vals = P.pg.locator("[data-slot=speed] .tune-value__input").evaluate_all("els => els.map(e => e.value)")
    ok("... the factors Klipper reports (110 % and 95 %)", vals == ["110", "95"], vals)
    P.pg.locator("[data-slot=speed] [data-tune=flow] button[aria-label$='+']").click(); P.settle(1400)
    ok("... a tap on + sends M221", any(g.startswith("M221 S96") for g in mock.gcode()), mock.gcode()[-3:])
    P.close()

    # ---------------------------------------------------------------- the cards in Settings -> Appearance -> Cards
    P = start(b)
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.locator('.set-entry[data-page="appearance"]').click(); P.settle(600)
    ids = [e.get_attribute("data-layout-card") for e in P.pg.locator('[data-layout-page="home"] [data-layout-card]').all()]
    ok("1.163.0: Appearance → Cards lists the new cards", all(i in ids for i in ("ai", "next", "filament", "speed")), ids)
    P.pg.locator('[data-layout-page="home"] [data-layout-card="ai"] [role=switch]').click(); P.settle(300)
    P.pg.click('.drawer button[aria-label="Chiudi"]'); P.settle(700)
    ok("... a card the person hides stays hidden", "ai" not in P.pg.evaluate(SLOTS), P.pg.evaluate(SLOTS))
    P.close()
    P = start(b, printing=True)
    P.pg.click('button[aria-label="Impostazioni"]'); P.pg.wait_for_selector(".drawer"); P.settle(450)
    P.pg.locator('.set-entry[data-page="appearance"]').click(); P.settle(600)
    P.pg.locator('[data-layout-page="home"] [data-layout-card="speed"] [role=switch]').click(); P.settle(300)
    P.pg.click('.drawer button[aria-label="Chiudi"]'); P.settle(700)
    ok("... also a card of the moment (speed hidden while printing)", "speed" not in P.pg.evaluate(SLOTS))
    P.close()

    # ---------------------------------------------------------------- the computer: strip, big figures, side column
    P = start(b, 1440, 900, printing=True, detector_status="scanning", has_analysis=False, local_model=LOCAL, detector_extra={"local": {"score": 20.0}}, wait=3200)
    P.settle(4800)
    desk = P.pg.evaluate(DESK_SLOTS)
    ok("1.163.0 computer: the strip is right under the camera", desk.index("ai") == desk.index("camera") + 1, desk)
    ok("... the two big figures are in the print card", P.pg.locator(".desk-print [data-big=eta]").count() == 1 and P.pg.locator(".desk-print [data-big=left]").count() == 1)
    ok("... the heaters are folded while printing, with the temperatures", "is-collapsed" in P.pg.locator(".desk-slot--heaters .oui-card").get_attribute("class") and "215" in P.pg.locator(".desk-slot--heaters [data-card-summary]").inner_text())
    aside = P.pg.locator("[data-desk-aside]")
    ok("... the cards the print sets aside wait at the end of the side column (spool, devices, tune), not gone", aside.count() == 1 and all(w in aside.get_attribute("data-desk-aside") for w in ("spool", "devices", "tune")), aside.get_attribute("data-desk-aside") if aside.count() else "")
    ok("... and they are there to use", P.pg.locator("[data-desk-aside] .desk-slot--tune").count() == 1 and P.pg.locator("[data-desk-aside] .desk-slot--tune").is_visible())
    ok("1.198.17: the Tune card set aside keeps the other rows: speed and flow are on the screen once", P.pg.locator("[data-desk-aside] .tune-row[data-tune=pa]").count() == 1 and P.pg.locator('.tune-row[data-tune="speed"]').count() == 1 and P.pg.locator('.tune-row[data-tune="flow"]').count() == 1, P.pg.locator('.tune-row[data-tune="speed"]').count())
    ok("... speed and flow are in the side column", P.pg.locator(".desk-side .desk-slot--speed").count() == 1)
    ov = P.pg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
    ok("... no sideways scroll", ov["sw"] <= ov["cw"], ov)
    P.close()
    P = start(b, 1440, 900, queue_on=True, queue=QUEUE, wait=3200)
    ok("1.163.0 computer: idle: nothing is set aside, the next prints card is in the side column", P.pg.locator("[data-desk-aside]").count() == 0 and P.pg.locator(".desk-side .desk-slot--next").count() == 1)
    P.close()
    P = start(b, 1440, 900, printing=True, paused=True, extra_commands=PRINTER_MACROS, wait=3200)
    ok("1.163.0 computer: paused: the filament card is in the side column", P.pg.locator(".desk-side .desk-slot--filament").count() == 1 and P.pg.locator("[data-desk-aside]").count() == 0)
    P.close()
    b.close()

print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
