"""Release 1.76: the devices connected to the Raspberry on the System page (Moonraker's /machine/peripherals/*): serial
ports with the address for printer.cfg (a tap copies it), USB devices, cameras, CAN (none here: says so).
Usage: peripherals_test.py <html> <outdir> <port>"""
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


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    for w, hh in ((390, 844), (1440, 900)):
        P = Page(b, mock, w, hh)
        CUR[0] = P
        P.goto("sistema", 2600)
        pg = P.pg
        card = pg.locator(".peripherals-list").first
        ok("%d: the serial board with its by-id address" % w, wait_until(lambda: card.count() == 1 and "Klipper stm32h723xx" in card.inner_text() and "/dev/serial/by-id/usb-Klipper_stm32h723xx" in card.inner_text(), 8), card.inner_text() if card.count() else "")
        if w == 390:
            pg.context.grant_permissions(["clipboard-read", "clipboard-write"])
            card.locator(".peripheral-row__copy").first.click()
            ok("a tap copies the address and says so", wait_until(lambda: "Indirizzo copiato" in pg.evaluate("() => document.body.innerText")))
            pg.screenshot(path=out + "/phone.png", full_page=True)
        pg.locator('[data-peripherals="usb"]').first.click()
        ok("%d: USB: the board and the webcam, with vendor:product" % w, wait_until(lambda: "Logitech Webcam C270" in card.inner_text() and "046d:0825" in card.inner_text()))
        pg.locator('[data-peripherals="video"]').first.click()
        ok("%d: cameras: C270 HD WEBCAM, /dev/video0" % w, wait_until(lambda: "C270 HD WEBCAM" in card.inner_text() and "/dev/video0" in card.inner_text()))
        pg.locator('[data-peripherals="can"]').first.click()
        ok("%d: CAN: no network here, said in words" % w, wait_until(lambda: "Nessuna rete CAN" in pg.locator(".peripherals-note").first.inner_text()))
        ok("%d: no horizontal overflow, no page errors" % w, pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth") and not [e for e in errs(P) if "404" not in e], errs(P)[:2])
        P.close()
    # 1.201.7: a pin and a sensor with a space in the name, switched from the Devices card
    mock.reset()
    ctx = Page(b, mock, 1440, 900)
    CUR[0] = ctx
    pg = ctx.pg

    def more(route):
        answer = route.fetch()
        data = answer.json()
        data["result"]["objects"] += ["output_pin Case light", "filament_switch_sensor Left runout"]
        route.fulfill(response=answer, json=data)
    pg.route("**/printer/objects/list*", more)
    ctx.goto("home", 2600)
    sent = lambda: json.loads(urllib.request.urlopen(mock.base + "/__mock/gcode").read())
    wait_until(lambda: pg.locator('[data-pin="Case light"]').count() == 1, 8)
    pg.locator('[data-pin="Case light"] [role="switch"]').click()
    pg.locator('[data-sensor="Left runout"] [role="switch"]').click()
    ok("1.201.7: a pin and a sensor with a space are called by the word Klipper knows", wait_until(lambda: "SET_PIN PIN=Case VALUE=1" in sent() and "SET_FILAMENT_SENSOR SENSOR=runout ENABLE=0" in sent()), sent()[-4:])
    ctx.close()

    post = lambda: json.loads(urllib.request.urlopen(mock.base + "/__mock/gcode").read())
    # 1.201.21: any [fan_generic] can be changed; heater_fan and controller_fan cannot
    mock.reset()
    mock.set(more_fans=True)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    pg = P.pg
    P.goto("home", 2600)
    fans = lambda sel: pg.locator(".fan-list " + sel + " .fan-name").all_inner_texts()
    wait_until(lambda: "Chamber fan" in fans(""), 8)
    ok("1.201.21: a fan_generic of any name has its slider, the fans Klipper drives do not",
       "Chamber fan" in fans(".fan-card") and "Board fan" not in fans(".fan-card") and "Board fan" in fans(".fan-row--readout") and len(fans(".fan-row--readout")) == 5, (fans(".fan-card"), fans(".fan-row--readout")))
    ok("... «compartment» is not «part»: the fan keeps its name", "Electronics compartment fan" in fans(".fan-card") and sum("pezzo" in n or "Part" in n for n in fans("")) == 1, fans(""))
    ok("... a fan that cools the hotend stays read only whatever its name", "Exhaust" in fans(".fan-card") and not any("eatbreak" in n or "old end" in n for n in fans(".fan-card")) and sum("hotend" in n.lower() for n in fans(".fan-row--readout")) == 3, (fans(".fan-card"), fans(".fan-row--readout")))
    pg.locator(".fan-lock").click()
    pg.locator(".fan-card", has_text="Chamber fan").locator('[role="slider"]').press("End")
    ok("... and its slider drives it by Klipper's word", wait_until(lambda: "SET_FAN_SPEED FAN=fan SPEED=1" in post()), post()[-3:])
    P.close()

    # 1.201.21: the travel is Klipper's own (a delta has no [stepper_x])
    mock.reset()
    mock.set(axis=[[-100, -100, -2, 0], [100, 100, 297, 0]])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    pg = P.pg
    P.goto("home", 2600)
    for value, sent in (("-50", "G1 X-50 F"), ("200", "G1 X100 F")):
        pg.locator(".axis-tile", has_text="X").first.click()
        pg.locator(".modal-card input").fill(value)
        pg.locator(".modal-card input").press("Enter")
        ok("1.201.21: delta: X to %s sends %s" % (value, sent[:-2]), wait_until(lambda: any(sent in g for g in post())), post()[-2:])
        pg.wait_for_timeout(500)
    P.close()

    # 1.201.21: a file with several materials
    mock.reset()
    mock.set(spoolman_on=True, file_meta={"Benchy_0.2mm_PLA.gcode": {"filament_type": json.dumps(["PLA", "PETG", "PLA"]), "filament_name": json.dumps(["Generic PLA", "Generic PETG", "Generic PLA"])}}, printing=False)
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    pg = P.pg
    P.goto("files", 2600)
    body = lambda: pg.locator("body").inner_text()
    wait_until(lambda: pg.locator(".desk-file, .file-card").count() > 0, 8)
    ok("1.201.21: the file's chips name each material once", wait_until(lambda: "PLA, PETG" in body()) and '["PLA"' not in body(), body()[:600])
    pg.locator(".desk-file, .file-card", has_text="Benchy").first.click()
    pg.locator(".desk-detail").get_by_role("button", name="Dettagli").click()
    details = pg.locator(".file-details")
    ok("1.201.21: the file's details too", wait_until(lambda: "PLA, PETG · Generic PLA, Generic PETG" in details.inner_text()) and '["' not in details.inner_text(), details.all_inner_texts())
    pg.keyboard.press("Escape")
    wait_until(lambda: details.count() == 0)
    pg.locator(".desk-detail__actions").locator("xpath=..").get_by_role("button", name="Stampa").first.click()
    spool = pg.locator("[data-print-spool]")
    wait_until(lambda: spool.count() == 1, 8)
    pg.wait_for_timeout(800)
    ok("1.201.21: the spool in use is one of the materials: no warning", spool.count() == 1 and pg.locator(".print-spool__warn", has_text="PETG").count() == 0, spool.all_inner_texts())
    P.close()

    # 1.201.21: what printer.cfg lacks, on its own (nothing else lights the dot)
    mock.reset()
    mock.set(missing_requirements=["pause_resume"])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    pg = P.pg
    P.goto("sistema", 2600)
    rows = lambda: pg.locator("[data-host-warning]").all_inner_texts()
    wait_until(lambda: len(rows()) == 1, 8)
    ok("1.201.21: without [pause_resume] the System page says Pause and Cancel do not work", pg.locator('[data-host-warning="missing-pause_resume"]').count() == 1 and "[pause_resume]" in "".join(rows()), rows())
    ok("... with the dot on the tab", pg.locator("[data-announcement-dot]").count() > 0)
    P.close()

    # ... and Moonraker's line breaks
    mock.reset()
    mock.set(moonraker_warnings=["GCode path does not match.<br/><br/>Received: <b>x</b>"])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    pg = P.pg
    P.goto("sistema", 2600)
    wait_until(lambda: len(rows()) == 1, 8)
    ok("1.201.21: a Moonraker warning shows its line breaks, not «<br/>»", any("match.\n\nReceived: <b>x</b>" in r for r in rows()) and "<br" not in "".join(rows()), rows())
    P.close()

    # 1.201.21: after a restart Moonraker fills the list a moment after «ready»
    mock.reset()
    mock.set(missing_requirements=["pause_resume"], webhooks="shutdown")
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    pg = P.pg
    P.goto("sistema", 2600)
    wait_until(lambda: pg.locator(".klipper-state").count() == 1, 8)
    mock.set(webhooks="ready", info_late=1)
    ok("1.201.21: Klipper back: the row and the dot appear without a reload, though the list was late",
       wait_until(lambda: pg.locator('[data-host-warning="missing-pause_resume"]').count() == 1 and pg.locator("[data-announcement-dot]").count() > 0, 14), rows())
    P.close()
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
