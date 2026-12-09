import json, sys
ROOT = __import__("os").path.abspath(__file__ + "/../../../..")  # the repository
sys.path.insert(0, ROOT + "/tests/ui")
from playwright.sync_api import sync_playwright
from lib import Mock, Page
mock = Mock(ROOT + "/frontend/klippeye_frontend.html", 8941)
lay = {"collapsed": {}, "devices": {"phone": {"home": {"columns": {"main": ["movement", "temps", "camera", "ai", "heaters"]}}}}}
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name, w, h in (("portrait", 390, 844), ("landscape", 844, 390)):
        P = Page(b, mock, w, h)
        P.ctx.add_init_script("try{localStorage.setItem('ke_layout', %s)}catch(e){}" % json.dumps(json.dumps(lay)))
        P.goto("home", 2500); P.settle(500)
        print(name, P.pg.evaluate("() => [...document.querySelectorAll('[data-slot]')].map(e => e.dataset.slot)"))
        P.pg.screenshot(path=f"order-{name}.png")
        P.close()
    # another address of the same Raspberry: localhost instead of 127.0.0.1
    P = Page(b, mock, 390, 844)
    P.pg.goto("http://127.0.0.1:8941/"); P.pg.evaluate("(v) => localStorage.setItem('ke_layout', v)", json.dumps(lay))
    P.pg.goto("http://localhost:8941/"); P.pg.wait_for_timeout(2500)
    print("other address", P.pg.evaluate("() => [[...document.querySelectorAll('[data-slot]')].map(e => e.dataset.slot), localStorage.getItem('ke_layout')]"))
    P.close(); b.close()
mock.stop()
