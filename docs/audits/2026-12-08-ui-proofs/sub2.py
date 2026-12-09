"""Opens menus and dialogs, checks overlaps and cut text, saves pictures. Usage: layers.py <html> <outdir> <port>"""
import json, os, sys, re
ROOT = __import__("os").path.abspath(__file__ + "/../../../..")  # the repository
sys.path.insert(0, ROOT + "/tests/ui")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright
from lib import Mock, Page
html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
sw = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sweep.py")).read()
OVERLAP_JS = sw.split('OVERLAP_JS = r"""')[1].split('"""')[0]
MARK_JS = sw.split('MARK_JS = r"""')[1].split('"""')[0]
src = open(ROOT + "/tests/ui/settings_audit.py").read()
AUDIT_JS = src.split('AUDIT_JS = r"""')[1].split('"""')[0]
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FOUR = {"klippeye/settings": {"motion": {"zMoves": "auto", "xyExtra": [50, 100], "zExtra": [50, 100]}}}

def click(P, sel, text=None):
    loc = P.pg.locator(sel, has_text=text) if text else P.pg.locator(sel)
    loc.first.click(timeout=4000); P.pg.wait_for_timeout(900); P.settle(300)

OPEN = lambda P: (P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^printer.cfg$"))).first.locator(".cfg-row__main").click(), P.pg.wait_for_timeout(2000))
ACTIONS = [
    ("config", "cfg-editor", lambda P: OPEN(P)),
    ("config", "cfg-editor-menu", lambda P: (OPEN(P), click(P, '.editor-sections-btn'))),
    ("config", "cfg-editor-search", lambda P: (OPEN(P), click(P, '.editor-search-btn'))),
    ("config", "cfg-versions", lambda P: (OPEN(P), click(P, '.editor-sections-btn'), click(P, '[data-editor-versions]'))),
    ("config", "cfg-editor-dirty", lambda P: (OPEN(P), P.pg.locator('.cm-content').click(), P.pg.keyboard.type('# x'), P.pg.wait_for_timeout(500))),
]
report = {}
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for w, lang in ((320, "it"), (390, "it"), (1280, "it")):
        for tab, name, act in ACTIONS:
            mock.reset(); mock.set(db=FOUR, timelapse_on=True, queue_on=True)
            P = Page(b, mock, w, 780 if w < 1100 else 800, locale={"it": "it-IT", "de": "de-DE"}[lang])
            P.ctx.add_init_script("try{localStorage.setItem('ke_lang', %s)}catch(e){}" % json.dumps(lang))
            P.goto(tab, 2500)
            key = f"{w}{lang}-{name}"
            try:
                                act(P)
            except Exception as e:
                report[key] = {"error": str(e)[:150]}; P.close(); continue
            ov = P.pg.evaluate(OVERLAP_JS)
            other = [p for p in P.pg.evaluate(AUDIT_JS) if p["kind"] in ("text-cut", "text-overflows", "page-scrolls-sideways", "tiny-text")]
            report[key] = {"overlaps": [{k: v for k, v in o.items() if k != "box"} for o in ov], "other": other, "errors": P.errors[:5]}
            P.pg.evaluate(MARK_JS, [o["box"] for o in ov])
            P.pg.screenshot(path=os.path.join(out, key + ".png"))
            print(key, len(ov), len(other), flush=True)
            P.close()
    b.close()
json.dump(report, open(os.path.join(out, "report.json"), "w"), ensure_ascii=False, indent=1)
