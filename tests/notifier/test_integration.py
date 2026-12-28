"""
klippeye_notifier.py against the real thing as far as it can be had here: the Moonraker/Brain stand-in used for the dashboard
tests, and a stand-in for Google (OAuth2 token endpoint that VERIFIES the RS256 signature of the sign-in, and the FCM
send endpoint that checks the token). Usage: python3 test_integration.py <dashboard html for the mock> <port>
"""
import json, os, signal, subprocess, sys, tempfile, threading, time, io, contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "notifier"))
sys.path.insert(0, os.path.join(HERE, "..", "ui"))
import klippeye_notifier as vn
from lib import Mock
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

html, port = sys.argv[1], int(sys.argv[2])
GPORT = port + 1
FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" else ""))

NOW = 1760000000
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()

from fake_google import Google

google = Google(KEY, GPORT); google.start()
mock = Mock(html, port)
import atexit; atexit.register(mock.stop)
TMP = tempfile.mkdtemp(prefix="vzn-")
KEYFILE = os.path.join(TMP, "service-account.json")
json.dump({"type": "service_account", "project_id": "klippeye-test", "private_key_id": "abc", "private_key": PEM, "client_email": "firebase-adminsdk@klippeye-test.iam.gserviceaccount.com", "token_uri": "http://127.0.0.1:%d/token" % GPORT}, open(KEYFILE, "w"))
CONFIG = {"moonraker_url": mock.base, "brain_url": mock.base, "service_account_file": KEYFILE, "topic": "klippeye-test-topic",
          "poll_seconds": 0.15, "ai_poll_seconds": 0.2, "pause_grace_seconds": 0.8, "retry_seconds": 0.3, "settings_poll_seconds": 0.3, "heartbeat_seconds": 1.0,
          "fcm_url": "http://127.0.0.1:%d/v1/projects/{project}/messages:send" % GPORT,
          "cooldown_seconds": {"error": 2, "runout": 2, "ai_pause": 1, "ai_cancel": 1, "paused": 0.2, "cancelled": 0.2, "complete": 0.2}}
CFG_PATH = os.path.join(TMP, "notifier.json"); json.dump(CONFIG, open(CFG_PATH, "w"))

def wait_for(pred, timeout=6.0, step=0.05):
    end = time.time() + timeout
    while time.time() < end:
        if pred(): return True
        time.sleep(step)
    return pred()
def quiet(seconds): time.sleep(seconds)
def mset(**kw): mock.set(**kw)

stop = threading.Event()
config = vn.load_config(CFG_PATH)
runner = threading.Thread(target=lambda: vn.run(config, False, stop), daemon=True)

# ================================================================================================ the run
mock.reset()
runner.start(); quiet(1.2)
ok("start: nothing is announced for what is already there (an old verdict, nothing printing)", google.kinds() == [], google.kinds())

mset(print_state="printing"); quiet(0.6)
ok("a print starting says nothing", google.kinds() == [])
mset(print_state="complete")
ok("COMPLETE: the push goes out with the asked text", wait_for(lambda: google.kinds() == ["complete"]) and google.bodies() == ["Print completed!"], (google.kinds(), google.bodies()))
m = google.messages[0]["payload"]["message"]
ok("... to the right topic, title, channel and project, signed in with a verified token", m["topic"] == "klippeye-test-topic" and m["notification"]["title"] == "KlippEye" and m["android"]["notification"]["channel_id"] == "stampa" and google.messages[0]["project"] == "klippeye-test" and google.messages[0]["token"].startswith("tok-") and not google.sign_errors, (m, google.sign_errors))
ok("... and Google was asked for ONE token", google.token_requests == 1, google.token_requests)

mset(print_state="printing"); quiet(0.5); mset(print_state="cancelled")
ok("CANCELLED", wait_for(lambda: google.kinds() == ["complete", "cancelled"]) and google.bodies()[-1] == "Print cancelled!", google.bodies())

mset(print_state="printing"); quiet(0.5); n = len(google.kinds()); mset(print_state="paused"); quiet(0.4)
ok("PAUSE: not announced at once (waits to see whether a runout explains it)", len(google.kinds()) == n)
ok("PAUSE: announced after the grace time", wait_for(lambda: google.kinds()[n:] == ["paused"]) and google.bodies()[-1] == "Printer paused!", google.bodies())

mset(print_state="printing"); quiet(0.6); n = len(google.kinds())
mset(console_extra=[{"message": "echo: O2S: Printer paused due to filament runout!", "time": NOW + 100, "type": "response"}]); mset(print_state="paused")
ok("RUNOUT: the line in the console gives the filament push", wait_for(lambda: google.kinds()[n:] == ["runout"]) and google.bodies()[-1] == "Filament run out, change the spool!" and google.messages[-1]["payload"]["message"]["android"]["notification"]["channel_id"] == "allarmi", google.bodies())
quiet(2.0)
ok("RUNOUT: and NO second push for the pause it caused", google.kinds()[n:] == ["runout"], google.kinds()[n:])
mset(print_state="printing", console_extra=[]); quiet(0.6)

n = len(google.kinds()); mset(webhooks="shutdown", webhooks_msg="Shutdown due to M112 command")
ok("ERROR: Klipper in shutdown, with its own message (1.7)", wait_for(lambda: google.kinds()[n:] == ["error"]) and google.bodies()[-1] == "Printer error: Shutdown due to M112 command", google.bodies())
quiet(1.0); ok("ERROR: only one push while it stays in shutdown", google.kinds()[n:] == ["error"])
mset(webhooks="startup"); quiet(0.4); mset(webhooks="ready", print_state="standby"); quiet(1.0)
ok("a restart after the error says nothing more (and the print is not 'interrotta')", google.kinds()[n:] == ["error"], google.kinds()[n:])

n = len(google.kinds()); mset(print_state="printing"); quiet(0.5)
mset(analysis_action="CONTINUE"); quiet(0.5)
mset(analysis_action="PAUSE")
ok("AI: PAUSE verdict -> push with the asked text", wait_for(lambda: google.kinds()[n:] == ["ai_pause"]) and google.bodies()[-1] == "Print defects found, check and pause the print!" and google.messages[-1]["payload"]["message"]["android"]["notification"]["channel_id"] == "avvisi", google.bodies())
mset(analysis_action="CANCEL")
ok("AI: CANCEL verdict -> push with the asked text", wait_for(lambda: google.kinds()[n:] == ["ai_pause", "ai_cancel"]) and google.bodies()[-1] == "Serious print defects found, check and cancel the print" and google.messages[-1]["payload"]["message"]["android"]["notification"]["channel_id"] == "allarmi", google.bodies())
mset(analysis_action="CONTINUE"); quiet(0.8)
ok("AI: back to CONTINUE says nothing", google.kinds()[n:] == ["ai_pause", "ai_cancel"])
mset(print_state="standby"); quiet(0.5)

# ---------------------------------------------------------------------------------------------- when sending goes wrong
def trigger_complete():
    mset(print_state="printing"); quiet(0.5); mset(print_state="complete")
n = len(google.kinds()); google.send_attempts = 0; google.fail = [503, 500]
trigger_complete()
ok("SEND FAILS (503, 500): the push is retried and goes out", wait_for(lambda: len(google.kinds()) == n + 1, 8) and google.send_attempts == 3, (google.send_attempts, google.kinds()[n:]))

mset(print_state="standby"); quiet(0.5)
n = len(google.kinds()); google.send_attempts = 0; tokens_before = google.token_requests; google.reject_token_once = True
trigger_complete()
ok("TOKEN REFUSED (401): a new token is asked and the push goes out", wait_for(lambda: len(google.kinds()) == n + 1, 8) and google.token_requests == tokens_before + 1 and google.send_attempts == 2, (google.token_requests - tokens_before, google.send_attempts))

mset(print_state="standby"); quiet(0.5)
n = len(google.kinds()); google.send_attempts = 0; google.fail = [403]
trigger_complete(); quiet(2.0)
ok("FORBIDDEN (403): not retried (it would never work), the loop keeps running", len(google.kinds()) == n and google.send_attempts == 1, (google.send_attempts, len(google.kinds()) - n))
mset(print_state="standby"); quiet(0.5); n = len(google.kinds()); trigger_complete()
ok("... and the next event after that still goes out", wait_for(lambda: len(google.kinds()) == n + 1), google.kinds()[n:])

mset(print_state="standby"); quiet(0.5)
n = len(google.kinds()); google.stop()
trigger_complete(); quiet(1.5)
ok("NO INTERNET: nothing goes out, the loop keeps watching", len(google.kinds()) == n)
google.start()
ok("INTERNET BACK: the waiting push goes out by itself", wait_for(lambda: len(google.kinds()) == n + 1, 10), google.kinds()[n:])
mset(print_state="standby"); quiet(0.4)

# ---------------------------------------------------------------------------------------------- Moonraker unreachable
n = len(google.kinds()); mset(print_state="printing"); quiet(0.5)
mset(moonraker_down=True) if "moonraker_down" in open(os.path.join(HERE, "..", "ui", "mock_server.py")).read() else None
quiet(0.8); mset(moonraker_down=False, print_state="complete")
ok("Moonraker unreachable for a moment, and a print that ended meanwhile is announced when it is back", wait_for(lambda: google.kinds()[n:] == ["complete"], 6), google.kinds()[n:])
stop.set(); runner.join(timeout=5)
ok("the loop stops cleanly", not runner.is_alive())

# ================================================================================================ --check and --test
def capture(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): code = fn(*a)
    return code, buf.getvalue()
google.reset(); mock.reset()
code, text = capture(vn.command_check, vn.load_config(CFG_PATH))
ok("--check: everything OK -> exit 0, every line OK", code == 0 and text.count("OK") >= 5 and "ERROR" not in text and "All good" in text, text)
bad = dict(CONFIG, moonraker_url="http://127.0.0.1:9", service_account_file=os.path.join(TMP, "missing.json"), topic="")
badpath = os.path.join(TMP, "bad.json"); json.dump(bad, open(badpath, "w"))
code, text = capture(vn.command_check, vn.load_config(badpath))
ok("--check: wrong Moonraker address and no channel -> exit 1, each problem said in plain words", code == 1 and text.count("ERROR") == 1 and "Moonraker not reachable" in text and "No notification channel is set up" in text, text)
bad = dict(CONFIG, service_account_file=os.path.join(TMP, "missing.json"), topic="x"); json.dump(bad, open(badpath, "w"))
code, text = capture(vn.command_check, vn.load_config(badpath))
ok("--check: a Firebase topic without its key -> exit 1, said in plain words", code == 1 and "Firebase key not usable" in text, text)
bad = dict(CONFIG, topic=""); json.dump(bad, open(badpath, "w"))
code, text = capture(vn.command_check, vn.load_config(badpath))
ok("--check: a Firebase key without its topic -> exit 1, said in plain words", code == 1 and "has no \"topic\"" in text, text)
google.token_error = True
code, text = capture(vn.command_check, vn.load_config(CFG_PATH))
ok("--check: Google refuses the key -> exit 1 with the reason", code == 1 and "Google sign-in failed" in text and "Invalid JWT Signature" in text, text)
google.token_error = False
brainless = dict(CONFIG, brain_url="http://127.0.0.1:9"); p2 = os.path.join(TMP, "nobrain.json"); json.dump(brainless, open(p2, "w"))
code, text = capture(vn.command_check, vn.load_config(p2))
ok("--check: Brain unreachable is only a warning (exit 0)", code == 0 and "WARNING" in text and "Backend not reachable" in text, text)
code, text = capture(vn.command_test, vn.load_config(CFG_PATH))
ok("--test: sends the test push", code == 0 and google.kinds() == ["test"] and google.bodies() == ["Test notification: everything works!"] and google.messages[0]["payload"]["message"]["android"]["notification"]["channel_id"] == "stampa", (text, google.kinds()))
google.fail = [400]
code, text = capture(vn.command_test, vn.load_config(CFG_PATH))
ok("--test: when Google refuses, it says so and exits 1", code == 1 and "NOT sent" in text and "400" in text, text)


# ================================================================================================ version 1.1: the dashboard's settings, end to end
import urllib.request
def db_write(key, value):
    req = urllib.request.Request(mock.base + "/server/database/item", data=json.dumps({"namespace": "klippeye", "key": key, "value": value}).encode(), headers={"content-type": "application/json"}, method="POST")
    urllib.request.urlopen(req).read()
def db_read(key):
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/db").read())["db"].get("klippeye/" + key)
def print_actions():
    return json.loads(urllib.request.urlopen(mock.base + "/__mock/print_actions").read())
def settings_doc(**kw):
    d = {"notifications": kw.get("notifications", {}), "ai": {k: v for k, v in kw.items() if k in ("autoPause", "autoCancel", "confirmations", "minConfidence", "defects")}, "_t": int(time.time() * 1000)}
    if "language" in kw: d["language"] = kw["language"]
    return d

google.reset(); mock.reset()
stop2 = threading.Event()
runner2 = threading.Thread(target=lambda: vn.run(vn.load_config(CFG_PATH), False, stop2), daemon=True)
runner2.start(); quiet(1.0)
ok("1.1: the service tells the dashboard it is alive (key 'notifier': version, last sign of life)", wait_for(lambda: db_read("notifier") is not None) and db_read("notifier")["version"] == vn.__version__ and abs(db_read("notifier")["seen"] - time.time()) < 5 and db_read("notifier")["lastAction"] is None, db_read("notifier"))
seen_before = db_read("notifier")["seen"]
ok("1.1: ... and again after a while (heartbeat)", wait_for(lambda: db_read("notifier")["seen"] > seen_before, 5), (seen_before, db_read("notifier")["seen"]))

# the dashboard switches 'Print completed' off
db_write("settings", settings_doc(notifications={"complete": False})); quiet(0.8)
mset(print_state="printing"); quiet(0.5); mset(print_state="complete"); quiet(1.0)
ok("1.1: 'Print completed' switched off in the dashboard -> no push (within a few seconds, no restart)", google.kinds() == [], google.kinds())
ok("1.1: ... and the service reports which settings it applied (their stamp)", db_read("notifier")["applied"] == db_read("settings")["_t"], (db_read("notifier"), db_read("settings")))
db_write("settings", settings_doc(notifications={"complete": True})); quiet(0.8)
mset(print_state="printing"); quiet(0.5); mset(print_state="complete")
ok("1.1: switched on again -> the push goes out", wait_for(lambda: google.kinds() == ["complete"]), google.kinds())
mset(print_state="standby"); quiet(0.4)
# 1.3: the dashboard chooses Italian for the notifications
db_write("settings", settings_doc(language="it")); quiet(0.8)
n = len(google.kinds()); mset(print_state="printing"); quiet(0.5); mset(print_state="complete")
ok("1.3: Italian chosen in the dashboard -> the push is in Italian", wait_for(lambda: google.kinds()[n:] == ["complete"]) and google.bodies()[-1] == "Stampa completata!", google.bodies()[n:])
db_write("settings", settings_doc()); quiet(0.8)
mset(print_state="standby"); quiet(0.4)

# automatic pause
db_write("settings", settings_doc(autoPause=True)); quiet(0.8); n = len(google.kinds())
mset(print_state="printing", analysis_action="CONTINUE"); quiet(0.8)
mset(analysis_action="PAUSE")
ok("AUTO PAUSE: the service pauses the print through Moonraker", wait_for(lambda: print_actions() == ["pause"]), print_actions())
ok("... the push says it was done automatically", wait_for(lambda: google.kinds()[n:] == ["ai_pause"]) and google.bodies()[-1] == "Print defects found: print paused automatically.", google.bodies())
quiet(2.0)
ok("... and there is no second push ('Printer paused') for the pause it caused", google.kinds()[n:] == ["ai_pause"], google.kinds()[n:])
ok("... the dashboard is told what the service did", wait_for(lambda: (db_read("notifier") or {}).get("lastAction") not in (None,)) and db_read("notifier")["lastAction"]["kind"] == "pause" and db_read("notifier")["lastAction"]["ok"] is True, db_read("notifier"))

# automatic cancel, Moonraker refuses
mset(print_state="printing", print_action_fail="Klipper is busy"); db_write("settings", settings_doc(autoCancel=True)); quiet(0.8); n = len(google.kinds())
mset(analysis_action="CONTINUE"); quiet(0.6); mset(analysis_action="CANCEL")
ok("AUTO CANCEL that Moonraker refuses: the ordinary push goes out so the person acts", wait_for(lambda: google.kinds()[n:] == ["ai_cancel"]) and google.bodies()[-1] == "Serious print defects found, check and cancel the print", google.bodies())
ok("... the attempt was made, and reported as failed to the dashboard", print_actions()[-1] == "cancel" and wait_for(lambda: db_read("notifier")["lastAction"]["ok"] is False), (print_actions(), db_read("notifier")))
mset(print_action_fail="", print_state="standby"); quiet(0.5)

# automatic cancel works
db_write("settings", settings_doc(autoPause=True, autoCancel=True)); quiet(0.8); n = len(google.kinds()); acts = len(print_actions())
mset(print_state="printing", analysis_action="CONTINUE"); quiet(0.8); mset(analysis_action="CANCEL")
ok("AUTO CANCEL: the service cancels the print", wait_for(lambda: print_actions()[acts:] == ["cancel"]), print_actions())
ok("... one push, 'cancelled automatically', and not the plain 'Print cancelled!' too", wait_for(lambda: google.kinds()[n:] == ["ai_cancel"]) and google.bodies()[-1] == "Serious print defects found: print cancelled automatically." and (quiet(1.5) or google.kinds()[n:] == ["ai_cancel"]), google.bodies())

# nothing stored / garbage stored
mset(print_state="standby"); quiet(0.4)
db_write("settings", {"ai": {"autoPause": "yes", "autoCancel": 1}, "notifications": "x"}); quiet(0.8); acts = len(print_actions())
mset(print_state="printing", analysis_action="CONTINUE"); quiet(0.8); mset(analysis_action="PAUSE"); quiet(1.5)
ok("a damaged settings document never switches an automatic action on", print_actions()[acts:] == [], print_actions()[acts:])
mset(print_state="standby"); quiet(0.4)

# the Brain's proxy does not pass /server/database on (Flask 404): the service goes on with notifier.json
mset(db_mode="no_route"); quiet(0.8); n = len(google.kinds())
mset(print_state="printing"); quiet(0.5); mset(print_state="complete")
ok("DATABASE UNAVAILABLE (404 page): the service keeps working with notifier.json", wait_for(lambda: google.kinds()[n:] == ["complete"]), google.kinds()[n:])
mset(db_mode="ok", print_state="standby")
stop2.set(); runner2.join(timeout=5)
ok("1.1: the service stops cleanly", not runner2.is_alive())

# --check with settings in the database
google.reset(); mock.reset(); db_write("settings", settings_doc(notifications={"paused": False, "runout": False}, autoPause=True))
code, text = capture(vn.command_check, vn.load_config(CFG_PATH))
ok("--check: says what the dashboard's settings are", code == 0 and "Dashboard settings read" in text and "paused, runout" in text and "automatic pause: yes" in text and "automatic cancel: no" in text, text)
mset(db_mode="refuse"); mock.set(db_mode="no_route")
code, text = capture(vn.command_check, vn.load_config(CFG_PATH))
ok("--check: a database that is not reachable is a warning, not an error", code == 0 and ("not saved from the menu yet" in text or "WARNING" in text), text)
mset(db_mode="ok")

# ================================================================================================ 1.6: ntfy
class FakeNtfy(BaseHTTPRequestHandler):
    messages = []; auth = []; fail = [0]
    def log_message(self, *a): pass
    def do_GET(self):
        body = json.dumps({"healthy": True}).encode() if self.path == "/v1/health" else b"{}"
        self.send_response(200 if self.path == "/v1/health" else 404); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if FakeNtfy.fail[0] > 0:
            FakeNtfy.fail[0] -= 1
            self.send_response(503); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"error":"busy"}'); return
        FakeNtfy.messages.append(json.loads(raw.decode("utf-8"))); FakeNtfy.auth.append(self.headers.get("Authorization"))
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"id":"x"}')
NPORT = port + 2
ntfy_server = ThreadingHTTPServer(("127.0.0.1", NPORT), FakeNtfy); threading.Thread(target=ntfy_server.serve_forever, daemon=True).start()
NTFY = {"enabled": True, "server": "http://127.0.0.1:%d" % NPORT, "topic": "klippeye-7f3k2m9q4x", "token": "", "click": "http://192.168.1.50:8085/"}
google.reset(); mock.reset()
both = dict(CONFIG, ntfy=NTFY); BOTH_PATH = os.path.join(TMP, "both.json"); json.dump(both, open(BOTH_PATH, "w"))
code, text = capture(vn.command_test, vn.load_config(BOTH_PATH), True)
answer = json.loads(text.strip().splitlines()[-1])
ok("--test --json: the test goes out through both channels and says so", code == 0 and [(r["channel"], r["ok"]) for r in answer["results"]] == [("ntfy", True), ("firebase", True)] and google.kinds() == ["test"] and FakeNtfy.messages[-1]["topic"] == NTFY["topic"] and FakeNtfy.messages[-1]["message"] == "Test notification: everything works!", (text, FakeNtfy.messages))
code, text = capture(vn.command_check, vn.load_config(BOTH_PATH))
ok("--check: ntfy on and its server reached", code == 0 and "ntfy: on" in text and "ntfy server reached" in text, text)
NTFY_ONLY = os.path.join(TMP, "ntfy-only.json")
json.dump({k: v for k, v in dict(CONFIG, ntfy=dict(NTFY, token="tk_secret")).items() if k not in ("service_account_file", "topic")}, open(NTFY_ONLY, "w"))
google.reset(); mock.reset(); FakeNtfy.messages.clear(); FakeNtfy.fail[0] = 1
stop3 = threading.Event(); runner3 = threading.Thread(target=lambda: vn.run(vn.load_config(NTFY_ONLY), False, stop3), daemon=True); runner3.start(); quiet(1.0)
mset(print_state="printing"); quiet(0.5); mset(print_state="complete")
ok("ntfy only (no Firebase key): the push goes out through ntfy, also after the server first refused it", wait_for(lambda: [m["message"] for m in FakeNtfy.messages] == ["Print completed!"]) and google.kinds() == [], (FakeNtfy.messages, google.kinds()))
ok("... with the token of a server of your own", FakeNtfy.auth[-1] == "Bearer tk_secret", FakeNtfy.auth)
data = json.load(open(NTFY_ONLY)); data["ntfy"]["enabled"] = False; time.sleep(0.05); json.dump(data, open(NTFY_ONLY, "w"))
mset(print_state="printing"); quiet(0.5); mset(print_state="cancelled"); quiet(1.5)
ok("ntfy switched off from the dashboard while running: nothing more is sent, no restart needed", len(FakeNtfy.messages) == 1, FakeNtfy.messages)
stop3.set(); runner3.join(timeout=5)

# ================================================================================================ the command line, as the service runs it
google.reset(); mock.reset()
proc = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "..", "notifier", "klippeye_notifier.py"), "--config", CFG_PATH], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(1.5); mset(print_state="printing"); time.sleep(0.6); mset(print_state="complete")
ok("command line: the service process sends the push", wait_for(lambda: google.kinds() == ["complete"], 8), google.kinds())
proc.send_signal(signal.SIGTERM)
try: out, _ = proc.communicate(timeout=8)
except subprocess.TimeoutExpired: proc.kill(); out, _ = proc.communicate()
ok("command line: SIGTERM stops it (exit code 0) and the log is in plain English", proc.returncode == 0 and "started" in out and "Sent: Print completed!" in out, (proc.returncode, out[-400:]))
google.reset(); mock.reset()
proc = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "..", "notifier", "klippeye_notifier.py"), "--config", CFG_PATH, "--dry-run"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(1.5); mset(print_state="printing"); time.sleep(0.6); mset(print_state="complete"); time.sleep(1.5)
proc.send_signal(signal.SIGTERM); out, _ = proc.communicate(timeout=8)
ok("command line --dry-run: prints the notice and sends nothing", "(dry run, not sent) Print completed!" in out and google.kinds() == [] and google.token_requests == 0, (out[-300:], google.kinds()))
nocfg = subprocess.run([sys.executable, os.path.join(HERE, "..", "..", "notifier", "klippeye_notifier.py"), "--config", os.path.join(TMP, "nope.json"), "--test"], capture_output=True, text=True, timeout=30)
ok("command line: no config file yet -> the test says no channel is set up, exit 1", nocfg.returncode == 1 and "no channel is set up" in nocfg.stdout, nocfg.stdout)
open(os.path.join(TMP, "broken.json"), "w").write("{oops")
NOTIFIER = os.path.join(HERE, "..", "..", "notifier", "klippeye_notifier.py")
broken = subprocess.run([sys.executable, NOTIFIER, "--config", os.path.join(TMP, "broken.json"), "--check"], capture_output=True, text=True, timeout=20)
ok("command line: --check with a damaged config file -> clear message, exit 2", broken.returncode == 2 and "Cannot read" in broken.stdout, broken.stdout)
# 1.198.13: the running service survives a typo (the automatic pause must keep working) and logs it
proc = subprocess.Popen([sys.executable, NOTIFIER, "--config", os.path.join(TMP, "broken.json"), "--dry-run"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(1.5); alive = proc.poll() is None
proc.send_signal(signal.SIGTERM)
try: out, _ = proc.communicate(timeout=8)
except subprocess.TimeoutExpired: proc.kill(); out, _ = proc.communicate()
ok("1.198.13: command line: a damaged config file -> the service keeps running with the defaults, logs the error, exit 0 on SIGTERM",
   alive and proc.returncode == 0 and "Cannot read" in out and "starting with the defaults" in out and "started" in out, (alive, proc.returncode, out[-300:]))

# ================================================================================================ 1.201.5: progress from the G-code's first byte
mock.reset()
mset(printing=True, file_position=1000, meta_extra={"gcode_start_byte": 1000, "gcode_end_byte": 11000})
reader = vn.PrinterReader(config)
first = reader.snapshot(time.monotonic()).info.get("progress")
mset(file_position=6000, meta_extra={"gcode_start_byte": 0})
then = reader.snapshot(time.monotonic()).info.get("progress")
ok("1.201.5: the notifier reads the file's metadata: 0 at the first command, 50% half way", (first, then) == (0, 0.5), (first, then))
mset(meta_extra={})
# «no metadata» (404) does not last: Moonraker may still be reading the file
_clock, _real_http, _real_time, _asked, _answer = [1000.0], vn.http_json, vn.time, [], [(404, {})]
vn.time = type("Clock", (), {"monotonic": staticmethod(lambda: _clock[0])})
vn.http_json = lambda url, *a, **k: _asked.append(url) or _answer[0]
reader = vn.PrinterReader(config)
reader._file_metadata("late.gcode", 5, True)
_clock[0] += 59
reader._file_metadata("late.gcode", 5, True)
_young = len(_asked)
_clock[0] += 2
_answer[0] = (200, {"result": {"gcode_start_byte": 1}})
_late = reader._file_metadata("late.gcode", 5, True)
_clock[0] += 3600
ok("1.201.5: the notifier asks again about a file without metadata after 60 s, and keeps what it finds",
   _young == 1 and _late == {"gcode_start_byte": 1} and reader._file_metadata("late.gcode", 5, True) == _late and len(_asked) == 2, (_young, _late, _asked))
vn.http_json, vn.time = _real_http, _real_time

print("\nFAILED: %d %s" % (len(FAILS), FAILS) if FAILS else "\nALL PASS")
sys.stdout.flush()   # os._exit skips the flush: piped (CI), the PASS / FAIL lines were lost and only the exit code was left
mock.stop()   # ... and atexit: the mock stayed on, and the next run on this computer talked to the old one
os._exit(1 if FAILS else 0)
