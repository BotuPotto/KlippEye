"""1.166.0: Moonraker's announcements (/server/announcements/list, dismiss) on the System page.
Usage: announcements_test.py <html> <outdir> <port>"""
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

ENTRIES = [
    {"entry_id": "moonraker/a1", "url": "https://example.org/news/a1", "title": "Klipper needs a restart", "description": "x", "priority": "high", "date": 1764000000, "dismissed": False},
    {"entry_id": "klipper/b2", "url": "javascript:alert(1)", "title": "New probe docs", "description": "y", "priority": "normal", "date": 1763000000, "dismissed": False}]

with sync_playwright() as p:
    b = p.chromium.launch()
    for width in (390, 1280):
        tag = f"[{width}] "
        mock.reset(); mock.set(announcements=ENTRIES)
        P = Page(b, mock, width, 844 if width < 1000 else 800); P.goto("sistema", 1800)
        rows = P.pg.locator("[data-announcement]")
        ok("1.166.0: " + tag + "two rows with title and date", rows.count() == 2 and "Klipper needs a restart" in rows.first.inner_text() and "2025" in rows.first.inner_text(), rows.all_inner_texts())
        link = rows.first.locator("a")
        ok("1.166.0: " + tag + "Read opens the entry's address in a new tab", link.get_attribute("href") == ENTRIES[0]["url"] and link.get_attribute("target") == "_blank", link.get_attribute("href"))
        ok("1.174.1: " + tag + "an address that is not http(s) has no Read link", rows.nth(1).locator("a").count() == 0)
        ok("1.166.0: " + tag + "the high-priority entry puts a dot on the System tab", P.pg.locator("[data-announcement-dot]").count() >= 1)
        ov = P.pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ok("1.166.0: " + tag + "no horizontal overflow", ov <= 0, ov)
        P.pg.screenshot(path=f"{out}/announcements_{width}.png")
        rows.first.locator("[data-announcement-dismiss]").click(); P.pg.wait_for_timeout(1500)
        posts = [r["u"] for r in P.reqs if r["m"] == "POST" and "announcements" in r["u"]]
        ok("1.166.0: " + tag + "Dismiss posts the entry and the row leaves", posts == ["/server/announcements/dismiss?entry_id=moonraker%2Fa1"] and P.pg.locator("[data-announcement]").count() == 1, posts)
        ok("1.166.0: " + tag + "with the high entry gone the dot is gone", P.pg.locator("[data-announcement-dot]").count() == 0)
        P.close()

    mock.reset(); mock.set(announcements=ENTRIES)   # a 502 after the list is shown (Moonraker restarting) keeps the rows
    P = Page(b, mock, 390, 844); P.goto("sistema", 1800)
    mock.set(announcements_status=502); P.pg.locator("[data-announcement-dismiss]").first.click(); P.pg.wait_for_timeout(1500)   # the re-read after a dismiss gets the 502
    ok("1.166.0: a 502 after the list is shown keeps the rows", P.pg.locator("[data-announcement]").count() == 2)
    P.close()

    mock.reset(); mock.set(announcements=ENTRIES, role="guest")
    P = Page(b, mock, 390, 844); P.goto("sistema", 1800)
    ok("1.166.0: a guest sees the rows and no Dismiss", P.pg.locator("[data-announcement]").count() == 2 and P.pg.locator("[data-announcement-dismiss]").count() == 0)
    P.close()

    mock.reset(); mock.set(announcements=None)   # an older Moonraker: 404
    P = Page(b, mock, 390, 844); P.goto("sistema", 1800)
    ok("1.166.0: with a 404 the card and the dot are absent", P.pg.locator("[data-announcement]").count() == 0 and P.pg.locator("[data-announcements-card]").count() == 0 and P.pg.locator("[data-announcement-dot]").count() == 0)
    P.close()

    # 1.198.0: Moonraker's own warnings, a component that did not load, the Raspberry's power, an update's anomalies
    mock.reset(); mock.set(moonraker_warnings=["Unparsed config section [update_manager gone_plugin] detected."], failed_components=["gone_plugin"],
                           throttled={"bits": (1 << 16) | (1 << 18), "flags": ["Previously Under-Volted", "Previously Throttled"]}, update_anomalies=["Unofficial remote url detected"])
    P = Page(b, mock, 390, 844); P.goto("sistema", 1800)
    rows = P.pg.locator("[data-host-warning]")
    texts = rows.all_inner_texts()
    ok("1.198.0: Moonraker's warning, the failed component and two past Raspberry problems are listed", rows.count() == 4 and "gone_plugin]" in texts[0] and "gone_plugin" in texts[1] and P.pg.locator('[data-host-warning="throttled-16"]').count() == 1, texts)
    ok("... a Moonraker warning puts the dot on the System tab", P.pg.locator("[data-announcement-dot]").count() >= 1)
    ok("... the update row says Moonraker's anomaly", "Unofficial remote url detected" in " ".join(P.pg.locator("[data-update-note]").all_inner_texts()))
    P.close()
    mock.reset(); mock.set(throttled={"bits": 1 << 16, "flags": ["Previously Under-Volted"]})
    P = Page(b, mock, 390, 844); P.goto("sistema", 1800)
    ok("... a past under-voltage alone shows its row and no dot", P.pg.locator("[data-host-warning]").count() == 1 and P.pg.locator("[data-announcement-dot]").count() == 0)
    P.close()
    mock.reset(); mock.set(throttled={"bits": 1, "flags": ["Under-Voltage Detected"]})
    P = Page(b, mock, 390, 844); P.goto("home", 1800)
    ok("... an under-voltage now puts the dot on the System tab from the Home page", P.pg.locator("[data-announcement-dot]").count() >= 1)
    P.close()
    mock.reset()
    P = Page(b, mock, 390, 844); P.goto("sistema", 1800)
    ok("... with nothing to say the card is absent", P.pg.locator("[data-host-warnings]").count() == 0)
    P.close()
    b.close()
print("%d failed" % len(FAILS)); sys.exit(1 if FAILS else 0)
