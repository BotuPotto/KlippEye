"""Opens every menu, drop-down, fold and sub-page (one at a time, from a fresh page) and reports what is new and wrong
after it opened: overlapping texts, text cut or out of its box, tiny text, sideways scroll, JS errors.
Usage: crawl.py <html> <outdir> <port> <mode: tabs|settings> <width>"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = __import__("os").path.abspath(__file__ + "/../../../..")  # the repository
sys.path.insert(0, ROOT + "/tests/ui")
from playwright.sync_api import sync_playwright
from lib import Mock, Page
html, out, port, mode, width = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], int(sys.argv[5])
os.makedirs(out, exist_ok=True)
sw = open(os.path.join(HERE, "sweep.py")).read()
OVERLAP_JS = sw.split('OVERLAP_JS = r"""')[1].split('"""')[0]
MARK_JS = sw.split('MARK_JS = r"""')[1].split('"""')[0].replace("position:absolute", "position:fixed")
AUDIT_JS = open(ROOT + "/tests/ui/settings_audit.py").read().split('AUDIT_JS = r"""')[1].split('"""')[0]
KINDS = ("text-cut", "text-overflows", "tiny-text", "page-scrolls-sideways", "low-contrast")
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
STATE = dict(db={"klippeye/settings": {"motion": {"zMoves": "auto", "xyExtra": [50, 100], "zExtra": [50, 100]}}},
             timelapse_on=True, queue_on=True, spoolman_on=True, extra_temps=True, extra_lights=True, extra_devices=True, shaketune=True)
TRIG = '[aria-haspopup], [aria-expanded="false"], .set-entry, .file-card__more'
SKIP = re.compile(r"Richiudi|Riapri|Arresto di emergenza|Elimina|Spegni|Riavvia|Annulla stampa")
LIST_JS = r"""
([sel, scope]) => { const root = document.querySelector(scope) || document.body;
  return [...root.querySelectorAll(sel)].map((e, i) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return { i, text: (e.getAttribute('aria-label') || e.innerText || e.className).toString().trim().replace(/\s+/g, ' ').slice(0, 60),
             shown: r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && !e.disabled }; }); }
"""
VIEW_OVERLAP = OVERLAP_JS.replace("+scrollX", "").replace("+scrollY", "")

def problems(P):
    ov = P.pg.evaluate(VIEW_OVERLAP)
    other = [p for p in P.pg.evaluate(AUDIT_JS) if p["kind"] in KINDS]
    return ov, other

def keyset(ov, other):
    return {("ov", o["a"], o["b"]) for o in ov} | {(p["kind"], p["text"][:60]) for p in other}

def fresh(b, tab):
    mock.reset(); mock.set(**STATE)
    P = Page(b, mock, width, 800 if width >= 1100 else 780, locale="it-IT")
    P.ctx.add_init_script("try{localStorage.setItem('ke_lang','it')}catch(e){}")
    P.goto(tab if width < 1100 else "home", 2200)
    if width >= 1100 and tab != "home":
        P.pg.locator(".header-tabs button").nth(["home", "controllo", "files", "config", "sistema"].index(tab)).click(); P.pg.wait_for_timeout(1200)
    return P

def open_settings(P, page=None):
    P.pg.locator('button[aria-label="Impostazioni"]').first.click(); P.pg.wait_for_selector(".drawer", timeout=5000); P.settle(500)
    if page:
        parent = {"camcal": "ai", "detector": "ai", "recordings": "ai"}.get(page)
        if parent:
            P.pg.locator('.drawer .set-entry[data-page="%s"]' % parent).first.click(); P.settle(700)
        P.pg.locator('.drawer .set-entry[data-page="%s"]' % page).first.click(); P.settle(800)

report = []
def run(b, tab, page, scope):
    P = fresh(b, tab)
    if page is not None: open_settings(P, page or None)
    base_ov, base_other = problems(P)
    base = keyset(base_ov, base_other)
    triggers = [t for t in P.pg.evaluate(LIST_JS, [TRIG, scope]) if t["shown"] and not SKIP.search(t["text"])]
    if page == "":   # the settings' first list: only its entries (their pages are crawled one by one)
        triggers = []
    print(f"{tab}/{page}: {len(triggers)} triggers", flush=True)
    P.close()
    for t in triggers:
        P = fresh(b, tab)
        try:
            if page is not None: open_settings(P, page or None)
            el = P.pg.locator(scope).first.locator(TRIG).nth(t["i"])
            el.scroll_into_view_if_needed(timeout=3000); el.click(timeout=3000); P.pg.wait_for_timeout(900); P.settle(300)
            ov, other = problems(P)
            new_ov = [o for o in ov if ("ov", o["a"], o["b"]) not in base]
            new_other = [p for p in other if (p["kind"], p["text"][:60]) not in base]
            name = re.sub(r"[^a-z0-9]+", "-", f"{width}-{tab}-{page or ''}-{t['i']}-{t['text']}".lower())[:90]
            if new_ov or new_other or P.errors:
                P.pg.evaluate(MARK_JS, [o["box"] for o in new_ov])
                P.pg.screenshot(path=os.path.join(out, name + ".png"))
            report.append({"where": f"{tab}/{page}", "trigger": t["text"], "overlaps": [(o["a"], o["b"], o["ca"][:30]) for o in new_ov],
                           "other": [(p["kind"], p["text"][:80], p["detail"][:40]) for p in new_other], "errors": P.errors[:3], "shot": name})
            print("  ", t["text"][:40], len(new_ov), len(new_other), len(P.errors), flush=True)
        except Exception as e:
            report.append({"where": f"{tab}/{page}", "trigger": t["text"], "fail": str(e)[:120]})
        P.close()

PAGES = ["printers", "functions", "macros", "motion", "materials", "camera", "ai", "camcal", "detector", "recordings",
         "notifications", "appearance", "language", "network", "access", "homeauto", "software"]
with sync_playwright() as pw:
    b = pw.chromium.launch()
    if mode == "tabs":
        for tab in ["home", "controllo", "files", "config", "sistema"]:
            run(b, tab, None, "body")
    else:
        for page in PAGES:
            run(b, "home", page, ".drawer")
    b.close()
json.dump(report, open(os.path.join(out, f"report-{mode}-{width}.json"), "w"), ensure_ascii=False, indent=1)
