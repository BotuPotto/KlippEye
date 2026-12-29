"""1.163.0: Home and the print card. The AI strip under the camera, the print card's two big figures, the heaters folded while a
job prints, the cards of the moment (next prints, filament and park in a pause, speed and flow), the cards in Settings →
Appearance → Cards, and on the computer the cards the moment sets aside going to the side column.
Usage: home_cards_test.py <html> <outdir> <port>"""
import sys, os, re, time, datetime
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
        if name == "paused":
            P.close()
            P = start(b, local_model=LOCAL, **state)   # the online AI's last word was «Continue»
            P.settle(4800)
            ok("1.208.3: ... paused: no «CONTINUE» of a while ago beside it", P.pg.locator("[data-ai-strip]").get_attribute("data-ai-strip") == "paused" and P.pg.locator("[data-ai-strip-verdict]").count() == 0, P.pg.locator("[data-ai-strip]").inner_text())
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
    ok("... large tabular numbers (28 px on a phone), bigger than the other figures", sizes[0].startswith("28|") and "tabular-nums" in sizes[0] and float(sizes[1].split("|")[0]) < 34, sizes)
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
    P = start(b, queue_on=True, queue_automatic=True, queue=QUEUE, wait=3200)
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
    P = start(b, queue_on=True, queue_automatic=True, queue=QUEUE, wait=3200)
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
    P = start(b, 1440, 900, queue_on=True, queue_automatic=True, queue=QUEUE, wait=3200)
    ok("1.163.0 computer: idle: nothing is set aside, the next prints card is in the side column", P.pg.locator("[data-desk-aside]").count() == 0 and P.pg.locator(".desk-side .desk-slot--next").count() == 1)
    P.close()
    P = start(b, 1440, 900, printing=True, paused=True, extra_commands=PRINTER_MACROS, wait=3200)
    ok("1.163.0 computer: paused: the filament card is in the side column", P.pg.locator(".desk-side .desk-slot--filament").count() == 1 and P.pg.locator("[data-desk-aside]").count() == 0)
    P.close()

    # ---------------------------------------------------------------- 1.201.6: the two big figures are never cut
    FIGURES = "() => [...document.querySelectorAll('.print-big__value')].map(e => ({t: e.textContent, over: e.scrollWidth > e.clientWidth || e.getBoundingClientRect().right > e.parentElement.getBoundingClientRect().right + 0.5, dots: getComputedStyle(e).textOverflow, small: e.querySelectorAll('small').length}))"
    NOON = datetime.datetime(2026, 12, 22, 14, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))
    META = {"estimated_time": 400000, "filament_total": 100, "gcode_start_byte": 1000, "gcode_end_byte": 100000}   # only the slicer's estimate is left
    bad, seen = [], set()
    for locale in ("it-IT", "en-US", "de-DE", "ru-RU", "ja-JP"):
        mock.reset(); mock.set(printing=True, meta_extra=META, print_duration=400000 - 45)
        P = Page(b, mock, 390, 844, locale=locale, wide_font=True); P.pg.clock.set_fixed_time(NOON); P.goto("home", 2600)
        for left in (45, 1260, 13620, 43800, 183600):
            mock.set(print_duration=400000 - left); P.pg.wait_for_timeout(2300)
            for width in (320, 360, 390, 430):
                P.pg.set_viewport_size({"width": width, "height": 844})
                got = P.pg.evaluate(FIGURES)
                bad += [(locale, width, f["t"]) for f in got if f["over"] or f["dots"] == "ellipsis"]
                seen |= {(locale, f["t"].replace("\xa0", " ")) for f in got if f["small"]}
        P.close()
    ok("1.201.6: «Ends at» and «Time left» are whole at 320 to 430 px in five languages", not bad, bad[:8])
    ok("... with the long ones among them (45 s, 3 h 47 min, 2 d 3 h, tomorrow 02:10, 2:00 PM)", {("en-US", "45 s"), ("en-US", "3 h 47 min"), ("en-US", "2 d 3 h"), ("en-US", "tomorrow 02:10 AM")} <= seen, sorted(t for l, t in seen if l == "en-US"))

    # ---------------------------------------------------------------- 1.201.6: a paused print says so
    P = start(b, printing=True, paused=True)
    title = P.pg.locator("[data-slot=print] .oui-card-title").inner_text()
    ok("1.201.6: paused: the print card's title is «In pausa»", title == "In pausa", title)
    P.close()

    # ---------------------------------------------------------------- 1.201.6: «How did it go?» only when a review waits
    ABOVE = "() => { const top = q => document.querySelector(q).getBoundingClientRect(), what = top('.home-done__what'), b = document.querySelector('[data-done-review]'); return {review: b ? top('[data-done-review]').top - what.bottom : null, row: top('.home-done__row > button').top - (b ? top('[data-done-review]').bottom : what.bottom)}; }"
    review = {"id": "20261222-100000", "file": "Benchy_0.2mm_PLA.gcode", "end_state": "complete", "ended": time.time(), "thumbs": []}
    P = start(b, done_print=True, wait=3200)
    ok("1.201.6: finished, no review waiting: no «How did it go?»", P.pg.locator("[data-home-done]").count() == 1 and P.pg.locator("[data-done-review]").count() == 0)
    gap = P.pg.evaluate(ABOVE)
    ok("... with room above it: the buttons do not touch the line above", 12 <= gap["row"] <= 20, gap)
    P.close()
    P = start(b, done_print=True, print_state="cancelled", wait=3200)
    gap = P.pg.evaluate(ABOVE)
    ok("... also after a cancelled print", 12 <= gap["row"] <= 20, gap)
    words = P.pg.locator("[data-home-done]").inner_text()
    ok("1.208.3: a cancelled print was stopped, not printed", "Fermata dopo" in words and "Stampata in" not in words, words)
    P.close()
    P = start(b, done_print=True, review=review, wait=3200)
    ok("... one waiting: the button is there, one review card", P.pg.locator("[data-done-review]").count() == 1 and P.pg.locator("[data-print-review]").count() == 1)
    gap = P.pg.evaluate(ABOVE)
    ok("... with room above it, once, and above the row under it", 12 <= gap["review"] <= 20 and 12 <= gap["row"] <= 20, gap)
    P.close()

    P = start(b, done_print=True, review=review, wait=3200)
    P.pg.locator('[data-print-review] [data-review="ok"]').click()
    P.pg.wait_for_selector("[data-print-review=done]", timeout=4000)
    P.pg.wait_for_timeout(300)
    ok("1.201.6: the review answered: «How did it go?» leaves the finished card at once", P.pg.locator("[data-done-review]").count() == 0 and P.pg.locator("[data-home-done]").count() == 1, P.pg.locator("[data-done-review]").count())
    P.pg.wait_for_timeout(2000)
    ok("... the «Thank you» card stays", P.pg.locator("[data-print-review=done]").count() == 1)
    P.pg.wait_for_timeout(3000)
    ok("... and goes after its 4 seconds", P.pg.locator("[data-print-review]").count() == 0, P.pg.locator("[data-print-review]").count())
    P.close()

    P = start(b, queue_on=True, queue_fail=True, wait=3200)
    ok("1.201.6: the queue's status failing does not hide the recent files", P.pg.locator("[data-home-next-loading]").count() == 0 and P.pg.locator("[data-slot=next] .home-recent__row").count() == 3,
       (P.pg.locator("[data-home-next-loading]").count(), P.pg.locator("[data-slot=next] .home-recent__row").count()))
    P.close()

    # ---------------------------------------------------------------- 1.201.6: Home opens already arranged
    SHIFT = "window.__shift = 0; new PerformanceObserver(l => { for (const e of l.getEntries()) window.__shift += e.value; }).observe({type: 'layout-shift', buffered: true});"
    for name, state, limit in (("while printing", {"printing": True}, 0.05), ("at rest", {"queue_on": True, "queue": QUEUE}, 0.1)):
        mock.reset(); mock.set(files_delay=0.6, **state)
        P = Page(b, mock, 390, 844); P.pg.add_init_script(SHIFT); P.goto("home", 3500)
        shift = P.pg.evaluate("window.__shift")
        ok("1.201.6: the phone's Home opens %s without rearranging itself (layout shift under %s)" % (name, limit), shift < limit, shift)
        P.close()
    for width in (390, 1280):   # the finished card comes from the history, one request after the print's state
        mock.reset(); mock.set(done_print=True, review=review)
        P = Page(b, mock, width, 844); P.pg.add_init_script(SHIFT)
        cdp = P.pg.context.new_cdp_session(P.pg); cdp.send("Network.enable")
        cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 60, "downloadThroughput": 6e6, "uploadThroughput": 6e6})
        P.goto("home", 4000)
        shift = P.pg.evaluate("window.__shift")
        ok("... also after a finished print, %d px wide, the server answering in 60 ms" % width, P.pg.locator("[data-home-done]").count() == 1 and shift < 0.1, shift)
        P.close()
    mock.reset(); mock.set(files_delay=2.5)
    P = Page(b, mock, 390, 844); P.goto("home", 1500)
    loading = P.pg.locator("[data-home-next-loading]")
    ok("1.201.6: «Next prints» keeps its place while its files are read (three empty rows)", loading.count() == 1 and loading.locator(".home-recent__row").count() == 3, loading.count())
    before = P.pg.locator("[data-slot=next]").bounding_box()["height"] if loading.count() else 0
    P.pg.wait_for_timeout(2500)
    after = P.pg.locator("[data-slot=next]").bounding_box()["height"]
    ok("... as tall as the full card", loading.count() == 0 and abs(before - after) <= 2, (before, after))
    P.close()
    mock.reset(); mock.set(moonraker_down=True)
    P = Page(b, mock, 390, 844); P.goto("home", 1500)
    ok("1.201.6: nobody answers: the cards are there within 1.5 s", P.pg.locator("[data-slot=heaters]").count() == 1, P.pg.evaluate(SLOTS))
    ok("... unknown temperatures and position are «–», no invented 0.0° or 125", P.pg.locator("[data-slot=heaters] .oui-value").all_inner_texts() == ["–", "–"] and "0,0°" not in P.pg.locator("body").inner_text() and P.pg.locator(".axis-tile__value").all_inner_texts() == ["–", "–", "–"], (P.pg.locator("[data-slot=heaters]").inner_text(), P.pg.locator(".axis-tile__value").all_inner_texts()))
    P.close()

    # ---------------------------------------------------------------- 1.201.6: no tile for a part that is not there
    P = start(b, no_bed=True, wait=3200)
    ok("1.201.6: a printer with no heated bed has no bed tile", P.pg.locator(".heater-tile").count() == 1, P.pg.locator(".heater-tile__name").all_inner_texts())
    P.close()
    b.close()

print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
