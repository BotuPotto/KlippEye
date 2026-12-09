import json, sys
ROOT = __import__("os").path.abspath(__file__ + "/../../../..")  # the repository
sys.path.insert(0, ROOT + "/tests/ui")
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw
from lib import Mock, Page
mock = Mock(ROOT + "/frontend/klippeye_frontend.html", 8961)
FOUR = {"klippeye/settings": {"motion": {"zMoves": "auto", "xyExtra": [50, 100], "zExtra": [50, 100]}}}
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for w in (390, 1280):
        mock.reset(); mock.set(db=FOUR)
        P = Page(b, mock, w, 900 if w < 1100 else 1000)
        P.ctx.add_init_script("try{localStorage.setItem('ke_lang','it')}catch(e){}")
        P.goto("home", 2600); P.settle(400)
        P.pg.add_style_tag(content="*{transition:none!important}")
        pad = P.pg.locator(".jog-pad").first; pad.evaluate("e => e.scrollIntoView({block: \"center\"})"); P.settle(400)
        bb = pad.bounding_box()
        groups = P.pg.evaluate("""() => { const g = {p: [], m: []}; for (const t of document.querySelectorAll('.jog-ring-num')) { const r = t.getBoundingClientRect(); g[t.textContent[0] === '+' ? 'p' : 'm'].push([r.left, r.top, r.right, r.bottom]); } return g; }""")
        path = f"ev/01-jog-overlap-{w}.png"
        P.pg.screenshot(path=path, clip={"x": bb["x"] - 12, "y": bb["y"] - 12, "width": bb["width"] + 24, "height": bb["height"] + 24}, scale="device")
        im = Image.open(path).convert("RGB"); d = ImageDraw.Draw(im)
        for k, boxes in groups.items():
            l = min(x[0] for x in boxes) - bb["x"] + 12 - 6; t = min(x[1] for x in boxes) - bb["y"] + 12 - 6
            r = max(x[2] for x in boxes) - bb["x"] + 12 + 6; bo = max(x[3] for x in boxes) - bb["y"] + 12 + 6
            d.rounded_rectangle([l, t, r, bo], radius=8, outline=(255, 45, 45), width=3)
        im = im.resize((im.size[0] * 2, im.size[1] * 2), Image.LANCZOS); im.save(path)
        P.close()
    b.close()
mock.stop()
