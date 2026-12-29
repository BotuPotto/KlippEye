"""1.134: Home follows the moment of the print, cards move instead of jumping, dialogs grow from the tap, the camera
goes into a small window. Usage: home_moments_test.py <html> <outdir> <port>"""
import sys, os
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []


def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:400]) if (extra != "" and not cond) else ""))


def start(b, **st):
    mock.reset()
    if st: mock.set(**st)
    P = Page(b, mock, 390, 844)
    P.goto("home", 2600)
    return P


SLOTS = "() => [...document.querySelectorAll('[data-slot]')].map(e => e.dataset.slot)"

with sync_playwright() as p:
    b = p.chromium.launch()

    P = start(b)
    idle = P.pg.evaluate(SLOTS)
    ok("1.134: idle Home keeps the spool and the movement", "spool" in idle and "movement" in idle and "camera" in idle, idle)
    # 1.134.1: the camera's WebRTC page, from the dashboard's address, shows its picture without the player's controls
    player = P.pg.evaluate("() => { const f = document.querySelector('.camera-frame iframe'); const v = f && f.contentDocument && f.contentDocument.querySelector('video'); return f ? { src: f.getAttribute('src'), controls: v ? v.controls : null, muted: v ? v.muted : null } : null; }")
    ok("1.134.1: the camera's WebRTC page has no player controls", player and player["src"].endswith("/webcam/webrtc") and player["controls"] is False and player["muted"] is True, player)
    # 1.134.1: a card folds and opens with a height motion, its content shown while it folds
    card = P.pg.locator("[data-slot=temps] .oui-card").first
    full = card.bounding_box()["height"]
    card.locator(".oui-card__fold").click()
    P.pg.wait_for_timeout(60)
    mid = P.pg.evaluate("() => { const c = document.querySelector('[data-slot=temps] .oui-card'); return { folding: c.classList.contains('is-folding'), anims: c.getAnimations().length, h: c.offsetHeight }; }")
    P.settle(700)
    folded = card.bounding_box()["height"]
    ok("1.134.1: folding a card moves its height, content still shown meanwhile", mid["folding"] and mid["anims"] == 1 and folded < full / 2, (mid, full, folded))
    card.locator(".oui-card__fold").click(); P.settle(900)
    ok("... it opens back to its height", abs(card.bounding_box()["height"] - full) < 2 and "is-folding" not in (card.get_attribute("class") or ""), (full, card.bounding_box()["height"]))
    # the side menu arrives with the spring
    P.pg.locator(".header-btn--menu").click()
    P.pg.wait_for_selector(".drawer")
    ok("... the side menu comes in with the spring", "linear(" in P.pg.evaluate("() => getComputedStyle(document.querySelector('.drawer')).animationTimingFunction"))
    P.close()

    P = start(b, printing=True)
    printing = P.pg.evaluate(SLOTS)
    ok("... printing: the spool steps aside, print card first", "spool" not in printing and printing[:2] == ["print", "camera"], printing)
    # a dialog grows out of the tile that was tapped
    P.pg.locator("[data-slot=heaters] .oui-card__fold").click(); P.settle(900)  # 1.163.0: the heaters are folded while a job prints
    tile = P.pg.locator("[data-slot=heaters] .heater-tiles > *").first
    tile.click()
    P.pg.wait_for_selector(".modal-card, .sheet-card, .confirm-card")
    origin = P.pg.evaluate("() => document.querySelector('.modal-card, .sheet-card, .confirm-card').style.transformOrigin")
    ok("... a dialog grows from the tap", origin.endswith("px") and origin != "", origin)
    P.pg.locator(".modal").click(position={"x": 8, "y": 8}); P.settle(600)
    # the camera into a small window, which stays on another page and brings it back
    P.pg.locator(".camera-more").click(); P.pg.locator(".camera-mini-open").click(); P.settle(800)
    ok("... small window: the camera card leaves Home", P.pg.locator(".camera-mini").count() == 1 and "camera" not in P.pg.evaluate(SLOTS))
    P.pg.locator("[data-tab=files]").click(); P.settle(800)
    ok("... small window: still there on another page", P.pg.locator(".camera-mini").is_visible())
    P.pg.locator(".camera-mini").click(); P.settle(900)
    ok("... small window: a tap goes back to Home with the camera card", P.pg.locator(".camera-mini").count() == 0 and "camera" in P.pg.evaluate(SLOTS))
    P.shot(f"{out}/printing.png", tall=False)
    P.close()

    P = start(b, printing=True, detector_status="scanning", has_analysis=True, analysis_action="PAUSE")
    P.settle(4500)  # the AI monitor is read every 4 s
    alarm = P.pg.evaluate(SLOTS)
    ok("... alarm: the camera goes on top, the rest steps back", alarm[0] == "camera" and P.pg.locator("[data-slot=temps].home-dim").count() == 1, alarm)
    ok("... alarm: the print card stays bright", P.pg.locator("[data-slot=print].home-dim").count() == 0)
    ok("... alarm: the AI badge hops", P.pg.locator(".ai-header-badge--alarm").count() == 1)
    # how far up the badge is a quarter, half and all of the way into the first jump (0-108 ms), then halfway down (189 ms)
    hop = P.pg.evaluate("""() => { const e = document.querySelector('.ai-header-badge--alarm');
      e.style.animation = 'none'; e.offsetWidth; e.style.animation = '';   // it has played by now: again
      const a = e.getAnimations().find(x => x.animationName === 'oui-hop');
      a.pause();
      return [27, 54, 108, 189].map(t => { a.currentTime = t; return -new DOMMatrix(getComputedStyle(e).transform).f; }); }""")
    ok("1.208.7: the hop leaves fast, slows down at the top and speeds up as it falls", hop[1] > 6 and hop[1] - hop[0] > hop[2] - hop[1] and abs(hop[2] - 9) < 0.1 and hop[3] > 5, hop)
    P.shot(f"{out}/alarm.png", tall=False)
    P.close()

    # 1.167.0: the «finished» moment, from the history's end_time
    import time as _t
    def ended(minutes, status="completed", exists=True):
        job = {"job_id": "0000AB", "user": "_TRUSTED_USER_", "filename": "Benchy_0.2mm_PLA.gcode", "exists": exists, "status": status, "start_time": 0,
               "end_time": _t.time() - minutes * 60, "print_duration": 5400, "total_duration": 5500, "filament_used": 4200.0, "metadata": {}, "auxiliary_data": []}
        return [job]
    def done_page(minutes=5, **st):
        P = start(b, done_print=True, history=ended(minutes), history_made=_t.time(), review={"id": "r1", "file": "Benchy_0.2mm_PLA.gcode", "end_state": "complete", "ended": _t.time(), "thumbs": []}, **st)
        P.settle(900)
        return P
    # 1.201.20: Moonraker without a history that answers: the failure ends the wait, on every visit
    mock.reset(); mock.set(done_print=True)
    P = Page(b, mock, 390, 844)
    P.pg.route("**/server/history/list*", lambda route: route.abort())
    P.goto("home", 2600)
    P.pg.locator('[data-tab="files"]').click(); P.settle(700)
    took = P.pg.evaluate("""() => new Promise((done) => { const t = performance.now(); document.querySelector('[data-tab="home"]').click();
        const look = () => document.querySelector('[data-slot="camera"]') || performance.now() - t > 3000 ? done(performance.now() - t) : requestAnimationFrame(look); look(); })""")
    ok("1.201.20: the history fails: Home draws its cards without the 800 ms wait", took < 600, took)
    P.close()

    P = done_page()
    slots = P.pg.evaluate(SLOTS)
    ok("1.167.0: five minutes after the end Home shows the finished card first", slots[0] == "done" and "camera" in slots and "next" in slots and "spool" not in slots, slots)
    ok("... with the file name and how long it took", "Benchy_0.2mm_PLA" in P.pg.locator("[data-done-file]").inner_text() and "1 h 30 min" in P.pg.locator("[data-slot=done]").inner_text(), P.pg.locator("[data-slot=done]").inner_text())
    P.shot(f"{out}/done.png", tall=False)
    hist = [r for r in P.reqs if "/server/history/list" in r["u"]]
    P.settle(9000)
    ok("... the history is read once, not polled", len([r for r in P.reqs if "/server/history/list" in r["u"]]) == len(hist) == 1, len(hist))
    P.pg.locator("[data-done-review]").click(); P.settle(500)
    ok("... «How did it go?» goes to the print review", P.pg.locator("[data-print-review=r1]").count() == 1 and P.pg.locator("[data-print-review=r1]").is_visible())
    P.take_reqs()
    P.pg.locator("[data-done-again]").click(); P.settle(500)
    ok("... «Print again» asks first", P.pg.locator(".confirm-card").count() == 1 and not any(r["u"].endswith("/printer/print/start") for r in P.reqs))
    P.pg.locator(".confirm-card .oui-btn--primary").click(); P.settle(600)
    ok("... then starts the same file", any(r["u"].endswith("/printer/print/start") and "Benchy_0.2mm_PLA.gcode" in (r["b"] or "") for r in P.reqs), [r for r in P.reqs if "print/start" in r["u"]])
    n = len(mock.gcode())
    P.pg.locator("[data-done-cool]").click(); P.settle(500)
    ok("... «Cool down» asks first", P.pg.locator(".confirm-card").count() == 1 and len(mock.gcode()) == n)
    P.pg.locator(".confirm-card .oui-btn--primary").click(); P.settle(600)
    sent = "\n".join(mock.gcode()[n:])
    ok("1.201.21: ... then switches every heater off", "TURN_OFF_HEATERS" in sent and "M104" not in sent, sent)
    ok("... and the moment goes on", P.pg.locator("[data-slot=done]").count() == 1)
    P.pg.locator("[data-done-dismiss]").click(); P.settle(700)
    ok("... «Done»: Home is idle again", "done" not in P.pg.evaluate(SLOTS) and "spool" in P.pg.evaluate(SLOTS))
    P.pg.reload(); P.settle(2600)
    ok("... and stays idle after a reload", "done" not in P.pg.evaluate(SLOTS) and P.pg.evaluate("() => localStorage.getItem('ke_done_dismissed')") == "0000AB")
    P.close()

    # the window ends with the page open: the 30 s tick moves Home to idle once 30 minutes have passed since the end
    mock.reset(); mock.set(done_print=True, history=ended(25), history_made=_t.time())
    P = Page(b, mock, 390, 844)
    P.pg.clock.install(time=_t.time())
    P.goto("home", 2600)
    ok("... 25 minutes after the end the card is still there", "done" in P.pg.evaluate(SLOTS), P.pg.evaluate(SLOTS))
    P.pg.clock.fast_forward(6 * 60 * 1000); P.settle(800)
    ok("... the page open past 30 minutes: Home goes idle by itself", "done" not in P.pg.evaluate(SLOTS) and "spool" in P.pg.evaluate(SLOTS), P.pg.evaluate(SLOTS))
    P.close()

    P = done_page(31)
    ok("... 31 minutes after the end Home is idle", "done" not in P.pg.evaluate(SLOTS) and "spool" in P.pg.evaluate(SLOTS), P.pg.evaluate(SLOTS))
    P.close()

    P = done_page(5, print_state="cancelled")
    ok("... a cancelled print shows the card with «Print again» only", P.pg.locator("[data-home-done=cancelled]").count() == 1 and P.pg.locator("[data-done-again]").count() == 1 and P.pg.locator("[data-done-cool], [data-done-review]").count() == 0)
    P.close()
    P = done_page(5, print_state="error")
    ok("... so does a print stopped by an error", P.pg.locator("[data-home-done=error]").count() == 1 and P.pg.locator("[data-done-again]").count() == 1)
    P.close()

    P = done_page(5)
    mock.set(printing=True, done_print=False)
    P.settle(9000)
    ok("... a new print ends the moment", "done" not in P.pg.evaluate(SLOTS), P.pg.evaluate(SLOTS))
    P.close()

    P = start(b, done_print=True, history_mode="missing")
    ok("... no history in Moonraker: no card, no error", "done" not in P.pg.evaluate(SLOTS) and not [e for e in P.errors if "history" in e.lower()], P.errors)
    P.close()

    b.close()

print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
