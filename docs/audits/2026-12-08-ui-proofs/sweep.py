"""Audit sweep: every tab, several widths and print states; finds overlapping texts, texts cut or out of their box,
and saves a full-page picture with the problems outlined in red. Usage: sweep.py <html> <outdir> <port>"""
import json, os, re, sys
ROOT = __import__("os").path.abspath(__file__ + "/../../../..")  # the repository
sys.path.insert(0, ROOT + "/tests/ui")
from playwright.sync_api import sync_playwright
from lib import Mock, Page

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
src = open(ROOT + "/tests/ui/settings_audit.py").read()
AUDIT_JS = src.split('AUDIT_JS = r"""')[1].split('"""')[0]
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)

OVERLAP_JS = r"""
() => {
  const items = [];
  const clipOf = (el) => { let r = {l:-1e9,t:-1e9,r:1e9,b:1e9}; let n = el;
    while (n && n !== document.documentElement) { const s = getComputedStyle(n);
      if (s.overflowX !== 'visible' || s.overflowY !== 'visible') { const b = n.getBoundingClientRect(); r = {l:Math.max(r.l,b.left),t:Math.max(r.t,b.top),r:Math.min(r.r,b.right),b:Math.min(r.b,b.bottom)}; }
      n = n.parentElement; } return r; };
  const shown = (el) => { for (let n = el; n && n.nodeType === 1; n = n.parentElement) { const s = getComputedStyle(n);
      if (s.display === 'none' || s.visibility === 'hidden' || Number(s.opacity) < 0.05) return false; } return true; };
  const fixedOf = (el) => { for (let n = el; n && n.nodeType === 1; n = n.parentElement) { const p = getComputedStyle(n).position; if (p === 'fixed' || p === 'sticky') return n; } return null; };
  const add = (el, rect, text) => { const c = clipOf(el); const r = {l:Math.max(rect.left,c.l),t:Math.max(rect.top,c.t),r:Math.min(rect.right,c.r),b:Math.min(rect.bottom,c.b)};
    if (r.r - r.l < 2 || r.b - r.t < 2) return; items.push({el, r, text, fx: fixedOf(el)}); };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    const t = node.textContent.trim(); if (!t) continue;
    const el = node.parentElement; if (!el || el.closest('script,style,noscript,textarea,.cm-editor,option')) continue;
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'text' && !el.closest('text')) continue;
    if (!shown(el)) continue;
    const range = document.createRange(); range.selectNodeContents(node);
    for (const rect of range.getClientRects()) if (rect.width > 1 && rect.height > 1) add(el, rect, t.slice(0, 40));
  }
  for (const el of document.querySelectorAll('input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=range]),select')) if (shown(el)) { const b = el.getBoundingClientRect(); if (b.width > 2) add(el, b, '[field ' + (el.value || el.placeholder || '').slice(0,20) + ']'); }
  const found = [];
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
    const a = items[i], b = items[j];
    if (a.el === b.el && a.text === b.text) continue;
    if ((a.fx || null) !== (b.fx || null) && (a.fx || b.fx)) continue;   // a floating bar over the content
    const w = Math.min(a.r.r, b.r.r) - Math.max(a.r.l, b.r.l), hh = Math.min(a.r.b, b.r.b) - Math.max(a.r.t, b.r.t);
    if (w <= 1.5 || hh <= 1.5) continue;
    const small = Math.min((a.r.r-a.r.l)*(a.r.b-a.r.t), (b.r.r-b.r.l)*(b.r.b-b.r.t));
    if (w * hh < 0.12 * small) continue;
    found.push({a: a.text, b: b.text, box: {l: Math.min(a.r.l,b.r.l)+scrollX, t: Math.min(a.r.t,b.r.t)+scrollY, r: Math.max(a.r.r,b.r.r)+scrollX, b: Math.max(a.r.b,b.r.b)+scrollY},
      ca: (a.el.className && a.el.className.baseVal !== undefined ? a.el.className.baseVal : a.el.className || a.el.tagName).toString().slice(0,60),
      cb: (b.el.className && b.el.className.baseVal !== undefined ? b.el.className.baseVal : b.el.className || b.el.tagName).toString().slice(0,60)});
  }
  return found;
}
"""
MARK_JS = r"""
(boxes) => { document.querySelectorAll('.__audit_mark').forEach(e => e.remove());
  for (const b of boxes) { const d = document.createElement('div'); d.className = '__audit_mark';
    d.style.cssText = `position:absolute;left:${b.l-4}px;top:${b.t-4}px;width:${b.r-b.l+8}px;height:${b.b-b.t+8}px;border:3px solid #ff2d2d;border-radius:6px;z-index:2147483647;pointer-events:none;box-shadow:0 0 0 2px rgba(0,0,0,.6)`;
    document.body.appendChild(d); } }
"""
FOUR = {"klippeye/settings": {"motion": {"zMoves": "auto", "xyExtra": [50, 100], "zExtra": [50, 100]}}}
PHONE_TABS = ["home", "controllo", "files", "config", "sistema"]
SCENES = [
    ("p390-idle-4steps", 390, 2400, dict(db=FOUR), "it"),
    ("p390-idle", 390, 2400, {}, "it"),
    ("p390-print", 390, 2400, dict(printing=True, has_analysis=True), "it"),
    ("p390-pause", 390, 2400, dict(printing=True, paused=True), "it"),
    ("p320-print-4steps", 320, 2600, dict(printing=True, db=FOUR), "it"),
    ("p360-idle-de", 360, 2600, dict(db=FOUR), "de"),
    ("t800-idle", 800, 1800, dict(db=FOUR), "it"),
    ("d1280-idle", 1280, 800, dict(db=FOUR), "it"),
    ("d1280-print", 1280, 800, dict(printing=True), "it"),
    ("d1920-print", 1920, 1080, dict(printing=True), "it"),
]
report = {}
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name, w, hgt, state, lang in SCENES:
        mock.reset(); mock.set(**state)
        P = Page(b, mock, w, hgt, locale={"it": "it-IT", "de": "de-DE"}[lang])
        P.ctx.add_init_script("try{localStorage.setItem('ke_lang', %s)}catch(e){}" % json.dumps(lang))
        tabs = PHONE_TABS if w < 1100 else [0, 1, 2, 3, 4]
        P.goto("home", 2500)
        for tab in tabs:
            if isinstance(tab, int):
                P.pg.locator(".header-tabs button").nth(tab).click(); P.pg.wait_for_timeout(1500); label = "tab%d" % tab
            else:
                if tab != "home": P.goto(tab, 2500)
                label = tab
            P.settle(600)
            ov = P.pg.evaluate(OVERLAP_JS)
            other = [p for p in P.pg.evaluate(AUDIT_JS) if p["kind"] in ("text-cut", "text-overflows", "page-scrolls-sideways", "overlap", "tiny-text", "low-contrast")]
            key = f"{name}/{label}"
            report[key] = {"overlaps": [{k: v for k, v in o.items() if k != "box"} for o in ov], "other": other}
            P.pg.evaluate(MARK_JS, [o["box"] for o in ov])
            from PIL import Image
            full = os.path.join(out, f"{name}-{label}.png")
            P.pg.screenshot(path=full, full_page=True)
            im = Image.open(full)
            for i, o in enumerate(ov[:6]):
                bx = o["box"]; im.crop((max(0, int(bx["l"]) - 140), max(0, int(bx["t"]) - 120), min(im.size[0], int(bx["r"]) + 140), min(im.size[1], int(bx["b"]) + 120))).save(os.path.join(out, f"crop-{name}-{label}-{i}.png"))
            P.pg.screenshot(path=os.path.join(out, f"{name}-{label}.png"), full_page=True)
            print(key, len(ov), "overlaps", len(other), "other", flush=True)
        report[name + "/_errors"] = P.errors[:10]
        P.close()
    b.close()
json.dump(report, open(os.path.join(out, "report.json"), "w"), ensure_ascii=False, indent=1)
