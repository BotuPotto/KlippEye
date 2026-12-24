"""Accessibility checks (roadmap): on every page, in every page of the menu (and one level below) and in the print's
confirmation, at phone and computer width: every button, link, switch and tab has a name a screen reader can say,
every field a label, every picture an alt text, switches say whether they are on, no id is used twice.
Usage: a11y_test.py <html> <outdir> <port>"""
import json
import os
import re
import sys
import time
import urllib.request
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


CUR = [None]


def wait_until(fn, timeout=6.0, step=0.15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    return False


def errs(P):
    return [e for e in P.errors if "pageerror" in e or "console.error" in e]


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())




def gcodes():
    return state()["gcode_log"]


CHECK = r"""() => {
  const visible = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && !e.closest("[aria-hidden=true],[inert]"); };
  const name = (e) => {
    const label = e.getAttribute("aria-label") || e.getAttribute("title") || "";
    const by = (e.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean).map((id) => (document.getElementById(id) || {}).textContent || "").join(" ");
    const text = (e.innerText || "").trim() || e.textContent || e.value || "";
    const alt = [...e.querySelectorAll("img[alt]")].map((i) => i.alt).join(" ");
    let lab = "";
    if (e.id) { const l = document.querySelector('label[for="' + CSS.escape(e.id) + '"]'); if (l) lab = l.textContent; }
    const wrap = e.closest("label"); if (wrap) lab += wrap.textContent;
    return (label + by + text + alt + lab + (e.getAttribute("placeholder") || "")).trim();
  };
  const where = (e) => (e.className && typeof e.className === "string" ? "." + e.className.trim().split(/\s+/).slice(0, 2).join(".") : e.tagName.toLowerCase()) + (e.closest("[data-card]") ? " in " + e.closest("[data-card]").getAttribute("data-card") : "");
  const out = [];
  document.querySelectorAll("button, a[href], [role=button], [role=switch], [role=tab], [role=menuitem], [role=checkbox]").forEach((e) => { if (visible(e) && !name(e)) out.push(["no-name", where(e)]); });
  document.querySelectorAll("input:not([type=hidden]), select, textarea").forEach((e) => { if (visible(e) && !name(e)) out.push(["field-no-label", where(e)]); });
  document.querySelectorAll("img").forEach((e) => { if (visible(e) && !e.hasAttribute("alt")) out.push(["img-no-alt", where(e)]); });
  document.querySelectorAll("[role=switch], [role=checkbox]").forEach((e) => { if (visible(e) && !e.hasAttribute("aria-checked") && e.tagName !== "INPUT") out.push(["switch-no-state", where(e)]); });
  const ids = {}; document.querySelectorAll("[id]").forEach((e) => { ids[e.id] = (ids[e.id] || 0) + 1; });
  Object.entries(ids).forEach(([id, n]) => n > 1 && out.push(["duplicate-id", id]));
  if (!document.documentElement.lang) out.push(["no-lang", "html"]);
  // 1.201.17: card titles are headings
  document.querySelectorAll(".oui-card-title").forEach((e) => { if (visible(e) && e.tagName !== "H2") out.push(["card-title-no-h2", e.textContent]); });
  return out;
}
"""


# 1.201.17: who speaks to the page says the words on the button (WCAG 2.5.3), in every language
NAMES = r"""() => {
  const flat = (t) => t.replace(/\s+/g, " ").trim().toLowerCase();
  return [...document.querySelectorAll("button[aria-label], [role=button][aria-label]")].filter((e) => e.getClientRects().length && !e.closest("[aria-hidden=true],[inert]"))
    .map((e) => [flat(e.innerText || ""), e.getAttribute("aria-label")]).filter(([t, l]) => /[\p{L}\p{N}].*[\p{L}\p{N}]/u.test(t) && !flat(l).includes(t));
}"""


# 1.133.0: the design system's smallest text is 12 px (an SVG's text is measured as drawn, after its scale)
SMALL = r"""() => {
  const out = [];
  document.querySelectorAll("body *").forEach((e) => {
    const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    if (!r.width || !r.height || s.visibility === "hidden" || e.closest("[aria-hidden=true]")) return;
    let own = ""; for (const n of e.childNodes) if (n.nodeType === 3) own += n.textContent;
    if (!own.trim()) return;
    let px = parseFloat(s.fontSize);
    if (e instanceof SVGElement && e.getScreenCTM()) { const m = e.getScreenCTM(); px *= Math.hypot(m.a, m.b); }
    if (px < 11.95) out.push(own.trim().slice(0, 20) + " " + px.toFixed(1) + "px");
  });
  return out;
}"""


def check_here(P, where):
    problems = P.pg.evaluate(CHECK) + P.pg.evaluate(NAMES)
    ok("%s: every control has a name, every picture an alt, no duplicate ids" % where, not problems, problems[:8])
    small = P.pg.evaluate(SMALL)
    ok("1.133.0 %s: no text under 12 px" % where, not small, small[:8])
    return problems


def open_menu(P):
    P.pg.click('button[aria-label="Impostazioni"]')
    P.pg.wait_for_selector(".drawer")
    P.settle(500)


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    for w, hh in ((390, 844), (1440, 900)):
        P = Page(b, mock, w, hh)
        CUR[0] = P
        for tab in ("home", "controllo", "files", "config", "sistema"):
            P.goto(tab, 2600)
            check_here(P, "%d %s" % (w, tab))
            ones = P.pg.locator("h1").count()
            ok("1.201.17 %d %s: one level-one heading" % (w, tab), ones == 1, ones)
        if w == 390:
            # the menu: every page of its first level, and the ones inside AI monitor and Camera
            P.goto("home", 2000)
            open_menu(P)
            check_here(P, "menu")
            pages = [e.get_attribute("data-page") for e in P.pg.locator(".drawer .set-entry[data-page]").all()]
            for name in pages:
                P.goto("home", 1500)
                open_menu(P)
                P.pg.click('.drawer .set-entry[data-page="%s"]' % name)
                P.settle(900)
                check_here(P, "menu → " + name)
                subs = [e.get_attribute("data-page") for e in P.pg.locator(".drawer .set-entry[data-page]").all()]
                for sub in subs[:6]:
                    P.goto("home", 1500)
                    open_menu(P)
                    P.pg.click('.drawer .set-entry[data-page="%s"]' % name)
                    P.settle(700)
                    P.pg.click('.drawer .set-entry[data-page="%s"]' % sub)
                    P.settle(900)
                    check_here(P, "menu → %s → %s" % (name, sub))
            # a dialog: the print's confirmation
            P.goto("files", 2400)
            P.pg.locator(".file-card", has_text="Benchy").locator('button[aria-label="Avvia stampa"]').first.click()
            P.settle(1200)
            check_here(P, "print confirmation")
        ok("%d: no page errors" % w, not errs(P), errs(P)[:2])
        P.close()
    # 1.188.4: the editor's search panel is CodeMirror's own; its labels were 10.4 px
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("config", 1800)
    P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^printer.cfg$"))).first.locator(".cfg-row__main").click()
    P.pg.wait_for_selector(".screen--editor .cm-editor")
    P.pg.locator(".editor-search-btn").click()
    P.pg.wait_for_selector(".cm-search label")
    P.settle(400)
    small = P.pg.evaluate(SMALL)
    ok("1.188.4: the editor's search panel has no text under 12 px", not small, small[:8])
    check_here(P, "editor search panel")
    P.close()
    # 1.164.2: the pad shrinks on a 320 px phone; its step labels were about 11 px there
    P = Page(b, mock, 320, 640)
    CUR[0] = P
    P.goto("home", 2600)
    P.pg.wait_for_selector(".jog-pad svg text", state="attached", timeout=15000)
    sizes = P.pg.evaluate(
        """() => [...document.querySelectorAll(".jog-pad svg text")].map((t) => ({
          text: t.textContent, px: parseFloat(getComputedStyle(t).fontSize) * t.ownerSVGElement.getBoundingClientRect().width / 280 }))"""
    )
    small = [s for s in sizes if s["px"] < 12]
    ok("1.164.2: pad step labels at 320 px are 12 px or more", sizes and not small, small[:4] or "no labels")
    P.close()
    # 1.198.16: the layers are dialogs for the keyboard and for a screen reader
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 2200)
    pg = P.pg
    inside = "() => !!document.activeElement.closest('.confirm-overlay')"
    pg.locator('button[aria-label="Salva configurazione"]').focus()
    pg.keyboard.press("Enter")
    ok("1.198.16: the confirmation opens from the keyboard", wait_until(lambda: pg.locator(".confirm-overlay").count() == 1))
    pg.wait_for_timeout(500)
    ok("1.198.16: ... focus moves into it", pg.evaluate(inside), pg.evaluate("() => document.activeElement.outerHTML.slice(0, 80)"))
    for _ in range(7):
        pg.keyboard.press("Tab")
    ok("1.198.16: ... Tab stays inside", pg.evaluate(inside))
    for _ in range(7):
        pg.keyboard.press("Shift+Tab")
    ok("1.198.16: ... Shift+Tab stays inside", pg.evaluate(inside))
    pg.keyboard.press("Escape")
    ok("1.198.16: ... Escape closes it", wait_until(lambda: pg.locator(".confirm-overlay").count() == 0))
    ok("1.198.16: ... and focus goes back to the button", pg.evaluate("() => document.activeElement.getAttribute('aria-label') === 'Salva configurazione'"))
    LAYERS = [
        ("the power sheet", lambda: pg.click("button[aria-label='Alimentazione e servizi']"), ".sheet-overlay--power"),
        ("the temperature dialog", lambda: pg.locator(".heater-tile").first.click(), ".modal"),
        ("the confirmation", lambda: pg.click('button[aria-label="Salva configurazione"]'), ".confirm-overlay"),
    ]
    for name, opener, sel in LAYERS:
        opener()
        wait_until(lambda: pg.locator(sel).count() == 1)
        pg.wait_for_timeout(400)
        layer = pg.locator(sel)
        ok("1.198.16: %s is a modal dialog with a name" % name, layer.get_attribute("role") == "dialog" and layer.get_attribute("aria-modal") == "true" and bool(layer.get_attribute("aria-label")), layer.evaluate("e => e.outerHTML.slice(0, 160)"))
        pg.keyboard.press("Escape")
        wait_until(lambda: pg.locator(sel).count() == 0)
    ok("1.198.16: no page errors", not errs(P), errs(P)[:2])
    P.close()
    # 1.201.14: the live region of the messages is in the page before the first one
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("controllo", 2500)
    ok("1.201.14: no message yet, the region is already there", P.pg.locator("[role=status][aria-atomic=false]").count() == 1 and P.pg.locator(".toast").count() == 0)
    P.pg.evaluate("() => { window.__region = document.querySelector('[role=status][aria-atomic=false]'); }")
    mock.set(gcode_fail={"M117": "Unknown command"})
    box = P.pg.get_by_placeholder("Invia codice...")
    box.fill("M117 hi")
    box.press("Enter")
    ok("... a message arrives inside it", wait_until(lambda: P.pg.evaluate("() => document.querySelector('.toast') !== null && window.__region.contains(document.querySelector('.toast'))"), 8))
    P.close()
    # ------------------------------------------------------------------ 1.201.17: with the keyboard only
    FOCUS = r"""(e) => { const look = () => { const out = []; let n = e; for (let i = 0; i < 3 && n; i++, n = n.parentElement) { const s = getComputedStyle(n); out.push([s.outlineStyle, s.outlineWidth, s.boxShadow, s.borderColor].join("|")); } return out.join("#"); };
      e.blur(); const before = look(); e.focus(); const after = look(); const own = getComputedStyle(e); const native = own.outlineStyle === "auto"; e.blur(); return native || before !== after; }"""

    def keys(tab="home", w=390, **st):
        mock.reset()
        if st:
            mock.set(**st)
        P = Page(b, mock, w, 844)
        CUR[0] = P
        P.pg.emulate_media(reduced_motion="reduce")
        P.goto(tab, 2600)
        return P

    def unseen(P, where):
        P.pg.keyboard.press("Shift")  # focus() then counts as the keyboard's
        bad = []
        for e in P.pg.locator("input:not([type=hidden]):not([disabled]), textarea:not([disabled]), select:not([disabled])").all():
            if e.is_visible() and not e.evaluate(FOCUS):
                bad.append(e.evaluate("e => e.outerHTML.slice(0, 90)"))
        ok("1.201.17 (a) %s: every field shows where the focus is" % where, not bad, bad[:6])

    def said(since):
        return gcodes()[since:]

    def focus(P, loc):
        loc.scroll_into_view_if_needed()
        P.pg.keyboard.press("Shift")
        loc.focus()

    for tab in ("home", "controllo", "files", "config"):
        P = keys(tab)
        unseen(P, tab)
        P.close()
    P = keys("home")
    open_menu(P)
    unseen(P, "menu")
    P.close()

    # (b) the fan's lock and sliders
    P = keys("home")
    pg = P.pg
    lock = pg.locator(".fan-lock").first
    ok("1.201.17 (b) the fan's lock is in the Tab order", lock.evaluate("e => e.tabIndex === 0 && e.getAttribute('role') === 'switch'"))
    row = pg.locator(".fan-card").first
    slider = row.locator("[role=slider]")
    ok("... locked: − , + and the slider cannot be used", row.locator(".fan-step:disabled").count() == 2 and slider.get_attribute("aria-disabled") == "true")
    n = len(gcodes())
    if slider.count():
        focus(P, slider)
        pg.keyboard.press("ArrowRight")
        P.settle(500)
    ok("... locked: an arrow sends nothing", said(n) == [], said(n))
    focus(P, lock)
    pg.keyboard.press("Space")
    ok("... Space unlocks", wait_until(lambda: lock.get_attribute("aria-checked") == "true"))
    ok("... the slider is a slider with a name and its value", bool(slider.get_attribute("aria-label")) and slider.get_attribute("aria-valuenow") is not None and slider.get_attribute("aria-valuemax") == "100")
    ok("... the number box has a name", bool(row.locator(".fan-value__input").get_attribute("aria-label")))
    was = int(slider.get_attribute("aria-valuenow"))
    focus(P, slider)
    for _ in range(3):
        pg.keyboard.down("ArrowRight")
    P.settle(500)
    ok("... held arrow: the value moves, nothing is sent yet", said(n) == [] and int(slider.get_attribute("aria-valuenow")) == was + 3, (said(n), slider.get_attribute("aria-valuenow")))
    pg.keyboard.up("ArrowRight")
    ok("... let go: one command", wait_until(lambda: len(said(n)) == 1), said(n))
    P.settle(500)
    was, n = int(slider.get_attribute("aria-valuenow")), len(gcodes())
    focus(P, slider)
    pg.keyboard.down("ArrowRight")
    pg.keyboard.press("Shift")
    P.settle(400)
    ok("1.201.17: another key let go while an arrow is held sends nothing", said(n) == [], said(n))
    lock.evaluate("e => e.click()")  # the lock closes (as its timer does) while the arrow is still down
    ok("... the lock closes under a held arrow: the value goes back before the key is let go", wait_until(lambda: int(slider.get_attribute("aria-valuenow")) == was, 3), (was, slider.get_attribute("aria-valuenow")))
    pg.keyboard.up("ArrowRight")
    P.settle(500)
    ok("... and nothing is sent", said(n) == [], said(n))
    focus(P, lock)
    pg.keyboard.press("Space")
    wait_until(lambda: lock.get_attribute("aria-checked") == "true")
    focus(P, slider)
    pg.keyboard.down("ArrowRight")
    pg.keyboard.press("Tab")  # the focus leaves with the arrow still down
    ok("... leaving the slider with an arrow down sends the value once", wait_until(lambda: len(said(n)) == 1), said(n))
    pg.keyboard.up("ArrowRight")
    P.settle(500)
    ok("... only once", len(said(n)) == 1, said(n))
    # the lock closes while + has the focus: Tab goes on from the same place
    plus = row.locator(".fan-step").nth(1)
    focus(P, plus)
    lock.evaluate("e => e.click()")
    wait_until(lambda: plus.is_disabled())
    pg.keyboard.press("Tab")
    after = pg.evaluate("() => { const all = [...document.querySelectorAll('button, input, [tabindex]')]; const card = document.querySelector('.fan-card'); const a = document.activeElement; return [a.tagName, a.className, all.indexOf(a) > all.indexOf(card.querySelectorAll('.fan-step')[1])]; }")
    ok("1.201.17: the lock closes under the focus of +: Tab goes on from there", after[2], after)
    ok("1.201.17 (f) a fan shown as a reading is a progress bar with a name", pg.locator(".fan-row--readout [role=progressbar][aria-label][aria-valuenow]").count() >= 1)
    P.close()

    # (c) the pad
    P = keys("home", extra_commands=["PARK"])
    pg = P.pg
    sector = pg.locator('.jog-pad [data-jog="X+10"]')
    ok("1.201.17 (c) a ring sector is a button named «X +10»", sector.get_attribute("role") == "button" and sector.get_attribute("aria-label") == "X +10" and sector.get_attribute("tabindex") == "0", sector.evaluate("e => e.outerHTML.slice(0, 200)"))
    n = len(gcodes())
    focus(P, sector)
    pg.keyboard.down("Enter")
    pg.keyboard.down("Enter")  # the key's repeat
    pg.keyboard.up("Enter")
    P.settle(700)
    ok("... Enter moves once, a held key does not repeat", len([g for g in said(n) if "X10" in g.replace("+", "")]) == 1, said(n))
    ring = sector.evaluate("e => [getComputedStyle(e).strokeWidth, getComputedStyle(e).stroke]")
    ok("1.201.17: the sector with the focus has its ring", ring[0] == "3px" and ring[1] not in ("none", ""), ring)
    home = pg.locator(".jog-home")
    n = len(gcodes())
    focus(P, home)
    pg.keyboard.press("Enter")
    ok("... Enter on the home button homes all", wait_until(lambda: "G28" in said(n)), said(n))
    P.settle(500)
    ok("... once", said(n).count("G28") == 1, said(n))
    n = len(gcodes())
    home.evaluate("e => e.click()")  # a screen reader's activate: a click with no pointer and no key
    ok("1.201.17: a screen reader's activate on the home button homes all", wait_until(lambda: "G28" in said(n)), said(n))
    P.settle(500)
    n = len(gcodes())
    home.click()  # the pointer: down, up and the click that follows
    P.settle(800)
    ok("... a click with the mouse homes once", said(n).count("G28") == 1, said(n))
    n = len(gcodes())
    focus(P, home)
    pg.keyboard.down("Enter")
    pg.wait_for_timeout(150)
    pg.keyboard.press("Tab")  # the focus leaves before the hold is over
    pg.wait_for_timeout(800)
    pg.keyboard.up("Enter")
    ok("1.201.17: the focus leaves the home button under a held key: no PARK later, no homing", said(n) == [], said(n))
    box = home.bounding_box()
    pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    pg.mouse.down()
    pg.wait_for_timeout(100)
    sector.evaluate("e => e.focus()")  # something takes the focus under a finger's hold
    pg.wait_for_timeout(900)
    pg.mouse.up()
    P.settle(500)
    ok("1.201.17: a finger's hold goes on when the focus is taken: PARK, and lifting does not home", "PARK" in said(n) and "G28" not in said(n), said(n))
    focus(P, home)
    n = len(gcodes())
    pg.keyboard.down("Enter")
    pg.wait_for_timeout(900)
    pg.keyboard.up("Enter")
    ok("... held as long as the finger: PARK, not homing", wait_until(lambda: "PARK" in said(n)) and "G28" not in said(n), said(n))
    n = len(gcodes())
    home.evaluate("e => e.blur()")
    pg.keyboard.down("Enter")
    focus(P, home)
    pg.keyboard.up("Enter")
    P.settle(500)
    ok("... a key let go on it that was pressed elsewhere does nothing", said(n) == [], said(n))
    P.close()

    # one command for a key held down, on any button
    for what, tab, find in (("Extrude", "controllo", lambda pg: pg.get_by_role("button", name="Estrudi")),
                            ("Lower of the Z-offset", "home", lambda pg: pg.locator(".zoffset-adjust__btn").first),
                            ("a Z button", "home", lambda pg: pg.locator(".z-btn").first),
                            ("«Home X»", "home", lambda pg: pg.locator(".home-btn").first),
                            ("a macro", "controllo", lambda pg: pg.locator('[data-macro-card="calib"] .macro-split-run'))):
        macros = {"mode": "groups", "groups": [{"id": "calib", "name": "Calibrazioni", "color": "none", "show": {"standby": True, "printing": True, "paused": True}, "macros": ["PARK_TEST"]}]}
        P = keys(tab, ext_t=215.0, ext_target=215, printing="Lower" in what, **({"db": {"klippeye/settings": {"_t": 5, "language": "it", "macros": macros}}} if what == "a macro" else {}))
        pg = P.pg
        button = find(pg).first
        ok("1.201.17: %s is there" % what, wait_until(lambda: button.is_visible()))
        n = len(gcodes())
        focus(P, button)
        for _ in range(3):
            pg.keyboard.down("Enter")
            pg.wait_for_timeout(450)  # past the Z-offset's gathering of taps
        pg.keyboard.up("Enter")
        P.settle(800)
        ok("1.201.17: Enter held on %s sends one command" % what, len(said(n)) == 1, said(n))
        P.close()

    # (d) the colour wheel
    P = keys("home")
    pg = P.pg
    open_menu(P)
    pg.click('.drawer .set-entry[data-page="appearance"]')
    pg.locator('[data-accent="custom"]').click()
    wheel = pg.locator(".accent-wheel .color-wheel__disc")
    code = pg.locator(".accent-wheel .color-wheel__hex")
    ok("1.201.17 (d) the wheel is in the Tab order", wait_until(lambda: wheel.count() == 1 and wheel.get_attribute("tabindex") == "0"))
    focus(P, wheel)
    seen = [code.input_value()]
    for key in ("ArrowRight", "ArrowDown"):
        pg.keyboard.press(key)
        P.settle(200)
        seen.append(code.input_value())
    ok("... the arrows change the colour", len(set(seen)) == 3, seen)
    P.close()

    # (f) the other names
    P = keys("home")
    rows = P.pg.locator("[data-home-recent]")
    ok("1.201.17 (f) «Print» of a recent file says the file's name", rows.count() >= 1 and all(r.get_attribute("data-home-recent").split("/")[-1] in r.locator("button").get_attribute("aria-label") for r in rows.all()))
    P.close()
    P = keys("controllo")
    ok("1.201.17 (f) the 3D mesh is a picture with a name", P.pg.locator("canvas.mesh-canvas[role=img][aria-label]").count() == 1)
    P.close()
    P = keys("home", printing=True)
    P.close()
    P = keys("home", w=1440, printing=True)
    said_bars = P.pg.evaluate(BARS_SAID)
    ok("1.201.17: on the computer every bar tells how far it is", said_bars[0] >= 1 and not said_bars[1], said_bars)
    P.close()
    P = keys("sistema")
    wait_until(lambda: P.pg.locator(".stat-bar").count() > 0)
    said_bars = P.pg.evaluate(BARS_SAID)
    ok("1.201.17: the bars of System tell how far they are", said_bars[0] >= 1 and not said_bars[1], said_bars)
    P.close()
    P = keys("home", printing=True)
    ok("1.201.17 (f) the print's progress bar has role, value and name", P.pg.locator("[data-card] [role=progressbar][aria-label][aria-valuenow]").count() >= 1 and P.pg.locator(".oui-progress:not([role=progressbar])").count() == 0,
       P.pg.evaluate("() => [...document.querySelectorAll('.oui-progress:not([role=progressbar])')].map(e => e.parentElement.className)"))
    P.close()

    # (g) lists
    P = keys("home", mmu={"enabled": True, "is_homed": True, "num_gates": 2, "tool": -1, "gate": -1, "filament": "Unloaded", "action": "Idle", "gate_status": [1, 0], "gate_color": ["", ""], "gate_material": ["PLA", ""], "ttg_map": [0, 1]})
    ok("1.201.17 (g) the gates are buttons inside list items", P.pg.locator(".mmu-gates [role=listitem] > button.mmu-gate").count() == 2 and P.pg.locator("button[role=listitem]").count() == 0, P.pg.locator(".mmu-card").count())
    P.close()

    # the names that must hold the words one sees, the fields of the extruder, the help's text
    for w in (390, 1440):
        P = keys("home", w=w)
        ok("1.201.17 %d: the extruder's boxes are named by their caption" % w, P.pg.evaluate("""() => { const l = [...document.querySelectorAll('.preset-field__input')]; return l.length === 2 && l.every(e => { const id = e.getAttribute('aria-labelledby'); return id && document.getElementById(id).textContent === e.closest('.preset-field').querySelector('.oui-label').textContent; }); }""") or (w == 390 and P.pg.locator(".preset-field__input").count() == 0))
        P.close()
    P = keys("home")
    pg = P.pg
    open_menu(P)
    pg.click('.drawer .set-entry[data-page="ai"]')
    pg.locator(".drawer__help").click()
    pg.wait_for_selector(".help-sheet__body")
    ok("1.201.17: the help's title is a heading", pg.locator("h2.help-sheet__title").count() == 1)
    ok("1.201.17: the help's text can be scrolled with the keyboard", pg.locator(".help-sheet__body").get_attribute("tabindex") == "0")
    P.close()

    for page, sel in (("appearance", ".fn-section"), ("functions", ".fn-section")):
        P = keys("home")
        open_menu(P)
        P.pg.click('.drawer .set-entry[data-page="%s"]' % page)
        wait_until(lambda: P.pg.locator(".drawer " + sel).count() > 0)
        tags = P.pg.evaluate("(s) => [...document.querySelectorAll('.drawer ' + s)].map(e => e.tagName)", sel)
        ok("1.201.17: the sections of Settings → %s are headings" % page, tags and set(tags) == {"H2"}, tags)
        P.close()

    # the names hold the words one sees, in all 14 languages
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("home", 1200)
    for lang in "en it de fr es pt pl ru uk zh nl cs ja tr".split():
        bad = []
        for tab in ("home", "controllo"):
            P.pg.evaluate("([lang, tab]) => { localStorage.setItem('ke_lang', lang); localStorage.setItem('ke_current_tab', tab); }", [lang, tab])
            P.pg.reload()
            P.pg.wait_for_function("(l) => document.documentElement.lang === l && document.querySelectorAll('[data-card]').length > 0", arg=lang)
            if tab == "home":
                wait_until(lambda: P.pg.locator("[data-home-recent]").count() > 0)
            P.pg.wait_for_timeout(300)
            bad += P.pg.evaluate(NAMES)
        ok("1.201.17 %s: every button's name holds the words on it (Home, Control)" % lang, not bad, bad[:5])
    P.close()

    # finding 84: the system's high-contrast mode
    P = keys("home")
    pg = P.pg
    pg.emulate_media(forced_colors="active", reduced_motion="reduce")
    P.settle(300)
    colours = pg.evaluate("() => [getComputedStyle(document.querySelector('.fan-lock .oui-switch')).backgroundColor, getComputedStyle(document.querySelector('.fan-lock .oui-switch__knob')).backgroundColor, getComputedStyle(document.body).backgroundColor]")
    ok("1.201.17 forced colours: a switch is still seen (track and knob)", colours[0] not in (colours[2], "rgba(0, 0, 0, 0)") and colours[1] != colours[0], colours)
    ok("... the open tab has an outline", pg.evaluate("() => getComputedStyle(document.querySelector('.bottom-nav [aria-current], .bottom-nav [aria-selected=true], .bottom-nav .is-active')).outlineStyle") == "solid")
    ok("... a button has an edge", pg.evaluate("() => getComputedStyle(document.querySelector('.fan-step')).borderTopStyle") == "solid")
    kept = pg.evaluate("() => ['.slider__fill', '.slider__handle', '.fan-level .oui-progress__bar'].map(s => getComputedStyle(document.querySelector(s)).backgroundColor + '|' + getComputedStyle(document.querySelector(s)).backgroundImage)")
    ok("1.201.17 forced colours: a slider and a bar keep their colours", all(k != "rgba(0, 0, 0, 0)|none" and not k.startswith(colours[2] + "|none") for k in kept), kept)
    own = pg.evaluate("() => ['oui-progress', 'maintenance-row__bar', 'home-ai__bar', 'gcode-loading__bar', 'printer-tile__bar'].filter(c => { const e = document.createElement('div'); e.className = c; document.body.appendChild(e); const no = getComputedStyle(e).forcedColorAdjust !== 'none'; e.remove(); return no; })")
    ok("... and so do the bars of every kind", not own, own)
    P.close()
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
