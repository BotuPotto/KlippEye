#!/usr/bin/env python3
"""Backend tests: The Android app routes, printer logos, access control, the compressed page, the update channel.

    python3 test_app_access.py [--quick]
"""
from brain import *  # noqa: F401,F403

real_post = __import__("requests").post

print("== Android app: /api/app/version and /app/KlippEye.apk")
import hashlib  # noqa: E402

da = tmp()
ba = load_brain(NEW_BRAIN, da, brain_json={"values": {"enabled": False}})
cl = ba.app.test_client()
apkdir = os.path.join(tmp(), "apk")
ba.APK_DIR, ba.APK_PATH, ba.APK_INFO_PATH = apkdir, os.path.join(apkdir, "KlippEye.apk"), os.path.join(apkdir, "version.json")
check("the repository's apk/ folder sits next to backend/ (as the workflow writes it)", os.path.basename(NEW_BRAIN) == "klippeye_backend.py"
      and load_brain(NEW_BRAIN, tmp(), brain_json={"values": {"enabled": False}}).APK_PATH == os.path.join(os.path.dirname(os.path.dirname(NEW_BRAIN)), "apk", "KlippEye.apk"))
r = cl.get("/api/app/version")
j = r.get_json()
check("without apk/: 200, available=false and the reason (in English by default)", r.status_code == 200 and j["ok"] and j["available"] is False and "no app published" in j["reason"], j)
set_cookie(cl, "klippeye_lang", "it")
check("... and in Italian for a dashboard in Italian (klippeye_lang cookie)", "nessuna app" in cl.get("/api/app/version").get_json()["reason"])
delete_cookie(cl, "klippeye_lang")
check("... and the file cannot be downloaded (404 with the reason)", cl.get("/app/KlippEye.apk").status_code == 404 and cl.get("/app/KlippEye.apk").get_json()["ok"] is False)

apk = bytes((i * 7 + 3) % 251 for i in range(300000))
os.makedirs(apkdir)
open(ba.APK_PATH, "wb").write(apk)
info = {"version": "1.0.0", "code": 10000, "size": len(apk), "sha256": hashlib.sha256(apk).hexdigest(), "firma": "ab" * 32, "built": "2026-10-22T21:15:07Z", "source": "abc"}
json.dump(info, open(ba.APK_INFO_PATH, "w"))
r = cl.get("/api/app/version")
j = r.get_json()
check("with a consistent apk/: available, version, code, size, fingerprint, address",
      r.status_code == 200 and j["available"] is True and j["version"] == "1.0.0" and j["code"] == 10000 and j["size"] == len(apk) and j["sha256"] == info["sha256"] and j["url"] == "/app/KlippEye.apk" and j["built"] == info["built"], j)
check("... the answer is not cached", r.headers.get("Cache-Control") == "no-store")
check("... and reveals nothing more (no Raspberry paths, no signature)", set(j) == {"ok", "available", "version", "code", "size", "sha256", "built", "url"}, set(j))
r = cl.get("/app/KlippEye.apk")
check("the file arrives unchanged, as an APK", r.status_code == 200 and r.data == apk and r.mimetype == "application/vnd.android.package-archive", (r.status_code, r.mimetype))
check("... with the right size and the name with the version", int(r.headers["Content-Length"]) == len(apk) and "KlippEye-1.0.0.apk" in r.headers.get("Content-Disposition", ""), dict(r.headers))
check("... not cached", r.headers.get("Cache-Control") == "no-store")
r = cl.get("/app/KlippEye.apk", headers={"Range": "bytes=100-199"})
check("... and it can be resumed (Range)", r.status_code == 206 and r.data == apk[100:200])
check("... only with GET", cl.post("/app/KlippEye.apk").status_code == 405 and cl.post("/api/app/version").status_code == 405)

# il calcolo dell'impronta si rifa' solo se i file cambiano
calls = []
real_sha = ba._apk_sha256
ba._apk_sha256 = lambda path: (calls.append(path), real_sha(path))[1]
cl.get("/api/app/version")
cl.get("/api/app/version")
cl.get("/app/KlippEye.apk")
check("the fingerprint is not recomputed on every request (files unchanged)", calls == [], calls)
# ... ma si rifa' appena cambia qualcosa
apk2 = apk[:-1] + b"X"
open(ba.APK_PATH, "wb").write(apk2)
j = cl.get("/api/app/version").get_json()
check("APK changed but version.json not: not offered (different fingerprint)", j["available"] is False and "fingerprint" in j["reason"] and len(calls) == 1, (j, calls))
check("... and the file cannot be downloaded", cl.get("/app/KlippEye.apk").status_code == 404)
info.update(sha256=hashlib.sha256(apk2).hexdigest(), version="1.0.1", code=10001)
json.dump(info, open(ba.APK_INFO_PATH, "w"))
j = cl.get("/api/app/version").get_json()
check("version.json updated together with the APK: the new one is offered", j["available"] is True and j["version"] == "1.0.1" and j["code"] == 10001 and cl.get("/app/KlippEye.apk").data == apk2)
ba._apk_sha256 = real_sha

# file rovinati / aggiornamento a meta'
def offre():
    return cl.get("/api/app/version").get_json()

open(ba.APK_PATH, "wb").write(apk2[:1000])
j = offre()
check("APK shorter than version.json says (git halfway): not offered", j["available"] is False and "does not match" in j["reason"], j)
open(ba.APK_PATH, "wb").write(apk2)
check("... when the work is finished it becomes available again by itself", offre()["available"] is True)
for contenuto, nome in ((b"{rotto", "broken JSON"), (b"[1,2]", "not an object"), (b'{"version":"boh","sha256":"%s","size":%d}' % (info["sha256"].encode(), len(apk2)), "invalid version"),
                        (b'{"version":"1.0.1","sha256":"abc","size":%d}' % len(apk2), "invalid fingerprint"), (b'{"version":"1.0.1","sha256":"%s"}' % info["sha256"].encode(), "manca la grandezza"),
                        (b'{"version":"1.0.100","sha256":"%s","size":%d}' % (info["sha256"].encode(), len(apk2)), "versione fuori dai limiti")):
    open(ba.APK_INFO_PATH, "wb").write(contenuto)
    j = offre()
    check("version.json " + nome + ": not offered, no 500 error", j["available"] is False and j["ok"] is True and cl.get("/app/KlippEye.apk").status_code == 404, j)
info["sha256"] = info["sha256"].upper()
json.dump(info, open(ba.APK_INFO_PATH, "w"))
check("a fingerprint written in capitals is still recognised (and returned in lower case)", offre()["available"] is True and offre()["sha256"] == info["sha256"].lower())
os.remove(ba.APK_INFO_PATH)
check("version.json missing: not offered", offre()["available"] is False)
json.dump(info, open(ba.APK_INFO_PATH, "w"))
os.remove(ba.APK_PATH)
check("the APK is missing: not offered", offre()["available"] is False)

# 1.197.0: no APK in the repository, version.json gives the GitHub release address: the backend downloads it once
import http.server  # noqa: E402
served = {"body": apk2, "hits": 0, "delay": 0}


class _Asset(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        served["hits"] += 1
        time.sleep(served["delay"])
        self.send_response(200)
        self.send_header("Content-Length", str(len(served["body"])))
        self.end_headers()
        try:
            if served.get("trickle"):
                for i in range(len(served["body"])):
                    self.wfile.write(served["body"][i:i + 1])
                    self.wfile.flush()
                    time.sleep(0.05)
            self.wfile.write(served["body"])
        except OSError:  # the backend gave up
            pass

    def log_message(self, *a):
        pass


asset_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Asset)
threading.Thread(target=asset_server.serve_forever, daemon=True).start()
ba.APK_ASSET_PREFIX = "http://127.0.0.1:%d/" % asset_server.server_port
kept_dir = os.path.join(da, "app")


def announce(body, version):
    json.dump(dict(info, version=version, size=len(body), sha256=hashlib.sha256(body).hexdigest(), asset=ba.APK_ASSET_PREFIX + "app-v%s/KlippEye.apk" % version), open(ba.APK_INFO_PATH, "w"))


announce(apk2, "1.0.1")
j = offre()
check("1.197.0: no local APK, asset given -> offered with the size and fingerprint of version.json", j["available"] is True and j["size"] == len(apk2) and j["sha256"] == hashlib.sha256(apk2).hexdigest(), j)
r = cl.get("/app/KlippEye.apk")
check("... no local APK, asset given -> /app/KlippEye.apk downloads, checks and serves it",
      r.status_code == 200 and r.data == apk2 and served["hits"] == 1 and os.listdir(kept_dir) == ["KlippEye-1.0.1.apk"], (r.status_code, served, os.listdir(kept_dir)))
r = cl.get("/app/KlippEye.apk")
check("... the second request is served from the kept copy", r.status_code == 200 and r.data == apk2 and served["hits"] == 1, served)
apk3 = apk2[:-1] + b"Y"
announce(apk3, "1.0.2")
served["body"] = apk2
r = cl.get("/app/KlippEye.apk")
check("... a wrong fingerprint -> 503, nothing kept", r.status_code == 503 and "fingerprint" in r.get_json()["error"] and os.listdir(kept_dir) == ["KlippEye-1.0.1.apk"], (r.status_code, r.data[:300], os.listdir(kept_dir)))
check("... and the dashboard says why", "fingerprint" in offre().get("download_error", ""), offre())
served["body"] = apk3 + b"more"
r = cl.get("/app/KlippEye.apk")
check("... a file longer than version.json says -> 503, nothing kept", r.status_code == 503 and "size" in r.get_json()["error"] and os.listdir(kept_dir) == ["KlippEye-1.0.1.apk"], (r.status_code, r.data[:300]))
served.update(body=apk3, delay=0.5, hits=0)
answers = []
both = [threading.Thread(target=lambda: answers.append(ba.app.test_client().get("/app/KlippEye.apk"))) for _ in range(2)]
[t.start() for t in both]
[t.join() for t in both]
check("1.198.11: ... two phones at once: one download, the second gets 503 at once (no thread held), the older copy deleted",
      served["hits"] == 1 and sorted(a.status_code for a in answers) == [200, 503] and [a.data for a in answers if a.status_code == 200] == [apk3]
      and os.listdir(kept_dir) == ["KlippEye-1.0.2.apk"] and "download_error" not in offre(), (served, [a.status_code for a in answers], os.listdir(kept_dir)))
served.update(delay=0, hits=0, trickle=True)  # one byte every 50 ms: the whole file would take hours
announce(apk2, "1.0.4")
ba.APK_DOWNLOAD_MAX_S = 0.5
started = time.monotonic()
r = cl.get("/app/KlippEye.apk")
took = time.monotonic() - started
check("... a trickling server -> 503 «took too long» soon after the deadline, nothing kept", r.status_code == 503 and "too long" in r.get_json()["error"] and took < 5
      and os.listdir(kept_dir) == ["KlippEye-1.0.2.apk"], (r.status_code, r.data[:300], took, os.listdir(kept_dir)))
ba.APK_DOWNLOAD_MAX_S = 120
served["trickle"] = False
asset_server.shutdown()
asset_server.server_close()
announce(apk2, "1.0.3")
r = cl.get("/app/KlippEye.apk")
check("... GitHub not reachable -> 503 with the reason", r.status_code == 503 and "could not be downloaded from GitHub" in r.get_json()["error"], (r.status_code, r.data[:300]))
json.dump(dict(info, asset="https://example.com/KlippEye.apk"), open(ba.APK_INFO_PATH, "w"))
check("... an address outside GitHub is not offered", offre()["available"] is False)
os.remove(ba.APK_INFO_PATH)
check("the version code is the one of Gradle and Kotlin", [ba._apk_code(v) for v in ("1.0.0", "1.2.3", "0.0.1", "99.99.99", "1.0", "1.0.100", "mk218", None)] == [10000, 10203, 1, 999999, None, None, None, None])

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
check("/api/logos lists one file per brand, only the expected names (svg before png), in the order vzbot, voron, ratrig", j == {"ok": True, "files": ["vzbot.png", "voron.svg", "ratrig.webp"]}, j)
check("... and is not cached", cl2.get("/api/logos").headers.get("Cache-Control") == "no-store")
r = cl2.get("/logos/voron.svg")
check("/logos/voron.svg: 200, SVG type, and an SVG opened on its own runs no script", r.status_code == 200 and r.mimetype == "image/svg+xml" and r.data.startswith(b"<svg") and "default-src 'none'" in r.headers.get("Content-Security-Policy", "") and r.headers.get("X-Content-Type-Options") == "nosniff", dict(r.headers))
check("/logos/vzbot.png and /logos/ratrig.webp: the right type", cl2.get("/logos/vzbot.png").mimetype == "image/png" and cl2.get("/logos/ratrig.webp").mimetype == "image/webp")
for nome in ("evil.svg", "voron.gif", "README.md", "Voron.SVG", "voron.png", "ratrig.png", "vuoto.png", "vzbot.svg", "../README.md", "..%2Fbackend%2Fklippeye_backend.py", "%2e%2e/VERSION", "nonesiste.svg"):
    st = cl2.get("/logos/" + nome).status_code
    check("/logos/%s is not served (404)" % nome, st in (404, 308), st)
bl.LOGOS_DIR = os.path.join(tmp(), "nessuna")
check("without a logos/ folder: empty list, no error", cl2.get("/api/logos").get_json() == {"ok": True, "files": []})
check("... and no file", cl2.get("/logos/voron.svg").status_code == 404)

print("== Access (1.2.0): optional password, tokens, network checks, permissions")
import subprocess as _sp
da = tmp()
os.makedirs(da, exist_ok=True)
for _n in ("ai.json", "service-account.json"):
    with open(os.path.join(da, _n), "w") as _f:
        _f.write('{"keys": {"groq": "' + "Z" * 30 + '"}}' if _n == "ai.json" else "{}")
    os.chmod(os.path.join(da, _n), 0o644)
os.chmod(da, 0o755)
ba = load_brain(NEW_BRAIN, da, fake, brain_json={"values": {"enabled": False}})
_mode = lambda p: stat.S_IMODE(os.stat(p).st_mode)
check("at start, secrets copied by hand with wide permissions go back to 600", _mode(os.path.join(da, "ai.json")) == 0o600 and _mode(os.path.join(da, "service-account.json")) == 0o600,
      (oct(_mode(os.path.join(da, "ai.json"))), oct(_mode(os.path.join(da, "service-account.json")))))
check("... and the data folder 700", _mode(da) == 0o700, oct(_mode(da)))
_tok_path = os.path.join(da, "internal.token")
internal = open(_tok_path).read().strip() if os.path.exists(_tok_path) else ""
check("gettone interno creato: lungo, permessi 600", len(internal) >= 64 and _mode(_tok_path) == 0o600, (len(internal), oct(_mode(_tok_path)) if os.path.exists(_tok_path) else None))
check("access.json created with permissions 600", _mode(os.path.join(da, "access.json")) == 0o600)

ca = ba.app.test_client()
j = ca.get("/api/auth/status").get_json()
check("by default the password is NOT active", j["ok"] and j["enabled"] is False and j["logged_in"] is True and j["network_checks"] is True, j)
check("without a password everything opens as before (/api/version, the page)", ca.get("/api/version").status_code == 200 and ca.get("/").status_code in (200, 404))
g = ca.get("/api/ai/config").get_json()
check("preview of the AI key: only the last 4 letters", [s["key_preview"] for s in g["services"] if s["key_set"]] == ["…ZZZZ"], g)

# nome di rete (DNS rebinding) e origine
r = ca.get("/api/version", headers={"Host": "stampante-cattiva.example.com"})
check("called with an internet name: 403 'host' with the command to allow it", r.status_code == 403 and r.get_json()["error"] == "host" and "host-add" in r.get_json()["message"], (r.status_code, r.get_json()))
for _h in ("192.168.1.17:8085", "172.25.10.20:8085", "klippeye.local:8085", "voron:8085", "[fe80::1]:8085", "localhost:8085", "stampante.lan"):
    if ca.get("/api/version", headers={"Host": _h}).status_code != 200:
        check("allowed network name: " + _h, False)
        break
else:
    check("allowed: IP addresses (IPv6 too), .local/.lan names, a name without dots, localhost", True)
r = ca.post("/api/gcode", json={"script": "M115"}, headers={"Origin": "http://sito-cattivo.example"})
check("a command coming from another web page: 403 'origin'", r.status_code == 403 and r.get_json()["error"] == "origin", (r.status_code, r.get_json()))
r = ca.post("/api/backend/config", json={"values": {"sensitivity": 40}}, headers={"Origin": "http://localhost"})
check("... from the dashboard itself (Origin = same address) it passes", r.status_code == 200, (r.status_code, r.get_json()))
r = ca.get("/api/version", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors"})
check("reading from another site (Sec-Fetch-Site cross-site): 403", r.status_code == 403)
r = ca.get("/", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"})
check("... but opening the dashboard from a link is allowed", r.status_code in (200, 404))
r = ca.get("/api/version", headers={"Origin": "http://sito-cattivo.example"})
check("no more open CORS: no Access-Control-Allow-Origin", "Access-Control-Allow-Origin" not in r.headers, dict(r.headers))
r = ca.get("/api/version", headers={"Host": "nome.di.internet.com", "X-KlippEye-Token": internal})
check("the Raspberry's services (internal token) always pass", r.status_code == 200)

# attivo la password
r = ca.post("/api/auth/password", json={"new": "abc"})
check("password troppo corta: rifiutata", r.status_code == 400 and r.get_json()["error"] == "weak", r.get_json())
r = ca.post("/api/auth/password", json={"new": "segreta123"})
check("switching the password on: ok and this device stays in (cookie)", r.status_code == 200 and "klippeye_session=" in r.headers.get("Set-Cookie", "") and "HttpOnly" in r.headers.get("Set-Cookie", ""), (r.status_code, r.headers.get("Set-Cookie")))
check("... the cookie is SameSite=Strict", "SameSite=Strict" in r.headers.get("Set-Cookie", ""))
saved = json.load(open(os.path.join(da, "access.json")))
check("access.json holds no password, only its salted hash", saved["enabled"] and "segreta123" not in json.dumps(saved) and len(saved["hash"]) == 64 and len(saved["salt"]) == 32, saved)
check("whoever switched it on keeps using the dashboard", ca.get("/api/version").status_code == 200)

cb = ba.app.test_client()   # un altro dispositivo, senza cookie
r = cb.get("/api/version")
check("another device without access: 401 with the X-KlippEye-Login signal", r.status_code == 401 and r.headers.get("X-KlippEye-Login") == "1" and r.get_json()["error"] == "login", (r.status_code, dict(r.headers)))
r = cb.get("/")
check("... opening the dashboard goes to the login page", r.status_code == 303 and r.headers["Location"].endswith("/login"), (r.status_code, r.headers.get("Location")))
r = cb.get("/login")
check("... which is a page with the password form", r.status_code == 200 and b'name="password"' in r.data and b"klippeye password remove" in r.data and r.headers.get("X-Frame-Options") == "DENY")
blocked = {p: cb.get(p).status_code for p in ("/webcam/?action=snapshot", "/printer/info", "/server/files/list", "/api/print/snapshot", "/api/logs/list")}
check("... camera, Moonraker, files and logs closed (401)", set(blocked.values()) == {401}, blocked)
check("... the commands too: /api/gcode and /api/update/channel", cb.post("/api/gcode", json={"script": "M112"}).status_code == 401 and cb.post("/api/update/channel", json={"channel": "dev"}).status_code == 401)
check("... stay open: the access state and the app update", cb.get("/api/auth/status").status_code == 200 and cb.get("/api/app/version").status_code == 200)
check("... the state says: active, you are not in", cb.get("/api/auth/status").get_json()["enabled"] is True and cb.get("/api/auth/status").get_json()["logged_in"] is False)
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
check("from the login page's form too: 303 to the dashboard with the cookie", r.status_code == 303 and r.headers["Location"].endswith("/") and "klippeye_session=" in r.headers.get("Set-Cookie", ""))
r = cc.post("/login", data={"password": "no"})
check("... wrong: the page says so (in English by default)", r.status_code == 401 and "Wrong password" in r.get_data(as_text=True))
r = cc.post("/login", data={"password": "no"}, headers={"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"})
_bad = cc.post("/login", data={"password": "no"}).get_data(as_text=True)
check("1.190.0: the sign-in page shakes after a wrong password", 'class="bad"' in _bad and "@keyframes" in _bad and "prefers-reduced-motion" in _bad)
check("1.190.0: ... and not on the first look", 'class="bad"' not in ba.app.test_client().get("/login").get_data(as_text=True))
check("... and in Italian for an Italian browser", "Password sbagliata" in r.get_data(as_text=True) and 'lang="it"' in r.get_data(as_text=True))
check("login page in Italian for an Italian browser", "Accedi" in ba.app.test_client().get("/login", headers={"Accept-Language": "it"}).get_data(as_text=True) and "Log in" in ba.app.test_client().get("/login").get_data(as_text=True))

cd = ba.app.test_client()
codes = [cd.post("/api/auth/login", json={"password": "x%d" % i}, environ_base={"REMOTE_ADDR": "10.9.9.9"}).status_code for i in range(7)]
check("rapid attempts: after 5 mistakes one has to wait (429)", codes[:5] == [401] * 5 and 429 in codes[5:], codes)
r = cd.post("/api/auth/login", json={"password": "segreta123"}, environ_base={"REMOTE_ADDR": "10.9.9.9"})
check("... even with the right password, until the wait is over", r.status_code == 429, r.status_code)
r = cd.post("/api/auth/login", json={"password": "segreta123"}, environ_base={"REMOTE_ADDR": "10.9.9.8"})
check("... other addresses are not blocked", r.status_code == 200)

check("the Raspberry's services (notifications) pass with the internal token", ba.app.test_client().get("/api/print/last_analysis", headers={"X-KlippEye-Token": internal}).status_code == 200)
check("... a wrong internal token does not", ba.app.test_client().get("/api/version", headers={"X-KlippEye-Token": "a" * 64}).status_code == 401)
check("a forged cookie is worth nothing", ba.app.test_client().get("/api/version", headers={"Cookie": "klippeye_session=eyJ2IjoxLCJleHAiOjk5OTk5OTk5OTksImdlbiI6OTl9.firmafalsa"}).status_code == 401)
_s = ba.ACCESS.load()
check("an expired token is worth nothing", ba.access.token_role(_s, ba.access.make_token(_s, now=time.time() - 200 * 86400)) is None and ba.access.token_role(_s, ba.access.make_token(_s)) == "admin")

r = ca.post("/api/auth/password", json={"current": "sbagliata", "new": "nuova4567"})
check("changing the password needs the current one", r.status_code == 401)
r = ca.post("/api/auth/password", json={"current": "segreta123", "new": "nuova4567"})
check("... with the right one it changes; whoever changes it stays in", r.status_code == 200 and ca.get("/api/version").status_code == 200)
check("... the other devices must log in again", cb.get("/api/version").status_code == 401 and cc.get("/api/version").status_code == 401)
cb.post("/api/auth/login", json={"password": "nuova4567"})
r = ca.post("/api/auth/logout_all")
check("'log everyone else out': the others out, this one in", r.status_code == 200 and cb.get("/api/version").status_code == 401 and ca.get("/api/version").status_code == 200)
r = ca.post("/api/auth/logout")
check("'sign out of this device'", r.status_code == 200 and ca.get("/api/version").status_code == 401)
ca.post("/api/auth/login", json={"password": "nuova4567"})
r = ca.post("/api/auth/disable", json={"current": "no"})
check("removing the password needs the current one", r.status_code == 401)
r = ca.post("/api/auth/disable", json={"current": "nuova4567"})
check("... with the right one it goes and everyone gets back in without logging in", r.status_code == 200 and ba.app.test_client().get("/api/version").status_code == 200)

# comando da terminale (klippeye password ...): stesso file, il backend se ne accorge senza riavvio
_acc = os.path.join(ROOT, "backend", "access.py")
_env = dict(os.environ, KLIPPEYE_DATA=da)
out = _sp.run([sys.executable, _acc, "set", "dalterminale9"], env=_env, capture_output=True, text=True)
time.sleep(0.05)
check("from the terminal 'set': the backend asks for access at once", out.returncode == 0 and ba.app.test_client().get("/api/version").status_code == 401, out.stdout + out.stderr)
check("... and the password works", ba.app.test_client().post("/api/auth/login", json={"password": "dalterminale9"}).status_code == 200)
out = _sp.run([sys.executable, _acc, "remove"], env=_env, capture_output=True, text=True)
check("from the terminal 'remove' (forgotten password): one gets back in without it", out.returncode == 0 and ba.app.test_client().get("/api/version").status_code == 200, out.stdout)
out = _sp.run([sys.executable, _acc, "host-add", "stampante.casa.it"], env=_env, capture_output=True, text=True)
check("from the terminal 'host-add': that name is accepted", ba.app.test_client().get("/api/version", headers={"Host": "stampante.casa.it:8085"}).status_code == 200, out.stdout)
_sp.run([sys.executable, _acc, "network-checks", "off"], env=_env, capture_output=True, text=True)
check("'network-checks off' goes back to the old behaviour (any name and origin)",
      ba.app.test_client().get("/api/version", headers={"Host": "x.example.com"}).status_code == 200 and ba.app.test_client().post("/api/backend/config", json={"values": {}}, headers={"Origin": "http://altro.example"}).status_code == 200)
_sp.run([sys.executable, _acc, "network-checks", "on"], env=_env, capture_output=True, text=True)
out = _sp.run([sys.executable, _acc, "status"], env=_env, capture_output=True, text=True)
check("'status' racconta password, controlli e nomi aggiunti", "off (anyone" in out.stdout and "Network checks (host name and origin of requests): on" in out.stdout and "stampante.casa.it" in out.stdout, out.stdout)
open(os.path.join(da, "access.json"), "w").write("{rotto")
time.sleep(0.05)
check("access.json damaged (blackout): it starts again without a password instead of locking people out", ba.app.test_client().get("/api/version").status_code == 200 and json.load(open(os.path.join(da, "access.json")))["enabled"] is False)

# ---------------------------------------------------------------------------------------------------------------------
print("== 1.9.0: compressed page, diagnostics report")
import gzip as _gz
dg = tmp()
bg = load_brain(NEW_BRAIN, dg, fake, brain_json={"values": {"enabled": False}})
cg = bg.app.test_client()
page = open(bg.find_frontend(), "rb").read()
r = cg.get("/", headers={"Accept-Encoding": "gzip, deflate"})
check("the dashboard arrives compressed (gzip) for whoever accepts it, and decompressed it is identical",
      r.status_code == 200 and r.headers.get("Content-Encoding") == "gzip" and _gz.decompress(r.data) == page and len(r.data) < len(page) / 2, (r.status_code, r.headers.get("Content-Encoding"), len(r.data), len(page)))
check("... with Vary and an ETag", r.headers.get("Vary") == "Accept-Encoding" and r.headers.get("ETag"))
etag = r.headers.get("ETag")
r2 = cg.get("/")
check("without Accept-Encoding: the normal page, same ETag", r2.status_code == 200 and r2.headers.get("Content-Encoding") is None and r2.data == page and r2.headers.get("ETag") == etag)
r3 = cg.get("/", headers={"If-None-Match": etag, "Accept-Encoding": "gzip"})
check("page unchanged: 304 with no content", r3.status_code == 304 and r3.data == b"")
open(os.path.join(dg, "ai.json"), "w").write(json.dumps({"keys": {"groq": "gsk_SEGRETISSIMA1234567890"}}))
open(os.path.join(dg, "internal.token"), "w").write("tokeninterno-segreto-xyz")
r = cg.get("/api/diagnose")
report = r.get_data(as_text=True)
check("/api/diagnose: a text file to download with release, system, Moonraker and data folder",
      r.status_code == 200 and r.mimetype == "text/plain" and "attachment" in r.headers.get("Content-Disposition", "") and "== KlippEye" in report and "== System" in report and "== Moonraker" in report and "ai.json" in report, report[:600])
check("... without secrets: neither the AI key nor the internal token", "SEGRETISSIMA" not in report and "tokeninterno" not in report)
import importlib.util as _iu
_spec = _iu.spec_from_file_location("diagnose", os.path.join(ROOT, "scripts", "diagnose.py")); _dm = _iu.module_from_spec(_spec); _spec.loader.exec_module(_dm)
check("diagnose.redact nasconde chiavi, password, token, cookie e credenziali negli indirizzi",
      all("SECRET" not in _dm.redact(t) for t in ("gsk_SECRETSECRETSECRET", '"api_key": "sk-SECRETSECRET1"', "password=SECRETpw", "Bearer SECRETSECRETxx", "klippeye_session=SECRET", "https://u:SECRET@github.com", "-----BEGIN PRIVATE KEY-----\nSECRET\n-----END PRIVATE KEY-----")))
check("1.201.4: a Meta key (LLM…) is hidden, words that start with LLM are not",
      "SECRET" not in _dm.redact("asked with LLM_1607358788850350_SECRETSECRET")
      and _dm.redact("LLMs LLM_ENDPOINT LLMProviderSettings") == "LLMs LLM_ENDPOINT LLMProviderSettings")

# ---------------------------------------------------------------------------------------------------------------------
print("== 1.10.0: canale degli aggiornamenti")
CONF = "[server]\nhost: 0.0.0.0\n\n[power Küche]\ntype: gpio\n\n# KlippEye: updates\n[update_manager klippeye]\ntype: git_repo\npath: ~/klippeye\nchannel: dev\nmanaged_services: klippeye\n\n[update_manager webui]\ntype: web\nchannel: stable\n"
check("update_channel_of: reads the channel of the klippeye entry only", bg.routes_updates.update_channel_of(CONF) == "dev" and bg.routes_updates.update_channel_of(CONF.replace("channel: dev\n", "")) == "dev" and bg.routes_updates.update_channel_of("[server]\n") is None)
c2 = bg.routes_updates.with_update_channel(CONF, "stable")
check("with_update_channel: changes only the line of the klippeye entry", bg.routes_updates.update_channel_of(c2) == "stable" and c2.count("channel: stable") == 2 and "[update_manager webui]\ntype: web\nchannel: stable" in c2, c2)
c3 = bg.routes_updates.with_update_channel(CONF.replace("channel: dev\n", ""), "stable")
check("... and adds it after 'type:' if missing", "type: git_repo\nchannel: stable\npath:" in c3, c3)
__import__("requests").post = real_post
bg.requests.post = real_post
fake.state["moonraker_conf"] = CONF
fake.state["print_state"] = "standby"
j = cg.get("/api/update/channel").get_json()
check("GET /api/update/channel: dev, elencato", j["ok"] and j["channel"] == "dev" and j["listed"] is True, j)
del fake.posts[:]
r = cg.post("/api/update/channel", json={"channel": "stable"})
check("POST stable: moonraker.conf riscritto tramite Moonraker e Moonraker riavviato", r.status_code == 200 and r.get_json()["changed"] is True and bg.routes_updates.update_channel_of(fake.state["moonraker_conf"]) == "stable"
      and "/server/files/upload" in fake.posts and "/server/restart" in fake.posts and "[server]\nhost: 0.0.0.0" in fake.state["moonraker_conf"], (r.get_json(), fake.posts, fake.state["moonraker_conf"]))
check("... with a copy of the earlier file in the data folder", any(n.startswith("moonraker.conf-") for n in os.listdir(os.path.join(dg, "backup"))))
_copies = [open(os.path.join(dg, "backup", n), encoding="utf-8").read() for n in os.listdir(os.path.join(dg, "backup")) if n.startswith("moonraker.conf-")]
check("1.201.22: one accented letter in moonraker.conf survives the change, in the file and in its copy",
      "[power Küche]" in fake.state["moonraker_conf"] and any("[power Küche]" in c for c in _copies), (fake.state["moonraker_conf"], _copies))
_latin = CONF.encode("latin-1")
fake.state["moonraker_conf"] = _latin
del fake.posts[:]
r = cg.post("/api/update/channel", json={"channel": "stable"})
check("... a file that is not UTF-8 is refused, not written back changed", r.status_code == 502 and r.get_json()["ok"] is False and not fake.posts and fake.state["moonraker_conf"] == _latin, (r.status_code, r.get_json(), fake.posts))
fake.state["moonraker_conf"] = CONF.replace("channel: dev", "channel: stable")
del fake.posts[:]
r = cg.post("/api/update/channel", json={"channel": "stable"})
check("same channel: nothing to change, Moonraker does not restart", r.status_code == 200 and r.get_json()["changed"] is False and "/server/restart" not in fake.posts)
check("canale sconosciuto: 400", cg.post("/api/update/channel", json={"channel": "beta"}).status_code == 400)
fake.state["print_state"] = "printing"
r = cg.post("/api/update/channel", json={"channel": "dev"})
check("during a print: 409 and nothing changes", r.status_code == 409 and bg.routes_updates.update_channel_of(fake.state["moonraker_conf"]) == "stable", r.get_json())
# 1.142.0: Moonraker printing but slow to answer: «unknown» counts as printing, nothing changes
real_get_ch = bg.requests.get
def slow_get(*a, **k):
    raise bg.requests.exceptions.Timeout("slow")
bg.requests.get = slow_get
del fake.posts[:]
r = cg.post("/api/update/channel", json={"channel": "dev"})
bg.requests.get = real_get_ch
check("1.142.0: the update channel is not changed when Moonraker is too slow to say whether it is printing", r.status_code == 409 and not fake.posts
      and bg.routes_updates.update_channel_of(fake.state["moonraker_conf"]) == "stable", (r.get_json(), fake.posts))
fake.state["print_state"] = "standby"
fake.state["moonraker_conf"] = "[server]\n"
check("without a klippeye entry in moonraker.conf: GET says not listed, POST 409", cg.get("/api/update/channel").get_json()["listed"] is False and cg.post("/api/update/channel", json={"channel": "dev"}).status_code == 409)
fake.state["moonraker_conf"] = None

_tok = {"X-KlippEye-Token": internal}
_st = ba.app.test_client().get("/api/print/detector/status?with=last_analysis", headers=_tok).get_json()
check("1.198.15: the detector status carries the last analysis when asked (one call for the Home strip)", _st["ok"] and _st["last"]["ok"] and "last" not in ba.app.test_client().get("/api/print/detector/status", headers=_tok).get_json(), _st.get("last"))
check("1.198.15: /api/printer takes the paper test and the chart's sensors, and only real temperature objects",
      ba.printer_extras("manual_probe,temperature_sensor chamber,gcode_macro X,extruder1,bed_screws") == {"manual_probe": ["is_active"], "temperature_sensor chamber": ["temperature", "target", "power"], "extruder1": ["temperature", "target", "power"], "bed_screws": ["is_active"]}, ba.printer_extras("manual_probe,temperature_sensor chamber,gcode_macro X,extruder1,bed_screws"))

check("1.201.21: ... also a heater and a sensor with a space in the name",
      sorted(ba.printer_extras("heater_generic Chamber heater,temperature_sensor Electronics box,temperature_sensor ")) == ["heater_generic Chamber heater", "temperature_sensor Electronics box"],
      ba.printer_extras("heater_generic Chamber heater,temperature_sensor Electronics box"))

# 1.201.21: what diagnose.py says of a Moonraker that refuses, and of what printer.cfg lacks
_real_get = _dm.get_json
def _diagnose(answers):
    _dm.get_json = lambda url, headers=None, timeout=5: answers.get(url.split("x", 1)[1], (None, "no"))
    _dm.OUT.clear()
    _dm.moonraker("x")
    _dm.get_json = _real_get
    return "\n".join(_dm.OUT)
_refused = _diagnose({"/server/info": (None, "HTTP Error 401: Unauthorized")})
check("1.201.21: diagnose.py says what to do when Moonraker asks for a login", "trusted_clients" in _refused and "force_logins" in _refused, _refused[-500:])
_lacks = _diagnose({"/server/info": ({"result": {"missing_klippy_requirements": ["pause_resume"]}}, None)})
check("... and which sections printer.cfg lacks", "[pause_resume]" in _lacks, _lacks[-500:])

_old = ba.monitor.detector.last_analysis
ba.monitor.detector.last_analysis = {"analysis": {}, "raw": None}
check("1.198.15: an analysis with raw None does not break the status call or the last analysis", ba.app.test_client().get("/api/print/detector/status?with=last_analysis", headers=_tok).get_json()["last"]["ok"] and ba.app.test_client().get("/api/print/last_analysis", headers=_tok).status_code == 200)
ba.monitor.detector.last_analysis = _old

finish()
