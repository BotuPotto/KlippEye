"""1.154.0: small fixes of the look. The tab bar is translated («Files», «Config»), the small buttons have a 44 px touch area
(fold chevron, fan − / +, round header buttons, the AI badge, the «?» buttons, a file's menu), the brand name is not cut on a 360 to
412 px phone, a fan's name wraps to two lines instead of being cut (German, Polish, Russian), and a Raspberry that does not answer
shows the strip at once and keeps the last temperatures instead of zeros. Against the mock.
Usage: look_small_test.py <html> <outdir> <port>"""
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
    try:
        return bool(fn())
    except Exception:
        return False


def fresh(b, w=360, h=780, tab="home", wait=2200, locale="en-US", **st):
    mock.reset()
    if st:
        mock.set(**st)
    P = Page(b, mock, w, h, locale=locale)
    CUR[0] = P
    P.goto(tab, wait)
    return P


def open_drawer(P, page=None):
    P.pg.locator(".header-btn--menu").click()
    P.pg.wait_for_selector(".drawer")
    P.pg.wait_for_timeout(600)
    if page:
        P.pg.click('.drawer .set-entry[data-page="%s"]' % page)
        P.pg.wait_for_timeout(600)


with sync_playwright() as p:
    b = p.chromium.launch()

    # ---- 74: the tab bar and the page title in the person's language
    for loc, files, config in (("pl-PL", "Pliki", "Konfig"), ("de-DE", "Dateien", "Konfig"), ("ru-RU", "Файлы", "Конфиг")):
        P = fresh(b, locale=loc)
        labels = [e.inner_text().strip() for e in P.pg.locator(".bottom-nav__label").all()]
        ok("1.154.0: the tab bar is translated (%s)" % loc, files in labels and config in labels and "Files" not in labels and "Config" not in labels, labels)
        P.pg.locator('.bottom-nav [data-tab="files"]').click()
        P.pg.wait_for_timeout(600)
        ok("1.154.0: ... and so is the page title (%s)" % loc, P.pg.locator(".oui-page-title").first.inner_text().strip() == files, P.pg.locator(".oui-page-title").first.inner_text())
        P.close()
    P = fresh(b, 1280, 800, locale="de-DE")
    head = P.pg.locator(".app-header").inner_text()
    ok("1.154.0: the computer's top tabs say «Konfig»", "Konfig" in head and "Config" not in head, head)
    P.close()

    # ---- 75: touch areas
    P = fresh(b, printing=True)
    P.pg.locator("[data-slot=heaters] .oui-card__fold").click(); P.settle(900)   # 1.163.0: the heaters are folded while printing
    P.pg.locator(".fan-lock").first.click()   # the fans are locked at first: a locked button answers no tap
    for sel, minimum in ((".header-btn", 4), (".ai-header-badge", 1), (".oui-card__fold", 3), (".fan-step", 4)):
        res = hits(P, sel)
        ok("1.154.0: %s answers a tap 22 px from its centre (%d found)" % (sel, res["n"]), res["n"] >= minimum and not res["bad"], res)
    P.close()
    P = fresh(b, tab="files")
    res = hits(P, ".file-card__more")
    ok("1.154.0: a file's menu button answers a tap 22 px from its centre (%d found)" % res["n"], res["n"] >= 2 and not res["bad"], res)
    P.close()
    P = fresh(b)
    open_drawer(P, "motion")
    res = hits(P, ".help-btn--small, .drawer__help, .drawer__btn")
    ok("1.154.0: the «?» buttons and the drawer's buttons answer a tap 22 px from their centre (%d found)" % res["n"], res["n"] >= 4 and not res["bad"], res)
    P.close()
    P = fresh(b, 1280, 800, printing=True)
    P.pg.locator(".fan-lock").first.click()
    res = hits(P, ".oui-card__fold, .fan-step")
    ok("1.154.0: the same on a computer (%d found)" % res["n"], res["n"] >= 4 and not res["bad"], res)
    P.close()

    # ---- 76: the brand name is whole
    for w in (360, 375, 390, 412):
        P = fresh(b, w, 780, printing=True)
        sizes = P.pg.evaluate("() => { const n = document.querySelector('.app-header__name'); return [n.scrollWidth, n.clientWidth, n.innerText]; }")
        ok("1.154.0: the brand name is not cut at %d px" % w, sizes[0] <= sizes[1], sizes)
        P.close()

    # ---- 77: a fan's name wraps instead of being cut
    for loc in ("pl-PL", "de-DE", "ru-RU"):
        P = fresh(b, locale=loc)
        cut = P.pg.evaluate("() => [...document.querySelectorAll('.fan-name')].filter(e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1).map(e => e.innerText)")
        names = P.pg.locator(".fan-name").count()
        ok("1.154.0: the fan names are whole (%s, %d fans)" % (loc, names), names >= 4 and not cut, cut)
        P.close()

    # ---- 78: the Raspberry does not answer
    P = fresh(b)
    pg = P.pg
    heat = lambda: pg.locator('[data-card="heaters"]').inner_text() if pg.locator('[data-card="heaters"]').count() else pg.locator("body").inner_text()
    ok("1.154.0: before, the nozzle reads its temperature", "215.3" in heat(), heat())
    mock.set(moonraker_down=True)
    ok("1.154.0: a few seconds after, the strip says the printer does not answer", wait_until(lambda: pg.locator("#live-banner[data-state='unreachable']").count() == 1, 8))
    ok("1.154.0: ... and the nozzle still shows its last temperature, not 0.0", "215.3" in heat() and "0.0°" not in heat().replace("215.3°", ""), heat())
    mock.set(moonraker_down=False)
    ok("1.154.0: when it answers again the strip goes", wait_until(lambda: pg.locator("#live-banner").count() == 0, 8))
    P.close()

    # ---- 1.198.17: the file grid, the Print button during a print, the touch area of the tune reset
    P = fresh(b, 390, 844, tab="files")
    cols = P.pg.evaluate("() => getComputedStyle(document.querySelector('.files-grid')).gridTemplateColumns.split(' ').length")
    ok("1.198.17: the files are in two columns on a 390 px phone", cols == 2, cols)
    broken = P.pg.evaluate(r"""() => [...document.querySelectorAll('.file-card__name')].filter((e) => {
      // a name is broken inside a word when a line ends where the text has no « _ . - » before the break
      const text = e.textContent, range = document.createRange(), node = [...e.childNodes].filter((n) => n.nodeType === 3);
      let lastTop = null, prev = '', bad = false;
      for (const n of node) for (let i = 0; i < n.length; i++) {
        range.setStart(n, i); range.setEnd(n, i + 1);
        const top = Math.round(range.getBoundingClientRect().top);
        if (lastTop !== null && top > lastTop + 2 && !/[_.\-]$/.test(prev) && /\w/.test(prev) && /\w/.test(n.data[i])) bad = true;
        lastTop = top; prev = n.data.slice(0, i + 1);
      }
      return bad;
    }).map((e) => e.textContent)""")
    ok("1.198.17: no file name is broken inside a word", not broken, broken)
    ok("1.198.17: the Print button says Print while the printer is free", P.pg.locator(".file-card .oui-btn").first.is_enabled() and "Start print" in P.pg.locator(".file-card .oui-btn").first.get_attribute("aria-label"))
    P.close()
    P = fresh(b, 390, 844, tab="files", printing=True)
    btn = P.pg.locator(".file-card .oui-btn").first
    ok("1.198.17: during a print, with no queue, the file's button is disabled and says why", btn.is_disabled() and btn.get_attribute("title") == "A print is running", btn.get_attribute("title"))
    P.close()
    P = fresh(b, 390, 844, tab="files", printing=True, queue_on=True)
    P.pg.wait_for_timeout(600)
    btn = P.pg.locator(".file-card .oui-btn").first
    btn.click()
    ok("1.198.17: ... with the queue, it opens «Add to the queue»", wait_until(lambda: P.pg.locator(".queue-add").count() == 1), P.pg.locator(".confirm-card").count())
    P.close()
    P = fresh(b, 390, 844, tab="controllo")
    # the reset's 44 px area grows right, up and down, never over the «+» beside it
    res = P.pg.evaluate("""() => {
      const bad = []; let n = 0;
      for (const reset of document.querySelectorAll('.tune-reset:not(.is-hidden)')) {
        reset.scrollIntoView({ block: 'center' });
        const r = reset.getBoundingClientRect(), plus = [...reset.parentElement.querySelectorAll('.tune-step')].pop();
        const p = plus.getBoundingClientRect(); n += 1;
        const mine = (x, y) => { const t = document.elementFromPoint(x, y); return t && (t === reset || reset.contains(t)); };
        const his = (x, y) => { const t = document.elementFromPoint(x, y); return t && (t === plus || plus.contains(t)); };
        const cy = r.top + r.height / 2;
        if (!mine(r.left + 38, cy) || !mine(r.left + r.width / 2, cy - 21) || !mine(r.left + r.width / 2, cy + 21)) bad.push('reset');
        if (!his(p.right - 2, p.top + p.height / 2)) bad.push('plus edge');
      }
      return { n, bad };
    }""")
    ok("1.198.17: the Tune reset answers a tap in a 44 px area and the «+» beside it keeps its edge (%d found)" % res["n"], res["n"] >= 1 and not res["bad"], res)
    P.close()
    # reduced motion: the pulses and the loading ring stand still (computed style, the rules sit in different files)
    P = fresh(b, 390, 844)
    P.pg.emulate_media(reduced_motion="reduce")
    names = P.pg.evaluate("""() => {
      const box = document.createElement('div');
      box.innerHTML = '<span class="ai-dot--alert"></span><span class="ai-dot--pulse"></span><div class="logs-hint--busy"><span class="oui-dot"></span></div><div class="klipper-state__ring"><svg><circle r="5"></circle></svg></div>';
      document.body.appendChild(box);
      const out = [...box.querySelectorAll('.ai-dot--alert, .ai-dot--pulse, .oui-dot, circle')].map((e) => getComputedStyle(e).animationName);
      box.remove();
      return out;
    }""")
    ok("1.198.17: with reduced motion the four pulses have no animation (computed)", names == ["none"] * 4, names)
    # the browser bar's colour is a #rrggbb in every look, even one made with color-mix()
    bars = {}
    for look in ("night", "material"):
        for mode in ("dark", "light"):
            P.pg.evaluate("([l, m]) => localStorage.setItem('ke_layout', JSON.stringify({ mode: m, look: l }))", [look, mode])
            P.pg.reload()
            P.pg.wait_for_timeout(1500)
            bars[look + "/" + mode] = P.pg.evaluate("() => document.querySelector('meta[name=theme-color]').getAttribute('content')")
    ok("1.198.17: the browser bar's colour is #rrggbb in Night and Tint, dark and light", all(re.fullmatch(r"#[0-9a-f]{6}", v or "") for v in bars.values()), bars)
    P.close()

    # 1.208.6: the windows of a small phone (320 px) show whole names and keep their buttons on the screen
    WHOLE = "(sel) => [...document.querySelectorAll(sel)].map((e) => [e.innerText, e.scrollWidth - e.clientWidth, e.scrollHeight - e.clientHeight, Math.round(innerHeight - e.getBoundingClientRect().bottom)])"
    whole = lambda sel: P.pg.evaluate(WHOLE, sel)
    fits = lambda r: len(r) > 0 and all(x[1] <= 1 and x[2] <= 2 for x in r)
    P = fresh(b, 320, 568, "files", spoolman_on=True)
    P.pg.locator(".file-card", has_text="Calibration").first.locator(".file-card__more").click(); P.pg.wait_for_selector(".file-action"); P.idle()
    P.pg.locator(".file-action").first.click(); P.pg.wait_for_selector(".file-details .dialog-title"); P.idle()
    r = whole(".file-details .dialog-title")
    ok("1.208.6: «Details» of a file at 320 px: the whole name", fits(r) and r[0][0].replace("\n", "").endswith(".gcode"), r)
    P.pg.keyboard.press("Escape"); P.idle()
    P.pg.locator(".file-card", has_text="Benchy").first.locator(".file-card__print, button:has-text('Print')").first.click(); P.pg.wait_for_selector(".confirm-overlay"); P.idle()
    P.pg.locator(".confirm-overlay button", has_text=re.compile("Change|spool")).first.click(); P.pg.wait_for_selector(".spool-choice"); P.idle()
    r = whole(".spool-choice .spool-facts__name")
    ok("... «Change spool»: the whole name and the number of every spool", fits(r) and all(re.search(r"#\d+$", x[0].strip()) for x in r), r)
    P.close()
    P = fresh(b, 320, 568, "files", locale="de-DE")
    P.pg.locator(".file-card", has_text="Benchy").first.locator(".file-card__more").click(); P.pg.wait_for_selector(".file-action"); P.idle()
    P.pg.locator(".file-action").first.click(); P.pg.wait_for_selector(".file-details__list dt"); P.idle()
    r = P.pg.evaluate("() => { const w = (s) => document.querySelector('.file-details__list' + s).getBoundingClientRect().width; return w(' dt') / w(''); }")
    ok("... the values of «Details» keep 45% of the width beside a long label (German)", r <= 0.56, r)
    P.close()
    P = fresh(b, 320, 568, "config")
    P.pg.locator(".cfg-row", has_text="printer.cfg").first.locator(".cfg-row__more").click(); P.pg.wait_for_selector(".file-action"); P.idle()
    P.pg.locator(".file-action", has_text="Move").click(); P.pg.wait_for_selector(".cfg-pick"); P.idle()
    r = P.pg.evaluate("() => { const c = document.querySelector('.sheet-overlay--folders .sheet-card').getBoundingClientRect(), f = document.querySelector('.sheet-overlay--folders .sheet-footer').getBoundingClientRect(); return [f.bottom, c.bottom, innerHeight]; }")
    ok("... «Move to…» for printer.cfg, with its warning: the buttons stay in the window", r[0] <= r[1] + 1 and r[1] <= r[2], r)
    P.close()
    P = fresh(b, 320, 568, printing=True, print_objects=[{"name": n, "center": [c, c], "polygon": [[c - 20, c - 20], [c + 20, c - 20], [c + 20, c + 20]]} for n, c in (("CUBE_ID_0_COPY_0", 100), ("BENCHY_ID_1_COPY_0", 200))])
    P.pg.locator("button", has_text="Exclude an object").first.click(); P.pg.wait_for_selector(".exclude-list__row"); P.idle()
    r = P.pg.evaluate("() => document.querySelector('.exclude-card .oui-btn-row').getBoundingClientRect().top - document.querySelector('.exclude-list').getBoundingClientRect().bottom")
    ok("... «Exclude an object»: the list does not touch the buttons", r >= 8, r)
    P.close()
    P = fresh(b, 320, 568, locale="ru-RU")
    open_drawer(P, "notifications")
    P.pg.locator("[data-add-rule=temp]").click(); P.pg.wait_for_selector("[data-rule-kind=temp]"); P.idle()
    P.pg.evaluate("() => { document.querySelector('.macro-group-edit__title').style.maxWidth = '150px'; }")   # a wider font than this one
    r = whole(".macro-group-edit__title")
    ok("... the title of an alert, or of a group of macros, goes below instead of ending with dots", fits(r), r)
    P.close()

    b.close()

print("\n%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
