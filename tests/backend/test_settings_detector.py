#!/usr/bin/env python3
"""Backend tests: Settings, the API, the detector and the filter against false alarms.

    python3 test_settings_detector.py [--quick]
"""
from brain import *  # noqa: F401,F403

print("== Settings: the usual values, API, checks")
d = tmp()
b = load_brain(NEW_BRAIN, d, brain_json={"values": {"enabled": False}})  # spento: nessun ciclo parte da solo
client = b.app.test_client()

r = client.get("/api/backend/config")
j = r.get_json()
check("GET /api/backend/config answers 200", r.status_code == 200)
defaults = j["defaults"]
check("the usual values = those of Brain V18", defaults["sensitivity"] == 35 and defaults["score_threshold"] == 2.5 and defaults["trigger_count"] == 3
      and defaults["check_interval"] == 3 and defaults["cooldown"] == 90 and defaults["ai_cooldown"] == 120 and defaults["warmup_seconds"] == 90
      and defaults["min_progress"] == 2 and defaults["hotend_tolerance"] == 8 and defaults["border"] == 25 and defaults["roi"] == [20, 20, 60, 60], defaults)
check("the answer carries spec, groups and api", j["api"] == 2 and len(j["spec"]) == len(j["defaults"]) and len(j["groups"]) >= 5)
check("every spec entry has a label and an existing group", all(s["label"] and s["group"] in [g["id"] for g in j["groups"]] for s in j["spec"]))
check("numeric entries give minimum, maximum and unit", all(("min" in s and "max" in s) for s in j["spec"] if s["type"] in ("int", "float")))
check("the internal pattern does not leak into the spec", all("pattern" not in s for s in j["spec"]))
check("enabled=false read from monitor.json: the detector does not start", b.monitor.detector.running is False and j["values"]["enabled"] is False)

r = client.post("/api/backend/config", json={"values": {"sensitivity": 50, "trigger_count": 5}})
j = r.get_json()
check("POST valido: 200, ok, changed", r.status_code == 200 and j["ok"] and sorted(j["changed"]) == ["sensitivity", "trigger_count"], j)
check("... puts the thresholds in use in the detector", b.monitor.detector.sensitivity == 50 and b.monitor.detector.trigger_threshold == 5)
saved = json.load(open(os.path.join(d, "monitor.json")))
check("... and saves them in monitor.json", saved["values"]["sensitivity"] == 50 and saved["values"]["trigger_count"] == 5, saved)
check("... leaving no temporary files", [f for f in os.listdir(d) if f.startswith(".tmp")] == [], os.listdir(d))

r = client.post("/api/backend/config", json={"values": {"sensitivity": 500, "cooldown": 5, "pippo": 1}})
j = r.get_json()
check("invalid POST: 400 with one error per key", r.status_code == 400 and not j["ok"] and set(j["errors"]) == {"sensitivity", "cooldown", "pippo"}, j)
check("... changes nothing (not even the good values)", b.monitor.detector.sensitivity == 50 and j["values"]["sensitivity"] == 50)
check("... and the message says why (in English)", "must be between" in j["errors"]["sensitivity"] and "unknown" in j["errors"]["pippo"], j["errors"])

for bad, label in (({"sensitivity": True}, "bool al posto di un numero"), ({"sensitivity": 3.5}, "decimale in un intero"), ({"sensitivity": "abc"}, "testo"),
                   ({"sensitivity": None}, "null"), ({"enabled": 1}, "1 al posto di sì/no"), ({"enabled": "true"}, "'true' al posto di sì/no"),
                   ({"roi": [0, 0, 5, 50]}, "area troppo stretta"), ({"roi": [50, 0, 60, 50]}, "area fuori dall'immagine"), ({"roi": [1, 2, 3]}, "area con 3 numeri"),
                   ({"score_threshold": float("nan")}, "NaN")):
    try:
        r = client.post("/api/backend/config", json={"values": bad})
        code = r.status_code
    except Exception:  # NaN is not valid JSON: the client refuses before sending
        code = 400
    check("rifiuta " + label, code == 400)

r = client.post("/api/backend/config", json={"values": {"sensitivity": "40", "score_threshold": "3,5", "check_interval": 4.0}})
check("accepts numbers written as text ('3,5') and integers 4.0", r.status_code == 200 and b.monitor.detector.sensitivity == 40 and b.monitor.detector.score_threshold == 3.5 and b.monitor.detector.check_interval == 4, r.get_json())
r = client.post("/api/backend/config", json={"sensitivity": 41})
check("also accepts the object without 'values'", r.status_code == 200 and b.monitor.detector.sensitivity == 41)
r = client.post("/api/backend/config", data="non json", content_type="text/plain")
check("a body that is not JSON gives 400", r.status_code == 400)

r = client.post("/api/backend/config", json={"values": {"roi": [10, 15.55, 70, 60.04]}})
check("area: rounded to one decimal and converted to 1080x720 pixels", r.status_code == 200 and b.backend_config.snapshot()["roi"] == [10.0, 15.6, 70.0, 60.0]
      and b.monitor.detector.roi == (108, 112, 756, 432), (b.backend_config.snapshot()["roi"], b.monitor.detector.roi))
r = client.post("/api/backend/config", json={"values": {"border": 30, "warmup_seconds": 20, "min_progress": 0.5, "hotend_tolerance": 12, "ai_cooldown": 300, "cooldown": 30}})
check("all the other thresholds reach the detector", r.status_code == 200 and b.monitor.detector.border == 0.30 and b.monitor.detector.warmup == 20 and b.monitor.detector.min_progress == 0.5
      and b.monitor.detector.hotend_tol == 12 and b.monitor.detector.ai_cooldown == 300 and b.monitor.detector.cooldown_sec == 30)

# persistenza: un Brain nuovo che parte con la stessa cartella ritrova tutto
b2 = load_brain(NEW_BRAIN, d, brain_json=None)
v2 = b2.backend_config.snapshot()
check("persistence: after a restart the thresholds are the saved ones", v2["sensitivity"] == 41 and v2["border"] == 30 and v2["roi"] == [10.0, 15.6, 70.0, 60.0], v2)
check("... and the detector uses them at once", b2.monitor.detector.sensitivity == 41 and b2.monitor.detector.warmup == 20 and b2.monitor.detector.roi == (108, 112, 756, 432))
b2.monitor.detector.stop()

r = client.post("/api/backend/config/reset", json={"keys": ["sensitivity"]})
check("reset of a single entry", r.status_code == 200 and b.monitor.detector.sensitivity == 35 and b.monitor.detector.warmup == 20)
r = client.post("/api/backend/config/reset")
j = r.get_json()
check("reset of everything: the usual values come back", r.status_code == 200 and j["values"] == defaults and b.monitor.detector.warmup == 90 and b.monitor.detector.roi == (216, 144, 648, 432), j["values"])

# file mancante / rovinato / con valori strani
d2 = tmp()
b3 = load_brain(NEW_BRAIN, d2, brain_json={"values": {"sensitivity": 9999, "trigger_count": "tre", "cooldown": 45, "roi": "tutto", "x": 1, "enabled": False}})
v3 = b3.backend_config.snapshot()
check("odd values in the file: ignored one by one, the others stay", v3["sensitivity"] == 35 and v3["trigger_count"] == 3 and v3["cooldown"] == 45 and v3["roi"] == [20, 20, 60, 60], v3)
d3 = tmp()
os.makedirs(d3, exist_ok=True)
open(os.path.join(d3, "monitor.json"), "w").write("{ questo non e' json")
os.environ["KLIPPEYE_DATA"] = d3
b4 = load_brain(NEW_BRAIN, d3)
check("damaged file: the Brain still starts with the usual values", b4.backend_config.snapshot() == b4.monitor_config.config_defaults())
check("... and the damaged file is set aside, not lost", any(f.startswith("monitor.json.damaged-") for f in os.listdir(d3)), os.listdir(d3))
b4.monitor.detector.stop()
d4 = tmp()
open(os.path.join(d4, "monitor.json"), "w").write("[1,2,3]")
b5 = load_brain(NEW_BRAIN, d4)
check("file with the wrong shape (a list): the usual values", b5.backend_config.snapshot() == b5.monitor_config.config_defaults())
b5.monitor.detector.stop()

# cartella non scrivibile: l'impostazione vale ma il Brain lo dice
d5 = tmp()
b6 = load_brain(NEW_BRAIN, d5, brain_json={"values": {"enabled": False}})
os.chmod(d5, 0o500)
if os.geteuid() == 0:
    check("(skipping the unwritable folder test: running as root)", True)
else:
    r = b6.app.test_client().post("/api/backend/config", json={"values": {"sensitivity": 60}})
    j = r.get_json()
    check("unwritable folder: 200, value in use, but save_error", r.status_code == 200 and b6.monitor.detector.sensitivity == 60 and j["save_error"], j)
os.chmod(d5, 0o700)

# 1.198.21: the old /detector/start, /stop, /config and /api/print/alerts are gone; the status keeps the fields the dashboard reads
check("... the old detector routes answer 404", all(client.post("/api/print/detector/" + n, json={}).status_code == 404 for n in ("start", "stop", "config")) and client.get("/api/print/alerts").status_code == 404)
st = client.get("/api/print/detector/status").get_json()
check("/detector/status has the fields the dashboard reads", all(k in st for k in ("ok", "enabled", "running", "has_cv2", "stats", "real_print_started", "real_print_reason", "progress", "roi", "sensitivity")), list(st))
client.post("/api/backend/config/reset")

# versione
r = client.get("/api/version")
j = r.get_json()
check("/api/version: release, api, uptime, data folder, python", r.status_code == 200 and j["api"] == 2 and j["release"] and j["uptime"] >= 0 and j["data_dir"] == d and j["has_cv2"] is True, j)
check("the release is the one written in the repository's VERSION file", j["release"] == open(os.path.join(ROOT, "VERSION")).read().strip(), j["release"])
nover = tmp()
copy_backend(nover)
b6 = load_brain(os.path.join(nover, "backend", "klippeye_backend.py"), tmp(), brain_json={"values": {"enabled": False}})
check("without the VERSION file the release is 'sviluppo' (development)", b6.RELEASE == "sviluppo", b6.RELEASE)
vroot = tmp()
copy_backend(vroot)
open(os.path.join(vroot, "VERSION"), "w").write("1.2.3\n")
b7 = load_brain(os.path.join(vroot, "backend", "klippeye_backend.py"), tmp(), brain_json={"values": {"enabled": False}})
check("with the VERSION file next to backend/ the release is that one", b7.RELEASE == "1.2.3" and b7.app.test_client().get("/api/version").get_json()["release"] == "1.2.3")
open(os.path.join(vroot, "VERSION"), "w").write("<script>alert(1)</script>\n")
b7b = load_brain(os.path.join(vroot, "backend", "klippeye_backend.py"), tmp(), brain_json={"values": {"enabled": False}})
check("a VERSION with odd content does not pass", b7b.RELEASE == "sviluppo")

# dashboard servita dal posto nuovo
os.makedirs(os.path.join(vroot, "frontend"))
open(os.path.join(vroot, "frontend", "klippeye_frontend.html"), "w").write("<!doctype html><html><head><title>KlippEye</title></head><body>nuova dashboard</body></html>\n")
b8 = load_brain(os.path.join(vroot, "backend", "klippeye_backend.py"), tmp(), brain_json={"values": {"enabled": False}})
r = b8.app.test_client().get("/")
check("the dashboard is served from frontend/klippeye_frontend.html", r.status_code == 200 and b"nuova dashboard" in r.data)
r.close()
check("/api/version says which file it serves", b8.app.test_client().get("/api/version").get_json()["frontend"].endswith("frontend/klippeye_frontend.html"))

# pagina rovinata da un blackout: vuota o troncata -> pagina d'emergenza 503 (mai una pagina bianca), senza lo script di riparazione non si inventa niente
fe = os.path.join(vroot, "frontend", "klippeye_frontend.html")
good_page = open(fe, "rb").read()
check("frontend_ok: a whole page yes, empty no, truncated no, all zeros no, missing file no",
      b8.frontend_ok(fe) and not (open(fe, "wb").close() or b8.frontend_ok(fe)) and not (open(fe, "wb").write(good_page[:-20]) and b8.frontend_ok(fe))
      and not (open(fe, "wb").write(b"\x00" * 400) and b8.frontend_ok(fe)) and not b8.frontend_ok(fe + ".manca"))
for label, damage in (("vuota", b""), ("troncata", good_page[:-20])):
    open(fe, "wb").write(damage)
    r = b8.app.test_client().get("/")
    check("page %s and no repair script: 503 with the emergency page that reloads" % label,
          r.status_code == 503 and b"putting its files back in order" in r.data and b'http-equiv="refresh"' in r.data and r.headers.get("Retry-After") == "8", (r.status_code, r.data[:80]))
    r.close()
open(fe, "wb").write(good_page)
r = b8.app.test_client().get("/")
check("with the page put back, the dashboard is normal again", r.status_code == 200 and b"nuova dashboard" in r.data)
r.close()
check("/api/version: repair field (null if there never was a repair)", "repair" in b8.app.test_client().get("/api/version").get_json())
rk = tmp()
json.dump({"time": 1, "restored": ["a"], "failed": []}, open(os.path.join(rk, "repair.json"), "w"))
b8b = load_brain(os.path.join(vroot, "backend", "klippeye_backend.py"), rk, brain_json={"values": {"enabled": False}})
check("... and with a recorded repair it reports it", b8b.app.test_client().get("/api/version").get_json()["repair"] == {"time": 1, "restored": ["a"], "failed": []})
open(os.path.join(rk, "repair.json"), "w").write("{rovinato")
check("... a damaged repair.json does not break /api/version", b8b.app.test_client().get("/api/version").get_json()["repair"] is None)
rk2 = tmp(); os.makedirs(rk2, exist_ok=True)
json.dump({"time": 2, "restored": ["b"], "failed": []}, open(os.path.join(rk2, "repair.json"), "w"))
b8c = load_brain(NEW_BRAIN, rk2, brain_json={"values": {"enabled": False}})
check("1.3.0: the last repair is read from repair.json", b8c.app.test_client().get("/api/version").get_json()["repair"] == {"time": 2, "restored": ["b"], "failed": []})
mg = tmp(); os.makedirs(mg, exist_ok=True)
json.dump({"values": {"sensitivity": 44}}, open(os.path.join(mg, "brain.json"), "w"))
bmg = load_brain(NEW_BRAIN, mg)
check("1.198.4: an old brain.json is not adopted", bmg.backend_config.snapshot()["sensitivity"] != 44 and os.path.isfile(os.path.join(mg, "brain.json")) and not os.path.exists(os.path.join(mg, "monitor.json")), os.listdir(mg))

# chiave dell'IA: nel posto con permessi 600
dk = tmp()
bk = load_brain(NEW_BRAIN, dk, brain_json={"values": {"enabled": False}})
ck = bk.app.test_client()
r = ck.post("/api/ai/config", json={"key": {"provider": "groq", "api_key": "k" * 30}})
j = r.get_json()
mode = stat.S_IMODE(os.stat(os.path.join(dk, "ai.json")).st_mode)
check("saving the AI key: it goes into ai.json with permissions 600", r.status_code == 200 and j["saved_to"] == [os.path.join(dk, "ai.json")] and mode == 0o600, (j, oct(mode)))
g = ck.get("/api/ai/config").get_json()
check("... and the key never comes out whole", g["logs"]["usable"] and "k" * 30 not in json.dumps(g) and g["logs"]["provider"] == "groq", g)
def ai_key(brain):   # 1.157.1: what load_ai_config gave, now read the way the code reads it
    cfg = brain.ai_services.normalize(brain._read_ai_file())
    return cfg["keys"].get(cfg["logs"]["provider"], "")


check("... the saved key is read back from ai.json", ai_key(bk) == "k" * 30)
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
check("bridge: /machine/update/* waits up to 10 minutes", seen["timeout"] == (5, 600), seen)
cp.post("/machine/services/restart?service=klippeye").close()
check("ponte: /machine/services/* idem", seen["timeout"] == (5, 600), seen)
cp.get("/printer/info").close()
check("bridge: the rest stays at 10 seconds", seen["timeout"] == 10, seen)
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


def sent_body(method, url, **kw):
    seen["body"] = ("data" in kw, kw.get("data"))
    return PackedResp()


bp.requests.request = sent_body
cp.get("/printer/objects/query", data='{"configfile": ["config"]}', content_type="application/json").close()
_head = seen["body"]
cp.post("/printer/gcode/script", json={"script": "M115"}).close()
check("1.198.22: a GET reaches Moonraker with no body (a JSON body is not merged into its arguments); a POST keeps its own",
      _head == (True, b"") and seen["body"][1] and b"M115" in seen["body"][1], (_head, seen["body"]))
bp.requests.request = real_request

# ---------------------------------------------------------------------------------------------------------------------
print("== Detector: the same behaviour as before with the usual values")
SQUARE = (60, 60, 120, 100)  # (x, y, w, h) nella fascia esterna dell'area di sempre? vedi sotto: l'area va da (216,144) a (864,576)
# fascia esterna dell'area di sempre: 25% dell'area -> da x=216 a 378 (sinistra), y=144..252 (alto)...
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
    m.monitor.detector.last_ai_call = time.time() + 99999  # niente chiamata all'IA: qui conta solo quando scatta
    if path == NEW_BRAIN and interval:
        m.monitor.set_backend_config({"check_interval": interval})
    if extra:
        extra(m)
    m.monitor.detector.enabled = True
    m.monitor.detector.start()
    trace = []
    end = time.time() + seconds
    while time.time() < end:
        s = dict(m.monitor.detector.stats)
        trace.append((round(time.time() - (end - seconds), 1), s.get("frames_checked"), s.get("anomalies"), s.get("last_score"), s.get("last_trigger"), s.get("status")))
        time.sleep(0.5)
    m.monitor.detector.stop()
    time.sleep(0.3)
    return m, trace


frames_edge = blink(EDGE, 40)

if QUICK:
    print("  (skipping the comparison at the real 3 s rhythm: --quick)")
else:
    # 1.198.20: the results of the first version of the detector (a 1,675-line copy that took 22 s to run), measured once at the
    # real 3 s rhythm; the current code must still give them with the usual values
    OLD_RESULT = {"frames": 5, "anomalies": 3, "triggered": True, "score": 4.28}
    mn, tn = run_scenario(NEW_BRAIN, fake, frames_edge, 22)
    new_stats = (mn.monitor.detector.stats["frames_checked"], mn.monitor.detector.stats["anomalies"], mn.monitor.detector.stats["last_trigger"] is not None, mn.monitor.detector.stats["last_score"])
    print("      first version:", OLD_RESULT, " now:", new_stats)
    check("1.198.20: same number of pictures checked, anomalies, score and trigger as the first version of the detector (constants)",
          abs(OLD_RESULT["frames"] - new_stats[0]) <= 1 and abs(OLD_RESULT["anomalies"] - new_stats[1]) <= 1 and OLD_RESULT["triggered"] == new_stats[2]
          and abs(OLD_RESULT["score"] - new_stats[3]) < 0.01, (OLD_RESULT, new_stats))
    check("... and detection really triggers (3 anomalies)", new_stats[2] is True and new_stats[1] >= 3, new_stats)

print("== Detector: every threshold does what it says (1 s rhythm)")


def outcome(m):
    s = m.monitor.detector.stats
    return {"frames": s["frames_checked"], "anomalies": s["anomalies"], "triggered": s["last_trigger"] is not None, "score": s["last_score"], "status": s["status"]}


m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1)
base = outcome(m)
check("base: the square at the edges triggers with 3 anomalies", base["triggered"] and base["anomalies"] >= 3 and base["score"] > 2.5, base)
check("... the score is the square's weight on the area (about 3-4%)", 2.5 < base["score"] < 6, base)

m, _ = run_scenario(NEW_BRAIN, fake, blink(CENTER, 40), 9, interval=1)
o = outcome(m)
check("movement in the middle of the area: does not count (outer band only)", not o["triggered"] and o["anomalies"] == 0 and o["score"] < 1, o)

m, _ = run_scenario(NEW_BRAIN, fake, blink(OUTSIDE, 40), 9, interval=1)
o = outcome(m)
check("movement outside the watched area: does not count", not o["triggered"] and o["anomalies"] == 0, o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"trigger_count": 1})
o = outcome(m)
check("trigger_count=1: triggers at the first anomaly", o["triggered"], o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"trigger_count": 10})
o = outcome(m)
check("trigger_count=10: 9 seconds are not enough to trigger", not o["triggered"] and o["anomalies"] >= 3, o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"score_threshold": 8})
o = outcome(m)
check("score_threshold=8: the square (3-4%) is not enough", not o["triggered"] and o["anomalies"] == 0 and o["score"] > 0, o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"score_threshold": 0.5})
o = outcome(m)
check("score_threshold=0.5: scatta", o["triggered"], o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"sensitivity": 100})
o = outcome(m)
check("sensitivity=100 (highest threshold): the square 255 on 100 (jump 155) still counts", o["triggered"], o)

dim = [fakes.jpeg(fakes.frame((230, 160, 100, 100)) // 5 + 80) if i % 2 == 0 else fakes.jpeg(fakes.frame() // 5 + 80) for i in range(40)]  # salto di circa 31 livelli
m, _ = run_scenario(NEW_BRAIN, fake, dim, 9, interval=1, brain_json={"sensitivity": 35})
o35 = outcome(m)
m, _ = run_scenario(NEW_BRAIN, fake, dim, 9, interval=1, brain_json={"sensitivity": 10})
o10 = outcome(m)
check("sensitivity: a jump of ~31 levels does not pass with 35 but passes with 10", not o35["triggered"] and o10["triggered"], (o35, o10))

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"roi": [0, 0, 100, 100]})
o = outcome(m)
check("area = the whole picture: the same spot weighs much less on the area (and does not trigger)", not o["triggered"] and 0 < o["score"] < base["score"] / 2, (o, base))

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"roi": [50, 50, 50, 50]})
o = outcome(m)
check("area moved to the bottom right: the square is no longer inside", not o["triggered"] and o["score"] == 0, o)

m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, brain_json={"border": 10})
o = outcome(m)
check("border=10: the band is narrower (the square covers it only in part) and the score drops", o["score"] < base["score"], (o, base))

# intervallo: quante foto in 7 secondi
m, _ = run_scenario(NEW_BRAIN, fake, blink(CENTER, 80), 7, interval=1)
fast = outcome(m)["frames"]
m, _ = run_scenario(NEW_BRAIN, fake, blink(CENTER, 80), 7, interval=3)
slow = outcome(m)["frames"]
check("check_interval: 1 s checks more pictures than 3 s", fast >= slow + 2, (fast, slow))

# avvio: non controlla durante riscaldamento
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 5, interval=1, state={"total_duration": 60.0})
o = outcome(m)
check("duration 60 s < 90 s: it waits, no picture checked", o["frames"] == 0 and "duration 60s <90s" in m.monitor.detector.stats.get("real_print_reason", ""), (o, m.monitor.detector.stats.get("real_print_reason")))
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, state={"total_duration": 60.0}, brain_json={"warmup_seconds": 30})
o = outcome(m)
check("warmup_seconds=30: with 60 s of printing the check starts", o["frames"] > 0 and o["triggered"], o)
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 5, interval=1, state={"progress": 0.01, "file_position": 50, "file_size": 10000})
o = outcome(m)
check("avanzamento 1% < 2%: attende", o["frames"] == 0 and "<2%" in m.monitor.detector.stats.get("real_print_reason", ""), (o, m.monitor.detector.stats.get("real_print_reason")))
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, state={"progress": 0.01, "file_position": 50, "file_size": 10000}, brain_json={"min_progress": 0.5})
o = outcome(m)
check("min_progress=0.5: with 1% the check starts", o["frames"] > 0, o)
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 5, interval=1, state={"hotend": 190.0})
o = outcome(m)
check("nozzle 20 degrees under target (tolerance 8): it waits", o["frames"] == 0 and "not at temperature" in m.monitor.detector.stats.get("real_print_reason", ""), (o, m.monitor.detector.stats.get("real_print_reason")))
m, _ = run_scenario(NEW_BRAIN, fake, frames_edge, 9, interval=1, state={"hotend": 190.0}, brain_json={"hotend_tolerance": 25})
o = outcome(m)
check("hotend_tolerance=25: the check starts", o["frames"] > 0, o)
m, tr = run_scenario(NEW_BRAIN, fake, frames_edge, 4, interval=1, state={"print_state": "standby"})
o = outcome(m)
check("no print running: it does not check", o["frames"] == 0 and "idle" in str(tr[-1][5]), (o, tr[-1]))

# cooldown dopo lo scatto
m, tr = run_scenario(NEW_BRAIN, fake, frames_edge, 12, interval=1, brain_json={"cooldown": 10})
trig = [t for t in tr if t[4]]
check("after the trigger the rest starts ('cooldown Ns')", any("cooldown" in str(t[5]) for t in tr), tr[-3:])

# ---------------------------------------------------------------------------------------------------------------------
print("== Filter against false alarms: passing toolhead, light, a spot that stays")
HEAD_POS = [(230, 160, 100, 100), (390, 160, 100, 100), (550, 160, 100, 100), (710, 160, 100, 100)]  # una "testina" che salta da un punto all'altro della fascia alta
head_frames = [fakes.jpeg(fakes.frame(HEAD_POS[i % 4])) for i in range(80)]
FILTER = {"persistent_filter": True, "reference_seconds": 20, "persist_checks": 3}
empty_j, blob_j = fakes.jpeg(fakes.frame()), fakes.jpeg(fakes.frame(BLOB))

m, _ = run_scenario(NEW_BRAIN, fake, head_frames, 22, interval=1, brain_json={})
o_old = outcome(m)
m, _ = run_scenario(NEW_BRAIN, fake, head_frames, 30, interval=1, brain_json=FILTER)
o_new = outcome(m)
check("toolhead jumping in the outer band: the old detection triggers (false alarm)", o_old["triggered"], o_old)
check("... with the filter NO: no anomaly, no trigger", not o_new["triggered"] and o_new["anomalies"] == 0 and o_new["frames"] > 12, o_new)

flicker = [fakes.jpeg(fakes.frame(base=100 if i % 2 == 0 else 150)) for i in range(80)]  # luce che cambia ovunque di 50 livelli
m, _ = run_scenario(NEW_BRAIN, fake, flicker, 22, interval=1, brain_json={})
o_old = outcome(m)
m, _ = run_scenario(NEW_BRAIN, fake, flicker, 30, interval=1, brain_json=FILTER)
o_new = outcome(m)
check("light changing over the whole picture: the old detection triggers", o_old["triggered"], o_old)
check("... with the filter the mean brightness is aligned: no anomalies", not o_new["triggered"] and o_new["anomalies"] == 0, o_new)

half = [fakes.jpeg(fakes.frame((0, 0, 540, 720))) if i % 2 == 0 else empty_j for i in range(80)]  # meta' immagine cambia di colpo: luce, camera mossa
m, _ = run_scenario(NEW_BRAIN, fake, half, 30, interval=1, brain_json=FILTER)
o = outcome(m)
check("half the picture changes at once: the check is ignored (light change)", not o["triggered"] and o["anomalies"] == 0 and m.monitor.detector.stats.get("ignored_global", 0) > 3, (o, m.monitor.detector.stats))
half_stay = [empty_j] * 14 + [fakes.jpeg(fakes.frame((0, 0, 540, 720)))] * 60
m, _ = run_scenario(NEW_BRAIN, fake, half_stay, 38, interval=1, brain_json=FILTER, extra=lambda mm: setattr(mm.monitor.detector, "global_streak_max", 4))
o = outcome(m)
check("... but if the big change stays (not a flash) after a few checks it counts as a real change", o["triggered"], (o, m.monitor.detector.stats))

still = [empty_j] * 14 + [blob_j] * 70
m, _ = run_scenario(NEW_BRAIN, fake, still, 30, interval=1, brain_json={})
o_old = outcome(m)
m, _ = run_scenario(NEW_BRAIN, fake, still, 36, interval=1, brain_json=FILTER)
o_new = outcome(m)
check("a spot that appears at the edges and STAYS (still spaghetti): the old detection does not notice", not o_old["triggered"], o_old)
check("... with the filter it triggers", o_new["triggered"], o_new)

mixed = [fakes.jpeg(fakes.frame(HEAD_POS[i % 4])) for i in range(14)] + [fakes.jpeg(fakes.frame(HEAD_POS[i % 4], (230, 440, 100, 100))) for i in range(80)]  # testina + macchia ferma in basso
m, _ = run_scenario(NEW_BRAIN, fake, mixed, 38, interval=1, brain_json=FILTER)
o = outcome(m)
check("toolhead passing AND a spot that stays: it triggers for the spot, not for the toolhead", o["triggered"], o)

m, tr6 = run_scenario(NEW_BRAIN, fake, still, 6, interval=1, brain_json=FILTER)
o = outcome(m)
check("at the start it prepares the background: no alarm before 5 pictures ('preparo il confronto')", not o["triggered"] and o["anomalies"] == 0, (o, m.monitor.detector.stats["status"]))
check("... and says so in the status", any("preparing the comparison" in str(t[5]) for t in tr6), [t[5] for t in tr6])  # lo stato si legge MENTRE gira: a rilevatore fermo dice solo "stopped"

m, _ = run_scenario(NEW_BRAIN, fake, still, 24, interval=1, brain_json=dict(FILTER, persistent_filter=False))
check("filter off: the old detection is back (no background picture kept)", len(m.monitor.detector.ref_small) == 0 and m.monitor.detector.bg is None)
m, _ = run_scenario(NEW_BRAIN, fake, still, 30, interval=1, brain_json=FILTER)
check("limited memory: at most 7 background pictures (and 7 pictures from the camera)", 0 < len(m.monitor.detector.ref_small) <= 7 and len(m.monitor.detector.ref_jpegs) <= 7, (len(m.monitor.detector.ref_small), len(m.monitor.detector.ref_jpegs)))
m, _ = run_scenario(NEW_BRAIN, fake, still, 4, interval=1, brain_json=FILTER, state={"print_state": "standby"})
check("with no print running the background resets (a new print starts from scratch)", len(m.monitor.detector.ref_small) == 0 and m.monitor.detector.bg is None)


# acceso/spento a caldo
mt = load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": True}})
fake.state["frames"] = blink(CENTER, 80)
fake.snapshots = 0
time.sleep(0.5)
ct = mt.app.test_client()
check("enabled=true saved: at start the detector starts by itself", mt.monitor.detector.running is True)
ct.post("/api/backend/config", json={"values": {"enabled": False}})
check("Monitor switched off from the menu: the detector stops at once", mt.monitor.detector.running is False and mt.monitor.detector.enabled is False)
ct.post("/api/backend/config", json={"values": {"enabled": True}})
check("... and switched on again from the menu it restarts", mt.monitor.detector.running is True and mt.monitor.detector.enabled is True)
gen_before = mt.monitor.detector.generation
ct.post("/api/backend/config", json={"values": {"check_interval": 1}})
ct.post("/api/backend/config", json={"values": {"enabled": False}})
ct.post("/api/backend/config", json={"values": {"enabled": True}})
time.sleep(2.5)
import threading  # noqa: E402
loops = [t for t in threading.enumerate() if t.is_alive() and getattr(t, "_target", None) and getattr(t._target, "__name__", "") == "loop" and getattr(t._target, "__self__", None) is mt.monitor.detector]
check("switch off and on in a hurry: ONE loop only is left (no duplicate)", len(loops) == 1, len(loops))
mt.monitor.detector.stop()

# foto di allarme: non si accumulano
alerts = tmp()
for i in range(15):
    p = os.path.join(alerts, "klippeye_alert_%d.jpg" % (1000 + i))
    open(p, "wb").write(b"x")
    os.utime(p, (1000 + i, 1000 + i))
mt.monitor.prune_alert_images(folder=alerts)
left = sorted(os.listdir(alerts))
check("prune_alert_images keeps the last 10", len(left) == 10 and "klippeye_alert_1014.jpg" in left and "klippeye_alert_1004.jpg" not in left and "klippeye_alert_1005.jpg" in left, left)

# modello IA: il Brain lo usa al posto di quello predefinito
cap = {}


class AIResp:
    ok = True
    status_code = 200

    def json(self):
        return {"choices": [{"message": {"content": json.dumps({"spaghetti": {"detected": False, "confidence": 10}, "action": "CONTINUE", "summary": "tutto bene"})}}]}


def fake_post(url, headers=None, json=None, timeout=None):
    cap["url"], cap["model"] = url, json["model"]
    return AIResp()


real_post = __import__("requests").post
for provider, expected_default in (("groq", "qwen/qwen3.8-27b"), ("openai", "gpt-4o-mini")):
    dm = tmp()
    mm = load_brain(NEW_BRAIN, dm, fake, brain_json={"values": {"enabled": False}})
    mm.requests.post = fake_post
    mm.AI_CONFIG_PATH = os.path.join(dm, "ai.json")
    json.dump({"keys": {provider: "k" * 30}}, open(mm.AI_CONFIG_PATH, "w"))
    img = os.path.join(dm, "a.jpg")
    open(img, "wb").write(fakes.jpeg(fakes.frame()))
    mm.monitor.detector.last_ai_call = 0
    mm.monitor.detector.call_ai_analysis(img)
    check("AI %s: with no model chosen it uses the default one" % provider, cap.get("model") == expected_default, cap)
    json.dump({"keys": {provider: "k" * 30}, "monitor": {"provider": provider, "model": "mio/modello-nuovo"}}, open(mm.AI_CONFIG_PATH, "w"))
    mm.monitor.detector.last_ai_call = 0
    mm.monitor.detector.call_ai_analysis(img)
    check("AI %s: with a model chosen it uses that one" % provider, cap.get("model") == "mio/modello-nuovo", cap)
    check("AI %s: the analysis is saved (CONTINUE in the answer)" % provider, mm.monitor.detector.last_analysis and mm.monitor.detector.last_analysis["analysis"]["action"] == "CONTINUE")

# ---------------------------------------------------------------------------------------------------------------------

finish()
