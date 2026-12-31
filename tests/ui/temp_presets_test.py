"""Release 1.112: the temperature window has the usual materials (PLA, PETG, ABS, ASA, TPU: the nozzle and the bed with
one tap) and «Off» for the heater it was opened for; 360 px. Against the mock.
Usage: temp_presets_test.py <html> <outdir> <port>"""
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


def gcodes():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/gcode").read())


DB = "/server/database/item"


def saved():
    raw = json.loads(urllib.request.urlopen(mock.base + DB + "?namespace=klippeye&key=settings").read())
    return raw["result"]["value"].get("materials")


def store(materials):
    body = json.dumps({"namespace": "klippeye", "key": "settings", "value": {"materials": materials, "_t": 1000}}).encode()
    urllib.request.urlopen(urllib.request.Request(mock.base + DB, data=body, headers={"content-type": "application/json"}, method="POST")).read()


def materials_page(P):
    P.pg.locator(".header-btn--menu").click()
    P.pg.wait_for_selector(".drawer")
    P.settle(450)
    P.pg.click('.set-entry[data-page="materials"]')
    P.settle(900)


def window(P):
    P.pg.wait_for_selector(".heater-tile", timeout=15000)
    P.pg.locator(".heater-tile").first.click()
    P.settle(500)


def tap(P, name):
    """One tap on a material: the scripts it sent."""
    before = len(gcodes())
    window(P)
    P.pg.locator('[data-temp-preset="%s"]' % name).click()
    P.settle(700)
    return gcodes()[before:]


def write_gcode(P, index, text):
    P.pg.locator('[data-material-gcode="%d"]' % index).click()
    P.pg.wait_for_selector(".screen--editor .cm-content")
    P.settle(500)
    P.pg.locator(".screen--editor .cm-content").fill(text)
    P.pg.locator(".editor-save").first.click()
    P.settle(1200)


def field(P, index, key, text):
    box = P.pg.locator('[data-material="%d"] [data-material-field="%s"]' % (index, key))
    box.fill(text)
    box.press("Enter")
    P.settle(1500)   # more than SETTINGS_SAVE_DELAY_MS: the checks read the database


FAN = "SET_FAN_SPEED FAN=Aux_Fan SPEED=0.5"
FOUR = "M104 T0 S250\nM140 S100\nSET_HEATER_TEMPERATURE HEATER=chamber TARGET=55\n" + FAN


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    P = Page(b, mock, 360, 780)
    P.goto("home", 1600)
    P.pg.locator(".heater-tile--hotend, .heater-tile").first.click()
    P.settle(500)
    chips = P.pg.locator("[data-temp-preset]")
    ok("the window has the materials and «Spegni»", [chips.nth(i).get_attribute("data-temp-preset") for i in range(chips.count())] == ["PLA", "PETG", "ABS", "ASA", "TPU", "off"]
       and "210° / 60°" in P.pg.locator('[data-temp-preset="PLA"]').inner_text() and "Spegni" in P.pg.locator('[data-temp-preset="off"]').inner_text())
    wide = P.pg.evaluate("() => { const c = document.querySelector('.modal-card'); return c.scrollWidth - c.clientWidth; }")
    ok("... they fit at 360 px", wide <= 0, wide)
    P.shot_vp(os.path.join(out, "temp_presets.png"), 780)
    P.pg.locator('[data-temp-preset="PETG"]').click()
    P.settle(600)
    sent = gcodes()
    ok("PETG: the nozzle at 240 and the bed at 80 together, the window closed",
       any("M104 T0 S240" in g and "M140 S80" in g for g in sent) and P.pg.locator(".modal-card").count() == 0, sent[-3:])
    tiles = P.pg.locator(".heater-tile")
    tiles.nth(tiles.count() - 1).click()
    P.settle(500)
    P.pg.locator('[data-temp-preset="off"]').click()
    P.settle(600)
    ok("«Spegni» from the bed's window: the bed only, to 0", "M140 S0" in gcodes()[-1] and "M104" not in gcodes()[-1], gcodes()[-2:])
    P.close()

    # ---- 1.212.0: a material has a chamber temperature and a G-code of its own
    old = [{"name": n, "hotend": h, "bed": bd} for n, h, bd in (("PLA", 210, 60), ("PETG", 240, 80), ("ABS", 250, 100), ("ASA", 255, 100), ("TPU", 225, 50))]
    mock.reset()
    mock.set(chamber="chamber")
    store(old)
    P = Page(b, mock, 390, 844)
    P.goto("home", 1600)
    materials_page(P)
    ok("1.212.0: a list saved without the two fields loads with the defaults and every row", P.pg.locator("[data-material]").count() == 5
       and P.pg.locator('[data-material="2"] [data-material-field="chamber"]').input_value() == "0"
       and P.pg.locator('[data-material-gcode="2"]').get_attribute("aria-label") == "Scrivi il G-code · ABS")
    ok("... «Back to the defaults» is not shown on an untouched list", P.pg.locator("[data-material-reset]").count() == 0)
    sent = len(gcodes())
    field(P, 2, "chamber", "55")
    write_gcode(P, 2, "  " + FAN + "\n\n")
    ok("... the chamber and the G-code (trimmed) are saved", saved()[2] == {"name": "ABS", "hotend": 250, "bed": 100, "chamber": 55, "gcode": FAN}, saved()[2])
    ok("... the button says there is a G-code", P.pg.locator('[data-material-gcode="2"]').get_attribute("aria-label") == "Modifica il G-code · ABS" and "oui-btn--accent-soft" in P.pg.locator('[data-material-gcode="2"]').get_attribute("class"))
    field(P, 2, "bed", "95")
    field(P, 2, "bed", "100")
    ok("... editing the bed keeps the chamber and the G-code", saved()[2]["gcode"] == FAN and saved()[2]["chamber"] == 55, saved()[2])
    field(P, 1, "chamber", "500")
    ok("... 500 in the chamber becomes 120", saved()[1]["chamber"] == 120, saved()[1])
    write_gcode(P, 1, "G4 P1\n" + "X" * 2000)
    ok("... a G-code over 2000 characters is refused, not cut", saved()[1]["gcode"] == "" and P.pg.locator(".screen--editor").count() == 1 and "2000" in P.pg.locator(".screen--editor").inner_text(), saved()[1]["gcode"][-20:])
    P.pg.locator(".editor-close").click()
    P.settle(500)
    if P.pg.locator(".screen--editor").count():   # the unsaved text is asked about
        P.pg.locator(".confirm-card button", has_text="Chiudi").click()
        P.settle(500)
    ok("... nothing was sent while the materials were edited", len(gcodes()) == sent, gcodes()[sent:])
    P.close()

    P = Page(b, mock, 360, 780)
    P.goto("home", 1600)
    window(P)
    chip = P.pg.locator('[data-temp-preset="ABS"]').inner_text()
    pla = P.pg.locator('[data-temp-preset="PLA"]').inner_text()
    ok("... the chip says the chamber and «G-code»", "Camera di stampa 55°" in chip and "G-code" in chip and "Camera" not in pla and "G-code" not in pla, (chip, pla))
    P.pg.locator(".dialog-close").click()
    P.settle(400)
    got = tap(P, "ABS")
    ok("... ABS: one script, nozzle, bed, chamber, then the G-code", got == [FOUR], got)
    got = tap(P, "PLA")
    ok("... PLA with 0 switches the chamber off", got == ["M104 T0 S210\nM140 S60\nSET_HEATER_TEMPERATURE HEATER=chamber TARGET=0"], got)
    mock.set(spoolman_on=True, spool_id=2)
    P.goto("home", 1600)
    got = tap(P, "spool")
    ok("... the spool in use sends nozzle and bed only", got == ["M104 T0 S235\nM140 S75"], got)
    P.close()

    # no chamber heater (a sensor and a temperature_fan are not one): no field, three lines
    mock.set(chamber="", spoolman_on=False, extra_temps=False)
    P = Page(b, mock, 390, 844)
    P.goto("home", 1600)
    got = tap(P, "ABS")
    ok("... without a chamber heater: three lines", got == ["M104 T0 S250\nM140 S100\n" + FAN], got)
    window(P)
    ok("... and no chamber on the chip", "Camera" not in P.pg.locator('[data-temp-preset="ABS"]').inner_text())
    P.pg.locator(".dialog-close").click()
    P.settle(400)
    materials_page(P)
    ok("... nor a field on the page, which keeps the value", P.pg.locator('[data-material-field="chamber"]').count() == 0 and P.pg.locator("[data-material-gcode]").count() == 5)
    field(P, 2, "hotend", "251")
    ok("... a row saved there keeps the chamber", saved()[2]["chamber"] == 55 and saved()[2]["gcode"] == FAN, saved()[2])
    P.close()

    mock.set(chamber="Heated Chamber")
    P = Page(b, mock, 390, 844)
    P.goto("home", 1600)
    got = tap(P, "ABS")
    ok("... «heater_generic Heated Chamber»: Klipper's word, in its case", got and "SET_HEATER_TEMPERATURE HEATER=Chamber TARGET=55" in got[0], got)
    P.close()

    # the list changes on another device while the editor is open, and two rows share the edited one's name
    mock.reset()
    twins = [{"name": "PLA", "hotend": 210, "bed": 60}, {"name": "New", "hotend": 250, "bed": 100}, {"name": "New", "hotend": 260, "bed": 100}]
    store(twins)
    P = Page(b, mock, 390, 844)
    P.goto("home", 1600)
    materials_page(P)
    P.pg.locator('[data-material-gcode="2"]').click()
    P.pg.wait_for_selector(".screen--editor .cm-content")
    P.settle(500)
    P.pg.locator(".screen--editor .cm-content").fill("G4 P9")
    body = json.dumps({"namespace": "klippeye", "key": "settings", "value": {"materials": twins[1:], "_t": int(time.time() * 1000) + 60000}}).encode()
    urllib.request.urlopen(urllib.request.Request(mock.base + DB, data=body, headers={"content-type": "application/json"}, method="POST")).read()
    P.pg.evaluate("() => window.dispatchEvent(new Event('online'))")   # as coming back to the page: the settings are asked again
    P.settle(1500)
    before = saved()
    P.pg.locator(".editor-save").first.click()
    P.settle(1500)
    shown = " ".join(P.pg.locator(".screen--editor").all_inner_texts())   # empty: it saved and closed
    ok("... the edited row moved and its name is not the only one: said, and nothing changes",
       "non è più nella lista" in shown and saved() == before and not any(m.get("gcode") for m in saved()), (saved(), shown[:200]))
    P.close()

    # 320 px, every language, with the widest font: the page and the chips
    mock.set(chamber="chamber")
    store([dict(one, name="Mmmmmmmmmmmmmmmm", hotend=255, bed=100, chamber=120, gcode=FAN) for one in old])
    bad = {}
    for locale in ("en-US", "it-IT", "de-DE", "fr-FR", "es-ES", "pt-PT", "nl-NL", "pl-PL", "cs-CZ", "ru-RU", "uk-UA", "tr-TR", "ja-JP", "zh-CN"):
        P = Page(b, mock, 320, 640, locale=locale, wide_font=True)
        P.goto("home", 1600)
        window(P)
        P.idle()
        found = P.pg.evaluate(STICKS, ".modal-card")
        P.shot_vp(os.path.join(out, "chips_320_%s.png" % locale), 640)
        P.pg.locator(".dialog-close").click()
        P.settle(400)
        materials_page(P)
        P.idle()
        found += [one for one in P.pg.evaluate(STICKS, ".drawer__body") if "material-row__name" not in one]
        P.shot_vp(os.path.join(out, "page_320_%s.png" % locale), 640)
        if found or P.errors:
            bad[locale] = (found[:4], P.errors[:2])
        P.close()
    ok("... the page and the chips fit at 320 px in every language", not bad, bad)
    b.close()

print("%d FAIL" % len(FAILS))
sys.exit(1 if FAILS else 0)
