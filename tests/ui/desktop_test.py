"""Functional test of the wide (desktop) layout: tabs, device page, files + detail panel, inline config editor
with its unsaved-changes guards, console bar, the 1100 px breakpoint. Usage: desktop_test.py <html> <outdir> <port>"""
import sys, os, re
from playwright.sync_api import sync_playwright
from lib import *

html, out, port = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
FAILS = []


def edtext(P):
    """The text in the editor (CodeMirror, 1.41)."""
    return P.pg.evaluate("() => CM.EditorView.findFromDOM(document.querySelector('.screen--editor .cm-editor')).state.doc.toString()")

def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" else ""))


def fresh(w=1440, h=900, tab="home", wait=1800, **state):
    mock.reset()
    if state: mock.set(**state)
    P = Page(b, mock, w, h)
    P.goto(tab, wait)
    return P


def go(P, label):
    P.pg.locator(".header-tabs button", has_text=re.compile("^" + label + "$")).click(); P.idle()


def tab_stored(P): return P.pg.evaluate("() => localStorage.getItem('ke_current_tab')")
# the browser logs every 502/503 answer as a console error; "Salva e riavvia" restarts Klipper (the mock answers 503 while it is down), which is expected
def errs(P): return [e for e in P.errors if ("pageerror" in e or "console.error" in e) and not re.search(r"Failed to load resource: the server responded with a status of 50[23]", e)]
def gl(prefix=""): return [g for g in mock.gcode() if g.startswith(prefix)]
def overflow(P): return P.pg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, sh: document.documentElement.scrollHeight, ch: document.documentElement.clientHeight})")


with sync_playwright() as p:
    b = p.chromium.launch()

    # ------------------------------------------------------------------ shell + tabs
    P = fresh()
    ok("wide layout active (is-wide + desk-app)", P.pg.evaluate("() => document.documentElement.classList.contains('is-wide')") and P.pg.locator(".desk-app").count() == 1)
    ok("no bottom bar, no pull-to-refresh on the wide layout", P.pg.locator("#vz-custom-bottom-nav, .bottom-nav").count() == 0)
    ok("five tabs in the header", P.pg.locator(".header-tabs button").all_inner_texts() == ["Dispositivo", "Calibrazione", "File", "Config", "Sistema"], P.pg.locator(".header-tabs button").all_inner_texts())
    ok("state pill says Pronta", "Pronta" in P.pg.locator(".header-state").inner_text(), P.pg.locator(".header-state").inner_text())
    ov = overflow(P); ok("page does not scroll as a whole", ov["sw"] <= ov["cw"] and ov["sh"] <= ov["ch"], ov)
    ok("console bar present on the device page", P.pg.locator(".desk-dock").count() == 1)
    for label, marker, stored in [("Calibrazione", ".desk-split", "controllo"), ("File", ".desk-split--files", "files"), ("Config", ".desk-split--config", "config"), ("Sistema", ".desk-system", "sistema"), ("Dispositivo", ".desk-device", "home")]:
        go(P, label)
        ok(f"tab {label}: page shown, tab remembered, dock still there", P.pg.locator(marker).count() >= 1 and tab_stored(P) == stored and P.pg.locator(".desk-dock").count() == 1, (stored, tab_stored(P)))
        ov = overflow(P); ok(f"tab {label}: no page scroll", ov["sw"] <= ov["cw"] and ov["sh"] <= ov["ch"], ov)
    ok("no errors across the tabs", not errs(P), errs(P)[:3])
    P.close()

    # a stored phone tab opens the matching wide page
    P = fresh(tab="controllo")
    ok("stored tab 'controllo' opens Calibrazione", P.pg.locator(".header-tabs button.is-active", has_text="Calibrazione").count() == 1 or "Calibrazione" in P.pg.locator(".header-tabs [aria-current], .header-tabs .is-active, .header-tabs [aria-selected=true]").all_inner_texts().__str__())
    P.close()

    # ------------------------------------------------------------------ device page: idle vs printing
    P = fresh()
    ok("idle: Movimento + Estrusore present, Z-offset absent", P.pg.locator(".desk-slot--motion .oui-card-title:text-is('Movimento')").count() == 1 and P.pg.locator(".desk-slot--extruder").count() == 1 and P.pg.locator(".desk-slot--motion .oui-card-title:text-is('Z-offset')").count() == 0)
    ok("idle: 'Scegli un file da stampare' leads to File", (P.pg.locator(".desk-print__cta").click(), P.idle(), P.pg.locator(".desk-split--files").count())[2] == 1)
    P.close()
    P = fresh(printing=True)
    ok("printing: progress card with file name", "Benchy_0.2mm_PLA.gcode" in P.pg.locator(".desk-print").inner_text() and "42%" in P.pg.locator(".desk-print").inner_text(), P.pg.locator(".desk-print").inner_text()[:80])
    ok("printing: Z-offset in place of Movimento, no extruder", P.pg.locator(".desk-slot--motion .oui-card-title:text-is('Z-offset')").count() == 1 and P.pg.locator(".desk-slot--extruder").count() == 0)
    P.pg.locator(".desk-print button:has-text('Pausa')").click(); P.idle()
    ok("Pausa sends PAUSE", any(g.startswith("PAUSE") for g in mock.gcode()), mock.gcode()[-3:])
    P.pg.locator(".desk-print button:has-text('Annulla stampa')").focus(); P.pg.keyboard.press("Enter"); P.idle()  # 1.189.0: a hold cancels, the keyboard asks
    ok("Annulla stampa asks first", P.pg.locator(".confirm-overlay").count() == 1)
    P.pg.locator(".confirm-card .oui-btn").first.click(); P.idle()
    ok("printing: tap on a temperature opens the editor sheet (1.163.0: after opening the folded heaters)", (P.pg.locator(".desk-slot--heaters .oui-card__fold").click(), P.idle(), P.pg.locator(".desk-slot--heaters .heater-tile").first.click(), P.idle(), P.pg.locator(".sheet-overlay, .modal-card, .confirm-overlay").count())[4] >= 1)
    ok("no errors on the device page", not errs(P), errs(P)[:3]); P.close()

    # ------------------------------------------------------------------ 1.67: the camera fills its box; compact print card
    for w, hh in ((1440, 900), (1920, 1080), (1280, 720)):
        P = fresh(w, hh, printing=True, wait=2500)
        r = P.pg.evaluate("""() => { const c = document.querySelector('.desk-camera').getBoundingClientRect(); const p = document.querySelector('.desk-print').getBoundingClientRect(); const d = document.querySelector('.desk-dock').getBoundingClientRect(); return { w: c.width, h: c.height, printBottom: p.bottom, dock: d.top, cancel: document.querySelector('.desk-print__cancel').getBoundingClientRect().bottom }; }""")
        ok("1.67 %dx%d printing: the camera is 16:9 at the column's width, or takes all the room the print card leaves (no wide grey bands)" % (w, hh), (abs(r["w"] / r["h"] - 16 / 9) < 0.02 or (r["h"] >= 240 and r["dock"] - r["printBottom"] < 40)) and r["cancel"] <= r["dock"], r)
        ok("1.67 %dx%d: no AI strip under the camera (the AI badge at the top does the same)" % (w, hh), P.pg.locator(".desk-ai").count() == 0)
        if w == 1440:
            ok("1.67: the figures on one line (1.163.0: four, the two big ones above them), the buttons on one line", P.pg.locator(".desk-print__stats .print-stat").count() == 4 and len(set(round(b["y"]) for b in [P.pg.locator(".desk-print__stats .print-stat").nth(i).bounding_box() for i in range(4)])) == 1)
            P.pg.locator("[data-print-more]").click(); P.idle()
            ok("1.67: «Più dettagli» opens the details under the buttons", P.pg.locator(".desk-print .print-details").count() == 1 and P.pg.locator("[data-print-more]").get_attribute("aria-expanded") == "true")
            P.shot_vp(out + "/device_printing_1440.png", hh)
        P.close()
    P = fresh(done_print=True, wait=2500)
    again = P.pg.locator("[data-print-again]")
    ok("1.67: a finished print: «Stampa di nuovo» next to «Scegli un file»", again.count() == 1 and again.get_attribute("data-print-again") == "Benchy_0.2mm_PLA.gcode" and "Stampa di nuovo" in again.inner_text())
    again.click(); P.idle()
    ok("1.67: ... it asks first, like a file of the list", P.pg.locator(".confirm-overlay, .modal-card").count() >= 1 and "Benchy" in P.pg.locator(".confirm-overlay, .modal-card").first.inner_text())
    P.close()

    # ------------------------------------------------------------------ 1.64: the wheel over the bed mesh scrolls the column
    P = fresh(1280, 720, tab="controllo", wait=2500)
    col = P.pg.locator(".desk-col", has=P.pg.locator(".mesh-card"))
    box = P.pg.locator(".mesh-canvas").first.bounding_box()
    P.pg.mouse.move(box["x"] + box["width"] / 2, min(box["y"] + box["height"] / 2, 600))
    before = col.evaluate("e => e.scrollTop")
    P.pg.mouse.wheel(0, 250); P.idle()
    ok("1.64: the wheel over the 3D bed mesh scrolls the column (zoom: Ctrl + wheel)", col.evaluate("e => e.scrollTop") > before, (before, col.evaluate("e => e.scrollTop")))
    P.close()

    # ------------------------------------------------------------------ 1.66: history and timelapse scroll in their columns
    P = fresh(1366, 768, tab="files", wait=2500, timelapse_on=True)
    for section in ("history", "timelapse"):
        P.pg.locator('[data-files-section="%s"]' % section).click(); P.idle()
        r = P.pg.evaluate("""() => { const p = document.querySelector('.desk-page'); const d = document.querySelector('.desk-dock').getBoundingClientRect(); return { over: p.scrollHeight - p.clientHeight, bottom: p.getBoundingClientRect().bottom, dock: d.top, cols: [...p.querySelectorAll('.desk-col')].map(c => c.getBoundingClientRect().bottom) }; }""")
        ok("1.66: %s on a computer: the page stays above the console bar, its columns scroll" % section, r["over"] <= 1 and r["bottom"] <= r["dock"] and all(c <= r["dock"] for c in r["cols"]), r)
    P.close()

    # ------------------------------------------------------------------ console bar
    P = fresh()
    inp = P.pg.locator(".desk-dock__input")
    inp.fill("M105"); inp.press("Enter"); P.idle()
    ok("console bar sends the command with Enter and clears the field", "M105" in gl() and inp.input_value() == "", (gl()[-3:], inp.input_value()))
    inp.fill("G28 X"); P.pg.locator(".desk-dock__send").click(); P.idle()
    ok("send button sends too", "G28 X" in gl(), gl()[-3:])
    inp.fill("   "); P.pg.locator(".desk-dock__send").click(); P.pg.wait_for_timeout(200)
    ok("empty command is not sent", gl().count("") == 0 and not any(g.strip() == "" for g in gl()))
    P.pg.locator(".desk-dock__expand").click(); P.idle()
    ok("arrow opens the full console above the bar", P.pg.locator(".desk-drawer").count() == 1 and P.pg.locator(".desk-drawer .log-time").count() >= 3)
    bb = P.pg.locator(".desk-drawer").bounding_box(); dk = P.pg.locator(".desk-dock").bounding_box()
    ok("drawer sits right above the bar and inside the window", bb["y"] >= 0 and bb["y"] + bb["height"] <= dk["y"] + 1, (bb, dk))
    pg_box = P.pg.locator(".desk-page").bounding_box()
    ok("1.64: the open console takes its place: the page ends above it, nothing hidden under it", pg_box["y"] + pg_box["height"] <= bb["y"] + 1, (pg_box, bb))
    P.pg.screenshot(path=f"{out}/drawer.png", animations="disabled")
    P.pg.locator(".desk-drawer .log-line, .desk-drawer [class*=log-row], .desk-drawer .oui-mono").first.click(); P.pg.wait_for_timeout(200)
    P.pg.keyboard.press("Escape"); P.idle()
    ok("Esc closes the drawer", P.pg.locator(".desk-drawer").count() == 0)
    P.pg.locator(".desk-dock__title").click(); P.idle()
    ok("'Console' title toggles it open", P.pg.locator(".desk-drawer").count() == 1)
    P.pg.locator(".desk-dock__title").click(); P.idle()
    ok("…and closed again", P.pg.locator(".desk-drawer").count() == 0)
    ok("no errors on the console bar", not errs(P), errs(P)[:3]); P.close()

    # ------------------------------------------------------------------ files page
    P = fresh(tab="files")
    tiles = P.pg.locator(".desk-col--files .file-card")
    ok("files: tiles listed", tiles.count() >= 4, tiles.count())
    ok("files: first file selected by default and detail shown", P.pg.locator(".file-card.is-selected").count() == 1 and P.pg.locator(".desk-detail").count() == 1)
    first_name = P.pg.locator(".desk-detail__name").inner_text()
    tiles.nth(1).click(); P.idle()
    ok("files: a click selects another file and the detail follows", P.pg.locator(".desk-detail__name").inner_text() != first_name and P.pg.locator(".file-card.is-selected").count() == 1, (first_name, P.pg.locator(".desk-detail__name").inner_text()))
    ok("files: detail has the facts and the actions (1.40: Dettagli, 1.49: Layer, 1.70: Programma)", P.pg.locator(".desk-fact").count() >= 3 and P.pg.locator(".desk-detail__actions button").all_inner_texts() == ["Scarica", "Dettagli", "Programma", "Layer", "Editor", "Elimina"], P.pg.locator(".desk-detail__actions button").all_inner_texts())
    P.pg.screenshot(path=f"{out}/files_detail.png", animations="disabled")
    # download
    with P.pg.expect_download(timeout=8000) as dl:
        P.pg.locator(".desk-detail__actions button", has_text="Scarica").click()
    ok("files: Scarica downloads the gcode", dl.value.suggested_filename.endswith(".gcode"), dl.value.suggested_filename)
    # print
    P.pg.locator(".desk-detail__print").click(); P.idle()
    ok("files: Avvia stampa opens the confirmation", P.pg.locator(".confirm-overlay").count() == 1 and ".gcode" in P.pg.locator(".confirm-overlay").inner_text())
    P.pg.locator(".confirm-card .oui-btn").first.click(); P.idle()
    ok("files: cancelling does not start anything", not any("SDCARD_PRINT_FILE" in g or "print/start" in g for g in mock.gcode()), mock.gcode()[-3:])
    # delete: cancel then confirm
    name_before = P.pg.locator(".desk-detail__name").inner_text()
    P.pg.locator(".desk-detail__actions button", has_text="Elimina").click(); P.idle()
    ok("files: Elimina asks first", P.pg.locator(".confirm-overlay").count() == 1)
    P.pg.locator(".confirm-card .oui-btn").first.click(); P.idle()
    ok("files: cancel keeps the file", not gl("DELETE:") and P.pg.locator(".desk-detail__name").inner_text() == name_before)
    P.pg.locator(".desk-detail__actions button", has_text="Elimina").click(); P.idle()
    P.pg.locator(".confirm-card .oui-btn").last.click(); P.idle()
    ok("files: confirmed delete calls the backend and the detail moves on", len(gl("DELETE:")) == 1 and P.pg.locator(".desk-detail__name").inner_text() != name_before and P.pg.locator(".file-card.is-selected").count() == 1, (gl("DELETE:"), P.pg.locator(".desk-detail__name").inner_text()))
    # editor on a gcode (full-screen overlay, not the inline one)
    P.pg.locator(".desk-detail__actions button", has_text="Editor").click(); P.idle()
    ok("files: Editor opens the gcode in the editor", P.pg.locator(".screen--editor").count() == 1 and P.pg.locator(".screen--editor.screen--inline").count() == 0)
    P.pg.screenshot(path=f"{out}/files_editor.png", animations="disabled")
    P.pg.locator(".editor-close").click(); P.idle()
    ok("files: editor closes back to the page", P.pg.locator(".screen--editor").count() == 0 and P.pg.locator(".desk-split--files").count() == 1)
    ok("no errors on the files page", not errs(P), errs(P)[:3]); P.close()

    # empty list
    P = fresh(tab="files")
    for _ in range(0): pass
    P.close()

    # ------------------------------------------------------------------ config page + inline editor
    P = fresh(tab="config")
    ok("config: placeholder while nothing is open", P.pg.locator(".desk-empty").count() == 1 and P.pg.locator(".screen--editor").count() == 0)
    P.pg.screenshot(path=f"{out}/config_empty.png", animations="disabled")
    def cfg_row(name): return P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^" + re.escape(name) + "$"))).first
    cfg_row("printer.cfg").locator(".cfg-row__main").click(); P.idle()
    ok("config: file opens inline next to the list", P.pg.locator(".desk-editor .screen--inline").count() == 1 and "printer.cfg" in P.pg.locator(".desk-editor .editor-title").inner_text() and P.pg.locator(".desk-empty").count() == 0)
    ok("config: list stays visible beside the editor", cfg_row("moonraker.conf").is_visible())
    ed = P.pg.locator(".cm-content")
    ok("config: editor holds the file text", "stepper_x" in edtext(P), edtext(P)[:40])
    ok("config: Salva disabled while nothing changed", P.pg.locator(".editor-save", has_text=re.compile("^Salva$")).is_disabled())
    bb = P.pg.locator(".desk-editor").bounding_box(); vp = P.pg.viewport_size
    dk = P.pg.locator(".desk-dock").bounding_box()
    ok("config: editor fits above the console bar", bb["y"] + bb["height"] <= dk["y"] + 1, (bb, dk))
    P.pg.screenshot(path=f"{out}/config_editor.png", animations="disabled")
    # edit -> dirty
    ed.click(); P.pg.keyboard.press("Control+End"); P.pg.keyboard.type("\n; prova\n"); P.idle()
    ok("config: typing enables Salva", P.pg.locator(".editor-save", has_text=re.compile("^Salva$")).is_enabled())
    # another file in the list -> guard
    cfg_row("moonraker.conf").locator(".cfg-row__main").click(); P.idle()
    ok("guard: opening another file asks first", P.pg.locator(".confirm-overlay").count() == 1 and "Modifiche non salvate" in P.pg.locator(".confirm-overlay").inner_text(), P.pg.locator(".confirm-overlay").inner_text()[:60])
    P.pg.screenshot(path=f"{out}/config_guard.png", animations="disabled")
    P.pg.locator(".confirm-card .oui-btn").first.click(); P.idle()
    ok("guard: Annulla keeps printer.cfg and the typed text", "printer.cfg" in P.pg.locator(".desk-editor .editor-title").inner_text() and "; prova" in edtext(P))
    # tab switch -> guard
    go(P, "File")
    ok("guard: switching tab asks first and stays", P.pg.locator(".confirm-overlay").count() == 1 and tab_stored(P) == "config", tab_stored(P))
    P.pg.locator(".confirm-card .oui-btn").first.click(); P.idle()
    ok("guard: Annulla stays on Config with the edit", P.pg.locator(".desk-split--config").count() == 1 and "; prova" in edtext(P))
    # save
    P.pg.locator(".editor-save", has_text=re.compile("^Salva$")).click(); P.idle()
    ok("save: upload to config/printer.cfg", gl("UPLOAD:") and gl("UPLOAD:")[-1] == "UPLOAD:/printer.cfg", gl("UPLOAD:"))
    ok("save: no longer dirty (Salva disabled) and the file stays open", P.pg.locator(".editor-save", has_text=re.compile("^Salva$")).is_disabled() and "printer.cfg" in P.pg.locator(".desk-editor .editor-title").inner_text())
    ok("save: status says Salvato", "Salvato" in P.pg.locator(".editor-status").inner_text(), P.pg.locator(".editor-status").inner_text())
    P.pg.locator(".cm-content").click(); P.pg.keyboard.press("Control+End"); P.pg.keyboard.type("y"); P.until("() => document.querySelector('.editor-status').innerText === ''")
    ok("typing again clears 'Salvato' and re-enables Salva", P.pg.locator(".editor-status").inner_text() == "" and P.pg.locator(".editor-save", has_text=re.compile("^Salva$")).is_enabled(), P.pg.locator(".editor-status").inner_text())
    P.pg.locator(".editor-save", has_text="Salva e riavvia").click(); P.idle()
    ok("Salva e riavvia: uploads, restarts Klipper (1.63: FIRMWARE_RESTART, nothing waits for SAVE_CONFIG) and stays open", len(gl("UPLOAD:")) == 2 and "Klipper si riavvia" in P.pg.locator(".editor-status").inner_text() and not any("SAVE_CONFIG" in g for g in mock.gcode()) and P.pg.locator(".desk-editor .screen--inline").count() == 1, (gl("UPLOAD:"), mock.gcode()[-3:], P.pg.locator(".editor-status").inner_text()))
    cfg_row("moonraker.conf").locator(".cfg-row__main").click(); P.idle()
    ok("after saving, another file opens without any question", P.pg.locator(".confirm-overlay").count() == 0 and "moonraker.conf" in P.pg.locator(".desk-editor .editor-title").inner_text(), P.pg.locator(".desk-editor .editor-title").inner_text())
    # dirty again -> Continua really discards
    ed = P.pg.locator(".cm-content"); ed.click(); P.pg.keyboard.press("Control+End"); P.pg.keyboard.type("x"); P.idle()
    go(P, "Sistema")
    ok("guard 2: tab switch asks", P.pg.locator(".confirm-overlay").count() == 1)
    P.pg.locator(".confirm-card .oui-btn").last.click(); P.idle()
    ok("guard 2: Continua goes to Sistema", P.pg.locator(".desk-system").count() == 1 and tab_stored(P) == "sistema", tab_stored(P))
    go(P, "Config")
    ok("coming back to Config shows the placeholder (no stale editor, discarded edit not saved)", P.pg.locator(".desk-empty").count() == 1 and len(gl("UPLOAD:")) == 2, (P.pg.locator(".desk-empty").count(), gl("UPLOAD:")))
    # close button (the editor's own guard)
    cfg_row("crowsnest.conf").locator(".cfg-row__main").click(); P.idle()
    P.pg.locator(".cm-content").click(); P.pg.keyboard.type("z"); P.pg.wait_for_timeout(200)
    P.pg.locator(".editor-close").click(); P.idle()
    ok("close with unsaved edit asks (editor's own dialog)", P.pg.locator(".confirm-overlay").count() == 1, P.pg.locator(".confirm-overlay").count())
    P.pg.locator(".confirm-card .oui-btn").last.click(); P.idle()
    ok("…and Continua closes the editor back to the placeholder", P.pg.locator(".desk-empty").count() == 1 and P.pg.locator(".screen--editor").count() == 0)
    # image opens full screen (viewer), not inline
    cfg_row("img").locator(".cfg-row__main").click(); P.idle()
    P.pg.locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text="bed.png")).first.locator(".cfg-row__main").click(); P.idle()
    ok("image opens in the viewer, the editor area stays on the placeholder", P.pg.locator(".desk-empty").count() == 1 and P.pg.locator(".viewer-overlay, .image-viewer, [class*=viewer]").count() >= 1)
    ok("no errors on the config page", not errs(P), errs(P)[:3]); P.close()

    # ------------------------------------------------------------------ sistema + calibrazione smoke
    P = fresh(tab="sistema")
    ok("sistema: two columns with host and logs (1.25: the AI monitor is the panel of the AI badge)", P.pg.locator(".desk-system > .desk-col").count() == 2, P.pg.locator(".desk-system > .desk-col").count())
    P.pg.screenshot(path=f"{out}/sistema.png", animations="disabled")
    ok("no errors on Sistema", not errs(P), errs(P)[:3]); P.close()
    P = fresh(tab="controllo")
    ok("calibrazione: mesh card and calibration card side by side", P.pg.locator(".desk-split > .desk-col").count() == 2)
    P.pg.screenshot(path=f"{out}/calibrazione.png", animations="disabled")
    ok("no errors on Calibrazione", not errs(P), errs(P)[:3]); P.close()

    # ------------------------------------------------------------------ breakpoint
    P = fresh(1440, 900)
    for w, wide in [(1099, False), (1100, True), (800, False), (390, False), (1600, True), (1280, True)]:
        P.pg.set_viewport_size({"width": w, "height": 900})
        P.until("([wide]) => (document.querySelectorAll('.desk-app').length === 1) === wide && document.documentElement.classList.contains('is-wide') === wide", [wide]); P.idle()
        has_wide = P.pg.locator(".desk-app").count() == 1
        has_phone = P.pg.locator(".app-main").count() == 1
        isw = P.pg.evaluate("() => document.documentElement.classList.contains('is-wide')")
        ov = overflow(P)
        ok(f"breakpoint {w}px -> {'wide' if wide else 'phone'} layout", has_wide == wide and has_phone != wide and isw == wide and ov["sw"] <= ov["cw"], (has_wide, has_phone, isw, ov))
    ok("no errors across resizes", not errs(P), errs(P)[:3])
    # switching layout keeps the tab
    P.pg.set_viewport_size({"width": 1440, "height": 900}); P.idle(); go(P, "File")
    P.pg.set_viewport_size({"width": 390, "height": 844}); P.idle()
    ok("rotating to phone width keeps the File tab", P.pg.locator(".file-card").count() >= 1 and tab_stored(P) == "files")
    P.close()

    # 1.201.16: while printing, at 1100 px the state and the tabs do not touch, and the name is whole
    bad = []
    for loc in ("it-IT", "es-ES", "ru-RU"):
        mock.reset(); mock.set(printing=True)
        P = Page(b, mock, 1100, 800, locale=loc, wide_font=True); P.goto("home", 1800)
        r = P.pg.evaluate("""() => { const box = (e) => e.getBoundingClientRect(), tabs = [...document.querySelectorAll('.header-tabs__tab')];
            const last = box(tabs[tabs.length - 1]), state = box(document.querySelector('.header-state')), name = document.querySelector('.app-header__name');
            return [state.left - last.right, name.scrollWidth - name.clientWidth]; }""")
        if r[0] < 0 or r[1] > 0:
            bad.append((loc, r))
        P.close()
    ok("1.201.16: 1100 px while printing (it, es, ru): the state is clear of the last tab and the name is whole", not bad, bad)

    # 1.201.16: no number field has the browser's arrows; the timelapse's save bar is opaque
    P = fresh(1440, 900)
    r = P.pg.evaluate("""() => { document.body.insertAdjacentHTML('beforeend', '<input type="number" id="nf"><div class="drawer"><div class="timelapse-save is-dirty" id="tl">x</div></div>');
        const bg = getComputedStyle(document.getElementById('tl')).backgroundColor, a = bg.match(/rgba?\(([^)]*)\)/)[1].split(',');
        return [getComputedStyle(document.getElementById('nf')).appearance, a.length < 4 ? 1 : +a[3]]; }""")
    ok("1.201.16: a number field has no arrows", r[0] == "textfield", r)
    ok("1.201.16: the timelapse save bar's background is opaque", r[1] == 1, r)
    P.close()

    # 1.201.16: the AI badge's words are one piece (the badge's gap doubled the space); «Full screen» on the picture has the light button's ground
    mock.reset(); mock.set(printing=True)
    P = Page(b, mock, 1440, 900, wide_font=True)
    P.ctx.add_init_script("localStorage.setItem('ke_layout', JSON.stringify({ mode: 'light' }))")
    P.goto("home", 2000)
    P.pg.wait_for_selector("[data-ai-strip-verdict]", timeout=8000)
    r = P.pg.evaluate("""() => [document.querySelector('[data-ai-strip-verdict]').childNodes.length,
        getComputedStyle(document.querySelector('.desk-camera__full')).backgroundColor, getComputedStyle(document.querySelector('.desk-camera__light .light-group.is-split') || document.querySelector('.desk-camera__light .light-btn')).backgroundColor]""")
    ok("1.201.16: the AI verdict is one piece in its badge", r[0] == 1, r)
    ok("1.201.16: the camera's full screen button has the ground of the light button beside it", r[1] == r[2], r)
    P.close()

    # 1.208.4: the page is as tall as the window whatever it shows (it cannot be scrolled: what goes past the window is lost)
    queue = [{"job_id": "%04X" % i, "filename": "Benchy_0.2mm_PLA.gcode", "time_added": 0} for i in range(10)]
    tall = lambda P: P.pg.evaluate("[document.documentElement.scrollHeight, innerHeight]")
    P = fresh(1100, 680, "files", queue_on=True, queue=queue)
    r = P.pg.evaluate("[document.querySelectorAll('.queue-row').length, document.querySelector('.desk-col--files').clientHeight, document.querySelector('.desk-split--files > :last-child').clientHeight, document.querySelector('.desk-page').clientHeight]")
    ok("1.208.4: ten prints in the queue: the files and their panel keep the page's height", r[0] == 10 and min(r[1:3]) > r[3] * 0.8, r)
    P.pg.locator(".file-card").last.scroll_into_view_if_needed(); P.idle()
    r = P.pg.evaluate("[[...document.querySelectorAll('.file-card')].pop().getBoundingClientRect().bottom, document.querySelector('.desk-dock').getBoundingClientRect().top]")
    ok("... the last file comes into view over the console, and the page stays where it is", r[0] <= r[1] and tall(P)[0] <= tall(P)[1], (r, tall(P)))
    ok("... the layer height is written as the language does", "0,2 mm" in P.pg.locator(".desk-detail__chips").inner_text(), P.pg.locator(".desk-detail__chips").inner_text())
    P.close()
    P = fresh(1100, 680, "files", timelapse_on=False)
    P.pg.get_by_role("tab", name="Timelapse").or_(P.pg.locator(".files-section-switch button", has_text="Timelapse")).first.click()
    P.pg.wait_for_selector(".timelapse-missing"); P.idle()
    ok("1.208.4: how to install the timelapse is longer than the window: it scrolls in the page", tall(P)[0] <= tall(P)[1] and P.pg.evaluate("(() => { const c = document.querySelector('.timelapse-missing').parentElement; return c.scrollHeight > c.clientHeight && getComputedStyle(c).overflowY === 'auto'; })()"), tall(P))
    P.close()
    P = fresh(1100, 680, done_print=True)
    P.pg.wait_for_selector(".desk-print__file")
    ok("1.208.4: after a print: a card's hidden label does not make the page taller", tall(P)[0] <= tall(P)[1], tall(P))
    r = P.pg.evaluate("(() => { const e = document.querySelector('.desk-print__file'); return [e.scrollWidth, e.clientWidth, e.innerText]; })()")
    ok("... the last print's name is whole", r[0] <= r[1] and "Benchy_0.2mm_PLA.gcode" in r[2], r)
    P.close()
    mock.reset(); P = Page(b, mock, 1100, 680, locale="ru-RU", wide_font=True); P.goto("config", 1500)
    P.pg.locator(".cfg-row__main", has_text="moonraker.conf").first.click(); P.pg.wait_for_selector(".screen--inline .cm-content"); P.idle()
    r = P.pg.evaluate("(() => { const e = document.querySelector('.screen--inline .editor-title'); return [e.scrollWidth, e.clientWidth, e.scrollHeight, e.clientHeight]; })()")
    ok("1.208.5: a longer name takes two lines beside the buttons (Russian, 1100 px)", r[0] <= r[1] and r[2] <= r[3], r)
    P.pg.locator(".cfg-row__main", has_text="printer.cfg").first.click(); P.pg.wait_for_selector(".screen--inline .cm-content")
    P.pg.locator(".screen--inline .cm-content").click(); P.pg.keyboard.type("# "); P.pg.wait_for_selector(".editor-title-row .oui-badge"); P.idle()
    r = P.pg.evaluate("(() => { const e = document.querySelector('.screen--inline .editor-title'); return [e.scrollWidth, e.clientWidth]; })()")
    ok("1.208.4: «Modified» beside a file's name does not cut it (Russian, 1100 px)", r[0] <= r[1], r)
    P.close()
    mock.reset(); P = Page(b, mock, 1100, 680, locale="it-IT", wide_font=True); P.goto("home", 1500)
    P.pg.locator(".app-header button").first.click(); P.pg.wait_for_selector(".set-entry--guide"); P.idle()
    SPLIT = """(sel) => { const out = []; for (const e of document.querySelectorAll(sel)) for (const n of e.childNodes) for (const m of (n.data || '').matchAll(/\\p{L}{4,}/gu)) { const r = document.createRange(); r.setStart(n, m.index); r.setEnd(n, m.index + m[0].length); const a = r.getClientRects(); if (a.length > 1 && a[a.length - 1].top > a[0].top + 4) out.push(m[0]); } return [document.querySelectorAll(sel).length, out]; }"""
    r = P.pg.evaluate(SPLIT, ".drawer .oui-row__name")
    ok("1.208.5: the settings menu at 1100 px: no name breaks in the middle of a word («Configurazione guidata»)", r[0] > 10 and r[1] == [], r)
    P.pg.locator("[data-page=appearance]").first.click(); P.pg.wait_for_selector(".layout-row__name"); P.idle()
    r = P.pg.evaluate(SPLIT, ".layout-row__name")
    ok("... nor in the names of the cards to arrange («Unità multimateriale»)", r[0] > 5 and r[1] == [], r)
    P.pg.keyboard.press("Escape"); P.idle(); P.goto("files", 1500)
    P.pg.locator(".file-card", has_text="Calibration").first.locator(".file-card__more").click(); P.pg.wait_for_selector(".file-sheet__name"); P.idle()
    r = P.pg.evaluate(SPLIT, ".file-sheet__name"); P.pg.locator(".sheet-overlay--actions button", has_text="Elimina").click(); P.pg.wait_for_selector(".confirm-card .dialog-sub"); P.idle()
    r += P.pg.evaluate(SPLIT, ".confirm-card .dialog-sub")
    ok("1.208.5: a long file name breaks after a dash, a dot or an underscore, in its actions and in «Delete the file?»", r == [1, [], 1, []], r)
    P.close()

    P = fresh(printing=True)
    P.pg.locator("[data-print-more]").click(); P.idle()
    r = P.pg.evaluate("document.querySelector('.desk-print .print-details').getBoundingClientRect().top - document.querySelector('.desk-print__actions').getBoundingClientRect().bottom")
    ok("1.208.4: «More details» of a print: some room between the buttons and the table", r >= 8, r)
    P.pg.locator(".desk-dock__title").click(); P.pg.wait_for_selector(".desk-drawer"); P.idle()
    r = P.pg.evaluate("['.desk-drawer .oui-card-title', '.desk-drawer__log'].map((s) => document.querySelector(s).getBoundingClientRect().left)")
    ok("1.208.4: the open console: the title is on the left, over the lines", abs(r[0] - r[1]) < 2, r)
    P.close()

    # a very small desktop (1100x600) still usable
    P = fresh(1100, 600)
    ov = overflow(P); ok("1100x600: no page scroll", ov["sw"] <= ov["cw"] and ov["sh"] <= ov["ch"], ov)
    P.pg.screenshot(path=f"{out}/small_1100x600.png", animations="disabled"); P.close()

    b.close()
print("\nFAILS:", FAILS if FAILS else "none")
sys.exit(1 if FAILS else 0)
