"""1.160.0 (rule R3): file uploads answer the drag before the drop, show honest progress (percent, time left, speed) in one row and one bar
per file, keep a failed file with its reason and a «Retry» that sends that file only, and clear their rows after everything arrived.
The print files card (Files page) and the config files card both use it. Against the mock (slow and failing uploads).
Usage: upload_test.py <html> <outdir> <port>"""
import os
import re
import sys
import time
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


def wait_until(fn, timeout=8.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


PNG = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs_camera.jpg"), "rb").read()
FILE = lambda name, size, mime="text/plain": {"name": name, "mimeType": mime, "buffer": b"G1 X1\n" * (size // 6)}


def fresh(b, page, w):
    mock.reset()
    P = Page(b, mock, w, 844 if w < 1000 else 800)
    P.goto(page, 1500)
    return P


def rows(P):
    return P.pg.locator(".upl-row")


def row(P, name):
    return P.pg.locator(f".upl-row[data-upload='{name}']")


def detail(P, name):
    return row(P, name).locator("[data-detail]").inner_text()


def drag(P, selector, event, name="drag.gcode", size=2048):
    P.pg.evaluate(
        """([sel, ev, name, size]) => {
          const dt = new DataTransfer(); dt.items.add(new File(['x'.repeat(size)], name));
          document.querySelector(sel).dispatchEvent(new DragEvent(ev, { bubbles: true, cancelable: true, dataTransfer: dt }));
        }""",
        [selector, event, name, size],
    )


def drop_files(P, selector, files):
    P.pg.evaluate(
        """([sel, files]) => {
          const dt = new DataTransfer();
          for (const f of files) dt.items.add(new File(['x'.repeat(f[1])], f[0]));
          document.querySelector(sel).dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt }));
        }""",
        [selector, files],
    )


with sync_playwright() as p:
    b = p.chromium.launch()
    for w in (390, 1280):
        tag = f"[{w}] "
        # ---- the print files card: the answer to a drag, then a slow upload
        P = fresh(b, "files", w)
        card = ".upl-host:has([data-files-upload])"
        drag(P, card, "dragover")
        P.pg.wait_for_timeout(500)
        answer = P.pg.locator(f"{card} [data-upload-answer]")
        text = answer.inner_text() if answer.count() else ""
        ok(tag + "dragging over answers before the drop", "Rilascia per caricare" in text and "drag.gcode" in text and "2,0 KB" in text, text)
        P.pg.screenshot(path=f"{out}/drag_{w}.png", animations="disabled")
        drag(P, card, "dragleave")
        ok(tag + "the answer goes when the drag leaves", P.pg.locator("[data-upload-answer]").count() == 0)

        mock.set(upload_delay=0.08)
        P.pg.locator("input[type=file]").first.set_input_files([FILE("big.gcode", 5 * 1024 * 1024)])
        seen = {"pct": False, "left": False, "speed": False}

        def look():
            t = detail(P, "big.gcode")
            seen["pct"] = seen["pct"] or bool(re.search(r"\b\d+%", t))
            seen["left"] = seen["left"] or "ancora" in t
            seen["speed"] = seen["speed"] or bool(re.search(r"MB/s|KB/s", t))
            if seen["left"] and seen["speed"] and not os.path.exists(f"{out}/progress_{w}.png"):
                P.pg.screenshot(path=f"{out}/progress_{w}.png", animations="disabled")
            return all(seen.values())

        ok(tag + "1.201.17: its bar tells how far it is", wait_until(lambda: P.pg.evaluate(BARS_SAID)[0] >= 1) and not P.pg.evaluate(BARS_SAID)[1], P.pg.evaluate(BARS_SAID))
        ok(tag + "a slow upload shows percent, time left and speed", wait_until(look, 12, 0.2), (seen, detail(P, "big.gcode") if row(P, "big.gcode").count() else ""))
        ok(tag + "the bar is a real progress bar", row(P, "big.gcode").locator("[role=progressbar]").count() == 1 or row(P, "big.gcode").get_attribute("data-state") == "done")
        ok(tag + "it ends as «GCODE · size»", wait_until(lambda: "GCODE" in detail(P, "big.gcode") and "MB" in detail(P, "big.gcode"), 15), detail(P, "big.gcode"))
        ok(tag + "the print file went to the gcodes root", any(g.startswith("UPLOAD_GCODES:") and g.endswith("big.gcode") for g in mock.gcode()), mock.gcode()[-3:])
        ok(tag + "the rows clear themselves after the success", wait_until(lambda: rows(P).count() == 0, 9), rows(P).count())
        mock.set(upload_delay=0)

        # ---- three files, one fails: the others are done, Retry sends that one only
        mock.set(upload_fail={"bad.gcode": 1})
        P.pg.locator("input[type=file]").first.set_input_files([FILE("one.gcode", 3000), FILE("bad.gcode", 3000), {"name": "pic.png", "mimeType": "image/jpeg", "buffer": PNG}])
        ok(tag + "three files have three rows", wait_until(lambda: rows(P).count() == 3, 4), rows(P).count())
        ok(tag + "one failure leaves the others done", wait_until(lambda: row(P, "bad.gcode").get_attribute("data-state") == "failed" and row(P, "one.gcode").get_attribute("data-state") == "done" and row(P, "pic.png").get_attribute("data-state") == "done", 6),
           [r.get_attribute("data-state") for r in rows(P).all()])
        ok(tag + "the failed row says why", "Not enough free space" in detail(P, "bad.gcode"), detail(P, "bad.gcode"))
        ok(tag + "the failed row has Retry", row(P, "bad.gcode").locator("[data-upload-retry]").count() == 1)
        ok(tag + "a picture shows its thumbnail when it arrived", row(P, "pic.png").locator("img.upl-row__thumb").count() == 1)
        ok(tag + "a failed row keeps all rows on screen", rows(P).count() == 3)
        P.pg.wait_for_timeout(4800)
        ok(tag + "rows stay while one failed", rows(P).count() == 3, rows(P).count())
        P.pg.screenshot(path=f"{out}/three_failed_{w}.png", animations="disabled")
        before = [g for g in mock.gcode() if g.startswith("UPLOAD_GCODES:")]
        row(P, "bad.gcode").locator("[data-upload-retry]").click()
        ok(tag + "Retry succeeds", wait_until(lambda: row(P, "bad.gcode").get_attribute("data-state") == "done", 6), detail(P, "bad.gcode"))
        after = [g for g in mock.gcode() if g.startswith("UPLOAD_GCODES:")]
        ok(tag + "Retry sent that file only", len(after) == len(before) + 1 and after[-1].endswith("bad.gcode"), (before, after))
        ok(tag + "all arrived: the rows clear", wait_until(lambda: rows(P).count() == 0, 9), rows(P).count())

        # ---- more than two files: at most two at a time, all arrive
        mock.set(upload_delay=0.05)
        P.pg.locator("input[type=file]").first.set_input_files([FILE(f"q{i}.gcode", 2 * 1024 * 1024) for i in range(4)])
        P.pg.wait_for_timeout(250)
        busy = P.pg.locator(".upl-row[data-state=sending]").count()
        ok(tag + "one or two at a time", 1 <= busy <= 2 and P.pg.locator(".upl-row[data-state=queued]").count() >= 1, busy)
        ok(tag + "every file arrives", wait_until(lambda: P.pg.locator(".upl-row[data-state=done]").count() == 4, 20), [r.get_attribute("data-state") for r in rows(P).all()])
        ok(tag + "the server got all four", sum(1 for g in mock.gcode() if g.startswith("UPLOAD_GCODES:") and "/q" in g) == 4)
        mock.set(upload_delay=0)
        wait_until(lambda: rows(P).count() == 0, 9)
        P.close()

        # ---- the config files card: drag from the computer
        P = fresh(b, "config", w)
        card = ".cfg-card"
        drag(P, card, "dragover", "x.cfg", 1500)
        P.pg.wait_for_timeout(400)
        text = P.pg.locator("[data-upload-answer]").inner_text() if P.pg.locator("[data-upload-answer]").count() else ""
        ok(tag + "config card answers the drag", "Rilascia per caricare" in text and "x.cfg" in text, text)
        drag(P, card, "dragleave", "x.cfg", 1500)
        mock.set(upload_fail={"two.cfg": 1})
        drop_files(P, card, [["one.cfg", 400], ["two.cfg", 400], ["three.cfg", 400]])
        ok(tag + "config: three rows, the failure does not block", wait_until(lambda: rows(P).count() == 3 and row(P, "two.cfg").get_attribute("data-state") == "failed" and row(P, "one.cfg").get_attribute("data-state") == "done" and row(P, "three.cfg").get_attribute("data-state") == "done", 6),
           [r.get_attribute("data-state") for r in rows(P).all()])
        row(P, "two.cfg").locator("[data-upload-retry]").click()
        ok(tag + "config: Retry succeeds", wait_until(lambda: row(P, "two.cfg").count() == 0 or row(P, "two.cfg").get_attribute("data-state") == "done", 6))
        ok(tag + "config: the folder lists the new files", wait_until(lambda: {"one.cfg", "two.cfg", "three.cfg"} <= set(P.pg.locator(".cfg-row__name").all_inner_texts()), 6), P.pg.locator(".cfg-row__name").all_inner_texts())
        P.close()
    # ---- 1.201.14: a reload waits for the upload (here the pull to refresh; Klipper coming back goes the same way)
    P = fresh(b, "files", 390)
    PULL = """() => new Promise((done) => { const el = document.querySelector('.files-sort'); const r = el.getBoundingClientRect();
      const mk = (type, y) => { const t = new Touch({ identifier: 1, target: el, clientX: r.left + 150, clientY: y });
        return new TouchEvent(type, { bubbles: true, cancelable: true, touches: type === 'touchend' ? [] : [t], changedTouches: [t] }); };
      el.dispatchEvent(mk('touchstart', r.top + 10));
      [40, 90, 150, 230, 300].forEach((dy, i) => setTimeout(() => el.dispatchEvent(mk('touchmove', r.top + 10 + dy)), 30 * (i + 1)));
      setTimeout(() => { el.dispatchEvent(mk('touchend', r.top + 310)); done(); }, 250); })"""
    mock.set(upload_delay=0.4)
    P.pg.evaluate("() => { window.__marker = 1; }")
    P.pg.locator("input[type=file]").first.set_input_files([FILE("slow.gcode", 3 * 1024 * 1024)])
    wait_until(lambda: row(P, "slow.gcode").count() == 1)
    P.pg.evaluate(PULL)
    P.pg.wait_for_timeout(1500)
    ok("1.201.14: no reload while a file is uploading", P.pg.evaluate("() => window.__marker === 1") and row(P, "slow.gcode").get_attribute("data-state") == "sending")
    said = P.pg.locator(".toast").all_inner_texts()
    ok("1.201.14: ... and it says why: a file is still being sent", any("Pagina non ricaricata: un file è ancora in invio." in t for t in said), said)
    mock.set(upload_delay=0)
    wait_until(lambda: row(P, "slow.gcode").count() == 0, 30)
    P.pg.evaluate(PULL)
    ok("... and after it the page reloads again", wait_until(lambda: P.pg.evaluate("() => !window.__marker"), 8))
    P.close()
    b.close()

print("\nFAILED: %d" % len(FAILS) if FAILS else "\nALL PASS")
sys.exit(1 if FAILS else 0)
