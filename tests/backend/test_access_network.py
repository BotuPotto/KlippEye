"""Release 1.147.0: access and network (audit findings 8, 9, 10, 40 to 44, 86, and the logout race). The service is loaded
with its own data folder; no network, no real nginx (its answers are played by hand: the headers it adds)."""
import builtins
import importlib.util
import json
import os
import socket
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
DATA = tempfile.mkdtemp(prefix="access_net_")
os.environ["KLIPPEYE_DATA"] = DATA
spec = importlib.util.spec_from_file_location("kb", os.path.join(ROOT, "backend", "klippeye_backend.py"))
kb = importlib.util.module_from_spec(spec)
sys.modules["kb"] = kb
spec.loader.exec_module(kb)
import access  # noqa: E402
import https_relay  # noqa: E402
import web_front  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:300]) if (extra != "" and not cond) else ""), flush=True)


H = {"Host": "raspberrypi.local"}


def cookie_of(response):
    for line in response.headers.getlist("Set-Cookie"):
        if line.startswith(access.COOKIE_NAME + "="):
            return line.split("=", 1)[1].split(";", 1)[0]
    return ""


class device:
    """A browser that holds this cookie (the test client has no cookie jar of its own here: its jar would replace it)."""

    def __init__(self, token):
        self.client, self.cookie = kb.app.test_client(use_cookies=False), "%s=%s" % (access.COOKIE_NAME, token)

    def get(self, *a, **k):
        return self.client.get(*a, **dict(k, headers=dict(k.get("headers") or {}, Cookie=self.cookie)))

    def post(self, *a, **k):
        return self.client.post(*a, **dict(k, headers=dict(k.get("headers") or {}, Cookie=self.cookie)))


# --- 8 and 86: a failed read of access.json never turns the password off ---------------------------------------------------
owner = kb.app.test_client()
r = owner.post("/api/auth/password", json={"new": "segreta123"}, headers=H)
admin = cookie_of(r)
real_open = builtins.open


def failing_open(path, *a, **k):
    if str(path).endswith("access.json") and "r" in (a[0] if a else k.get("mode", "r")):
        raise PermissionError(13, "Permission denied")
    return real_open(path, *a, **k)


kb.ACCESS._stamp = None   # as if the file had changed: the next call reads it again
builtins.open = failing_open
try:
    during = kb.ACCESS.load()
finally:
    builtins.open = real_open
check("1.147.0: one failed read of access.json (not a damaged file): the password stays on, in memory and on disk",
      during["enabled"] is True and json.load(open(kb.ACCESS.path))["enabled"] is True, (during["enabled"], json.load(open(kb.ACCESS.path))["enabled"]))
fresh_store = access.Store(DATA)   # no copy in memory yet: there is nothing to keep
builtins.open = failing_open
try:
    error = None
    try:
        fresh_store.load()
    except OSError as e:
        error = e
finally:
    builtins.open = real_open
check("1.147.0: ... with no copy in memory the read fails loudly and writes nothing", error is not None and json.load(open(kb.ACCESS.path))["enabled"] is True)
kb.ACCESS._cache = None
kb.ACCESS._stamp = None
builtins.open = failing_open
try:
    code = kb.app.test_client().get("/api/version", headers=H).status_code
finally:
    builtins.open = real_open
check("1.147.0: ... and the service refuses requests meanwhile (401), it does not open", code == 401, code)
check("1.147.0: ... a request with the owner's cookie works again as soon as the file can be read", device(admin).get("/api/version", headers=H).status_code == 200)

# --- 9: nginx asks with a GET; the guard uses the method and the address of the real request ---------------------------
evil = dict(H, Origin="http://evil.example", **{"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"})
upload = {"X-Original-Method": "POST", "X-Original-URI": "/server/files/upload"}
c0 = kb.app.test_client()
kb.ACCESS.save(access.clear_password(kb.ACCESS.load()))   # no password: where another site could drive the printer
check("1.147.0: the check for a cross-site form POST upload (nginx asks with a GET, tells the real method): refused",
      c0.get("/api/auth/check", headers=dict(evil, **upload)).status_code == 403)
check("1.147.0: ... the same page's plain GET, and the dashboard's own upload, still pass",
      c0.get("/api/auth/check", headers=dict(H, Origin="http://raspberrypi.local", **upload)).status_code == 204
      and c0.get("/api/auth/check", headers=H).status_code == 204)

# --- 43: guests and the camera on port 80 ------------------------------------------------------------------------------------
c0.post("/api/auth/password", json={"new": "segreta123"}, headers=H)
c0.post("/api/auth/guest", json={"current": "segreta123", "new": "guarda1234"}, headers=H)
guest = cookie_of(kb.app.test_client().post("/api/auth/login", json={"password": "guarda1234"}, headers=H))
admin = cookie_of(kb.app.test_client().post("/api/auth/login", json={"password": "segreta123"}, headers=H))
cam = {"X-Original-Method": "GET", "X-Original-URI": "/webcam/?action=stream"}
check("1.147.0: a guest may ask for the camera through the check (their own request is a GET of /webcam/), not for an upload",
      device(guest).get("/api/auth/check", headers=dict(H, **cam)).status_code == 204
      and device(guest).get("/api/auth/check", headers=dict(H, **upload)).status_code == 403
      and device(admin).get("/api/auth/check", headers=dict(H, **upload)).status_code == 204
      and kb.app.test_client().get("/api/auth/check", headers=dict(H, **cam)).status_code == 401)
site = web_front.site_text([])
cams = web_front.kept_locations("server {\n    location /webcam/ {\n        proxy_pass http://m1/;\n    }\n    location /webcam2/ {\n        proxy_pass http://m2/;\n    }\n}\n")
site2 = web_front.site_text(cams)
blocks = [b for b in cams] + [site.split("# the camera and the plugins' pages, as the previous page had them")[1].split("# everything else")[0]]
check("1.147.0: nginx asks KlippEye before every camera block (the one made here and the copied ones), with the real method and address",
      site2.count("auth_request /_klippeye_auth;") == 1 and "location /webcam2/ {\n        proxy_set_header X-KlippEye-Token \"\";\n        proxy_set_header Cookie $klippeye_cookie;\n        proxy_pass http://m2/;" in site2 and "location /webcam/" in blocks[-1]
      and "proxy_set_header X-Original-Method $request_method;" in site and "proxy_set_header X-Original-URI $request_uri;" in site, site2[:900])


# a location with two auth_request lines is refused by nginx: the site made again from its own earlier text keeps one each
def auth_counts(text):
    return [block.count("auth_request") for block in re.findall(r"location [^{]*\{(.*?)\n    \}", text, re.S) if "proxy_pass" in block or "auth_request" in block]


again = web_front.site_text(web_front.kept_locations(site2))
again_https = web_front.site_text(web_front.kept_locations(web_front.site_text(cams, ("c.pem", "k.pem"))), ("c.pem", "k.pem"))
check("1.147.0: the site made again from its own text (run again, port 80 and HTTPS): no location holds two auth_request lines",
      max(auth_counts(again) + auth_counts(again_https)) <= 1 and again.count("auth_request /_klippeye_auth;") == 1 and again == site2 and "listen 443 ssl" in again_https, auth_counts(again))

# 1.198.22: the internal token sent to port 80 is cleared in every copied block (a camera on another device must not get it)
_lan = web_front.site_text(web_front.kept_locations("server {\n    location /webcam2/ {\n        proxy_pass http://192.168.1.30/;\n    }\n}\n"))
check("1.198.22: each camera block clears X-KlippEye-Token before proxying, once, also when the site is made again",
      'location /webcam2/ {\n        proxy_set_header X-KlippEye-Token "";\n        proxy_set_header Cookie $klippeye_cookie;\n        proxy_pass http://192.168.1.30/;' in _lan
      and 'location /webcam/ {\n        proxy_set_header X-KlippEye-Token "";' in site
      and web_front.site_text(web_front.kept_locations(_lan)) == _lan, _lan[:600])

# 1.198.12: the check is once at server level; KlippEye's own location and the check itself are the two without it, so
# a copied block or an include (Wobblescope's, POST included) cannot be open
_head, _loc = site2.split("    location = /_klippeye_auth", 1)
_plain = [m.group(1) for m in re.finditer(r"location ([^{]*)\{[^}]*auth_request off;", site2)]
check("1.198.12: auth_request at server level, off only in the auth location and in location /; copied blocks carry no line of their own",
      "    auth_request /_klippeye_auth;" in _head and [x.strip() for x in _plain] == ["= /_klippeye_auth", "/"]
      and not any("auth_request /" in b for b in cams), _plain)
_incl = web_front.site_text(web_front.kept_locations("server {\n    include /etc/nginx/snippets/wobblescope.conf;\n}\n"))
check("1.198.12: an include copied into the site sits under the server-level check", "include /etc/nginx/snippets/wobblescope.conf;" in _incl and _incl.index("auth_request /_klippeye_auth;") < _incl.index("wobblescope.conf"), _incl)

# 1.198.12: «main» with the moved site second keeps its plugin pages (the inner list of moved ports overwrote the set)
_ng2 = tempfile.mkdtemp(prefix="nginx_moved_")
os.makedirs(os.path.join(_ng2, "conf.d"))
_saved = (web_front.NGINX, web_front.TEST, web_front.RELOAD)
web_front.NGINX, web_front.TEST, web_front.RELOAD = _ng2, "true", "true"
open(os.path.join(_ng2, "conf.d", "a.conf"), "w").write("server {\n    listen 81;\n    location / { return 200; }\n}\n")
open(os.path.join(_ng2, "conf.d", "b.conf"), "w").write("server {\n    listen 80;\n    location ^~ /server/phase-correction/ {\n        alias /home/pi/pc/web/;\n    }\n}\n")
web_front.main()  # b.conf moves to 82
_b = open(os.path.join(_ng2, "conf.d", "b.conf")).read()  # a plugin installed later adds its page to the moved site
open(os.path.join(_ng2, "conf.d", "b.conf"), "w").write(_b.replace("    location ^~", "    location /late/ {\n        alias /home/pi/late/;\n    }\n    location ^~", 1))
web_front.main()
_k = open(os.path.join(_ng2, "conf.d", "klippeye.conf")).read()
web_front.NGINX, web_front.TEST, web_front.RELOAD = _saved
check("1.198.12: «main» again copies what a plugin added to the moved site, when it is the second file", "alias /home/pi/late/;" in _k and "alias /home/pi/pc/web/;" in _k, _k)

# 1.175.1: a plugin's page added to the site that had port 80 (a static panel under /server/…, an include of a snippet
# with its markers) is kept on KlippEye's site; the old page's own locations are not
old_page = """server {
    listen 81;
    root /home/pi/webui;
    # BEGIN wobblescope
    include /etc/nginx/snippets/wobblescope.conf;
    # END wobblescope
    location / {
        try_files $uri $uri/ /index.html;
    }
    location = /index.html {
        add_header Cache-Control "no-store";
    }
    location ~* \\.(?:css|js)$ {
        expires 30d;
    }
    location /websocket {
        proxy_pass http://apiserver/websocket;
    }
    location ~ ^/(printer|api|access|machine|server)/ {
        proxy_pass http://apiserver$request_uri;
    }
    # phase_correction panel begin
    location ^~ /server/phase-correction/ {
        alias /home/pi/klipper-phase-correction/web/;
        index index.html;
    }
    location = /server/phase-correction {
        absolute_redirect off;
        return 301 /server/phase-correction/;
    }
    # phase_correction panel end
}
"""
plug = web_front.site_text(web_front.merged(site2, old_page))
check("1.175.1: KlippEye's site keeps a plugin's panel and include from the previous page (with the password check), not its own page, cache or Moonraker rules",
      "location ^~ /server/phase-correction/ {\n        alias /home/pi/klipper-phase-correction/web/;" in plug
      and "return 301 /server/phase-correction/;" in plug
      and "    # BEGIN wobblescope\n    include /etc/nginx/snippets/wobblescope.conf;\n    # END wobblescope" in plug
      and "try_files" not in plug and "expires" not in plug and "apiserver" not in plug and "location = /index.html" not in plug
      and plug.count("location /webcam/") == 1 and plug.count("location /websocket") == 1
      and web_front.site_text(web_front.merged(plug, old_page)) == plug, plug)

# --- 1.176.0: the plugins' pages are found in the nginx sites ------------------------------------------------------------
nginx_dir = tempfile.mkdtemp(prefix="nginx_")
os.makedirs(os.path.join(nginx_dir, "conf.d"))
web_front.NGINX = nginx_dir
os.environ["KLIPPEYE_NGINX_DIR"] = nginx_dir
check("1.176.0: plugin pages found in the nginx sites: no sites, no pages", web_front.plugin_pages() == [])
moved = "server {\n    listen 81;\n    location /phase-correction/ {\n        alias /home/pi/pc/web/;\n    }\n}\n"
open(os.path.join(nginx_dir, "conf.d", "old.conf"), "w").write(moved)
only_moved = web_front.plugin_pages()
open(os.path.join(nginx_dir, "conf.d", "klippeye.conf"), "w").write(plug)
ours_first = web_front.plugin_pages()
open(os.path.join(nginx_dir, "conf.d", "klippeye.conf"), "w").write(plug.replace("/server/phase-correction", "/phase-correction"))
older = web_front.plugin_pages()
check("1.176.0: plugin pages found in the nginx sites: the moved site's port, KlippEye's port 80 when its site has it, /server/ before the older path, Wobblescope from the include",
      only_moved == [{"id": "phase_correction", "path": "/phase-correction/", "port": 81, "dir": "/home/pi/pc/web/"}]
      and {"id": "phase_correction", "path": "/server/phase-correction/", "port": 80, "dir": "/home/pi/klipper-phase-correction/web/"} in ours_first
      and {"id": "wobblescope", "path": "/wobblescope/", "port": 80} in ours_first
      and {"id": "phase_correction", "path": "/phase-correction/", "port": 80, "dir": "/home/pi/klipper-phase-correction/web/"} in older, (only_moved, ours_first, older))
open(os.path.join(nginx_dir, "conf.d", "klippeye.conf"), "w").write(plug)
open(os.path.join(nginx_dir, "conf.d", "klippeye.conf"), "w").write(plug.replace("alias /home/pi/klipper-phase-correction/web/;", 'alias "/home/pi/klipper-phase-correction/web/";'))
check("1.187.1: a quoted alias path is read without its quotes", {"id": "phase_correction", "path": "/server/phase-correction/", "port": 80, "dir": "/home/pi/klipper-phase-correction/web/"} in web_front.plugin_pages(), web_front.plugin_pages())
open(os.path.join(nginx_dir, "conf.d", "klippeye.conf"), "w").write(plug)
guest_pages = device(admin).get("/api/plugin_pages", headers=H)
check("1.176.0: ... the route answers them, and a guest may read it", guest_pages.status_code == 200 and len(guest_pages.get_json()["pages"]) == 2
      and access.guest_may("GET", "/api/plugin_pages") and not access.guest_may("POST", "/api/plugin_pages"), guest_pages.get_data())

# --- 1.187.0: the phase panel on KlippEye's own address ------------------------------------------------------------------
panel_dir = tempfile.mkdtemp(prefix="panel_")
open(os.path.join(panel_dir, "index.html"), "w").write("<a href='/'>Printer</a>")
open(os.path.join(panel_dir, "app.js"), "w").write("1")
open(os.path.join(os.path.dirname(panel_dir), "secret.txt"), "w").write("no")
moved = "server {\n    listen 81;\n    location ^~ /server/phase-correction/ {\n        alias %s/;\n    }\n}\n" % panel_dir
open(os.path.join(nginx_dir, "conf.d", "old.conf"), "w").write(moved)
open(os.path.join(nginx_dir, "conf.d", "klippeye.conf"), "w").write(web_front.site_text([]))
kb._PLUGIN_PAGES["pages"] = None
panel = device(admin).get("/server/phase-correction/", headers=H)
check("1.187.0: the panel's index.html is served at /server/phase-correction/ (and the folder's files, and the older path)",
      panel.status_code == 200 and b"Printer" in panel.get_data() and device(admin).get("/phase-correction/app.js", headers=H).status_code == 200
      and device(admin).get("/server/phase-correction", headers=H).status_code in (301, 308), panel.status_code)
escape = device(admin).get("/server/phase-correction/%2e%2e/secret.txt", headers=H)
check("1.187.0: ../ outside the panel's folder is refused", escape.status_code in (400, 404) and b"no" != escape.get_data(), escape.status_code)
check("1.187.0: a guest may read the panel's files", access.guest_may("GET", "/server/phase-correction/app.js") and not access.guest_may("POST", "/server/phase-correction/app.js"))
phase = [p for p in device(admin).get("/api/plugin_pages", headers=H).get_json()["pages"] if p["id"] == "phase_correction"]
check("1.187.0: with KlippEye on port 80 the panel button points to port 80", phase == [{"id": "phase_correction", "path": "/server/phase-correction/", "port": 80}], phase)
os.remove(os.path.join(nginx_dir, "conf.d", "klippeye.conf"))
kb._PLUGIN_PAGES["pages"] = None
phase = [p for p in device(admin).get("/api/plugin_pages", headers=H).get_json()["pages"] if p["id"] == "phase_correction"]
check("1.187.0: without KlippEye's site the button keeps the moved site's port", phase and phase[0]["port"] == 81, phase)
os.remove(os.path.join(nginx_dir, "conf.d", "old.conf"))
kb._PLUGIN_PAGES["pages"] = None
_no = device(admin).get("/server/phase-correction/", headers=H)
check("1.187.0: no panel installed: 404", _no.status_code == 404, (_no.status_code, _no.headers.get("Location")))
open(os.path.join(nginx_dir, "conf.d", "klippeye.conf"), "w").write(plug)

# --- 10: an unknown /webcamN path on port 80 does not call itself ---------------------------------------------------------
kb.ACCESS.save(access.clear_password(kb.ACCESS.load()))
sent = []


class Answer:
    status_code = 200
    headers = {}
    raw = None

    def iter_content(self, chunk_size=1):
        return iter([b"x"])

    def close(self):
        pass


kb.requests.get = lambda url, **kw: (sent.append((url, kw.get("headers") or {})), Answer())[1]
kb.app.test_client().get("/webcam9/", headers=H)
check("1.147.0: the camera request KlippEye sends on carries a hop mark", len(sent) == 1 and any(k.lower() == "x-klippeye-hop" for k in sent[0][1]), sent)
before = len(sent)
r = kb.app.test_client().get("/webcam9/", headers=dict(H, **{"X-KlippEye-Hop": "1"}))
check("1.147.0: ... and a request that comes back with the mark is answered 502 at once, not sent on again", r.status_code == 502 and len(sent) == before, (r.status_code, len(sent) - before))

# --- 41: # and ? in file names -------------------------------------------------------------------------------------------
urls = []


def capture(method, url, **kw):
    urls.append((method, url))
    raise kb.requests.RequestException("captured")


kb.requests.request = capture
c = kb.app.test_client()
c.get("/server/files/gcodes/part%20%232.gcode", headers=H)
c.delete("/server/files/gcodes/part%3Fv%3D2.gcode", headers=H)
c.get("/server/files/gcodes/plain.gcode?x=1", headers=H)
check("1.147.0: a # or ? in a file name reaches Moonraker quoted (the delete hits that file, not another)",
      [u.rsplit("/", 1)[1] for _, u in urls] == ["part%20%232.gcode", "part%3Fv%3D2.gcode", "plain.gcode?x=1"], urls)

# --- 1.155.1: Pause, Resume and Cancel wait for the macro; a wait that runs out says so in plain words --------------------------
waits = []


def fake_request(method, url, **kw):
    waits.append(kw.get("timeout"))
    return Answer()


kb.requests.request = fake_request
c = kb.app.test_client()
for path, body in (("/printer/print/cancel", None), ("/printer/print/pause", None), ("/printer/print/resume", None),
                   ("/printer/gcode/script", {"script": "CANCEL_PRINT"}), ("/printer/gcode/script", {"script": " pause "}),
                   ("/printer/gcode/script", {"script": "RESUME"}), ("/printer/gcode/script", {"script": "G28"}),
                   ("/printer/gcode/script", {"script": "G1 X1\nPAUSE"}), ("/printer/info", None)):
    c.post(path, json=body, headers=H).close() if body is not None else c.post(path, headers=H).close()
check("1.155.1: pause, resume and cancel (as /printer/print/* or as the PAUSE, RESUME, CANCEL_PRINT script) wait 5 minutes, any other script 10 s",
      waits == [kb.PRINT_ACTION_WAIT] * 6 + [10, 10, 10] and kb.PRINT_ACTION_WAIT == (5, 300), waits)
waits.clear()
c.post("/printer/gcode/script", data=b"not json", headers=H).close()
c.post("/printer/gcode/script", data=b"[1]", headers=H).close()
check("1.155.1: ... a body that is not a script does not break the proxy and keeps the 10 s", waits == [10, 10], waits)


def timed_out(method, url, **kw):
    raise kb.requests.ReadTimeout("HTTPConnectionPool(host='127.0.0.1', port=7125): Read timed out. (read timeout=10)")


def refused(method, url, **kw):
    raise kb.requests.ConnectionError("HTTPConnectionPool(host='127.0.0.1', port=7125): Max retries exceeded")


kb.requests.request = timed_out
r = c.post("/printer/gcode/script", json={"script": "CANCEL_PRINT"}, headers=H)
check("1.155.1: a wait that runs out is a 502 with a short text, no library text", r.status_code == 502 and r.get_json() == {"error": "Moonraker did not answer in time"}, r.get_data())
kb.requests.request = refused
r = c.get("/printer/info", headers=H)
check("1.155.1: ... and a connection that fails says so in the same plain way", r.status_code == 502 and r.get_json() == {"error": "Moonraker is not reachable"}, r.get_data())


def never_sent(method, url, **kw):
    raise kb.requests.ConnectTimeout("HTTPConnectionPool(host='192.0.2.1', port=7125): connect timeout=10")


kb.requests.request = never_sent
r = c.post("/printer/gcode/script", json={"script": "CANCEL_PRINT"}, headers=H)
check("1.201.8: a connection that never opens is «not reachable», not «no answer in time»", r.status_code == 502 and r.get_json() == {"error": "Moonraker is not reachable"}, r.get_data())

# --- 1.201.11: port 80, the cookie, IPv6, and a GET that never commands -------------------------------------------------------
kb.ACCESS.save(access.clear_password(kb.ACCESS.load()))
reached = []


def reach(method, url, **kw):
    reached.append((method, url, {k.lower() for k in kw.get("headers") or {}}))
    return Answer()


kb.requests.request = reach
kb.requests.get = lambda url, **kw: reach("GET", url, **kw)
c = kb.app.test_client()
c.post("/printer/gcode/script", json={"script": "G28"}, headers=dict(H, **{"X-Real-IP": "100.64.0.7", "X-Forwarded-For": "100.64.0.7", "X-Forwarded-Proto": "https"})).close()
c.get("/server/info", headers=dict(H, **{"X-Real-IP": "100.64.0.7", "X-Forwarded-For": "100.64.0.7", "X-Forwarded-Proto": "https"})).close()
check("1.201.11: the proxy tells Moonraker nothing about who came in (no X-Forwarded-For, X-Real-IP, X-Forwarded-Proto)",
      len(reached) == 2 and not any({"x-forwarded-for", "x-real-ip", "x-forwarded-proto"} & h for _, _, h in reached), reached)
reached.clear()
c.post("/printer/emergency_stop", headers=dict(H, Origin="http://raspberrypi.local", **{"Sec-Fetch-Site": "same-origin"})).close()
check("1.203.1: a command reaches Moonraker without the browser's Origin: Moonraker refuses a page that is not at its own address",
      len(reached) == 1 and not {"origin", "sec-fetch-site", "host"} & reached[0][2], reached)
reached.clear()
commands = ["/printer/gcode/script?script=G28", "/printer/emergency_stop", "/printer/phase_correction/stop", "/printer/gcode/script/", "/printer//gcode/script",
            "/printer/info/", "/printer/print/pause"]
answers = [(path, m, c.open(path, method=m, headers=H, follow_redirects=True)) for path in commands for m in ("GET", "HEAD")]
check("1.201.11: a GET or HEAD never commands: 405 in Moonraker's form, and Moonraker gets nothing",
      not reached and all(r.status_code == 405 for _, _, r in answers) and answers[0][2].get_json() == {"error": {"code": 405, "message": "Method Not Allowed"}},
      [(p, m, r.status_code) for p, m, r in answers if r.status_code != 405] + reached)
# requests itself folds «..» away: /server/..%2Fprinter/... would reach Moonraker as /printer/...
dotted = ["/server/..%2Fprinter/emergency_stop", "/server/%2E%2E/printer/emergency_stop", "/machine/x/..%2F..%2Fprinter/emergency_stop",
          "/webcam/..%2Fprinter/emergency_stop", "/api/files/..%2F..%2Fprinter/emergency_stop", "/server/.%2Finfo"]
codes = [c.get(path, headers=H).status_code for path in dotted] + [c.post(dotted[0], headers=H).status_code]
check("1.201.11: an address with «.» or «..» in it goes nowhere (it would slip past the rule above)", not reached and codes == [404] * len(codes), (codes, reached))
reading = ["/printer/info", "/printer/objects/list", "/printer/objects/query?print_stats", "/printer/gcode/help", "/printer/query_endstops/status"]
codes = [c.get(path, headers=H).status_code for path in reading] + [c.post("/printer/emergency_stop", headers=H).status_code,
                                                                  c.get("/server/files/gcodes/..a.gcode", headers=H).status_code]
check("1.201.11: the five reading addresses, a POST and a file whose name starts with dots still pass", codes == [200] * 7 and len(reached) == 7, (codes, reached))

site = web_front.site_text(web_front.kept_locations(
    "server {\n    location /webcam2/ {\n        proxy_set_header Cookie $http_cookie;\n        proxy_pass http://192.168.1.30/;\n    }\n    include /etc/nginx/snippets/w.conf;\n}\n"))
blocks = dict((m.group(1).strip(), m.group(2)) for m in re.finditer(r"^    location ([^{]*)\{(.*?)\n    \}", site, re.M | re.S))
towards = [b for name, b in blocks.items() if name not in ("/", "= /_klippeye_auth")]
check("1.201.11: the site sends Moonraker no X-Forwarded-For, X-Real-IP or X-Forwarded-Proto, and still sends X-Forwarded-For to KlippEye",
      all('proxy_set_header %s "";' % h in blocks[n] for n in ("/websocket", "= /server/files/upload", "/api/files/") for h in ("X-Real-IP", "X-Forwarded-For", "X-Forwarded-Proto"))
      and "$remote_addr" not in "".join(towards) and "proxy_set_header X-Forwarded-For $remote_addr;" in blocks["/"] and "proxy_set_header X-Forwarded-For $remote_addr;" in blocks["= /_klippeye_auth"], site)
check("1.203.1: ... nor the browser's Host and Origin (without a Host line nginx sends Moonraker's own address)",
      all('proxy_set_header Origin "";' in blocks[n] and 'proxy_set_header Sec-Fetch-Site "";' in blocks[n] and "proxy_set_header Host" not in blocks[n]
          for n in ("/websocket", "= /server/files/upload", "/api/files/")) and "proxy_set_header Host $http_host;" in blocks["= /_klippeye_auth"], site)
live = {"X-Original-Method": "GET", "X-Original-URI": "/websocket?token=x"}
codes = [c.get("/api/auth/check", headers=dict(H, **dict(live, **extra))).status_code
         for extra in ({"Origin": "http://evil.example"}, {"Origin": "http://raspberrypi.local"}, {})]
check("1.203.1: ... so KlippEye refuses the WebSocket of another site's page; the dashboard's own and a program's pass", codes == [403, 204, 204], codes)
check("1.201.11: every copied location and every block towards Moonraker sets Cookie $klippeye_cookie, once; so does the server, for included files",
      len(towards) == 4 and all(b.count("proxy_set_header Cookie $klippeye_cookie;") == 1 and "$http_cookie" not in b for b in towards)
      and "\n    proxy_set_header Cookie $klippeye_cookie;\n" in site and "Cookie $klippeye_cookie" not in blocks["/"] + blocks["= /_klippeye_auth"]
      and access.COOKIE_NAME in site and web_front.site_text(web_front.kept_locations(site)) == site, site)

_inet6 = web_front.IF_INET6
web_front.IF_INET6 = os.path.join(DATA, "no-such-file")
v4 = web_front.site_text([], ("c.pem", "k.pem"))
web_front.IF_INET6 = os.path.join(DATA, "if_inet6")
open(web_front.IF_INET6, "w").write("00000000000000000000000000000001 01 80 10 80 lo\n")
v6 = web_front.site_text([], ("c.pem", "k.pem"))
web_front.IF_INET6 = _inet6
check("1.201.11: a kernel without IPv6 gets no [::] line, also with HTTPS; with IPv6 both are there",
      "[::]" not in v4 and "listen 443 ssl default_server;" in v4 and "listen [::]:80 default_server;" in v6 and "listen [::]:443 ssl default_server;" in v6, v4[:700])

_ng3 = tempfile.mkdtemp(prefix="nginx_restore_")
os.makedirs(os.path.join(_ng3, "conf.d"))
web_front.NGINX, web_front.TEST, web_front.RELOAD = _ng3, "true", "true"
_page = os.path.join(_ng3, "conf.d", "page.conf")
open(_page, "w").write("server {\n    listen 80 default_server;\n    listen [::]:80 default_server;\n    root /tmp;\n}\n")
web_front.main()
_text = open(_page).read()   # read first: "w" empties the file
open(_page, "w").write(_text.replace("    root", "    include /etc/nginx/snippets/plugin.conf;\n    root"))
web_front.restore()
after = open(_page).read()
web_front.main()
open(_page, "w").write("server {\n    listen 81;\n}\n")   # the number of listen lines changed: the kept copy
web_front.restore()
copied = open(_page).read()
web_front.NGINX, web_front.TEST, web_front.RELOAD = _saved
check("1.201.11: restore keeps what a plugin added to the moved page and puts it back on port 80",
      "include /etc/nginx/snippets/plugin.conf;" in after and "listen 80 default_server;" in after and "listen [::]:80 default_server;" in after, after)
check("1.201.11: restore copies the kept file when the listen lines no longer match", "listen [::]:80 default_server;" in copied and "plugin.conf" in copied, copied)


def cert_info(path):
    days = lambda n: subprocess.run(["openssl", "x509", "-in", path, "-noout", "-checkend", str(n * 86400)], capture_output=True).returncode == 0
    text = subprocess.run(["openssl", "x509", "-in", path, "-noout", "-ext", "extendedKeyUsage"], capture_output=True, text=True).stdout
    return days(799) and not days(801), "TLS Web Server Authentication" in text


folder = tempfile.mkdtemp()
cert, key = https_relay.ensure_certificate(folder, names=["p"], addresses=[])
check("1.201.11: a certificate made now lasts 800 days and is a server's (serverAuth)", cert_info(cert) == (True, True), cert_info(cert))
pem, secret = open(cert).read(), open(key).read()
https_relay.ensure_certificate(folder)
check("1.201.11: a good certificate is kept", open(cert).read() == pem)
for days in (30, 3650):
    subprocess.run(["openssl", "req", "-x509", "-key", key, "-days", str(days), "-subj", "/CN=old", "-out", cert], check=True, capture_output=True)
    old = open(cert).read()
    https_relay.ensure_certificate(folder, names=["p"], addresses=[])
    check("1.201.11: a certificate with %d days left is made again, with the same key" % days,
          open(cert).read() != old and cert_info(cert) == (True, True) and open(key).read() == secret)

# nginx serves HTTPS: a new certificate runs «web main» again
kb.web_status = lambda: {"main": True}
runs = []
kb.web_run = lambda arguments: (runs.append(arguments), (True, ""))[1]
kb._https_apply({"enabled": True, "port": 8443})
kb._https_apply({"enabled": True, "port": 8443})
check("1.201.11: behind nginx a new certificate runs «web main» again, an unchanged one does not", len(runs) == 1 and runs[0][:2] == ["main", "--https"], runs)

for bad in ("[]", '"x"', "5", "null"):
    open(kb.HTTPS_FILE, "w").write(bad)
    try:
        got = kb._https_settings()
    except Exception as error:  # noqa: BLE001
        got = error
    check("1.201.11: https.json holding %s: HTTPS off" % bad, got == {"enabled": False, "port": kb.HTTPS_DEFAULT_PORT}, got)
os.remove(kb.HTTPS_FILE)

# --- 1.201.11, round 2: the same mistake elsewhere, and what a failed renewal does -----------------------------------------------
kb.ACCESS.save(access.clear_password(kb.ACCESS.load()))
asked = []
_real = (kb.requests.get, kb.requests.request)
kb.requests.get = lambda url, **kw: (asked.append(kb.requests.Request("GET", url).prepare().url), Answer())[1]
kb.requests.request = lambda method, url, **kw: (asked.append(url), Answer())[1]
c = kb.app.test_client()
c.get("/webcam/%252e%252e/printer/emergency_stop", headers=H).close()
c.get("/webcam2/%252E%252E/printer/gcode/script?script=G28", headers=H).close()
check("1.201.11: a doubly encoded «..» stays encoded on the way to the camera's nginx",
      asked == [kb.CAMERA_NGINX_URL + "/%252e%252e/printer/emergency_stop", kb.CAMERA_NGINX_URL + "2/%252E%252E/printer/gcode/script?script=G28"], asked)

photos = []
_fetch = kb.monitor.fetch_picture
kb.monitor.fetch_picture = lambda url, timeout=4: (photos.append(url), type("P", (), {"ok": True, "status_code": 200, "headers": {"Content-Type": "image/jpeg"}, "content": b"x" * 600})())[1]
evil_url = "http://127.0.0.1:7125/printer/emergency_stop"
r = c.get("/api/camera/snapshot?url=" + evil_url, headers=H)
check("1.201.11: a GET never chooses the address the camera's photo is taken from (a picture tag on any website could)", r.status_code == 405 and not photos, (r.status_code, photos))
r = c.post("/api/camera/snapshot", json={"url": "http://192.168.1.30/snap.jpg"}, headers=H)
cross = c.post("/api/camera/snapshot", data='{"url": "%s"}' % evil_url, content_type="text/plain", headers=dict(H, Origin="http://evil.example"))
check("1.201.11: «Try» sends it by POST; a POST from another website is refused", r.status_code == 200 and cross.status_code == 403 and photos == ["http://192.168.1.30/snap.jpg"], (r.status_code, cross.status_code, photos))
check("1.201.11: ... and a guest may not send it", not access.guest_may("POST", "/api/camera/snapshot", {}, ""))
kb.monitor.fetch_picture = _fetch

asked.clear()
Answer.raise_for_status = lambda self: None
refused_read = []
for name in ("../../../printer/emergency_stop", "a/./b.gcode"):
    try:
        kb._read_gcode(name)
    except ValueError:
        refused_read.append(name)
kb.requests.get = lambda url, **kw: (asked.append(url), type("G", (), {"status_code": 200, "raise_for_status": lambda s: None, "iter_content": lambda s, n: iter([b"G1"])})())[1]
check("1.201.11: the calibration's markers file cannot be an address outside the G-code files",
      len(refused_read) == 2 and not asked and kb._read_gcode("sub/..m.gcode") == "G1" and asked[0].endswith("/server/files/gcodes/sub/..m.gcode"), (refused_read, asked))
kb.requests.get, kb.requests.request = _real

plain = "".join("    location %s {\n        proxy_pass http://apiserver;\n    }\n" % path for path in
                ("/printer", "/printer/", "= /server", "^~ /machine/", "/access", "/api/", "~ ^/(printer|server)/", "~* ^/PRINTER/",
                 "/webcam/", "^~ /server/phase-correction/", "~ ^/webcam[0-9]+/"))
kept = [b.split("{")[0].split()[-1] for b in web_front.kept_locations("server {\n%s}\n" % plain)]
check("1.201.11: a location of the old page that goes to Moonraker is not copied onto port 80 (it would skip the GET rule)",
      kept == ["/webcam/", "/server/phase-correction/", "^/webcam[0-9]+/"], kept)

for how in ('proxy_set_header Cookie "$http_cookie";', "proxy_set_header Cookie '$http_cookie';", "proxy_http_version 1.1; proxy_set_header Cookie $http_cookie; proxy_buffering off;"):
    out = web_front._cleaned("    location /x/ {\n        %s\n        proxy_pass http://m/;\n    }" % how)
    check("1.201.11: the browser's cookie goes however it was written: %s" % how, "$http_cookie" not in out and out.count("Cookie $klippeye_cookie;") == 1
          and ("proxy_buffering off;" in out) == ("buffering" in how), out)

# «web main» run again on KlippEye's own site: a failure leaves it on port 80, as before the run
_ng4 = tempfile.mkdtemp(prefix="nginx_again_")
os.makedirs(os.path.join(_ng4, "conf.d"))
web_front.NGINX, web_front.TEST, web_front.RELOAD = _ng4, "true", "true"
_page = os.path.join(_ng4, "conf.d", "page.conf")
open(_page, "w").write("server {\n    listen 80;\n}\n")
web_front.main()
_ours, _moved = os.path.join(_ng4, "conf.d", "klippeye.conf"), open(_page).read()
_late = os.path.join(_ng4, "conf.d", "late.conf")
for what in ("TEST", "RELOAD"):
    open(_late, "w").write("server {\n    listen 80;\n}\n")   # a page installed since: this run moves it
    web_front.TEST, web_front.RELOAD = "true", "true"
    if not os.path.exists(_ours):
        web_front.main()
    before = open(_ours).read()
    web_front.TEST, web_front.RELOAD = "true", "true"
    setattr(web_front, what, "false")
    ok_, message = web_front.main(("c.pem", "k.pem"))
    check("1.201.11: «web main» again that fails at %s: our site and the other files as they were, KlippEye stays on port 80" % what,
          not ok_ and os.path.exists(_ours) and open(_ours).read() == before and open(_late).read() == "server {\n    listen 80;\n}\n" and open(_page).read() == _moved
          and not os.path.exists(os.path.join(web_front.backup_dir(), "late.conf")), message)
web_front.NGINX, web_front.TEST, web_front.RELOAD = _saved
check("1.201.11: the reload starts an nginx that a bad certificate had left down", "reload-or-restart nginx" in open(web_front.__file__).read())

folder = tempfile.mkdtemp()
cert, key = https_relay.ensure_certificate(folder, names=["p"], addresses=[])
other_key = open(https_relay.ensure_certificate(tempfile.mkdtemp(), names=["p"], addresses=[])[1]).read()
for what, text in (("damaged", "junk"), ("another certificate's", other_key)):
    open(key, "w").write(text)
    https_relay.ensure_certificate(folder, names=["p"], addresses=[])
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    try:
        context.load_cert_chain(cert, key)
        loads = True
    except OSError:
        loads = False
    check("1.201.11: a key that is %s: the pair is made again" % what, loads and (os.stat(key).st_mode & 0o077) == 0)

# 1.201.22: a new certificate that cannot be written (a full card) leaves the old pair serving, while it has not ended
_run = https_relay.subprocess.run


def _full_card(command, *a, **k):
    if "req" not in command:
        return _run(command, *a, **k)
    if k.get("check"):
        raise subprocess.CalledProcessError(1, command, stderr=b"No space left on device")
    return subprocess.CompletedProcess(command, 1)


for days, kept in ((30, True), (3650, True), (0, False)):
    folder = tempfile.mkdtemp()
    cert, key = https_relay.ensure_certificate(folder, names=["p"], addresses=[])
    subprocess.run(["openssl", "req", "-x509", "-key", key, "-days", str(days or 1), "-subj", "/CN=old", "-out", cert], check=True, capture_output=True)
    if not days:   # one that has ended: «req» takes no date in the past, «x509» does
        subprocess.run(["openssl", "x509", "-in", cert, "-signkey", key, "-days", "-1", "-out", cert], check=True, capture_output=True)
    old = open(cert).read()
    https_relay.subprocess.run = _full_card
    try:
        got = https_relay.ensure_certificate(folder, names=["p"], addresses=[]) == (cert, key) and open(cert).read() == old
    except subprocess.CalledProcessError:
        got = False
    https_relay.subprocess.run = _run
    check("1.201.22: no new certificate can be written, the old one has %d days: %s" % (days, "it is served" if kept else "the error, as before"), got == kept)



def _empty_card(command, *a, **k):   # a full card as OpenSSL really behaves: it returns 0 and leaves empty files
    if "req" not in command:
        return _run(command, *a, **k)
    if _key_refused and "-key" in command:
        return subprocess.CompletedProcess(command, 1)
    for flag in ("-out", "-keyout"):
        if flag in command:
            open(command[command.index(flag) + 1], "w").close()
    return subprocess.CompletedProcess(command, 0)


for _key_refused, how in ((False, "the key there is"), (True, "a new key")):
    folder = tempfile.mkdtemp()
    cert, key = https_relay.ensure_certificate(folder, names=["p"], addresses=[])
    subprocess.run(["openssl", "req", "-x509", "-key", key, "-days", "30", "-subj", "/CN=old", "-out", cert], check=True, capture_output=True)
    old = (open(cert, "rb").read(), open(key, "rb").read())
    https_relay.subprocess.run = _empty_card
    try:
        got = https_relay.ensure_certificate(folder, names=["p"], addresses=[]) == (cert, key)
    except (OSError, subprocess.SubprocessError):
        got = False
    https_relay.subprocess.run = _run
    now = (open(cert, "rb").read(), open(key, "rb").read())
    check("... openssl returns 0 and writes nothing (%s): certificate and key stay as they were" % how, got and now == old, (got, len(now[0]), len(now[1])))

cert, key = https_relay.ensure_certificate(tempfile.mkdtemp(), names=["p"], addresses=[])
with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
relay = https_relay.HttpsRelay(port, 1, cert, key, log=lambda *a: None)
relay.start()
served = getattr(https_relay, "served_fingerprint", lambda p: "missing")(port)
relay.stop()
check("1.201.11: the certificate being served is read from the port; nobody there: None", served == https_relay.fingerprint(cert) and getattr(https_relay, "served_fingerprint", lambda p: "missing")(port) is None, served)

kb.web_status = lambda: {"main": True}
runs = []
kb.web_run = lambda arguments: (runs.append(arguments), (True, ""))[1]
_served = getattr(https_relay, "served_fingerprint", None)
https_cert = os.path.join(kb.DATA_DIR, "https", "https-cert.pem")
https_relay.served_fingerprint = lambda *a, **k: https_relay.fingerprint(https_cert)
kb._https_apply({"enabled": True, "port": 8443})
runs.clear()
open(https_cert, "w").close()   # a power cut: the file is there and empty
kb._https_apply({"enabled": True, "port": 8443})
check("1.201.11: an empty certificate behind nginx is made again and «web main» runs", len(runs) == 1 and os.path.getsize(https_cert) > 0, (runs, kb._HTTPS["error"]))
for served, wanted, what in (("AA", 1, "nginx still serves the old one (the last «web main» failed)"), (None, 0, "nobody answers on 443")):
    runs.clear()
    https_relay.served_fingerprint = lambda *a, served=served, **k: served
    kb._https_apply({"enabled": True, "port": 8443})
    check("1.201.11: nothing new made, %s: «web main» runs %d time(s)" % (what, wanted), len(runs) == wanted, runs)
https_relay.served_fingerprint = _served

# --- 42: passwords sent at the same moment ---------------------------------------------------------------------------------
kb.ACCESS.save(access.set_password(kb.ACCESS.load(), "segreta123"))
kb.ACCESS_THROTTLE.failures["127.0.0.1"] = (6, 0)   # the wait has just run out
codes = []


def one(i):
    codes.append(kb.app.test_client().post("/api/auth/login", json={"password": "burst%d" % i}, headers=H).status_code)


threads = [threading.Thread(target=one, args=(i,)) for i in range(12)]
[t.start() for t in threads]
[t.join() for t in threads]
_throttle = access.Throttle()
for _i in range(5):
    _throttle.begin("10.0.0.9", now=1000.0)
_left = _throttle.begin("10.0.0.9", now=1001.7)
check("1.201.22: in the last second of the wait it says 2 seconds, never «1 seconds»", _left == 2, _left)
check("1.147.0: 12 wrong passwords at the same moment after the wait: one is checked, the others told to wait", codes.count(401) == 1 and codes.count(429) == 11, codes)

# --- 44: a slicer's connection test with the password on ---------------------------------------------------------------------
slicer = dict(H, **{"X-Api-Key": "anything", "User-Agent": "OrcaSlicer/2.1"})
check("1.147.0: a slicer's connection test with the password on fails (401) like its upload would",
      kb.app.test_client().get("/api/version", headers=slicer).status_code == 401 and kb.app.test_client().post("/api/files/local", headers=slicer, data=b"G28").status_code == 401)

# --- 40: the HTTPS relay: one request per connection ------------------------------------------------------------------------
check("1.147.0: the relay asks the service to close after every answer, whatever the client's Upgrade header says",
      b"Connection: close" in https_relay.forward_head(b"POST /api/auth/login HTTP/1.1\r\nHost: x\r\nUpgrade: nothing\r\nConnection: keep-alive", "1.2.3.4")
      and b"Connection: close" in https_relay.forward_head(b"GET /websocket HTTP/1.1\r\nUpgrade: websocket\r\nConnection: Upgrade", "1.2.3.4"))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


received = []
bport, rport = free_port(), free_port()
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", bport))
srv.listen(5)


def backend():
    conn, _ = srv.accept()
    buf = b""
    while True:
        data = conn.recv(65536)
        if not data:
            return
        buf += data
        while b"\r\n\r\n" in buf:
            head, buf = buf.split(b"\r\n\r\n", 1)
            received.append(head.decode())
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            if b"connection: close" in head.lower():   # what a real HTTP server does
                conn.close()
                return


threading.Thread(target=backend, daemon=True).start()
cert, key = https_relay.ensure_certificate(tempfile.mkdtemp(), names=["localhost"], addresses=[])
relay = https_relay.HttpsRelay(rport, bport, cert, key, log=lambda *a: None)
relay.start()
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
tls = ctx.wrap_socket(socket.create_connection(("127.0.0.1", rport)), server_hostname="localhost")
tls.settimeout(3)
tls.sendall(b"POST /api/auth/login HTTP/1.1\r\nHost: x\r\nUpgrade: nothing\r\nConnection: keep-alive\r\nContent-Length: 0\r\n\r\n")
time.sleep(0.3)
tls.recv(1000)
try:
    tls.sendall(b"POST /api/auth/login HTTP/1.1\r\nHost: x\r\nX-Forwarded-For: 10.9.9.9\r\nContent-Length: 0\r\n\r\n")
except OSError:
    pass
time.sleep(0.3)
spoofed = [h for h in received if "10.9.9.9" in h]
check("1.147.0: a second request with its own X-Forwarded-For never reaches the service", len(received) == 1 and not spoofed, received)
relay.stop()

# --- the dashboard that asks to log out every other device is never sent to /login by its own requests in flight ----------------
kb.ACCESS.save(access.set_password(kb.ACCESS.load(), "segreta123"))
settings = kb.ACCESS.load()
mine = access.make_token(settings, now=time.time() - 50)       # this device's cookie (the one in flight)
other = access.make_token(settings, now=time.time() - 100)     # another device
same_second = access.make_token(settings, now=time.time() - 50)   # a device that logged in in the same second as this one
before = device(mine).get("/api/version", headers=H).status_code
r = device(mine).post("/api/auth/logout_all", headers=H)
new = cookie_of(r)
check("1.147.0: «log out the others»: the asking device gets a new cookie; the others are out at once",
      before == 200 and r.status_code == 200 and new and device(other).get("/api/version", headers=H).status_code == 401
      and device(same_second).get("/api/version", headers=H).status_code == 401
      and device(new).get("/api/version", headers=H).status_code == 200)
check("1.147.0: ... a request of the asking device that was already on its way with the old cookie still works (no sudden /login)",
      device(mine).get("/api/version", headers=H).status_code == 200)
kb.LOGOUT_GRACE_S = 0
mine2 = access.make_token(kb.ACCESS.load(), now=time.time() - 40)
device(mine2).post("/api/auth/logout_all", headers=H)
check("1.147.0: ... only for a few seconds", device(mine2).get("/api/version", headers=H).status_code == 401)

# --- 1.198.11: the camera behind the password, guests, body size, threads, locks, texts ----------------------------------------
import texts  # noqa: E402
settings = access.set_guest_password(access.set_password(kb.ACCESS.load(), "segreta123"), "ospite4567")
kb.ACCESS.save(settings)
admin = access.make_token(settings)
guest = access.make_token(settings, role="guest")
token = kb.ACCESS.internal_token()


class Photo:
    """What requests.get gives for a picture: a context manager with a body."""
    ok, status_code = True, 200

    def __init__(self, kind="image/jpeg"):
        self.headers = {"Content-Type": kind}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_content(self, chunk_size=1):
        return iter([b"p" * 2000])

    def close(self):
        pass


seen = []
kb.requests.get = lambda url, **kw: (seen.append((url, kw.get("headers") or {})), Photo())[1]
kb.monitor.fetch_picture("http://127.0.0.1/webcam/?action=snapshot")
kb.monitor.fetch_picture("http://10.0.0.5/x")
kb.monitor.fetch_picture("http://127.0.0.1.evil.example/webcam/")
kb.monitor.fetch_picture("http://127.0.0.1:8085/webcam/")
check("1.198.11: the internal token goes only to the camera's own address (finding 2)",
      seen[0][1].get(access.HEADER_INTERNAL) == token and not any(access.HEADER_INTERNAL in h for _, h in seen[1:]), seen)
seen.clear()
r = device(admin).get("/webcam/?action=snapshot", headers=H)
check("1.198.11: the camera on port 8085 sends it too", r.status_code == 200 and seen and seen[-1][1].get(access.HEADER_INTERNAL) == token, (r.status_code, seen))
seen.clear()
r = device(guest).get("/api/print/snapshot", headers=H)
check("1.198.11: /api/print/snapshot reads one picture (not a stream) with the token (findings 2, 16)",
      r.status_code == 200 and r.get_data() == b"p" * 2000 and seen and seen[-1][1].get(access.HEADER_INTERNAL) == token, (r.status_code, seen))
kb.requests.get = lambda url, **kw: Photo("multipart/x-mixed-replace")
check("1.198.11: ... and a stream address gives 502, it does not hold a thread", device(guest).get("/api/print/snapshot", headers=H).status_code == 502)

check("1.198.11: a guest may not make the Raspberry fetch an address (?url=), nor repeat or type a key, nor read configfile (findings 3, 15)",
      not access.guest_may("GET", "/api/camera/snapshot", {"url": "http://a/"}, "url=http://a/")
      and access.guest_may("GET", "/api/camera/snapshot", {}, "")
      and not access.guest_may("GET", "/server/files/list", {"root": "gcodes"}, "root=gcodes&root:str=config")
      and not access.guest_may("GET", "/server/files/list", {"root": "gcodes"}, "root=gcodes&root=config")
      and not access.guest_may("GET", "/printer/objects/query", {"configfile": ""}, "configfile")
      and not access.guest_may("GET", "/printer/objects/query", {"configfile": "config"}, "configfile=config")
      and not access.guest_may("GET", "/printer/objects/query", {"configfile": "config"}, "configfile=config")
      and not access.guest_may("GET", "/printer/objects/query", {"configfile": "settings,config"}, "configfile=settings,config")
      and access.guest_may("GET", "/printer/objects/query", {"configfile": "settings"}, "configfile=settings")
      and access.guest_may("GET", "/printer/objects/query", {"webhooks": "state", "configfile": "save_config_pending"}, "webhooks=state&configfile=save_config_pending")
      and access.guest_may("GET", "/printer/objects/query", {"extruder": ""}, "extruder")
      and access.guest_may("GET", "/server/files/list", {"root": "gcodes"}, "root=gcodes"))
for query in ("/api/camera/snapshot?url=http://192.168.1.30/snap.jpg", "/server/files/list?root=gcodes&root:str=config", "/printer/objects/query?configfile=config"):
    check("1.198.11: the guard refuses a guest for " + query, device(guest).get(query, headers=H).status_code == 403)
via_nginx = dict(H, **{"X-Original-Method": "GET", "X-Original-URI": "/server/files/list?root=gcodes&root=config"})
check("1.198.11: ... also behind nginx's auth_request", device(guest).get("/api/auth/check", headers=via_nginx).status_code == 403)
check("1.198.11: ... and a guest still sees the printer's objects", device(guest).get("/printer/objects/query?extruder", headers=H).status_code != 403)

kb.requests.request = lambda *a, **k: Photo()
check("1.198.11: ... an upload path with a suffix (/api/filesX) is not exempt from the size limit",
      device(admin).post("/api/filesX", data=b"{" + b"1" * (9 * 1024 * 1024), content_type="application/json", headers=H).status_code == 413)
big = b"{" + b"1" * (9 * 1024 * 1024)
r = kb.app.test_client().post("/api/auth/login", data=big, content_type="application/json", headers=H)
check("1.198.11: 9 MB to the public login is refused with 413 before any parsing (finding 6)", r.status_code == 413, r.status_code)
r = device(guest).post("/webcam/x", data=big, content_type="application/json", headers=H)
check("1.198.11: ... also for a guest's camera POST", r.status_code == 413, r.status_code)
r = device(admin).post("/server/files/upload", data=big, content_type="application/octet-stream", headers=H)
check("1.198.11: ... but a file upload to Moonraker is not limited", r.status_code != 413, r.status_code)

status = kb.app.test_client().get("/api/auth/status", headers=H).get_json()
check("1.198.11: the public status shows no host names and no network setting (finding 49)", "allowed_hosts" not in status and "network_checks" not in status, status)
status = device(admin).get("/api/auth/status", headers=H).get_json()
check("1.198.11: ... the admin still sees them", "allowed_hosts" in status and "network_checks" in status, status)

check("1.198.11: the AI is asked by POST only (finding 47)", device(admin).get("/api/logs/analyze", headers=H).status_code == 405)

for lang in ("nl", "cs", "ja", "tr", "de"):
    page = kb.app.test_client(use_cookies=False).get("/login", headers=dict(H, Cookie="klippeye_lang=" + lang)).get_data(as_text=True)
    check("1.198.11: the login page speaks " + lang + " (finding 19)", texts.bt("Log in", lang) != "Log in" and texts.bt("Log in", lang) in page
          and texts.bt("Wrong password.", lang) != "Wrong password.", lang)
kb.ACCESS_THROTTLE.failures.clear()
r = kb.app.test_client(use_cookies=False).post("/api/auth/login", json={"password": "no"}, headers=dict(H, Cookie="klippeye_lang=nl"))
check("1.198.11: a refusal speaks nl", r.get_json()["message"] == texts.bt("Wrong password.", "nl") != "Wrong password.", r.get_json())

done = []
kb.ACCESS_EDIT.acquire()
thread = threading.Thread(target=lambda: (device(admin).post("/api/auth/guest/remove", json={"current": "segreta123"}, headers=H), done.append(1)))
thread.start()
time.sleep(0.4)
waited = not done
kb.ACCESS_EDIT.release()
thread.join(5)
check("1.198.11: changing access.json waits for the lock held over load, change and save (finding 48)", waited and done, (waited, done))
kb.notify_store.lock.acquire()
done.clear()
thread = threading.Thread(target=lambda: (kb.notify_store.set_ntfy({"enabled": False}), done.append(1)))
thread.start()
time.sleep(0.4)
waited = not done
kb.notify_store.lock.release()
thread.join(5)
check("1.198.11: ... and notifier.json the same", waited and done, (waited, done))

kb.requests.get = lambda url, **kw: Photo()
for _ in range(4):
    kb.CAMERA_STREAMS.acquire()
r = device(admin).get("/webcam/?action=stream", headers=H)
check("1.198.11: a fifth camera stream gets 503 at once (finding 16)", r.status_code == 503, r.status_code)
for _ in range(4):
    kb.CAMERA_STREAMS.release()
r = device(admin).get("/webcam/?action=stream", headers=H)
r.get_data()
r.close()
free = [kb.CAMERA_STREAMS.acquire(blocking=False) for _ in range(4)]
check("1.198.11: ... and the place is free again when the answer has ended", r.status_code == 200 and all(free), (r.status_code, free))
for ok in free:
    if ok:
        kb.CAMERA_STREAMS.release()

kb.read_apk_info = lambda: {"available": True, "version": "1.0.0", "size": 5, "sha256": "0" * 64, "asset": "https://example.invalid/a.apk"}
kb._apk_download_lock.acquire()
started = time.time()
r = kb.app.test_client().get("/app/KlippEye.apk", headers=H)
kb._apk_download_lock.release()
check("1.198.11: the app download is answered 503 at once when another one is running", r.status_code == 503 and time.time() - started < 2, (r.status_code, time.time() - started))

print("\n%d check(s) failed" % len(FAILS) if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
