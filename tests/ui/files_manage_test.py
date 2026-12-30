"""Release 1.210.0: a print file, or a folder of them, renamed and moved from the Files page (phone and computer), refused while
the queue or the scheduled prints still name it, and a folder deleted after a yes. Against the mock.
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
    b.close()

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
