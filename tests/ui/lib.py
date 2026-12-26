import json, os, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
POLL_PATHS = ("/printer/objects/query", "/api/printer", "/server/gcode_store", "/server/files/metadata",
              "/printer/objects/list", "/api/macros/list",
              "/api/print/detector/status", "/api/print/last_analysis", "/server/files/list",
              "/machine/proc_stats", "/machine/system_info", "/machine/update/status", "/printer/info",
              "/api/logs/list", "/server/files/gcodes/", "/api/status", "/server/files/directory",
              "/api/version", "/api/backend/config", "/api/print/snapshot", "/api/app/version", "/api/logos", "/logos/", "/api/auth/status", "/api/recordings", "/api/print/alerts/history", "/api/camera/calibration", "/server/history/", "/server/temperature_store", "/server/job_queue/status", "/server/info", "/machine/device_power/devices", "/machine/timelapse/", "/server/spoolman/")

def print_page_error(e):
    print("FAIL a script error on the page: " + str(e)[:300], flush=True)


def watch_errors(pg):
    """For a page opened without Page(): a script error fails its test too."""
    pg.on("pageerror", print_page_error)


class Mock:
    def __init__(self, html, port):
        self.port = port
        self.proc = subprocess.Popen([sys.executable, os.path.join(HERE, "mock_server.py"), html, str(port)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                urllib.request.urlopen(self.base + "/__mock/gcode", timeout=0.5); break
            except Exception:
                time.sleep(0.2)
    def set(self, **kw):
        req = urllib.request.Request(self.base + "/__mock/set", data=json.dumps(kw).encode(), headers={"content-type": "application/json"}, method="POST")
        urllib.request.urlopen(req).read()
    def reset(self):
        urllib.request.urlopen(urllib.request.Request(self.base + "/__mock/reset", data=b"{}", method="POST")).read()
    def gcode(self):
        return json.loads(urllib.request.urlopen(self.base + "/__mock/gcode").read())
    def stop(self):
        self.proc.terminate()

# what sticks out of the card or the layer it is in, and what is cut (the probe search's chart: its labels and figures inside)
STICKS = """(root) => { const out = []; const box = document.querySelector(root).getBoundingClientRect();
  for (const el of document.querySelectorAll(root + ' *')) { const r = el.getBoundingClientRect(); if (!r.width || el.closest('svg') || el.closest('.tries__labels, .tries__col')) continue;
    if (r.right > box.right + 1 || r.left < box.left - 1) out.push('out ' + el.className);
    if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible' && !el.matches('input, pre')) out.push('cut ' + el.className); }
  for (const el of document.querySelectorAll(root + ' .tries__labels span, ' + root + ' .tries__value')) { const r = el.getBoundingClientRect(); if (el.textContent && (r.right > box.right || r.left < box.left)) out.push('figure out ' + el.textContent); }
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth) out.push('page scrolls sideways');
  return out; }"""

SIG_JS = r"""
() => {
  const out = [];
  const rd = (n) => Math.round(n * 10) / 10;
  const hash = (s) => { let h = 0; for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return h; };
  const P = ['color','backgroundColor','backgroundImage','backgroundSize','backgroundPosition','borderTopWidth','borderRightWidth','borderBottomWidth','borderLeftWidth',
    'borderTopColor','borderRightColor','borderBottomColor','borderLeftColor','borderTopStyle','borderRightStyle','borderBottomStyle','borderLeftStyle',
    'borderTopLeftRadius','borderTopRightRadius','borderBottomRightRadius','borderBottomLeftRadius','boxShadow','fontFamily','fontSize','fontWeight','fontStyle',
    'letterSpacing','lineHeight','textTransform','textAlign','textDecorationLine','opacity','filter','backdropFilter','transform','zIndex','position','overflow',
    'cursor','mixBlendMode','textShadow','whiteSpace','outlineStyle','outlineWidth','outlineColor','paddingTop','paddingRight','paddingBottom','paddingLeft','objectFit','pointerEvents','visibility'];
  const all = document.body.querySelectorAll('*');
  for (const el of all) {
    const tag = el.tagName.toLowerCase();
    if (['script','style','link','meta','head','title','noscript','path','circle','rect','line','polyline','polygon','g','defs','ellipse','use','text','tspan','clippath','mask','lineargradient','radialgradient','stop','pattern','filter','fedropshadow','feflood','fecomposite','feblend','fegaussianblur','feoffset','fecolormatrix','femerge','femergenode'].includes(tag)) continue;
    if (el.closest('svg') && tag !== 'svg') continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none') continue;
    const r = el.getBoundingClientRect();
    let own = '';
    for (const n of el.childNodes) if (n.nodeType === 3) own += n.textContent;
    own = own.replace(/\s+/g, ' ').trim();
    const bw = ['Top','Right','Bottom','Left'].some(s => parseFloat(cs['border'+s+'Width']) > 0 && cs['border'+s+'Style'] !== 'none');
    const bgc = cs.backgroundColor;
    const hasBg = bgc && !/rgba\(0, 0, 0, 0\)|transparent/.test(bgc);
    const isTx = ['img','svg','canvas','input','select','textarea','video','iframe','button'].includes(tag);
    if (!(own || bw || hasBg || cs.backgroundImage !== 'none' || cs.boxShadow !== 'none' || isTx || cs.outlineStyle !== 'none')) continue;
    if (r.width === 0 && r.height === 0) continue;
    const rec = { tag, x: rd(r.x), y: rd(r.y + 0), w: rd(r.width), h: rd(r.height) };
    rec._c = (el.getAttribute('class') || '').slice(0, 220);
    if (own) rec.text = own.replace(/\d\d:\d\d:\d\d/g, 'HH:MM:SS');
    if (tag === 'input' || tag === 'textarea' || tag === 'select') { rec.value = el.value; rec.ph = el.placeholder || ''; rec.itype = el.type; rec.dis = el.disabled; rec.chk = el.checked; }
    if (tag === 'img') rec.src = (el.getAttribute('src') || '').length + ':' + hash(el.getAttribute('src') || '');
    if (tag === 'svg') rec.svg = hash(el.innerHTML);
    if (tag === 'iframe') rec.src = el.getAttribute('src');
    if (tag === 'button') rec.dis = el.disabled;
    const st = {};
    for (const p of P) {
      let v = cs[p];
      if (p === 'backgroundImage' && v.length > 120) v = v.slice(0, 40) + '#' + hash(v);
      st[p] = v;
    }
    rec.st = st;
    out.push(rec);
  }
  return out;
}
"""

GHOST_JS = r"""
() => {
  // every class token present in the DOM, and the ones no style rule of any sheet mentions
  const known = new Set();
  const add = (sel) => { for (const m of sel.matchAll(/\.((?:\\.|[A-Za-z0-9_-])+)/g)) known.add(m[1].replace(/\\(.)/g, '$1')); };
  const walk = (rules) => { for (const r of rules) { if (r.selectorText) add(r.selectorText); if (r.cssRules) walk(r.cssRules); } };
  for (const sh of document.styleSheets) { try { walk(sh.cssRules); } catch (e) {} }
  const used = new Set();
  for (const el of document.querySelectorAll('*')) { if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') continue; for (const c of el.classList) used.add(c); }
  return { used: [...used], unknown: [...used].filter(c => !known.has(c)) };
}
"""

# 1.198.20: true when no finite animation or transition is running (the ones that loop forever, the progress sweep and the AI
# badge, are left out); wait_for_function asks again on every frame
QUIET_JS = """() => document.getAnimations().every(a => { try { const t = a.effect && a.effect.getComputedTiming(); return (t && t.iterations === Infinity) || (a.playState !== 'running' && a.playState !== 'pending'); } catch (e) { return true; } })"""
# two frames at the end: only then has the page heard that they are over (it takes away the copy of a deleted row)
KILL_ANIM_JS = """() => { for (const a of document.getAnimations()) { try { const t = a.effect && a.effect.getComputedTiming(); if (t && t.iterations === Infinity) a.cancel(); else a.finish(); } catch (e) { try { a.cancel(); } catch (_) {} } }
  return new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))); }"""

CLICKABLES_JS = r"""
() => {
  const sels = 'button, a[href], [role=button], input, select, textarea, summary, label, [onclick]';
  const cand = new Set(document.body.querySelectorAll(sels));
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') continue;
    if (getComputedStyle(el).cursor === 'pointer') cand.add(el);
  }
  const res = [];
  for (const el of cand) {
    if (el.closest('#vz-custom-bottom-nav, .bottom-nav')) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.pointerEvents === 'none') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    // topmost pointer ancestor only (avoid duplicates of the same click target)
    let anc = el.parentElement, dup = false;
    while (anc) { if (cand.has(anc) && !['LABEL'].includes(anc.tagName) && !['INPUT','SELECT','TEXTAREA'].includes(el.tagName)) { dup = true; break; } anc = anc.parentElement; }
    if (dup) continue;
    // must be hit-testable at its center
    const cx = r.x + r.width / 2, cy = r.y + r.height / 2;
    if (cx < 0 || cy < 0 || cx > innerWidth || cy > innerHeight + 5000) continue;
    const label = (el.innerText || el.value || el.getAttribute('aria-label') || el.title || el.placeholder || el.id || '').replace(/\s+/g, ' ').trim().slice(0, 40);
    res.push({ tag: el.tagName.toLowerCase(), type: el.type || '', label, x: Math.round(cx), y: Math.round(cy), w: Math.round(r.width), h: Math.round(r.height) });
  }
  res.sort((a, b) => a.y - b.y || a.x - b.x);
  return res;
}
"""

def norm_req(method, url, body, base):
    path = url.replace(base, "")
    return {"m": method, "u": path, "b": body}

# 1.201.17: every bar that shows how far something is tells a screen reader: (how many bars, the classes of the mute ones)
BARS_SAID = """() => { const all = [...document.querySelectorAll('.oui-progress, .maintenance-row__bar, .gcode-loading__bar, .printer-tile__bar')];
  return [all.length, all.filter(e => e.getAttribute('role') !== 'progressbar' || !e.getAttribute('aria-label') || !e.hasAttribute('aria-valuenow')).map(e => e.className)]; }"""


class Page:
    def __init__(self, browser, mock, vw=390, vh=844, tall=2600, locale="it-IT", offer_setup=False, auto_updates=False, wide_font=False, touch=False):
        self.mock = mock; self.vw = vw; self.vh = vh; self.tall = tall
        self.ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1, timezone_id="Europe/Rome", locale=locale,
                                       permissions=[], accept_downloads=True, has_touch=touch, is_mobile=touch)
        # the guided set-up opens by itself on a new installation (1.22): these tests start from an empty database, so it is
        # marked as already offered on this device; setup_test.py removes the mark to test it
        if offer_setup is False:
            self.ctx.add_init_script("try { localStorage.setItem('ke_setup_offered', '1'); } catch (e) {}")
        # 1.67: the dashboard looks for new versions by itself (a number on «System», a message): off in these tests, which
        # do not expect it; update_notice_test.py switches it on
        if not auto_updates:
            self.ctx.add_init_script("try { if (localStorage.getItem('klippeye.updates.auto') === null) localStorage.setItem('klippeye.updates.auto', '0'); } catch (e) {}")
        # CI's Chromium draws the page in DejaVu Sans, the widest a Linux browser falls back on: a check that something fits uses it
        if wide_font:
            self.ctx.add_init_script("""const wide = () => { const s = document.createElement('style'); s.textContent = '*{font-family:"DejaVu Sans" !important;hyphens:none !important}'; document.documentElement.appendChild(s); };
                if (document.documentElement) wide(); else new MutationObserver((m, o) => { if (document.documentElement) { o.disconnect(); wide(); } }).observe(document, { childList: true });""")
        self.pg = self.ctx.new_page()
        self.errors = []; self.reqs = []; self.dialogs = []; self.inflight = {}; self.last_request = 0.0
        pg = self.pg
        # 1.201.8: a script error on a page fails its test (run_all.sh reads «FAIL » lines); a test that provokes one says so
        self.page_errors_expected = False
        def page_error(e):
            self.errors.append("pageerror: " + str(e)[:300])
            if not self.page_errors_expected:
                print_page_error(e)
        pg.on("pageerror", page_error)
        # the answer "nothing stored yet" of Moonraker's database is a 404 the browser logs by itself: an expected answer, not an error
        expected = lambda m: "/server/database/item" in (m.location or {}).get("url", "") and "404" in m.text
        pg.on("console", lambda m: self.errors.append("console." + m.type + ": " + m.text[:200]) if m.type in ("error", "warning") and not expected(m) else None)
        pg.on("dialog", lambda d: (self.dialogs.append((d.type, d.message)), d.accept("test") if d.type == "prompt" else d.accept()))
        pg.on("request", self._on_req)
        def over(r):
            if self.inflight.pop(r, None):
                self.last_request = time.time()
        pg.on("requestfinished", over)
        pg.on("requestfailed", over)
        pg.route_web_socket("**/websocket", lambda ws: None)
        pg.route("**/*", self._route)
    def _route(self, route):
        u = route.request.url
        if u.startswith(self.mock.base):
            route.continue_()
        else:
            route.fulfill(status=200, body="<html><body style='background:#111;color:#999'>ext</body></html>" if route.request.resource_type == "document" else "", content_type="text/html" if route.request.resource_type == "document" else "text/plain")
    def _on_req(self, r):
        if r.resource_type in ("fetch", "xhr") and r.url.startswith(self.mock.base):
            self.inflight[r] = self.last_request = time.time()
        if not r.url.startswith(self.mock.base):
            self.reqs.append({"m": r.method, "u": "EXT " + r.url.split("?")[0], "b": None}); return
        body = None
        try:
            body = r.post_data
        except Exception:
            pass
        self.reqs.append(norm_req(r.method, r.url, body, self.mock.base))
    def goto(self, tab=None, wait=1800):
        self.pg.goto(self.mock.base + "/")
        if tab and tab != "home":
            self.pg.evaluate("(t) => { try { localStorage.setItem('ke_current_tab', t) } catch(e){} }", tab)
            self.pg.reload()
        self.pg.wait_for_timeout(wait)
    def idle(self, timeout=10000):
        """Waits until what the last action started is over: every fetch it sent answered and every finite animation finished
        (1.198.20: instead of a fixed wait_for_timeout, too short on a slow runner and too long on a fast one). A fetch that
        has been out for more than 2 s is not waited for: the page's own polls can sit in the browser's queue for a long time.
        Returns False when it was not quiet in `timeout` ms (the test's own checks then say what is wrong)."""
        end = time.time() + timeout / 1000.0
        while True:
            try:
                self.pg.wait_for_function(QUIET_JS, timeout=max(100, int((end - time.time()) * 1000)))
            except Exception:
                print("not idle after %d ms: an animation keeps running" % timeout, flush=True)
                return False
            # nothing young in flight, and no request started or answered in the last 250 ms: an answer often starts the next fetch,
            # and on a slow runner it comes when the 250 ms from the start are over
            if time.time() - self.last_request > 0.25 and not any(time.time() - started < 2 for started in self.inflight.values()):
                return True
            if time.time() > end:
                print("not idle after %d ms: %d fetch(es) still out" % (timeout, len(self.inflight)), flush=True)
                return False
            self.pg.wait_for_timeout(20)
    def until(self, expression, arg=None, timeout=10000):
        """Waits until the JavaScript function `expression` (a string, `() => ...`) returns something true. Returns False when it never
        does, so the test's next check fails with its own message instead of the script stopping."""
        try:
            self.pg.wait_for_function(expression, arg=arg, timeout=timeout)
            return True
        except Exception:
            print("condition not met after %d ms: %s" % (timeout, str(expression)[:120]), flush=True)
            return False
    def poll(self, predicate, timeout=10000):
        """Waits until the Python function `predicate` returns true (it may use P.pg and P.reqs); False when it never does."""
        end = time.time() + timeout / 1000.0
        while time.time() < end:
            try:
                if predicate(): return True
            except Exception:
                pass
            self.pg.wait_for_timeout(50)
        print("condition not met after %d ms: %s" % (timeout, getattr(predicate, "__name__", "predicate")), flush=True)
        return False
    def aged(self, selector, ms=500):
        """Waits until the element has been on the page for `ms` ms: the file menu ignores taps for 450 ms by design (FILE_MENU_GUARD_MS)."""
        self.until("([sel, ms]) => { const el = document.querySelector(sel); if (!el) return false; if (!el.__seen) el.__seen = performance.now(); return performance.now() - el.__seen >= ms; }", [selector, ms])
    def settle(self, ms=500):
        self.pg.wait_for_timeout(ms)
        try: self.pg.evaluate(KILL_ANIM_JS)
        except Exception: pass
    def sig(self):
        self.settle(100)
        return self.pg.evaluate(SIG_JS)
    def shot(self, path, tall=True):
        self.settle(100)
        if tall:
            self.pg.set_viewport_size({"width": self.vw, "height": self.tall})
            self.pg.wait_for_timeout(250)
            try: self.pg.evaluate(KILL_ANIM_JS)
            except Exception: pass
            self.pg.screenshot(path=path, animations="disabled")
            self.pg.set_viewport_size({"width": self.vw, "height": self.vh})
            self.pg.wait_for_timeout(250)
        else:
            self.pg.screenshot(path=path, animations="disabled")
    def shot_vp(self, path, vh=844):
        self.pg.set_viewport_size({"width": self.vw, "height": vh}); self.pg.wait_for_timeout(300)
        try: self.pg.evaluate(KILL_ANIM_JS)
        except Exception: pass
        self.pg.screenshot(path=path, animations="disabled")
        self.pg.set_viewport_size({"width": self.vw, "height": self.vh}); self.pg.wait_for_timeout(300)
    def clickables(self):
        return self.pg.evaluate(CLICKABLES_JS)
    def take_reqs(self):
        r = self.reqs; self.reqs = []; return r
    def close(self):
        self.ctx.close()

def is_poll(req):
    if req["m"] == "GET" and req["u"].startswith("EXT "): return False
    if req["m"] == "GET":
        p = req["u"].split("?")[0]
        return any(p.startswith(x) for x in POLL_PATHS)
    return False

def is_noise(req):
    return req["u"].endswith(".png") or req["u"] == "/" or "fonts.g" in req["u"]


# a 44 px square around each element answers its taps: four points 21 px from the centre hit the element (or its touch area)
HIT_JS = """(sel) => {
  const bad = []; let n = 0;
  for (const el of document.querySelectorAll(sel)) {
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    el.scrollIntoView({ block: 'center' });
    const r = el.getBoundingClientRect(); if (r.width < 2) continue;
    n += 1;
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    for (const [x, y] of [[cx - 21, cy], [cx + 21, cy], [cx, cy - 21], [cx, cy + 21]]) {
      const t = document.elementFromPoint(x, y);
      if (!(t && (t === el || el.contains(t)))) { bad.push((el.getAttribute('aria-label') || el.className) + ' @' + Math.round(x - cx) + ',' + Math.round(y - cy) + ' -> ' + (t && (t.className || t.tagName))); break; }
    }
  }
  return { n, bad };
}"""


def hits(P, sel):
    return P.pg.evaluate(HIT_JS, sel)
