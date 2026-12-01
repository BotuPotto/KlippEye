"""1.158.0: concentric radii. A rounded box inside a rounded box shares the corner's centre: inner radius = outer radius - border - gap.
When that value is under half the outer radius (a wide gap), the inner element keeps its own radius. Capsules and circles are left alone.
The test walks the pages on a 390 px phone and a 1280 px desktop and measures every corner that lies inside its parent's corner arc.
Usage: radii_test.py <html> <outdir> <port>"""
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
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:1500]) if (extra != "" and not cond) else ""), flush=True)


# For each visible element and each corner: the nearest ancestor with a rounded corner there. The corner counts when it lies inside the
# ancestor's corner arc (both gaps under the ancestor's radius) and the two gaps agree (a shared centre only exists then).
MEASURE_JS = r"""() => {
  const C = [['TopLeft', 'Top', 'Left', 1, 1], ['TopRight', 'Top', 'Right', -1, 1], ['BottomRight', 'Bottom', 'Right', -1, -1], ['BottomLeft', 'Bottom', 'Left', 1, -1]];
  const rad = (cs, k) => parseFloat(cs['border' + k + 'Radius']) || 0;
  const bad = []; let n = 0;
  const label = (el) => el.tagName.toLowerCase() + '.' + String(el.getAttribute('class') || '').trim().split(/\s+/).slice(0, 3).join('.');
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest('svg')) continue;
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect(); if (r.width < 6 || r.height < 6) continue;
    const half = Math.min(r.width, r.height) / 2;
    for (const [k, v, hz, sx, sy] of C) {
      const rc = rad(cs, k); if (rc <= 0 || rc >= half - 0.5) continue;      // square corner, capsule or circle
      let p = el.parentElement, pc = null;
      while (p && p !== document.body) { const ps = getComputedStyle(p); if (rad(ps, k) > 0 && ps.display !== 'contents') { pc = ps; break; } p = p.parentElement; }
      if (!p || !pc) continue;
      const pr = p.getBoundingClientRect(); const ph = Math.min(pr.width, pr.height) / 2;
      const R = rad(pc, k); if (R >= ph - 0.5) continue;                         // a capsule parent
      const bv = parseFloat(pc['border' + v + 'Width']) || 0, bh = parseFloat(pc['border' + hz + 'Width']) || 0;
      const dx = hz === 'Left' ? r.left - pr.left - bh : pr.right - r.right - bh;
      const dy = v === 'Top' ? r.top - pr.top - bv : pr.bottom - r.bottom - bv;
      if (dx < 0 || dy < 0 || Math.abs(dx - dy) > 2) continue;
      const Rin = R - Math.max(bv, bh);                                           // the arc of the padding edge
      if (dx >= Rin || dy >= Rin) continue;
      n += 1;
      const want = Rin - Math.min(dx, dy);
      if (want <= R / 2) continue;                                                // wide gap: the element keeps its own radius
      if (Math.abs(rc - want) > 1) bad.push(label(el) + ' ' + k + ' r=' + rc + ' want ' + Math.round(want * 10) / 10 + ' (in ' + label(p) + ' R=' + R + ' gap=' + Math.round(dx * 10) / 10 + ')');
    }
  }
  return { n, bad };
}"""


def walk(P, tag):
    res = P.pg.evaluate(MEASURE_JS)
    return res


def collect(b, w, h, tag):
    allbad, total = {}, 0
    for state in ({}, {"printing": True}):
        for tab in ("home", "controllo", "files", "config", "sistema"):
            mock.reset()
            if state:
                mock.set(**state)
            P = Page(b, mock, w, h, locale="en-US")
            P.goto(tab, 1800)
            P.settle(600)
            r = walk(P, tab)
            total += r["n"]
            for s in r["bad"]:
                allbad.setdefault(s, tab)
            # layers: the emergency-stop dialog, the power sheet, the printer switch and the AI badge
            if tab == "home" and not state:
                for sel in ('.header-btn--danger', '.header-btn[aria-label="Power and services"]', '.app-header__switch', '.ai-header-badge'):
                    try:
                        P.pg.locator(sel).first.click()
                        P.pg.wait_for_timeout(900)
                        P.settle(300)
                        r = walk(P, sel)
                        total += r["n"]
                        for s in r["bad"]:
                            allbad.setdefault(s, "layer " + sel)
                        P.pg.keyboard.press("Escape")
                        P.pg.wait_for_timeout(500)
                        if P.pg.locator(".oui-dialog, .oui-sheet, .oui-menu").count():
                            P.pg.reload()
                            P.pg.wait_for_timeout(1500)
                    except Exception as e:
                        print("skip layer", sel, str(e)[:100])
            # every settings page from the side menu
            if tab == "home" and not state:
                P.pg.locator(".header-btn--menu").click()
                P.pg.wait_for_selector(".drawer")
                P.pg.wait_for_timeout(700)
                pages = P.pg.evaluate("() => [...document.querySelectorAll('.drawer .set-entry[data-page]')].map(e => e.getAttribute('data-page'))")
                for pg in pages:
                    try:
                        P.pg.reload()
                        P.pg.wait_for_timeout(1500)
                        P.pg.locator(".header-btn--menu").click()
                        P.pg.wait_for_selector(".drawer")
                        P.pg.wait_for_timeout(600)
                        P.pg.locator('.drawer .set-entry[data-page="%s"]' % pg).click()
                        P.pg.wait_for_timeout(900)
                        P.settle(300)
                        r = walk(P, pg)
                        total += r["n"]
                        for s in r["bad"]:
                            allbad.setdefault(s, "settings/" + pg)
                    except Exception as e:
                        print("skip page", pg, str(e)[:100])
            P.ctx.close()
    return total, allbad


with sync_playwright() as pw:
    b = pw.chromium.launch()
    for w, h, tag in ((390, 844, "phone 390"), (1280, 900, "desktop 1280")):
        total, bad = collect(b, w, h, tag)
        print(tag, "corners measured:", total, "wrong:", len(bad), flush=True)
        for s, where in sorted(bad.items()):
            print("   ", where, s)
        ok("1.158.0: %s: more than 100 nested corners were measured" % tag, total > 100, total)
        ok("1.158.0: %s: every nested corner is concentric (inner = outer - border - gap, +-1 px)" % tag, not bad, list(bad.items())[:12])
    b.close()
print("%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
