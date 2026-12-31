"""
KlippEye backend - serves the dashboard (Flask), runs the AI print monitor (OpenCV) and bridges to Moonraker.

Part of the KlippEye project (folder ~/klippeye, see README.md): this file is in backend/, the dashboard in frontend/, the
release in VERSION. It grew out of the "V18" backend of the VzBot days (real data and commands, camera, ZeroTier, fixes for
Groq's 404 and 413) with what release 1.0 and later added:

  * the AI monitor thresholds (sensitivity, how many anomalies, how often, start after N seconds, watched area...) are
    settings: read and changed through /api/backend/config (the dashboard has the menu) and saved in
    <data folder>/monitor.json. A missing or damaged file means "default values": it never stops the start;
  * /api/version tells the release, the interface level (API_LEVEL) and the commit; the release comes from VERSION;
  * the data folder (default ~/printer_data/klippeye, changed with KLIPPEYE_DATA)
    keeps what belongs to the Raspberry and not to the code: settings, AI key (mode 600), notifications. Code updates
    (Moonraker's update manager) never touch it;
  * the bridge to Moonraker waits up to 10 minutes for long operations (/machine/update/...) instead of 10 seconds;
  * the Android app: the APK is built by GitHub; the backend downloads it from the release the first time a phone asks
    (apk/version.json names it) and offers it to the phone (/api/app/version says which version, /app/KlippEye.apk is the file);
  * texts for people are in English and translated with the dashboard's dictionaries (bt()).
"""
import functools
import glob
import gzip
import hashlib
import hmac
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from html import escape

import requests
from flask import Flask, Response, jsonify, redirect, request
from flask import send_from_directory as _flask_send_from_directory
from flask import send_file as _flask_send_file

try:  # optional since 1.2.0: only needed with KLIPPEYE_CORS (development)
    from flask_cors import CORS
except ImportError:
    CORS = None

app = Flask(__name__)
# CORS: no longer open to every site (1.2.0). The dashboard and the app talk to the backend from its own origin; see ACCESS.

MOONRAKER_URL = "http://127.0.0.1:7125"
CAMERA_NGINX_URL = "http://127.0.0.1/webcam"
PORT = int(os.environ.get("KLIPPEYE_PORT") or 8085)  # 8085; a second printer's instance takes its own from server.json (1.175.0)

# === BASE: release, data folder, saved settings ===========================================
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(BACKEND_DIR)  # ~/klippeye: the repository folder (backend/, frontend/, VERSION...)
API_LEVEL = 2  # goes up when the "language" between backend and dashboard changes (the dashboard says which one it needs)
START_TS = time.time()


def _read_release():
    """The release is written in VERSION (next to backend/, frontend/...). Without the file (backend copied alone): 'development'."""
    try:
        with open(os.path.join(REPO_DIR, "VERSION"), encoding="utf-8") as f:
            value = f.read().strip()
        if re.fullmatch(r"[0-9A-Za-z.+_-]{1,32}", value):
            return value
    except OSError:
        pass
    return "development"


RELEASE = _read_release()


def send_file(path, **options):
    """Flask's send_file, also with Flask 1.x (Debian 11 «Bullseye», Raspberry Pi OS before 2023), where download_name was
    called attachment_filename and max_age cache_timeout."""
    try:
        return _flask_send_file(path, **options)
    except TypeError:
        old = dict(options)
        if "download_name" in old:
            old["attachment_filename"] = old.pop("download_name")
        if "max_age" in old:
            old["cache_timeout"] = old.pop("max_age")
        return _flask_send_file(path, **old)


def send_from_directory(folder, name, **options):
    """The same for Flask's send_from_directory, which in 1.x hands max_age on to send_file and fails (1.201.12)."""
    try:
        return _flask_send_from_directory(folder, name, **options)
    except TypeError:
        options["cache_timeout"] = options.pop("max_age", None)
        return _flask_send_from_directory(folder, name, **options)


def _default_data_dir():
    chosen = (os.environ.get("KLIPPEYE_DATA") or "").strip()
    if chosen:
        return os.path.abspath(os.path.expanduser(chosen))
    home = os.path.expanduser("~")
    if os.path.isdir(os.path.join(home, "printer_data")):
        return os.path.join(home, "printer_data", "klippeye")
    return os.path.join(home, "klippeye_data")


DATA_DIR = _default_data_dir()


def _read_server_file():
    """1.175.0: server.json in the data folder, written by install.sh --moonraker / --instance --port: where Moonraker
    answers and the backend's port. Read once at start; no file (the usual case) keeps Moonraker and 8085."""
    try:
        with open(os.path.join(DATA_DIR, "server.json"), encoding="utf-8") as f:
            given = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        print("[DATA] server.json not used: %s" % error)
        return {}
    return given if isinstance(given, dict) else {}


_SERVER = _read_server_file()
if re.fullmatch(r"https?://[^/\s]+", str(_SERVER.get("moonraker_url") or "")):
    MOONRAKER_URL = _SERVER["moonraker_url"]
    # the camera sits behind the nginx of the machine Moonraker runs on (port 80 there)
    _host = urllib.parse.urlsplit(MOONRAKER_URL).hostname or "127.0.0.1"
    CAMERA_NGINX_URL = "http://%s/webcam" % ("[%s]" % _host if ":" in _host else _host)
SERVICE_NAME = _SERVER["service"] if re.fullmatch(r"klippeye-[a-z0-9][a-z0-9-]{0,19}", str(_SERVER.get("service") or "")) else "klippeye"
if not os.environ.get("KLIPPEYE_PORT") and type(_SERVER.get("port")) is int and 1024 <= _SERVER["port"] <= 65535:
    PORT = _SERVER["port"]


MONITOR_CONFIG_PATH = os.path.join(DATA_DIR, "monitor.json")   # the AI monitor thresholds


# === ACCESS (1.2.0): optional password, network checks, permissions of the secrets ===================================
# The Flask-free part lives in backend/access.py (also used by `klippeye password` and `klippeye access`).
# Always on (also without a password), can be turned off with `klippeye access network-checks off`:
#   * host name: answer only when the Raspberry is called by an IP address, a home-network name or a name added by hand
#     (an internet domain that "points" at the Raspberry cannot drive it: protection against DNS rebinding);
#   * origin: a command (POST, PUT, DELETE) sent by a page of another site is refused. A browser says nothing about where a
#     plain-http GET comes from (Sec-Fetch-Site only exists on HTTPS), so a GET never commands: see moonraker_proxy.
# With the password on, a request also needs the session cookie or the internal token of the services on the Raspberry.
sys.path.insert(0, BACKEND_DIR)
import access  # noqa: E402
import atomic  # noqa: E402  (1.133.1: the one safe way to write a file)
from atomic import write_json_atomic  # noqa: E402
from texts import LANGUAGES, LANGUAGE_NAMES, bt, btn  # noqa: E402  (1.196.3: the texts live in texts.py)


def _load_part(name, **wiring):
    """Loads backend/<name>.py as a module of its own for this service, with `host` (this module: its names are read when used) and `wiring` already set. Each copy of
    this module (a test loads it more than once, each with its own data folder) gets parts of its own. (1.198.23)"""
    spec = importlib.util.spec_from_file_location("%s.%s" % (__name__, name), os.path.join(BACKEND_DIR, name + ".py"))
    part = importlib.util.module_from_spec(spec)
    part.host = sys.modules[__name__]
    for key, value in wiring.items():
        setattr(part, key, value)
    sys.modules[spec.name] = part
    spec.loader.exec_module(part)
    return part


ACCESS = access.Store(DATA_DIR)
ACCESS_THROTTLE = access.Throttle()
WEB_ICONS = ("icon-192.png", "icon-512.png", "icon-maskable-512.png")   # 1.168.0: frontend/icons/, made by frontend/tools/make_favicon.py
# 1.168.0: the browser fetches the manifest and its icons without the login cookie, so they are public like the login page
ACCESS_PUBLIC = {"/login", "/api/auth/status", "/api/auth/login", "/api/app/version", "/app/KlippEye.apk", "/manifest.webmanifest"} | {"/icons/" + n for n in WEB_ICONS}
MAX_BODY = 8 * 1024 * 1024   # 1.198.11: a request body over this is refused (413), except the routes that really receive files:
UPLOAD_PATHS = ("/server/files/upload", "/api/files", "/api/local_model/personal/import")   # Moonraker's upload, the slicers' upload, the personal import
ACCESS_CROSS_SITE_OK = ("/app/",)   # the APK may be downloaded from an outside link
_CORS_ORIGINS = [o.strip() for o in (os.environ.get("KLIPPEYE_CORS") or "").split(",") if o.strip()]  # development only
if _CORS_ORIGINS and CORS is not None:
    CORS(app, resources={r"/*": {"origins": _CORS_ORIGINS}})

LANG_COOKIE = "klippeye_lang"  # set by the dashboard: the language it is shown in on that device


def _lang():
    """The language of the person making this request: the dashboard's choice (cookie), else the browser's."""
    try:
        chosen = request.cookies.get(LANG_COOKIE)
        if chosen in LANGUAGES:
            return chosen
        best = request.accept_languages.best_match(list(LANGUAGES)) or "en"
        return best if best in LANGUAGES else "en"
    except Exception:
        return "en"


_SHARED_LANGUAGE = {"value": "en", "at": float("-inf")}


def shared_language():
    """The language chosen for the notifications in the dashboard (shared by every phone): what the AI monitor writes in.
    Read from Moonraker's database at most once a minute; English until a dashboard has saved one."""
    now = time.time()
    if now - _SHARED_LANGUAGE["at"] >= 60:
        _SHARED_LANGUAGE["at"] = now
        try:
            answer = requests.get(MOONRAKER_URL + "/server/database/item?namespace=klippeye&key=settings", timeout=2).json()
            value = ((answer.get("result") or {}).get("value") or {}).get("language")
            if value in LANGUAGES:
                _SHARED_LANGUAGE["value"] = value
        except Exception:
            pass
    return _SHARED_LANGUAGE["value"]


import camera_snapshot  # noqa: E402

_SNAPSHOT = {"value": camera_snapshot.DEFAULT, "at": float("-inf")}


def _camera_origin():
    """Where the Raspberry's own nginx answers (the origin of CAMERA_NGINX_URL: http://127.0.0.1)."""
    return re.sub(r"/webcam/?$", "", CAMERA_NGINX_URL)


def local_headers(url):
    """1.198.11: the internal token for a request to the Raspberry's own nginx (with the password on, port 80 asks for it on the
    camera too), never for any other address: a camera address chosen by a person may point anywhere."""
    try:
        wanted, mine = urllib.parse.urlsplit(url), urllib.parse.urlsplit(_camera_origin())
        same = [(u.scheme, u.hostname, u.port or (443 if u.scheme == "https" else 80)) for u in (wanted, mine)]
    except ValueError:
        return {}
    return {access.HEADER_INTERNAL: ACCESS.internal_token()} if same[0] == same[1] and mine.hostname in ("127.0.0.1", "localhost", "::1") else {}


def snapshot_url(fresh=False):
    """The address the camera's photo is taken from (Settings -> Camera -> Snapshot in the dashboard, see camera_snapshot.py).
    Read from Moonraker's database at most every 30 seconds; the usual crowsnest address until a dashboard has saved one."""
    now = time.time()
    if fresh or now - _SNAPSHOT["at"] >= 30:
        _SNAPSHOT["at"] = now
        try:
            answer = requests.get(MOONRAKER_URL + "/server/database/item?namespace=klippeye&key=settings", timeout=2).json()
            _SNAPSHOT["value"] = camera_snapshot.chosen((answer.get("result") or {}).get("value") or {})
        except Exception:
            pass
    return camera_snapshot.absolute(_SNAPSHOT["value"], _camera_origin())


def _secure_data_files():
    """Data folder 700 and secrets 600: files copied by hand with loose permissions are fixed (and logged)."""
    fixed = []
    try:
        if os.path.isdir(DATA_DIR) and os.stat(DATA_DIR).st_mode & 0o077:
            os.chmod(DATA_DIR, 0o700)
            fixed.append(DATA_DIR)
    except OSError:
        pass
    names = ["ai.json", "access.json", "internal.token", "notifier.json", "service-account.json"]
    try:
        with open(os.path.join(DATA_DIR, "notifier.json"), encoding="utf-8") as f:
            key = json.load(f).get("service_account_file")
        if isinstance(key, str) and key:
            names.append(key if os.path.isabs(key) else os.path.join(DATA_DIR, key))
    except (OSError, ValueError, AttributeError):
        pass
    for name in names:
        path = name if os.path.isabs(name) else os.path.join(DATA_DIR, name)
        try:
            if os.path.isfile(path) and os.stat(path).st_mode & 0o077:
                os.chmod(path, 0o600)
                fixed.append(path)
        except OSError:
            pass
    if fixed:
        print("[ACCESS] permissions restricted to the service user: " + ", ".join(fixed))
    return fixed


try:
    ACCESS.load()
    ACCESS.internal_token()
    _secure_data_files()
except Exception as _e:  # a data folder that cannot be written must not stop the dashboard
    print("[ACCESS] settings not available: %s" % _e)


def _access_settings():
    try:
        return ACCESS.load()
    except Exception as e:
        print("[ACCESS] cannot read %s: %s" % (ACCESS.path, e))
        # 1.147.0: a failed read says nothing about the password, so nobody gets in (the services on the Raspberry still do)
        # until the file can be read again; the defaults (no password) would open the dashboard
        return dict(access.default_settings(), enabled=True)


def _is_internal():
    given = request.headers.get(access.HEADER_INTERNAL, "")
    if not given:
        return False
    try:
        return hmac.compare_digest(given, ACCESS.internal_token())
    except Exception:
        return False


LOGOUT_GRACE_S = 15
_LOGOUT_GRACE = {}   # sha256 of the cookie of the device that logged the others out -> until when it still counts


def _cookie_role(settings):
    """The role of the session cookie. 1.147.0: the device that asked «log out the others» keeps its old cookie for a few
    seconds, so its requests already on their way (with the old cookie) are not sent to the login page."""
    cookie = request.cookies.get(access.COOKIE_NAME)
    role = access.token_role(settings, cookie)
    if role is None and cookie and _LOGOUT_GRACE.get(hashlib.sha256(cookie.encode()).hexdigest(), 0) > time.time():
        return "admin"
    return role


def _role(settings):
    """Who is asking: "admin" (no password, the services on the Raspberry, the main password), "guest" (1.82) or None."""
    if not settings.get("enabled") or _is_internal():
        return "admin"
    return _cookie_role(settings)


def _asked():
    """(method, path, query, raw query) of the request. Behind nginx's auth_request (scripts/web_front.py) the request is always a GET
    of /api/auth/check; the real method and address are in X-Original-Method and X-Original-URI, which nginx sets itself
    (1.147.0). A client that sends them to port 8085 only gets a 204 that nobody uses."""
    original = request.headers.get("X-Original-URI")
    if request.path == "/api/auth/check" and original:
        parts = urllib.parse.urlsplit(original)
        return request.headers.get("X-Original-Method", "GET").upper(), urllib.parse.unquote(parts.path), dict(urllib.parse.parse_qsl(parts.query)), parts.query
    return request.method, request.path, request.args, request.query_string.decode("utf-8", "replace")


def _logged_in(settings):
    return _role(settings) is not None


def _refuse(status, code, message):
    response = jsonify({"ok": False, "error": code, "message": message})
    response.status_code = status
    response.headers["Cache-Control"] = "no-store"
    if code == "login":
        response.headers["X-KlippEye-Login"] = "1"
    return response


@app.before_request
def _access_guard():
    settings = _access_settings()
    internal = _is_internal()
    method, path, args, raw_query = _asked()
    # 1.201.11: requests folds «.» and «..» away, so /server/..%2Fprinter/x would reach Moonraker (or the camera's nginx) as
    # /printer/x, past every check on the address. No file or page has such a name.
    if any(part in (".", "..") for part in request.path.split("/")):
        return jsonify({"error": {"code": 404, "message": "Not Found"}}), 404
    # 1.198.11: nobody, logged in or not, makes the Pi read a huge body into memory (waitress takes up to 1 GiB)
    if (request.content_length or 0) > MAX_BODY and not any(request.path == p or request.path.startswith(p + "/") for p in UPLOAD_PATHS):
        return _refuse(413, "too_large", bt("The request is too large.", _lang()))
    if settings.get("network_checks", True) and not internal:
        if not access.host_allowed(request.host, settings.get("allowed_hosts")):
            return _refuse(403, "host", bt("KlippEye only answers when called by the Raspberry's IP address or a home-network name. To use the name '{host}', run on the Raspberry:  klippeye access host-add {host}", _lang(), host=access.split_host(request.host)))
        origin = request.headers.get("Origin")
        # 1.203.1: the WebSocket is a GET that commands, and Moonraker is no longer told where it comes from (web_front.py)
        if (method not in ("GET", "HEAD", "OPTIONS") or path == "/websocket") and origin and origin not in _CORS_ORIGINS and not access.origin_matches(origin, request.host):
            return _refuse(403, "origin", bt("Command refused: it comes from a page that is not the KlippEye dashboard ({origin}).", _lang(), origin=origin[:80]))
        if request.headers.get("Sec-Fetch-Site") == "cross-site" and not path.startswith(ACCESS_CROSS_SITE_OK):
            navigation = method == "GET" and request.headers.get("Sec-Fetch-Mode") == "navigate"
            if not navigation:
                return _refuse(403, "origin", bt("Request refused: it comes from another site.", _lang()))
    if not settings.get("enabled") or internal or request.path in ACCESS_PUBLIC:
        return None
    role = _cookie_role(settings)
    if role == "admin":
        return None
    if role == "guest":  # 1.82: look, never command
        return None if access.guest_may(method, path, args, raw_query) else _refuse(403, "guest", bt("Guests can only look: log in with the main password to do this.", _lang()))
    if request.method == "GET" and request.path == "/":
        return redirect("/login", code=303)
    return _refuse(401, "login", bt("Login required: open the dashboard and enter the password.", _lang()))


@app.before_request
def _json_object():
    """1.201.20: every route reads its body as an object: «[1]» or «"x"» is a bad request, not a crash (after the guard)."""
    # these two pass the body on as it comes: read here, the slicer's stream would be empty when it is sent
    if not request.path.startswith("/api/") or request.endpoint in ("slicer_upload_api", "api_wobblescope"):
        return None
    body = request.get_json(silent=True)
    if body is not None and not isinstance(body, dict):
        return jsonify({"error": {"code": 400, "message": "Bad Request"}}), 400


ACCESS_EDIT = threading.Lock()   # 1.198.11: load, change and save of access.json in one step (not ACCESS.lock: every request reads through it)


def _access_edit(route):
    @functools.wraps(route)
    def locked(*args, **kwargs):
        with ACCESS_EDIT:
            return route(*args, **kwargs)
    return locked


def _set_access_cookie(response, settings, role="admin"):
    response.set_cookie(access.COOKIE_NAME, access.make_token(settings, role=role), max_age=access.TOKEN_DAYS * 86400, httponly=True,
                        samesite="Strict", secure=request.is_secure, path="/")
    return response


def _check_password_or_wait(settings, password, allow_guest=False):
    """(ok, error response or None); with `allow_guest` (logging in) ok is the role: "admin" or "guest" (1.82).
    Slows down whoever tries passwords in a row."""
    ip = request.remote_addr or "?"  # the browser's own address also behind the HTTPS entrance or nginx (serve_forever)
    wait = ACCESS_THROTTLE.begin(ip)   # 1.147.0: the try is counted before it is checked
    if wait > 0:
        return False, _refuse(429, "wait", bt("Too many wrong attempts: try again in {seconds} seconds.", _lang(), seconds=wait))
    if access.verify_password(settings, password):
        ACCESS_THROTTLE.ok(ip)
        return ("admin" if allow_guest else True), None
    if allow_guest and access.verify_guest_password(settings, password):
        ACCESS_THROTTLE.ok(ip)
        return "guest", None
    return False, _refuse(401, "password", bt("Wrong password.", _lang()))


LOGIN_PAGE = """<!doctype html><html lang="%(lang)s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><title>%(title)s</title><style>
:root{--bg:#120e1f;--card:#1d1730;--line:#33294f;--ink:#f1edff;--muted:#a99fcc;--acc:#b79cff;--bad:#ff8a80}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:var(--bg);color:var(--ink);
font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;padding:16px}
form{width:100%%;max-width:360px;background:var(--card);border:1px solid var(--line);border-radius:24px;padding:28px 22px}
h1{margin:0 0 4px;font-size:24px}h1 span{color:var(--acc)}p{margin:0 0 20px;color:var(--muted);font-size:14px;line-height:1.45}
label{display:block;font-size:13px;color:var(--muted);margin-bottom:6px}
input{width:100%%;font-size:17px;padding:13px 14px;border-radius:14px;border:1px solid var(--line);background:#0d0a17;color:var(--ink)}
input:focus{outline:2px solid var(--acc);outline-offset:1px}
button{width:100%%;margin-top:16px;font-size:16px;font-weight:600;padding:13px;border:0;border-radius:999px;background:var(--acc);color:#1a1033;cursor:pointer}
.err{color:var(--bad);font-size:14px;margin:12px 0 0;min-height:1em}.hint{margin-top:18px;font-size:12px;color:var(--muted)}
code{background:#0d0a17;padding:1px 5px;border-radius:6px}
/* 1.190: after a wrong password the form shakes once and the field gets the danger outline (no script: the CSP allows none) */
form.bad{animation:shake 250ms ease-out}form.bad input{border-color:var(--bad);box-shadow:0 0 0 3px rgba(255,138,128,.2)}
@keyframes shake{20%%{transform:translateX(-4px)}45%%{transform:translateX(3px)}70%%{transform:translateX(-2px)}}
@media (prefers-reduced-motion:reduce){form.bad{animation:none}}</style></head><body>
<form%(bad)s method="post" action="/login" autocomplete="on"><h1>Klipp<span>Eye</span></h1><p>%(lead)s</p>
<label for="pw">%(label)s</label><input id="pw" name="password" type="password" autocomplete="current-password" autofocus required>
<button type="submit">%(button)s</button><div class="err" role="alert">%(error)s</div>
<div class="hint">%(hint)s</div></form></body></html>"""


def _login_page(error="", status=200):
    lang = _lang()
    page = LOGIN_PAGE % {"lang": lang, "title": bt("KlippEye · Login", lang), "lead": escape(bt("This printer is protected by a password.", lang)),
                         "label": bt("Password", lang), "button": bt("Log in", lang),
                         "hint": bt("Forgot the password? On the Raspberry: <code>klippeye password remove</code>", lang),
                         "error": escape(error), "bad": ' class="bad"' if error else ""}
    response = Response(page, status=status, mimetype="text/html")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"
    response.headers["Vary"] = "Accept-Language"
    return response


@app.route("/login", methods=["GET", "POST"])
def access_page():
    settings = _access_settings()
    if not settings.get("enabled"):
        return redirect("/", code=303)
    if request.method == "GET":
        return redirect("/", code=303) if _logged_in(settings) else _login_page()
    role, error = _check_password_or_wait(settings, request.form.get("password", ""), allow_guest=True)
    if not role:
        return _login_page(error.get_json().get("message", bt("Wrong password.", _lang())), status=error.status_code)
    return _set_access_cookie(redirect("/", code=303), settings, role)


@app.route("/api/auth/status", methods=["GET"])
def access_status():
    settings = _access_settings()
    role = _role(settings)
    response = jsonify({"ok": True, "enabled": bool(settings.get("enabled")), "logged_in": role is not None, "role": role,
                        "guest_enabled": bool(settings.get("enabled") and settings.get("guest_enabled")), "min_length": access.MIN_PASSWORD})
    if role == "admin":   # 1.198.11: the host names and the network checks are not for whoever is not logged in, nor for a guest
        response = jsonify(dict(response.get_json(), network_checks=bool(settings.get("network_checks", True)), allowed_hosts=list(settings.get("allowed_hosts") or [])))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/auth/login", methods=["POST"])
def access_login():
    settings = _access_settings()
    if not settings.get("enabled"):
        return jsonify({"ok": True, "enabled": False})
    body = request.get_json(silent=True) or {}
    role, error = _check_password_or_wait(settings, body.get("password", ""), allow_guest=True)
    if not role:
        return error
    return _set_access_cookie(jsonify({"ok": True, "enabled": True, "role": role}), settings, role)


@app.route("/api/auth/logout", methods=["POST"])
def access_logout():
    response = jsonify({"ok": True})
    response.delete_cookie(access.COOKIE_NAME, path="/")
    return response


@app.route("/api/auth/password", methods=["POST"])
@_access_edit
def access_set_password():
    """Turns the password on or changes it (the current one is needed). The device that changes it stays in, the others are logged out."""
    settings = _access_settings()
    body = request.get_json(silent=True) or {}
    new = body.get("new", "")
    problem = access.check_new_password(new)
    if problem:
        return _refuse(400, "weak", problem)
    if settings.get("enabled"):
        ok, error = _check_password_or_wait(settings, body.get("current", ""))
        if not ok:
            return error
    settings = access.set_password(settings, new)
    ACCESS.save(settings)
    print("[ACCESS] password %s from %s" % ("changed" if body.get("current") else "set", request.remote_addr))
    return _set_access_cookie(jsonify({"ok": True, "enabled": True}), settings)


@app.route("/api/auth/disable", methods=["POST"])
@_access_edit
def access_disable():
    settings = _access_settings()
    if not settings.get("enabled"):
        return jsonify({"ok": True, "enabled": False})
    ok, error = _check_password_or_wait(settings, (request.get_json(silent=True) or {}).get("current", ""))
    if not ok:
        return error
    ACCESS.save(access.clear_password(settings))
    print("[ACCESS] password removed from %s" % request.remote_addr)
    response = jsonify({"ok": True, "enabled": False})
    response.delete_cookie(access.COOKIE_NAME, path="/")
    return response


@app.route("/api/auth/guest", methods=["POST"])
@_access_edit
def access_set_guest():
    """1.82: sets or changes the guest password (look only); the main password is needed. Guests logged in before log in again."""
    settings = _access_settings()
    if not settings.get("enabled"):
        return _refuse(409, "no_password", bt("Login required: open the dashboard and enter the password.", _lang()))
    body = request.get_json(silent=True) or {}
    new = body.get("new", "")
    problem = access.check_new_password(new)
    if problem:
        return _refuse(400, "weak", problem)
    ok, error = _check_password_or_wait(settings, body.get("current", ""))
    if not ok:
        return error
    if access.verify_password(settings, new):
        return _refuse(400, "same", bt("The guest password must be different from the main one.", _lang()))
    ACCESS.save(access.set_guest_password(settings, new))
    print("[ACCESS] guest password set from %s" % request.remote_addr)
    return jsonify({"ok": True, "guest_enabled": True})


@app.route("/api/auth/guest/remove", methods=["POST"])
@_access_edit
def access_remove_guest():
    settings = _access_settings()
    ok, error = _check_password_or_wait(settings, (request.get_json(silent=True) or {}).get("current", ""))
    if not ok:
        return error
    ACCESS.save(access.clear_guest_password(settings))
    print("[ACCESS] guest password removed from %s" % request.remote_addr)
    return jsonify({"ok": True, "guest_enabled": False})


@app.route("/api/auth/check", methods=["GET"])
def access_check():
    """1.133.1: nginx asks here before sending a request on to Moonraker (scripts/web_front.py): _access_guard decides."""
    return "", 204


@app.route("/api/auth/logout_all", methods=["POST"])
@_access_edit
def access_logout_all():
    settings = _access_settings()
    cookie = request.cookies.get(access.COOKIE_NAME)
    if cookie and LOGOUT_GRACE_S > 0 and _cookie_role(settings) == "admin":   # 1.147.0: see _cookie_role
        now = time.time()
        for known in [k for k, until in _LOGOUT_GRACE.items() if until < now]:
            del _LOGOUT_GRACE[known]
        _LOGOUT_GRACE[hashlib.sha256(cookie.encode()).hexdigest()] = now + LOGOUT_GRACE_S
    settings["generation"] = int(settings.get("generation") or 1) + 1
    ACCESS.save(settings)
    response = jsonify({"ok": True})
    return _set_access_cookie(response, settings) if settings.get("enabled") else response
# === end ACCESS ========================================================================================================


import monitor_config  # noqa: E402  (the monitor's settings: CONFIG_SPEC and MonitorConfig)


backend_config = monitor_config.MonitorConfig(MONITOR_CONFIG_PATH)


_GIT_INFO = {"at": 0.0, "value": None}


def _git_info():
    """Commit and branch of the repository (best effort, remembered for a minute). None when it is not a git repository."""
    now = time.time()
    if _GIT_INFO["at"] and now - _GIT_INFO["at"] < 60:
        return _GIT_INFO["value"]

    def git(*args):
        return subprocess.run(["git", "-C", REPO_DIR, *args], capture_output=True, text=True, timeout=3, check=False).stdout.strip()
    try:
        commit = git("rev-parse", "--short", "HEAD")
        value = {"commit": commit, "branch": git("rev-parse", "--abbrev-ref", "HEAD")} if commit else None
    except (OSError, subprocess.SubprocessError):
        value = None
    _GIT_INFO["at"], _GIT_INFO["value"] = now, value
    return value
# === end BASE ==========================================================================================================

# The pictures sent to the AI: at most 1080 pixels on the longer side, JPEG quality 85 (enough detail of the bed, a small upload).
AI_IMAGE_SIDE = 1080
AI_IMAGE_QUALITY = 85

FRONTEND_PATH = os.path.join(REPO_DIR, "frontend", "klippeye_frontend.html")


def find_frontend():
    """The dashboard's page, or None when the file is missing."""
    return FRONTEND_PATH if os.path.exists(FRONTEND_PATH) else None


# === SELF-REPAIR: after a power loss a program file can be left empty or half written ============================
# scripts/repair.sh compares the files with the "good" copy git keeps on the Raspberry (no internet) and restores only the damaged
# ones. It runs before the backend (ExecStartPre line of the service), when the backend starts (below) and when the dashboard page
# turns out empty or truncated (index). Off when the file <data dir>/no-repair exists.
REPAIR_SCRIPT = os.path.join(REPO_DIR, "scripts", "repair.sh")
REPAIR_MARK_PATH = os.path.join(DATA_DIR, "repair.json")
REPAIR_MIN_GAP = 5  # minimum seconds between two checks started by a damaged page (the emergency page reloads every 8)
_repair_lock = threading.Lock()
_repair_state = {"last": 0.0}


def frontend_ok(path):
    """The dashboard is one HTML file: if it is tiny or does not end with </html> it is empty or truncated (power lost while writing)."""
    try:
        size = os.path.getsize(path)
        if size < 64:
            return False
        with open(path, "rb") as fh:
            fh.seek(max(0, size - 512))
            tail = fh.read()
        return b"</html>" in tail.lower()
    except OSError:
        return False


def log_tail(path, max_lines, block=65536, max_bytes=16 * 1024 * 1024):
    """The last `max_lines` lines of a text file, read from its end (1.100.1 review): klippy.log can be hundreds of MB on a
    printer that runs for weeks, and reading it whole to keep a few thousand lines filled the Raspberry's memory."""
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        end = fh.tell()
        data = b""
        while end > 0 and data.count(b"\n") <= max_lines and len(data) < max_bytes:
            start = max(0, end - block)
            fh.seek(start)
            data = fh.read(end - start) + data
            end = start
    lines = data.decode("utf-8", errors="ignore").splitlines(keepends=True)
    if end > 0 and lines:  # the first line read is cut in the middle: not shown
        lines = lines[1:]
    return lines[-max_lines:] if max_lines else lines


def run_repair(force=False):
    """Runs scripts/repair.sh. True if it ran (not when skipped by the rate limit or because the script is missing)."""
    if not os.path.isfile(REPAIR_SCRIPT):
        return False
    with _repair_lock:
        if not force and time.time() - _repair_state["last"] < REPAIR_MIN_GAP:
            return False
        _repair_state["last"] = time.time()
        try:
            subprocess.run(["bash", REPAIR_SCRIPT, "--quiet"], cwd=REPO_DIR, timeout=90,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env=dict(os.environ, KLIPPEYE_DATA=DATA_DIR))
            return True
        except Exception as e:
            print(f"[REPAIR] check failed: {e}")
            return False


def read_repair_mark():
    """The last restore: {"time", "restored": [...], "failed": [...]} or None."""
    try:
        with open(REPAIR_MARK_PATH, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _repair_at_startup():
    time.sleep(2)  # first the backend starts listening
    if run_repair(force=True):
        mark = read_repair_mark()
        if mark and time.time() - mark.get("time", 0) < 600:
            print(f"[REPAIR] {time.strftime('%H:%M:%S')} restored: {mark.get('restored')} - failed: {mark.get('failed')}")


EMERGENCY_PAGE = """<!doctype html><html lang="%(lang)s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="8"><title>KlippEye</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#120d22;color:#e8e1ff;font:16px/1.5 system-ui,sans-serif;text-align:center;padding:24px;box-sizing:border-box}
h1{font-size:20px;margin:0 0 8px}p{margin:6px 0;color:#b9afd6;max-width:420px}</style></head><body><div>
<h1>%(title)s</h1>
<p>%(lead)s</p>
<p>%(hint)s</p></div></body></html>"""


def emergency_page():
    lang = _lang()
    return EMERGENCY_PAGE % {
        "lang": lang,
        "title": bt("KlippEye is putting its files back in order", lang),
        "lead": bt("After a sudden power loss the dashboard page is damaged. It is being restored by itself: this page reloads every few seconds.", lang),
        "hint": bt("If nothing changes, on the Raspberry run  klippeye repair  and then  klippeye restart .", lang) if SERVICE_NAME == "klippeye"
        else bt("If nothing changes, on the Raspberry run  klippeye repair  and then  klippeye --instance {name} restart .", lang, name=SERVICE_NAME[len("klippeye-"):]),
    }

# 1.92: one live connection to Moonraker (backend/moonraker_live.py): the printer's state the dashboards ask for is kept
# up to date by Moonraker's own notifications and answered from that copy, without asking Moonraker each time.
import moonraker_live  # noqa: E402

_LIVE = {"live": None}


def live_status():
    """The live copy (created on first use, with the Moonraker address of now), or None when switched off."""
    if os.environ.get("KLIPPEYE_LIVE", "1") == "0":
        return None
    if _LIVE["live"] is None:
        _LIVE["live"] = moonraker_live.MoonrakerLive(MOONRAKER_URL)
    return _LIVE["live"]


def live_query(objects):
    """{name: fields or None} → the status from the live copy, or None (then the objects are added to it for next time)."""
    live = live_status()
    if live is None:
        return None
    answer = live.query(objects)
    if answer is None:
        live.want(objects.keys())
    return answer


def moonraker_status(query, timeout=3):
    """The `status` of /printer/objects/query?<query> ("print_stats&extruder=temperature,target"): from the live copy
    when it has it, else from Moonraker (raising like requests does)."""
    objects = {}
    for part in query.split("&"):
        name, _, fields = part.partition("=")
        if name:
            objects[urllib.parse.unquote(name)] = [field for field in fields.split(",") if field] or None
    answer = live_query(objects)
    if answer is not None:
        return answer
    r = requests.get(f"{MOONRAKER_URL}/printer/objects/query?{query}", timeout=timeout)
    r.raise_for_status()
    return r.json().get("result", {}).get("status", {})


_FILE_META = {"last": (None, {}, 0)}  # ((name, size), metadata, when) of the last file asked about


def print_metadata(filename, file_size):
    """1.201.5: Moonraker's metadata of the file being printed ({} when there is none), read once per file: by name and
    size, since a file sliced again has other bytes. «No metadata» is asked again after 60 s (Moonraker may still be
    reading a big file), no answer at the next call. Never raises."""
    if not filename:
        return {}
    key, metadata, when = _FILE_META["last"]
    if key == (filename, file_size) and (metadata or time.monotonic() - when < 60):
        return metadata
    try:
        r = requests.get(f"{MOONRAKER_URL}/server/files/metadata?filename={urllib.parse.quote(filename, safe='')}", timeout=2)
        if r.status_code != 404:
            r.raise_for_status()
        metadata = {} if r.status_code == 404 else r.json().get("result") or {}
    except Exception:  # noqa: BLE001 - a help only: without it Klipper's own progress is used
        return {}
    _FILE_META["last"] = ((filename, file_size), metadata, time.monotonic())
    return metadata


def with_metadata(status):
    """Klipper's status with "metadata": the printed file's, for print_fraction (MQTT, the other printers' cards)."""
    name = (status.get("print_stats") or {}).get("filename")
    return dict(status, metadata=print_metadata(name, (status.get("virtual_sdcard") or {}).get("file_size")))


# The operations Moonraker answers only when the work is done (updates, service restarts): 10 seconds are not enough.
LONG_MOONRAKER_PATHS = ("machine/update/", "machine/services/", "server/files/upload", "api/files")  # 1.133.1: big uploads
# 1.155.1: Pause, Resume and Cancel are answered only when Klipper has run the macro (parking moves, heaters off, and a Resume
# that heats up again), which takes longer than 10 s. The dashboard sends them as G-code scripts, other programs and the
# notifier through /printer/print/*. Five minutes covers a slow reheat; the wait ends with a clear 502 and Klipper goes on anyway.
PRINT_ACTION_PATHS = ("printer/print/pause", "printer/print/resume", "printer/print/cancel")
PRINT_ACTION_SCRIPTS = ("PAUSE", "RESUME", "CANCEL_PRINT")
PRINT_ACTION_WAIT = (5, 300)
SMALL_SCRIPT = 65536  # a G-code script up to this size is read whole to see what it is; every other body goes on as a stream
# Headers that describe one connection, not the content: never copied from one side of a proxy to the other (RFC 9110).
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade"}
PROXY_REQUEST_SKIP = HOP_BY_HOP | {"host", "content-length", "x-api-key", "cookie", access.HEADER_INTERNAL.lower(),
                                     "x-forwarded-for", "x-real-ip", "x-forwarded-proto",   # 1.201.11: Moonraker would check that address against its trusted_clients
                                     "origin", "sec-fetch-site"}   # 1.203.1: judged by _access_guard; Moonraker refuses (403) a page that is not at its own address


def relay(upstream):
    """The answer of `upstream` (a requests response opened with stream=True) as ours, sent on as it arrives. requests
    has already undone any compression, so the headers that described it (and the length that went with it) are left
    out; the upstream connection is closed when ours ends, also when the browser goes away half way."""
    encoded = "content-encoding" in {name.lower() for name in upstream.headers}
    skip = HOP_BY_HOP | ({"content-encoding", "content-length"} if encoded else set())
    headers = [(name, value) for name, value in upstream.headers.items() if name.lower() not in skip]
    response = Response(upstream.iter_content(chunk_size=8192), status=upstream.status_code, headers=headers)
    response.call_on_close(upstream.close)
    return response


class SizedBody:
    """A request body read as it goes, with its length known: requests then sends Content-Length and no chunked
    encoding (a file-like object without a length got both, and Moonraker waited for a body that never ended)."""

    def __init__(self, stream, length):
        self.stream, self.length = stream, length

    def __len__(self):
        return self.length

    def read(self, size=-1):
        return self.stream.read(size)


def moonraker_wait(path, body):
    """How long the proxy waits for Moonraker's answer: long for updates, uploads and the print actions, 10 s for the rest."""
    if path.startswith(LONG_MOONRAKER_PATHS):
        return (5, 600)
    script = ""
    if path == "printer/gcode/script" and isinstance(body, bytes):
        try:
            script = str(json.loads(body).get("script", ""))
        except (ValueError, AttributeError):
            script = ""
    if path in PRINT_ACTION_PATHS or script.strip().upper() in PRINT_ACTION_SCRIPTS:
        return PRINT_ACTION_WAIT
    return 10


def moonraker_error(data):
    """Klipper's words of a refused request (Moonraker's answer, parsed): in the traceback, after the last «ServerError: ».
    1.204.1: since December 2026 the message is only the status' own name («Bad Request»), and already with Tornado 6.5.3
    one with a line break was «Unknown» (1.201.2)."""
    error = data.get("error") if isinstance(data, dict) else None
    if not isinstance(error, dict):
        return str(error or "")
    message = str(error.get("message") or "")
    trace = str(error.get("traceback") or "")
    if "ServerError: " in trace:
        return trace.rsplit("ServerError: ", 1)[1].split("\n\n", 1)[0].strip()
    return message


def proxy_moonraker(path):
    """The request, as it is, to Moonraker. Our own session cookie and internal token are not passed on."""
    url = "%s/%s" % (MOONRAKER_URL, urllib.parse.quote(path, safe="/"))   # 1.147.0: a # or ? in a file name is part of the name
    if request.query_string:
        url += "?" + request.query_string.decode()
    headers = {name: value for name, value in request.headers if name.lower() not in PROXY_REQUEST_SKIP}
    script = path == "printer/gcode/script" and (request.content_length or 0) <= SMALL_SCRIPT
    if request.method in ("GET", "HEAD"):  # 1.198.22: a GET carries no body to Moonraker (it could merge it into the query a guest may not ask)
        body = b""
    elif request.content_length and not script:  # 1.133.1: a G-code of hundreds of MB goes on as it is read, never whole in memory
        body = SizedBody(request.stream, request.content_length)
    else:
        body = request.get_data()  # no body, or one without a length (chunked): small
    wait = moonraker_wait(path, body)
    try:
        upstream = requests.request(request.method, url, data=body, headers=headers, timeout=wait, stream=True)
        if upstream.status_code >= 400 and "json" in upstream.headers.get("content-type", ""):
            try:
                data = upstream.json()
                data["error"]["message"] = moonraker_error(data)
                return jsonify(data), upstream.status_code
            except (ValueError, KeyError, TypeError):  # not an error of Moonraker's shape: on as it came
                return Response(upstream.content, status=upstream.status_code, content_type=upstream.headers.get("content-type"))
        return relay(upstream)
    except requests.ReadTimeout:  # 1.201.8: a connect timeout never sent it, so it is «not reachable». 1.155.1: plain words, never the library's "HTTPConnectionPool(...): Read timed out"; the dashboard looks for "in time"
        return jsonify({"error": "Moonraker did not answer in time"}), 502
    except requests.RequestException:
        return jsonify({"error": "Moonraker is not reachable"}), 502


_PAGE_CACHE = {"key": None}


def serve_frontend(path):
    """The dashboard page, gzip-compressed when the browser accepts it (about a quarter of the size: it opens faster on a
    slow network or a phone). Compressed once per file version, with an ETag so an unchanged page is not sent again."""
    st = os.stat(path)
    key = (path, st.st_mtime_ns, st.st_size)
    if _PAGE_CACHE["key"] != key:
        with open(path, "rb") as fh:
            raw = fh.read()
        _PAGE_CACHE.update(key=key, raw=raw, gz=gzip.compress(raw, 6), etag='"%s"' % hashlib.sha256(raw).hexdigest()[:20])
    headers = {"ETag": _PAGE_CACHE["etag"], "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
    if _PAGE_CACHE["etag"] in [tag.strip() for tag in request.headers.get("If-None-Match", "").split(",")]:
        return Response(status=304, headers=headers)
    if "gzip" in request.headers.get("Accept-Encoding", "").lower():
        headers["Content-Encoding"] = "gzip"
        return Response(_PAGE_CACHE["gz"], mimetype="text/html", headers=headers)
    return Response(_PAGE_CACHE["raw"], mimetype="text/html", headers=headers)


@app.route("/")
def index():
    f = find_frontend()
    if f and not frontend_ok(f):
        ran = run_repair()    # empty or truncated page (power cut): put it back now, before serving it
        f = find_frontend()
        print(f"[REPAIR] {time.strftime('%H:%M:%S')} the page {os.path.basename(str(f))} is damaged: check {'done' if ran else 'skipped (another one just ran)'}")
        if not f or not frontend_ok(f):
            return Response(emergency_page(), status=503, mimetype="text/html", headers={"Retry-After": "8", "Cache-Control": "no-store"})
    if f:
        return serve_frontend(f)
    run_repair()              # missing file: the same
    f = find_frontend()
    if f and frontend_ok(f):
        return serve_frontend(f)
    return "frontend/klippeye_frontend.html not found in " + REPO_DIR, 404

_MANIFEST_NAME = {"at": 0, "name": ""}


@app.route("/manifest.webmanifest")
def web_manifest():
    """1.168.0: lets a phone add the dashboard to its home screen as an app. Every address is relative, so it works on port 8085,
    on port 80 and behind any name. No service worker: the dashboard needs the Raspberry anyway."""
    access_settings = _access_settings()
    name = ""
    if not access_settings.get("enabled") or _cookie_role(access_settings):  # the login page shows no printer name: nor does this for a stranger
        if time.time() - _MANIFEST_NAME["at"] > 60:  # a burst of requests or a slow Moonraker must not hold the server's threads
            try:
                settings = (requests.get(MOONRAKER_URL + "/server/database/item?namespace=klippeye&key=settings", timeout=2).json().get("result") or {}).get("value") or {}
                _MANIFEST_NAME["name"] = str((settings.get("printer") or {}).get("name") or "").strip()
            except Exception:  # a help only: Moonraker may be off
                _MANIFEST_NAME["name"] = ""
            _MANIFEST_NAME["at"] = time.time()
        name = _MANIFEST_NAME["name"]
    name = name[:45] or "KlippEye"
    icons = [{"src": "icons/" + n, "sizes": n.split("-")[-1].split(".")[0] + "x" + n.split("-")[-1].split(".")[0], "type": "image/png"} for n in WEB_ICONS]
    icons[2]["purpose"] = "maskable"
    # #040507 is --oui-bg of the dark tokens (css/00-tokens.css)
    body = {"name": name, "short_name": name[:12], "start_url": "./", "scope": "./", "display": "standalone", "background_color": "#040507", "theme_color": "#040507", "icons": icons}
    return Response(json.dumps(body), mimetype="application/manifest+json", headers={"Cache-Control": "no-cache"})


@app.route("/icons/<name>")
def web_icon(name):
    if name not in WEB_ICONS:
        return jsonify({"ok": False, "error": "icon not found"}), 404
    return send_from_directory(os.path.join(REPO_DIR, "frontend", "icons"), name, mimetype="image/png", max_age=86400)


# 1.185.0: objects the dashboard may ask for with ?with= (the cards that follow the 1 s read), and the fields it needs
PRINTER_EXTRAS = {"phase_correction": ["enabled", "saved", "broken", "progress", "last_run", "profile_problems"], "idle_timeout": ["state"],
                  "manual_probe": ["is_active"], "bed_screws": ["is_active"]}  # 1.198.15: the paper test and the screws round wait for an answer
# 1.198.15: the chart's heaters and sensors ride on the same read. Rule written twice: TEMP_OBJECT in frontend/src/app/43a-temperatures.js
PRINTER_TEMP_OBJECT = re.compile(r"^(extruder\d*|heater_bed|heater_generic .+|temperature_sensor .+|temperature_fan .+)$")
PRINTER_DRIVER_OBJECT = re.compile(r"^tmc\d{4} .+$")  # 1.204.0: the motor drivers card: the current and, on a TMC2240, the temperature


def printer_extras(arg):
    """{object: fields} of the ?with= list: the known extras, the temperature objects and the drivers (at most 40 names)."""
    fields = {}
    for name in arg.split(",")[:40]:
        if name in PRINTER_EXTRAS:
            fields[name] = PRINTER_EXTRAS[name]
        elif PRINTER_TEMP_OBJECT.match(name):
            fields[name] = ["temperature", "target", "power"]
        elif PRINTER_DRIVER_OBJECT.match(name):
            fields[name] = ["run_current", "temperature"]
    return fields


@app.route("/api/printer")
@app.route("/api/status")
def api_printer():
    if request.path == "/api/printer" and slicer_client():  # 1.94: the slicers' /api/printer, from Moonraker
        return proxy_moonraker("api/printer")
    try:
        objects = {name: None for name in ("heater_bed", "extruder", "print_stats", "heater_fan", "toolhead", "gcode_move", "virtual_sdcard", "display_status", "webhooks")}
        extras = printer_extras(request.args.get("with", ""))
        objects.update(extras)
        status = live_query(objects)
        if status is not None:  # 1.92: from the live copy (webhooks.state is what /printer/info says)
            state = (status.pop("webhooks", {}) or {}).get("state", "ready")
        else:
            url = f"{MOONRAKER_URL}/printer/objects/query?heater_bed&extruder&print_stats&heater_fan&toolhead&gcode_move&virtual_sdcard&display_status&extruder&heater_bed" + "".join("&%s=%s" % (urllib.parse.quote(name), ",".join(fields)) for name, fields in extras.items())
            r = requests.get(url, timeout=3)
            data = r.json()
            status = data.get("result", {}).get("status", {})
            info = requests.get(f"{MOONRAKER_URL}/printer/info", timeout=2).json().get("result", {})
            state = info.get("state", "ready")
        return jsonify({
            "state": state,
            "heater_bed": status.get("heater_bed", {}),
            "extruder": status.get("extruder", {}),
            "print_stats": status.get("print_stats", {}),
            "toolhead": status.get("toolhead", {}),
            "virtual_sdcard": status.get("virtual_sdcard", {}),
            "display_status": status.get("display_status", {}),
            "raw": status
        })
    except Exception as e:
        return jsonify({"error": str(e), "state": "error"}), 500

def _refusal(answer):
    """What to say of a refused request (a requests response): Klipper's words, else the status."""
    try:
        message = moonraker_error(answer.json())
    except ValueError:
        message = ""
    return message or "HTTP %s" % answer.status_code


@app.route("/api/gcode", methods=["POST"])
def api_gcode():
    """{script: "G28"} to Moonraker's POST /printer/gcode/script."""
    body = request.get_json(force=True, silent=True)
    body = body if isinstance(body, dict) else {}
    script = body.get("script")
    if not isinstance(script, str) or not script.strip():
        return jsonify({"error": "no script"}), 400
    try:   # 1.201.22: waited for as the proxy waits (a G28 takes more than 5 s), with its words when the wait runs out
        wait = moonraker_wait("printer/gcode/script", json.dumps({"script": script}).encode())
        answer = requests.post(MOONRAKER_URL + "/printer/gcode/script", json={"script": script}, timeout=wait)
    except requests.ReadTimeout:
        return jsonify({"error": "Moonraker did not answer in time"}), 502
    except requests.RequestException:
        return jsonify({"error": "Moonraker is not reachable"}), 502
    try:
        result = answer.json().get("result", "ok")
    except (ValueError, AttributeError):
        result = answer.text
    if answer.status_code >= 400:  # 1.201.2: a refusal is a refusal, with Klipper's words
        return jsonify({"error": _refusal(answer)}), answer.status_code
    return jsonify({"result": result, "moonraker_status": answer.status_code, "sent": script})


# 1.94: slicers that upload with the network printer protocol (OrcaSlicer, PrusaSlicer...) reach Moonraker's compatible
# API (its "octoprint_compat" component) through here too: its own paths go to Moonraker; /api/version and /api/printer,
# which KlippEye has as well, go there when the question comes from such a program (it sends X-Api-Key, or says so in its
# User-Agent).
_SLICER_AGENT = re.compile(r"slicer|octoprint|cura", re.IGNORECASE)


def slicer_client():
    return "X-Api-Key" in request.headers or bool(_SLICER_AGENT.search(request.headers.get("User-Agent", "")))


@app.route("/api/files", methods=["GET", "POST"])
@app.route("/api/files/<path:path>", methods=["GET", "POST", "DELETE"])
@app.route("/api/job", methods=["GET", "POST"])
@app.route("/api/connection", methods=["GET", "POST"])
@app.route("/api/settings", methods=["GET"])
@app.route("/api/login", methods=["POST"])
@app.route("/api/printerprofiles", methods=["GET"])
@app.route("/api/server", methods=["GET"])
@app.route("/api/printer/command", methods=["POST"])
def slicer_upload_api(path=""):
    return proxy_moonraker(request.path.lstrip("/"))


# 1.201.11: Moonraker runs Klipper's endpoints with a GET too, and over plain http a browser does not say which page a GET
# comes from (an image with /printer/emergency_stop in it). Only these read; every command is a POST.
PRINTER_READS = ("printer/info", "printer/objects/list", "printer/objects/query", "printer/gcode/help", "printer/query_endstops/status")


# Moonraker's own API, through KlippEye (one address for the dashboard, also from outside the home network).
@app.route("/printer/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/server/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/machine/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/printer", methods=["GET", "POST"])
@app.route("/server", methods=["GET", "POST"])
def moonraker_proxy(path=""):
    full = request.path.lstrip("/")
    if request.method in ("GET", "HEAD") and full.startswith("printer/") and full not in PRINTER_READS:
        return jsonify({"error": {"code": 405, "message": "Method Not Allowed"}}), 405
    if request.method == "GET" and full == "printer/objects/query" and request.args:
        answer = live_query(moonraker_live.parse_query(request.args))
        if answer is not None:  # 1.92: answered from the live copy, Moonraker not asked
            return jsonify({"result": {"eventtime": _LIVE["live"].eventtime, "status": answer}})
    return proxy_moonraker(full)


# The camera, through KlippEye too: /webcam/, /webcam and /webcam/<path> (the stream is sent on as it arrives).
# 1.134.1: also /webcam2, /webcam3… (the printer's other cameras), and POST: a camera's WebRTC page, shown from the
# dashboard's own address, starts its stream with POST requests to the same address.
CAMERA_HOP = "X-KlippEye-Hop"
CAMERA_STREAMS = threading.BoundedSemaphore(4)   # 1.198.11: each answer sent on as it arrives holds one of waitress's 12 threads; the rest wait for a place


@app.route("/webcam/", methods=["GET", "POST"])
@app.route("/webcam", methods=["GET", "POST"])
@app.route("/webcam/<path:path>", methods=["GET", "POST"])
@app.route("/webcam<int:number>/", methods=["GET", "POST"])
@app.route("/webcam<int:number>/<path:path>", methods=["GET", "POST"])
def webcam_proxy(path="", number=None):
    # 1.147.0: on port 80 an address nginx has no camera for comes back to KlippEye: the mark says it came from here
    if request.headers.get(CAMERA_HOP):
        return jsonify({"error": "no camera at this address"}), 502
    # 1.201.11: quoted as for Moonraker: requests would turn a «%2e%2e» left in the path into «..» and fold it away
    url = "%s%s/%s" % (CAMERA_NGINX_URL, "" if number is None else number, urllib.parse.quote(path, safe="/"))
    if request.query_string:
        url += "?" + request.query_string.decode()
    if not CAMERA_STREAMS.acquire(blocking=False):
        return jsonify({"error": bt("Too many camera views are open: close one and try again.", _lang())}), 503
    held = [True]

    def release():   # once, whoever comes first: the end of the answer, the browser leaving, an error
        try:
            held.pop()
        except IndexError:
            return
        CAMERA_STREAMS.release()
    try:
        headers = dict(local_headers(url), **{CAMERA_HOP: "1"})
        if request.method == "POST":
            upstream = requests.post(url, data=request.get_data(), headers=dict(headers, **{"Content-Type": request.content_type or "application/json"}), timeout=15, stream=True, allow_redirects=False)
        else:
            upstream = requests.get(url, headers=headers, timeout=15, stream=True, allow_redirects=False)
        response = relay(upstream)
    except requests.RequestException as error:
        release()
        return jsonify({"error": str(error)}), 502
    except Exception:
        release()
        raise

    def stream(chunks):
        try:
            yield from chunks
        finally:
            release()
    response.response = stream(response.response)
    response.call_on_close(release)
    return response


# === MACROS: the printer's macros with their parameters (backend/macro_catalog.py) =====================================
# Where the macro files, Shake&Tune and the logs are: asked to Moonraker (its file roots), never a fixed user folder
# (printer_paths.py: any user, several printers, the old ~/klipper_config layout).
import macro_catalog  # noqa: E402
import printer_paths  # noqa: E402


def _config_dir():
    return printer_paths.config_dir(MOONRAKER_URL, requests, DATA_DIR)


def _logs_dir():
    return printer_paths.logs_dir(MOONRAKER_URL, requests, DATA_DIR)


@app.route("/api/macros/list", methods=["GET"])
def api_macros_list():
    try:
        macros = macro_catalog.catalog(MOONRAKER_URL, requests, _config_dir(), printer_paths.shaketune_dirs(MOONRAKER_URL, requests, DATA_DIR))
    except OSError as error:
        return jsonify({"ok": False, "error": str(error)}), 500
    return jsonify({"ok": True, "count": len(macros), "macros": macros})


# === INPUT SHAPER GRAPHS (1.80) ===
# The files Klipper's SHAPER_CALIBRATE leaves in /tmp, read for the graphs (backend/shaper_data.py).
import shaper_data  # noqa: E402


def _console_records():
    """Klipper's console as Moonraker keeps it: {message, time, type}."""
    answer = requests.get(MOONRAKER_URL + "/server/gcode_store?count=5000", timeout=3).json()
    return answer.get("result", {}).get("gcode_store", [])


def _shaper_console_lines():
    """1.89: what SHAPER_CALIBRATE said in the console: its figures and its choice."""
    return [entry.get("message", "") for entry in _console_records()]


def _shaper_log_lines():
    """1.89: the same lines in klippy.log (its last 4 MB), when Moonraker restarted since the measurement."""
    path = os.path.join(_logs_dir(), "klippy.log")
    with open(path, "rb") as handle:
        handle.seek(max(0, os.path.getsize(path) - 4 * 1024 * 1024))
        return handle.read().decode("utf-8", "ignore").splitlines()


@app.route("/api/shaper/files", methods=["GET"])
def api_shaper_files():
    return jsonify({"files": shaper_data.list_files()})


# === SHAKE&TUNE RESULTS (1.181.0) ===
import tune_results  # noqa: E402


def _shaketune_folder():
    """1.181.0: Shake&Tune's results folder: [shaketune] result_folder when printer.cfg sets one, else ShakeTune_results in config."""
    config = _config_dir()
    try:
        settings = requests.get(MOONRAKER_URL + "/printer/objects/query?configfile=settings", timeout=3).json()["result"]["status"]["configfile"]["settings"]
        custom = (settings.get("shaketune") or {}).get("result_folder")
    except Exception:  # noqa: BLE001 - a help only
        custom = None
    return os.path.expanduser(str(custom)) if custom else os.path.join(config, "ShakeTune_results")


@app.route("/api/tune/results", methods=["GET"])
def api_tune_results():
    """1.181.0: Shake&Tune's results (read from the console and klippy.log, kept in tune_results.json) and its graphs' names.
    1.205.0: ?kind=probe is the probe's precision tests instead, from the console only (the log has no times)."""
    kind = request.args.get("kind")
    if kind == "probe":
        try:
            found = tune_results.parse_probe(_console_records())
        except Exception:  # noqa: BLE001 - a help only
            found = []
        return jsonify({"results": [one for one in tune_results.Store(DATA_DIR).merge(found) if one.get("kind") == kind]})
    found = []
    for source in (_shaper_console_lines, _shaper_log_lines):  # the log only when the console says nothing
        try:
            found = tune_results.parse(source())
        except Exception:  # noqa: BLE001 - a help only
            found = []
        if found:
            break
    results = tune_results.Store(DATA_DIR).merge(found)
    folder = _shaketune_folder()
    inside = os.path.relpath(folder, _config_dir())  # the dashboard shows a graph through Moonraker's config root
    return jsonify({"results": [one for one in results if not kind or one.get("kind") == kind], "pngs": tune_results.pictures(folder),
                    "folder": None if inside.startswith("..") else inside.replace(os.sep, "/")})


# === TMC AUTOTUNE (1.204.0) ===
import motor_database  # noqa: E402


@app.route("/api/tune/motors", methods=["GET"])
def api_tune_motors():
    """1.204.0: whether TMC Autotune is in Klipper's folder, and the motors of its database."""
    try:
        database = motor_database.find(requests.get(MOONRAKER_URL + "/printer/info", timeout=3).json()["result"].get("klipper_path"))
        if database:
            return jsonify({"installed": True, "motors": motor_database.read(database)})
    except Exception as e:  # noqa: BLE001 - a help only
        print("[TUNE] motor database not read: %s" % e)
    return jsonify({"installed": False, "motors": []})


# === WOBBLESCOPE (1.182.0) ===
# Wobblescope's service on port 7140 through a narrow proxy (backend/wobblescope.py); a guest may read, the guard refuses its POST.
import wobblescope  # noqa: E402


def _wobblescope_down(status, payload):
    """The 502 for a service that does not answer (status 0) or refuses KlippEye (401, 403); None when it answered."""
    if status == 0 and (payload or {}).get("timeout") and request.method == "POST" and request.path.rstrip("/").endswith("/tests"):  # slow, not gone: the start may have gone through
        return jsonify({"error": bt(btn("Wobblescope did not answer in time. The test may have started: look at Wobblescope's page before you start another."), _lang()), "maybe_started": True}), 504
    if status == 0:
        return jsonify({"error": bt(btn("Wobblescope is not reachable"), _lang())}), 502
    if status in (401, 403):
        return jsonify({"error": bt(btn("Wobblescope refused the request: Moonraker must trust this Raspberry (trusted_clients)"), _lang())}), 502
    return None


@app.route("/api/wobblescope/<path:path>", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def api_wobblescope(path):
    if not wobblescope.allowed(request.method, path):
        return jsonify({"error": "not found"}), 404
    status, payload = wobblescope.call(request.method, path, request.get_data() if request.method == "POST" else None)
    return _wobblescope_down(status, payload) or ((jsonify({"error": (payload or {}).get("message") or "HTTP %d" % status}), status) if status >= 400 else (jsonify(payload), status))


@app.route("/api/wobblescope_result/<rid>", methods=["GET"])
def api_wobblescope_result(rid):
    """A saved result as the chart reads it: {layout: {axis: [chips]}, data}; axis and chip (index) default to the first."""
    status, payload = wobblescope.call("GET", "results/" + rid) if wobblescope.allowed("GET", "results/" + rid) else (404, {})
    if status != 200:
        return _wobblescope_down(status, payload) or (jsonify({"error": (payload or {}).get("message") or "HTTP %d" % status}), status)
    record = (payload or {}).get("record") or {}
    layout = wobblescope.layout(record)
    try:
        axis = request.args.get("axis") or next(iter(layout), "")
        return jsonify({"layout": layout, "data": wobblescope.to_shaper_data(record, axis, int(request.args.get("chip", 0)))})
    except (ValueError, KeyError, TypeError):
        return jsonify({"error": "no such axis or chip in this result"}), 400


@app.route("/api/shaper/data", methods=["GET"])
def api_shaper_data():
    try:
        args = request.args  # 1.89: the printer's square_corner_velocity, for smoothing and max accel
        return jsonify(shaper_data.read(args.get("name", ""), scv=shaper_data.number_arg(args.get("scv"), 5.0, 0.1, 100.0),
                                        mode="klipper" if args.get("mode") == "klipper" else "measured",
                                        max_smoothing=shaper_data.number_arg(args.get("max_smoothing"), None, 0.05, 1.0),
                                        sources=[_shaper_console_lines, _shaper_log_lines]))
    except shaper_data.ShaperError as error:
        return jsonify({"error": str(error)}), 404 if str(error) == "file not found" else 400
    except OSError as error:
        return jsonify({"error": str(error)}), 500


# === EARLIER VERSIONS OF THE CONFIG FILES (1.81) ===
# The editor hands the text a file had before it writes it over; kept in the data folder (backend/config_versions.py).
import config_versions  # noqa: E402

config_versions_store = config_versions.ConfigVersions(DATA_DIR)


@app.route("/api/config/versions", methods=["GET", "POST"])
def api_config_versions():
    """GET ?path=: {versions: [{id, time, size, lines, reason}]} newest first. POST {path, content, reason}: keeps one."""
    try:
        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            path = config_versions.clean_path(body.get("path"))
            if not os.path.isfile(os.path.join(_config_dir(), path)):  # 1.198.12: only a file the config folder has (no folder for any name)
                raise config_versions.VersionError("path")
            version = config_versions_store.add(path, body.get("content"), body.get("reason") or "save")
            return jsonify({"ok": True, "version": version})
        return jsonify({"ok": True, "versions": config_versions_store.list(request.args.get("path"))})
    except config_versions.VersionError as error:
        return jsonify({"ok": False, "error": str(error)}), 413 if str(error) == "too_large" else 400
    except OSError as error:
        return jsonify({"ok": False, "error": str(error)}), 500


@app.route("/api/config/versions/<version_id>", methods=["GET"])
def api_config_version(version_id):
    """?path=: {content} of that version."""
    try:
        return jsonify({"ok": True, "content": config_versions_store.read(request.args.get("path"), version_id)})
    except config_versions.VersionError as error:
        return jsonify({"ok": False, "error": str(error)}), 404 if str(error) == "not_found" else 400
    except OSError as error:
        return jsonify({"ok": False, "error": str(error)}), 500


# === LOGS: the printer's log files (the System page) ===================================================================
def _log_path(name):
    """The path of the log `name` in the logs folder, or None when it is not a plain file name of that folder (a
    path, a rotated copy such as klippy.log.2024-10-01)."""
    if not name or "/" in name or "\\" in name or ".." in name or ".log." in name:
        return None
    return os.path.join(_logs_dir(), name)


@app.route("/api/logs/list", methods=["GET"])
def api_logs_list():
    """The log files, newest first (the rotated copies are left out)."""
    folder = _logs_dir()
    try:
        names = os.listdir(folder)
    except OSError:
        return jsonify({"error": "logs dir not found: %s" % folder, "files": []}), 404
    files = []
    for name in names:
        path = _log_path(name)
        try:
            if path is None or not os.path.isfile(path):
                continue
            stat = os.stat(path)
        except OSError as error:
            files.append({"name": name, "error": str(error)})
            continue
        files.append({"name": name, "size": stat.st_size, "modified": int(stat.st_mtime)})
    files.sort(key=lambda entry: entry.get("modified", 0), reverse=True)
    return jsonify({"dir": folder, "files": files, "count": len(files)})


@app.route("/api/logs/content", methods=["GET"])
def api_logs_content():
    """?file=klippy.log&lines=2000: the last lines of a log (50 to 10000), read from its end."""
    name = request.args.get("file") or request.args.get("name") or ""
    if not name:
        return jsonify({"error": "file param required"}), 400
    path = _log_path(name)
    if path is None:
        return jsonify({"error": "invalid filename"}), 400
    if not os.path.isfile(path):
        return jsonify({"error": "file not found"}), 404
    try:
        wanted = int(request.args.get("lines", "2000"))
    except ValueError:
        wanted = 2000
    try:
        lines = log_tail(path, max(50, min(wanted, 10000)))
        size = os.path.getsize(path)
    except OSError as error:
        return jsonify({"error": "read error: %s" % error}), 500
    return jsonify({"file": name, "path": path, "lines": len(lines), "size": size, "content": "".join(lines)})


@app.route("/api/logs/download", methods=["GET"])
def api_logs_download():
    name = request.args.get("file") or ""
    path = _log_path(name)
    if path is None:
        return jsonify({"error": "invalid"}), 400
    if not os.path.isfile(path):
        return jsonify({"error": "not found"}), 404
    return send_file(path, as_attachment=True, download_name=name)


# === THE AI SERVICE: its settings, and the logs read by it =============================================================
AI_CONFIG_PATH = os.path.join(DATA_DIR, "ai.json")  # in the data folder, mode 600 (it holds the keys)

import ai_services  # noqa: E402  (1.27: the AI services, their keys and models)


def _read_ai_file():
    try:
        with open(AI_CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


_ai_file_lock = threading.Lock()   # 1.149.0: read, change and write of ai.json is one step (two devices saving keys at once)


AI_SETUP_HINT = btn("No AI service set up: enter a key in Settings → AI monitor → The AI service (or the gear of System logs).")

# What the AI is sent of each log when all of them are analysed together: (lines, characters) of its end. The whole
# text stays within LOGS_PROMPT_CHARS (about 3000 tokens: the free plans of the AI services allow few per minute).
LOG_SHARES = {"klippy": (1200, 4000), "moonraker": (800, 2500), "crowsnest": (500, 1500)}
LOG_SHARE_OTHERS = (300, 1000)
LOGS_PROMPT_CHARS = 12000
LOGS_MAX_FILES = 20
SINGLE_LOG_CHARS = 18000


def _log_kind(name):
    """"klippy" for klippy.log, "moonraker" for moonraker.log...; "" for the others."""
    stem = name.lower().split(".")[0]
    return stem if stem in LOG_SHARES else ""


def get_logs_combined(max_files=LOGS_MAX_FILES, max_chars=LOGS_PROMPT_CHARS):
    """The end of every log of the logs folder in one text for the AI, Klipper's and Moonraker's first (they always go
    in; the others while there is room). -> (text, [file names])"""
    folder = _logs_dir()
    try:
        names = [name for name in os.listdir(folder) if ".log" in name and _log_path(name) and os.path.isfile(os.path.join(folder, name))]
    except OSError:
        return "", []
    order = list(LOG_SHARES)

    def rank(name):
        kind = _log_kind(name)
        try:
            modified = os.path.getmtime(os.path.join(folder, name))
        except OSError:
            modified = 0
        return (order.index(kind) if kind else len(order), -modified)

    combined, used = "", []
    for name in sorted(names, key=rank)[:max_files]:
        kind = _log_kind(name)
        want_lines, want_chars = LOG_SHARES.get(kind, LOG_SHARE_OTHERS)
        path = os.path.join(folder, name)
        try:
            lines = log_tail(path, want_lines)
            chunk = "".join(lines)[-want_chars:]
            entry = "\n\n===== FILE: %s (%d lines taken, %d bytes in total) =====\n%s" % (name, len(lines), os.path.getsize(path), chunk if chunk.strip() else "(empty file)")
        except OSError as error:
            entry = "\n\n===== FILE: %s READ ERROR: %s =====\n" % (name, error)
        if kind not in ("klippy", "moonraker") and len(combined) + len(entry) > max_chars and len(combined) > max_chars * 0.8:
            continue
        combined += entry
        used.append(name)
    if len(combined) > max_chars:  # still too long: the start (the first file's header) and the end are kept
        combined = combined[:800] + "\n...[CUT FOR LENGTH, KEEPING THE LAST LINES]...\n" + combined[-(max_chars - 800):]
    return combined, used


@app.route("/api/ai/config", methods=["GET", "POST"])
def api_ai_config():
    """GET: the AI services with whether their key is saved (never the key) and the service and model of each use.
    POST: see ai_services.apply (a key, the service and model of the logs or of the monitor, the address of "custom")."""
    if request.method == "GET":
        out = ai_services.summary(_read_ai_file())
        if not (out["logs"]["usable"] or out["monitor"]["usable"]):
            out["message"] = bt(AI_SETUP_HINT, _lang())
        return _no_store(jsonify(out))
    body = request.get_json(force=True, silent=True) or {}
    with _ai_file_lock:
        cfg, problem = ai_services.apply(_read_ai_file(), body if isinstance(body, dict) else {})
        if problem:
            return jsonify({"ok": False, "error": bt(AI_CONFIG_ERRORS.get(problem, AI_CONFIG_ERRORS["unknown"]), _lang())}), 400
        try:
            write_json_atomic(AI_CONFIG_PATH, cfg, private=True)   # readable only by the service user: it holds passwords
        except OSError as e:
            return jsonify({"ok": False, "error": bt("cannot save the key in {path}: {error}", _lang(), path=AI_CONFIG_PATH, error=e)}), 500
    monitor.detector.ai_quota = {}   # 1.207.0: a key put right is tried at the next look, not when the rest of a failed service ends
    return jsonify(dict(ai_services.summary(cfg), ok=True, saved_to=[AI_CONFIG_PATH]))


AI_CONFIG_ERRORS = {
    "key_short": btn("API key too short"),
    "unknown": btn("unknown AI service"),
    "bad_base": btn("the address must start with http:// or https://"),
    "bad_model": btn("the model name has characters that are not allowed"),
    "bad_backups": btn("three backup services at most"),
}


@app.route("/api/ai/models", methods=["GET"])
def api_ai_models():
    """?provider=gemini: the models of that service, read from it with the saved key ([{id, vision}], kept 10 minutes)."""
    provider = ai_services.provider_id(request.args.get("provider"))
    try:
        models = ai_services.list_models(_read_ai_file(), provider)
    except ai_services.AiError as error:
        if error.code == "no_key":
            return jsonify({"ok": False, "code": "no_key", "error": bt("no key saved for this service", _lang())}), 400
        return jsonify({"ok": False, "code": error.code, "error": str(error)}), 502
    except (requests.RequestException, ValueError) as error:
        return jsonify({"ok": False, "code": "down", "error": bt("the AI service does not answer: {error}", _lang(), error=str(error)[:200])}), 502
    return _no_store(jsonify({"ok": True, "provider": provider, "models": models}))


# 1.201.15: fixed words the page finds and translates, whatever the language of the rest
LOGS_POINTS = ("Start each point about a problem or a remark with ERROR:, WARNING: or INFO:, in English and in capitals. "
               "In a table, write one of the three words alone in the severity cell. Write everything else in {language}.")

LOGS_PROMPT_ONE = """You are an expert in Klipper and Moonraker.
Analyse ONLY this single log file: {files}

Content (last lines):
{content}

Task for a single file:
1) Kind of log and what it records
2) General state of this service
3) Critical errors in THIS file only
4) For each error: cause + immediate fix
5) If there are no errors, say so clearly

{points}

Answer in {language}, short markdown, about this file only.
"""

LOGS_PROMPT_ALL = """You are an expert in Klipper, Moonraker and Crowsnest.
Analyse these system logs taken from Klipper's logs folder (all the files, not only klippy.log).

Files included: {files}

Content (last lines):
{content}

Task:
1) Find relevant errors, warnings and stack traces (TMC, heater, probe, MCU, move out of range, crowsnest, moonraker, etc.)
2) Explain the likely cause of each error
3) Suggest concrete fixes: G-code commands, files to check (printer.cfg, etc.), wiring, PID, TMC current, etc.
4) Say whether FIRMWARE_RESTART, a Klipper restart or a hardware check is needed
5) Give priorities: what to fix first
6) End with a short "Conclusion" section

{points}

Answer in {language}, technical but clear, with bullet points and commands ready to copy. If you see no critical errors, say so explicitly.
"""


@app.route("/api/logs/analyze", methods=["POST"])
def api_logs_analyze():
    """Asks the AI service chosen for the logs about one log (?file=klippy.log) or about all of them together."""
    language = _lang()
    try:
        target = ai_services.resolve(_read_ai_file(), "logs")   # 1.27: the service and model chosen for the logs
    except ai_services.AiError:
        return jsonify({"error": bt("API key not set", language), "howto": bt(AI_SETUP_HINT, language), "configured": False}), 400

    body = request.get_json(silent=True)
    single = request.args.get("file") or (body.get("file") if isinstance(body, dict) else None)
    if single:
        name = os.path.basename(str(single))
        path = _log_path(name)
        if path is None or not os.path.isfile(path):
            return jsonify({"error": bt("File {name} not found", language, name=name)}), 404
        try:
            lines = log_tail(path, 3500 if _log_kind(name) == "klippy" else 2500)
        except OSError as error:
            return jsonify({"error": bt("Cannot read {name}: {error}", language, name=name, error=error)}), 500
        content = "".join(lines)[-SINGLE_LOG_CHARS:]
        content = "===== FILE: %s (%d lines, single analysis) =====\n%s" % (name, len(lines), content if content.strip() else "(empty file)")
        used_files, template = [name], LOGS_PROMPT_ONE
    else:
        content, used_files = get_logs_combined()
        if not content:
            return jsonify({"error": bt("no log found", language)}), 404
        template = LOGS_PROMPT_ALL
    tongue = LANGUAGE_NAMES.get(language, "English")
    prompt = template.format(files=", ".join(used_files), content=content, language=tongue, points=LOGS_POINTS.format(language=tongue))

    provider, model, endpoint = target["provider"], target["model"], target["endpoint"]
    try:
        answer = ai_services.chat(target, [
            {"role": "system", "content": "You are an expert in Klipper, Moonraker and Crowsnest."},
            {"role": "user", "content": prompt},
        ], temperature=0.3, max_tokens=2000, timeout=60)
    except requests.RequestException as error:
        return jsonify({"error": bt("{name} call failed: {error}", language, name=target["name"], error=error), "used_files": used_files, "endpoint": endpoint}), 500
    if not answer.ok:
        detail = ai_services.error_detail(answer) or answer.text[:800]
        # 1.201.15: the page opens the key's instructions from this, not from the words (Gemini refuses a key with a 400)
        refused = answer.status_code in (401, 403) or (answer.status_code == 400 and "api key" in detail.lower())
        return jsonify({"error": bt("{name} API error {status}: {detail}", language, name=target["name"], status=answer.status_code, detail=detail),
                        "key_refused": refused, "used_files": used_files, "endpoint": endpoint, "model": model}), 500
    try:
        analysis = ai_services.answer_text(answer)
    except ValueError:
        return jsonify({"error": bt("{name}: the answer could not be read", language, name=target["name"]), "used_files": used_files, "endpoint": endpoint, "model": model}), 500
    return jsonify({"ok": True, "provider": provider, "model": model, "endpoint": endpoint, "used_files": used_files,
                    "prompt_chars": len(prompt), "analysis": analysis})


from monitor_core import HAS_CV2  # noqa: E402
from monitor_core import cv2  # noqa: E402
from monitor_core import np  # noqa: E402
monitor = _load_part("monitor")

# The routes of the monitor, the camera and the updates are Blueprints in files of their own; the access guard above is a
# before_request of this app, so it runs for them too.
routes_monitor = _load_part("routes_monitor", monitor=monitor)
app.register_blueprint(routes_monitor.bp)
routes_camera = _load_part("routes_camera", monitor=monitor)
app.register_blueprint(routes_camera.bp)
routes_updates = _load_part("routes_updates", monitor=monitor)
app.register_blueprint(routes_updates.bp)


# === ANDROID APP: the APK GitHub builds (apk/version.json + the APK, in apk/ or in a GitHub release) =========
APK_DIR = os.path.join(REPO_DIR, "apk")
APK_PATH = os.path.join(APK_DIR, "KlippEye.apk")
APK_INFO_PATH = os.path.join(APK_DIR, "version.json")
# 1.197.0: the APK left git; version.json's "asset" is its release address, downloaded once into DATA_DIR/app/.
# Only GitHub addresses are fetched (requests follows GitHub's redirect to its download host); not only this project's,
# because a fork's workflow writes its own releases (android/README.md). version.json comes with the code being run anyway.
APK_ASSET_PREFIX = "https://github.com/"
APK_DOWNLOAD_DIR = os.path.join(DATA_DIR, "app")
APK_DOWNLOAD_MAX_S = 120  # the whole download, however slowly the bytes come
_apk_download_lock = threading.Lock()
_apk_download_failure = {}  # {"asset", "why"}: the last failed download, shown by the dashboard until one succeeds
APK_MIMETYPE = "application/vnd.android.package-archive"
_APK_VERSION_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{1,2})$")
_APK_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
_apk_cache = {"key": None, "value": None}
_apk_lock = threading.Lock()


def _apk_code(version):
    """1.2.3 -> 10203: the same formula as android/app/build.gradle (None when the format is wrong)."""
    match = _APK_VERSION_RE.match(version or "")
    return int(match.group(1)) * 10000 + int(match.group(2)) * 100 + int(match.group(3)) if match else None


def _apk_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_apk_info():
    """
    What the backend offers the phone: {"available": True, "version", "code", "size", "sha256", "built", "url"} or
    {"available": False, "reason": ...} (the reason in English, marked with btn() for the dictionaries). apk/version.json
    is written by GitHub together with the APK; here the two must agree (size and SHA-256 of the real file), so half an
    update or a damaged file never reaches the phone. The check (a few tenths of a second) is redone only when the files change.
    1.197.0: without apk/KlippEye.apk, a version.json with "asset" is offered as it is (+ "asset"): the file is checked
    when it is downloaded (_downloaded_apk). A local APK (older trees, the e2e test) still wins.
    """
    try:
        info_stat = os.stat(APK_INFO_PATH)
    except OSError:
        return {"available": False, "none": True, "reason": btn("no app published")}
    try:
        apk_stat = os.stat(APK_PATH)
    except OSError:
        apk_stat = None
    key = (info_stat.st_mtime_ns, info_stat.st_size, apk_stat and apk_stat.st_mtime_ns, apk_stat and apk_stat.st_size)
    with _apk_lock:
        if _apk_cache["key"] == key:
            return _apk_cache["value"]
        value = _read_apk_info_uncached(apk_stat and apk_stat.st_size)
        _apk_cache["key"], _apk_cache["value"] = key, value
        return value


def _read_apk_info_uncached(apk_size):
    try:
        with open(APK_INFO_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"available": False, "reason": btn("apk/version.json cannot be read")}
    if not isinstance(data, dict):
        return {"available": False, "reason": btn("apk/version.json is not valid")}
    version, sha = data.get("version"), str(data.get("sha256") or "").lower()
    if not isinstance(version, str) or _apk_code(version) is None or not _APK_SHA_RE.match(sha):
        return {"available": False, "reason": btn("apk/version.json is not valid")}
    built = data.get("built")
    offer = {"available": True, "version": version, "code": _apk_code(version), "size": apk_size, "sha256": sha,
             "built": built if isinstance(built, str) and len(built) <= 40 else "", "url": "/app/KlippEye.apk"}
    if apk_size is None:
        asset, size = data.get("asset"), data.get("size")
        if not (isinstance(asset, str) and asset.startswith(APK_ASSET_PREFIX) and isinstance(size, int) and size > 0):
            return {"available": False, "none": True, "reason": btn("no app published")}
        return dict(offer, size=size, asset=asset)
    if data.get("size") != apk_size:
        return {"available": False, "reason": btn("the APK does not match version.json (half an update?)")}
    try:
        actual = _apk_sha256(APK_PATH)
    except OSError:
        return {"available": False, "reason": btn("the APK cannot be read")}
    if actual != sha:
        return {"available": False, "reason": btn("the APK does not match version.json (different fingerprint)")}
    return offer


def _downloaded_apk(info):
    """
    The release's APK kept in APK_DOWNLOAD_DIR: reused while it matches version.json, else downloaded once (a second
    phone asking meanwhile gets BlockingIOError: the route answers 503 at once). -> its path; raises ValueError with the reason (English) when it fails.
    A wrong size or fingerprint keeps nothing.
    """
    path = os.path.join(APK_DOWNLOAD_DIR, "KlippEye-%s.apk" % info["version"])
    if not _apk_download_lock.acquire(timeout=0):   # 1.198.11: a phone does not wait up to 2 minutes holding one of the 12 threads
        raise BlockingIOError
    try:
        try:
            if os.path.getsize(path) == info["size"] and _apk_sha256(path) == info["sha256"]:
                return path
        except OSError:
            pass
        temporary = path + ".part"
        too_long = btn("the download took too long")
        expired, timer, watched = threading.Event(), None, None
        try:
            os.makedirs(APK_DOWNLOAD_DIR, exist_ok=True)
            received = 0
            with requests.get(info["asset"], stream=True, timeout=30) as answer:
                # A trickling server must not hold the lock for ever: at the deadline the socket is shut down, which wakes the
                # read in progress (closing the answer does not). A copy of its descriptor, so a number reused after the
                # answer closed is never touched.
                watched = socket.socket(fileno=os.dup(answer.raw.fileno()))
                timer = threading.Timer(APK_DOWNLOAD_MAX_S, lambda: (expired.set(), watched.shutdown(socket.SHUT_RDWR)))
                timer.daemon = True
                timer.start()
                answer.raise_for_status()
                with open(temporary, "wb") as f:
                    for block in answer.iter_content(1024 * 1024):
                        received += len(block)
                        if expired.is_set():
                            raise ValueError(too_long)
                        if received > info["size"]:
                            break
                        f.write(block)
            if expired.is_set():
                raise ValueError(too_long)
            if received != info["size"]:
                raise ValueError(btn("the file does not have the size version.json says, it was deleted"))
            if _apk_sha256(temporary) != info["sha256"]:
                raise ValueError(btn("the file does not match version.json (different fingerprint), it was deleted"))
            os.chmod(temporary, 0o644)
            os.replace(temporary, path)
        except ValueError:
            raise
        except Exception as error:  # a shut-down socket can fail in many ways (urllib3, http.client, ssl)
            if expired.is_set():
                raise ValueError(too_long) from None
            if isinstance(error, (OSError, requests.RequestException)):
                raise ValueError(str(error)[:200] or type(error).__name__) from None
            raise
        finally:
            if timer:
                timer.cancel()
                timer.join()
            if watched:
                watched.close()
            if os.path.exists(temporary):
                os.remove(temporary)
        for old in glob.glob(os.path.join(APK_DOWNLOAD_DIR, "KlippEye-*.apk")):
            if old != path:
                try:
                    os.remove(old)
                except OSError:  # a leftover old copy is harmless
                    pass
        return path
    finally:
        _apk_download_lock.release()


@app.route("/api/app/version", methods=["GET"])
def api_app_version():
    """The Android app the backend can give the phone (see read_apk_info). Never cached: an update changes it."""
    info = read_apk_info()
    if info.get("reason"):
        info = dict(info, reason=bt(info["reason"], _lang()))
    failure = _apk_download_failure
    if info.get("asset") and failure.get("asset") == info["asset"]:
        info = dict(info, download_error=bt("The app could not be downloaded from GitHub: {why}", _lang(), why=bt(failure.get("why", ""), _lang())))
    response = jsonify(dict(info, ok=True))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/app/KlippEye.apk", methods=["GET"])
def app_apk():
    """The app file. Given only when it matches version.json (size and fingerprint), else 404 with the reason (503 when
    the GitHub release cannot be downloaded)."""
    info = read_apk_info()
    if not info["available"]:
        return jsonify({"ok": False, "error": bt(info["reason"], _lang())}), 404
    path = APK_PATH
    if info.get("asset"):
        try:
            path = _downloaded_apk(info)
            _apk_download_failure.clear()
        except BlockingIOError:   # another phone is downloading it: no failure to show, the app asks again
            return jsonify({"ok": False, "error": bt("The app is being downloaded for another phone: try again in a minute.", _lang())}), 503
        except ValueError as error:
            _apk_download_failure.update(asset=info["asset"], why=str(error))
            why = bt(str(error), _lang())
            return jsonify({"ok": False, "error": bt("The app could not be downloaded from GitHub: {why}", _lang(), why=why)}), 503
    response = send_file(path, mimetype=APK_MIMETYPE, as_attachment=True, download_name="KlippEye-%s.apk" % info["version"], conditional=True, max_age=0)
    response.headers["Cache-Control"] = "no-store"
    return response
# === end ANDROID APP ===================================================================================================


# === PRINTER LOGOS: the repository's logos/ folder ==================================================
# The dashboard can show the VzBot, Voron or RatRig logo in its top bar (Settings -> Printer). The official files go in
# logos/ (voron.svg, ratrig.png...) and arrive with the normal update: the dashboard is not rebuilt.
LOGOS_DIR = os.path.join(REPO_DIR, "logos")
LOGO_BRANDS = ("vzbot", "voron", "ratrig")
LOGO_FILE_RE = re.compile(r"^(vzbot|voron|ratrig)\.(svg|png|webp)$")
LOGO_MIMETYPES = {"svg": "image/svg+xml", "png": "image/png", "webp": "image/webp"}
LOGO_MAX_BYTES = 2 * 1024 * 1024
LOGO_EXT_ORDER = ("svg", "png", "webp")  # with two files of the same brand the first wins


def list_logo_files():
    """The logos there are, one file per brand: ["voron.svg", ...] (other names, folders and files too big are ignored)."""
    try:
        names = os.listdir(LOGOS_DIR)
    except OSError:
        return []
    found = {}
    for name in names:
        match = LOGO_FILE_RE.match(name)
        path = os.path.join(LOGOS_DIR, name)
        if not match or os.path.islink(path) or not os.path.isfile(path):
            continue
        try:
            if not 0 < os.path.getsize(path) <= LOGO_MAX_BYTES:
                continue
        except OSError:
            continue
        brand, ext = match.group(1), match.group(2)
        if brand not in found or LOGO_EXT_ORDER.index(ext) < LOGO_EXT_ORDER.index(found[brand].rsplit(".", 1)[1]):
            found[brand] = name
    return [found[brand] for brand in LOGO_BRANDS if brand in found]


@app.route("/api/logos", methods=["GET"])
def api_logos():
    response = jsonify({"ok": True, "files": list_logo_files()})
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/logos/<name>", methods=["GET"])
def logo_file(name):
    """A logo of the logos/ folder (only the expected names: vzbot|voron|ratrig . svg|png|webp)."""
    if name not in list_logo_files():
        return jsonify({"ok": False, "error": "logo not found"}), 404
    response = send_file(os.path.join(LOGOS_DIR, name), mimetype=LOGO_MIMETYPES[name.rsplit(".", 1)[1]], conditional=True, max_age=0)
    # an SVG opened by itself must not be able to run scripts; inside an <img> it cannot anyway
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-cache"
    return response
# === end PRINTER LOGOS ===========================================================================


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


# === SCHEDULED PRINTS (1.70): a print that starts by itself at a chosen time ==========================================
# The list and the rules live in backend/print_schedule.py; here the routes, and the clock that runs in the service.
import print_schedule  # noqa: E402

SCHEDULE_TICK_S = 15
SCHEDULE_MESSAGES = (  # what print_schedule.py may answer, for the dictionaries (bt translates them)
    btn("not a file of the printer"), btn("not a time"), btn("this time has passed"), btn("at most two months ahead"),
    btn("too many scheduled prints"),
)
schedule_store = print_schedule.PrintSchedule(DATA_DIR, write_json_atomic)


def _schedule_printer_state():
    status = _klipper_query("webhooks&print_stats")
    return {"klippy": (status.get("webhooks") or {}).get("state", "offline"), "print": (status.get("print_stats") or {}).get("state", "")}


def _schedule_start_print(filename):
    try:
        r = requests.post(f"{MOONRAKER_URL}/printer/print/start", params={"filename": filename}, timeout=15)
    except requests.ReadTimeout:  # 1.201.8: Moonraker has the request and Klipper is busy with it (heating, homing): it starts
        print("[SCHEDULE] started %s (no answer yet)" % filename)
        return
    if not r.ok:
        raise RuntimeError(_refusal(r))
    print("[SCHEDULE] started %s" % filename)


def _schedule_loop():
    while True:
        try:
            for entry in schedule_store.tick(_schedule_printer_state, _schedule_start_print):
                print("[SCHEDULE] %s: %s %s" % (entry["filename"], entry["status"], entry.get("reason", "")))
        except Exception as error:  # never stops the clock
            print("[SCHEDULE] tick failed: %s" % error)
        time.sleep(SCHEDULE_TICK_S)


@app.route("/api/schedule", methods=["GET", "POST"])
def api_schedule():
    """GET: {entries: [{id, filename, at, status, reason?, detail?}], now}. POST {filename, at (unix seconds)}: adds one."""
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        try:
            entry = schedule_store.add(body.get("filename"), body.get("at"))
        except print_schedule.ScheduleError as error:
            return jsonify({"ok": False, "error": bt(str(error), _lang())}), 400
        except OSError as error:
            return jsonify({"ok": False, "error": str(error)}), 500
        return jsonify({"ok": True, "entry": entry})
    return jsonify({"ok": True, "entries": schedule_store.entries(), "now": int(time.time())})


@app.route("/api/schedule/<entry_id>", methods=["DELETE"])
def api_schedule_remove(entry_id):
    try:
        removed = schedule_store.remove(entry_id)
    except OSError as error:
        return jsonify({"ok": False, "error": str(error)}), 500
    return jsonify({"ok": removed})
# === end SCHEDULED PRINTS =============================================================================================


# === MORE PRINTERS (1.61): this printer for another dashboard, another printer for this one ============================
import printers_peek  # noqa: E402

PRINTER_SELF_OBJECTS = "print_stats&display_status&virtual_sdcard&extruder&heater_bed"


@app.route("/api/printers/self", methods=["GET"])
def api_printers_self():
    """This printer as another KlippEye shows it (its switcher and overview): name, logo, state, progress, temperatures."""
    try:
        status = _klipper_query(PRINTER_SELF_OBJECTS)
    except Exception:
        status = {}
    try:
        settings = (requests.get(MOONRAKER_URL + "/server/database/item?namespace=klippeye&key=settings", timeout=2).json().get("result") or {}).get("value") or {}
    except Exception:
        settings = {}
    answer = printers_peek.summary(with_metadata(status) if status else status, settings, RELEASE)
    if not status:
        answer["state"] = "offline"  # the KlippEye service answers, Klipper (or Moonraker) does not
    return jsonify(answer)


@app.route("/api/printers/peek", methods=["GET"])
def api_printers_peek():
    """Another printer of the home network, asked through this service (?host=192.168.1.50 or name.local[:port])."""
    host = printers_peek.clean_host(request.args.get("host"))
    # answers 200 with ok false (as for a printer that is off): the dashboard shows why, the browser logs no error
    if not host:
        return jsonify({"ok": False, "error": "address"})
    if not printers_peek.reachable(host):
        return jsonify({"ok": False, "error": "outside"})
    try:
        r = requests.get(printers_peek.base_url(host) + "/api/printers/self", timeout=4)
    except requests.RequestException:
        return jsonify({"ok": False, "error": "unreachable"})
    if r.status_code in (401, 403):
        return jsonify({"ok": False, "error": "locked"})
    try:
        data = r.json()
    except ValueError:
        return jsonify({"ok": False, "error": "not_klippeye"})
    if not isinstance(data, dict) or not data.get("ok"):
        return jsonify({"ok": False, "error": "not_klippeye"})
    return jsonify(data)


# === CAMERA CALIBRATION (phase 4): camera_calibration.py, camera_model.py, camera_watch.py ===========================
import camera_calibration as _camcal  # noqa: E402


def _klipper_query(objects):
    r = requests.get(f"{MOONRAKER_URL}/printer/objects/query?{objects}", timeout=5)
    r.raise_for_status()
    return r.json()["result"]["status"]


def _klipper_gcode(script, timeout):
    r = requests.post(f"{MOONRAKER_URL}/printer/gcode/script", json={"script": script}, timeout=timeout)
    if not r.ok:
        raise _camcal.NotReady("Klipper refused the command: {message}", message=_refusal(r))


def _camera_snapshot():
    r = monitor.fetch_picture(snapshot_url(), 5)
    return r.content if r.ok and len(r.content) > 1000 else None


def _gcode_files():
    r = requests.get(f"{MOONRAKER_URL}/server/files/list?root=gcodes", timeout=10)
    r.raise_for_status()
    return r.json().get("result") or []


def _read_gcode(path):
    if any(part in (".", "..") for part in path.split("/")):   # 1.201.11: requests would fold it into another address
        raise ValueError("choose the file that printed the markers")
    r = requests.get(f"{MOONRAKER_URL}/server/files/gcodes/" + urllib.parse.quote(path), timeout=60, stream=True)
    if r.status_code == 404:
        raise ValueError("choose the file that printed the markers")
    r.raise_for_status()
    data = b""
    for chunk in r.iter_content(1024 * 1024):
        data += chunk
        if len(data) > _camcal.MAX_GCODE_BYTES:
            raise ValueError("this file is too big to be the markers file")
    return data.decode("utf-8", "replace")


camera_cal = _camcal.CameraCalibration(DATA_DIR, _klipper_query, _klipper_gcode, _camera_snapshot, cv2 if HAS_CV2 else None, np,
                                       files=_gcode_files, read_file=_read_gcode)


# === end CAMERA CALIBRATION ===========================================================================================


# === PRINTER FUNCTIONS (phase 5b): the macros KlippEye writes into klippeye_macros.cfg ==================================
import printer_macros  # noqa: E402

MACRO_MESSAGES = (  # what printer_macros.py may answer, for the dictionaries (bt translates them)
    btn("the macro is empty"), btn("the macro is too long"), btn("only [gcode_macro NAME] sections can be saved here"),
    btn("{name} is not a valid macro name"), btn("the macro must be called {name}"),
    btn("{name} is announced as a filament change: it cannot also be created here"), btn("too many macros"),
    btn("{name} already exists in your configuration: choose another name"),
    btn("{name} is already in {file}: include that file in printer.cfg if it is not included yet, or remove the section"),
    btn("{name} is not a command of your printer: Klipper would not start with it"),
    btn("{name} is a macro of yours: Klipper would not start with it. Add a line with {action_respond_info(\"Filament change\")} to it and use «A line in the console»"),
    btn("Klipper does not answer: it must be running to check the macros"),
    btn("the configuration folder was not found: {folder}"), btn("printer.cfg was not found in {folder}"), btn("unknown function"),
)


def _klipper_commands():
    r = requests.get(f"{MOONRAKER_URL}/printer/gcode/help", timeout=5)
    r.raise_for_status()
    return list((r.json().get("result") or {}).keys())


printer_macros_store = printer_macros.PrinterMacros(DATA_DIR, _config_dir, _klipper_commands)


def _macros_call(work):
    try:
        return jsonify(dict(work() or {}, ok=True))
    except printer_macros.MacroError as error:
        return jsonify({"ok": False, "error": bt(str(error), _lang(), **error.values)}), 400
    except OSError as error:
        return jsonify({"ok": False, "error": str(error)}), 500


@app.route("/api/printer-macros", methods=["GET"])
def api_printer_macros():
    """The macros KlippEye made (and the ones it announces as a filament change), and whether printer.cfg includes them."""
    return _macros_call(printer_macros_store.summary)


@app.route("/api/printer-macros/template", methods=["GET"])
def api_printer_macros_template():
    """The macro KlippEye proposes for a function (park, wipe, load, unload, light_on, light_off,
    layer_pause), to edit before saving."""
    def work():
        name, text = printer_macros.template(request.args.get("kind", ""))
        return {"name": name, "text": text}
    return _macros_call(work)


@app.route("/api/printer-macros/macro", methods=["POST"])
def api_printer_macros_macro():
    """{name, text}: creates or replaces one of KlippEye's macros; text null removes it. Klipper reads it at its next restart."""
    body = request.get_json(silent=True) or {}
    return _macros_call(lambda: printer_macros_store.set_macro(body.get("name"), body.get("text")))


@app.route("/api/printer-macros/wraps", methods=["POST"])
def api_printer_macros_wraps():
    """{names: [...]}: the macros that announce a filament change to the notification service (see printer_macros.py)."""
    body = request.get_json(silent=True) or {}
    names = body.get("names")
    return _macros_call(lambda: printer_macros_store.set_wraps(names if isinstance(names, list) else []))


# === NOTIFICATION CHANNELS (phase 5c): ntfy set up from the dashboard, Firebase shown =====================================
import notify_channels  # noqa: E402

NOTIFY_MESSAGES = (  # what notify_channels.py may answer, for the dictionaries (bt translates them)
    btn("notifier.json is damaged: fix it or delete it ({error})"), btn("the server address must start with http:// or https://"),
    btn("the access token has characters that are not allowed"), btn("the address of the dashboard must start with http:// or https://"),
    btn("this value is not valid: {field}"),
)
notify_store = notify_channels.NotifyChannels(DATA_DIR, REPO_DIR, write_json_atomic)


def _notify_call(work):
    try:
        return jsonify(dict(work() or {}, ok=True))
    except notify_channels.ChannelError as error:
        return jsonify({"ok": False, "error": bt(str(error), _lang(), **error.values)}), 400
    except OSError as error:
        return jsonify({"ok": False, "error": str(error)}), 500


@app.route("/api/notifications/channels", methods=["GET"])
def api_notify_channels():
    """Where the notifications go: ntfy (server, private topic, the link that subscribes the ntfy app) and Firebase."""
    return _notify_call(notify_store.summary)


@app.route("/api/notifications/ntfy", methods=["POST"])
def api_notify_ntfy():
    """{enabled, new_topic, server, token, click}: only the keys given change. The service picks the change up by itself."""
    body = request.get_json(silent=True) or {}
    return _notify_call(lambda: notify_store.set_ntfy(body if isinstance(body, dict) else {}))


@app.route("/api/notifications/app", methods=["GET"])
def api_notify_app():
    """For the KlippEye app (1.3.0+): the ntfy topic to listen to and, only where Firebase is set up, the Firebase topic."""
    return _notify_call(notify_store.for_app)


@app.route("/api/notifications/service/<name>", methods=["POST"])
def api_notify_service(name):
    """1.171.0: the settings of Telegram, Discord, e-mail, Pushover or Gotify ({field: value} or {remove: true}). The
    answer is the channels' summary, where a secret is only "set"."""
    if name not in notify_channels.SERVICES:
        return jsonify({"ok": False, "error": "unknown service"}), 400
    body = request.get_json(silent=True) or {}
    return _notify_call(lambda: notify_store.set_service(name, body if isinstance(body, dict) else {}))


@app.route("/api/notifications/test", methods=["POST"])
def api_notify_test():
    """Sends a test notification through every channel that is set up, or through {channel} only: {results: [{channel, ok, error}]}."""
    body = request.get_json(silent=True) or {}
    channel = body.get("channel") if isinstance(body, dict) else None
    if channel is not None and channel not in ("ntfy", "firebase") + tuple(notify_channels.SERVICES):
        return jsonify({"ok": False, "error": "unknown channel"}), 400
    return _notify_call(lambda: notify_store.send_test(channel=channel))


# start the detector when cv2 is there (unless switched off in the menu: Monitor thresholds > Monitor on)
try:
    if HAS_CV2 and backend_config.snapshot()["enabled"]:
        monitor.detector.start()
        print("[OPENCV] Detector started (it checks while printing)")
    elif HAS_CV2:
        monitor.detector.enabled = False
        monitor.detector.stats["status"] = "stopped"
        print("[OPENCV] Detector switched off in the menu: not started")
    else:
        print("[OPENCV] Detector not started: cv2 missing")
except Exception as e:
    print(f"[OPENCV] Auto-start fail: {e}")

# === HTTPS (1.93) ====================================================================================================
# An encrypted entrance next to the usual one (backend/https_relay.py): off until switched on in Settings › Access.
import https_relay  # noqa: E402

HTTPS_FILE = os.path.join(DATA_DIR, "https.json")
HTTPS_DEFAULT_PORT = 8443
# 1.175.0: another printer's KlippEye gets its own default from install.sh --instance (8443 + its port - 8085)
if type(_SERVER.get("https_port")) is int and 1024 <= _SERVER["https_port"] <= 65535 and _SERVER["https_port"] != PORT:
    HTTPS_DEFAULT_PORT = _SERVER["https_port"]
_HTTPS = {"relay": None, "error": None}


def _https_settings():
    try:
        with open(HTTPS_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):  # 1.201.11: a damaged file stopped the service at start
        data = {}
    port = data.get("port")
    return {"enabled": bool(data.get("enabled")), "port": port if isinstance(port, int) and 1024 <= port <= 65535 and port != PORT else HTTPS_DEFAULT_PORT}


def _certificate_on_disk(cert):
    try:
        return https_relay.fingerprint(cert)
    except (OSError, ValueError):   # none yet, or a damaged one: ensure_certificate makes it again
        return None


def _https_renew_for_nginx(settings):
    """1.201.11: nginx serves the certificate it was started with: «web main» runs again when a new one was just made, or when
    the one it serves is not the file's (the last «web main» did not get through)."""
    cert = os.path.join(DATA_DIR, "https", "https-cert.pem")
    try:
        before = _certificate_on_disk(cert)
        https_relay.ensure_certificate(os.path.join(DATA_DIR, "https"))
        now = _certificate_on_disk(cert)
        if now == before and https_relay.served_fingerprint() in (None, now):   # nobody on 443: nginx may still be starting
            return
        done, text = web_run(["main"] + web_https_arguments(settings))
        if not done:
            _HTTPS["error"] = bt("This needs the administrator's rights: on the Raspberry run  {command}", _lang(), command="klippeye web main") if text == "sudo" else text
    except Exception as error:  # noqa: BLE001 - said on the page
        _HTTPS["error"] = str(error)[:300]
        print(f"[HTTPS] certificate not renewed: {error}")


def _https_apply(settings):
    """Starts or stops the relay as `settings` say; the error (a port taken, no openssl...) is kept for the page.
    1.94: with KlippEye at the Raspberry's own address nginx serves HTTPS on port 443 instead (the relay stays off)."""
    if settings["enabled"] and web_status().get("main"):
        if _HTTPS["relay"]:
            _HTTPS["relay"].stop()
            _HTTPS["relay"] = None
        if PORT == 8085:  # nginx's site points at the first printer's service: a second one must not rewrite it
            _https_renew_for_nginx(settings)
        return
    relay = _HTTPS["relay"]
    if relay and (not settings["enabled"] or relay.port != settings["port"]):
        relay.stop()
        _HTTPS["relay"] = None
    _HTTPS["error"] = None
    if settings["enabled"] and _HTTPS["relay"] is None:
        try:
            cert, key = https_relay.ensure_certificate(os.path.join(DATA_DIR, "https"))
            relay = https_relay.HttpsRelay(settings["port"], PORT, cert, key)
            relay.start()
            _HTTPS["relay"] = relay
        except Exception as error:  # noqa: BLE001 - said on the page
            _HTTPS["error"] = str(error)[:300]
            print(f"[HTTPS] not started: {error}")


def _https_status():
    settings = _https_settings()
    cert = os.path.join(DATA_DIR, "https", "https-cert.pem")
    try:
        print_ = https_relay.fingerprint(cert) if os.path.exists(cert) else None
    except Exception:  # noqa: BLE001
        print_ = None
    relay = _HTTPS["relay"]
    web = web_status()
    nginx = bool(web.get("main"))  # 1.94: nginx serves it on 443, the address without a port
    return {"ok": True, **settings, "running": bool(web.get("https")) if nginx else bool(relay and relay.running()), "fingerprint": print_,
            "error": _HTTPS["error"], "addresses": https_relay.local_addresses(), "nginx": nginx,
            "secure": request.headers.get("X-Forwarded-Proto") == "https" or request.is_secure}


@app.route("/api/https", methods=["GET"])
def api_https():
    return jsonify(_https_status())


@app.route("/api/https", methods=["POST"])
def api_https_set():
    """{enabled, port?, renew?}: switches the HTTPS entrance on or off at once; renew makes a new certificate (after the
    Raspberry got a new address)."""
    body = request.get_json(silent=True) or {}
    settings = _https_settings()
    if "port" in body:
        try:
            port = int(body["port"])
        except (TypeError, ValueError, OverflowError):   # Infinity
            port = 0
        if not (1024 <= port <= 65535) or port == PORT:
            return jsonify({"ok": False, "error": bt("Choose a port between 1024 and 65535, not {port}.", _lang(), port=PORT)}), 400
        settings["port"] = port
    if "enabled" in body:
        settings["enabled"] = bool(body["enabled"])
    if body.get("renew"):
        for name in ("https-cert.pem", "https-key.pem"):
            try:
                os.remove(os.path.join(DATA_DIR, "https", name))
            except OSError:
                pass
        if _HTTPS["relay"]:
            _HTTPS["relay"].stop()
            _HTTPS["relay"] = None
    atomic.write_text(HTTPS_FILE, json.dumps(settings))
    _HTTPS["error"] = None
    if web_status().get("main"):  # 1.94: nginx on 443 with the certificate, or without it
        if settings["enabled"]:
            try:
                https_relay.ensure_certificate(os.path.join(DATA_DIR, "https"))
            except Exception as error:  # noqa: BLE001
                _HTTPS["error"] = str(error)[:300]
        done, text = web_run(["main"] + web_https_arguments(settings))
        if not done:
            _HTTPS["error"] = bt("This needs the administrator's rights: on the Raspberry run  {command}", _lang(), command="klippeye web main") if text == "sudo" else text
    _https_apply(settings)
    print("[HTTPS] %s from %s" % ("on, port %d" % settings["port"] if settings["enabled"] else "off", request.remote_addr))
    return jsonify(_https_status())


# === THE RASPBERRY'S OWN ADDRESS (1.94) ==============================================================================
# KlippEye on port 80 of nginx (scripts/web_front.py): http://<raspberry> without a port. The script needs root: the
# dashboard runs it with `sudo -n` (the Raspberry's usual user may), otherwise it says which command to run.
WEB_FRONT = os.path.join(REPO_DIR, "scripts", "web_front.py")


def web_status():
    try:
        out = subprocess.run([sys.executable, WEB_FRONT, "status"], capture_output=True, text=True, timeout=10).stdout
        return json.loads(out)
    except Exception:  # noqa: BLE001
        return {"nginx": False, "main": False, "https": False, "moved": [], "sites": {}}


def web_run(arguments):
    """(ok, message): web_front.py with root rights, without asking a password (sudo -n)."""
    try:
        done = subprocess.run(["sudo", "-n", sys.executable, WEB_FRONT] + arguments, capture_output=True, text=True, timeout=90)
    except Exception as error:  # noqa: BLE001
        return False, str(error)
    text = (done.stdout or done.stderr or "").strip()
    if done.returncode != 0 and ("password is required" in text or "a terminal is required" in text or "sudo:" in text):
        return False, "sudo"
    return done.returncode == 0, text[-400:]


def web_https_arguments(settings=None):
    settings = settings or _https_settings()
    cert, key = os.path.join(DATA_DIR, "https", "https-cert.pem"), os.path.join(DATA_DIR, "https", "https-key.pem")
    return ["--https", cert, key] if settings["enabled"] and os.path.exists(cert) else []


@app.route("/api/web", methods=["GET"])
def api_web():
    return jsonify({"ok": True, **web_status(), "port": PORT})


_PLUGIN_PAGES = {"pages": None, "at": 0.0}


def plugin_pages():
    """1.176.0: where the phase correction panel and Wobblescope's page are served (read from nginx's sites).
    1.187.0: with KlippEye's site on port 80 the panel is served by KlippEye itself (`panel_file`), so it sits on port 80 too
    and its «Printer» link lands here. The panel's folder stays in "dir" (not sent to the page)."""
    if _PLUGIN_PAGES["pages"] is not None and time.monotonic() - _PLUGIN_PAGES["at"] < 60:  # 1.184.1: each read starts a process; a guest may ask
        return _PLUGIN_PAGES["pages"]
    try:
        out = subprocess.run([sys.executable, WEB_FRONT, "pages"], capture_output=True, text=True, timeout=10).stdout
        pages = json.loads(out)
    except Exception:  # noqa: BLE001 - a help only
        pages = []
    if any(page.get("dir") for page in pages) and web_status().get("main"):
        for page in pages:
            if page["id"] == "phase_correction" and page.get("dir"):
                page.update(path="/server/phase-correction/", port=80)
    if not any(page["id"] == "wobblescope" for page in pages):  # its own server, reached by the port
        try:
            if requests.get("http://127.0.0.1:7140/api/status", timeout=1).ok:
                pages.append({"id": "wobblescope", "path": "/", "port": 7140})
        except Exception:  # noqa: BLE001
            pass
    _PLUGIN_PAGES.update(pages=pages, at=time.monotonic())
    return pages


@app.route("/api/plugin_pages", methods=["GET"])
def api_plugin_pages():
    return jsonify({"pages": [{k: v for k, v in page.items() if k != "dir"} for page in plugin_pages()]})


@app.route("/server/phase-correction/", defaults={"name": ""})
@app.route("/server/phase-correction/<path:name>")
def panel_file(name):
    """1.187.0: the phase correction panel's files from the folder its nginx `location` names, so the panel opens on
    KlippEye's address (its «Printer» link is `/`). More specific than the Moonraker proxy's /server/<path>."""
    folder = next((p.get("dir") for p in plugin_pages() if p["id"] == "phase_correction"), "")
    if not folder or not os.path.isdir(folder):
        return Response("No phase correction panel is installed.", status=404)
    return send_from_directory(folder, name or "index.html", max_age=0)


@app.route("/phase-correction/", defaults={"name": ""})
@app.route("/phase-correction/<path:name>")
def panel_file_older(name):  # the older address (a separate endpoint: Flask redirects a duplicated one to the last rule)
    return panel_file(name)


@app.route("/api/web", methods=["POST"])
def api_web_set():
    """{main: true} puts KlippEye at the Raspberry's own address; {main: false} gives it back to the previous page."""
    body = request.get_json(silent=True) or {}
    want = bool(body.get("main"))
    if want and _https_settings()["enabled"]:
        try:
            https_relay.ensure_certificate(os.path.join(DATA_DIR, "https"))
        except Exception:  # noqa: BLE001 - nginx then starts without HTTPS
            pass
    done, text = web_run(["main"] + web_https_arguments() if want else ["restore"])
    if not done:
        command = "klippeye web main" if want else "klippeye web restore"
        message = bt("This needs the administrator's rights: on the Raspberry run  {command}", _lang(), command=command) if text == "sudo" else text
        return jsonify({"ok": False, "error": message, "command": command, **web_status()}), 409
    print("[WEB] %s from %s: %s" % ("main" if want else "restore", request.remote_addr, text))
    if want and _HTTPS["relay"]:  # nginx serves HTTPS on 443 now: the relay on its own port is not needed
        _https_apply(dict(_https_settings(), enabled=False))
    return jsonify({"ok": True, "message": text, **web_status(), "port": PORT})


# === HOME ASSISTANT / MQTT (1.100) ===================================================================================
# The printer on a broker (backend/mqtt_bridge.py): its state, the AI monitor, the lights, and the commands pause /
# resume / cancel / light from Home Assistant (found by itself with the discovery) or any other home automation system.
# Off until set up in Settings › Phone and network › Home Assistant / MQTT; the settings in data/mqtt.json (600).
import mqtt_bridge  # noqa: E402
import mqtt_client  # noqa: E402
import printer_lights  # noqa: E402

MQTT_FILE = os.path.join(DATA_DIR, "mqtt.json")
_MQTT = {"bridge": None, "lock": threading.Lock()}
MQTT_MESSAGES = (btn("Not an address"), btn("Choose a port between 1 and 65535."),  # what mqtt_bridge.clean may answer
                 btn("A topic has only letters, digits and _ - / . (no spaces, no + or #)."), btn("Write the address of the broker."))
# the names of the entities in Home Assistant, in the language of the notifications (mqtt_bridge.discovery_configs)
MQTT_ENTITY_NAMES = (btn("State"), btn("Progress"), btn("Print time"), btn("Time left"), btn("Ends at"), btn("File"), btn("Layer"), btn("Total layers"),
                     btn("Nozzle"), btn("Nozzle target"), btn("Bed"), btn("Bed target"), btn("AI monitor"), btn("AI verdict"), btn("AI alarm"),
                     btn("Pause"), btn("Resume"), btn("Cancel print"))


def _mqtt_settings():
    try:
        with open(MQTT_FILE, "r", encoding="utf-8") as handle:
            return mqtt_bridge.clean(json.load(handle))
    except (OSError, ValueError):
        return dict(mqtt_bridge.DEFAULTS)


def _mqtt_dashboard_settings():
    try:
        answer = requests.get(MOONRAKER_URL + "/server/database/item?namespace=klippeye&key=settings", timeout=3).json()
        return (answer.get("result") or {}).get("value") or {}
    except Exception:  # noqa: BLE001
        return {}


def _mqtt_read_status(objects):
    answer = live_query(objects)
    if answer is not None:
        return with_metadata(answer)
    try:
        query = "&".join(urllib.parse.quote(name) + ("=" + ",".join(fields) if fields else "") for name, fields in objects.items())
        r = requests.get(f"{MOONRAKER_URL}/printer/objects/query?{query}", timeout=3)
        r.raise_for_status()
        return with_metadata(r.json().get("result", {}).get("status", {}))
    except Exception:  # noqa: BLE001 - Moonraker not there now: nothing published this time
        return None


def _mqtt_read_ai():
    if not monitor.detector.enabled:
        return {"state": "off", "alarm": False, "summary": ""}
    if not monitor.detector.in_print:
        return {"state": "idle", "alarm": False, "summary": ""}
    la = monitor.detector.last_analysis or {}
    analysis = la.get("analysis") or {}
    alarm = analysis.get("action") in ("PAUSE", "CANCEL") and la.get("answer") not in ("false", "ignore")
    return {"state": "alarm" if alarm else "watching", "alarm": alarm, "summary": str(analysis.get("summary") or "")[:200] if alarm else ""}


def _mqtt_read_lights():
    """The lights of Settings › Printer functions, resolved as the dashboard does (printer_lights.py)."""
    objects = requests.get(f"{MOONRAKER_URL}/printer/objects/list", timeout=5).json().get("result", {}).get("objects", [])
    configfile = requests.get(f"{MOONRAKER_URL}/printer/objects/query?configfile=settings", timeout=8).json().get("result", {}).get("status", {}).get("configfile", {})
    try:
        commands = requests.get(f"{MOONRAKER_URL}/printer/gcode/help", timeout=5).json().get("result", {})
    except Exception:  # noqa: BLE001
        commands = {}
    lights = ((_mqtt_dashboard_settings().get("functions") or {}).get("lights")) or {}
    return printer_lights.resolve(lights, printer_lights.outputs_from(objects, configfile), printer_lights.macros_from(configfile), commands)


def _mqtt_print_action(word):
    try:
        r = requests.post(f"{MOONRAKER_URL}/printer/print/{word}", timeout=PRINT_ACTION_WAIT)  # 1.198.12: a pause that parks takes longer than 10 s
        return r.ok
    except Exception as error:  # noqa: BLE001
        print(f"[MQTT] {word} not sent: {error}")
        return False


def _mqtt_gcode(script):
    try:
        r = requests.post(f"{MOONRAKER_URL}/printer/gcode/script", json={"script": script}, timeout=15)
        return r.ok
    except Exception as error:  # noqa: BLE001
        print(f"[MQTT] G-code not sent: {error}")
        return False


def _mqtt_device():
    printer = _mqtt_dashboard_settings().get("printer") or {}
    name = str(printer.get("name") or "").strip() or socket.gethostname() or "KlippEye"
    host = (https_relay.local_addresses() or [""])[0]
    device = {"identifiers": ["klippeye_" + mqtt_bridge.node_id()], "name": name[:60], "manufacturer": "KlippEye", "model": "Klipper printer",
              "sw_version": RELEASE}
    if host:
        device["configuration_url"] = "http://%s/" % host if web_status().get("main") else "http://%s:%d/" % (host, PORT)
    return device


def _mqtt_apply(settings, remove_discovery=False):
    """Stops the bridge running and starts one with `settings` (when they are on)."""
    with _MQTT["lock"]:
        old, _MQTT["bridge"] = _MQTT["bridge"], None
        if old:
            old.stop(remove_discovery=remove_discovery)
        if settings.get("enabled") and settings.get("host"):
            bridge = mqtt_bridge.Bridge(settings, _mqtt_read_status, _mqtt_read_ai, _mqtt_read_lights, _mqtt_print_action, _mqtt_gcode, _mqtt_device,
                                        # 1.175.0: a second printer on this Raspberry gets topics and a client id of its own
                                        node=None if PORT == 8085 else "%s_%d" % (mqtt_bridge.node_id(), PORT),
                                        say=lambda text: bt(text, shared_language()))
            bridge.start()
            _MQTT["bridge"] = bridge


def _mqtt_status():
    settings = _mqtt_settings()
    bridge = _MQTT["bridge"]
    public = {key: value for key, value in settings.items() if key != "password"}
    return {"ok": True, **public, "has_password": bool(settings.get("password")), "node": mqtt_bridge.node_id(),
            "default_base_topic": "klippeye/" + mqtt_bridge.node_id(), "running": bridge.status() if bridge else None}


@app.route("/api/mqtt", methods=["GET"])
def api_mqtt():
    return jsonify(_mqtt_status())


def _mqtt_merge(body, settings):
    merged = dict(settings)
    for key in mqtt_bridge.DEFAULTS:
        if key in body and key != "password":
            merged[key] = body[key]
    if body.get("password_clear"):
        merged["password"] = ""
    elif isinstance(body.get("password"), str) and body["password"]:
        merged["password"] = body["password"]
    return mqtt_bridge.clean(merged)


@app.route("/api/mqtt", methods=["POST"])
def api_mqtt_set():
    """{enabled, host, port, tls, username, password (empty: kept), password_clear, base_topic, discovery,
    discovery_prefix, commands, allow_cancel}: saved and applied at once."""
    body = request.get_json(silent=True) or {}
    old = _mqtt_settings()
    try:
        settings = _mqtt_merge(body, old)
    except ValueError as error:
        return jsonify({"ok": False, "error": bt(str(error), _lang())}), 400
    os.makedirs(DATA_DIR, exist_ok=True)
    write_json_atomic(MQTT_FILE, settings, private=True)  # the broker's password
    # switched off, or discovery off: the entities leave Home Assistant
    _mqtt_apply(settings, remove_discovery=(old.get("enabled") and (not settings["enabled"] or not settings["discovery"])) or old.get("base_topic") != settings.get("base_topic"))
    print("[MQTT] %s from %s" % ("on, %s:%d" % (settings["host"], settings["port"]) if settings["enabled"] else "off", request.remote_addr))
    return jsonify(_mqtt_status())


@app.route("/api/mqtt/test", methods=["POST"])
def api_mqtt_test():
    """{host, port, tls, username, password (empty: the saved one)}: connects once and says how it went."""
    body = request.get_json(silent=True) or {}
    try:
        settings = _mqtt_merge(dict(body, enabled=False), _mqtt_settings())
    except ValueError as error:
        return jsonify({"ok": False, "error": bt(str(error), _lang())}), 400
    if not settings["host"]:
        return jsonify({"ok": False, "error": bt("Write the address of the broker.", _lang())}), 400
    ok, message = mqtt_client.test_connection(settings["host"], settings["port"], settings["username"], settings["password"], settings["tls"])
    return jsonify({"ok": ok, "error": "" if ok else message})


# === THE WEB SERVER (1.74) ===========================================================================================
# Waitress (python3-waitress, installed with KlippEye since 1.74) is a server made to run for months: a fixed number of
# threads, requests that time out, no development warnings. Without it (an installation older than 1.74 not repaired
# yet) Flask's own server is used, as before: it works, and `klippeye diagnose` says which one runs.
SERVER_THREADS = 12  # the dashboards of a few devices, the camera photos, the AI monitor's calls
SERVER_NAME = "flask"


def serve_forever():
    global SERVER_NAME
    try:
        from waitress import serve
    except ImportError:
        serve = None
    if serve is not None:
        SERVER_NAME = "waitress"
        print(f"KlippEye backend running on 0.0.0.0:{PORT} (waitress, {SERVER_THREADS} threads)")
        # 1.93: the HTTPS relay (127.0.0.1) says who the browser is and that it came encrypted; nobody else is believed
        serve(app, host="0.0.0.0", port=PORT, threads=SERVER_THREADS, channel_timeout=120, ident="KlippEye", clear_untrusted_proxy_headers=True,
              trusted_proxy="127.0.0.1", trusted_proxy_count=1, trusted_proxy_headers={"x-forwarded-for", "x-forwarded-proto"})
        return
    SERVER_NAME = "flask"
    print(f"KlippEye backend running on 0.0.0.0:{PORT} (Flask's own server: install python3-waitress for the production one)")
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)


if __name__ == "__main__":
    threading.Thread(target=_repair_at_startup, name="repair", daemon=True).start()
    threading.Thread(target=_schedule_loop, name="schedule", daemon=True).start()
    threading.Thread(target=routes_updates._restart_on_new_release, name="new-release", daemon=True).start()
    threading.Thread(target=monitor.refresh_false_alarms, name="false-alarms", daemon=True).start()   # 1.125: a new base model came with an update
    if monitor.personal_stale():
        monitor.train_personal_later("new base model or view")   # 1.130: what this printer learned, taught again from its examples
    monitor.keep_examples_later()   # 1.125: the examples taught before this release, copied apart once
    _https_apply(_https_settings())  # 1.93: the encrypted entrance, when it was switched on
    _mqtt_apply(_mqtt_settings())  # 1.100: Home Assistant / MQTT, when set up
    print(f"KlippEye backend {RELEASE} (api {API_LEVEL}) - data in {DATA_DIR} - settings {'read from ' + MONITOR_CONFIG_PATH if backend_config.saved else 'default (no saved file)'}")
    serve_forever()
