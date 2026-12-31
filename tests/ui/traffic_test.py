"""How much the dashboard asks of the printer while it sits there, and that the savings do not cost reactivity.
Usage: traffic_test.py <html> <outdir> <port>"""
import sys, os, time, collections, json, urllib.request
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []


def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" else ""))


def socket_handler(P):
    """An open websocket (1.201.2: the console needs no subscription) that can push lines."""
    sockets = []
    P.pg.route_web_socket("**/websocket", lambda ws: sockets.append(ws))
    return sockets


def rate(P, secs, ok_fn=lambda r: True):
    P.take_reqs(); P.pg.wait_for_timeout(int(secs * 1000))
    reqs = [r for r in P.take_reqs() if r["m"] == "GET" and ok_fn(r)]
    c = collections.Counter(r["u"].split("?")[0] for r in reqs)
    return reqs, c


with sync_playwright() as p:
    b = p.chromium.launch()

    # ---- idle Home, websocket delivering the console: the lean rate
    mock.reset(); P = Page(b, mock, 390, 844)
    sockets = socket_handler(P); P.goto("home", 3500)
    reqs, c = rate(P, 20)
    total = len(reqs) / 20
    print("   ", dict(c))
    ok("[idle home] total requests <= 4.2 per second", total <= 4.2, round(total, 2))
    ok("[idle home] the console store is read at most every 3 s (websocket live)", c["/server/gcode_store"] <= 7, c["/server/gcode_store"])
    ok("[idle home] the list of fans is not asked every second", c["/printer/objects/list"] <= 1, c["/printer/objects/list"])
    lights = len([r for r in reqs if "neopixel%20LUCI" in r["u"]])
    ok("[idle home] the light is asked at most every 1.4 s", 8 <= lights <= 15, lights)
    ok("[idle home] temperatures still every second", c["/api/printer"] >= 18, c["/api/printer"])
    ok("[idle home] no page errors", not [e for e in P.errors if "pageerror" in e or "console.error" in e], P.errors[:2]); P.close()

    # ---- no live websocket: the console keeps its quick rhythm
    mock.reset(); P = Page(b, mock, 390, 844)
    P.ctx.add_init_script("window.WebSocket = class { constructor() { throw new Error('no websocket'); } };")
    P.goto("home", 3500)
    reqs, c = rate(P, 10)
    ok("[no websocket] the console is read every 0.5 s as before", c["/server/gcode_store"] >= 18, c["/server/gcode_store"])
    P.close()

    # ---- the file being printed: its metadata is asked once, not at every poll
    mock.reset(); mock.set(printing=True); P = Page(b, mock, 390, 844); P.goto("home", 500)
    P.pg.wait_for_timeout(14000)
    asked = len([r for r in P.reqs if r["u"].startswith("/server/files/metadata")])
    ok("[printing] metadata of the current file asked once in 14 s (not at every poll)", 1 <= asked <= 2, asked)
    P.close()

    # ---- reactivity that has to stay
    mock.reset(); P = Page(b, mock, 390, 844); P.goto("home", 3000)
    mock.set(light=1)
    t0 = time.time()
    while time.time() - t0 < 6 and not P.pg.evaluate("() => document.querySelector('.light-btn').classList.contains('is-on')"):
        P.pg.wait_for_timeout(100)
    ok("[light changed elsewhere] shown within 3.5 s", time.time() - t0 <= 3.5, round(time.time() - t0, 1))
    mock.set(ext_t=240.0); t0 = time.time()
    while time.time() - t0 < 4 and "240,0" not in P.pg.locator("button.heater-tile").first.inner_text():
        P.pg.wait_for_timeout(100)
    ok("[temperature] still follows within 1.5 s", time.time() - t0 <= 1.5, round(time.time() - t0, 1))
    P.close()

    # ---- 1.198.15: the same limit on desktop, and with queue, Spoolman, power and timelapse on
    for label, width, height, extra in (("desktop", 1440, 900, {}), ("phone with components", 390, 844, {"queue_on": True, "spoolman_on": True, "power_on": True, "timelapse_on": True}),
                                        ("desktop with components", 1440, 900, {"queue_on": True, "spoolman_on": True, "power_on": True, "timelapse_on": True})):
        mock.reset(); mock.set(**extra); P = Page(b, mock, width, height); socket_handler(P); P.goto("home", 3500)
        reqs, c = rate(P, 20)
        print("   ", dict(c))
        ok("1.198.15: [idle home, %s] total requests <= 4.8 per second" % label, len(reqs) / 20 <= 4.8, round(len(reqs) / 20, 2))
        ok("1.198.15: [idle home, %s] no page errors" % label, not [e for e in P.errors if "pageerror" in e or "console.error" in e], P.errors[:2])
        if label == "desktop":
            ok("1.198.15: [idle home] the chart and the paper test have no read of their own", not [r for r in reqs if r["u"].startswith("/printer/objects/query?extruder=temperature") or r["u"].startswith("/printer/objects/query?manual_probe")], len(reqs))
            ok("1.198.15: [idle home] one call for the AI status and last analysis", c["/api/print/detector/status"] + c["/api/print/last_analysis"] <= 6, (c["/api/print/detector/status"], c["/api/print/last_analysis"]))
        P.close()

    # ---- 1.201.14: every light in one request each 1.5 s, also with the camera in full screen (which has its own buttons)
    mock.reset(); mock.set(extra_lights=True); P = Page(b, mock, 390, 844); socket_handler(P); P.goto("home", 3500)
    lit = lambda u: "objects/query" in u and "neopixel%20LUCI" in u
    for label in ("card", "full screen"):
        if label == "full screen":
            P.pg.locator(".camera-more").first.click(); P.pg.locator(".camera-full-open").first.click(); P.pg.wait_for_timeout(1000)
        reqs, c = rate(P, 9, lambda r: lit(r["u"]))
        ok("1.201.14: [3 lights, %s] one request each 1.5 s for all of them" % label, 4 <= len(reqs) <= 7 and all("caselight" in r["u"] and "neopixel%20STRIP" in r["u"] for r in reqs), [r["u"] for r in reqs][:3] + [len(reqs)])
    P.close()

    # ---- 1.201.14: the mesh is read when the page opens and when Klipper says it changed, not whole every 2.5 s
    mock.reset(); P = Page(b, mock, 390, 844); socket_handler(P); P.goto("controllo", 3500)
    whole = lambda reqs: [r for r in reqs if r["u"] == "/printer/objects/query?bed_mesh"]
    opening = len(whole(P.take_reqs()))
    reqs, c = rate(P, 10)
    ok("1.201.14: [mesh] read whole once when the page opens, not again while nothing changes", opening == 1 and not whole(reqs), (opening, len(whole(reqs))))
    mock.set(mesh_active="adaptive")
    P.pg.wait_for_timeout(5500)
    ok("... a profile loaded elsewhere is read, once", P.pg.locator('[data-active-profile="adaptive"]').count() == 1 and len(whole(P.take_reqs())) == 1)
    P.close()

    # ---- 1.201.14: KlippEye's own port has no websocket: tried once a minute, and the console looks at its newest line only
    mock.reset(); P = Page(b, mock, 390, 844)
    P.ctx.add_init_script("""window.__sockets = 0; window.WebSocket = class { constructor() { window.__sockets++; setTimeout(() => { if (this.onerror) this.onerror({}); if (this.onclose) this.onclose({}); }, 20); } close() {} addEventListener() {} };""")
    P.goto("home", 3500)
    reqs, c = rate(P, 12)
    ok("1.201.14: [no websocket] it is not tried again within a minute", P.pg.evaluate("window.__sockets") == 1, P.pg.evaluate("window.__sockets"))
    store = [r["u"] for r in reqs if r["u"].startswith("/server/gcode_store")]
    ok("... the console asks for one line while nothing is new", len(store) >= 18 and all(u.endswith("count=1") for u in store), [len(store), [u for u in store if not u.endswith("count=1")][:3]])
    mock.set(console_extra=[{"message": "// something new", "time": time.time(), "type": "response"}])
    P.pg.wait_for_timeout(2000)
    ok("... and reads the store once when a line arrives", len([r for r in P.take_reqs() if r["u"] == "/server/gcode_store?count=150"]) == 1)
    P.close()

    # ---- 1.201.14: a printer with many files: 60 rows and «Show more», the metadata a folder at a time
    mock.reset()
    many = [["part_%03d.gcode" % i if i % 2 else "Folder %d/part_%03d.gcode" % (i % 4, i), time.time() - 600000 - i, 1000 + i] for i in range(400)]
    own = {p: {"thumbnails": [{"width": 300, "height": 300, "size": 900, "relative_path": ".thumbs/%s.png" % p.split("/")[-1][:-6]}]} for p, _, _ in many}
    own[many[351][0]]["estimated_time"] = 5
    mock.set(extra_gcodes=many, file_meta=own, unscanned=[many[41][0]])
    P = Page(b, mock, 390, 844); socket_handler(P); P.goto("files", 3500)
    cards = P.pg.locator(".file-card")
    more = P.pg.locator(".history-more")
    # 1.210.0: the card draws the root's 204 files, the other 201 are in folders
    ok("1.201.14: [400 files] 60 are drawn, the badge counts them all", cards.count() == 60 and "405" in P.pg.locator(".files-sort .oui-badge").inner_text() and "144" in more.inner_text(), (cards.count(), more.all_inner_texts()))
    # 1.213.2: the preview and the figures of every file of the folder shown, not of the newest eight; the pictures as they come near
    opened = [r["u"] for r in P.take_reqs()]
    figures = lambda: P.pg.evaluate("() => [...document.querySelectorAll('.file-card')].map((c) => [c.title, !!c.querySelector('img.file-thumb'), c.querySelector('.file-card__fact').innerText.trim()])")
    bare = [f for f in figures() if (not f[1] or f[2] == "--") and f[0] != many[41][0]]
    ok("1.213.2: [400 files] every file drawn has its preview and its time", cards.count() == 60 and not bare, bare[:5])
    asked = [u for u in opened if "metadata" in u or "extended" in u]
    ok("... read with one request for the folder, and one for the file Moonraker had not read", asked[0] == "/server/files/directory?path=gcodes&extended=true" and all(many[41][0] in u for u in asked[1:]), asked[:6])
    last = "/.thumbs/" + cards.last.get_attribute("title")[:-6] + ".png"
    cards.last.scroll_into_view_if_needed(); P.pg.wait_for_timeout(1500)
    ok("... a picture far below is fetched when it comes near, not before", not [u for u in opened if last in u] and [r for r in P.take_reqs() if last in r["u"]], (last, len([u for u in opened if ".thumbs" in u])))
    more.click(); P.pg.wait_for_timeout(600)
    ok("... «Show more» draws 60 more", cards.count() == 120 and "84" in more.inner_text(), cards.count())
    P.pg.locator(".files-search__input").fill("part_398"); P.pg.wait_for_timeout(600)
    ok("... the search finds a file that was not drawn", cards.count() == 1, cards.count())
    P.pg.locator(".files-search__input").fill("")
    P.take_reqs()
    P.pg.locator(".files-sort__btn").click(); P.pg.locator('[data-sort="time"]').click()
    P.pg.wait_for_timeout(6000)
    asked = [r["u"] for r in P.take_reqs()]
    reads = lambda urls: [u for u in urls if "extended" in u or "metadata" in u]
    # the search above looked in every folder, so each was read then
    ok("... sorting by print time reads nothing again but the file Moonraker has not read", all("metadata" in u and many[41][0] in u for u in reads(asked)), reads(asked))
    P.pg.wait_for_timeout(9000)
    again = reads([r["u"] for r in P.take_reqs()])
    ok("... that file alone is asked again, not its folder", again and all("metadata" in u and many[41][0] in u for u in again), again)
    mock.set(unscanned=[])
    P.pg.wait_for_timeout(9000); P.take_reqs(); P.pg.wait_for_timeout(9000)
    ok("... and no more once it was read", not reads([r["u"] for r in P.take_reqs()]))
    ok("... and the shortest is first, 60 drawn again", cards.count() == 60 and cards.first.get_attribute("title") == many[351][0].split("/")[-1], (cards.count(), cards.first.get_attribute("title")))
    ok("... no page errors but the 404 of the file not read yet", not [e for e in P.errors if "pageerror" in e or ("console.error" in e and "404" not in e)], P.errors[:2])
    P.close()

    # ---- 1.201.14: long lists at rest build no date or number formatter
    COUNT = """window.__made = 0; const count = (of, name) => { const real = of[name]; of[name] = function (...args) { window.__made++; return real.apply(this, args); }; };
      for (const n of ["toLocaleString", "toLocaleDateString", "toLocaleTimeString"]) count(Date.prototype, n);
      count(Number.prototype, "toLocaleString");
      for (const n of ["DateTimeFormat", "NumberFormat"]) Intl[n] = new Proxy(Intl[n], { construct: (t, a) => (window.__made++, new t(...a)), apply: (t, s, a) => (window.__made++, t(...a)) });"""
    mock.reset()
    cfg = json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())["cfg"]
    one = next(iter(cfg["files"].values()))
    cfg["files"].update({"extra_%03d.cfg" % i: dict(one, modified=time.time() - i) for i in range(300)})
    for label, state, tab, rows in (("300 configuration files", {"cfg": cfg}, "config", ".cfg-row"), ("400 timelapse videos", {"timelapse_on": True, "timelapse_files": {"timelapse_%03d.mp4" % i: time.time() - i for i in range(400)}}, "files", ".timelapse-row")):
        mock.reset(); mock.set(**state); P = Page(b, mock, 390, 844); socket_handler(P); P.ctx.add_init_script(COUNT); P.goto(tab, 3500)
        if rows == ".timelapse-row":
            P.pg.locator('[data-files-section="timelapse"]').click(); P.pg.wait_for_timeout(2000)
            ok("1.201.14: [400 videos] 60 are drawn, «Show more» offers the rest", P.pg.locator(rows).count() == 60 and "340" in P.pg.locator(".history-more").inner_text(), P.pg.locator(rows).count())
        P.pg.evaluate("window.__made = 0"); P.pg.wait_for_timeout(9000)
        ok("1.201.14: [%s] at rest no formatter is built" % label, P.pg.locator(rows).count() >= 60 and P.pg.evaluate("window.__made") == 0, (P.pg.locator(rows).count(), P.pg.evaluate("window.__made")))
        P.close()

    # ---- 1.198.15: a camera page nobody looks at is taken away (its last picture stays) and comes back with the page
    mock.reset(); P = Page(b, mock, 390, 844); P.goto("home", 3000)
    shown = P.pg.evaluate("() => document.querySelectorAll('iframe').length")
    P.pg.evaluate("() => { Object.defineProperty(document, 'hidden', { value: true, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); }")
    P.pg.wait_for_timeout(600)
    ok("1.198.15: [hidden page] the camera frame is gone", shown >= 1 and P.pg.evaluate("() => document.querySelectorAll('iframe').length") == 0, shown)
    P.pg.evaluate("() => { Object.defineProperty(document, 'hidden', { value: false, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); }")
    P.pg.wait_for_timeout(600)
    ok("1.198.15: [page back] the camera frame is back", P.pg.evaluate("() => document.querySelectorAll('iframe').length") == shown, shown)
    P.close()
    b.close()
print("\nFAILS:", FAILS if FAILS else "none")
sys.exit(1 if FAILS else 0)
