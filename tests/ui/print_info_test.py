"""Release 1.30.0 (roadmap 6b part 1): the print card shows more. (when it ends, speed, volumetric flow, the
estimates one by one, filament, height, the factors) and offers «Exclude an object» (Klipper's exclude_object) with a map.
Against the mock (print 42%, 1260 s, filament 3.2 of 4.2 m, slicer 7260 s, speed factor 110%, flow factor 95%).
Usage: print_info_test.py <html> <outdir> <port>"""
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
CUR = [None]


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:700]) if (extra != "" and not cond) else ""), flush=True)


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())


def wait_until(fn, timeout=6.0, step=0.15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    try:
        return bool(fn())
    except Exception:
        return False


def square(name, x, y, size=30):
    return {"name": name, "center": [x, y], "polygon": [[x - size / 2, y - size / 2], [x + size / 2, y - size / 2], [x + size / 2, y + size / 2], [x - size / 2, y + size / 2]]}


OBJECTS = [square("BENCHY_A", 100, 100), square("BENCHY_B", 220, 120), square("CUBE_C", 170, 250, 40)]


def fresh(b, w=390, h=844, **st):
    mock.reset()
    mock.set(printing=True, **st)
    P = Page(b, mock, w, h)
    CUR[0] = P
    P.goto("home", 2600)
    return P


with sync_playwright() as p:
    b = p.chromium.launch()
    P = fresh(b, print_objects=OBJECTS)
    pg = P.pg
    live = pg.locator("[data-print-live]")
    ok("the print card has a second row: speed, flow (1.163.0: «Fine alle» is one of the two big figures)", wait_until(lambda: live.count() == 1 and "87 mm/s" in live.inner_text() and "Fine alle" not in live.inner_text()), live.inner_text() if live.count() else "")
    ok("... the volumetric flow from the extruder's speed and the filament (2.6 mm/s of 1.75 mm: 6.3 mm³/s)", "6,3 mm³/s" in live.inner_text(), live.inner_text())
    eta = pg.locator("[data-big=eta] .print-big__value").first.inner_text()
    ok("... 'ends at' is a clock time", len(eta) >= 5 and eta[-3] == ":", eta)
    details = pg.locator("[data-print-details]")
    ok("'Più dettagli' is folded", details.count() == 0)
    links = pg.locator(".print-links .oui-btn--quiet")
    row = pg.locator(".oui-btn-row").first.bounding_box()
    ok("1.133.0: «Vedi i layer», «Pausa a un layer» (1.213.1) and «Più dettagli» are light buttons under Pausa / Annulla", links.count() == 3 and "Vedi i layer" in links.nth(0).inner_text()
       and links.nth(1).inner_text() == "Pausa a un layer" and "Più dettagli" in links.nth(2).inner_text() and links.nth(0).bounding_box()["y"] >= row["y"] + row["height"], [links.nth(i).inner_text() for i in range(links.count())])
    names = pg.locator(".heater-tile__name").all_inner_texts()
    ok("1.133.0: the heater tiles say «Ugello» and «Piatto», translated, not HOTEND / BED", names == ["Ugello", "Piatto"], names)
    pg.locator("[data-print-more]").click()
    P.settle(300)
    text = details.inner_text()
    ok("... the estimates one by one: file 29 min, filament 6 min, slicer 1 h 40 min", "Rimanente secondo il file\n29 min" in text and "Rimanente secondo il filamento\n6 min" in text and "Rimanente secondo lo slicer\n1 h 40 min" in text, text)
    ok("... the slicer's whole estimate and the total time with pauses", "Stima dello slicer (stampa intera)\n2 h 01 min" in text and "Tempo totale (con le pause)\n21 min" in text, text)
    ok("... filament used of total, in m and g", "3,2 / 4,2 m • 9 / 12 g" in text, text)
    ok("... height now of the object's", "15,3 / 48 mm" in text, text)
    ok("... speed now / requested (100 mm/s × 110%) and the two factors", "87 / 110 mm/s" in text and "Fattore di velocità\n110%" in text and "Fattore di flusso\n95%" in text, text)
    pg.screenshot(path=os.path.join(out, "01_card.png"), full_page=True)

    # --- 1.201.9: the time left, the same cases as remaining_seconds in tests/backend/test_printers_peek.py
    left = [[600, 0.25, 0, None, 1800], [600, 0.25, 1000, {"filament_total": 3000, "estimated_time": 1800}, 1418], [20, 0.5, 0, None, 20],
            [600, 0.01, 0, {"estimated_time": 900}, 300], [600, 0.25, 4000, {"filament_total": 3000}, 1800], [2000, 0.5, 0, {"estimated_time": 1800}, 2000],
            [0, 0, 0, {"estimated_time": 900}, 900], [600, 0, 0, None, None], [600, 1, 0, None, None], [None, None, None, {}, None], [10692, 0.99, 0, {"estimated_time": 14400}, 144],
                [10800, 1, 4200, {"filament_total": 4000, "estimated_time": 14400}, None]]
    # the page's functions are inside its closure: the same source, run on its own
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "frontend", "src", "app", "45-print-progress.js"), encoding="utf-8").read()
    fns = "const tx = (s) => s;\n" + src[src.index("function formatDuration("):src.index("/** 1.201.6: a figure")] \
          + src[src.index("const usableEstimate"):src.index('/** "12/340"')]
    got = pg.evaluate("(rows) => {" + fns + "return rows.map((r) => estimateRemainingSeconds(r[0], r[1], r[2], r[3])).map((v) => v === null ? v : Math.round(v));}", left)
    ok("1.201.9: estimateRemainingSeconds gives what the notifier and MQTT give", got == [row[4] for row in left], got)
    said = pg.evaluate("() => {" + fns + "return formatDuration(599);}")
    ok("... and 599 s reads «9 min», as duration_text does", said == "9 min", said)

    # --- 1.201.5: the header and the pictures of the file are not print (the same cases as print_fraction in test_printers_peek.py)
    P.close()
    pct = lambda: P.pg.locator(".print-pct").first.inner_text()
    for position, meta, expected, what in ((1000, {"gcode_start_byte": 1000, "gcode_end_byte": 11000}, "0", "at the first byte of G-code"),
                                           (6000, {"gcode_start_byte": 1000, "gcode_end_byte": 11000}, "50", "half way through the G-code"),
                                           (11500, {"gcode_start_byte": 1000, "gcode_end_byte": 11000}, "100", "past the last byte"),
                                           (500, {"gcode_start_byte": 1000, "gcode_end_byte": 11000}, "0", "before the first byte"),
                                           (6000, {"gcode_end_byte": 11000}, "42", "no first byte: Klipper's figure"),
                                           (6000, {"gcode_start_byte": 1000, "gcode_end_byte": 1000}, "42", "an end that is not after the start: Klipper's figure"),
                                           (None, {"gcode_start_byte": 1000, "gcode_end_byte": 11000}, "42", "a null position: Klipper's figure")):
        P = fresh(b, file_position=position, meta_extra=meta)
        ok("1.201.5: %s: %s%%" % (what, expected), wait_until(lambda: pct() == expected + "%"), pct())
        P.close()
    P = fresh(b, meta_extra={"filament_weight_total": 0, "filament_weights": [10, 10]})
    P.pg.locator("[data-print-more]").click()
    ok("1.201.5: no total from the slicer: the card adds up the tools' grams", wait_until(lambda: "3,2 / 4,2 m • 15 / 20 g" in P.pg.locator("[data-print-details]").inner_text()), P.pg.locator("[data-print-details]").inner_text())
    P.close()
    P = fresh(b, print_objects=OBJECTS)
    pg = P.pg

    # --- exclude an object
    btn = pg.locator("[data-exclude-open]")
    ok("«Escludi un oggetto (3 di 3 in stampa)»", btn.count() == 1 and "3 di 3 in stampa" in btn.inner_text(), btn.inner_text() if btn.count() else "")
    btn.click()
    P.settle(500)
    dlg = pg.locator("[data-exclude-dialog]")
    ok("... a map of the bed with the 3 objects, and their list (the one printing now marked)", dlg.count() == 1 and dlg.locator("polygon[data-object]").count() == 3 and dlg.locator(".exclude-map__object.is-current").count() == 1
       and "in stampa ora" in dlg.locator('[data-object-row="BENCHY_A"]').inner_text(), dlg.inner_text() if dlg.count() else "")
    ok("... nothing chosen: the button says to choose", pg.locator("[data-exclude-confirm]").is_disabled() and "Scegli un oggetto" in pg.locator("[data-exclude-confirm]").inner_text())
    dlg.locator('polygon[data-object="BENCHY_B"]').click()
    ok("tapping an object on the map chooses it, and asks to confirm", "Escludere «BENCHY_B»?" in dlg.inner_text() and dlg.locator(".exclude-map__object.is-chosen").count() == 1 and not pg.locator("[data-exclude-confirm]").is_disabled(), dlg.inner_text())
    pg.screenshot(path=os.path.join(out, "02_exclude.png"))
    pg.evaluate("() => window.klippeyeBack()")
    P.settle(300)
    ok("the phone's back first forgets the choice, the dialog stays", dlg.count() == 1 and "Escludere" not in dlg.inner_text())
    dlg.locator('[data-object-row="BENCHY_B"]').click()
    pg.click("[data-exclude-confirm]")
    ok("«Escludilo»: EXCLUDE_OBJECT NAME=BENCHY_B sent, the dialog closes", wait_until(lambda: "EXCLUDE_OBJECT NAME=BENCHY_B" in state()["gcode_log"]) and wait_until(lambda: dlg.count() == 0), state()["gcode_log"][-3:])
    ok("... and the button says 2 of 3", wait_until(lambda: "2 di 3 in stampa" in btn.inner_text(), 6), btn.inner_text())
    btn.click()
    P.settle(400)
    ok("... reopened: BENCHY_B is excluded, grey and not choosable", dlg.locator('[data-object-row="BENCHY_B"]').is_disabled() and "escluso" in dlg.locator('[data-object-row="BENCHY_B"]').inner_text()
       and dlg.locator('polygon[data-object="BENCHY_B"].is-excluded').count() == 1)
    pg.evaluate("() => window.klippeyeBack()")
    P.settle(300)
    ok("... the back closes it", dlg.count() == 0)
    ok("no horizontal scrolling (390 px)", pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0)
    ok("no JavaScript error", P.errors == [], P.errors)
    P.ctx.close()

    P = fresh(b, w=360, h=740, print_objects=OBJECTS[:1])
    ok("one object only: no «Escludi un oggetto»", wait_until(lambda: P.pg.locator("[data-print-live]").count() == 1) and P.pg.locator("[data-exclude-open]").count() == 0)
    ok("360 px: no horizontal scrolling", P.pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0)
    P.ctx.close()

    P = fresh(b, w=1440, h=900, print_objects=OBJECTS)
    wait_until(lambda: P.pg.locator(".desk-print [data-print-live]").count() == 1)
    P.pg.locator("[data-print-more]").click(); P.pg.wait_for_timeout(300)
    ok("desktop: the same row and details in the print card (1.67: the details behind «Più dettagli»)", P.pg.locator(".desk-print [data-print-live]").count() == 1 and P.pg.locator(".desk-print [data-print-details]").count() == 1
       and P.pg.locator(".desk-print [data-exclude-open]").count() == 1)
    P.pg.screenshot(path=os.path.join(out, "03_desktop.png"))
    ok("no JavaScript error (desktop)", P.errors == [], P.errors)
    P.ctx.close()

    # --- 1.209.0: pause at a layer, on the phone and on a computer
    def sent():
        return [g for g in state()["gcode_log"] if "PAUSE" in g]

    for w, h in ((390, 844), (1280, 800)):
        P = fresh(b, w=w, h=h, layer_macros=True)
        pg = P.pg
        button = pg.locator("[data-layer-pause-open]:visible")
        dlg = pg.locator("[data-layer-pause]")
        at, number, off = pg.locator("[data-layer-at]"), pg.locator("[data-layer-number]"), pg.locator("[data-layer-off]")
        ok("1.209.0: %d px: the print card has «Pausa a un layer»" % w, wait_until(lambda: button.count() == 1 and button.inner_text() == "Pausa a un layer"), button.all_inner_texts())
        if w < 1100:
            low = pg.locator(".oui-btn-row button", has_text="Annulla stampa").bounding_box()
            ok("1.213.1: on a phone it is under Pause and Cancel, with the other light buttons", button.bounding_box()["y"] >= low["y"] + low["height"], [button.bounding_box(), low])
        button.click()
        P.settle(400)
        ok("... the dialog says where the print is and that it stops before the layer", "Ora al layer 42 di 100" in dlg.inner_text() and "prima che venga stampato" in dlg.inner_text() and pg.locator("[data-layer-warn]").count() == 0, dlg.inner_text())
        off_for = []
        for typed in ("", "0", "12", "42", "43.5", "101"):
            number.fill(typed)
            off_for.append(at.is_disabled())
        ok("... a layer already printed, 0, a decimal and one over the total keep the button off", off_for == [True] * 6 and sent() == [], [off_for, sent()])
        number.fill("43")
        first = not at.is_disabled()
        number.fill("100")
        ok("... from the next one to the last it is accepted", first and not at.is_disabled())
        number.fill("50")
        pg.screenshot(path=os.path.join(out, "05_layer_%d.png" % w))
        at.click()
        ok("... «Pausa a questo layer» sends exactly the two commands", wait_until(lambda: sent() == ["SET_PAUSE_NEXT_LAYER ENABLE=0\nSET_PAUSE_AT_LAYER ENABLE=1 LAYER=50"]) and wait_until(lambda: dlg.count() == 0), state()["gcode_log"][-3:])
        ok("... and the card then says «Pausa al layer 50»", wait_until(lambda: button.inner_text() == "Pausa al layer 50"), button.inner_text())
        button.click()
        P.settle(400)
        off.click()
        ok("... «Togli la pausa» sends ENABLE=0 for what is set", wait_until(lambda: sent()[-1] == "SET_PAUSE_AT_LAYER ENABLE=0") and wait_until(lambda: button.inner_text() == "Pausa a un layer"), sent()[-2:])
        button.click()
        P.settle(400)
        ok("... nothing set: nothing to take away", off.count() == 0)
        pg.locator("[data-layer-next]").click()
        ok("... «Al prossimo layer» sends the two commands and the card says it", wait_until(lambda: sent()[-1] == "SET_PAUSE_AT_LAYER ENABLE=0\nSET_PAUSE_NEXT_LAYER ENABLE=1") and wait_until(lambda: button.inner_text() == "Pausa al prossimo layer"), sent()[-2:])
        ok("... no horizontal scrolling, no JavaScript error", pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0 and P.errors == [], P.errors)
        P.ctx.close()

    pause_set = {"pause_next_layer": {"enable": False}, "pause_at_layer": {"enable": True, "layer": 12}}
    P = fresh(b, w=1280, h=720, layer_macros=True, layer_pause=pause_set)
    button = P.pg.locator(".desk-print [data-layer-pause-open]")
    wait_until(lambda: button.inner_text() == "Pausa al layer 12")
    r = P.pg.evaluate("""() => { const q = (s) => document.querySelector(s).getBoundingClientRect();
        return { cancel: q('.desk-print__cancel').bottom, dock: q('.desk-dock').top, rows: new Set([...document.querySelectorAll('.desk-print__actions button')].map((b) => Math.round(b.getBoundingClientRect().top))).size,
                 bar: q('.desk-print__bar').height, progress: q('.desk-print__bar .oui-progress').width }; }""")
    ok("... 1280x720 with a pause set: Cancel print above the console bar, the buttons on one line, the progress bar's row no taller", r["cancel"] <= r["dock"] and r["rows"] == 1 and r["bar"] <= 28 and r["progress"] >= 120, r)
    P.ctx.close()

    # 1.212.0: what another print left asked is not said (the mock's print started at 5000 - 1300 = 3700 s)
    both = {"pause_next_layer": {"enable": True}, "pause_at_layer": {"enable": True, "layer": 12}}
    for started, kept in ((100.0, False), (3660.0, False), (3720.0, True)):
        P = fresh(b, layer_macros=True, layer_pause=dict(both, started=started))
        button = P.pg.locator("[data-layer-pause-open]:visible")
        P.pg.locator("[data-layer-pause-open]").click()
        P.settle(400)
        dlg = P.pg.locator("[data-layer-pause]")
        wait_until(lambda: "Ora al layer 42 di 100" in dlg.inner_text())
        off, nxt = P.pg.locator("[data-layer-off]").count(), P.pg.locator("[data-layer-next]").is_disabled()
        if started == 100.0:
            ok("1.212.0: a pause another print left asked is not on the card, and «Al prossimo layer» can be pressed", button.inner_text() == "Pausa a un layer" and off == 0 and not nxt, [button.inner_text(), off, nxt])
        else:
            ok("... the macro's own rule (5 s plus 2 %%): started %d is %s print" % (started, "this" if kept else "another"), (button.inner_text() == "Pausa al prossimo layer") == kept and (off == 1) == kept and nxt == kept, [button.inner_text(), off, nxt])
        P.ctx.close()

    P = fresh(b, layer_macros=True, print_info={"current_layer": None, "total_layer": None})
    P.pg.locator("[data-layer-pause-open]").click()
    P.settle(400)
    ok("1.209.0: a file that told no layers: the warning, and the pause can still be set", P.pg.locator("[data-layer-warn]").count() == 1 and P.pg.locator("[data-layer-now]").count() == 0 and not P.pg.locator("[data-layer-next]").is_disabled(), P.pg.locator("[data-layer-pause]").inner_text())
    P.pg.locator("[data-layer-number]").fill("500")
    ok("... with no total known there is no upper limit", not P.pg.locator("[data-layer-at]").is_disabled())
    P.ctx.close()

    P = fresh(b)
    P.pg.locator("[data-layer-pause-open]").click()
    P.settle(400)
    dlg = P.pg.locator("[data-layer-pause]")
    ok("1.209.0: a printer without the two commands: two macros are needed, nothing to set", "due macro" in dlg.inner_text() and P.pg.locator("[data-layer-next]").count() == 0 and P.pg.locator("[data-layer-number]").count() == 0, dlg.inner_text())
    P.pg.locator("[data-layer-pause-settings]").click()
    ok("... the button opens Settings, Printer functions", wait_until(lambda: P.pg.locator('.drawer [data-fold="layerpause"]').count() == 1) and wait_until(lambda: dlg.count() == 0))
    ok("... and nothing was sent", sent() == [], sent())
    P.ctx.close()

    # --- 1.30.1: on a computer the console bar must not cover the AI alarm's answers
    P = fresh(b, w=1366, h=720, print_objects=OBJECTS, detector_status="scanning", has_analysis=True, analysis_action="PAUSE")
    pg = P.pg
    ok("desktop, low screen: the AI alarm question is in the print card", wait_until(lambda: pg.locator("[data-ai-question] [data-ai-answer]").count() == 3, 8))
    pg.locator("[data-print-more]").click()  # 1.67: «Più dettagli» is a button among the others
    P.settle(300)
    cover = []
    for k in range(3):
        btn = pg.locator("[data-ai-question] [data-ai-answer]").nth(k)
        btn.scroll_into_view_if_needed()
        P.settle(200)
        cover.append(pg.evaluate("""(b) => { const r = b.getBoundingClientRect(); const dock = document.querySelector('.desk-dock').getBoundingClientRect();
            const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return { hit: b.contains(top), below: r.bottom <= dock.top + 1 }; }""", btn.element_handle()))
    ok("... each answer can be pressed: not under the console bar (the column scrolls)", all(c["hit"] and c["below"] for c in cover), cover)
    pg.screenshot(path=os.path.join(out, "04_desktop_alarm.png"))
    ok("no JavaScript error (desktop, alarm)", P.errors == [], P.errors)
    P.ctx.close()
    b.close()

print("FAILS:", FAILS if FAILS else "none")
sys.exit(1 if FAILS else 0)
