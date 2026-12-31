"""Release 1.44.0 (roadmap 6d part 3): Moonraker's print queue. "Add to the queue" in a file's menu (with copies) and on
the computer's file panel; the Queue card on the Files page: order, move up / down / to the front, remove, empty, start and
pause; nothing of it without [job_queue]. Against the mock.
Usage: queue_test.py <html> <outdir> <port>"""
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
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def wait_until(fn, timeout=6.0, step=0.15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    return bool(fn())


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())


def queued():
    return [j["filename"] for j in state()["queue"]]


def rows(P):
    return [t.split("\n") for t in P.pg.locator(".queue-row").all_inner_texts()]


def names(P):
    return [r.locator(".queue-row__name").inner_text() for r in P.pg.locator(".queue-row").all()]


def long_press(P, text):
    card = P.pg.locator(".file-card", has_text=text).first
    card.scroll_into_view_if_needed()
    P.pg.wait_for_timeout(300)
    box = card.bounding_box()
    P.pg.mouse.move(box["x"] + 40, box["y"] + 40)
    P.pg.mouse.down()
    P.pg.wait_for_selector(".sheet-overlay--actions")   # held until the menu is there: a slow page can see a timed release before its own 500 ms timer
    P.pg.mouse.up()
    P.pg.wait_for_timeout(500)


def errs(P):
    return [e for e in P.errors if "pageerror" in e or "console.error" in e]


B, C, V = "Benchy_0.2mm_PLA.gcode", "Calibration_cube_long_filename_for_wrapping_test.gcode", "Vase_mode.gcode"

with sync_playwright() as p:
    b = p.chromium.launch()

    # without [job_queue]
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    long_press(P, "Benchy")
    ok("without [job_queue]: no 'Aggiungi alla coda' and no Queue card", P.pg.locator(".file-action", has_text="Aggiungi alla coda").count() == 0 and P.pg.locator(".queue-card").count() == 0)
    P.close()

    mock.reset()
    mock.set(queue_on=True, queue_state="paused", queue_automatic=True)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    pg = P.pg
    ok("an empty queue: no card", pg.locator(".queue-card").count() == 0)
    long_press(P, "Benchy")
    pg.locator(".file-action", has_text="Aggiungi alla coda").click()
    dialog = pg.locator(".queue-add")
    ok("'Aggiungi alla coda' asks how many copies, and says the queue is paused", wait_until(lambda: dialog.count() == 1) and "in pausa" in dialog.inner_text(), dialog.inner_text() if dialog.count() else "")
    dialog.get_by_role("button", name="Una in più").click()
    dialog.get_by_role("button", name="Una in più").click()
    ok("... 3 copies", dialog.locator("input").input_value() == "3")
    dialog.locator(".queue-add__confirm").click()
    ok("three Benchy in Moonraker's queue", wait_until(lambda: queued() == [B, B, B]), queued())
    ok("the Queue card appears with them", wait_until(lambda: len(names(P)) == 3))
    long_press(P, "Vase")
    pg.locator(".file-action", has_text="Aggiungi alla coda").click()
    ok("the next one says it goes after the 3 waiting", wait_until(lambda: "dopo le 3" in pg.locator(".queue-add").inner_text()))
    pg.locator(".queue-add__confirm").click()
    ok("the vase at the end", wait_until(lambda: queued() == [B, B, B, V]) and wait_until(lambda: names(P)[-1] == V), queued())
    ok("its estimated time and the total", wait_until(lambda: "circa" in pg.locator(".queue-state").inner_text()) and "2 h 01 min" in pg.locator(".queue-row").first.inner_text(), pg.locator(".queue-card").inner_text())
    pg.screenshot(path=out + "/queue.png", full_page=True)
    pg.locator(".queue-row").nth(3).get_by_role("button", name="Su").click()
    ok("Su: the vase one up (the queue set again in the new order)", wait_until(lambda: queued() == [B, B, V, B]), queued())
    pg.locator(".queue-row").nth(2).get_by_role("button", name="Prima").click()
    ok("'Stampala per prima': to the front", wait_until(lambda: queued() == [V, B, B, B]) and "JUMP" in state()["queue_log"], queued())
    ok("the first has no Su", wait_until(lambda: names(P)[0] == V) and pg.locator(".queue-row").first.get_by_role("button", name="Su").is_disabled())
    pg.locator(".queue-row").nth(1).get_by_role("button", name="Rimuovi dalla coda").click()
    ok("a job removed", wait_until(lambda: queued() == [V, B, B]), queued())
    pg.locator(".queue-start").click()
    ok("'Avvia la coda'", wait_until(lambda: "START" in state()["queue_log"]) and wait_until(lambda: pg.locator(".queue-pause").count() == 1))
    pg.locator(".queue-pause").click()
    ok("'Metti in pausa la coda'", wait_until(lambda: "PAUSE" in state()["queue_log"]) and wait_until(lambda: pg.locator(".queue-start").count() == 1))
    pg.locator(".queue-clear").click()
    pg.locator(".confirm-card").get_by_role("button", name="Svuota").click()
    ok("'Svuota' empties it, and the card goes", wait_until(lambda: queued() == []) and wait_until(lambda: pg.locator(".queue-card").count() == 0))
    ok("no horizontal overflow", pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))
    ok("no page errors", not errs(P), errs(P)[:2])
    P.close()

    # a free printer and a running queue: it says the first one starts at once
    mock.reset()
    mock.set(queue_on=True, queue_state="ready", queue_automatic=True)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    long_press(P, "Benchy")
    P.pg.locator(".file-action", has_text="Aggiungi alla coda").click()
    ok("free printer, running queue: it warns the print starts at once ('Aggiungi e stampa')", wait_until(lambda: "parte subito" in P.pg.locator(".queue-add").inner_text()) and P.pg.locator(".queue-add__confirm").inner_text() == "Aggiungi e stampa")
    P.pg.locator(".queue-add").get_by_role("button", name="Annulla").click()
    P.close()

    # computer
    mock.reset()
    mock.set(queue_on=True, queue_state="paused", queue_automatic=True, queue=[{"filename": C, "job_id": "0000000001", "time_added": time.time() - 600}])
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    P.goto("files", 2400)
    ok("desktop: the Queue card over the files", wait_until(lambda: names(P) == [C]), P.pg.locator(".queue-card").inner_text() if P.pg.locator(".queue-card").count() else "")
    P.pg.locator(".desk-detail__queue").click()
    P.pg.locator(".queue-add__confirm").click()
    ok("desktop: 'Coda' on the file panel adds the shown file", wait_until(lambda: queued() == [C, B]), queued())
    P.pg.screenshot(path=out + "/desktop.png")
    ok("desktop: no page errors", not errs(P), errs(P)[:2])
    P.close()
    # ---- 1.201.8: automatic_transition off (Moonraker's default): each job waits for the person, nothing starts by itself
    job = lambda uid, name: {"filename": name, "job_id": "%010d" % uid, "time_added": time.time() - 600}
    mock.reset()
    mock.set(queue_on=True, printing=True, queue=[job(1, B), job(2, V)])
    P = Page(b, mock, 320, 700, wide_font=True)
    CUR[0] = P
    P.goto("files", 2400)
    start = P.pg.locator(".queue-start")
    card = P.pg.locator(".queue-card")
    ok("1.201.8: off: no «Running», no «Paused», the jobs wait for the person", wait_until(lambda: "Ogni lavoro ti aspetta" in card.inner_text()) and "esecuzione" not in card.inner_text() and P.pg.locator(".queue-pause").count() == 0, card.inner_text())
    ok("... «Print the next one» waits while a job prints", start.inner_text().strip() == "Stampa il prossimo" and wait_until(start.is_disabled) and start.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), start.inner_text())
    mock.set(printing=False)
    ok("... and can be tapped when the printer is idle", wait_until(lambda: not start.is_disabled(), 12))
    start.click()
    ok("... it starts one job", wait_until(lambda: queued() == [V]) and state()["queue_log"].count("START") == 1, (queued(), state()["queue_log"]))
    mock.set(printing=False)
    long_press(P, "Benchy")
    P.pg.locator(".file-action", has_text="Aggiungi alla coda").click()
    dialog = P.pg.locator(".queue-add")
    ok("... adding: no «Add and print»", wait_until(lambda: "Stampa il prossimo" in dialog.inner_text()) and dialog.locator(".queue-add__confirm").inner_text() == "Aggiungi", dialog.inner_text())
    P.close()

    mock.reset()
    mock.set(queue_on=True, queue=[job(1, B)])
    P = Page(b, mock, 320, 700, wide_font=True)
    CUR[0] = P
    P.goto("home", 3000)
    home = P.pg.locator("[data-home-queue-start]")
    ok("... Home at 320 px: «Print the next one», inside the card", wait_until(lambda: home.get_attribute("aria-label") == "Stampa il prossimo") and P.pg.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth") and home.evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
    P.pg.locator("[data-home-queue]").screenshot(path=out + "/home320.png")
    P.close()

    # ---- 1.201.11: no websocket, no outage seen (port 8085): the setting changes, the person leaves the page and comes back
    for w, h in ((390, 844), (1440, 900)):
        mock.reset()
        mock.set(queue_on=True, queue=[job(1, B)])
        P = Page(b, mock, w, h)
        CUR[0] = P
        P.goto("files", 2400)
        card = P.pg.locator(".queue-card")
        wait_until(lambda: "Ogni lavoro ti aspetta" in card.inner_text())
        P.take_reqs()
        P.pg.wait_for_timeout(9000)
        ok("1.201.11: %d px: the queue's setting is not read again while the page stays" % w, not any(r["u"].startswith("/server/config") for r in P.take_reqs()))
        mock.set(queue_automatic=True)
        P.pg.locator('[data-tab="config"]').click()
        P.pg.wait_for_timeout(600)
        P.pg.locator('[data-tab="files"]').click()
        ok("... another page and back: the card follows", wait_until(lambda: "Ogni lavoro ti aspetta" not in card.inner_text() and card.count() == 1), card.inner_text() if card.count() else "no card")
        P.close()

    # ---- 1.201.20: the first question about the queue's setting fails late, after a newer one was answered
    mock.reset()
    mock.set(queue_on=True, queue=[job(1, B)])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    held = []
    P.pg.route("**/server/config", lambda route: held.append(route) if not held else (held.append(None), route.continue_())[1])
    P.goto("files", 2400)
    P.pg.locator('[data-tab="config"]').click()
    P.pg.wait_for_timeout(600)
    P.pg.locator('[data-tab="files"]').click()
    card = P.pg.locator(".queue-card")
    wait_until(lambda: "Ogni lavoro ti aspetta" in card.inner_text())
    held[0].abort()
    P.pg.wait_for_timeout(9500)   # past one poll of the queue
    ok("1.201.20: a late failure does not forget the newer answer", "Ogni lavoro ti aspetta" in card.inner_text() and len(held) == 2, (len(held), card.inner_text()))
    P.close()

    # ---- 1.201.11: Moonraker restarts with automatic_transition switched on, the page stays open
    mock.reset()
    mock.set(queue_on=True, queue=[job(1, B)])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    sockets = []
    P.pg.route_web_socket("**/websocket", lambda ws: sockets.append(ws))
    P.goto("files", 2400)
    card = P.pg.locator(".queue-card")
    wait_until(lambda: "Ogni lavoro ti aspetta" in card.inner_text())
    mock.set(moonraker_down=True, queue_automatic=True)
    sockets[-1].close()
    P.pg.wait_for_timeout(1200)
    mock.set(moonraker_down=False)
    ok("1.201.11: after a restart of Moonraker the open page reads the queue's setting again", wait_until(lambda: "Ogni lavoro ti aspetta" not in card.inner_text(), 20), card.inner_text())
    P.close()

    # ---- 1.201.8: «Down» while another row is leaving moves the row that was tapped
    mock.reset()
    mock.set(queue_on=True, queue_automatic=True, queue_state="paused", queue=[job(1, B), job(2, V), job(3, C)])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2400)
    wait_until(lambda: len(names(P)) == 3)
    P.pg.evaluate("""() => new Promise((done) => {
        const rows = () => [...document.querySelectorAll('.queue-row')];
        rows()[0].querySelector('[aria-label="Rimuovi dalla coda"]').click();
        const tap = () => document.querySelector('.queue-row.is-leaving') ? (rows()[1].querySelector('[aria-label="Giù"]').click(), done()) : requestAnimationFrame(tap);
        tap();
    })""")
    ok("1.201.8: «Down» while a row above leaves moves the row that was tapped", wait_until(lambda: queued() == [C, V]), queued())
    P.close()

    # 1.79: «Rileggi il file» in the file's menu: Moonraker reads its metadata again
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    long_press(P, "Benchy")
    P.pg.locator(".file-action", has_text="Rileggi il file").click()
    ok("1.79: «Rileggi il file» asks Moonraker to read it again, and says so", wait_until(lambda: state()["metascan_log"] == [B]) and wait_until(lambda: "Riletto" in P.pg.evaluate("() => document.body.innerText")), state().get("metascan_log"))
    P.close()
    # ---- 1.201.22: with automatic_transition the dialog says what Moonraker does
    mock.reset()
    mock.set(queue_on=True, queue_state="paused", queue_automatic=True, printing=True)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    long_press(P, "Benchy")
    P.pg.locator(".file-action", has_text="Aggiungi alla coda").click()
    dialog = P.pg.locator(".queue-add")
    ok("1.201.22: during a print, an empty «paused» queue: the add makes it ready, so it prints when the printer is free", wait_until(lambda: "quando la stampante è libera" in dialog.inner_text()) and "in pausa" not in dialog.inner_text(), dialog.inner_text())
    P.close()
    mock.reset()
    mock.set(queue_on=True, queue_state="ready", queue_automatic=True)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    long_press(P, "Benchy")
    P.pg.locator(".file-action", has_text="Aggiungi alla coda").click()
    wait_until(lambda: "parte subito" in P.pg.locator(".queue-add").inner_text())
    P.pg.locator(".queue-add__confirm").click()
    ok("... «Add and print» on a free printer: the first copy starts", wait_until(lambda: "START" in state()["queue_log"] and queued() == []), (state()["queue_log"], queued()))
    P.close()

    # ---- 1.201.22: «Up» and «Down» set the list again from what Moonraker has now, not from a copy seconds old
    job = lambda uid, name: {"filename": name, "job_id": "%010d" % uid, "time_added": time.time() - 600}
    mock.reset()
    mock.set(queue_on=True, queue_state="ready", queue_automatic=True, printing=True, queue=[job(1, B), job(2, C), job(3, V)])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    wait_until(lambda: names(P) == [B, C, V])
    mock.set(queue=[job(2, C), job(3, V)])   # Moonraker has started the first
    P.pg.locator(".queue-row").nth(2).get_by_role("button", name="Su").click()
    ok("1.201.22: a job Moonraker has started since does not come back with «Up»", wait_until(lambda: queued() == [V, C]), queued())
    wait_until(lambda: names(P) == [V, C])
    mock.set(queue=[job(3, V)])
    posts = len(state()["queue_log"])
    P.pg.locator(".queue-row").nth(1).get_by_role("button", name="Su").click()
    ok("... a job no longer there: nothing is sent", wait_until(lambda: names(P) == [V]) and len(state()["queue_log"]) == posts and queued() == [V], (state()["queue_log"], queued()))
    P.close()

    # ---- 1.201.22: a file Moonraker has not read yet is asked again at the queue's next reading
    mock.reset()
    mock.set(queue_on=True, queue_state="paused", queue_automatic=True, queue=[job(1, V)], unscanned=[V])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    wait_until(lambda: names(P) == [V])
    meta = P.pg.locator(".queue-row__meta")
    ok("1.201.22: a file not read yet shows «--»", meta.inner_text() == "--", meta.inner_text())
    mock.set(unscanned=[])
    ok("... its time comes at a later reading, and the total", wait_until(lambda: meta.inner_text() != "--" and "circa" in P.pg.locator(".queue-state").inner_text(), 25), meta.inner_text())
    asked = []
    P.pg.on("request", lambda r: "/server/files/metadata" in r.url and "Vase" in r.url and asked.append(r.url))
    P.pg.wait_for_timeout(9000)
    ok("... and once it has its answer it is not asked again", not asked, asked)
    P.close()

    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
