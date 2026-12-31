"""Release 1.210.0: a print file, or a folder of them, renamed and moved from the Files page (phone and computer), refused while
the queue or the scheduled prints still name it, and a folder deleted after a yes. 1.211.0: several files selected at once, then deleted or moved.
1.213.0: the question of a delete names what the queue or the scheduled prints wait for. Against the mock.
Usage: files_manage_test.py <html> <outdir> <port>"""
import os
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
B, BR, V = "Benchy_0.2mm_PLA.gcode", "Bracket.gcode", "Vase_mode.gcode"
QUEUED = "Nella coda di stampa: %s. Dopo l'eliminazione la coda si ferma quando ci arriva."
PLANNED = "Tra le stampe programmate: %s. Dopo l'eliminazione la stampa non parte."
WAITS = "è in coda o tra le stampe programmate: prima toglilo da lì"


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if (extra != "" and not cond) else ""), flush=True)


def names(P):
    return [t.strip() for t in P.pg.locator(".file-card__name").all_inner_texts()]


def folders(P):
    return [t.strip() for t in P.pg.locator(".files-folders .cfg-row__name").all_inner_texts()]


def log(prefix):
    return [line for line in mock.gcode() if line.startswith(prefix)]


def toast(P):
    return " | ".join(P.pg.locator(".toast").all_inner_texts())


def sheet_row(P, label):
    sheet = ".sheet-overlay--actions"
    P.pg.wait_for_selector(sheet)
    P.aged(sheet)   # the menu ignores taps for its first 450 ms
    P.pg.locator(sheet + " .file-action", has_text=label).first.click()
    P.idle()


def choose(P, name, label):
    """«Rinomina» or «Sposta in…» for a file: the ⋯ of its tile on a phone, the detail panel on a computer."""
    tile = P.pg.locator('.file-card[title="%s"]' % name)
    if P.vw >= 1100:
        tile.locator(".file-card__name").click()
        P.pg.locator(".desk-detail").get_by_role("button", name=label).click()
        P.idle()
    else:
        tile.locator(".file-card__more").click()
        sheet_row(P, label)


def folder_choose(P, name, label):
    P.pg.locator(".files-folders .cfg-row", has_text=name).locator(".cfg-row__more").click()
    sheet_row(P, label)


def type_name(P, text):
    P.pg.locator(".modal-card input.modal-input").fill(text)


def ok_button(P):
    return P.pg.locator(".modal-card .oui-btn--primary")


def cancel(P):
    for layer in (".modal-card", ".sheet-overlay--folders"):
        if P.pg.locator(layer).count():
            P.pg.locator(layer).get_by_role("button", name="Annulla").click()
    P.idle()


def move_into(P, folder):
    sheet = P.pg.locator(".sheet-overlay--folders")
    sheet.locator(".cfg-pick", has_text=folder).click()
    P.idle()
    sheet.locator(".oui-btn--primary").click()
    P.idle()


with sync_playwright() as p:
    b = p.chromium.launch()

    def fresh(width, **state):
        mock.reset()
        mock.set(**state)
        P = Page(b, mock, width, 900)
        P.goto("files", 2400)
        return P

    for w in (390, 1280):
        t = "[%d] " % w
        P = fresh(w, gcode_dirs=["Boxes"])
        choose(P, BR, "Rinomina")
        ok("1.210.0: %sthe rename dialog holds the file's name" % t, P.pg.locator(".modal-card input.modal-input").input_value() == BR)
        type_name(P, "Clip")
        ok("... " + t + "a name without the ending is refused with the reason", ok_button(P).is_disabled() and ".gcode" in P.pg.locator(".cfg-field-error").inner_text(), P.pg.locator(".cfg-field-error").inner_text())
        type_name(P, "Clip.txt")
        ok("... " + t + "another ending is refused too", ok_button(P).is_disabled())
        type_name(P, "Clip.GCODE")
        ok("... " + t + "the ending is compared without case", ok_button(P).is_enabled())
        type_name(P, V)
        P.idle()
        ok("... " + t + "a name already there is refused", ok_button(P).is_disabled() and P.pg.locator(".cfg-field-error").inner_text() != "")
        type_name(P, "Clip.gcode")
        ok_button(P).click()
        P.idle()
        ok("... " + t + "a rename sends one move", log("MOVE:") == ["MOVE:gcodes/Bracket.gcode>gcodes/Clip.gcode"], log("MOVE:"))
        ok("... " + t + "the list shows the new name", P.poll(lambda: "Clip.gcode" in names(P) and BR not in names(P)), names(P))
        if w >= 1100:
            ok("... " + t + "the panel stays on the renamed file", P.pg.locator(".desk-detail__name").inner_text() == "Clip.gcode", P.pg.locator(".desk-detail__name").inner_text())
        P.close()

        P = fresh(w, gcode_dirs=["Boxes"])
        choose(P, BR, "Sposta in…")
        move_into(P, "Boxes")
        ok("... " + t + "a file moves into a folder", log("MOVE:") == ["MOVE:gcodes/Bracket.gcode>gcodes/Boxes/Bracket.gcode"], log("MOVE:"))
        ok("... " + t + "and leaves the root", P.poll(lambda: BR not in names(P)), names(P))
        P.close()

        P = fresh(w, gcode_dirs=["Boxes"], extra_gcodes=[["Boxes/" + BR, int(time.time()), 5]])
        choose(P, BR, "Sposta in…")
        sheet = P.pg.locator(".sheet-overlay--folders")
        sheet.locator(".cfg-pick", has_text="Boxes").click()
        P.idle()
        ok("... " + t + "a folder that has the name already takes nothing (Moonraker would overwrite)", sheet.locator(".oui-btn--primary").is_disabled() and BR in sheet.locator(".cfg-pick__hint").inner_text() and not log("MOVE:"), sheet.inner_text())
        P.close()

        queued = [{"filename": n, "job_id": "000000000%d" % i, "time_added": time.time() - 60} for i, n in enumerate((BR, "Test/Nested_part.gcode"))]
        planned = [{"id": "s1", "filename": V, "at": int(time.time()) + 3600, "created": int(time.time()), "status": "waiting"}]
        P = fresh(w, gcode_dirs=["Boxes"], queue_on=True, queue=queued, schedule=planned)
        for name, what in ((BR, "in the queue"), (V, "scheduled")):
            choose(P, name, "Rinomina")
            type_name(P, "Other.gcode")
            ok_button(P).click()
            P.idle()
            ok("... %sa file %s is not renamed, and the page says why" % (t, what), WAITS in toast(P) and name in toast(P) and not log("MOVE:"), (toast(P), log("MOVE:")))
            cancel(P)
            choose(P, name, "Sposta in…")
            move_into(P, "Boxes")
            ok("... %sand not moved" % t, not log("MOVE:") and P.pg.locator(".sheet-overlay--folders").count() == 1, log("MOVE:"))
            cancel(P)
        folder_choose(P, "Test", "Rinomina")
        type_name(P, "Old")
        ok_button(P).click()
        P.idle()
        ok("... " + t + "nor a folder that holds a queued file, and the file is named", WAITS in toast(P) and "«Nested_part.gcode»" in toast(P) and not log("MOVE:"), (toast(P), log("MOVE:")))
        cancel(P)
        folder_choose(P, "Test", "Sposta in…")
        move_into(P, "Boxes")
        ok("... " + t + "which does not move either", not log("MOVE:"), log("MOVE:"))
        P.close()

        P = fresh(w)
        folder_choose(P, "Test", "Rinomina")
        type_name(P, "Old")
        ok_button(P).click()
        P.idle()
        ok("... " + t + "a folder is renamed", log("MOVE:") == ["MOVE:gcodes/Test>gcodes/Old"] and P.poll(lambda: folders(P) == ["Old"]), (log("MOVE:"), folders(P)))
        folder_choose(P, "Old", "Elimina dal Raspberry")
        ask = P.pg.locator(".confirm-overlay")
        ok("... " + t + "deleting a folder asks first", ask.count() == 1 and "tutto quello che contiene" in ask.inner_text() and not log("RMDIR:"), ask.all_inner_texts())
        ask.get_by_role("button", name="Annulla").click()
        P.idle()
        ok("... " + t + "Annulla keeps it", folders(P) == ["Old"] and not log("RMDIR:"))
        folder_choose(P, "Old", "Elimina dal Raspberry")
        P.pg.locator(".confirm-overlay").get_by_role("button", name="Elimina").click()
        P.idle()
        ok("... " + t + "Elimina deletes it", log("RMDIR:") == ["RMDIR:gcodes/Old"] and P.poll(lambda: folders(P) == []), (log("RMDIR:"), folders(P)))
        P.close()

        # 1.213.0: the question of a delete says what the queue and the scheduled prints still wait for
        P = fresh(w, gcode_dirs=["Boxes"], queue_on=True, queue=queued + queued[:1], schedule=planned)
        ask = P.pg.locator(".confirm-overlay")
        said = lambda: [x.inner_text() for x in ask.locator("[role=alert]").all()]
        tool = "Elimina" if w >= 1100 else "Elimina dal Raspberry"
        choose(P, BR, tool)
        ok("1.213.0: " + t + "deleting a queued file warns that the queue will stop there", P.poll(lambda: said() == [QUEUED % BR]), said())
        ask.get_by_role("button", name="Annulla").click()
        P.idle()
        choose(P, V, tool)
        ok("... " + t + "a scheduled one, that its print will not start", P.poll(lambda: said() == [PLANNED % V]), said())
        ask.get_by_role("button", name="Elimina").click()
        P.idle()
        ok("... " + t + "and it is deleted all the same", P.poll(lambda: V not in names(P)), names(P))
        choose(P, B, tool)
        P.idle()
        P.pg.wait_for_timeout(500)
        ok("... " + t + "any other file: no warning", ask.count() == 1 and said() == [], said())
        ask.get_by_role("button", name="Annulla").click()
        P.idle()
        folder_choose(P, "Test", "Elimina dal Raspberry")
        ok("... " + t + "a folder with a queued file in it: the file is named", P.poll(lambda: said() == [QUEUED % "Nested_part.gcode"]), said())
        P.close()

        # the guards fail closed: what cannot be read stops the move
        broken = lambda route: route.fulfill(status=500, body="boom")
        P = fresh(w, gcode_dirs=["Boxes"], queue_on=True)
        choose(P, BR, "Sposta in…")
        P.pg.route(re.compile(r"/server/job_queue/status"), broken)
        move_into(P, "Boxes")
        ok("... " + t + "the queue cannot be read: nothing is moved", not log("MOVE:") and "Spostamento non riuscito" in toast(P), (toast(P), log("MOVE:")))
        P.close()
        P = fresh(w, gcode_dirs=["Boxes"])
        choose(P, BR, "Sposta in…")
        sheet = P.pg.locator(".sheet-overlay--folders")
        sheet.locator(".cfg-pick", has_text="Boxes").click()
        P.idle()
        P.pg.route(re.compile(r"/server/files/directory\?path=gcodes%2FBoxes$"), broken)
        sheet.locator(".oui-btn--primary").click()
        P.idle()
        ok("... " + t + "the target folder cannot be read: nothing is moved", not log("MOVE:") and "Spostamento non riuscito" in toast(P), (toast(P), log("MOVE:")))
        P.close()

        P = fresh(w, printing=True, gcode_dirs=["Boxes"])
        choose(P, B, "Rinomina")
        type_name(P, "Boat.gcode")
        ok_button(P).click()
        P.idle()
        ok("... " + t + "the file being printed stays, with the sentence of the delete", "il file è in uso" in toast(P) and not log("MOVE:"), toast(P))
        P.close()

    mock.reset()
    mock.set(gcode_dirs=["parts.old"])
    P = Page(b, mock, 390, 900)
    P.goto("files", 2400)
    ok("1.210.0: a G-code folder named .old is not tagged as a backup", P.poll(lambda: "parts.old" in "".join(folders(P))) and P.pg.locator(".files-folders .cfg-row__tag").count() == 0, P.pg.locator(".files-folders").all_inner_texts())
    P.pg.route(re.compile(r"/server/files/directory\?path=gcodes%2FTest$"), lambda route: route.fulfill(status=500, body="boom"))
    P.pg.locator(".files-folders .cfg-row__main", has_text="Test").click()
    ok("1.210.0: a folder that cannot be read is said", P.poll(lambda: "Impossibile leggere la cartella" in toast(P)), toast(P))
    P.close()

    mock.reset()
    P = Page(b, mock, 390, 900)
    P.goto("files", 2400)
    held = []
    P.pg.route(re.compile(r"/server/files/directory\?path=gcodes%2FTest$"), lambda route: held.append(route))
    P.pg.locator(".files-folders .cfg-row__main", has_text="Test").click()
    P.poll(lambda: len(held) == 1)
    P.pg.get_by_role("button", name="Cartella superiore").click()
    P.idle()
    held[0].fulfill(status=500, body="boom")
    P.idle()
    P.pg.locator(".files-folders .cfg-row__main", has_text="Test").click()
    P.poll(lambda: len(held) == 2)
    held[1].fulfill(status=500, body="boom")
    ok("1.211.0: a read that failed after its folder was left does not silence the next one", P.poll(lambda: "Impossibile leggere la cartella" in toast(P)), toast(P))
    P.close()

    # the editor follows a move of its own root only
    mock.reset()
    P = Page(b, mock, 1280, 900)
    P.goto("config", 2400)
    P.pg.locator(".cfg-row__main", has_text="notes.txt").click()
    P.pg.wait_for_selector(".screen--editor .cm-editor, .desk-editor .cm-editor")
    P.idle()
    P.pg.evaluate("() => window.dispatchEvent(new CustomEvent('klippeye:config-moved', { detail: { from: 'notes.txt', to: 'moved.txt', root: 'gcodes' } }))")
    P.idle()
    title = P.pg.locator(".desk-editor").inner_text()
    ok("1.210.0: a G-code move leaves the config file open with the same path", "notes.txt" in title and "moved.txt" not in title, title[:200])
    P.close()

    # 1.211.0: several files at once
    N = "Nested_part.gcode"
    C = "Calibration_cube_long_filename_for_wrapping_test.gcode"

    def tile(P, name):
        return P.pg.locator('.file-card[title="%s"]' % name)

    def press(P, what):
        what.tap() if getattr(P, "touch", False) else what.click()
        P.idle()

    def bar(P, label):
        return P.pg.locator(".files-select").get_by_role("button", name=label, exact=True)

    def count(P):
        return P.pg.locator(".files-select__count").inner_text() if P.pg.locator(".files-select").count() else None

    def picked(P):
        return [t.get_attribute("title") for t in P.pg.locator('.file-card[aria-checked="true"]').all()]

    def select(width, *chosen, **state):
        mock.reset()
        mock.set(**state)
        P = Page(b, mock, width, 900, touch=width < 1100)
        P.touch = width < 1100
        P.goto("files", 2400)
        press(P, P.pg.locator("[data-files-select]"))
        for name in chosen:
            press(P, tile(P, name))
        return P

    def delete(P):
        press(P, bar(P, "Elimina"))
        press(P, P.pg.locator(".confirm-overlay").get_by_role("button", name="Elimina"))

    def deletes():
        return [line[len("DELETE:"):] for line in log("DELETE:")]

    for w in (390, 1280):
        t = "[%d] " % w
        P = select(w)
        ok("1.211.0: %sSeleziona turns the tiles into check boxes, without their buttons" % t,
           P.pg.locator('.file-card[role="checkbox"][aria-checked="false"]').count() == 4 and P.pg.locator(".file-card button").count() == 0 and count(P) == "Selezionati: 0",
           (P.pg.locator(".file-card button").count(), count(P)))
        ok("... " + t + "nothing selected: nothing to delete or move", bar(P, "Elimina").is_disabled() and bar(P, "Sposta in…").is_disabled())
        press(P, tile(P, BR))
        tile(P, V).focus()
        P.pg.keyboard.press(" ")
        P.idle()
        ok("... " + t + "a tap and the space bar select", picked(P) == [V, BR] and count(P) == "Selezionati: 2", (picked(P), count(P)))
        tile(P, BR).dispatch_event("contextmenu")
        P.idle()
        ok("... " + t + "a tap never starts a print, and no menu opens", P.pg.locator(".confirm-overlay, .sheet-overlay").count() == 0 and not log("SDCARD"), log(""))
        press(P, bar(P, "Elimina"))
        ask = P.pg.locator(".confirm-overlay")
        ok("... " + t + "Elimina asks once, with the number", ask.count() == 1 and "2 file" in ask.inner_text() and not deletes(), ask.all_inner_texts())
        ask.get_by_role("button", name="Elimina").dblclick()
        P.idle()
        ok("... " + t + "a double tap deletes the two once", deletes() == [V, BR] and P.poll(lambda: names(P) == [B, C]), (deletes(), names(P)))
        ok("... " + t + "and the page says how many went", "File eliminati: 2" in toast(P) and count(P) == "Selezionati: 0", (toast(P), count(P)))
        press(P, bar(P, "Fatto"))
        ok("... " + t + "Fatto ends the selection", count(P) is None and P.pg.locator('.file-card[role="checkbox"]').count() == 0)
        P.close()

        # one of three is being printed
        P = select(w, B, V, BR, printing=True)
        delete(P)
        ok("... " + t + "the printing file stays selected, the other two go", P.poll(lambda: names(P) == [B, C]) and picked(P) == [B], (names(P), picked(P)))
        ok("... " + t + "and the message names it and says why", B in toast(P) and "il file è in uso" in toast(P) and "File eliminati: 2" in toast(P) and "Eliminazione non riuscita" in toast(P), toast(P))
        P.close()

        # the run is slow: the card says so and takes no second order
        P = select(w, V, BR)
        held = []
        P.pg.route(re.compile(r"/server/files/gcodes/.*"), lambda route: held.append(route) if route.request.method == "DELETE" else route.fallback())
        delete(P)
        ok("... " + t + "while it runs the bar says so and its buttons are off",
           count(P) == "Operazione in corso..." and all(bar(P, n).is_disabled() for n in ("Tutti", "Sposta in…", "Elimina", "Fatto")), count(P))
        press(P, tile(P, B))
        P.pg.evaluate("() => window.klippeyeBack()")
        P.idle()
        ok("... " + t + "a tap and back change nothing meanwhile", count(P) == "Operazione in corso..." and picked(P) == [V, BR], (count(P), picked(P)))
        ok("... " + t + "one file after the other", len(held) == 1, len(held))
        held[0].continue_()
        P.poll(lambda: len(held) == 2)
        held[1].continue_()
        ok("... " + t + "then the bar is free again", P.poll(lambda: count(P) == "Selezionati: 0"), count(P))
        P.close()

        # move two
        P = select(w, V, BR)
        press(P, bar(P, "Sposta in…"))
        move_into(P, "Test")
        ok("... " + t + "two files move into a folder", sorted(log("MOVE:")) == ["MOVE:gcodes/%s>gcodes/Test/%s" % (n, n) for n in (BR, V)], log("MOVE:"))
        ok("... " + t + "leave the list and the selection", P.poll(lambda: names(P) == [B, C] and count(P) == "Selezionati: 0"), (names(P), count(P)))
        ok("... " + t + "and the page says where and how many", "File spostati in /Test: 2" in toast(P) and P.pg.locator(".sheet-overlay--folders").count() == 0, toast(P))
        P.close()

        P = select(w, V, BR, queue_on=True, queue=[{"filename": BR, "job_id": "0000000001", "time_added": time.time() - 60}])
        press(P, bar(P, "Sposta in…"))
        move_into(P, "Test")
        sheet = P.pg.locator(".sheet-overlay--folders")
        ok("... " + t + "a queued one stays with its reason, the other goes", log("MOVE:") == ["MOVE:gcodes/%s>gcodes/Test/%s" % (V, V)] and BR in toast(P) and WAITS in toast(P), (log("MOVE:"), toast(P)))
        ok("... " + t + "it is still selected, and the sheet keeps only that one", P.poll(lambda: picked(P) == [BR]) and sheet.locator(".cfg-pick__item").inner_text() == BR, (picked(P), sheet.all_inner_texts()))
        sheet.locator(".oui-btn--primary").click()
        P.idle()
        ok("... " + t + "a retry concerns that one only", len(log("MOVE:")) == 1 and V not in toast(P).split("Spostamento non riuscito")[-1], (log("MOVE:"), toast(P)))
        P.close()

        # a search spans folders: what is already in the target is left alone, without a word
        P = fresh(w)
        P.pg.locator(".files-search__input").fill("gcode")
        P.idle()
        press(P, P.pg.locator("[data-files-select]"))
        press(P, tile(P, BR))
        press(P, tile(P, N))
        press(P, bar(P, "Sposta in…"))
        move_into(P, "Test")
        ok("... " + t + "a file already in the folder is skipped silently", log("MOVE:") == ["MOVE:gcodes/Bracket.gcode>gcodes/Test/Bracket.gcode"] and "esiste" not in toast(P) and "non riuscito" not in toast(P) and P.pg.locator(".sheet-overlay--folders").count() == 0, (log("MOVE:"), toast(P)))
        P.close()

        # 1.213.1: the buttons as on the configuration files: one «New» menu, the two of the selection that act under the others
        P = fresh(w)
        line = lambda *found: len({round(one.bounding_box()["y"] + one.bounding_box()["height"] / 2) for one in found}) == 1
        new = P.pg.locator(".files-card .cfg-head-actions button", has_text="Nuovo")
        ok("1.213.1: " + t + "«Nuovo» and Select are the only buttons, on one line" + (", the title's" if w >= 1100 else ""), line(*([P.pg.locator(".files-card .oui-card-title")] if w >= 1100 else []), new, P.pg.locator("[data-files-select]")) and P.pg.locator(".files-card .cfg-head-actions button").count() == 2, P.pg.locator(".files-card .oui-card__head").inner_text())
        ok("... " + t + "Select has its name, also as an icon", P.pg.locator(".files-card").get_by_role("button", name="Seleziona", exact=True).count() == 1)
        press(P, new)
        ok("... " + t + "the menu has the folder and the upload, no new file", P.pg.locator(".oui-menu__title").all_inner_texts() == ["Nuova cartella", "Carica file"], P.pg.locator(".oui-menu__title").all_inner_texts())
        with P.pg.expect_file_chooser(timeout=5000) as chooser:
            press(P, P.pg.locator(".oui-menu__item", has_text="Carica file"))
        ok("... " + t + "«Carica file» opens the device's files, several at once", chooser.value.is_multiple())
        press(P, P.pg.locator("[data-files-select]"))
        first, act = [P.pg.locator(".files-select__count"), bar(P, "Tutti"), bar(P, "Fatto")], [bar(P, "Sposta in…"), bar(P, "Elimina")]
        ok("... " + t + ("the bar is one line" if w >= 1100 else "the bar: the count, All and Done, then Move and Delete under them"), line(*first) and line(*act) and line(first[0], act[0]) == (w >= 1100), [one.bounding_box() for one in first + act])
        P.close()

        # All, with a search
        P = fresh(w)
        P.pg.locator(".files-search__input").fill("br")
        P.idle()
        press(P, P.pg.locator("[data-files-select]"))
        press(P, bar(P, "Tutti"))
        ok("... " + t + "Tutti selects the matches only", count(P) == "Selezionati: 2" and picked(P) == [C, BR], (count(P), picked(P)))
        delete(P)
        ok("... " + t + "and only they are deleted", sorted(deletes()) == [BR, C], deletes())
        P.close()

        # All takes the files behind «Show more» too; changing the search or the folder, or going back, ends the selection
        P = select(w, extra_gcodes=[["many_%03d.gcode" % i, 1000 + i, 5] for i in range(70)])
        press(P, bar(P, "Tutti"))
        ok("... " + t + "Tutti takes the files behind «Mostra altri» too", count(P) == "Selezionati: 74" and P.pg.locator(".file-card").count() == 60, count(P))
        top = P.pg.evaluate("""() => { const bar = document.querySelector('.files-select'); let box = bar; while (box && !/auto|scroll/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
            const scroller = box && box !== document.body && box !== document.documentElement ? box : window; scroller.scrollBy(0, 900);
            return new Promise((done) => setTimeout(() => done([bar.getBoundingClientRect().top, document.documentElement.scrollWidth - document.documentElement.clientWidth]), 300)); }""")
        ok("... " + t + "the bar stays in view while the files scroll", 0 < top[0] < 400 and top[1] <= 0, top)
        P.pg.locator(".files-search__input").fill("many_00")
        P.idle()
        ok("... " + t + "a search ends the selection", count(P) is None, count(P))
        P.pg.locator(".files-search__input").fill("")
        P.idle()
        press(P, P.pg.locator("[data-files-select]"))
        ok("... " + t + "and nothing comes back selected", count(P) == "Selezionati: 0", count(P))
        press(P, tile(P, B))
        press(P, P.pg.locator(".files-folders .cfg-row__main", has_text="Test"))
        ok("... " + t + "another folder ends it", count(P) is None, count(P))
        press(P, P.pg.locator("[data-files-select]"))
        was = P.pg.evaluate("() => window.klippeyeBack()")
        P.idle()
        ok("... " + t + "the back button ends it", was and count(P) is None, (was, count(P)))
        P.close()

        focused = "() => { const a = document.activeElement; return a.hasAttribute('data-files-select') ? 'select' : a.closest('.files-select') ? a.textContent : a.tagName + ' ' + a.className; }"
        # the keyboard stays on a control that is there; the count's live region is there before its first text
        P = fresh(w, extra_gcodes=[["many_%03d.gcode" % i, 1000 + i, 5] for i in range(20)])
        live = P.pg.locator(".files-card [data-files-status][role=status]")
        ok("... " + t + "the count's live region is on the page before the selection", live.count() == 1 and live.inner_text() == "" and P.pg.locator(".files-card [role=status]").count() == 1, live.count())
        live.first.evaluate("e => (e.__was = true)") if live.count() else None
        P.pg.locator("[data-files-select]").focus()
        y = P.pg.evaluate("() => scrollY")
        P.pg.keyboard.press("Enter")
        P.idle()
        ok("... " + t + "and is the node that says the first count", live.count() == 1 and live.evaluate("e => e.__was === true && e.textContent") == "Selezionati: 0", live.count())
        ok("... " + t + "Seleziona moves the focus to the bar, without a jump", P.pg.evaluate(focused) == "Tutti" and P.pg.evaluate("() => scrollY") == y, (P.pg.evaluate(focused), y))
        bar(P, "Fatto").focus()
        P.pg.keyboard.press("Enter")
        P.idle()
        ok("... " + t + "Fatto gives it back to Seleziona", P.pg.evaluate(focused) == "select", P.pg.evaluate(focused))
        press(P, P.pg.locator("[data-files-select]"))
        press(P, tile(P, BR))
        delete(P)
        ok("... " + t + "after a delete the focus is on a control of the bar", P.poll(lambda: P.pg.evaluate(focused) == "Tutti"), P.pg.evaluate(focused))
        press(P, tile(P, V))
        press(P, bar(P, "Sposta in…"))
        move_into(P, "Test")
        ok("... " + t + "and after a move", P.poll(lambda: P.pg.evaluate(focused) == "Tutti"), P.pg.evaluate(focused))
        P.close()

        # back (and Escape) with the question open closes the question only
        P = select(w, V, BR)
        for how, do in (("back", lambda: P.pg.evaluate("() => window.klippeyeBack()")), ("Escape", lambda: P.pg.keyboard.press("Escape"))):
            press(P, bar(P, "Elimina"))
            do()
            P.idle()
            ok("... %s%s closes the question and keeps the selection" % (t, how), P.pg.locator(".confirm-overlay").count() == 0 and count(P) == "Selezionati: 2" and not deletes(), (count(P), deletes()))
        P.close()

        # more than three stay: three names and how many more
        P = select(w, extra_gcodes=[["many_1.gcode", 5, 5]], delete_error="nope")
        press(P, bar(P, "Tutti"))
        delete(P)
        ok("... " + t + "five failures: three names and +2", P.poll(lambda: "%s, %s, %s +2 (nope)" % (B, C, V) in toast(P)), toast(P))
        P.close()

        # one file of the selection that fails is named too
        P = select(w, BR, queue_on=True)
        press(P, bar(P, "Sposta in…"))
        P.pg.route(re.compile(r"/server/job_queue/status"), lambda route: route.fulfill(status=500, body="boom"))
        move_into(P, "Test")
        ok("... " + t + "one selected file that fails to move is named", BR in toast(P) and "Spostamento non riuscito" in toast(P), toast(P))
        cancel(P)
        ok("... " + t + "and closing its sheet leaves the focus on a control", P.pg.evaluate(focused) in ("Tutti", "Sposta in…"), P.pg.evaluate(focused))
        P.close()

        # 1.213.0: the same warnings for several files at once; a queue that cannot be read does not hide the schedule
        waiting = {"queue_on": True, "queue": [{"filename": BR, "job_id": "0000000001", "time_added": time.time() - 60}],
                   "schedule": [{"id": "s1", "filename": V, "at": int(time.time()) + 3600, "created": int(time.time()), "status": "waiting"}]}
        for broken_queue, expected in ((False, [QUEUED % BR, PLANNED % V]), (True, [PLANNED % V])):
            P = select(w, V, BR, B, **waiting)
            if broken_queue:
                P.pg.route(re.compile(r"/server/job_queue/status"), lambda route: route.fulfill(status=500, body="boom"))
            press(P, bar(P, "Elimina"))
            alerts = P.pg.locator(".confirm-overlay [role=alert]")
            ok("1.213.0: %sseveral files, %s: %d warning(s)" % (t, "the queue not readable" if broken_queue else "one queued and one scheduled", len(expected)), P.poll(lambda: alerts.all_inner_texts() == expected), alerts.all_inner_texts())
            P.close()

        # a file that leaves the list leaves the selection
        P = select(w, V, BR)
        mock.set(deleted=[BR])
        ok("... " + t + "a file that is gone is not selected any more", P.poll(lambda: count(P) == "Selezionati: 1", 20000), count(P))
        mock.set(deleted=[])
        ok("... " + t + "nor when it comes back", P.poll(lambda: BR in names(P), 20000) and picked(P) == [V], picked(P))
        P.close()

    # the bar fits a 320 px phone in every language
    langs = sorted(f[:-5] for f in os.listdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../frontend/src/i18n")) if f.endswith(".json"))
    bad, split, tight = {}, {}, {}
    for lang in ["en"] + langs:
        mock.reset()
        mock.set(queue_on=True, queue=[{"filename": n, "job_id": "000000000%d" % i, "time_added": time.time() - 60} for i, n in enumerate((C, B, BR, V))],
                 schedule=[{"id": "s1", "filename": C, "at": int(time.time()) + 3600, "created": int(time.time()), "status": "waiting"}])
        P = Page(b, mock, 320, 700, locale=lang, wide_font=True, touch=True)
        P.goto("files", 2000)
        P.pg.locator("[data-files-select]").tap()
        P.pg.locator(".file-card").first.tap()
        P.idle()
        found = P.pg.evaluate(STICKS, ".files-select") + P.pg.evaluate(STICKS, ".files-card .oui-card__head")
        if found:
            bad[lang] = found
        y = [round(one.bounding_box()["y"] + one.bounding_box()["height"] / 2) for one in P.pg.locator(".files-select button").all()]
        if not y[0] == y[1] < y[2] <= y[3]:
            split[lang] = y
        if lang == "de":
            P.pg.screenshot(path=os.path.join(out, "select_320_de.png"))
        P.pg.locator(".files-select").get_by_role("button").nth(0).tap()   # All
        P.pg.locator(".files-select .oui-btn--danger-soft").tap()
        P.pg.wait_for_selector(".confirm-overlay [role=alert]")
        P.idle()
        card = P.pg.locator(".confirm-card").bounding_box()
        found = P.pg.evaluate(STICKS, ".confirm-card")
        if found or card["y"] < 0 or card["y"] + card["height"] > 700 or P.pg.locator(".confirm-overlay [role=alert]").count() != 2:
            tight[lang] = (found, card)
        if lang == "de":
            P.pg.screenshot(path=os.path.join(out, "delete_320_de.png"))
        P.close()
    ok("1.211.0: the bar and the card's tools fit 320 px in every language", len(langs) >= 12 and not bad, (len(langs), bad))
    ok("1.213.1: and the bar's buttons go in their order: All and Done together, then Move and Delete", not split, split)
    ok("1.213.0: the question with both warnings fits 320 px in every language", not tight, tight)
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
