"""Release 1.40.0 (roadmap 6c part 2): the print files searched by name and in the chosen order (newest / oldest, name,
print time, filament, size, last printed — kept on this device), and «Dettagli» in the long-press menu with what
shows of a file (slicer, times, layer heights, filament, temperatures, last print). Against the mock.
Usage: files_search_test.py <html> <outdir> <port>"""
import os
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
B, C, V, BR, N = "Benchy_0.2mm_PLA.gcode", "Calibration_cube_long_filename_for_wrapping_test.gcode", "Vase_mode.gcode", "Bracket.gcode", "Nested_part.gcode"


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def wait_until(fn, timeout=8.0, step=0.2):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        CUR[0].pg.wait_for_timeout(int(step * 1000))
    return bool(fn())


def names(P):
    return [t.strip() for t in P.pg.locator(".file-card__name").all_inner_texts()]


def sort(P, key):
    P.pg.locator(".files-sort__btn").click()
    P.pg.wait_for_selector(".oui-menu")
    P.pg.locator('.oui-menu [data-sort="%s"]' % key).click()
    P.settle(300)


with sync_playwright() as p:
    b = p.chromium.launch()
    mock.reset()
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.goto("files", 2400)
    pg = P.pg
    ok("by default: newest first", wait_until(lambda: names(P) == [B, C, V, BR]), names(P))
    sort(P, "name")
    ok("Nome A→Z (the file's name, not its folder)", wait_until(lambda: names(P) == [B, BR, C, V]), names(P))
    sort(P, "time")
    ok("Stampa più breve prima (every file's metadata is read for it)", wait_until(lambda: names(P) == [V, C, BR, B], 12), names(P))
    sort(P, "time-desc")
    ok("Stampa più lunga prima", wait_until(lambda: names(P) == [B, BR, C, V]), names(P))
    sort(P, "filament")
    ok("Più filamento prima (weight, else from the length)", wait_until(lambda: names(P) == [BR, C, V, B]), names(P))
    sort(P, "size")
    ok("Più grandi prima", wait_until(lambda: names(P) == [BR, C, B, V]), names(P))
    sort(P, "printed")
    ok("Stampati più di recente prima (never printed: by name, after)", wait_until(lambda: names(P) == [B, BR, C, V]), names(P))
    pg.reload()
    pg.wait_for_timeout(2400)
    ok("the order stays on this device", wait_until(lambda: names(P) == [B, BR, C, V], 12) and "Stampati più di recente" in pg.locator(".files-sort__btn").inner_text(), names(P))
    sort(P, "oldest")
    ok("Più vecchi prima", wait_until(lambda: names(P) == [BR, V, C, B]), names(P))
    search = pg.locator(".files-search__input")
    pg.locator(".files-search svg").click()
    ok("1.208.2: a tap on the lens writes in the search", search.evaluate("(e) => e === document.activeElement"))
    search.fill("cal")
    ok("search 'cal': only the calibration cube, the count says 1 / 5", wait_until(lambda: names(P) == [C]) and "1 / 5" in pg.locator(".files-sort .oui-badge").inner_text())
    search.fill("test/")
    ok("search by folder: Test/Nested_part", wait_until(lambda: names(P) == [N]))
    search.fill("zzz")
    ok("nothing found says so", wait_until(lambda: "Nessun file corrisponde a «zzz»" in pg.locator(".files-notice").inner_text()))
    search.fill("")
    pg.screenshot(path=out + "/list.png")

    # 1.56: the ⋯ button of a tile opens the same menu (the long press stays)
    pg.locator(".file-card", has_text="Benchy").first.locator(".file-card__more").click()
    ok("the ⋯ button opens the file's menu", wait_until(lambda: pg.locator(".sheet-overlay--actions .file-action", has_text="Dettagli").count() == 1))
    pg.wait_for_timeout(600)  # the menu ignores taps for its first 450 ms (lifting the finger must not pick a row)
    pg.locator(".sheet-overlay--actions .sheet-footer button").click()
    ok("... which closes with Annulla", wait_until(lambda: pg.locator(".sheet-overlay--actions").count() == 0))

    # details
    card = pg.locator(".file-card", has_text="Benchy").first
    card.scroll_into_view_if_needed()   # 1.198.17: two columns, the card can be below the fold
    box = card.bounding_box()
    pg.mouse.move(box["x"] + 40, box["y"] + 40)
    pg.mouse.down()
    pg.wait_for_selector(".sheet-overlay--actions")   # held until the menu is there: a slow page can see a timed release before its own 500 ms timer
    pg.mouse.up()
    pg.wait_for_timeout(500)
    ok("the long-press menu has 'Dettagli'", pg.locator(".file-action", has_text="Dettagli").count() == 1)
    pg.locator(".file-action", has_text="Dettagli").click()
    sheet = pg.locator(".file-details")
    ok("the details: slicer, estimated time, layer heights, filament, temperatures, last print",
       wait_until(lambda: "OrcaSlicer 2.1.1" in sheet.inner_text() and "Altezza del primo layer" in sheet.inner_text() and "0,25 mm" in sheet.inner_text()
                  and "PLA · Generic PLA" in sheet.inner_text() and "215 °C" in sheet.inner_text() and "60 °C" in sheet.inner_text() and "4,20 m" in sheet.inner_text()
                  and "12,4 g" in sheet.inner_text() and "Ultima stampa" in sheet.inner_text()), sheet.inner_text() if sheet.count() else "")
    pg.screenshot(path=out + "/details.png")
    sheet.get_by_role("button", name="Avvia stampa").click()
    ok("'Avvia stampa' from the details asks to confirm the print", wait_until(lambda: pg.locator(".confirm-card", has_text="Benchy").count() == 1))
    pg.locator(".confirm-card").get_by_role("button", name="Annulla").click()
    P.close()

    # 1.201.5: grams: the slicer's total, else the sum of its tools, else 2.98 g per metre of 1.75 mm filament
    for extra, shown, what in (({"filament_weight_total": 4.2}, "4 g", "the slicer's total"), ({"filament_weight_total": 0, "filament_weights": [2, 3], "filament_total": 10000}, "5 g", "the sum of the tools"),
                               ({"filament_weight_total": 0, "filament_total": 1000}, "3 g", "from the length")):
        mock.reset()
        mock.set(meta_extra=extra)
        for width, fact in ((390, ".file-card__fact"), (1440, ".desk-detail")):
            P = Page(b, mock, width, 900)
            CUR[0] = P
            P.goto("files", 2400)
            text = lambda: " ".join(P.pg.locator(fact).all_inner_texts())
            ok("1.201.5: %s, %d px: %s" % (what, width, shown), wait_until(lambda: " " + shown in " " + " ".join(text().split())), text())
            P.close()
    mock.reset()

    # 1.210.0: folders, on a phone and on a computer
    for width in (390, 1280):
        t = "[%d] " % width
        mock.reset()
        mock.set(extra_gcodes=[[".thumbs/leftover.gcode", 1, 5]])
        P = Page(b, mock, width, 900)
        CUR[0] = P
        P.goto("files", 2400)
        pg = P.pg
        folder_names = lambda: [x.strip() for x in pg.locator(".files-folders .cfg-row__name").all_inner_texts()]
        ok("1.210.0: %sthe root shows the folder «Test», not what is in it, nor a hidden folder" % t, wait_until(lambda: folder_names() == ["Test"] and len(names(P)) == 4) and N not in names(P), (folder_names(), names(P)))
        ok("... " + t + "and no way up", pg.locator(".files-path").count() == 0)
        pg.locator(".files-folders .cfg-row__main", has_text="Test").click()
        ok("... " + t + "opening it shows its file and the path", wait_until(lambda: names(P) == [N] and pg.locator(".files-path .cfg-path").inner_text() == "/Test" and folder_names() == []), (names(P), folder_names()))
        pg.locator(".files-path").get_by_role("button", name="Cartella superiore").click()
        ok("... " + t + "«Parent folder» goes back", wait_until(lambda: folder_names() == ["Test"] and pg.locator(".files-path").count() == 0))
        pg.locator(".files-search__input").fill("nested")
        ok("... " + t + "a search from the root finds it, without folder rows", wait_until(lambda: names(P) == [N] and folder_names() == []), (names(P), folder_names()))
        pg.locator(".files-search__input").fill("")
        pg.locator(".files-card .cfg-head-actions button", has_text="Nuovo").click()
        pg.locator(".oui-menu__item", has_text="Nuova cartella").click()
        pg.locator(".modal-card input.modal-input").fill("Boxes")
        pg.locator(".modal-card .oui-btn--primary").click()
        ok("... " + t + "a new folder appears though it is empty", wait_until(lambda: folder_names() == ["Boxes", "Test"]) and "MKDIR:gcodes/Boxes" in mock.gcode(), (folder_names(), mock.gcode()))
        pg.locator(".files-folders .cfg-row__main", has_text="Boxes").click()
        ok("... " + t + "and says it is empty", wait_until(lambda: "Cartella vuota" in pg.locator(".files-notice").all_inner_texts()), pg.locator(".files-notice").all_inner_texts())
        pg.locator('.files-card input[type="file"]').set_input_files(files=[{"name": "Lid.gcode", "mimeType": "text/plain", "buffer": b"G28\n"}])
        ok("... " + t + "an upload lands in the folder shown", wait_until(lambda: "UPLOAD_GCODES:Boxes/Lid.gcode" in mock.gcode()), mock.gcode())
        P.close()
    mock.reset()

    # computer
    P = Page(b, mock, 1440, 900)
    CUR[0] = P
    P.goto("files", 2400)
    ok("desktop: the detail panel shows the first file (newest)", wait_until(lambda: "Benchy" in P.pg.locator(".desk-detail__name").inner_text()))
    sort(P, "oldest")
    ok("... and follows the order (oldest first: the bracket)", wait_until(lambda: "Bracket" in P.pg.locator(".desk-detail__name").inner_text()), P.pg.locator(".desk-detail__name").inner_text())
    P.pg.locator(".desk-detail").get_by_role("button", name="Dettagli").click()
    ok("... and has 'Dettagli'", wait_until(lambda: P.pg.locator(".file-details").count() == 1))
    P.close()
    # 1.201.14: a file Moonraker has not read yet (404) is asked again, not kept as having nothing
    mock.reset()
    mock.set(unscanned=["Benchy_0.2mm_PLA.gcode"])
    P = Page(b, mock, 390, 844)
    CUR[0] = P
    P.page_errors_expected = True
    P.goto("files", 2500)
    benchy = P.pg.locator('.file-card[title="Benchy_0.2mm_PLA.gcode"]')
    before = benchy.inner_text()
    mock.set(unscanned=[])
    ok("1.201.14: a file read after its first look gets its time without a reload", "2 h" not in before and wait_until(lambda: "2 h" in benchy.inner_text(), 14), (before, benchy.inner_text()))
    P.close()

    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
