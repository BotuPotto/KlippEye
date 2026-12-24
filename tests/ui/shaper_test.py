"""Releases 1.80 and 1.89: the input shaper graphs (Control on the phone, Calibration on the computer): the files
SHAPER_CALIBRATE leaves in /tmp (made up by the mock, read by the real backend/shaper_data.py), drawn as an axis
frequency profile (the vibrations of all axes and of each, what the two recommended shapers leave, the two bands, the
numbered peaks, each shaper's response dotted, a legend that hides and shows them), the recommendations, the table
(frequency, vibrations, smoothing, max accel), «Save …» writing the chosen shaper where Klipper reads it (a new
[input_shaper] in printer.cfg, Klipper's own block at its end, or the included file that has the section) and applying
it, «Measure X/Y» with their settings (empty: not sent; kept on the device), no files.
Usage: shaper_test.py <html> <outdir> <port>"""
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


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


CUR = [None]


def wait_until(fn, timeout=6.0, step=0.15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    return False


def errs(P):
    return [e for e in P.errors if "pageerror" in e or "console.error" in e]


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())


def gcodes():
    return state()["gcode_log"]


def cfg_text(path):
    f = state()["cfg"]["files"].get(path)
    return None if f is None else f["content"]


def with_files(**contents):
    """The config tree with these files (path: text) written in it."""
    tree = state()["cfg"]
    for path, text in contents.items():
        tree["files"][path] = {"size": len(text), "modified": 1700000000, "content": text}
        if "/" in path:
            tree["dirs"][path.rsplit("/", 1)[0]] = 1700000000
    return tree


def open_page(b, w, hh, files=None, mode="klipper", **st):
    mock.reset()
    st.setdefault("console_extra", CONSOLE)
    if files:
        st["cfg"] = with_files(**files)
    if st:
        mock.set(**st)
    P = Page(b, mock, w, hh)
    CUR[0] = P
    P.goto("controllo", 2600)
    card = P.pg.locator(".shaper-card")
    wait_until(lambda: card.count() == 1, 8)
    card.scroll_into_view_if_needed()  # the cards below the screen fill in when they come into view
    wait_until(lambda: card.locator(".shaper-chart").count() == 1, 15)
    if mode == "klipper":  # SHAPER_CALIBRATE's own result (the card opens on the measured damping)
        card.locator('[data-shaper-mode="klipper"]').click()
        wait_until(lambda: card.locator('[data-shaper-mode="klipper"]').get_attribute("aria-pressed") == "true" and card.locator(".shaper-chart").count() == 1 and card.locator("[data-shaper-source]").get_attribute("data-shaper-source") in ("console", "computed"), 15)
    return P


def restarts():
    return [a for a in state()["actions"] if a[0] == "printer/restart"]


def later(pg, button="Più tardi"):
    """1.201.7: after a «Save» the restart is asked; answers it and waits for it to go."""
    dialog = pg.locator(".confirm-card", has_text="Riavviare Klipper ora?")
    asked = wait_until(lambda: dialog.count() == 1)
    text = dialog.inner_text() if dialog.count() else ""
    if asked:
        # the question itself says what was saved and what a restart drops, and no notice lies over it
        ok("1.201.7: the question starts with what was saved and says what is lost, with no notice over it", "salvato in" in text and "e già in uso. Klipper ha ancora" in text and "va perso" in text and pg.locator(".toast").filter(has_text="e già in uso").count() == 0, text)
        dialog.locator("button", has_text=button).click()
        wait_until(lambda: pg.locator(".confirm-card").count() == 0)
    return text


def save(card, pg, shaper):
    card.locator('[data-shaper-row="%s"] .shaper-row__pick' % shaper).click()
    card.locator('[data-shaper-save="%s"]' % shaper).click()
    dialog = pg.locator(".confirm-card")
    wait_until(lambda: dialog.count() == 1)
    dialog.locator(".oui-btn--primary").click()
    later(pg)


# what SHAPER_CALIBRATE says in the console for the X file: its figures differ from the mock file's own, its choice is EI
KLIPPER_X = [
    "SHAPER_CALIBRATE AXIS=X",
    "// Calculating the best input shaper parameters for x axis",
    "// Fitted shaper 'zv' frequency = 58.2 Hz (vibrations = 9.1%, smoothing ~= 0.050)",
    "// To avoid too much smoothing with 'zv', suggested max_accel <= 13600 mm/sec^2",
    "// Fitted shaper 'mzv' frequency = 52.0 Hz (vibrations = 2.5%, smoothing ~= 0.075)\n// To avoid too much smoothing with 'mzv', suggested max_accel <= 8800 mm/sec^2",
    "// Fitted shaper 'ei' frequency = 65.0 Hz (vibrations = 0.0%, smoothing ~= 0.074)",
    "// To avoid too much smoothing with 'ei', suggested max_accel <= 8100 mm/sec^2",
    "// Fitted shaper '2hump_ei' frequency = 83.2 Hz (vibrations = 0.0%, smoothing ~= 0.078)",
    "// To avoid too much smoothing with '2hump_ei', suggested max_accel <= 7700 mm/sec^2",
    "// Recommended shaper_type_x = ei, shaper_freq_x = 65.0 Hz",
    "// Shaper calibration data written to /tmp/calibration_data_x_20261109_221500.csv file",
    "// The SAVE_CONFIG command will update the printer config file\n// with these parameters and restart the printer.",
]
CONSOLE = [{"message": m, "time": 1700000000 + i, "type": "command" if i == 0 else "response"} for i, m in enumerate(KLIPPER_X)]

# Shake&Tune's lines in the console: X has one recommendation, Y two (low vibrations is its choice)
TUNE_LINES = [
    "AXES_SHAPER_CALIBRATION AXIS=X", "X axis frequency profile generation...", "    -> Best shaper: MZV @ 54.2 Hz (with a damping ratio of 0.080)",
    "Y axis frequency profile generation...", "    -> For performance: MZV @ 50.0 Hz (with a damping ratio of 0.070)", "    -> For low vibrations: EI @ 61.4 Hz (with a damping ratio of 0.090)",
]
TUNE_CONSOLE = CONSOLE + [{"message": m, "time": 1700000100 + i, "type": "response"} for i, m in enumerate(TUNE_LINES)]
TUNE_PNGS = {"shaper": ["shaper_calibration_y_20261207_101700.png", "shaper_calibration_x_20261207_101500.png"]}

AUTOSAVE = """[printer]
kinematics: corexy

#*# <---------------------- SAVE_CONFIG ---------------------->
#*# DO NOT EDIT THIS BLOCK OR BELOW. The contents are auto-generated.
#*#
#*# [input_shaper]
#*# shaper_type_x = mzv
#*# shaper_freq_x = 52.4
#*# shaper_type_y = ei
#*# shaper_freq_y = 55.0
#*#
#*# [probe]
#*# z_offset = 1.200
"""

with sync_playwright() as p:
    b = p.chromium.launch()
    for w, hh in ((320, 640), (390, 844), (1440, 900)):
        # first what the card opens on: the shapers fitted with the damping ratio measured on the curve
        P = open_page(b, w, hh, mode="measured")
        card = P.pg.locator(".shaper-card")
        chart = card.locator(".shaper-chart[data-axis=x]")
        ok("%d: opens on the measured damping: Klipper's fitting with it, the five shapers, said so" % w, wait_until(lambda: card.locator('[data-shaper-mode="measured"]').get_attribute("aria-pressed") == "true" and card.locator('[data-shaper-source="computed"]').count() == 1 and "smorzamento misurato sulla curva" in card.locator("[data-shaper-source]").inner_text() and card.locator("[data-shaper-row]").count() == 5, 20), card.locator("[data-shaper-advice]").inner_text() if card.locator("[data-shaper-advice]").count() else "")
        ok("%d: measured: X+Y+Z, X, Y, Z, what the recommended shapers leave, both regions in the legend; SCV and allowed smoothing" % w, all(chart.locator('[data-series="%s"]' % one).count() == 1 for one in ("sum", "x", "y", "z")) and 1 <= chart.locator('[data-series^="after-"]').count() <= 2 and card.locator("[data-shaper-region]").count() == 2 and "Smussatura ammessa: predefinita (=0," in card.locator("[data-shaper-settings]").inner_text(), [chart.locator("[data-series]").evaluate_all("l => l.map(e => e.dataset.series)"), card.locator("[data-shaper-settings]").inner_text()])
        ok("%d: measured: the recommended filters and the table's max accel to the 10" % w, ("Per le prestazioni:" in card.locator("[data-shaper-advice]").inner_text() or "Shaper migliore:" in card.locator("[data-shaper-advice]").inner_text()) and all(int(v) % 10 == 0 for v in card.locator("[data-max-accel]").evaluate_all("l => l.map(e => e.dataset.maxAccel)")), card.locator("[data-shaper-advice]").inner_text())
        P.close()
        P = open_page(b, w, hh, files={"macros/park.cfg": "[gcode_macro PARK]\ngcode:\n    G28\n", "macros/led.cfg": "[led status]\nred_pin: PA2\n"})
        pg = P.pg
        card = pg.locator(".shaper-card")
        ok("%d: the card, with the shaper printer.cfg sets" % w, wait_until(lambda: "X MZV 52,4 Hz" in card.locator("[data-shaper-current]").inner_text() and "Y EI 55,0 Hz" in card.locator("[data-shaper-current]").inner_text(), 8), card.evaluate("e => e.outerHTML.slice(0, 900)") if card.count() else "no card")
        chart = card.locator(".shaper-chart[data-axis=x]")
        ok("%d: X first: the title with ω0 and ζ" % w, wait_until(lambda: "Profilo di frequenza dell'asse (ω0=5" in chart.locator("[data-shaper-title]").inner_text() and "ζ=0," in chart.locator("[data-shaper-title]").inner_text(), 8), chart.locator("[data-shaper-title]").inner_text() if chart.count() else "")
        ok("%d: the vibrations of all axes, X, Y and Z, what EI (Klipper's choice) and MZV (performance) leave" % w, all(chart.locator('[data-series="%s"]' % s).count() == 1 for s in ("sum", "x", "y", "z", "after-ei", "after-mzv")), [chart.locator("[data-series]").evaluate_all("l => l.map(e => e.dataset.series)")])
        ok("%d: the four shapers' responses, the two bands, the numbered peaks" % w, chart.locator(".shaper-chart__shaper").count() == 4 and chart.locator("[data-shaper-band]").count() == 2 and chart.locator("[data-shaper-peak]").count() >= 1 and chart.locator('[data-shaper-peak="1"] text').text_content() == "1", [chart.locator(".shaper-chart__shaper").count(), chart.locator("[data-shaper-band]").count(), chart.locator("[data-shaper-peak]").count()])
        ok("1.188.3: %d: the power of ten sits beside the title, not on the axis" % w, chart.locator("svg [data-shaper-exponent]").count() == 0 and chart.locator("[data-shaper-title] [data-shaper-exponent]").count() == 1)
        ok("1.188.3: %d: no two labels of the chart touch" % w, chart.evaluate("""e => { const t = [...e.querySelectorAll('svg text.shaper-chart__tick')].map(n => n.getBoundingClientRect()); for (let i = 0; i < t.length; i++) for (let j = i + 1; j < t.length; j++) if (t[i].left < t[j].right - 0.5 && t[j].left < t[i].right - 0.5 && t[i].top < t[j].bottom - 0.5 && t[j].top < t[i].bottom - 0.5) return false; return true; }"""))
        ok("%d: the vibrations' scale with its power of ten" % w, chart.locator("[data-shaper-exponent]").count() == 1 and "×10" in chart.locator("[data-shaper-exponent]").text_content())
        advice = card.locator("[data-shaper-advice]")
        ok("%d: the recommended filters from Klipper's console: low vibrations EI (its choice), performance MZV (highest accel under 5 %%), the damping" % w, wait_until(lambda: "Per le prestazioni: MZV a 52,0 Hz" in advice.inner_text() and "Per meno vibrazioni: EI a 65,0 Hz" in advice.inner_text() and "Smorzamento stimato ζ = 0," in advice.inner_text() and card.locator('[data-shaper-source="console"]').count() == 1), advice.inner_text() if advice.count() else "")
        ok("%d: the switch: SHAPER_CALIBRATE's result chosen, the measured damping offered; the square corner velocity" % w, card.locator('[data-shaper-mode="klipper"]').get_attribute("aria-pressed") == "true" and "Misurato (ζ = 0," in card.locator('[data-shaper-mode="measured"]').inner_text() and "SCV" in card.locator(".shaper-mode").inner_text())
        ok("%d: the vibrations' scale reaches above the highest peak (nothing outside the chart)" % w, chart.evaluate("""e => { const svg = e.querySelector('svg'); const top = 14; return [...svg.querySelectorAll('[data-series]')].every(p => p.getBBox().y >= top - 1) && svg.querySelector('[data-shaper-clip]') !== null; }"""), chart.evaluate("e => [...e.querySelectorAll('[data-series]')].map(p => [p.dataset.series, Math.round(p.getBBox().y)])"))
        heads = card.locator(".shaper-table thead th").all_inner_texts()
        ok("%d: the table's columns" % w, [t.strip().lower() for t in heads] == ["tipo", "frequenza\nhz", "vibrazioni\n%", "smussatura", "accel. max\nmm/s²"], heads)
        rows = card.locator("[data-shaper-row]")
        mzv, ei, zv = (card.locator('[data-shaper-row="%s"]' % n) for n in ("mzv", "ei", "zv"))
        ok("%d: four rows, MZV in use, EI chosen (Klipper's choice)" % w, rows.count() == 4 and "in uso" in mzv.inner_text() and "is-selected" in ei.get_attribute("class"), card.locator(".shaper-table").inner_text())
        ok("%d: the table has Klipper's figures (ZV: 9.1 %%, 0.050, 13600; MZV 2.5 %%)" % w, zv.locator("[data-vibrations]").get_attribute("data-vibrations") == "9.1" and zv.locator("[data-smoothing]").get_attribute("data-smoothing") == "0.05" and zv.locator("[data-max-accel]").get_attribute("data-max-accel") == "13600" and mzv.locator("[data-vibrations]").get_attribute("data-vibrations") == "2.5", zv.inner_text())
        ok("%d: «Save EI at 65.0 Hz in printer.cfg»" % w, "Salva EI a 65,0 Hz in printer.cfg" in card.locator('[data-shaper-save="ei"]').inner_text())
        ok("%d: no «Try»" % w, card.locator("[data-shaper-apply]").count() == 0)
        if w == 390:
            pg.screenshot(path=out + "/phone_x.png", full_page=False)
            card.locator(".shaper-chart").screenshot(path=out + "/phone_chart.png")
            # the legend hides and shows a line
            card.locator('[data-shaper-legend="sum"]').click()
            ok("the legend: X+Y+Z hidden (and its peaks)", wait_until(lambda: chart.locator('[data-series="sum"]').count() == 0 and chart.locator("[data-shaper-peak]").count() == 0 and card.locator('[data-shaper-legend="sum"]').get_attribute("aria-pressed") == "false"))
            card.locator('[data-shaper-legend="sum"]').click()
            card.locator('[data-shaper-legend="z"]').click()
            ok("the legend: X+Y+Z back, Z hidden", wait_until(lambda: chart.locator('[data-series="sum"]').count() == 1 and chart.locator('[data-series="z"]').count() == 0))
            card.locator('[data-shaper-legend="z"]').click()
            # a row chosen: its line stands out
            card.locator('[data-shaper-row="zv"] .shaper-row__pick').click()
            ok("ZV chosen: its line stands out, the button says ZV", wait_until(lambda: chart.locator('.shaper-chart__shaper.is-selected[data-shaper="zv"]').count() == 1 and card.locator('[data-shaper-save="zv"]').count() == 1))
            card.locator(".shaper-chart__svg").scroll_into_view_if_needed()
            box = card.locator(".shaper-chart__svg").bounding_box()
            pg.mouse.move(box["x"] + box["width"] * 0.3, box["y"] + box["height"] / 2)
            ok("the pointer: the frequency, the vibrations, what ZV lets through", wait_until(lambda: "Hz" in card.locator(".shaper-chart__tip").inner_text() and "Vibrazioni:" in card.locator(".shaper-chart__tip").inner_text() and "ZV lascia passare" in card.locator(".shaper-chart__tip").inner_text()), card.locator(".shaper-chart__tip").inner_text() if card.locator(".shaper-chart__tip").count() else "")
            pg.mouse.move(5, 5)
            # Save: asks, writes a new [input_shaper] in printer.cfg (none anywhere), keeps a version, applies it
            card.locator('[data-shaper-save="zv"]').click()
            dialog = pg.locator(".confirm-card")
            ok("«Save» asks first", wait_until(lambda: dialog.count() == 1 and "Salvare ZV a 58,2 Hz per X?" in dialog.inner_text()), dialog.inner_text() if dialog.count() else "")
            pg.screenshot(path=out + "/phone_save.png")
            dialog.locator(".oui-btn--primary").click()
            asked = later(pg)
            ok("1.201.7: then asks «Restart Klipper now?» and says why", "SAVE_CONFIG" in asked and "valori di prima" in asked, asked)
            ok("... «Later»: no restart", not restarts(), restarts())
            ok("saved: a new [input_shaper] in printer.cfg, the rest kept", wait_until(lambda: "[input_shaper]\nshaper_type_x: zv\nshaper_freq_x: 58.2" in (cfg_text("printer.cfg") or "") and "[gcode_macro PARK]" in cfg_text("printer.cfg"), 8), (cfg_text("printer.cfg") or "")[-200:])
            ok("saved: the version before kept, then SET_INPUT_SHAPER", "printer.cfg" in state().get("versions_log", []) and wait_until(lambda: any(g == "SET_INPUT_SHAPER SHAPER_TYPE_X=zv SHAPER_FREQ_X=58.2 DAMPING_RATIO_X=0.100" for g in gcodes())), [state().get("versions_log"), gcodes()[-3:]])
            ok("saved: the card says ZV is in use for X", wait_until(lambda: "X ZV 58,2 Hz" in card.locator("[data-shaper-current]").inner_text() and "in uso" in card.locator('[data-shaper-row="zv"]').inner_text()))
            # the Y axis
            card.locator('[data-shaper-axis="y"]').click()
            ok("the Y axis: its own measurement, EI in use", wait_until(lambda: card.locator(".shaper-chart[data-axis=y]").count() == 1 and "in uso" in card.locator('[data-shaper-row="ei"]').inner_text(), 8))
            ok("the Y axis: Klipper's messages gone: its method run again on the file, and said so", wait_until(lambda: card.locator('[data-shaper-source="computed"]').count() == 1 and "klippy.log" in card.locator("[data-shaper-source]").inner_text() and ("Shaper migliore:" in card.locator("[data-shaper-advice]").inner_text() or "Per meno vibrazioni:" in card.locator("[data-shaper-advice]").inner_text()), 15), card.locator("[data-shaper-advice]").inner_text())
            # the measured damping: the shapers fitted again
            card.locator('[data-shaper-mode="measured"]').click()
            ok("«Measured»: the shapers fitted with the measured damping, and said so", wait_until(lambda: card.locator('[data-shaper-mode="measured"]').get_attribute("aria-pressed") == "true" and "smorzamento misurato sulla curva" in card.locator("[data-shaper-source]").inner_text() and card.locator('[data-shaper-row="3hump_ei"]').count() == 1, 20), card.locator("[data-shaper-advice]").inner_text() if card.locator("[data-shaper-advice]").count() else "")
            card.locator('[data-shaper-mode="klipper"]').click()
            wait_until(lambda: card.locator('[data-shaper-source="computed"]').count() == 1 and "ricalcolato dal file" in card.locator("[data-shaper-source]").inner_text(), 15)
            # the measurement's settings
            card.locator('[data-shaper-params="y"]').click()
            panel = card.locator('[data-shaper-params-panel="y"]')
            ok("«Measure Y ▾»: the settings, Klipper's values in grey ([resonance_tester] max_freq 120)", wait_until(lambda: panel.count() == 1 and panel.locator('[data-shaper-param]').count() == 5 and panel.locator('[data-shaper-param="FREQ_END"]').get_attribute("placeholder") == "120" and panel.locator('[data-shaper-param="FREQ_START"]').get_attribute("placeholder") == "5") and card.locator('[data-shaper-params="y"]').get_attribute("aria-expanded") == "true")
            panel.locator('[data-shaper-param="FREQ_START"]').fill("10")
            panel.locator('[data-shaper-param="HZ_PER_SEC"]').fill("2")
            panel.locator('[data-shaper-param="ACCEL_PER_HZ"]').fill("abc")
            ok("a value not valid: marked", panel.locator('[data-shaper-param="ACCEL_PER_HZ"]').get_attribute("aria-invalid") == "true")
            pg.screenshot(path=out + "/phone_params.png")
            card.locator('[data-shaper-measure="y"]').click()
            dialog = pg.locator(".confirm-card")
            ok("«Measure Y» asks first, with the settings", wait_until(lambda: dialog.count() == 1 and "Misurare l'asse Y?" in dialog.inner_text() and "FREQ_START=10 HZ_PER_SEC=2" in dialog.inner_text()), dialog.inner_text() if dialog.count() else "")
            dialog.locator(".oui-btn--primary").click()
            ok("then SHAPER_CALIBRATE AXIS=Y with the valid settings only", wait_until(lambda: "SHAPER_CALIBRATE AXIS=Y FREQ_START=10 HZ_PER_SEC=2" in gcodes()), gcodes()[-3:])
            # kept on the device
            pg.reload()
            pg.wait_for_timeout(2600)
            card = pg.locator(".shaper-card")
            wait_until(lambda: card.count() == 1, 8)
            card.scroll_into_view_if_needed()
            wait_until(lambda: card.locator('[data-shaper-params="y"]').count() == 1, 8)
            card.locator('[data-shaper-params="y"]').click()
            panel = card.locator('[data-shaper-params-panel="y"]')
            ok("the settings kept after a reload; X has none", wait_until(lambda: panel.locator('[data-shaper-param="FREQ_START"]').input_value() == "10") and "modificate" in card.locator('[data-shaper-params="y"]').get_attribute("aria-label") and "modificate" not in card.locator('[data-shaper-params="x"]').get_attribute("aria-label"))
            panel.locator("[data-shaper-params-reset]").click()
            card.locator('[data-shaper-measure="y"]').click()
            pg.locator(".confirm-card .oui-btn--primary").click()
            ok("«Defaults»: SHAPER_CALIBRATE AXIS=Y alone", wait_until(lambda: gcodes()[-1] == "SHAPER_CALIBRATE AXIS=Y"), gcodes()[-3:])
        # the 320 px pass was added in 1.188.3 for the chart; below 360 px the table scrolls in its own box (overflow-x), as it always did
        if w >= 360:
            ok("%d: the table fits" % w, card.locator(".shaper-table-box").evaluate("e => e.scrollWidth <= e.clientWidth"), card.locator(".shaper-table-box").evaluate("e => [e.scrollWidth, e.clientWidth]"))
        ok("%d: no horizontal overflow, no page errors" % w, pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth") and not errs(P), errs(P)[:2])
        if w == 1440:
            pg.screenshot(path=out + "/desktop.png", full_page=False)
            card.locator(".shaper-chart").screenshot(path=out + "/desktop_chart.png")
        P.close()

    # 1.188.3: a highest frequency that is not a tick (125 Hz) still gets its «Hz» end label, and nothing touches it
    P = open_page(b, 320, 640, mode="measured", shaper_top=125)
    chart = P.pg.locator(".shaper-card .shaper-chart[data-axis=x]")
    labels = chart.locator("svg text.shaper-chart__tick").evaluate_all("l => l.map(e => e.textContent)") if wait_until(lambda: chart.count() == 1, 8) else []
    ok("1.188.3: 320 px, 125 Hz at most: the «125 Hz» end label is there", "125 Hz" in labels, labels)
    ok("1.188.3: ... and no two labels touch", chart.evaluate("""e => { const t = [...e.querySelectorAll('svg text.shaper-chart__tick')].map(n => n.getBoundingClientRect()); for (let i = 0; i < t.length; i++) for (let j = i + 1; j < t.length; j++) if (t[i].left < t[j].right - 0.5 && t[j].left < t[i].right - 0.5 && t[i].top < t[j].bottom - 0.5 && t[j].top < t[i].bottom - 0.5) return false; return true; }"""))
    P.close()

    # 1.198.17: the pick buttons of the table answer a tap in a 44 px square (a phone)
    P = open_page(b, 390, 844, mode="measured")
    card = P.pg.locator(".shaper-card")
    wait_until(lambda: card.locator('[data-shaper-row="mzv"]').count() == 1, 20)
    res = hits(P, ".shaper-row__pick")
    ok("1.198.17: the shaper table's pick buttons answer a tap 22 px from their centre (%d found)" % res["n"], res["n"] >= 3 and not res["bad"], res)
    P.close()

    # 1.181.0: the damping measured on the curve is saved with a «Measured» choice
    P = open_page(b, 390, 844, mode="measured")
    card = P.pg.locator(".shaper-card")
    wait_until(lambda: card.locator('[data-shaper-source="computed"]').count() == 1 and card.locator('[data-shaper-row="mzv"]').count() == 1, 20)
    save(card, P.pg, "mzv")
    import re
    ok("1.181.0: «Measured»: the measured damping ratio saved next to type and frequency, and applied", wait_until(lambda: re.search(r"shaper_freq_x: [\d.]+\ndamping_ratio_x: 0\.\d{3}\n", cfg_text("printer.cfg") or "") is not None, 8) and any(re.fullmatch(r"SET_INPUT_SHAPER SHAPER_TYPE_X=mzv SHAPER_FREQ_X=[\d.]+ DAMPING_RATIO_X=0\.\d{3}", g) for g in gcodes()), [cfg_text("printer.cfg"), gcodes()[-2:]])
    P.close()

    # Klipper's own block has [input_shaper]: the value is changed there, nothing added above
    P = open_page(b, 390, 844, files={"printer.cfg": AUTOSAVE})
    card = P.pg.locator(".shaper-card")
    save(card, P.pg, "ei")
    text = lambda: cfg_text("printer.cfg") or ""
    ok("autosave: X changed in Klipper's block (its way of writing)", wait_until(lambda: "#*# shaper_type_x = ei\n#*# shaper_freq_x = 65.0\n#*# shaper_type_y = ei" in text(), 8), text())
    ok("autosave: no [input_shaper] above, the rest as it was", "\n[input_shaper]" not in text() and text().startswith("[printer]\nkinematics: corexy\n\n#*# <----") and "#*# [probe]\n#*# z_offset = 1.200" in text(), text())
    P.close()

    # printer.cfg has the section without Y: Y is added to it
    P = open_page(b, 390, 844, files={"printer.cfg": "[printer]\nkinematics: corexy\n\n[input_shaper]\nshaper_freq_x: 52.4 # measured\nshaper_type_x: mzv\n\n[probe]\npin: PA1\n"})
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-axis="y"]').click()
    wait_until(lambda: card.locator(".shaper-chart[data-axis=y]").count() == 1, 8)
    save(card, P.pg, "mzv")
    ok("the body's section: Y added after X, before [probe]", wait_until(lambda: "[input_shaper]\nshaper_freq_x: 52.4 # measured\nshaper_type_x: mzv\nshaper_type_y: mzv\nshaper_freq_y: " in text() and text().index("shaper_freq_y") < text().index("[probe]"), 8), text())
    P.close()

    # the section is in an included file: that file is written, printer.cfg is not
    P = open_page(b, 390, 844, files={"printer.cfg": "[include hardware/*.cfg]\n[printer]\nkinematics: corexy\n", "hardware/shaper.cfg": "[input_shaper]\nshaper_type_x: mzv\nshaper_freq_x: 52.4\n", "hardware/probe.cfg": "[probe]\npin: PA1\n"}, )
    card = P.pg.locator(".shaper-card")
    save(card, P.pg, "zv")
    ok("include: the included file with [input_shaper] written", wait_until(lambda: cfg_text("hardware/shaper.cfg") == "[input_shaper]\nshaper_type_x: zv\nshaper_freq_x: 58.2\ndamping_ratio_x: 0.100\n", 8), [cfg_text("hardware/shaper.cfg"), state().get("versions_log")])
    ok("include: printer.cfg and the other file left alone", cfg_text("printer.cfg") == "[include hardware/*.cfg]\n[printer]\nkinematics: corexy\n" and cfg_text("hardware/probe.cfg") == "[probe]\npin: PA1\n" and not errs(P), [cfg_text("printer.cfg"), errs(P)[:2]])
    P.close()

    # 1.181.0: without Shake&Tune the card has no switch
    P = open_page(b, 390, 844)
    ok("1.181.0: no Shake&Tune: no tool switch", P.pg.locator(".shaper-card").count() == 1 and P.pg.locator("[data-shaper-tool]").count() == 0)
    P.close()

    # 1.181.0: Shake&Tune: the switch, its settings, its graph and recommendations, saving with the damping
    for w, hh in ((390, 844), (1440, 900)):
        P = open_page(b, w, hh, mode="none", shaketune=True, tune_pngs=TUNE_PNGS, console_extra=TUNE_CONSOLE)
        pg, card = P.pg, P.pg.locator(".shaper-card")
        ok("1.181.0: %d: the switch shows Klipper and Shake&Tune, Klipper chosen" % w, wait_until(lambda: card.locator("[data-shaper-tool]").count() == 2 and card.locator('[data-shaper-tool="klipper"]').get_attribute("aria-pressed") == "true"), card.locator(".shaper-tool").inner_text() if card.locator(".shaper-tool").count() else "")
        card.locator('[data-shaper-tool="shaketune"]').click()
        advice = card.locator('[data-shaketune-advice="x"]')
        ok("1.181.0: %d: Shake&Tune's X result: one choice, MZV at 54.2 Hz with its damping" % w, wait_until(lambda: advice.count() == 1 and card.locator("[data-shaketune-choice]").count() == 1 and "MZV a 54,2 Hz" in advice.inner_text() and "0,080" in advice.inner_text()), advice.inner_text() if advice.count() else card.inner_text())
        ok("1.181.0: %d: the newest graph of X, not Y's" % w, wait_until(lambda: card.locator(".zoom-photo").count() == 1 and "shaper_calibration_x_20261207_101500.png" in card.locator(".zoom-photo").get_attribute("data-zoom")) and not card.locator(".shaper-chart").count(), card.locator(".zoom-photo").get_attribute("data-zoom") if card.locator(".zoom-photo").count() else "")
        card.locator('[data-shaper-params="x"]').click()
        panel = card.locator('[data-shaper-params-panel="x"]')
        ok("1.181.0: %d: Shake&Tune's settings, empty means its default" % w, wait_until(lambda: panel.count() == 1 and panel.locator("[data-shaper-param]").evaluate_all("l => l.map(e => e.dataset.shaperParam)") == ["FREQ_START", "FREQ_END", "HZ_PER_SEC", "ACCEL_PER_HZ", "SCV", "MAX_SMOOTHING", "Z_HEIGHT"] and panel.locator('[data-shaper-param="SCV"]').input_value() == ""), panel.inner_text() if panel.count() else "")
        panel.locator('[data-shaper-param="FREQ_START"]').fill("10")
        panel.locator('[data-shaper-param="Z_HEIGHT"]').fill("abc")
        card.locator('[data-shaper-measure="x"]').click()
        dialog = pg.locator(".confirm-card")
        wait_until(lambda: dialog.count() == 1)
        dialog.locator(".oui-btn--primary").click()
        ok("1.181.0: %d: «Measure X»: AXES_SHAPER_CALIBRATION with the valid settings only" % w, wait_until(lambda: "AXES_SHAPER_CALIBRATION AXIS=X FREQ_START=10" in gcodes()), gcodes()[-3:])
        # 1.184.1: the lock is Klipper's own state (idle_timeout Printing), read at the tap, whatever device started the run
        mock.set(level_busy_until=time.time() + 3600)
        sent = len(gcodes())
        wait_until(lambda: pg.locator(".confirm-card").count() == 0)  # 1.192.0: the X dialog's exit is over first
        card.locator('[data-shaper-measure="y"]').click()
        ok("1.184.1: %d: while Klipper runs a command a Shake&Tune measurement is refused at the tap, with the reason" % w, wait_until(lambda: pg.locator(".toast").filter(has_text="in corso una misura").count() > 0 and pg.locator(".confirm-card").count() == 0) and len(gcodes()) == sent, (pg.locator(".toast").all_inner_texts(), pg.locator(".confirm-card").count(), gcodes()[sent:]))
        card.locator('[data-shaper-tool="klipper"]').click()
        card.locator('[data-shaper-measure="x"]').click()
        ok("1.184.1: %d: ... and Klipper's own tool too" % w, wait_until(lambda: pg.locator(".toast").filter(has_text="in corso una misura").count() > 0) and pg.locator(".confirm-card").count() == 0 and len(gcodes()) == sent)
        mock.set(level_busy_until=0.0)
        card.locator('[data-shaper-tool="shaketune"]').click()
        card.locator('[data-shaper-measure="y"]').click()
        ok("1.184.1: %d: ... and when Klipper is free again the question opens" % w, wait_until(lambda: pg.locator(".confirm-card").count() == 1))
        pg.locator(".confirm-card .oui-btn:not(.oui-btn--primary)").first.click()
        wait_until(lambda: pg.locator(".confirm-card").count() == 0)
        mock.set(console_extra=TUNE_CONSOLE + [{"message": m, "time": 1700000200 + i, "type": "response"} for i, m in enumerate(["X axis frequency profile generation...", "-> Best shaper: ZV @ 58.0 Hz (with a damping ratio of 0.100)"])])
        pg.reload()
        pg.wait_for_timeout(2600)
        card = pg.locator(".shaper-card")
        ok("1.181.0: %d: a new result is the newest" % w, wait_until(lambda: card.locator('[data-shaper-measure="x"]').count() == 1 and not card.locator('[data-shaper-measure="x"]').is_disabled() and "ZV a 58,0 Hz" in card.locator('[data-shaketune-advice="x"]').inner_text(), 12), card.locator(".shaper-actions").inner_text())
        P.close()

    P = open_page(b, 390, 844, mode="none", shaketune=True, tune_pngs=TUNE_PNGS, console_extra=TUNE_CONSOLE)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="shaketune"]').click()
    wait_until(lambda: card.locator('[data-shaketune-advice="x"]').count() == 1)
    card.locator('[data-shaper-params="x"]').click()
    card.locator('[data-shaper-measure="x"]').click()
    pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.181.0: «Measure X» with no settings: the macro alone", wait_until(lambda: gcodes()[-1] == "AXES_SHAPER_CALIBRATION AXIS=X"), gcodes()[-3:])
    P.close()
    P = open_page(b, 390, 844, mode="none", shaketune=True, tune_pngs=TUNE_PNGS, console_extra=TUNE_CONSOLE)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="shaketune"]').click()
    wait_until(lambda: card.locator('[data-shaketune-advice="x"]').count() == 1)
    mock.set(level_busy_until=time.time() + 3)
    pg.wait_for_timeout(1500)
    P.reqs.clear()
    pg.wait_for_timeout(3500)
    reads = [r for r in P.reqs if r["u"].startswith("/api/tune/results?kind=shaper")]
    ok("1.185.0: a busy spell under 5 s (a jog) reloads nothing", len(reads) == 0, len(reads))
    mock.set(level_busy_until=time.time() + 7)
    pg.wait_for_timeout(1500)
    P.reqs.clear()
    pg.wait_for_timeout(8500)
    reads = [r for r in P.reqs if r["u"].startswith("/api/tune/results?kind=shaper")]
    ok("1.185.0: the shaper card reloads its results when Klipper stops being busy", len(reads) == 1, len(reads))
    P.close()

    P = open_page(b, 390, 844, mode="none", shaketune=True, tune_pngs=TUNE_PNGS)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    pg.evaluate("() => localStorage.setItem('ke_shaper_wait', JSON.stringify({ since: Date.now(), known: 0, tool: 'shaketune' }))")
    pg.reload(); pg.wait_for_timeout(2500)
    card.locator('[data-shaper-tool="shaketune"]').click()
    mock.set(level_busy_until=time.time() + 6)
    pg.wait_for_timeout(8000)
    mock.set(console_extra=TUNE_CONSOLE)
    pg.wait_for_timeout(1500)
    early = card.locator('[data-shaketune-advice="x"]').count()
    pg.wait_for_timeout(9000)
    ok("1.185.0: a result that comes after Klipper is ready is read by the retry 10 s later", early == 0 and wait_until(lambda: card.locator('[data-shaketune-advice="x"]').count() == 1, 3), (early, card.inner_text()))
    P.close()

    P = open_page(b, 390, 844, mode="none", shaketune=True, tune_pngs=TUNE_PNGS, console_extra=TUNE_CONSOLE)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="shaketune"]').click()
    wait_until(lambda: card.locator('[data-shaketune-advice="x"]').count() == 1)
    card.locator("[data-shaketune-save]").click()
    dialog = pg.locator(".confirm-card")
    ok("1.181.0: «Save» asks first and says the damping goes with it", wait_until(lambda: dialog.count() == 1 and "Salvare MZV a 54,2 Hz per X?" in dialog.inner_text() and "0,080" in dialog.inner_text()), dialog.inner_text() if dialog.count() else "")
    dialog.locator(".oui-btn--primary").click()
    asked = later(pg)
    ok("1.201.7: Shake&Tune asks the same, and «Later» sends no restart", "SAVE_CONFIG" in asked and not restarts(), (asked, restarts()))
    ok("1.181.0: saved in a new [input_shaper]: type, frequency and damping together", wait_until(lambda: "[input_shaper]\nshaper_type_x: mzv\nshaper_freq_x: 54.2\ndamping_ratio_x: 0.080" in (cfg_text("printer.cfg") or ""), 8), (cfg_text("printer.cfg") or "")[-200:])
    ok("1.181.0: and applied with the damping", wait_until(lambda: "SET_INPUT_SHAPER SHAPER_TYPE_X=mzv SHAPER_FREQ_X=54.2 DAMPING_RATIO_X=0.080" in gcodes()), gcodes()[-3:])
    ok("1.181.0: the card says MZV is in use for X", wait_until(lambda: "X MZV 54,2 Hz" in card.locator("[data-shaper-current]").inner_text()))
    card.locator('[data-shaketune-axis="y"]').click()
    ok("1.181.0: Y has two choices, low vibrations first and chosen", wait_until(lambda: card.locator("[data-shaketune-choice]").count() == 2 and "Per meno vibrazioni: EI a 61,4 Hz" in card.locator('[data-shaketune-choice="best"]').inner_text() and card.locator('[data-shaketune-choice="best"]').get_attribute("aria-pressed") == "true"), card.locator(".shaper-advice").inner_text() if card.locator(".shaper-advice").count() else "")
    card.locator('[data-shaketune-choice="performance"]').click()
    card.locator("[data-shaketune-save]").click()
    wait_until(lambda: dialog.count() == 1)
    dialog.locator(".oui-btn--primary").click()
    later(pg)
    ok("1.181.0: the performance choice saved with its own damping, in the same section", wait_until(lambda: "shaper_type_y: mzv\nshaper_freq_y: 50.0\ndamping_ratio_y: 0.070" in (cfg_text("printer.cfg") or "") and (cfg_text("printer.cfg") or "").count("[input_shaper]") == 1, 8), cfg_text("printer.cfg"))
    # the console forgets (Klipper restarted): the result seen before is still there, from tune_results.json
    mock.set(console_extra=CONSOLE)
    pg.reload()
    pg.wait_for_timeout(2600)
    card = pg.locator(".shaper-card")
    wait_until(lambda: card.locator('[data-shaper-tool="shaketune"]').count() == 1, 12)
    ok("1.181.0: the tool chosen is kept on the device", wait_until(lambda: card.locator('[data-shaper-tool="shaketune"]').get_attribute("aria-pressed") == "true"))
    ok("1.181.0: the console no longer has the lines: the result is still shown", wait_until(lambda: card.locator('[data-shaketune-advice="x"]').count() == 1 and "MZV a 54,2 Hz" in card.locator('[data-shaketune-advice="x"]').inner_text()), card.inner_text())
    ok("1.181.0: no page errors (the settings read of a first load answers 404 in the mock)", not [e for e in errs(P) if "404" not in e], errs(P)[:2])
    P.close()

    # Shake&Tune with Klipper's own block (SAVE_CONFIG) and with an included file: the damping goes where type and frequency go
    P = open_page(b, 390, 844, files={"printer.cfg": AUTOSAVE}, mode="none", shaketune=True, tune_pngs=TUNE_PNGS, console_extra=TUNE_CONSOLE)
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="shaketune"]').click()
    wait_until(lambda: card.locator('[data-shaketune-advice="x"]').count() == 1)
    card.locator("[data-shaketune-save]").click()
    wait_until(lambda: P.pg.locator(".confirm-card").count() == 1)
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    later(P.pg)
    ok("1.181.0: autosave: type, frequency and damping in Klipper's block, no second section", wait_until(lambda: "#*# shaper_type_x = mzv\n#*# shaper_freq_x = 54.2\n#*# shaper_type_y = ei\n#*# shaper_freq_y = 55.0\n#*# damping_ratio_x = 0.080\n" in text() and "\n[input_shaper]" not in text() and text().count("[input_shaper]") == 1, 8), text())
    P.close()
    P = open_page(b, 390, 844, files={"printer.cfg": "[include hardware/*.cfg]\n[printer]\nkinematics: corexy\n", "hardware/shaper.cfg": "[input_shaper]\nshaper_type_x: mzv\nshaper_freq_x: 52.4\n"}, mode="none", shaketune=True, tune_pngs=TUNE_PNGS, console_extra=TUNE_CONSOLE)
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="shaketune"]').click()
    wait_until(lambda: card.locator('[data-shaketune-advice="x"]').count() == 1)
    card.locator("[data-shaketune-save]").click()
    wait_until(lambda: P.pg.locator(".confirm-card").count() == 1)
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    later(P.pg)
    ok("1.181.0: include: the damping in the included file, printer.cfg untouched", wait_until(lambda: cfg_text("hardware/shaper.cfg") == "[input_shaper]\nshaper_type_x: mzv\nshaper_freq_x: 54.2\ndamping_ratio_x: 0.080\n", 8) and cfg_text("printer.cfg") == "[include hardware/*.cfg]\n[printer]\nkinematics: corexy\n", [cfg_text("hardware/shaper.cfg"), cfg_text("printer.cfg")])
    P.close()

    # during a print nothing is measured or saved
    P = open_page(b, 390, 844, mode="none", shaketune=True, tune_pngs=TUNE_PNGS, console_extra=TUNE_CONSOLE, printing=True)
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="shaketune"]').click()
    wait_until(lambda: card.locator('[data-shaketune-advice="x"]').count() == 1)
    ok("1.181.0: during a print: «Measure» and «Save» are off", card.locator('[data-shaper-measure="x"]').is_disabled() and card.locator("[data-shaketune-save]").is_disabled())
    P.close()

    # Shake&Tune has said nothing yet: said in words, the buttons there
    P = open_page(b, 390, 844, mode="none", shaketune=True)
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="shaketune"]').click()
    ok("1.181.0: no result yet: said in words, «Measure X» there, no «Save»", wait_until(lambda: card.locator("[data-shaketune-empty]").count() == 1 and card.locator('[data-shaper-measure="x"]').count() == 1 and card.locator("[data-shaketune-save]").count() == 0), card.inner_text())
    P.close()

    # 1.182.0: Wobblescope: only when its page is found; its test started from here, its saved results drawn, a choice saved
    WOBBLE_PAGES = [{"id": "wobblescope", "path": "/", "port": 7140}]
    WOBBLE_RESULTS = [{"id": "20261207-101500-inputshaper", "label": "Prova X", "created_at": "2026-12-07T10:15:00Z"}]
    P = open_page(b, 390, 844, mode="none", wobble_results=WOBBLE_RESULTS)
    ok("1.182.0: no Wobblescope page: no switch, nothing asked of it", P.pg.locator(".shaper-card").count() == 1 and P.pg.locator("[data-shaper-tool]").count() == 0 and not state()["wobble_posts"])
    P.close()
    for w, hh in ((390, 844), (1440, 900)):
        P = open_page(b, w, hh, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS)
        pg, card = P.pg, P.pg.locator(".shaper-card")
        ok("1.182.0: %d: the switch shows Klipper and Wobblescope" % w, wait_until(lambda: card.locator("[data-shaper-tool]").count() == 2 and card.locator('[data-shaper-tool="wobblescope"]').count() == 1), card.locator(".shaper-tool").inner_text() if card.locator(".shaper-tool").count() else "")
        card.locator('[data-shaper-tool="wobblescope"]').click()
        advice = card.locator('[data-wobblescope-advice="x"]')
        ok("1.182.0: %d: the saved result is drawn, with its two recommendations and their damping" % w, wait_until(lambda: card.locator(".shaper-chart").count() == 1 and card.locator("[data-wobblescope-choice]").count() == 2 and "MZV a 50,2 Hz" in card.locator('[data-wobblescope-choice="best"]').inner_text() and "ZV a 55,0 Hz" in card.locator('[data-wobblescope-choice="performance"]').inner_text() and "0,070" in advice.inner_text()), advice.inner_text() if advice.count() else card.inner_text())
        ok("1.182.0: %d: the chips are ticked, the mode is a sweep" % w, card.locator("[data-wobblescope-chip]").count() == 2 and all(c.get_attribute("aria-pressed") == "true" for c in card.locator("[data-wobblescope-chip]").all()) and card.locator('[data-wobblescope-mode="sweep"]').get_attribute("aria-pressed") == "true")
        card.locator('[data-shaper-params="x"]').click()
        panel = card.locator('[data-shaper-params-panel="x"]')
        ok("1.182.0: %d: the settings are the four overrides, empty" % w, wait_until(lambda: panel.count() == 1 and panel.locator("[data-shaper-param]").evaluate_all("l => l.map(e => e.dataset.shaperParam)") == ["FREQ_START", "FREQ_END", "HZ_PER_SEC", "ACCEL_PER_HZ"]))
        panel.locator('[data-shaper-param="FREQ_START"]').fill("10")
        panel.locator('[data-shaper-param="FREQ_END"]').fill("abc")
        card.locator('[data-shaper-measure="x"]').click()
        dialog = pg.locator(".confirm-card")
        ok("1.182.0: %d: «Measure X» asks first and says what moves, the chips and the mode" % w, wait_until(lambda: dialog.count() == 1 and "Wobblescope porta la testina" in dialog.inner_text() and "adxl345, adxl345 bed" in dialog.inner_text() and "FREQ_START=10" in dialog.inner_text()), dialog.inner_text() if dialog.count() else "")
        dialog.locator(".oui-btn--primary").click()
        ok("1.182.0: %d: it posts the chips, the axis, the mode and only the valid overrides" % w, wait_until(lambda: state()["wobble_posts"] == [{"chips": ["adxl345", "adxl345 bed"], "kind": "axes", "axes": ["x"], "mode": "sweep", "overrides": {"freq_start": 10}}]), state()["wobble_posts"])
        running = card.locator("[data-wobblescope-running]")
        ok("1.182.0: %d: the card shows the running test and the emergency stop, and refuses another measurement" % w, wait_until(lambda: running.count() == 1 and card.locator("[data-wobblescope-stop]").count() == 1 and card.locator('[data-shaper-measure="y"]').is_disabled() and "misura è in corso" in card.locator("[data-wobblescope-lock]").inner_text()), card.inner_text())
        card.locator('[data-shaper-tool="klipper"]').click()
        ok("1.182.0: %d: Klipper's tool is locked too while it runs" % w, wait_until(lambda: card.locator('[data-shaper-measure="x"]').count() == 1 and card.locator('[data-shaper-measure="x"]').is_disabled()))
        card.locator('[data-shaper-tool="wobblescope"]').click()
        sealed = card.locator("[data-wobblescope-sealed]")
        ok("1.182.0: %d: when the session is sealed it says so and offers «Analyse in Wobblescope»" % w, wait_until(lambda: sealed.count() == 1 and card.locator("[data-wobblescope-running]").count() == 0 and card.locator("[data-wobblescope-analyse]").count() == 1 and card.locator("[data-wobblescope-analyse]").get_attribute("href").endswith(":7140/"), 15), card.inner_text())
        ok("1.182.0: %d: the lock ends with the test" % w, wait_until(lambda: not card.locator('[data-shaper-measure="x"]').is_disabled()))
        ok("1.182.0: %d: no page errors" % w, not [e for e in errs(P) if "404" not in e], errs(P)[:2])
        P.close()

    # a running test stays on a reload, with its emergency stop behind a confirm that says what it does
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS, wobble_run_seconds=600)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    wait_until(lambda: card.locator('[data-shaper-measure="x"]').count() == 1)
    card.locator('[data-shaper-measure="x"]').click()
    wait_until(lambda: pg.locator(".confirm-card").count() == 1)
    pg.locator(".confirm-card .oui-btn--primary").click()
    wait_until(lambda: card.locator("[data-wobblescope-running]").count() == 1)
    pg.reload()
    pg.wait_for_timeout(2600)
    card = pg.locator(".shaper-card")
    ok("1.182.0: after a reload the running test and its stop are still there", wait_until(lambda: card.locator("[data-wobblescope-running]").count() == 1 and card.locator("[data-wobblescope-stop]").count() == 1, 12), card.inner_text())
    card.locator("[data-wobblescope-stop]").click()
    dialog = pg.locator(".confirm-card")
    ok("1.182.0: the emergency stop asks first and says Klipper shuts down", wait_until(lambda: dialog.count() == 1 and "riavvio del firmware" in dialog.inner_text()) and not state()["wobble_stops"], dialog.inner_text() if dialog.count() else "")
    dialog.locator(".oui-btn--danger").click()
    ok("1.182.0: confirmed: the stop goes to that test", wait_until(lambda: state()["wobble_stops"] == ["inputshaper-1"]), state()["wobble_stops"])
    ok("1.182.0: and the card follows the sealed session", wait_until(lambda: card.locator("[data-wobblescope-sealed]").count() == 1 and card.locator("[data-wobblescope-running]").count() == 0, 12), card.inner_text())
    P.close()

    # the lock goes with the test even when another tool is open
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    wait_until(lambda: card.locator('[data-shaper-measure="x"]').count() == 1)
    card.locator('[data-shaper-measure="x"]').click()
    wait_until(lambda: pg.locator(".confirm-card").count() == 1)
    pg.locator(".confirm-card .oui-btn--primary").click()
    wait_until(lambda: card.locator("[data-wobblescope-running]").count() == 1)
    card.locator('[data-shaper-tool="klipper"]').click()
    ok("1.182.0: 390: on Klipper's tool the lock shows while the test runs", wait_until(lambda: card.locator('[data-shaper-measure="x"]').count() == 1 and card.locator('[data-shaper-measure="x"]').is_disabled()))
    ok("1.182.0: 390: the test ends while Klipper's tool is open: the lock goes without switching back", wait_until(lambda: not card.locator('[data-shaper-measure="x"]').is_disabled(), 15), card.inner_text())
    P.close()

    # a start that timed out may have started: locked, no stop to offer, released by the person
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS, wobble_slow_start=True)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    wait_until(lambda: card.locator('[data-shaper-measure="x"]').count() == 1)
    card.locator('[data-shaper-measure="x"]').click()
    wait_until(lambda: pg.locator(".confirm-card").count() == 1)
    pg.locator(".confirm-card .oui-btn--primary").click()
    bar = card.locator("[data-wobblescope-running]")
    ok("1.182.0: a start that timed out locks the card, says it may have started, and has no stop", wait_until(lambda: bar.count() == 1 and "potrebbe essere partito" in bar.inner_text() and card.locator("[data-wobblescope-stop]").count() == 0 and card.locator('[data-shaper-measure="y"]').is_disabled()), card.inner_text())
    card.locator("[data-wobblescope-unlock]").click()
    ok("1.182.0: «It did not start» releases the lock", wait_until(lambda: bar.count() == 0 and not card.locator('[data-shaper-measure="y"]').is_disabled()))
    P.close()

    # saving a choice: type, frequency and damping, the same way as the other tools
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    wait_until(lambda: card.locator("[data-wobblescope-save]").count() == 1)
    card.locator("[data-wobblescope-save]").click()
    dialog = pg.locator(".confirm-card")
    ok("1.182.0: «Save» asks first, with the damping", wait_until(lambda: dialog.count() == 1 and "Salvare MZV a 50,2 Hz per X?" in dialog.inner_text() and "0,070" in dialog.inner_text()), dialog.inner_text() if dialog.count() else "")
    dialog.locator(".oui-btn--primary").click()
    asked = later(pg, "Riavvia")
    ok("1.201.7: Wobblescope asks the same, and «Restart» sends one restart", "SAVE_CONFIG" in asked and wait_until(lambda: len(restarts()) == 1), (asked, restarts()))
    pg.wait_for_timeout(9000)   # the restart's ring, then the page reloads
    card = pg.locator(".shaper-card")
    wait_until(lambda: card.count() == 1, 15)
    card.scroll_into_view_if_needed()
    wait_until(lambda: card.locator("[data-wobblescope-save]").count() == 1, 15)
    ok("1.182.0: saved in a new [input_shaper]: type, frequency and damping together", wait_until(lambda: "[input_shaper]\nshaper_type_x: mzv\nshaper_freq_x: 50.2\ndamping_ratio_x: 0.070" in (cfg_text("printer.cfg") or ""), 8), (cfg_text("printer.cfg") or "")[-200:])
    ok("1.182.0: and applied with the damping", wait_until(lambda: "SET_INPUT_SHAPER SHAPER_TYPE_X=mzv SHAPER_FREQ_X=50.2 DAMPING_RATIO_X=0.070" in gcodes()), gcodes()[-3:])
    card.locator('[data-wobblescope-choice="performance"]').click()
    card.locator("[data-wobblescope-save]").click()
    wait_until(lambda: dialog.count() == 1)
    dialog.locator(".oui-btn--primary").click()
    later(pg)
    ok("... and «Later» after it sends no other restart", len(restarts()) == 1, restarts())
    ok("1.182.0: the performance choice replaces it in the same section", wait_until(lambda: "shaper_type_x: zv\nshaper_freq_x: 55.0\ndamping_ratio_x: 0.070" in (cfg_text("printer.cfg") or "") and (cfg_text("printer.cfg") or "").count("[input_shaper]") == 1, 8), cfg_text("printer.cfg"))
    P.close()

    # Wobblescope down: one line with the reason, the other tools still work
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_down=True)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    ok("1.182.0: down: «Wobblescope non risponde» and its reason, no buttons", wait_until(lambda: card.locator("[data-wobblescope-failed]").count() == 1 and "Wobblescope non risponde: " in card.locator("[data-wobblescope-failed]").inner_text() and "not reachable" in card.locator("[data-wobblescope-failed]").inner_text() and card.locator("[data-shaper-measure]").count() == 0), card.inner_text())
    card.locator('[data-shaper-tool="klipper"]').click()
    ok("1.182.0: down: Klipper's tool still works", wait_until(lambda: card.locator(".shaper-chart").count() == 1 and card.locator('[data-shaper-measure="x"]').count() == 1 and not card.locator('[data-shaper-measure="x"]').is_disabled()))
    P.close()

    # a print, no homing, a guest
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS, printing=True)
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    wait_until(lambda: card.locator("[data-wobblescope-save]").count() == 1)
    ok("1.182.0: during a print: «Measure» and «Save» are off", card.locator('[data-shaper-measure="x"]').is_disabled() and card.locator("[data-wobblescope-save]").is_disabled())
    P.close()
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS, homed="")
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    ok("1.182.0: not homed: «Measure» is off, with the reason", wait_until(lambda: card.locator('[data-shaper-measure="x"]').count() == 1 and card.locator('[data-shaper-measure="x"]').is_disabled() and "homing" in card.locator("[data-wobblescope-lock]").inner_text()), card.locator(".shaper-actions").inner_text())
    P.close()
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS)
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    wait_until(lambda: card.locator("[data-wobblescope-chip]").count() == 2)
    card.locator('[data-wobblescope-chip="adxl345"]').click()
    card.locator('[data-wobblescope-chip="adxl345 bed"]').click()
    ok("1.182.0: no chip ticked: «Measure» is off, with the reason", wait_until(lambda: card.locator('[data-shaper-measure="x"]').is_disabled() and "almeno un chip" in card.locator("[data-wobblescope-lock]").inner_text()), card.locator(".shaper-actions").inner_text())
    card.locator('[data-wobblescope-chip="adxl345 bed"]').click()
    card.locator('[data-shaper-measure="x"]').click()
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.182.0: one chip ticked: only that chip is sent", wait_until(lambda: state()["wobble_posts"] and state()["wobble_posts"][0]["chips"] == ["adxl345 bed"]), state()["wobble_posts"])
    P.close()
    P = open_page(b, 390, 844, mode="none", plugin_pages=WOBBLE_PAGES, wobble_results=WOBBLE_RESULTS, role="guest")
    card = P.pg.locator(".shaper-card")
    card.locator('[data-shaper-tool="wobblescope"]').click()
    ok("1.182.0: a guest sees the result and nothing to press", wait_until(lambda: card.locator(".shaper-chart").count() == 1 and card.locator("[data-wobblescope-choice]").count() == 2) and card.locator("[data-shaper-measure]").count() == 0 and card.locator("[data-wobblescope-save]").count() == 0 and card.locator("[data-wobblescope-chip]").count() == 0)
    P.close()

    # 1.201.7: a print that starts while the file is being written: no question, restart after the print
    P = open_page(b, 390, 844)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    held = []
    pg.route("**/server/files/upload*", lambda route: held.append(route))
    card.locator('[data-shaper-row="zv"] .shaper-row__pick').click()
    card.locator('[data-shaper-save="zv"]').click()
    wait_until(lambda: pg.locator(".confirm-card").count() == 1)
    pg.locator(".confirm-card .oui-btn--primary").click()
    wait_until(lambda: len(held) == 1)
    mock.set(printing=True)
    wait_until(lambda: card.locator('[data-shaper-save="zv"]').get_attribute("title") is not None, 15)
    pg.unroute("**/server/files/upload*")
    held[0].continue_() if held else None
    said = lambda: "Riavvia Klipper dopo la stampa, prima di salvare altro" in pg.locator("body").inner_text()
    ok("1.201.7: during a print the message says to restart after it, before saving anything else", wait_until(said, 8), pg.locator("body").inner_text()[-600:])
    ok("... and no restart is asked", pg.locator(".confirm-card").count() == 0 and not restarts(), restarts())
    P.close()

    # 1.201.7: the page left while the file is being written: nothing can ask, the message says to restart
    P = open_page(b, 390, 844)
    pg, card = P.pg, P.pg.locator(".shaper-card")
    held = []
    pg.route("**/server/files/upload*", lambda route: held.append(route))
    card.locator('[data-shaper-row="zv"] .shaper-row__pick').click()
    card.locator('[data-shaper-save="zv"]').click()
    wait_until(lambda: pg.locator(".confirm-card").count() == 1)
    pg.locator(".confirm-card .oui-btn--primary").click()
    wait_until(lambda: len(held) == 1)
    pg.get_by_role("button", name="Sistema").first.click()
    wait_until(lambda: card.count() == 0)
    pg.unroute("**/server/files/upload*")
    held[0].continue_() if held else None
    said = lambda: "già in uso. Riavvia Klipper prima di salvare altro" in pg.locator("body").inner_text()
    ok("1.201.7: the page left during the write: the message says to restart", wait_until(said, 8), pg.locator("body").inner_text()[-600:])
    P.close()

    # not homed: the measurement homes first
    P = open_page(b, 390, 844, homed="")
    card = P.pg.locator(".shaper-card")
    wait_until(lambda: card.locator('[data-shaper-measure="x"]').count() == 1, 8)
    card.locator('[data-shaper-measure="x"]').click()
    ok("not homed: the dialog says the axes are homed first", wait_until(lambda: "homing" in P.pg.locator(".confirm-card").inner_text()))
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    ok("not homed: G28, then SHAPER_CALIBRATE AXIS=X", wait_until(lambda: "G28\nSHAPER_CALIBRATE AXIS=X" in gcodes() or gcodes()[-2:] == ["G28", "SHAPER_CALIBRATE AXIS=X"]), gcodes()[-3:])
    P.close()

    # no files: said in words, the buttons still there
    mock.reset()
    mock.set(shaper_files=False)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("controllo", 2600)
    card = P.pg.locator(".shaper-card")
    wait_until(lambda: card.count() == 1, 8)
    card.scroll_into_view_if_needed()
    ok("no measurement: said in words, «Measure X» / «Measure Y» there", wait_until(lambda: card.locator("[data-shaper-empty]").count() == 1 and card.locator("[data-shaper-measure]").count() == 2, 8), card.inner_text() if card.count() else "")
    ok("no measurement: no chart, no «Save», no page errors", card.locator(".shaper-chart").count() == 0 and card.locator("[data-shaper-save]").count() == 0 and not errs(P), errs(P)[:2])
    P.close()
    # ---- 1.201.20: Klipper refuses SET_INPUT_SHAPER: the file is written, «in use already» is not said
    P = open_page(b, 390, 844)
    pg = P.pg
    card = pg.locator(".shaper-card")
    pg.route("**/printer/gcode/script*", lambda route: route.fulfill(status=400, json={"error": {"code": 400, "message": "Unknown command"}}) if "SET_INPUT_SHAPER" in (route.request.post_data or "") else route.continue_())
    card.locator('[data-shaper-row="zv"] .shaper-row__pick').click()
    card.locator('[data-shaper-save="zv"]').click()
    dialog = pg.locator(".confirm-card")
    wait_until(lambda: dialog.count() == 1)
    dialog.locator(".oui-btn--primary").click()
    asked = pg.locator(".confirm-card", has_text="Riavviare Klipper ora?")
    ok("1.201.20: refused by Klipper: the question says «saved», not «in use already»", wait_until(lambda: asked.count() == 1) and "salvato in" in asked.inner_text() and "già in uso" not in asked.inner_text(), asked.inner_text() if asked.count() else "")
    P.close()
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
