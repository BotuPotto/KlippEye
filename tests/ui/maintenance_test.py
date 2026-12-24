"""Release 1.73: maintenance reminders. On Files → History: «Add» (what to do, every N printing hours / metres of filament /
days, a note), the progress counted from Moonraker's totals since the last time it was done, «Soon» and «To do», «Done»
starts it again, change and remove; kept in Moonraker's database (every device); a message once a day when one is due.
Usage: maintenance_test.py <html> <outdir> <port>"""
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


def db():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/db").read())["db"]


def items():
    return db().get("klippeye/maintenance") or []


def open_history(P):
    P.goto("files", 2200)
    P.pg.locator('.files-section-switch button', has_text="Cronologia").click()
    P.settle(1200)


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    totals = state_totals = json.loads(urllib.request.urlopen(mock.base + "/server/history/totals").read())["result"]["job_totals"]
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    open_history(P)
    pg = P.pg
    card = pg.locator(".maintenance-card")
    ok("the Maintenance card is on the History page, empty, with a hint", wait_until(lambda: card.count() == 1) and "Ancora nessun promemoria" in card.inner_text(), card.inner_text() if card.count() else "")
    card.locator("[data-maintenance-add]").click()
    dialog = pg.locator(".maintenance-dialog")
    ok("«Aggiungi» opens the dialog", wait_until(lambda: dialog.count() == 1))
    ok("... «Salva» off without a name and an interval", dialog.locator(".maintenance-dialog__save").is_disabled())
    dialog.locator("[data-maintenance-name]").fill("Ingrassa le guide")
    ok("... still off with a name only", dialog.locator(".maintenance-dialog__save").is_disabled())
    dialog.locator('[data-every="hours"]').fill("200")
    dialog.locator('[data-every="days"]').fill("90")
    dialog.locator("textarea").fill("Grasso al litio")
    pg.screenshot(path=out + "/dialog.png")
    dialog.locator(".maintenance-dialog__save").click()
    ok("saved in Moonraker's database, counting from now (today's totals)", wait_until(lambda: len(items()) == 1) and items()[0]["name"] == "Ingrassa le guide" and items()[0]["every"] == {"hours": 200, "metres": 0, "days": 90} and items()[0]["last"]["printTime"] == totals["total_print_time"], items())
    row = card.locator(".maintenance-row").first
    ok("1.201.17: its bar tells how far it is", wait_until(lambda: pg.locator(".maintenance-row__bar").count() >= 1) and not pg.evaluate(BARS_SAID)[1], pg.evaluate(BARS_SAID))
    ok("the row: name, OK, 0 of 200 printing hours · 0 of 90 days, the note", wait_until(lambda: row.count() == 1 and row.get_attribute("data-state") == "ok") and "0 di 200 ore di stampa" in row.inner_text() and "0 di 90 giorni" in row.inner_text() and "Grasso al litio" in row.inner_text(), row.inner_text() if row.count() else "")
    # 185 more printing hours: «Tra poco»; 210: «Da fare»
    t = dict(totals); t["total_print_time"] = totals["total_print_time"] + 185 * 3600
    mock.set(history_totals=t)
    pg.reload(); P.settle(2200)
    pg.locator('.files-section-switch button', has_text="Cronologia").click() if pg.locator(".maintenance-card").count() == 0 else None
    row = pg.locator(".maintenance-row").first
    ok("185 h later: «Tra poco», 185 of 200", wait_until(lambda: row.get_attribute("data-state") == "soon", 8) and "185 di 200 ore di stampa" in row.inner_text(), row.inner_text())
    t["total_print_time"] = totals["total_print_time"] + 210 * 3600
    mock.set(history_totals=t)
    pg.evaluate("() => localStorage.removeItem('klippeye.maintenance.announced')")
    pg.reload(); P.settle(800)
    row = pg.locator(".maintenance-row").first
    ok("... and a message says so (once a day on this device)", wait_until(lambda: "Manutenzione da fare: Ingrassa le guide" in pg.evaluate("() => document.body.innerText"), 8), "")
    ok("210 h later: «Da fare»", wait_until(lambda: row.get_attribute("data-state") == "due", 8), row.inner_text())
    pg.screenshot(path=out + "/card.png", full_page=True)
    row.locator(".maintenance-row__done").click()
    ok("«Fatto»: counts again from the totals of now", wait_until(lambda: items()[0]["last"]["printTime"] == t["total_print_time"]) and wait_until(lambda: row.get_attribute("data-state") == "ok"), items())
    pg.reload(); P.settle(2600)
    ok("... the message is not repeated the same day", "Manutenzione da fare" not in pg.evaluate("() => document.body.innerText"))
    # Moonraker's totals reset: what was counted since is used, never a negative number
    t2 = dict(t); t2["total_print_time"] = 3 * 3600
    mock.set(history_totals=t2)
    pg.reload(); P.settle(2400)
    row = pg.locator(".maintenance-row").first
    ok("totals reset: the counter shows what was printed since (3 h), not a negative", wait_until(lambda: "3 di 200 ore di stampa" in row.inner_text(), 8), row.inner_text())
    # change and remove
    row.locator(".maintenance-row__main").click()
    dialog = pg.locator(".maintenance-dialog")
    ok("a tap on the row opens it to change it", wait_until(lambda: dialog.count() == 1) and dialog.locator("[data-maintenance-name]").input_value() == "Ingrassa le guide" and dialog.locator('[data-every="hours"]').input_value() == "200")
    dialog.locator('[data-every="metres"]').fill("500")
    dialog.locator(".maintenance-dialog__save").click()
    ok("changed: 500 m of filament too, the count kept", wait_until(lambda: items()[0]["every"]["metres"] == 500) and items()[0]["last"]["printTime"] == t["total_print_time"], items())
    ok("... the row says the metres too", wait_until(lambda: "di 500 m di filamento" in row.inner_text()), row.inner_text())
    # 1.201.8: «Remove» that Moonraker refuses says so (before: nothing, and a script error)
    row.locator(".maintenance-row__main").click()
    wait_until(lambda: dialog.count() == 1)
    refused = lambda r: r.fulfill(status=400, body='{"error": {"code": 400, "message": "no (mock)"}}', content_type="application/json") if r.request.method != "GET" else r.continue_()
    pg.route("**/server/database/item*", refused)
    dialog.get_by_role("button", name="Rimuovi").click()
    ok("1.201.8: «Remove» refused: a message, the dialog stays", wait_until(lambda: "Errore: " in pg.evaluate("() => document.body.innerText")) and dialog.count() == 1 and len(items()) == 1, items())
    pg.unroute("**/server/database/item*")
    dialog.get_by_role("button", name="Annulla").click()
    P.errors[:] = [e for e in P.errors if "status of 400" not in e]   # the refusal above is logged by the browser
    # another device sees it
    Q = Page(b, mock, 1440, 900)
    Q.goto("files", 2200)
    Q.pg.locator('.files-section-switch button', has_text="Cronologia").click()
    ok("a computer sees the same reminder (Moonraker's database)", wait_until(lambda: Q.pg.locator(".maintenance-row").count() == 1, 8))
    Q.pg.screenshot(path=out + "/desktop.png")
    Q.close()
    row.locator(".maintenance-row__main").click()
    pg.locator(".maintenance-dialog .oui-btn--danger").click()
    ok("«Rimuovi»: gone", wait_until(lambda: items() == []) and wait_until(lambda: pg.locator(".maintenance-row").count() == 0))
    ok("no horizontal overflow", pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))
    ok("no page errors", not errs(P), errs(P)[:2])
    # 1.183.0: the belts line (Shake&Tune's belt result, «Measure the belts», the suggested reminder)
    mock.reset()
    P2 = Page(b, mock, 390, 844)
    CUR[0] = P2
    open_history(P2)
    ok("1.183.0: without Shake&Tune or Wobblescope there is no belts line", P2.pg.locator(".maintenance-card").count() == 1 and P2.pg.locator("[data-belts]").count() == 0)
    P2.close()
    BELTS = [{"message": m, "time": 1700000100 + i, "type": "response"} for i, m in enumerate(["COMPARE_BELTS_RESPONSES", "    -> Belts estimated similarity: 93.4%", "    -> Mechanical health: Good"])]
    mock.reset()
    mock.set(shaketune=True, tune_pngs={"belts": ["belts_calibration_20261207_101500.png"]}, console_extra=BELTS)
    P2 = Page(b, mock, 390, 844)
    CUR[0] = P2
    open_history(P2)
    pg = P2.pg
    line = pg.locator("[data-belts]")
    ok("1.183.0: the line shows the similarity, the health, the date and the graph", wait_until(lambda: line.count() == 1 and "93,4 % simili" in line.inner_text() and "Good" in line.inner_text()) and line.locator("[data-belts-graph]").count() == 1 and "202" in line.inner_text(), line.inner_text() if line.count() else "")
    pg.screenshot(path=out + "/belts.png", full_page=True)
    line.locator("[data-belts-measure]").click()
    confirm = pg.locator(".confirm-card")
    ok("1.183.0: «Measure the belts» asks first, saying what moves", wait_until(lambda: confirm.count() == 1) and "vibra" in confirm.inner_text() and state()["gcode_log"].count("COMPARE_BELTS_RESPONSES") == 0, confirm.inner_text() if confirm.count() else "")
    confirm.locator(".oui-btn--primary").click()
    ok("1.183.0: ... then COMPARE_BELTS_RESPONSES is sent, with no homing (already homed)", wait_until(lambda: "COMPARE_BELTS_RESPONSES" in state()["gcode_log"][-1:] or any(g.strip().endswith("COMPARE_BELTS_RESPONSES") for g in state()["gcode_log"][-2:])) and not any("G28" in g for g in state()["gcode_log"]), state()["gcode_log"][-3:])
    ok("1.183.0: ... and the result is looked for (the wait is kept); the lock itself is Klipper's state", "ke_shaper_wait" in pg.evaluate("() => Object.keys(localStorage).join()"), line.inner_text())
    line.locator("[data-belts-remind]").click()
    ok("1.183.0: «Aggiungi un promemoria» adds «Check the belts» every 200 printing hours", wait_until(lambda: len(items()) == 1) and items()[0].get("kind") == "belts" and items()[0]["name"] == "Controlla le cinghie" and items()[0]["every"]["hours"] == 200, items())
    ok("1.183.0: ... once: the button is gone and a second tap would do nothing", wait_until(lambda: line.locator("[data-belts-remind]").count() == 0) and len(items()) == 1)
    added = items()[0]["last"]["at"]
    time.sleep(2.2)
    mock.set(console_extra=BELTS + [{"message": m, "time": 1700000200 + i, "type": "response"} for i, m in enumerate(["    -> Belts estimated similarity: 96.1%", "    -> Mechanical health: Excellent"])])
    pg.reload(); P2.settle(1500)
    ok("1.183.0: a newer belt result shows and sets the reminder done", wait_until(lambda: "96,1 % simili" in pg.locator("[data-belts]").inner_text(), 10) and wait_until(lambda: items()[0]["last"]["at"] > added, 10), items())
    ok("1.183.0: ... and the shaper's wait is gone with it", wait_until(lambda: "ke_shaper_wait" not in pg.evaluate("() => localStorage.getItem('ke_shaper_wait') === 'null' ? '' : Object.keys(localStorage).join()"), 10))
    mock.set(db_mode="down")
    pg.reload(); P2.settle(2500)
    ok("1.183.0: reminders not readable: no «Add a reminder» (it would add a duplicate)", wait_until(lambda: "% simili" in pg.locator("[data-belts]").inner_text()) and (P2.settle(1500) or True) and pg.locator("[data-belts-remind]").count() == 0, pg.locator("[data-belts]").inner_text())
    mock.set(db_mode="ok", printing=True)
    pg.reload(); P2.settle(2200)
    ok("1.183.0: during a print «Measure the belts» is off, with the reason", wait_until(lambda: pg.locator("[data-belts-measure]").count() == 1 and pg.locator("[data-belts-measure]").is_disabled()) and "durante una stampa" in pg.locator("[data-belts]").inner_text(), pg.locator("[data-belts]").inner_text())
    mock.set(printing=False, homed="")
    pg.reload(); P2.settle(2200)
    pg.locator("[data-belts-measure]").click()
    wait_until(lambda: pg.locator(".confirm-card").count() == 1)
    ok("1.183.0: not homed: the dialog says so and G28 goes first", "homing" in pg.locator(".confirm-card").inner_text())
    pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.183.0: ... G28 then COMPARE_BELTS_RESPONSES", wait_until(lambda: any("G28" in g and "COMPARE_BELTS_RESPONSES" in g for g in state()["gcode_log"][-3:])), state()["gcode_log"][-3:])
    ok("1.183.0: no horizontal overflow, no page errors", pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth") and not [e for e in errs(P2) if "502" not in e], errs(P2)[:2])
    P2.close()
    mock.reset()
    mock.set(plugin_pages=[{"id": "wobblescope", "path": "/wobblescope/", "port": 80}])
    P2 = Page(b, mock, 390, 844)
    CUR[0] = P2
    open_history(P2)
    link = P2.pg.locator("[data-belts] a")
    ok("1.183.0: with Wobblescope alone the line only links to its page", wait_until(lambda: link.count() == 1) and P2.pg.locator("[data-belts-measure]").count() == 0 and "/wobblescope/" in link.get_attribute("href"), P2.pg.locator(".maintenance-card").inner_text())
    P2.close()
    P.close()
    # 1.201.13: the maintenance window fits a small or sideways phone
    for w, hh in ((320, 568), (844, 390)):
        mock.reset()
        P = Page(b, mock, w, hh, wide_font=True)
        CUR[0] = P
        open_history(P)
        P.pg.locator("[data-maintenance-add]").click()
        wait_until(lambda: P.pg.locator(".maintenance-dialog").count() == 1)
        P.pg.wait_for_timeout(900)
        r = P.pg.locator(".maintenance-dialog").bounding_box()
        ok("1.201.13: %dx%d: the maintenance window stays inside the screen" % (w, hh), r["y"] >= 0 and r["y"] + r["height"] <= hh, r)
        P.pg.locator("[data-maintenance-name]").fill("Prova")
        P.pg.locator('[data-every="hours"]').fill("5")
        save = P.pg.locator(".maintenance-dialog__save")
        save.scroll_into_view_if_needed()
        b_ = save.bounding_box()
        ok("... its button can be scrolled into view", b_["y"] >= 0 and b_["y"] + b_["height"] <= hh, b_)
        save.click()
        ok("... and pressed", wait_until(lambda: P.pg.locator(".maintenance-dialog").count() == 0 and len(items()) == 1))
        P.close()

    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
