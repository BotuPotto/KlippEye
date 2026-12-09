"""Pictures for the audit: each problem outlined in red. Usage: evidence.py <outdir>"""
import json, os, sys
ROOT = __import__("os").path.abspath(__file__ + "/../../../..")  # the repository
sys.path.insert(0, ROOT + "/tests/ui")
from playwright.sync_api import sync_playwright
from lib import Mock, Page
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
mock = Mock(ROOT + "/frontend/klippeye_frontend.html", 8951)
FOUR = {"klippeye/settings": {"motion": {"zMoves": "auto", "xyExtra": [50, 100], "zExtra": [50, 100]}}}

MARK = r"""
([patterns, sel]) => {
  const boxes = [];
  const res = patterns.map((p) => new RegExp(p));
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    const t = n.textContent.trim(); if (!t) continue;
    if (!res.some((r) => r.test(t))) continue;
    const el = n.parentElement; const s = getComputedStyle(el);
    if (s.visibility === 'hidden' || el.closest('[data-presence="leaving"]')) continue;
    const r = el.getBoundingClientRect(); if (r.width < 2 || r.top > innerHeight * 3) continue;
    boxes.push({l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY});
  }
  if (sel) for (const el of document.querySelectorAll(sel)) { const r = el.getBoundingClientRect(); boxes.push({l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY}); }
  for (const b of boxes) { const d = document.createElement('div');
    d.style.cssText = `position:absolute;left:${b.l-4}px;top:${b.t-4}px;width:${b.r-b.l+8}px;height:${b.b-b.t+8}px;border:3px solid #ff2d2d;border-radius:6px;z-index:2147483647;pointer-events:none;box-shadow:0 0 0 2px rgba(0,0,0,.55)`;
    document.body.appendChild(d); }
  return boxes;
}
"""

def shot(b, name, w, h, state, tab="home", lang="it", before=None, patterns=(), sel=None, clip=None, scroll_to=None, pad=90):
    mock.reset(); mock.set(**state)
    P = Page(b, mock, w, h, locale="it-IT")
    P.ctx.add_init_script("try{localStorage.setItem('ke_lang', %s)}catch(e){}" % json.dumps(lang))
    P.goto(tab, 2600)
    if before: before(P)
    if scroll_to:
        P.pg.locator(scroll_to).first.scroll_into_view_if_needed(); P.pg.wait_for_timeout(400)
    P.settle(400)
    boxes = P.pg.evaluate(MARK, [list(patterns), sel])
    path = os.path.join(out, name + ".png")
    if clip == "full":
        P.pg.screenshot(path=path)
    elif clip:
        loc = P.pg.locator(clip).first
        bb = loc.bounding_box()
        sx, sy = P.pg.evaluate("() => [scrollX, scrollY]")
        P.pg.screenshot(path=path, full_page=True, clip={"x": max(0, bb["x"] + sx - 12), "y": max(0, bb["y"] + sy - 12), "width": min(w, bb["width"] + 24), "height": bb["height"] + 24})
    else:
        l = min(x["l"] for x in boxes); t = min(x["t"] for x in boxes); r = max(x["r"] for x in boxes); bt = max(x["b"] for x in boxes)
        P.pg.screenshot(path=path, full_page=True, clip={"x": max(0, l - pad), "y": max(0, t - pad), "width": min(w - max(0, l - pad), r - l + 2 * pad), "height": bt - t + 2 * pad})
    print(name, len(boxes), P.errors[:2], flush=True)
    P.close()

def click(sel, text=None):
    def f(P):
        loc = P.pg.locator(sel, has_text=text) if text else P.pg.locator(sel)
        loc.first.click(); P.pg.wait_for_timeout(1000)
    return f

with sync_playwright() as pw:
    b = pw.chromium.launch()
    shot(b, "01-jog-overlap-390", 390, 2400, dict(db=FOUR), sel=".jog-ring-num", clip=".jog-pad")
    shot(b, "01-jog-overlap-1280", 1280, 1000, dict(db=FOUR), sel=".jog-ring-num", clip=".jog-pad")
    shot(b, "03-ai-status-raw", 390, 844, dict(printing=True, has_analysis=True), before=click('.ai-badge, button:has-text("AI")'), patterns=[r"^scanning$"], pad=140)
    shot(b, "04-decimals-desktop", 1280, 800, dict(printing=True), patterns=[r"^0\.000$", r"^6,3 mm", r"^215°/220°"], clip="full")
    shot(b, "05-duration-ambiguous", 390, 1200, dict(printing=True), patterns=[r"^21:00$", r"^22:\d\d$", r"^45:11$"], pad=40)
    shot(b, "06-service-running", 390, 844, {}, before=click('button[aria-label="Alimentazione e servizi"]'), patterns=[r"• running"], pad=60)
    shot(b, "07-calibrate-english", 390, 2400, dict(db=FOUR), before=click("button", "Calibra"), patterns=[r"^Screws tilt calculate$", r"^Axis twist compensation"], pad=70)
    shot(b, "08-shaper-ticks-390", 390, 5000, {}, tab="controllo", patterns=[r"^×10³$", r"^5$"], sel=None, scroll_to=".shaper-chart", pad=60)
    shot(b, "08-shaper-ticks-320", 320, 5200, {}, tab="controllo", patterns=[r"^150$", r"^200 Hz$"], scroll_to=".shaper-chart", pad=60)
    shot(b, "10-next-prints-320", 320, 2400, {}, patterns=[r"\.gcode$|…"], sel=".home-next__name", clip=".home-next, [data-slot=next]")
    shot(b, "13-desktop-files-fold", 1280, 800, {}, before=click(".header-tabs button", "File"), patterns=[r"^Avvia stampa$"], clip="full")
    b.close()
mock.stop()
