"""Release 1.106: the local model on Settings → AI monitor → Local model (its own page since 1.208.0): none installed (it says the monitor works without, no switches),
KlippEye's model in use (version, last look, what it did, its switches, the way to its thresholds); its thresholds in their
own group on Monitor thresholds; 320 px. Release 1.107: the personal layer (off at first: only its switch; on: how many
examples, learn now, import / export / remove the imported ones). Against the mock.
Usage: local_model_test.py <html> <outdir> <port>"""
import json
import os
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


def state():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/state").read())


def wait_until(fn, seconds=6):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(0.15)
    return False


def open_page(b, page, w=390, h=844, **st):
    mock.reset()
    mock.set(**st)
    P = Page(b, mock, w, h)
    P.goto("home", 1400)
    P.pg.locator(".header-btn--menu").click()
    P.pg.wait_for_selector(".drawer")
    P.settle(450)
    for name in ("ai", page) if page == "localmodel" else (page,):   # 1.208.0: the local model has a page inside the AI monitor's
        P.pg.click('.set-entry[data-page="%s"]' % name)
        P.settle(1200)
    return P


learned_group = '.set-group:has([data-false-alarms])'

with sync_playwright() as p:
    b = p.chromium.launch()
    P = open_page(b, "localmodel")
    box = P.pg.locator("[data-local-model]")
    ok("no model installed: it says so, the monitor works without; no switches", box.count() == 1 and box.get_attribute("data-local-model") == "none"
       and "Nessun modello locale" in box.inner_text() and P.pg.locator('.set-switch:has-text("Usa il modello locale")').count() == 0, box.inner_text() if box.count() else "")
    P.close()

    model = {"available": True, "source": "base", "version": "20261120-1015", "threshold": 0.62, "size": 224,
             "last": {"score": 87.4, "checks": 120, "filtered": 9, "asked": 3}}
    P = open_page(b, "localmodel", local_model=model)
    box = P.pg.locator("[data-local-model]")
    page = P.pg.locator(".drawer__body").inner_text()
    ok("KlippEye's model in use: its version and last look", box.get_attribute("data-local-model") == "base" and "il modello di KlippEye" in box.inner_text()
       and "20261120-1015" in box.inner_text() and "87%" in box.inner_text(), box.inner_text())
    ok("... what it did, its two switches (1.164.0: no «stop on the local model alone»), the way to its thresholds", "allarmi tenuti lontano dall'IA online: 9" in page and "Usa il modello locale" in page
       and "Ferma col solo modello locale" not in page and P.pg.locator('[data-go="detector"]').count() >= 1, page[-900:])
    P.shot(os.path.join(out, "local_model_ai.png"))
    ok("1.125: «False alarms it learned»: none yet, what teaches it", P.pg.locator('[data-false-alarms="0"]').count() == 1
       and "Falso allarme" in P.pg.locator("[data-false-alarms]").inner_text() and P.pg.locator(learned_group + " button:not(.help-btn)").count() == 0, P.pg.locator(learned_group).inner_text())
    P.pg.locator("[data-local-test]").click()
    P.settle(800)
    ok("1.124: «Try the local model now» on its page: its score, its verdict, the views", "62,5%" in P.pg.locator("[data-local-try]").inner_text()
       and "in dubbio" in P.pg.locator("[data-local-try]").inner_text() and "sul pezzo" in P.pg.locator("[data-local-try]").inner_text(), P.pg.locator(".monitor-try").inner_text())
    P.pg.locator('[data-go="detector"]').last.click()
    P.settle(1000)
    page = P.pg.locator(".drawer__body").inner_text()
    ok("1.124: Monitor thresholds: «How watchful it is», Balanced chosen; the numbers folded under «Fine adjustments»",
       "QUANTO È ATTENTO" in page.upper() and P.pg.locator('.set-chips .is-selected').inner_text() == "Equilibrato" and "In dubbio da" not in page
       and P.pg.locator('[data-fine="closed"]').count() == 1, page[:900])
    P.pg.locator("[data-fine]").click()
    P.settle(600)
    page = P.pg.locator(".drawer__body").inner_text()
    ok("... opened: the group «Local model» with its three thresholds (the switches are not repeated)",
       "MODELLO LOCALE" in page.upper() and "In dubbio da" in page and "Sicuro da" in page and "Ogni quanto guarda da solo" in page and "Usa il modello locale" not in page, page[-1200:])
    doubt = P.pg.locator('.set-num:has(#set-num-local_doubt) .set-num__bounds').inner_text()
    sure = P.pg.locator('.set-num:has(#set-num-local_sure) .set-num__bounds').inner_text()
    ok("... «In doubt from» ends below «Sure from» (75% with 80%), «Sure from» starts above «In doubt from» (36%)", "75" in doubt and "36" in sure, (doubt, sure))
    P.pg.locator('.set-chips .oui-chip', has_text="Nota di più").first.click()
    P.settle(1600)
    sent = [c for c in state()["brain_cfg_log"] if "local_doubt" in c]
    ok("1.124: «Notices more»: OpenCV and the local model set together in one change",
       sent and sent[-1].get("local_doubt") == 25 and sent[-1].get("score_threshold") == 1.5 and sent[-1].get("trigger_count") == 2, sent[-1:])
    P.pg.fill("#set-num-sensitivity", "33")
    P.settle(1600)
    ok("... a number changed by hand: «Custom», the fine adjustments stay open", P.pg.locator('.set-chips .is-selected').inner_text() == "Personalizzato"
       and P.pg.locator("#set-num-sensitivity").count() == 1 and P.pg.locator("[data-fine='closed']").count() == 0)
    P.shot(os.path.join(out, "local_model_thresholds.png"))
    P.close()

    personal = {"enabled": False, "trained": False, "training": False, "error": "", "imported": [], "have": {"failed": 2, "fine": 8}, "needed": {"failed": 5, "fine": 20}}
    P = open_page(b, "localmodel", local_model=dict(model, personal=personal))
    switch = P.pg.locator('.set-switch:has-text("Impara dalle stampe di questa stampante")')
    ok("the personal layer: off at first, only its switch", switch.count() == 1 and P.pg.locator("[data-personal]").count() == 0
       and P.pg.locator("[data-personal-train]").count() == 0, P.pg.locator(".drawer__body").inner_text()[-800:])
    switch.click()
    P.settle(1500)
    status = P.pg.locator("[data-personal]")
    ok("... switched on: saved, and how many examples it still needs", any(c.get("personal_learning") is True for c in state()["brain_cfg_log"])
       and status.count() == 1 and status.get_attribute("data-personal") == "waiting" and "2 di 5" in status.inner_text() and "8 di 20" in status.inner_text(),
       status.inner_text() if status.count() else state()["brain_cfg_log"])
    P.pg.locator("[data-personal-train]").click()
    ok("1.201.8: «Learn now» says what came of it", wait_until(lambda: "imparato" in " ".join(P.pg.locator(".toast").all_inner_texts()).lower()), P.pg.locator(".toast").all_inner_texts())
    P.settle(1800)
    status = P.pg.locator("[data-personal]")
    ok("... «Learn now»: asked, then what it learned and how often it was right", {"train": True} in state()["personal_posts"]
       and status.get_attribute("data-personal") == "trained" and "31 esempi" in status.inner_text() and "94%" in status.inner_text(), status.inner_text())
    with P.pg.expect_download() as download:
        P.pg.locator("[data-personal-export]").click()
    ok("... «Export the examples»: a zip", download.value.suggested_filename.endswith(".zip"), download.value.suggested_filename)
    zip_path = os.path.join(out, "examples.zip")
    import zipfile
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("labels.json", json.dumps({"format": 1, "pictures": {}}))
    P.pg.locator("[data-personal-import] ~ input[type=file]").set_input_files(zip_path)
    ok("1.201.8: «Import» says how many", wait_until(lambda: "esempi importati" in " ".join(P.pg.locator(".toast").all_inner_texts())), P.pg.locator(".toast").all_inner_texts())
    P.settle(1800)
    posts = state()["personal_posts"]
    listed = P.pg.locator("[data-personal-imported]")
    ok("... «Import examples»: the file sent, the printer it came from listed", any(p.get("import") == "examples.zip" and p.get("bytes", 0) > 0 for p in posts)
       and listed.count() == 1 and "voron (40)" in listed.inner_text(), (posts, listed.inner_text() if listed.count() else ""))
    P.shot(os.path.join(out, "local_model_personal.png"))
    P.pg.locator("[data-personal-forget]").click()
    P.settle(1800)
    ok("... the imported ones removed", {"forget_imported": True} in state()["personal_posts"] and P.pg.locator("[data-personal-imported]").count() == 0)
    P.close()

    # 1.207.0: the Raspberry watches; it asks the online AI when in doubt (from the factory), or the local model judges alone
    ask_online = '.set-switch:has-text("Chiedi all\'IA online in caso di dubbio")'
    P = open_page(b, "ai", local_model=model)
    page = P.pg.locator(".drawer__body").inner_text()
    ok("1.207.0: the Raspberry asks the online AI when in doubt: its service and keys shown", P.pg.locator(ask_online).get_attribute("aria-checked") == "true"
       and P.pg.locator("[data-ai-ready]").count() == 1 and "Fiducia minima dell'IA" in page, page[-1500:])
    P.pg.locator(ask_online).click()
    P.settle(1200)
    page = P.pg.locator(".drawer__body").inner_text()
    ok("... switched off: saved (ai_online off), the service, its keys and what is about the online AI hidden",
       any(c.get("ai_online") is False for c in state()["brain_cfg_log"]) and P.pg.locator("[data-ai-ready]").count() == 0
       and "Fiducia minima dell'IA" not in page and P.pg.locator('[data-confidence="local"]').count() == 1
       and P.pg.locator("[data-judge]").count() == 0, page[-1500:])
    P.shot(os.path.join(out, "local_only.png"))
    P.close()
    P = open_page(b, "ai")   # no local model installed
    P.pg.locator(ask_online).click()
    P.settle(1200)
    judge = P.pg.locator('[data-judge="nobody"]')
    ok("... with no local model: a warning that nothing can judge", judge.count() == 1
       and "set-group__note--warn" in judge.get_attribute("class") and "non può giudicare nulla" in judge.inner_text(), P.pg.locator(".drawer__body").inner_text()[:900])
    P.close()

    P = open_page(b, "localmodel", local_model=dict(model, personal=dict(personal, enabled=True, trained=True, examples=31, failed=9, fine=22, measured=None)))
    P.pg.locator('.set-switch:has-text("Impara dalle stampe di questa stampante")').click()
    P.settle(1200)
    ok("1.201.10: learned from too few prints to measure: it says so instead of a number", "non misurato" in P.pg.locator("[data-personal]").inner_text(), P.pg.locator("[data-personal]").inner_text())
    P.close()

    P = open_page(b, "localmodel", 320, 700, local_model=dict(model, personal=dict(personal, enabled=True, trained=True, examples=31, failed=9, fine=22,
                                                                                          imported=[{"origin": "a", "printer": "a-printer-with-a-very-long-name", "pictures": 12}])))
    P.pg.locator('.set-switch:has-text("Impara dalle stampe di questa stampante")').click()
    P.settle(1200)
    wide = P.pg.evaluate("() => { const d = document.querySelector('.drawer__body'); return d.scrollWidth - d.clientWidth; }")
    ok("320 px: nothing sideways", wide <= 0, wide)
    P.close()

    # --- 1.125: the false alarms it learned, and «Forget»
    P = open_page(b, "localmodel", local_model=model, false_alarms={"person": 3, "online": 1})
    learned = P.pg.locator(learned_group)
    ok("1.125: it says how many it learned (yours, the online AI's) and that they are kept apart from the recordings",
       "Segnati da te: 3." in learned.inner_text() and "Giudicati a posto dall'IA online: 1 " in learned.inner_text() and "a parte" in learned.inner_text(), learned.inner_text())
    learned.locator("button").click()
    P.settle(300)
    ok("... «Forget» asks first", P.pg.locator(learned_group + " .set-confirm").count() == 1 and state().get("false_alarms_forgotten") is None)
    P.pg.locator("[data-forget-false]").click()
    ok("... confirmed: forgotten", wait_until(lambda: state().get("false_alarms_forgotten") == 1 and P.pg.locator('[data-false-alarms="0"]').count() == 1), state().get("false_alarms_forgotten"))
    P.shot(os.path.join(out, "false_alarms.png"))
    P.close()

    # 1.201.3: calibrated, the bed watched, the masks off: the page says the calibration is used
    P = open_page(b, "ai", calibrated=True, brain_cfg={"machine_masks": False, "expected_zone": True})
    line = P.pg.locator("[data-looking]")
    ok("1.201.3: the whole bed with the masks off: the AI page says so, not that the calibration is unused",
       line.get_attribute("data-looking") == "zone" and line.inner_text().startswith("OpenCV guarda tutto il piatto") and "non sono esclusi" in line.inner_text(), line.inner_text())
    P.close()

    # --- 1.208.0: the menus say what is true with the settings chosen
    no_key = dict(ai_key_ok=False)
    look = lambda page: page.pg.locator("[data-second-look]")
    P = open_page(b, "ai", local_model=model)
    row = P.pg.locator('.set-entry[data-page="localmodel"]')
    ok("1.208.0: the local model has a page of its own; its row says which one is in use and its last look", row.count() == 1 and "il modello di KlippEye" in row.inner_text() and "87%" in row.inner_text()
       and P.pg.locator("[data-local-model]").count() == 0, row.inner_text() if row.count() else "")
    ok("... «When it sees a problem»: with the online AI, its second look; 120 s between two checks", look(P).get_attribute("data-second-look") == "online" and "guarda di nuovo" in look(P).inner_text()
       and "almeno 120 s" in P.pg.locator(".drawer__body").inner_text(), look(P).inner_text())
    P.pg.locator(ask_online).click()
    ok("... with the local model alone: three sure looks, never more than a pause; 90 s between two checks", wait_until(lambda: look(P).get_attribute("data-second-look") == "local")
       and "mai oltre la pausa" in look(P).inner_text() and "guarda di nuovo" not in look(P).inner_text() and "almeno 90 s" in P.pg.locator(".drawer__body").inner_text(), look(P).inner_text())
    row.click()
    ok("... «The local model filters OpenCV's alarms» is not offered while nobody online is asked", wait_until(lambda: P.pg.locator('.set-switch:has-text("Usa il modello locale")').count() == 1
       and P.pg.locator('.set-switch:has-text("filtra gli allarmi")').count() == 0))
    P.close()
    # the save held back, so that the page opened next always reads before it
    P = open_page(b, "ai", local_model=model)
    P.pg.evaluate("""() => { const send = window.fetch; window.fetch = (url, options) => options && options.method === "POST" && String(url).endsWith("/api/backend/config")
        ? new Promise((done) => setTimeout(done, 1500)).then(() => send(url, options)) : send(url, options); }""")
    P.pg.locator(ask_online).click()
    P.pg.locator('.set-entry[data-page="localmodel"]').click()
    old_first = wait_until(lambda: P.pg.locator('.set-switch:has-text("filtra gli allarmi")').count() == 1, 1.4)
    ok("1.208.7: a page opened before the change made on another one is saved shows it as soon as it is, not 15 s later", old_first
       and wait_until(lambda: P.pg.locator('.set-switch:has-text("filtra gli allarmi")').count() == 0), old_first)
    P.close()
    P = open_page(b, "localmodel", local_model=model)
    ok("... it is while the Raspberry may ask the online AI", P.pg.locator('.set-switch:has-text("Il modello locale filtra gli allarmi di OpenCV")').count() == 1)
    P.pg.locator(".drawer__help").click()
    P.settle(500)
    ok("... and its «?» opens the guide's part about the local model", P.pg.locator('[data-help-open="localmodel"] .help-section').count() == 1 and "OpenCV" in P.pg.locator(".help-sheet").inner_text(), P.pg.locator(".help-sheet").count())
    P.close()
    P = open_page(b, "localmodel", local_model={**model, "last": {"checks": 0}})
    ok("... a model that has not looked yet: no counts, and no «0» on its own", "0" not in P.pg.locator(".drawer__body").inner_text().split("\n"), P.pg.locator(".drawer__body").inner_text()[:600])
    P.close()
    P = open_page(b, "ai", **no_key)
    ok("1.208.0: no key and no local model: the warning that nothing can judge, and no sentence about who judges", wait_until(lambda: P.pg.locator('[data-judge="nobody"]').count() == 1)
       and look(P).get_attribute("data-second-look") == "nobody" and "sorveglia solo il Raspberry" not in P.pg.locator(".drawer__body").inner_text(), P.pg.locator(".drawer__body").inner_text()[:1500])
    P.pg.locator('[role="radio"]', has_text="L'IA online").first.click()
    P.settle(1000)
    ok("... the same with the online AI chosen to watch", P.pg.locator('[data-judge="nobody"]').count() == 1)
    P.close()
    P = open_page(b, "ai", local_model=model, **no_key)
    ok("... no key but a local model: it judges alone, no warning", wait_until(lambda: look(P).get_attribute("data-second-look") == "local") and P.pg.locator("[data-judge]").count() == 0)
    group = P.pg.locator(".set-group", has=P.pg.locator("[data-looking]"))
    group.locator(".help-btn").first.click()
    P.pg.wait_for_selector(".help-sheet")
    P.settle(500)
    ok("1.208.0: the «?» of «How the Raspberry looks at the print» opens the part about OpenCV and the local model", P.pg.locator('.help-sheet [data-help-section="thresholds"].is-highlight').count() == 1, P.pg.locator(".help-sheet").inner_text()[:300])
    P.close()
    P = open_page(b, "ai", local_model=model, brain_cfg={"enabled": False, "record": True})
    P.pg.click('.set-entry[data-page="recordings"]')
    P.settle(1000)
    ok("1.208.0: recording on with the monitor off: the page says that nothing is recorded", P.pg.locator("[data-monitor-off]").count() == 1)
    for _ in range(2):
        P.pg.click('.drawer button[aria-label="Indietro"]')
        P.settle(600)
    ok("... and the row «AI monitor» of the menu says it is off", P.pg.locator('.set-entry[data-page="ai"] .set-entry__meta').inner_text() == "spento", P.pg.locator('.set-entry[data-page="ai"]').inner_text())
    P.close()
    b.close()

print("%d FAIL" % len(FAILS))
sys.exit(1 if FAILS else 0)
