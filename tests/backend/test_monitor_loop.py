"""Release 1.148.0: the monitor's loop (audit findings 1, 2, 3, 28, 82): no crash without a model, no hang on a video stream,
a monitor that says when it cannot see, a light that stays on is no alarm, the replay leaves the purge out like the live
monitor. The service is loaded with its own data folder and a fake Moonraker and camera on a local port."""
import contextlib
import io
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import fakes  # noqa: E402

DATA = tempfile.mkdtemp(prefix="monitor_loop_")
os.environ["KLIPPEYE_DATA"] = DATA
fake = fakes.Fake()
spec = importlib.util.spec_from_file_location("kb", os.path.join(ROOT, "backend", "klippeye_backend.py"))
kb = importlib.util.module_from_spec(spec)
sys.modules["kb"] = kb
spec.loader.exec_module(kb)
import numpy as np  # noqa: E402
import requests  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:300]) if (extra != "" and not cond) else ""), flush=True)


kb.monitor.detector.stop()
det = kb.monitor.detector

# --- 1: a calibrated camera (the first view is the bed, not «whole») and no local model: no crash --------------------------
kb.monitor.local_ai.model = None
det._bed_box = lambda z=None: (0.1, 0.3, 0.8, 0.6)
det._online_ai_usable = lambda: True
det.ai_online = True
try:
    ask, error = det._local_look(fakes.frame(), 1000.0, True), None
except Exception as e:  # noqa: BLE001
    ask, error = None, e
check("1.148.0: with a calibration and no usable local model a check does not raise (the motion trigger still reaches the AI)",
      error is None and ask is True, (ask, error))
del det._bed_box
del det._online_ai_usable

# --- 2: a snapshot address that is a video stream: refused or cut, never a hang --------------------------------------------
JPEG = fakes.jpeg(fakes.frame())


class Camera(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/photo"):
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(JPEG)))
            self.end_headers()
            self.wfile.write(JPEG)
            return
        if self.path.startswith("/nosignal"):   # ustreamer with its camera unplugged: a «NO SIGNAL» picture, 200, and this header
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(JPEG)))
            self.send_header("X-UStreamer-Online", self.path.split("=")[1])
            self.end_headers()
            self.wfile.write(JPEG)
            return
        self.send_response(200)
        # /mjpeg says what it is; /endless is a stream that calls itself a jpeg
        self.send_header("Content-Type", "multipart/x-mixed-replace;boundary=f" if self.path.startswith("/mjpeg") else "image/jpeg")
        self.end_headers()
        try:
            while True:
                self.wfile.write(b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + b"\xff" * 200000 + b"\r\n")
                time.sleep(0.05)
        except OSError:
            pass


cam = ThreadingHTTPServer(("127.0.0.1", 0), Camera)
threading.Thread(target=cam.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % cam.server_address[1]
check("1.148.0: a photo address answers with the photo", kb.monitor.fetch_picture(base + "/photo", 2).content == JPEG)
for said in ("false", "False"):
    try:
        kb.monitor.fetch_picture(base + "/nosignal?online=" + said, 2)
        error = None
    except requests.RequestException as e:
        error = e
    check("1.201.22: a streamer that says its camera is offline (%s) gives no photo" % said, str(error) == "the camera is not connected", error)
check("... one that says it is online does", kb.monitor.fetch_picture(base + "/nosignal?online=true", 2).content == JPEG)
_tried = kb.app.test_client().post("/api/camera/snapshot", json={"url": base + "/nosignal?online=false"})
check("... and «Try» on the cameras page says so", _tried.status_code == 502 and "the camera is not connected" in _tried.get_json().get("error", ""), (_tried.status_code, _tried.get_json()))
for path, why in (("/mjpeg", "a multipart stream is refused"), ("/endless", "an endless answer is cut at a size")):
    started, error = time.time(), None
    try:
        kb.monitor.fetch_picture(base + path, 2)
    except requests.RequestException as e:
        error = e
    took = time.time() - started
    check("1.148.0: " + why + " at once, not after minutes", error is not None and took < 6, (error, took))

# --- 3: the monitor says when it cannot see ------------------------------------------------------------------------------------
kb.MOONRAKER_URL = "http://127.0.0.1:%d" % fake.port
kb.CAMERA_NGINX_URL = kb.MOONRAKER_URL + "/webcam"
kb._SNAPSHOT["at"] = 0
det.check_interval = 1


def wait_for(text, seconds):
    end = time.time() + seconds
    while time.time() < end and det.stats["status"] != text:
        time.sleep(0.25)
    return det.stats["status"]


fake.state["frames"] = [b"not a picture"]
det.start()
check("1.148.0: the camera does not answer with a picture: the status says so", wait_for("no picture from the camera", 12) == "no picture from the camera", det.stats["status"])
real_url = kb.MOONRAKER_URL
kb.MOONRAKER_URL = "http://127.0.0.1:1"
check("1.148.0: Moonraker does not answer: the status says so", wait_for("Moonraker does not answer", 12) == "Moonraker does not answer", det.stats["status"])
kb.MOONRAKER_URL = real_url
det.stop()

# --- 1.201.5: the loop counts from the first byte of G-code (the slicer's header and picture are not print) --------------------
_saved = {k: fake.state.get(k) for k in ("print_state", "progress", "file_position", "file_size", "total_duration")}
fake.state.update({"print_state": "printing", "progress": 0.1, "file_position": 100000, "file_size": 1000000, "total_duration": 120.0, "filename": "head.gcode",
                   "metadata": {"head.gcode": {"gcode_start_byte": 100000, "gcode_end_byte": 1000000}}})
det.stats.pop("progress", None)
det.start()
end = time.time() + 12
while time.time() < end and "progress" not in det.stats:
    time.sleep(0.1)
check("1.201.5: at the first command the loop waits for the real print",
      det.stats.get("progress") == 0 and det.stats["real_print_started"] is False and det.meta.get("progress") == 0, (det.stats, det.meta))
det.stop()
fake.state.update(_saved)

# --- 1.201.3: the same error of the state read is written once -----------------------------------------------------------------
_real_read, _outcomes = kb.moonraker_status, ["down", "down", "down", "ok", "down"]


def _state_read(query):
    if _outcomes and _outcomes.pop(0) == "down":
        raise kb.requests.ConnectionError("no route to <Connection at 0x%x>" % len(_outcomes))
    return {"print_stats": {"state": "standby"}}


def _one_pass(generation, seconds):
    det.running = bool(_outcomes)


det.enabled, det.cooldown_until = True, 0
kb.moonraker_status, det._nap, det.running, _said = _state_read, _one_pass, True, io.StringIO()
with contextlib.redirect_stdout(_said):
    det.loop()
kb.moonraker_status, det.running = _real_read, False
del det._nap
check("1.201.3: a «real_print check err» is written once while it repeats, and once more after a recovery",
      _said.getvalue().count("real_print check err") == 2, _said.getvalue())

# --- 28: a light that stays on is a global change until the background follows it -----------------------------------------
from monitor_core import FrameJudge  # noqa: E402

judge = FrameJudge()
judge.verbose = False
judge.apply_config({})
base_picture = np.full((720, 1080, 3), 90, np.uint8)
lit = base_picture.copy()
lit[:, :540] = 170
t, triggers = 0.0, []
for k in range(80):
    t += judge.check_interval
    if t < judge.cooldown_until:
        continue
    _, triggered = judge.judge(base_picture if k < 40 else lit, b"", t)
    if triggered and k >= 40:
        triggers.append(k)
check("1.148.0: a lamp that lights half the scene and stays on is no alarm (the streak follows the background)", not triggers and judge.global_streak_max >= 13, (triggers, judge.global_streak_max))

# --- 82: the replay leaves the purge's marks out, as the live monitor does ----------------------------------------------------
import replay  # noqa: E402
from recorder import Recorder  # noqa: E402

blob = fakes.frame(rect=(230, 200, 90, 300), base=100)
empty = fakes.frame(base=100)
folder = os.path.join(tempfile.mkdtemp(prefix="replay_purge_"), "20261124-120000")
os.makedirs(folder)
rows = []
for n in range(1, 61):
    with open(os.path.join(folder, "%06d.jpg" % n), "wb") as f:
        f.write(fakes.jpeg(__import__("cv2").resize(empty if n <= 20 else blob, (540, 360))))
    rows.append({"n": n, "t": n * 3.0})
with open(os.path.join(folder, "frames.jsonl"), "w") as f:
    f.write("\n".join(json.dumps(r) for r in rows))
session = {"id": "20261124-120000"}
without = replay.replay_session(folder, session, {})
marks = np.zeros((360, 540), np.uint8)
marks[:, 100:200] = 255   # where the purge was; the change is inside it
import cv2  # noqa: E402

cv2.imwrite(os.path.join(folder, "purge.png"), marks)
with_marks = replay.replay_session(folder, session, {})
check("1.148.0: the replay of a recording with a purge.png does not count a change inside the purge's marks",
      without["alarms"] and not with_marks["alarms"], (without["alarms"], with_marks["alarms"]))
rec = Recorder(tempfile.mkdtemp(prefix="rec_"), cv2)
rec.enabled = True
rec.observe("printing", "x.gcode", time.time(), {})
rec.note_purge(marks)
kept = cv2.imread(os.path.join(rec.root, rec.session["id"], "purge.png"), cv2.IMREAD_GRAYSCALE)
check("1.148.0: the recorder keeps the purge mask once per recording", kept is not None and (kept == marks).all())

# --- 1.157.1: the live monitor, the replay and ml/evaluate.py apply one rule, written once in monitor_core ---------------------
import inspect  # noqa: E402
import monitor_core  # noqa: E402

old_way = cv2.bitwise_or(marks, cv2.resize(marks[:180, :270], (540, 360), interpolation=cv2.INTER_NEAREST))
check("1.157.1: prepare_check joins the machine mask and the purge as the live loop did, and passes one alone through",
      (monitor_core.prepare_check(marks, marks[:180, :270]) == old_way).all() and monitor_core.prepare_check(None, marks) is marks
      and monitor_core.prepare_check(marks, None) is marks and monitor_core.prepare_check(None, None) is None)
check("1.157.1: ask_rule: three sure in the first minutes, two sure or three in doubt later",
      [monitor_core.ask_rule(*a) for a in ((2, 0, True), (3, 0, True), (2, 0, False), (0, 3, False), (0, 3, True), (1, 2, False))]
      == [None, "local_sure", "local_sure", "local_doubt", None, None])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "ml"))
import evaluate  # noqa: E402

series = [(15.0 * k, 0.85) for k in range(8)]   # sure all along: asks at the 3rd look while early, then every 2 looks after each rest
check("1.157.1: ml/evaluate.py asks where the shared rule says (3 sure while early, then 2 sure after each rest)",
      evaluate.monitor_asks(series, 35, 80, 15.0, 60.0, 15.0) == [30.0, 60.0, 90.0], evaluate.monitor_asks(series, 35, 80, 15.0, 60.0, 15.0))
check("1.157.1: the live loop, the replay and evaluate.py call the shared functions, none keeps its own copy",
      "monitor_core.prepare_check" in inspect.getsource(kb.monitor.LightDetector.loop) and "monitor_core.ask_rule" in inspect.getsource(kb.monitor.LightDetector._local_look)
      and "monitor_core.prepare_check" in inspect.getsource(replay.replay_session) and "monitor_core.ask_rule" in inspect.getsource(evaluate.monitor_asks))

import ai_verdict  # noqa: E402
import texts  # noqa: E402
check("1.196.3: the AI verdict rules live in ai_verdict.py and the backend uses the same functions",
      kb.monitor.build_ai_prompt is ai_verdict.build_ai_prompt and kb.monitor.normalize_action is ai_verdict.normalize_action
      and kb.monitor.confirm_stop is ai_verdict.confirm_stop and kb.bt is texts.bt and kb.LANGUAGES is texts.LANGUAGES)

print("\n%d check(s) failed" % len(FAILS) if FAILS else "\nall checks passed")
sys.exit(1 if FAILS else 0)
