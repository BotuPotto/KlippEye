#!/usr/bin/env python3
"""Backend tests: Print review, the local model and its personal layer, false-alarm memory, MQTT, server.json.

    python3 test_local_model.py [--quick]
"""
from brain import *  # noqa: F401,F403

sys.path.insert(0, os.path.join(ROOT, "backend"))
import recorder as _rec  # noqa: E402
import monitor_core as _core  # noqa: E402
import numpy as _np  # noqa: E402
import importlib.util as _iu
import mqtt_bridge as _mb  # noqa: E402
from http.server import BaseHTTPRequestHandler as _BH, ThreadingHTTPServer as _TS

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
_rvb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"values": {"enabled": False}})
_rvc = _rvb.app.test_client()
_t0 = time.time() - 3600
_rvb.monitor.reviews.observe("printing", "benchy.gcode", _t0)
_rvb.monitor.reviews.add_frame(fakes.frame(), _t0 + 10, {"progress": 1.0})
_rvb.monitor.reviews.observe("complete", "", _t0 + 1800)
for _k, _when in enumerate((_t0 + 600, _t0 + 1200)):
    _rvb.monitor.record_alert({"outcome": "analysed", "action": "CONTINUE", "filename": "benchy.gcode", "trigger_time": _when})
    time.sleep(1.05)
_rvb.monitor.record_alert({"outcome": "analysed", "action": "CONTINUE", "filename": "other.gcode", "trigger_time": _t0 + 900})
_g = _rvc.get("/api/print/review").get_json()
check("1.103: GET /api/print/review: the print just ended, its pictures, the kinds of problem", _g["ok"] and _g["review"]["file"] == "benchy.gcode" and _g["review"]["thumbs"] and "spaghetti" in _g["problems"], _g)
_r = _rvc.get("/api/print/review/%s/%d.jpg" % (_g["review"]["id"], _g["review"]["thumbs"][0]["n"]))
check("... its picture (jpeg); a strange name: 404", _r.status_code == 200 and _r.data[:2] == b"\xff\xd8" and _rvc.get("/api/print/review/..%2Fx/1.jpg").status_code == 404)
_r.close()
_p = _rvc.post("/api/print/review/" + _g["review"]["id"], json={"outcome": "ok"}).get_json()
_labels = {e.get("filename"): [] for e in _rvb.monitor.read_alert_history(40)}
for e in _rvb.monitor.read_alert_history(40):
    _labels[e.get("filename")].append(e.get("label"))
check("1.103: «went fine»: the alarms of that print not judged yet become false alarms (the other print's stay)",
      _p["ok"] and _p["alarms_marked"] == 2 and _labels["benchy.gcode"] == ["false", "false"] and _labels["other.gcode"] == [None], (_p, _labels))
check("... and it is no longer asked about", _rvc.get("/api/print/review").get_json()["review"] is None)
check("1.103: a wrong answer: 400; an unknown print: 404", _rvc.post("/api/print/review/" + _g["review"]["id"], json={"outcome": "maybe"}).status_code == 400
      and _rvc.post("/api/print/review/20200101-000000-x", json={"outcome": "ok"}).status_code == 404)
_rvc.post("/api/backend/config", json={"values": {"print_review": False}})
check("1.103: «Don't ask again» (print_review off): the service stops asking", _rvb.monitor.reviews.enabled is False and _rvc.get("/api/print/review").get_json()["enabled"] is False)

print("== 1.106: the local model in the monitor")
_lb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"values": {"enabled": False}})
_lc = _lb.app.test_client()
_g = _lc.get("/api/local_model").get_json()
check("1.114: KlippEye's own model (models/base/) is loaded when there is none of yours", _g["ok"] and _g["available"] is True and _g["source"] == "base"
      and _g["version"] == json.load(open(os.path.join(ROOT, "models", "base", "model.json")))["version"], _g)
_s, _e = _lb.monitor.local_ai.model.predict(fakes.frame())
check("... it rates a camera picture (a score from 0 to 1, its embedding)", 0.0 <= _s <= 1.0 and _e is not None and len(_e) == 1024, (_s, None if _e is None else len(_e)))
_levels = json.load(open(os.path.join(ROOT, "models", "base", "model.json"))).get("levels")
if _levels:
    check("1.130: the model's own levels («in doubt», «sure») are used while the settings are the defaults",
          (_lb.monitor.detector.local_doubt, _lb.monitor.detector.local_sure) == (_levels["doubt"], _levels["sure"]) and _g["levels"]["from_model"] is True, (_g.get("levels"), _levels))
    _lc.post("/api/backend/config", json={"values": {"local_doubt": 40, "local_sure": 90}})
    check("... values chosen by the person win", (_lb.monitor.detector.local_doubt, _lb.monitor.detector.local_sure) == (40, 90)
          and _lc.get("/api/local_model").get_json()["levels"]["from_model"] is False)
    _lc.post("/api/backend/config", json={"values": {"local_doubt": 35, "local_sure": 80}})
    check("... back to the defaults: the model's again", (_lb.monitor.detector.local_doubt, _lb.monitor.detector.local_sure) == (_levels["doubt"], _levels["sure"]))
_lb.monitor.LOCAL_MODEL_BASE_DIR = tmp()     # from here on: as if KlippEye had no model of its own
_lc.post("/api/local_model", json={"reload": True})
_g = _lc.get("/api/local_model").get_json()
check("1.106: no model in models/base or the data folder: none in use, the monitor as before", _g["ok"] and _g["available"] is False, _g)
check("1.130: without a model the levels are the settings' (35 %, 80 %)", _g["levels"]["model"] is None and (_lb.monitor.detector.local_doubt, _lb.monitor.detector.local_sure) == (35, 80), _g["levels"])
_det = _lb.monitor.detector
_frame = fakes.frame()
_lb.AI_CONFIG_PATH = os.path.join(tmp(), "ai.json")
json.dump({"keys": {"groq": "k" * 30}}, open(_lb.AI_CONFIG_PATH, "w"))   # an online AI that can be asked
check("... without a model: an alarm of the motion detection asks the online AI, no alarm does not",
      _det._local_look(_frame, 1000.0, True) is True and _det.local_state["why"] == "motion" and _det._local_look(_frame, 1003.0, False) is False)


class _FakeModel:
    version, threshold, size, info = "test-1", 0.5, 96, {"trained_on": {"pictures": 10}}

    def __init__(self, scores):
        self.scores = list(scores)

    def predict(self, frame):
        return self.scores.pop(0) if self.scores else 0.0, None


def _with_scores(scores):
    _lb.monitor.local_ai.model, _lb.monitor.local_ai.source = _FakeModel(scores), "base"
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
_r = [_det._local_look(_frame, 5500.0 + _lb.monitor.LOCAL_WARMUP_S + 15 * k, False) for k in range(2)]
check("... after the first minutes: two sure looks again", _r == [False, True] and _det.local_state["early"] is False, _r)
_det.print_real_at = None
_lb.AI_CONFIG_PATH = os.path.join(tmp(), "ai.json")   # no key at all: no online AI can answer
_with_scores([0.95, 0.95, 0.95])
_r = [_det._local_look(_frame, 6000.0 + 15 * k, False) for k in range(3)]
_la = _det.last_analysis or {}
check("1.164.0: no online AI can answer (no key): three sure looks propose a pause by themselves, with no switch (an alarm written)",
      _r == [False, False, False] and (_la.get("analysis") or {}).get("action") == "PAUSE" and (_la.get("analysis") or {}).get("local_only") is True
      and (_lb.monitor.read_alert_history() or [{}])[0].get("outcome") == "local model", (_r, _la))
check("1.141.0: the proposal says why no online AI judged: «unavailable» (a service that cannot answer)", (_la.get("analysis") or {}).get("local_reason") == "unavailable", _la)
_det.ai_online = False
_with_scores([0.95, 0.95, 0.95])
[_det._local_look(_frame, 9000.0 + 15 * k, False) for k in range(3)]
check("... and «off» (the online AI switched off)", ((_det.last_analysis or {}).get("analysis") or {}).get("local_reason") == "off", _det.last_analysis)
_det.ai_online = True
import ai_services as _ais  # noqa: E402


class _Refused:   # an answer of 401: the key is not accepted
    ok, status_code, text = False, 401, "bad key"

    def json(self):
        return {"error": {"message": "bad key"}}


_ai_json = os.path.join(tmp(), "ai.json")
json.dump({"keys": {"groq": "k" * 30}}, open(_ai_json, "w"))
_lb.AI_CONFIG_PATH = _ai_json   # a key is there: only the connection or the key can keep the online AI from answering
_jpg = os.path.join(tmp(), "look.jpg")
open(_jpg, "wb").write(fakes.jpeg(_frame))
for _why, _post in (("the connection is refused", lambda *a, **k: (_ for _ in ()).throw(_lb.requests.ConnectionError("no route"))), ("the key is refused (401)", lambda *a, **k: _Refused())):
    _det.ai_quota, _det.last_analysis, _det.last_ai_call = {}, None, 0
    _chain = _ais.resolve_chain(_lb._read_ai_file(), "monitor")
    _lb.requests.post = _post
    _det._ask_chain(_chain, _jpg, None, None, 50, "printing", "x.gcode", 10, 210, "en", None)
    _with_scores([0.95, 0.95, 0.95])
    _r = [_det._local_look(_frame, 12000.0 + 15 * k, False) for k in range(3)]
    check("1.198.9: %s: the service is left alone, three sure looks give a local PAUSE «unavailable»" % _why,
          _det._online_ai_usable() is False and _r == [False, False, False] and ((_det.last_analysis or {}).get("analysis") or {}).get("local_reason") == "unavailable", (_r, _det.last_analysis, _det.ai_quota))
_det.ai_quota = {}
_lb.requests.post = lambda *a, **k: (_ for _ in ()).throw(_lb.requests.ReadTimeout("slow"))
_det._ask_chain(_chain, _jpg, None, None, 50, "printing", "x.gcode", 10, 210, "en", None)
check("1.198.9: a read timeout does not rest the service (asked again at the next question)", _det.ai_quota == {} and _det._online_ai_usable() is True, _det.ai_quota)
_det.ai_quota = {}
check("... after the pause the service is asked again", _det._online_ai_usable() is True)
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
print("== 1.201.3: nobody can answer while the motion detection triggers at every look")
_lb.AI_CONFIG_PATH = os.path.join(tmp(), "ai.json")
with open(_lb.AI_CONFIG_PATH, "w") as _f:
    json.dump({"keys": {"groq": "gsk_" + "x" * 40, "gemini": "AIza" + "x" * 35}, "monitor": {"provider": "groq", "model": ""}, "monitor_backups": [{"provider": "gemini", "model": ""}]}, _f)
_chain = _ais.resolve_chain(_lb._read_ai_file(), "monitor")
_keys = [t["provider"] + "/" + t["model"] for t in _chain]


def _moving(start, looks=3):
    """`looks` checks, each one an alarm of the motion detection (FrameJudge.judge has just started the rest)."""
    asks, rests = [], []
    for k in range(looks):
        t = start + 9 * k
        _det.cooldown_until = t + _det.cooldown_sec
        asks.append(_det._local_look(_frame, t, True))
        rests.append(max(0, _det.cooldown_until - t))
    return asks, rests


_det.print_real_at = None
for _k, (_online, _reason) in enumerate(((True, "unavailable"), (False, "off"))):
    _det.ai_online, _det.local_state, _det.last_analysis = _online, {}, None
    _det.ai_quota = {key: time.time() + 600 for key in _keys}
    _with_scores([0.95, 0.95, 0.95])
    _asks, _rests = _moving(14000.0 + 1000 * _k)
    _an = ((_det.last_analysis or {}).get("analysis") or {})
    check("1.201.3: «%s», score 95 and a motion alarm at every look: nobody is asked, no rest, the third look proposes the pause (which rests)" % _reason,
          _asks == [False] * 3 and _rests == [0, 0, _det.cooldown_sec] and _an.get("action") == "PAUSE" and _an.get("local_reason") == _reason and not _det.local_state.get("asked"), (_asks, _rests, _an, _det.local_state))
_det.ai_online, _det.local_state, _det.ai_quota = True, {}, {}
_with_scores([0.95])
_asks, _rests = _moving(16000.0, 1)
check("... the service is back: the next doubt asks online, and the alarm's rest stays", _asks == [True] and _det.local_state["why"] == "motion+local" and _rests == [_det.cooldown_sec], (_asks, _rests, _det.local_state))


class _Says:
    def __init__(self, status, content=""):
        self.ok, self.status_code, self.text, self.headers, self._content = status == 200, status, content, {}, content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]} if self.ok else {"error": {"message": self.text}}


def _ask(answer):
    def post(*a, **k):
        if isinstance(answer, Exception):
            raise answer
        return answer
    _lb.requests.post = post
    _det._ask_chain(_chain, _jpg, None, None, 50, "printing", "x.gcode", 10, 210, "en", None)


_good = _Says(200, json.dumps({"spaghetti": {"detected": False}, "action": "CONTINUE", "summary": "fine"}))
_det.ai_quota, _det.ai_fails = {}, {}
_ask(_Says(404, "no such model"))
check("1.201.3: every service answers 404: nobody is usable, at once", _det._online_ai_usable() is False and set(_det.ai_quota) == set(_keys), _det.ai_quota)
for _name, _answer in (("400", _Says(400, "bad request")), ("500", _Says(500, "boom")), ("a read timeout", _lb.requests.ReadTimeout("slow")), ("an answer that cannot be read", _Says(200, "no json"))):
    _det.ai_quota, _det.ai_fails = {}, {}
    _ask(_answer)
    _first = _det._online_ai_usable()
    _ask(_good)
    _ask(_answer)
    _again = _det._online_ai_usable()
    _ask(_answer)
    check("1.201.3: %s: usable after one, after a success the count starts again, not usable at the second in a row" % _name,
          _first is True and _again is True and _det._online_ai_usable() is False, (_first, _again, _det.ai_quota, _det.ai_fails))
_det.ai_quota, _det.ai_fails = {}, {key: 1 for key in _keys}
_long = _Says(429, "daily limit")
_long.headers = {"retry-after": "7200"}
_ask(_long)
check("... a longer limit (429) is not shortened by the rest of a failure", min(_det.ai_quota.values()) > time.time() + 7000, _det.ai_quota)
_det.ai_quota, _det.ai_fails = {}, {}
_short = _Says(429, "slow down")
_short.headers = {"retry-after": "45"}
_ask(_short)
_det.ai_quota = {}   # the 45 s are over
_ask(_short)
_left = [until - time.time() for until in _det.ai_quota.values()]
check("1.201.3: two 429 in a row that ask for 45 s: left alone for those 45 s, not for 10 minutes", len(_keys) == 2 and len(_left) == 2 and all(40 < left <= 45 for left in _left), _left)
_det.ai_quota = {}
_ask(_lb.requests.ReadTimeout("slow"))
check("... and they do not count: the next single timeout does not rest the service", _det.ai_quota == {}, (_det.ai_quota, _det.ai_fails))
_det.ai_quota, _det.ai_fails, _det.last_ai_call = {}, {}, 0
_lb.requests.post = lambda *a, **k: (_ for _ in ()).throw(_lb.requests.ConnectionError("no route"))
_det.cooldown_until = time.time() + 90   # the rest that started with the question
_det.call_ai_analysis(_jpg)
check("1.201.3: the connection dies on a question: nobody answered, the monitor does not rest and can judge alone", _det.cooldown_until <= time.time(), _det.cooldown_until - time.time())
_det.ai_quota, _det.ai_fails, _det.ai_down, _det.local_state, _det.last_analysis, _det.cooldown_until = {}, {}, set(), {}, None, 0
check("1.198.21: the by-hand analysis route is gone", _lc.post("/api/print/analyze").status_code == 404)
_det.ai_online = True
_det.cooldown_until = 0
_spec = {s["key"]: s for s in _lc.get("/api/backend/config").get_json()["spec"]}
check("1.119: «Use the online AI» is a setting of the AI group, on by default", _spec.get("ai_online", {}).get("group") == "ia" and _spec["ai_online"]["default"] is True)
_p = _lb.monitor.build_ai_prompt(12, "printing", "x.gcode", 40, 210, None, "en", {"score": 91, "why": "local_sure"})
_p2 = _lb.monitor.build_ai_prompt(12, "printing", "x.gcode", 40, 210, None, "en", {"score": 55, "why": "motion+local"})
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


_lb.monitor.local_ai.model, _lb.monitor.local_ai.source = _EmbedModel([0.2, 0.2]), "base"
_lb.monitor.personal.layer = {"version": "test-1", "w": _lb.np.array([8.0] + [0.0] * 7), "b": 0.0, "weight": 0.5}
_det.local_state, _det.cooldown_until = {}, 0
_det._local_look(_frame, 9500.0, False)
_off = _det.local_state["score"]
_trained_on = []
_train_later = _lb.monitor.train_personal_later
_lb.monitor.train_personal_later = lambda why="": _trained_on.append(why)   # (no real training here: it would remove the layer above)
_lc.post("/api/backend/config", json={"personal_learning": True})
_lb.monitor.train_personal_later = _train_later
_det.local_state = {}
_det._local_look(_frame, 9600.0, False)
_on = _det.local_state["score"]
check("1.107: switched on, the personal layer's rating is blended with the base model's (off: the base model's alone)",
      _lb.monitor.personal.enabled is True and _off == 20.0 and abs(_on - 59.98) < 0.1, (_off, _on))
check("... switching it on starts a training", _trained_on == ["switched on"], _trained_on)
import threading as _threading  # noqa: E402
_runs, _gate, _real_train = [], _threading.Event(), _lb.monitor.personal.train


def _slow_train(model):
    _lb.monitor.personal.training = True
    _runs.append(1)
    _gate.wait(10)
    _lb.monitor.personal.training = False
    return {}


def _until(count):
    for _ in range(100):
        if len(_runs) >= count:
            break
        time.sleep(0.05)
    return len(_runs)


_lb.monitor.personal.train = _slow_train
_lb.monitor.train_personal_later("labelled")
_until(1)
_lb.monitor.train_personal_later("cleared")
_lb.monitor.train_personal_later("cleared again")
_gate.set()
_until(2)
time.sleep(0.3)
check("1.201.10: asked while a training runs: it trains once more when that one ends (not once for each)", len(_runs) == 2, len(_runs))
_lb.monitor.personal.train = _real_train
_lb.monitor.personal.layer = None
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
check("1.124: two boxes about the same place, or not", _lb.monitor.same_place((0.1, 0.1, 0.1, 0.1), (0.12, 0.1, 0.08, 0.12)) and not _lb.monitor.same_place((0.1, 0.1, 0.1, 0.1), (0.5, 0.1, 0.1, 0.1))
      and not _lb.monitor.same_place(None, (0.1, 0.1, 0.1, 0.1)))
check("1.124: a close look: a square around the box, with a margin, inside the picture",
      _lb.monitor.crop_rect((0.4, 0.4, 0.1, 0.1), 1000, 500) == (350, 125, 550, 325) and _lb.monitor.crop_rect((0.95, 0.9, 0.05, 0.1), 1000, 500) == (850, 350, 1000, 500)
      and _lb.monitor.crop_rect(None, 1000, 500) is None, (_lb.monitor.crop_rect((0.4, 0.4, 0.1, 0.1), 1000, 500), _lb.monitor.crop_rect((0.95, 0.9, 0.05, 0.1), 1000, 500)))
_lb.monitor.personal.layer = None
_det.local_enabled, _det.local_filter, _det.local_doubt, _det.local_sure, _det.local_every = True, True, 35, 80, 15
_det.change_box, _det.change_at = None, None
_with_scores([0.2])
_views = _det.local_views(_frame, 100.0)
check("... no calibration, no change seen: the local model looks at the whole picture only", [n for n, _ in _views] == ["whole"], [n for n, _ in _views])
_det.change_box, _det.change_at = (0.1, 0.1, 0.1, 0.1), 100.0
_views = _det.local_views(_frame, 100.0)
check("... a change seen by OpenCV: also a closer look at it (a square crop of the picture)",
      [n for n, _ in _views] == ["whole", "change"] and _views[1][1].shape[0] == _views[1][1].shape[1] < _frame.shape[0], [(n, v.shape) for n, v in _views])
check("... forgotten after 5 minutes", [n for n, _ in _det.local_views(_frame, 100.0 + _lb.monitor.LOCAL_CHANGE_MEMORY_S + 1)] == ["whole"])
_det._bed_box = lambda z=None: (0.15, 0.36, 0.70, 0.61)   # 1.130: a calibrated camera: where the bed is
_views = _det.local_views(_frame, 100.0)
_fh, _fw = _frame.shape[:2]
check("1.130: a calibrated camera: the bed instead of the whole picture (the frame and the cables around it look like tangles)",
      [n for n, _ in _views] == ["bed", "change"] and abs(_views[0][1].shape[1] - 0.70 * 1.08 * _fw) <= 2 and abs(_views[0][1].shape[0] - 0.61 * 1.08 * _fh) <= 2,
      [(n, v.shape) for n, v in _views])
check("... the bed's view is not squared, with a small margin; almost the whole picture or nothing: no bed view",
      _lb.monitor.bed_rect((0.1, 0.2, 0.5, 0.4), 1000, 500) == (80, 92, 620, 308) and _lb.monitor.bed_rect((0.0, 0.0, 1.0, 1.0), 1000, 500) is None
      and _lb.monitor.bed_rect(None, 1000, 500) is None and _lb.monitor.bed_rect((0.5, 0.5, 0.01, 0.01), 1000, 500) is None, _lb.monitor.bed_rect((0.1, 0.2, 0.5, 0.4), 1000, 500))
_saved_box = _lb.monitor.detector._bed_box
_lb.monitor.detector._bed_box = lambda z=None: (0.1, 0.2, 0.3, 0.4 + (0.1 if z is None else z / 100.0))   # taller with the nozzle's height
check("1.132.1: the personal layer's view is the bed alone, whatever the height the last print ended at (no training again at each restart)",
      _lb.monitor.personal_view() == (0.1, 0.2, 0.3, 0.4), _lb.monitor.personal_view())
_v_bed = _lb.monitor.memory_version()
_lb.monitor.detector._bed_box = lambda z=None: (0.2, 0.2, 0.3, 0.4)   # the camera calibrated again: another view
_v_other = _lb.monitor.memory_version()
_lb.monitor.detector._bed_box = lambda z=None: None                   # no calibration: the whole picture
check("1.132.2: the false alarms' embeddings belong to the model and the view (a new calibration: described again)",
      _v_bed == _lb.monitor.local_ai.model.version + "|0.100,0.200,0.300,0.400" and _v_other != _v_bed and _lb.monitor.memory_version() == _lb.monitor.local_ai.model.version,
      (_v_bed, _v_other, _lb.monitor.memory_version()))
_lb.monitor.detector._bed_box = _saved_box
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
      _det.local_state.get("doubt_until") == 3000.0 + _lb.monitor.LOCAL_BOOST_S and _det.local_state.get("peak") == 50.0, _det.local_state)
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
_lb.monitor.camera_frame = lambda timeout=5: _frame
_with_scores([0.42])
_det.change_box, _det.change_at = None, None
_r = _lc.post("/api/local_model", json={"test": True})
check("1.124: «Try now»: the local model on the camera's picture, with its thresholds", _r.status_code == 200 and _r.get_json()["score"] == 42.0
      and _r.get_json()["views"] == {"whole": 42.0} and _r.get_json()["doubt"] == 35, _r.get_json())
_lb.monitor.local_ai.model = None
_r = _lc.post("/api/local_model", json={"test": True})
check("... without a model: said so", _r.status_code == 409 and _r.get_json()["error"], _r.get_json())
_s = _lc.get("/api/print/detector/status").get_json()
check("1.124: the status says whether the local model is there, and the highest OpenCV score", _s["local_available"] is False and "peak_score" in _s["stats"], _s)
check("1.198.10: ... and its two levels, so the Home strip needs no other call", (_s["local_doubt"], _s["local_sure"]) == (35, 80), _s)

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
_lb.monitor.local_ai.model = type("M", (), {"version": "test-1", "predict": lambda self, f: (_seen.append(int(f[600, 500, 0])), (0.1, None))[1]})()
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
_lb.monitor.false_memory.forget()
_lb.monitor.false_memory.add(_scene, 70, "person", "20261114-001000", "test-1")
_lb.monitor.personal.layer = None
_lb.monitor.local_ai.model = _VecModel([(0.74, _scene + _rng.normal(scale=0.15, size=1024))] * 3)
_det.local_state, _det.cooldown_until = {}, 0
_det.local_enabled, _det.ai_online, _det.local_doubt, _det.local_sure = True, True, 35, 80
_det.change_box, _det.change_at = None, None
for _t in (5000.0, 5015.0, 5030.0):
    _asked = _det._local_look(_frame, _t, False)
check("1.125: a scene the person marked as a false alarm: three looks at 74% are no doubt (no question, no boost)",
      not _asked and _det.local_state.get("doubt_run") == 0 and (_det.local_state.get("known") or {}).get("source") == "person"
      and _det.local_state.get("known_looks") == 3 and "doubt_until" not in _det.local_state, _det.local_state)
_lb.monitor.local_ai.model = _VecModel([(0.95, _scene)])
_det._local_look(_frame, 5045.0, False)
check("... the same scene much worse (95%, more than 15 points above): it counts again", _det.local_state.get("doubt_run") == 1 and _det.local_state.get("sure_run") == 1
      and _det.local_state.get("known") is None, _det.local_state)
_lb.monitor.local_ai.model = _VecModel([(0.74, _rng.normal(size=1024))])
_det._local_look(_frame, 5060.0, False)
check("... another scene at 74%: a doubt as before", _det.local_state.get("doubt_run") == 2, _det.local_state)

# the person's label teaches it, «right» forgets it
_lb.monitor.false_memory.forget()
_pic = os.path.join(tempfile.mkdtemp(), "alarm.jpg")
cv2.imwrite(_pic, _frame)
_alarm = _lb.monitor.record_alert({"outcome": "local model", "action": "PAUSE", "confidence": 82, "summary": "spaghetti?"}, _pic)
_other = _rng.normal(size=1024)
_lb.monitor.local_ai.model = _VecModel([(0.82, _other)])
_r = _lc.post("/api/print/alerts/%s/label" % _alarm["id"], json={"label": "false"})
check("1.125: «false alarm» on an alarm of the local model: it learns that scene (the person's, kept)", _r.status_code == 200
      and _lb.monitor.false_memory.info("test-1") == {"person": 1, "online": 0}, (_r.get_json(), _lb.monitor.false_memory.info()))
check("... with the alarm's score", _lb.monitor.false_memory.match(_other, 90, "test-1") is not None and _lb.monitor.false_memory.match(_other, 99, "test-1") is None)
_lb.monitor.local_ai.model = _VecModel([(0.82, _other)])
_lc.post("/api/print/alerts/%s/label" % _alarm["id"], json={"label": "right"})
check("... marked «right» after all: forgotten", _lb.monitor.false_memory.info("test-1") == {"person": 0, "online": 0}, _lb.monitor.false_memory.info())
_lb.monitor.local_ai.model = _VecModel([(0.82, _other)])
_lc.post("/api/print/alerts/%s/label" % _alarm["id"], json={"label": "false"})
_g = _lc.get("/api/local_model").get_json()
check("1.125: the local model's page says how many false alarms it learned", (_g.get("false_alarms") or {}).get("person") == 1, _g.get("false_alarms"))
_kept = os.path.join(_lb.DATA_DIR, "personal", "false_alarms", "%s.jpg" % _alarm["id"])
check("1.125: a small copy of the marked picture is kept apart (not in the recordings): for a new base model", os.path.isfile(_kept)
      and cv2.imread(_kept).shape[1] <= 320, _kept)
_newer = _rng.normal(size=1024)
_lb.monitor.local_ai.model = _VecModel([(0.82, _newer)])
_lb.monitor.local_ai.model.version = "test-2"
_lb.monitor.refresh_false_alarms()
check("... a new base model: the person's false alarm described again from it, still known", _lb.monitor.false_memory.info("test-2") == {"person": 1, "online": 0}
      and _lb.monitor.false_memory.match(_newer, 80, "test-2") is not None, _lb.monitor.false_memory.items)
_r = _lc.post("/api/local_model", json={"forget_false_alarms": True})
check("... «Forget» empties it, the small pictures too", _r.get_json().get("forgotten") == 1 and _lb.monitor.false_memory.info() == {"person": 0, "online": 0}
      and not os.path.isfile(_kept), _r.get_json())

# the online AI's «fine» teaches it for a while
post, calls = _chain_post({"groq": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.false_memory.forget()
b_ai.monitor.detector.local_doubt = 35
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60, local={"score": 72.0, "why": "local_doubt", "vector": _scene, "model": "test-1"})
check("1.125: the online AI answers «fine» to a doubt of the local model: that scene is learned (online, for some hours)",
      b_ai.monitor.false_memory.info("test-1") == {"person": 0, "online": 1} and b_ai.monitor.false_memory.items[-1]["until"] is not None, b_ai.monitor.false_memory.items)
b_ai.monitor.false_memory.forget()
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60, local={"score": 20.0, "why": None, "vector": _scene, "model": "test-1"})
check("... not when the local model had no doubt (20%)", b_ai.monitor.false_memory.info("test-1") == {"person": 0, "online": 0})
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.false_memory.forget()
b_ai.monitor.detector.local_doubt = 35
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60, local={"score": 95.0, "why": "local_sure", "vector": _scene, "model": "test-1"})
check("1.132.4: a stop the second look did not confirm is no «fine» to learn: the first look saw a problem there",
      (b_ai.monitor.detector.last_analysis.get("analysis") or {}).get("original_action") == "PAUSE" and b_ai.monitor.false_memory.info("test-1") == {"person": 0, "online": 0},
      (b_ai.monitor.detector.last_analysis.get("analysis"), b_ai.monitor.false_memory.info()))
_lb.monitor.local_ai.model = None

print("== 1.144.0: false-alarm memory, recordings")
class _VecModel:
    version = "test-v"
    def predict(self, f):
        return 0.1, np.arange(4, dtype=np.float32) + float(f[0, 0, 0])
_lb.monitor.local_ai.model, _lb.monitor.local_ai.source = _VecModel(), "base"
_det.local_vec = "the monitor's"
_got, _vec = _det.local_look(_frame, 100.0)
check("1.144.0: the local look gives its vector back and leaves the monitor's own alone (a web request cannot change it)",
      _got is not None and _vec is not None and len(_vec) == 4 and _det.local_vec == "the monitor's" and _det.local_judge(_frame, 100.0) == _got, (_got, _vec, _det.local_vec))
_lb.monitor.local_ai.model = None

_sb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"values": {"enabled": False}})
_sc = _sb.app.test_client()
_T = time.time() - 4 * 3600
_sb.monitor.reviews.observe("printing", "long.gcode", _T)
_sb.monitor.reviews.add_frame(fakes.frame(), _T + 10, {"progress": 1.0})
_sb.monitor.reviews.observe("complete", "", _T + 10800)
_rid = _sb.monitor.reviews.pending(_T + 10900)["id"] if _sb.monitor.reviews.pending(_T + 10900) else None
for _name, _a, _b in (("A", _T, _T + 7200), ("B", _T + 7200, _T + 10800)):   # a restart 2 h into the print
    _id = time.strftime("%Y%m%d-%H%M%S", time.localtime(_a)) + "-long_part"
    os.makedirs(os.path.join(_sb.monitor.recorder.root, _id))
    json.dump({"id": _id, "file": "long.gcode", "started": _a, "ended": _b, "end_state": "x", "frames": 1, "bytes": 1, "release": "1", "config": {},
               "label": {"outcome": None, "failed_at": None}, "truncated": False, "live_triggers": [], "alerts": [], "cpu": {}},
              open(os.path.join(_sb.monitor.recorder.root, _id, "session.json"), "w"))
_ids = _sb.monitor.recorder.ids()
_r = _sc.post("/api/print/review/" + _rid, json={"outcome": "failed", "failed_at": _T + 9000})
_la = [_sb.monitor.recorder.load(i)["label"] for i in _ids]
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
_mcfg = _lb.monitor_config.MonitorConfig(_mp)
check("1.152.0: a monitor.json with «Sure from» below «In doubt from»: both go back to the defaults",
      (_mcfg.values["local_doubt"], _mcfg.values["local_sure"]) == (35, 80), _mcfg.values)
json.dump({"values": {"local_doubt": 40, "local_sure": 90}}, open(_mp, "w"))
check("... a good pair in the file is kept", (_lb.monitor_config.MonitorConfig(_mp).values["local_doubt"], _lb.monitor_config.MonitorConfig(_mp).values["local_sure"]) == (40, 90))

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
_real_print_state = _bj.routes_updates._print_state
_bj.REPO_DIR, _bj.routes_updates._print_state = _dv, lambda: "standby"
check("1.175.0: the same release in VERSION: the backend keeps running", _bj.routes_updates.new_release_to_run() is None)
open(os.path.join(_dv, "VERSION"), "w").write("9.9.9\n")
_seen = {}
for _state in ("printing", "paused", "unknown", "standby", "complete", ""):
    _bj.routes_updates._print_state = lambda _state=_state: _state
    _seen[_state] = _bj.routes_updates.new_release_to_run()
check("... a new release in VERSION: it restarts only when Klipper says no print runs (printing, paused, slow or no answer waits)",
      _seen == {"printing": None, "paused": None, "unknown": None, "standby": "9.9.9", "complete": "9.9.9", "": None}, _seen)
_bj.MOONRAKER_URL = "http://127.0.0.1:9"
_bj.routes_updates._print_state = _real_print_state
check("... Moonraker not answering at all: it waits", _bj.routes_updates._print_state() == "" and _bj.routes_updates.new_release_to_run() is None)
os.remove(os.path.join(_dv, "VERSION"))
check("... VERSION missing for a moment (git replacing it): no restart", _bj.routes_updates.new_release_to_run() is None)
if _saved_port is not None:
    os.environ["KLIPPEYE_PORT"] = _saved_port
_ms.shutdown(); _ms.server_close()

finish()
