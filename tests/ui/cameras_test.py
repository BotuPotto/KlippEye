"""Release 1.48.0 (roadmap 6d part 7): more cameras. Besides the settings' camera, the webcams set up on the
printer (Moonraker's /server/webcams/list) that the dashboard can show: a menu on the camera card, on the computer's camera
panel and in the full screen follows it; the same camera twice and the kinds it cannot show are left out; the choice is
kept on this device; one camera only: no menu. Against the mock.
Usage: cameras_test.py <html> <outdir> <port>"""
import os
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


def media(P, scope=""):
    return P.pg.evaluate("(s) => { const e = document.querySelector(s + ' .camera-frame__video, ' + s + ' .desk-camera__video'); return e ? [e.tagName, e.getAttribute('src') || ''] : null; }", scope)


def errs(P):
    return [e for e in P.errors if "pageerror" in e or "console.error" in e]


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    pg = P.pg
    ok("two cameras (the settings' and the printer's 'Piatto'; its own copy and the go2rtc one left out): a menu on the card", wait_until(lambda: pg.locator(".camera-picker").count() == 1) and pg.locator(".camera-picker").get_attribute("data-camera-now") == "main" and "Telecamera" in pg.locator(".camera-picker").get_attribute("aria-label"))
    ok("the settings' camera shows first (WebRTC page)", media(P)[0] == "IFRAME" and media(P)[1].endswith("/webcam/webrtc"), media(P))
    pg.locator(".camera-picker").click()
    pg.wait_for_selector(".oui-menu")
    ok("the menu: Telecamera and Piatto", [e.get_attribute("data-camera") for e in pg.locator(".oui-menu [data-camera]").all()] == ["main", "w:Piatto"])
    pg.screenshot(path=out + "/menu.png")
    pg.locator('.oui-menu [data-camera="w:Piatto"]').click()
    ok("Piatto: its MJPEG stream, flipped as the printer's webcam says", wait_until(lambda: media(P) and media(P)[0] == "IMG" and "/webcam2/?action=stream" in media(P)[1]) and "scaleX(-1)" in (pg.locator(".camera-frame__video").get_attribute("style") or ""), media(P))
    ok("... the menu says Piatto (in its label: a phone shows only the icon)", "Piatto" in pg.locator(".camera-picker").get_attribute("aria-label"))
    pg.locator(".camera-more").first.click(); pg.locator(".camera-full-open").first.click()
    ok("the full screen shows the chosen camera", wait_until(lambda: pg.locator(".camera-full img, .camera-full iframe").count() >= 1) and "/webcam2/" in (pg.locator(".camera-full img, .camera-full iframe").first.get_attribute("src") or ""))
    pg.keyboard.press("Escape")
    pg.reload()
    pg.wait_for_timeout(2400)
    ok("the choice stays on this device", wait_until(lambda: media(P) and "/webcam2/" in media(P)[1]))
    ok("no page errors", not errs(P), errs(P)[:2])
    P.close()

    # one camera only
    mock.reset()
    mock.set(webcams=[])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    P.pg.wait_for_timeout(800)
    ok("the printer has no other camera: no menu", P.pg.locator(".camera-picker").count() == 0)
    P.close()

    # 1.201.2: a printer camera at the main camera's address but turned a quarter is a view of its own
    mock.reset()
    mock.set(webcams=[{"name": "Di lato", "uid": "u-side", "source": "database", "service": "webrtc-camerastreamer", "enabled": True, "stream_url": "/webcam/webrtc", "snapshot_url": "/webcam/snapshot", "rotation": 90}])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    pg = P.pg
    offered = wait_until(lambda: pg.locator(".camera-picker").count() == 1)
    turned = ""
    if offered:
        pg.locator(".camera-picker").click()
        pg.locator('.oui-menu [data-camera="w:Di lato"]').click()
        wait_until(lambda: "rotate(90deg)" in (pg.locator(".camera-frame__video").get_attribute("style") or ""))
        turned = pg.locator(".camera-frame__video").get_attribute("style") or ""
    ok("1.201.2: the main camera's address turned by 90°: in the menu, shown turned once chosen", offered and "rotate(90deg)" in turned, (offered, turned))
    P.close()

    # computer
    mock.reset()
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    P.goto("home", 2400)
    ok("desktop: the menu on the camera panel", wait_until(lambda: P.pg.locator(".desk-camera .camera-picker").count() == 1))
    P.pg.locator(".desk-camera .camera-picker").click()
    P.pg.locator('.oui-menu [data-camera="w:Piatto"]').click()
    ok("desktop: Piatto in the panel", wait_until(lambda: "/webcam2/" in (P.pg.locator(".desk-camera__video").get_attribute("src") or "")))
    P.pg.screenshot(path=out + "/desktop.png")
    P.close()

    # 1.170.0: all cameras at once
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    snaps = []
    P.pg.on("request", lambda r: snaps.append(r.url) if "action=snapshot" in r.url else None)
    P.goto("home", 2400)
    pg = P.pg
    pg.locator(".camera-more").first.click()
    ok("1.170.0: the menu has All cameras", pg.locator(".oui-menu .camera-grid-open").count() == 1)
    pg.locator(".camera-grid-open").click()
    ok("1.170.0: the grid shows 2 tiles with the names", wait_until(lambda: pg.locator(".camera-grid__tile").count() == 2) and [t.inner_text().strip() for t in pg.locator(".camera-grid__name").all()] == ["Telecamera", "Piatto"])
    ok("1.170.0: each tile asks its own snapshot", wait_until(lambda: any("/webcam/?action=snapshot" in u for u in snaps) and any("/webcam2/?action=snapshot" in u for u in snaps)), snaps[:4])
    pg.locator(".camera-more").first.click(); pg.locator(".camera-mini-open").first.click(); P.settle(700)
    ok("1.174.1: with All cameras on, the small window opens (no frame to grow from) and nothing fails", pg.locator(".camera-mini").count() == 1 and not errs(P), errs(P)[:2])
    pg.locator(".camera-mini").click(); P.settle(700)
    cols = pg.evaluate("() => new Set([...document.querySelectorAll('.camera-grid__tile')].map(t => Math.round(t.getBoundingClientRect().left))).size")
    ok("1.170.0: one column on a phone", cols == 1, cols)
    pg.reload()
    pg.wait_for_timeout(2400)
    ok("1.170.0: the grid stays on this device", wait_until(lambda: pg.locator(".camera-grid__tile").count() == 2))
    pg.locator('.camera-grid__tile').nth(1).click()
    ok("1.170.0: tapping Piatto goes back to one camera on it", wait_until(lambda: pg.locator(".camera-grid__tile").count() == 0 and media(P) and "/webcam2/" in media(P)[1]) and pg.locator(".camera-picker").get_attribute("data-camera-now") == "w:Piatto", media(P))
    pg.reload()
    pg.wait_for_timeout(2400)
    ok("1.170.0: and that stays too", wait_until(lambda: pg.locator(".camera-grid__tile").count() == 0 and media(P) is not None))
    ok("1.170.0: no page errors", not errs(P), errs(P)[:2])
    P.close()

    mock.reset()
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    P.goto("home", 2400)
    P.pg.locator(".desk-camera .camera-picker").click()
    P.pg.locator(".oui-menu .camera-grid-open").click()
    ok("1.170.0: desktop: two columns", wait_until(lambda: P.pg.locator(".desk-camera .camera-grid__tile").count() == 2) and P.pg.evaluate("() => new Set([...document.querySelectorAll('.camera-grid__tile')].map(t => Math.round(t.getBoundingClientRect().left))).size") == 2)
    P.pg.screenshot(path=out + "/grid.png")
    P.close()

    # a camera whose photo address is unknown: no picture of the main camera under its name
    mock.reset()
    mock.set(webcams=[{"name": "Piatto", "uid": "u-piatto", "source": "database", "service": "mjpegstreamer", "enabled": True, "stream_url": "/webcam2/?action=stream", "snapshot_url": "/webcam2/?action=snapshot"},
                      {"name": "Esterna", "uid": "u-ext", "source": "database", "service": "ipstream", "enabled": True, "stream_url": "/video", "snapshot_url": ""}])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    P.pg.evaluate("() => localStorage.setItem('ke_camera_grid', '1')")
    P.pg.reload()
    ok("1.170.0: a camera with no known photo address shows a note, not the main camera's picture", wait_until(lambda: P.pg.locator(".camera-grid__tile").count() == 3) and P.pg.locator('.camera-grid__tile[data-camera="w:Esterna"] .camera-note').count() == 1 and P.pg.locator('.camera-grid__tile[data-camera="w:Esterna"] img').count() == 0 and P.pg.locator('.camera-grid__tile[data-camera="w:Piatto"] img').count() == 2)
    P.pg.locator(".camera-more").first.click(); P.pg.locator(".camera-full-open").first.click()
    P.pg.wait_for_timeout(600)
    ok("1.170.0: full screen open: the grid is not behind it", P.pg.locator(".camera-grid__tile").count() == 0)
    P.close()

    mock.reset()
    mock.set(webcams=[])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    P.pg.locator(".camera-more").first.click()
    ok("1.170.0: one camera: no All cameras", P.pg.locator(".oui-menu .camera-grid-open").count() == 0)
    P.close()

    # 1.201.21: the camera's own page does not answer: a note instead of the error's text, and it is asked again
    mock.reset()
    mock.set(webcam_down=True)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2400)
    ok("1.201.21: a camera page that does not answer: «Camera not reachable…» and no frame", wait_until(lambda: P.pg.locator(".camera-note").count() == 1) and P.pg.locator("iframe.camera-frame__video").count() == 0, media(P))
    # the reads in flight are a Set of AbortControllers: watch what stays in it
    P.pg.evaluate("""() => { const held = window.__held = new Set(), add = Set.prototype.add, del = Set.prototype.delete;
        Set.prototype.add = function (v) { if (v instanceof AbortController) add.call(held, v); return add.call(this, v); };
        Set.prototype.delete = function (v) { if (v instanceof AbortController) del.call(held, v); return del.call(this, v); }; }""")
    P.pg.wait_for_timeout(16000)
    samples = []   # the smallest of a few: an ordinary poll in flight is not left behind
    for _ in range(5):
        samples.append(P.pg.evaluate("() => window.__held.size"))
        P.pg.wait_for_timeout(200)
    left = min(samples)
    ok("... the questions leave nothing behind", left <= 1, left)
    asked = lambda: len([r for r in P.reqs if "/webcam/webrtc" in r["u"]])
    hide = "(h) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => h }); document.dispatchEvent(new Event('visibilitychange')); }"
    P.pg.evaluate(hide, True)
    P.pg.wait_for_timeout(500)
    P.take_reqs()
    P.pg.wait_for_timeout(7000)
    ok("... none is asked while the page is hidden", asked() == 0, asked())
    P.pg.evaluate(hide, False)
    ok("... and it asks again when the page is back", wait_until(lambda: asked() > 0, 8), asked())
    mock.set(webcam_down=False)
    ok("... it answers again: the frame is there in a few seconds", wait_until(lambda: P.pg.locator("iframe.camera-frame__video").count() == 1 and P.pg.locator(".camera-note").count() == 0, 8), media(P))
    P.take_reqs()
    P.pg.wait_for_timeout(7000)
    ok("... and is not asked again while it works", not [r for r in P.reqs if "/webcam/webrtc" in r["u"]], P.reqs[:3])
    P.close()
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
