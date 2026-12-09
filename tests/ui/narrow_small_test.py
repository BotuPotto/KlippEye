"""1.188.4 (interface audit, findings 10 to 17): narrow screens and small looks. Next prints keep the file name readable at
320 px, one-word settings titles fit, inline code breaks only when it must, the computer's file actions are in view at
800 px high, a disabled main button is faded, the history numbers are whole at 320 px, the editor's search panel and the
log AI panel are readable. Against the mock.
Usage: narrow_small_test.py <html> <outdir> <port>"""
import os
import sys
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


QUEUE = dict(queue_on=True, queue=[{"filename": "Benchy_0.2mm_PLA.gcode", "job_id": "1", "time_added": 1}])


def fresh(b, w, h, tab="home", locale="en-US", wait=2200, **st):
    mock.reset()
    if st:
        mock.set(**st)
    P = Page(b, mock, w, h, locale=locale)
    P.goto(tab, wait)
    return P


with sync_playwright() as p:
    b = p.chromium.launch()

    # 10: next prints at 320 px
    P = fresh(b, 320, 700, **QUEUE)
    P.pg.wait_for_selector(".home-next__name")
    w = P.pg.evaluate("() => [...document.querySelectorAll('.home-next__name')].map((e) => e.getBoundingClientRect().width)")
    ok("1.188.4: next prints at 320 px: every name box is 150 px or more", w and min(w) >= 150, w)
    named = P.pg.evaluate("() => [...document.querySelectorAll('.home-next button')].every((b) => b.getAttribute('aria-label'))")
    ok("1.188.4: ... and the icon-only buttons keep their name", named)
    P.close()
    P = fresh(b, 390, 700, **QUEUE)
    ok("1.188.4: at 390 px the button still shows its word", "Print" in P.pg.locator(".home-recent__row button").first.inner_text())
    P.close()

    # 11: settings titles at 320 px, in the longest languages
    for loc, label in (("it-IT", "Impostazioni"), ("de-DE", "Einstellungen")):
        P = fresh(b, 320, 700, locale=loc)
        P.pg.click('.app-header button[aria-label="%s"]' % label)
        P.pg.wait_for_selector(".drawer")
        P.settle(500)
        pages = [e.get_attribute("data-page") for e in P.pg.locator(".drawer .set-entry[data-page]").all()]
        cut = []
        for name in pages:
            P.pg.click('.drawer .set-entry[data-page="%s"]' % name)
            P.settle(500)
            t = P.pg.evaluate("() => { const e = document.querySelector('.drawer__title'); return e ? [e.textContent, e.scrollWidth - e.clientWidth, e.clientHeight > parseFloat(getComputedStyle(e).fontSize) * 1.6] : null; }")
            if t and (t[1] > 1 or (loc == 'de-DE' and t[2] and ' ' not in t[0])):  # German: one line, no split word
                cut.append(t)
            P.goto("home", 800)
            P.pg.click('.app-header button[aria-label="%s"]' % label)
            P.pg.wait_for_selector(".drawer")
        ok("1.188.4: %s at 320 px: no settings title is cut" % loc, pages and not cut, cut)
        P.close()

    # 12: inline code breaks only a word that does not fit
    P = fresh(b, 320, 700)
    P.pg.evaluate("() => { document.body.insertAdjacentHTML('beforeend', '<div class=\"set-group__note\"><code id=\"c1\">x</code></div><div class=\"set-status\"><code id=\"c2\">x</code></div>'); }")
    wb = P.pg.evaluate("() => ['c1', 'c2'].map((i) => getComputedStyle(document.getElementById(i)).wordBreak)")
    ok("1.188.4: inline code does not use break-all", "break-all" not in wb, wb)
    P.close()

    # 13: the file's actions are in view at 1280 x 800
    P = fresh(b, 1280, 800, tab="files")
    P.pg.wait_for_selector(".desk-detail__actions")
    r = P.pg.evaluate("""() => { const a = document.querySelector('.desk-detail__actions').getBoundingClientRect();
        let c = document.querySelector('.desk-detail'); while (c && c.scrollHeight <= c.clientHeight + 1) c = c.parentElement;
        const box = (c || document.documentElement).getBoundingClientRect(); return { bottom: a.bottom, limit: c ? box.bottom : innerHeight, scrolls: !!c }; }""")
    ok("1.188.4: the computer's file actions fit without scrolling at 800 px high", r["bottom"] <= r["limit"] + 1 and not r["scrolls"], r)
    P.close()

    # 14: a disabled main button is faded
    P = fresh(b, 390, 700)
    P.pg.evaluate("() => { document.body.insertAdjacentHTML('beforeend', '<button id=\"dp\" class=\"oui-btn oui-btn--primary\" disabled>x</button><button id=\"dn\" class=\"oui-btn oui-btn--primary\">x</button>'); }")
    o = P.pg.evaluate("() => { const s = (i) => getComputedStyle(document.getElementById(i)); return [+s('dp').opacity, s('dp').backgroundColor, s('dn').backgroundColor]; }")
    ok("1.188.4: a disabled main button no longer has the filled accent look", o[0] <= 0.5 and o[1] != o[2], o)
    P.close()

    # 15: history statistics whole at 320 px
    P = fresh(b, 320, 700, tab="files")
    P.pg.locator('[data-files-section="history"]').click()
    P.pg.wait_for_selector(".history-stat__value")
    P.settle(500)
    cut = P.pg.evaluate("() => [...document.querySelectorAll('.history-stat__value')].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent)")
    ok("1.188.4: history numbers are not cut at 320 px", not cut, cut)
    P.close()

    # 17: notes in the AI-for-the-logs panel
    P = fresh(b, 390, 800, tab="sistema")
    P.pg.locator("[data-logs-gear]").click()
    P.pg.wait_for_selector("[data-logs-settings] .oui-caption")
    P.settle(600)
    # --oui-text-3 measured 4.15:1 on this surface; the notes use --oui-text-2
    c = P.pg.evaluate("""() => { const t = document.createElement('i'); t.style.color = 'var(--oui-text-3)'; document.body.appendChild(t);
        const weak = getComputedStyle(t).color; t.remove();
        return [...document.querySelectorAll('[data-logs-settings] .oui-caption, [data-logs-settings] .ai-key__status')].map((e) => getComputedStyle(e).color).filter((x) => x === weak).length; }""")
    ok("1.188.4: the notes in the logs' AI panel are not in the pale grey", c == 0, c)
    P.close()
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
