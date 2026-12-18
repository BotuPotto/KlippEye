"""
Where the notifications go (phase 5c, release 1.20.0): the channels of the notification service, as the dashboard sees
and sets them (Settings -> Notifications).

    ntfy      the free ntfy app listens to a private topic: a random name made here ("klippeye-" + 16 letters and digits,
              about 80 bits: nobody guesses it). Whoever knows the topic can read the notifications, so it is shown only
              to the dashboard. The server is https://ntfy.sh unless the person runs one of their own.
    Firebase  set up by hand (service-account.json and "topic" in notifier.json, guide appendix A): only shown here.
    1.171.0: Telegram, Discord, e-mail, Pushover and Gotify (SERVICES). Their secrets are never sent back: "set" instead.

Everything lives in notifier.json in the data folder, the file the notification service reads (it notices the change by
itself, no restart). The other entries of the file are kept as they are.
"""
import functools
import json
import os
import re
import secrets
import string
import subprocess
import sys
import threading

NTFY_DEFAULT_SERVER = "https://ntfy.sh"
TOPIC_PREFIX = "klippeye-"
TOPIC_LETTERS = string.ascii_lowercase + string.digits
TOPIC_LENGTH = 16
TOPIC = re.compile(r"^[-_A-Za-z0-9]{1,64}$")
SERVER = re.compile(r"^https?://[A-Za-z0-9.\-]+(:\d{1,5})?(/[A-Za-z0-9._~\-/]*)?$")
TOKEN = re.compile(r"^[A-Za-z0-9._~+/=\-]{0,200}$")
# 1.171.0: all the channels one after the other: the photo 10 s, ntfy 20, Firebase 35 (sign-in + send), five services 15 each
TEST_TIMEOUT_S = 150
# 1.171.0: the other services, {field: (secret, allowed)}; READY repeats the notifier's *_ready (notifier/klippeye_notifier.py)
URL = re.compile(r"^(https?://[A-Za-z0-9.\-]{1,253}(:\d{1,5})?(/[!#-;=?-~]{0,500})?)?$")  # printable ASCII but " < >; a numeric port
SECRET = re.compile(r"^[A-Za-z0-9._~:\-]{0,200}$")
SERVICES = {
    "telegram": {"token": (True, SECRET), "chat_id": (False, re.compile(r"^(-?\d{1,20}|@[A-Za-z0-9_]{4,64})?$"))},
    "discord": {"webhook": (True, URL)},
    "email": {"host": (False, re.compile(r"^[A-Za-z0-9.\-]{0,253}$")),
              "port": (False, re.compile(r"^(6553[0-5]|655[0-2]\d|65[0-4]\d\d|6[0-4]\d{3}|[1-5]?\d{1,4})?$")),  # 0 to 65535
              "tls": (False, re.compile(r"^(starttls|ssl|none)$")), "user": (False, re.compile(r"^\S{0,200}$")), "password": (True, re.compile(r"^[^\r\n]{0,300}$")),
              "to": (False, re.compile(r"^([^\s@,]+@[^\s@,]+(\s*,\s*[^\s@,]+@[^\s@,]+)*)?$"))},
    "pushover": {"app_token": (True, SECRET), "user_key": (True, SECRET)},
    "gotify": {"server": (False, URL), "app_token": (True, SECRET)},
}
READY = {"telegram": ("token", "chat_id"), "discord": ("webhook",), "email": ("host", "to"), "pushover": ("app_token", "user_key"), "gotify": ("server", "app_token")}
# the Firebase topic built into the Android app up to 1.2.0, public in the repository: replaced by a secret one the first time
# an app of 1.3.0 or later asks for the settings (it no longer has a topic of its own: it takes the one of its Raspberry)
PUBLIC_FIREBASE_TOPICS = ("vzbot-pp3zt27qxb49fw3fsbvv",)


class ChannelError(ValueError):
    def __init__(self, text, **values):
        ValueError.__init__(self, text)
        self.values = values


# what this module may answer, for the dictionaries of the backend (bt translates them)
MESSAGES = (
    "notifier.json is damaged: fix it or delete it ({error})",
    "the server address must start with http:// or https://",
    "the access token has characters that are not allowed",
    "the address of the dashboard must start with http:// or https://",
    "this value is not valid: {field}",
)


def new_topic():
    return TOPIC_PREFIX + "".join(secrets.choice(TOPIC_LETTERS) for _ in range(TOPIC_LENGTH))


def _locked(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return wrapper


class NotifyChannels:
    def __init__(self, data_dir, repo_dir, write_json):
        self.path = os.path.join(data_dir, "notifier.json")
        self.data_dir = data_dir
        self.repo_dir = repo_dir
        self.write_json = write_json  # write_json_atomic of the backend
        self.lock = threading.RLock()   # 1.198.11: read, change and write of notifier.json in one step (two saves lose nothing)

    def _raw(self):
        """notifier.json as it is ({} when there is none yet). ChannelError when it is damaged."""
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as error:
            raise ChannelError(MESSAGES[0], error=error) from error
        if not isinstance(data, dict):
            raise ChannelError(MESSAGES[0], error="not a JSON object")
        return data

    def _firebase(self, raw):
        key = raw.get("service_account_file") or "service-account.json"
        if not isinstance(key, str):
            key = "service-account.json"
        key = key if os.path.isabs(key) else os.path.join(self.data_dir, key)
        return {"on": bool(raw.get("topic")) and os.path.isfile(key), "topic_set": bool(raw.get("topic")), "key_found": os.path.isfile(key)}

    def summary(self):
        """{ntfy: {enabled, server, topic, has_token, click, link}, firebase: {on, ...}, install_command}."""
        raw = self._raw()
        one = raw.get("ntfy") if isinstance(raw.get("ntfy"), dict) else {}
        server = str(one.get("server") or NTFY_DEFAULT_SERVER).rstrip("/")
        topic = str(one.get("topic") or "")
        ntfy = {
            "enabled": bool(one.get("enabled")) and bool(TOPIC.match(topic)),
            "server": server,
            "default_server": server == NTFY_DEFAULT_SERVER,
            "topic": topic,
            "has_token": bool(one.get("token")),
            "click": str(one.get("click") or ""),
            "link": subscribe_link(server, topic) if topic else "",
            "web": server + "/" + topic if topic else "",
        }
        services = {}
        for name, fields in SERVICES.items():
            one = raw.get(name) if isinstance(raw.get(name), dict) else {}
            shown = {key: ("set" if one.get(key) else "") if secret else str(one.get(key) or "") for key, (secret, _) in fields.items()}
            services[name] = dict(shown, on=all(one.get(key) for key in READY[name]))
        return {"ntfy": ntfy, "firebase": self._firebase(raw), "services": services, "install_command": "bash " + os.path.join(self.repo_dir, "scripts", "install.sh")}

    @_locked
    def for_app(self):
        """What the KlippEye app (1.3.0+) needs to receive on its own: the ntfy server, topic and token (when ntfy is on) and,
        only where Firebase is set up (the key is on this Raspberry), the Firebase topic. A topic that was public is replaced."""
        raw = self._raw()
        one = raw.get("ntfy") if isinstance(raw.get("ntfy"), dict) else {}
        topic = str(one.get("topic") or "")
        ntfy = None
        if one.get("enabled") and TOPIC.match(topic):
            ntfy = {"server": str(one.get("server") or NTFY_DEFAULT_SERVER).rstrip("/"), "topic": topic, "token": str(one.get("token") or "")}
        firebase_topic = ""
        if self._firebase(raw)["on"]:
            firebase_topic = str(raw.get("topic"))
            if firebase_topic in PUBLIC_FIREBASE_TOPICS or not TOPIC.match(firebase_topic):
                firebase_topic = "klippeye-fb-" + new_topic()[len(TOPIC_PREFIX):]
                raw["topic"] = firebase_topic
                self.write_json(self.path, raw, private=True)
        return {"ntfy": ntfy, "firebaseTopic": firebase_topic}

    @_locked
    def set_ntfy(self, body):
        """{enabled: bool, new_topic: bool, server: str, token: str | null, click: str}: only the keys given change.
        Turning ntfy on the first time makes the private topic."""
        raw = self._raw()
        one = dict(raw.get("ntfy")) if isinstance(raw.get("ntfy"), dict) else {}
        if "server" in body:
            server = str(body.get("server") or "").strip().rstrip("/") or NTFY_DEFAULT_SERVER
            if not SERVER.match(server):
                raise ChannelError(MESSAGES[1])
            one["server"] = server
        if "token" in body:
            token = str(body.get("token") or "").strip()
            if not TOKEN.match(token):
                raise ChannelError(MESSAGES[2])
            one["token"] = token
        if "click" in body:
            click = str(body.get("click") or "").strip()
            if click and not re.match(r"^https?://\S{1,300}$", click):
                raise ChannelError(MESSAGES[3])
            one["click"] = click
        if body.get("enabled") is True or body.get("enabled") is False:
            one["enabled"] = body["enabled"]
        if body.get("new_topic") is True or (one.get("enabled") and not TOPIC.match(str(one.get("topic") or ""))):
            one["topic"] = new_topic()
        one.setdefault("server", NTFY_DEFAULT_SERVER)
        raw["ntfy"] = one
        self.write_json(self.path, raw, private=True)
        return self.summary()

    @_locked
    def set_service(self, name, body):
        """1.171.0: {field: value, ...} of one service (SERVICES; only the fields given change; a secret written as "set",
        what a GET shows, stays as it is), or {remove: true}. KeyError for a service that is not one."""
        fields = SERVICES[name]
        raw = self._raw()
        if body.get("remove") is True:
            raw.pop(name, None)
        else:
            one = dict(raw.get(name)) if isinstance(raw.get(name), dict) else {}
            for key, (secret, allowed) in fields.items():
                if key not in body:
                    continue
                value = str(body[key] if body[key] is not None else "").strip()
                if secret and value == "set":  # shortcut: a secret that is the word "set" cannot be saved; no service makes one
                    continue
                if not allowed.match(value):
                    raise ChannelError(MESSAGES[4], field=key)
                one[key] = value
            raw[name] = one
        self.write_json(self.path, raw, private=True)
        return self.summary()

    def send_test(self, python=None, channel=None):
        """Runs the notification service's own test (every channel that is set up, or `channel` only): {results: [{channel, ok, error}]}."""
        program = os.path.join(self.repo_dir, "notifier", "klippeye_notifier.py")
        only = ["--channel", channel] if channel else []
        try:
            done = subprocess.run([python or sys.executable, program, "--config", self.path, "--test", "--json"] + only,
                                  capture_output=True, text=True, timeout=TEST_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return {"results": [], "error": "timeout"}
        for line in reversed(done.stdout.strip().splitlines()):
            try:
                answer = json.loads(line)
            except ValueError:
                continue
            if isinstance(answer, dict) and isinstance(answer.get("results"), list):
                return {"results": answer["results"]}
        return {"results": [], "error": (done.stdout + done.stderr).strip()[-300:]}


def subscribe_link(server, topic):
    """The link that opens the ntfy app on the phone and subscribes to the topic (ntfy://host/topic?display=KlippEye)."""
    secure = server.startswith("https://")
    host = server.split("://", 1)[1]
    return "ntfy://%s/%s?display=KlippEye%s" % (host, topic, "" if secure else "&secure=false")
