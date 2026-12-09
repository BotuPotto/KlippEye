"""1.190.0: the password form tells what happened: a spinner while the request runs, a check and «Fatto» after a good one, a shake and
the danger outline on the field that is wrong. The backend is mocked (access_test.py has the real one).
Usage: password_feedback_test.py <html> <outdir> <port>"""
import json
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


def status(route):
    route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "enabled": True, "logged_in": True, "network_checks": True, "allowed_hosts": [], "min_length": 6}))


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    P = Page(b, mock, 390, 844)
    pg = P.pg
    pg.route("**/api/auth/status", status)
    state = {"code": 401, "delay": 0}

    def password(route):
        pg.wait_for_timeout(state["delay"])
        if state["code"] == 200:
            route.fulfill(status=200, content_type="application/json", body='{"ok":true}')
        else:
            route.fulfill(status=401, content_type="application/json", body='{"ok":false,"error":"password","message":"Password sbagliata"}')

    pg.route("**/api/auth/password", password)
    P.goto("home", 1500)
    pg.click('button[aria-label="Impostazioni"]')
    pg.wait_for_selector(".drawer")
    pg.wait_for_timeout(400)
    pg.click('.set-entry[data-page="access"]')
    pg.wait_for_selector("#access-current", timeout=8000)
    pg.wait_for_timeout(500)
    fields = lambda: (pg.fill("#access-current", "sbagliata"), pg.fill("#access-new", "nuova1234"), pg.fill("#access-repeat", "nuova1234"))
    button = pg.locator("[data-access-set]")

    fields()
    state["delay"] = 600
    button.click()
    pg.wait_for_timeout(200)
    ok("1.190.0: the button showed the spinner while waiting", button.get_attribute("aria-busy") == "true" and button.locator(".ke-spin").count() == 1, button.inner_html())
    pg.wait_for_timeout(1000)
    ok("1.190.0: a wrong current password shakes its field", pg.locator("label.set-field:has(#access-current)").get_attribute("data-shake") in ("odd", "even") and "is-invalid" in (pg.get_attribute("#access-current", "class") or ""))
    ok("... and the other fields stay still", pg.locator("label.set-field:has(#access-new)").get_attribute("data-shake") is None)
    ok("... the message stays", "Password sbagliata" in pg.inner_text(".drawer"))
    first = pg.locator("label.set-field:has(#access-current)").get_attribute("data-shake")
    state["delay"] = 0
    button.click()
    pg.wait_for_timeout(500)
    ok("... a second failure flips the attribute so the shake plays again", pg.locator("label.set-field:has(#access-current)").get_attribute("data-shake") not in (None, first))

    pg.fill("#access-repeat", "diversa")
    button.click()
    pg.wait_for_timeout(300)
    ok("1.190.0: a problem with the new password shakes the new field", pg.locator("label.set-field:has(#access-new)").get_attribute("data-shake") in ("odd", "even"))

    fields()
    state["code"] = 200
    button.click()
    pg.wait_for_timeout(600)
    ok("1.190.0: a good one shows a check and «Fatto»", "Fatto" in button.inner_text() and button.locator(".oui-morph__icon svg").count() == 1, button.inner_text())
    ok("... a good password after a wrong one clears the red outline", "is-invalid" not in (pg.get_attribute("#access-current", "class") or "") and "is-invalid" not in (pg.get_attribute("#access-new", "class") or ""))
    ok("... and the button is not faded while the check shows", button.is_enabled(), button.evaluate("e => e.outerHTML.slice(0, 200)"))
    pg.wait_for_timeout(2400)
    ok("... which goes back after 2 s", "Fatto" not in button.inner_text(), button.inner_text())
    ok("no page errors", not [e for e in P.errors if "pageerror" in e or ("console.error" in e and "401" not in e)], P.errors[:2])
    P.close()
    b.close()

print("FAILED: %s" % FAILS if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
