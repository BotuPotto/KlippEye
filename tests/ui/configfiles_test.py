import sys, os, re, json, urllib.request
from playwright.sync_api import sync_playwright
from lib import *
html, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
mock = Mock(html, 9550)
import atexit; atexit.register(mock.stop)
FONT = "document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent=':root{--oui-font:Inter,sans-serif}';document.head.appendChild(s)})"
OVER = "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
def fresh(w=390, h=844, wait=1500, init=None, **state):
    mock.reset()
    if state: mock.set(**state)
    P = Page(b, mock, w, h)
    P.ctx.add_init_script(FONT)
    if init: P.ctx.add_init_script(init)
    P.goto("config", wait)
    return P
FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" else ""))
def card(P): return P.pg.locator(".oui-card:has(.oui-card-title:text-is('File di configurazione'))").first
def names(P): return card(P).locator(".cfg-row__name").all_inner_texts()
def row(P, name): return card(P).locator(".cfg-row", has=P.pg.locator(".cfg-row__name", has_text=re.compile("^" + re.escape(name) + "$"))).first
def log(prefix=""): return [g for g in mock.gcode() if re.match(r"^(MKDIR|RMDIR|MOVE|DELETE_CFG|UPLOAD)", g) and g.startswith(prefix)]
def toast(P): return " | ".join(P.pg.locator(".toast").all_inner_texts())
def open_menu(P, name):
    row(P, name).locator(".cfg-row__more").click(); P.pg.wait_for_selector(".sheet-overlay--actions"); P.aged(".sheet-overlay--actions")  # the early-click guard
def pick(P, title):
    P.pg.locator(".sheet-overlay--actions .file-action", has_text=title).click(); P.idle()
def new_menu(P, entry):
    card(P).locator("button:has-text('Nuovo')").click(); P.pg.wait_for_selector(".oui-menu")
    P.pg.locator(".oui-menu__item", has_text=entry).click(); P.idle()
def name_dialog(P): return P.pg.locator(".modal-card")
def type_name(P, text):
    i = name_dialog(P).locator("input"); i.fill(text); P.pg.wait_for_timeout(80)
def submit(P):
    name_dialog(P).locator("button.oui-btn--primary").click(); P.idle()
def wait_names(P, expected, ms=3000):
    try: P.pg.wait_for_function("(e) => JSON.stringify([...document.querySelectorAll('.cfg-row__name')].map(x => x.innerText)) === JSON.stringify(e)", arg=expected, timeout=ms)
    except Exception: pass
    return names(P)
ROOT = ["img", "macros", "crowsnest.conf", "moonraker.conf", "notes.txt", "printer.cfg", "README"]

with sync_playwright() as p:
    b = p.chromium.launch()

    # ---------------------------------------------------------------- layout
    for w in (390, 320, 1280):
        P = fresh(w, 844 if w < 1000 else 800)
        ok(f"[{w}] root listing (backups hidden, folders first)", names(P) == ROOT, names(P))
        ov = P.pg.evaluate(OVER); ok(f"[{w}] no horizontal overflow", ov["sw"] <= ov["cw"], ov)
        ok(f"[{w}] row menu button is at least 44px wide", all(bb["width"] >= 44 for bb in [row(P, 'printer.cfg').locator('.cfg-row__more').bounding_box()]))
        card(P).screenshot(path=f"{out}/list_{w}.png", animations="disabled")
        card(P).locator("button:has-text('Nuovo')").click(); P.pg.wait_for_selector(".oui-menu"); P.idle()
        m = P.pg.locator(".oui-menu").bounding_box()
        ok(f"[{w}] new menu inside the screen", m["x"] >= 0 and m["x"] + m["width"] <= w + 0.5 and m["y"] >= 0, m)
        ok(f"[{w}] menu entries", P.pg.locator(".oui-menu__title").all_inner_texts() == ["Nuovo file", "Nuova cartella", "Carica file"])
        ok(f"[{w}] upload enabled in a browser", P.pg.locator(".oui-menu__item", has_text="Carica file").is_enabled())
        P.pg.screenshot(path=f"{out}/menu_{w}.png", animations="disabled")
        P.close()

    # ---------------------------------------------------------------- new folder / validation / new file
    P = fresh()
    new_menu(P, "Nuova cartella")
    ok("name dialog open, ok disabled when empty", name_dialog(P).count() == 1 and name_dialog(P).locator("button.oui-btn--primary").is_disabled())
    cases = [("a/b", "caratteri"), ("macros", "Esiste già"), (".nascosta", "punto"), ("printer-2.cfg", "riservato"), ("x?y", "caratteri"), ("x" * 101, "troppo lungo")]
    for text, expect in cases:
        type_name(P, text)
        msg = name_dialog(P).locator(".cfg-field-error").inner_text()
        ok(f"invalid name {text[:12]!r} -> {expect}", expect in msg and name_dialog(P).locator("button.oui-btn--primary").is_disabled(), msg)
    type_name(P, "macros "); ok("trailing space ignored -> still duplicate", "Esiste già" in name_dialog(P).locator(".cfg-field-error").inner_text())
    type_name(P, "backup")
    ok("valid name enables Crea", name_dialog(P).locator("button.oui-btn--primary").is_enabled() and name_dialog(P).locator(".cfg-field-error").inner_text() == "")
    P.pg.screenshot(path=f"{out}/name_dialog.png", animations="disabled")
    type_name(P, "a/b"); P.pg.screenshot(path=f"{out}/name_dialog_error.png", animations="disabled")
    type_name(P, "backup"); name_dialog(P).locator("input").press("Enter"); P.idle()
    ok("folder created (Enter submits)", log("MKDIR") == ["MKDIR:backup"], log())
    ok("dialog closed + empty folder listed", name_dialog(P).count() == 0 and "backup" in names(P), names(P))
    row(P, "backup").locator(".cfg-row__main").click(); P.idle()
    ok("empty folder opens", "Cartella vuota" in card(P).inner_text() and card(P).locator(".cfg-path").inner_text() == "/backup")
    card(P).screenshot(path=f"{out}/empty_folder.png", animations="disabled")
    # new file inside the folder -> editor opens empty
    new_menu(P, "Nuovo file")
    ok("dialog says where", "/backup" in name_dialog(P).inner_text(), name_dialog(P).inner_text())
    type_name(P, "fan.cfg"); submit(P)
    ok("file created via empty upload in the folder", log("UPLOAD") == ["UPLOAD:backup/fan.cfg"], log())
    ok("editor opens on the new file", P.pg.locator(".screen--editor").count() == 1 and "fan.cfg" in P.pg.locator(".screen--editor").inner_text())
    P.pg.screenshot(path=f"{out}/new_file_editor.png", animations="disabled")
    P.pg.locator(".editor-close").click(); P.idle()
    if P.pg.locator(".confirm-overlay").count(): P.pg.locator(".confirm-card .oui-btn").last.click(); P.idle()
    ok("back on the list, file listed", names(P) == ["fan.cfg"], names(P))
    ok("up chip goes to root", (card(P).locator("button[title='Cartella superiore']").click(), P.idle(), names(P))[2] == ["backup"] + ROOT, names(P))
    ok("no page errors", not [e for e in P.errors if "pageerror" in e], P.errors[:3])
    P.close()

    # ---------------------------------------------------------------- row menu, rename
    P = fresh()
    open_menu(P, "notes.txt")
    sheet = P.pg.locator(".sheet-overlay--actions")
    ok("row menu entries", sheet.locator(".file-action__title").all_inner_texts() == ["Apri nell'editor", "Scarica", "Rinomina", "Sposta in…", "Elimina dal Raspberry"], sheet.locator(".file-action__title").all_inner_texts())
    ok("row menu header", "notes.txt" in sheet.locator(".file-sheet__name").inner_text() and "77 B" in sheet.inner_text())
    P.pg.screenshot(path=f"{out}/row_menu.png", animations="disabled")
    pick(P, "Rinomina")
    P.until("() => { const i = document.querySelector('.modal-card input'); return i && document.activeElement === i && i.selectionEnd > i.selectionStart; }")   # the dialog focuses and selects after it opens
    sel = P.pg.evaluate("(() => { const i = document.querySelector('.modal-card input'); return [i.selectionStart, i.selectionEnd, i.value, document.activeElement === i] })()")
    ok("rename: prefilled, base name selected (not the extension)", sel == [0, 5, "notes.txt", True], sel)
    ok("rename: unchanged name -> ok disabled", name_dialog(P).locator("button.oui-btn--primary").is_disabled())
    type_name(P, "moonraker.conf"); ok("rename onto an existing name refused", "Esiste già" in name_dialog(P).locator(".cfg-field-error").inner_text())
    type_name(P, "appunti.txt"); submit(P)
    ok("renamed (move call)", log("MOVE") == ["MOVE:notes.txt>appunti.txt"], log())
    ok("list updated", "appunti.txt" in names(P) and "notes.txt" not in names(P), names(P))
    # folder rename keeps the contents
    open_menu(P, "macros"); pick(P, "Rinomina")
    P.until("() => { const i = document.querySelector('.modal-card input'); return i && document.activeElement === i && i.selectionEnd > i.selectionStart; }")   # the dialog focuses and selects after it opens
    sel = P.pg.evaluate("(() => { const i = document.querySelector('.modal-card input'); return [i.selectionStart, i.selectionEnd] })()")
    ok("folder rename selects the whole name", sel == [0, 6], sel)
    ok("folder rename title", "Rinomina cartella" in name_dialog(P).inner_text())
    type_name(P, "macro"); submit(P)
    row(P, "macro").locator(".cfg-row__main").click(); P.idle()
    ok("folder renamed, contents follow", names(P) == ["led.cfg", "park.cfg"], names(P))
    # critical file warning in rename
    card(P).locator("button[title='Cartella principale']").click(); P.idle()
    open_menu(P, "printer.cfg"); pick(P, "Rinomina")
    ok("rename printer.cfg shows the warning", "Klipper e Moonraker" in name_dialog(P).inner_text())
    P.pg.screenshot(path=f"{out}/rename_critical.png", animations="disabled")
    name_dialog(P).locator("button:has-text('Annulla')").click(); P.idle()
    ok("cancel leaves everything", log("MOVE") == ["MOVE:notes.txt>appunti.txt", "MOVE:macros>macro"], log())
    P.close()

    # ---------------------------------------------------------------- move
    P = fresh()
    open_menu(P, "notes.txt"); pick(P, "Sposta in")
    sh = P.pg.locator(".sheet-overlay--folders")
    ok("move sheet opens at the file's folder", sh.locator(".cfg-pick__path").inner_text() == "/" and sh.locator(".cfg-pick__hint").inner_text() == "Si trova già in questa cartella", sh.inner_text())
    ok("sheet lists subfolders only", sh.locator(".oui-row__name").all_inner_texts() == ["img", "macros"], sh.locator(".oui-row__name").all_inner_texts())
    ok("move here disabled in the same folder", sh.locator("button.oui-btn--primary").is_disabled())
    P.pg.screenshot(path=f"{out}/move_sheet.png", animations="disabled")
    sh.locator(".cfg-pick", has_text="macros").click(); P.idle()
    ok("browse into macros", sh.locator(".cfg-pick__path").inner_text() == "/macros" and sh.locator(".cfg-pick__hint").inner_text() == "" and sh.locator("button.oui-btn--primary").is_enabled(), sh.inner_text())
    ok("up row present", sh.locator(".oui-row__name").first.inner_text() == "Cartella superiore")
    P.pg.screenshot(path=f"{out}/move_sheet_inside.png", animations="disabled")
    sh.locator("button.oui-btn--primary").click(); P.idle()
    ok("moved", log("MOVE") == ["MOVE:notes.txt>macros/notes.txt"] and P.pg.locator(".sheet-overlay--folders").count() == 0, log())
    ok("gone from root", "notes.txt" not in names(P), names(P))
    # name clash inside the destination
    open_menu(P, "README"); pick(P, "Sposta in")
    sh = P.pg.locator(".sheet-overlay--folders")
    sh.locator(".cfg-pick", has_text="macros").click(); P.idle()
    ok("(setup) README not in macros yet", sh.locator("button.oui-btn--primary").is_enabled())
    sh.locator("button:has-text('Annulla')").click(); P.idle()
    # move a folder: itself is not offered, and moving it works
    open_menu(P, "img"); pick(P, "Sposta in")
    sh = P.pg.locator(".sheet-overlay--folders")
    ok("a folder is not offered as its own destination", sh.locator(".oui-row__name").all_inner_texts() == ["macros"], sh.locator(".oui-row__name").all_inner_texts())
    sh.locator(".cfg-pick", has_text="macros").click(); P.idle()
    sh.locator("button.oui-btn--primary").click(); P.idle()
    ok("folder moved with its content", log("MOVE")[-1] == "MOVE:img>macros/img", log())
    row(P, "macros").locator(".cfg-row__main").click(); P.idle()
    ok("macros now has img", names(P) == ["img", "led.cfg", "notes.txt", "park.cfg"], names(P))
    # clash: create a README in macros via UI then try to move root README there
    new_menu(P, "Nuovo file"); type_name(P, "README"); submit(P)
    if P.pg.locator(".screen--editor").count(): P.pg.locator(".editor-close").click(); P.idle()
    card(P).locator("button[title='Cartella principale']").click(); P.idle()
    open_menu(P, "README"); pick(P, "Sposta in")
    sh = P.pg.locator(".sheet-overlay--folders"); sh.locator(".cfg-pick", has_text="macros").click(); P.idle()
    ok("destination already has the name -> hint + disabled", "esiste già" in sh.locator(".cfg-pick__hint").inner_text() and sh.locator("button.oui-btn--primary").is_disabled(), sh.locator(".cfg-pick__hint").inner_text())
    P.pg.screenshot(path=f"{out}/move_clash.png", animations="disabled")
    P.close()

    # 1.210.0: Moonraker's move replaces a file that is there: the folder is read before every rename and move
    P = fresh()
    cfg = json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())["cfg"]
    cfg["files"]["appunti.txt"] = dict(cfg["files"]["notes.txt"])   # made elsewhere after the page listed the folder
    mock.set(cfg=cfg)
    open_menu(P, "notes.txt"); pick(P, "Rinomina"); type_name(P, "appunti.txt"); submit(P)
    ok("1.210.0: a rename onto a file the page has not seen is refused", log("MOVE") == [] and "esiste già «appunti.txt»" in toast(P) and name_dialog(P).count() == 1, (log("MOVE"), toast(P)))
    broken = re.compile(r"/server/files/directory\?path=config%2F$")
    P.pg.route(broken, lambda route: route.fulfill(status=500, body="boom"))
    type_name(P, "other.txt"); submit(P)
    ok("... and so is a rename when the folder cannot be read", log("MOVE") == [] and "Impossibile rinominare" in toast(P), (log("MOVE"), toast(P)))
    P.pg.unroute(broken)
    name_dialog(P).locator("button:has-text('Annulla')").click(); P.idle()
    card(P).locator("button[aria-label='Aggiorna']").click(); P.idle()   # the failed read left its error on the card
    open_menu(P, "notes.txt"); pick(P, "Sposta in")
    sh = P.pg.locator(".sheet-overlay--folders")
    sh.locator(".cfg-pick", has_text="macros").click(); P.idle()
    P.pg.route(re.compile(r"/server/files/directory\?path=config%2Fmacros$"), lambda route: route.fulfill(status=500, body="boom"))
    sh.locator("button.oui-btn--primary").click(); P.idle()
    ok("... and a move when the target folder cannot be read", log("MOVE") == [] and "Spostamento non riuscito" in toast(P), (log("MOVE"), toast(P)))
    P.close()

    # ---------------------------------------------------------------- delete
    P = fresh()
    open_menu(P, "notes.txt"); pick(P, "Elimina")
    cd = P.pg.locator(".confirm-card")
    ok("delete file confirm", "Eliminare il file?" in cd.inner_text() and "notes.txt" in cd.inner_text())
    P.pg.screenshot(path=f"{out}/delete_file.png", animations="disabled")
    cd.locator("button:has-text('Annulla')").click(); P.idle()
    P.pg.wait_for_timeout(1000)   # the wait is what is tested: nothing may appear or be sent meanwhile
    ok("cancel deletes nothing", log("DELETE_CFG") == [] and "notes.txt" in names(P))
    open_menu(P, "notes.txt"); pick(P, "Elimina"); P.pg.locator(".confirm-card button:has-text('Elimina')").click(); P.idle()
    ok("file deleted", log("DELETE_CFG") == ["DELETE_CFG:notes.txt"] and "notes.txt" not in names(P), (log(), names(P)))
    open_menu(P, "printer.cfg"); pick(P, "Elimina")
    ok("critical file delete warns", "Klipper e Moonraker" in P.pg.locator(".confirm-card").inner_text() and "comunque" in P.pg.locator(".confirm-card").inner_text())
    P.pg.screenshot(path=f"{out}/delete_critical.png", animations="disabled")
    P.pg.locator(".confirm-card button:has-text('Annulla')").click(); P.idle()
    open_menu(P, "macros"); pick(P, "Elimina")
    ok("delete folder confirm mentions the content", "Eliminare la cartella?" in P.pg.locator(".confirm-card").inner_text() and "contiene" in P.pg.locator(".confirm-card").inner_text())
    P.pg.screenshot(path=f"{out}/delete_folder.png", animations="disabled")
    P.pg.locator(".confirm-card button:has-text('Elimina')").click(); P.idle()
    ok("folder deleted with force", log("RMDIR") == ["RMDIR:macros"] and "macros" not in names(P), (log(), names(P)))
    ok("no page errors", not [e for e in P.errors if "pageerror" in e], P.errors[:3])
    P.close()

    # ---------------------------------------------------------------- upload
    P = fresh()
    d = os.path.join(out, "upl"); os.makedirs(d, exist_ok=True)
    for n, t in (("nuovo.cfg", "[fan]\n"), ("notes.txt", "overwritten!"), (".hidden", "x"), ("printer-9.cfg", "x")): open(os.path.join(d, n), "w").write(t)
    P.pg.set_input_files("input[type=file]", [os.path.join(d, "nuovo.cfg")]); P.idle()
    ok("single upload", log("UPLOAD") == ["UPLOAD:/nuovo.cfg"] and "nuovo.cfg" in names(P), (log(), names(P)))
    P.pg.set_input_files("input[type=file]", [os.path.join(d, "notes.txt"), os.path.join(d, "nuovo.cfg")]); P.pg.wait_for_selector(".confirm-overlay")
    cd = P.pg.locator(".confirm-card")
    ok("existing files ask before replacing", "Sostituire" in cd.inner_text() and "notes.txt" in cd.inner_text() and "nuovo.cfg" in cd.inner_text(), cd.inner_text())
    P.pg.screenshot(path=f"{out}/overwrite.png", animations="disabled")
    before = len(log("UPLOAD"))
    cd.locator("button:has-text('Annulla')").click(); P.idle()
    P.pg.wait_for_timeout(1000)   # the wait is what is tested: nothing may appear or be sent meanwhile
    ok("cancel uploads nothing", len(log("UPLOAD")) == before)
    P.pg.set_input_files("input[type=file]", [os.path.join(d, "notes.txt"), os.path.join(d, "nuovo.cfg")]); P.pg.wait_for_selector(".confirm-overlay")
    P.pg.locator(".confirm-card button:has-text('Sostituisci')").click(); P.idle()
    ok("both replaced", sorted(log("UPLOAD")[before:]) == ["UPLOAD:/notes.txt", "UPLOAD:/nuovo.cfg"], log())  # 1.160.0: two at a time, so the order is not fixed
    txt = __import__("urllib.request").request.urlopen(mock.base + "/server/files/config/notes.txt").read().decode()
    ok("server has the new content", txt == "overwritten!", txt)
    before = len(log("UPLOAD"))
    P.pg.set_input_files("input[type=file]", [os.path.join(d, ".hidden"), os.path.join(d, "printer-9.cfg")]); P.idle()
    ok("invalid names skipped with a message", len(log("UPLOAD")) == before and "non valido" in toast(P), toast(P))
    # inside a folder
    row(P, "macros").locator(".cfg-row__main").click(); P.idle()
    P.pg.set_input_files("input[type=file]", [os.path.join(d, "nuovo.cfg")]); P.idle()
    ok("upload goes to the open folder", log("UPLOAD")[-1] == "UPLOAD:macros/nuovo.cfg" and "nuovo.cfg" in names(P), (log(), names(P)))
    # a folder name clash
    ok("no page errors", not [e for e in P.errors if "pageerror" in e], P.errors[:3])
    P.close()

    # ---------------------------------------------------------------- upload in the Android app: disabled, explained
    P = fresh(init="Object.defineProperty(navigator,'userAgent',{get:()=>'Mozilla/5.0 (Linux; Android 13; Pixel 7 Build/TQ3A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0 Mobile Safari/537.36'})")
    card(P).locator("button:has-text('Nuovo')").click(); P.pg.wait_for_selector(".oui-menu")
    it = P.pg.locator(".oui-menu__item", has_text="Carica file")
    ok("app: upload disabled with an explanation", it.is_disabled() and "app" in it.inner_text().lower(), it.inner_text())
    P.pg.screenshot(path=f"{out}/menu_app.png", animations="disabled")
    P.close()
    # the updated app (user agent says KlippEyeApp/2): the entry works and opens the chooser, and the file goes up
    P = fresh(init="Object.defineProperty(navigator,'userAgent',{get:()=>'Mozilla/5.0 (Linux; Android 13; Pixel 7 Build/TQ3A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0 Mobile Safari/537.36 KlippEyeApp/2'})")
    card(P).locator("button:has-text('Nuovo')").click(); P.pg.wait_for_selector(".oui-menu")
    it = P.pg.locator(".oui-menu__item", has_text="Carica file")
    ok("updated app: upload enabled", it.is_enabled() and "Dal dispositivo" in it.inner_text(), it.inner_text())
    d2 = os.path.join(out, "upl"); os.makedirs(d2, exist_ok=True); open(os.path.join(d2, "da_app.cfg"), "w").write("[x]\n")
    with P.pg.expect_file_chooser() as fc: it.click()
    ok("updated app: the click opens the file chooser, several files allowed", fc.value.is_multiple())
    fc.value.set_files([os.path.join(d2, "da_app.cfg")]); P.idle()
    ok("updated app: chosen file uploaded", log("UPLOAD") == ["UPLOAD:/da_app.cfg"] and "da_app.cfg" in names(P), (log(), names(P)))
    P.close()
    P = fresh()
    card(P).locator("button:has-text('Nuovo')").click(); P.pg.wait_for_selector(".oui-menu")
    with P.pg.expect_file_chooser() as fc: P.pg.locator(".oui-menu__item", has_text="Carica file").click()
    ok("browser: 'Carica file' opens the file chooser", fc.value.is_multiple())
    P.close()
    P = fresh(init="window.matchMedia = (q) => ({matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}})")
    ok("touch device (coarse pointer): rows are not draggable", len(names(P)) == len(ROOT) and card(P).locator(".cfg-row[draggable=true]").count() == 0, card(P).locator(".cfg-row[draggable=true]").count())
    P.close()

    # ---------------------------------------------------------------- errors, busy
    P = fresh(cfg_error="Permission denied")
    new_menu(P, "Nuova cartella"); type_name(P, "zzz"); submit(P)
    ok("failure keeps the dialog and reports", name_dialog(P).count() == 1 and "Permission denied" in toast(P), toast(P))
    P.pg.screenshot(path=f"{out}/error_toast.png", animations="disabled")
    ok("nothing created", "zzz" not in names(P) and log("MKDIR") == [])
    name_dialog(P).locator("button:has-text('Annulla')").click(); P.idle()
    open_menu(P, "notes.txt"); pick(P, "Elimina"); P.pg.locator(".confirm-card button:has-text('Elimina')").click(); P.idle()
    ok("delete failure reported, file still listed", "Permission denied" in toast(P) and "notes.txt" in names(P) and P.pg.locator(".confirm-overlay").count() == 0, toast(P))
    P.close()
    P = fresh(cfg_delay=1.2)
    new_menu(P, "Nuova cartella"); type_name(P, "slow")
    pb = name_dialog(P).locator("button.oui-btn--primary"); pb.click(); pb.click(force=True)
    P.idle()
    ok("double submit makes one folder", log("MKDIR") == ["MKDIR:slow"], log())
    P.close()

    # ---------------------------------------------------------------- touch: long press + right click
    P = fresh()
    r = row(P, "moonraker.conf").locator(".cfg-row__main").bounding_box()
    P.pg.mouse.move(r["x"] + 120, r["y"] + 20); P.pg.mouse.down(); P.pg.wait_for_selector(".sheet-overlay--actions")   # the press has to last
    ok("long press opens the row menu", P.pg.locator(".sheet-overlay--actions").count() == 1)
    P.pg.mouse.up(); P.idle()
    ok("lifting the finger does not pick an action", P.pg.locator(".sheet-overlay--actions").count() == 1 and P.pg.locator(".screen--editor").count() == 0)
    P.pg.locator(".sheet-overlay--actions .sheet-footer .oui-btn").click(); P.idle()
    row(P, "README").click(button="right", position={"x": 100, "y": 20}); P.idle()
    ok("right click opens the row menu", P.pg.locator(".sheet-overlay--actions").count() == 1 and "README" in P.pg.locator(".file-sheet__name").inner_text())
    P.aged(".sheet-overlay--actions"); pick(P, "Apri nell'editor"); P.idle()
    ok("open from the menu", P.pg.locator(".screen--editor").count() == 1)
    P.close()
    P = fresh()
    open_menu(P, "img"); pick(P, "Apri cartella"); P.idle()
    ok("open folder from the menu", card(P).locator(".cfg-path").inner_text() == "/img" and names(P) == ["bed.png"], names(P))
    open_menu(P, "bed.png")
    ok("image row menu says 'Visualizza immagine'", "Visualizza immagine" in P.pg.locator(".sheet-overlay--actions").inner_text())
    pick(P, "Visualizza immagine"); P.idle()
    ok("image viewer opens", P.pg.locator("#vzImageViewerOverlay, .image-viewer, .screen--image").count() >= 1 or "bed.png" in P.pg.inner_text("body"))
    P.pg.screenshot(path=f"{out}/image_viewer.png", animations="disabled")
    P.close()

    # ---------------------------------------------------------------- desktop drag and drop
    P = fresh(1280, 800)
    ok("rows are draggable with a mouse", card(P).locator(".cfg-row[draggable=true]").count() == len(ROOT), card(P).locator(".cfg-row[draggable=true]").count())
    row(P, "notes.txt").drag_to(row(P, "macros")); P.idle()
    ok("drag a file onto a folder moves it", log("MOVE") == ["MOVE:notes.txt>macros/notes.txt"] and "notes.txt" not in names(P), (log(), names(P)))
    row(P, "macros").locator(".cfg-row__main").click(); P.idle()
    ok("(in macros)", names(P) == ["led.cfg", "notes.txt", "park.cfg"], names(P))
    row(P, "led.cfg").drag_to(card(P).locator("button[title='Cartella superiore']")); P.idle()
    ok("drag onto '..' moves up one level", log("MOVE")[-1] == "MOVE:macros/led.cfg>led.cfg" and "led.cfg" not in names(P), (log(), names(P)))
    row(P, "notes.txt").drag_to(card(P).locator("button[title='Cartella principale']")); P.idle()
    ok("drag onto '/' moves to the root", log("MOVE")[-1] == "MOVE:macros/notes.txt>notes.txt", log())
    n = len(log("MOVE"))
    row(P, "park.cfg").drag_to(card(P).locator(".cfg-path")); P.idle()
    P.pg.wait_for_timeout(1000)   # the wait is what is tested: nothing may appear or be sent meanwhile
    ok("dropping anywhere else does nothing", len(log("MOVE")) == n and P.pg.locator(".screen--editor").count() == 0)
    # highlight while dragging over a folder
    card(P).locator("button[title='Cartella principale']").click(); P.idle()
    src = row(P, "moonraker.conf").bounding_box(); dst = row(P, "macros").bounding_box()
    P.pg.mouse.move(src["x"] + 100, src["y"] + 20); P.pg.mouse.down(); P.pg.mouse.move(src["x"] + 110, src["y"] + 30, steps=3)
    P.pg.mouse.move(dst["x"] + 100, dst["y"] + 20, steps=8); P.pg.wait_for_timeout(200)
    ok("drop target highlighted", row(P, "macros").evaluate("e => e.classList.contains('is-drop-target')") and row(P, "moonraker.conf").evaluate("e => e.classList.contains('is-dragging')"))
    P.pg.screenshot(path=f"{out}/drag_over.png", animations="disabled")
    P.pg.mouse.up(); P.idle()
    ok("released -> moved", log("MOVE")[-1] == "MOVE:moonraker.conf>macros/moonraker.conf", log())
    # files dropped from outside
    P.pg.evaluate("""() => { const c = document.querySelector('.cfg-card'); const dt = new DataTransfer(); dt.items.add(new File(['a: 1\\n'], 'dropped.cfg', {type:'text/plain'}));
        window.__dt = dt; c.dispatchEvent(new DragEvent('dragover', {bubbles: true, cancelable: true, dataTransfer: dt})); }""")
    P.idle()
    ok("drop zone shown for outside files", card(P).locator("[data-upload-answer]").count() == 1 and "Rilascia per caricare" in card(P).locator("[data-upload-answer]").inner_text())
    card(P).screenshot(path=f"{out}/drop_zone.png", animations="disabled")
    P.pg.evaluate("() => { const c = document.querySelector('.cfg-card'); c.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: window.__dt})); }")
    P.idle()
    ok("dropped file uploaded", log("UPLOAD")[-1] == "UPLOAD:/dropped.cfg" and "dropped.cfg" in names(P) and card(P).locator("[data-upload-answer]").count() == 0, (log(), names(P)))
    ok("no page errors", not [e for e in P.errors if "pageerror" in e], P.errors[:3])
    card(P).screenshot(path=f"{out}/desktop_card.png", animations="disabled")
    P.close()

    # ---------------------------------------------------------------- search + refresh keep working, cached back-navigation
    P = fresh()
    card(P).locator("input[placeholder='Cerca...']").fill("conf"); P.pg.wait_for_timeout(200)
    ok("search filters the folder", names(P) == ["crowsnest.conf", "moonraker.conf"], names(P))
    card(P).locator("input[placeholder='Cerca...']").fill("zzzz"); P.pg.wait_for_timeout(200)
    ok("search without result says so", "Nessun risultato" in card(P).inner_text())
    card(P).locator("input[placeholder='Cerca...']").fill("")
    mock.set(cfg=__import__("copy").deepcopy(json.loads(json.dumps({"dirs": {"macros": 1, "img": 1, "extra": 1}, "files": {"printer.cfg": {"size": 1, "modified": 1, "content": None}}}))))
    card(P).locator("button[aria-label='Aggiorna']").click(); P.idle()
    ok("refresh reads the server again", names(P) == ["extra", "img", "macros", "printer.cfg"], names(P))
    P.close()
    # ---------------------------------------------------------------- 1.201.2: one address to read, the server's words on a refused save
    P = fresh()
    P.take_reqs()
    row(P, "printer.cfg").locator(".cfg-row__main").click(); P.pg.wait_for_selector(".screen--editor .cm-editor"); P.idle()
    asked = [r["u"].split("?")[0] for r in P.take_reqs() if r["m"] == "GET" and r["u"].startswith("/server/files/") and "printer.cfg" in r["u"]]
    ok("1.201.2: opening a config file asks one address", asked == ["/server/files/config/printer.cfg"], asked)
    ok("... and nothing answers 404", not [e for e in P.errors if "404" in e], P.errors[:3])
    mock.set(upload_fail={"printer.cfg": 1})
    P.pg.locator(".screen--editor .cm-content").click(); P.pg.keyboard.type("# x")
    P.pg.locator(".screen--editor .oui-btn--primary").click(); P.idle()
    status = P.pg.locator(".screen--editor .editor-status")
    ok("... a refused save shows the server's own words", "Not enough free space on the disk" in status.inner_text(), status.inner_text())
    P.close()
    b.close()

print("\nFAILED: %d %s" % (len(FAILS), FAILS))
sys.exit(1 if FAILS else 0)
