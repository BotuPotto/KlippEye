"""Release 1.188.2 (UI audit, findings 4 and 5): numbers shown as text use the language's decimal separator
and every duration is written by the one formatDuration ("21 min", not "21:00"). Italian, against the mock.
Usage: numbers_test.py <html> <outdir> <port>"""
import os
import re
import sys
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit
atexit.register(mock.stop)
FAILS = []
DOT = re.compile(r"\d\.\d")


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def text(P, selector="body"):
    return re.sub(r"\S+\.gcode", "", P.pg.locator(selector).first.inner_text())  # a file name keeps its dots


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    mock.set(printing=True, z_offset=0.125)
    P = Page(b, mock, 390, 844)
    P.goto("home", 2600)
    home = text(P)
    ok("1.188.2: the print card writes 21 min, not 21:00", "Tempo\n21 min" in home, home[:400])  # not «no 21:00»: at nine in the evening the chart's clock says it
    ok("1.188.2: the heaters have no decimal point in Italian", re.search(r"\d,\d\s*°", home) is not None and not DOT.search(home), DOT.findall(home))
    P.goto("control", 2000)
    control = text(P)
    ok("1.188.2: the Z-offset reads 0,125", "0,125" in control, control[:300])
    ok("1.188.2: the Control page has no decimal point", not DOT.search(control), DOT.findall(control))
    P.goto("files", 2000)
    files = text(P)
    ok("1.188.2: the files page has no decimal point", not DOT.search(files), DOT.findall(files))
    ok("1.188.2: no page error", not P.errors, P.errors[:3])
    P.close()

    # 1.201.15: the words in the person's language
    def long_press(P, name):
        card = P.pg.locator(".file-card", has_text=name).first
        card.scroll_into_view_if_needed()
        box = card.bounding_box()
        P.pg.mouse.move(box["x"] + 40, box["y"] + 40)
        P.pg.mouse.down()
        P.pg.wait_for_selector(".sheet-overlay--actions")   # held until the menu is there: a slow page can see a timed release before its own 500 ms timer
        P.pg.mouse.up()
        P.pg.wait_for_timeout(500)

    mock.reset()
    mock.set(queue_on=True, queue_state="paused", queue_automatic=True, queue=[{"filename": "Vase_mode.gcode", "job_id": "1", "time_added": 0}])
    P = Page(b, mock, 390, 844)
    P.goto("files", 2200)
    long_press(P, "Benchy")
    P.pg.locator(".file-action", has_text="Aggiungi alla coda").click()
    P.until("() => (document.querySelector('.queue-add') || {}).textContent?.includes('attesa')")
    ok("1.201.15: one job waiting is written in the singular", "dopo quella già in attesa" in P.pg.locator(".queue-add").inner_text(), P.pg.locator(".queue-add").inner_text())
    P.close()

    mock.reset()
    mock.set(printing=True, ai_levels=True)
    P = Page(b, mock, 390, 844, locale="de-DE", wide_font=True)
    P.goto("home", 2600)
    ok("... the print card says Schicht", "Schicht" in text(P) and "Layer" not in text(P), text(P)[:600])
    head = P.pg.locator(".temp-row--head").first.text_content()
    ok("... the heaters' table says Leistung", "Leistung" in head, head)
    mock.set(printing=False)   # the endstops are not asked during a print
    P.goto("controllo", 2000)
    ends = P.pg.locator(".endstops-card").first
    ends.locator("button", has_text="Aktualisieren").click()
    ok("... an endstop that is not pressed says Offen", P.until("() => (document.querySelector('.endstops-body') || {}).textContent?.includes('Offen')"), ends.inner_text())
    P.goto("sistema", 2000)
    P.pg.locator(".logs-toolbar__main").click()
    P.until("() => document.querySelector('.ai-report')")
    report = P.pg.locator(".ai-report").inner_text()
    ok("... the log report's chips and counts are there, in German", P.pg.locator(".ai-sum__stats .oui-badge").all_inner_texts() == ["2 Fehler", "1 Warnung", "1 Hinweis"], P.pg.locator(".ai-sum__stats").all_inner_texts())
    badges = P.pg.locator(".ai-list .ai-sev")
    ok("... each point has its level as a coloured word", [t.lower() for t in badges.all_inner_texts()] == ["fehler", "warnung", "info", "fehler"] and "*" not in report and "ERROR" not in report and "WARNING" not in report, (badges.all_inner_texts(), report))
    P.close()

    mock.reset()
    mock.set(ai_key_ok=False)
    P = Page(b, mock, 390, 844, locale="de-DE")
    P.goto("sistema", 2000)
    P.pg.locator(".logs-toolbar__main").click()
    ok("... «API key not set» opens the key's instructions in German", P.until("() => document.querySelector('[data-logs-key]') && document.querySelector('[data-logs-settings]')"), P.pg.locator(".logs-result").inner_text())
    P.close()

    mock.reset()
    P = Page(b, mock, 390, 844, locale="en-US")
    P.goto("sistema", 2000)
    row = P.pg.locator(".log-row").first.inner_text()
    ok("... a log of 5 October starts with 10 in US English", re.search(r"\b10/05\b", row) is not None, row)
    P.pg.click('button[aria-label="Settings"]')
    P.pg.wait_for_selector(".drawer")
    P.settle(450)
    P.pg.click('.set-entry[data-page="network"]')
    P.settle(900)
    guide = P.pg.locator("[data-zerotier-guide]").text_content()
    ok("... the network guide names «Member Devices» and «Authorize»", "Member Devices" in guide and "Authorize" in guide and "central.zerotier.com" in guide, guide[:900])
    P.goto("home", 1500)
    P.pg.click('button[aria-label="Settings"]')
    P.pg.wait_for_selector(".drawer")
    P.settle(450)
    P.pg.click('.set-entry[data-page="homeauto"]')
    P.settle(900)
    P.pg.locator('[data-help^="homeauto"]').first.click()
    P.pg.wait_for_selector(".help-sheet")
    help_text = P.pg.locator(".help-sheet").text_content()
    ok("... the help says in a sentence that commands work only when switched on", "work only when «Commands from home automation» is switched on" in help_text, help_text[:900])
    ok("1.201.15: no page error", not P.errors, P.errors[:3])
    b.close()

print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
