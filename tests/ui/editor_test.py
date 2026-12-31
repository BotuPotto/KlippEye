"""Release 1.41.0 (roadmap 6c part 3): the text editor on CodeMirror 6. Line numbers and colours, the
[sections] folded / unfolded and listed (tap one to go there), the reference page of the section under the caret, search
and replace in CodeMirror's panel (in Italian), Annulla / Ripristina, and the comment bar of the earlier editor
(# in a config file, ; in G-code), Ctrl+S, Ctrl+/. Against the mock.
Usage: editor_test.py <html> <outdir> <port>"""
import json
import os
import urllib.request
import re
import sys
import time
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit
atexit.register(mock.stop)
FAILS = []
CUR = [None]

VIEW = "CM.EditorView.findFromDOM(document.querySelector('.screen--editor .cm-editor'))"


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def wait_until(fn, timeout=5.0, step=0.15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    return bool(fn())


def ref(text, a, b, mode, mark="#"):
    """The comment model: -> (new text, selection start, selection end, count) or None."""
    line_of = lambda off: text.count("\n", 0, off)
    first = line_of(a)
    last = line_of(b - 1) if (b > a and text[b - 1] == "\n") else line_of(b)
    lines = text.split("\n")
    block = lines[first:last + 1]
    filled = [l for l in block if l.strip()]
    has = lambda l: l.lstrip().startswith(mark)
    if mode == "toggle":
        mode = "uncomment" if filled and all(has(l) for l in filled) else "comment"
    count = 0
    new = []
    if mode == "comment":
        indent = min((len(l) - len(l.lstrip()) for l in filled), default=0)
        for l in block:
            if not l.strip():
                new.append(l)
                continue
            count += 1
            new.append(l[:indent] + mark + l[indent:])
    else:
        for l in block:
            if not has(l):
                new.append(l)
                continue
            count += 1
            lead = len(l) - len(l.lstrip())
            new.append(l[:lead] + l[lead + len(mark):])
    if count == 0:
        return None
    before = "\n".join(lines[:first])
    start = len(before) + (1 if first else 0)
    replaced = "\n".join(new)
    return "\n".join(lines[:first] + new + lines[last + 1:]), start, start + len(replaced), count


def offset(text, line, col):
    lines = text.split("\n")
    return sum(len(l) + 1 for l in lines[:line - 1]) + (len(lines[line - 1]) if col is None else col)


def value(P):
    return P.pg.evaluate("() => %s.state.doc.toString()" % VIEW)


def sel(P):
    return P.pg.evaluate("() => { const r = %s.state.selection.main; return [r.from, r.to]; }" % VIEW)


def select(P, a, b):
    P.pg.evaluate("([a, b]) => { const v = %s; v.focus(); v.dispatch({ selection: { anchor: a, head: b } }); }" % VIEW, [a, b])


def press(P, label):
    P.pg.locator(".editor-tools .oui-btn", has_text=re.compile("^" + label + "$")).click()
    P.pg.wait_for_timeout(150)


def status(P):
    return P.pg.locator(".editor-status").inner_text()


def focused(P):
    return P.pg.evaluate("() => %s.hasFocus" % VIEW)


def dirty(P):
    return P.pg.locator(".editor-title-row .oui-badge--warn").count() == 1


def errs(P):
    return [e for e in P.errors if "pageerror" in e or "console.error" in e]


def open_cfg(b, name="printer.cfg", w=390, h=844):
    mock.reset()
    P = Page(b, mock, w, h)
    CUR[0] = P
    P.goto("config", 1800)
    P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^" + re.escape(name) + "$"))).first.locator(".cfg-row__main").click()
    P.pg.wait_for_selector(".screen--editor .cm-editor")
    P.pg.wait_for_timeout(500)
    return P


with sync_playwright() as p:
    b = p.chromium.launch()

    # ------------------------------------------------------------------ it fits, on every phone
    for w, hh in ((390, 844), (360, 740), (320, 640)):
        P = open_cfg(b, w=w, h=hh)
        pg = P.pg
        ok(f"[{w}] CodeMirror with line numbers and the fold arrows", pg.locator(".cm-lineNumbers").count() == 1 and pg.locator(".cm-foldGutter").count() == 1)
        pg.evaluate("() => Promise.all(document.getAnimations().filter((a) => a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished))")  # the editor has finished coming in (1.134: a longer spring)
        row = [x for x in (e.bounding_box() for e in pg.locator(".editor-tools > *").all()) if x]
        ok(f"[{w}] the tools in one row, inside the screen, none over another, >= 40 px tall",
           len(row) >= 5 and len({round(x["y"]) for x in row}) == 1 and all(x["x"] >= 0 and x["x"] + x["width"] <= w + 0.5 and x["height"] >= 40 for x in row)
           and all(row[i]["x"] + row[i]["width"] <= row[i + 1]["x"] + 0.5 for i in range(len(row) - 1)), row)
        body = pg.locator(".editor-body").bounding_box()
        ok(f"[{w}] the text keeps room (>= 250 px)", body["height"] >= 250, body)
        ok(f"[{w}] no sideways scrolling", pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0)
        if w == 390:
            pg.screenshot(path=out + "/phone.png")
        ok(f"[{w}] no page errors", not errs(P), errs(P)[:2])
        P.close()

    # ------------------------------------------------------------------ colours, sections, folding, reference
    P = open_cfg(b)
    pg = P.pg
    original = value(P)
    ok("the file is in the editor", "[stepper_x]" in original, original[:80])
    ok("the caret is in the text when it opens", focused(P))
    colours = pg.evaluate("""() => { const c = (s) => { const e = [...document.querySelectorAll('.cm-line span')].find(e => e.textContent === s); return e ? getComputedStyle(e).color : null; };
        return { type: c('stepper_x'), key: c('step_pin'), comment: [...document.querySelectorAll('.cm-line span')].map(e => getComputedStyle(e).color).includes('rgb(106, 153, 85)') }; }""")
    ok("colours: the section's type, the key (a pin) and the comments each in their colour", colours["type"] == "rgb(78, 201, 176)" and colours["key"] == "rgb(220, 220, 170)" and colours["comment"], colours)
    pg.locator(".editor-sections-btn").click()
    pg.wait_for_selector(".oui-menu")
    items = pg.locator(".oui-menu .editor-section-item[data-section-line]")
    names = [t.split("\n")[0] for t in items.all_inner_texts()]
    ok("'Sezioni del file' lists every [section] with its line", len(names) >= 3 and names[0].startswith("[") and "riga" in items.first.inner_text(), names[:5])
    ok("... the menu is over the editor", pg.evaluate("() => { const m = document.querySelector('.oui-menu').getBoundingClientRect(); const e = document.elementFromPoint(m.x + m.width / 2, m.y + 20); return !!e.closest('.oui-menu'); }"))
    pg.screenshot(path=out + "/sections.png")
    target = items.nth(len(names) - 1)
    line = int(target.get_attribute("data-section-line"))
    target.click()
    pg.wait_for_timeout(300)
    caret_line = pg.evaluate("() => { const v = %s; return v.state.doc.lineAt(v.state.selection.main.head).number; }" % VIEW)
    ok("tapping one puts the caret on it (and it is on view)", caret_line == line and pg.locator(".cm-activeLine", has_text=names[-1]).count() == 1, (caret_line, line))
    pg.locator(".editor-sections-btn").click(); pg.wait_for_timeout(250)  # 1.101: the reference is in the ⋯ menu
    href = pg.locator(".editor-docs").get_attribute("href") or ""
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    ok("the reference button opens Klipper's page of the section under the caret", href.startswith("https://www.klipper3d.org/Config_Reference.html#"), href)
    select(P, offset(original, 4, 0), offset(original, 4, 0))
    pg.wait_for_timeout(200)
    pg.locator(".editor-sections-btn").click(); pg.wait_for_timeout(250)
    ok("... [stepper_x] is [stepper] there", pg.locator(".editor-docs").get_attribute("href").endswith("#stepper"), pg.locator(".editor-docs").get_attribute("href"))
    pg.locator(".oui-menu .editor-more-item", has_text="Chiudi tutte le sezioni").click()
    pg.wait_for_timeout(300)
    ok("'Chiudi tutte le sezioni': each section folds to its first line", pg.locator(".cm-foldPlaceholder").count() == 2 and pg.locator(".cm-line", has_text="step_pin").count() == 0, pg.locator(".cm-foldPlaceholder").count())
    pg.screenshot(path=out + "/folded.png")
    pg.locator(".editor-sections-btn").click()
    pg.locator(".oui-menu .editor-more-item", has_text="Apri tutte le sezioni").click()
    pg.wait_for_timeout(300)
    ok("... and 'Apri tutte' opens them", pg.locator(".cm-foldPlaceholder").count() == 0)
    pg.locator(".cm-foldGutter .cm-gutterElement .editor-fold-mark").filter(visible=True).first.click()
    pg.wait_for_timeout(200)
    ok("the arrow next to a [section] folds just that one", pg.locator(".cm-foldPlaceholder").count() == 1)
    ok("folding does not change the text", value(P) == original and not dirty(P))

    # ------------------------------------------------------------------ search and replace
    pg.evaluate("() => CM.unfoldAll(%s)" % VIEW)
    pg.locator(".editor-search-btn").click()
    ok("the search button opens CodeMirror's panel, in Italian", wait_until(lambda: pg.locator(".cm-search").count() == 1) and pg.locator(".cm-search input[name=search]").get_attribute("placeholder") == "Trova"
       and pg.locator(".cm-search button[name=replaceAll]").inner_text() == "sostituisci tutti", pg.locator(".cm-search").inner_text() if pg.locator(".cm-search").count() else "")
    pg.locator(".cm-search input[name=search]").press_sequentially("step_pin")
    pg.wait_for_timeout(300)
    ok("the matches are marked in the text", wait_until(lambda: pg.locator(".cm-searchMatch").count() >= 1), pg.locator(".cm-content").inner_text()[:200])
    pg.screenshot(path=out + "/search.png")
    pg.locator(".cm-search input[name=replace]").fill("STEP_PIN_X")
    pg.locator(".cm-search button[name=replaceAll]").click()
    pg.wait_for_timeout(300)
    ok("'sostituisci tutti' replaces every match (folded ones too)", "step_pin" not in value(P) and value(P).count("STEP_PIN_X") == original.count("step_pin") and dirty(P))
    pg.locator(".editor-tools button[aria-label=Annulla]").click()
    pg.wait_for_timeout(200)
    ok("Annulla takes the whole replacement back at once", value(P) == original, value(P)[:80])
    pg.keyboard.press("Escape")
    ok("Esc closes the panel", wait_until(lambda: pg.locator(".cm-search").count() == 0))
    ok("no page errors", not errs(P), errs(P)[:2])
    P.close()

    # ------------------------------------------------------------------ Annulla / Ripristina
    P = open_cfg(b)
    pg = P.pg
    orig = value(P)
    u = pg.locator(".editor-tools button[aria-label=Annulla]")
    r = pg.locator(".editor-tools button[aria-label=Ripeti]")
    ok("titles say the shortcuts", "Ctrl+Z" in u.get_attribute("title") and "Ctrl+Y" in r.get_attribute("title"))
    ok("nothing to undo or redo yet: both disabled", u.is_disabled() and r.is_disabled())
    end = len(orig)
    select(P, end, end)
    pg.keyboard.type("hello")
    pg.wait_for_timeout(200)
    ok("typing: 'Modificato', Annulla on, Ripristina off", dirty(P) and u.is_enabled() and r.is_disabled())
    u.click()
    pg.wait_for_timeout(200)
    ok("Annulla takes the whole word back at once", value(P) == orig, value(P)[-20:])
    ok("... the text keeps the focus (the keyboard of a phone stays up)", focused(P))
    ok("... back to the original: not 'Modificato' any more, Ripristina on", not dirty(P) and u.is_disabled() and r.is_enabled())
    r.click()
    pg.wait_for_timeout(200)
    ok("Ripristina puts the word back", value(P) == orig + "hello" and dirty(P))
    pg.keyboard.press("Control+z")
    ok("Ctrl+Z works too", wait_until(lambda: value(P) == orig))
    P.close()

    # ------------------------------------------------------------------ the comment bar
    P = open_cfg(b)
    pg = P.pg
    original = value(P)
    lines = original.split("\n")
    cases = [("the caret's line (nothing selected)", 2, 3, 2, 3), ("three lines", 1, 0, 3, None), ("a selection ending at the start of a line", 2, 0, 4, 0)]
    for name, l1, c1, l2, c2 in cases:
        cur = value(P)
        a, z = offset(cur, l1, c1), offset(cur, l2, c2)
        want = ref(cur, a, z, "comment")
        select(P, a, z)
        press(P, "Commenta")
        ok(f"comment: {name}: text as the model says", want and value(P) == want[0], value(P)[:120])
        ok(f"comment: {name}: the changed lines stay selected", want and sel(P) == [want[1], want[2]], (sel(P), want and want[1:3]))
        ok(f"comment: {name}: the text keeps the focus", focused(P))
        press(P, "Decommenta")
        ok(f"comment: {name}: Decommenta gives the original back exactly", value(P) == cur)
    ok("after all that the text is the original again and the file is not dirty", value(P) == original and not dirty(P))
    blank = next((i + 1 for i, l in enumerate(lines) if not l.strip()), None)
    if blank:
        select(P, offset(original, blank, 0), offset(original, blank, 0))
        press(P, "Commenta")
        ok("comment: a blank line -> nothing changes and it says so", value(P) == original and "Nessuna riga da commentare" in status(P), status(P))
    select(P, offset(original, 2, 0), offset(original, 2, 0))
    press(P, "Decommenta")
    ok("uncomment: a line without # -> nothing changes and it says so", value(P) == original and "Nessuna riga con #" in status(P), status(P))
    select(P, 0, offset(original, 4, None))
    press(P, "Commenta")
    ok("status: '4 righe commentate'", "4 righe commentate" in status(P), status(P))
    ok("the new comments are coloured as comments", pg.evaluate("() => [...document.querySelectorAll('.cm-line')].slice(0, 4).every(l => [...l.querySelectorAll('span')].some(s => getComputedStyle(s).color === 'rgb(106, 153, 85)'))"))
    pg.keyboard.press("Control+z")
    ok("Ctrl+Z takes the whole comment back in one step", wait_until(lambda: value(P) == original))
    pg.keyboard.press("Control+/")
    ok("Ctrl+/ comments the selected lines", wait_until(lambda: value(P) == ref(original, 0, offset(original, 4, None), "comment")[0]), value(P)[:80])
    pg.keyboard.press("Control+/")
    ok("Ctrl+/ again uncomments (toggle)", wait_until(lambda: value(P) == original))
    pg.keyboard.press("Control+/")
    pg.wait_for_timeout(150)
    pg.keyboard.press("Control+s")
    ok("Ctrl+S saves the file (and closes the phone's editor)", wait_until(lambda: any(g.startswith("UPLOAD:") for g in mock.gcode())) and wait_until(lambda: pg.locator(".screen--editor").count() == 0, 4), mock.gcode()[-2:])
    ok("no page errors", not errs(P), errs(P)[:2])
    P.close()

    # ------------------------------------------------------------------ G-code: ; and no sections
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    pg = P.pg
    card = pg.locator(".file-card").first
    box = card.bounding_box()
    pg.mouse.move(box["x"] + 40, box["y"] + 40)
    pg.mouse.down()
    pg.wait_for_selector(".sheet-overlay--actions")   # held until the menu is there: a slow page can see a timed release before its own 500 ms timer
    pg.mouse.up()
    pg.wait_for_timeout(500)
    pg.locator(".file-action", has_text="Editor").click()
    ok("[gcode] the G-code opens in CodeMirror", wait_until(lambda: pg.locator(".screen--editor .cm-editor").count() == 1, 6))
    pg.wait_for_timeout(400)
    if pg.locator(".editor-tools .editor-comment").count():
        cur = value(P)
        want = ref(cur, 0, offset(cur, 2, None), "comment", ";")
        select(P, 0, offset(cur, 2, None))
        press(P, "Commenta")
        ok("[gcode] Commenta puts ; (a # line is no comment in G-code)", want and value(P) == want[0], value(P)[:100])
        press(P, "Decommenta")
        ok("[gcode] Decommenta takes the ; off again", value(P) == cur)
    ok("[gcode] no sections, no reference button, no fold arrows", pg.locator(".editor-sections-btn").count() == 0 and pg.locator(".editor-docs").count() == 0 and pg.locator(".cm-foldGutter").count() == 0)
    colours = pg.evaluate("() => [...document.querySelectorAll('.cm-line span')].map(e => getComputedStyle(e).color)")
    ok("[gcode] commands coloured", "rgb(215, 186, 125)" in colours, colours[:6])
    pg.screenshot(path=out + "/gcode.png")
    P.close()

    # ------------------------------------------------------------------ 1.58: a long G-code (3.4 MB) opens editable and saves
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2200)
    pg = P.pg
    pg.locator(".file-card", has_text="Bracket").first.locator(".file-card__more").click()
    pg.wait_for_selector(".sheet-overlay--actions"); pg.wait_for_timeout(500)
    ok("[long gcode] the menu offers to edit it (no 'solo lettura')", "Leggi e modifica" in pg.locator(".file-action", has_text="Editor").inner_text(), pg.locator(".file-action", has_text="Editor").inner_text())
    pg.locator(".file-action", has_text="Editor").click()
    ok("[long gcode] it opens whole, editable, with Salva", wait_until(lambda: pg.locator(".screen--editor .cm-editor").count() == 1, 10) and pg.locator(".editor-save").count() == 1 and pg.locator(".screen--editor .oui-badge", has_text="Solo lettura").count() == 0 and len(value(P)) > 2000000, len(value(P)) if pg.locator(".cm-editor").count() else 0)
    pg.locator(".cm-content").click(); pg.keyboard.press("Control+Home"); pg.keyboard.type("; edited\n")
    ok("[long gcode] after a pause it is marked changed", wait_until(lambda: pg.locator(".screen--editor .oui-badge", has_text="Modificato").count() == 1, 3))
    pg.locator(".editor-save").click()
    ok("[long gcode] Salva uploads it to gcodes", wait_until(lambda: any(g.startswith("UPLOAD_GCODES:") for g in mock.gcode()), 10), mock.gcode()[-2:])
    ok("[long gcode] no page errors", not errs(P), errs(P)[:2])
    P.close()

    # ------------------------------------------------------------------ moonraker.conf: Moonraker's reference
    P = open_cfg(b, "moonraker.conf")
    P.pg.locator(".editor-sections-btn").click(); P.pg.wait_for_timeout(250)
    href = P.pg.locator(".editor-docs").get_attribute("href") if P.pg.locator(".editor-docs").count() else ""
    P.pg.keyboard.press("Escape"); P.pg.wait_for_timeout(200)
    ok("moonraker.conf: the reference is Moonraker's configuration page", href.startswith("https://moonraker.readthedocs.io/en/latest/configuration/"), href)
    # 1.63: «Salva e riavvia» restarts what the file belongs to
    btn = P.pg.locator('.editor-save[data-restarts]')
    ok("moonraker.conf: «Salva e riavvia» restarts Moonraker", btn.get_attribute("data-restarts") == "moonraker" and "Moonraker" in (btn.get_attribute("title") or ""), btn.get_attribute("data-restarts"))
    P.pg.locator(".cm-content").click(); P.pg.keyboard.type("#")
    btn.click()
    st = lambda: json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())
    ok("... saved, then the Moonraker service restarted (not SAVE_CONFIG)", wait_until(lambda: ["services/restart", "moonraker"] in [list(a) for a in st()["actions"]], 8) and "SAVE_CONFIG" not in mock.gcode(), (st()["actions"][-2:], mock.gcode()[-3:]))
    P.close()
    P = open_cfg(b, "printer.cfg")
    btn = P.pg.locator('.editor-save[data-restarts]')
    ok("printer.cfg: it restarts Klipper", btn.get_attribute("data-restarts") == "klipper")
    P.pg.locator(".cm-content").click(); P.pg.keyboard.type("#")
    btn.click()
    ok("... with FIRMWARE_RESTART when nothing waits for SAVE_CONFIG", wait_until(lambda: ["printer/firmware_restart", ""] in [list(a) for a in st()["actions"]], 8) and "SAVE_CONFIG" not in mock.gcode(), (st()["actions"][-2:], mock.gcode()[-3:]))
    P.close()
    # 1.201.2: SAVE_CONFIG cut off (Klipper closing to restart) counts as sent: never sent a second time
    P = open_cfg(b, "printer.cfg")
    mock.set(pending={"probe": {"z_offset": 1.2}})
    cut = []
    P.pg.route(re.compile(r".*/printer/gcode/script"), lambda r: (cut.append(r.request.url), r.abort()))
    P.pg.locator(".cm-content").click(); P.pg.keyboard.type("#")
    P.pg.locator('.editor-save[data-restarts]').click()
    seen = lambda: P.pg.locator(".editor-status").count() and "riavvia ✓" in P.pg.locator(".editor-status").inner_text()
    ok("1.201.2: SAVE_CONFIG on a cut connection is one request, taken as sent", wait_until(lambda: cut) and wait_until(seen, 3) and len(cut) == 1, cut)
    P.close()

    # 1.198.14: a pull to refresh never throws away unsaved edits. First with the editor's layer open (the pull must not
    # start), then with the layer's class taken off so that only the hold (holdPage) stands in the way of the reload
    P = open_cfg(b, "printer.cfg")
    P.pg.evaluate("(t) => { const v = %s; v.dispatch({changes: {from: v.state.doc.length, insert: t}}); window.__marker = 1; }" % VIEW, "\n# unsaved edit")
    PULL = """() => new Promise((done) => { const el = document.querySelector('.editor-bar'); const r = el.getBoundingClientRect();
      const mk = (type, y) => { const t = new Touch({ identifier: 1, target: el, clientX: r.left + 150, clientY: y });
        return new TouchEvent(type, { bubbles: true, cancelable: true, touches: type === 'touchend' ? [] : [t], changedTouches: [t] }); };
      let pulling = false;
      el.dispatchEvent(mk('touchstart', r.top + 10));
      [40, 90, 150, 230, 300].forEach((dy, i) => setTimeout(() => { el.dispatchEvent(mk('touchmove', r.top + 10 + dy)); pulling = pulling || document.body.classList.contains('is-pulling'); }, 30 * (i + 1)));
      setTimeout(() => { el.dispatchEvent(mk('touchend', r.top + 310)); done(pulling); }, 250); })"""
    started = P.pg.evaluate(PULL)
    P.pg.wait_for_timeout(1200)
    ok("1.198.14: a pull down inside the open editor does not start", started is False and P.pg.evaluate("() => window.__marker === 1"), started)
    P.pg.evaluate("() => document.querySelector('.screen--editor').classList.remove('screen')")
    started = P.pg.evaluate(PULL)
    P.pg.wait_for_timeout(1200)
    ok("1.198.14: a pull past the threshold while unsaved changes hold the page does not reload", P.pg.evaluate("() => window.__marker === 1") and "# unsaved edit" in value(P), started)
    ok("... and says why", P.pg.locator(".toast, [class*=toast]", has_text="Pagina non ricaricata").count() >= 1)
    P.close()

    # 1.198.14: «restart Klipper anyway?» during a print is the dashboard's own question, not the browser's
    mock.reset()
    mock.set(printing=True)
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("config", 1800)
    native = []
    P.pg.on("dialog", lambda d: native.append(d.message))   # Playwright dismisses a dialog nobody handles
    P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^printer.cfg$"))).first.locator(".cfg-row__main").click()
    P.pg.wait_for_selector(".screen--editor .cm-editor")
    P.pg.wait_for_timeout(500)
    P.pg.locator(".cm-content").click(); P.pg.keyboard.type("#")
    P.pg.locator('.editor-save[data-restarts]').click()
    ok("1.198.14: restarting Klipper during a print opens the dashboard's confirm", wait_until(lambda: P.pg.locator(".confirm-card").count() == 1) and not native, native)
    P.pg.locator(".confirm-card .oui-btn:not(.oui-btn--primary)").click()
    wait_until(lambda: P.pg.locator(".confirm-card").count() == 0)
    st = lambda: json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())
    P.pg.wait_for_timeout(600)
    ok("... Cancel: Klipper is not restarted", ["printer/firmware_restart", ""] not in [list(a) for a in st()["actions"]] and "SAVE_CONFIG" not in mock.gcode())
    P.close()

    # ------------------------------------------------------------------ computer: the editor inline
    mock.reset()
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    P.goto("config", 2000)
    P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^printer.cfg$"))).first.locator(".cfg-row__main").click()
    ok("[desktop] the editor inline with CodeMirror", wait_until(lambda: P.pg.locator(".desk-editor .screen--inline .cm-editor").count() == 1))
    P.pg.wait_for_timeout(400)
    P.pg.screenshot(path=out + "/desktop.png")
    P.pg.locator(".editor-sections-btn").click()
    ok("[desktop] the sections menu opens", wait_until(lambda: P.pg.locator(".oui-menu .editor-section-item").count() >= 3))
    P.pg.keyboard.press("Escape")
    ok("[desktop] no page errors", not errs(P), errs(P)[:2])
    P.close()

    # ------------------------------------------------------------------ 1.123: Klipper in error or starting, the editor keeps its height
    for phase, msg, w, hgt, locale in (("error", "Option 'sensor_pin' in section 'extruder' must be specified\nOnce the underlying issue is corrected, use the\n\"RESTART\" command to reload the config", 1280, 720, "it-IT"),
                               ("startup", "Printer is not ready\nThe klippy host software is attempting to connect.  Please\nretry in a few moments.", 1280, 720, "it-IT"),
                               ("error", "Lost communication with MCU 'mcu'\nOnce the underlying issue is corrected, use the\n\"FIRMWARE_RESTART\" command to reset the firmware", 1100, 720, "de-DE")):
        mock.reset()
        mock.set(webhooks=phase, webhooks_msg=msg)
        P = Page(b, mock, w, hgt, locale=locale)
        CUR[0] = P
        P.goto("config", 2000)
        full = P.pg.evaluate("() => Math.round(document.querySelector('.klipper-state').getBoundingClientRect().height)")
        P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^printer.cfg$"))).first.locator(".cfg-row__main").click()
        wait_until(lambda: P.pg.locator(".desk-editor .cm-editor").count() == 1)
        P.pg.wait_for_timeout(500)
        sizes = P.pg.evaluate("() => [Math.round(document.querySelector('.klipper-state').getBoundingClientRect().height), Math.round(document.querySelector('.editor-body').getBoundingClientRect().height)]")
        ok("[desktop %s] a file open: the Klipper panel on one line (%s px, was %s), the editor tall (%s px)" % (phase, sizes[0], full, sizes[1]),
           P.pg.locator(".klipper-state--compact").count() == 1 and sizes[0] < 80 and sizes[1] > 300, sizes)
        ok("[desktop %s] ... the first line of Klipper's words is shown, the buttons are still there" % phase,
           msg.split("\n")[0] in P.pg.locator(".klipper-state__line").inner_text() and P.pg.locator(".klipper-state__actions button").count() >= 3)
        P.pg.locator("[data-klipper-more]").click()
        P.pg.wait_for_timeout(300)
        ok("[desktop %s] ... «Whole message» shows all of it" % phase, "RESTART" in P.pg.locator(".klipper-state__message").inner_text() if phase == "error" else "retry" in P.pg.locator(".klipper-state__message").inner_text())
        P.pg.screenshot(path=out + "/desktop_%s_%d.png" % (phase, w))
        P.pg.locator(".editor-close").click()
        ok("[desktop %s] ... the file closed: the full panel again" % phase, wait_until(lambda: P.pg.locator(".klipper-state--compact").count() == 0 and P.pg.locator(".klipper-state").count() == 1))
        ok("[desktop %s] no page errors" % phase, not [e for e in errs(P) if not re.search(r"status of (502|503)", e)], errs(P)[:2])
        P.close()

    # ------------------------------------------------------------------ 1.146.0: never overwrite newer text
    def upload_cfg(P, name, text):
        P.pg.evaluate("""async ([name, text]) => { const f = new FormData(); f.append('file', new Blob([text]), name); f.append('root', 'config'); await fetch('/server/files/upload', {method: 'POST', body: f}); }""", [name, text])

    def on_pi(name="printer.cfg"):
        return urllib.request.urlopen(mock.base + "/server/files/config/" + name).read().decode()

    def kept_versions(name="printer.cfg"):
        vers = json.loads(urllib.request.urlopen(mock.base + "/api/config/versions?path=" + name).read())["versions"]
        return [json.loads(urllib.request.urlopen(mock.base + "/api/config/versions/%s?path=%s" % (v["id"], name)).read())["content"] for v in vers]

    def type_at_end(P, text):
        P.pg.evaluate("(t) => { const v = %s; v.dispatch({changes: {from: v.state.doc.length, insert: t}}); }" % VIEW, text)

    BLOCK = "\n#*# <---------------------- SAVE_CONFIG ---------------------->\n#*# DO NOT EDIT THIS BLOCK OR BELOW. The contents are auto-generated.\n#*#\n#*# [probe]\n#*# z_offset = 1.234\n"
    P = open_cfg(b, "printer.cfg")
    first = P.pg.evaluate("() => %s.state.doc.toString()" % VIEW)
    P.pg.locator(".editor-close").click()
    wait_until(lambda: P.pg.locator(".screen--editor").count() == 0)
    newer = first + BLOCK
    upload_cfg(P, "printer.cfg", newer)           # Klipper's SAVE_CONFIG (or another browser) writes the file after the first read
    P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^printer.cfg$"))).first.locator(".cfg-row__main").click()
    P.pg.wait_for_selector(".screen--editor .cm-editor")
    P.pg.wait_for_timeout(500)
    ok("1.146.0: the editor opens the file as it is on the Pi now, not an earlier copy", P.pg.evaluate("() => %s.state.doc.toString()" % VIEW) == newer)
    P.close()

    # a second browser saves while this one has the file open: Save asks, and the other change is kept
    P = open_cfg(b, "printer.cfg")
    base = on_pi()
    type_at_end(P, "\n# tab A edit")
    other = base + "\n# saved by tab B"
    upload_cfg(P, "printer.cfg", other)
    P.pg.locator(".editor-save").first.click()
    ok("1.146.0: the file changed on the Pi since it was opened: Save asks first", wait_until(lambda: P.pg.locator(".confirm-card").count() == 1), P.pg.locator(".screen--editor").count())
    ok("... and nothing was uploaded yet", on_pi() == other and "tab A edit" not in on_pi())
    P.pg.locator(".confirm-card .oui-btn:not(.oui-btn--primary)").click()
    wait_until(lambda: P.pg.locator(".confirm-card").count() == 0)
    ok("... Cancel keeps the editor open with the text and leaves the Pi's copy alone", P.pg.locator(".screen--editor .cm-editor").count() == 1 and on_pi() == other)
    P.pg.locator(".editor-save").first.click()
    wait_until(lambda: P.pg.locator(".confirm-card").count() == 1)
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    ok("... Save anyway writes it", wait_until(lambda: "tab A edit" in on_pi()))
    ok("... and the Pi's text it replaced is kept in the versions", any("saved by tab B" in k for k in kept_versions()), kept_versions()[-1:] )
    ok("1.146.0: no page errors", not errs(P), errs(P)[:2])
    P.close()

    # Klipper wrote the SAVE_CONFIG block after the editor opened: saving anyway never drops it
    P = open_cfg(b, "printer.cfg")
    base = on_pi()
    type_at_end(P, "\n# my edit")
    upload_cfg(P, "printer.cfg", base + BLOCK)
    P.pg.locator(".editor-save").first.click()
    wait_until(lambda: P.pg.locator(".confirm-card").count() == 1)
    P.pg.locator(".confirm-card .oui-btn--primary").click()
    ok("1.146.0: Save anyway writes the edit and keeps the SAVE_CONFIG block Klipper added", wait_until(lambda: "# my edit" in on_pi()) and "z_offset = 1.234" in on_pi() and on_pi().count("SAVE_CONFIG ---") == 1, on_pi()[-300:])
    P.close()

    # nothing changed on the Pi: Save does not ask
    P = open_cfg(b, "printer.cfg")
    type_at_end(P, "\n# plain edit")
    P.pg.locator(".editor-save").first.click()
    ok("1.146.0: an unchanged file saves without a question", wait_until(lambda: "# plain edit" in on_pi()) and P.pg.locator(".confirm-card").count() == 0)
    P.close()

    # a system log opens in the editor for reading only
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("sistema", 2000)
    P.pg.locator(".log-row", has_text="klippy.log").first.locator("button", has_text="Apri").click()
    P.pg.wait_for_selector(".screen--editor .cm-editor")
    ok("1.146.0: a system log opens read-only: badge, no Save", P.pg.locator(".editor-title-row .oui-badge", has_text="Solo lettura").count() == 1 and P.pg.locator(".editor-save").count() == 0)
    P.close()
    # 1.198.14: two quick taps on two logs: the last one tapped opens, even when the first answers later
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.ctx.add_init_script("const f = window.fetch; window.fetch = (u, o) => /logs\\/content.*klippy/.test(String(u)) ? new Promise((r) => setTimeout(r, 1500)).then(() => f(u, o)) : f(u, o);")
    P.goto("sistema", 2000)
    P.pg.locator(".log-row", has_text="klippy.log").first.locator("button", has_text="Apri").click()
    P.pg.locator(".log-row", has_text="moonraker.log").first.locator("button", has_text="Apri").click()
    P.pg.wait_for_timeout(3500)
    ok("1.198.14: the second log tapped is the one open", P.pg.locator(".editor-title").inner_text() == "moonraker.log", P.pg.locator(".editor-title").all_inner_texts())
    P.close()

    # 1.201.13: Ctrl+S in the same instant as the first keystroke saves
    P = open_cfg(b, "printer.cfg")
    P.pg.evaluate("""() => { const v = %s; v.dispatch({ changes: { from: v.state.doc.length, insert: '# first key' }, userEvent: 'input.type' });
        v.contentDOM.dispatchEvent(new KeyboardEvent('keydown', { key: 's', code: 'KeyS', keyCode: 83, ctrlKey: true, bubbles: true, cancelable: true })); }""" % VIEW)
    ok("1.201.13: Ctrl+S right after the first keystroke saves", wait_until(lambda: "# first key" in on_pi()), on_pi()[:80])
    P.close()

    # 1.201.13: on a computer, a file renamed or deleted in the list takes the open editor with it
    def act(P, name, title):
        P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^" + re.escape(name) + "$"))).first.locator(".cfg-row__more").click()
        P.pg.wait_for_selector(".sheet-overlay--actions"); P.pg.wait_for_timeout(700)
        P.pg.locator(".sheet-overlay--actions .file-action", has_text=title).click(); P.pg.wait_for_timeout(500)

    def exists(name):
        try:
            on_pi(name)
            return True
        except Exception:
            return False

    mock.reset()
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    P.goto("config", 2000)
    upload_cfg(P, "notes.txt", "one")
    P.pg.reload(); P.pg.wait_for_timeout(2000)
    P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^notes.txt$"))).first.locator(".cfg-row__main").click()
    P.pg.wait_for_selector(".desk-editor .cm-editor"); P.pg.wait_for_timeout(500)
    act(P, "notes.txt", "Rinomina")
    P.pg.locator(".confirm-card input, .modal-card input").last.fill("moved.txt")
    P.pg.keyboard.press("Enter")
    ok("1.201.13: renamed from the list: the editor follows the new name", wait_until(lambda: P.pg.locator(".editor-title").inner_text() == "moved.txt"), P.pg.locator(".editor-title").all_inner_texts())
    type_at_end(P, " two")
    P.pg.locator(".editor-save").first.click()
    ok("... Save writes the new name, not the old one", wait_until(lambda: exists("moved.txt") and on_pi("moved.txt") == "one two") and not exists("notes.txt"), exists("notes.txt"))
    act(P, "moved.txt", "Elimina dal Raspberry")
    P.pg.locator(".confirm-card .oui-btn--danger").click()
    ok("... deleted from the list: the editor says so", wait_until(lambda: "eliminato" in P.pg.locator(".editor-status").inner_text().lower()), status(P))
    type_at_end(P, " three")
    ok("... and does not write it again", P.pg.locator(".editor-save").first.is_disabled())
    P.pg.locator(".cm-content").click(); P.pg.keyboard.press("Control+s"); P.pg.wait_for_timeout(800)
    ok("... not even with Ctrl+S", not exists("moved.txt"))
    ok("1.201.13: no page errors", not errs(P), errs(P)[:2])
    # 1.201.13: the folder that holds the open file renamed, then deleted
    P.close()
    mock.reset()
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    P.goto("config", 2000)
    def enter(name):
        P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^" + re.escape(name) + "$"))).first.locator(".cfg-row__main").click()
        P.pg.wait_for_timeout(700)

    enter("macros"); enter("park.cfg")
    P.pg.wait_for_selector(".desk-editor .cm-editor")
    P.pg.locator(".oui-chip[title='Cartella superiore']").click(); P.pg.wait_for_timeout(700)
    act(P, "macros", "Rinomina")
    P.pg.locator(".confirm-card input, .modal-card input").last.fill("extra")
    P.pg.keyboard.press("Enter")
    ok("1.201.13: its folder renamed: the editor follows", wait_until(lambda: P.pg.locator(".editor-title").inner_text() == "extra/park.cfg"), P.pg.locator(".editor-title").all_inner_texts())
    act(P, "extra", "Elimina dal Raspberry")
    P.pg.locator(".confirm-card .oui-btn--danger").click()
    ok("... its folder deleted: the editor says so", wait_until(lambda: "eliminato" in P.pg.locator(".editor-status").inner_text().lower()), status(P))
    ok("1.201.13: no page errors", not errs(P), errs(P)[:2])
    P.close()

    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
