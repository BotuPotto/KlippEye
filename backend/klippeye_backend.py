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
  * the Android app: the APK built by GitHub reaches the repository's apk/ folder with the KlippEye update and the backend
    offers it to the phone (/api/app/version says which version, /app/KlippEye.apk is the file);
  * texts for people are in English and translated with the dashboard's dictionaries (bt()).
"""
import base64
import copy
import datetime
import glob
import gzip
import hashlib
import hmac
import json
import math
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
from html import escape
from types import SimpleNamespace

import requests
from flask import Flask, Response, jsonify, redirect, request, send_from_directory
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
    """The release is written in VERSION (next to backend/, frontend/...). Without the file (backend copied alone): 'sviluppo' (development)."""
    try:
        with open(os.path.join(REPO_DIR, "VERSION"), encoding="utf-8") as f:
            value = f.read().strip()
        if re.fullmatch(r"[0-9A-Za-z.+_-]{1,32}", value):
            return value
    except OSError:
        pass
    return "sviluppo"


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


def _migrate_data_names():
    """Release 1.3.0 gives the files in the data folder English names: the old ones are renamed once (nothing is lost)."""
    renames = [("brain.json", "monitor.json"), ("allarmi", "alerts"), (os.path.join("alerts", "storico.jsonl"), os.path.join("alerts", "history.jsonl"))]
    for old, new in renames:
        old_path, new_path = os.path.join(DATA_DIR, old), os.path.join(DATA_DIR, new)
        try:
            if os.path.exists(old_path) and not os.path.exists(new_path):
                os.replace(old_path, new_path)
                print("[DATA] renamed %s -> %s" % (old, new))
        except OSError as error:
            print("[DATA] cannot rename %s -> %s: %s" % (old, new, error))


_migrate_data_names()


def _adopt_old_files():
    """Before release 1.0 the AI key and the chosen calibrations lived in the home folder: copied once into the data folder."""
    home = os.path.expanduser("~")
    for olds, new in ((["vzbot_ai_config.json"], "ai.json"),
                      ([os.path.join("printer_data", "config", "vzbot_calibration_selected.json"), "vzbot_calibration_selected.json"], "calibration_selected.json")):
        new_path = os.path.join(DATA_DIR, new)
        for old in olds:
            old_path = os.path.join(home, old)
            try:
                if os.path.isfile(old_path) and not os.path.exists(new_path):
                    os.makedirs(DATA_DIR, exist_ok=True)
                    shutil.copy2(old_path, new_path)
                    os.chmod(new_path, 0o600)
                    print("[DATA] copied %s -> %s" % (old_path, new_path))
            except OSError as error:
                print("[DATA] cannot copy %s: %s" % (old_path, error))


_adopt_old_files()
MONITOR_CONFIG_PATH = os.path.join(DATA_DIR, "monitor.json")   # the AI monitor thresholds (brain.json before 1.3.0)


def write_json_atomic(path, data, private=False):
    """Writes a temporary file and swaps it in: a power cut never leaves half a file."""
    atomic.write_text(path, json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n", private)


# === ACCESS (1.2.0): optional password, network checks, permissions of the secrets ===================================
# The Flask-free part lives in backend/access.py (also used by `klippeye password` and `klippeye access`).
# Always on (also without a password), can be turned off with `klippeye access network-checks off`:
#   * host name: answer only when the Raspberry is called by an IP address, a home-network name or a name added by hand
#     (an internet domain that "points" at the Raspberry cannot drive it: protection against DNS rebinding);
#   * origin: a command (POST, PUT, DELETE) sent by a page of another site is refused; so are other-site requests that
#     are not a plain page navigation (Sec-Fetch-Site: cross-site).
# With the password on, a request also needs the session cookie or the internal token of the services on the Raspberry.
sys.path.insert(0, BACKEND_DIR)
import access  # noqa: E402
import atomic  # noqa: E402  (1.133.1: the one safe way to write a file)

ACCESS = access.Store(DATA_DIR)
ACCESS_THROTTLE = access.Throttle()
WEB_ICONS = ("icon-192.png", "icon-512.png", "icon-maskable-512.png")   # 1.168.0: frontend/icons/, made by frontend/tools/make_favicon.py
# 1.168.0: the browser fetches the manifest and its icons without the login cookie, so they are public like the login page
ACCESS_PUBLIC = {"/login", "/api/auth/status", "/api/auth/login", "/api/app/version", "/app/KlippEye.apk", "/manifest.webmanifest"} | {"/icons/" + n for n in WEB_ICONS}
ACCESS_CROSS_SITE_OK = ("/app/",)   # the APK may be downloaded from an outside link
_CORS_ORIGINS = [o.strip() for o in (os.environ.get("KLIPPEYE_CORS") or "").split(",") if o.strip()]  # development only
if _CORS_ORIGINS and CORS is not None:
    CORS(app, resources={r"/*": {"origins": _CORS_ORIGINS}})

# Messages of the refusals: English, with the Italian version for Italian browsers (the dashboard shows its own text by "error" code).
ACCESS_TEXT = {
    "en": {
        "host": "KlippEye only answers when called by the Raspberry's IP address or a home-network name. To use the name '%(host)s', run on the Raspberry:  klippeye access host-add %(host)s",
        "origin_cmd": "Command refused: it comes from a page that is not the KlippEye dashboard (%(origin)s).",
        "origin_read": "Request refused: it comes from another site.",
        "login": "Login required: open the dashboard and enter the password.",
        "wait": "Too many wrong attempts: try again in %(seconds)d seconds.",
        "password": "Wrong password.",
        "guest": "Guests can only look: log in with the main password to do this.",
        "guest_same": "The guest password must be different from the main one.",
        "title": "KlippEye · Login", "lead": "This printer is protected by a password.", "label": "Password", "button": "Log in",
        "hint": "Forgot the password? On the Raspberry: <code>klippeye password remove</code>",
    },
    "it": {
        "host": "KlippEye risponde solo se lo chiami con l'indirizzo IP del Raspberry o con un nome della rete di casa. Per usare il nome '%(host)s' scrivi sul Raspberry:  klippeye access host-add %(host)s",
        "origin_cmd": "Comando rifiutato: arriva da una pagina che non è la dashboard di KlippEye (%(origin)s).",
        "origin_read": "Richiesta rifiutata: arriva da un altro sito.",
        "login": "Serve l'accesso: apri la dashboard e inserisci la password.",
        "wait": "Troppi tentativi sbagliati: riprova tra %(seconds)d secondi.",
        "password": "Password sbagliata.",
        "guest": "Gli ospiti possono solo guardare: per farlo entra con la password principale.",
        "guest_same": "La password degli ospiti deve essere diversa da quella principale.",
        "title": "KlippEye · Accesso", "lead": "Questa stampante è protetta da una password.", "label": "Password", "button": "Accedi",
        "hint": "Password dimenticata? Sul Raspberry: <code>klippeye password remove</code>",
    },
    "es": {
        "host": "KlippEye solo responde cuando se le llama con la dirección IP de la Raspberry o con un nombre de la red de casa. Para usar el nombre '%(host)s', ejecuta en la Raspberry:  klippeye access host-add %(host)s",
        "origin_cmd": "Comando rechazado: viene de una página que no es el panel de KlippEye (%(origin)s).",
        "origin_read": "Petición rechazada: viene de otro sitio.",
        "login": "Hay que iniciar sesión: abre el panel e introduce la contraseña.",
        "wait": "Demasiados intentos fallidos: inténtalo de nuevo dentro de %(seconds)d segundos.",
        "password": "Contraseña incorrecta.",
        "guest": "Los invitados solo pueden mirar: para hacer esto entra con la contraseña principal.",
        "guest_same": "La contraseña de invitados debe ser distinta de la principal.",
        "title": "KlippEye · Acceso", "lead": "Esta impresora está protegida con una contraseña.", "label": "Contraseña", "button": "Entrar",
        "hint": "¿Olvidaste la contraseña? En la Raspberry: <code>klippeye password remove</code>",
    },
    "de": {
        "host": "KlippEye antwortet nur, wenn es über die IP-Adresse des Raspberry oder einen Namen des Heimnetzes aufgerufen wird. Um den Namen '%(host)s' zu nutzen, führe auf dem Raspberry aus:  klippeye access host-add %(host)s",
        "origin_cmd": "Befehl abgelehnt: er kommt von einer Seite, die nicht das KlippEye-Dashboard ist (%(origin)s).",
        "origin_read": "Anfrage abgelehnt: sie kommt von einer anderen Seite.",
        "login": "Anmeldung nötig: öffne das Dashboard und gib das Passwort ein.",
        "wait": "Zu viele falsche Versuche: versuche es in %(seconds)d Sekunden erneut.",
        "password": "Falsches Passwort.",
        "guest": "Gäste können nur zusehen: melde dich dafür mit dem Hauptpasswort an.",
        "guest_same": "Das Gästepasswort muss sich vom Hauptpasswort unterscheiden.",
        "title": "KlippEye · Anmeldung", "lead": "Dieser Drucker ist mit einem Passwort geschützt.", "label": "Passwort", "button": "Anmelden",
        "hint": "Passwort vergessen? Auf dem Raspberry: <code>klippeye password remove</code>",
    },
    "fr": {
        "host": "KlippEye ne répond que lorsqu'on l'appelle par l'adresse IP du Raspberry ou par un nom du réseau domestique. Pour utiliser le nom '%(host)s', lancez sur le Raspberry :  klippeye access host-add %(host)s",
        "origin_cmd": "Commande refusée : elle vient d'une page qui n'est pas le tableau de bord KlippEye (%(origin)s).",
        "origin_read": "Demande refusée : elle vient d'un autre site.",
        "login": "Connexion nécessaire : ouvrez le tableau de bord et saisissez le mot de passe.",
        "wait": "Trop d'essais erronés : réessayez dans %(seconds)d secondes.",
        "password": "Mot de passe erroné.",
        "guest": "Les invités peuvent seulement regarder : pour faire cela, connectez-vous avec le mot de passe principal.",
        "guest_same": "Le mot de passe invités doit être différent du mot de passe principal.",
        "title": "KlippEye · Connexion", "lead": "Cette imprimante est protégée par un mot de passe.", "label": "Mot de passe", "button": "Se connecter",
        "hint": "Mot de passe oublié ? Sur le Raspberry : <code>klippeye password remove</code>",
    },
    "pt": {
        "host": "O KlippEye só responde quando é chamado pelo endereço IP do Raspberry ou por um nome da rede de casa. Para usar o nome '%(host)s', execute no Raspberry:  klippeye access host-add %(host)s",
        "origin_cmd": "Comando recusado: vem de uma página que não é o painel do KlippEye (%(origin)s).",
        "origin_read": "Pedido recusado: vem de outro site.",
        "login": "É preciso entrar: abra o painel e digite a senha.",
        "wait": "Tentativas erradas demais: tente de novo em %(seconds)d segundos.",
        "password": "Senha errada.",
        "guest": "Convidados só podem olhar: para fazer isto, entre com a senha principal.",
        "guest_same": "A senha de convidado precisa ser diferente da senha principal.",
        "title": "KlippEye · Entrar", "lead": "Esta impressora é protegida por senha.", "label": "Senha", "button": "Entrar",
        "hint": "Esqueceu a senha? No Raspberry: <code>klippeye password remove</code>",
    },
    "pl": {
        "host": "KlippEye odpowiada tylko, gdy wywołuje się go przez adres IP Raspberry albo nazwę z sieci domowej. Aby używać nazwy '%(host)s', uruchom na Raspberry:  klippeye access host-add %(host)s",
        "origin_cmd": "Polecenie odrzucone: pochodzi ze strony, która nie jest panelem KlippEye (%(origin)s).",
        "origin_read": "Żądanie odrzucone: pochodzi z innej strony.",
        "login": "Wymagane logowanie: otwórz panel i wpisz hasło.",
        "wait": "Zbyt wiele błędnych prób: spróbuj ponownie za %(seconds)d s.",
        "password": "Błędne hasło.",
        "guest": "Goście mogą tylko patrzeć: aby to zrobić, zaloguj się hasłem głównym.",
        "guest_same": "Hasło gościa musi różnić się od hasła głównego.",
        "title": "KlippEye · Logowanie", "lead": "Ta drukarka jest chroniona hasłem.", "label": "Hasło", "button": "Zaloguj",
        "hint": "Nie pamiętasz hasła? Na Raspberry: <code>klippeye password remove</code>",
    },
    "zh": {
        "host": "只有通过 Raspberry 的 IP 地址或家庭网络中的名称访问时，KlippEye 才会响应。要使用名称 '%(host)s'，请在 Raspberry 上运行：  klippeye access host-add %(host)s",
        "origin_cmd": "命令被拒绝：它来自一个不是 KlippEye 控制面板的页面（%(origin)s）。",
        "origin_read": "请求被拒绝：它来自其他网站。",
        "login": "需要登录：打开控制面板并输入密码。",
        "wait": "错误尝试次数过多：请在 %(seconds)d 秒后重试。",
        "password": "密码错误。",
        "guest": "访客只能查看：要执行此操作，请用主密码登录。",
        "guest_same": "访客密码必须与主密码不同。",
        "title": "KlippEye · 登录", "lead": "这台打印机受密码保护。", "label": "密码", "button": "登录",
        "hint": "忘记密码？在 Raspberry 上：<code>klippeye password remove</code>",
    },
    "ru": {
        "host": "KlippEye отвечает, только когда к нему обращаются по IP-адресу Raspberry или по имени из домашней сети. Чтобы использовать имя '%(host)s', выполните на Raspberry:  klippeye access host-add %(host)s",
        "origin_cmd": "Команда отклонена: она пришла со страницы, которая не является панелью KlippEye (%(origin)s).",
        "origin_read": "Запрос отклонён: он пришёл с другого сайта.",
        "login": "Нужен вход: откройте панель и введите пароль.",
        "wait": "Слишком много неверных попыток: повторите через %(seconds)d с.",
        "password": "Неверный пароль.",
        "guest": "Гости могут только смотреть: чтобы сделать это, войдите с основным паролем.",
        "guest_same": "Гостевой пароль должен отличаться от основного.",
        "title": "KlippEye · Вход", "lead": "Этот принтер защищён паролем.", "label": "Пароль", "button": "Войти",
        "hint": "Забыли пароль? На Raspberry: <code>klippeye password remove</code>",
    },
    "uk": {
        "host": "KlippEye відповідає, лише коли до нього звертаються за IP-адресою Raspberry або за назвою з домашньої мережі. Щоб використовувати назву '%(host)s', виконайте на Raspberry:  klippeye access host-add %(host)s",
        "origin_cmd": "Команду відхилено: вона надійшла зі сторінки, яка не є панеллю KlippEye (%(origin)s).",
        "origin_read": "Запит відхилено: він надійшов з іншого сайту.",
        "login": "Потрібен вхід: відкрийте панель і введіть пароль.",
        "wait": "Забагато неправильних спроб: повторіть через %(seconds)d с.",
        "password": "Неправильний пароль.",
        "guest": "Гості можуть лише дивитися: щоб зробити це, увійдіть з основним паролем.",
        "guest_same": "Гостьовий пароль має відрізнятися від основного.",
        "title": "KlippEye · Вхід", "lead": "Цей принтер захищено паролем.", "label": "Пароль", "button": "Увійти",
        "hint": "Забули пароль? На Raspberry: <code>klippeye password remove</code>",
    },
}


LANGUAGES = ("en", "it", "es", "de", "fr", "pt", "pl", "zh", "ru", "uk", "nl", "cs", "ja", "tr")
LANGUAGE_NAMES = {"en": "English", "it": "Italian", "es": "Spanish", "de": "German", "fr": "French", "pt": "Portuguese", "pl": "Polish", "zh": "Simplified Chinese", "ru": "Russian", "uk": "Ukrainian", "nl": "Dutch", "cs": "Czech", "ja": "Japanese", "tr": "Turkish"}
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


# Texts for people come in English and are translated with the dashboard's own dictionaries
# (frontend/src/i18n/<lang>.json): one translation for both. frontend/tools/i18n.py check requires every bt() text.
I18N_DIR = os.path.join(REPO_DIR, "frontend", "src", "i18n")
_I18N = {}


def _dictionary(lang):
    if lang not in _I18N:
        try:
            with open(os.path.join(I18N_DIR, lang + ".json"), encoding="utf-8") as handle:
                _I18N[lang] = json.load(handle)
        except (OSError, ValueError):
            _I18N[lang] = {}
    return _I18N[lang]


def btn(text):
    """Marks an English text for the dictionaries without translating it now (bt() translates it later)."""
    return text


def bt(text, lang="en", **values):
    """`text` (English) in `lang`, with {placeholders} filled in."""
    translated = _dictionary(lang).get(text, text) if lang != "en" else text
    for name, value in values.items():
        translated = translated.replace("{" + name + "}", str(value))
    return translated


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


def _text(key, **values):
    return (ACCESS_TEXT.get(_lang()) or ACCESS_TEXT["en"])[key] % values if values else (ACCESS_TEXT.get(_lang()) or ACCESS_TEXT["en"])[key]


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
    """(method, path, query) of the request. Behind nginx's auth_request (scripts/web_front.py) the request is always a GET
    of /api/auth/check; the real method and address are in X-Original-Method and X-Original-URI, which nginx sets itself
    (1.147.0). A client that sends them to port 8085 only gets a 204 that nobody uses."""
    original = request.headers.get("X-Original-URI")
    if request.path == "/api/auth/check" and original:
        parts = urllib.parse.urlsplit(original)
        return request.headers.get("X-Original-Method", "GET").upper(), urllib.parse.unquote(parts.path), dict(urllib.parse.parse_qsl(parts.query))
    return request.method, request.path, request.args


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
    method, path, args = _asked()
    if settings.get("network_checks", True) and not internal:
        if not access.host_allowed(request.host, settings.get("allowed_hosts")):
            return _refuse(403, "host", _text("host", host=access.split_host(request.host)))
        origin = request.headers.get("Origin")
        if method not in ("GET", "HEAD", "OPTIONS") and origin and origin not in _CORS_ORIGINS and not access.origin_matches(origin, request.host):
            return _refuse(403, "origin", _text("origin_cmd", origin=origin[:80]))
        if request.headers.get("Sec-Fetch-Site") == "cross-site" and not path.startswith(ACCESS_CROSS_SITE_OK):
            navigation = method == "GET" and request.headers.get("Sec-Fetch-Mode") == "navigate"
            if not navigation:
                return _refuse(403, "origin", _text("origin_read"))
    if not settings.get("enabled") or internal or request.path in ACCESS_PUBLIC:
        return None
    role = _cookie_role(settings)
    if role == "admin":
        return None
    if role == "guest":  # 1.82: look, never command
        return None if access.guest_may(method, path, args) else _refuse(403, "guest", _text("guest"))
    if request.method == "GET" and request.path == "/":
        return redirect("/login", code=303)
    return _refuse(401, "login", _text("login"))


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
        return False, _refuse(429, "wait", _text("wait", seconds=wait))
    if access.verify_password(settings, password):
        ACCESS_THROTTLE.ok(ip)
        return ("admin" if allow_guest else True), None
    if allow_guest and access.verify_guest_password(settings, password):
        ACCESS_THROTTLE.ok(ip)
        return "guest", None
    return False, _refuse(401, "password", _text("password"))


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
    t = ACCESS_TEXT.get(_lang()) or ACCESS_TEXT["en"]  # 1.173: the new languages have no sign-in texts yet
    page = LOGIN_PAGE % {"lang": _lang(), "title": t["title"], "lead": escape(t["lead"]), "label": t["label"], "button": t["button"],
                         "hint": t["hint"], "error": escape(error), "bad": ' class="bad"' if error else ""}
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
        return _login_page(error.get_json().get("message", _text("password")), status=error.status_code)
    return _set_access_cookie(redirect("/", code=303), settings, role)


@app.route("/api/auth/status", methods=["GET"])
def access_status():
    settings = _access_settings()
    role = _role(settings)
    response = jsonify({"ok": True, "enabled": bool(settings.get("enabled")), "logged_in": role is not None, "role": role,
                        "guest_enabled": bool(settings.get("enabled") and settings.get("guest_enabled")),
                        "network_checks": bool(settings.get("network_checks", True)), "allowed_hosts": list(settings.get("allowed_hosts") or []),
                        "min_length": access.MIN_PASSWORD})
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
def access_set_guest():
    """1.82: sets or changes the guest password (look only); the main password is needed. Guests logged in before log in again."""
    settings = _access_settings()
    if not settings.get("enabled"):
        return _refuse(409, "no_password", _text("login"))
    body = request.get_json(silent=True) or {}
    new = body.get("new", "")
    problem = access.check_new_password(new)
    if problem:
        return _refuse(400, "weak", problem)
    ok, error = _check_password_or_wait(settings, body.get("current", ""))
    if not ok:
        return error
    if access.verify_password(settings, new):
        return _refuse(400, "same", _text("guest_same"))
    ACCESS.save(access.set_guest_password(settings, new))
    print("[ACCESS] guest password set from %s" % request.remote_addr)
    return jsonify({"ok": True, "guest_enabled": True})


@app.route("/api/auth/guest/remove", methods=["POST"])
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


# The thresholds of the AI monitor. The backend is the only source of the limits: the dashboard draws the menu from this
# list (labels, units, minimums and maximums), so a new threshold appears in the menu without touching the dashboard.
# Labels and help texts are in English; the dashboard shows them in its own language (frontend/src/i18n/*.json).
CONFIG_GROUPS = [
    {"id": "monitor", "title": "Monitor", "note": ""},
    {"id": "rilevamento", "title": "Motion detection",
     "note": "Every few seconds the KlippEye service compares the camera picture with the earlier ones: if enough of it changes, and it happens several times, it asks the AI to look at the picture. With the camera calibrated it looks at the whole bed outside the parts; without, only at the outer band of a rectangle."},
    {"id": "filtro", "title": "False alarms",
     "note": "The filter compares the current picture with a «background» made of several pictures of the last minutes (the passing toolhead is not part of it) and counts only the changes that stay for several checks in a row. It also ignores light changes."},
    {"id": "area", "title": "Watched area", "note": "The rectangle where the KlippEye service looks for suspicious movement. By default it is the central 60% of the picture. With the camera calibrated and the objects of the print known, the whole bed is watched instead (False alarms → Watch the whole bed)."},
    {"id": "tempi", "title": "Pauses and usage", "note": "The AI analysis uses an online service: these pauses avoid calling it too often."},
    {"id": "avvio", "title": "When it starts checking",
     "note": "During heating, mesh or purge the real print has not started yet: the monitor waits."},
    {"id": "ia", "title": "AI model", "note": ""},
    {"id": "local", "title": "Local model",
     "note": "A small image model that runs on the Raspberry itself (no internet, no cost) and rates how likely each picture shows a failed print: the whole picture, and closer the part and the places where OpenCV saw a change. It looks by itself every few seconds and judges the alarms of the motion detection: the online AI is asked when it is sure or in doubt. Without a model installed these settings have no effect."},
    {"id": "recording", "title": "Recording",
     "note": "While a print runs the KlippEye service keeps the pictures the monitor looked at (small, about 30 KB each) with layer, position and score, so that the monitor can be measured afterwards. The oldest prints are deleted when the space is full."},
]

LOCAL_DOUBT_DEFAULT, LOCAL_SURE_DEFAULT = 35, 80   # the local model's levels by default (1.130: or its own, see model_levels)
# (CONFIG_SPEC below repeats the numbers: it is read as plain data by the tests' mock server)

CONFIG_SPEC = [
    {"key": "enabled", "type": "bool", "default": True, "group": "monitor", "label": "Monitor on",
     "help": "When off, the KlippEye service does not watch the camera and does not call the AI."},
    {"key": "sensitivity", "type": "int", "default": 35, "min": 5, "max": 100, "step": 1, "unit": "", "group": "rilevamento",
     "label": "Change threshold",
     "help": "How much a point of the picture must differ from the background to count as changed. HIGHER = less sensitive (fewer false alarms); lower = more sensitive."},
    {"key": "score_threshold", "type": "float", "default": 2.5, "min": 0.5, "max": 30, "step": 0.5, "decimals": 1, "unit": "%", "group": "rilevamento",
     "label": "Changed area for a suspicious check",
     "help": "How much of the watched area must stay changed for a check to be suspicious: the bed outside the parts with a calibrated camera, otherwise the outer band of the rectangle. Lower = more sensitive. While the local model has a doubt, 60% of it is enough."},
    {"key": "trigger_count", "type": "int", "default": 3, "min": 1, "max": 10, "step": 1, "unit": "", "group": "rilevamento",
     "label": "Suspicious checks before the alarm",
     "help": "How many suspicious checks are needed for an alarm. Every normal check takes one away. While the local model has a doubt, one fewer is enough."},
    {"key": "check_interval", "type": "int", "default": 3, "min": 1, "max": 30, "step": 1, "unit": "s", "group": "rilevamento",
     "label": "How often it looks at the camera",
     "help": "Longer = less work for the Raspberry, but a problem is noticed later."},
    {"key": "border", "type": "int", "default": 25, "min": 10, "max": 45, "step": 1, "unit": "%", "group": "rilevamento",
     "label": "Width of the outer band",
     "help": "The movement that counts is the one at the edges of the watched area (spaghetti in the air), not the one in the middle where it prints. Measured in % of the area."},
    {"key": "persistent_filter", "type": "bool", "default": True, "group": "filtro", "label": "Ignore passing movements (recommended)",
     "help": "On: only what changes and stays counts (spaghetti, part come off); the passing toolhead, shadows and light changes do not trigger the alarm. Off: the older detection (a movement at the edges is enough)."},
    {"key": "machine_masks", "type": "bool", "default": True, "group": "filtro", "label": "Leave out the toolhead and the gantry",
     "help": "With a good camera calibration (Settings → Camera calibration) the monitor knows where the toolhead and the gantry are at every check and does not look there. Without a calibration, or when the camera has moved, it has no effect."},
    {"key": "expected_zone", "type": "bool", "default": True, "group": "filtro", "label": "Watch the whole bed, except where the parts are",
     "help": "With a good camera calibration the monitor knows where the objects of the print are (from Klipper's exclude_object or from the G-code) and watches the whole bed around them, not only the edges of the watched area: plastic that appears where no part should be counts. Without a calibration it has no effect."},
    {"key": "inside_parts", "type": "bool", "default": True, "group": "filtro", "label": "Watch the parts too, below the layer being printed",
     "help": "With the whole bed watched: what is already printed does not change any more, so a string or spaghetti in front of a part (inside its outline) counts too. Only the layers being printed now are left out. Off: the parts are not looked at, as before 1.70."},
    {"key": "persist_checks", "type": "int", "default": 3, "min": 2, "max": 6, "step": 1, "unit": "", "group": "filtro",
     "label": "Checks in a row the change must stay for",
     "help": "Higher = fewer false alarms but a problem is noticed a few seconds later (checks × interval)."},
    {"key": "reference_seconds", "type": "int", "default": 60, "min": 20, "max": 300, "step": 10, "unit": "s", "group": "filtro",
     "label": "Time covered by the background",
     "help": "The background is made from the pictures of the last N seconds. Longer = the toolhead and slow movements weigh less, but a long-lasting problem is «absorbed» later."},
    {"key": "global_change", "type": "float", "default": 30, "min": 5, "max": 100, "step": 5, "decimals": 0, "unit": "%", "group": "filtro",
     "label": "Light change: ignore if more than this changes",
     "help": "If more than this part of the whole picture changes at once (light on or off, camera moved, toolhead right in front of the lens) the check is ignored. If it lasts more than about thirty seconds it counts as a real change."},
    {"key": "ai_min_confidence", "type": "int", "default": 70, "min": 30, "max": 95, "step": 5, "unit": "%", "group": "ia",
     "label": "Minimum AI confidence to report a problem",
     "help": "The only confidence threshold of KlippEye. If the AI suggests PAUSE or CANCEL but no defect reaches it, the verdict becomes CONTINUE (it stays written in the history, in orange). Higher = fewer false alarms but a real failure may be let through: above 85% the AI rarely stops a print."},
    {"key": "ai_online", "type": "bool", "default": True, "group": "ia", "label": "Use the online AI",
     "help": "Off: no picture of the camera leaves the Raspberry. The local model judges alone: when it is sure for three looks in a row it proposes a pause (the automatic pause, if on, does it). Without a local model the monitor then cannot judge anything. The analysis of the logs is not affected."},
    {"key": "ai_send_reference", "type": "bool", "default": True, "group": "ia", "label": "Also send the earlier picture to the AI",
     "help": "The AI sees «before» and «now» and judges whether something serious changed: it makes fewer mistakes. It uses more data per call; if the service refuses two pictures, it sends one."},
    {"key": "local_enabled", "type": "bool", "default": True, "group": "local", "label": "Use the local model",
     "help": "Off: the monitor works as without it (the motion detection alone decides when to ask the online AI)."},
    {"key": "local_filter", "type": "bool", "default": True, "group": "local", "label": "Ask the online AI only if the local model has a doubt",
     "help": "An alarm of the motion detection goes to the online AI only when the local model rates the picture at least «In doubt from»: fewer calls and fewer false alarms. Off: every alarm goes to the online AI, with the local model's opinion."},
    {"key": "local_every", "type": "int", "default": 15, "min": 5, "max": 120, "step": 5, "unit": "s", "group": "local",
     "label": "How often the local model looks by itself",
     "help": "Besides every change OpenCV sees, which it looks at at once. Each look takes a fraction of a second of the Raspberry."},
    {"key": "local_doubt", "type": "int", "default": 35, "min": 5, "max": 95, "step": 5, "unit": "%", "group": "local",
     "label": "In doubt from",
     "help": "From this rating the local model has a doubt: an alarm of the motion detection goes to the online AI, three doubtful looks in a row ask it too, and for a minute OpenCV raises an alarm sooner. In the first five minutes of the print the doubtful looks alone do not ask it."},
    {"key": "local_sure", "type": "int", "default": 80, "min": 10, "max": 99, "step": 1, "unit": "%", "group": "local",
     "label": "Sure from",
     "help": "From this rating the local model is sure there is a failure: two sure looks in a row ask the online AI at once, even without an alarm of the motion detection. In the first five minutes of the print it waits for three: the bed is still almost empty."},
    {"key": "personal_learning", "type": "bool", "default": False, "group": "local", "label": "Learn from this printer's prints",
     "help": "The local model also learns from your answers to «How did the print go?» and from the labelled recordings: a small layer of its own, trained on the Raspberry in a few seconds after each answer. The pictures stay on this printer."},
    {"key": "roi", "type": "area", "default": [20, 20, 60, 60], "group": "area", "label": "Watched area",
     "help": "Left, top, width and height in % of the picture."},
    {"key": "cooldown", "type": "int", "default": 90, "min": 10, "max": 3600, "step": 10, "unit": "s", "group": "tempi",
     "label": "Pause after an alarm",
     "help": "After an alarm the monitor waits this long before watching again."},
    {"key": "ai_cooldown", "type": "int", "default": 120, "min": 30, "max": 3600, "step": 10, "unit": "s", "group": "tempi",
     "label": "Pause between two AI analyses",
     "help": "Minimum time between two calls to the online service. Longer = less usage and less risk of hitting limits."},
    {"key": "warmup_seconds", "type": "int", "default": 90, "min": 0, "max": 1800, "step": 10, "unit": "s", "group": "avvio",
     "label": "Wait after the print starts",
     "help": "Checking starts only after these seconds of printing (heating, mesh and purge do not count)."},
    {"key": "min_progress", "type": "float", "default": 2, "min": 0, "max": 20, "step": 0.5, "decimals": 1, "unit": "%", "group": "avvio",
     "label": "Minimum progress",
     "help": "Checking starts only when the print has progressed at least this much."},
    {"key": "hotend_tolerance", "type": "int", "default": 8, "min": 2, "max": 50, "step": 1, "unit": "°C", "group": "avvio",
     "label": "Maximum nozzle deviation",
     "help": "If the nozzle is further than this from its target temperature, the real print has not started yet."},
    {"key": "record", "type": "bool", "default": False, "group": "recording", "label": "Record the prints",
     "help": "Keeps the monitor's pictures of every print in the data folder: with them you mark the alarms and measure how many are false (Settings → Recordings)."},
    {"key": "record_max_mb", "type": "int", "default": 2000, "min": 200, "max": 50000, "step": 100, "unit": "MB", "group": "recording",
     "label": "Space for the recordings",
     "help": "A four-hour print takes about 150 MB. Over this limit the oldest prints are deleted; with less than 1 GB free on the disk nothing is recorded."},
    {"key": "print_review", "type": "bool", "default": True, "group": "recording", "label": "Ask how each print went",
     "help": "When a print ends the dashboard asks whether it went fine or had a problem (which, and from when). It keeps a few small pictures of each print: the answers teach the AI monitor what a failure looks like on this printer."},
    {"key": "ai_model", "type": "text", "default": "", "maxlen": 80, "pattern": r"[A-Za-z0-9._:/@+-]*", "group": "ia",
     "label": "AI model (optional)",
     "help": "Empty = the default of the chosen service. Write it only if the service retires the model (error 404 or 'model not found')."},
]
SPEC_BY_KEY = {spec["key"]: spec for spec in CONFIG_SPEC}


def config_defaults():
    return {spec["key"]: copy.deepcopy(spec["default"]) for spec in CONFIG_SPEC}


def coerce_config_value(spec, raw):
    """Checks a value and brings it to the right form. Raises ValueError with the reason (in English: the dashboard shows it)."""
    kind = spec["type"]
    if kind == "bool":
        if isinstance(raw, bool):
            return raw
        raise ValueError("must be yes or no")
    if kind in ("int", "float"):
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            raise ValueError("must be a number")
        try:
            number = float(raw.strip().replace(",", ".")) if isinstance(raw, str) else float(raw)
        except ValueError:
            raise ValueError("must be a number") from None
        if not math.isfinite(number):
            raise ValueError("must be a number")
        if kind == "int":
            if abs(number - round(number)) > 1e-9:
                raise ValueError("must be a whole number")
            number = int(round(number))
        else:
            number = round(number, spec.get("decimals", 2))
        if number < spec["min"] or number > spec["max"]:
            raise ValueError("must be between %s and %s" % (spec["min"], spec["max"]))
        return number
    if kind == "text":
        if not isinstance(raw, str):
            raise ValueError("must be a text")
        text = raw.strip()
        if len(text) > spec.get("maxlen", 80) or not re.fullmatch(spec.get("pattern", r"[^\x00-\x1f]*"), text):
            raise ValueError("has characters that are not allowed or is too long")
        return text
    if kind == "area":
        if not isinstance(raw, (list, tuple)) or len(raw) != 4:
            raise ValueError("needs four numbers: left, top, width, height")
        parts = []
        for item in raw:
            if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item):
                raise ValueError("needs four numbers: left, top, width, height")
            parts.append(round(float(item), 1))
        x, y, w, h = parts
        if x < 0 or y < 0 or w < 10 or h < 10 or x + w > 100.05 or y + h > 100.05:
            raise ValueError("the area must be inside the picture and at least 10% wide and high")
        return [x, y, w, h]
    raise ValueError("unknown type")


class MonitorConfig:
    """The thresholds in use and the file where they stay. Everything goes through here, always under the lock."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.values = config_defaults()
        self.saved = False  # there is a file we read or wrote
        self.save_error = ""
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                document = json.load(f)
        except FileNotFoundError:
            return
        except (OSError, ValueError) as error:
            self._set_aside("unreadable (%s)" % error)
            return
        stored = document.get("values") if isinstance(document, dict) and isinstance(document.get("values"), dict) else document
        if not isinstance(stored, dict):
            self._set_aside("is not a list of settings")
            return
        for spec in CONFIG_SPEC:
            if spec["key"] not in stored:
                continue
            try:
                self.values[spec["key"]] = coerce_config_value(spec, stored[spec["key"]])
            except ValueError as error:
                print("[CONFIG] %s: '%s' ignored (%s), using %r" % (self.path, spec["key"], error, self.values[spec["key"]]))
        # 1.152.0: the page refuses «sure» at or below «in doubt»; a hand-edited file gets the same rule
        if self.values["local_sure"] <= self.values["local_doubt"]:
            print("[CONFIG] %s: «Sure from» is not above «In doubt from», using the defaults for both" % self.path)
            self.values["local_doubt"], self.values["local_sure"] = LOCAL_DOUBT_DEFAULT, LOCAL_SURE_DEFAULT
        self.saved = True

    def _set_aside(self, why):
        """A damaged file must not stop the backend: it is set aside (it can be looked at) and the default values are used."""
        target = "%s.damaged-%d" % (self.path, int(time.time()))
        try:
            os.replace(self.path, target)
        except OSError:
            target = "(not moved)"
        print("[CONFIG] %s %s: using the default values. Copy: %s" % (self.path, why, target))

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.values)

    def update(self, changes):
        """Applies `changes` {key: value}. Returns (errors, changed keys); with an error nothing changes."""
        errors, clean = {}, {}
        for key, raw in changes.items():
            spec = SPEC_BY_KEY.get(key)
            if spec is None:
                errors[key] = "unknown setting"
                continue
            try:
                clean[key] = coerce_config_value(spec, raw)
            except ValueError as error:
                errors[key] = str(error)
        if errors:
            return errors, []
        with self.lock:  # 1.152.0: one lock from the check to the save, so two requests cannot make a wrong pair together
            merged = dict(self.values, **clean)
            # 1.124: «sure» must stay above «in doubt», or the local model would be sure before it has a doubt
            if merged.get("local_sure", 80) <= merged.get("local_doubt", 35):
                key = "local_sure" if "local_sure" in clean else "local_doubt"
                return {key: "«Sure from» must be higher than «In doubt from»"}, []
            changed = [key for key, value in clean.items() if self.values.get(key) != value]
            for key in changed:
                self.values[key] = clean[key]
            if changed or not self.saved:
                self._save()
        return {}, changed

    def reset(self, keys=None):
        defaults = config_defaults()
        wanted = [key for key in (keys if keys else defaults) if key in defaults]
        return self.update({key: defaults[key] for key in wanted})

    def _save(self):
        try:
            write_json_atomic(self.path, {"formato": 1, "values": self.values})
            self.saved, self.save_error = True, ""
        except OSError as error:
            self.save_error = str(error)
            print("[CONFIG] cannot save %s: %s" % (self.path, error))


backend_config = MonitorConfig(MONITOR_CONFIG_PATH)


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

# The pictures sent to the AI: 1080x720, JPEG quality 85 (enough detail of the bed, a small upload).
AI_IMAGE_WIDTH = 1080
AI_IMAGE_HEIGHT = 720
AI_IMAGE_QUALITY = 85
import monitor_core  # noqa: E402  (1.157.1: prepare_check and ask_rule, shared with scripts/replay.py and ml/evaluate.py)
from monitor_core import OPENCV_WIDTH, OPENCV_HEIGHT, FrameJudge  # noqa: E402  (the judging part of the monitor)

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
REPAIR_MARK_LEGACY = os.path.join(DATA_DIR, "ripristino.json")   # name before 1.3.0 (repair.sh renames it)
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


def run_repair(extra=(), force=False):
    """Runs scripts/repair.sh. True if it ran (not when skipped by the rate limit or because the script is missing)."""
    if not os.path.isfile(REPAIR_SCRIPT):
        return False
    with _repair_lock:
        if not force and time.time() - _repair_state["last"] < REPAIR_MIN_GAP:
            return False
        _repair_state["last"] = time.time()
        try:
            subprocess.run(["bash", REPAIR_SCRIPT, "--quiet", *extra], cwd=REPO_DIR, timeout=90,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env=dict(os.environ, KLIPPEYE_DATA=DATA_DIR))
            return True
        except Exception as e:
            print(f"[REPAIR] check failed: {e}")
            return False


def read_repair_mark():
    """The last restore: {"time", "restored": [...], "failed": [...]} or None."""
    for path in (REPAIR_MARK_PATH, REPAIR_MARK_LEGACY):
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
            return d if isinstance(d, dict) else None
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            return None
    return None


def _repair_at_startup():
    time.sleep(2)  # first the backend starts listening
    if run_repair(force=True):
        run_repair(("--enable-at-start",), force=True)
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
PROXY_REQUEST_SKIP = HOP_BY_HOP | {"host", "content-length", "x-api-key", "cookie", access.HEADER_INTERNAL.lower()}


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


def proxy_moonraker(path):
    """The request, as it is, to Moonraker. Our own session cookie and internal token are not passed on."""
    url = "%s/%s" % (MOONRAKER_URL, urllib.parse.quote(path, safe="/"))   # 1.147.0: a # or ? in a file name is part of the name
    if request.query_string:
        url += "?" + request.query_string.decode()
    headers = {name: value for name, value in request.headers if name.lower() not in PROXY_REQUEST_SKIP}
    script = path == "printer/gcode/script" and (request.content_length or 0) <= SMALL_SCRIPT
    if request.content_length and not script:  # 1.133.1: a G-code of hundreds of MB goes on as it is read, never whole in memory
        body = SizedBody(request.stream, request.content_length)
    else:
        body = request.get_data()  # no body, or one without a length (chunked): small
    wait = moonraker_wait(path, body)
    try:
        return relay(requests.request(request.method, url, data=body, headers=headers, timeout=wait, stream=True))
    except requests.Timeout:  # 1.155.1: plain words, never the library's "HTTPConnectionPool(...): Read timed out"; the dashboard looks for "in time"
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


@app.route("/api/health")
def health():
    """Is the service up, and do Moonraker and the camera answer it?"""
    def probe(url):
        try:
            with requests.get(url, timeout=2, stream=True) as answer:
                return ("ok (%d)" if answer.ok else "fail %d") % answer.status_code
        except requests.RequestException as error:
            return "fail %s" % error
    live = live_status()
    return jsonify({"live": live.info() if live else "off", "moonraker": probe(MOONRAKER_URL + "/printer/info"), "camera_snapshot": probe(snapshot_url())})


# 1.185.0: objects the dashboard may ask for with ?with= (the cards that follow the 1 s read), and the fields it needs
PRINTER_EXTRAS = {"phase_correction": ["enabled", "saved", "broken", "progress", "last_run"], "idle_timeout": ["state"]}


@app.route("/api/printer")
@app.route("/api/status")
def api_printer():
    if request.path == "/api/printer" and slicer_client():  # 1.94: the slicers' /api/printer, from Moonraker
        return proxy_moonraker("api/printer")
    try:
        objects = {name: None for name in ("heater_bed", "extruder", "print_stats", "heater_fan", "toolhead", "gcode_move", "virtual_sdcard", "display_status", "webhooks")}
        extras = [name for name in request.args.get("with", "").split(",") if name in PRINTER_EXTRAS]
        objects.update({name: PRINTER_EXTRAS[name] for name in extras})
        status = live_query(objects)
        if status is not None:  # 1.92: from the live copy (webhooks.state is what /printer/info says)
            state = (status.pop("webhooks", {}) or {}).get("state", "ready")
        else:
            url = f"{MOONRAKER_URL}/printer/objects/query?heater_bed&extruder&print_stats&heater_fan&toolhead&gcode_move&virtual_sdcard&display_status&extruder&heater_bed" + "".join("&%s=%s" % (name, ",".join(PRINTER_EXTRAS[name])) for name in extras)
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

@app.route("/api/gcode", methods=["POST", "OPTIONS"])
def api_gcode():
    """{script: "G28"} (or {gcode}, the body as plain text, ?script=) to Moonraker's POST /printer/gcode/script."""
    if request.method == "OPTIONS":
        return "", 200
    body = request.get_json(force=True, silent=True)
    body = body if isinstance(body, dict) else {}
    script = body.get("script") or body.get("gcode") or ("" if body else request.get_data(as_text=True)) or request.args.get("script", "")
    if not isinstance(script, str) or not script.strip():
        return jsonify({"error": "no script"}), 400
    try:
        answer = requests.post(MOONRAKER_URL + "/printer/gcode/script", json={"script": script}, timeout=5)
    except requests.RequestException as error:
        return jsonify({"error": str(error)}), 500
    try:
        result = answer.json().get("result", "ok")
    except (ValueError, AttributeError):
        result = answer.text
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


# Moonraker's own API, through KlippEye (one address for the dashboard, also from outside the home network).
@app.route("/printer/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/server/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/machine/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/printer", methods=["GET", "POST"])
@app.route("/server", methods=["GET", "POST"])
def moonraker_proxy(path=""):
    full = request.path.lstrip("/")
    if request.method == "GET" and full == "printer/objects/query" and request.args:
        answer = live_query(moonraker_live.parse_query(request.args))
        if answer is not None:  # 1.92: answered from the live copy, Moonraker not asked
            return jsonify({"result": {"eventtime": _LIVE["live"].eventtime, "status": answer}})
    return proxy_moonraker(full)


# The camera, through KlippEye too: /webcam/, /webcam and /webcam/<path> (the stream is sent on as it arrives).
# 1.134.1: also /webcam2, /webcam3… (the printer's other cameras), and POST: a camera's WebRTC page, shown from the
# dashboard's own address, starts its stream with POST requests to the same address.
CAMERA_HOP = "X-KlippEye-Hop"


@app.route("/webcam/", methods=["GET", "POST"])
@app.route("/webcam", methods=["GET", "POST"])
@app.route("/webcam/<path:path>", methods=["GET", "POST"])
@app.route("/webcam<int:number>/", methods=["GET", "POST"])
@app.route("/webcam<int:number>/<path:path>", methods=["GET", "POST"])
def webcam_proxy(path="", number=None):
    # 1.147.0: on port 80 an address nginx has no camera for comes back to KlippEye: the mark says it came from here
    if request.headers.get(CAMERA_HOP):
        return jsonify({"error": "no camera at this address"}), 502
    url = "%s%s/%s" % (CAMERA_NGINX_URL, "" if number is None else number, path)
    if request.query_string:
        url += "?" + request.query_string.decode()
    try:
        if request.method == "POST":
            return relay(requests.post(url, data=request.get_data(), headers={"Content-Type": request.content_type or "application/json", CAMERA_HOP: "1"}, timeout=15, stream=True))
        return relay(requests.get(url, headers={CAMERA_HOP: "1"}, timeout=15, stream=True))
    except requests.RequestException as error:
        return jsonify({"error": str(error)}), 502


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


# === THE OLD "CALIBRATIONS" CHOICE (before 1.33) =====================================================================
# The dashboard reads it once, turns it into a group of macros and empties it (57-calibration.js: useMacroMigration).
CALIBRATION_SELECTED_FILE = os.path.join(DATA_DIR, "calibration_selected.json")


def load_calibration_selected():
    try:
        with open(CALIBRATION_SELECTED_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    selected = data.get("selected") if isinstance(data, dict) else data
    return selected if isinstance(selected, list) else []


@app.route("/api/calibration/selected", methods=["GET", "POST"])
def api_calibration_selected():
    if request.method == "GET":
        selected = load_calibration_selected()
        return jsonify({"ok": True, "selected": selected, "count": len(selected)})
    body = request.get_json(force=True, silent=True)
    selected = body.get("selected", []) if isinstance(body, dict) else None
    if not isinstance(selected, list):
        return jsonify({"ok": False, "error": "selected must be a list"}), 400
    selected = [str(name).strip() for name in selected if str(name).strip()]
    try:
        write_json_atomic(CALIBRATION_SELECTED_FILE, {"selected": selected, "timestamp": time.time()})
    except OSError as error:
        return jsonify({"ok": False, "error": str(error)}), 500
    return jsonify({"ok": True, "selected": selected, "count": len(selected)})


# === INPUT SHAPER GRAPHS (1.80) ===
# The files Klipper's SHAPER_CALIBRATE leaves in /tmp, read for the graphs (backend/shaper_data.py).
import shaper_data  # noqa: E402


def _shaper_console_lines():
    """1.89: Klipper's console as Moonraker keeps it (what SHAPER_CALIBRATE said: its figures and its choice)."""
    answer = requests.get(MOONRAKER_URL + "/server/gcode_store?count=5000", timeout=3).json()
    return [entry.get("message", "") for entry in answer.get("result", {}).get("gcode_store", [])]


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
    """1.181.0: Shake&Tune's results (read from the console and klippy.log, kept in tune_results.json) and its graphs' names."""
    found = []
    for source in (_shaper_console_lines, _shaper_log_lines):  # the log only when the console says nothing
        try:
            found = tune_results.parse(source())
        except Exception:  # noqa: BLE001 - a help only
            found = []
        if found:
            break
    results = tune_results.Store(DATA_DIR).merge(found)
    kind = request.args.get("kind")
    folder = _shaketune_folder()
    inside = os.path.relpath(folder, _config_dir())  # the dashboard shows a graph through Moonraker's config root
    return jsonify({"results": [one for one in results if not kind or one.get("kind") == kind], "pngs": tune_results.pictures(folder),
                    "folder": None if inside.startswith("..") else inside.replace(os.sep, "/")})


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
            version = config_versions_store.add(body.get("path"), body.get("content"), body.get("reason") or "save")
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


def _size_text(size):
    return "%.1f KB" % (size / 1024) if size < 1024 * 1024 else "%.1f MB" % (size / 1024 / 1024)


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
        files.append({"name": name, "size": stat.st_size, "size_h": _size_text(stat.st_size), "modified": int(stat.st_mtime),
                      "modified_str": datetime.datetime.fromtimestamp(stat.st_mtime).strftime("%d/%m %H:%M")})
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
        if not out["monitor"]["model"] and detector.ai_model:   # chosen before 1.27 in Monitor thresholds
            out["monitor"]["model"] = detector.ai_model
        if not out["configured"]:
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
    if isinstance(body.get("monitor"), dict) and detector.ai_model:
        set_backend_config({"ai_model": ""})   # the model of before 1.27 (Monitor thresholds) gives way to the one chosen here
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

Answer in {language}, technical but clear, with bullet points and commands ready to copy. If you see no critical errors, say so explicitly.
"""


@app.route("/api/logs/analyze", methods=["POST", "GET"])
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
    prompt = template.format(files=", ".join(used_files), content=content, language=LANGUAGE_NAMES.get(language, "English"))

    provider, model, endpoint = target["provider"], target["model"], target["endpoint"]
    try:
        answer = ai_services.chat(target, [
            {"role": "system", "content": "You are an expert in Klipper, Moonraker and Crowsnest."},
            {"role": "user", "content": prompt},
        ], temperature=0.3, max_tokens=2000, timeout=60)
    except requests.RequestException as error:
        return jsonify({"error": "%s call failed: %s" % (target["name"], error), "used_files": used_files, "endpoint": endpoint}), 500
    if not answer.ok:
        return jsonify({"error": "%s API error %s: %s" % (target["name"], answer.status_code, ai_services.error_detail(answer) or answer.text[:800]),
                        "used_files": used_files, "endpoint": endpoint, "model": model}), 500
    try:
        analysis = ai_services.answer_text(answer)
    except ValueError:
        return jsonify({"error": "%s: the answer could not be read" % target["name"], "used_files": used_files, "endpoint": endpoint, "model": model}), 500
    return jsonify({"ok": True, "provider": provider, "model": model, "endpoint": endpoint, "used_files": used_files,
                    "prompt_chars": len(prompt), "analysis": analysis})




# === THE PRINT MONITOR: the camera looked at while a print runs (OpenCV, optional) =====================================
from monitor_core import HAS_CV2, cv2, np  # noqa: E402
from recorder import Recorder  # noqa: E402  (the pictures of the prints, to measure the monitor)
import print_zone  # noqa: E402  (phase 4c: where the objects of the print are)
import purge_marks  # noqa: E402  (1.125: the marks of the purge, hidden from the local model)
if not HAS_CV2:
    print("[OPENCV] cv2/numpy not installed, detector off - install with: sudo apt install python3-opencv")

# --- alert history: what the monitor saw and what the AI said, with the pictures (to see how many were real) ---
ALERT_HISTORY_DIR = os.path.join(DATA_DIR, "alerts")
ALERT_HISTORY_KEEP = 40  # events with pictures
_history_lock = threading.Lock()


AI_RATE_RETRY_MAX_S = 30  # a 429 that asks to wait longer than this is not retried (the alarm says the AI was busy)
AI_QUOTA_PAUSE_S = 600  # 1.102: a 429 with no time given: the AI is left alone this long
AI_CONFIRM_DELAY_S = 40  # 1.102: a stop the AI proposes is looked at again this much later, on a new picture
PART_HIDDEN = 0.6        # 1.123: the toolhead and the gantry cover this much of the part in the picture: it is hidden
HIDDEN_WAIT_S = 90       # 1.123: a question to the AI put off because the part was hidden is asked within this time
CONFIRM_HIDDEN_WAIT_S = 30  # 1.123: the second look waits up to this long for the toolhead to leave the part
LOCAL_CHANGE_MEMORY_S = 300  # 1.124: a change the motion detection saw is looked at closer by the local model for 5 minutes,
                             # also once the background has absorbed it (a part come off does not move any more)
LOCAL_SOON_S = 3             # 1.124: a new change: the local model looks at once, at most this often
LOCAL_WARMUP_S = 300         # 1.132: the first minutes of a print: the bed is almost empty, the local model alone asks less
LOCAL_BOOST_S = 60           # 1.124: after a doubtful look, the motion detection is more ready to raise an alarm for this long
CROP_MARGIN = 0.5            # 1.124: a close look takes the box and half of its size around it on each side...
CROP_MIN = 0.3               # ...and at least 30% of the picture's height, so the model still sees what is around


def same_place(box, other, apart=0.08):
    """Whether two boxes (fractions of the picture) are about the same place: centres closer than `apart`."""
    if not box or not other:
        return False
    return (abs((box[0] + box[2] / 2.0) - (other[0] + other[2] / 2.0)) < apart
            and abs((box[1] + box[3] / 2.0) - (other[1] + other[3] / 2.0)) < apart)


BED_MARGIN = 0.04   # 1.130: around the bed's view, in shares of its size


def bed_rect(box, width, height, margin=BED_MARGIN):
    """The bed's view: `box` (x, y, w, h in fractions) with a small margin, inside the picture, not squared (the model
    stretches it to its size, as it was measured) -> (x0, y0, x1, y1) in pixels, or None when it would be almost the
    whole picture or too small to say anything."""
    if not box:
        return None
    x, y, w, h = (float(v) for v in box)
    x0, y0 = max(0, int((x - w * margin) * width)), max(0, int((y - h * margin) * height))
    x1, y1 = min(width, int((x + w * (1 + margin)) * width)), min(height, int((y + h * (1 + margin)) * height))
    if x1 - x0 < 32 or y1 - y0 < 32 or (x1 - x0) * (y1 - y0) > 0.92 * width * height:
        return None
    return x0, y0, x1, y1


def crop_rect(box, width, height, margin=CROP_MARGIN, minimum=CROP_MIN):
    """A square around `box` (x, y, w, h in fractions of the picture), with a margin, at least `minimum` of the picture's
    height and inside the picture -> (x0, y0, x1, y1) in pixels, or None."""
    if not box:
        return None
    x, y, w, h = (float(v) for v in box)
    side = max(w * width, h * height) * (1 + 2 * margin)
    side = int(min(max(side, minimum * height), width, height))
    if side < 16:
        return None
    cx, cy = (x + w / 2.0) * width, (y + h / 2.0) * height
    x0 = int(min(max(cx - side / 2.0, 0), width - side))
    y0 = int(min(max(cy - side / 2.0, 0), height - side))
    return x0, y0, x0 + side, y0 + side
EMPTY_BED_MIN_Z = 2.0  # 1.102: below this height (mm) a part can hardly be seen: «empty bed» is not trusted


def started_by_progress(progress, file_progress, minimum):
    """Has the print gone past `minimum` % (1.102)? `progress` is Klipper's display_status (the slicer's M73 when it sends
    it, else the file position), `file_progress` the file position. With M73 the slicer's figure decides: the start G-code
    (heating, mesh, purge) is often more than 1% of a short file, and before 1.102 the file position let the monitor start
    while the head was still moving over the empty bed."""
    with_m73 = abs(float(progress) - float(file_progress)) > 0.002
    if with_m73:
        return progress >= minimum / 100.0
    return progress >= minimum / 100.0 or file_progress >= minimum / 200.0


EMPTY_BED_MIN_CONFIDENCE = 85   # 1.121: «empty bed» needs this much at least, whatever the threshold of the other defects
EMPTY_BED_SMALL_MM = 20.0       # 1.121: a part whose longest side is shorter than this is too small to be judged missing


def largest_side(objects):
    """The longest side (mm) of the box of the biggest object of the print, or None when the objects are not known."""
    best = None
    for item in objects or []:
        points = item.get("polygon") or []
        if len(points) < 3:
            continue
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        side = max(max(xs) - min(xs), max(ys) - min(ys))
        best = side if best is None else max(best, side)
    return best


def empty_bed_doubt(z, with_reference, side, confidence, language="en", hidden=False):
    """Why «empty bed» is not trusted for this answer, or None when it is (1.121, before only the height counted).
    A part that came off and a part the camera cannot see look the same on ONE picture: the AI must see it gone, so
    the earlier picture is needed. A low or small part is hard to see at all; and the AI must be quite sure."""
    if hidden:
        return bt("The print head covers the part in this picture: «empty bed» is not trusted.", language)
    if z is not None and z < EMPTY_BED_MIN_Z:
        return bt("The print is still lower than {height} mm: the camera can hardly see it, «empty bed» is not trusted.", language, height="%g" % EMPTY_BED_MIN_Z)
    if not with_reference:
        return bt("With one picture the AI cannot tell a part that came off from one it cannot see: «empty bed» is not trusted.", language)
    if side is not None and side < EMPTY_BED_SMALL_MM:
        return bt("The part is smaller than {size} mm: too small for the camera to say it is gone, «empty bed» is not trusted.", language, size="%g" % EMPTY_BED_SMALL_MM)
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool) or confidence < EMPTY_BED_MIN_CONFIDENCE:
        return bt("The AI is not sure enough of an empty bed (it needs {threshold}%).", language, threshold=EMPTY_BED_MIN_CONFIDENCE)
    return None


def distrust_empty_bed(parsed, minimum, language="en", z=None, with_reference=True, side=None, hidden=False):
    """«Empty bed» is the most frequent false alarm: a first layer or a flat part is a film the camera hardly sees, a small
    or far part is a few pixels, the print head hides it... and the AI took it for an empty bed (1.102: a false CANCEL at
    76% of a 0.2 mm print). When empty_bed_doubt has a reason, the defect is set to not detected (`distrusted`), and a stop
    that rested on it alone becomes CONTINUE. The other defects stay as they are. -> (verdict, changed)"""
    if not isinstance(parsed, dict):
        return parsed, False
    empty = parsed.get("empty_bed")
    if not (isinstance(empty, dict) and empty.get("detected") is True):
        return parsed, False
    reason = empty_bed_doubt(z, with_reference, side, empty.get("confidence"), language, hidden)
    if reason is None:
        return parsed, False
    out = dict(parsed, empty_bed=dict(empty, detected=False, distrusted=True, why_distrusted=reason))
    action = normalize_action(parsed.get("action"))
    others = [v for k, v in out.items() if k in AI_DEFECT_KEYS and isinstance(v, dict) and v.get("detected") is True
              and isinstance(v.get("confidence"), (int, float)) and v.get("confidence") >= minimum]
    if action in ("PAUSE", "CANCEL") and not others:
        out["original_action"] = out.get("original_action") or action
        out["action"] = "CONTINUE"
        out["summary"] = reason + " " + str(parsed.get("summary", ""))
    return out, True


def part_hint(objects, z, picture_places=None):
    """One line for the AI about the part (1.121): how many objects, how big, how tall now, and where they are in the
    picture when the camera is calibrated. Without it the AI judged «empty bed» without knowing what to look for."""
    side = largest_side(objects)
    parts = []
    if objects and side is not None:
        parts.append("%d object(s) on the bed, the biggest about %.0f mm across" % (len(objects), side))
    if z is not None:
        parts.append("printed up to about %.1f mm high now" % z)
    if not parts:
        return ""
    text = "THE PART: " + "; ".join(parts) + "."
    if picture_places:
        names = []
        for u, v in picture_places[:4]:
            across = "left" if u < 0.36 else "right" if u > 0.64 else "middle"
            down = "top" if v < 0.36 else "bottom" if v > 0.64 else "middle"
            names.append("the %s %s" % (down, across) if across != down else "the middle")
        text += " In the picture it should be in " + ", ".join(dict.fromkeys(names)) + " (from the camera calibration)."
    if side is not None and side < EMPTY_BED_SMALL_MM or (z is not None and z < 5):
        text += " It is small or low: it may be only a few pixels, or hidden by the print head."
    return text


def confirm_stop(first, second, language="en"):
    """A stop proposed by the AI holds only if a second look, AI_CONFIRM_DELAY_S later on a new picture, proposes a stop
    too (1.102): a real failure stays (spaghetti grows, a part stays off the bed), a reflection, a shadow or the head
    passing over do not. `second` None: the second look could not be made (an error of the service): the first stands,
    so a real failure is never let go for that. -> the verdict that counts."""
    if second is None:
        return dict(first, confirmed=None)
    if normalize_action(second.get("action")) in ("PAUSE", "CANCEL"):
        out = dict(first, confirmed=True)
        if normalize_action(second.get("action")) == "PAUSE" and normalize_action(first.get("action")) == "CANCEL":
            out["action"] = "PAUSE"  # the milder of the two
        return out
    out = dict(first, confirmed=False, original_action=first.get("original_action") or normalize_action(first.get("action")), action="CONTINUE")
    out["summary"] = bt("Not confirmed: {seconds} s later, on a new picture, the AI sees no problem.", language, seconds=AI_CONFIRM_DELAY_S) + " " + str(second.get("summary") or "")
    return out


def _retry_after_s(response):
    """How long an AI service that answered 429 asks to wait, in seconds (Retry-After, or "try again in 20s" in the text)."""
    try:
        header = response.headers.get("retry-after")
        if header:
            return max(0.0, float(header))
    except (TypeError, ValueError):
        pass
    match = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", response.text or "")
    if match:
        return int(match.group(1) or 0) * 60 + float(match.group(2))
    return None


_ai_error_detail = ai_services.error_detail  # the service's own words about an error (1.26.1)


def record_alert(event, image_path=None, reference_path=None):
    """Adds an event to <data>/alerts/history.jsonl and copies the pictures next to it. Must never make the monitor fail."""
    try:
        with _history_lock:
            os.makedirs(ALERT_HISTORY_DIR, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            event = dict(event, time=time.strftime("%Y-%m-%d %H:%M:%S"), id=stamp)
            for key, path, suffix in (("image", image_path, "now"), ("reference", reference_path, "before")):
                if path and os.path.isfile(path):
                    name = "%s-%s.jpg" % (stamp, suffix)
                    shutil.copyfile(path, os.path.join(ALERT_HISTORY_DIR, name))
                    event[key] = name
            try:
                # the recording of the print this alarm belongs to, if it is being recorded; it keeps its own copy of the
                # picture (1.26.1: the history keeps only the last ALERT_HISTORY_KEEP, the recording all of them)
                recorder.attach_alert(event, image_path)
            except Exception as error:
                print(f"[RECORDER] alert not linked: {error}")
            log = os.path.join(ALERT_HISTORY_DIR, "history.jsonl")
            lines = []
            try:
                with open(log, encoding="utf-8") as fh:
                    lines = [l for l in fh.read().splitlines() if l.strip()]
            except OSError:
                pass
            lines.append(json.dumps(event, ensure_ascii=False))
            lines = lines[-ALERT_HISTORY_KEEP:]
            atomic.write_text(log, "\n".join(lines) + "\n")
            keep = set()
            for line in lines:
                try:
                    entry = json.loads(line)
                    keep.update(n for n in (entry.get("image"), entry.get("reference")) if n)
                except ValueError:
                    pass
            for name in os.listdir(ALERT_HISTORY_DIR):
                if name.endswith(".jpg") and name not in keep:
                    try:
                        os.remove(os.path.join(ALERT_HISTORY_DIR, name))
                    except OSError:
                        pass
            return event
    except Exception as error:
        print(f"[ALERTS] cannot write the alert history: {error}")
    return None


_ALERT_KEYS_1_1 = {"esito": "outcome", "osservazione": "observation", "con_foto_di_prima": "with_reference", "filtro": "filter",
                   "action_originale": "original_action"}   # history written by 1.1.x


def _english_alert(entry):
    if isinstance(entry, dict):
        for old, new in _ALERT_KEYS_1_1.items():
            if old in entry and new not in entry:
                entry[new] = entry.pop(old)
    return entry


def read_alert_history(limit=20):
    try:
        with open(os.path.join(ALERT_HISTORY_DIR, "history.jsonl"), encoding="utf-8") as fh:
            rows = []
            for line in fh.read().splitlines():
                try:
                    rows.append(_english_alert(json.loads(line)))
                except ValueError:
                    pass
        return rows[-limit:][::-1]
    except OSError:
        return []


# The pictures on their way to the AI (now, before, the second look), until record_alert() copies them into the history.
# In the data folder, which only the service user can read (they were in /tmp, open to every user, before the 1.116 review).
ALERT_PENDING_DIR = os.path.join(ALERT_HISTORY_DIR, "pending")


def prune_alert_images(keep=10, folder=None):
    """Keeps the last `keep` pictures on their way to the AI and removes the others (each is ~100 KB)."""
    try:
        files = sorted(glob.glob(os.path.join(folder or ALERT_PENDING_DIR, "klippeye_alert_*.jpg")), key=os.path.getmtime, reverse=True)
    except OSError:
        return
    for old in files[keep:]:
        try:
            os.remove(old)
        except OSError:
            pass


def alert_picture_path(suffix=""):
    os.makedirs(ALERT_PENDING_DIR, exist_ok=True)
    return os.path.join(ALERT_PENDING_DIR, "klippeye_alert_%d%s.jpg" % (int(time.time()), "_" + suffix if suffix else ""))


def ai_jpeg(frame):
    """`frame` at the size the AI gets it, as JPEG bytes."""
    resized = cv2.resize(frame, (AI_IMAGE_WIDTH, AI_IMAGE_HEIGHT), interpolation=cv2.INTER_AREA)
    done, encoded = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), AI_IMAGE_QUALITY])
    if not done:
        raise ValueError("the picture could not be encoded")
    return encoded.tobytes()


def write_ai_picture(frame, path):
    with open(path, "wb") as handle:
        handle.write(ai_jpeg(frame))
    return path


PICTURE_MAX_BYTES = 6 * 1024 * 1024   # a camera's photo is 50 KB to a few MB


def fetch_picture(url, timeout=4):
    """1.148.0: one photo from a snapshot address, never a stream. `timeout` counts each read, not the whole answer, so an
    MJPEG stream (the address most camera pages show) never returned and filled the RAM. A stream is refused by its type,
    and any answer is read in pieces up to a size and a total time. -> (ok, status_code, headers, content) like requests;
    raises requests.RequestException."""
    deadline = time.time() + 2 * timeout
    with requests.get(url, timeout=timeout, stream=True) as answer:
        if answer.headers.get("Content-Type", "").lower().startswith("multipart/"):
            raise requests.RequestException("this is a video stream, not a photo address")
        pieces, size = [], 0
        for piece in answer.iter_content(65536):
            pieces.append(piece)
            size += len(piece)
            if size > PICTURE_MAX_BYTES or time.time() > deadline:
                raise requests.RequestException("the answer does not end: this is not a photo address")
        return SimpleNamespace(ok=answer.ok, status_code=answer.status_code, headers=answer.headers, content=b"".join(pieces))


def camera_frame(timeout=5):
    """A picture from the camera, decoded (None when the camera does not answer with one)."""
    answer = fetch_picture(snapshot_url(), timeout)
    if not answer.ok or len(answer.content) < 1000:
        return None
    return cv2.imdecode(np.frombuffer(answer.content, np.uint8), cv2.IMREAD_COLOR)


def real_print_check(status, min_progress, hotend_tol, warmup):
    """Has the real print started (not the heating, the mesh, the purge)? -> (started, [what is still missing, notes]).
    `status`: Klipper's print_stats, display_status, virtual_sdcard, extruder, heater_bed, toolhead."""
    stats, sd = status.get("print_stats") or {}, status.get("virtual_sdcard") or {}
    extruder, bed = status.get("extruder") or {}, status.get("heater_bed") or {}
    progress = (status.get("display_status") or {}).get("progress") or 0  # 0-1
    file_size = sd.get("file_size") or 0
    file_progress = (sd.get("file_position") or 0) / file_size if file_size > 0 else 0
    duration = stats.get("total_duration") or 0
    started, reasons = True, []
    if not started_by_progress(progress, file_progress, min_progress):
        started = False
        reasons.append("progress %.1f%% <%g%%" % (progress * 100, min_progress))
    temperature, target = extruder.get("temperature") or 0, extruder.get("target") or 0
    if target > 0 and abs(temperature - target) > hotend_tol:
        started = False
        reasons.append("hotend %.0f/%.0fC not at temperature" % (temperature, target))
    if (bed.get("target") or 0) > 0 and abs((bed.get("temperature") or 0) - bed["target"]) > 10:
        reasons.append("bed %.0f/%.0fC not at temperature" % (bed.get("temperature") or 0, bed["target"]))  # written down, it does not block
    if duration < warmup:  # 90 s by default: heating and the mesh often take less than a minute
        started = False
        reasons.append("duration %.0fs <%ss" % (duration, warmup))
    position = (status.get("toolhead") or {}).get("position") or []
    if len(position) >= 3 and isinstance(position[2], (int, float)) and position[2] > 15:
        reasons.append("Z=%.1fmm high (mesh?)" % position[2])  # written down too
    return started, reasons


AI_DEFECT_KEYS = ("spaghetti", "empty_bed", "layer_shift", "warping")


def normalize_action(value):
    """The AI's advice as CONTINUE / PAUSE / CANCEL, also when written the Italian way (CONTINUA / PAUSA / CANCELLA,
    releases before 1.6.0 and answers in Italian); "" when there is none."""
    text = str(value or "").upper()
    # 1.149.0: the first word only: a copied template («CONTINUE|PAUSE|CANCEL») or a negation («PAUSE (do not cancel)») is no stop
    word = re.match(r"\W*(CANCEL|PAUS|CONTIN)", text)
    if word:
        return {"CANCEL": "CANCEL", "PAUS": "PAUSE"}.get(word.group(1), "CONTINUE")
    return "CONTINUE" if text.strip() else ""


def build_ai_prompt(score, state, filename, progress, hotend, ref_age=None, language="en", local=None, part=""):
    """The text for the AI: neutral (it does not say "it is spaghetti"), it explains what the camera sees, what a defect is
    and what is not, and asks to describe before deciding. The free texts come back in `language`. `local` (1.106): the
    local model's rating and why the AI is asked ({"score": %, "why": "motion+local" | "local_sure" | "local_doubt"}).
    `part` (1.121): the line of part_hint about the size and the place of the part."""
    if local and local.get("score") is not None and local.get("why") in ("local_sure", "local_doubt"):
        noticed = ("A small image model on the printer rates this picture %.0f%% likely to show a failed print (it can be wrong both ways). "
                   "We do NOT know whether there is a problem." % local["score"])
    else:
        noticed = ("The local check noticed a change that stays in the picture (score %s%%), but it is usually harmless: print head, the part growing, "
                   "shadows, reflections. We do NOT know whether there is a problem." % score)
        if local and local.get("score") is not None:
            noticed += " A small image model on the printer rates the picture %.0f%% likely to show a failed print (it can be wrong both ways)." % local["score"]
    pictures = ("I am sending TWO pictures: the first is BEFORE (about %d seconds ago), the second is NOW. Compare them: what counts is what changed and stays." % (ref_age or 0)
                if ref_age is not None else "I am sending ONE picture (now).")
    return f"""You are watching a 3D print (a Klipper printer). The camera is fixed: the print head, its cables and parts of the gantry may appear in the picture.

{noticed}

{pictures}

TELEMETRY: state {state}; file {filename}; progress {progress:.1f}%; nozzle {hotend:.0f} C.
{part}

REAL PROBLEMS (only if you see them clearly):
- spaghetti: tangled filament or filament detached from the part, strands in the air, a nest on the bed or around the nozzle;
- part detached from the bed, moved or fallen;
- layer shift (the part has a sharp sideways step);
- obvious warping (corners lifted from the bed);
- empty bed (the part came off): ONLY when the part is clearly visible in the BEFORE picture and missing or moved in the NOW picture. A part you cannot see is NOT an empty bed: it may be small, low, far, out of the picture or behind the print head. With one picture, never report an empty bed.

NOT PROBLEMS: the print head and its wiring, the gantry, skirt, brim and purge line, supports, visible infill, the part rising layer after layer, reflections, shadows, thin hairs (stringing).

How to proceed: 1) describe in one sentence what you see; 2) report a defect only if it is obvious; when in doubt the answer is CONTINUE. Confidence is the probability in % that the defect is real: below 50 if you are not sure.

Write "observation", "note" and "summary" in {LANGUAGE_NAMES.get(language, "English")}; keep the keys and the action words in English.

Answer ONLY with valid JSON:
{{
  "observation": "what you see, one sentence",
  "spaghetti": {{"detected": true/false, "confidence": 0-100, "note": "detail"}},
  "empty_bed": {{"detected": true/false, "confidence": 0-100}},
  "layer_shift": {{"detected": true/false, "confidence": 0-100}},
  "warping": {{"detected": true/false, "confidence": 0-100}},
  "action": "CONTINUE|PAUSE|CANCEL",
  "summary": "short sentence, at most 20 words"
}}
"""


def apply_min_confidence(parsed, minimum, language="en"):
    """If the AI suggests PAUSE/CANCEL but no defect has the minimum confidence, the verdict becomes CONTINUE (the original
    stays written in "original_action"). -> (verdict, downgraded)"""
    action = normalize_action(parsed.get("action"))
    if minimum <= 0 or action not in ("PAUSE", "CANCEL"):
        return parsed, False
    defects = [v for k, v in parsed.items() if k in AI_DEFECT_KEYS and isinstance(v, dict)]
    if not defects:
        return parsed, False  # an answer without details cannot be filtered
    for d in defects:
        confidence = d.get("confidence")
        if d.get("detected") is True and isinstance(confidence, (int, float)) and not isinstance(confidence, bool) and confidence >= minimum:
            return parsed, False
    out = dict(parsed)
    out["original_action"] = action
    out["action"] = "CONTINUE"
    out["summary"] = bt("No defect is sure enough (threshold {threshold}%).", language, threshold=minimum) + " " + str(parsed.get("summary", ""))
    return out, True


class LightDetector(FrameJudge):
    """The live monitor: a thread that, while a real print runs, takes a camera picture every few seconds, has it judged
    (FrameJudge, monitor_core.py) and on a trigger saves the picture and asks the AI."""

    def __init__(self):
        FrameJudge.__init__(self)
        self.enabled = True  # AUTO-ENABLED
        self.running = False
        self.thread = None
        self.generation = 0  # every start() opens a new one: an old loop still asleep understands by itself that it must end
        self.last_ai_call = 0
        self._ai_busy = threading.Lock()   # 1.149.0: one AI analysis at a time (call_ai_analysis)
        self.print_real_at = None  # 1.132: when this print really started (the monitor's first check of it)
        self.local_state = {}  # 1.106: the local model's last look (score, when, runs of sure / doubtful looks, counts)
        self.local_vec = None  # 1.125: how the model described the picture of its last look (the view that counted)
        self.purge = None      # 1.125: {"before", "before_pos", "marks", "done", "share"} of this print
        self.ai_quota = {}  # 1.102/1.104: "service/model" -> the time its limit is used up until (429): not asked before
        self.last_alert_img_path = None
        self.last_analysis = None  # last AI result, formatted; None again at the start and at the end of every print (1.25)
        self.in_print = False  # a print (printing or paused) was running at the last look
        self.meta = {}  # what the printer was doing at the last round (layer, position, progress): goes with the recorded picture
        self.next_cool_frame = 0.0
        self.cpu_mark = None  # (wall time, process CPU time) at the start of the current measuring window
        self.check_ms = None
        self.zone = {}  # phase 4c: {"file", "source": "exclude_object" | "gcode" | None, "objects": [...], "why"}
        self.zone_reading = None  # the file whose G-code is being read for the zone
        self._zone_cache = (None, None)  # ((objects id, Z), masks)
        self.ask_waiting = None  # 1.123: when a question to the AI was put off because the toolhead hid the part

    def _measure(self, judge_seconds):
        """How heavy the monitor is: the time of one check (decoding + judging, averaged) and the CPU the whole backend used
        over the last minute, in % of one core. Both go to the status (/api/print/detector/status) and to the recording."""
        ms = judge_seconds * 1000.0
        self.check_ms = ms if self.check_ms is None else self.check_ms * 0.9 + ms * 0.1
        self.stats["check_ms"] = round(self.check_ms, 1)
        now, cpu = time.time(), sum(os.times()[:2])
        if self.cpu_mark is None:
            self.cpu_mark = (now, cpu)
        elif now - self.cpu_mark[0] >= 60:
            self.stats["cpu_percent"] = round(100.0 * (cpu - self.cpu_mark[1]) / (now - self.cpu_mark[0]), 1)
            self.cpu_mark = (now, cpu)
            recorder.note_cpu(self.check_ms, self.stats["cpu_percent"])

    def _follow_print(self, state):
        """A print starts or ends: the alarms of the print before are closed (1.25), so the dashboard's AI badge and the
        verdict on the page belong to this print only. They stay in the alert history and in the recordings."""
        printing = state in ("printing", "paused")
        if printing and not self.in_print:  # 1.124: the highest scores and the doubts belong to one print
            self.reset_peak()
            self.purge = None   # 1.125: each print has its purge
            self.stats["purge"] = None
            for key in ("peak", "doubt_until", "views", "best", "change_seen", "known", "known_looks"):
                self.local_state.pop(key, None)
            self._local_stats()
        if printing != self.in_print:
            if self.last_analysis is not None:
                print("[OPENCV] print %s: the last AI alarm is closed" % ("started" if printing else "ended"))
            self.last_analysis = None
            self.in_print = printing

    def _record_during_cooldown(self):
        """After an alarm the monitor rests, but the recording goes on (a replay with a shorter pause needs those pictures)."""
        now = time.time()
        if now < self.next_cool_frame or recorder.session is None:
            return
        self.next_cool_frame = now + self.check_interval
        try:
            frame = camera_frame(timeout=4)
            if frame is not None:
                recorder.add_frame(frame, now, dict(self.meta, score=None, trig=False, cool=True))
                reviews.add_frame(frame, now, self.meta)
        except Exception as error:
            print(f"[RECORDER] picture during the pause not taken: {error}")

    def _uses_calibration(self):
        return (self.machine_masks or self.expected_zone) and camera_cal.usable()

    def _position_now(self, key):
        """Klipper's live position of the toolhead into self.meta[key] (just before / just after the picture)."""
        try:
            status = moonraker_status("motion_report=live_position", timeout=2)
            live = (status.get("motion_report") or {}).get("live_position") or []
            self.meta[key] = [round(float(v), 1) for v in live[:3]] if len(live) >= 3 else self.meta.get(key)
        except Exception:
            if key == "live2":
                self.meta[key] = None

    def _machine_mask(self):
        """The machine mask of this check (phase 4b): the toolhead and the gantry where they were just before the picture
        and just after it (self.meta["live"], ["live2"]), and on the way between, at the size the monitor looks at.
        None without a usable calibration."""
        self.meta["masked"] = False
        if not self.machine_masks or not camera_cal.usable():
            return None
        try:
            mask = camera_cal.monitor_mask([self.meta.get("live"), self.meta.get("live2")], OPENCV_WIDTH // 2, OPENCV_HEIGHT // 2)
        except Exception as error:
            print(f"[OPENCV] machine mask not made: {error}")
            return None
        self.meta["masked"] = mask is not None
        return mask

    def _update_zone(self, filename, exclude):
        """Where the objects of this print are (phase 4c, print_zone.py): Klipper's exclude_object when the slicer labels
        them, otherwise the G-code of the print, read once in the background."""
        objects = print_zone.objects_from_exclude((exclude or {}).get("objects"))
        if objects:
            if self.zone.get("source") != "exclude_object" or self.zone.get("objects") != objects:
                self.zone = {"file": filename, "source": "exclude_object", "objects": objects}
                recorder.note_zone(self.zone)
            return
        if not filename or self.zone.get("file") == filename or self.zone_reading == filename:
            return
        self.zone_reading = filename

        def read():
            try:
                with requests.get(f"{MOONRAKER_URL}/server/files/gcodes/" + urllib.parse.quote(filename), timeout=60, stream=True) as r:
                    r.raise_for_status()
                    found = print_zone.objects_from_gcode(r.iter_lines(decode_unicode=True))
                zone = {"file": filename, "source": "gcode" if found else None, "objects": found, "why": "" if found else "the G-code extrudes nothing"}
            except Exception as error:
                zone = {"file": filename, "source": None, "objects": [], "why": str(error)[:200]}
            if self.zone_reading == filename:
                self.zone = zone
                self.zone_reading = None
                recorder.note_zone(zone)
                print(f"[OPENCV] expected zone of {filename}: {len(zone['objects'])} object(s) from {zone['source'] or 'nothing'}")
        threading.Thread(target=read, name="print-zone", daemon=True).start()

    def _zone_masks(self):
        """(watched, expected) pictures of this check, or None (the outer band, as before)."""
        self.meta["zone"] = False
        objects = self.zone.get("objects")
        position = self.meta.get("live") or self.meta.get("pos")
        if not self.expected_zone or not objects or not position:
            self.stats["zone"] = None
            return None
        key = (id(objects), round(float(position[2]), 1))
        if self._zone_cache[0] != key:
            try:
                self._zone_cache = (key, camera_cal.zone_masks(objects, float(position[2]), OPENCV_WIDTH // 2, OPENCV_HEIGHT // 2))
            except Exception as error:
                print(f"[OPENCV] expected zone not made: {error}")
                self._zone_cache = (key, None)
        zone = self._zone_cache[1]
        self.meta["zone"] = zone is not None
        self.stats["zone"] = self.zone.get("source") if zone is not None else None
        return zone

    def start(self):
        if not HAS_CV2:
            print("[OPENCV] Cannot start: cv2 missing")
            return
        if self.running:
            return
        self.enabled = True
        self.running = True
        self.generation += 1
        self.thread = threading.Thread(target=self.loop, args=(self.generation,), daemon=True)
        self.thread.start()
        print("[OPENCV] Light detector started")

    def stop(self):
        self.enabled = False
        self.running = False
        self.generation += 1
        self.stats["status"] = "stopped"
        print("[OPENCV] Light detector stopped")

    def _nap(self, generation, seconds):
        """Sleeps `seconds` but wakes up at once when the detector was stopped or restarted: an old loop does not linger."""
        end = time.time() + seconds
        while time.time() < end and self.running and generation == self.generation:
            time.sleep(min(0.1, max(0.0, end - time.time())))

    def loop(self, generation=None):
        if generation is None:
            generation = self.generation
        while self.running and generation == self.generation:
            try:
                if not HAS_CV2:
                    self.stats["status"] = "cv2 not installed"
                    self._nap(generation, 5)
                    continue
                if not self.enabled:
                    self._nap(generation, 1)
                    continue
                # Cooldown check
                if time.time() < self.cooldown_until:
                    self.stats["status"] = f"cooldown {int(self.cooldown_until - time.time())}s"
                    self._record_during_cooldown()
                    self._nap(generation, 1)
                    continue
                # is a print running, and has it really started?
                try:
                    status = moonraker_status("print_stats&extruder&display_status&virtual_sdcard&toolhead&heater_bed&motion_report=live_position&exclude_object=objects")
                    ps = status.get("print_stats") or {}
                    state = ps.get("state", "")
                    self._follow_print(state)
                    recorder.observe(state, ps.get("filename", ""), time.time(), backend_config.snapshot())
                    reviews.observe(state, ps.get("filename", ""), time.time())  # 1.103: «how did it go?» at the end
                    if camera_cal.maybe_check():  # has the camera moved since its calibration? (every 10 minutes)
                        _view_changed()   # 1.156.0: a correction changes where the bed is in the picture

                    if state != "printing":
                        self._reset_reference()  # a new print starts with a new background
                        if state != "paused":
                            self.zone, self.zone_reading = {}, None  # the next print has its own objects
                            self.print_real_at = None
                        self.stats["status"] = f"idle (state={state})"
                        self.stats["real_print_started"] = False
                        self.stats["real_print_reason"] = f"state={state}"
                        self._nap(generation, 5)
                        continue

                    real_started, reasons = real_print_check(status, self.min_progress, self.hotend_tol, self.warmup)
                    progress = (status.get("display_status") or {}).get("progress") or 0  # 0-1
                    v_sd = status.get("virtual_sdcard") or {}
                    self.stats["real_print_started"] = real_started
                    info = ps.get("info") or {}
                    position = (status.get("toolhead") or {}).get("position") or []
                    live = (status.get("motion_report") or {}).get("live_position") or []
                    self.meta = {"layer": info.get("current_layer"), "layers": info.get("total_layer"),
                                 "pos": [round(float(v), 1) for v in position[:3]] if len(position) >= 3 else None,
                                 "live": [round(float(v), 1) for v in live[:3]] if len(live) >= 3 else None,  # where the toolhead really is (phase 4: masks)
                                 "progress": round(float(progress) * 100, 1)}
                    self.stats["real_print_reason"] = "; ".join(reasons) if reasons else "ok - real print"
                    if self.expected_zone and camera_cal.usable():
                        self._update_zone(ps.get("filename", ""), status.get("exclude_object"))
                    self.stats["progress"] = progress
                    self.stats["file_progress"] = (v_sd.get("file_position") or 0) / v_sd["file_size"] if (v_sd.get("file_size") or 0) > 0 else 0
                    self.stats["total_duration"] = ps.get("total_duration") or 0

                    if not real_started:
                        self._purge_before(live or position)   # 1.125: the empty bed, to find the purge later
                        self.stats["status"] = f"heating/mesh - waiting for the real print ({'; '.join(reasons)[:80]})"
                        self._nap(generation, 3)
                        continue

                    if self.print_real_at is None:
                        self.print_real_at = time.time()

                except Exception as e:
                    print(f"[DETECTOR] real_print check err: {e}")
                    if isinstance(e, requests.RequestException):
                        self.stats["status"] = "Moonraker does not answer"   # 1.148.0
                    self._nap(generation, 3)
                    continue

                # the camera's picture
                try:
                    calibrated = self._uses_calibration()
                    if calibrated:
                        self._position_now("live")  # where the toolhead is right before the picture...
                    r = fetch_picture(snapshot_url(), 4)
                    if calibrated:
                        self._position_now("live2")  # ...and right after it (it moves while the picture is taken)
                    if not r.ok or len(r.content) < 1000:
                        self.stats["status"] = "no picture from the camera"   # 1.148.0: the monitor says it is blind
                        self._nap(generation, 2)
                        continue
                    decode_started = time.time()
                    img_arr = np.frombuffer(r.content, np.uint8)
                    frame = cv2.imdecode(img_arr, cv2.IMREAD_COLOR)
                    decode_seconds = time.time() - decode_started
                    if frame is None:
                        self.stats["status"] = "no picture from the camera"
                        self._nap(generation, 2)
                        continue
                except Exception as e:
                    print(f"[OPENCV] snapshot fail: {e}")
                    self.stats["status"] = "no picture from the camera"
                    self._nap(generation, 3)
                    continue

                now = time.time()
                ignore = self._machine_mask()
                zone = self._zone_masks()
                self._purge_find(frame, zone)
                marks = (self.purge or {}).get("marks")
                ignore = monitor_core.prepare_check(ignore, marks)   # 1.125: the purge is no change for the motion detection either
                # 1.124: while the local model has a doubt, the motion detection raises an alarm sooner
                self.boost = bool(self.local_enabled and now < self.local_state.get("doubt_until", 0))
                self.stats["boost"] = self.boost
                score, triggered = self.judge(frame, r.content, now, ignore, zone)
                ask = self._local_look(frame, now, triggered)   # 1.106: the local model's opinion and whether to ask online
                ask = self._put_off_when_hidden(ask, now)        # 1.123: not while the toolhead hides the part
                recorder.add_frame(frame, now, dict(self.meta, score=None if score is None else round(score, 2), trig=triggered,
                                                    local=self.local_state.get("score") if self.local_state.get("at") == now else None))
                reviews.add_frame(frame, now, self.meta)  # a small picture a minute at most, for «how did it go?»
                self._measure(time.time() - now + decode_seconds)  # decoding, judging and (when on) recording
                if score is None and not ask:  # the comparison is not ready yet, or this check is to be ignored (light change)
                    self._nap(generation, self.check_interval)
                    continue

                if triggered:
                    recorder.note_trigger(now)
                if ask:
                    # the picture just judged goes to the AI, in the background (the loop does not wait)
                    try:
                        prune_alert_images(keep=20)  # now + before of the last alarms
                        full_path = write_ai_picture(frame, alert_picture_path())
                        self.last_alert_img_path = full_path
                        ref_path, ref_age = self._save_reference(full_path)
                        local = ({"score": self.local_state.get("score"), "why": self.local_state.get("why"), "vector": self.local_vec,
                                  "model": memory_version()} if self.local_state.get("at") == now else None)
                        threading.Thread(target=self.call_ai_analysis, args=(full_path, ref_path, ref_age), kwargs={"local": local}, daemon=True).start()
                    except Exception as e:
                        print(f"[OPENCV] save alert fail: {e}")

                self._nap(generation, self.check_interval)  # a check every 3 s by default (dashboard: Monitor thresholds > How often it looks at the camera)

            except Exception as e:
                print(f"[OPENCV] loop error: {e}")
                self._nap(generation, 3)

    def _local_stats(self):
        state = self.local_state
        self.stats["local"] = {k: state.get(k) for k in ("score", "checks", "filtered", "asked", "peak", "views", "best", "known", "known_looks")}

    def _part_box(self):
        """Where the printed objects are in the picture (x, y, w, h in fractions), from the camera calibration; or None."""
        try:
            objects, z = self.zone.get("objects"), self._height_now()
            known = camera_cal.bed_area()[0]
            if not objects or z is None or not known or not camera_cal.usable() or not camera_cal.saved:
                return None
            points = [p for polygon in print_zone.outlines(camera_cal.calibration(), objects, z, known[0], known[1])["expected"] for p in (polygon or [])]
            if not points:
                return None
            xs, ys = [min(max(p[0], 0.0), 1.0) for p in points], [min(max(p[1], 0.0), 1.0) for p in points]
            return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
        except Exception as error:  # a help only
            print("[LOCAL] where the part is: %s" % error)
            return None

    def _bed_box(self, z=None):
        """1.130: where the watched bed is in the picture (x, y, w, h in fractions: the bed and the space above it up to the
        nozzle, from the camera calibration), or None. z: the height (mm) to look up to; default the nozzle's now."""
        try:
            known = camera_cal.bed_area()[0]
            if not known or not camera_cal.usable() or not camera_cal.saved:
                return None
            z = self._height_now() if z is None else z
            points = [p for polygon in print_zone.outlines(camera_cal.calibration(), [], z if z is not None else 0.0, known[0], known[1])["watched"]
                      for p in (polygon or [])]
            if not points:
                return None
            xs, ys = [min(max(p[0], 0.0), 1.0) for p in points], [min(max(p[1], 0.0), 1.0) for p in points]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            return (min(xs), min(ys), w, h) if w > 0.05 and h > 0.05 else None
        except Exception as error:  # a help only
            print("[LOCAL] where the bed is: %s" % error)
            return None

    def local_views(self, frame, now=None):
        """The pictures the local model judges (1.124): the whole picture; with a calibrated camera, a closer look at the
        printed part; when the motion detection saw a change in the last minutes, a closer look at it.
        1.130: with a calibrated camera, the bed (and the space above it) instead of the whole picture: the frame, the
        cables and the toolhead around it look like tangles to the model, and the picture's highest view is the score.
        -> [(name, picture)]."""
        now = time.time() if now is None else now
        height, width = frame.shape[:2]
        bed = bed_rect(self._bed_box(), width, height)
        views = [("bed", frame[bed[1]:bed[3], bed[0]:bed[2]])] if bed else [("whole", frame)]
        for name, box in (("part", self._part_box()),
                          ("change", self.change_box if self.change_at is not None and now - self.change_at <= LOCAL_CHANGE_MEMORY_S else None)):
            rect = crop_rect(box, width, height)
            if rect and (rect[2] - rect[0]) < 0.95 * min(width, height) + 1:
                views.append((name, frame[rect[1]:rect[3], rect[0]:rect[2]]))
        return views

    def local_judge(self, frame, now=None, cover=True):
        """The local model on local_views(): -> (score 0..100: the highest view, {view: score}, the view that gave it)
        or None (no model, or it failed on every view)."""
        return self.local_look(frame, now, cover)[0]

    def local_look(self, frame, now=None, cover=True):
        """local_judge with the embedding of the view that counted: -> (result, vector). 1.144.0: returned, not kept in an
        attribute: a web request judging a picture must not change the vector the monitor's own look is about to use."""
        model = local_ai.model
        version = model.version if model is not None else None
        scores, vectors = {}, {}
        for name, picture in self.local_views(self._without_purge(frame) if cover else frame, now):
            result = local_ai.predict(picture)
            if result is None:
                continue
            scores[name] = round(personal.blend(result[0], result[1], version) * 100, 1)
            vectors[name] = result[1]
        if not scores:   # 1.148.0: no model, or it failed on every view (with a calibration the first view is not «whole»)
            return None, None
        best = max(scores, key=scores.get)
        return (scores[best], scores, best), vectors.get(best)

    def _without_purge(self, frame):
        """1.125: the picture with the marks of this print's purge covered by the empty bed (unchanged without marks)."""
        purge = self.purge or {}
        if purge.get("marks") is None or purge.get("before") is None:
            return frame
        try:
            return purge_marks.cover(cv2, np, frame, purge["before"], purge["marks"])
        except Exception as error:  # a help only
            print("[LOCAL] purge not covered: %s" % error)
            return frame

    def _purge_before(self, position):
        """1.125: the bed at the start of the print (heating: the purge not printed yet), once per print, with a usable
        calibration only (without it the part's first layer could not be told from a purge line)."""
        if self.purge is not None or not self.expected_zone or not camera_cal.usable():
            return
        self.purge = {"done": False}
        try:
            r = fetch_picture(snapshot_url(), 4)
            frame = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR) if r.ok else None
        except Exception:
            frame = None
        if frame is not None:
            self.purge.update(before=frame, before_pos=[round(float(v), 1) for v in position[:3]] if len(position or []) >= 3 else None)

    def _purge_find(self, frame, zone):
        """1.125: at the first check of the real print, the marks of the purge (purge_marks.py)."""
        purge = self.purge
        if not purge or purge.get("done") or purge.get("before") is None:
            return
        if zone is None:
            if not self.zone.get("objects"):
                return   # the objects are not known yet: the next check
            purge["done"] = True
            return
        purge["done"] = True
        try:
            machine = camera_cal.monitor_mask([p for p in (purge.get("before_pos"), self.meta.get("live"), self.meta.get("live2")) if p],
                                              OPENCV_WIDTH // 2, OPENCV_HEIGHT // 2)
            marks = purge_marks.find(cv2, np, purge["before"], frame, zone[0], zone[1], machine)
        except Exception as error:
            print("[OPENCV] purge marks not found: %s" % error)
            marks = None
        purge["marks"] = marks
        purge["share"] = round(purge_marks.share(np, marks, zone[0]) * 100, 2) if marks is not None else 0
        self.stats["purge"] = purge["share"] or None
        recorder.note_purge(marks)   # 1.148.0: the replay leaves them out too
        if marks is not None:
            print("[OPENCV] purge marks found: %.1f%% of the bed, hidden from the local model and the motion detection" % purge["share"])
        else:
            purge.pop("before", None)   # nothing to cover: the picture is not kept

    def _local_look(self, frame, now, triggered):
        """The local model (1.106). It looks at every alarm of the motion detection and by itself every local_every
        seconds; -> whether to ask the online AI now (the reason in self.local_state["why"]):
          an alarm of the motion detection: when the model is at least «in doubt» (or always, with local_filter off);
          by itself: two «sure» looks in a row, or three «in doubt» in a row.
        1.132: in the first LOCAL_WARMUP_S of the print, by itself only three «sure» looks in a row: the bed is still
        almost empty, with a first small layer under the toolhead, and the model took that for a failure (measured on
        labelled recordings: most of the times it asked by itself when the print was fine were in those minutes).
        Without a model (or switched off) only the motion detection decides, as before."""
        state = self.local_state
        # 1.124: a change the motion detection has just seen is judged at once, closer, without waiting for local_every
        # (a change that stays is seen again at every check: only a new one, or one in another place, is looked at at once)
        fresh = (self.change_at is not None and self.change_at >= now - 0.5 and now - state.get("at", 0) >= LOCAL_SOON_S
                 and not same_place(self.change_box, state.get("change_seen")))
        due = triggered or fresh or now >= state.get("next", 0)
        result, vector = self.local_look(frame, now) if (self.local_enabled and due) else (None, None)
        if result is None:
            state["why"] = "motion" if triggered and self.ai_online else None
            return bool(triggered) and self.ai_online
        score, views, best = result
        self.local_vec = vector   # the monitor's own look (the loop's thread only)
        if (fresh or triggered) and self.change_box is not None:
            state["change_seen"] = self.change_box
        state.update(score=score, views=views, best=best, at=now, next=now + self.local_every, checks=state.get("checks", 0) + 1,
                     peak=max(state.get("peak") or 0, score))
        sure, doubt = score >= self.local_sure, score >= self.local_doubt
        # 1.125: a scene already marked as a false alarm (by the person, or «fine» for the online AI) is no doubt
        known = false_memory.match(self.local_vec, score, memory_version(), now) if doubt else None
        state["known"] = {"source": known["source"], "score": known["score"]} if known else None
        if known:
            sure = doubt = False
            state["known_looks"] = state.get("known_looks", 0) + 1
        if doubt:
            state["doubt_until"] = now + LOCAL_BOOST_S
        state["sure_run"] = state.get("sure_run", 0) + 1 if sure else 0
        state["doubt_run"] = state.get("doubt_run", 0) + 1 if doubt else 0
        self._local_stats()
        if not self.ai_online:
            # 1.119: the local model alone (the online AI switched off): three sure looks in a row propose a pause
            if state["sure_run"] >= 3 and now >= self.cooldown_until:
                state["sure_run"] = state["doubt_run"] = 0
                self.cooldown_until = now + self.cooldown_sec
                self._local_verdict(score, frame)
            state["why"] = None
            return False
        why = None
        early = self.print_real_at is not None and now - self.print_real_at < LOCAL_WARMUP_S
        state["early"] = early
        if triggered:
            if doubt or not self.local_filter:
                why = "motion+local"
            else:
                state["filtered"] = state.get("filtered", 0) + 1
                print("[LOCAL] alarm of the motion detection, the local model gives %.0f%%: the online AI is not asked" % score)
        else:
            why = monitor_core.ask_rule(state["sure_run"], state["doubt_run"], early)
        if why and why != "motion+local" and now < self.cooldown_until:
            why = None   # resting after an alarm: the local model waits too
        if why == "local_sure" and not self._online_ai_usable():
            # 1.164.0 (owner, 1 Dec): no online AI can answer (no key, quota used up): the local model judges alone, as
            # when the online AI is off; three sure looks propose a pause and the automatic pause setting decides
            if state["sure_run"] >= 3:
                state["sure_run"] = state["doubt_run"] = 0
                self.cooldown_until = max(self.cooldown_until, now + self.cooldown_sec)
                self._local_verdict(score, frame)
            state["why"] = None
            self._local_stats()
            return False
        if why:
            state["asked"] = state.get("asked", 0) + 1
            state["sure_run"] = state["doubt_run"] = 0
            if why != "motion+local":
                self.cooldown_until = max(self.cooldown_until, now + self.cooldown_sec)
        state["why"] = why
        self._local_stats()
        return bool(why)

    def _online_ai_usable(self):
        if not self.ai_online:
            return False
        try:
            return bool(self._free_targets(ai_services.resolve_chain(_read_ai_file(), "monitor", self.ai_model)))
        except ai_services.AiError:
            return False

    def _local_verdict(self, score, frame):
        """The local model is sure and no online AI can answer or the online AI is switched off: a pause
        proposed by the local model alone, as the AI's verdicts are (the notifier and the automatic pause act on it)."""
        language = shared_language()
        if self.ai_online:
            summary = bt("The local model is sure there is a failure ({score}%) and no online AI can answer: check the print.", language, score="%.0f" % score)
        else:
            summary = bt("The local model is sure there is a failure ({score}%): check the print.", language, score="%.0f" % score)
        try:
            path = write_ai_picture(frame, alert_picture_path("local"))
        except Exception:
            path = None
        verdict = {"action": "PAUSE", "summary": summary, "observation": summary, "local_only": True,
                   "local_reason": "unavailable" if self.ai_online else "off",  # 1.141.0: the notifier acts on it only for these two reasons
                   "spaghetti": {"detected": True, "confidence": int(score)}}
        self.last_analysis = {"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "model": "local:" + ((local_ai.model and local_ai.model.version) or ""),
                              "progress": (self.meta or {}).get("progress"), "analysis": verdict, "raw": ""}
        recorded = record_alert({"outcome": "local model", "action": "PAUSE", "confidence": int(score), "summary": summary,
                                 "model": self.last_analysis["model"], "local_score": score, "trigger": "local_alone"}, path, None) if path else None
        if recorded:
            self.last_analysis["alert_id"] = recorded.get("id")
            self.last_analysis["image"] = recorded.get("image")
        self.stats["status"] = "local model: PAUSE proposed (%.0f%%)%s" % (score, ", no online AI" if self.ai_online else "")
        print("[LOCAL] sure (%.0f%%), no online AI: a pause proposed by the local model" % score)

    def _save_reference(self, now_path):
        """The "before" picture for the AI: the oldest of the background ones (~reference_seconds ago). -> (path, age in seconds) or (None, None)."""
        if not (self.ai_send_reference and self.persistent_filter and self.ref_jpegs):
            return None, None
        try:
            taken, raw = self.ref_jpegs[0]
            frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                return None, None
            return write_ai_picture(frame, now_path[:-4] + "_before.jpg"), int(time.time() - taken)
        except Exception as error:
            print(f"[OPENCV] earlier picture not saved: {error}")
            return None, None

    def _ai_picture(self, suffix):
        """A new camera picture, sized as the AI gets them, saved for the AI (1.102: the second look). -> path or None."""
        try:
            frame = camera_frame()
            return write_ai_picture(frame, alert_picture_path(suffix)) if frame is not None else None
        except Exception as error:
            print(f"[OPENCV] picture for the second look not taken: {error}")
            return None

    def _part_hidden(self):
        """How much of the printed part the toolhead and the gantry hide in the picture now (0..1), from the camera
        calibration, the objects of the print and where the toolhead is. None when it cannot be known (no calibration,
        no objects, no position, a part too small to measure)."""
        try:
            objects, z, position = self.zone.get("objects"), self._height_now(), (self.meta or {}).get("live")
            if not objects or z is None or not position or not camera_cal.usable() or not camera_cal.saved:
                return None
            width, height = OPENCV_WIDTH // 4, OPENCV_HEIGHT // 4
            head = camera_cal.monitor_mask([position], width, height)
            part = print_zone.part_mask(cv2, np, camera_cal.calibration(), objects, z, width, height)
            area = cv2.countNonZero(part)
            if head is None or area < 12:
                return None
            if head.shape != part.shape:
                head = cv2.resize(head, (width, height), interpolation=cv2.INTER_NEAREST)
            return cv2.countNonZero(cv2.bitwise_and(head, part)) / float(area)
        except Exception as error:  # a help only: never in the way of the monitor
            print("[OPENCV] is the part hidden by the toolhead: %s" % error)
            return None

    def _hides_part(self):
        hidden = self._part_hidden()
        return hidden is not None and hidden >= PART_HIDDEN

    def _put_off_when_hidden(self, ask, now):
        """1.123: a question for the online AI while the toolhead hides the part is put off (the AI would see an empty
        bed, and the call is spent for nothing) and asked at the first round the part shows again, within HIDDEN_WAIT_S.
        -> whether to ask now."""
        if not self.ai_online:
            return ask
        if ask:
            if self._hides_part():
                self.ask_waiting = self.ask_waiting or now
                # 1.132.4: the rest starts when the question goes: during it the loop does not look, the question would be lost
                self.cooldown_until = min(self.cooldown_until, now)
                self.stats["ai_put_off"] = self.stats.get("ai_put_off", 0) + 1
                self.stats["status"] = "the toolhead hides the part: the AI is asked when it moves"
                return False
            self.ask_waiting = None
            return True
        if self.ask_waiting is not None:
            if now - self.ask_waiting > HIDDEN_WAIT_S:
                self.ask_waiting = None
            elif not self._hides_part():
                self.ask_waiting = None
                self.cooldown_until = max(self.cooldown_until, now + self.cooldown_sec)
                return True
        return False

    def _part_places(self, objects, z):
        """Where the objects are in the picture (centres, fractions 0..1), when the camera is calibrated; else None."""
        try:
            known = camera_cal.bed_area()[0]
            if not objects or z is None or not known or not camera_cal.usable() or not camera_cal.saved:
                return None
            places = []
            for polygon in print_zone.outlines(camera_cal.calibration(), objects, z, known[0], known[1])["expected"]:
                if polygon:
                    places.append((sum(p[0] for p in polygon) / len(polygon), sum(p[1] for p in polygon) / len(polygon)))
            return places or None
        except Exception as error:  # a hint only: never in the way of the question
            print("[OPENCV] where the part is in the picture: %s" % error)
            return None

    def _height_now(self):
        """The nozzle's height (mm) at the last round, or None."""
        for key in ("live", "pos"):
            value = (self.meta or {}).get(key)
            if isinstance(value, list) and len(value) >= 3 and isinstance(value[2], (int, float)):
                return float(value[2])
        return None

    def _ask_ai(self, target, *args, **kwargs):
        """One question to the AI (see _ask_ai_once). 1.149.0: whatever goes wrong inside (a 200 that is a web page, a
        retry after a 429 that fails) is an answer of {"ok": False}: the chain goes on and the analysis is never lost."""
        try:
            return self._ask_ai_once(target, *args, **kwargs)
        except Exception as error:
            print(f"[OPENCV] {target['name']}: the question failed: {error}")
            return {"ok": False, "status": 0, "error": "%s: %s" % (target["name"], str(error)[:200])}

    def _ask_ai_once(self, target, img_path, ref_path, ref_age, score, state, filename, progress, temp_h, language, local=None):
        """One question to the AI about a picture (and the one before it, if any).
        -> {"ok": True, "parsed": dict | None, "answer": text, "with_reference": bool} or {"ok": False, "status", "error"}."""
        def read(path):
            if path and os.path.exists(path):
                with open(path, "rb") as f:
                    return base64.b64encode(f.read()).decode("ascii")
            return None
        img_b64, ref_b64 = read(img_path), read(ref_path)
        if not img_b64:
            return {"ok": False, "status": 0, "error": "picture not found"}
        objects, z = self.zone.get("objects"), self._height_now()
        part = part_hint(objects, z, self._part_places(objects, z))
        hidden = self._hides_part()
        if hidden:
            part += " The print head is in front of the part in this picture: it may hide it."

        def ask(with_reference):
            prompt = build_ai_prompt(score, state, filename, progress, temp_h, ref_age if with_reference else None, language, local, part)
            content = [{"type": "text", "text": prompt}]
            for b64 in ([ref_b64, img_b64] if with_reference else [img_b64]):
                content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
            return ai_services.chat(target, [
                {"role": "system", "content": "You are a careful 3D printing expert: you report a defect only when you see it clearly. Answer ONLY with valid JSON as asked."},
                {"role": "user", "content": content},
            ], temperature=0.1, max_tokens=900, json_mode=True, timeout=40)

        used_reference = bool(ref_b64)
        quota_key = target["provider"] + "/" + target["model"]
        try:
            r = ask(used_reference)
        except requests.RequestException as error:   # 1.104: down, too slow: the next service of the chain is asked
            print(f"[OPENCV] {target['name']} does not answer: {error}")
            return {"ok": False, "status": 0, "error": "%s: %s" % (target["name"], str(error)[:200])}
        if r.status_code == 429:
            # 1.26.1: too many requests (the limits of the AI service's plan, per minute or per day). A short wait asked
            # by the service: wait it and ask once more; a long one (daily limit): give up, and (1.102) leave the AI
            # alone until then, instead of asking at every alarm (one print used to fill the alarm list with these)
            wait = _retry_after_s(r)
            if wait is not None and wait <= AI_RATE_RETRY_MAX_S:
                print(f"[OPENCV] the AI service asks to wait {wait:.0f}s (429): asking again")
                time.sleep(wait + 1)
                r = ask(used_reference)
            else:
                self.ai_quota[quota_key] = time.time() + (wait if wait is not None else AI_QUOTA_PAUSE_S)
                print("[OPENCV] %s: the limit is used up, not asked again until %s" % (quota_key, time.strftime("%H:%M", time.localtime(self.ai_quota[quota_key]))))
        if not r.ok and used_reference and r.status_code in (400, 413, 422):
            # some services/models accept one picture only (or have a data limit): try again with the current picture only
            print(f"[OPENCV] the AI refused two pictures ({r.status_code}): trying with one")
            used_reference = False
            try:
                r = ask(False)
            except requests.RequestException as error:
                return {"ok": False, "status": 0, "error": "%s: %s" % (target["name"], str(error)[:200])}
        if not r.ok:
            print(f"[OPENCV] IA error {r.status_code}: {r.text[:500]}")
            return {"ok": False, "status": r.status_code, "error": ai_services.error_detail(r)}
        answer = ai_services.answer_text(r)
        print(f"[OPENCV] AI answer: {answer[:500]}")
        parsed = None
        try:
            parsed = json.loads(answer)
            if isinstance(parsed, dict) and "spaghetti" not in parsed:
                for v in parsed.values():  # sometimes the answer is inside another object
                    if isinstance(v, dict) and "spaghetti" in v:
                        parsed = v
                        break
        except Exception:
            try:
                m = re.search(r'\{[\s\S]*"spaghetti"[\s\S]*\}', answer)
                if m:
                    parsed = json.loads(m.group(0))
            except Exception:
                parsed = None
        if not isinstance(parsed, dict):
            parsed = None
        else:
            parsed = dict(parsed, action=normalize_action(parsed.get("action")) or "CONTINUE")
            if "observation" not in parsed and "osservazione" in parsed:  # an answer the old way
                parsed["observation"] = parsed.pop("osservazione")
            parsed, _ = apply_min_confidence(parsed, self.ai_min_confidence, language)
            parsed, _ = distrust_empty_bed(parsed, self.ai_min_confidence, language, z=z, with_reference=used_reference, side=largest_side(objects), hidden=hidden)
        return {"ok": True, "parsed": parsed, "answer": answer, "with_reference": used_reference}

    def _local_on_file(self, path):
        """The local model's score (0..100) of a saved picture, or None (no model, switched off, not readable)."""
        if not self.local_enabled or local_ai.model is None or not path:
            return None
        try:
            frame = cv2.imread(path)
            result = self.local_judge(frame) if frame is not None else None
            return result[0] if result else None
        except Exception as error:  # a help only
            print("[LOCAL] the picture of the second look not judged: %s" % error)
            return None

    def _free_targets(self, chain, now=None):
        """The services of the chain whose limit is not used up (1.104)."""
        now = time.time() if now is None else now
        return [t for t in chain if self.ai_quota.get(t["provider"] + "/" + t["model"], 0) <= now]

    def _ask_chain(self, chain, *args):
        """Asks the services of `chain` in order until one answers (1.104: its limit used up, down, a key refused: the next
        one). -> (result, target that answered or the last asked, [errors of those that did not])."""
        errors = []
        result, target = {"ok": False, "status": 0, "error": "no AI service"}, None
        unreadable = None
        for target in chain:
            if self.ai_quota.get(target["provider"] + "/" + target["model"], 0) > time.time():
                continue
            result = self._ask_ai(target, *args)
            if result["ok"] and result["parsed"] is not None:
                return result, target, errors
            if result["ok"]:   # 1.149.0: an answer that cannot be read is no answer: the next service is asked
                unreadable = unreadable or (result, target)
                result = dict(result, status=200, error="answer not readable")
            errors.append({"service": target["name"], "model": target["model"], "status": result["status"], "error": result["error"]})
            print(f"[OPENCV] {target['name']} / {target['model']} could not answer ({result['status']}): the next service")
        if unreadable:   # none gave a verdict, and one of them did answer: the history says its answer was not readable
            return unreadable[0], unreadable[1], errors
        return result, target, errors

    def call_ai_analysis(self, *args, **kwargs):
        """One analysis at a time (1.149.0): an alarm that comes while one is running (a second look takes up to a minute,
        `ai_cooldown` can be 30 s) is covered by it, instead of a second paid question and a verdict that goes back."""
        if not self._ai_busy.acquire(blocking=False):
            print("[OPENCV] an AI analysis is already running: this alarm waits for its verdict")
            return
        try:
            self._analyse_with_ai(*args, **kwargs)
        finally:
            self._ai_busy.release()

    def _analyse_with_ai(self, img_path, ref_path=None, ref_age=None, local=None):
        """Asks the AI to look at the picture (and, if there is one, at how it was before) when the monitor triggers, with
        nobody involved. 1.102: a stop it proposes is looked at again AI_CONFIRM_DELAY_S later on a new picture, and
        holds only if that look proposes a stop too. 1.104: the services of the chain (the monitor's, then its backups)
        are asked in order until one answers; the second look asks another of them when there is one (second opinion)."""
        score = self.stats.get("last_score", 0)
        if not self.ai_online:  # switched off while the question was on its way: nothing leaves the Raspberry
            return
        try:
            now = time.time()
            try:
                ai_cfg = _read_ai_file()
                chain = ai_services.resolve_chain(ai_cfg, "monitor", self.ai_model)
            except ai_services.AiError:
                print("[OPENCV] No API key for the AI call")
                record_alert({"outcome": "skipped: no AI key", "score": score}, img_path, ref_path)
                return
            free = self._free_targets(chain, now)
            if not free:
                # every service's limit is used up (429): no question until the first is back, no alarm for each check
                back = time.strftime("%H:%M", time.localtime(min(self.ai_quota.get(t["provider"] + "/" + t["model"], now) for t in chain)))
                self.stats["status"] = f"AI: the service's limit is used up, back at {back}"
                print(f"[OPENCV] AI not asked: the limit of every service is used up until {back}")
                return
            if now - self.last_ai_call < self.ai_cooldown:
                # the AI is resting (pause between two analyses): this alarm is not lost, the monitor rests until the AI can
                # look again and then checks afresh (before 1.19 the alarm was written as "skipped" and the monitor rested
                # its own pause on top: a real failure could wait three or four minutes for its analysis)
                free_at = min(self.last_ai_call, now) + self.ai_cooldown   # a clock that went back cannot freeze the monitor
                self.cooldown_until = max(self.cooldown_until, free_at)
                print(f"[OPENCV] AI resting, the monitor waits {int(free_at - now)}s and looks again")
                return
            self.last_ai_call = now
            print(f"[OPENCV] calling the AI for {img_path}")
            if not os.path.exists(img_path):
                print(f"[OPENCV] picture not found {img_path}")
                return

            telemetry = {}
            try:
                telemetry = moonraker_status("print_stats&extruder&heater_bed&display_status&virtual_sdcard")
            except Exception:
                telemetry = {}
            print_stats = telemetry.get("print_stats", {})
            state = print_stats.get("state", "unknown")
            filename = print_stats.get("filename", "")
            progress = telemetry.get("display_status", {}).get("progress", 0) * 100
            temp_h = telemetry.get("extruder", {}).get("temperature", 0)

            language = shared_language()
            first, target, errors = self._ask_chain(free, img_path, ref_path, ref_age, score, state, filename, progress, temp_h, language, local)
            final_model = target["model"] if target else ""
            if not first["ok"]:
                record_alert({"outcome": f"AI error {first['status']}", "score": score, "model": final_model, "error": first["error"],
                              "tried": errors if len(errors) > 1 else None}, img_path, ref_path)
                return
            backup = target is not chain[0]
            parsed, answer, used_reference = first["parsed"], first["answer"], first["with_reference"]
            if parsed is None:
                # An answer that is not the JSON asked for says nothing about the print: it is written in the history
                # and no verdict comes of it. (Before the 1.116 review it counted as a PAUSE: the notifications said
                # «defects found», and the automatic pause could stop a good print for a badly written answer.)
                self.stats["status"] = "AI: the answer could not be read"
                record_alert({"outcome": "AI answer not readable", "score": score, "model": final_model, "summary": answer[:200]}, img_path, ref_path)
                return

            confirm = None
            if parsed.get("action") in ("PAUSE", "CANCEL"):
                # 1.102: the second look. The dashboard and the notifications hear nothing until it is done.
                self.stats["status"] = "AI: a problem is being checked again"
                print(f"[OPENCV] the AI proposes {parsed.get('action')}: looking again in {AI_CONFIRM_DELAY_S}s")
                time.sleep(AI_CONFIRM_DELAY_S)
                waited = 0
                while waited < CONFIRM_HIDDEN_WAIT_S and self._hides_part():  # 1.123: not on a picture where the part is hidden
                    time.sleep(3)
                    waited += 3
                second = None
                try:
                    still = (moonraker_status("print_stats").get("print_stats") or {}).get("state")
                except Exception:
                    still = None
                if still in ("complete", "cancelled", "error"):
                    # 1.124: the print ended while waiting: there is nothing left to stop, no alarm is raised for it
                    print(f"[OPENCV] second look not made: the print is {still}")
                    record_alert({"outcome": "print ended before the second look", "score": score, "model": final_model,
                                  "action": parsed.get("action"), "summary": parsed.get("summary")}, img_path, ref_path)
                    return
                again = self._ai_picture("confirm") if still == "printing" else None
                if again:
                    # 1.124: the local model's opinion of the new picture goes with the question (not the old one's)
                    fresh_local = self._local_on_file(again)
                    asked_local = dict(local or {}, score=fresh_local) if fresh_local is not None else local
                    # 1.104: a second opinion, from another service of the chain when there is one (and it is wanted);
                    # the first one if that cannot answer. 1.124: an answer that cannot be read is no answer: the next one
                    others = [t for t in self._free_targets(chain) if t is not target]
                    order = (others + [target]) if (ai_cfg.get("second_opinion") is not False and others) else ([target] + others)
                    look, second_target = {"ok": False}, None
                    for candidate in order:
                        look, second_target, _ = self._ask_chain([candidate], again, img_path, AI_CONFIRM_DELAY_S, score, state, filename, progress, temp_h, language, asked_local)
                        if look["ok"] and look["parsed"] is not None:
                            break
                    self.last_ai_call = time.time()
                    if look["ok"] and look["parsed"] is not None:
                        second = look["parsed"]
                        confirm = {"action": second.get("action"), "summary": second.get("summary"), "observation": second.get("observation"),
                                   "model": second_target["model"], "service": second_target["name"], "local_score": fresh_local}
                        # 1.124: another service that sees nothing does not let a failure go when the local model is sure
                        # of it on the same new picture: the two looks that agree win
                        if (second_target is not target and normalize_action(second.get("action")) not in ("PAUSE", "CANCEL")
                                and fresh_local is not None and self.local_enabled and fresh_local >= self.local_sure):
                            second = dict(second, action=parsed.get("action"))
                            confirm["local_decided"] = True
                            print(f"[OPENCV] the second opinion sees nothing, the local model is sure ({fresh_local:.0f}%): the stop holds")
                parsed = confirm_stop(parsed, second, language)
                print(f"[OPENCV] second look: {'confirmed' if parsed.get('confirmed') else 'not confirmed' if parsed.get('confirmed') is False else 'not made'}")

            self.last_analysis = {
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "model": final_model,
                "progress": progress,
                "filename": filename,
                "image_path": img_path,
                "with_reference": used_reference,
                "analysis": parsed,
                "raw": answer
            }
            self.stats["status"] = f"AI: {parsed.get('action','?')} - {str(parsed.get('summary',''))[:40]}"
            print(f"[OPENCV] AI analysis saved: {parsed}")
            confidences = [d.get("confidence") for k, d in parsed.items() if k in AI_DEFECT_KEYS and isinstance(d, dict) and d.get("detected") is True]
            downgraded = bool(parsed.get("original_action")) and parsed.get("action") == "CONTINUE"
            recorded = record_alert({
                "outcome": "analysed" + (" (downgraded)" if downgraded else ""),
                "score": score, "progress": round(progress, 1), "filename": filename, "model": final_model,
                "service": target["name"], "backup": backup or None,
                "action": parsed.get("action"), "original_action": parsed.get("original_action"),
                "confidence": max([c for c in confidences if isinstance(c, (int, float))] or [0]),
                "summary": parsed.get("summary"), "observation": parsed.get("observation"),
                "with_reference": used_reference, "filter": self.persistent_filter,
                "confirmed": parsed.get("confirmed"), "second_look": confirm,
                "local_score": (local or {}).get("score"), "trigger": (local or {}).get("why") or "motion",
            }, img_path, ref_path if used_reference else None)
            if recorded:  # the dashboard asks the person about this alarm (right / false / ignore) with its picture
                self.last_analysis["alert_id"] = recorded.get("id")
                self.last_analysis["image"] = recorded.get("image")
            # 1.125: the online AI sees no problem where the local model had a doubt: the local model learns it, for a while
            # 1.132.4: not a stop the second look did not confirm: the first look saw a problem there
            if (normalize_action(parsed.get("action")) == "CONTINUE" and not parsed.get("original_action") and local
                    and local.get("vector") is not None and (local.get("score") or 0) >= self.local_doubt):
                false_memory.add(local["vector"], local["score"], "online", (recorded or {}).get("id") or round(time.time()), local.get("model"))
        except Exception as e:
            print(f"[OPENCV] AI call fail: {e}")
            traceback.print_exc()

RECORDINGS_DIR = os.path.join(DATA_DIR, "recordings")
recorder = Recorder(RECORDINGS_DIR, cv2 if HAS_CV2 else None, RELEASE)
detector = LightDetector()
detector.apply_config(backend_config.snapshot())  # the saved thresholds (or the defaults) apply from the first check
recorder.configure(backend_config.snapshot()["record"], backend_config.snapshot()["record_max_mb"])
from print_review import PrintReviews, PROBLEMS as REVIEW_PROBLEMS  # noqa: E402  (1.103: how each print went)
from personal_layer import PersonalLayer, keep_examples, forget_kept  # noqa: E402  (1.107: the local model's layer of each printer)
import local_model  # noqa: E402  (1.106: the local model)

LOCAL_MODEL_OWN_DIR = os.path.join(DATA_DIR, "model")             # a model trained by the person (ml/), if any
LOCAL_MODEL_BASE_DIR = os.path.join(REPO_DIR, "models", "base")   # the model that comes with KlippEye


class LocalAi:
    """The local model in use (1.106): the person's own (data folder → model/) or the one that comes with KlippEye
    (models/base/); none: the monitor works without. Loaded once, again with reload()."""

    def __init__(self):
        self.lock = threading.Lock()
        self.model, self.source, self.error = None, None, ""
        self.reload()

    def reload(self):
        with self.lock:
            self.model, self.source, self.error = None, None, ""
            if not HAS_CV2:
                self.error = "OpenCV missing"
                return
            for source, folder in (("own", LOCAL_MODEL_OWN_DIR), ("base", LOCAL_MODEL_BASE_DIR)):
                try:
                    model = local_model.load(folder, cv2, np)
                except local_model.ModelError as error:
                    self.error = "%s: %s" % (folder, error)
                    print("[LOCAL] model not usable: %s" % self.error)
                    continue
                if model is not None:
                    self.model, self.source = model, source
                    print("[LOCAL] model %s (%s) from %s" % (model.version, source, folder))
                    return

    def predict(self, frame):
        """-> (score 0..1, embedding) or None (no model, or it failed: said once in the log)."""
        with self.lock:
            model = self.model
        if model is None:
            return None
        try:
            return model.predict(frame)
        except Exception as error:  # noqa: BLE001 - the monitor goes on without it
            if not self.error:
                print("[LOCAL] the model failed: %s" % error)
            self.error = str(error)[:200]
            return None

    def info(self):
        model = self.model
        if model is None:
            return {"available": False, "error": self.error}
        return {"available": True, "source": self.source, "version": model.version, "threshold": model.threshold, "size": model.size,
                "trained_on": model.info.get("trained_on"), "measured": model.info.get("measured"), "error": self.error}


local_ai = LocalAi()


def model_levels():
    """1.130: the «in doubt» and «sure» levels the local model in use was measured with (model.json "levels", in %), or
    None: a model whose scores are calibrated says where its doubt and its certainty start."""
    model = local_ai.model
    levels = (model.info.get("levels") if model is not None else None) or None
    try:
        doubt, sure = int(levels["doubt"]), int(levels["sure"])
    except (TypeError, KeyError, ValueError):
        return None
    return (doubt, sure) if 5 <= doubt < sure <= 99 else None


def effective_config(values):
    """The settings the monitor uses: the saved ones, except «in doubt from» and «sure from» while they are still the
    defaults (35 %, 80 %): then the local model's own levels, when it has them (1.130)."""
    levels = model_levels()
    if levels and values.get("local_doubt") == LOCAL_DOUBT_DEFAULT and values.get("local_sure") == LOCAL_SURE_DEFAULT:
        values = dict(values, local_doubt=levels[0], local_sure=levels[1])
    return values


detector.apply_config(effective_config(backend_config.snapshot()))   # 1.130: with the local model's levels, now it is loaded
personal = PersonalLayer(DATA_DIR, np, cv2 if HAS_CV2 else None)   # 1.107: what this printer learned (optional)
from false_alarms import FalseAlarms  # noqa: E402  (1.125: the false alarms the local model learns live)
false_memory = FalseAlarms(DATA_DIR, np, cv2 if HAS_CV2 else None)
personal.configure(backend_config.snapshot()["personal_learning"])


_keep_lock = threading.Lock()


def keep_examples_now():
    """1.125: the examples of the answers and the labelled recordings copied apart (personal_layer.keep_examples), so
    deleting recordings or old answers takes nothing from the personal layer. Also when the layer is off: what the
    person taught is there the day it is switched on."""
    with _keep_lock:
        try:
            return keep_examples(DATA_DIR, cv2 if HAS_CV2 else None)
        except Exception as error:  # a help only
            print("[PERSONAL] examples not kept apart: %s" % error)
            return 0


def keep_examples_later():
    threading.Thread(target=keep_examples_now, name="keep-examples", daemon=True).start()


def personal_view():
    """1.130: the part of the picture the monitor's main view is (the bed, rounded), for the personal layer's examples."""
    box = detector._bed_box(z=0.0) if HAS_CV2 else None   # the bed alone: the nozzle's height of the last print would change it
    return tuple(round(float(v), 3) for v in box) if box else None


def memory_version():
    """The false alarms' embeddings are valid for this base model and this view of the pictures (1.132.2: after a
    calibration the monitor looks at another part of the picture, and they are described again), or None."""
    model = local_ai.model
    if model is None:
        return None
    view = personal_view()
    return model.version if not view else "%s|%s" % (model.version, ",".join("%.3f" % v for v in view))


def personal_stale():
    """1.130: the personal layer was taught to another base model, or on another view of the pictures."""
    layer, model = personal.layer, local_ai.model
    if not layer or model is None:
        return False
    view = personal_view()
    return layer.get("version") != model.version or tuple(layer.get("view") or ()) != tuple(view or ())


def train_personal_later(why=""):
    """Trains the personal layer again in the background (after an answer, an import, a new base model): only when it
    is on and there is a model; one training at a time."""
    if not (personal.enabled and local_ai.model is not None) or personal.training:
        return False

    def run():
        personal.view = personal_view()   # 1.130: the examples looked at as the monitor looks: the bed
        info = personal.train(local_ai.model)
        print("[PERSONAL] trained%s: %s" % (" (" + why + ")" if why else "", {k: info.get(k) for k in ("trained", "examples", "failed", "fine", "error")}))
    threading.Thread(target=run, daemon=True).start()
    return True


REVIEWS_DIR = os.path.join(DATA_DIR, "reviews")
reviews = PrintReviews(REVIEWS_DIR, cv2 if HAS_CV2 else None)
reviews.configure(backend_config.snapshot()["print_review"])


def set_backend_config(changes):
    """Changes thresholds: checks them, saves them in monitor.json and puts them in use. -> (errors, changed keys)."""
    errors, changed = backend_config.update(changes)
    if errors:
        return errors, changed
    values = backend_config.snapshot()
    detector.apply_config(effective_config(values))
    recorder.configure(values["record"], values["record_max_mb"])
    reviews.configure(values["print_review"])
    personal.configure(values["personal_learning"])
    if "personal_learning" in changed and values["personal_learning"]:
        train_personal_later("switched on")
    if "enabled" in changed:
        if values["enabled"]:
            detector.start()
        else:
            detector.stop()
    return errors, changed


# === UPDATE CHANNEL: which commits Moonraker's update manager installs ===========================================
# "stable": only the releases tagged vX.Y.Z on GitHub (the release workflow tags a release once all its tests passed);
# "dev": every change of the branch as soon as it is on GitHub. It is the "channel:" line of the [update_manager klippeye]
# section of moonraker.conf, read and written through Moonraker's own file API, after
# which Moonraker restarts to read it again.
UPDATE_CHANNELS = ("stable", "dev")
_UM_SECTION = re.compile(r"^\[update_manager\s+klippeye\s*\]\s*$")


def _update_section(lines):
    """(start, end) line indexes of KlippEye's update manager section (end excluded), or None."""
    start = None
    for i, line in enumerate(lines):
        if start is None:
            if _UM_SECTION.match(line):
                start = i
        elif re.match(r"^\s*\[", line):
            return start, i
    return (start, len(lines)) if start is not None else None


def update_channel_of(conf):
    """The channel written for KlippEye in moonraker.conf ("dev" when there is no channel line, Moonraker's own default), or None."""
    lines = conf.split("\n")
    where = _update_section(lines)
    if where is None:
        return None
    for line in lines[where[0] + 1:where[1]]:
        m = re.match(r"^\s*channel\s*[:=]\s*(\S+)", line)
        if m:
            return m.group(1).strip().lower()
    return "dev"


def with_update_channel(conf, channel):
    """moonraker.conf with KlippEye's channel set to `channel` (the line is replaced, or added after "type:")."""
    lines = conf.split("\n")
    where = _update_section(lines)
    if where is None:
        raise ValueError("no [update_manager klippeye] section")
    start, end = where
    for i in range(start + 1, end):
        if re.match(r"^\s*channel\s*[:=]", lines[i]):
            lines[i] = "channel: " + channel
            return "\n".join(lines)
    at = next((i + 1 for i in range(start + 1, end) if re.match(r"^\s*type\s*[:=]", lines[i])), start + 1)
    lines.insert(at, "channel: " + channel)
    return "\n".join(lines)


def _read_moonraker_conf():
    r = requests.get(MOONRAKER_URL + "/server/files/config/moonraker.conf", timeout=8)
    r.raise_for_status()
    return r.text


def _print_state():
    """Klipper's print_stats state. 1.142.0: an error answer (Klipper not ready) or no Moonraker means nothing prints: "";
    a slow or unreadable answer is "unknown" (it may be printing)."""
    try:
        got = requests.get(MOONRAKER_URL + "/printer/objects/query?print_stats=state", timeout=4)
        if got.ok:
            return got.json()["result"]["status"]["print_stats"]["state"]
    except requests.exceptions.Timeout:
        return "unknown"
    except requests.exceptions.ConnectionError:
        pass
    except Exception:  # noqa: BLE001
        return "unknown"
    return ""


VERSION_CHECK_S = 60  # 1.175.0: how often the VERSION file is read (lightness on the Pi)


def new_release_to_run():
    """1.175.0: the release in the VERSION file when it is not the one running and Klipper says no print runs, else None. Another printer's KlippEye has no update entry of its own: an update made from the
    first printer's dashboard reaches it this way."""
    # shortcut: a new release is seen by VERSION only; a dev commit without a bump leaves another printer's KlippEye on the
    # old code until the next bump. Watch the git commit too if the dev channel ever ships commits without a bump.
    found = _read_release()
    if found in (RELEASE, "sviluppo"):
        return None
    # only a state Klipper gave says nothing prints: no answer, Klipper not ready, slow or unreadable all wait
    return found if _print_state() not in ("", "printing", "paused", "unknown") else None


def _restart_on_new_release():
    while True:
        time.sleep(VERSION_CHECK_S)
        found = new_release_to_run()
        if found:
            print(f"[UPDATE] KlippEye {found} is on disk, this is {RELEASE}: stopping, systemd starts the new one")
            os.kill(os.getpid(), signal.SIGTERM)  # what `systemctl restart` sends; Restart=always starts it again
            return


@app.route("/api/update/channel", methods=["GET"])
def api_update_channel():
    try:
        channel = update_channel_of(_read_moonraker_conf())
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": bt("Cannot read moonraker.conf: {error}", _lang(), error=e)}), 502
    return jsonify({"ok": True, "channel": channel, "listed": channel is not None, "channels": list(UPDATE_CHANNELS)})


@app.route("/api/update/channel", methods=["POST"])
def api_update_channel_set():
    lang = _lang()
    channel = str((request.get_json(silent=True) or {}).get("channel", "")).lower()
    if channel not in UPDATE_CHANNELS:
        return jsonify({"ok": False, "error": bt("Unknown update channel.", lang)}), 400
    state = _print_state()  # unknown counts as printing: Moonraker restarts here
    if state in ("printing", "paused"):
        return jsonify({"ok": False, "error": bt("The printer is printing: change the update channel when the print ends (Moonraker restarts).", lang)}), 409
    if state == "unknown":
        return jsonify({"ok": False, "error": bt("Moonraker is slow to answer, so the printer may be printing: change the update channel in a moment (Moonraker restarts).", lang)}), 409
    try:
        conf = _read_moonraker_conf()
        if update_channel_of(conf) is None:
            return jsonify({"ok": False, "error": bt("moonraker.conf has no [update_manager klippeye] section: run scripts/install.sh again.", lang)}), 409
        if update_channel_of(conf) == channel:
            return jsonify({"ok": True, "channel": channel, "changed": False})
        try:  # a copy of the file as it was, next to the installer's backups
            backup = os.path.join(DATA_DIR, "backup", "moonraker.conf-%s" % time.strftime("%Y%m%d-%H%M%S"))
            os.makedirs(os.path.dirname(backup), exist_ok=True)
            with open(backup, "w", encoding="utf-8") as fh:
                fh.write(conf)
        except OSError:
            pass
        r = requests.post(MOONRAKER_URL + "/server/files/upload", data={"root": "config"},
                          files={"file": ("moonraker.conf", with_update_channel(conf, channel).encode("utf-8"), "text/plain")}, timeout=15)
        r.raise_for_status()
        requests.post(MOONRAKER_URL + "/server/restart", timeout=10)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": bt("Cannot change moonraker.conf: {error}", lang, error=e)}), 502
    print(f"[UPDATE] channel set to {channel}; Moonraker restarts")
    return jsonify({"ok": True, "channel": channel, "changed": True})


DIAGNOSE_SCRIPT = os.path.join(REPO_DIR, "scripts", "diagnose.py")


@app.route("/api/diagnose", methods=["GET"])
def api_diagnose():
    """The diagnostic report of scripts/diagnose.py as a text file (no secrets in it: see the script)."""
    if not os.path.isfile(DIAGNOSE_SCRIPT):
        return jsonify({"ok": False, "error": bt("scripts/diagnose.py is missing: update KlippEye.", _lang())}), 404
    try:
        r = subprocess.run([sys.executable, DIAGNOSE_SCRIPT, "--repo", REPO_DIR, "--data", DATA_DIR, "--service", SERVICE_NAME,
                            "--backend", "http://127.0.0.1:%d" % PORT, "--moonraker", MOONRAKER_URL],
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        text = r.stdout or r.stderr
    except Exception as e:  # noqa: BLE001
        text = "The diagnostic report failed: %s\n" % e
    name = "klippeye-diagnose-%s.txt" % time.strftime("%Y%m%d-%H%M")
    return Response(text, mimetype="text/plain", headers={"Content-Disposition": 'attachment; filename="%s"' % name, "Cache-Control": "no-store"})


@app.route("/api/version", methods=["GET"])
def api_version():
    """Who am I: release (VERSION file), interface level, repository commit, how long I have been up."""
    if slicer_client():  # 1.94: a slicer checking its connection: Moonraker answers it
        return proxy_moonraker("api/version")
    return jsonify({
        "ok": True,
        "release": RELEASE,
        "api": API_LEVEL,
        "git": _git_info(),
        "started": int(START_TS),
        "uptime": int(time.time() - START_TS),
        "python": sys.version.split()[0],
        "has_cv2": HAS_CV2,
        "server": SERVER_NAME,
        "data_dir": DATA_DIR,
        "service": SERVICE_NAME,  # 1.175.0: klippeye-NAME for a second printer's KlippEye (install.sh --instance)
        "frontend": find_frontend(),
        "repair": read_repair_mark(),  # the last self-repair of the files (after a power loss), if any
    })


# === ANDROID APP: the APK GitHub builds (apk/KlippEye.apk + apk/version.json) ===============================
APK_DIR = os.path.join(REPO_DIR, "apk")
APK_PATH = os.path.join(APK_DIR, "KlippEye.apk")
APK_INFO_PATH = os.path.join(APK_DIR, "version.json")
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
    """
    try:
        info_stat, apk_stat = os.stat(APK_INFO_PATH), os.stat(APK_PATH)
    except OSError:
        return {"available": False, "none": True, "reason": btn("no app published")}
    key = (info_stat.st_mtime_ns, info_stat.st_size, apk_stat.st_mtime_ns, apk_stat.st_size)
    with _apk_lock:
        if _apk_cache["key"] == key:
            return _apk_cache["value"]
        value = _read_apk_info_uncached(apk_stat.st_size)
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
    if data.get("size") != apk_size:
        return {"available": False, "reason": btn("the APK does not match version.json (half an update?)")}
    try:
        actual = _apk_sha256(APK_PATH)
    except OSError:
        return {"available": False, "reason": btn("the APK cannot be read")}
    if actual != sha:
        return {"available": False, "reason": btn("the APK does not match version.json (different fingerprint)")}
    built = data.get("built")
    return {
        "available": True,
        "version": version,
        "code": _apk_code(version),
        "size": apk_size,
        "sha256": sha,
        "built": built if isinstance(built, str) and len(built) <= 40 else "",
        "url": "/app/KlippEye.apk",
    }


@app.route("/api/app/version", methods=["GET"])
def api_app_version():
    """The Android app the backend can give the phone (see read_apk_info). Never cached: an update changes it."""
    info = read_apk_info()
    if info.get("reason"):
        info = dict(info, reason=bt(info["reason"], _lang()))
    response = jsonify(dict(info, ok=True))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/app/KlippEye.apk", methods=["GET"])
def app_apk():
    """The app file. Given only when it matches version.json (size and fingerprint), else 404 with the reason."""
    info = read_apk_info()
    if not info["available"]:
        return jsonify({"ok": False, "error": bt(info["reason"], _lang())}), 404
    response = send_file(APK_PATH, mimetype=APK_MIMETYPE, as_attachment=True, download_name="KlippEye-%s.apk" % info["version"], conditional=True, max_age=0)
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


def backend_config_reply(ok=True, status=200, **extra):
    body = {
        "ok": ok,
        "api": API_LEVEL,
        "values": backend_config.snapshot(),
        "saved": backend_config.saved,
        "save_error": backend_config.save_error,
    }
    body.update(extra)
    return jsonify(body), status


@app.route("/api/backend/config", methods=["GET"])
def api_backend_config_get():
    """The AI monitor thresholds with all it takes to draw the menu (labels, limits, defaults)."""
    return backend_config_reply(
        defaults=config_defaults(),
        groups=CONFIG_GROUPS,
        spec=[{k: v for k, v in spec.items() if k != "pattern"} for spec in CONFIG_SPEC],
        path=MONITOR_CONFIG_PATH,
        running=detector.running,
        has_cv2=HAS_CV2,
    )


@app.route("/api/backend/config", methods=["POST"])
def api_backend_config_set():
    """{"values": {key: value, ...}}: only the given keys. When a value is wrong nothing changes (400 + errors)."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return backend_config_reply(False, 400, errors={"_": "a JSON object is needed"})
    changes = body.get("values") if isinstance(body.get("values"), dict) else body
    errors, changed = set_backend_config(changes)
    if errors:
        return backend_config_reply(False, 400, errors=errors)
    return backend_config_reply(changed=changed)


@app.route("/api/backend/config/reset", methods=["POST"])
def api_backend_config_reset():
    """Back to the defaults: all of them, or only {"keys": [...]}."""
    body = request.get_json(silent=True) or {}
    keys = body.get("keys") if isinstance(body.get("keys"), list) else None
    defaults = config_defaults()
    errors, changed = set_backend_config({key: defaults[key] for key in (keys or defaults) if key in defaults})
    if errors:
        return backend_config_reply(False, 400, errors=errors)
    return backend_config_reply(changed=changed)


@app.route("/api/print/detector/start", methods=["POST"])
def api_detector_start():
    data = request.get_json(silent=True) or {}
    changes = {"enabled": True}
    sens = data.get("sensitivity")
    if sens is not None:
        try:
            changes["sensitivity"] = max(5, min(100, int(sens)))
        except (TypeError, ValueError):
            pass
    set_backend_config(changes)
    detector.start()
    return jsonify({"ok": True, "enabled": detector.enabled, "stats": detector.stats})

@app.route("/api/print/detector/stop", methods=["POST"])
def api_detector_stop():
    set_backend_config({"enabled": False})
    detector.stop()
    return jsonify({"ok": True, "enabled": detector.enabled})

@app.route("/api/print/detector/status", methods=["GET"])
def api_detector_status():
    return jsonify({
        "ok": True,
        "enabled": detector.enabled,
        "running": detector.running,
        "has_cv2": HAS_CV2,
        "stats": detector.stats,
        "real_print_started": detector.stats.get("real_print_started", False),
        "real_print_reason": detector.stats.get("real_print_reason", ""),
        "progress": detector.stats.get("progress", 0),
        "roi": detector.roi,
        "sensitivity": detector.sensitivity,
        "last_alert_img": detector.last_alert_img_path,
        "local_available": local_ai.model is not None,   # 1.124: the dashboard shows the local model's score next to OpenCV's
        "local_enabled": detector.local_enabled,
        "score_threshold": detector.limits()[0],
    })

@app.route("/api/print/detector/config", methods=["POST"])
def api_detector_config():
    # Old endpoint, kept the same for whoever uses it: it now goes through the settings, so the change stays saved.
    # (The dashboard menu uses /api/backend/config.) roi = [x,y,w,h] in pixels of the 1080x720 picture.
    data = request.get_json(silent=True) or {}
    changes = {}
    try:
        if "sensitivity" in data:
            changes["sensitivity"] = max(5, min(100, int(data["sensitivity"])))
        if "cooldown" in data:
            changes["cooldown"] = max(10, min(3600, int(data["cooldown"])))
        if "roi" in data:
            x, y, w, h = map(int, data["roi"])
            changes["roi"] = [x * 100.0 / OPENCV_WIDTH, y * 100.0 / OPENCV_HEIGHT, w * 100.0 / OPENCV_WIDTH, h * 100.0 / OPENCV_HEIGHT]
    except (TypeError, ValueError):
        pass
    if changes:
        errors, _ = set_backend_config(changes)
        if errors:  # a value that is not acceptable (e.g. an area outside the picture): left as it was, like the old try/except did
            for key in errors:
                changes.pop(key, None)
            if changes:
                set_backend_config(changes)
    return jsonify({"ok": True, "sensitivity": detector.sensitivity, "roi": detector.roi})

@app.route("/api/print/alerts", methods=["GET"])
def api_print_alerts():
    """The picture of the monitor's last alarm (base64), with the monitor's figures."""
    path = detector.last_alert_img_path
    try:
        with open(path, "rb") as handle:
            picture = base64.b64encode(handle.read()).decode("ascii")
    except (OSError, TypeError):
        return jsonify({"ok": True, "has_alert": False, "stats": detector.stats})
    return jsonify({"ok": True, "has_alert": True, "stats": detector.stats, "image_b64": picture, "image_path": path})


@app.route("/api/print/alerts/history", methods=["GET"])
def api_alert_history():
    """The monitor's last alerts (with the AI verdict and the picture names), newest first."""
    try:
        limit = max(1, min(ALERT_HISTORY_KEEP, int(request.args.get("limit", 20))))
    except ValueError:
        limit = 20
    return jsonify({"ok": True, "alerts": read_alert_history(limit)})


@app.route("/api/print/alerts/image/<name>", methods=["GET"])
def api_alert_image(name):
    if not re.fullmatch(r"\d{8}-\d{6}-(now|before|adesso|prima)\.jpg", name):   # adesso/prima: pictures saved by 1.1.x
        return jsonify({"ok": False, "error": "invalid name"}), 404
    path = os.path.join(ALERT_HISTORY_DIR, name)
    if not os.path.isfile(path):
        return jsonify({"ok": False, "error": "picture not found"}), 404
    return send_file(path, mimetype="image/jpeg", max_age=0)


@app.route("/api/print/last_analysis", methods=["GET"])
def api_print_last_analysis():
    """The last AI analysis as JSON, for the dashboard"""
    try:
        if not detector.last_analysis:
            return jsonify({"ok": True, "has_analysis": False, "stats": detector.stats})
        la = detector.last_analysis
        return jsonify({
            "ok": True,
            "has_analysis": True,
            "timestamp": la.get("timestamp"),
            "model": la.get("model"),
            "progress": la.get("progress"),
            "filename": la.get("filename"),
            "analysis": la.get("analysis"),
            "raw": la.get("raw","")[:1000],
            "alert_id": la.get("alert_id"),
            "image": la.get("image"),
            "answer": la.get("answer"),   # the person's answer from the print card: "right" | "false" | "ignore" | None
            "stats": detector.stats
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

ALERT_LABELS = ("false", "right")
ALERT_ANSWERS = ("right", "false", "ignore")


@app.route("/api/print/last_analysis/answer", methods=["POST"])
def api_last_analysis_answer():
    """{"answer": "right" | "false" | "ignore"}: the person's answer to the alarm of this print, from the print card (1.25).
    "right" and "false" also label the alarm (alert history, recording: what "Measure now" uses); "false" and "ignore" put
    the AI badge back to green until the next alarm."""
    body = request.get_json(silent=True)
    answer = body.get("answer") if isinstance(body, dict) else None
    if answer not in ALERT_ANSWERS:
        return jsonify({"ok": False, "error": "answer must be right, false or ignore"}), 400
    la = detector.last_analysis
    if not la:
        return jsonify({"ok": False, "error": "no alarm to answer"}), 409
    la["answer"] = answer
    if answer in ALERT_LABELS and la.get("alert_id"):
        label_alert(la["alert_id"], answer)
    return jsonify({"ok": True, "answer": answer, "alert_id": la.get("alert_id")})


def recorder_id_ok(sid):
    return bool(re.fullmatch(r"\d{8}-\d{6}(-[A-Za-z0-9._-]{1,40})?", sid or ""))


def label_alert(alert_id, label, session=None):
    """The person's verdict on an alarm: "false" (false alarm), "right" (there was a problem) or None (not said).
    Written in the alert history and in the recording of that print. -> the entry, or None when there is no such alarm.
    1.26.2: an alarm that already left the history (it keeps the last ALERT_HISTORY_KEEP) is labelled in its recording
    (`session`, or the recording that has it)."""
    with _history_lock:
        log = os.path.join(ALERT_HISTORY_DIR, "history.jsonl")
        try:
            with open(log, encoding="utf-8") as fh:
                lines = [l for l in fh.read().splitlines() if l.strip()]
        except OSError:
            lines = []
        found = None
        for index, line in enumerate(lines):
            try:
                entry = _english_alert(json.loads(line))
            except ValueError:
                continue
            if entry.get("id") == alert_id:
                if label is None:
                    entry.pop("label", None)
                else:
                    entry["label"] = label
                lines[index] = json.dumps(entry, ensure_ascii=False)
                found = entry
        if found is None:
            for sid in ([session] if session else []) + [i for i in reversed(recorder.ids()) if i != session]:
                entry = recorder.label_alert(sid, alert_id, label)
                if entry is not None:
                    return entry
            return None
        atomic.write_text(log, "\n".join(lines) + "\n")
    if found.get("session"):
        recorder.label_alert(found["session"], alert_id, label)
    _learn_from_label(found, label)
    return found


def _learn_from_label(entry, label):
    """1.125: the person's «false alarm» teaches the local model that scene (false_alarms.py) until forgotten; «right»
    forgets it and the same scene; no label any more forgets that alarm."""
    try:
        alert_id = entry.get("id")
        if label != "false":
            vector = _alarm_vector(entry) if label == "right" else None
            false_memory.forget(key=alert_id, near=vector, model=memory_version())
            return
        vector = _alarm_vector(entry)
        if vector is not None:
            score = entry.get("local_score")
            if not isinstance(score, (int, float)) and entry.get("outcome") == "local model":
                score = entry.get("confidence")   # an alarm of the local model alone: its score
            if not isinstance(score, (int, float)):
                score = detector.local_state.get("score") or detector.local_sure
            false_memory.add(vector, max(float(score), float(detector.local_doubt)), "person", alert_id, memory_version(),
                             picture=cv2.imread(os.path.join(ALERT_HISTORY_DIR, os.path.basename(entry["image"]))))
    except Exception as error:  # a help only
        print("[LOCAL] false alarm not learned: %s" % error)


def refresh_false_alarms():
    """1.125: with a new base model, the person's false alarms are described again from their small pictures."""
    model = local_ai.model
    if model is None or not HAS_CV2:
        return
    try:
        false_memory.refresh(memory_version(), lambda picture: detector.local_look(picture, cover=False)[1])
    except Exception as error:  # a help only
        print("[LOCAL] false alarms not described again: %s" % error)


def _alarm_vector(entry):
    """How the local model describes the alarm's picture (the view that counts), or None."""
    if local_ai.model is None or not HAS_CV2 or not entry.get("image"):
        return None
    frame = cv2.imread(os.path.join(ALERT_HISTORY_DIR, os.path.basename(entry["image"])))
    # the purge of the print running now is not the purge of that alarm's print: not covered
    return detector.local_look(frame, cover=False)[1] if frame is not None else None


@app.route("/api/print/alerts/<alert_id>/label", methods=["POST"])
def api_alert_label(alert_id):
    """{"label": "false" | "right" | null}: was this alarm a false alarm or a real problem?"""
    body = request.get_json(silent=True)
    label = body.get("label") if isinstance(body, dict) else "?"
    if label not in ALERT_LABELS + (None,) or not re.fullmatch(r"\d{8}-\d{6}", alert_id):
        return jsonify({"ok": False, "error": "label must be false, right or null"}), 400
    session = body.get("session") if isinstance(body.get("session"), str) and recorder_id_ok(body.get("session")) else None
    entry = label_alert(alert_id, label, session)
    if entry is None:
        return jsonify({"ok": False, "error": "no such alarm"}), 404
    return jsonify({"ok": True, "alert": entry})


# ---------------------------------------------------------------------------------------------------------------------
# HOW EACH PRINT WENT (1.103): the question at the end of a print (print_review.py)
# ---------------------------------------------------------------------------------------------------------------------
def _review_public(review):
    if not review:
        return None
    return {k: review.get(k) for k in ("id", "file", "started", "ended", "end_state", "thumbs", "answer")}


@app.route("/api/local_model", methods=["GET", "POST"])
def api_local_model():
    """The local model (1.106): GET whether there is one (the person's own or KlippEye's), its version, how it was
    measured, and its last look; POST {"reload": true} reads the model folders again (after copying a new model)."""
    if request.method == "POST" and (request.get_json(silent=True) or {}).get("test"):
        return _local_model_test()
    if request.method == "POST" and (request.get_json(silent=True) or {}).get("forget_false_alarms"):
        gone = false_memory.forget()   # 1.125: what it learned from false alarms, forgotten
        return jsonify({"ok": True, "forgotten": gone, "false_alarms": false_memory.info()})
    if request.method == "POST":
        local_ai.reload()
        detector.apply_config(effective_config(backend_config.snapshot()))   # 1.130: another model, maybe other levels
        if personal_stale():
            train_personal_later("new base model")   # the embeddings change with the model: computed again
        refresh_false_alarms()
    state = detector.local_state
    levels = model_levels()
    return _no_store(jsonify(dict(local_ai.info(), ok=True, enabled=detector.local_enabled, personal=personal.info(),
                                  bed_view=personal_view(),   # 1.130: the bed's box the local model judges (x, y, w, h) or None
                                  levels={"doubt": detector.local_doubt, "sure": detector.local_sure, "model": list(levels) if levels else None,
                                          "from_model": bool(levels) and (detector.local_doubt, detector.local_sure) == levels},
                                  false_alarms=false_memory.info(memory_version()),
                                  last={k: state.get(k) for k in ("score", "at", "checks", "filtered", "asked", "why")},
                                  folders={"own": LOCAL_MODEL_OWN_DIR, "base": LOCAL_MODEL_BASE_DIR})))


def _local_model_test():
    """1.124: the local model on the camera's picture now (the same views as during a print): to see whether it
    recognises a defect put in front of the camera."""
    lang = _lang()
    if local_ai.model is None:
        return jsonify({"ok": False, "error": bt("There is no local model in use", lang)}), 409
    try:
        frame = camera_frame(timeout=6)
    except Exception:
        frame = None
    if frame is None:
        return jsonify({"ok": False, "error": bt("No picture from the camera", lang)}), 502
    result, vector = detector.local_look(frame)
    if result is None:
        return jsonify({"ok": False, "error": bt("The local model could not judge the picture", lang)}), 500
    score, views, best = result
    known = false_memory.match(vector, score, memory_version()) if score >= detector.local_doubt else None
    return _no_store(jsonify({"ok": True, "score": score, "views": views, "best": best,
                              "known": {"source": known["source"], "score": known["score"]} if known else None,
                              "doubt": detector.local_doubt, "sure": detector.local_sure}))


@app.route("/api/local_model/personal", methods=["POST"])
def api_local_model_personal():
    """The personal layer (1.107). {"train": true}: trains it now (and waits, a few seconds); {"forget_imported": true}:
    removes the examples brought from another printer (and trains again). -> the layer's state."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "a JSON object is needed"}), 400
    if body.get("forget_imported"):
        personal.forget_imported()
    if body.get("train") or body.get("forget_imported"):
        if local_ai.model is None:
            return jsonify({"ok": False, "error": "no local model installed", "personal": personal.info()}), 409
        personal.view = personal_view()
        personal.train(local_ai.model)
    return jsonify({"ok": True, "personal": personal.info()})


@app.route("/api/local_model/personal/export", methods=["GET"])
def api_local_model_personal_export():
    """A zip of what this printer learned: the small pictures and whether each shows a failure (for another printer)."""
    data = personal.export(socket.gethostname())
    response = Response(data, mimetype="application/zip")
    response.headers["Content-Disposition"] = 'attachment; filename="klippeye-examples-%s.zip"' % time.strftime("%Y%m%d")
    return _no_store(response)


@app.route("/api/local_model/personal/import", methods=["POST"])
def api_local_model_personal_import():
    """The zip made by the export of another printer (the file in the body, or a form field "file"): its examples are
    added to this printer's, and the layer is trained again."""
    upload = request.files.get("file")
    data = upload.read(64 * 1024 * 1024 + 1) if upload else request.get_data(cache=False)
    if not data:
        return jsonify({"ok": False, "error": "no file"}), 400
    if len(data) > 64 * 1024 * 1024:
        return jsonify({"ok": False, "error": "the file is too large"}), 413
    try:
        count = personal.import_zip(data, (upload.filename if upload else "") or request.args.get("origin", ""))
    except ValueError as error:
        return jsonify({"ok": False, "error": str(error)}), 400
    train_personal_later("examples imported")
    return jsonify({"ok": True, "imported": count, "personal": personal.info()})


@app.route("/api/print/review", methods=["GET"])
def api_print_review():
    """{"ok", "review": the last print that ended and is not answered yet, or null; "problems": the kinds to choose from}."""
    return jsonify({"ok": True, "enabled": reviews.enabled, "review": _review_public(reviews.pending()), "problems": list(REVIEW_PROBLEMS)})


@app.route("/api/print/review/<rid>/<int:n>.jpg", methods=["GET"])
def api_print_review_picture(rid, n):
    path = reviews.picture(rid, n)
    if not path:
        return jsonify({"ok": False, "error": "no such picture"}), 404
    return send_file(path, mimetype="image/jpeg", max_age=86400)


def _alerts_of_print(review):
    """The alarms raised during a print (alert history), by file and time."""
    start, end = review.get("started") or 0, review.get("ended") or time.time()
    out = []
    for entry in read_alert_history(ALERT_HISTORY_KEEP):
        when = entry.get("trigger_time")
        if not isinstance(when, (int, float)):
            try:
                when = time.mktime(time.strptime(entry.get("time", ""), "%Y-%m-%d %H:%M:%S"))
            except (TypeError, ValueError):
                continue
        if start - 5 <= when <= end + 5 and (not entry.get("filename") or entry.get("filename") == review.get("file")):
            out.append(dict(entry, _when=when))
    return out


@app.route("/api/print/review/<rid>", methods=["POST"])
def api_print_review_answer(rid):
    """{"outcome": "ok" | "failed" | "skipped", "problems": [...], "failed_at": time or null}. A print that went fine also
    marks its alarms not judged yet as false alarms; a failed one marks those from failed_at on as real problems. The
    recording of the same print (if any) gets the same label."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "a JSON object is needed"}), 400
    try:
        review = reviews.answer(rid, body.get("outcome"), body.get("problems"), body.get("failed_at"))
    except KeyError:
        return jsonify({"ok": False, "error": "no such print"}), 404
    except ValueError as error:
        return jsonify({"ok": False, "error": str(error)}), 400
    answer = review["answer"]
    marked = 0
    if answer["outcome"] in ("ok", "failed"):
        for entry in _alerts_of_print(review):
            if entry.get("label") in ALERT_LABELS:
                continue
            if answer["outcome"] == "ok":
                label = "false"
            elif answer["failed_at"] is not None:
                label = "right" if entry["_when"] >= answer["failed_at"] - 30 else "false"
            else:
                continue  # failed, but from when is not known: the alarms stay for the person to judge
            if label_alert(entry["id"], label, entry.get("session")):
                marked += 1
        # 1.144.0: every recording of this print (a restart splits one in two), each with the moment only where it falls
        for sid in reversed(recorder.ids()[-30:]):
            session = recorder.load(sid)
            if not session or session.get("file") != review.get("file"):
                continue
            began, ended = session.get("started") or 0, session.get("ended") or time.time()
            if began > (review.get("ended") or time.time()) + 600 or ended < review["started"] - 600:
                continue
            try:
                when = answer["failed_at"]
                if answer["outcome"] == "failed":
                    if when is None or when < began - 1:
                        when = ended if when is None else began   # no moment: the end; the failure was before this part: all of it
                    elif when > ended + 1:
                        recorder.set_label(sid, "ok")   # this part went fine: the failure came later
                        continue
                recorder.set_label(sid, answer["outcome"], when)
            except (KeyError, ValueError) as error:
                print("[REVIEW] recording not labelled: %s" % error)
    if answer["outcome"] in ("ok", "failed"):
        keep_examples_later()
        train_personal_later("print answered")
    return jsonify({"ok": True, "review": _review_public(review), "alarms_marked": marked})


import ai_precision  # noqa: E402  (1.28: how often the AI's verdict matches the real print)


@app.route("/api/print/alerts/precision", methods=["GET"])
def api_alert_precision():
    """The judged alarms (alert history and recordings) against the AI's verdicts: right and wrong stops, problems missed,
    and what each minimum confidence would have given (ai_precision.py)."""
    sessions = [recorder.load(sid) for sid in recorder.ids()]
    alerts = ai_precision.merge(read_alert_history(ALERT_HISTORY_KEEP), [s for s in sessions if s])
    return _no_store(jsonify(dict(ai_precision.precision(alerts, detector.ai_min_confidence), ok=True)))


# === RECORDINGS: the pictures of the prints, to measure the monitor (recorder.py, scripts/replay.py) ================
REPLAY_SCRIPT = os.path.join(REPO_DIR, "scripts", "replay.py")
MEASURE_PATH = os.path.join(RECORDINGS_DIR, "measure.json")
_measure = {"process": None, "started": None}
_measure_lock = threading.Lock()


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/recordings", methods=["GET"])
def api_recordings():
    """The recordings (newest first), the space they take and what the recorder is doing."""
    return _no_store(jsonify(dict(recorder.summary(), ok=True)))


@app.route("/api/recordings/<sid>", methods=["GET"])
def api_recording(sid):
    """One recording: its session.json and the list of its pictures (number, time, score, alarm, layer, progress)."""
    session = recorder.load(sid)
    if session is None:
        return jsonify({"ok": False, "error": "no such recording"}), 404
    frames = [{k: f.get(k) for k in ("n", "t", "score", "trig", "cool", "layer", "layers", "progress")} for f in recorder.frames(sid)]
    # 1.26: the alarms of this print with their pictures and labels as the alert history has them (the recording keeps a
    # copy made before the pictures were saved), so they can be judged right here
    # 1.26.1: "picture" is the address of the picture to show: the one in the history, else the recording's copy, else the
    # recorded frame of the alarm (alarms recorded before 1.26.1 whose picture left the history)
    history = {entry.get("id"): entry for entry in read_alert_history(ALERT_HISTORY_KEEP)}
    alerts = []
    for alert in session.get("alerts") or []:
        known = history.get(alert.get("id")) or {}
        merged = dict(alert, image=known.get("image") or alert.get("image"), label=known.get("label", alert.get("label")))
        for key in ("summary", "observation", "action", "original_action", "confidence", "outcome", "error"):
            if merged.get(key) in (None, "") and known.get(key) not in (None, ""):
                merged[key] = known[key]
        if merged.get("image"):
            merged["picture"] = "/api/print/alerts/image/" + merged["image"]
        elif recorder.alert_picture_path(sid, str(alert.get("id") or "")):
            merged["picture"] = "/api/recordings/%s/alerts/%s.jpg" % (sid, alert.get("id"))
        elif isinstance(alert.get("frame"), int) and recorder.frame_path(sid, alert["frame"]):
            merged["picture"] = "/api/recordings/%s/frames/%d.jpg" % (sid, alert["frame"])
        else:
            merged["picture"] = None
        alerts.append(merged)
    session = dict(session, alerts=alerts)
    return _no_store(jsonify({"ok": True, "session": session, "frames": frames}))


@app.route("/api/recordings/<sid>/frames/<int:n>.jpg", methods=["GET"])
def api_recording_frame(sid, n):
    path = recorder.frame_path(sid, n)
    if path is None:
        return jsonify({"ok": False, "error": "no such picture"}), 404
    return send_file(path, mimetype="image/jpeg", max_age=3600)


@app.route("/api/recordings/<sid>/alerts/<aid>.jpg", methods=["GET"])
def api_recording_alert_picture(sid, aid):
    """The picture the AI saw for one alarm of a recording (1.26.1)."""
    path = recorder.alert_picture_path(sid, aid)
    if path is None:
        return jsonify({"ok": False, "error": "no such picture"}), 404
    return send_file(path, mimetype="image/jpeg", max_age=3600)


@app.route("/api/recordings/<sid>/label", methods=["POST"])
def api_recording_label(sid):
    """{"outcome": "ok" | "failed" | null, "failed_at": time (seconds, only with "failed")}: how the print really went."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "a JSON object is needed"}), 400
    try:
        label = recorder.set_label(sid, body.get("outcome"), body.get("failed_at"))
    except KeyError:
        return jsonify({"ok": False, "error": "no such recording"}), 404
    except ValueError as error:
        return jsonify({"ok": False, "error": str(error)}), 400
    if label and label.get("outcome") in ("ok", "failed"):
        keep_examples_later()
        train_personal_later("recording labelled")
    elif not label:
        forget_kept(DATA_DIR, "rec/%s/" % sid)   # the label taken away: its pictures are no examples any more
    return jsonify({"ok": True, "label": label})


@app.route("/api/recordings/<sid>", methods=["DELETE"])
def api_recording_delete(sid):
    keep_examples_now()   # 1.125: its examples stay with the personal layer
    if not recorder.delete(sid):
        return jsonify({"ok": False, "error": "no such recording"}), 404
    return jsonify({"ok": True})


@app.route("/api/recordings/delete", methods=["POST"])
def api_recordings_delete_many():
    """1.125: {"ids": [...]}: several recordings deleted at once (their examples kept apart first). -> the ones deleted
    and the ones not found."""
    body = request.get_json(silent=True)
    ids = body.get("ids") if isinstance(body, dict) else None
    if not isinstance(ids, list) or not ids or len(ids) > 500 or not all(isinstance(i, str) and recorder_id_ok(i) for i in ids):
        return jsonify({"ok": False, "error": "ids must be a list of recordings"}), 400
    keep_examples_now()
    deleted, missing = [], []
    for sid in dict.fromkeys(ids):
        (deleted if recorder.delete(sid) else missing).append(sid)
    return jsonify({"ok": True, "deleted": deleted, "missing": missing})


def _measure_state():
    process = _measure["process"]
    if process is not None and process.poll() is None:
        return {"state": "running", "started": _measure["started"]}
    try:
        with open(MEASURE_PATH, encoding="utf-8") as f:
            result = json.load(f)
        return {"state": "done" if result.get("ok") else "error", "started": _measure["started"], "result": result}
    except (OSError, ValueError):
        return {"state": "error" if process is not None else "idle", "started": _measure["started"]}


@app.route("/api/recordings/measure", methods=["GET"])
def api_measure_get():
    """The last measurement of the monitor on the recordings (scripts/replay.py --json)."""
    return _no_store(jsonify(dict(_measure_state(), ok=True)))


@app.route("/api/recordings/measure", methods=["POST"])
def api_measure_start():
    """Runs the monitor again on the recordings with the thresholds in use, at low priority (it takes a minute or two).
    {"ids": [...]} (1.26): only those recordings; none given: all of them. {"compare": true} (1.28): also the variants that
    show what the G-code zone and the masks weigh and whether the thresholds have margin (several replays: a few minutes).
    The answer comes with GET."""
    body = request.get_json(silent=True)
    ids = body.get("ids") if isinstance(body, dict) else None
    compare = isinstance(body, dict) and body.get("compare") is True
    if ids is not None:
        if not isinstance(ids, list) or not ids or len(ids) > 500 or any(not isinstance(i, str) or recorder.load(i) is None for i in ids):
            return jsonify({"ok": False, "error": bt("choose at least one recording", _lang())}), 400
    with _measure_lock:
        if _measure_state()["state"] == "running":
            return jsonify({"ok": True, "state": "running"})
        if not os.path.isfile(REPLAY_SCRIPT):
            return jsonify({"ok": False, "error": "scripts/replay.py is missing"}), 500
        try:
            os.makedirs(RECORDINGS_DIR, exist_ok=True)
            try:
                os.remove(MEASURE_PATH)
            except OSError:
                pass
            command = [sys.executable, REPLAY_SCRIPT, "--data", DATA_DIR, "--current", "--json", MEASURE_PATH]
            for sid in ids or []:
                command += ["--session", sid]
            if compare:
                command.append("--compare")
            if shutil.which("nice"):
                command = ["nice", "-n", "15"] + command
            _measure["process"] = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            _measure["started"] = int(time.time())
        except OSError as error:
            return jsonify({"ok": False, "error": str(error)}), 500
    return jsonify({"ok": True, "state": "running"})
# === end RECORDINGS ===================================================================================================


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
    r = requests.post(f"{MOONRAKER_URL}/printer/print/start", params={"filename": filename}, timeout=15)
    if not r.ok:
        try:
            message = r.json()["error"]["message"]
        except Exception:
            message = "HTTP %s" % r.status_code
        raise RuntimeError(message)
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
    answer = printers_peek.summary(status, settings, RELEASE)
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
    if r.status_code == 404:
        return jsonify({"ok": False, "error": "old"})  # a KlippEye older than 1.61
    try:
        data = r.json()
    except ValueError:
        return jsonify({"ok": False, "error": "not_klippeye"})
    if not isinstance(data, dict) or not data.get("ok"):
        return jsonify({"ok": False, "error": "not_klippeye"})
    return jsonify(data)


# === SNAPSHOT (1.23.0): the camera's photo, as the Raspberry itself gets it ==================================================
SNAPSHOT_MESSAGES = (btn("the camera did not send a photo ({detail})"), btn("not a camera address"))


@app.route("/api/camera/snapshot", methods=["GET"])
def api_camera_snapshot():
    """The photo the AI monitor would take now (?url= tries an address before saving it): the "Try" of Settings -> Camera."""
    given = request.args.get("url")
    if given is not None and not camera_snapshot.clean(given):
        return jsonify({"ok": False, "error": bt("not a camera address", _lang())}), 400
    url = camera_snapshot.absolute(camera_snapshot.clean(given), _camera_origin()) if given else snapshot_url(fresh=True)
    try:
        r = fetch_picture(url, 8)
        content_type = r.headers.get("Content-Type", "")
        if not r.ok or len(r.content) < 500 or not content_type.startswith("image/"):
            detail = "HTTP %s, %s, %d bytes" % (r.status_code, content_type or "?", len(r.content))
            return jsonify({"ok": False, "url": url, "error": bt("the camera did not send a photo ({detail})", _lang(), detail=detail)}), 502
    except requests.RequestException as error:
        return jsonify({"ok": False, "url": url, "error": bt("the camera did not send a photo ({detail})", _lang(), detail=str(error)[:160])}), 502
    response = Response(r.content, mimetype=content_type)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Snapshot-Url"] = url
    return response


# === CAMERA CALIBRATION (phase 4): camera_calibration.py, camera_model.py, camera_watch.py ===========================
import camera_calibration as _camcal  # noqa: E402


def _klipper_query(objects):
    r = requests.get(f"{MOONRAKER_URL}/printer/objects/query?{objects}", timeout=5)
    r.raise_for_status()
    return r.json()["result"]["status"]


def _klipper_gcode(script, timeout):
    r = requests.post(f"{MOONRAKER_URL}/printer/gcode/script", json={"script": script}, timeout=timeout)
    if not r.ok:
        try:
            message = r.json()["error"]["message"]
        except Exception:
            message = "HTTP %s" % r.status_code
        raise _camcal.NotReady("Klipper refused the command: {message}", message=message)


def _camera_snapshot():
    r = fetch_picture(snapshot_url(), 5)
    return r.content if r.ok and len(r.content) > 1000 else None


CAMERA_MESSAGES = (  # what camera_calibration.py and camera_model.py may answer, for the dictionaries (bt translates them)
    btn("Klipper is not ready"), btn("the printer is printing"), btn("home the printer first"), btn("z_moves must be bed or toolhead"),
    btn("the toolhead size must be 10 to 300 mm"), btn("each size must be {low} to {high} mm"), btn("unknown point"), btn("a step is at most 50 mm"),
    btn("u and v must be fractions of the picture (0..1)"), btn("the markers are only for printers where Z moves the bed"),
    btn("choose the file that printed the markers"), btn("this file is too big to be the markers file"),
    btn("temperatures: nozzle 170 to 300 °C, bed 0 to 120 °C"), btn("this file extrudes nothing"),
    btn("this file has no markers: print the KlippEye markers file"), btn("the markers file was not recognised: {found} markers found instead of 6"),
    btn("no picture from the camera"), btn("at least 8 points are needed"), btn("calculate the calibration first"),
    btn("the calibration is not good enough: redo the points marked in red"), btn("the camera picture changed size: calculate again"),
    btn("the points must be at two heights at least 10 mm apart"), btn("the points are all on one plane"),
    btn("no camera fits these points: check that each tap is on the nozzle tip"), btn("the camera is not calibrated"),
    btn("Klipper refused the command: {message}"),
    btn("homing could hit the markers on the bed"),
    btn("tap the nozzle by hand at one point first: KlippEye then finds it at the others"), btn("only the nozzle points can be found by themselves"),
    btn("the method must be markers"),
    btn("that point of the picture is not on the bed"),
    btn("the nozzle tip does not move in the picture when Y moves: the bed moves forward and back (a bed slinger) and the camera is on the frame. These printers are not supported yet"),
)
def _gcode_files():
    r = requests.get(f"{MOONRAKER_URL}/server/files/list?root=gcodes", timeout=10)
    r.raise_for_status()
    return r.json().get("result") or []


def _read_gcode(path):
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


def _camera_call(work, needs_numpy=True):
    """Runs one calibration step: 409 when the printer cannot do it now, 400 when the request is wrong, 502 when Klipper or
    the camera do not answer."""
    if needs_numpy and _camcal.camera_model.np is None:  # numpy missing (1.23.0: the backend starts anyway)
        return jsonify({"ok": False, "error": bt("numpy is not installed on the Raspberry: run  bash ~/klippeye/scripts/install.sh  again (it installs it)", _lang())}), 409
    try:
        return jsonify(dict(work() or {}, ok=True))
    except _camcal.NotReady as error:
        return jsonify({"ok": False, "error": bt(error.text, _lang(), **error.values)}), 409
    except ValueError as error:
        return jsonify({"ok": False, "error": bt(str(error), _lang(), **getattr(error, "values", {}))}), 400
    except requests.RequestException as error:
        return jsonify({"ok": False, "error": bt("Klipper does not answer: {error}", _lang(), error=error)}), 502


def _camera_body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


@app.route("/api/camera/calibration", methods=["GET"])
def api_camera_calibration():
    """The saved calibration, the points being taken, the points to take and the printer (homed, limits, position)."""
    def work():
        out = camera_cal.summary()
        try:
            printer = camera_cal.printer()
            out["printer"] = printer
            out["targets"] = camera_cal.target_list(printer)
            out["guess"] = camera_cal.guess() if not camera_cal.z_moves() else None
            out["homing"] = camera_cal.homing_summary(printer) if camera_cal.z_moves() == "bed" else None   # 1.29.1
        except Exception as error:
            out["printer"] = None
            out["printer_error"] = str(error)[:200]
            out["targets"] = []
        out["has_cv2"] = HAS_CV2
        out["has_numpy"] = _camcal.camera_model.np is not None
        return out
    response = _camera_call(work, needs_numpy=False)
    if isinstance(response, Response):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/camera/calibration/options", methods=["POST"])
def api_camera_options():
    body = _camera_body()
    return _camera_call(lambda: {"draft": camera_cal.set_options(body.get("z_moves"), body.get("toolhead"), body.get("method"))})


@app.route("/api/camera/calibration/home", methods=["POST"])
def api_camera_home():
    """G28. With the markers on the bed (Z moving the bed) homing could hit one: 409 with "risks" (homing_safety.py) unless
    {"force": true} (the person checked)."""
    force = _camera_body().get("force") is True
    try:
        camera_cal.home(force)
    except _camcal.HomingRisk as risk:
        return jsonify({"ok": False, "error": bt(risk.text, _lang()), "risks": risk.risks}), 409
    except _camcal.NotReady as error:
        return jsonify({"ok": False, "error": bt(error.text, _lang(), **error.values)}), 409
    except requests.RequestException as error:
        return jsonify({"ok": False, "error": bt("Klipper does not answer: {error}", _lang(), error=error)}), 502
    return jsonify({"ok": True})


@app.route("/api/camera/calibration/goto", methods=["POST"])
def api_camera_goto():
    body = _camera_body()
    return _camera_call(lambda: camera_cal.goto(str(body.get("target", ""))))


@app.route("/api/camera/calibration/jog", methods=["POST"])
def api_camera_jog():
    body = _camera_body()
    return _camera_call(lambda: camera_cal.jog(body.get("dx", 0), body.get("dy", 0), body.get("dz", 0)))


@app.route("/api/camera/calibration/marks", methods=["POST"])
def api_camera_marks():
    """The quick markers: {"nozzle": °C, "bed": °C}; the printer leaves six small discs of filament."""
    body = _camera_body()
    return _camera_call(lambda: {"marks": camera_cal.make_marks(body.get("nozzle", 210), body.get("bed", 60))})


@app.route("/api/camera/calibration/markers", methods=["POST"])
def api_camera_markers():
    """{"file": path}: the G-code that printed the markers; where the six pyramids are is read from it."""
    body = _camera_body()
    return _camera_call(lambda: {"markers": camera_cal.use_marker_file(body.get("file"))})


@app.route("/api/camera/gcode-files", methods=["GET"])
def api_camera_gcode_files():
    return _camera_call(lambda: {"files": camera_cal.gcode_files()})


@app.route("/api/camera/markers.stl", methods=["GET"])
def api_camera_markers_stl():
    """The six pyramids to print (sized for this printer's bed): slice it with your usual settings and print it."""
    try:
        data = camera_cal.markers_stl()
    except Exception as error:
        return jsonify({"ok": False, "error": bt("Klipper does not answer: {error}", _lang(), error=error)}), 502
    return Response(data, mimetype="model/stl", headers={"Content-Disposition": 'attachment; filename="klippeye-camera-markers.stl"', "Cache-Control": "no-store"})


@app.route("/api/camera/calibration/point", methods=["POST"])
def api_camera_point():
    body = _camera_body()
    return _camera_call(lambda: {"point": camera_cal.add_point(str(body.get("target", "")), body.get("u"), body.get("v"))})


@app.route("/api/camera/calibration/forget", methods=["POST"])
def api_camera_forget_point():
    body = _camera_body()
    return _camera_call(lambda: camera_cal.forget_point(str(body.get("target", ""))))


@app.route("/api/camera/calibration/find", methods=["POST"])
def api_camera_find():
    """1.29 {"target": id}: goes to that nozzle point and looks for the nozzle tip by itself (the template of the one tapped
    by hand). -> the proposal; it becomes a point with /accept (or with a tap)."""
    body = _camera_body()
    return _camera_call(lambda: {"proposal": camera_cal.find_tip(str(body.get("target", "")))})


@app.route("/api/camera/calibration/find-all", methods=["POST"])
def api_camera_find_all():
    """1.29: every nozzle point not taken yet, in the background ({"stop": true} stops after the point being done)."""
    body = _camera_body()
    return _camera_call(lambda: {"auto": camera_cal.stop_finding() if body.get("stop") is True else camera_cal.find_all()})


@app.route("/api/camera/calibration/accept", methods=["POST"])
def api_camera_accept():
    """1.29: the proposals found become points ({"targets": [...]} for some of them)."""
    body = _camera_body()
    ids = body.get("targets") if isinstance(body.get("targets"), list) else None
    return _camera_call(lambda: camera_cal.accept(ids))


@app.route("/api/camera/calibration/fit", methods=["POST"])
def api_camera_fit():
    if not HAS_CV2:
        return jsonify({"ok": False, "error": bt("OpenCV is missing on the Raspberry", _lang())}), 500
    return _camera_call(lambda: {"fit": camera_cal.fit()})


def _view_changed():
    """1.132.2: a calibration saved or forgotten: the monitor looks at another part of the picture, so the false alarms
    and the personal layer are described again on that view. -> nothing (for _camera_call)."""
    threading.Thread(target=refresh_false_alarms, name="false-alarms", daemon=True).start()
    if personal_stale():
        train_personal_later("new calibration")


@app.route("/api/camera/calibration/save", methods=["POST"])
def api_camera_save():
    def save():
        saved = camera_cal.save() and camera_cal.summary()["saved"]
        if saved:
            _view_changed()
        return {"saved": saved}
    return _camera_call(save)


@app.route("/api/camera/calibration/reset", methods=["POST"])
def api_camera_reset():
    return _camera_call(lambda: camera_cal.reset())


@app.route("/api/camera/calibration", methods=["DELETE"])
def api_camera_forget():
    def forget():
        done = camera_cal.forget()
        _view_changed()
        return done
    return _camera_call(forget)


# === PRINTER FUNCTIONS (phase 5b): the macros KlippEye writes into klippeye_macros.cfg ==================================
import printer_macros  # noqa: E402

MACRO_MESSAGES = (  # what printer_macros.py may answer, for the dictionaries (bt translates them)
    btn("the macro is empty"), btn("the macro is too long"), btn("only [gcode_macro NAME] sections can be saved here"),
    btn("{name} is not a valid macro name"), btn("the macro must be called {name}"),
    btn("{name} is announced as a filament change: it cannot also be created here"), btn("too many macros"),
    btn("{name} already exists in your configuration: choose another name"),
    btn("{name} is not a command of your printer: Klipper would not start with it"),
    btn("{name} is a macro of yours: Klipper would not start with it. Add a RESPOND line to it and use «A line in the console»"),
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
    """The macro KlippEye proposes for a function (park, wipe, load, unload, light_on, light_off), to edit before saving."""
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


@app.route("/api/camera/shape", methods=["POST"])
def api_camera_shape():
    """The size of the toolhead and of the gantry around the nozzle (mm): {"toolhead": {left, right, front, back, top, below},
    "gantry": {on, behind, depth, low, high}}; the values not given stay. The masks of the monitor use it at once."""
    return _camera_call(lambda: {"shape": camera_cal.set_shape(_camera_body())})


@app.route("/api/camera/bed_corner", methods=["POST"])
def api_camera_bed_corner():
    """1.136.0: {"corner": "x0y0" | "x1y0" | "x1y1" | "x0y1", "u", "v"}: a corner of the watched bed dragged on the live
    picture (fractions of the camera's own picture); the other two edges stay."""
    body = _camera_body()
    def drag():
        area = camera_cal.set_bed_corner(body.get("corner"), body.get("u"), body.get("v"))
        _view_changed()   # 1.156.0: the watched bed changed: the false alarms are described on the new view
        return {"bed": area}
    return _camera_call(drag)


@app.route("/api/camera/calibration/correction", methods=["POST"])
def api_camera_correction_undo():
    """1.127: {"undo": true}: the correction of a small move of the camera is not trusted: it goes (calibrate again)."""
    def undo():
        watch = camera_cal.undo_correction()
        _view_changed()
        return {"watch": watch, "usable": camera_cal.usable()}
    return _camera_call(undo)


@app.route("/api/camera/overlay", methods=["GET"])
def api_camera_overlay():
    """Where the nozzle, the toolhead and the bed are in the picture right now (saved calibration, or ?draft=1 the one
    just calculated): to see on the live picture whether the calibration is right."""
    def work():
        overlay = camera_cal.overlay(use_draft=request.args.get("draft") == "1")
        if overlay is None:
            raise ValueError("the camera is not calibrated")
        # phase 4c: the objects of the print running now (where the part is expected), when they are known
        objects, known = detector.zone.get("objects"), camera_cal.bed_area()[0]
        overlay["zone"] = None
        if objects and known and camera_cal.saved and request.args.get("draft") != "1":
            parts = print_zone.outlines(camera_cal.calibration(), objects, overlay["position"][2], known[0], known[1])
            overlay["zone"] = {"source": detector.zone.get("source"), "objects": len(objects),
                               "expected": [[[round(u, 4), round(v, 4)] for u, v in p] for p in parts["expected"]]}
        return overlay
    response = _camera_call(work)
    if isinstance(response, Response):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/camera/check", methods=["POST"])
def api_camera_check():
    """Has the camera moved since the calibration? Compares a new picture with the one taken then."""
    if not HAS_CV2:
        return jsonify({"ok": False, "error": bt("OpenCV is missing on the Raspberry", _lang())}), 500
    def check():
        watch = camera_cal.check_moved()
        _view_changed()
        return {"watch": watch}
    return _camera_call(check)
# === end CAMERA CALIBRATION ===========================================================================================


# === THE CAMERA PICTURE AND THE AI'S ANALYSIS ASKED BY HAND =============================================================

@app.route("/api/print/snapshot", methods=["GET"])
def api_print_snapshot():
    """The camera's picture, as the camera made it."""
    try:
        return relay(requests.get(snapshot_url(), timeout=5, stream=True))
    except requests.RequestException as error:
        return jsonify({"error": str(error)}), 502


def _camera_jpeg():
    """The camera's picture for the AI: at the AI's size when OpenCV is there, else as the camera made it. None: no picture."""
    answer = fetch_picture(snapshot_url(), 6)
    if not answer.ok or len(answer.content) < 1000:
        return None
    frame = cv2.imdecode(np.frombuffer(answer.content, np.uint8), cv2.IMREAD_COLOR) if HAS_CV2 else None
    return ai_jpeg(frame) if frame is not None else answer.content


PRINT_ANALYSIS_PROMPT = """You are a 3D printing expert, specialised in detecting failed prints.

Analyse this picture of the print in progress.

TELEMETRY:
- State: {state}
- File: {filename}
- Progress: {progress:.1f}%
- Hotend: {hotend:.1f}°C / target {hotend_target:.1f}°C
- Bed: {bed:.1f}°C
- Print stats: {print_stats}
- REAL_PRINT_STARTED: {started} ({reason})
- File position: {file_position}/{file_size}

CRITICAL RULE AGAINST A FALSE EMPTY BED:
- If REAL_PRINT_STARTED is False (heating, mesh, homing, calibration, purge not started yet):
  - NEVER report "empty bed" as an error
  - CONTINUE with the note "heating/calibration in progress, an empty bed is normal"
- If REAL_PRINT_STARTED is True BUT progress < 3% or file position < 5%:
  - An empty bed is NORMAL if you see no part: the first layer may still be thin or transparent
  - Ask for confidence >= 85% to report an empty bed in the first layers
  - If you see a shadow, a reflection or a faint outline on the bed, it is still a valid print = CONTINUE
- ONLY when REAL_PRINT_STARTED is True AND progress > 5% AND file position > 10% may you report an empty bed, with confidence >= 70%
- LOOK CAREFULLY: if you see even a dot, a line or an edge on the bed, it is NOT empty
- The picture is high resolution: use the detail to tell a clean bed from a thin first layer

TASK:
1) Detect SPAGHETTI (tangled filament, extrusion in the air)
2) Detect an EMPTY BED (part detached, empty bed while printing)
3) Detect a LAYER SHIFT
4) Detect WARPING / failed adhesion
5) Detect a CLOGGED NOZZLE / under-extrusion
6) Give a confidence % for each one
7) Suggest an action: CONTINUE / PAUSE / CANCEL

Write the texts in {language}; keep the JSON keys and the action words in English.
Structured JSON + a short explanation:
{{
  "spaghetti": {{"detected": true/false, "confidence": 0-100, "note": "..."}},
  "empty_bed": {{"detected": true/false, "confidence": 0-100}},
  "layer_shift": {{"detected": true/false, "confidence": 0-100}},
  "warping": {{"detected": true/false}},
  "action": "CONTINUE|PAUSE|CANCEL",
  "summary": "short sentence"
}}
Then add a markdown section with a detailed explanation.
"""


@app.route("/api/print/analyze", methods=["POST", "GET"])
def api_print_analyze():
    """The AI's opinion on the print, asked by hand: a camera picture and what the printer is doing, to the monitor's
    AI service. The answer is the AI's text (a JSON verdict and an explanation); the monitor's own alarms are not touched."""
    language = _lang()
    if not detector.ai_online:
        return jsonify({"error": bt("The online AI is switched off: only the local model judges the print (Settings → AI monitor → The AI service).", language), "online_off": True}), 409
    try:
        target = ai_services.resolve(_read_ai_file(), "monitor", detector.ai_model)   # 1.27: the monitor's service and model
    except ai_services.AiError:
        return jsonify({"error": bt("API key not set", language), "howto": bt(AI_SETUP_HINT, language)}), 401
    try:
        picture = _camera_jpeg()
    except Exception as error:  # noqa: BLE001 - the camera down, a picture that cannot be read
        print(f"[PRINT-AI] snapshot error: {error}")
        picture = None
    if not picture:
        return jsonify({"error": bt("Cannot take a camera snapshot: check the camera on the Home page", language)}), 500

    try:
        telemetry = moonraker_status("print_stats&extruder&heater_bed&display_status&toolhead&virtual_sdcard&gcode_move")
    except Exception as error:  # noqa: BLE001
        telemetry = {"error": str(error)}
    print_stats, sd = telemetry.get("print_stats") or {}, telemetry.get("virtual_sdcard") or {}
    extruder = telemetry.get("extruder") or {}
    state, filename = print_stats.get("state", "unknown"), print_stats.get("filename", "")
    progress = ((telemetry.get("display_status") or {}).get("progress") or 0) * 100
    started, reasons = real_print_check(telemetry, detector.min_progress, detector.hotend_tol, detector.warmup)
    prompt = PRINT_ANALYSIS_PROMPT.format(
        state=state, filename=filename, progress=progress, hotend=extruder.get("temperature") or 0, hotend_target=extruder.get("target") or 0,
        bed=(telemetry.get("heater_bed") or {}).get("temperature") or 0, print_stats=print_stats, started=started,
        reason="; ".join(reasons) or "ok - real print started", file_position=sd.get("file_position", 0), file_size=sd.get("file_size", 0),
        language=LANGUAGE_NAMES.get(language, "English"))
    messages = [
        {"role": "system", "content": "You are an expert in detecting failed 3D prints. Always answer with JSON + markdown."},
        {"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(picture).decode("ascii")}},
        ]},
    ]
    try:
        answer = ai_services.chat(target, messages, temperature=0.2, max_tokens=1800, timeout=60)
        if not answer.ok and answer.status_code not in (401, 403, 429):
            # a model that cannot see pictures (or a service that refuses them): the telemetry only, saying so
            print(f"[PRINT-AI] vision failed {answer.status_code}: {answer.text[:500]}")
            answer = ai_services.chat(target, [
                {"role": "system", "content": "3D printing expert"},
                {"role": "user", "content": prompt + "\n\n[NOTE: the picture could not be sent to this model: analyse the telemetry only and say that a model that sees pictures is needed (Settings > AI monitor > The AI service)]"},
            ], temperature=0.3, max_tokens=1200, timeout=40)
        if not answer.ok:
            return jsonify({"error": "%s API error %s: %s" % (target["name"], answer.status_code, ai_services.error_detail(answer) or answer.text[:1000]), "model": target["model"]}), 500
        analysis = ai_services.answer_text(answer)
    except (requests.RequestException, ValueError) as error:
        return jsonify({"error": "print analyze failed: %s" % error}), 500
    return jsonify({"ok": True, "provider": target["provider"], "model": target["model"], "state": state, "filename": filename,
                    "progress": progress, "telemetry": telemetry, "analysis": analysis})



# start the detector when cv2 is there (unless switched off in the menu: Monitor thresholds > Monitor on)
try:
    if HAS_CV2 and backend_config.snapshot()["enabled"]:
        detector.start()
        print("[OPENCV] Detector started (it checks while printing)")
    elif HAS_CV2:
        detector.enabled = False
        detector.stats["status"] = "stopped"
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
    port = data.get("port")
    return {"enabled": bool(data.get("enabled")), "port": port if isinstance(port, int) and 1024 <= port <= 65535 and port != PORT else HTTPS_DEFAULT_PORT}


def _https_apply(settings):
    """Starts or stops the relay as `settings` say; the error (a port taken, no openssl...) is kept for the page.
    1.94: with KlippEye at the Raspberry's own address nginx serves HTTPS on port 443 instead (the relay stays off)."""
    if settings["enabled"] and web_status().get("main"):
        if _HTTPS["relay"]:
            _HTTPS["relay"].stop()
            _HTTPS["relay"] = None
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
        except (TypeError, ValueError):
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
        return answer
    try:
        query = "&".join(urllib.parse.quote(name) + ("=" + ",".join(fields) if fields else "") for name, fields in objects.items())
        r = requests.get(f"{MOONRAKER_URL}/printer/objects/query?{query}", timeout=3)
        r.raise_for_status()
        return r.json().get("result", {}).get("status", {})
    except Exception:  # noqa: BLE001 - Moonraker not there now: nothing published this time
        return None


def _mqtt_read_ai():
    if not detector.enabled:
        return {"state": "off", "alarm": False, "summary": ""}
    if not detector.in_print:
        return {"state": "idle", "alarm": False, "summary": ""}
    la = detector.last_analysis or {}
    analysis = la.get("analysis") or {}
    alarm = analysis.get("action") in ("PAUSE", "CANCEL") and la.get("answer") not in ("false", "ignore")
    return {"state": "alarm" if alarm else "watching", "alarm": alarm, "summary": str(analysis.get("summary") or "")[:200] if alarm else ""}


def _mqtt_read_lights():
    """The lights of Settings › Printer functions, resolved as the dashboard does (printer_lights.py)."""
    objects = requests.get(f"{MOONRAKER_URL}/printer/objects/list", timeout=5).json().get("result", {}).get("objects", [])
    configfile = requests.get(f"{MOONRAKER_URL}/printer/objects/query?configfile=settings,config", timeout=8).json().get("result", {}).get("status", {}).get("configfile", {})
    try:
        commands = requests.get(f"{MOONRAKER_URL}/printer/gcode/help", timeout=5).json().get("result", {})
    except Exception:  # noqa: BLE001
        commands = {}
    lights = ((_mqtt_dashboard_settings().get("functions") or {}).get("lights")) or {}
    return printer_lights.resolve(lights, printer_lights.outputs_from(objects, configfile), printer_lights.macros_from(configfile), commands)


def _mqtt_print_action(word):
    try:
        r = requests.post(f"{MOONRAKER_URL}/printer/print/{word}", timeout=10)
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


BACKEND_NICE = 10   # 1.129: lower than Klipper and Moonraker (0): judging a picture never keeps the printer waiting


def lower_priority(target=BACKEND_NICE):
    """Raises this process's niceness to `target` when it is lower (the service file does it too, since 1.129: this covers
    the services installed before, whose file is rewritten only by a new install). -> the niceness now, or None."""
    try:
        now = os.nice(0)
        if now < target:
            now = os.nice(target - now)
        return now
    except (OSError, AttributeError):
        return None


if __name__ == "__main__":
    lower_priority()
    threading.Thread(target=_repair_at_startup, name="repair", daemon=True).start()
    threading.Thread(target=_schedule_loop, name="schedule", daemon=True).start()
    threading.Thread(target=_restart_on_new_release, name="new-release", daemon=True).start()
    threading.Thread(target=refresh_false_alarms, name="false-alarms", daemon=True).start()   # 1.125: a new base model came with an update
    if personal_stale():
        train_personal_later("new base model or view")   # 1.130: what this printer learned, taught again from its examples
    keep_examples_later()   # 1.125: the examples taught before this release, copied apart once
    _https_apply(_https_settings())  # 1.93: the encrypted entrance, when it was switched on
    _mqtt_apply(_mqtt_settings())  # 1.100: Home Assistant / MQTT, when set up
    print(f"KlippEye backend {RELEASE} (api {API_LEVEL}) - data in {DATA_DIR} - settings {'read from ' + MONITOR_CONFIG_PATH if backend_config.saved else 'default (no saved file)'}")
    serve_forever()
