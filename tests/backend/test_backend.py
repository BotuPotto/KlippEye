#!/usr/bin/env python3
"""Tests of the backend (backend/klippeye_backend.py): settings, endpoints, persistence, access and the detector itself.

    python3 test_brain.py [--quick]

--quick skips the two slow runs (original-vs-new comparison at the real 3 s rhythm).
The detector tests use the real OpenCV with synthetic pictures: a white square that appears / disappears at the edge of
the watched area makes a "movement" of a known size, so each threshold can be checked against what it should do.
"""
import importlib.util
import json
import socket
import os
import shutil
import stat
import sys
import tempfile
import time
import subprocess
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stubs"))
import fakes  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))   # the repository
NEW_BRAIN = os.path.join(ROOT, "backend", "klippeye_backend.py")
OLD_BRAIN = os.path.join(HERE, "fixtures", "vzbot_brain_original.py")   # the original VzBot Brain: same detector results with the default values
QUICK = "--quick" in sys.argv

passed, failed = 0, 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print("  PASS  " + name)
    else:
        failed += 1
        print("  FAIL  " + name + ("   -> " + str(detail) if detail != "" else ""))


_modules = []


def _raises(fn):
    """The exception `fn()` raises (None when it raises none)."""
    try:
        fn()
    except Exception as error:
        return error
    return None


def load_brain(path, data_dir, fake=None, brain_json=None, name=None):
    """Imports a fresh copy of the Brain with its own data folder (and optionally a prepared brain.json)."""
    os.makedirs(data_dir, exist_ok=True)
    if brain_json is not None:
        with open(os.path.join(data_dir, "brain.json"), "w", encoding="utf-8") as f:
            json.dump(brain_json, f)
    os.environ["KLIPPEYE_DATA"] = data_dir
    modname = name or "brain_%d" % len(_modules)
    spec = importlib.util.spec_from_file_location(modname, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[modname] = module
    spec.loader.exec_module(module)
    _modules.append(module)
    if fake is not None:
        module.MOONRAKER_URL = fake.url
        module.CAMERA_NGINX_URL = fake.url + "/webcam"
    return module


def stop_all():
    for module in _modules:
        try:
            module.detector.stop()
        except Exception:
            pass


def wait_for(predicate, seconds, step=0.2):
    end = time.time() + seconds
    while time.time() < end:
        if predicate():
            return True
        time.sleep(step)
    return predicate()


def tmp():
    return tempfile.mkdtemp(prefix="brain_test_")


# ---------------------------------------------------------------------------------------------------------------------
print("== Impostazioni: valori di sempre, API, controlli")
d = tmp()
b = load_brain(NEW_BRAIN, d, brain_json={"formato": 1, "values": {"enabled": False}})  # spento: nessun ciclo parte da solo
client = b.app.test_client()

r = client.get("/api/backend/config")
j = r.get_json()
check("GET /api/backend/config risponde 200", r.status_code == 200)
defaults = j["defaults"]
check("valori di sempre = quelli del Brain V18", defaults["sensitivity"] == 35 and defaults["score_threshold"] == 2.5 and defaults["trigger_count"] == 3
      and defaults["check_interval"] == 3 and defaults["cooldown"] == 90 and defaults["ai_cooldown"] == 120 and defaults["warmup_seconds"] == 90
      and defaults["min_progress"] == 2 and defaults["hotend_tolerance"] == 8 and defaults["border"] == 25 and defaults["roi"] == [20, 20, 60, 60], defaults)
check("la risposta porta spec, gruppi e api", j["api"] == 2 and len(j["spec"]) == len(j["defaults"]) and len(j["groups"]) >= 5)
check("ogni voce della spec ha etichetta e gruppo esistente", all(s["label"] and s["group"] in [g["id"] for g in j["groups"]] for s in j["spec"]))
check("le voci numeriche dicono minimo, massimo e unita'", all(("min" in s and "max" in s) for s in j["spec"] if s["type"] in ("int", "float")))
check("il pattern interno non esce nella spec", all("pattern" not in s for s in j["spec"]))
check("enabled=false letto da brain.json: il rilevatore non parte", b.detector.running is False and j["values"]["enabled"] is False)

r = client.post("/api/backend/config", json={"values": {"sensitivity": 50, "trigger_count": 5}})
j = r.get_json()
check("POST valido: 200, ok, changed", r.status_code == 200 and j["ok"] and sorted(j["changed"]) == ["sensitivity", "trigger_count"], j)
check("... mette in uso le soglie nel rilevatore", b.detector.sensitivity == 50 and b.detector.trigger_threshold == 5)
saved = json.load(open(os.path.join(d, "monitor.json")))
check("... e le salva in monitor.json (brain.json prima della 1.3.0, rinominato da solo)", saved["values"]["sensitivity"] == 50 and saved["values"]["trigger_count"] == 5 and saved["formato"] == 1, saved)
check("... senza lasciare file temporanei", [f for f in os.listdir(d) if f.startswith(".tmp")] == [], os.listdir(d))

r = client.post("/api/backend/config", json={"values": {"sensitivity": 500, "cooldown": 5, "pippo": 1}})
j = r.get_json()
check("POST non valido: 400 con un errore per chiave", r.status_code == 400 and not j["ok"] and set(j["errors"]) == {"sensitivity", "cooldown", "pippo"}, j)
check("... non cambia niente (nemmeno i valori buoni)", b.detector.sensitivity == 50 and j["values"]["sensitivity"] == 50)
check("... e il messaggio dice il motivo (in inglese)", "must be between" in j["errors"]["sensitivity"] and "unknown" in j["errors"]["pippo"], j["errors"])

for bad, label in (({"sensitivity": True}, "bool al posto di un numero"), ({"sensitivity": 3.5}, "decimale in un intero"), ({"sensitivity": "abc"}, "testo"),
                   ({"sensitivity": None}, "null"), ({"enabled": 1}, "1 al posto di sì/no"), ({"enabled": "true"}, "'true' al posto di sì/no"),
                   ({"roi": [0, 0, 5, 50]}, "area troppo stretta"), ({"roi": [50, 0, 60, 50]}, "area fuori dall'immagine"), ({"roi": [1, 2, 3]}, "area con 3 numeri"),
                   ({"ai_model": "a b"}, "modello con spazi"), ({"ai_model": "x" * 200}, "modello troppo lungo"), ({"score_threshold": float("nan")}, "NaN")):
    try:
        r = client.post("/api/backend/config", json={"values": bad})
        code = r.status_code
    except Exception:  # NaN is not valid JSON: the client refuses before sending
        code = 400
    check("rifiuta " + label, code == 400)

r = client.post("/api/backend/config", json={"values": {"sensitivity": "40", "score_threshold": "3,5", "check_interval": 4.0}})
check("accetta numeri scritti come testo ('3,5') e interi 4.0", r.status_code == 200 and b.detector.sensitivity == 40 and b.detector.score_threshold == 3.5 and b.detector.check_interval == 4, r.get_json())
r = client.post("/api/backend/config", json={"sensitivity": 41})
check("accetta anche l'oggetto senza 'values'", r.status_code == 200 and b.detector.sensitivity == 41)
r = client.post("/api/backend/config", data="non json", content_type="text/plain")
check("un corpo che non e' JSON da' 400", r.status_code == 400)

r = client.post("/api/backend/config", json={"values": {"roi": [10, 15.55, 70, 60.04]}})
check("area: arrotondata a un decimale e convertita in pixel 1080x720", r.status_code == 200 and b.backend_config.snapshot()["roi"] == [10.0, 15.6, 70.0, 60.0]
      and b.detector.roi == (108, 112, 756, 432), (b.backend_config.snapshot()["roi"], b.detector.roi))
r = client.post("/api/backend/config", json={"values": {"border": 30, "warmup_seconds": 20, "min_progress": 0.5, "hotend_tolerance": 12, "ai_model": "qwen/qwen3.8-27b", "ai_cooldown": 300, "cooldown": 30}})
check("tutte le altre soglie arrivano al rilevatore", r.status_code == 200 and b.detector.border == 0.30 and b.detector.warmup == 20 and b.detector.min_progress == 0.5
      and b.detector.hotend_tol == 12 and b.detector.ai_model == "qwen/qwen3.8-27b" and b.detector.ai_cooldown == 300 and b.detector.cooldown_sec == 30)

# persistenza: un Brain nuovo che parte con la stessa cartella ritrova tutto
b2 = load_brain(NEW_BRAIN, d, brain_json=None)
v2 = b2.backend_config.snapshot()
check("persistenza: dopo un riavvio le soglie sono quelle salvate", v2["sensitivity"] == 41 and v2["border"] == 30 and v2["ai_model"] == "qwen/qwen3.8-27b" and v2["roi"] == [10.0, 15.6, 70.0, 60.0], v2)
check("... e il rilevatore le usa subito", b2.detector.sensitivity == 41 and b2.detector.warmup == 20 and b2.detector.roi == (108, 112, 756, 432))
b2.detector.stop()

r = client.post("/api/backend/config/reset", json={"keys": ["sensitivity"]})
check("reset di una sola voce", r.status_code == 200 and b.detector.sensitivity == 35 and b.detector.warmup == 20)
r = client.post("/api/backend/config/reset")
j = r.get_json()
check("reset di tutto: tornano i valori di sempre", r.status_code == 200 and j["values"] == defaults and b.detector.warmup == 90 and b.detector.roi == (216, 144, 648, 432), j["values"])

# file mancante / rovinato / con valori strani
d2 = tmp()
b3 = load_brain(NEW_BRAIN, d2, brain_json={"formato": 1, "values": {"sensitivity": 9999, "trigger_count": "tre", "cooldown": 45, "roi": "tutto", "x": 1, "enabled": False}})
v3 = b3.backend_config.snapshot()
check("valori strani nel file: ignorati uno per uno, gli altri restano", v3["sensitivity"] == 35 and v3["trigger_count"] == 3 and v3["cooldown"] == 45 and v3["roi"] == [20, 20, 60, 60], v3)
d3 = tmp()
os.makedirs(d3, exist_ok=True)
open(os.path.join(d3, "brain.json"), "w").write("{ questo non e' json")
os.environ["KLIPPEYE_DATA"] = d3
b4 = load_brain(NEW_BRAIN, d3)
check("file rovinato: il Brain parte lo stesso con i valori di sempre", b4.backend_config.snapshot() == b4.config_defaults())
check("... e il file rovinato viene messo da parte, non perso", any(f.startswith("monitor.json.damaged-") for f in os.listdir(d3)), os.listdir(d3))
b4.detector.stop()
d4 = tmp()
open(os.path.join(d4, "brain.json"), "w").write("[1,2,3]")
b5 = load_brain(NEW_BRAIN, d4)
check("file con la forma sbagliata (una lista): valori di sempre", b5.backend_config.snapshot() == b5.config_defaults())
b5.detector.stop()

# cartella non scrivibile: l'impostazione vale ma il Brain lo dice
d5 = tmp()
b6 = load_brain(NEW_BRAIN, d5, brain_json={"values": {"enabled": False}})
os.chmod(d5, 0o500)
if os.geteuid() == 0:
    check("(salto la prova della cartella non scrivibile: sono root)", True)
else:
    r = b6.app.test_client().post("/api/backend/config", json={"values": {"sensitivity": 60}})
    j = r.get_json()
    check("cartella non scrivibile: 200, valore in uso, ma save_error", r.status_code == 200 and b6.detector.sensitivity == 60 and j["save_error"], j)
os.chmod(d5, 0o700)

# vecchi endpoint
r = client.post("/api/print/detector/config", json={"sensitivity": 5000, "cooldown": 60, "roi": [100, 100, 500, 400]})
check("vecchio /detector/config: limita la sensibilita' a 100, accetta cooldown e area in pixel", r.status_code == 200 and b.detector.sensitivity == 100 and b.detector.cooldown_sec == 60
      and b.backend_config.snapshot()["roi"][0] == round(100 * 100 / 1080, 1), (b.detector.sensitivity, b.detector.cooldown_sec, b.backend_config.snapshot()["roi"]))
r = client.post("/api/print/detector/config", json={"roi": [0, 0, 5, 5], "sensitivity": 50})
check("... un'area non valida viene lasciata com'era, il resto si applica", r.status_code == 200 and b.detector.sensitivity == 50 and b.backend_config.snapshot()["roi"][2] == round(500 * 100 / 1080, 1))
st = client.get("/api/print/detector/status").get_json()
check("/detector/status ha ancora tutti i campi di prima", all(k in st for k in ("ok", "enabled", "running", "has_cv2", "stats", "real_print_started", "real_print_reason", "progress", "roi", "sensitivity", "last_alert_img")), list(st))
client.post("/api/backend/config/reset")

# versione
r = client.get("/api/version")
j = r.get_json()
check("/api/version: release, api, uptime, cartella dati, python", r.status_code == 200 and j["api"] == 2 and j["release"] and j["uptime"] >= 0 and j["data_dir"] == d and j["has_cv2"] is True, j)
check("la release e' quella scritta nel file VERSION del repository", j["release"] == open(os.path.join(ROOT, "VERSION")).read().strip(), j["release"])
nover = tmp()
os.makedirs(os.path.join(nover, "backend"))
shutil.copy(NEW_BRAIN, os.path.join(nover, "backend", "klippeye_backend.py"))
b6 = load_brain(os.path.join(nover, "backend", "klippeye_backend.py"), tmp(), brain_json={"values": {"enabled": False}})
check("senza il file VERSION la release e' 'sviluppo'", b6.RELEASE == "sviluppo", b6.RELEASE)
vroot = tmp()
os.makedirs(os.path.join(vroot, "backend"))
shutil.copy(NEW_BRAIN, os.path.join(vroot, "backend", "klippeye_backend.py"))
open(os.path.join(vroot, "VERSION"), "w").write("1.2.3\n")
b7 = load_brain(os.path.join(vroot, "backend", "klippeye_backend.py"), tmp(), brain_json={"values": {"enabled": False}})
check("con il file VERSION accanto a backend/ la release e' quella", b7.RELEASE == "1.2.3" and b7.app.test_client().get("/api/version").get_json()["release"] == "1.2.3")
open(os.path.join(vroot, "VERSION"), "w").write("<script>alert(1)</script>\n")
b7b = load_brain(os.path.join(vroot, "backend", "klippeye_backend.py"), tmp(), brain_json={"values": {"enabled": False}})
check("un VERSION con roba strana non passa", b7b.RELEASE == "sviluppo")

# dashboard servita dal posto nuovo
os.makedirs(os.path.join(vroot, "frontend"))
open(os.path.join(vroot, "frontend", "klippeye_frontend.html"), "w").write("<!doctype html><html><head><title>KlippEye</title></head><body>nuova dashboard</body></html>\n")
b8 = load_brain(os.path.join(vroot, "backend", "klippeye_backend.py"), tmp(), brain_json={"values": {"enabled": False}})
r = b8.app.test_client().get("/")
check("la dashboard si serve da frontend/klippeye_frontend.html", r.status_code == 200 and b"nuova dashboard" in r.data)
r.close()
check("/api/version dice quale file serve", b8.app.test_client().get("/api/version").get_json()["frontend"].endswith("frontend/klippeye_frontend.html"))

# pagina rovinata da un blackout: vuota o troncata -> pagina d'emergenza 503 (mai una pagina bianca), senza lo script di riparazione non si inventa niente
fe = os.path.join(vroot, "frontend", "klippeye_frontend.html")
good_page = open(fe, "rb").read()
check("frontend_ok: pagina intera si', vuota no, troncata no, tutta zeri no, file che non c'e' no",
      b8.frontend_ok(fe) and not (open(fe, "wb").close() or b8.frontend_ok(fe)) and not (open(fe, "wb").write(good_page[:-20]) and b8.frontend_ok(fe))
      and not (open(fe, "wb").write(b"\x00" * 400) and b8.frontend_ok(fe)) and not b8.frontend_ok(fe + ".manca"))
for label, damage in (("vuota", b""), ("troncata", good_page[:-20])):
    open(fe, "wb").write(damage)
    r = b8.app.test_client().get("/")
    check("pagina %s e nessuno script di riparazione: 503 con la pagina d'emergenza che si ricarica" % label,
          r.status_code == 503 and b"putting its files back in order" in r.data and b'http-equiv="refresh"' in r.data and r.headers.get("Retry-After") == "8", (r.status_code, r.data[:80]))
    r.close()
open(fe, "wb").write(good_page)
r = b8.app.test_client().get("/")
check("rimessa a posto la pagina, la dashboard torna normale", r.status_code == 200 and b"nuova dashboard" in r.data)
r.close()
check("/api/version: campo repair (null se non c'e' mai stato un ripristino)", "repair" in b8.app.test_client().get("/api/version").get_json())
rk = tmp()
json.dump({"time": 1, "restored": ["a"], "failed": []}, open(os.path.join(rk, "ripristino.json"), "w"))
b8b = load_brain(os.path.join(vroot, "backend", "klippeye_backend.py"), rk, brain_json={"values": {"enabled": False}})
check("... e con un ripristino registrato lo riporta", b8b.app.test_client().get("/api/version").get_json()["repair"] == {"time": 1, "restored": ["a"], "failed": []})
open(os.path.join(rk, "ripristino.json"), "w").write("{rovinato")
check("... un ripristino.json rovinato non rompe /api/version", b8b.app.test_client().get("/api/version").get_json()["repair"] is None)
rk2 = tmp(); os.makedirs(rk2, exist_ok=True)
json.dump({"time": 2, "restored": ["b"], "failed": []}, open(os.path.join(rk2, "repair.json"), "w"))
b8c = load_brain(NEW_BRAIN, rk2, brain_json={"values": {"enabled": False}})
check("1.3.0: l'ultimo ripristino si legge da repair.json", b8c.app.test_client().get("/api/version").get_json()["repair"] == {"time": 2, "restored": ["b"], "failed": []})
mg = tmp(); os.makedirs(os.path.join(mg, "allarmi"), exist_ok=True)
open(os.path.join(mg, "allarmi", "storico.jsonl"), "w").write(json.dumps({"id": "20260101-000000", "esito": "analizzato", "con_foto_di_prima": True, "osservazione": "x", "image": "20260101-000000-adesso.jpg"}) + "\n")
open(os.path.join(mg, "allarmi", "20260101-000000-adesso.jpg"), "wb").write(b"\xff\xd8\xff\xd9")
bmg = load_brain(NEW_BRAIN, mg, brain_json={"values": {"enabled": False, "sensitivity": 44}})
check("1.3.0: brain.json diventa monitor.json (stesse soglie)", os.path.isfile(os.path.join(mg, "monitor.json")) and not os.path.exists(os.path.join(mg, "brain.json")) and bmg.backend_config.snapshot()["sensitivity"] == 44, os.listdir(mg))
check("... allarmi/ diventa alerts/ e storico.jsonl history.jsonl", os.path.isfile(os.path.join(mg, "alerts", "history.jsonl")) and not os.path.exists(os.path.join(mg, "allarmi")), os.listdir(mg))
h_old = bmg.read_alert_history()
check("... gli eventi vecchi si leggono con le chiavi inglesi", h_old and h_old[0]["outcome"] == "analizzato" and h_old[0]["with_reference"] is True and h_old[0]["observation"] == "x" and "esito" not in h_old[0], h_old)
check("... e le loro foto si scaricano ancora", bmg.app.test_client().get("/api/print/alerts/image/20260101-000000-adesso.jpg").status_code == 200)

# chiave dell'IA: nuovo posto con permessi 600, vecchio posto ancora letto
dk = tmp()
bk = load_brain(NEW_BRAIN, dk, brain_json={"values": {"enabled": False}})
ck = bk.app.test_client()
r = ck.post("/api/ai/config", json={"api_key": "k" * 30, "provider": "groq"})
j = r.get_json()
mode = stat.S_IMODE(os.stat(os.path.join(dk, "ai.json")).st_mode)
check("salvare la chiave dell'IA: va in ai.json con permessi 600", r.status_code == 200 and j["saved_to"] == [os.path.join(dk, "ai.json")] and mode == 0o600, (j, oct(mode)))
g = ck.get("/api/ai/config").get_json()
check("... e la chiave non esce intera", g["configured"] and "k" * 30 not in json.dumps(g) and g["provider"] == "groq", g)
def ai_key(brain):   # 1.157.1: what load_ai_config gave, now read the way the code reads it
    cfg = brain.ai_services.normalize(brain._read_ai_file())
    return cfg["keys"].get(cfg["logs"]["provider"], "")


check("... the saved key is read back from ai.json", ai_key(bk) == "k" * 30)
# files of before release 1.0 in the home folder: copied once into the data folder
old_home = tmp()
os.makedirs(os.path.join(old_home, "printer_data", "config"))
json.dump({"api_key": "L" * 30, "provider": "openai"}, open(os.path.join(old_home, "vzbot_ai_config.json"), "w"))
json.dump({"selected": ["a", "b"]}, open(os.path.join(old_home, "printer_data", "config", "vzbot_calibration_selected.json"), "w"))
saved_home = os.environ["HOME"]
os.environ["HOME"] = old_home
dk2 = tmp()
bk2 = load_brain(NEW_BRAIN, dk2, brain_json={"values": {"enabled": False}})
check("old files: the AI key of before 1.0 is copied into the data folder (mode 600) and read", ai_key(bk2) == "L" * 30 and stat.S_IMODE(os.stat(os.path.join(dk2, "ai.json")).st_mode) == 0o600)
check("... and the chosen calibrations too", bk2.load_calibration_selected() == ["a", "b"])
bk2.app.test_client().post("/api/ai/config", json={"api_key": "N" * 30})
bk3 = load_brain(NEW_BRAIN, dk2, brain_json={"values": {"enabled": False}})
check("... only once: a new key is not overwritten by the old file at the next start", ai_key(bk3) == "N" * 30)
check("... the old file is not touched", json.load(open(os.path.join(old_home, "vzbot_ai_config.json")))["api_key"] == "L" * 30)
os.environ["HOME"] = saved_home

# ponte verso Moonraker: attesa lunga solo per update/servizi
seen = {}


class FakeResp:
    status_code = 200
    headers = {"Content-Type": "application/json"}

    def iter_content(self, chunk_size=8192):
        yield b"{}"

    def close(self):
        seen["closed"] = True


def fake_request(method, url, **kw):
    seen["timeout"] = kw.get("timeout")
    return FakeResp()


bp = load_brain(NEW_BRAIN, tmp(), brain_json={"values": {"enabled": False}})
real_request = bp.requests.request
bp.requests.request = fake_request
cp = bp.app.test_client()
cp.post("/machine/update/upgrade", json={"name": "klippeye"}).close()
check("ponte: /machine/update/* aspetta fino a 10 minuti", seen["timeout"] == (5, 600), seen)
cp.post("/machine/services/restart?service=klippeye").close()
check("ponte: /machine/services/* idem", seen["timeout"] == (5, 600), seen)
cp.get("/printer/info").close()
check("ponte: il resto resta a 10 secondi", seen["timeout"] == 10, seen)
check("review 1.116: the bridge closes Moonraker's answer when ours ends (also when the browser goes away)", seen.get("closed") is True, seen)


class PackedResp(FakeResp):
    headers = {"Content-Type": "application/json", "Content-Encoding": "gzip", "Content-Length": "999", "Connection": "keep-alive",
               "Transfer-Encoding": "chunked", "X-Custom": "kept"}


def sent_request(method, url, **kw):
    seen["sent"] = kw.get("headers")
    return PackedResp()


bp.requests.request = sent_request
_pr = cp.get("/printer/info", headers={"Cookie": "klippeye_session=secret", "X-KlippEye-Token": "internal", "X-Api-Key": "k", "Authorization": "Bearer moonraker"})
check("review 1.116: the bridge does not pass on the headers of the connection, nor those of a compression requests already undid",
      _pr.data == b"{}" and _pr.headers.get("X-Custom") == "kept" and all(name not in _pr.headers for name in ("Content-Encoding", "Transfer-Encoding", "Connection"))
      and _pr.headers.get("Content-Length") != "999", dict(_pr.headers))
check("... and Moonraker gets neither KlippEye's session cookie nor its internal token (its own Authorization still passes)",
      "Authorization" in seen["sent"] and not any(name.lower() in ("cookie", "x-klippeye-token", "x-api-key", "host") for name in seen["sent"]), seen["sent"])
_pr.close()
bp.requests.request = real_request

# ---------------------------------------------------------------------------------------------------------------------
print("== Rilevatore: lo stesso comportamento di prima con i valori di sempre")
SQUARE = (60, 60, 120, 100)  # (x, y, w, h) nella fascia esterna dell'area di sempre? vedi sotto: l'area va da (216,144) a (864,576)
# fascia esterna dell'area di sempre: 25% dell'area -> da x=216 a 378 (sinistra), y=144..252 (alto)...
EDGE = (230, 160, 100, 100)  # dentro la fascia esterna in alto a sinistra dell'area
CENTER = (500, 330, 100, 100)  # al centro dell'area: non conta come sospetto
OUTSIDE = (20, 20, 100, 100)  # fuori dall'area controllata


def blink(rect, n, base=100):
    """n foto che alternano 'quadrato bianco' / 'niente': ogni confronto vede il quadrato apparire o sparire."""
    on, off = fakes.jpeg(fakes.frame(rect)), fakes.jpeg(fakes.frame())
    return [on if i % 2 == 0 else off for i in range(n)]


def run_scenario(path, fake, frames, seconds, brain_json=None, state=None, interval=None, extra=None):
    """Starts a Brain on the fake machine, lets it watch for `seconds`, returns (module, trace of stats)."""
    fake.snapshots = 0
    fake.state["frames"] = frames
    fake.state.update({"print_state": "printing", "progress": 0.5, "file_position": 5000, "file_size": 10000, "total_duration": 500.0,
                       "hotend": 210.0, "hotend_target": 210.0})
    if state:
        fake.state.update(state)
    values = {"enabled": False, "persistent_filter": False}  # i test di una volta provano il rilevamento di prima; il filtro nuovo ha la sua sezione
    values["local_enabled"] = False   # 1.130: OpenCV alone here (the local model's doubt makes it readier: it has its own tests)
    values.update(brain_json or {})
    m = load_brain(path, tmp(), fake, brain_json={"values": values} if path == NEW_BRAIN else None)
    m.detector.last_ai_call = time.time() + 99999  # niente chiamata all'IA: qui conta solo quando scatta
    if path == NEW_BRAIN and interval:
        m.set_backend_config({"check_interval": interval})
    if extra:
        extra(m)
    m.detector.enabled = True
    m.detector.start()
    trace = []
    end = time.time() + seconds
    while time.time() < end:
        s = dict(m.detector.stats)
        trace.append((round(time.time() - (end - seconds), 1), s.get("frames_checked"), s.get("anomalies"), s.get("last_score"), s.get("last_trigger"), s.get("status")))
        time.sleep(0.5)
    m.detector.stop()
    time.sleep(0.3)
    return m, trace


fake = fakes.Fake()
frames_edge = blink(EDGE, 40)

if QUICK:
    print("  (salto il confronto al ritmo vero di 3 s: --quick)")
else:
    t0 = time.time()
    mo, to = run_scenario(OLD_BRAIN, fake, frames_edge, 22)
    old_stats = (mo.detector.stats["frames_checked"], mo.detector.stats["anomalies"], mo.detector.stats["last_trigger"] is not None, mo.detector.stats["last_score"])
    mn, tn = run_scenario(NEW_BRAIN, fake, frames_edge, 22)
    new_stats = (mn.detector.stats["frames_checked"], mn.detector.stats["anomalies"], mn.detector.stats["last_trigger"] is not None, mn.detector.stats["last_score"])
    print("      vecchio:", old_stats, " nuovo:", new_stats)
    check("stesso numero di foto controllate, anomalie, punteggio e scatto (vecchio Brain = nuovo con i valori di sempre)",
          abs(old_stats[0] - new_stats[0]) <= 1 and abs(old_stats[1] - new_stats[1]) <= 1 and old_stats[2] == new_stats[2] and abs(old_stats[3] - new_stats[3]) < 0.01, (old_stats, new_stats))
    check("... e il rilevamento scatta davvero (3 anomalie)", new_stats[2] is True and new_stats[1] >= 3, new_stats)

print("== Rilevatore: ogni soglia fa quello che dice (ritmo 1 s)")


def outcome(m):
    s = m.detector.stats
    return {"frames": s["frames_checked"], "anomalies": s["anomalies"], "triggered": s["last_trigger"] is not None, "score": s["last_score"], "status": s["status"]}


m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1)
base = outcome(m)
check("base: il quadrato ai bordi scatta con 3 anomalie", base["triggered"] and base["anomalies"] >= 3 and base["score"] > 2.5, base)
check("... il punteggio e' il peso del quadrato sull'area (circa 3-4%)", 2.5 < base["score"] < 6, base)

m, _ = run_scenario(NEW_BRAIN, fake, blink(CENTER, 40), 9, interval=1)
o = outcome(m)
check("movimento al centro dell'area: non conta (fascia esterna soltanto)", not o["triggered"] and o["anomalies"] == 0 and o["score"] < 1, o)

m, _ = run_scenario(NEW_BRAIN, fake, blink(OUTSIDE, 40), 9, interval=1)
o = outcome(m)
check("movimento fuori dall'area controllata: non conta", not o["triggered"] and o["anomalies"] == 0, o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"trigger_count": 1})
o = outcome(m)
check("trigger_count=1: scatta alla prima anomalia", o["triggered"], o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"trigger_count": 10})
o = outcome(m)
check("trigger_count=10: 9 secondi non bastano per scattare", not o["triggered"] and o["anomalies"] >= 3, o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"score_threshold": 8})
o = outcome(m)
check("score_threshold=8: il quadrato (3-4%) non basta", not o["triggered"] and o["anomalies"] == 0 and o["score"] > 0, o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"score_threshold": 0.5})
o = outcome(m)
check("score_threshold=0.5: scatta", o["triggered"], o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"sensitivity": 100})
o = outcome(m)
check("sensitivity=100 (soglia piu' alta): il quadrato 255 su 100 (salto 155) conta ancora", o["triggered"], o)

dim = [fakes.jpeg(fakes.frame((230, 160, 100, 100)) // 5 + 80) if i % 2 == 0 else fakes.jpeg(fakes.frame() // 5 + 80) for i in range(40)]  # salto di circa 31 livelli
m, _ = run_scenario(NEW_BRAIN, fake, dim, 9, interval=1, brain_json={"sensitivity": 35})
o35 = outcome(m)
m, _ = run_scenario(NEW_BRAIN, fake, dim, 9, interval=1, brain_json={"sensitivity": 10})
o10 = outcome(m)
check("sensitivity: un salto di ~31 livelli non passa con 35 ma passa con 10", not o35["triggered"] and o10["triggered"], (o35, o10))

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"roi": [0, 0, 100, 100]})
o = outcome(m)
check("area = tutta l'immagine: la stessa macchia pesa molto meno sull'area (e non scatta)", not o["triggered"] and 0 < o["score"] < base["score"] / 2, (o, base))

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"roi": [50, 50, 50, 50]})
o = outcome(m)
check("area spostata in basso a destra: il quadrato non e' piu' dentro", not o["triggered"] and o["score"] == 0, o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"border": 10})
o = outcome(m)
check("border=10: la fascia e' piu' stretta (il quadrato la copre solo in parte) e il punteggio scende", o["score"] < base["score"], (o, base))

# intervallo: quante foto in 7 secondi
m, _ = run_scenario(NEW_BRAIN, fake, blink(CENTER, 80), 7, interval=1)
fast = outcome(m)["frames"]
m, _ = run_scenario(NEW_BRAIN, fake, blink(CENTER, 80), 7, interval=3)
slow = outcome(m)["frames"]
check("check_interval: 1 s controlla piu' foto di 3 s", fast >= slow + 2, (fast, slow))

# avvio: non controlla durante riscaldamento
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 5, interval=1, state={"total_duration": 60.0})
o = outcome(m)
check("durata 60 s < 90 s: attende, nessuna foto controllata", o["frames"] == 0 and "duration 60s <90s" in m.detector.stats.get("real_print_reason", ""), (o, m.detector.stats.get("real_print_reason")))
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, state={"total_duration": 60.0}, brain_json={"warmup_seconds": 30})
o = outcome(m)
check("warmup_seconds=30: con 60 s di stampa il controllo parte", o["frames"] > 0 and o["triggered"], o)
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 5, interval=1, state={"progress": 0.01, "file_position": 50, "file_size": 10000})
o = outcome(m)
check("avanzamento 1% < 2%: attende", o["frames"] == 0 and "<2%" in m.detector.stats.get("real_print_reason", ""), (o, m.detector.stats.get("real_print_reason")))
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, state={"progress": 0.01, "file_position": 50, "file_size": 10000}, brain_json={"min_progress": 0.5})
o = outcome(m)
check("min_progress=0.5: con 1% il controllo parte", o["frames"] > 0, o)
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 5, interval=1, state={"hotend": 190.0})
o = outcome(m)
check("ugello 20 gradi sotto il target (tolleranza 8): attende", o["frames"] == 0 and "not at temperature" in m.detector.stats.get("real_print_reason", ""), (o, m.detector.stats.get("real_print_reason")))
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, state={"hotend": 190.0}, brain_json={"hotend_tolerance": 25})
o = outcome(m)
check("hotend_tolerance=25: il controllo parte", o["frames"] > 0, o)
m, tr = run_scenario(NEW_BRAIN, fake, frames_edge, 4, interval=1, state={"print_state": "standby"})
o = outcome(m)
check("senza stampa in corso: non controlla", o["frames"] == 0 and "idle" in str(tr[-1][5]), (o, tr[-1]))

# cooldown dopo lo scatto
m, tr = run_scenario(NEW_BRAIN, fake, frames_edge, 12, interval=1, brain_json={"cooldown": 10})
trig = [t for t in tr if t[4]]
check("dopo lo scatto parte la pausa ('cooldown Ns')", any("cooldown" in str(t[5]) for t in tr), tr[-3:])

# ---------------------------------------------------------------------------------------------------------------------
print("== Filtro anti falsi allarmi: testina che passa, luce, macchia che resta")
HEAD_POS = [(230, 160, 100, 100), (390, 160, 100, 100), (550, 160, 100, 100), (710, 160, 100, 100)]  # una "testina" che salta da un punto all'altro della fascia alta
head_frames = [fakes.jpeg(fakes.frame(HEAD_POS[i % 4])) for i in range(80)]
FILTER = {"persistent_filter": True, "reference_seconds": 20, "persist_checks": 3}
BLOB = (230, 160, 100, 100)
empty_j, blob_j = fakes.jpeg(fakes.frame()), fakes.jpeg(fakes.frame(BLOB))

m, _ = run_scenario(NEW_BRAIN, fake, head_frames, 22, interval=1, brain_json={})
o_old = outcome(m)
m, _ = run_scenario(NEW_BRAIN, fake, head_frames, 30, interval=1, brain_json=FILTER)
o_new = outcome(m)
check("testina che salta nella fascia esterna: il rilevamento di prima scatta (falso allarme)", o_old["triggered"], o_old)
check("... con il filtro NO: nessuna anomalia, nessuno scatto", not o_new["triggered"] and o_new["anomalies"] == 0 and o_new["frames"] > 12, o_new)

flicker = [fakes.jpeg(fakes.frame(base=100 if i % 2 == 0 else 150)) for i in range(80)]  # luce che cambia ovunque di 50 livelli
m, _ = run_scenario(NEW_BRAIN, fake, flicker, 22, interval=1, brain_json={})
o_old = outcome(m)
m, _ = run_scenario(NEW_BRAIN, fake, flicker, 30, interval=1, brain_json=FILTER)
o_new = outcome(m)
check("luce che cambia in tutta l'immagine: il rilevamento di prima scatta", o_old["triggered"], o_old)
check("... con il filtro la luminosita' media viene allineata: niente anomalie", not o_new["triggered"] and o_new["anomalies"] == 0, o_new)

half = [fakes.jpeg(fakes.frame((0, 0, 540, 720))) if i % 2 == 0 else empty_j for i in range(80)]  # meta' immagine cambia di colpo: luce, camera mossa
m, _ = run_scenario(NEW_BRAIN, fake, half, 30, interval=1, brain_json=FILTER)
o = outcome(m)
check("meta' immagine cambia di colpo: il controllo viene ignorato (cambio di luce)", not o["triggered"] and o["anomalies"] == 0 and m.detector.stats.get("ignored_global", 0) > 3, (o, m.detector.stats))
half_stay = [empty_j] * 14 + [fakes.jpeg(fakes.frame((0, 0, 540, 720)))] * 60
m, _ = run_scenario(NEW_BRAIN, fake, half_stay, 38, interval=1, brain_json=FILTER, extra=lambda mm: setattr(mm.detector, "global_streak_max", 4))
o = outcome(m)
check("... ma se il grande cambiamento resta (non e' un lampo) dopo qualche controllo conta come cambiamento vero", o["triggered"], (o, m.detector.stats))

still = [empty_j] * 14 + [blob_j] * 70
m, _ = run_scenario(NEW_BRAIN, fake, still, 30, interval=1, brain_json={})
o_old = outcome(m)
m, _ = run_scenario(NEW_BRAIN, fake, still, 36, interval=1, brain_json=FILTER)
o_new = outcome(m)
check("macchia che compare ai bordi e RESTA (spaghetti fermi): il rilevamento di prima non se ne accorge", not o_old["triggered"], o_old)
check("... con il filtro scatta", o_new["triggered"], o_new)

mixed = [fakes.jpeg(fakes.frame(HEAD_POS[i % 4])) for i in range(14)] + [fakes.jpeg(fakes.frame(HEAD_POS[i % 4], (230, 440, 100, 100))) for i in range(80)]  # testina + macchia ferma in basso
m, _ = run_scenario(NEW_BRAIN, fake, mixed, 38, interval=1, brain_json=FILTER)
o = outcome(m)
check("testina che passa E macchia che resta: scatta per la macchia, non per la testina", o["triggered"], o)

m, tr6 = run_scenario(NEW_BRAIN, fake, still, 6, interval=1, brain_json=FILTER)
o = outcome(m)
check("all'inizio prepara lo sfondo: nessun allarme prima di avere 5 foto ('preparo il confronto')", not o["triggered"] and o["anomalies"] == 0, (o, m.detector.stats["status"]))
check("... e lo dice nello stato", any("preparing the comparison" in str(t[5]) for t in tr6), [t[5] for t in tr6])  # lo stato si legge MENTRE gira: a rilevatore fermo dice solo "stopped"

m, _ = run_scenario(NEW_BRAIN, fake, still, 24, interval=1, brain_json=dict(FILTER, persistent_filter=False))
check("filtro spento: torna il rilevamento di prima (nessuna foto di sfondo conservata)", len(m.detector.ref_small) == 0 and m.detector.bg is None)
m, _ = run_scenario(NEW_BRAIN, fake, still, 30, interval=1, brain_json=FILTER)
check("memoria limitata: al massimo 7 foto di sfondo (e 7 foto dalla camera)", 0 < len(m.detector.ref_small) <= 7 and len(m.detector.ref_jpegs) <= 7, (len(m.detector.ref_small), len(m.detector.ref_jpegs)))
m, _ = run_scenario(NEW_BRAIN, fake, still, 4, interval=1, brain_json=FILTER, state={"print_state": "standby"})
check("senza stampa in corso lo sfondo si azzera (una stampa nuova riparte da capo)", len(m.detector.ref_small) == 0 and m.detector.bg is None)


# acceso/spento a caldo
mt = load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": True}})
fake.state["frames"] = blink(CENTER, 80)
fake.snapshots = 0
time.sleep(0.5)
ct = mt.app.test_client()
check("enabled=true salvato: all'avvio il rilevatore parte da solo", mt.detector.running is True)
ct.post("/api/backend/config", json={"values": {"enabled": False}})
check("Monitor spento dal menu: il rilevatore si ferma subito", mt.detector.running is False and mt.detector.enabled is False)
ct.post("/api/backend/config", json={"values": {"enabled": True}})
check("... e riacceso dal menu riparte", mt.detector.running is True and mt.detector.enabled is True)
gen_before = mt.detector.generation
ct.post("/api/backend/config", json={"values": {"check_interval": 1}})
ct.post("/api/backend/config", json={"values": {"enabled": False}})
ct.post("/api/backend/config", json={"values": {"enabled": True}})
time.sleep(2.5)
import threading  # noqa: E402
loops = [t for t in threading.enumerate() if t.is_alive() and getattr(t, "_target", None) and getattr(t._target, "__name__", "") == "loop" and getattr(t._target, "__self__", None) is mt.detector]
check("spegni e riaccendi in fretta: resta UN solo ciclo (nessun doppione)", len(loops) == 1, len(loops))
mt.detector.stop()

# foto di allarme: non si accumulano
alerts = tmp()
for i in range(15):
    p = os.path.join(alerts, "klippeye_alert_%d.jpg" % (1000 + i))
    open(p, "wb").write(b"x")
    os.utime(p, (1000 + i, 1000 + i))
mt.prune_alert_images(folder=alerts)
left = sorted(os.listdir(alerts))
check("prune_alert_images tiene le ultime 10", len(left) == 10 and "klippeye_alert_1014.jpg" in left and "klippeye_alert_1004.jpg" not in left and "klippeye_alert_1005.jpg" in left, left)

# modello IA: il Brain lo usa al posto di quello predefinito
cap = {}


class AIResp:
    ok = True
    status_code = 200

    def json(self):
        return {"choices": [{"message": {"content": json.dumps({"spaghetti": {"detected": False, "confidence": 10}, "action": "CONTINUA", "summary": "tutto bene"})}}]}


def fake_post(url, headers=None, json=None, timeout=None):
    cap["url"], cap["model"] = url, json["model"]
    return AIResp()


real_post = __import__("requests").post
for provider, expected_default in (("groq", "qwen/qwen3.8-27b"), ("openai", "gpt-4o-mini")):
    dm = tmp()
    mm = load_brain(NEW_BRAIN, dm, fake, brain_json={"values": {"enabled": False}})
    mm.requests.post = fake_post
    mm.AI_CONFIG_PATH = os.path.join(dm, "ai.json")
    json.dump({"api_key": "k" * 30, "provider": provider}, open(mm.AI_CONFIG_PATH, "w"))
    img = os.path.join(dm, "a.jpg")
    open(img, "wb").write(fakes.jpeg(fakes.frame()))
    mm.detector.last_ai_call = 0
    mm.detector.call_ai_analysis(img)
    check("IA %s: senza modello scelto usa quello predefinito" % provider, cap.get("model") == expected_default, cap)
    mm.set_backend_config({"ai_model": "mio/modello-nuovo"})
    mm.detector.last_ai_call = 0
    mm.detector.call_ai_analysis(img)
    check("IA %s: con ai_model scelto usa quello" % provider, cap.get("model") == "mio/modello-nuovo", cap)
    check("IA %s: l'analisi viene salvata (CONTINUA della risposta diventa CONTINUE)" % provider, mm.detector.last_analysis and mm.detector.last_analysis["analysis"]["action"] == "CONTINUE")

# ---------------------------------------------------------------------------------------------------------------------
print("== IA: richiesta con foto di prima, testo neutro, fiducia minima, storico degli allarmi")
prompt1 = mm.build_ai_prompt(3.1, "printing", "x.gcode", 12.0, 210.0, None)
prompt2 = mm.build_ai_prompt(3.1, "printing", "x.gcode", 12.0, 210.0, 55, "it")
check("il testo (in inglese) non dice 'spaghetti suspected' ne' 'VzBot' e dice cosa NON e' un problema", "suspect" not in prompt1 and "VzBot" not in prompt1 and "NOT PROBLEMS" in prompt1 and "print head" in prompt1 and "when in doubt" in prompt1, prompt1[:300])
check("con la foto di prima il testo spiega 'before'/'now' (circa 55 s), senza dice 'ONE picture'", "TWO pictures" in prompt2 and "55 seconds" in prompt2 and "ONE picture" in prompt1)
check("il formato della risposta: chiavi e parole del verdetto in inglese (+ 'observation')", all(k in prompt1 for k in ('"spaghetti"', '"empty_bed"', '"layer_shift"', '"warping"', '"action"', '"summary"', '"observation"', "CONTINUE|PAUSE|CANCEL")))
check("i testi liberi nella lingua scelta: inglese di serie, italiano se richiesto", 'in English;' in prompt1 and 'in Italian;' in prompt2)
check("normalize_action: parole inglesi e italiane, maiuscole o no", [mm.normalize_action(v) for v in ("PAUSA", "pause", "Cancella la stampa", "CANCEL", "CONTINUA", "continue", "", None)] == ["PAUSE", "PAUSE", "CANCEL", "CANCEL", "CONTINUE", "CONTINUE", "", ""])

seen_calls = []


def ai_reply(defect_confidence=40, action="PAUSA", fail_two=False, english=False):
    def _post(url, headers=None, json=None, timeout=None):
        images = [c for c in json["messages"][1]["content"] if c.get("type") == "image_url"]
        seen_calls.append(len(images))

        class R:
            ok = True
            status_code = 200
            text = "rifiutato"

            def json(self_inner):
                return {"choices": [{"message": {"content": __import__("json").dumps({("observation" if english else "osservazione"): ("the head" if english else "la testina"), "spaghetti": {"detected": True, "confidence": defect_confidence},
                                                                                        "empty_bed": {"detected": False, "confidence": 0}, "action": action, "summary": "forse un problema"})}}]}
        r = R()
        if fail_two and len(images) == 2:
            r.ok, r.status_code = False, 400
        return r
    return _post


def fresh_ai(post):
    dd = tmp()
    b_ai = load_brain(NEW_BRAIN, dd, fake, brain_json={"values": {"enabled": False}})
    b_ai.requests.post = post
    b_ai.AI_CONFIG_PATH = os.path.join(dd, "ai.json")
    json.dump({"api_key": "k" * 30, "provider": "groq"}, open(b_ai.AI_CONFIG_PATH, "w"))
    cur, prev = os.path.join(dd, "a.jpg"), os.path.join(dd, "a_prima.jpg")
    open(cur, "wb").write(fakes.jpeg(fakes.frame(BLOB)))
    open(prev, "wb").write(fakes.jpeg(fakes.frame()))
    b_ai.detector.last_ai_call = 0
    b_ai.AI_CONFIRM_DELAY_S = 0  # 1.102: the second look of a stop, at once in the tests
    return b_ai, cur, prev


del seen_calls[:]
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=40))
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("con la foto di prima: l'IA riceve DUE foto", seen_calls == [2], seen_calls)
check("... difetto con fiducia 40% sotto la soglia 70%: PAUSA diventa CONTINUE e resta scritto l'originale (PAUSE)",
      b_ai.detector.last_analysis["analysis"]["action"] == "CONTINUE" and b_ai.detector.last_analysis["analysis"]["original_action"] == "PAUSE" and "threshold 70%" in b_ai.detector.last_analysis["analysis"]["summary"], b_ai.detector.last_analysis)
check("... e /api/print/last_analysis lo mostra cosi' (e dice 'forse un problema' nel riassunto)", "forse un problema" in b_ai.app.test_client().get("/api/print/last_analysis").get_json()["analysis"]["summary"])
hist = b_ai.read_alert_history()
check("storico: un evento con esito 'declassato', verdetto, osservazione e le due foto copiate",
      len(hist) == 1 and "downgraded" in hist[0]["outcome"] and hist[0]["action"] == "CONTINUE" and hist[0]["original_action"] == "PAUSE" and hist[0]["observation"] == "la testina"
      and os.path.isfile(os.path.join(b_ai.ALERT_HISTORY_DIR, hist[0]["image"])) and os.path.isfile(os.path.join(b_ai.ALERT_HISTORY_DIR, hist[0]["reference"])), hist)
cl_ai = b_ai.app.test_client()
j = cl_ai.get("/api/print/alerts/history").get_json()
check("/api/print/alerts/history elenca gli allarmi (piu' recente per primo)", j["ok"] and len(j["alerts"]) == 1 and j["alerts"][0]["id"] == hist[0]["id"])
r = cl_ai.get("/api/print/alerts/image/" + hist[0]["image"])
check("/api/print/alerts/image/<nome> manda la foto (jpeg)", r.status_code == 200 and r.mimetype == "image/jpeg" and r.data[:2] == b"\xff\xd8")
r.close()
check("... e rifiuta nomi strani (niente percorsi): 404", all(cl_ai.get("/api/print/alerts/image/" + n).status_code == 404 for n in ("..%2F..%2Fai.json", "ai.json", "20260101-000000-now.png", "x-now.jpg")))

b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=85))
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("difetto con fiducia 85% sopra la soglia: resta PAUSE", b_ai.detector.last_analysis["analysis"]["action"] == "PAUSE" and "original_action" not in b_ai.detector.last_analysis["analysis"])
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=40))
b_ai.set_backend_config({"ai_min_confidence": 30})
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("ai_min_confidence=30 (the lowest): a defect at 40% stays PAUSE", b_ai.detector.last_analysis["analysis"]["action"] == "PAUSE")
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=40, action="PAUSE", english=True))
b_ai._SHARED_LANGUAGE.update(value="it", at=time.time())
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("1.6: risposta all'inglese (PAUSE, observation) e lingua delle notifiche italiana: il motivo del declassamento e' in italiano",
      b_ai.detector.last_analysis["analysis"]["action"] == "CONTINUE" and b_ai.detector.last_analysis["analysis"]["original_action"] == "PAUSE"
      and "soglia 70%" in b_ai.detector.last_analysis["analysis"]["summary"] and b_ai.read_alert_history()[0]["observation"] == "the head", b_ai.detector.last_analysis)
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=40))
b_ai.set_backend_config({"ai_send_reference": False})
del seen_calls[:]
b_ai.detector.call_ai_analysis(cur, None, None)
check("senza foto di prima (o con l'opzione spenta): una foto sola", seen_calls == [1], seen_calls)
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=85, fail_two=True))
del seen_calls[:]
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("il servizio rifiuta due foto (400): riprova da solo con una e l'analisi arriva comunque", seen_calls == [2, 1] and b_ai.detector.last_analysis["analysis"]["action"] == "PAUSE" and b_ai.detector.last_analysis["with_reference"] is False, (seen_calls, b_ai.detector.last_analysis))
check("... e lo storico lo segna ('senza foto di prima', senza copiare quella)", b_ai.read_alert_history()[0]["with_reference"] is False and "reference" not in b_ai.read_alert_history()[0])

b_ai, cur, prev = fresh_ai(ai_reply())
b_ai.detector.last_ai_call = time.time() - 30
b_ai.detector.cooldown_until = time.time() + 5
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("1.19: the AI is resting: no 'skipped' entry, the monitor waits until the AI can look and checks again",
      b_ai.read_alert_history() == [] and abs(b_ai.detector.cooldown_until - (b_ai.detector.last_ai_call + b_ai.detector.ai_cooldown)) < 1, (b_ai.read_alert_history()[:1], b_ai.detector.cooldown_until - time.time()))

# ---------------------------------------------------------------------------------------------------------------------
print("== 1.102: the monitor's start with M73, «empty bed» on a flat print, the second look of a stop, the service's limit")
sbp = b_ai.started_by_progress
check("1.102: with the slicer's M73 its figure decides (0% while the file is at 1.5%: not started yet); without, the file as before",
      not sbp(0.0, 0.015, 2) and sbp(0.02, 0.03, 2) and sbp(0.012, 0.012, 2) and not sbp(0.005, 0.005, 2) and sbp(0.0, 0.0, 0))
_empty = {"empty_bed": {"detected": True, "confidence": 95}, "spaghetti": {"detected": False, "confidence": 0}, "action": "CANCEL", "summary": "bed empty"}
v, changed = b_ai.distrust_empty_bed(_empty, 70, "it", z=0.2)
check("1.102: «empty bed» on a print 0.2 mm high: not trusted, CANCEL becomes CONTINUE (the original kept), the reason in the language",
      changed and v["action"] == "CONTINUE" and v["original_action"] == "CANCEL" and v["empty_bed"]["detected"] is False and "2 mm" in v["summary"] and "piatto vuoto" in v["summary"], v)
check("... 5 mm high, or the height unknown: as the AI said",
      b_ai.distrust_empty_bed(_empty, 70, z=5.0)[0]["action"] == "CANCEL" and b_ai.distrust_empty_bed(_empty, 70, z=None)[0]["action"] == "CANCEL")
_both = dict(_empty, spaghetti={"detected": True, "confidence": 90})
check("... spaghetti seen too on the flat print: the stop stays", b_ai.distrust_empty_bed(_both, 70, z=0.2)[0]["action"] == "CANCEL")
print("== 1.121: «empty bed» needs the earlier picture, a part big enough and a sure AI")
de = b_ai.distrust_empty_bed
v, changed = de(_empty, 70, "it", z=8.0, with_reference=False, side=60)
check("1.121: one picture only: «empty bed» not trusted, the stop becomes CONTINUE, the reason in the language",
      changed and v["action"] == "CONTINUE" and v["empty_bed"]["detected"] is False and "una foto" in v["summary"], v)
v, changed = de(_empty, 70, "en", z=8.0, with_reference=True, side=12)
check("... a part 12 mm across: too small to say it is gone", changed and v["action"] == "CONTINUE" and "20 mm" in v["summary"], v)
v, changed = de(dict(_empty, empty_bed={"detected": True, "confidence": 80}), 70, "en", z=8.0, with_reference=True, side=60)
check("... 80% sure (the other defects need 70%): «empty bed» needs 85%", changed and v["action"] == "CONTINUE" and "85%" in v["summary"], v)
v, changed = de(_empty, 70, "en", z=8.0, with_reference=True, side=60)
check("... two pictures, a big part 8 mm high, 95% sure: the stop stays", not changed and v["action"] == "CANCEL", v)
v, changed = de(_empty, 70, "en", z=8.0, with_reference=True, side=None)
check("... the objects unknown: only the other rules count", not changed and v["action"] == "CANCEL")
check("... spaghetti seen too: the stop stays, «empty bed» is still marked not trusted",
      de(_both, 70, "en", z=8.0, with_reference=False)[0]["action"] == "CANCEL" and de(_both, 70, "en", with_reference=False)[0]["empty_bed"]["distrusted"] is True)
_square = [{"name": "cube", "polygon": [[100, 100], [130, 100], [130, 125], [100, 125]]}, {"name": "pin", "polygon": [[10, 10], [14, 10], [14, 14]]}]
check("1.121: the longest side of the biggest object", b_ai.largest_side(_square) == 30 and b_ai.largest_side([]) is None and b_ai.largest_side(None) is None)
_hint = b_ai.part_hint(_square, 3.2, [(0.2, 0.8), (0.5, 0.5)])
check("... the line for the AI: how many, how big, how tall, where in the picture, and a warning when low",
      "2 object(s)" in _hint and "30 mm" in _hint and "3.2 mm" in _hint and "bottom left" in _hint and "the middle" in _hint and "few pixels" in _hint, _hint)
check("... nothing known: no line", b_ai.part_hint(None, None) == "")
_prompt = b_ai.build_ai_prompt(10, "printing", "a.gcode", 50, 210, 60, "en", None, _hint)
check("... the line is in the question, and «empty bed» asks for the part to be seen gone on the earlier picture",
      _hint in _prompt and "clearly visible in the BEFORE picture" in _prompt and "never report an empty bed" in _prompt)
v, changed = de(_empty, 70, "en", z=8.0, with_reference=True, side=60, hidden=True)
check("1.123: the print head in front of the part: «empty bed» not trusted", changed and v["action"] == "CONTINUE" and "print head" in v["summary"], v)
print("== 1.123: a question to the online AI is put off while the toolhead hides the part")
_d = b_ai.detector
_d.ai_online, _d.ask_waiting = True, None
_hide = {"on": True}
_d._hides_part = lambda: _hide["on"]
check("1.123: the part hidden: not asked now, the question waits", _d._put_off_when_hidden(True, 1000.0) is False and _d.ask_waiting == 1000.0)
check("... still hidden at the next round: still waiting", _d._put_off_when_hidden(False, 1003.0) is False and _d.ask_waiting == 1000.0)
_hide["on"] = False
_d.cooldown_until, _d.cooldown_sec = 1000.0 + 90, 90   # the rest a local «sure» starts with its question
_d.ask_waiting, _hide["on"] = None, True
_d._put_off_when_hidden(True, 1000.0)
check("1.132.4: put off, the question does not start the monitor's rest (it would not look again, and the question would be lost)", _d.cooldown_until <= 1000.0, _d.cooldown_until)
_hide["on"] = False
check("... the head moved away: asked at once, nothing waits any more, and the rest starts now", _d._put_off_when_hidden(False, 1006.0) is True and _d.ask_waiting is None
      and _d.cooldown_until == 1006.0 + 90, _d.cooldown_until)
_d.cooldown_until = 0
_hide["on"] = True
_d._put_off_when_hidden(True, 2000.0)
_hide["on"] = False
check("... a question that waited longer than 90 s is dropped (the monitor asks again if the problem stays)", _d._put_off_when_hidden(False, 2000.0 + b_ai.HIDDEN_WAIT_S + 1) is False and _d.ask_waiting is None)
check("... the part visible: asked as before; no question: nothing", _d._put_off_when_hidden(True, 3000.0) is True and _d._put_off_when_hidden(False, 3003.0) is False)
_d.ai_online = False
_hide["on"] = True
check("... with the local model only nothing goes online anyway: untouched", _d._put_off_when_hidden(True, 4000.0) is True)
_d.ai_online = True
del _d._hides_part
check("... without a calibration it cannot be known: asked as before", _d._part_hidden() is None and _d._put_off_when_hidden(True, 5000.0) is True)
_stop = {"spaghetti": {"detected": True, "confidence": 90}, "action": "CANCEL", "summary": "nest"}
v = b_ai.confirm_stop(_stop, {"action": "CONTINUE", "summary": "all fine"}, "it")
check("1.102: confirm_stop: the second look sees nothing: CONTINUE, the proposal kept, why in the language",
      v["action"] == "CONTINUE" and v["original_action"] == "CANCEL" and v["confirmed"] is False and "Non confermato" in v["summary"], v)
check("... it sees a problem too: the stop holds (the milder of the two); no second look: the first stands",
      b_ai.confirm_stop(_stop, {"action": "PAUSE"})["action"] == "PAUSE" and b_ai.confirm_stop(_stop, {"action": "PAUSE"})["confirmed"] is True
      and b_ai.confirm_stop(_stop, None)["action"] == "CANCEL" and b_ai.confirm_stop(_stop, None)["confirmed"] is None)


def ai_sequence(actions):
    calls = []

    def _post(url, headers=None, json=None, timeout=None):
        action = actions[min(len(calls), len(actions) - 1)]
        calls.append(action)

        class R:
            ok = True
            status_code = 200
            text = ""

            def json(self_inner):
                return {"choices": [{"message": {"content": __import__("json").dumps({"observation": "x", "spaghetti": {"detected": action != "CONTINUE", "confidence": 90},
                                                                                        "action": action, "summary": "look %d" % len(calls)})}}]}
        return R()
    return _post, calls


for actions, final, confirmed in ((["PAUSE", "CONTINUE"], "CONTINUE", False), (["PAUSE", "PAUSE"], "PAUSE", True)):
    post, calls = ai_sequence(actions)
    b_ai, cur, prev = fresh_ai(post)
    b_ai.detector._ai_picture = lambda suffix, _cur=cur: _cur
    b_ai.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "printing", "filename": "x.gcode"}}
    b_ai.detector.call_ai_analysis(cur, prev, 60)
    h0 = (b_ai.read_alert_history() or [{}])[0]
    check("1.102: the AI proposes a stop, the second look says %s: %s (one alarm written, with the second look)" % (actions[1], final),
          len(calls) == 2 and b_ai.detector.last_analysis["analysis"]["action"] == final and h0.get("confirmed") is confirmed
          and h0.get("action") == final and (h0.get("second_look") or {}).get("action") == actions[1] and len(b_ai.read_alert_history()) == 1, (calls, h0))
post, calls = ai_sequence(["CONTINUE"])
b_ai, cur, prev = fresh_ai(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("... CONTINUE at the first look: no second look", calls == ["CONTINUE"])


class _Quota:
    ok = False
    status_code = 429
    headers = {}
    text = "Rate limit reached on tokens per day (TPD): Limit 200000, Used 199000. Please try again in 20m40.2s."

    def json(self):
        return {"error": {"message": self.text}}


_quota_posts = []
b_ai, cur, prev = fresh_ai(lambda url, headers=None, json=None, timeout=None: (_quota_posts.append(1), _Quota())[1])
b_ai.detector.call_ai_analysis(cur, prev, 60)
left_s = max(b_ai.detector.ai_quota.values() or [0]) - time.time()
b_ai.detector.last_ai_call = 0
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("1.102: the service's daily limit is used up (429, try again in 20 min): one alarm says so, then the AI is left alone until then (no call, no alarm)",
      len(_quota_posts) == 1 and 1200 < left_s < 1250 and len(b_ai.read_alert_history()) == 1 and "used up" in b_ai.detector.stats.get("status", ""), (len(_quota_posts), left_s, b_ai.read_alert_history()))

# ---------------------------------------------------------------------------------------------------------------------
print("== 1.104: backup services for the monitor, a second opinion from another one")
import ai_services as _ais  # noqa: E402
_cfg = {"version": 2, "keys": {"groq": "g" * 30, "gemini": "AIza" + "x" * 30},
        "monitor": {"provider": "groq", "model": ""}, "logs": {"provider": "groq", "model": ""},
        "monitor_backups": [{"provider": "gemini", "model": ""}, {"provider": "mistral", "model": ""}, {"provider": "groq", "model": ""}, {"provider": "nope"}]}
_chain = _ais.resolve_chain(_cfg, "monitor")
check("1.104: the chain: the monitor's service, then its backups that can be used (Mistral has no key, Groq again and an unknown one left out)",
      [t["provider"] for t in _chain] == ["groq", "gemini"] and _chain[1]["model"] == _ais.PROVIDERS["gemini"]["monitor"], [t["provider"] for t in _chain])
check("... the logs have no backups", [t["provider"] for t in _ais.resolve_chain(_cfg, "logs")] == ["groq"])
_sum = _ais.summary(_cfg)
check("1.104: summary: the backups with whether they can be used, the second opinion on by default, the max",
      [(b["provider"], b["usable"]) for b in _sum["monitor_backups"]] == [("gemini", True), ("mistral", False), ("groq", True)] and _sum["second_opinion"] is True and _sum["max_backups"] == 3, _sum["monitor_backups"])
_new, _err = _ais.apply(_cfg, {"monitor_backups": [{"provider": "gemini", "model": "gemini-x"}], "second_opinion": False})
check("1.104: apply: the backups replaced, the second opinion switched off", _err is None and _new["monitor_backups"] == [{"provider": "gemini", "model": "gemini-x"}] and _new["second_opinion"] is False, (_new, _err))
check("... four backups, an unknown service, a bad model: refused",
      _ais.apply(_cfg, {"monitor_backups": [{"provider": "groq"}] * 4})[1] == "bad_backups" and _ais.apply(_cfg, {"monitor_backups": [{"provider": "zz"}]})[1] == "unknown"
      and _ais.apply(_cfg, {"monitor_backups": [{"provider": "groq", "model": "a b"}]})[1] == "bad_model")


def _chain_post(plan):
    """plan: {base url part: [answers]}: "429" (daily limit), "500", "down", or an action."""
    calls = []

    def _post(url, headers=None, json=None, timeout=None):
        who = "gemini" if "googleapis" in url else "groq"
        answers = plan[who]
        answer = answers[min(sum(1 for c in calls if c == who), len(answers) - 1)]
        calls.append(who)
        if answer == "down":
            raise b_ai.requests.ConnectionError("no route")
        if answer in ("429", "500"):
            r = _Quota()
            r.status_code = int(answer)
            return r
        if answer == "html":   # 1.149.0: a 200 that is a web page, not JSON at all

            class H:
                ok = True
                status_code = 200
                text = "<html>gateway</html>"

                def json(self_inner):
                    raise ValueError("Expecting value: line 1 column 1 (char 0)")
            return H()
        if answer == "junk":   # 1.124: an answer that is not the JSON asked for

            class J:
                ok = True
                status_code = 200
                text = ""

                def json(self_inner):
                    return {"choices": [{"message": {"content": "I cannot tell from this picture."}}]}
            return J()

        class R:
            ok = True
            status_code = 200
            text = ""

            def json(self_inner):
                return {"choices": [{"message": {"content": __import__("json").dumps({"observation": "x", "spaghetti": {"detected": answer != "CONTINUE", "confidence": 90},
                                                                                        "action": answer, "summary": who})}}]}
        return R()
    return _post, calls


def _two_services(post, second_opinion=True):
    b, c, p = fresh_ai(post)
    json.dump({"version": 2, "keys": {"groq": "g" * 30, "gemini": "AIza" + "x" * 30}, "monitor": {"provider": "groq", "model": ""},
               "logs": {"provider": "groq", "model": ""}, "monitor_backups": [{"provider": "gemini", "model": ""}], "second_opinion": second_opinion},
              open(b.AI_CONFIG_PATH, "w"))
    b.detector._ai_picture = lambda suffix, _c=c: _c
    b.detector._local_on_file = lambda path: None   # 1.124: no local opinion of the new picture unless a test gives one
    b.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "printing", "filename": "x.gcode"}}
    return b, c, p


post, calls = _chain_post({"groq": ["429"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.read_alert_history()[0]
check("1.104: Groq's daily limit used up: Gemini answers the same alarm (written as a backup)",
      calls == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini" and h0.get("backup") is True, (calls, h0))
b_ai.detector.last_ai_call = 0
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("... the next alarm goes straight to Gemini (Groq left alone until its time)", calls == ["groq", "gemini", "gemini"], calls)
post, calls = _chain_post({"groq": ["down"], "gemini": ["500"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.read_alert_history()[0]
check("1.104: neither answers (one down, one in error): one alarm, with what each said", calls == ["groq", "gemini"] and h0.get("outcome", "").startswith("AI error") and len(h0.get("tried") or []) == 2, h0)
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.read_alert_history()[0]
check("1.104: Groq proposes a pause, the second look is Gemini's (second opinion): it sees nothing, CONTINUE",
      calls == ["groq", "gemini"] and h0.get("action") == "CONTINUE" and (h0.get("second_look") or {}).get("service") == "Google Gemini", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post, second_opinion=False)
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("... second opinion off: the second look is Groq's again", calls == ["groq", "groq"] and b_ai.read_alert_history()[0].get("action") == "PAUSE", calls)
post, calls = _chain_post({"groq": ["PAUSE", "PAUSE"], "gemini": ["junk"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.read_alert_history()[0]
check("1.124: the second opinion's answer cannot be read: the next service is asked (Groq again), its look counts",
      calls == ["groq", "gemini", "groq"] and h0.get("action") == "PAUSE" and h0.get("confirmed") is True and (h0.get("second_look") or {}).get("service") == "Groq", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector._local_on_file = lambda path: 92.0
b_ai.detector.local_enabled, b_ai.detector.local_sure = True, 80
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.read_alert_history()[0]
check("1.124: the second opinion sees nothing but the local model is sure (92%) on the same new picture: the stop holds",
      calls == ["groq", "gemini"] and h0.get("action") == "PAUSE" and h0.get("confirmed") is True and (h0.get("second_look") or {}).get("local_decided") is True
      and (h0.get("second_look") or {}).get("local_score") == 92.0, h0)
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector._local_on_file = lambda path: 50.0
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("... the local model only in doubt (50%): the second opinion decides, CONTINUE", b_ai.read_alert_history()[0].get("action") == "CONTINUE")
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post, second_opinion=False)
b_ai.detector._local_on_file = lambda path: 92.0
_asked = []
_orig_ask = b_ai.detector._ask_ai
b_ai.detector._ask_ai = lambda *a: (_asked.append(a[-1]), _orig_ask(*a))[1]
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("1.124: the second look tells the AI the local model's opinion of the NEW picture", len(_asked) == 2 and (_asked[1] or {}).get("score") == 92.0, _asked)
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["PAUSE"]})
b_ai, cur, prev = _two_services(post)
b_ai.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "cancelled", "filename": "x.gcode"}}
b_ai.detector.last_analysis = None
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.read_alert_history()[0]
check("1.124: the print ended while waiting for the second look: no second question, no alarm, written as such",
      calls == ["groq"] and b_ai.detector.last_analysis is None and h0.get("outcome") == "print ended before the second look", (calls, h0))

# 1.149.0: the online AI chain
post, calls = _chain_post({"groq": ["html"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = (b_ai.read_alert_history() or [{}])[0]
check("1.149.0: a 200 answer that is not JSON no longer ends the analysis: the backup answers and it is recorded",
      calls == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE", "html"], "gemini": ["html"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = (b_ai.read_alert_history() or [{}])[0]
check("1.149.0: a first PAUSE whose second look only gets web pages is kept (not confirmed), not thrown away",
      h0.get("action") == "PAUSE" and h0.get("confirmed") is None and (b_ai.detector.last_analysis or {}).get("analysis", {}).get("action") == "PAUSE", (calls, h0))
post, calls = _chain_post({"groq": ["junk"], "gemini": ["PAUSE"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
h0 = (b_ai.read_alert_history() or [{}])[0]
check("1.149.0: an answer that cannot be read does not end the chain: the backup is asked and its verdict counts",
      calls[:2] == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini" and h0.get("backup") is True, (calls, h0))
post, calls = _chain_post({"groq": ["junk"], "gemini": ["junk"]})
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("... every service unreadable: one «not readable» entry and no verdict",
      calls == ["groq", "gemini"] and [x.get("outcome") for x in b_ai.read_alert_history()] == ["AI answer not readable"] and b_ai.detector.last_analysis is None, (calls, b_ai.read_alert_history()))
check("1.149.0: normalize_action reads the first action word only (a copied template, a negation)",
      [mm.normalize_action(v) for v in ("CONTINUE|PAUSE|CANCEL", "PAUSE (do not cancel)", "Continue, no need to pause", "\"Cancella\"", " pausa")] == ["CONTINUE", "PAUSE", "CONTINUE", "CANCEL", "PAUSE"])
post, calls = _chain_post({"groq": ["CONTINUE"], "gemini": ["CONTINUE"]})
_gate, _inside = threading.Event(), threading.Event()


def _slow_post(url, **kw):
    _inside.set()
    _gate.wait(3)
    return post(url, **kw)


b_ai, cur, prev = _two_services(_slow_post)
_first = threading.Thread(target=b_ai.detector.call_ai_analysis, args=(cur, prev, 60), daemon=True)
_first.start()
_inside.wait(3)
b_ai.detector.last_ai_call = 0   # the cooldown has run out while the first analysis is still on its way
_t0 = time.time()
b_ai.detector.call_ai_analysis(cur, prev, 60)
_second_took = time.time() - _t0
_gate.set()
_first.join(5)
check("1.149.0: a second analysis does not start while one is running (one question, one alert)",
      calls == ["groq"] and _second_took < 1 and len(b_ai.read_alert_history()) == 1, (calls, _second_took, b_ai.read_alert_history()))
b_ai, cur, prev = _two_services(post)
b_ai.detector.call_ai_analysis(cur, prev, 60)
check("... and the next one is asked normally once it ended", len(b_ai.read_alert_history()) == 1 and b_ai.detector._ai_busy.acquire(blocking=False))
b_ai.detector._ai_busy.release()
_providers = ["groq", "gemini", "openai", "anthropic", "mistral", "openrouter", "meta", "together", "fireworks"]
_real_apply = b_ai.ai_services.apply
def _slow_apply(cfg, body):
    time.sleep(0.05)   # every client has read the file before any of them writes: the race, made certain
    return _real_apply(cfg, body)
b_ai.ai_services.apply = _slow_apply
_barrier = threading.Barrier(len(_providers))
def _save_key(provider):
    _barrier.wait()
    b_ai.app.test_client().post("/api/ai/config", json={"key": {"provider": provider, "api_key": provider + "-key-" + "x" * 20}})
_savers = [threading.Thread(target=_save_key, args=(pid,)) for pid in _providers]
for _t in _savers:
    _t.start()
for _t in _savers:
    _t.join(20)
b_ai.ai_services.apply = _real_apply
_kept = sorted(json.load(open(b_ai.AI_CONFIG_PATH))["keys"])
check("1.149.0: nine clients saving nine keys at the same moment: all nine are on disk", _kept == sorted(_providers), _kept)

b_ai, cur, prev = fresh_ai(ai_reply())
for i in range(45):
    b_ai.record_alert({"outcome": "test %d" % i}, cur, prev)
    time.sleep(0.002) if i % 7 == 0 else None
lines = open(os.path.join(b_ai.ALERT_HISTORY_DIR, "history.jsonl")).read().splitlines()
jpgs = [n for n in os.listdir(b_ai.ALERT_HISTORY_DIR) if n.endswith(".jpg")]
check("lo storico tiene gli ultimi 40 eventi e cancella le foto degli altri", len(lines) == 40 and len(jpgs) <= 80, (len(lines), len(jpgs)))
bad_dir = tmp()
b_ai.ALERT_HISTORY_DIR = os.path.join(bad_dir, "file")
open(b_ai.ALERT_HISTORY_DIR, "w").write("x")
try:
    b_ai.record_alert({"outcome": "x"}, cur, prev)
    _alert_error = None
except Exception as e:
    _alert_error = e
check("cartella dello storico non scrivibile: nessuna eccezione (il monitor non si ferma)", _alert_error is None, _alert_error)

check("impostazioni nuove: valori di serie (filtro acceso, 3 controlli, 60 s, 30%, fiducia 70%, foto di prima accesa)",
      (lambda v: v["persistent_filter"] is True and v["persist_checks"] == 3 and v["reference_seconds"] == 60 and v["global_change"] == 30 and v["ai_min_confidence"] == 70 and v["ai_send_reference"] is True)(mm.backend_config.snapshot()))
r = mm.app.test_client().post("/api/backend/config", json={"values": {"persist_checks": 5, "reference_seconds": 90, "ai_min_confidence": 55, "persistent_filter": False}})
check("... si cambiano dal menu e arrivano al rilevatore", r.status_code == 200 and mm.detector.persist_checks == 5 and mm.detector.recent_masks.maxlen == 10 and mm.detector.reference_seconds == 90
      and mm.detector.ai_min_confidence == 55 and mm.detector.persistent_filter is False, r.get_json())
r = mm.app.test_client().post("/api/backend/config", json={"values": {"persist_checks": 1, "reference_seconds": 5, "global_change": 500, "ai_min_confidence": 101}})
check("... valori fuori limite: 400 con un errore per voce", r.status_code == 400 and set(r.get_json()["errors"]) == {"persist_checks", "reference_seconds", "global_change", "ai_min_confidence"}, r.get_json())


# ---------------------------------------------------------------------------------------------------------------------
print("== App Android: /api/app/version e /app/KlippEye.apk")
import hashlib  # noqa: E402

da = tmp()
ba = load_brain(NEW_BRAIN, da, brain_json={"values": {"enabled": False}})
cl = ba.app.test_client()
apkdir = os.path.join(tmp(), "apk")
ba.APK_DIR, ba.APK_PATH, ba.APK_INFO_PATH = apkdir, os.path.join(apkdir, "KlippEye.apk"), os.path.join(apkdir, "version.json")
check("la cartella apk/ del repository e' accanto a backend/ (come scrive il workflow)", os.path.basename(NEW_BRAIN) == "klippeye_backend.py"
      and load_brain(NEW_BRAIN, tmp(), brain_json={"values": {"enabled": False}}).APK_PATH == os.path.join(os.path.dirname(os.path.dirname(NEW_BRAIN)), "apk", "KlippEye.apk"))
r = cl.get("/api/app/version")
j = r.get_json()
check("senza apk/: 200, available=false e il motivo (in inglese di serie)", r.status_code == 200 and j["ok"] and j["available"] is False and "no app published" in j["reason"], j)
cl.set_cookie("klippeye_lang", "it")
check("... e in italiano per una dashboard in italiano (cookie klippeye_lang)", "nessuna app" in cl.get("/api/app/version").get_json()["reason"])
cl.delete_cookie("klippeye_lang")
check("... e il file non si scarica (404 con il motivo)", cl.get("/app/KlippEye.apk").status_code == 404 and cl.get("/app/KlippEye.apk").get_json()["ok"] is False)

apk = bytes((i * 7 + 3) % 251 for i in range(300000))
os.makedirs(apkdir)
open(ba.APK_PATH, "wb").write(apk)
info = {"version": "1.0.0", "code": 10000, "size": len(apk), "sha256": hashlib.sha256(apk).hexdigest(), "firma": "ab" * 32, "built": "2026-10-22T21:15:07Z", "source": "abc"}
json.dump(info, open(ba.APK_INFO_PATH, "w"))
r = cl.get("/api/app/version")
j = r.get_json()
check("con apk/ coerente: available, versione, codice, grandezza, impronta, indirizzo",
      r.status_code == 200 and j["available"] is True and j["version"] == "1.0.0" and j["code"] == 10000 and j["size"] == len(apk) and j["sha256"] == info["sha256"] and j["url"] == "/app/KlippEye.apk" and j["built"] == info["built"], j)
check("... la risposta non si tiene in cache", r.headers.get("Cache-Control") == "no-store")
check("... e non svela cose in piu' (niente percorsi del Raspberry, niente firma)", set(j) == {"ok", "available", "version", "code", "size", "sha256", "built", "url"}, set(j))
r = cl.get("/app/KlippEye.apk")
check("il file arriva uguale, come APK", r.status_code == 200 and r.data == apk and r.mimetype == "application/vnd.android.package-archive", (r.status_code, r.mimetype))
check("... con la grandezza giusta e il nome con la versione", int(r.headers["Content-Length"]) == len(apk) and "KlippEye-1.0.0.apk" in r.headers.get("Content-Disposition", ""), dict(r.headers))
check("... non si tiene in cache", r.headers.get("Cache-Control") == "no-store")
r = cl.get("/app/KlippEye.apk", headers={"Range": "bytes=100-199"})
check("... e si puo' riprendere (Range)", r.status_code == 206 and r.data == apk[100:200])
check("... solo con GET", cl.post("/app/KlippEye.apk").status_code == 405 and cl.post("/api/app/version").status_code == 405)

# il calcolo dell'impronta si rifa' solo se i file cambiano
calls = []
real_sha = ba._apk_sha256
ba._apk_sha256 = lambda path: (calls.append(path), real_sha(path))[1]
cl.get("/api/app/version")
cl.get("/api/app/version")
cl.get("/app/KlippEye.apk")
check("l'impronta non si ricalcola a ogni richiesta (file invariati)", calls == [], calls)
# ... ma si rifa' appena cambia qualcosa
apk2 = apk[:-1] + b"X"
open(ba.APK_PATH, "wb").write(apk2)
j = cl.get("/api/app/version").get_json()
check("APK cambiato ma version.json no: non si offre (impronta diversa)", j["available"] is False and "fingerprint" in j["reason"] and len(calls) == 1, (j, calls))
check("... e il file non si scarica", cl.get("/app/KlippEye.apk").status_code == 404)
info.update(sha256=hashlib.sha256(apk2).hexdigest(), version="1.0.1", code=10001)
json.dump(info, open(ba.APK_INFO_PATH, "w"))
j = cl.get("/api/app/version").get_json()
check("version.json aggiornato insieme all'APK: si offre la nuova", j["available"] is True and j["version"] == "1.0.1" and j["code"] == 10001 and cl.get("/app/KlippEye.apk").data == apk2)
ba._apk_sha256 = real_sha

# file rovinati / aggiornamento a meta'
def offre():
    return cl.get("/api/app/version").get_json()

open(ba.APK_PATH, "wb").write(apk2[:1000])
j = offre()
check("APK piu' corto di quanto dice version.json (git a meta'): non si offre", j["available"] is False and "does not match" in j["reason"], j)
open(ba.APK_PATH, "wb").write(apk2)
check("... a lavoro finito torna disponibile da solo", offre()["available"] is True)
for contenuto, nome in ((b"{rotto", "JSON rotto"), (b"[1,2]", "non e' un oggetto"), (b'{"version":"boh","sha256":"%s","size":%d}' % (info["sha256"].encode(), len(apk2)), "versione non valida"),
                        (b'{"version":"1.0.1","sha256":"abc","size":%d}' % len(apk2), "impronta non valida"), (b'{"version":"1.0.1","sha256":"%s"}' % info["sha256"].encode(), "manca la grandezza"),
                        (b'{"version":"1.0.100","sha256":"%s","size":%d}' % (info["sha256"].encode(), len(apk2)), "versione fuori dai limiti")):
    open(ba.APK_INFO_PATH, "wb").write(contenuto)
    j = offre()
    check("version.json " + nome + ": non si offre, nessun errore 500", j["available"] is False and j["ok"] is True and cl.get("/app/KlippEye.apk").status_code == 404, j)
info["sha256"] = info["sha256"].upper()
json.dump(info, open(ba.APK_INFO_PATH, "w"))
check("l'impronta scritta in maiuscolo si riconosce lo stesso (e si restituisce minuscola)", offre()["available"] is True and offre()["sha256"] == info["sha256"].lower())
os.remove(ba.APK_INFO_PATH)
check("manca version.json: non si offre", offre()["available"] is False)
json.dump(info, open(ba.APK_INFO_PATH, "w"))
os.remove(ba.APK_PATH)
check("manca l'APK: non si offre", offre()["available"] is False)
check("il codice della versione e' quello di Gradle e di Kotlin", [ba._apk_code(v) for v in ("1.0.0", "1.2.3", "0.0.1", "99.99.99", "1.0", "1.0.100", "mk218", None)] == [10000, 10203, 1, 999999, None, None, None, None])

# ---------------------------------------------------------------------------------------------------------------------
print("== KlippEye: printer logos, no names of the VzBot days")
r = cl.get("/app/VzBot.apk")
check("/app/VzBot.apk (the app of the VzBot days) is gone", r.status_code == 404, r.status_code)
saved_env = {k: os.environ.pop(k, None) for k in ("KLIPPEYE_DATA", "VZBOT_DATA")}
os.environ["VZBOT_DATA"] = tmp()
spec = importlib.util.spec_from_file_location("brain_oldenv", NEW_BRAIN)
mod = importlib.util.module_from_spec(spec); sys.modules["brain_oldenv"] = mod; spec.loader.exec_module(mod); _modules.append(mod)
check("VZBOT_DATA is no longer read", mod.DATA_DIR != os.environ["VZBOT_DATA"], mod.DATA_DIR)
check("/api/version has no 'legacy' and /api/migrate/... is gone", "legacy" not in mod.app.test_client().get("/api/version").get_json() and mod.app.test_client().get("/api/migrate/status").status_code == 404)
for k, v in saved_env.items():
    if v is None: os.environ.pop(k, None)
    else: os.environ[k] = v

# ---- loghi della stampante
dl = tmp()
bl = load_brain(NEW_BRAIN, dl, brain_json={"values": {"enabled": False}})
logos = os.path.join(tmp(), "logos")
os.makedirs(logos)
for name, content in (("vzbot.png", b"\x89PNG-vz"), ("voron.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"), ("voron.png", b"\x89PNG-voron"), ("ratrig.webp", b"RIFFxxxxWEBP"),
                      ("evil.svg", b"<svg/>"), ("voron.gif", b"GIF89a"), ("README.md", b"x"), ("Voron.SVG", b"<svg/>")):
    open(os.path.join(logos, name), "wb").write(content)
open(os.path.join(logos, "ratrig.png"), "wb").write(b"0" * (bl.LOGO_MAX_BYTES + 1))
open(os.path.join(logos, "vuoto.png"), "wb").close()
os.symlink("/etc/passwd", os.path.join(logos, "vzbot.svg"))
bl.LOGOS_DIR = logos
cl2 = bl.app.test_client()
j = cl2.get("/api/logos").get_json()
check("/api/logos elenca un file per marca, solo i nomi previsti (svg prima di png), nell'ordine vzbot, voron, ratrig", j == {"ok": True, "files": ["vzbot.png", "voron.svg", "ratrig.webp"]}, j)
check("... e non si tiene in cache", cl2.get("/api/logos").headers.get("Cache-Control") == "no-store")
r = cl2.get("/logos/voron.svg")
check("/logos/voron.svg: 200, tipo SVG, e un SVG aperto da solo non esegue script", r.status_code == 200 and r.mimetype == "image/svg+xml" and r.data.startswith(b"<svg") and "default-src 'none'" in r.headers.get("Content-Security-Policy", "") and r.headers.get("X-Content-Type-Options") == "nosniff", dict(r.headers))
check("/logos/vzbot.png e /logos/ratrig.webp: il tipo giusto", cl2.get("/logos/vzbot.png").mimetype == "image/png" and cl2.get("/logos/ratrig.webp").mimetype == "image/webp")
for nome in ("evil.svg", "voron.gif", "README.md", "Voron.SVG", "voron.png", "ratrig.png", "vuoto.png", "vzbot.svg", "../README.md", "..%2Fbackend%2Fklippeye_backend.py", "%2e%2e/VERSION", "nonesiste.svg"):
    st = cl2.get("/logos/" + nome).status_code
    check("/logos/%s non si serve (404)" % nome, st in (404, 308), st)
bl.LOGOS_DIR = os.path.join(tmp(), "nessuna")
check("senza cartella logos/: elenco vuoto, nessun errore", cl2.get("/api/logos").get_json() == {"ok": True, "files": []})
check("... e nessun file", cl2.get("/logos/voron.svg").status_code == 404)

print("== Accesso (1.2.0): password facoltativa, gettoni, controlli di rete, permessi")
import subprocess as _sp
da = tmp()
os.makedirs(da, exist_ok=True)
for _n in ("ai.json", "service-account.json"):
    with open(os.path.join(da, _n), "w") as _f:
        _f.write('{"api_key": "' + "Z" * 30 + '"}' if _n == "ai.json" else "{}")
    os.chmod(os.path.join(da, _n), 0o644)
os.chmod(da, 0o755)
ba = load_brain(NEW_BRAIN, da, fake, brain_json={"values": {"enabled": False}})
_mode = lambda p: stat.S_IMODE(os.stat(p).st_mode)
check("all'avvio i segreti copiati a mano con permessi larghi tornano 600", _mode(os.path.join(da, "ai.json")) == 0o600 and _mode(os.path.join(da, "service-account.json")) == 0o600,
      (oct(_mode(os.path.join(da, "ai.json"))), oct(_mode(os.path.join(da, "service-account.json")))))
check("... e la cartella dati 700", _mode(da) == 0o700, oct(_mode(da)))
_tok_path = os.path.join(da, "internal.token")
internal = open(_tok_path).read().strip() if os.path.exists(_tok_path) else ""
check("gettone interno creato: lungo, permessi 600", len(internal) >= 64 and _mode(_tok_path) == 0o600, (len(internal), oct(_mode(_tok_path)) if os.path.exists(_tok_path) else None))
check("access.json creato con permessi 600", _mode(os.path.join(da, "access.json")) == 0o600)

ca = ba.app.test_client()
j = ca.get("/api/auth/status").get_json()
check("di serie la password NON e' attiva", j["ok"] and j["enabled"] is False and j["logged_in"] is True and j["network_checks"] is True, j)
check("senza password tutto si apre come prima (/api/version, la pagina)", ca.get("/api/version").status_code == 200 and ca.get("/").status_code in (200, 404))
g = ca.get("/api/ai/config").get_json()
check("anteprima della chiave IA: solo le ultime 4 lettere", g.get("key_preview") == "…ZZZZ", g)

# nome di rete (DNS rebinding) e origine
r = ca.get("/api/version", headers={"Host": "stampante-cattiva.example.com"})
check("chiamato con un nome di internet: 403 'host' con il comando per ammetterlo", r.status_code == 403 and r.get_json()["error"] == "host" and "host-add" in r.get_json()["message"], (r.status_code, r.get_json()))
for _h in ("192.168.1.17:8085", "172.25.10.20:8085", "klippeye.local:8085", "voron:8085", "[fe80::1]:8085", "localhost:8085", "stampante.lan"):
    if ca.get("/api/version", headers={"Host": _h}).status_code != 200:
        check("nome di rete ammesso: " + _h, False)
        break
else:
    check("ammessi: indirizzi IP (anche IPv6), nomi .local/.lan, nome senza punti, localhost", True)
r = ca.post("/api/gcode", json={"script": "M115"}, headers={"Origin": "http://sito-cattivo.example"})
check("un comando che arriva da un'altra pagina web: 403 'origin'", r.status_code == 403 and r.get_json()["error"] == "origin", (r.status_code, r.get_json()))
r = ca.post("/api/backend/config", json={"values": {"sensitivity": 40}}, headers={"Origin": "http://localhost"})
check("... dalla dashboard stessa (Origin = stesso indirizzo) passa", r.status_code == 200, (r.status_code, r.get_json()))
r = ca.get("/api/version", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors"})
check("lettura da un altro sito (Sec-Fetch-Site cross-site): 403", r.status_code == 403)
r = ca.get("/", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"})
check("... ma aprire la dashboard da un collegamento si puo'", r.status_code in (200, 404))
r = ca.get("/api/version", headers={"Origin": "http://sito-cattivo.example"})
check("niente piu' CORS aperto: nessun Access-Control-Allow-Origin", "Access-Control-Allow-Origin" not in r.headers, dict(r.headers))
r = ca.get("/api/version", headers={"Host": "nome.di.internet.com", "X-KlippEye-Token": internal})
check("i servizi del Raspberry (gettone interno) passano sempre", r.status_code == 200)

# attivo la password
r = ca.post("/api/auth/password", json={"new": "abc"})
check("password troppo corta: rifiutata", r.status_code == 400 and r.get_json()["error"] == "weak", r.get_json())
r = ca.post("/api/auth/password", json={"new": "segreta123"})
check("attivare la password: ok e questo dispositivo resta dentro (cookie)", r.status_code == 200 and "klippeye_session=" in r.headers.get("Set-Cookie", "") and "HttpOnly" in r.headers.get("Set-Cookie", ""), (r.status_code, r.headers.get("Set-Cookie")))
check("... il cookie e' SameSite=Strict", "SameSite=Strict" in r.headers.get("Set-Cookie", ""))
saved = json.load(open(os.path.join(da, "access.json")))
check("in access.json non c'e' la password, solo il suo hash con sale", saved["enabled"] and "segreta123" not in json.dumps(saved) and len(saved["hash"]) == 64 and len(saved["salt"]) == 32, saved)
check("chi l'ha attivata continua a usare la dashboard", ca.get("/api/version").status_code == 200)

cb = ba.app.test_client()   # un altro dispositivo, senza cookie
r = cb.get("/api/version")
check("un altro dispositivo senza accesso: 401 con il segnale X-KlippEye-Login", r.status_code == 401 and r.headers.get("X-KlippEye-Login") == "1" and r.get_json()["error"] == "login", (r.status_code, dict(r.headers)))
r = cb.get("/")
check("... aprendo la dashboard va alla pagina di accesso", r.status_code == 303 and r.headers["Location"].endswith("/login"), (r.status_code, r.headers.get("Location")))
r = cb.get("/login")
check("... che e' una pagina con il modulo della password", r.status_code == 200 and b'name="password"' in r.data and b"klippeye password remove" in r.data and r.headers.get("X-Frame-Options") == "DENY")
blocked = {p: cb.get(p).status_code for p in ("/webcam/?action=snapshot", "/printer/info", "/server/files/list", "/api/print/snapshot", "/api/logs/list")}
check("... camera, Moonraker, file e log chiusi (401)", set(blocked.values()) == {401}, blocked)
check("... anche i comandi: /api/gcode e /api/update/channel", cb.post("/api/gcode", json={"script": "M112"}).status_code == 401 and cb.post("/api/update/channel", json={"channel": "dev"}).status_code == 401)
check("... restano aperti: stato dell'accesso e aggiornamento dell'app", cb.get("/api/auth/status").status_code == 200 and cb.get("/api/app/version").status_code == 200)
check("... lo stato dice: attiva, non sei dentro", cb.get("/api/auth/status").get_json()["enabled"] is True and cb.get("/api/auth/status").get_json()["logged_in"] is False)
check("1.133.1: /api/auth/check (nginx asks it before Moonraker's WebSocket and uploads on port 80): 401 without logging in, 204 logged in",
      cb.get("/api/auth/check").status_code == 401 and ca.get("/api/auth/check").status_code == 204)
ca.post("/api/auth/guest", json={"current": "segreta123", "new": "guarda1234"})
cg = ba.app.test_client()
cg.post("/api/auth/login", json={"password": "guarda1234"})
check("... a guest: 403 (looks, never commands: no WebSocket, no uploads)", cg.get("/api/version").status_code == 200 and cg.get("/api/auth/check").status_code == 403)
_m = [c.get("/manifest.webmanifest") for c in (cb, cg, ca)]
_mj = _m[0].get_json(silent=True) or {}
_srcs = [i.get("src", "") for i in _mj.get("icons", [])] + [_mj.get("start_url", ""), _mj.get("scope", "")]
check("1.168.0: the manifest is public (no token, guest, admin), JSON of the right type, standalone", all(r.status_code == 200 for r in _m) and _m[0].headers["Content-Type"].startswith("application/manifest+json") and _mj.get("display") == "standalone" and _mj.get("name") and _mj.get("short_name"), [r.status_code for r in _m])
check("1.168.0: every address in the manifest is relative (the phone reaches the Raspberry only)", len(_srcs) == 5 and all(a and not a.startswith(("/", "http")) and "://" not in a for a in _srcs), _srcs)
_ic = [cb.get("/" + i["src"]) for i in _mj.get("icons", [])]
check("1.168.0: the icons (192, 512, maskable 512) come as PNG without a token; an unknown name is 404", len(_ic) == 3 and all(r.status_code == 200 and r.data[:4] == b"\x89PNG" for r in _ic) and ca.get("/icons/nope.png").status_code == 404, [r.status_code for r in _ic])
_real_get = ba.requests.get
class _Db:
    def json(self): return {"result": {"value": {"printer": {"name": "Il mio VzBot"}}}}
ba.requests.get = lambda *a, **k: _Db()
ba._MANIFEST_NAME["at"] = 0
_nm = (cb.get("/manifest.webmanifest").get_json(), ca.get("/manifest.webmanifest").get_json())
ba.requests.get = _real_get
check("1.168.0: the printer name goes only to someone logged in; a stranger gets KlippEye; short_name fits 12 characters", _nm[0]["name"] == "KlippEye" and _nm[1]["name"] == "Il mio VzBot" and len(_nm[1]["short_name"]) <= 12, _nm)
ba._MANIFEST_NAME["at"] = 0
ca.post("/api/auth/guest/remove", json={"current": "segreta123"})

r = cb.post("/api/auth/login", json={"password": "sbagliata"})
check("password sbagliata: 401 'password'", r.status_code == 401 and r.get_json()["error"] == "password")
r = cb.post("/api/auth/login", json={"password": "segreta123"})
check("password giusta: entra", r.status_code == 200 and cb.get("/api/version").status_code == 200)
cc = ba.app.test_client()
r = cc.post("/login", data={"password": "segreta123"})
check("anche dal modulo della pagina di accesso: 303 alla dashboard con il cookie", r.status_code == 303 and r.headers["Location"].endswith("/") and "klippeye_session=" in r.headers.get("Set-Cookie", ""))
r = cc.post("/login", data={"password": "no"})
check("... sbagliata: la pagina lo dice (in inglese di serie)", r.status_code == 401 and "Wrong password" in r.get_data(as_text=True))
r = cc.post("/login", data={"password": "no"}, headers={"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"})
_bad = cc.post("/login", data={"password": "no"}).get_data(as_text=True)
check("1.190.0: the sign-in page shakes after a wrong password", 'class="bad"' in _bad and "@keyframes" in _bad and "prefers-reduced-motion" in _bad)
check("1.190.0: ... and not on the first look", 'class="bad"' not in ba.app.test_client().get("/login").get_data(as_text=True))
check("... e in italiano per un browser italiano", "Password sbagliata" in r.get_data(as_text=True) and 'lang="it"' in r.get_data(as_text=True))
check("pagina di accesso in italiano per un browser italiano", "Accedi" in ba.app.test_client().get("/login", headers={"Accept-Language": "it"}).get_data(as_text=True) and "Log in" in ba.app.test_client().get("/login").get_data(as_text=True))

cd = ba.app.test_client()
codes = [cd.post("/api/auth/login", json={"password": "x%d" % i}, environ_base={"REMOTE_ADDR": "10.9.9.9"}).status_code for i in range(7)]
check("tentativi a raffica: dopo 5 errori bisogna aspettare (429)", codes[:5] == [401] * 5 and 429 in codes[5:], codes)
r = cd.post("/api/auth/login", json={"password": "segreta123"}, environ_base={"REMOTE_ADDR": "10.9.9.9"})
check("... anche con la password giusta, finche' non e' passata l'attesa", r.status_code == 429, r.status_code)
r = cd.post("/api/auth/login", json={"password": "segreta123"}, environ_base={"REMOTE_ADDR": "10.9.9.8"})
check("... gli altri indirizzi non sono bloccati", r.status_code == 200)

check("i servizi del Raspberry (notifiche) passano col gettone interno", ba.app.test_client().get("/api/print/last_analysis", headers={"X-KlippEye-Token": internal}).status_code == 200)
check("... un gettone interno sbagliato no", ba.app.test_client().get("/api/version", headers={"X-KlippEye-Token": "a" * 64}).status_code == 401)
check("un cookie falsificato non vale", ba.app.test_client().get("/api/version", headers={"Cookie": "klippeye_session=eyJ2IjoxLCJleHAiOjk5OTk5OTk5OTksImdlbiI6OTl9.firmafalsa"}).status_code == 401)
_s = ba.ACCESS.load()
check("un gettone scaduto non vale", ba.access.token_role(_s, ba.access.make_token(_s, now=time.time() - 200 * 86400)) is None and ba.access.token_role(_s, ba.access.make_token(_s)) == "admin")

r = ca.post("/api/auth/password", json={"current": "sbagliata", "new": "nuova4567"})
check("cambiare la password vuole quella attuale", r.status_code == 401)
r = ca.post("/api/auth/password", json={"current": "segreta123", "new": "nuova4567"})
check("... con quella giusta cambia; chi la cambia resta dentro", r.status_code == 200 and ca.get("/api/version").status_code == 200)
check("... gli altri dispositivi devono rifare l'accesso", cb.get("/api/version").status_code == 401 and cc.get("/api/version").status_code == 401)
cb.post("/api/auth/login", json={"password": "nuova4567"})
r = ca.post("/api/auth/logout_all")
check("'fai uscire tutti gli altri': gli altri fuori, questo dentro", r.status_code == 200 and cb.get("/api/version").status_code == 401 and ca.get("/api/version").status_code == 200)
r = ca.post("/api/auth/logout")
check("'esci da questo dispositivo'", r.status_code == 200 and ca.get("/api/version").status_code == 401)
ca.post("/api/auth/login", json={"password": "nuova4567"})
r = ca.post("/api/auth/disable", json={"current": "no"})
check("togliere la password vuole quella attuale", r.status_code == 401)
r = ca.post("/api/auth/disable", json={"current": "nuova4567"})
check("... con quella giusta si toglie e tutti rientrano senza accesso", r.status_code == 200 and ba.app.test_client().get("/api/version").status_code == 200)

# comando da terminale (klippeye password ...): stesso file, il backend se ne accorge senza riavvio
_acc = os.path.join(ROOT, "backend", "access.py")
_env = dict(os.environ, KLIPPEYE_DATA=da)
out = _sp.run([sys.executable, _acc, "set", "dalterminale9"], env=_env, capture_output=True, text=True)
time.sleep(0.05)
check("da terminale 'set': il backend chiede subito l'accesso", out.returncode == 0 and ba.app.test_client().get("/api/version").status_code == 401, out.stdout + out.stderr)
check("... e la password vale", ba.app.test_client().post("/api/auth/login", json={"password": "dalterminale9"}).status_code == 200)
out = _sp.run([sys.executable, _acc, "remove"], env=_env, capture_output=True, text=True)
check("da terminale 'remove' (password dimenticata): si rientra senza", out.returncode == 0 and ba.app.test_client().get("/api/version").status_code == 200, out.stdout)
out = _sp.run([sys.executable, _acc, "host-add", "stampante.casa.it"], env=_env, capture_output=True, text=True)
check("da terminale 'host-add': quel nome viene accettato", ba.app.test_client().get("/api/version", headers={"Host": "stampante.casa.it:8085"}).status_code == 200, out.stdout)
_sp.run([sys.executable, _acc, "network-checks", "off"], env=_env, capture_output=True, text=True)
check("'network-checks off' torna al comportamento di prima (qualunque nome e origine)",
      ba.app.test_client().get("/api/version", headers={"Host": "x.example.com"}).status_code == 200 and ba.app.test_client().post("/api/backend/config", json={"values": {}}, headers={"Origin": "http://altro.example"}).status_code == 200)
_sp.run([sys.executable, _acc, "network-checks", "on"], env=_env, capture_output=True, text=True)
out = _sp.run([sys.executable, _acc, "status"], env=_env, capture_output=True, text=True)
check("'status' racconta password, controlli e nomi aggiunti", "off (anyone" in out.stdout and "Network checks (host name and origin of requests): on" in out.stdout and "stampante.casa.it" in out.stdout, out.stdout)
open(os.path.join(da, "access.json"), "w").write("{rotto")
time.sleep(0.05)
check("access.json rovinato (blackout): si riparte senza password invece di chiudere fuori", ba.app.test_client().get("/api/version").status_code == 200 and json.load(open(os.path.join(da, "access.json")))["enabled"] is False)

# ---------------------------------------------------------------------------------------------------------------------
print("== 1.9.0: pagina compressa, rapporto di diagnostica")
import gzip as _gz
dg = tmp()
bg = load_brain(NEW_BRAIN, dg, fake, brain_json={"values": {"enabled": False}})
cg = bg.app.test_client()
page = open(bg.find_frontend(), "rb").read()
r = cg.get("/", headers={"Accept-Encoding": "gzip, deflate"})
check("la dashboard arriva compressa (gzip) a chi la accetta, e decompressa e' identica",
      r.status_code == 200 and r.headers.get("Content-Encoding") == "gzip" and _gz.decompress(r.data) == page and len(r.data) < len(page) / 2, (r.status_code, r.headers.get("Content-Encoding"), len(r.data), len(page)))
check("... con Vary e un ETag", r.headers.get("Vary") == "Accept-Encoding" and r.headers.get("ETag"))
etag = r.headers.get("ETag")
r2 = cg.get("/")
check("senza Accept-Encoding: la pagina normale, stesso ETag", r2.status_code == 200 and r2.headers.get("Content-Encoding") is None and r2.data == page and r2.headers.get("ETag") == etag)
r3 = cg.get("/", headers={"If-None-Match": etag, "Accept-Encoding": "gzip"})
check("pagina non cambiata: 304 senza contenuto", r3.status_code == 304 and r3.data == b"")
open(os.path.join(dg, "ai.json"), "w").write(json.dumps({"api_key": "gsk_SEGRETISSIMA1234567890", "provider": "groq"}))
open(os.path.join(dg, "internal.token"), "w").write("tokeninterno-segreto-xyz")
r = cg.get("/api/diagnose")
report = r.get_data(as_text=True)
check("/api/diagnose: un file di testo da scaricare con release, sistema, Moonraker e cartella dati",
      r.status_code == 200 and r.mimetype == "text/plain" and "attachment" in r.headers.get("Content-Disposition", "") and "== KlippEye" in report and "== System" in report and "== Moonraker" in report and "ai.json" in report, report[:600])
check("... senza segreti: ne' la chiave dell'IA ne' il token interno", "SEGRETISSIMA" not in report and "tokeninterno" not in report)
import importlib.util as _iu
_spec = _iu.spec_from_file_location("diagnose", os.path.join(ROOT, "scripts", "diagnose.py")); _dm = _iu.module_from_spec(_spec); _spec.loader.exec_module(_dm)
check("diagnose.redact nasconde chiavi, password, token, cookie e credenziali negli indirizzi",
      all("SECRET" not in _dm.redact(t) for t in ("gsk_SECRETSECRETSECRET", '"api_key": "sk-SECRETSECRET1"', "password=SECRETpw", "Bearer SECRETSECRETxx", "klippeye_session=SECRET", "https://u:SECRET@github.com", "-----BEGIN PRIVATE KEY-----\nSECRET\n-----END PRIVATE KEY-----")))

# ---------------------------------------------------------------------------------------------------------------------
print("== 1.10.0: canale degli aggiornamenti")
CONF = "[server]\nhost: 0.0.0.0\n\n# KlippEye: updates\n[update_manager klippeye]\ntype: git_repo\npath: ~/klippeye\nchannel: dev\nmanaged_services: klippeye\n\n[update_manager webui]\ntype: web\nchannel: stable\n"
check("update_channel_of: legge il canale della sola voce klippeye", bg.update_channel_of(CONF) == "dev" and bg.update_channel_of(CONF.replace("channel: dev\n", "")) == "dev" and bg.update_channel_of("[server]\n") is None)
c2 = bg.with_update_channel(CONF, "stable")
check("with_update_channel: cambia solo la riga della voce klippeye", bg.update_channel_of(c2) == "stable" and c2.count("channel: stable") == 2 and "[update_manager webui]\ntype: web\nchannel: stable" in c2, c2)
c3 = bg.with_update_channel(CONF.replace("channel: dev\n", ""), "stable")
check("... e la aggiunge dopo 'type:' se manca", "type: git_repo\nchannel: stable\npath:" in c3, c3)
__import__("requests").post = real_post
bg.requests.post = real_post
fake.state["moonraker_conf"] = CONF
fake.state["print_state"] = "standby"
j = cg.get("/api/update/channel").get_json()
check("GET /api/update/channel: dev, elencato", j["ok"] and j["channel"] == "dev" and j["listed"] is True, j)
del fake.posts[:]
r = cg.post("/api/update/channel", json={"channel": "stable"})
check("POST stable: moonraker.conf riscritto tramite Moonraker e Moonraker riavviato", r.status_code == 200 and r.get_json()["changed"] is True and bg.update_channel_of(fake.state["moonraker_conf"]) == "stable"
      and "/server/files/upload" in fake.posts and "/server/restart" in fake.posts and "[server]\nhost: 0.0.0.0" in fake.state["moonraker_conf"], (r.get_json(), fake.posts, fake.state["moonraker_conf"]))
check("... con una copia del file di prima nella cartella dati", any(n.startswith("moonraker.conf-") for n in os.listdir(os.path.join(dg, "backup"))))
del fake.posts[:]
r = cg.post("/api/update/channel", json={"channel": "stable"})
check("stesso canale: niente da cambiare, Moonraker non si riavvia", r.status_code == 200 and r.get_json()["changed"] is False and "/server/restart" not in fake.posts)
check("canale sconosciuto: 400", cg.post("/api/update/channel", json={"channel": "beta"}).status_code == 400)
fake.state["print_state"] = "printing"
r = cg.post("/api/update/channel", json={"channel": "dev"})
check("durante una stampa: 409 e niente cambia", r.status_code == 409 and bg.update_channel_of(fake.state["moonraker_conf"]) == "stable", r.get_json())
# 1.142.0: Moonraker printing but slow to answer: «unknown» counts as printing, nothing changes
real_get_ch = bg.requests.get
def slow_get(*a, **k):
    raise bg.requests.exceptions.Timeout("slow")
bg.requests.get = slow_get
del fake.posts[:]
r = cg.post("/api/update/channel", json={"channel": "dev"})
bg.requests.get = real_get_ch
check("1.142.0: the update channel is not changed when Moonraker is too slow to say whether it is printing", r.status_code == 409 and not fake.posts
      and bg.update_channel_of(fake.state["moonraker_conf"]) == "stable", (r.get_json(), fake.posts))
fake.state["print_state"] = "standby"
fake.state["moonraker_conf"] = "[server]\n"
check("senza voce klippeye in moonraker.conf: GET dice non elencato, POST 409", cg.get("/api/update/channel").get_json()["listed"] is False and cg.post("/api/update/channel", json={"channel": "dev"}).status_code == 409)
fake.state["moonraker_conf"] = None

print("== 1.12.0: recorder, labels, replay (phase 3: measuring the monitor)")
import subprocess as _sub2  # noqa: E402
import re  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "backend"))
import recorder as _rec  # noqa: E402
import monitor_core as _core  # noqa: E402

# 1.132.5: the camera brightens the picture: what was black stays black, it does not become «changed»
_fj = _core.FrameJudge()
_fj.bg = _core.np.full((60, 100), 100, _core.np.uint8)
_fj.bg[:, :20] = 0                                  # a black part (black filament, a shadow)
_bright = _core.np.full((60, 100), 150, _core.np.uint8)
_bright[:, :20] = 0                                 # the rest 50 levels brighter: the average moves by 40
_fj._compare_with_background(_bright)
check("1.132.5: an exposure change does not turn black points into changed ones", _fj.stats["global_change"] < 1, _fj.stats["global_change"])

# --- the recorder alone
rroot = os.path.join(tmp(), "recordings")
rr = _rec.Recorder(rroot, _core.cv2, "9.9.9")
rr.observe("printing", "a.gcode", 1000.0)
check("recorder off: nothing is opened", rr.session is None and not os.path.exists(rroot))
rr.configure(True, 500)
rr.observe("printing", "../../etc/a b.gcode", 1000.0, {"sensitivity": 35})
sid1 = rr.session["id"]
check("printing: a recording opens, its id is safe (time + cleaned file name)", re.fullmatch(r"\d{8}-\d{6}-a_b", sid1) is not None and os.path.isfile(os.path.join(rroot, sid1, "session.json")), sid1)
img = fakes.frame(EDGE)
for i in range(5):
    rr.add_frame(img, 1000.0 + i * 3, {"layer": i, "score": 0.5, "trig": False})
p1 = rr.frame_path(sid1, 1)
check("pictures: 540x360 JPEG, one line each in frames.jsonl", p1 and _core.cv2.imread(p1).shape[:2] == (360, 540) and len(rr.frames(sid1)) == 5 and rr.frames(sid1)[4]["layer"] == 4, rr.frames(sid1)[:1])
rr.note_trigger(1010.0)
ev = {"id": "20990101-000000", "outcome": "analysed", "action": "PAUSE", "summary": "x"}
rr.attach_alert(ev)
check("an AI verdict right after a live alarm is linked to the recording", ev.get("session") == sid1 and ev.get("frame") == 5 and len(rr.session["alerts"]) == 1, ev)
rr.observe("paused", "../../etc/a b.gcode", 1020.0)
check("paused: the same recording goes on", rr.session and rr.session["id"] == sid1)
rr.observe("complete", "", 1030.0)
s1 = rr.load(sid1)
check("print ended: closed with its end state and time", rr.session is None and s1["end_state"] == "complete" and s1["ended"] == 1030.0 and s1["frames"] == 5 and len(s1["live_triggers"]) == 1, s1)
try:
    rr.set_label(sid1, "failed", 5.0)
    bad = False
except ValueError:
    bad = True
check("label: a failure time outside the recording is refused", bad)
check("label: failed from a moment of the recording", rr.set_label(sid1, "failed", 1006.0)["failed_at"] == 1006.0 and rr.load(sid1)["label"]["outcome"] == "failed")
try:
    rr.set_label(sid1, "maybe")
    bad = False
except ValueError:
    bad = True
check("label: an unknown outcome is refused", bad)
for evil in ("../x", "20990101-000000/../../", "x", ""):
    check("a bad id is refused (%r)" % evil, rr.load(evil) is None and rr.frame_path(evil, 1) is None and rr.delete(evil) is False)
rr.observe("printing", "b.gcode", 2000.0)
sid2 = rr.session["id"]
for i in range(40):
    rr.add_frame(fakes.frame((i * 20, 100, 60, 60)), 2000.0 + i * 3, {"score": None, "trig": False})
used = rr.summary()["used_bytes"]
rr.max_bytes = used - 1000   # less than what is there: the oldest goes
rr.observe("complete", "", 2200.0)
check("over the space limit: the oldest recording is deleted, the newest stays", not os.path.exists(os.path.join(rroot, sid1)) and os.path.exists(os.path.join(rroot, sid2)), os.listdir(rroot))
rr.max_bytes = 10
rr.observe("printing", "c.gcode", 3000.0)
for i in range(_rec.SAVE_EVERY):
    rr.add_frame(img, 3000.0 + i, {})
check("a print that alone fills the space: it stops growing (truncated), the others are deleted", rr.session["truncated"] is True and rr.add_frame(img, 3100.0, {}) is None and "stopped" in rr.status, rr.status)
rr.observe("complete", "", 3200.0)
real_usage = _rec.shutil.disk_usage
_rec.shutil.disk_usage = lambda path: type("U", (), {"free": 10 * 1024 ** 2, "total": 1, "used": 1})()
rr.max_bytes = 10 ** 9
rr.observe("printing", "d.gcode", 4000.0)
check("less than 1 GB free: nothing is written, the status says so", rr.add_frame(img, 4000.0, {}) is None and "1 GB" in rr.status, rr.status)
_rec.shutil.disk_usage = real_usage
rr.observe("complete", "", 4010.0)
last_id = rr.ids()[-1]
check("delete: the folder goes", rr.delete(last_id) and not os.path.exists(os.path.join(rroot, last_id)))
rr.configure(False, 500)
check("switched off: status off", rr.status == "off")

# --- the backend: live recording during a (fake) print
fake.snapshots = 0
fake.state.update({"print_state": "printing", "progress": 0.5, "file_position": 5000, "file_size": 10000, "total_duration": 500.0,
                   "hotend": 210.0, "hotend_target": 210.0, "layer": 7, "filename": "benchy.gcode", "frames": blink(EDGE, 60)})
drec = tmp()
mr = load_brain(NEW_BRAIN, drec, fake, brain_json={"values": {"enabled": False, "persistent_filter": False, "record": True, "check_interval": 1, "cooldown": 10}})
mr.detector.call_ai_analysis = lambda *args, **kwargs: None   # no AI in this test: only the recording
mr.detector.enabled = True
mr.detector.start()
ok_trigger = wait_for(lambda: mr.recorder.session is not None and len(mr.recorder.session["live_triggers"]) >= 1, 25)
check("live: recording on + print running -> a recording with the pictures and the live alarm", ok_trigger, mr.recorder.status)
time.sleep(4)   # a few pictures during the monitor's pause after the alarm
sid = mr.recorder.session["id"] if mr.recorder.session else None
fake.state["print_state"] = "complete"
wait_for(lambda: mr.recorder.session is None, 12)
mr.detector.stop()
cr = mr.app.test_client()
j = cr.get("/api/recordings").get_json()
check("/api/recordings: the print, ended 'complete', with pictures and its alarm", j["ok"] and j["enabled"] is True and len(j["sessions"]) == 1 and j["sessions"][0]["id"] == sid
      and j["sessions"][0]["end_state"] == "complete" and j["sessions"][0]["frames"] >= 5 and j["sessions"][0]["live_triggers"] >= 1 and j["used_bytes"] > 0, j)
check("... and it is not cached", cr.get("/api/recordings").headers.get("Cache-Control") == "no-store")
d = cr.get("/api/recordings/" + sid).get_json()
fr = d["frames"]
check("/api/recordings/<id>: session (file, settings in use) and pictures with layer and progress", d["session"]["file"] == "benchy.gcode" and d["session"]["config"].get("check_interval") == 1
      and fr[0]["layer"] == 7 and fr[0]["layers"] == 40 and fr[0]["progress"] == 50.0 and any(f["trig"] for f in fr), (d["session"].get("file"), fr[:2]))
check("... pictures taken during the pause after the alarm are marked", any(f.get("cool") for f in fr), [f.get("cool") for f in fr])
full = mr.recorder.frames(sid)
check("... the toolhead position is kept with each picture (commanded and live)", full[0].get("pos") in ([120.5, 80.2, 5.0], [120.5, 80.3, 5.0]) and full[0].get("live") == [121.0, 80.5, 5.0], full[0])
r = cr.get("/api/recordings/%s/frames/1.jpg" % sid)
check("a picture: 200 JPEG", r.status_code == 200 and r.mimetype == "image/jpeg" and r.data[:2] == b"\xff\xd8")
check("a picture that is not there, or a bad id: 404", cr.get("/api/recordings/%s/frames/99999.jpg" % sid).status_code == 404 and cr.get("/api/recordings/..%2Fx/frames/1.jpg").status_code == 404)
check("label: 400 for an unknown outcome, 404 for an unknown recording", cr.post("/api/recordings/%s/label" % sid, json={"outcome": "maybe"}).status_code == 400
      and cr.post("/api/recordings/20990101-000000/label", json={"outcome": "ok"}).status_code == 404)
r = cr.post("/api/recordings/%s/label" % sid, json={"outcome": "ok"})
check("label 'ok' saved in session.json", r.status_code == 200 and mr.recorder.load(sid)["label"]["outcome"] == "ok", r.get_json())
# an AI verdict linked to the recording, then marked by the person
mr.recorder.last_trigger = (sid, time.time(), 3, time.time())
mr.record_alert({"outcome": "analysed", "action": "PAUSE", "summary": "strings"})
hist = mr.read_alert_history(5)
aid = hist[0]["id"]
check("the alert history entry knows its recording and picture", hist[0].get("session") == sid and hist[0].get("frame") == 3, hist[0])
r = cr.post("/api/print/alerts/%s/label" % aid, json={"label": "false"})
check("alert label 'false': in the history and in the recording", r.status_code == 200 and mr.read_alert_history(5)[0]["label"] == "false"
      and mr.recorder.load(sid)["alerts"][-1]["label"] == "false", (r.get_json(), mr.recorder.load(sid)["alerts"]))
check("alert label: 400 for a bad label, 404 for an unknown alarm", cr.post("/api/print/alerts/%s/label" % aid, json={"label": "maybe"}).status_code == 400
      and cr.post("/api/print/alerts/20990101-000000/label", json={"label": "false"}).status_code == 404)
r = cr.post("/api/print/alerts/%s/label" % aid, json={"label": None})
check("alert label null: the label goes away", r.status_code == 200 and "label" not in mr.read_alert_history(5)[0])
# 1.26: the recording shows its alarms with the picture and the label of the alert history (judged inside the recording)
_hist_entry = mr.read_alert_history(5)[0]
cr.post("/api/print/alerts/%s/label" % aid, json={"label": "right"})
_alerts = cr.get("/api/recordings/" + sid).get_json()["session"]["alerts"]
_mine = [x for x in _alerts if x.get("id") == aid]
check("1.26 /api/recordings/<id>: its alarms carry the label (and the picture, when saved) of the alert history", len(_mine) == 1 and _mine[0]["label"] == "right"
      and _mine[0].get("image") == _hist_entry.get("image") and _mine[0].get("frame") == 3, _mine)
check("1.26.1 an alarm without a picture shows the recorded frame of the alarm", _mine[0].get("picture") == "/api/recordings/%s/frames/3.jpg" % sid, _mine[0].get("picture"))
_pic = mr.recorder.frame_path(sid, 2)
time.sleep(1.1)   # alarm ids are the second they happened
mr.recorder.last_trigger = (sid, time.time(), 2, time.time())
_ev = mr.record_alert({"outcome": "AI error 429", "score": 1.0, "error": "too many"}, _pic)
_got = [x for x in cr.get("/api/recordings/" + sid).get_json()["session"]["alerts"] if x.get("id") == _ev["id"]]
check("1.26.1 the recording keeps its own copy of the alarm's picture (alert-<id>.jpg) and serves it", _got and _got[0].get("picture") == "/api/print/alerts/image/" + _ev["image"]
      and mr.recorder.alert_picture_path(sid, _ev["id"]) and cr.get("/api/recordings/%s/alerts/%s.jpg" % (sid, _ev["id"])).status_code == 200
      and cr.get("/api/recordings/%s/alerts/20990101-000000.jpg" % sid).status_code == 404 and _got[0].get("error") == "too many", _got)
os.remove(os.path.join(mr.ALERT_HISTORY_DIR, _ev["image"]))
_hist_lines = open(os.path.join(mr.ALERT_HISTORY_DIR, "history.jsonl")).read().splitlines()
open(os.path.join(mr.ALERT_HISTORY_DIR, "history.jsonl"), "w").write("\n".join(l for l in _hist_lines if _ev["id"] not in l) + "\n")
_got = [x for x in cr.get("/api/recordings/" + sid).get_json()["session"]["alerts"] if x.get("id") == _ev["id"]]
check("1.26.1 ... when the history has forgotten it, the recording's copy is shown", _got and _got[0].get("picture") == "/api/recordings/%s/alerts/%s.jpg" % (sid, _ev["id"]), _got)
r = cr.post("/api/print/alerts/%s/label" % _ev["id"], json={"label": "false", "session": sid})
check("1.26.2 an alarm that left the history is labelled in its recording", r.status_code == 200 and [x for x in mr.recorder.load(sid)["alerts"] if x["id"] == _ev["id"]][0]["label"] == "false", r.get_json())
r = cr.post("/api/print/alerts/%s/label" % _ev["id"], json={"label": None})
check("1.26.2 ... also without saying which recording (it is looked for)", r.status_code == 200 and [x for x in mr.recorder.load(sid)["alerts"] if x["id"] == _ev["id"]][0]["label"] is None, r.get_json())
check("1.26.2 ... an alarm that is nowhere: 404", cr.post("/api/print/alerts/20990101-000000/label", json={"label": "false", "session": sid}).status_code == 404)
cr.post("/api/print/alerts/%s/label" % _ev["id"], json={"label": "right", "session": sid})
_pr = cr.get("/api/print/alerts/precision").get_json()
check("1.28 /api/print/alerts/precision: the judged alarms of history and recordings, an AI error counted apart, the table of the minimum confidence",
      _pr["ok"] and _pr["no_verdict"] >= 1 and isinstance(_pr["thresholds"], list) and _pr["current"] == mr.detector.ai_min_confidence, _pr)
cr.post("/api/print/alerts/%s/label" % _ev["id"], json={"label": None, "session": sid})
class _R429:
    def __init__(self, headers, text):
        self.headers, self.text = headers, text
    def json(self):
        return json.loads(self.text)
check("1.26.1 a 429: the wait asked (Retry-After, or 'try again in 1m2.5s' in the text)", mr._retry_after_s(_R429({"retry-after": "7"}, "")) == 7.0
      and mr._retry_after_s(_R429({}, "Please try again in 1m2.5s.")) == 62.5 and mr._retry_after_s(_R429({}, "no")) is None)
check("1.26.1 ... and the service's words, without the account id", mr._ai_error_detail(_R429({}, json.dumps({"error": {"message": "Rate limit in organization org_ABC123 on tokens per day"}}))) == "Rate limit in organization org_… on tokens per day")
cr.post("/api/print/alerts/%s/label" % aid, json={"label": None})

# --- the replay (scripts/replay.py) on that recording
REPLAY = os.path.join(ROOT, "scripts", "replay.py")
out_json = os.path.join(tmp(), "m.json")
rp = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json], capture_output=True, text=True, timeout=120)
res = json.load(open(out_json))
check("replay: a table with the print, its alarms and the label", rp.returncode == 0 and "TOTAL" in rp.stdout and "benchy" in rp.stdout and "went fine" in rp.stdout, rp.stdout + rp.stderr)
row = res["sessions"][0]
check("replay: with the thresholds of the recording it raises alarms like the live monitor did; all false (the print went fine)", row["alarms"] >= 1 and row["false"] == row["alarms"]
      and res["total"]["false_per_hour"] is not None and row["ms_per_check"] is not None, row)
rp2 = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json, "--set", "score_threshold=30", "--set", "persist_checks=4"], capture_output=True, text=True, timeout=120)
res2 = json.load(open(out_json))
check("replay --set: other thresholds, other count (30% of the band must move: no alarm)", rp2.returncode == 0 and res2["sessions"][0]["alarms"] == 0 < row["alarms"] and res2["overrides"] == {"score_threshold": 30, "persist_checks": 4}, (res2["sessions"][0]["alarms"], row["alarms"]))
mr.recorder.set_label(sid, "failed", fr[0]["t"])
rp3 = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json], capture_output=True, text=True, timeout=120)
res3 = json.load(open(out_json))
check("replay: a print failed from the start, its first alarm caught it (with the delay)", res3["sessions"][0]["seen"] is True and res3["sessions"][0]["false"] == 0
      and res3["total"]["failures"] == 1 and res3["total"]["seen"] == 1 and res3["sessions"][0]["delay_s"] >= 0, res3["sessions"][0])
rpc = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json, "--current", "--compare"], capture_output=True, text=True, timeout=300)
resc = json.load(open(out_json))
_variants = {v["id"]: v for v in resc.get("compare") or []}
check("1.28 replay --compare: less and more sensitive (1.5x and 0.75x the change threshold in use), each with its totals, and a table",
      rpc.returncode == 0 and {"less_sensitive", "more_sensitive"} <= set(_variants) and _variants["less_sensitive"]["overrides"]["score_threshold"] > _variants["more_sensitive"]["overrides"]["score_threshold"]
      and "alarms" in _variants["less_sensitive"]["total"] and _variants["less_sensitive"]["total"]["alarms"] <= resc["total"]["alarms"] <= _variants["more_sensitive"]["total"]["alarms"]
      and "less sensitive" in rpc.stdout, (rpc.stdout[-600:], rpc.stderr[-300:], list(_variants)))
check("... no G-code zone or mask variant without a calibration (nothing to compare)", "no_zone" not in _variants and "no_masks" not in _variants)
mr.recorder.set_label(sid, None)
_sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json], capture_output=True, timeout=120)
row4 = json.load(open(out_json))["sessions"][0]
check("replay: not marked: false alarms unknown", row4["false"] is None and row4["outcome"] is None, row4)
empty = tmp()
rp4 = _sub2.run([sys.executable, REPLAY, "--data", empty], capture_output=True, text=True, timeout=60)
# a picture left empty by a power cut while it was being written: skipped and counted, the measure goes on
_one = sorted(n for n in os.listdir(os.path.join(drec, "recordings", sorted(os.listdir(os.path.join(drec, "recordings")))[0])) if n.endswith(".jpg"))[2]
_session_dir = os.path.join(drec, "recordings", sorted(os.listdir(os.path.join(drec, "recordings")))[0])
open(os.path.join(_session_dir, _one), "wb").close()
open(os.path.join(_session_dir, sorted(n for n in os.listdir(_session_dir) if n.endswith(".jpg"))[3]), "wb").write(b"not a jpeg")
_ej = os.path.join(tmp(), "e.json")
rpe = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", _ej], capture_output=True, text=True, timeout=120)
rese = json.load(open(_ej)) if os.path.isfile(_ej) else {}
check("replay: an empty and a broken picture are skipped and counted (no OpenCV error)", rpe.returncode == 0 and rese.get("ok") and rese["total"]["unreadable_frames"] == 2
      and "empty or broken" in rpe.stdout, (rpe.returncode, rpe.stderr[-400:], rese.get("total")))
check("replay without recordings: says how to start, exit 0", rp4.returncode == 0 and "No recordings" in rp4.stdout, rp4.stdout + rp4.stderr)

# --- measuring from the dashboard
check("1.26 measure: ids that are not recordings, or none, are refused (400)", cr.post("/api/recordings/measure", json={"ids": []}).status_code == 400
      and cr.post("/api/recordings/measure", json={"ids": ["20990101-000000"]}).status_code == 400 and cr.post("/api/recordings/measure", json={"ids": "x"}).status_code == 400)
_popen_seen = []
_real_popen = mr.subprocess.Popen
class _FakeMeasure:
    def __init__(self, command, **kw):
        _popen_seen.append(command)
    def poll(self):
        return 0
mr.subprocess.Popen = _FakeMeasure
r = cr.post("/api/recordings/measure", json={"ids": [sid]})
mr.subprocess.Popen = _real_popen
mr._measure["process"] = None
check("1.26 measure: the chosen recordings go to replay.py as --session", r.status_code == 200 and _popen_seen and _popen_seen[-1][-2:] == ["--session", sid], _popen_seen)
r = cr.post("/api/recordings/measure")
check("POST /api/recordings/measure starts the replay", r.status_code == 200 and r.get_json()["state"] == "running", r.get_json())
_seen_cmd = []
_real_popen2 = mr.subprocess.Popen
wait_for(lambda: cr.get("/api/recordings/measure").get_json()["state"] != "running", 90)
class _FakeMeasure2:
    def __init__(self, command, **kw):
        _seen_cmd.append(command)
    def poll(self):
        return 0
mr.subprocess.Popen = _FakeMeasure2
cr.post("/api/recordings/measure", json={"compare": True})
mr.subprocess.Popen = _real_popen2
mr._measure["process"] = None
check("1.28 measure {compare: true}: replay.py --compare", _seen_cmd and "--compare" in _seen_cmd[-1], _seen_cmd)
r = cr.post("/api/recordings/measure")
wait_for(lambda: cr.get("/api/recordings/measure").get_json()["state"] != "running", 90)
j = cr.get("/api/recordings/measure").get_json()
check("GET: done, with the result (one print, the thresholds in use now)", j["state"] == "done" and j["result"]["settings"] == "current" and j["result"]["total"]["recordings"] == 1, j)
r = cr.delete("/api/recordings/" + sid)
check("DELETE: the recording goes, then 404", r.status_code == 200 and cr.get("/api/recordings/" + sid).status_code == 404 and cr.delete("/api/recordings/" + sid).status_code == 404)
# 1.125: several at once; the examples of a labelled one stay with the personal layer
import cv2 as _cv  # noqa: E402
import numpy as _np  # noqa: E402
import personal_layer as _pl  # noqa: E402
_many = []
for _k, _id in enumerate(("20261114-010000-a", "20261114-020000-b", "20261114-030000-c")):
    _f = os.path.join(mr.RECORDINGS_DIR, _id)
    os.makedirs(_f, exist_ok=True)
    with open(os.path.join(_f, "frames.jsonl"), "w") as _h:
        for _n in range(1, 13):
            _cv.imwrite(os.path.join(_f, "%06d.jpg" % _n), _np.full((120, 160, 3), 40 + _n * 10, _np.uint8))
            _h.write(json.dumps({"n": _n, "t": 7000 + _n * 10}) + "\n")
    json.dump({"id": _id, "file": "x.gcode", "started": 7000, "ended": 7130, "label": {"outcome": "ok"} if _k == 0 else None}, open(os.path.join(_f, "session.json"), "w"))
    _many.append(_id)
_before = sorted(k for k, _, _ in _pl.examples_of(mr.DATA_DIR) if k.startswith("rec/" + _many[0]))
r = cr.post("/api/recordings/delete", json={"ids": _many + ["20990101-000000"]})
check("1.125: several recordings deleted at once; one that is not there is said", r.status_code == 200 and r.get_json()["deleted"] == _many
      and r.get_json()["missing"] == ["20990101-000000"] and not any(os.path.isdir(os.path.join(mr.RECORDINGS_DIR, i)) for i in _many), r.get_json())
_after = sorted(k for k, _, _ in _pl.examples_of(mr.DATA_DIR) if k.startswith("rec/" + _many[0]))
check("... the labelled one's examples are still there for the personal layer (kept apart)", _before and _after == _before, (len(_before), len(_after)))
check("... a wrong list is refused", cr.post("/api/recordings/delete", json={"ids": ["../x"]}).status_code == 400 and cr.post("/api/recordings/delete", json={"ids": []}).status_code == 400)
check("CPU of the monitor: time of a check in the status", isinstance(mr.detector.stats.get("check_ms"), float), mr.detector.stats)
check("the recording settings are in the menu's list (group 'recording')", [s["key"] for s in cr.get("/api/backend/config").get_json()["spec"] if s["group"] == "recording"] == ["record", "record_max_mb", "print_review"])
check("turning recording off from the menu reaches the recorder", cr.post("/api/backend/config", json={"values": {"record": False}}).status_code == 200 and mr.recorder.enabled is False and mr.recorder.status == "off")
fake.state["filename"] = "test.gcode"

print("== 1.13.0: camera calibration (phase 4a)")
import camera_model as _cm  # noqa: E402
_rng = _core.np.random.default_rng(7)
CAM_W, CAM_H = 1280, 720
_texture = _core.cv2.GaussianBlur((_rng.random((CAM_H + 80, CAM_W + 80)) * 255).astype(_core.np.uint8), (5, 5), 0)


def _look_at(cam, target):
    np_ = _core.np
    fwd = np_.asarray(target, float) - cam
    fwd /= np_.linalg.norm(fwd)
    right = np_.cross(fwd, [0, 0, 1.0])
    right /= np_.linalg.norm(right)
    rot = np_.stack([right, np_.cross(fwd, right), fwd])
    return rot, -rot @ cam


_rot, _t = _look_at(_core.np.array([175.0, -60.0, 120.0]), [175.0, 200.0, -40.0])   # front-centre camera, looking down at the bed
TRUE_CAM = {"model": "fisheye", "width": CAM_W, "height": CAM_H, "params": [CAM_W / 3.2, CAM_W / 2 + 15, CAM_H / 2 - 10, 0.03, -0.01] + list(_cm.rotation_to_vector(_rot)) + list(_t)}


def render_camera(state):
    """A picture of the fake camera: a fixed texture (what the movement check looks at), moved by state["cam_shift"] pixels."""
    dx, dy = state.get("cam_shift", (0, 0))
    img = _texture[40 + dy:40 + dy + CAM_H, 40 + dx:40 + dx + CAM_W]
    return fakes.jpeg(_core.cv2.cvtColor(img, _core.cv2.COLOR_GRAY2BGR))


def true_tap(frame, noise=1.5):
    uv, _ = _cm.project(TRUE_CAM, [frame])
    return [float(uv[0][0] + _rng.normal(0, noise) / CAM_W), float(uv[0][1] + _rng.normal(0, noise) / CAM_H)]


fake.state.update({"render": render_camera, "print_state": "standby", "homed": "", "position": [175.0, 175.0, 10.0]})
dcal = tmp()
mc = load_brain(NEW_BRAIN, dcal, fake, brain_json={"values": {"enabled": False}})
cc = mc.app.test_client()
j = cc.get("/api/camera/calibration").get_json()
check("GET: not calibrated, the printer read, the kind guessed from Klipper's settings (corexy + z_tilt: Z moves the bed)", j["ok"] and j["saved"] is None and j["printer"]["homed"] == ""
      and j["guess"] == "bed" and j["targets"] == [], j)
r = cc.post("/api/camera/calibration/options", json={"z_moves": "sideways"})
check("options: an unknown kind is refused (400)", r.status_code == 400)
r = cc.post("/api/camera/calibration/options", json={"z_moves": "bed", "toolhead": {"width": 60, "depth": 70, "height": 70}})
j = cc.get("/api/camera/calibration").get_json()
check("1.136.0: Z moves the bed: the method is markers, nothing to take before the markers", r.status_code == 200 and j["method"] == "markers" and j["targets"] == [], j["targets"])
check("1.136.0: method detail is refused (400)", cc.post("/api/camera/calibration/options", json={"method": "detail"}).status_code == 400)
check("1.136.0: an unknown method is refused (400)", cc.post("/api/camera/calibration/options", json={"method": "paint"}).status_code == 400)
r = cc.post("/api/camera/calibration/options", json={"z_moves": "toolhead", "method": "paint"})
check("1.136.0: a refused method changes nothing (z_moves stays bed)", r.status_code == 400 and cc.get("/api/camera/calibration").get_json()["draft"]["z_moves"] == "bed")
r = cc.post("/api/camera/calibration/options", json={"method": "markers"})
j = cc.get("/api/camera/calibration").get_json()
check("Z moves the bed, with markers: no points before the markers are on the bed", r.status_code == 200 and j["method"] == "markers" and j["targets"] == [], j["targets"])
import camera_markers as _mk  # noqa: E402
r = cc.get("/api/camera/markers.stl")
_stl = r.data
check("the markers STL: 6 pyramids (36 triangles) sized for this bed, as a download", r.status_code == 200 and "klippeye-camera-markers.stl" in r.headers.get("Content-Disposition", "")
      and len(_stl) == 84 + 36 * 50 and _core.np.frombuffer(_stl[80:84], "<u4")[0] == 36, (r.status_code, len(_stl)))



def sliced_markers(dx, dy, count=6):
    return fakes.sliced_markers(fake.state["axis_min"], fake.state["axis_max"], dx, dy, count=count)


fake.state["gcodes"] = {"benchy.gcode": "G90\nM83\nG1 Z0.2\nG1 X10 Y10 E5\nG1 X100 Y10 E5\n", "klippeye-camera-markers_PLA_12m.gcode": sliced_markers(4.0, -3.0), "notes.txt": "x"}
r = cc.get("/api/camera/gcode-files")
check("the G-code files on the printer (newest first, only G-code)", r.status_code == 200 and [f["path"] for f in r.get_json()["files"]] == ["klippeye-camera-markers_PLA_12m.gcode", "benchy.gcode"], r.get_json())
r = cc.post("/api/camera/calibration/markers", json={"file": "missing.gcode"})
check("markers from a file that is not there: 400", r.status_code == 400, r.get_json())
r = cc.post("/api/camera/calibration/markers", json={"file": "benchy.gcode"})
check("markers from a file without them: 400 'print the KlippEye markers file'", r.status_code == 400 and "markers file" in r.get_json()["error"], r.get_json())
fake.state["gcodes"]["five.gcode"] = sliced_markers(0, 0, count=5)
r = cc.post("/api/camera/calibration/markers", json={"file": "five.gcode"})
check("a file with 5 markers: 400 '5 markers found instead of 6'", r.status_code == 400 and "5 markers" in r.get_json()["error"], r.get_json())
r = cc.post("/api/camera/calibration/markers", json={"file": "klippeye-camera-markers_PLA_12m.gcode"})
mk = r.get_json().get("markers") or {}
_expect = [(x + 4.0, y - 3.0) for x, y in _mk.marker_positions(fake.state["axis_min"], fake.state["axis_max"])]
check("markers read from the printed G-code: 6, where the slicer put them (moved 4, -3), tips at 10 mm", r.status_code == 200 and mk.get("source") == "file" and len(mk["points"]) == 6
      and all(abs(p[0] - e[0]) < 0.3 and abs(p[1] - e[1]) < 0.3 and abs(p[2] - 10.0) < 0.01 for p, e in zip(mk["points"], _expect)), mk)
j = cc.get("/api/camera/calibration").get_json()
tg = j["targets"]
check("now 6 nozzle points just above the tips, then the 6 markers with the bed lowered", [t["kind"] for t in tg] == ["nozzle"] * 6 + ["mark"] * 6
      and all(t["z"] == 13.0 for t in tg[:6]) and all(t["z"] >= 20 and t["height"] == 10.0 for t in tg[6:]) and (tg[0]["x"], tg[0]["y"]) == (round(_expect[0][0], 2), round(_expect[0][1], 2)), tg)
r = cc.post("/api/camera/calibration/marks", json={"nozzle": 400, "bed": 60})
check("blobs: a wrong temperature is refused (400)", r.status_code == 400 and "170" in r.get_json()["error"], r.get_json())
del fake.scripts[:]
fake.state["homed"] = "xyz"   # the blobs need a homed printer (homing itself is checked below)
r = cc.post("/api/camera/calibration/marks", json={"nozzle": 215, "bed": 65})
wait_for(lambda: mc.camera_cal.marks["state"] != "running", 10)
blob_script = [x for x in fake.scripts if "M109" in x]
_bs = blob_script[0] if blob_script else ""
check("the blobs: the chosen temperatures, a disc at each of the 6 points, retraction and Z hop between them, then cools down",
      r.status_code == 200 and mc.camera_cal.marks["state"] == "done" and "M109 S215" in _bs and "M190 S65" in _bs and _bs.count("G1 E-1 F2400") == 7
      and _bs.count("G0 Z5 F1200") == 6 and _bs.rstrip().endswith("M400") and "M104 S0" in _bs, (mc.camera_cal.marks, _bs[:300]))
check("... the blobs are the markers now (0.6 mm tall)", mc.camera_cal.draft["markers"]["source"] == "blobs" and [p[2] for p in mc.camera_cal.draft["markers"]["points"]] == [0.6] * 6)
r = cc.post("/api/camera/calibration/markers", json={"file": "klippeye-camera-markers_PLA_12m.gcode"})
tg = cc.get("/api/camera/calibration").get_json()["targets"]
check("... and the printed ones again (back to the file)", r.status_code == 200 and mc.camera_cal.draft["markers"]["source"] == "file" and tg[6]["height"] == 10.0)
fake.state["homed"] = ""
r = cc.post("/api/camera/calibration/goto", json={"target": "tip1"})
check("not homed: no move (409, 'home the printer first')", r.status_code == 409 and "home" in r.get_json()["error"], r.get_json())
fake.state["print_state"] = "printing"
r = cc.post("/api/camera/calibration/home")
check("while printing: not even homing (409)", r.status_code == 409)
fake.state["print_state"] = "standby"
del fake.scripts[:]
r = cc.post("/api/camera/calibration/home")
check("1.29.1 home with the markers on the bed and Klipper not saying where Z is homed: 409 with the risks, nothing sent",
      r.status_code == 409 and [x["kind"] for x in r.get_json()["risks"]] == ["unknown", "no_hop"] and fake.scripts == [], (r.get_json(), fake.scripts))
fake.state["settings"] = dict(fake.state["settings"], safe_z_home={"home_xy_position": [175.0, 175.0], "z_hop": 10.0})
mc.camera_cal._settings = (0.0, None)
j = cc.get("/api/camera/calibration").get_json()
check("1.29.1 GET: where Z is homed (safe_z_home at the centre), the markers clear of it", j["homing"]["how"] == "safe_z_home" and j["homing"]["xy"] == [175.0, 175.0] and j["homing"]["risks"] == [] and j["homing"]["layout_moved"] is False, j.get("homing"))
r = cc.post("/api/camera/calibration/home")
check("home: G28 sent (the motors already kept on: the blobs made the idle timeout longer)", r.status_code == 200 and fake.scripts == ["G28"] and fake.state["homed"] == "xyz"
      and mc.camera_cal._idle_was == 600, (fake.scripts, mc.camera_cal._idle_was))
r = cc.post("/api/camera/calibration/goto", json={"target": "nope"})
check("an unknown point: 400", r.status_code == 400)
del fake.scripts[:]
r = cc.post("/api/camera/calibration/goto", json={"target": "tip1"})
check("goto: up first (above the tallest marker), then across, then down to the point (never dragged over the markers)", r.status_code == 200
      and fake.state["position"] == [tg[0]["x"], tg[0]["y"], 13.0] and fake.scripts[0].splitlines()[1] == "G0 Z15.00 F900"
      and fake.scripts[0].splitlines()[2].startswith("G0 X%.2f Y%.2f" % (tg[0]["x"], tg[0]["y"])), (fake.scripts, fake.state["position"]))
check("tap: u, v must be fractions", cc.post("/api/camera/calibration/point", json={"target": "tip1", "u": 1.5, "v": 0.2}).status_code == 400)
for t in tg:
    cc.post("/api/camera/calibration/goto", json={"target": t["id"]})
    pos = fake.state["position"]
    frame = [pos[0], pos[1], 0.0] if t["kind"] == "nozzle" else [t["x"], t["y"], 10.0 - pos[2]]
    u, v = true_tap(frame)
    r = cc.post("/api/camera/calibration/point", json={"target": t["id"], "u": u, "v": v})
check("markers: the nozzle is parked at the back and the bed lowered when the markers are tapped", tg[-1]["kind"] == "mark" and fake.state["position"][1] == 345.0 and fake.state["position"][2] == tg[-1]["z"], fake.state["position"])
pts = mc.camera_cal.draft["points"]
check("12 points kept (in the draft, also after a reload): nozzle at height 0, marker tips at 10 - Z", len(pts) == 12 and pts["tip1"]["frame"][2] == 0.0 and pts["mark1"]["frame"][2] == round(10.0 - tg[6]["z"], 6) and os.path.isfile(os.path.join(dcal, "camera_draft.json")), list(pts.items())[:2])
check("save before calculating: refused", cc.post("/api/camera/calibration/save").status_code == 400)
r = cc.post("/api/camera/calibration/fit")
fit = r.get_json().get("fit") or {}
check("fit: a good calibration (a few pixels), nothing to redo, the camera found where it is", r.status_code == 200 and fit["quality"] == "good" and fit["rms_px"] < 4 and fit["redo"] == []
      and abs(fit["camera_position"][1] + 60) < 15 and abs(fit["camera_position"][2] - 120) < 15, {k: fit.get(k) for k in ("quality", "rms_px", "redo", "camera_position", "model")})
r = cc.post("/api/camera/calibration/save")
j = cc.get("/api/camera/calibration").get_json()
check("save: camera.json and the reference picture; usable; the draft is gone", r.status_code == 200 and j["saved"]["quality"] == "good" and j["saved"]["points"] == 12 and j["usable"] is True
      and os.path.isfile(os.path.join(dcal, "camera.json")) and os.path.isfile(os.path.join(dcal, "camera_reference.jpg")) and not j["draft"], j["saved"])
fake.state["position"] = [100.0, 200.0, 25.0]
ov = cc.get("/api/camera/overlay").get_json()
truth, _ = _cm.project(TRUE_CAM, [[100.0, 200.0, 0.0]])
check("overlay: the nozzle drawn where it really is (within 1% of the picture)", ov["ok"] and abs(ov["nozzle"][0] - truth[0][0]) < 0.01 and abs(ov["nozzle"][1] - truth[0][1]) < 0.01, (ov.get("nozzle"), truth[0]))
check("... with the toolhead outline around it and the bed outline (bed lowered by Z = 25)", len(ov["toolhead"]) >= 4 and len(ov["bed"]) >= 30 and ov["z_moves"] == "bed")
w = cc.post("/api/camera/check").get_json()
check("camera check: unchanged picture -> ok", w["watch"]["state"] == "ok", w)
fake.state["cam_shift"] = (24, 10)
w = cc.post("/api/camera/check").get_json()
j = cc.get("/api/camera/calibration").get_json()
check("camera moved: 'moved', the calibration is no longer used (usable false)", w["watch"]["state"] == "moved" and j["usable"] is False, (w, j["usable"]))
fake.state["render"] = lambda st: fakes.jpeg(fakes.frame(base=0))
w = cc.post("/api/camera/check").get_json()
check("a black picture says nothing: it stays 'moved' (an unclear look does not clear it)", w["watch"]["state"] == "moved", w)
fake.state["render"] = render_camera
fake.state["cam_shift"] = (0, 0)
w = cc.post("/api/camera/check").get_json()
check("camera put back: ok again", w["watch"]["state"] == "ok", w)
mb = load_brain(NEW_BRAIN, dcal, fake, brain_json={"values": {"enabled": False}})
check("after a restart the calibration is read again", mb.camera_cal.usable() is True and mb.camera_cal.saved["z_moves"] == "bed")
fake.state["gcode_fail"] = "Must home axis first"
r = cc.post("/api/camera/calibration/jog", json={"dx": 10})
check("Klipper refuses a command: 409 with Klipper's words", r.status_code == 409 and "Must home axis first" in r.get_json()["error"], r.get_json())
fake.state["gcode_fail"] = None
check("jog: at most 50 mm", cc.post("/api/camera/calibration/jog", json={"dz": 80}).status_code == 400)
cc.set_cookie("klippeye_lang", "it")
_it = cc.post("/api/camera/calibration/goto", json={"target": "x"}).get_json()["error"]
cc.delete_cookie("klippeye_lang")
check("the messages are translated (Italian page)", "punto sconosciuto" in _it.lower(), _it)

# --- a printer where Z moves the toolhead: nozzle at two heights
cc.post("/api/camera/calibration/options", json={"z_moves": "toolhead"})
tg2 = cc.get("/api/camera/calibration").get_json()["targets"]
check("Z moves the toolhead: 12 nozzle points, 6 low (Z 5) and 6 high", [t["kind"] for t in tg2] == ["nozzle"] * 12 and {t["z"] for t in tg2[:6]} == {5.0} and len({t["z"] for t in tg2[6:]}) == 1 and tg2[6]["z"] > 20, tg2)
TRUE_CAM2 = dict(TRUE_CAM, params=list(TRUE_CAM["params"][:5]) + list(_cm.rotation_to_vector(_look_at(_core.np.array([0.0, -50.0, 200.0]), [175.0, 175.0, 0.0])[0])) + list(_look_at(_core.np.array([0.0, -50.0, 200.0]), [175.0, 175.0, 0.0])[1]))
for t in tg2:
    cc.post("/api/camera/calibration/goto", json={"target": t["id"]})
    uv, _ = _cm.project(TRUE_CAM2, [fake.state["position"]])
    cc.post("/api/camera/calibration/point", json={"target": t["id"], "u": float(uv[0][0]), "v": float(uv[0][1])})
fit2 = cc.post("/api/camera/calibration/fit").get_json()["fit"]
check("... the fit is good with exact taps", fit2["quality"] == "good" and fit2["rms_px"] < 1, {k: fit2[k] for k in ("quality", "rms_px", "model")})
cc.post("/api/camera/calibration/forget", json={"target": "high1"})
cc.post("/api/camera/calibration/forget", json={"target": "high2"})
cc.post("/api/camera/calibration/forget", json={"target": "high3"})
cc.post("/api/camera/calibration/forget", json={"target": "high4"})
cc.post("/api/camera/calibration/forget", json={"target": "high5"})
r = cc.post("/api/camera/calibration/fit")
check("7 points: not enough (400 'at least 8 points')", r.status_code == 400 and "8 points" in r.get_json()["error"], r.get_json())
for t in tg2[6:11]:
    cc.post("/api/camera/calibration/goto", json={"target": t["id"]})
    cc.post("/api/camera/calibration/point", json={"target": t["id"], "u": 0.5, "v": 0.5})   # all tapped on the same spot: wrong
_rb = cc.post("/api/camera/calibration/fit")
bad = _rb.get_json().get("fit") or {}
check("wrong taps: no camera fits (400), or the fit says 'poor' / names the points to redo",
      (_rb.status_code == 400 and "no camera fits" in _rb.get_json()["error"]) or bad.get("quality") == "poor" or bad.get("redo"), (_rb.get_json().get("error"), {k: bad.get(k) for k in ("quality", "rms_px", "redo")}))
if bad.get("quality") == "poor":
    check("... save refused", cc.post("/api/camera/calibration/save").status_code == 400)
cc.post("/api/camera/calibration/reset")
check("reset: the draft is gone, the saved calibration stays", not mc.camera_cal.draft and mc.camera_cal.saved is not None)
r = cc.delete("/api/camera/calibration")
check("DELETE: the saved calibration is forgotten", r.status_code == 200 and cc.get("/api/camera/calibration").get_json()["saved"] is None and not os.path.exists(os.path.join(dcal, "camera.json")))
fake.state.update({"render": None, "print_state": "printing", "homed": "xyz"})

print("== 1.15.0: machine masks (phase 4b): the toolhead and the gantry left out")
import machine_masks as _mm  # noqa: E402
MCAM = dict(TRUE_CAM, z_moves="bed", quality="good")
# the real printer of this test: its toolhead and gantry (what the camera sees) and the shape the person set (a bit larger)
REAL_SHAPE = _mm.clean_shape({"toolhead": {"left": 25, "right": 25, "front": 30, "back": 30, "top": 60, "below": 1}, "gantry": {"behind": 25, "depth": 30, "low": 10, "high": 50}})
SET_SHAPE = _mm.clean_shape({"x_range": [0, 350]})
_tex2 = _core.cv2.GaussianBlur((_rng.random((CAM_H, CAM_W)) * 120 + 60).astype(_core.np.uint8), (5, 5), 0)


def render_machine(pos, failure=False):
    """The camera picture with the toolhead and the gantry at `pos` and, when `failure`, a lump of plastic on the bed."""
    img = _core.cv2.cvtColor(_tex2, _core.cv2.COLOR_GRAY2BGR)
    if failure:
        uv, _ = _cm.project(MCAM, [[320.0, 60.0, -pos[2]]])
        _core.cv2.circle(img, (int(uv[0][0] * CAM_W), int(uv[0][1] * CAM_H)), 75, (240, 240, 240), -1)
    parts = _mm.polygons(MCAM, REAL_SHAPE, pos, (0, 350))
    for poly, colour in [(p, (90, 60, 30)) for p in parts["gantry"]] + [(p, (25, 25, 25)) for p in parts["toolhead"]]:
        _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], colour)
    return img


_spots = [(60, 110), (290, 150), (175, 230), (60, 260)]   # four parts on the plate: the toolhead stays half a minute at each
_mrng = _core.np.random.default_rng(3)
_path = []
for _i in range(160):
    _sx, _sy = _spots[(_i // 10) % len(_spots)]
    _p = [_sx + _mrng.normal(0, 8), _sy + _mrng.normal(0, 8), 5.0]
    _path.append((_p, [_p[0] + _mrng.normal(0, 4), _p[1] + _mrng.normal(0, 4), 5.0]))


def run_masks(masks, failure_from=None):
    judge = _core.FrameJudge()
    judge.verbose = False
    alarms = []
    for i, (before, after) in enumerate(_path):
        now = i * 3.0
        if now < judge.cooldown_until:
            continue
        ignore = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [before, after], 540, 360) if masks else None
        _, trig = judge.judge(render_machine(before, failure_from is not None and i >= failure_from), b"", now, ignore)
        if trig:
            alarms.append(i)
    return alarms, judge


poly = _mm.polygons(MCAM, SET_SHAPE, [175.0, 175.0, 5.0], (0, 350))
_tip, _ = _cm.project(MCAM, [[175.0, 175.0, 0.0]])
check("the shape: the toolhead outline around the nozzle tip, the gantry in 10 pieces across the picture", len(poly["toolhead"]) == 1 and len(poly["gantry"]) == 10
      and min(u for u, v in poly["toolhead"][0]) < _tip[0][0] < max(u for u, v in poly["toolhead"][0]) and max(u for p in poly["gantry"] for u, v in p) - min(u for p in poly["gantry"] for u, v in p) > 0.35, poly["toolhead"])
_m = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [[175.0, 175.0, 5.0], [215.0, 175.0, 5.0]], 540, 360)
_real = _core.cv2.resize(_core.cv2.cvtColor(render_machine([195.0, 175.0, 5.0]), _core.cv2.COLOR_BGR2GRAY), (540, 360)) < 30
check("the mask covers the toolhead between the two positions of a check (before and after the picture)", _m.shape == (360, 540) and _m[_real].min() == 255, int((_m[_real] == 0).sum()))
check("no position: no mask (the monitor works as before)", _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [None, None], 540, 360) is None)
check("a wrong size is refused (with the limits)", isinstance(_raises(lambda: _mm.clean_shape({"toolhead": {"left": -5}})), _mm.ShapeError))
check("old calibrations: the shape from the toolhead size (width 80 -> 40 each side)", _mm.from_toolhead_box({"width": 80, "depth": 60, "height": 50})["toolhead"]["left"] == 40.0)
a_off, _ = run_masks(False)
a_on, j_on = run_masks(True)
check("without masks the toolhead moving between parts raises false alarms", len(a_off) >= 2, a_off)
check("with the masks: no false alarm at all", a_on == [] and j_on.stats["masked"] > 0, (a_on, j_on.stats.get("masked")))
a_fail, _ = run_masks(True, 80)
check("... and a real failure (a lump on the bed from check 80) is still caught, within a few checks", a_fail and 80 < a_fail[0] <= 86, a_fail)

# --- the backend: shape, overlay, the mask of the live monitor
dmk = tmp()
os.makedirs(dmk, exist_ok=True)
json.dump(dict(MCAM, saved=int(time.time()), rms_px=1.0, rms=0.001, points={}, toolhead={"width": 60, "depth": 70, "height": 70}, watch={"state": "ok"}), open(os.path.join(dmk, "camera.json"), "w"))
fake.state.update({"render": None, "print_state": "standby", "position": [175.0, 175.0, 5.0], "homed": "xyz"})
mk = load_brain(NEW_BRAIN, dmk, fake, brain_json={"values": {"enabled": False}})
ck = mk.app.test_client()
j = ck.get("/api/camera/calibration").get_json()
check("GET: the shape (from the toolhead size of the calibration, gantry on)", j["shape"]["toolhead"]["left"] == 30.0 and j["shape"]["toolhead"]["front"] == 35.0 and j["shape"]["gantry"]["on"] is True, j.get("shape"))
r = ck.post("/api/camera/shape", json={"toolhead": {"left": 45}, "gantry": {"depth": 25}})
j = r.get_json()
check("POST shape: only the given sizes change; kept in machine_shape.json", r.status_code == 200 and j["shape"]["toolhead"]["left"] == 45.0 and j["shape"]["toolhead"]["right"] == 30.0
      and j["shape"]["gantry"]["depth"] == 25.0 and json.load(open(os.path.join(dmk, "machine_shape.json")))["toolhead"]["left"] == 45.0, j)
ck.set_cookie("klippeye_lang", "it")
r = ck.post("/api/camera/shape", json={"toolhead": {"top": 900}})
ck.delete_cookie("klippeye_lang")
check("a wrong size: 400 with the limits, in Italian", r.status_code == 400 and r.get_json()["error"] == "ogni misura deve essere da 0 a 400 mm", r.get_json())
ov = ck.get("/api/camera/overlay").get_json()
check("overlay: the toolhead and the gantry (10 pieces) drawn, with the shape", ov["ok"] and len(ov["toolhead"]) > 2 and len(ov["gantry"]) == 10 and ov["shape"]["toolhead"]["left"] == 45.0, {k: ov.get(k) for k in ("toolhead", "shape")})
r = ck.post("/api/camera/bed_corner", json={"corner": "x9y9", "u": 0.5, "v": 0.5})
check("1.136.0: POST bed_corner: an unknown corner is 400", r.status_code == 400 and r.get_json()["ok"] is False, r.get_json())
corner = ov["bed_corners"]["x1y1"]
r = ck.post("/api/camera/bed_corner", json={"corner": "x1y1", "u": corner[0], "v": corner[1]})
check("... the corner where it is: ok, the bed area set by the person", r.status_code == 200 and r.get_json()["ok"] and mk.camera_cal.bed_area()[1] == "person", r.get_json())
_views, _real_view = [], mk._view_changed
mk._view_changed = lambda: _views.append(1)
ck.post("/api/camera/bed_corner", json={"corner": "x1y1", "u": corner[0], "v": corner[1]})
ck.post("/api/camera/calibration/correction", json={"undo": True})
ck.post("/api/camera/check")
mk._view_changed = _real_view
check("1.156.0: a dragged corner, an undone correction and a check of the camera describe the false alarms on the new view again", len(_views) == 3, _views)
r = ck.post("/api/camera/bed_corner", json={"corner": "x1y1", "u": None, "v": "a"})
check("... u or v missing or not a number: 400, not 500", r.status_code == 400 and "fractions" in r.get_json()["error"], (r.status_code, r.get_json()))
mk.camera_cal.set_shape({"bed": None})
mm1 = mk.camera_cal.monitor_mask([[175.0, 175.0, 5.0], [180.0, 175.0, 5.0]], 540, 360)
check("the live monitor gets a mask; the printer's X travel is kept for the replay", mm1 is not None and mm1.shape == (360, 540) and mm1.any()
      and json.load(open(os.path.join(dmk, "machine_shape.json")))["x_range"] == fake.state["axis_min"][:1] + fake.state["axis_max"][:1])
mk.camera_cal.watch = {"state": "moved"}
check("camera moved: no mask (never half masks)", mk.camera_cal.monitor_mask([[175.0, 175.0, 5.0]], 540, 360) is None)
mk.camera_cal.watch = {"state": "ok"}
check("the setting 'Leave out the toolhead and the gantry' (on by default)", any(c["key"] == "machine_masks" and c["default"] is True for c in mk.CONFIG_SPEC))
fake.state["position"] = [175.0, 175.0, 10.0]

# --- the replay with the masks, on a recording with the toolhead positions
drm = tmp()
os.makedirs(drm, exist_ok=True)
for name in ("camera.json", "machine_shape.json"):
    shutil.copy(os.path.join(dmk, name), os.path.join(drm, name))
json.dump(SET_SHAPE, open(os.path.join(drm, "machine_shape.json"), "w"))
rec = _rec.Recorder(os.path.join(drm, "recordings"), _core.cv2, "1.15.0")
rec.configure(True, 500)
rec.observe("printing", "four_parts.gcode", 5000.0, {})
for i, (before, after) in enumerate(_path):
    rec.add_frame(render_machine(before), 5000.0 + i * 3.0, {"live": [round(v, 1) for v in before], "live2": [round(v, 1) for v in after], "score": None, "trig": False})
rec.observe("complete", "", 5000.0 + 3 * len(_path))
rec.set_label(rec.ids()[0], "ok")
_mj = os.path.join(tmp(), "mm.json")
rp = _sub2.run([sys.executable, REPLAY, "--data", drm, "--json", _mj], capture_output=True, text=True, timeout=300)
res_on = json.load(open(_mj))
rp_off = _sub2.run([sys.executable, REPLAY, "--data", drm, "--set", "machine_masks=off", "--json", _mj], capture_output=True, text=True, timeout=300)
res_off = json.load(open(_mj))
check("replay: the masks are used on every recorded picture (they have the position) and the table says so", rp.returncode == 0 and res_on["total"]["masks"] == "on"
      and res_on["total"]["masked_frames"] == len(_path) and "Toolhead and gantry left out: yes" in rp.stdout, (res_on["total"], rp.stdout[-400:], rp.stderr[-400:]))
check("replay: fewer false alarms with the masks than with machine_masks=off", res_off["total"]["masks"] == "off" and res_on["total"]["false"] < res_off["total"]["false"],
      (res_on["total"]["false"], res_off["total"]["false"]))

print("== 1.16.0: expected zone (phase 4c), masks that do not hide a failure, fast moves")
import print_zone as _pz  # noqa: E402
_g6 = fakes.sliced_markers([0.0, 0.0, -5.0], [350.0, 350.0, 340.0], 0, 0)
_objs = _pz.objects_from_gcode(_g6)
check("objects from the G-code: one per printed object (6 pyramids), the skirt left out", len(_objs) == 6 and all(len(o["polygon"]) >= 3 for o in _objs)
      and max(max(p[0] for p in o["polygon"]) - min(p[0] for p in o["polygon"]) for o in _objs) < 25, [o["polygon"] for o in _objs[:1]])
check("... the same reading the file line by line (a big file is never held in memory)", _pz.objects_from_gcode(iter(_g6.splitlines())) == _objs)
check("objects from Klipper's exclude_object (those with a polygon)", _pz.objects_from_exclude([{"name": "A", "polygon": [[1, 2], [3, 4], [5, 1]]}, {"name": "B"}, "x"]) == [{"name": "A", "polygon": [[1.0, 2.0], [3.0, 4.0], [5.0, 1.0]]}])
_pm = _pz.part_mask(_core.cv2, _core.np, MCAM, [{"name": "p", "polygon": [[155, 155], [195, 155], [195, 195], [155, 195]]}], 5.0, 270, 180)
check("1.123: the part as the camera sees it (to know when the toolhead hides it); nothing before the first layer",
      _core.cv2.countNonZero(_pm) > 50 and _core.cv2.countNonZero(_pz.part_mask(_core.cv2, _core.np, MCAM, [{"name": "p", "polygon": [[155, 155], [195, 155], [195, 195]]}], 0.0, 270, 180)) == 0)
_parts = _pz.outlines(MCAM, [{"name": "p", "polygon": [[155, 155], [195, 155], [195, 195], [155, 195]]}], 5.0, [0, 0], [350, 350])
check("outlines: the watched bed (in pieces) and the expected zone of the object", len(_parts["watched"]) >= 12 and len(_parts["expected"]) == 1, (len(_parts["watched"]), len(_parts["expected"])))
_fast = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [[60.0, 60.0, 5.0], [280.0, 280.0, 5.0]], 540, 360)
_box = _core.np.zeros((360, 540), _core.np.uint8)
for _poly in _mm.polygons(MCAM, SET_SHAPE, [60.0, 60.0, 5.0], (0, 350), [280.0, 280.0, 5.0], parts=("toolhead",))["toolhead"]:
    _core.cv2.fillPoly(_box, [(_core.np.array(_poly) * [540, 360]).astype(_core.np.int32)], 255)
_gantry_only = _mm.mask(_core.cv2, _core.np, MCAM, dict(SET_SHAPE, toolhead=dict(SET_SHAPE["toolhead"], left=0, right=0, front=0, back=0, top=0, below=0)), [[60.0, 60.0, 5.0], [280.0, 280.0, 5.0]], 540, 360)
check("a fast diagonal move (220 mm in X and Y while the picture is taken): the toolhead is covered along its way, not by one big rectangle",
      _core.cv2.countNonZero(_core.cv2.bitwise_and(_fast, _core.cv2.bitwise_not(_gantry_only))) < 0.6 * _core.cv2.countNonZero(_box), (_core.cv2.countNonZero(_fast), _core.cv2.countNonZero(_box)))

# the toolhead passing over a failure must not hide it (a mask in some checks = "not seen", not "unchanged")
_jb = _core.FrameJudge()
_jb.verbose = False
_base = _core.cv2.cvtColor(_tex2, _core.cv2.COLOR_GRAY2BGR)
_hit = []
for _i in range(60):
    _img = _base.copy()
    if _i >= 30:
        _core.cv2.rectangle(_img, (280, 190), (440, 340), (250, 250, 250), -1)   # a failure in the outer band, from check 30
    _ign = _core.np.zeros((360, 540), _core.np.uint8)
    if _i % 2:
        _core.cv2.rectangle(_ign, (110, 70), (240, 190), 255, -1)   # every other check the toolhead covers it
    if _i * 3.0 >= _jb.cooldown_until and _jb.judge(_img, b"", _i * 3.0, _ign)[1]:
        _hit.append(_i)
check("a failure covered by the toolhead every other check is still caught", _hit and 30 < _hit[0] <= 36, _hit)

# the whole bed watched outside the parts: a growing part does not count, plastic next to it does
_PART = [[155, 155], [195, 155], [195, 195], [155, 195]]
_OBJ = [{"name": "p", "polygon": _PART}]


def render_print(pos, height, failure=False):
    img = _core.cv2.cvtColor(_tex2, _core.cv2.COLOR_GRAY2BGR)
    poly = _pz.prism_outline(MCAM, _PART, -pos[2], -pos[2] + height)
    _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], (40, 140, 200))
    if failure:
        uv, _ = _cm.project(MCAM, [[215.0, 165.0, -pos[2]]])
        _core.cv2.circle(img, (int(uv[0][0] * CAM_W), int(uv[0][1] * CAM_H)), 60, (240, 240, 240), -1)
    parts = _mm.polygons(MCAM, REAL_SHAPE, pos, (0, 350))
    for poly, colour in [(p, (90, 60, 30)) for p in parts["gantry"]] + [(p, (25, 25, 25)) for p in parts["toolhead"]]:
        _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], colour)
    return img


_prng = _core.np.random.default_rng(11)
_ppath = []
for _i in range(200):
    _h = 0.3 + _i * 0.05
    _ppath.append((_h, [155 + _prng.random() * 40, 155 + _prng.random() * 40, _h], [155 + _prng.random() * 40, 155 + _prng.random() * 40, _h]))


def run_zone(use_zone, failure_from=None):
    judge = _core.FrameJudge()
    judge.verbose = False
    alarms = []
    for i, (height, before, after) in enumerate(_ppath):
        now = i * 3.0
        if now < judge.cooldown_until:
            continue
        ignore = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [before, after], 540, 360)
        zone = _pz.masks(_core.cv2, _core.np, MCAM, _OBJ, before[2], [0, 0], [350, 350], 540, 360) if use_zone else None
        if judge.judge(render_print(before, height, failure_from is not None and i >= failure_from), b"", now, ignore, zone)[1]:
            alarms.append(i)
    return alarms


check("outer band only (as before): plastic next to the part, in the middle of the picture, is NOT seen", run_zone(False, 100) == [])
check("whole bed outside the part: the part growing for 10 minutes raises no alarm", run_zone(True) == [])
_zf = run_zone(True, 100)
check("... and the plastic next to it is caught within a few checks", _zf and 100 < _zf[0] <= 110, _zf)

# 1.70: the part itself is watched below the layer being printed: a string in front of the part (inside its outline)
_WIDE = [[80.0, 140.0], [270.0, 140.0], [270.0, 190.0], [80.0, 190.0]]   # a long part, growing to 30 mm
_WOBJ = [{"name": "w", "polygon": _WIDE}]
_wrng = _core.np.random.default_rng(5)
_wpath = []
for _i in range(200):
    _h = 0.3 + _i * 0.15
    _wpath.append((_h, [80 + _wrng.random() * 190, 165 + _wrng.random() * 25, _h], [80 + _wrng.random() * 190, 165 + _wrng.random() * 25, _h]))


def render_string(pos, height, string=False):
    img = _core.cv2.cvtColor(_tex2, _core.cv2.COLOR_GRAY2BGR)
    poly = _pz.prism_outline(MCAM, _WIDE, -pos[2], -pos[2] + height)
    _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], (40, 140, 200))
    if string:   # strings across the front face of the part, low down (printed long ago)
        uv, _ = _cm.project(MCAM, [[95.0, 140.0, -pos[2] + 4.0], [150.0, 140.0, -pos[2] + 9.0], [110.0, 140.0, -pos[2] + 13.0], [165.0, 140.0, -pos[2] + 6.0]])
        pts = [(int(u * CAM_W), int(v * CAM_H)) for u, v in uv]
        for p0, p1 in zip(pts, pts[1:]):
            _core.cv2.line(img, p0, p1, (245, 245, 245), 6)
    parts = _mm.polygons(MCAM, REAL_SHAPE, pos, (0, 350))
    for poly, colour in [(p, (90, 60, 30)) for p in parts["gantry"]] + [(p, (25, 25, 25)) for p in parts["toolhead"]]:
        _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], colour)
    return img


def run_inside(inside, string_from=None):
    judge = _core.FrameJudge()
    judge.verbose = False
    judge.inside_parts = inside
    alarms = []
    for i, (height, before, after) in enumerate(_wpath):
        now = i * 3.0
        if now < judge.cooldown_until:
            continue
        ignore = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [before, after], 540, 360)
        zone = _pz.masks(_core.cv2, _core.np, MCAM, _WOBJ, before[2], [0, 0], [350, 350], 540, 360)
        if judge.judge(render_string(before, height, string_from is not None and i >= string_from), b"", now, ignore, zone)[1]:
            alarms.append(i)
    return alarms


_zm3 = _pz.masks(_core.cv2, _core.np, MCAM, _WOBJ, 20.0, [0, 0], [350, 350], 540, 360)
check("1.70: the zone has a third picture, the part already printed (inside the expected zone, without the slice being printed)",
      len(_zm3) == 3 and _zm3[2].any() and not _core.cv2.countNonZero(_core.cv2.bitwise_and(_zm3[2], _core.cv2.bitwise_not(_zm3[1]))), len(_zm3))
check("1.70: ... empty in the first millimetres (nothing settled yet)", not _pz.masks(_core.cv2, _core.np, MCAM, _WOBJ, 1.0, [0, 0], [350, 350], 540, 360)[2].any())
check("1.70: the part growing for 10 minutes still raises no alarm with the part watched", run_inside(True) == [])
_si = run_inside(True, 140)
check("1.70: a string in front of the part, inside its outline, is caught within a few checks", _si and 140 < _si[0] <= 150, _si)
check("1.70: ... and was missed before (the part not watched)", run_inside(False, 140) == [])
check("1.70: the setting 'Watch the parts too' (on by default)", any(c["key"] == "inside_parts" and c["default"] is True for c in mk.CONFIG_SPEC))


# the backend: where the objects come from, the zone of the live monitor, the overlay, the recording
det = mk.detector
det.expected_zone = True
det._update_zone("a.gcode", {"objects": [{"name": "P", "polygon": _PART}]})
check("live: the objects from exclude_object", det.zone["source"] == "exclude_object" and det.zone["objects"][0]["name"] == "P")
fake.state.setdefault("gcodes", {})["six parts.gcode"] = _g6
det._update_zone("six parts.gcode", {"objects": []})
wait_for(lambda: det.zone.get("file") == "six parts.gcode" and det.zone_reading is None, 20)
check("live: without exclude_object the G-code of the print is read in the background (6 objects)", det.zone.get("source") == "gcode" and len(det.zone["objects"]) == 6, {k: det.zone.get(k) for k in ("file", "source", "why")})
det.meta = {"live": [175.0, 175.0, 5.0], "live2": [176.0, 175.0, 5.0], "pos": [175.0, 175.0, 5.0]}
_zm = det._zone_masks()
check("live: the zone of a check (watched and expected pictures, 540x360)", _zm is not None and _zm[0].shape == (360, 540) and _zm[0].any() and _zm[1].any() and det.meta["zone"] is True and det.stats["zone"] == "gcode")
det.expected_zone = False
check("switched off: no zone (the outer band, as before)", det._zone_masks() is None)
det.expected_zone = True
ov = ck.get("/api/camera/overlay").get_json()
check("overlay: the expected zone of the print running now (6 objects, from the G-code)", ov["zone"] and ov["zone"]["source"] == "gcode" and ov["zone"]["objects"] == 6 and len(ov["zone"]["expected"]) == 6, ov.get("zone"))
check("the setting 'Watch the whole bed, except where the parts are' (on by default)", any(c["key"] == "expected_zone" and c["default"] is True for c in mk.CONFIG_SPEC))
det.zone = {}

# the replay with the zone: a recording that kept its objects and positions
drz = tmp()
os.makedirs(drz, exist_ok=True)
shutil.copy(os.path.join(dmk, "camera.json"), os.path.join(drz, "camera.json"))
json.dump(dict(SET_SHAPE, limits=[[0.0, 0.0], [350.0, 350.0]]), open(os.path.join(drz, "machine_shape.json"), "w"))
recz = _rec.Recorder(os.path.join(drz, "recordings"), _core.cv2, "1.16.0")
recz.configure(True, 500)
recz.observe("printing", "part.gcode", 7000.0, {})
recz.note_zone({"source": "gcode", "objects": _OBJ})
for i, (height, before, after) in enumerate(_ppath):
    recz.add_frame(render_print(before, height, i >= 100), 7000.0 + i * 3.0, {"live": [round(v, 2) for v in before], "live2": [round(v, 2) for v in after], "score": None, "trig": False})
recz.observe("complete", "", 7000.0 + 3 * len(_ppath))
recz.set_label(recz.ids()[0], "failed", 7300.0)
_zj = os.path.join(tmp(), "zz.json")
rpz = _sub2.run([sys.executable, REPLAY, "--data", drz, "--json", _zj], capture_output=True, text=True, timeout=300)
resz = json.load(open(_zj))
_sub2.run([sys.executable, REPLAY, "--data", drz, "--set", "expected_zone=off", "--json", _zj], capture_output=True, text=True, timeout=300)
resz_off = json.load(open(_zj))
check("replay: with the recorded objects the failure next to the part is caught, without false alarms before it", rpz.returncode == 0 and resz["sessions"][0]["seen"] is True
      and resz["sessions"][0]["false"] == 0 and resz["total"]["zoned_frames"] >= 150 and "Whole bed watched outside the parts: yes" in rpz.stdout, (resz["sessions"][0], rpz.stdout[-300:], rpz.stderr[-500:]))
check("replay --set expected_zone=off: the same failure is missed (outer band only)", resz_off["total"]["zone"] == "off" and resz_off["sessions"][0]["seen"] is False, resz_off["sessions"][0])

print("== 1.17.0: any user, any folders (phase 5a)")
import printer_paths as _pp  # noqa: E402
_proot = tmp()
for _d in ("cfg", "lg"):
    os.makedirs(os.path.join(_proot, _d), exist_ok=True)
open(os.path.join(_proot, "lg", "klippy.log"), "w").write("Klipper state: Ready\n")
open(os.path.join(_proot, "cfg", "macros.cfg"), "w").write("[gcode_macro MY_PARK]\ngcode:\n  G28\n")
_pp.forget()
fake.state["roots"] = {"config": os.path.join(_proot, "cfg"), "logs": os.path.join(_proot, "lg"), "gcodes": os.path.join(_proot, "gc")}
_pb = load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": False}})
_pbc = _pb.app.test_client()
check("the folders come from Moonraker (its file roots), whatever the user", _pb._config_dir() == os.path.join(_proot, "cfg") and _pb._logs_dir() == os.path.join(_proot, "lg")
      and _pp.shaketune_dirs(_pb.MOONRAKER_URL, _pb.requests)[0] == os.path.join(_proot, "cfg", "shaketune"), (_pb._config_dir(), _pb._logs_dir()))
_mj = _pbc.get("/api/macros/list").get_json()
check("the macros of the files of that folder are listed (review 1.116)", _mj["ok"] and [m["name"] for m in _mj["macros"]] == ["MY_PARK"]
      and _mj["macros"][0]["file"] == "macros.cfg" and _mj["macros"][0]["source"] == "filesystem", _mj)
_lj = _pbc.get("/api/logs/list").get_json()
check("the logs page lists the logs of that folder", _lj.get("dir") == os.path.join(_proot, "lg") and [f["name"] for f in _lj["files"]] == ["klippy.log"], _lj)
_codes = {n: _pbc.get("/api/logs/download", query_string={"file": n}).status_code
          for n in ("klippy.log", "../cfg/macros.cfg", "..\\cfg\\macros.cfg", os.path.join(_proot, "cfg", "macros.cfg"), "..", "")}
check("1.132.1: a log downloads; a path out of the logs folder (the config, the AI keys next to it) never does",
      _codes == {"klippy.log": 200, "../cfg/macros.cfg": 400, "..\\cfg\\macros.cfg": 400, os.path.join(_proot, "cfg", "macros.cfg"): 400, "..": 400, "": 400}, _codes)
_pp.forget()
fake.state["roots"] = None
_home = tmp()
os.makedirs(os.path.join(_home, "klipper_config"))
_old_home = os.environ.get("HOME")
os.environ["HOME"] = _home
check("Moonraker not answering: the usual places in the user's home (also the old ~/klipper_config)", _pp.config_dir() == os.path.join(_home, "klipper_config")
      and _pp.logs_dir() == os.path.join(_home, "printer_data", "logs"))
_pdb = os.path.join(tmp(), "pd-b")
os.makedirs(os.path.join(_pdb, "config"))
os.makedirs(os.path.join(_home, "printer_data", "config"))
check("1.175.0: Moonraker not answering: a second printer's KlippEye takes the config and logs next to its own data folder, never the first printer's",
      _pp.config_dir(data_dir=os.path.join(_pdb, "klippeye")) == os.path.join(_pdb, "config") and _pp.logs_dir(data_dir=os.path.join(_pdb, "klippeye")) == os.path.join(_pdb, "logs")
      and _pp.config_dir(data_dir=os.path.join(_home, "printer_data", "klippeye")) == os.path.join(_home, "printer_data", "config"), _pp.config_dir(data_dir=os.path.join(_pdb, "klippeye")))
if _old_home is not None:
    os.environ["HOME"] = _old_home
_pp.forget()

print("== 1.18.0: printer functions (phase 5b): KlippEye's own macros")
_cfgdir = tmp()
os.makedirs(_cfgdir, exist_ok=True)
_PRINTER_CFG = "[include macros.cfg]\n[printer]\nkinematics: corexy\n\n#*# <---------------------- SAVE_CONFIG ---------------------->\n#*# DO NOT EDIT THIS BLOCK OR BELOW.\n#*#\n#*# [probe]\n#*# z_offset = 1.2\n"
open(os.path.join(_cfgdir, "printer.cfg"), "w").write(_PRINTER_CFG)
_pp.forget()
fake.state["roots"] = {"config": _cfgdir, "logs": _cfgdir}
fake.state["commands"] = ["G28", "M600", "PARK", "FILAMENT_CHANGE_STATE1"]
_dm = tmp()
_mb = load_brain(NEW_BRAIN, _dm, fake, brain_json={"values": {"enabled": False}})
_mc = _mb.app.test_client()
j = _mc.get("/api/printer-macros").get_json()
check("nothing made yet: no macros, not included", j["ok"] and j["macros"] == {} and j["wraps"] == [] and j["included"] is False and j["file"] == os.path.join(_cfgdir, "klippeye_macros.cfg"), j)
t = _mc.get("/api/printer-macros/template?kind=park").get_json()
check("template: KLIPPEYE_PARK, homes if needed, uses Klipper's travel (no fixed size)", t["name"] == "KLIPPEYE_PARK" and "axis_maximum" in t["text"] and "G28" in t["text"] and "[gcode_macro KLIPPEYE_PARK]" in t["text"])
check("template: unknown function -> 400", _mc.get("/api/printer-macros/template?kind=coffee").status_code == 400)
r = _mc.post("/api/printer-macros/macro", json={"name": "KLIPPEYE_PARK", "text": t["text"]})
cfg_now = open(os.path.join(_cfgdir, "printer.cfg")).read()
check("create: klippeye_macros.cfg written, [include] added BEFORE the SAVE_CONFIG block, the rest untouched", r.status_code == 200 and r.get_json()["restart_needed"] and r.get_json()["include_added"]
      and "[gcode_macro KLIPPEYE_PARK]" in open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read()
      and cfg_now.index("[include klippeye_macros.cfg]") < cfg_now.index("#*# <----") and cfg_now.startswith("[include macros.cfg]\n[printer]\nkinematics: corexy\n")
      and cfg_now.endswith(_PRINTER_CFG[_PRINTER_CFG.index("#*# <----"):]), cfg_now)
check("... a backup of printer.cfg in the data folder", any(n.startswith("printer.cfg.") for n in os.listdir(os.path.join(_dm, "backups"))))
_mc.post("/api/printer-macros/macro", json={"name": "KLIPPEYE_PARK", "text": t["text"].replace("variable_lift: 10", "variable_lift: 20")})
check("saved again: the include is not added twice", open(os.path.join(_cfgdir, "printer.cfg")).read().count("[include klippeye_macros.cfg]") == 1
      and "variable_lift: 20" in open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read())
_mc.set_cookie("klippeye_lang", "it")
r = _mc.post("/api/printer-macros/macro", json={"name": "PARK", "text": "[gcode_macro PARK]\ngcode:\n  G28\n"})
check("a name that already exists in the printer is refused (it would silently replace the person's macro), in Italian", r.status_code == 400 and "esiste già" in r.get_json()["error"], r.get_json())
r = _mc.post("/api/printer-macros/macro", json={"name": "X1", "text": "[printer]\nmax_velocity: 9999\n[gcode_macro X1]\ngcode:\n"})
check("only [gcode_macro] sections can be saved (not [printer], not [include])", r.status_code == 400 and "gcode_macro" in r.get_json()["error"], r.get_json())
r = _mc.post("/api/printer-macros/wraps", json={"names": ["M600", "NOT_THERE"]})
check("an announcer for a macro the printer does not have is refused (Klipper would not start)", r.status_code == 400 and "NOT_THERE" in r.get_json()["error"] and "Klipper non partirebbe" in r.get_json()["error"], r.get_json())
_mc.delete_cookie("klippeye_lang")
r = _mc.post("/api/printer-macros/wraps", json={"names": ["m600", "FILAMENT_CHANGE_STATE1"]})
_file = open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read()
check("announcers: a wrapper per macro, with rename_existing, the KlippEye line, then the original with its parameters", r.status_code == 200 and r.get_json()["wraps"] == ["M600", "FILAMENT_CHANGE_STATE1"]
      and "[gcode_macro M600]\nrename_existing: KLIPPEYE_ORIGINAL_M600" in _file and 'RESPOND MSG="KlippEye: filament change (M600)"' in _file and "KLIPPEYE_ORIGINAL_M600 {rawparams}" in _file, _file[-500:])
fake.state["commands"] = "down"
r = _mc.post("/api/printer-macros/wraps", json={"names": ["M600", "PARK"]})
check("Klipper not answering: announcers are not added (they could not be checked)", r.status_code == 400 and "Klipper" in r.get_json()["error"])
fake.state["commands"] = ["G28", "M600"]
check("after a restart of the backend the macros are still known", load_brain(NEW_BRAIN, _dm, fake, brain_json={"values": {"enabled": False}}).printer_macros_store.summary()["wraps"] == ["M600", "FILAMENT_CHANGE_STATE1"])
# 1.143.0: a macro of the person's own cannot be wrapped (Klipper merges two sections of one name and refuses to start)
open(os.path.join(_cfgdir, "macros.cfg"), "w").write("[gcode_macro M600]\ngcode:\n  PAUSE\n")
_mc.set_cookie("klippeye_lang", "it")
r = _mc.post("/api/printer-macros/wraps", json={"names": ["M600", "FILAMENT_CHANGE_STATE1"]})
check("1.143.0: a macro of the person's own (M600 in macros.cfg) is refused as an announcer, in Italian", r.status_code == 400 and "M600" in r.get_json()["error"] and "RESPOND" in r.get_json()["error"], r.get_json())
_mc.delete_cookie("klippeye_lang")
fake.state["commands"] = "down"
r = _mc.post("/api/printer-macros/wraps", json={"names": ["FILAMENT_CHANGE_STATE1"]})
_file = open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read()
check("1.143.0: taking an announcer away works even when Klipper does not start, and heals a file that stopped it", r.status_code == 200 and "[gcode_macro M600]" not in _file and "[gcode_macro FILAMENT_CHANGE_STATE1]" in _file, (r.get_json(), _file[-300:]))
fake.state["commands"] = ["G28", "M600"]
os.remove(os.path.join(_cfgdir, "macros.cfg"))
_mc.post("/api/printer-macros/wraps", json={"names": ["m600", "FILAMENT_CHANGE_STATE1"]})
r = _mc.post("/api/printer-macros/wraps", json={"names": []})
check("announcers removed: the wrappers leave the file, the created macro stays", "rename_existing" not in open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read() and "KLIPPEYE_PARK" in open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read())
_lk = tmp()
os.makedirs(os.path.join(_lk, "repo"))
os.makedirs(os.path.join(_lk, "config"))
open(os.path.join(_lk, "repo", "printer.cfg"), "w").write("[printer]\nkinematics: corexy\n")
os.symlink(os.path.join(_lk, "repo", "printer.cfg"), os.path.join(_lk, "config", "printer.cfg"))
_mb.printer_macros.PrinterMacros(tmp(), lambda: os.path.join(_lk, "config"), lambda: []).set_macro("KLIPPEYE_PARK", t["text"])
check("1.143.0: printer.cfg kept as a link into a config repository stays a link and the repository's file gets the include",
      os.path.islink(os.path.join(_lk, "config", "printer.cfg")) and "klippeye_macros" in open(os.path.join(_lk, "repo", "printer.cfg")).read())
_pp.forget()
fake.state["roots"] = None
fake.state["commands"] = None

print("== 1.19.0: AI monitor reorganised")
_ro = os.path.join(tmp(), "recordings")
_r1 = _rec.Recorder(_ro, _core.cv2, "1.19.0")
_r1.configure(True, 500)
_r1.observe("printing", "cut.gcode", 9000.0, {})
for _i in range(3):
    _r1.add_frame(fakes.frame(EDGE), 9000.0 + _i * 3, {"score": None, "trig": False})
_sid = _r1.session["id"]
# the power goes: no close. At the next start the recording is closed at its last picture
_r2 = _rec.Recorder(_ro, _core.cv2, "1.19.0")
_s = _r2.load(_sid)
check("a recording left open by a power cut is closed at the next start (no more 'recording' for ever)", _s["ended"] == 9006.0 and _s["end_state"].startswith("interrupted") and _s["frames"] == 3, _s)
_spec = {c["key"]: c for c in load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": False}}).CONFIG_SPEC}["ai_min_confidence"]
check("one confidence threshold, 30..95 (100 let no failure through)", _spec["min"] == 30 and _spec["max"] == 95 and _spec["default"] == 70)
_dk = tmp()
_bk = load_brain(NEW_BRAIN, _dk, fake, brain_json={"values": {"enabled": False}})
_ck = _bk.app.test_client()
_ck.post("/api/ai/config", json={"api_key": "gsk_" + "x" * 40, "provider": "groq"})
_was = _ck.get("/api/ai/config").get_json()["configured"]
r = _ck.post("/api/ai/config", json={"delete": True})
check("the AI key can be deleted from the dashboard", _was is True and r.status_code == 200 and _ck.get("/api/ai/config").get_json()["configured"] is False)

print("== 1.20.0: notifications without Firebase (ntfy)")
import threading as _th
from http.server import BaseHTTPRequestHandler as _BH, ThreadingHTTPServer as _TS
_ntfy_got = []
class _Ntfy(_BH):
    def log_message(self, *a): pass
    def do_POST(self):
        _ntfy_got.append(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()))
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"id":"1"}')
_ns = _TS(("127.0.0.1", 0), _Ntfy); _th.Thread(target=_ns.serve_forever, daemon=True).start()
_dn = tmp()
_bn = load_brain(NEW_BRAIN, _dn, fake, brain_json={"values": {"enabled": False}})
_cn = _bn.app.test_client()
j = _cn.get("/api/notifications/channels").get_json()
check("no notifier.json yet: ntfy off, Firebase off, the command that installs the service", j["ok"] and j["ntfy"]["enabled"] is False and j["ntfy"]["topic"] == "" and j["firebase"]["on"] is False and j["install_command"].endswith("scripts/install.sh"), j)
r = _cn.post("/api/notifications/ntfy", json={"enabled": True, "click": "http://192.168.1.50:8085/"})
j = r.get_json()
_topic = j["ntfy"]["topic"]
check("ntfy turned on: a private random topic, on ntfy.sh, and the link that subscribes the ntfy app", r.status_code == 200 and j["ntfy"]["enabled"] and _topic.startswith("klippeye-") and len(_topic) == 25
      and j["ntfy"]["server"] == "https://ntfy.sh" and j["ntfy"]["link"] == "ntfy://ntfy.sh/%s?display=KlippEye" % _topic, j)
_file = json.load(open(os.path.join(_dn, "notifier.json")))
check("... written into notifier.json for the service, readable only by its user", _file["ntfy"]["topic"] == _topic and _file["ntfy"]["enabled"] is True and _file["ntfy"]["click"] == "http://192.168.1.50:8085/" and (os.stat(os.path.join(_dn, "notifier.json")).st_mode & 0o077) == 0, _file)
check("two installations never get the same topic", _cn.post("/api/notifications/ntfy", json={"new_topic": True}).get_json()["ntfy"]["topic"] not in (_topic, ""))
json.dump(dict(json.load(open(os.path.join(_dn, "notifier.json"))), topic="my-firebase-topic", title="Voron"), open(os.path.join(_dn, "notifier.json"), "w"))
r = _cn.post("/api/notifications/ntfy", json={"enabled": False})
_file = json.load(open(os.path.join(_dn, "notifier.json")))
check("turned off: the topic stays (the phone does not need pairing again), the other entries of the file are kept", _file["ntfy"]["enabled"] is False and _file["ntfy"]["topic"] and _file["topic"] == "my-firebase-topic" and _file["title"] == "Voron" and r.get_json()["firebase"]["topic_set"] is True and r.get_json()["firebase"]["on"] is False, _file)
_cn.set_cookie("klippeye_lang", "it")
r = _cn.post("/api/notifications/ntfy", json={"server": "ftp://x"})
check("a server address that is not http(s) is refused, in Italian", r.status_code == 400 and "http://" in r.get_json()["error"] and r.get_json()["error"] != "the server address must start with http:// or https://", r.get_json())
_cn.delete_cookie("klippeye_lang")
r = _cn.post("/api/notifications/ntfy", json={"enabled": True, "server": "http://127.0.0.1:%d/" % _ns.server_address[1], "token": "tk_abc"})
j = r.get_json()
check("a server of your own (http): the link asks the app for http, the token is never sent back", j["ntfy"]["server"] == "http://127.0.0.1:%d" % _ns.server_address[1] and j["ntfy"]["link"].endswith("&secure=false") and j["ntfy"]["has_token"] is True and "tk_abc" not in json.dumps(j), j)
r = _cn.post("/api/notifications/test")
j = r.get_json()
check("test notification: sent by the notification service's own code through ntfy (Firebase without its key: not tried)", r.status_code == 200 and [(x["channel"], x["ok"]) for x in j["results"]] == [("ntfy", True)] and _ntfy_got and _ntfy_got[-1]["topic"] == json.load(open(os.path.join(_dn, "notifier.json")))["ntfy"]["topic"], (j, _ntfy_got))
open(os.path.join(_dn, "notifier.json"), "w").write("{broken")
r = _cn.post("/api/notifications/ntfy", json={"enabled": True})
check("a damaged notifier.json is not overwritten: the dashboard says so", r.status_code == 400 and "damaged" in r.get_json()["error"] and open(os.path.join(_dn, "notifier.json")).read() == "{broken", r.get_json())
_ns.shutdown()

print("== 1.21.0: the KlippEye app receives by itself (phase 5d)")
_da = tmp()
_ba = load_brain(NEW_BRAIN, _da, fake, brain_json={"values": {"enabled": False}})
_ca = _ba.app.test_client()
j = _ca.get("/api/notifications/app").get_json()
check("app: nothing set up -> no ntfy, no Firebase topic", j["ok"] and j["ntfy"] is None and j["firebaseTopic"] == "", j)
_ca.post("/api/notifications/ntfy", json={"enabled": True, "server": "https://ntfy.example.org", "token": "tk_x"})
j = _ca.get("/api/notifications/app").get_json()
check("app: ntfy on -> server, topic and token (the app listens by itself)", j["ntfy"]["server"] == "https://ntfy.example.org" and j["ntfy"]["topic"].startswith("klippeye-") and j["ntfy"]["token"] == "tk_x" and j["firebaseTopic"] == "", j)
_cfg = json.load(open(os.path.join(_da, "notifier.json")))
json.dump(dict(_cfg, topic="vzbot-pp3zt27qxb49fw3fsbvv"), open(os.path.join(_da, "notifier.json"), "w"))
j = _ca.get("/api/notifications/app").get_json()
check("app: a Firebase topic without the Firebase key on this Raspberry is never given (Firebase is the maintainer's only)", j["firebaseTopic"] == "", j)
open(os.path.join(_da, "service-account.json"), "w").write("{}")
j = _ca.get("/api/notifications/app").get_json()
_saved = json.load(open(os.path.join(_da, "notifier.json")))
check("app: with the key, the old PUBLIC topic is replaced by a secret one, saved for the notification service", j["firebaseTopic"].startswith("klippeye-fb-") and len(j["firebaseTopic"]) == 28 and _saved["topic"] == j["firebaseTopic"] and _saved["ntfy"]["token"] == "tk_x", (j, _saved))
check("... and stays the same the next time", _ca.get("/api/notifications/app").get_json()["firebaseTopic"] == j["firebaseTopic"])

print("== 1.171.0: Telegram, Discord, e-mail, Pushover, Gotify")
_svc_got = []
class _Svc(_BH):
    def log_message(self, *a): pass
    def do_POST(self):
        _svc_got.append((self.path, self.headers.get("X-Gotify-Key"), self.rfile.read(int(self.headers.get("Content-Length") or 0))))
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"id":1}')
_ss = _TS(("127.0.0.1", 0), _Svc); _th.Thread(target=_ss.serve_forever, daemon=True).start()
_sb = "http://127.0.0.1:%d" % _ss.server_address[1]
_ds = tmp()
_cs9 = load_brain(NEW_BRAIN, _ds, fake, brain_json={"values": {"enabled": False}}).app.test_client()
j = _cs9.get("/api/notifications/channels").get_json()
check("1.171.0: no notifier.json: every other service off, nothing filled in", all(j["services"][n]["on"] is False for n in ("telegram", "discord", "email", "pushover", "gotify")) and j["services"]["telegram"]["token"] == "", j.get("services"))
r = _cs9.post("/api/notifications/service/telegram", json={"token": "123456:ABC-def_ghi", "chat_id": "-100200"})
j = r.get_json()
check("... Telegram saved: on, the chat shown, the bot token only as «set»", r.status_code == 200 and j["services"]["telegram"] == {"token": "set", "chat_id": "-100200", "on": True} and "ABC-def" not in r.get_data(as_text=True), j)
r = _cs9.get("/api/notifications/channels")
check("... a GET never gives the token back", r.get_json()["services"]["telegram"]["token"] == "set" and "ABC-def" not in r.get_data(as_text=True))
_file = json.load(open(os.path.join(_ds, "notifier.json")))
check("... written into notifier.json for the service, readable only by its user", _file["telegram"] == {"token": "123456:ABC-def_ghi", "chat_id": "-100200"} and (os.stat(os.path.join(_ds, "notifier.json")).st_mode & 0o077) == 0, _file)
_cs9.post("/api/notifications/service/telegram", json={"token": "set", "chat_id": "-100300"})
check("... saving the form again with «set» keeps the token", json.load(open(os.path.join(_ds, "notifier.json")))["telegram"] == {"token": "123456:ABC-def_ghi", "chat_id": "-100300"})
r = _cs9.post("/api/notifications/service/telegram", json={"chat_id": "not a chat"})
check("... a chat id that is not one is refused, the file stays", r.status_code == 400 and "chat_id" in r.get_json()["error"] and json.load(open(os.path.join(_ds, "notifier.json")))["telegram"]["chat_id"] == "-100300", r.get_json())
r = _cs9.post("/api/notifications/service/email", json={"host": "smtp.example.org", "port": "70000", "to": "me@example.org"})
check("... an e-mail port out of range is refused", r.status_code == 400 and "port" in r.get_json()["error"], r.get_json())
r = _cs9.post("/api/notifications/service/email", json={"host": "smtp.example.org", "port": "587", "tls": "starttls", "user": "me@example.org", "password": "p4ss word", "to": "me@example.org, you@example.org"})
check("... e-mail saved, the password only as «set»", r.status_code == 200 and r.get_json()["services"]["email"]["password"] == "set" and r.get_json()["services"]["email"]["on"] and "p4ss" not in r.get_data(as_text=True), r.get_json())
check("... an unknown service: 400 (404 means a backend older than the dashboard)", _cs9.post("/api/notifications/service/fax", json={}).status_code == 400)
_bad = [_cs9.post("/api/notifications/service/discord", json={"webhook": w}).status_code for w in ("https://discord.com/api/webhooks/1/a\x01b", "https://discord.com:abc/x", "https://discord.com/a b")]
check("1.171.0 review: a webhook with a control character, a port that is not a number or a space is refused at save", _bad == [400, 400, 400] and "discord" not in json.load(open(os.path.join(_ds, "notifier.json"))), _bad)
_cs9.post("/api/notifications/service/gotify", json={"server": _sb + "/gotify", "app_token": "gtoken"})
_cs9.post("/api/notifications/service/discord", json={"webhook": _sb + "/discord/1/abc"})
r = _cs9.post("/api/notifications/test", json={"channel": "gotify"})
check("... «Send a test» of one service: only Gotify, through the service's own code", r.status_code == 200 and [(x["channel"], x["ok"]) for x in r.get_json()["results"]] == [("gotify", True)] and [p[:2] for p in _svc_got] == [("/gotify/message", "gtoken")], (r.get_json(), _svc_got))
r = _cs9.post("/api/notifications/test", json={"channel": "discord"})
check("... and only Discord", [(x["channel"], x["ok"]) for x in r.get_json()["results"]] == [("discord", True)] and _svc_got[-1][0] == "/discord/1/abc", (r.get_json(), _svc_got))
r = _cs9.post("/api/notifications/service/telegram", json={"remove": True})
check("... a service removed: off, its settings gone from the file", r.get_json()["services"]["telegram"]["on"] is False and "telegram" not in json.load(open(os.path.join(_ds, "notifier.json"))))
_b9 = load_brain(NEW_BRAIN, _ds, fake, brain_json={"values": {"enabled": False}})
_a9 = _b9.app.test_client(); _a9.post("/api/auth/password", json={"new": "segreta123"}); _a9.post("/api/auth/guest", json={"current": "segreta123", "new": "guarda1234"})
_g9 = _b9.app.test_client(); _g9.post("/api/auth/login", json={"password": "guarda1234"})
check("... a guest may not read nor change them (403)", _g9.get("/api/version").status_code == 200 and _g9.get("/api/notifications/channels").status_code == 403 and _g9.post("/api/notifications/service/gotify", json={"app_token": "x"}).status_code == 403
      and _g9.post("/api/notifications/test", json={"channel": "gotify"}).status_code == 403)
_ss.shutdown()

print("== 1.23.0: snapshot address, dependencies")
import camera_snapshot as _cs  # noqa: E402
_auto = [("webrtc", "/webcam/webrtc", "/webcam/?action=snapshot"), ("webrtc", "/webcam2/webrtc", "/webcam2/?action=snapshot"),
         ("mjpeg", "/webcam/?action=stream", "/webcam/?action=snapshot"), ("mjpeg", "http://10.0.0.9:8080/?action=stream", "http://10.0.0.9:8080/?action=snapshot"),
         ("mjpeg", "/webcam/stream", "/webcam/?action=snapshot"), ("adaptive", "/webcam/?action=snapshot", "/webcam/?action=snapshot"),
         ("adaptive", "/cam/shot.jpg", "/cam/shot.jpg"), ("iframe", "/webcam/webrtc", "/webcam/?action=snapshot"), ("iframe", "http://x.lan/page.html", "/webcam/?action=snapshot"),
         ("webrtc", "", "/webcam/?action=snapshot"), ("webrtc", "javascript:alert(1)", "/webcam/?action=snapshot")]
_bad = [(m, a, e, _cs.automatic(m, a)) for m, a, e in _auto if _cs.automatic(m, a) != e]
check("automatic snapshot address for %d camera addresses (the dashboard's defaultSnapshot has the same rules)" % len(_auto), not _bad, _bad)
check("the chosen one wins; nonsense is the automatic one; nothing saved: the crowsnest default",
      _cs.chosen({"camera": {"method": "webrtc", "urls": {"webrtc": "/webcam2/webrtc"}, "snapshot": "/snap/now.jpg"}}) == "/snap/now.jpg"
      and _cs.chosen({"camera": {"method": "webrtc", "urls": {"webrtc": "/webcam2/webrtc"}, "snapshot": "ftp://x"}}) == "/webcam2/?action=snapshot"
      and _cs.chosen({}) == "/webcam/?action=snapshot" and _cs.chosen(None) == "/webcam/?action=snapshot")
check("a path is asked to the Raspberry's own nginx, a full address as it is", _cs.absolute("/webcam/?action=snapshot") == "http://127.0.0.1/webcam/?action=snapshot" and _cs.absolute("http://10.0.0.9:8080/snap") == "http://10.0.0.9:8080/snap")
_ds = tmp()
_bs = load_brain(NEW_BRAIN, _ds, fake, brain_json={"values": {"enabled": False}})
_csc = _bs.app.test_client()
r = _csc.get("/api/camera/snapshot")
check("«Try»: the photo exactly as the Raspberry gets it, from the default crowsnest address", r.status_code == 200 and r.mimetype == "image/jpeg" and len(r.data) > 1000 and r.headers["X-Snapshot-Url"].endswith("/webcam/?action=snapshot"), (r.status_code, r.headers.get("X-Snapshot-Url")))
r = _csc.get("/api/camera/snapshot?url=" + urllib.parse.quote("/webcam/nothing-here"))
check("... an address that gives no photo: why, in plain words", r.status_code == 502 and "did not send a photo" in r.get_json()["error"] and "404" in r.get_json()["error"], r.get_json())
check("... an address that is not one is refused", _csc.get("/api/camera/snapshot?url=javascript:x").status_code == 400)
check("the monitor takes its photos from the chosen address", _bs.snapshot_url().endswith("/webcam/?action=snapshot") and _bs.snapshot_url().startswith(fake.url))
_calls = []
def _old_flask(path, **options):
    _calls.append(sorted(options))
    if "download_name" in options or "max_age" in options:
        raise TypeError("send_file() got an unexpected keyword argument 'download_name'")
    return "sent"
_real = _bs._flask_send_file
_bs._flask_send_file = _old_flask
_res = _bs.send_file("/x", as_attachment=True, download_name="a.apk", max_age=0)
_bs._flask_send_file = _real
check("Flask 1.x (Debian 11): downloads still work (attachment_filename / cache_timeout)", _res == "sent" and _calls[-1] == ["as_attachment", "attachment_filename", "cache_timeout"], _calls)
_probe = subprocess.run([sys.executable, "-c", """
import builtins, importlib.util, os, sys
real = builtins.__import__
def hide(name, *a, **k):
    if name.split('.')[0] in ('numpy', 'cv2'): raise ImportError(name)
    return real(name, *a, **k)
builtins.__import__ = hide
spec = importlib.util.spec_from_file_location('kb', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
c = m.app.test_client()
print('RESULT', c.get('/api/version').status_code, c.get('/api/camera/calibration').get_json().get('has_numpy'), c.get('/api/camera/overlay').status_code, flush=True)
os._exit(0)
""", NEW_BRAIN], capture_output=True, text=True, timeout=90, env=dict(os.environ, KLIPPEYE_DATA=tmp()))
check("without numpy and OpenCV the backend starts (1.23.0); the calibration says what to install", "RESULT 200 False 409" in _probe.stdout, (_probe.stdout[-300:], _probe.stderr[-300:]))

print("== 1.25.0: the alarm of this print, and the person's answer")
_da = tmp()
_ba = load_brain(NEW_BRAIN, _da, fake, brain_json={"values": {"enabled": False}})
_ca = _ba.app.test_client()
_img = os.path.join(_da, "alarm.jpg"); open(_img, "wb").write(fakes.jpeg(fakes.frame()))
_ev = _ba.record_alert({"outcome": "analysed", "action": "PAUSE", "summary": "spaghetti"}, _img)
check("record_alert gives back the alarm it wrote (its id and its picture)", _ev and _ev.get("id") and _ev.get("image", "").endswith("-now.jpg"), _ev)
_ba.detector.last_analysis = {"timestamp": "t", "analysis": {"action": "PAUSE", "summary": "spaghetti"}, "alert_id": _ev["id"], "image": _ev["image"]}
j = _ca.get("/api/print/last_analysis").get_json()
check("the dashboard gets the alarm's id and picture, no answer yet", j["has_analysis"] and j["alert_id"] == _ev["id"] and j["image"] == _ev["image"] and j["answer"] is None, j)
check("an answer that is not one is refused", _ca.post("/api/print/last_analysis/answer", json={"answer": "maybe"}).status_code == 400)
r = _ca.post("/api/print/last_analysis/answer", json={"answer": "false"})
_hist = _ca.get("/api/print/alerts/history").get_json()["alerts"]
check("«False alarm» from the print card: kept with the alarm, and the alarm is labelled false (what «Measure now» uses)", r.status_code == 200 and _ca.get("/api/print/last_analysis").get_json()["answer"] == "false" and _hist[0]["id"] == _ev["id"] and _hist[0].get("label") == "false", _hist[:1])
_ca.post("/api/print/last_analysis/answer", json={"answer": "ignore"})
check("«Ignore»: answered, the label stays the person's last real verdict", _ca.get("/api/print/last_analysis").get_json()["answer"] == "ignore" and _ca.get("/api/print/alerts/history").get_json()["alerts"][0].get("label") == "false")
_ba.detector.in_print = True
_ba.detector._follow_print("printing")
check("the same print goes on: the alarm stays", _ba.detector.last_analysis is not None)
_ba.detector._follow_print("complete")
check("the print ends: the alarm is closed (has_analysis false), it stays in the history", _ca.get("/api/print/last_analysis").get_json()["has_analysis"] is False and _ca.get("/api/print/alerts/history").get_json()["alerts"][0]["id"] == _ev["id"])
_ba.detector.last_analysis = {"analysis": {"action": "PAUSE"}}
_ba.detector._follow_print("printing")
check("a new print starts: an alarm left over is closed too", _ba.detector.last_analysis is None and _ba.detector.in_print is True)
check("no alarm: answering says so", _ca.post("/api/print/last_analysis/answer", json={"answer": "false"}).status_code == 409)

print("== 1.61: more printers (this printer for another dashboard; another printer through this service)")
j = _ca.get("/api/printers/self").get_json()
check("/api/printers/self: state, file, progress, temperatures, the release", j["ok"] and j["state"] in ("printing", "complete", "standby") and j["filename"] and 0 <= j["progress"] <= 1 and j["extruder"] and j["release"] == _ba.RELEASE, j)
check("peek: not an address -> says so", _ca.get("/api/printers/peek?host=a%20b").get_json() == {"ok": False, "error": "address"})
r = _ca.get("/api/printers/peek?host=8.8.8.8")
check("peek: an address outside the home network is never asked", r.get_json() == {"ok": False, "error": "outside"}, r.get_json())
j = _ca.get("/api/printers/peek?host=127.0.0.1:%d" % fake.port).get_json()
check("peek: something that is not a KlippEye of 1.61 (404) says so", j == {"ok": False, "error": "old"}, j)
j = _ca.get("/api/printers/peek?host=127.0.0.1:1").get_json()
check("peek: nobody answers -> unreachable", j == {"ok": False, "error": "unreachable"}, j)

# 1.74: the web server: waitress when it is there, Flask's own server otherwise
import types as _types
_served = []
_bk = load_brain(NEW_BRAIN, tmp(), fake)
_orig_run = _bk.app.run
_bk.app.run = lambda **kw: _served.append(("flask", kw))
_saved_waitress = sys.modules.get("waitress")
sys.modules["waitress"] = _types.SimpleNamespace(serve=lambda app, **kw: _served.append(("waitress", kw)))
_bk.serve_forever()
check("1.74: with waitress the service runs on it, with a fixed number of threads", _served and _served[-1][0] == "waitress" and _served[-1][1].get("threads") == _bk.SERVER_THREADS and _bk.SERVER_NAME == "waitress", _served)
sys.modules["waitress"] = None  # an import that fails, as without the package
_bk.serve_forever()
check("1.74: without waitress: Flask's own server, threaded, and /api/version says so", _served[-1][0] == "flask" and _served[-1][1].get("threaded") is True and _bk.SERVER_NAME == "flask" and _bk.app.test_client().get("/api/version").get_json().get("server") == "flask", _served)
if _saved_waitress is None:
    sys.modules.pop("waitress", None)
else:
    sys.modules["waitress"] = _saved_waitress
_bk.app.run = _orig_run

# 1.80: the input shaper graphs: the files SHAPER_CALIBRATE leaves in /tmp, listed and read (backend/shaper_data.py)
_shd = tmp()
_csv = ["freq,psd_x,psd_y,psd_z,psd_xyz,zv(60.0),mzv(52.0)"]
for _i in range(300):
    _f = 5 + _i * 0.78
    _p = 1000.0 / (1 + ((_f - 50) / 3) ** 2) + 10
    _csv.append("%.1f,%.3e,%.3e,%.3e,%.3e,%.3f,%.3f" % (_f, _p, _p / 10, _p / 20, _p * 1.1, 1.0 if _f < 45 else 0.3, 1.0 if _f < 40 else 0.02))
open(os.path.join(_shd, "calibration_data_x_20261109_221500.csv"), "w").write("\n".join(_csv) + "\n")
open(os.path.join(_shd, "calibration_data_y_20261109_222300.csv"), "w").write("freq,psd_x\n")
open(os.path.join(_shd, "adxl345-x.csv"), "w").write("#time,accel_x\n")
os.environ["KLIPPEYE_SHAPER_DIRS"] = _shd
j = _ca.get("/api/shaper/files").get_json()
check("1.80: the shaper files: the two calibration files (not the raw accelerometer one), with their axis", sorted((f["name"][:18], f["axis"]) for f in j["files"]) == [("calibration_data_x", "x"), ("calibration_data_y", "y")], j)
import shaper_data as _shdata
import shaper_fit as _shfit
_shdata.KLIPPER_FOUND.clear()
_shdata.FIT_CACHE.clear()
j = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv&mode=klipper").get_json()
_an = j.get("analysis") or {}
check("1.80: a file read: the frequencies up to 200 Hz, the four vibrations, the peak at 50 Hz",
      j["axis"] == "x" and max(j["freq"]) <= 200 and len(j["freq"]) == len(j["psd"]["sum"]) and sorted(j["psd"]) == ["sum", "x", "y", "z"] and abs(j["peak"]["freq"] - 50) < 1, {k: j.get(k) for k in ("axis", "peak")})
check("1.90: no Klipper messages (no Moonraker, no klippy.log): Klipper's fitting run again on the file (ζ 0.1): the five shapers, each with its figures and response",
      _an.get("mode") == "klipper" and _an.get("source") == "computed" and _an.get("damping") == 0.1 and [sh["name"] for sh in _an["shapers"]] == ["zv", "mzv", "ei", "2hump_ei", "3hump_ei"]
      and all(sh["smoothing"] > 0 and sh["max_accel"] % 100 == 0 and len(sh["response"]) == len(j["freq"]) for sh in _an["shapers"]) and _an["low_vibrations"]["name"] in ("zv", "mzv", "ei", "2hump_ei", "3hump_ei"),
      {k: _an.get(k) for k in ("mode", "source", "low_vibrations", "performance")} if _an else j)
check("1.90: ω0 and ζ (half-power bandwidth at peak/√2), the peaks, the bands; the measured damping offered", abs(j["resonance"]["freq"] - 50) < 1 and 0.02 < j["resonance"]["damping"] < 0.08 and j["measured_available"] is True
      and len(j["peaks"]) == 1 and abs(j["peaks"][0]["freq"] - 50) < 1 and 0 < j["bands"]["relax"] < j["bands"]["warning"] and j["scv"] == 5.0, {k: j.get(k) for k in ("resonance", "peaks", "bands", "scv", "measured_available")})
_mz = _shfit.init_shaper("mzv", 52.0)
check("1.90: Klipper's shapers, smoothing and max accel (MZV 52 Hz: 0.075, 8000 mm/s² rounded)", round(_shfit.smoothing(_mz), 3) == 0.075 and round(_shfit.max_accel(_mz) / 100) * 100 == 8000
      and [round(a, 5) for a in _shfit.init_shaper("ei", 50.0, 0.1)[0]] == [0.35488, 0.453, 0.19212], [_shfit.smoothing(_mz), _shfit.max_accel(_mz), _shfit.init_shaper("ei", 50.0, 0.1)[0]])
_jm = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv").get_json()
_js = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv&max_smoothing=0.07").get_json()
check("1.90: by default the measured damping: the shapers fitted again with it, max accel to the 10, the largest smoothing given; the allowed smoothing used", _jm["analysis"]["mode"] == "measured" and _jm["analysis"]["damping"] == _jm["resonance"]["damping"] and _jm["analysis"]["source"] == "computed"
      and all(sh["max_accel"] % 10 == 0 for sh in _jm["analysis"]["shapers"]) and _jm["analysis"]["max_smoothing_computed"] == max(sh["smoothing"] for sh in _jm["analysis"]["shapers"]) and _jm["analysis"]["max_smoothing"] is None
      and _js["analysis"]["max_smoothing"] == 0.07 and all(sh["smoothing"] <= 0.07 for sh in _js["analysis"]["shapers"] if sh["name"] != "zv")
      and [sh["freq"] for sh in _jm["analysis"]["shapers"]] != [sh["freq"] for sh in _an["shapers"]], [_jm["analysis"]["damping"], [(sh["name"], sh["freq"]) for sh in _jm["analysis"]["shapers"]]])
_j2 = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv&scv=8&mode=klipper").get_json()
_j3 = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv&scv=abc&mode=klipper").get_json()
check("1.89: the printer's square corner velocity used; a value out of range: the default", _j2["scv"] == 8.0 and [sh["smoothing"] for sh in _j2["analysis"]["shapers"]] != [sh["smoothing"] for sh in _an["shapers"]] and _j3["scv"] == 5.0, [_j2["scv"], _j3["scv"]])
check("1.90: performance: the highest max accel among the shapers under 5 % vibrations, only when it beats the choice",
      _shfit.performance_pick([{"name": "zv", "vibrations": 9.0, "max_accel": 14000}, {"name": "mzv", "vibrations": 2.0, "max_accel": 9000}, {"name": "ei", "vibrations": 0.0, "max_accel": 8000}], "ei") == "mzv"
      and _shfit.performance_pick([{"name": "mzv", "vibrations": 6.0, "max_accel": 9000}, {"name": "ei", "vibrations": 0.0, "max_accel": 8000}], "ei") is None
      and _shfit.performance_pick([{"name": "mzv", "vibrations": 1.0, "max_accel": 7000}, {"name": "ei", "vibrations": 0.0, "max_accel": 8000}], "ei") is None)
_klines = ["// Calculating the best input shaper parameters for x axis", "// Fitted shaper 'zv' frequency = 60.0 Hz (vibrations = 12.3%, smoothing ~= 0.047)",
           "// To avoid too much smoothing with 'zv', suggested max_accel <= 14600 mm/sec^2", "// Fitted shaper 'mzv' frequency = 52.0 Hz (vibrations = 1.4%, smoothing ~= 0.075)\n// To avoid too much smoothing with 'mzv', suggested max_accel <= 8000 mm/sec^2",
           "// Recommended shaper_type_x = zv, shaper_freq_x = 60.0 Hz", "// Shaper calibration data written to /tmp/calibration_data_x_20261109_221500.csv file"]
_shdata.KLIPPER_FOUND.clear()
_k = _shdata.read("calibration_data_x_20261109_221500.csv", [_shd], mode="klipper", sources=[lambda: (_ for _ in ()).throw(OSError("no Moonraker")), lambda: [l.replace("// ", "") for l in _klines]])
check("1.89: Klipper's messages (here from klippy.log, Moonraker unreachable): its figures and its choice, as they are, with the file's responses", _k["analysis"]["source"] == "console" and _k["analysis"]["low_vibrations"] == {"name": "zv", "freq": 60.0}
      and [(sh["name"], sh["vibrations"], sh["smoothing"], sh["max_accel"]) for sh in _k["analysis"]["shapers"]] == [("zv", 12.3, 0.047, 14600), ("mzv", 1.4, 0.075, 8000)] and all(len(sh["response"]) == len(_k["freq"]) for sh in _k["analysis"]["shapers"]), _k["analysis"])
_shdata.KLIPPER_FOUND.clear()
_k = _shdata.read("calibration_data_x_20261109_221500.csv", [_shd], mode="klipper", sources=[lambda: [l.replace("calibration_data_x_20261109_221500", "calibration_data_x_20261108_100000") for l in _klines]])
check("1.89: Klipper's messages about another measurement: not used", _k["analysis"]["source"] == "computed", _k["analysis"].get("source"))
_shdata.KLIPPER_FOUND.clear()
check("1.80: a file without rows: 400", _ca.get("/api/shaper/data?name=calibration_data_y_20261109_222300.csv").status_code == 400)
check("1.80: a name outside the list, or with a folder: refused", all(_ca.get("/api/shaper/data?name=" + n).status_code == 400 for n in ("..%2Fetc%2Fpasswd", "printer.cfg", "adxl345-x.csv", "")) and _ca.get("/api/shaper/data?name=calibration_data_z_20261109_000000.csv").status_code == 404)
os.environ.pop("KLIPPEYE_SHAPER_DIRS")

# 1.181.0: Shake&Tune's results: read from the console, kept in tune_results.json, still there when the console is empty
_tune_cfg = tmp()
os.makedirs(os.path.join(_tune_cfg, "ShakeTune_results", "input_shaper"))
open(os.path.join(_tune_cfg, "ShakeTune_results", "input_shaper", "shaper_calibration_x_20261207_101500.png"), "w").write("x")
_tune_saved = (_ba._shaper_console_lines, _ba._shaper_log_lines, _ba._config_dir)
_ba._config_dir = lambda: _tune_cfg
_ba._shaper_log_lines = lambda: []
_ba._shaper_console_lines = lambda: ["X axis frequency profile generation...", "-> Best shaper: MZV @ 54.2 Hz (with a damping ratio of 0.080)"]
j = _ca.get("/api/tune/results?kind=shaper").get_json()
check("1.181.0: /api/tune/results: the result read from the console, the graph names, the folder", len(j["results"]) == 1 and j["results"][0]["best"] == {"type": "mzv", "freq": 54.2} and j["pngs"]["shaper"] == ["shaper_calibration_x_20261207_101500.png"] and j["folder"] == "ShakeTune_results", j)
_ba._shaper_console_lines = lambda: []
j = _ca.get("/api/tune/results").get_json()
check("1.181.0: the console empty (Klipper restarted): the stored result is still returned", len(j["results"]) == 1 and j["results"][0]["damping"] == 0.08, j)
check("1.181.0: a guest may read the results", _ba.access.guest_may("GET", "/api/tune/results"))
_ba._shaper_console_lines, _ba._shaper_log_lines, _ba._config_dir = _tune_saved
os.remove(os.path.join(_ba.DATA_DIR, "tune_results.json"))

# 1.81: the earlier versions of the config files (backend/config_versions.py)
r = _ca.post("/api/config/versions", json={"path": "printer.cfg", "content": "[printer]\nkinematics: corexy\n"})
_v1 = r.get_json()["version"]
check("1.81: a version kept: id, size, 2 lines", r.status_code == 200 and _v1["size"] == 29 and _v1["lines"] == 2 and _v1["reason"] == "save", r.get_json())
check("1.81: the same text again is not kept twice", _ca.post("/api/config/versions", json={"path": "/config/printer.cfg", "content": "[printer]\nkinematics: corexy\n"}).get_json()["version"] is None)
time.sleep(0.01)
_v2 = _ca.post("/api/config/versions", json={"path": "printer.cfg", "content": "[printer]\nkinematics: cartesian\n"}).get_json()["version"]
j = _ca.get("/api/config/versions?path=printer.cfg").get_json()
check("1.81: the list, newest first", [v["id"] for v in j["versions"]] == [_v2["id"], _v1["id"]], j)
check("1.81: a version read back", _ca.get("/api/config/versions/%s?path=printer.cfg" % _v1["id"]).get_json()["content"] == "[printer]\nkinematics: corexy\n")
check("1.81: another file has its own list", _ca.get("/api/config/versions?path=macros/park.cfg").get_json()["versions"] == [])
check("1.81: a version of another file is not found", _ca.get("/api/config/versions/%s?path=macros/park.cfg" % _v1["id"]).status_code == 404)
check("1.81: bad paths and ids refused", all(_ca.post("/api/config/versions", json={"path": bad, "content": "x"}).status_code == 400 for bad in ("../x.cfg", "", "a//b", None))
      and _ca.get("/api/config/versions/..%2Fx?path=printer.cfg").status_code in (400, 404))
import config_versions as _cv
_store = _cv.ConfigVersions(tmp())
for _i in range(_cv.MAX_VERSIONS + 5):
    _store.add("a.cfg", "text %d" % _i)
check("1.81: only the last %d versions are kept (files too)" % _cv.MAX_VERSIONS, len(_store.list("a.cfg")) == _cv.MAX_VERSIONS and _store.read("a.cfg", _store.list("a.cfg")[0]["id"]) == "text %d" % (_cv.MAX_VERSIONS + 4)
      and len([n for n in os.listdir(_store._folder("a.cfg")) if n.endswith(".txt")]) == _cv.MAX_VERSIONS)
check("1.81: too large a text refused", _ca.post("/api/config/versions", json={"path": "big.cfg", "content": "x" * (_cv.MAX_BYTES + 1)}).status_code == 413)

# 1.82: the guest password (backend/access.py): roles in the tokens, what a guest may ask
import access as _acc
_st = _acc.default_settings()
check("1.82: no guest without the main password", _acc.verify_guest_password(_acc.set_guest_password(dict(_st), "guarda123"), "guarda123") is False)
_st = _acc.set_guest_password(_acc.set_password(_st, "segreta123"), "guarda123")
check("1.82: the guest password opens as guest, the main one as admin", _acc.verify_guest_password(_st, "guarda123") and not _acc.verify_guest_password(_st, "segreta123") and _acc.verify_password(_st, "segreta123") and not _acc.verify_password(_st, "guarda123"))
_tg, _ta = _acc.make_token(_st, role="guest"), _acc.make_token(_st)
check("1.82: token roles", _acc.token_role(_st, _tg) == "guest" and _acc.token_role(_st, _ta) == "admin")
_st2 = _acc.set_guest_password(dict(_st), "altra1234")
check("1.82: a new guest password logs the guests out, not the admins", _acc.token_role(_st2, _tg) is None and _acc.token_role(_st2, _ta) == "admin")
check("1.82: removing the main password removes the guests too", _acc.clear_password(dict(_st))["guest_enabled"] is False)
_tampered = _tg.split(".")[0][:-2] + "xx." + _tg.split(".")[1]
check("1.82: a changed token is not valid", _acc.token_role(_st, _tampered) is None)
_may = _acc.guest_may
check("1.82: a guest may look", all(_may("GET", p, a) for p, a in (("/", {}), ("/printer/objects/query", {"print_stats": ""}), ("/server/files/list", {}), ("/server/files/list", {"root": "gcodes"}),
      ("/server/files/gcodes/a.gcode", {}), ("/webcam/?action=snapshot", {}), ("/api/shaper/files", {}), ("/server/files/directory", {"path": "gcodes/sub"}), ("/server/history/list", {}), ("/server/database/item", {"namespace": "klippeye"}))) and _may("POST", "/api/auth/logout"))
check("1.82: a guest may not command, nor read the configuration, logs or settings",
      not any(_may(m, p, a) for m, p, a in (("POST", "/printer/gcode/script", {}), ("GET", "/printer/gcode/script", {"script": "G28"}), ("POST", "/api/gcode", {}), ("DELETE", "/server/files/gcodes/a.gcode", {}),
              ("GET", "/server/files/config/printer.cfg", {}), ("GET", "/server/files/list", {"root": "config"}), ("GET", "/server/files/directory", {"path": "config"}), ("GET", "/server/files/content", {"root": "config", "path": "printer.cfg"}),
              ("GET", "/api/logs/list", {}), ("GET", "/api/notifications/channels", {}), ("GET", "/api/ai/config", {}), ("GET", "/machine/update/status", {"refresh": "true"}),
              ("GET", "/printer/restart", {}), ("GET", "/server/database/item", {"namespace": "moonraker"}), ("GET", "/server/database/item", {}), ("POST", "/api/auth/password", {}), ("GET", "/server/files/gcodes/../config/printer.cfg", {}))))
check("1.166.0: a guest may read Moonraker's announcements, not dismiss one",
      _may("GET", "/server/announcements/list", {}) and not _may("POST", "/server/announcements/dismiss", {"entry_id": "a"}) and not _may("GET", "/server/announcements/dismiss", {"entry_id": "a"}))
check("1.134.1: a guest may start a camera's WebRTC stream (POST), nothing else through it",
      _may("POST", "/webcam/webrtc") and _may("POST", "/webcam2/webrtc") and not _may("POST", "/webcam/../printer/gcode/script") and not _may("POST", "/printer/gcode/script"))
_cam = load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": False}}).app.test_client()
_before = len(fake.posts)
_r1 = _cam.post("/webcam/webrtc", json={"type": "request"})
_r2 = _cam.post("/webcam2/webrtc", json={"type": "request"})
check("... the camera proxy passes a WebRTC page's POST on, for /webcam and /webcam2", _r1.status_code == 200 and _r2.status_code == 200 and fake.posts[_before:] == ["/webcam/webrtc", "/webcam2/webrtc"], (fake.posts[_before:], _r1.status_code, _r2.status_code))

# 1.84: klippeye benchmark (scripts/benchmark.py): a busy process named like the KlippEye service is measured
_busy = subprocess.Popen([sys.executable, "-c", "import time\nt = time.time() + 6\nwhile time.time() < t: pass", "klippeye_backend.py"])
try:
    _bench = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "benchmark.py"), "--seconds", "2", "--json", "--no-monitor"], capture_output=True, text=True, timeout=60)
    _bj = json.loads(_bench.stdout)
    _kg = _bj["groups"]["KlippEye"]
    check("1.84: benchmark: the KlippEye group found and busy (one core almost full), its memory, the Raspberry's figures",
          _kg["processes"] >= 1 and _kg["cpu_core_percent"] > 40 and _kg["rss_mb"] > 1 and _bj["system"]["memory_mb"] > 0 and _bj["verdict"], _bench.stdout[:600] + _bench.stderr[-300:])
    _bt = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "benchmark.py"), "--seconds", "2"], capture_output=True, text=True, timeout=120)
    check("1.84: benchmark: the text report, with the AI monitor timed (or said why not)", _bt.returncode == 0 and "KlippEye" in _bt.stdout and "AI monitor:" in _bt.stdout, _bt.stdout[-600:] + _bt.stderr[-300:])
finally:
    _busy.kill()

# 1.92: one live connection to Moonraker (backend/moonraker_live.py): the state the dashboards ask for, kept up to date
import moonraker_live as _ml  # noqa: E402
sys.path.insert(0, HERE)
from fake_moonraker_ws import FakeMoonrakerWS  # noqa: E402
_ml.SILENCE_S, _ml.RETRY_S = 2.0, (0.3, 0.5)
_fws = FakeMoonrakerWS({"extruder": {"temperature": 24.5, "target": 0.0, "power": 0.0}, "heater_bed": {"temperature": 22.0, "target": 0.0},
                        "print_stats": {"state": "standby", "filename": ""}, "toolhead": {"homed_axes": "", "position": [0, 0, 0, 0]},
                        "gcode_move": {"homing_origin": [0, 0, 0.05, 0]}, "virtual_sdcard": {"progress": 0}, "display_status": {"progress": 0},
                        "webhooks": {"state": "ready", "state_message": "Printer is ready"}, "fan": {"speed": 0.25}}, heartbeat=0.3)
_lb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"formato": 1, "values": {"enabled": False}})
_lb._LIVE["live"] = _ml.MoonrakerLive("http://127.0.0.1:%d" % _fws.port, log=lambda *a: None)
_lc = _lb.app.test_client()
_before = _lc.get("/printer/objects/query?extruder=temperature,target&fan")
check("1.92: the first question goes to Moonraker as before (nothing live yet), and asks for those objects", _before.status_code in (200, 502) and wait_for(lambda: _lb._LIVE["live"].query({"extruder": None, "fan": None}) is not None, 5))
_hits = len(_fws.subscriptions)
_lc.get("/printer/objects/query?extruder=temperature,target&fan&nothere")
_ok = wait_for(lambda: _lb._LIVE["live"].query({"nothere": None}) is not None, 3)
_r = _lc.get("/printer/objects/query?extruder=temperature,target&fan&nothere")
check("1.92: then answered from the live copy: the fields asked, an unknown object left out as Moonraker does", _ok and _r.status_code == 200 and _r.get_json()["result"]["status"] == {"extruder": {"temperature": 24.5, "target": 0.0}, "fan": {"speed": 0.25}}, _r.get_json())
_fws.update({"extruder": {"temperature": 210.0, "target": 210.0}})
check("1.92: Moonraker's notifications keep it up to date", wait_for(lambda: _lc.get("/printer/objects/query?extruder=temperature").get_json()["result"]["status"].get("extruder", {}).get("temperature") == 210.0, 3))
_lc.get("/api/printer")
check("1.92: /api/printer from the live copy too (state from webhooks), once its objects are subscribed",
      wait_for(lambda: _lc.get("/api/printer").get_json().get("state") == "ready" and _lb._LIVE["live"].query({"webhooks": None, "toolhead": None}) is not None, 5) and _lc.get("/api/printer").get_json()["extruder"]["temperature"] == 210.0, _lc.get("/api/printer").get_json())
_fws.update({"phase_correction": {"enabled": True, "saved": True, "broken": False, "progress": {"index": 2, "total": 6}, "last_run": {"started": 5}, "settings": {"x": 1}}, "idle_timeout": {"state": "Printing", "printing_time": 3}})
_lc.get("/api/printer?with=phase_correction,idle_timeout,nothere")
_raw = lambda query: _lc.get("/api/printer" + query).get_json().get("raw", {})
check("1.185.0: /api/printer?with=phase_correction,idle_timeout returns both objects", wait_for(lambda: "idle_timeout" in _raw("?with=phase_correction,idle_timeout"), 5) and _raw("?with=phase_correction,idle_timeout")["phase_correction"] == {"enabled": True, "saved": True, "broken": False, "progress": {"index": 2, "total": 6}, "last_run": {"started": 5}} and _raw("?with=phase_correction,idle_timeout")["idle_timeout"] == {"state": "Printing"}, _raw("?with=phase_correction,idle_timeout"))
check("1.185.0: an unknown name in with is ignored", _lc.get("/api/printer?with=gcode_move,nothere").status_code == 200 and "gcode_move" in _raw("") and "nothere" not in _raw("?with=nothere"))
check("1.185.0: without with the answer has no phase_correction", "phase_correction" not in _raw("") and "idle_timeout" not in _raw(""), _raw(""))
check("1.92: the monitor's own questions too", _lb.moonraker_status("print_stats=state&extruder") == {"print_stats": {"state": "standby"}, "extruder": {"temperature": 210.0, "target": 210.0, "power": 0.0}})
check("1.92: configfile is never kept live", _lb._LIVE["live"].query({"configfile": None}) is None and "configfile" not in _lb._LIVE["live"].wanted)
_fws.broadcast({"jsonrpc": "2.0", "method": "notify_klippy_disconnected", "params": []})
check("1.92: Klipper disconnected: the copy stops answering (Moonraker is asked again)", wait_for(lambda: _lb._LIVE["live"].query({"extruder": None}) is None, 2))
_fws.broadcast({"jsonrpc": "2.0", "method": "notify_klippy_ready", "params": []})
check("1.92: Klipper ready again: subscribed again, answering again", wait_for(lambda: _lb._LIVE["live"].query({"extruder": None}) is not None, 3) and len(_fws.subscriptions) > _hits)
_fws.drop_all()
check("1.92: the connection lost: not answering, then connected again by itself", wait_for(lambda: _lb._LIVE["live"].query({"extruder": None}) is None, 2) and wait_for(lambda: _lb._LIVE["live"].query({"extruder": None}) is not None, 6))
check("1.92: /api/health says it", _lc.get("/api/health").get_json()["live"]["live"] is True)
_lb._LIVE["live"].stop()
os.environ["KLIPPEYE_LIVE"] = "0"
_lb._LIVE["live"] = None
check("1.92: KLIPPEYE_LIVE=0 switches it off", _lb.live_status() is None and _lb.live_query({"extruder": None}) is None)
os.environ.pop("KLIPPEYE_LIVE")

# 1.93: HTTPS (backend/https_relay.py): the certificate, the relay and the headers it adds
import https_relay as _hr  # noqa: E402
import http.server as _hs  # noqa: E402
import ssl as _ssl  # noqa: E402
import urllib.request as _ur  # noqa: E402


class _Echo(_hs.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        body = json.dumps({"path": self.path, "xff": self.headers.get_all("X-Forwarded-For"), "proto": self.headers.get("X-Forwarded-Proto"), "connection": self.headers.get("Connection")}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


_echo = _hs.ThreadingHTTPServer(("127.0.0.1", 0), _Echo)
threading.Thread(target=_echo.serve_forever, daemon=True).start()
_hd = tmp()
_cert, _key = _hr.ensure_certificate(_hd, names=["printer", "printer.local"], addresses=["192.168.1.50"])
_san = subprocess.run(["openssl", "x509", "-in", _cert, "-noout", "-ext", "subjectAltName"], capture_output=True, text=True).stdout
check("1.93: the certificate: made for the Raspberry's names and addresses, key readable only by its owner, kept",
      "DNS:printer.local" in _san and "IP Address:192.168.1.50" in _san and "IP Address:127.0.0.1" in _san and (os.stat(_key).st_mode & 0o077) == 0
      and _hr.ensure_certificate(_hd) == (_cert, _key) and len(_hr.fingerprint(_cert).split(":")) == 32, _san)
_hport = 20000 + os.getpid() % 20000
_relay = _hr.HttpsRelay(_hport, _echo.server_address[1], _cert, _key, log=lambda *a: None)
_relay.start()
_ctx = _ssl.create_default_context(cafile=_cert)
_ans = json.loads(_ur.urlopen(_ur.Request("https://127.0.0.1:%d/a?b=1" % _hport, headers={"X-Forwarded-For": "6.6.6.6", "X-Forwarded-Proto": "http"}), context=_ctx).read())
check("1.93: through the relay: the request as it was, the client's X-Forwarded-* replaced by the relay's, one request per connection",
      _ans == {"path": "/a?b=1", "xff": ["127.0.0.1"], "proto": "https", "connection": "close"}, _ans)
_relay.stop()
_closed = False
try:
    socket.create_connection(("127.0.0.1", _hport), timeout=2).close()
except OSError:
    _closed = True
_again = _hr.HttpsRelay(_hport, 1, _cert, _key, log=lambda *a: None)
check("1.93: stopped: its port free at once", _closed and _raises(_again.start) is None)
_again.stop()
_echo.shutdown()
os.environ["KLIPPEYE_DATA"] = tmp()
_hb = load_brain(NEW_BRAIN, os.environ["KLIPPEYE_DATA"], fake=fake, brain_json={"formato": 1, "values": {"enabled": False}})
_hc = _hb.app.test_client()
_st = _hc.get("/api/https").get_json()
check("1.93: /api/https: off at first, port 8443, no certificate yet", _st["enabled"] is False and _st["port"] == 8443 and _st["running"] is False and _st["fingerprint"] is None, _st)
check("1.93: a port out of range, or the service's own, refused", _hc.post("/api/https", json={"port": 80}).status_code == 400 and _hc.post("/api/https", json={"port": _hb.PORT}).status_code == 400)
_on = _hc.post("/api/https", json={"enabled": True, "port": _hport + 1}).get_json()
check("1.93: switched on: running at once, with its certificate; kept for the next start", _on["running"] is True and _on["fingerprint"] and _hb._https_settings() == {"enabled": True, "port": _hport + 1}, _on)
_off = _hc.post("/api/https", json={"enabled": False}).get_json()
check("1.93: switched off: stopped", _off["running"] is False and _off["enabled"] is False, _off)

# 1.94: KlippEye at the Raspberry's own address (scripts/web_front.py on an nginx configuration like the usual ones)
_ng = tmp()
for _sub in ("sites-available", "sites-enabled", "conf.d"):
    os.makedirs(os.path.join(_ng, _sub))
open(os.path.join(_ng, "conf.d", "upstreams.conf"), "w").write("upstream apiserver {\n    server 127.0.0.1:7125;\n}\nupstream mjpgstreamer1 {\n    server 127.0.0.1:8080;\n}\n")
open(os.path.join(_ng, "sites-available", "webui"), "w").write("""server {
    listen 80 default_server;
    listen [::]:80 default_server;
    root %s;
    server_name _;
    location / {
        try_files $uri $uri/ /index.html;
    }
    location ~ ^/(printer|api|access|machine|server)/ {
        proxy_pass http://apiserver$request_uri;
    }
    location /webcam/ {
        postpone_output 0;
        proxy_buffering off;
        proxy_pass http://mjpgstreamer1/;
    }
}
""" % _ng)
open(os.path.join(_ng, "sites-available", "webui2"), "w").write("server {\n    listen 81;\n    root %s;\n}\n" % _ng)
for _site in ("webui", "webui2"):
    os.symlink(os.path.join(_ng, "sites-available", _site), os.path.join(_ng, "sites-enabled", _site))
_nginx = shutil.which("nginx")
_conf = os.path.join(_ng, "nginx.conf")
open(_conf, "w").write("pid %s/nginx.pid;\nerror_log %s/error.log;\nevents {}\nhttp {\n    access_log off;\n" % (_ng, _ng)
                       + "".join("    %s_temp_path %s/%s;\n" % (kind, _ng, kind) for kind in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
                       + "    include %s/conf.d/*.conf;\n    include %s/sites-enabled/*;\n}\n" % (_ng, _ng))
# nginx -t also opens the ports it would listen on: below 1024 that needs root (sudo without a password, as on CI)
_root = "" if os.geteuid() == 0 else ("sudo -n " if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0 else None)
if _root is None:
    _nginx = None
# 1.155.0: on GitHub a missing nginx or sudo is a failure: without them the generated site is never checked by a real nginx -t
check("1.155.0: on GitHub, nginx and sudo without a password are there (the site is checked by a real nginx -t)", bool(_nginx) or not os.environ.get("GITHUB_ACTIONS"))
_wenv = dict(os.environ, KLIPPEYE_NGINX_DIR=_ng, KLIPPEYE_NGINX_RELOAD="true",
             KLIPPEYE_NGINX_TEST=("%s%s -t -q -p %s -c %s -e %s/error.log" % (_root, _nginx, _ng, _conf, _ng)) if _nginx else "true")
_wf = os.path.join(ROOT, "scripts", "web_front.py")
_web = lambda *args: subprocess.run([sys.executable, _wf] + list(args), capture_output=True, text=True, env=_wenv, timeout=60)
_r = _web("main")
_st = json.loads(_web("status").stdout)
_ms = open(os.path.join(_ng, "sites-available", "webui")).read()
_kpath = os.path.join(_ng, "sites-available", "klippeye")
_ks = open(_kpath).read() if os.path.exists(_kpath) else ""
check("1.94: «main»: the page on port 80 moved to the next free port (81 is taken), KlippEye on 80, a copy kept%s" % ("" if _nginx else " (nginx not installed here: its check skipped)"),
      _r.returncode == 0 and "listen 82 default_server;" in _ms and "listen [::]:82 default_server;" in _ms and "listen 81;" in open(os.path.join(_ng, "sites-available", "webui2")).read()
      and _st["main"] is True and _st["moved"] == ["webui"] and os.path.islink(os.path.join(_ng, "sites-enabled", "klippeye")), _r.stdout + _r.stderr)
check("1.94: KlippEye's site: the camera as the previous page had it, Moonraker's WebSocket and uploads straight to Moonraker, the rest to the service",
      "proxy_pass http://mjpgstreamer1/;" in _ks and "location /websocket" in _ks and "location = /server/files/upload" in _ks and "location /api/files/" in _ks
      and "proxy_pass http://127.0.0.1:8085;" in _ks and "X-Forwarded-Proto $scheme" in _ks and "listen 443" not in _ks)
check("1.133.1: ... nginx asks KlippEye before the WebSocket, the two upload paths and (1.147.0) the camera (password, guests)",
      _ks.count("auth_request /_klippeye_auth;") == 4 and "location = /_klippeye_auth" in _ks and "proxy_pass http://127.0.0.1:8085/api/auth/check;" in _ks, _ks[:600])
_r2 = _web("main", "--https", os.path.join(_ng, "c.pem"), os.path.join(_ng, "k.pem")) if not _nginx else None
if _nginx:  # the real nginx checks the certificate files: a real one
    _hc_cert, _hc_key = _hr.ensure_certificate(os.path.join(_ng, "cert"), names=["printer"], addresses=[])
    _r2 = _web("main", "--https", _hc_cert, _hc_key)
_ks = open(_kpath).read() if os.path.exists(_kpath) else ""
check("1.94: with HTTPS: KlippEye also on 443 with the certificate; run again, nothing moves twice", _r2.returncode == 0 and "listen 443 ssl default_server;" in _ks and "listen 82 default_server;" in open(os.path.join(_ng, "sites-available", "webui")).read(), _r2.stdout + _r2.stderr)
# 1.175.1: a plugin installed after the move adds its panel to the moved page's site file: run again, it is on port 80 too
_wsite = os.path.join(_ng, "sites-available", "webui")
_wtext = open(_wsite).read()  # read before opening for writing: "w" empties the file at once
open(_wsite, "w").write(_wtext.replace("    location / {", "    location ^~ /server/phase-correction/ {\n        alias %s/;\n    }\n    location / {" % _ng, 1))
_r5 = _web("main")
_ks = open(_kpath).read() if os.path.exists(_kpath) else ""
check("1.175.1: a panel added later to the page that had port 80 is on KlippEye's site after «main» again (nginx accepts it)",
      _r5.returncode == 0 and "location ^~ /server/phase-correction/ {\n        auth_request /_klippeye_auth;\n        alias %s/;" % _ng in _ks and _ks.count("location /webcam/") == 1, _r5.stdout + _r5.stderr + _ks)
_r3 = _web("restore")
check("1.94: «restore»: the previous page back on port 80, KlippEye's site and the copies gone",
      _r3.returncode == 0 and "listen 80 default_server;" in open(os.path.join(_ng, "sites-available", "webui")).read() and not os.path.exists(os.path.join(_ng, "sites-available", "klippeye"))
      and not os.path.lexists(os.path.join(_ng, "sites-enabled", "klippeye")) and not os.path.exists(os.path.join(_ng, "klippeye-backup")), _r3.stdout + _r3.stderr)
_bad = dict(_wenv, KLIPPEYE_NGINX_TEST="false")
_r4 = subprocess.run([sys.executable, _wf, "main"], capture_output=True, text=True, env=_bad, timeout=60)
check("1.94: nginx refusing the new configuration: everything put back as it was",
      _r4.returncode == 1 and "put back" in _r4.stdout and "listen 80 default_server;" in open(os.path.join(_ng, "sites-available", "webui")).read() and not os.path.exists(os.path.join(_ng, "sites-available", "klippeye")), _r4.stdout)
# the service's side: /api/web (the script run with sudo -n: replaced here) and the slicers' OctoPrint-style questions
_wb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"formato": 1, "values": {"enabled": False}})
_wc = _wb.app.test_client()
_calls = []
_wb.web_run = lambda arguments: (_calls.append(arguments), (False, "sudo"))[1]
_wr = _wc.post("/api/web", json={"main": True})
check("1.94: /api/web without the administrator's rights: refused with the command to run", _wr.status_code == 409 and _wr.get_json()["command"] == "klippeye web main" and _calls == [["main"]], _wr.get_json())
_wb.web_run = lambda arguments: (_calls.append(arguments), (True, "done"))[1]
_wr = _wc.post("/api/web", json={"main": False})
check("1.94: /api/web give back: restore", _wr.status_code == 200 and _calls[-1] == ["restore"], _wr.get_json())
_v = _wc.get("/api/version", headers={"X-Api-Key": "", "User-Agent": "OrcaSlicer/2.3.0"})
_mine = _wc.get("/api/version").get_json()
check("1.94: /api/version: a slicer's question goes to Moonraker, the dashboard's stays KlippEye's", "release" in _mine and (_v.status_code != 200 or "release" not in (_v.get_json(silent=True) or {})), [_v.status_code, _v.data[:120]])
_seen = []
_orig_proxy = _wb.proxy_moonraker
_wb.proxy_moonraker = lambda path: (_seen.append(path), ("proxied", 200))[1]
_wc.post("/api/files/local", data=b"x")
_wc.get("/api/job")
_wc.get("/api/printer", headers={"X-Api-Key": "abc"})
check("1.94: OctoPrint's upload, job and printer questions go to Moonraker", _seen == ["api/files/local", "api/job", "api/printer"], _seen)
_wb.proxy_moonraker = _orig_proxy
# 1.133.1: an upload through the service goes on to Moonraker as it is read (a big G-code never whole in memory)
_sent = {}
_orig_request = _wb.requests.request
def _capture(method, url, data=None, headers=None, **kw):
    sent = _wb.requests.Request(method, url, data=data, headers=headers).prepare()  # the headers requests really sends
    _sent.update(url=url, streamed=hasattr(data, "read"), length=sent.headers.get("Content-Length"), chunked="Transfer-Encoding" in sent.headers,
                 timeout=kw.get("timeout"), body=data.read() if hasattr(data, "read") else data)
    raise _wb.requests.RequestException("captured")
_wb.requests.request = _capture
_wc.post("/server/files/upload", data=b"G1 X1\n" * 1000, content_type="application/octet-stream")
check("1.133.1: an upload goes on to Moonraker as a stream, with its length (not chunked too) and the long wait", _sent.get("streamed") is True and _sent.get("length") == "6000" and _sent.get("chunked") is False
      and _sent.get("body") == b"G1 X1\n" * 1000 and _sent.get("timeout") == (5, 600), {k: v for k, v in _sent.items() if k != "body"})
_wc.get("/server/info")
check("... a question without a body is sent as before", _sent.get("streamed") is False and _sent.get("body") == b"", {k: v for k, v in _sent.items() if k != "body"})
_wb.requests.request = _orig_request

# 1.100.1 review: the logs read from their end (a log of hundreds of MB no longer read whole); /api/gcode's three ways
_lf = os.path.join(tmp(), "klippy.log")
with open(_lf, "w") as _h:
    for _i in range(300000):
        _h.write("line %d of a long log\n" % _i)
_rv = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"formato": 1, "values": {"enabled": False}})
check("1.100.1: log_tail: the last lines of a big log, the first one read cut never shown", _rv.log_tail(_lf, 3) == ["line 299997 of a long log\n", "line 299998 of a long log\n", "line 299999 of a long log\n"]
      and _rv.log_tail(_lf, 2, block=5) == ["line 299998 of a long log\n", "line 299999 of a long log\n"])
_rc = _rv.app.test_client()
fake.scripts.clear()
_rc.post("/api/gcode", json={"script": "M115"})
_rc.post("/api/gcode", json={"gcode": "G28 X"})
_rc.post("/api/gcode", data="M400", content_type="text/plain")
_rc.post("/api/gcode?script=M114")
_empty = _rc.post("/api/gcode", json={"other": 1})
check("1.100.1: /api/gcode: {script}, {gcode}, plain text, ?script=; nothing to send refused", fake.scripts == ["M115", "G28 X", "M400", "M114"] and _empty.status_code == 400, fake.scripts)

# 1.100: Home Assistant / MQTT (backend/mqtt_client.py, mqtt_bridge.py, printer_lights.py) against a small broker
import printer_lights as _pl  # noqa: E402
import mqtt_bridge as _mb  # noqa: E402
import mqtt_client as _mq  # noqa: E402
from fake_mqtt_broker import FakeBroker  # noqa: E402

_objs = ["neopixel LUCI", "output_pin case_light", "output_pin buzzer", "led_effect idle", "extruder"]
_cf = {"settings": {"gcode_macro luci_on": {}, "gcode_macro luci_off": {}, "gcode_macro _hidden": {}, "gcode_macro park": {}},
       "config": {"led_effect idle": {"leds": "neopixel:LUCI (1-10)"}}}
_outs = _pl.outputs_from(_objs, _cf)
check("1.100: the outputs that may be lights, with the effects drawn on them", [o["object"] for o in _outs] == ["neopixel LUCI", "output_pin case_light", "output_pin buzzer"]
      and _outs[0]["effects"] == ["led_effect idle"], _outs)
_found = _pl.resolve({"configured": False}, _outs, _pl.macros_from(_cf), {"STOP_LED_EFFECTS": ""})
check("1.100: as the dashboard: the LUCI macros (read on the LED of the same name), the pin named as a light; not the buzzer",
      [(l["id"], l["on"], l["object"]["object"] if l["object"] else None) for l in _found] == [("m-luci-on", "LUCI_ON", "neopixel LUCI"), ("o-output-pin-case-light", "SET_PIN PIN=case_light VALUE=1", "output_pin case_light")], _found)
_odd = _pl.outputs_from(["output_pin chamber_heater_relay", "output_pin psu_enabled", "output_pin caselight", "pca9632 status", "output_pin case_fan"], {})
check("1.153.0: pins that are not lights (a relay, «psu_enabled», a case fan) are not lights; «caselight» and a pca9632 are",
      [l["object"]["object"] for l in _pl.resolve({"configured": False}, _odd, [], {})] == ["output_pin caselight", "pca9632 status"], _pl.detect(_odd, []))
_mine = _pl.resolve({"configured": True, "items": [{"id": "x", "name": "Strip", "mode": "object", "object": "neopixel LUCI"}, {"id": "y", "mode": "gcode", "onGcode": "", "offGcode": "M5"}]}, _outs, [], {"STOP_LED_EFFECTS": ""})
check("1.100: the person's list: a LED switched with SET_LED (its effects stopped first); a light without both commands left out",
      len(_mine) == 1 and _mine[0]["off"].startswith('STOP_LED_EFFECTS LEDS="neopixel:LUCI"') and "SET_LED LED=LUCI RED=0" in _mine[0]["off"], _mine)
check("1.100: a light's state from its output or its effect", _pl.is_on({"neopixel LUCI": {"color_data": [[0, 0, 0, 0]]}, "led_effect idle": {"enabled": True}}, _mine[0]) is True
      and _pl.is_on({"neopixel LUCI": {"color_data": [[0, 0, 0, 0]]}, "led_effect idle": {"enabled": False}}, _mine[0]) is False and _pl.is_on({}, _mine[0]) is None)
check("1.100: settings checked: no address with it on, a topic with + refused, the scheme taken off the address",
      _raises(lambda: _mb.clean({"enabled": True})) is not None and _raises(lambda: _mb.clean({"base_topic": "a/+/b"})) is not None
      and _mb.clean({"host": "mqtt://ha.local:1883/".replace(":1883", ""), "port": "1884"})["host"] == "ha.local" and _mb.clean({"port": "1884"})["port"] == 1884)
_st = _mb.build_state({"print_stats": {"state": "printing", "filename": "Benchy.gcode", "print_duration": 600, "info": {"current_layer": 12, "total_layer": 100}},
                       "display_status": {"progress": 0.25}, "extruder": {"temperature": 215.04, "target": 215}, "webhooks": {"state": "ready"}}, {"state": "watching"}, now=1000)
check("1.100: the state published: progress, time left from the file, layer, temperatures", _st["progress"] == 25.0 and _st["remaining"] == 1800 and _st["layer"] == 12
      and _st["nozzle"] == 215.0 and _st["bed"] is None and _st["ai"] == "watching" and _st["ai_alarm"] is False and _st["eta"], _st)
check("1.100: Klipper in shutdown: state error", _mb.build_state({"print_stats": {"state": "printing"}, "webhooks": {"state": "shutdown"}})["state"] == "error")

_broker = FakeBroker("ha", "secret")
check("1.100: test of the connection: a wrong password said, the right one accepted",
      _mq.test_connection("127.0.0.1", _broker.port, "ha", "nope") == (False, "wrong user name or password") and _mq.test_connection("127.0.0.1", _broker.port, "ha", "secret") == (True, ""))
_sent = []
_status = {"print_stats": {"state": "printing", "filename": "Benchy.gcode", "print_duration": 600}, "display_status": {"progress": 0.5},
           "webhooks": {"state": "ready"}, "neopixel LUCI": {"color_data": [[1, 1, 1, 0]]}}
_mset = _mb.clean({"enabled": True, "host": "127.0.0.1", "port": _broker.port, "username": "ha", "password": "secret"})
_br = _mb.Bridge(_mset, lambda objects: _status, lambda: {"state": "watching", "alarm": False}, lambda: _found, lambda word: _sent.append(word) or True,
                 lambda script: _sent.append(script) or True, lambda: {"identifiers": ["klippeye_test"], "name": "Voron"}, node="voron", say=lambda t: {"State": "Stato"}.get(t, t))
_br.INTERVAL = 0.2
_br.start()
wait_for(lambda: "klippeye/voron/status/state" in _broker.retained, 10)
_cfg = {t: json.loads(v) for t, v in _broker.retained.items() if t.endswith("/config")}
check("1.100: connected: online, the values on their topics, the JSON state", _br.status()["connected"] and _broker.retained.get("klippeye/voron/availability") == b"online"
      and _broker.retained["klippeye/voron/status/progress"] == b"50.0" and _broker.retained["klippeye/voron/status/remaining"] == b"600"
      and json.loads(_broker.retained["klippeye/voron/state"])["file"] == "Benchy.gcode" and _broker.retained.get("klippeye/voron/status/layer") == b"None", sorted(_broker.retained))
check("1.100: Home Assistant's discovery: one device, names in the language of the notifications, pause / resume buttons, a light per light; no cancel button",
      _cfg["homeassistant/sensor/klippeye_voron/state/config"]["name"] == "Stato" and all(c["device"]["name"] == "Voron" for c in _cfg.values())
      and "homeassistant/button/klippeye_voron/pause/config" in _cfg and "homeassistant/button/klippeye_voron/cancel/config" not in _cfg
      and _cfg["homeassistant/light/klippeye_voron/light_m_luci_on/config"]["command_topic"] == "klippeye/voron/light/m-luci-on/set", sorted(_cfg))
check("1.100: the light's state from its LED", _broker.retained.get("klippeye/voron/light/m-luci-on/state") == b"ON")
_broker.publish("klippeye/voron/command", "resume")
_broker.publish("klippeye/voron/command", "cancel")
_broker.publish("klippeye/voron/command", "pause")
_broker.publish("klippeye/voron/light/m-luci-on/set", "OFF")
wait_for(lambda: len(_sent) >= 2, 5)
check("1.100: commands: pause while printing, the light's off macro; resume (not paused) and cancel (not allowed) ignored", _sent == ["pause", "LUCI_OFF"], _sent)
_broker.drop_clients()
wait_for(lambda: _broker.retained.get("klippeye/voron/availability") == b"offline", 5)
_was_offline = _broker.retained.get("klippeye/voron/availability") == b"offline"
wait_for(lambda: _br.status()["connected"] and _broker.retained.get("klippeye/voron/availability") == b"online", 15)
check("1.100: the broker drops the connection: the last will says offline, then KlippEye connects again by itself", _was_offline and _broker.retained.get("klippeye/voron/availability") == b"online")
_br.stop(remove_discovery=True)
time.sleep(0.3)
check("1.100: switched off: offline, and the entities removed from Home Assistant", _broker.retained.get("klippeye/voron/availability") == b"offline"
      and not [t for t in _broker.retained if t.endswith("/config")], sorted(_broker.retained))
# the service's routes: the password is never sent back, a test with the saved one, saving applies at once
_mbk = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"formato": 1, "values": {"enabled": False}})
_mc = _mbk.app.test_client()
_mbk._mqtt_read_lights = lambda: []
_g = _mc.get("/api/mqtt").get_json()
check("1.100: /api/mqtt: off at first, the default topic from the host name", _g["enabled"] is False and _g["running"] is None and _g["default_base_topic"].startswith("klippeye/") and "password" not in _g, _g)
check("1.100: on without an address: refused, in the language of the page", _mc.post("/api/mqtt", json={"enabled": True}, headers={"Accept-Language": "it"}).get_json()["error"] == "Scrivi l'indirizzo del broker.")
_p = _mc.post("/api/mqtt", json={"enabled": True, "host": "127.0.0.1", "port": _broker.port, "username": "ha", "password": "secret", "allow_cancel": True}).get_json()
check("1.100: saved: running, the password kept on the Raspberry (600) and not sent back", _p["enabled"] and _p["has_password"] and "password" not in _p and _p["running"] is not None
      and oct(os.stat(_mbk.MQTT_FILE).st_mode & 0o777) == "0o600" and json.load(open(_mbk.MQTT_FILE))["password"] == "secret", _p)
check("1.100: test with the saved password (the field left empty)", _mc.post("/api/mqtt/test", json={"host": "127.0.0.1", "port": _broker.port, "username": "ha"}).get_json() == {"ok": True, "error": ""})
wait_for(lambda: (_mc.get("/api/mqtt").get_json()["running"] or {}).get("connected"), 10)
check("1.100: the service's bridge connected to the broker", (_mc.get("/api/mqtt").get_json()["running"] or {}).get("connected") is True, _mc.get("/api/mqtt").get_json())
_mc.post("/api/mqtt", json={"enabled": False})
check("1.100: switched off from the page: stopped", _mc.get("/api/mqtt").get_json()["running"] is None)
_broker.close()

print("== 1.103: how did the print go? (print_review.py and its routes)")
import print_review as _pr  # noqa: E402
_rv_root = os.path.join(tmp(), "reviews")
_rv = _pr.PrintReviews(_rv_root, _core.cv2)
_rv.observe("printing", "cube.gcode", 1000.0)
check("1.103: a print starts: its review is open, nothing asked during the print", _rv.current and _rv.current["file"] == "cube.gcode" and _rv.pending(1100.0) is None)
for i in range(130):
    _rv.add_frame(fakes.frame(), 1000.0 + i * 61, {"progress": i * 0.7, "layer": i})
_thumbs = _rv.current["thumbs"]
_files = [n for n in os.listdir(os.path.join(_rv_root, _rv.current["id"])) if n.endswith(".jpg")]
check("1.103: a small picture a minute at most, never more than 48: when full every other one goes and the pause doubles",
      len(_thumbs) <= _pr.MAX_THUMBS and len(_files) == len(_thumbs) and _thumbs[0]["n"] == 1 and _thumbs[-1]["t"] > 1000.0 + 100 * 61 and _rv.every > _pr.THUMB_EVERY_S, (len(_thumbs), len(_files), _rv.every))
_rv.observe("complete", "", 1000.0 + 130 * 61)
_pend = _rv.pending(1000.0 + 131 * 61)
check("1.103: the print ends: it is asked about (with its pictures)", _pend and _pend["end_state"] == "complete" and _pend["thumbs"], _pend and _pend.get("end_state"))
check("... not two days later", _rv.pending(1000.0 + 130 * 61 + 49 * 3600) is None)
try:
    _rv.answer(_pend["id"], "failed", ["spaghetti"], 5.0)
    _bad = False
except ValueError:
    _bad = True
check("1.103: a time outside the print: refused", _bad)
_first = os.path.join(_rv_root, _pend["id"], "%04d.jpg" % _pend["thumbs"][0]["n"])
_shape = _core.cv2.imread(_first).shape
check("1.122: while it waits for the answer, the pictures are big (960 wide) with the camera's own shape (1080 x 720 here)",
      _shape[1] == 960 and _shape[0] == 640, _shape)
_a = _rv.answer(_pend["id"], "failed", ["warping", "spaghetti", "made-up"], 1000.0 + 60 * 61)["answer"]
_shape = _core.cv2.imread(_first).shape
check("1.122: answered: made 320 wide (what the learning needs), marked small", _shape[1] == 320 and _shape[0] == 213 and _rv.load(_pend["id"]).get("small") is True, _shape)
check("1.103: the answer: failed, the known kinds in their order, from when", _a["outcome"] == "failed" and _a["problems"] == ["spaghetti", "warping"] and _a["failed_at"] == 1000.0 + 60 * 61, _a)
check("... answered: no longer asked", _rv.pending(1000.0 + 131 * 61) is None)
_rv.observe("printing", "big.gcode", 15000.0)
_rv.add_frame(fakes.frame(), 15010.0, {"progress": 1.0})
_big = _rv.current["id"]
_rv.observe("complete", "", 15000.0 + 600)
_rv.observe("printing", "next.gcode", 16000.0)
_bigpic = os.path.join(_rv_root, _big, "0001.jpg")
check("1.122: a print never answered: its pictures made small when the next print starts", _core.cv2.imread(_bigpic).shape[1] == 320 and _rv.load(_big).get("small") is True)
_rv.observe("complete", "", 16100.0)
_rv.observe("printing", "short.gcode", 20000.0)
_rv.observe("cancelled", "", 20060.0)
check("1.103: a print of one minute (a test, a quick cancel): not asked about", _rv.pending(20070.0) is None)
_rv.configure(False)
_rv.observe("printing", "off.gcode", 30000.0)
check("1.103: the question switched off: nothing opened, nothing asked", _rv.current is None and _rv.pending(30010.0) is None)
_rv2 = _pr.PrintReviews(_rv_root, _core.cv2)
_rv2.observe("printing", "x.gcode", 40000.0)
_rv3 = _pr.PrintReviews(_rv_root, _core.cv2)
_rv3.observe("printing", "x.gcode", 40100.0)
check("1.103: the service restarts during the print: the same review goes on", _rv3.current and _rv3.current["id"] == _rv2.current["id"])

# the routes, with the alarms of the print judged by the answer
_rvb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"formato": 1, "values": {"enabled": False}})
_rvc = _rvb.app.test_client()
_t0 = time.time() - 3600
_rvb.reviews.observe("printing", "benchy.gcode", _t0)
_rvb.reviews.add_frame(fakes.frame(), _t0 + 10, {"progress": 1.0})
_rvb.reviews.observe("complete", "", _t0 + 1800)
for _k, _when in enumerate((_t0 + 600, _t0 + 1200)):
    _rvb.record_alert({"outcome": "analysed", "action": "CONTINUE", "filename": "benchy.gcode", "trigger_time": _when})
    time.sleep(1.05)
_rvb.record_alert({"outcome": "analysed", "action": "CONTINUE", "filename": "other.gcode", "trigger_time": _t0 + 900})
_g = _rvc.get("/api/print/review").get_json()
check("1.103: GET /api/print/review: the print just ended, its pictures, the kinds of problem", _g["ok"] and _g["review"]["file"] == "benchy.gcode" and _g["review"]["thumbs"] and "spaghetti" in _g["problems"], _g)
_r = _rvc.get("/api/print/review/%s/%d.jpg" % (_g["review"]["id"], _g["review"]["thumbs"][0]["n"]))
check("... its picture (jpeg); a strange name: 404", _r.status_code == 200 and _r.data[:2] == b"\xff\xd8" and _rvc.get("/api/print/review/..%2Fx/1.jpg").status_code == 404)
_r.close()
_p = _rvc.post("/api/print/review/" + _g["review"]["id"], json={"outcome": "ok"}).get_json()
_labels = {e.get("filename"): [] for e in _rvb.read_alert_history(40)}
for e in _rvb.read_alert_history(40):
    _labels[e.get("filename")].append(e.get("label"))
check("1.103: «went fine»: the alarms of that print not judged yet become false alarms (the other print's stay)",
      _p["ok"] and _p["alarms_marked"] == 2 and _labels["benchy.gcode"] == ["false", "false"] and _labels["other.gcode"] == [None], (_p, _labels))
check("... and it is no longer asked about", _rvc.get("/api/print/review").get_json()["review"] is None)
check("1.103: a wrong answer: 400; an unknown print: 404", _rvc.post("/api/print/review/" + _g["review"]["id"], json={"outcome": "maybe"}).status_code == 400
      and _rvc.post("/api/print/review/20200101-000000-x", json={"outcome": "ok"}).status_code == 404)
_rvc.post("/api/backend/config", json={"values": {"print_review": False}})
check("1.103: «Don't ask again» (print_review off): the service stops asking", _rvb.reviews.enabled is False and _rvc.get("/api/print/review").get_json()["enabled"] is False)

print("== 1.106: the local model in the monitor")
_lb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"formato": 1, "values": {"enabled": False}})
_lc = _lb.app.test_client()
_g = _lc.get("/api/local_model").get_json()
check("1.114: KlippEye's own model (models/base/) is loaded when there is none of yours", _g["ok"] and _g["available"] is True and _g["source"] == "base"
      and _g["version"] == json.load(open(os.path.join(ROOT, "models", "base", "model.json")))["version"], _g)
_s, _e = _lb.local_ai.model.predict(fakes.frame())
check("... it rates a camera picture (a score from 0 to 1, its embedding)", 0.0 <= _s <= 1.0 and _e is not None and len(_e) == 1024, (_s, None if _e is None else len(_e)))
_levels = json.load(open(os.path.join(ROOT, "models", "base", "model.json"))).get("levels")
if _levels:
    check("1.130: the model's own levels («in doubt», «sure») are used while the settings are the defaults",
          (_lb.detector.local_doubt, _lb.detector.local_sure) == (_levels["doubt"], _levels["sure"]) and _g["levels"]["from_model"] is True, (_g.get("levels"), _levels))
    _lc.post("/api/backend/config", json={"values": {"local_doubt": 40, "local_sure": 90}})
    check("... values chosen by the person win", (_lb.detector.local_doubt, _lb.detector.local_sure) == (40, 90)
          and _lc.get("/api/local_model").get_json()["levels"]["from_model"] is False)
    _lc.post("/api/backend/config", json={"values": {"local_doubt": 35, "local_sure": 80}})
    check("... back to the defaults: the model's again", (_lb.detector.local_doubt, _lb.detector.local_sure) == (_levels["doubt"], _levels["sure"]))
_lb.LOCAL_MODEL_BASE_DIR = tmp()     # from here on: as if KlippEye had no model of its own
_lc.post("/api/local_model", json={"reload": True})
_g = _lc.get("/api/local_model").get_json()
check("1.106: no model in models/base or the data folder: none in use, the monitor as before", _g["ok"] and _g["available"] is False, _g)
check("1.130: without a model the levels are the settings' (35 %, 80 %)", _g["levels"]["model"] is None and (_lb.detector.local_doubt, _lb.detector.local_sure) == (35, 80), _g["levels"])
_det = _lb.detector
_frame = fakes.frame()
_lb.AI_CONFIG_PATH = os.path.join(tmp(), "ai.json")
json.dump({"api_key": "k" * 30, "provider": "groq"}, open(_lb.AI_CONFIG_PATH, "w"))   # an online AI that can be asked
check("... without a model: an alarm of the motion detection asks the online AI, no alarm does not",
      _det._local_look(_frame, 1000.0, True) is True and _det.local_state["why"] == "motion" and _det._local_look(_frame, 1003.0, False) is False)


class _FakeModel:
    version, threshold, size, info = "test-1", 0.5, 96, {"trained_on": {"pictures": 10}}

    def __init__(self, scores):
        self.scores = list(scores)

    def predict(self, frame):
        return self.scores.pop(0) if self.scores else 0.0, None


def _with_scores(scores):
    _lb.local_ai.model, _lb.local_ai.source = _FakeModel(scores), "base"
    _det.local_state = {}
    _det.cooldown_until = 0


_det.local_every, _det.local_doubt, _det.local_sure, _det.local_filter = 15, 35, 80, True
_with_scores([0.10])
check("1.106: an alarm of the motion detection, the local model at 10% (below «in doubt»): the online AI is not asked",
      _det._local_look(_frame, 2000.0, True) is False and _det.local_state.get("filtered") == 1 and _det.local_state["score"] == 10.0)
_with_scores([0.50])
check("... at 50%: asked, with the local model's opinion", _det._local_look(_frame, 2000.0, True) is True and _det.local_state["why"] == "motion+local")
_det.local_filter = False
_with_scores([0.10])
check("... «only if in doubt» off: asked even at 10%", _det._local_look(_frame, 2000.0, True) is True)
_det.local_filter = True
_with_scores([0.9, 0.9])
_first = _det._local_look(_frame, 3000.0, False)
_skip = _det._local_look(_frame, 3005.0, False)   # not due yet (every 15 s): no look
_second = _det._local_look(_frame, 3015.0, False)
check("1.106: by itself every 15 s; two sure looks in a row (90%): the online AI is asked without an alarm, the monitor then rests",
      _first is False and _skip is False and _second is True and _det.local_state["why"] == "local_sure" and _det.local_state["checks"] == 2 and _det.cooldown_until > 3015.0,
      (_first, _skip, _second, _det.local_state))
_with_scores([0.5, 0.5, 0.5])
_r = [_det._local_look(_frame, 4000.0 + 15 * k, False) for k in range(3)]
check("... three doubtful looks in a row (50%): asked at the third", _r == [False, False, True] and _det.local_state["why"] == "local_doubt", _r)
_with_scores([0.5, 0.1, 0.5, 0.5])
_r = [_det._local_look(_frame, 5000.0 + 15 * k, False) for k in range(4)]
check("... a calm look in between starts the count again", _r == [False, False, False, False], _r)
_det.print_real_at = 5500.0   # 1.132: the print really started 100 s ago
_with_scores([0.5, 0.5, 0.5, 0.5])
_r = [_det._local_look(_frame, 5600.0 + 15 * k, False) for k in range(4)]
check("1.132: in the first minutes of the print, doubtful looks alone do not ask", _r == [False] * 4 and _det.local_state["early"] is True, _r)
_with_scores([0.9, 0.9, 0.9])
_r = [_det._local_look(_frame, 5600.0 + 15 * k, False) for k in range(3)]
check("... sure looks: three in a row instead of two", _r == [False, False, True] and _det.local_state["why"] == "local_sure", _r)
_with_scores([0.5])
check("... an alarm of the motion detection with a doubt is asked as before", _det._local_look(_frame, 5700.0, True) is True)
_with_scores([0.9, 0.9])
_r = [_det._local_look(_frame, 5500.0 + _lb.LOCAL_WARMUP_S + 15 * k, False) for k in range(2)]
check("... after the first minutes: two sure looks again", _r == [False, True] and _det.local_state["early"] is False, _r)
_det.print_real_at = None
_lb.AI_CONFIG_PATH = os.path.join(tmp(), "ai.json")   # no key at all: no online AI can answer
_with_scores([0.95, 0.95, 0.95])
_r = [_det._local_look(_frame, 6000.0 + 15 * k, False) for k in range(3)]
_la = _det.last_analysis or {}
check("1.164.0: no online AI can answer (no key): three sure looks propose a pause by themselves, with no switch (an alarm written)",
      _r == [False, False, False] and (_la.get("analysis") or {}).get("action") == "PAUSE" and (_la.get("analysis") or {}).get("local_only") is True
      and (_lb.read_alert_history() or [{}])[0].get("outcome") == "local model", (_r, _la))
check("1.141.0: the proposal says why no online AI judged: «unavailable» (a service that cannot answer)", (_la.get("analysis") or {}).get("local_reason") == "unavailable", _la)
_det.ai_online = False
_with_scores([0.95, 0.95, 0.95])
[_det._local_look(_frame, 9000.0 + 15 * k, False) for k in range(3)]
check("... and «off» (the online AI switched off)", ((_det.last_analysis or {}).get("analysis") or {}).get("local_reason") == "off", _det.last_analysis)
_det.ai_online = True
_det.last_analysis = None
_det.local_enabled = False
_with_scores([0.95])
check("1.106: «Use the local model» off: as without a model", _det._local_look(_frame, 8000.0, True) is True and _det.local_state.get("checks") is None)
_det.local_enabled = True
print("== 1.119: the local model alone (the online AI switched off)")
_lb.AI_CONFIG_PATH = os.path.join(tmp(), "ai.json")
with open(_lb.AI_CONFIG_PATH, "w") as _f:
    json.dump({"keys": {"groq": "gsk_" + "x" * 40}}, _f)   # a key is there: only the switch keeps the AI offline
_det.ai_online = False
_with_scores([0.5])
check("1.119: online AI off: an alarm of the motion detection with the model in doubt does not ask the online AI",
      _det._local_look(_frame, 10000.0, True) is False and _det._online_ai_usable() is False)
_det.last_analysis = None
_with_scores([0.95, 0.95, 0.95])
_r = [_det._local_look(_frame, 11000.0 + 15 * k, False) for k in range(3)]
_la = _det.last_analysis or {}
check("... three sure looks propose a pause by themselves, also with «stop on the local model alone» off, and the text does not speak of an online AI",
      _r == [False, False, False] and (_la.get("analysis") or {}).get("action") == "PAUSE" and "online" not in (_la.get("analysis") or {}).get("summary", ""), (_r, _la))
_det.last_analysis = None
_with_scores([0.95, 0.95, 0.95])
_det.cooldown_until = 20000.0
[_det._local_look(_frame, 12000.0 + 15 * k, False) for k in range(3)]
check("... not while the monitor rests after an alarm", _det.last_analysis is None)
_det.local_enabled = False
_with_scores([0.95])
check("... without the local model (or switched off) an alarm of the motion detection asks nobody", _det._local_look(_frame, 13000.0, True) is False)
_det.local_enabled = True
_r = _lc.post("/api/print/analyze")
check("... the analysis by hand is refused (409) and says why", _r.status_code == 409 and _r.get_json().get("online_off") is True, (_r.status_code, _r.get_json()))
_det.ai_online = True
_det.cooldown_until = 0
_spec = {s["key"]: s for s in _lc.get("/api/backend/config").get_json()["spec"]}
check("1.119: «Use the online AI» is a setting of the AI group, on by default", _spec.get("ai_online", {}).get("group") == "ia" and _spec["ai_online"]["default"] is True)
_p = _lb.build_ai_prompt(12, "printing", "x.gcode", 40, 210, None, "en", {"score": 91, "why": "local_sure"})
_p2 = _lb.build_ai_prompt(12, "printing", "x.gcode", 40, 210, None, "en", {"score": 55, "why": "motion+local"})
check("1.106: the prompt tells the online AI the local model's rating (asked by it, or with an alarm of the motion detection)",
      "rates this picture 91% likely" in _p and "change that stays" not in _p and "change that stays" in _p2 and "55% likely" in _p2)
_with_scores([0.4])
_det._local_look(_frame, 9000.0, False)
_g = _lc.get("/api/local_model").get_json()
check("1.106: GET /api/local_model: the model in use (KlippEye's), its version, its last look", _g["available"] and _g["source"] == "base" and _g["version"] == "test-1" and _g["last"]["checks"] >= 1, _g)
_g = _lc.post("/api/local_model", json={"reload": True}).get_json()
check("... POST reload: the folders read again (none there: none in use)", _g["available"] is False, _g)
_names = [s["key"] for s in _lc.get("/api/backend/config").get_json()["spec"] if s.get("group") == "local"]
check("1.106: the local model's settings, in their own group (1.107: and learning from this printer)",
      _names == ["local_enabled", "local_filter", "local_every", "local_doubt", "local_sure", "personal_learning"], _names)

print("== 1.107: the local model's personal layer")
_g = _lc.get("/api/local_model").get_json()
check("1.107: GET /api/local_model has the personal layer: off at first, not trained, what it needs",
      _g["personal"]["enabled"] is False and _g["personal"]["trained"] is False and _g["personal"]["needed"] == {"failed": 5, "fine": 20}, _g.get("personal"))
_r = _lc.post("/api/local_model/personal", json={"train": True})
check("... «learn now» without a local model: refused, said", _r.status_code == 409 and "no local model" in _r.get_json()["error"], _r.get_json())


class _EmbedModel(_FakeModel):
    def predict(self, frame):
        score, _ = super().predict(frame)
        return score, [1.0] + [0.0] * 7


_lb.local_ai.model, _lb.local_ai.source = _EmbedModel([0.2, 0.2]), "base"
_lb.personal.layer = {"version": "test-1", "w": _lb.np.array([8.0] + [0.0] * 7), "b": 0.0, "weight": 0.5}
_det.local_state, _det.cooldown_until = {}, 0
_det._local_look(_frame, 9500.0, False)
_off = _det.local_state["score"]
_trained_on = []
_train_later = _lb.train_personal_later
_lb.train_personal_later = lambda why="": _trained_on.append(why)   # (no real training here: it would remove the layer above)
_lc.post("/api/backend/config", json={"personal_learning": True})
_lb.train_personal_later = _train_later
_det.local_state = {}
_det._local_look(_frame, 9600.0, False)
_on = _det.local_state["score"]
check("1.107: switched on, the personal layer's rating is blended with the base model's (off: the base model's alone)",
      _lb.personal.enabled is True and _off == 20.0 and abs(_on - 59.98) < 0.1, (_off, _on))
check("... switching it on starts a training", _trained_on == ["switched on"], _trained_on)
_lb.personal.layer = None
_r = _lc.get("/api/local_model/personal/export")
import zipfile as _zf
import io as _io
_zip = _zf.ZipFile(_io.BytesIO(_r.data))
check("1.107: export: a zip with the labels (no examples yet: none)", _r.status_code == 200 and _r.mimetype == "application/zip"
      and json.loads(_zip.read("labels.json"))["pictures"] == {}, _r.status_code)
_r = _lc.post("/api/local_model/personal/import", data=b"not a zip")
check("... import of something else: refused", _r.status_code == 400 and "KlippEye" in _r.get_json()["error"], _r.get_json())
_buf = _io.BytesIO()
with _zf.ZipFile(_buf, "w") as _z:
    _z.writestr("00000.jpg", _lb.cv2.imencode(".jpg", _frame)[1].tobytes())
    _z.writestr("labels.json", json.dumps({"format": 1, "printer": "other", "pictures": {"00000.jpg": 1}}))
_r = _lc.post("/api/local_model/personal/import", data={"file": (_io.BytesIO(_buf.getvalue()), "examples.zip")}, content_type="multipart/form-data")
check("... import of another printer's export: its pictures added, listed", _r.status_code == 200 and _r.get_json()["imported"] == 1
      and _r.get_json()["personal"]["imported"][0]["printer"] == "other" and _r.get_json()["personal"]["have"]["failed"] == 1, _r.get_json())
_r = _lc.post("/api/local_model/personal", json={"forget_imported": True}).get_json()
check("... removed again", _r["personal"]["imported"] == [] and _r["personal"]["have"]["failed"] == 0, _r)

print("== 1.124: OpenCV and the local model help each other")
check("1.124: two boxes about the same place, or not", _lb.same_place((0.1, 0.1, 0.1, 0.1), (0.12, 0.1, 0.08, 0.12)) and not _lb.same_place((0.1, 0.1, 0.1, 0.1), (0.5, 0.1, 0.1, 0.1))
      and not _lb.same_place(None, (0.1, 0.1, 0.1, 0.1)))
check("1.124: a close look: a square around the box, with a margin, inside the picture",
      _lb.crop_rect((0.4, 0.4, 0.1, 0.1), 1000, 500) == (350, 125, 550, 325) and _lb.crop_rect((0.95, 0.9, 0.05, 0.1), 1000, 500) == (850, 350, 1000, 500)
      and _lb.crop_rect(None, 1000, 500) is None, (_lb.crop_rect((0.4, 0.4, 0.1, 0.1), 1000, 500), _lb.crop_rect((0.95, 0.9, 0.05, 0.1), 1000, 500)))
_lb.personal.layer = None
_det.local_enabled, _det.local_filter, _det.local_doubt, _det.local_sure, _det.local_every = True, True, 35, 80, 15
_det.change_box, _det.change_at = None, None
_with_scores([0.2])
_views = _det.local_views(_frame, 100.0)
check("... no calibration, no change seen: the local model looks at the whole picture only", [n for n, _ in _views] == ["whole"], [n for n, _ in _views])
_det.change_box, _det.change_at = (0.1, 0.1, 0.1, 0.1), 100.0
_views = _det.local_views(_frame, 100.0)
check("... a change seen by OpenCV: also a closer look at it (a square crop of the picture)",
      [n for n, _ in _views] == ["whole", "change"] and _views[1][1].shape[0] == _views[1][1].shape[1] < _frame.shape[0], [(n, v.shape) for n, v in _views])
check("... forgotten after 5 minutes", [n for n, _ in _det.local_views(_frame, 100.0 + _lb.LOCAL_CHANGE_MEMORY_S + 1)] == ["whole"])
_det._bed_box = lambda z=None: (0.15, 0.36, 0.70, 0.61)   # 1.130: a calibrated camera: where the bed is
_views = _det.local_views(_frame, 100.0)
_fh, _fw = _frame.shape[:2]
check("1.130: a calibrated camera: the bed instead of the whole picture (the frame and the cables around it look like tangles)",
      [n for n, _ in _views] == ["bed", "change"] and abs(_views[0][1].shape[1] - 0.70 * 1.08 * _fw) <= 2 and abs(_views[0][1].shape[0] - 0.61 * 1.08 * _fh) <= 2,
      [(n, v.shape) for n, v in _views])
check("... the bed's view is not squared, with a small margin; almost the whole picture or nothing: no bed view",
      _lb.bed_rect((0.1, 0.2, 0.5, 0.4), 1000, 500) == (80, 92, 620, 308) and _lb.bed_rect((0.0, 0.0, 1.0, 1.0), 1000, 500) is None
      and _lb.bed_rect(None, 1000, 500) is None and _lb.bed_rect((0.5, 0.5, 0.01, 0.01), 1000, 500) is None, _lb.bed_rect((0.1, 0.2, 0.5, 0.4), 1000, 500))
_saved_box = _lb.detector._bed_box
_lb.detector._bed_box = lambda z=None: (0.1, 0.2, 0.3, 0.4 + (0.1 if z is None else z / 100.0))   # taller with the nozzle's height
check("1.132.1: the personal layer's view is the bed alone, whatever the height the last print ended at (no training again at each restart)",
      _lb.personal_view() == (0.1, 0.2, 0.3, 0.4), _lb.personal_view())
_v_bed = _lb.memory_version()
_lb.detector._bed_box = lambda z=None: (0.2, 0.2, 0.3, 0.4)   # the camera calibrated again: another view
_v_other = _lb.memory_version()
_lb.detector._bed_box = lambda z=None: None                   # no calibration: the whole picture
check("1.132.2: the false alarms' embeddings belong to the model and the view (a new calibration: described again)",
      _v_bed == _lb.local_ai.model.version + "|0.100,0.200,0.300,0.400" and _v_other != _v_bed and _lb.memory_version() == _lb.local_ai.model.version,
      (_v_bed, _v_other, _lb.memory_version()))
_lb.detector._bed_box = _saved_box
_det._bed_box = lambda z=None: None
_with_scores([0.10, 0.70])
check("... the highest of the looks counts, and which one gave it", _det.local_judge(_frame, 100.0) == (70.0, {"whole": 10.0, "change": 70.0}, "change"))
_with_scores([0.10] * 9)
_det.local_state = {"at": 1000.0, "next": 2000.0}
_det.change_box, _det.change_at = (0.1, 0.1, 0.1, 0.1), 1010.0
_det._local_look(_frame, 1010.0, False)
_c1 = _det.local_state.get("checks")
_det.change_at = 1014.0   # the same change, seen again at the next check
_det._local_look(_frame, 1014.0, False)
_c2 = _det.local_state.get("checks")
_det.change_box, _det.change_at = (0.6, 0.5, 0.1, 0.1), 1017.0   # a change in another place
_det._local_look(_frame, 1017.0, False)
check("1.124: a new change seen by OpenCV: the local model looks at once (not 15 s later), once for that change; again for one elsewhere",
      _c1 == 1 and _c2 == 1 and _det.local_state.get("checks") == 2, (_c1, _c2, _det.local_state))
_with_scores([0.5, 0.5])
_det.local_state = {}
_det.change_box, _det.change_at = None, None
_det._local_look(_frame, 3000.0, False)
check("1.124: a doubtful look (50%): for a minute the motion detection raises an alarm sooner",
      _det.local_state.get("doubt_until") == 3000.0 + _lb.LOCAL_BOOST_S and _det.local_state.get("peak") == 50.0, _det.local_state)
_det.score_threshold, _det.trigger_threshold = 2.5, 3
_det.boost = True
_boosted = _det.limits()
_det.boost = False
check("... the threshold at 60% and one suspicious check fewer (never below one)", _boosted == (1.5, 2) and _det.limits() == (2.5, 3), _boosted)
# 1.133.1: with the part hidden by the toolhead, a change outside it above the threshold in use (lowered by the doubt) counts
import monitor_core as _mcz
_jz = _mcz.FrameJudge()
_jz.verbose, _jz.persist_checks, _jz.boost = False, 1, True
_th = _np.zeros((360, 540), _np.uint8)
_th[0:60, 0:65] = 255  # 2.0% of the bed changed, outside the part: above 1.5 (boosted), below 2.5
_part = _np.zeros((360, 540), _np.uint8)
_part[200:260, 200:260] = 255
_keep = 255 - _part  # the toolhead hides the whole part
_zs = _jz._zone_score(_th, _keep, (_np.full((360, 540), 255, _np.uint8), _np.zeros((360, 540), _np.uint8), _part))
check("1.133.1: part hidden, the local model in doubt: 2% outside the part counts (the lowered threshold), not «no answer»", _zs is not None and abs(_zs - 2.006) < 0.01, _zs)
_det.stats["peak_score"] = 7.5
_det.in_print = False
_det._follow_print("printing")
check("1.124: a new print: the highest scores and the doubts start again", _det.stats["peak_score"] == 0 and "peak" not in _det.local_state and "doubt_until" not in _det.local_state)
_r = _lc.post("/api/backend/config", json={"values": {"local_doubt": 90}})
check("1.124: «in doubt» above «sure» is refused", _r.status_code == 400 and "local_doubt" in _r.get_json()["errors"], _r.get_json())
_r = _lc.post("/api/backend/config", json={"values": {"local_doubt": 50, "local_sure": 60}})
check("... both changed together, in order: taken", _r.status_code == 200, _r.get_json())
_lc.post("/api/backend/config/reset", json={"keys": ["local_doubt", "local_sure"]})
_lb.camera_frame = lambda timeout=5: _frame
_with_scores([0.42])
_det.change_box, _det.change_at = None, None
_r = _lc.post("/api/local_model", json={"test": True})
check("1.124: «Try now»: the local model on the camera's picture, with its thresholds", _r.status_code == 200 and _r.get_json()["score"] == 42.0
      and _r.get_json()["views"] == {"whole": 42.0} and _r.get_json()["doubt"] == 35, _r.get_json())
_lb.local_ai.model = None
_r = _lc.post("/api/local_model", json={"test": True})
check("... without a model: said so", _r.status_code == 409 and _r.get_json()["error"], _r.get_json())
_s = _lc.get("/api/print/detector/status").get_json()
check("1.124: the status says whether the local model is there, and the highest OpenCV score", _s["local_available"] is False and "peak_score" in _s["stats"], _s)

print("== 1.125: the purge is hidden, false alarms are learned live")
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import purge_marks as _pm  # noqa: E402
_bed = np.zeros((360, 540), np.uint8)
cv2.rectangle(_bed, (40, 40), (500, 320), 255, -1)
_part = np.zeros((360, 540), np.uint8)
cv2.rectangle(_part, (220, 140), (320, 240), 255, -1)
_empty = np.full((720, 1080, 3), 80, np.uint8)
_purged = _empty.copy()
cv2.line(_purged, (300, 600), (700, 600), (220, 220, 220), 6)        # a purge line in front of the part
cv2.rectangle(_purged, (440, 280), (640, 480), (200, 200, 200), -1)  # the part's first layer
_marks = _pm.find(cv2, np, _empty, _purged, _bed, _part)
check("1.125: the purge line is found on the bed, the part's first layer is not", _marks is not None and int((_marks[140:240, 220:320] > 0).sum()) == 0
      and _marks[300, 250] > 0, None if _marks is None else _pm.share(np, _marks, _bed))
check("... a change of the light is not taken for a purge", _pm.find(cv2, np, _empty, np.full((720, 1080, 3), 130, np.uint8), _bed, _part) is None)
_covered = _pm.cover(cv2, np, _purged, _empty, _marks)
check("... the local model sees the line covered by the empty bed, the part as it is", int(_covered[600, 500, 0]) == 80 and int(_covered[380, 540, 0]) == 200 and int(_purged[600, 500, 0]) == 220)
_det.purge = {"before": _empty, "marks": _marks, "done": True}
_seen = []
_lb.local_ai.model = type("M", (), {"version": "test-1", "predict": lambda self, f: (_seen.append(int(f[600, 500, 0])), (0.1, None))[1]})()
_det.change_box, _det.change_at = None, None
_det.local_judge(_purged, 100.0)
check("... and the local model gets the covered picture", _seen[:1] == [80], _seen)
_det.in_print = False
_det._follow_print("printing")
check("... a new print forgets the purge of the last one", _det.purge is None)
_det.purge = None


class _VecModel:
    version, threshold, size, info = "test-1", 0.5, 96, {"trained_on": {"pictures": 10}}

    def __init__(self, looks):
        self.looks = list(looks)

    def predict(self, frame):
        return self.looks.pop(0) if self.looks else (0.0, None)


_rng = np.random.default_rng(7)
_scene = _rng.normal(size=1024)
_lb.false_memory.forget()
_lb.false_memory.add(_scene, 70, "person", "20261114-001000", "test-1")
_lb.personal.layer = None
_lb.local_ai.model = _VecModel([(0.74, _scene + _rng.normal(scale=0.15, size=1024))] * 3)
_det.local_state, _det.cooldown_until = {}, 0
_det.local_enabled, _det.ai_online, _det.local_doubt, _det.local_sure = True, True, 35, 80
_det.change_box, _det.change_at = None, None
for _t in (5000.0, 5015.0, 5030.0):
    _asked = _det._local_look(_frame, _t, False)
check("1.125: a scene the person marked as a false alarm: three looks at 74% are no doubt (no question, no boost)",
      not _asked and _det.local_state.get("doubt_run") == 0 and (_det.local_state.get("known") or {}).get("source") == "person"
      and _det.local_state.get("known_looks") == 3 and "doubt_until" not in _det.local_state, _det.local_state)
_lb.local_ai.model = _VecModel([(0.95, _scene)])
_det._local_look(_frame, 5045.0, False)
check("... the same scene much worse (95%, more than 15 points above): it counts again", _det.local_state.get("doubt_run") == 1 and _det.local_state.get("sure_run") == 1
      and _det.local_state.get("known") is None, _det.local_state)
_lb.local_ai.model = _VecModel([(0.74, _rng.normal(size=1024))])
_det._local_look(_frame, 5060.0, False)
check("... another scene at 74%: a doubt as before", _det.local_state.get("doubt_run") == 2, _det.local_state)

# the person's label teaches it, «right» forgets it
_lb.false_memory.forget()
_pic = os.path.join(tempfile.mkdtemp(), "alarm.jpg")
cv2.imwrite(_pic, _frame)
_alarm = _lb.record_alert({"outcome": "local model", "action": "PAUSE", "confidence": 82, "summary": "spaghetti?"}, _pic)
_other = _rng.normal(size=1024)
_lb.local_ai.model = _VecModel([(0.82, _other)])
_r = _lc.post("/api/print/alerts/%s/label" % _alarm["id"], json={"label": "false"})
check("1.125: «false alarm» on an alarm of the local model: it learns that scene (the person's, kept)", _r.status_code == 200
      and _lb.false_memory.info("test-1") == {"person": 1, "online": 0}, (_r.get_json(), _lb.false_memory.info()))
check("... with the alarm's score", _lb.false_memory.match(_other, 90, "test-1") is not None and _lb.false_memory.match(_other, 99, "test-1") is None)
_lb.local_ai.model = _VecModel([(0.82, _other)])
_lc.post("/api/print/alerts/%s/label" % _alarm["id"], json={"label": "right"})
check("... marked «right» after all: forgotten", _lb.false_memory.info("test-1") == {"person": 0, "online": 0}, _lb.false_memory.info())
_lb.local_ai.model = _VecModel([(0.82, _other)])
_lc.post("/api/print/alerts/%s/label" % _alarm["id"], json={"label": "false"})
_g = _lc.get("/api/local_model").get_json()
check("1.125: the local model's page says how many false alarms it learned", (_g.get("false_alarms") or {}).get("person") == 1, _g.get("false_alarms"))
_kept = os.path.join(_lb.DATA_DIR, "personal", "false_alarms", "%s.jpg" % _alarm["id"])
check("1.125: a small copy of the marked picture is kept apart (not in the recordings): for a new base model", os.path.isfile(_kept)
      and cv2.imread(_kept).shape[1] <= 320, _kept)
_newer = _rng.normal(size=1024)
_lb.local_ai.model = _VecModel([(0.82, _newer)])
_lb.local_ai.model.version = "test-2"
_lb.refresh_false_alarms()
check("... a new base model: the person's false alarm described again from it, still known", _lb.false_memory.info("test-2") == {"person": 1, "online": 0}
      and _lb.false_memory.match(_newer, 80, "test-2") is not None, _lb.false_memory.items)
_r = _lc.post("/api/local_model", json={"forget_false_alarms": True})
check("... «Forget» empties it, the small pictures too", _r.get_json().get("forgotten") == 1 and _lb.false_memory.info() == {"person": 0, "online": 0}
      and not os.path.isfile(_kept), _r.get_json())

# the online AI's «fine» teaches it for a while
post, calls = _chain_post({"groq": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.false_memory.forget()
b_ai.detector.local_doubt = 35
b_ai.detector.call_ai_analysis(cur, prev, 60, local={"score": 72.0, "why": "local_doubt", "vector": _scene, "model": "test-1"})
check("1.125: the online AI answers «fine» to a doubt of the local model: that scene is learned (online, for some hours)",
      b_ai.false_memory.info("test-1") == {"person": 0, "online": 1} and b_ai.false_memory.items[-1]["until"] is not None, b_ai.false_memory.items)
b_ai.false_memory.forget()
b_ai.detector.call_ai_analysis(cur, prev, 60, local={"score": 20.0, "why": None, "vector": _scene, "model": "test-1"})
check("... not when the local model had no doubt (20%)", b_ai.false_memory.info("test-1") == {"person": 0, "online": 0})
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.false_memory.forget()
b_ai.detector.local_doubt = 35
b_ai.detector.call_ai_analysis(cur, prev, 60, local={"score": 95.0, "why": "local_sure", "vector": _scene, "model": "test-1"})
check("1.132.4: a stop the second look did not confirm is no «fine» to learn: the first look saw a problem there",
      (b_ai.detector.last_analysis.get("analysis") or {}).get("original_action") == "PAUSE" and b_ai.false_memory.info("test-1") == {"person": 0, "online": 0},
      (b_ai.detector.last_analysis.get("analysis"), b_ai.false_memory.info()))
_lb.local_ai.model = None

print("== 1.144.0: false-alarm memory, recordings")
class _VecModel:
    version = "test-v"
    def predict(self, f):
        return 0.1, np.arange(4, dtype=np.float32) + float(f[0, 0, 0])
_lb.local_ai.model, _lb.local_ai.source = _VecModel(), "base"
_det.local_vec = "the monitor's"
_got, _vec = _det.local_look(_frame, 100.0)
check("1.144.0: the local look gives its vector back and leaves the monitor's own alone (a web request cannot change it)",
      _got is not None and _vec is not None and len(_vec) == 4 and _det.local_vec == "the monitor's" and _det.local_judge(_frame, 100.0) == _got, (_got, _vec, _det.local_vec))
_lb.local_ai.model = None

_sb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"formato": 1, "values": {"enabled": False}})
_sc = _sb.app.test_client()
_T = time.time() - 4 * 3600
_sb.reviews.observe("printing", "long.gcode", _T)
_sb.reviews.add_frame(fakes.frame(), _T + 10, {"progress": 1.0})
_sb.reviews.observe("complete", "", _T + 10800)
_rid = _sb.reviews.pending(_T + 10900)["id"] if _sb.reviews.pending(_T + 10900) else None
for _name, _a, _b in (("A", _T, _T + 7200), ("B", _T + 7200, _T + 10800)):   # a restart 2 h into the print
    _id = time.strftime("%Y%m%d-%H%M%S", time.localtime(_a)) + "-long_part"
    os.makedirs(os.path.join(_sb.recorder.root, _id))
    json.dump({"id": _id, "file": "long.gcode", "started": _a, "ended": _b, "end_state": "x", "frames": 1, "bytes": 1, "release": "1", "config": {},
               "label": {"outcome": None, "failed_at": None}, "truncated": False, "live_triggers": [], "alerts": [], "cpu": {}},
              open(os.path.join(_sb.recorder.root, _id, "session.json"), "w"))
_ids = _sb.recorder.ids()
_r = _sc.post("/api/print/review/" + _rid, json={"outcome": "failed", "failed_at": _T + 9000})
_la = [_sb.recorder.load(i)["label"] for i in _ids]
check("1.144.0: «failed at 2.5 h» on a print split by a restart: the part before is fine, the part with the moment is failed",
      _r.status_code == 200 and len(_ids) == 2 and _la[0]["outcome"] == "ok" and _la[1]["outcome"] == "failed" and abs(_la[1]["failed_at"] - (_T + 9000)) < 1, (_r.status_code, _la))

_rr = _rec.Recorder(os.path.join(tmp(), "recordings"), _core.cv2)
os.makedirs(os.path.join(_rr.root, "20261101-100000-old"))
json.dump({"id": "20261101-100000-old", "started": 1, "ended": 2}, open(os.path.join(_rr.root, "20261101-100000-old", "session.json"), "w"))
_real_rmtree = _rec.shutil.rmtree
_rec.shutil.rmtree = lambda *a, **k: (time.sleep(0.6), _real_rmtree(*a, **k))[1]
_t = time.time()
_rr.delete("20261101-100000-old")
_took = time.time() - _t
check("1.144.0: deleting a recording under the recorder's lock only renames it (took %.2f s); the files go in a thread" % _took,
      _took < 0.3 and _rr.ids() == [], _took)
time.sleep(0.9)
_rec.shutil.rmtree = _real_rmtree
check("... and nothing is left behind", os.listdir(_rr.root) == [], os.listdir(_rr.root))

print("== 1.152.0: MQTT and the monitor's settings")
_sent2, _answers = [], [{"print_stats": {"state": "printing", "print_duration": 600}, "display_status": {"progress": 0.4}, "webhooks": {"state": "ready"}}, None, None]


class _Rec:
    connected = True

    def publish(self, topic, payload, retain=False):
        _sent2.append((topic, payload))
        return True


_b2 = _mb.Bridge(_mb.clean({"enabled": True, "host": "broker.local", "discovery": False}), lambda objects: _answers.pop(0), lambda: {}, lambda: [], None, None, lambda: {}, node="raspberrypi")
_b2.client, _b2.lights_at = _Rec(), 1e18
_b2.tick()
_n = len(_sent2)
_b2.tick()
_b2.tick()
_off = [(t, p) for t, p in _sent2[_n:]]
check("1.152.0: Klipper down (Moonraker answers nothing): the retained state says offline, once", ("klippeye/raspberrypi/status/state", "offline") in _off
      and len([1 for t, p in _off if t.endswith("/status/state")]) == 1 and json.loads(dict(_off)["klippeye/raspberrypi/state"])["state"] == "offline", _off)
_answers.append({"print_stats": {"state": "standby"}, "webhooks": {"state": "ready"}})
_b2.tick()
check("1.152.0: Klipper back: the real state is published again", _sent2[-1][0].endswith("/state") or ("klippeye/raspberrypi/status/state", "standby") in _sent2[_n:], _sent2[-3:])
_ids = []
for _mid in ("aaaaaaaa11111111\n", "bbbbbbbb22222222\n"):
    _mf = os.path.join(tmp(), "machine-id")
    open(_mf, "w").write(_mid)
    _mb.MACHINE_ID_FILE = _mf
    _ids.append(_mb.Bridge(_mb.clean({"host": "broker.local"}), None, None, None, None, None, None, node="raspberrypi").client.client_id)
check("1.152.0: two Pis with the same host name get two MQTT client ids; one Pi keeps its own", _ids[0] != _ids[1] and all(i.startswith("klippeye-raspberrypi-") for i in _ids), _ids)

_mp = os.path.join(tmp(), "monitor.json")
json.dump({"values": {"local_doubt": 90, "local_sure": 50}}, open(_mp, "w"))
_mcfg = _lb.MonitorConfig(_mp)
check("1.152.0: a monitor.json with «Sure from» below «In doubt from»: both go back to the defaults",
      (_mcfg.values["local_doubt"], _mcfg.values["local_sure"]) == (35, 80), _mcfg.values)
json.dump({"values": {"local_doubt": 40, "local_sure": 90}}, open(_mp, "w"))
check("... a good pair in the file is kept", (_lb.MonitorConfig(_mp).values["local_doubt"], _lb.MonitorConfig(_mp).values["local_sure"]) == (40, 90))

print("== 1.175.0: Moonraker on another address, a second printer on another port (server.json)")
_mr_got = []
class _Mr(_BH):
    def log_message(self, *a): pass
    def do_GET(self):
        _mr_got.append(self.path)
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"result": {"state": "ready"}}')
import threading as _thr
_ms = _TS(("127.0.0.1", 7999), _Mr); _thr.Thread(target=_ms.serve_forever, daemon=True).start()
_dsj = tmp()
json.dump({"moonraker_url": "http://127.0.0.1:7999", "port": 8086, "service": "klippeye-b", "https_port": 8444}, open(os.path.join(_dsj, "server.json"), "w"))
_saved_port = os.environ.pop("KLIPPEYE_PORT", None)
_bj = load_brain(NEW_BRAIN, _dsj, brain_json={"values": {"enabled": False}})
r = _bj.app.test_client().get("/printer/info")
check("1.175.0: server.json's moonraker_url is where the backend asks Moonraker", r.status_code == 200 and "/printer/info" in _mr_got and _bj.MOONRAKER_URL == "http://127.0.0.1:7999", (r.status_code, _mr_got))
check("... its port is the backend's port", _bj.PORT == 8086, _bj.PORT)
check("... /api/version names its service (the dashboard restarts that one)",
      _bj.app.test_client().get("/api/version").get_json().get("service") == "klippeye-b", _bj.SERVICE_NAME)
check("... the camera is asked on the same machine", _bj.CAMERA_NGINX_URL == "http://127.0.0.1/webcam", _bj.CAMERA_NGINX_URL)
_dsr = tmp()
json.dump({"moonraker_url": "http://192.168.1.50:7125"}, open(os.path.join(_dsr, "server.json"), "w"))
_br = load_brain(NEW_BRAIN, _dsr, brain_json={"values": {"enabled": False}})
check("... a Moonraker on another machine: the camera and its photo come from that machine too, the port stays 8085",
      _br.CAMERA_NGINX_URL == "http://192.168.1.50/webcam" and _br.snapshot_url().startswith("http://192.168.1.50/webcam") and _br.PORT == 8085, (_br.CAMERA_NGINX_URL, _br.PORT))
_dsn = tmp()
_bn = load_brain(NEW_BRAIN, _dsn, brain_json={"values": {"enabled": False}})
check("... no server.json: Moonraker, camera, port and service as always", (_bn.MOONRAKER_URL, _bn.CAMERA_NGINX_URL, _bn.PORT, _bn.SERVICE_NAME) == ("http://127.0.0.1:7125", "http://127.0.0.1/webcam", 8085, "klippeye"))
open(os.path.join(_dsn, "server.json"), "w").write('{"moonraker_url": "ftp://x", "port": "80"}')
_bn = load_brain(NEW_BRAIN, _dsn, brain_json={"values": {"enabled": False}})
check("... a server.json with a wrong address or port is not used", (_bn.MOONRAKER_URL, _bn.PORT) == ("http://127.0.0.1:7125", 8085))
check("1.175.0: the HTTPS entrance's default port comes from server.json (8444 for port 8086); 8443 without it",
      _bj._https_settings()["port"] == 8444 and _bn._https_settings()["port"] == 8443, (_bj.HTTPS_DEFAULT_PORT, _bn.HTTPS_DEFAULT_PORT))
with _bj.app.test_request_context("/"):
    _hint_b = _bj.emergency_page()
with _bn.app.test_request_context("/"):
    _hint_a = _bn.emergency_page()
check("... the repair page names this printer's command (klippeye --instance b restart); the first printer's is unchanged",
      "klippeye --instance b restart" in _hint_b and "klippeye restart" in _hint_a and "--instance" not in _hint_a)
_spec = _iu.spec_from_file_location("diagnose_b", os.path.join(ROOT, "scripts", "diagnose.py")); _dgb = _iu.module_from_spec(_spec); _spec.loader.exec_module(_dgb)
_dm_ran = []
_dgb.run = lambda args, timeout=10, cwd=None: _dm_ran.append(args) or "active"
_dgb.services("klippeye-b"); _dgb.logs("klippeye-b")
check("... diagnose --service klippeye-b reports that printer's two services and their logs",
      [a[2] for a in _dm_ran if a[0] == "systemctl"][:2] == ["klippeye-b", "klippeye-notifier-b"] and [a[2] for a in _dm_ran if a[0] == "journalctl"] == ["klippeye-b", "klippeye-notifier-b"], _dm_ran)
_dv = tmp()
open(os.path.join(_dv, "VERSION"), "w").write(_bj.RELEASE + "\n")
_real_print_state = _bj._print_state
_bj.REPO_DIR, _bj._print_state = _dv, lambda: "standby"
check("1.175.0: the same release in VERSION: the backend keeps running", _bj.new_release_to_run() is None)
open(os.path.join(_dv, "VERSION"), "w").write("9.9.9\n")
_seen = {}
for _state in ("printing", "paused", "unknown", "standby", "complete", ""):
    _bj._print_state = lambda _state=_state: _state
    _seen[_state] = _bj.new_release_to_run()
check("... a new release in VERSION: it restarts only when Klipper says no print runs (printing, paused, slow or no answer waits)",
      _seen == {"printing": None, "paused": None, "unknown": None, "standby": "9.9.9", "complete": "9.9.9", "": None}, _seen)
_bj.MOONRAKER_URL = "http://127.0.0.1:9"
_bj._print_state = _real_print_state
check("... Moonraker not answering at all: it waits", _bj._print_state() == "" and _bj.new_release_to_run() is None)
os.remove(os.path.join(_dv, "VERSION"))
check("... VERSION missing for a moment (git replacing it): no restart", _bj.new_release_to_run() is None)
if _saved_port is not None:
    os.environ["KLIPPEYE_PORT"] = _saved_port
_ms.shutdown(); _ms.server_close()

stop_all()
fake.close()
print("\n%d PASS, %d FAIL" % (passed, failed))
sys.exit(1 if failed else 0)
