"""1.169.0: «Calibrate PID» in the temperature window of a heater.
Usage: pid_test.py <html> <outdir> <port>"""
import sys, os, time, json, urllib.request
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:500]) if (extra != "" and not cond) else ""), flush=True)

def wait_until(fn, pg, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn(): return True
        except Exception:
            pass
        pg.wait_for_timeout(100)
    return False

def open_heater(P, index):
    P.pg.locator(".heater-tile").nth(index).click()
    P.pg.wait_for_selector(".modal-card", timeout=3000); P.pg.wait_for_timeout(500)

def fresh(b, **state):
    mock.reset(); mock.set(**state)
    P = Page(b, mock, 390, 844); P.goto("home", 2000)
    return P

def pid_log():
    return [g for g in mock.gcode() if "PID_CALIBRATE" in g or "TURN_OFF_HEATERS" in g or g == "SAVE_CONFIG"]

with sync_playwright() as p:
    b = p.chromium.launch()

    # the item is in the menu of a PID heater, and only there
    P = fresh(b); pg = P.pg
    open_heater(P, 0)
    ok("1.169.0: the hotend's window has «Calibrate PID» when control is pid", pg.locator("[data-pid-open]").count() == 1)
    P.close()
    for control in ("watermark", "mpc"):
        P = fresh(b, heater_control={"extruder": control, "heater_bed": "pid"}); pg = P.pg
        open_heater(P, 0)
        ok("1.169.0: no item for a heater with control %s" % control, pg.locator("[data-pid-open]").count() == 0)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
        open_heater(P, 1)
        ok("1.169.0: the bed (pid) still has it", pg.locator("[data-pid-open]").count() == 1)
        P.close()
    P = fresh(b, heater_control={}); pg = P.pg
    open_heater(P, 0)
    ok("1.169.0: a printer that does not say its control: the item is hidden", pg.locator("[data-pid-open]").count() == 0)
    P.close()
    P = fresh(b, caps_down=True); pg = P.pg
    open_heater(P, 0)
    ok("1.169.0: Klipper's settings unreadable: the item is hidden, no error", pg.locator("[data-pid-open]").count() == 0 and pg.locator(".oui-tile--danger").count() == 0)
    P.close()
    P = fresh(b, role="guest"); pg = P.pg
    open_heater(P, 0)
    ok("1.169.0: a guest has no item", pg.locator("[data-pid-open]").count() == 0)
    P.close()

    # while printing: disabled, with the reason
    P = fresh(b, printing=True); pg = P.pg
    pg.locator("[data-slot=heaters] .oui-card__fold").click(); P.settle(900)   # the heaters are folded while a job prints
    open_heater(P, 0)
    item = pg.locator("[data-pid-open]")
    ok("1.169.0: during a print the item is disabled and says why", item.count() == 1 and item.is_disabled() and pg.locator("[data-pid-reason]").count() == 1, pg.locator(".modal-card").inner_text())
    P.close()

    # the whole run on the hotend
    P = fresh(b, pid_delay=2.0); pg = P.pg
    open_heater(P, 0)
    pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    ok("1.169.0: the target starts at the first material's temperature (210)", pg.input_value("[data-pid-target]") == "210", pg.input_value("[data-pid-target]"))
    ok("1.201.17: ... the box is named by its caption", pg.evaluate("() => document.querySelector('[data-pid-target]').labels.length === 1"))
    ok("1.169.0: the hotend's dialog tells to set the part fan first", pg.locator("[data-pid-fan]").count() == 1)
    ok("1.169.0: opening the dialog sent nothing", pid_log() == [], pid_log())
    pg.click("[data-pid-start]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400)
    ok("1.169.0: Start asks first, nothing sent yet", pid_log() == [], pid_log())
    pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.169.0: confirmed: PID_CALIBRATE HEATER=extruder TARGET=210 is sent", wait_until(lambda: "PID_CALIBRATE HEATER=extruder TARGET=210" in pid_log(), pg), pid_log())
    ok("1.169.0: while it runs the dialog shows the live temperature", pg.locator("[data-pid-live]").count() == 1 and "215" in pg.locator("[data-pid-live]").inner_text(), pg.locator("[data-pid-dialog]").inner_text())
    # 10 s: the 2 s of the run plus one safety read of the console (3 s), as this websocket sends no lines
    ok("1.169.0: the result shows the three values", wait_until(lambda: pg.locator("[data-pid-result]").count() == 1 and all(v in pg.locator("[data-pid-result]").inner_text() for v in ("22.865", "1.292", "101.178")), pg, 10), pg.locator("[data-pid-dialog]").inner_text())
    pg.screenshot(path=out + "/result.png")
    pg.click("[data-pid-save]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400)
    ok("1.169.0: «Save to config» asks the restart question, SAVE_CONFIG not sent yet", "SAVE_CONFIG" not in pid_log() and "SAVE_CONFIG" in pg.locator(".confirm-card").inner_text(), pid_log())
    pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.169.0: confirmed: SAVE_CONFIG is sent", wait_until(lambda: "SAVE_CONFIG" in pid_log(), pg), pid_log())
    P.close()

    # the bed: its own target, no fan note
    P = fresh(b); pg = P.pg
    open_heater(P, 1)
    pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    ok("1.169.0: the bed starts at the first material's bed temperature (60), no fan note", pg.input_value("[data-pid-target]") == "60" and pg.locator("[data-pid-fan]").count() == 0)
    pg.click("[data-pid-start]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400); pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.169.0: PID_CALIBRATE HEATER=heater_bed TARGET=60", wait_until(lambda: "PID_CALIBRATE HEATER=heater_bed TARGET=60" in pid_log(), pg), pid_log())
    P.close()

    # 1.201.20: a target with decimals is sent and shown as typed
    P = fresh(b, pid_delay=2.0); pg = P.pg
    open_heater(P, 1)
    pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    ok("1.201.20: the PID target's keypad on a phone has the decimal key", pg.get_attribute("[data-pid-target]", "inputmode") == "decimal")
    pg.fill("[data-pid-target]", "60.5")
    pg.click("[data-pid-start]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400)
    asked = pg.locator(".confirm-card").inner_text()
    pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.201.20: PID at 60.5: the question says «60,5», the command TARGET=60.5", "60,5°C" in asked and wait_until(lambda: "PID_CALIBRATE HEATER=heater_bed TARGET=60.5" in pid_log(), pg), (asked, pid_log()))
    ok("1.208.3: the question begins with a capital letter", "Piatto si scalderà" in asked, asked)
    ok("... and the live line says it too", wait_until(lambda: "60,5°" in pg.locator("[data-pid-live]").inner_text(), pg), pg.locator("[data-pid-dialog]").inner_text())
    P.close()

    # Klipper refuses: its words, no values
    P = fresh(b, pid_error="Heater extruder not heating at expected rate"); pg = P.pg
    open_heater(P, 0)
    pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    pg.click("[data-pid-start]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400); pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.169.0: an error of Klipper is shown, with no result", wait_until(lambda: pg.locator("[data-pid-error]").count() == 1, pg) and "not heating" in pg.locator("[data-pid-error]").inner_text() and pg.locator("[data-pid-result]").count() == 0)
    P.close()

    # Stop asks, then turns the heaters off; the back button closes the dialog and leaves the run alone
    P = fresh(b, pid_delay=3.0); pg = P.pg
    open_heater(P, 0)
    pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    pg.click("[data-pid-start]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400); pg.locator(".confirm-card .oui-btn--primary").click()
    pg.wait_for_selector("[data-pid-stop]"); pg.wait_for_timeout(400)
    pg.click("[data-pid-stop]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400)
    def stops(): return [a for a in json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read()).get("actions", []) if a[0] == "printer/emergency_stop"]
    ok("1.169.0: Stop asks first, nothing stopped yet", stops() == [], stops())
    pg.locator(".confirm-card .oui-btn--danger").click()
    ok("1.169.0: confirmed: the emergency stop request is sent, not a G-code", wait_until(lambda: len(stops()) >= 1, pg) and "TURN_OFF_HEATERS" not in pid_log(), (stops(), pid_log()))
    pg.wait_for_timeout(3500)   # the mock's PID_CALIBRATE ends by itself: its console line must not land in the next test
    ok("1.169.0: stopped: the window is gone and the late result does not bring it back", pg.locator("[data-pid-dialog]").count() == 0)
    P.close()

    P = fresh(b, pid_delay=6.0); pg = P.pg
    open_heater(P, 0)
    pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    pg.click("[data-pid-start]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400); pg.locator(".confirm-card .oui-btn--primary").click()
    pg.wait_for_selector("[data-pid-stop]"); pg.wait_for_timeout(700)
    answer = pg.evaluate("() => window.klippeyeBack()")
    ok("1.169.0: back closes the dialog and does not stop the calibration", answer is True and wait_until(lambda: pg.locator("[data-pid-dialog]").count() == 0, pg) and "TURN_OFF_HEATERS" not in pid_log() and not stops(), pid_log())
    open_heater(P, 0); pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    ok("1.169.0: «Calibrate PID» during a run shows the run (live, Stop), not a new Start", pg.locator("[data-pid-live]").count() == 1 and pg.locator("[data-pid-start]").count() == 0 and len([g for g in pid_log() if g.startswith("PID_CALIBRATE")]) == 1, pg.locator("[data-pid-dialog]").inner_text())
    ok("1.169.0: the result comes back by itself when it arrives", wait_until(lambda: pg.locator("[data-pid-result]").count() == 1, pg, 10.0))
    P.close()

    # a print starts while the dialog waits for «Start»: it closes, nothing is sent
    P = fresh(b); pg = P.pg
    open_heater(P, 0)
    pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    mock.set(printing=True)
    ok("1.169.0: a print starts while the dialog is open: it closes by itself", wait_until(lambda: pg.locator("[data-pid-dialog]").count() == 0, pg, 8.0))
    ok("1.169.0: and nothing was sent", pid_log() == [], pid_log())
    P.close()

    # 1.201.16: the three numbers of the result stand apart from their names
    P = fresh(b, pid_delay=1.0); pg = P.pg
    open_heater(P, 0)
    pg.click("[data-pid-open]"); pg.wait_for_selector("[data-pid-dialog]"); pg.wait_for_timeout(500)
    pg.click("[data-pid-start]"); pg.wait_for_selector(".confirm-card"); pg.wait_for_timeout(400); pg.locator(".confirm-card .oui-btn--primary").click()
    pg.wait_for_selector("[data-pid-result]", timeout=10000); pg.wait_for_timeout(500)
    gaps = pg.evaluate("() => [...document.querySelectorAll('[data-pid-result] .oui-list__row')].map((r) => r.lastElementChild.getBoundingClientRect().left - r.firstElementChild.getBoundingClientRect().right)")
    ok("1.201.16: PID result: in the three rows the number stands 8 px or more from its name", len(gaps) == 3 and min(gaps) >= 8, gaps)
    P.close()

    # a phone and a computer both fit
    for width in (320, 1280):
        P = Page(b, mock, width, 800); mock.reset(); P.goto("home", 2000)
        P.pg.locator(".heater-tile").first.click(); P.pg.wait_for_selector(".modal-card"); P.pg.wait_for_timeout(400)
        P.pg.click("[data-pid-open]"); P.pg.wait_for_selector("[data-pid-dialog]"); P.pg.wait_for_timeout(500)
        ov = P.pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ok("1.169.0: [%d] no horizontal overflow" % width, ov <= 0, ov)
        P.pg.screenshot(path=f"{out}/ask_{width}.png")
        P.close()
    b.close()

print("%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
