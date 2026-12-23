"""1.171.0: the notification services besides ntfy and Firebase (Telegram, Discord, e-mail, Pushover, Gotify), each against
a fake server on this computer (no network). Usage: python3 test_services.py"""
import base64
import email
import email.policy
import json
import os
import socketserver
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "notifier"))
import klippeye_notifier as vn  # noqa: E402

FAILS = []


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)[:600]) if extra != "" and not cond else ""))


PICTURE = b"\xff\xd8\xff\xe0" + b"jpeg" * 200


def parts(content_type, body):
    """{name: bytes} of a multipart/form-data body."""
    message = email.message_from_bytes(b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body, policy=email.policy.HTTP)
    return {part.get_param("name", header="content-disposition"): part.get_payload(decode=True) for part in message.iter_parts()}


class Fake(BaseHTTPRequestHandler):
    """Telegram, Discord, Pushover and Gotify, told apart by the path; a "bad" credential gets each service's own error."""
    got = []
    refuse_photo = 0  # the status answered to a request that carries the photo

    def log_message(self, *a):
        pass

    def answer(self, status, body):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "image/jpeg" if isinstance(body, bytes) else "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/camera/snapshot":
            return self.answer(200, PICTURE)
        self.answer(404, {})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        Fake.got.append({"path": self.path, "type": self.headers.get("Content-Type", ""), "headers": dict(self.headers), "body": raw})
        if Fake.refuse_photo and PICTURE in raw:
            return self.answer(Fake.refuse_photo, {"description": "no photo"})
        bad = "bad" in self.path or b"bad" in raw or self.headers.get("X-Gotify-Key") == "bad"
        if self.path.startswith("/bot"):
            return self.answer(401, {"ok": False, "error_code": 401, "description": "Unauthorized"}) if bad else self.answer(200, {"ok": True})
        if self.path.startswith("/discord"):
            return self.answer(404, {"message": "Unknown Webhook", "code": 10015}) if bad else self.answer(204, b"")
        if self.path.startswith("/pushover"):
            return self.answer(400, {"status": 0, "errors": ["application token is invalid"]}) if bad else self.answer(200, {"status": 1})
        if self.path.startswith("/gotify/message"):
            return self.answer(401, {"error": "Unauthorized", "errorCode": 401, "errorDescription": "you need to provide a valid access token"}) if bad else self.answer(200, {"id": 1})
        self.answer(404, {})


class FakeSmtp(socketserver.StreamRequestHandler):
    """Just enough SMTP for smtplib: EHLO, AUTH PLAIN, MAIL, RCPT, DATA, QUIT. The password "bad" is refused."""
    mails = []

    def say(self, line):
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        self.say("220 fake ESMTP")
        mail = {"auth": None, "to": [], "data": b""}
        while True:
            line = self.rfile.readline().decode(errors="replace").strip()
            if not line:
                return
            word = line.split(" ")[0].upper()
            if word == "EHLO":
                self.wfile.write(b"250-fake\r\n250 AUTH PLAIN LOGIN\r\n")
            elif word == "AUTH":
                user = base64.b64decode(line.split(" ")[2]).split(b"\0") if line.split(" ")[1].upper() == "PLAIN" else []
                mail["auth"] = (user[1].decode(), user[2].decode()) if len(user) == 3 else None
                self.say("235 ok" if mail["auth"] and user[2] != b"bad" else "535 5.7.8 Authentication credentials invalid")
            elif word in ("MAIL", "RSET", "NOOP"):
                self.say("250 ok")
            elif word == "RCPT":
                mail["to"].append(line.split(":", 1)[1].strip("<> "))
                self.say("250 ok")
            elif word == "DATA":
                self.say("354 go on")
                data = b""
                while not data.endswith(b"\r\n.\r\n"):
                    data += self.rfile.readline()
                mail["data"] = data
                FakeSmtp.mails.append(mail)
                self.say("250 queued")
            elif word == "QUIT":
                self.say("221 bye")
                return
            else:
                self.say("502 not here")


web = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % web.server_address[1]
smtp = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeSmtp)
smtp.daemon_threads = True
threading.Thread(target=smtp.serve_forever, daemon=True).start()
vn.TELEGRAM_API = BASE
vn.PUSHOVER_API = BASE + "/pushover"

SERVICES = {
    "telegram": {"token": "123456:ABC-def_ghi", "chat_id": "-100200"},
    "discord": {"webhook": BASE + "/discord/123/xyz"},
    "email": {"host": "127.0.0.1", "port": str(smtp.server_address[1]), "tls": "none", "user": "me@example.org", "password": "pw", "to": "a@example.org, b@example.org"},
    "pushover": {"app_token": "apptoken", "user_key": "userkey"},
    "gotify": {"server": BASE + "/gotify", "app_token": "gtoken"},
}
config = vn.merge(vn.DEFAULT_CONFIG, dict(SERVICES, brain_url=BASE, title="KlippEye"))


def last():
    return Fake.got[-1]


error = vn.Notice("error", "Printer error: shutdown")
error.picture = PICTURE
plain = vn.Notice("complete", "Print completed!")
plain.picture = b""

# ---- ready: every service needs its own fields; make_senders lists all seven in order
ok("1.171.0: every service is ready with its fields", all(ready(config) for name, ready, _ in vn.SENDERS if name in SERVICES))
ok("... and not ready without them", not any(ready(vn.DEFAULT_CONFIG) for name, ready, _ in vn.SENDERS))
ok("... make_senders goes through all seven channels", [name for name, _, _ in vn.SENDERS] == ["ntfy", "firebase", "telegram", "discord", "email", "pushover", "gotify"]
   and [name for name, _ in vn.make_senders(config)] == ["telegram", "discord", "email", "pushover", "gotify"], vn.make_senders(config))

# ---- Telegram
vn.TelegramSender(config).send(error)
got = last()
p = parts(got["type"], got["body"])
ok("... Telegram with a picture: sendPhoto, chat, title and text in the caption, the photo", got["path"] == "/bot123456:ABC-def_ghi/sendPhoto" and p["chat_id"] == b"-100200"
   and p["caption"].decode() == "KlippEye\nPrinter error: shutdown" and p["photo"] == PICTURE, (got["path"], p.keys()))
vn.TelegramSender(config).send(plain)
body = json.loads(last()["body"])
ok("... Telegram without a picture: sendMessage with title and text", last()["path"].endswith("/sendMessage") and body == {"chat_id": "-100200", "text": "KlippEye\nPrint completed!"}, body)
try:
    vn.TelegramSender(vn.merge(config, {"telegram": {"token": "1:bad", "chat_id": "1"}})).send(plain)
    ok("... Telegram refusing the token: a SendError", False)
except vn.SendError as e:
    ok("... Telegram refusing the token: a SendError with Telegram's message, not retried", "401" in str(e) and "Unauthorized" in str(e) and not e.retry, e)

# ---- Discord
vn.DiscordSender(config).send(error)
got = last()
p = parts(got["type"], got["body"])
ok("... Discord with a picture: multipart, title and text in the content, the file", got["path"] == "/discord/123/xyz" and json.loads(p["payload_json"]) == {"content": "**KlippEye**\nPrinter error: shutdown"} and p["files[0]"] == PICTURE, p.keys())
vn.DiscordSender(config).send(plain)
ok("... Discord without a picture: JSON content", json.loads(last()["body"]) == {"content": "**KlippEye**\nPrint completed!"}, last()["body"])
try:
    vn.DiscordSender(vn.merge(config, {"discord": {"webhook": BASE + "/discord/bad"}})).send(plain)
    ok("... Discord with a deleted webhook: a SendError", False)
except vn.SendError as e:
    ok("... Discord with a deleted webhook: a SendError with Discord's message", "404" in str(e) and "Unknown Webhook" in str(e), e)

# ---- Pushover
vn.PushoverSender(config).send(error)
p = parts(last()["type"], last()["body"])
ok("... Pushover: token, user, title, text, high priority for an error, the picture as attachment", last()["path"] == "/pushover" and p["token"] == b"apptoken" and p["user"] == b"userkey"
   and p["title"] == b"KlippEye" and p["message"] == b"Printer error: shutdown" and p["priority"] == b"1" and p["attachment"] == PICTURE, p.keys())
vn.PushoverSender(config).send(plain)
p = parts(last()["type"], last()["body"])
ok("... Pushover: normal priority for a finished print, no attachment without a picture", p["priority"] == b"0" and "attachment" not in p, p)
try:
    vn.PushoverSender(vn.merge(config, {"pushover": {"app_token": "bad", "user_key": "u"}})).send(plain)
    ok("... Pushover refusing the token: a SendError", False)
except vn.SendError as e:
    ok("... Pushover refusing the token: a SendError with Pushover's message", "400" in str(e) and "application token is invalid" in str(e), e)

# ---- Gotify
vn.GotifySender(config).send(error)
got = last()
ok("... Gotify: /message with the app token in a header, title, text and priority", got["path"] == "/gotify/message" and got["headers"].get("X-Gotify-Key") == "gtoken"
   and json.loads(got["body"]) == {"title": "KlippEye", "message": "Printer error: shutdown", "priority": 10}, got)
try:
    vn.GotifySender(vn.merge(config, {"gotify": {"server": BASE + "/gotify", "app_token": "bad"}})).send(plain)
    ok("... Gotify refusing the token: a SendError", False)
except vn.SendError as e:
    ok("... Gotify refusing the token: a SendError with Gotify's message", "401" in str(e) and "valid access token" in str(e), e)

# ---- e-mail
vn.EmailSender(config).send(error)
mail = FakeSmtp.mails[-1]
message = email.message_from_bytes(mail["data"][:-5], policy=email.policy.default)
attached = [part.get_content() for part in message.iter_attachments()]
ok("... e-mail: signed in, to both addresses, subject with title and text, urgent priority, the picture attached", mail["auth"] == ("me@example.org", "pw") and mail["to"] == ["a@example.org", "b@example.org"]
   and message["Subject"] == "KlippEye: Printer error: shutdown" and message["X-Priority"] == "1" and message["From"] == "me@example.org" and attached == [PICTURE]
   and "Printer error: shutdown" in message.get_body(("plain",)).get_content(), (mail["auth"], mail["to"], dict(message)))
vn.EmailSender(config).send(plain)
message = email.message_from_bytes(FakeSmtp.mails[-1]["data"][:-5], policy=email.policy.default)
ok("... e-mail without a picture: no attachment, no urgent priority", list(message.iter_attachments()) == [] and message["X-Priority"] is None, dict(message))
vn.EmailSender(config).send(vn.Notice("custom", "Layer 10\nreached"))
message = email.message_from_bytes(FakeSmtp.mails[-1]["data"][:-5], policy=email.policy.default)
ok("... e-mail of a text of your own on two lines: one-line subject, both lines in the body", message["Subject"] == "KlippEye: Layer 10 reached" and message.get_body(("plain",)).get_content().split() == ["Layer", "10", "reached"], dict(message))
try:
    vn.EmailSender(vn.merge(config, {"email": dict(SERVICES["email"], password="bad")})).send(plain)
    ok("... e-mail with a wrong password: a SendError", False)
except vn.SendError as e:
    ok("... e-mail with a wrong password: a SendError with the server's message, not retried", "535" in str(e) and "credentials invalid" in str(e) and not e.retry, e)
try:
    vn.EmailSender(vn.merge(config, {"email": dict(SERVICES["email"], port="1")})).send(plain)
    ok("... e-mail server not reachable: a SendError", False)
except vn.SendError as e:
    ok("... e-mail server not reachable: a SendError that is retried", e.retry, e)

# ---- 1.201.9: a service that will not take the photo still gets the text
for path, status, text_alone in (("telegram", 400, True), ("telegram", 413, True), ("discord", 400, True), ("discord", 413, True),
                                 ("pushover", 400, True), ("pushover", 413, True), ("telegram", 401, False), ("discord", 401, False), ("pushover", 401, False)):
    Fake.refuse_photo = status
    before = len(Fake.got)
    try:
        {"telegram": vn.TelegramSender, "discord": vn.DiscordSender, "pushover": vn.PushoverSender}[path](config).send(error)
        sent = True
    except vn.SendError:
        sent = False
    second = Fake.got[-1]["body"]
    ok("1.201.9: %s answering %d to a photo: %s" % (path, status, "the text goes alone" if text_alone else "a SendError, nothing more"),
       sent == text_alone and len(Fake.got) - before == (2 if text_alone else 1) and (not text_alone or (b"Printer error" in second and PICTURE not in second)), (sent, len(Fake.got) - before))
Fake.refuse_photo = 0

vn.EmailSender(config).send(plain)
message = email.message_from_bytes(FakeSmtp.mails[-1]["data"][:-5], policy=email.policy.default)
ok("1.201.9: an e-mail has a Date and a Message-ID of its own, without this computer's name", bool(message["Date"] and message["Date"].datetime)
   and str(message["Message-ID"]).endswith("@klippeye>"), (message["Date"], message["Message-ID"]))

# ---- the picture is fetched once from the backend, only when a channel takes one
ok("... the camera's photo is read from the backend", vn.fetch_picture(config) == PICTURE)
ok("... no photo (backend down): an empty picture, the text still goes", vn.fetch_picture(vn.merge(config, {"brain_url": "http://127.0.0.1:1"})) == b"")
channels = vn.Channels(config)
before = len(Fake.got)
n = vn.Notice("complete", "Done")
channels.send(n)
ok("... Channels: the notice gets the photo and every service has it", n.picture == PICTURE and n.sent_to == {"telegram", "discord", "email", "pushover", "gotify"} and len(Fake.got) - before == 4, (n.sent_to, len(Fake.got) - before))
gotify_only = vn.Channels(vn.merge(vn.DEFAULT_CONFIG, {"gotify": SERVICES["gotify"], "brain_url": "http://127.0.0.1:1"}))
n = vn.Notice("complete", "Done")
gotify_only.send(n)
ok("... a channel that takes no picture: the photo is not asked for", n.picture is None and n.sent_to == {"gotify"}, n.picture)

# ---- a saved address urllib cannot use: the others still send, and the error never shows the address or its secret
broken = vn.merge(vn.DEFAULT_CONFIG, {"discord": {"webhook": "https://discord.com:abc/api/webhooks/1/SECRETXYZ"}, "gotify": SERVICES["gotify"], "brain_url": "http://127.0.0.1:1"})
n = vn.Notice("complete", "Done")
try:
    vn.Channels(broken).send(n)
    ok("1.171.0 review: a webhook with port «abc» is a SendError", False)
except vn.SendError as e:
    ok("1.171.0 review: a webhook with port «abc»: Gotify still sends, the error is not retried and holds no address or secret",
       n.sent_to == {"gotify"} and not e.retry and "SECRETXYZ" not in str(e) and "discord.com" not in str(e) and str(e).startswith("discord:"), (n.sent_to, e))
n = vn.Notice("complete", "Done")
try:
    vn.Channels(vn.merge(config, {"discord": {"webhook": BASE + "/discord/bad"}})).send(n)
except vn.SendError:
    pass
ok("1.174.1: a notice that failed does not keep its photo for the retries", n.picture == b"", len(n.picture or b""))
results = vn.send_test(broken)
ok("... the test goes on to Gotify and says nothing of the secret", [(r["channel"], r["ok"]) for r in results] == [("discord", False), ("gotify", True)] and "SECRETXYZ" not in json.dumps(results), results)
_real_send = vn.GotifySender.send
vn.GotifySender.send = lambda self, notice: 1 / 0
try:
    n = vn.Notice("complete", "Done")
    try:
        vn.Channels(vn.merge(vn.DEFAULT_CONFIG, {"gotify": SERVICES["gotify"], "discord": SERVICES["discord"], "brain_url": "http://127.0.0.1:1"})).send(n)
    except vn.SendError as e:
        ok("... any other failure of one channel: the next one still sends", n.sent_to == {"discord"} and "ZeroDivisionError" in str(e), (n.sent_to, e))
finally:
    vn.GotifySender.send = _real_send

class Broken(BaseHTTPRequestHandler):
    """Says it sends 100 bytes and closes after 3: an answer cut short (http.client.IncompleteRead)."""
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200); self.send_header("Content-Type", "image/jpeg"); self.send_header("Content-Length", "100"); self.end_headers(); self.wfile.write(b"abc")
    do_POST = do_GET


cut = ThreadingHTTPServer(("127.0.0.1", 0), Broken)
threading.Thread(target=cut.serve_forever, daemon=True).start()
CUT = "http://127.0.0.1:%d" % cut.server_address[1]
try:
    vn.GotifySender(vn.merge(config, {"gotify": {"server": CUT, "app_token": "t"}})).send(plain)
    ok("1.171.0 review 2: an answer cut short is a SendError", False)
except vn.SendError as e:
    ok("1.171.0 review 2: an answer cut short is a «not reachable» SendError that is retried", e.retry and "not reachable" in str(e), e)
ok("... and a cut photo from the backend is no photo", vn.fetch_picture(vn.merge(config, {"brain_url": CUT})) == b"")
cut.shutdown()

# ---- the test notification, all channels or one
results = vn.send_test(config)
ok("... the test goes through every service, each with its result", [(r["channel"], r["ok"]) for r in results] == [(name, True) for name in ("telegram", "discord", "email", "pushover", "gotify")], results)
results = vn.send_test(config, only="discord")
ok("... the test of one service only", [r["channel"] for r in results] == ["discord"] and parts(last()["type"], last()["body"])["files[0]"] == PICTURE, results)
results = vn.send_test(vn.merge(config, {"telegram": {"token": "1:bad", "chat_id": "1"}}), only="telegram")
ok("... a refused test says why", results[0]["ok"] is False and "Unauthorized" in results[0]["error"], results)

web.shutdown()
smtp.shutdown()
print("\nFAILED: %d %s" % (len(FAILS), FAILS) if FAILS else "\nALL PASS")
sys.exit(1 if FAILS else 0)
