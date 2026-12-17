"""1.162.0: the laws of the look (closure, figure-ground, banner blindness, Parkinson's law, connectedness, choice overload).
Every check fails on the page of 1.161.0.
Usage: laws_test.py <html> <outdir> <port>"""
import json
import os
import sys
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
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:900]) if (extra != "" and not cond) else ""), flush=True)


def gcodes():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/gcode").read())


def open_settings(P, page):
    P.pg.locator(".header-btn--menu").click()
    P.pg.wait_for_selector(".drawer")
    P.pg.wait_for_timeout(500)
    P.pg.locator('.drawer .set-entry[data-page="%s"]' % page).click()
    P.pg.wait_for_timeout(900)


with sync_playwright() as p:
    b = p.chromium.launch()

    # ---- closure: a row wider than its box scrolls and the next button peeks at the edge (Russian, 320 px, the longest words)
    mock.reset()
    P = Page(b, mock, 320, 700, locale="ru-RU")
    P.goto("home", 1500)
    open_settings(P, "appearance")
    seg = P.pg.evaluate("""() => { const s = document.querySelector('.mode-choice'); const r = s.getBoundingClientRect(); const bs = [...s.children].map(x => x.getBoundingClientRect());
      const cs = getComputedStyle(s); const card = s.parentElement.getBoundingClientRect();
      return { scrolls: s.scrollWidth > s.clientWidth + 1, ox: cs.overflowX, right: r.right, cardRight: card.right, last: bs[bs.length - 1], first: bs[0], n: bs.length }; }""")
    ok("closure: a segmented row wider than the screen scrolls inside its box", seg["scrolls"] and seg["ox"] == "auto" and seg["right"] <= seg["cardRight"] + 1, seg)
    ok("... the last button is partly cut at the edge (it reads as «swipe»), never cut exactly between two", seg["last"]["right"] > seg["right"] + 4 and seg["last"]["left"] < seg["right"] - 20, seg)
    P.ctx.close()

    # ---- figure-ground: every layer dims and blurs what is behind it (the full-screen views cover it)
    mock.reset()
    P = Page(b, mock, 390, 844, locale="en-US")
    P.goto("home", 1500)
    layers = P.pg.evaluate("""() => { const out = {}; const sel = ['.modal', '.confirm-overlay', '.sheet-overlay', '.help-overlay', '.setup-overlay', '.drawer-overlay'];
      for (const s of sel) { const e = document.createElement('div'); e.className = s.slice(1); document.body.appendChild(e); const cs = getComputedStyle(e);
        const m = /rgba?\\(([^)]*)\\)/.exec(cs.backgroundColor); const a = m ? (m[1].split(',').length > 3 ? parseFloat(m[1].split(',')[3]) : 1) : 0;
        out[s] = { alpha: a, blur: /blur/.test(cs.backdropFilter || cs.webkitBackdropFilter || '') }; e.remove(); }
      for (const s of ['.screen', '.camera-full', '.console-full', '.photo-viewer']) { const e = document.createElement('div'); e.className = s.slice(1); document.body.appendChild(e); const cs = getComputedStyle(e);
        const m = /rgba?\\(([^)]*)\\)/.exec(cs.backgroundColor); const a = m ? (m[1].split(',').length > 3 ? parseFloat(m[1].split(',')[3]) : 1) : 0; out[s] = { alpha: a, blur: true }; e.remove(); }
      return out; }""")
    bad = {k: v for k, v in layers.items() if v["alpha"] < 0.3 or not v["blur"]}
    ok("figure-ground: every dialog, sheet, menu and the guide dims (at least 30%) and blurs what is behind; the full-screen views are opaque", not bad and len(layers) == 10, bad or layers)
    open_settings(P, "language")
    P.pg.locator(".drawer__help").first.click()
    P.pg.wait_for_selector(".help-overlay")
    P.pg.wait_for_timeout(600)
    blur = P.pg.evaluate("() => { const cs = getComputedStyle(document.querySelector('.help-overlay')); return cs.backdropFilter + ' ' + cs.backgroundColor; }")
    ok("... the guide opened from a «?» button blurs the page under it", "blur" in blur, blur)
    P.ctx.close()

    # ---- banner blindness: the notification service's missing line sits with the automatic actions it is about
    mock.reset()
    P = Page(b, mock, 390, 844, locale="en-US")
    P.goto("home", 1500)
    open_settings(P, "ai")
    where = P.pg.evaluate("""() => { const line = document.querySelector('[data-service="missing"]'); if (!line) return null;
      const group = line.closest('.set-group'); return { inGroup: Boolean(group), text: group ? group.innerText : '', top: line.getBoundingClientRect().top,
        autoTop: [...document.querySelectorAll('.set-field__label')].find(e => /Automatic actions/.test(e.textContent)).getBoundingClientRect().top,
        switchTop: [...document.querySelectorAll('.oui-list')].find(e => /Pause by itself/.test(e.textContent)).getBoundingClientRect().top }; }""")
    ok("banners: the «notification service missing» line is inline with the automatic actions, not a banner at the top of the page",
       where and where["inGroup"] and "Pause by itself" in where["text"] and where["autoTop"] < where["top"] < where["switchTop"], where)
    P.ctx.close()

    # ---- Parkinson's law: forms open with what is known
    mock.reset()
    mock.set(ext_target=0, bed_target=0)
    P = Page(b, mock, 390, 844, locale="en-US")
    P.goto("home", 1800)
    P.pg.locator("button.heater-tile").first.click()
    P.pg.wait_for_selector(".modal-input")
    P.pg.wait_for_timeout(400)
    v = P.pg.locator(".modal-input").input_value()
    ok("Parkinson: the nozzle is off: its window opens with the first material's temperature, not 0", v == "210", v)
    P.pg.locator(".modal-input").fill("235")
    P.pg.get_by_role("button", name="Set", exact=True).click()
    P.pg.wait_for_timeout(500)
    mock.set(ext_target=0)
    P.pg.wait_for_timeout(1800)
    P.pg.locator("button.heater-tile").first.click()
    P.pg.wait_for_selector(".modal-input")
    P.pg.wait_for_timeout(400)
    v = P.pg.locator(".modal-input").input_value()
    ok("... and after one was set, off again: the window opens with the last one set (235)", v == "235", v)
    P.ctx.close()

    mock.reset()
    mock.set(db={"klippeye/settings": {"_t": 5, "language": "it", "macros": {"mode": "groups", "groups": [{"id": "calib", "name": "Calibrazioni", "color": "none", "show": {"standby": True, "printing": True, "paused": True}, "macros": ["PARK_TEST"]}]}}})
    P = Page(b, mock, 390, 844, locale="en-US")
    P.goto("controllo", 2200)
    P.pg.locator('[data-macro-card="calib"] .macro-split-gear').click()
    P.pg.wait_for_selector(".sheet-overlay--params")
    first = P.pg.locator(".sheet-overlay--params input").evaluate_all("els => els.map(e => e.value)")
    ok("... a macro's form opens with the macro's own defaults", first[:2] == ["100", "50"], first)
    P.pg.locator(".sheet-overlay--params input").nth(0).fill("120")
    P.pg.locator(".sheet-overlay--params .params-run").click()
    P.pg.wait_for_timeout(900)
    P.pg.locator('[data-macro-card="calib"] .macro-split-gear').click()
    P.pg.wait_for_selector(".sheet-overlay--params")
    again = P.pg.locator(".sheet-overlay--params input").evaluate_all("els => els.map(e => e.value)")
    ok("... and the next time with what was typed the last time", again[:2] == ["120", "50"], again)
    P.ctx.close()

    # ---- connectedness: steps in a sequence are joined by a line
    mock.reset()
    P = Page(b, mock, 390, 844, locale="en-US")
    P.goto("files", 2200)
    P.pg.locator('[data-files-section="timelapse"]').click()
    P.pg.wait_for_selector(".timelapse-step")
    P.pg.wait_for_timeout(400)
    lines = P.pg.evaluate("""() => [...document.querySelectorAll('.timelapse-step')].map(li => { const cs = getComputedStyle(li, '::before'); return { content: cs.content, w: parseFloat(cs.width), h: parseFloat(cs.height) }; })""")
    ok("connectedness: the steps of «install the timelapse» are joined by a line (all but the last)", len(lines) >= 2 and all(l["content"] != "none" and l["w"] == 2 and l["h"] > 10 for l in lines[:-1]) and lines[-1]["content"] == "none", lines)
    P.ctx.close()

    # the calibration steps: a stub of line in the gap between one step and the next
    css = open(os.path.join(os.path.dirname(os.path.abspath(html)), "..", "..", "frontend", "src", "css", "65b-camera-calibration.css")).read() if False else None
    P = Page(b, mock, 390, 844, locale="en-US")
    P.goto("home", 1200)
    joined = P.pg.evaluate("""() => { const flow = document.createElement('div'); flow.className = 'cal-flow'; flow.innerHTML = '<section>a</section><section>b</section><section>c</section>'; document.body.appendChild(flow);
      const cs = getComputedStyle(flow.children[1], '::before'); const first = getComputedStyle(flow.children[0], '::before'); const r = { content: cs.content, w: parseFloat(cs.width), h: parseFloat(cs.height), first: first.content }; flow.remove(); return r; }""")
    ok("... the steps of the camera calibration are joined too (a line between each and the one before)", joined["content"] != "none" and joined["w"] == 2 and joined["h"] == 16 and joined["first"] == "none", joined)
    P.ctx.close()

    # ---- choice overload: the AI services' keys show the common few, the rest behind «More services»
    mock.reset()
    P = Page(b, mock, 390, 844, locale="en-US")
    P.goto("home", 1500)
    open_settings(P, "ai")
    P.pg.locator("[data-ai-keys] > summary").click()
    P.pg.wait_for_timeout(400)
    n0 = P.pg.locator("[data-ai-key-row]").count()
    more = P.pg.locator("[data-ai-keys-more]")
    ok("choice overload: the keys list shows the common services and a «More services» button for the rest", more.count() == 1 and 3 <= n0 <= 6 and "More services" in more.inner_text(), (n0, more.count()))
    if more.count():
        total = int(more.get_attribute("data-ai-keys-more"))
        more.click()
        P.pg.wait_for_timeout(400)
        n1 = P.pg.locator("[data-ai-key-row]").count()
        ok("... «More services» shows every other one and goes away", n1 == n0 + total and P.pg.locator("[data-ai-keys-more]").count() == 0, (n0, n1, total))
    P.ctx.close()
    b.close()

print("%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
