"""1.165.0: Klipper's configuration warnings (configfile.warnings) on the Config page.
Usage: config_warnings_test.py <html> <outdir> <port>"""
import sys, os
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" else ""))

MESSAGE = "Option 'max_accel_to_decel' in section 'printer' is deprecated."
WARNING = [{"type": "deprecated_option", "message": MESSAGE, "section": "printer", "option": "max_accel_to_decel"}]
# [printer] is in a file that printer.cfg includes with a pattern, as on many printers
TREE = {"dirs": {"macros": 1}, "files": {
    "printer.cfg": {"size": 60, "modified": 1, "content": "[include macros/*.cfg]\n[stepper_x]\nstep_pin: PB13\n"},
    "macros/base.cfg": {"size": 60, "modified": 1, "content": "# base\n\n[printer] # the machine\n\nkinematics: corexy\nmax_accel_to_decel: 1000\n"}}}

with sync_playwright() as p:
    b = p.chromium.launch()
    for width in (390, 1280):
        tag = f"[{width}] "
        mock.reset(); mock.set(cfg=TREE, config_warnings=WARNING)
        P = Page(b, mock, width, 844 if width < 1000 else 800); P.goto("config", 1500)
        rows = P.pg.locator("[data-config-warning]")
        ok("1.165.0: " + tag + "one warning row with Klipper's message", rows.count() == 1 and MESSAGE in rows.first.inner_text(), rows.all_inner_texts())
        ok("1.165.0: " + tag + "the row names the file that holds [printer] and its line", "macros/base.cfg:3" in rows.first.inner_text(), rows.first.inner_text())
        ok("1.165.0: " + tag + "the Config tab carries the count", P.pg.locator("[data-config-badge='1']").count() >= 1)
        ov = P.pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ok("1.165.0: " + tag + "no horizontal overflow", ov <= 0, ov)
        rows.first.locator("button").click(); P.pg.wait_for_selector(".screen--editor .cm-editor, .desk-editor .cm-editor"); P.pg.wait_for_timeout(700)
        head = P.pg.evaluate("() => { const v = CM.EditorView.findFromDOM(document.querySelector('.cm-editor')); return [v.state.doc.toString().slice(0, 9), v.state.doc.lineAt(v.state.selection.main.head).number]; }")
        ok("1.165.0: " + tag + "Open puts the editor on the [printer] section", head == ["# base\n\n[", 3], head)
        P.pg.screenshot(path=f"{out}/editor_{width}.png")
        P.close()

    # three warnings in one section: the files are read once for all of them, not once each
    mock.reset(); mock.set(cfg=TREE, config_warnings=WARNING + [dict(WARNING[0], option="a", message="Option 'a' is deprecated."), dict(WARNING[0], option="b", message="Option 'b' is deprecated.")])
    P = Page(b, mock, 390, 844); reads = []
    P.pg.on("request", lambda r: reads.append(r.url) if "/server/files/content" in r.url else None)
    P.goto("config", 2500)
    ok("1.165.0: three warnings of one section: three rows, one file read each (printer.cfg, macros/base.cfg)", P.pg.locator("[data-config-warning]").count() == 3 and len(reads) == 2, reads)
    P.close()

    # a warning with no section: the row is there, with no file and no Open button
    mock.reset(); mock.set(cfg=TREE, config_warnings=[{"type": "other", "message": "Something is odd."}])
    P = Page(b, mock, 390, 844); P.goto("config", 1500)
    r = P.pg.locator("[data-config-warning]")
    ok("1.165.0: a warning with no section shows its message and no Open button", r.count() == 1 and "Something is odd." in r.inner_text() and r.locator("button").count() == 0, r.all_inner_texts())
    P.close()

    # Klipper restarts: the list is read again when it is ready
    mock.reset(); mock.set(cfg=TREE, config_warnings=WARNING)
    P = Page(b, mock, 390, 844); P.goto("config", 1500)
    mock.set(webhooks="startup", webhooks_msg="restarting"); P.pg.wait_for_timeout(6000)
    mock.set(webhooks="ready", webhooks_msg="", config_warnings=[dict(WARNING[0], message="Option 'new' is deprecated.")]); P.pg.wait_for_timeout(9000)
    ok("1.165.0: after a Klipper restart the list is read again", "Option 'new' is deprecated." in " ".join(P.pg.locator("[data-config-warning]").all_inner_texts()), P.pg.locator("[data-config-warning]").all_inner_texts())
    P.close()

    mock.reset(); mock.set(cfg=TREE, config_warnings=WARNING)
    P = Page(b, mock, 390, 844); P.goto("config", 1200)
    P.pg.screenshot(path=f"{out}/warnings_390.png")
    P.close()

    mock.reset(); mock.set(config_warnings=[])
    P = Page(b, mock, 390, 844); P.goto("config", 1200)
    ok("1.165.0: with no warnings the card and the badge are absent", P.pg.locator("[data-config-warning]").count() == 0 and P.pg.locator("[data-config-badge]").count() == 0)
    ok("1.165.0: the files list is still there", P.pg.locator(".cfg-row").count() > 0)
    P.close()

    mock.reset()   # an answer without `warnings` (an older Klipper)
    P = Page(b, mock, 390, 844); P.goto("config", 1200)
    ok("1.165.0: an answer with no `warnings` shows no card and no error", P.pg.locator("[data-config-warning]").count() == 0 and P.pg.locator(".cfg-row").count() > 0)
    P.close()
    b.close()
print("%d failed" % len(FAILS)); sys.exit(1 if FAILS else 0)
