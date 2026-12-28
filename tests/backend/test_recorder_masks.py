#!/usr/bin/env python3
"""Backend tests: Recorder and replay, camera calibration, machine masks, the expected zone.

    python3 test_recorder_masks.py [--quick]
"""
from brain import *  # noqa: F401,F403

print("== 1.12.0: recorder, labels, replay (phase 3: measuring the monitor)")
import subprocess as _sub2  # noqa: E402
import re  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "backend"))
import recorder as _rec  # noqa: E402
import monitor_core as _core  # noqa: E402

# 1.132.5: the camera brightens the picture: what was black stays black, it does not become «changed»
_fj = _core.FrameJudge()
_fj.bg = _core.np.full((60, 100), 100, _core.np.uint8)
_fj.bg[:, :20] = 0                                  # a black part (black filament, a shadow)
_bright = _core.np.full((60, 100), 150, _core.np.uint8)
_bright[:, :20] = 0                                 # the rest 50 levels brighter: the average moves by 40
_fj._compare_with_background(_bright)
check("1.132.5: an exposure change does not turn black points into changed ones", _fj.stats["global_change"] < 1, _fj.stats["global_change"])

# --- the recorder alone
rroot = os.path.join(tmp(), "recordings")
rr = _rec.Recorder(rroot, _core.cv2, "9.9.9")
rr.observe("printing", "a.gcode", 1000.0)
check("recorder off: nothing is opened", rr.session is None and not os.path.exists(rroot))
rr.configure(True, 500)
rr.observe("printing", "../../etc/a b.gcode", 1000.0, {"sensitivity": 35})
sid1 = rr.session["id"]
check("printing: a recording opens, its id is safe (time + cleaned file name)", re.fullmatch(r"\d{8}-\d{6}-a_b", sid1) is not None and os.path.isfile(os.path.join(rroot, sid1, "session.json")), sid1)
img = fakes.frame(EDGE)
for i in range(5):
    rr.add_frame(img, 1000.0 + i * 3, {"layer": i, "score": 0.5, "trig": False})
p1 = rr.frame_path(sid1, 1)
check("pictures: 540x360 JPEG, one line each in frames.jsonl", p1 and _core.cv2.imread(p1).shape[:2] == (360, 540) and len(rr.frames(sid1)) == 5 and rr.frames(sid1)[4]["layer"] == 4, rr.frames(sid1)[:1])
rr.note_trigger(1010.0)
ev = {"id": "20990101-000000", "outcome": "analysed", "action": "PAUSE", "summary": "x"}
rr.attach_alert(ev)
check("an AI verdict right after a live alarm is linked to the recording", ev.get("session") == sid1 and ev.get("frame") == 5 and len(rr.session["alerts"]) == 1, ev)
rr.observe("paused", "../../etc/a b.gcode", 1020.0)
check("paused: the same recording goes on", rr.session and rr.session["id"] == sid1)
rr.observe("complete", "", 1030.0)
s1 = rr.load(sid1)
check("print ended: closed with its end state and time", rr.session is None and s1["end_state"] == "complete" and s1["ended"] == 1030.0 and s1["frames"] == 5 and len(s1["live_triggers"]) == 1, s1)
try:
    rr.set_label(sid1, "failed", 5.0)
    bad = False
except ValueError:
    bad = True
check("label: a failure time outside the recording is refused", bad)
check("label: failed from a moment of the recording", rr.set_label(sid1, "failed", 1006.0)["failed_at"] == 1006.0 and rr.load(sid1)["label"]["outcome"] == "failed")
try:
    rr.set_label(sid1, "maybe")
    bad = False
except ValueError:
    bad = True
check("label: an unknown outcome is refused", bad)
for evil in ("../x", "20990101-000000/../../", "x", ""):
    check("a bad id is refused (%r)" % evil, rr.load(evil) is None and rr.frame_path(evil, 1) is None and rr.delete(evil) is False)
rr.observe("printing", "b.gcode", 2000.0)
sid2 = rr.session["id"]
for i in range(40):
    rr.add_frame(fakes.frame((i * 20, 100, 60, 60)), 2000.0 + i * 3, {"score": None, "trig": False})
used = rr.summary()["used_bytes"]
rr.max_bytes = used - 1000   # less than what is there: the oldest goes
rr.observe("complete", "", 2200.0)
check("over the space limit: the oldest recording is deleted, the newest stays", not os.path.exists(os.path.join(rroot, sid1)) and os.path.exists(os.path.join(rroot, sid2)), os.listdir(rroot))
rr.max_bytes = 10
rr.observe("printing", "c.gcode", 3000.0)
for i in range(_rec.SAVE_EVERY):
    rr.add_frame(img, 3000.0 + i, {})
check("a print that alone fills the space: it stops growing (truncated), the others are deleted", rr.session["truncated"] is True and rr.add_frame(img, 3100.0, {}) is None and "stopped" in rr.status, rr.status)
rr.observe("complete", "", 3200.0)
real_usage = _rec.shutil.disk_usage
_rec.shutil.disk_usage = lambda path: type("U", (), {"free": 10 * 1024 ** 2, "total": 1, "used": 1})()
rr.max_bytes = 10 ** 9
rr.observe("printing", "d.gcode", 4000.0)
check("less than 1 GB free: nothing is written, the status says so", rr.add_frame(img, 4000.0, {}) is None and "1 GB" in rr.status, rr.status)
_rec.shutil.disk_usage = real_usage
rr.observe("complete", "", 4010.0)
last_id = rr.ids()[-1]
check("delete: the folder goes", rr.delete(last_id) and not os.path.exists(os.path.join(rroot, last_id)))
rr.configure(False, 500)
check("switched off: status off", rr.status == "off")

# --- the backend: live recording during a (fake) print
fake.snapshots = 0
fake.state.update({"print_state": "printing", "progress": 0.5, "file_position": 5000, "file_size": 10000, "total_duration": 500.0,
                   "hotend": 210.0, "hotend_target": 210.0, "layer": 7, "filename": "benchy.gcode", "frames": blink(EDGE, 60)})
drec = tmp()
mr = load_brain(NEW_BRAIN, drec, fake, brain_json={"values": {"enabled": False, "persistent_filter": False, "record": True, "check_interval": 1, "cooldown": 10}})
mr.monitor.detector.call_ai_analysis = lambda *args, **kwargs: None   # no AI in this test: only the recording
mr.monitor.detector.local_enabled = False   # 1.201.3: alone with the local model, an alarm would start no rest
mr.monitor.detector.enabled = True
mr.monitor.detector.start()
ok_trigger = wait_for(lambda: mr.monitor.recorder.session is not None and len(mr.monitor.recorder.session["live_triggers"]) >= 1, 25)
check("live: recording on + print running -> a recording with the pictures and the live alarm", ok_trigger, mr.monitor.recorder.status)
time.sleep(4)   # a few pictures during the monitor's pause after the alarm
sid = mr.monitor.recorder.session["id"] if mr.monitor.recorder.session else None
fake.state["print_state"] = "complete"
wait_for(lambda: mr.monitor.recorder.session is None, 12)
mr.monitor.detector.stop()
cr = mr.app.test_client()
j = cr.get("/api/recordings").get_json()
check("/api/recordings: the print, ended 'complete', with pictures and its alarm", j["ok"] and j["enabled"] is True and len(j["sessions"]) == 1 and j["sessions"][0]["id"] == sid
      and j["sessions"][0]["end_state"] == "complete" and j["sessions"][0]["frames"] >= 5 and j["sessions"][0]["live_triggers"] >= 1 and j["used_bytes"] > 0, j)
check("... and it is not cached", cr.get("/api/recordings").headers.get("Cache-Control") == "no-store")
d = cr.get("/api/recordings/" + sid).get_json()
fr = d["frames"]
check("/api/recordings/<id>: session (file, settings in use) and pictures with layer and progress", d["session"]["file"] == "benchy.gcode" and d["session"]["config"].get("check_interval") == 1
      and fr[0]["layer"] == 7 and fr[0]["layers"] == 40 and fr[0]["progress"] == 50.0 and any(f["trig"] for f in fr), (d["session"].get("file"), fr[:2]))
check("... pictures taken during the pause after the alarm are marked", any(f.get("cool") for f in fr), [f.get("cool") for f in fr])
full = mr.monitor.recorder.frames(sid)
check("... the toolhead position is kept with each picture (commanded and live)", full[0].get("pos") in ([120.5, 80.2, 5.0], [120.5, 80.3, 5.0]) and full[0].get("live") == [121.0, 80.5, 5.0], full[0])
r = cr.get("/api/recordings/%s/frames/1.jpg" % sid)
check("a picture: 200 JPEG", r.status_code == 200 and r.mimetype == "image/jpeg" and r.data[:2] == b"\xff\xd8")
check("a picture that is not there, or a bad id: 404", cr.get("/api/recordings/%s/frames/99999.jpg" % sid).status_code == 404 and cr.get("/api/recordings/..%2Fx/frames/1.jpg").status_code == 404)
check("label: 400 for an unknown outcome, 404 for an unknown recording", cr.post("/api/recordings/%s/label" % sid, json={"outcome": "maybe"}).status_code == 400
      and cr.post("/api/recordings/20990101-000000/label", json={"outcome": "ok"}).status_code == 404)
r = cr.post("/api/recordings/%s/label" % sid, json={"outcome": "ok"})
check("label 'ok' saved in session.json", r.status_code == 200 and mr.monitor.recorder.load(sid)["label"]["outcome"] == "ok", r.get_json())
# an AI verdict linked to the recording, then marked by the person
mr.monitor.recorder.last_trigger = (sid, time.time(), 3, time.time())
mr.monitor.record_alert({"outcome": "analysed", "action": "PAUSE", "summary": "strings"})
hist = mr.monitor.read_alert_history(5)
aid = hist[0]["id"]
check("the alert history entry knows its recording and picture", hist[0].get("session") == sid and hist[0].get("frame") == 3, hist[0])
r = cr.post("/api/print/alerts/%s/label" % aid, json={"label": "false"})
check("alert label 'false': in the history and in the recording", r.status_code == 200 and mr.monitor.read_alert_history(5)[0]["label"] == "false"
      and mr.monitor.recorder.load(sid)["alerts"][-1]["label"] == "false", (r.get_json(), mr.monitor.recorder.load(sid)["alerts"]))
check("alert label: 400 for a bad label, 404 for an unknown alarm", cr.post("/api/print/alerts/%s/label" % aid, json={"label": "maybe"}).status_code == 400
      and cr.post("/api/print/alerts/20990101-000000/label", json={"label": "false"}).status_code == 404)
r = cr.post("/api/print/alerts/%s/label" % aid, json={"label": None})
check("alert label null: the label goes away", r.status_code == 200 and "label" not in mr.monitor.read_alert_history(5)[0])
# 1.26: the recording shows its alarms with the picture and the label of the alert history (judged inside the recording)
_hist_entry = mr.monitor.read_alert_history(5)[0]
cr.post("/api/print/alerts/%s/label" % aid, json={"label": "right"})
_alerts = cr.get("/api/recordings/" + sid).get_json()["session"]["alerts"]
_mine = [x for x in _alerts if x.get("id") == aid]
check("1.26 /api/recordings/<id>: its alarms carry the label (and the picture, when saved) of the alert history", len(_mine) == 1 and _mine[0]["label"] == "right"
      and _mine[0].get("image") == _hist_entry.get("image") and _mine[0].get("frame") == 3, _mine)
check("1.26.1 an alarm without a picture shows the recorded frame of the alarm", _mine[0].get("picture") == "/api/recordings/%s/frames/3.jpg" % sid, _mine[0].get("picture"))
_pic = mr.monitor.recorder.frame_path(sid, 2)
time.sleep(1.1)   # alarm ids are the second they happened
mr.monitor.recorder.last_trigger = (sid, time.time(), 2, time.time())
_ev = mr.monitor.record_alert({"outcome": "AI error 429", "score": 1.0, "error": "too many"}, _pic)
_got = [x for x in cr.get("/api/recordings/" + sid).get_json()["session"]["alerts"] if x.get("id") == _ev["id"]]
check("1.26.1 the recording keeps its own copy of the alarm's picture (alert-<id>.jpg) and serves it", _got and _got[0].get("picture") == "/api/print/alerts/image/" + _ev["image"]
      and mr.monitor.recorder.alert_picture_path(sid, _ev["id"]) and cr.get("/api/recordings/%s/alerts/%s.jpg" % (sid, _ev["id"])).status_code == 200
      and cr.get("/api/recordings/%s/alerts/20990101-000000.jpg" % sid).status_code == 404 and _got[0].get("error") == "too many", _got)
os.remove(os.path.join(mr.monitor.ALERT_HISTORY_DIR, _ev["image"]))
_hist_lines = open(os.path.join(mr.monitor.ALERT_HISTORY_DIR, "history.jsonl")).read().splitlines()
open(os.path.join(mr.monitor.ALERT_HISTORY_DIR, "history.jsonl"), "w").write("\n".join(l for l in _hist_lines if _ev["id"] not in l) + "\n")
_got = [x for x in cr.get("/api/recordings/" + sid).get_json()["session"]["alerts"] if x.get("id") == _ev["id"]]
check("1.26.1 ... when the history has forgotten it, the recording's copy is shown", _got and _got[0].get("picture") == "/api/recordings/%s/alerts/%s.jpg" % (sid, _ev["id"]), _got)
r = cr.post("/api/print/alerts/%s/label" % _ev["id"], json={"label": "false", "session": sid})
check("1.26.2 an alarm that left the history is labelled in its recording", r.status_code == 200 and [x for x in mr.monitor.recorder.load(sid)["alerts"] if x["id"] == _ev["id"]][0]["label"] == "false", r.get_json())
r = cr.post("/api/print/alerts/%s/label" % _ev["id"], json={"label": None})
check("1.26.2 ... also without saying which recording (it is looked for)", r.status_code == 200 and [x for x in mr.monitor.recorder.load(sid)["alerts"] if x["id"] == _ev["id"]][0]["label"] is None, r.get_json())
check("1.26.2 ... an alarm that is nowhere: 404", cr.post("/api/print/alerts/20990101-000000/label", json={"label": "false", "session": sid}).status_code == 404)
cr.post("/api/print/alerts/%s/label" % _ev["id"], json={"label": "right", "session": sid})
_pr = cr.get("/api/print/alerts/precision").get_json()
check("1.28 /api/print/alerts/precision: the judged alarms of history and recordings, an AI error counted apart, the table of the minimum confidence",
      _pr["ok"] and _pr["no_verdict"] >= 1 and isinstance(_pr["thresholds"], list) and _pr["current"] == 70 and mr.monitor.detector.ai_min_confidence == 0, _pr)   # 1.207.0: 0 is «automatic»: the value in use
cr.post("/api/print/alerts/%s/label" % _ev["id"], json={"label": None, "session": sid})
class _R429:
    def __init__(self, headers, text):
        self.headers, self.text = headers, text
    def json(self):
        return json.loads(self.text)
check("1.26.1 a 429: the wait asked (Retry-After, or 'try again in 1m2.5s' in the text)", mr.monitor._retry_after_s(_R429({"retry-after": "7"}, "")) == 7.0
      and mr.monitor._retry_after_s(_R429({}, "Please try again in 1m2.5s.")) == 62.5 and mr.monitor._retry_after_s(_R429({}, "no")) is None)
check("1.26.1 ... and the service's words, without the account id", mr.monitor._ai_error_detail(_R429({}, json.dumps({"error": {"message": "Rate limit in organization org_ABC123 on tokens per day"}}))) == "Rate limit in organization org_… on tokens per day")
cr.post("/api/print/alerts/%s/label" % aid, json={"label": None})

# --- the replay (scripts/replay.py) on that recording
REPLAY = os.path.join(ROOT, "scripts", "replay.py")
out_json = os.path.join(tmp(), "m.json")
rp = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json], capture_output=True, text=True, timeout=120)
res = json.load(open(out_json))
check("replay: a table with the print, its alarms and the label", rp.returncode == 0 and "TOTAL" in rp.stdout and "benchy" in rp.stdout and "went fine" in rp.stdout, rp.stdout + rp.stderr)
row = res["sessions"][0]
check("replay: with the thresholds of the recording it raises alarms like the live monitor did; all false (the print went fine)", row["alarms"] >= 1 and row["false"] == row["alarms"]
      and res["total"]["false_per_hour"] is not None and row["ms_per_check"] is not None, row)
rp2 = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json, "--set", "score_threshold=30", "--set", "persist_checks=4"], capture_output=True, text=True, timeout=120)
res2 = json.load(open(out_json))
check("replay --set: other thresholds, other count (30% of the band must move: no alarm)", rp2.returncode == 0 and res2["sessions"][0]["alarms"] == 0 < row["alarms"] and res2["overrides"] == {"score_threshold": 30, "persist_checks": 4}, (res2["sessions"][0]["alarms"], row["alarms"]))
mr.monitor.recorder.set_label(sid, "failed", fr[0]["t"])
rp3 = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json], capture_output=True, text=True, timeout=120)
res3 = json.load(open(out_json))
check("replay: a print failed from the start, its first alarm caught it (with the delay)", res3["sessions"][0]["seen"] is True and res3["sessions"][0]["false"] == 0
      and res3["total"]["failures"] == 1 and res3["total"]["seen"] == 1 and res3["sessions"][0]["delay_s"] >= 0, res3["sessions"][0])
mr.monitor.recorder.set_label(sid, "failed", None)
_sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json], capture_output=True, timeout=120)
res5 = json.load(open(out_json))
check("1.201.10: replay: a failed print without the moment is read, and says nothing about caught or false",
      res5["sessions"][0]["outcome"] == "failed" and res5["sessions"][0]["seen"] is None and res5["sessions"][0]["false"] is None and res5["total"]["failures"] == 0, res5["total"])
mr.monitor.recorder.set_label(sid, "failed", fr[0]["t"])
rpc = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json, "--current", "--compare"], capture_output=True, text=True, timeout=300)
resc = json.load(open(out_json))
_variants = {v["id"]: v for v in resc.get("compare") or []}
check("1.28 replay --compare: less and more sensitive (1.5x and 0.75x the change threshold in use), each with its totals, and a table",
      rpc.returncode == 0 and {"less_sensitive", "more_sensitive"} <= set(_variants) and _variants["less_sensitive"]["overrides"]["score_threshold"] > _variants["more_sensitive"]["overrides"]["score_threshold"]
      and "alarms" in _variants["less_sensitive"]["total"] and _variants["less_sensitive"]["total"]["alarms"] <= resc["total"]["alarms"] <= _variants["more_sensitive"]["total"]["alarms"]
      and "less sensitive" in rpc.stdout, (rpc.stdout[-600:], rpc.stderr[-300:], list(_variants)))
check("... no G-code zone or mask variant without a calibration (nothing to compare)", "no_zone" not in _variants and "no_masks" not in _variants)
mr.monitor.recorder.set_label(sid, None)
_sub2.run([sys.executable, REPLAY, "--data", drec, "--json", out_json], capture_output=True, timeout=120)
row4 = json.load(open(out_json))["sessions"][0]
check("replay: not marked: false alarms unknown", row4["false"] is None and row4["outcome"] is None, row4)
empty = tmp()
rp4 = _sub2.run([sys.executable, REPLAY, "--data", empty], capture_output=True, text=True, timeout=60)
# a picture left empty by a power cut while it was being written: skipped and counted, the measure goes on
_one = sorted(n for n in os.listdir(os.path.join(drec, "recordings", sorted(os.listdir(os.path.join(drec, "recordings")))[0])) if n.endswith(".jpg"))[2]
_session_dir = os.path.join(drec, "recordings", sorted(os.listdir(os.path.join(drec, "recordings")))[0])
open(os.path.join(_session_dir, _one), "wb").close()
open(os.path.join(_session_dir, sorted(n for n in os.listdir(_session_dir) if n.endswith(".jpg"))[3]), "wb").write(b"not a jpeg")
_ej = os.path.join(tmp(), "e.json")
rpe = _sub2.run([sys.executable, REPLAY, "--data", drec, "--json", _ej], capture_output=True, text=True, timeout=120)
rese = json.load(open(_ej)) if os.path.isfile(_ej) else {}
check("replay: an empty and a broken picture are skipped and counted (no OpenCV error)", rpe.returncode == 0 and rese.get("ok") and rese["total"]["unreadable_frames"] == 2
      and "empty or broken" in rpe.stdout, (rpe.returncode, rpe.stderr[-400:], rese.get("total")))
check("replay without recordings: says how to start, exit 0", rp4.returncode == 0 and "No recordings" in rp4.stdout, rp4.stdout + rp4.stderr)

# --- measuring from the dashboard
check("1.26 measure: ids that are not recordings, or none, are refused (400)", cr.post("/api/recordings/measure", json={"ids": []}).status_code == 400
      and cr.post("/api/recordings/measure", json={"ids": ["20990101-000000"]}).status_code == 400 and cr.post("/api/recordings/measure", json={"ids": "x"}).status_code == 400)
_popen_seen = []
_real_popen = mr.subprocess.Popen
class _FakeMeasure:
    def __init__(self, command, **kw):
        _popen_seen.append(command)
    def poll(self):
        return 0
mr.subprocess.Popen = _FakeMeasure
r = cr.post("/api/recordings/measure", json={"ids": [sid]})
mr.subprocess.Popen = _real_popen
mr.routes_monitor._measure["process"] = None
check("1.26 measure: the chosen recordings go to replay.py as --session", r.status_code == 200 and _popen_seen and _popen_seen[-1][-2:] == ["--session", sid], _popen_seen)
r = cr.post("/api/recordings/measure")
check("POST /api/recordings/measure starts the replay", r.status_code == 200 and r.get_json()["state"] == "running", r.get_json())
_seen_cmd = []
_real_popen2 = mr.subprocess.Popen
wait_for(lambda: cr.get("/api/recordings/measure").get_json()["state"] != "running", 90)
class _FakeMeasure2:
    def __init__(self, command, **kw):
        _seen_cmd.append(command)
    def poll(self):
        return 0
mr.subprocess.Popen = _FakeMeasure2
cr.post("/api/recordings/measure", json={"compare": True})
mr.subprocess.Popen = _real_popen2
mr.routes_monitor._measure["process"] = None
check("1.28 measure {compare: true}: replay.py --compare", _seen_cmd and "--compare" in _seen_cmd[-1], _seen_cmd)
r = cr.post("/api/recordings/measure")
wait_for(lambda: cr.get("/api/recordings/measure").get_json()["state"] != "running", 90)
j = cr.get("/api/recordings/measure").get_json()
check("GET: done, with the result (one print, the thresholds in use now)", j["state"] == "done" and j["result"]["settings"] == "current" and j["result"]["total"]["recordings"] == 1, j)
r = cr.delete("/api/recordings/" + sid)
check("DELETE: the recording goes, then 404", r.status_code == 200 and cr.get("/api/recordings/" + sid).status_code == 404 and cr.delete("/api/recordings/" + sid).status_code == 404)
# 1.125: several at once; the examples of a labelled one stay with the personal layer
import cv2 as _cv  # noqa: E402
import numpy as _np  # noqa: E402
import personal_layer as _pl  # noqa: E402
_many = []
for _k, _id in enumerate(("20261114-010000-a", "20261114-020000-b", "20261114-030000-c")):
    _f = os.path.join(mr.monitor.RECORDINGS_DIR, _id)
    os.makedirs(_f, exist_ok=True)
    with open(os.path.join(_f, "frames.jsonl"), "w") as _h:
        for _n in range(1, 13):
            _cv.imwrite(os.path.join(_f, "%06d.jpg" % _n), _np.full((120, 160, 3), 40 + _n * 10, _np.uint8))
            _h.write(json.dumps({"n": _n, "t": 7000 + _n * 10}) + "\n")
    json.dump({"id": _id, "file": "x.gcode", "started": 7000, "ended": 7130, "label": {"outcome": "ok"} if _k == 0 else None}, open(os.path.join(_f, "session.json"), "w"))
    _many.append(_id)
_before = sorted(k for k, _, _ in _pl.examples_of(mr.DATA_DIR) if k.startswith("rec/" + _many[0]))
r = cr.post("/api/recordings/delete", json={"ids": _many + ["20990101-000000"]})
check("1.125: several recordings deleted at once; one that is not there is said", r.status_code == 200 and r.get_json()["deleted"] == _many
      and r.get_json()["missing"] == ["20990101-000000"] and not any(os.path.isdir(os.path.join(mr.monitor.RECORDINGS_DIR, i)) for i in _many), r.get_json())
_after = sorted(k for k, _, _ in _pl.examples_of(mr.DATA_DIR) if k.startswith("rec/" + _many[0]))
check("... the labelled one's examples are still there for the personal layer (kept apart)", _before and _after == _before, (len(_before), len(_after)))
check("... a wrong list is refused", cr.post("/api/recordings/delete", json={"ids": ["../x"]}).status_code == 400 and cr.post("/api/recordings/delete", json={"ids": []}).status_code == 400)
check("CPU of the monitor: time of a check in the status", isinstance(mr.monitor.detector.stats.get("check_ms"), float), mr.monitor.detector.stats)
check("the recording settings are in the menu's list (group 'recording')", [s["key"] for s in cr.get("/api/backend/config").get_json()["spec"] if s["group"] == "recording"] == ["record", "record_max_mb", "print_review"])
check("turning recording off from the menu reaches the recorder", cr.post("/api/backend/config", json={"values": {"record": False}}).status_code == 200 and mr.monitor.recorder.enabled is False and mr.monitor.recorder.status == "off")
fake.state["filename"] = "test.gcode"

print("== 1.13.0: camera calibration (phase 4a)")
import camera_model as _cm  # noqa: E402
_rng = _core.np.random.default_rng(7)
CAM_W, CAM_H = 1280, 720
_texture = _core.cv2.GaussianBlur((_rng.random((CAM_H + 80, CAM_W + 80)) * 255).astype(_core.np.uint8), (5, 5), 0)


def _look_at(cam, target):
    np_ = _core.np
    fwd = np_.asarray(target, float) - cam
    fwd /= np_.linalg.norm(fwd)
    right = np_.cross(fwd, [0, 0, 1.0])
    right /= np_.linalg.norm(right)
    rot = np_.stack([right, np_.cross(fwd, right), fwd])
    return rot, -rot @ cam


_rot, _t = _look_at(_core.np.array([175.0, -60.0, 120.0]), [175.0, 200.0, -40.0])   # front-centre camera, looking down at the bed
TRUE_CAM = {"model": "fisheye", "width": CAM_W, "height": CAM_H, "params": [CAM_W / 3.2, CAM_W / 2 + 15, CAM_H / 2 - 10, 0.03, -0.01] + list(_cm.rotation_to_vector(_rot)) + list(_t)}


def render_camera(state):
    """A picture of the fake camera: a fixed texture (what the movement check looks at), moved by state["cam_shift"] pixels."""
    dx, dy = state.get("cam_shift", (0, 0))
    img = _texture[40 + dy:40 + dy + CAM_H, 40 + dx:40 + dx + CAM_W]
    return fakes.jpeg(_core.cv2.cvtColor(img, _core.cv2.COLOR_GRAY2BGR))


def true_tap(frame, noise=1.5):
    uv, _ = _cm.project(TRUE_CAM, [frame])
    return [float(uv[0][0] + _rng.normal(0, noise) / CAM_W), float(uv[0][1] + _rng.normal(0, noise) / CAM_H)]


fake.state.update({"render": render_camera, "print_state": "standby", "homed": "", "position": [175.0, 175.0, 10.0]})
dcal = tmp()
mc = load_brain(NEW_BRAIN, dcal, fake, brain_json={"values": {"enabled": False}})
cc = mc.app.test_client()
j = cc.get("/api/camera/calibration").get_json()
check("GET: not calibrated, the printer read, the kind guessed from Klipper's settings (corexy + z_tilt: Z moves the bed)", j["ok"] and j["saved"] is None and j["printer"]["homed"] == ""
      and j["guess"] == "bed" and j["targets"] == [], j)
r = cc.post("/api/camera/calibration/options", json={"z_moves": "sideways"})
check("options: an unknown kind is refused (400)", r.status_code == 400)
r = cc.post("/api/camera/calibration/options", json={"z_moves": "bed", "toolhead": {"width": 60, "depth": 70, "height": 70}})
j = cc.get("/api/camera/calibration").get_json()
check("1.136.0: Z moves the bed: the method is markers, nothing to take before the markers", r.status_code == 200 and j["method"] == "markers" and j["targets"] == [], j["targets"])
check("1.136.0: method detail is refused (400)", cc.post("/api/camera/calibration/options", json={"method": "detail"}).status_code == 400)
check("1.136.0: an unknown method is refused (400)", cc.post("/api/camera/calibration/options", json={"method": "paint"}).status_code == 400)
r = cc.post("/api/camera/calibration/options", json={"z_moves": "toolhead", "method": "paint"})
check("1.136.0: a refused method changes nothing (z_moves stays bed)", r.status_code == 400 and cc.get("/api/camera/calibration").get_json()["draft"]["z_moves"] == "bed")
r = cc.post("/api/camera/calibration/options", json={"method": "markers"})
j = cc.get("/api/camera/calibration").get_json()
check("Z moves the bed, with markers: no points before the markers are on the bed", r.status_code == 200 and j["method"] == "markers" and j["targets"] == [], j["targets"])
import camera_markers as _mk  # noqa: E402
r = cc.get("/api/camera/markers.stl")
_stl = r.data
check("the markers STL: 6 pyramids (36 triangles) sized for this bed, as a download", r.status_code == 200 and "klippeye-camera-markers.stl" in r.headers.get("Content-Disposition", "")
      and len(_stl) == 84 + 36 * 50 and _core.np.frombuffer(_stl[80:84], "<u4")[0] == 36, (r.status_code, len(_stl)))



def sliced_markers(dx, dy, count=6):
    return fakes.sliced_markers(fake.state["axis_min"], fake.state["axis_max"], dx, dy, count=count)


fake.state["gcodes"] = {"benchy.gcode": "G90\nM83\nG1 Z0.2\nG1 X10 Y10 E5\nG1 X100 Y10 E5\n", "klippeye-camera-markers_PLA_12m.gcode": sliced_markers(4.0, -3.0), "notes.txt": "x"}
r = cc.get("/api/camera/gcode-files")
check("the G-code files on the printer (newest first, only G-code)", r.status_code == 200 and [f["path"] for f in r.get_json()["files"]] == ["klippeye-camera-markers_PLA_12m.gcode", "benchy.gcode"], r.get_json())
r = cc.post("/api/camera/calibration/markers", json={"file": "missing.gcode"})
check("markers from a file that is not there: 400", r.status_code == 400, r.get_json())
r = cc.post("/api/camera/calibration/markers", json={"file": "benchy.gcode"})
check("markers from a file without them: 400 'print the KlippEye markers file'", r.status_code == 400 and "markers file" in r.get_json()["error"], r.get_json())
fake.state["gcodes"]["five.gcode"] = sliced_markers(0, 0, count=5)
r = cc.post("/api/camera/calibration/markers", json={"file": "five.gcode"})
check("a file with 5 markers: 400 '5 markers found instead of 6'", r.status_code == 400 and "5 markers" in r.get_json()["error"], r.get_json())
r = cc.post("/api/camera/calibration/markers", json={"file": "klippeye-camera-markers_PLA_12m.gcode"})
mk = r.get_json().get("markers") or {}
_expect = [(x + 4.0, y - 3.0) for x, y in _mk.marker_positions(fake.state["axis_min"], fake.state["axis_max"])]
check("markers read from the printed G-code: 6, where the slicer put them (moved 4, -3), tips at 10 mm", r.status_code == 200 and mk.get("source") == "file" and len(mk["points"]) == 6
      and all(abs(p[0] - e[0]) < 0.3 and abs(p[1] - e[1]) < 0.3 and abs(p[2] - 10.0) < 0.01 for p, e in zip(mk["points"], _expect)), mk)
j = cc.get("/api/camera/calibration").get_json()
tg = j["targets"]
check("now 6 nozzle points just above the tips, then the 6 markers with the bed lowered", [t["kind"] for t in tg] == ["nozzle"] * 6 + ["mark"] * 6
      and all(t["z"] == 13.0 for t in tg[:6]) and all(t["z"] >= 20 and t["height"] == 10.0 for t in tg[6:]) and (tg[0]["x"], tg[0]["y"]) == (round(_expect[0][0], 2), round(_expect[0][1], 2)), tg)
r = cc.post("/api/camera/calibration/marks", json={"nozzle": 400, "bed": 60})
check("blobs: a wrong temperature is refused (400)", r.status_code == 400 and "170" in r.get_json()["error"], r.get_json())
del fake.scripts[:]
fake.state["homed"] = "xyz"   # the blobs need a homed printer (homing itself is checked below)
r = cc.post("/api/camera/calibration/marks", json={"nozzle": 215, "bed": 65})
wait_for(lambda: mc.camera_cal.marks["state"] != "running", 10)
blob_script = [x for x in fake.scripts if "M109" in x]
_bs = blob_script[0] if blob_script else ""
check("the blobs: the chosen temperatures, a disc at each of the 6 points, retraction and Z hop between them, then cools down",
      r.status_code == 200 and mc.camera_cal.marks["state"] == "done" and "M109 S215" in _bs and "M190 S65" in _bs and _bs.count("G1 E-1 F2400") == 7
      and _bs.count("G0 Z5 F1200") == 6 and _bs.rstrip().endswith("M400") and "M104 S0" in _bs, (mc.camera_cal.marks, _bs[:300]))
check("... the blobs are the markers now (0.6 mm tall)", mc.camera_cal.draft["markers"]["source"] == "blobs" and [p[2] for p in mc.camera_cal.draft["markers"]["points"]] == [0.6] * 6)
r = cc.post("/api/camera/calibration/markers", json={"file": "klippeye-camera-markers_PLA_12m.gcode"})
tg = cc.get("/api/camera/calibration").get_json()["targets"]
check("... and the printed ones again (back to the file)", r.status_code == 200 and mc.camera_cal.draft["markers"]["source"] == "file" and tg[6]["height"] == 10.0)
fake.state["homed"] = ""
r = cc.post("/api/camera/calibration/goto", json={"target": "tip1"})
check("not homed: no move (409, 'home the printer first')", r.status_code == 409 and "home" in r.get_json()["error"], r.get_json())
fake.state["print_state"] = "printing"
r = cc.post("/api/camera/calibration/home")
check("while printing: not even homing (409)", r.status_code == 409)
fake.state["print_state"] = "standby"
del fake.scripts[:]
r = cc.post("/api/camera/calibration/home")
check("1.29.1 home with the markers on the bed and Klipper not saying where Z is homed: 409 with the risks, nothing sent",
      r.status_code == 409 and [x["kind"] for x in r.get_json()["risks"]] == ["unknown", "no_hop"] and fake.scripts == [], (r.get_json(), fake.scripts))
fake.state["settings"] = dict(fake.state["settings"], safe_z_home={"home_xy_position": [175.0, 175.0], "z_hop": 10.0})
mc.camera_cal._settings = (0.0, None)
j = cc.get("/api/camera/calibration").get_json()
check("1.29.1 GET: where Z is homed (safe_z_home at the centre), the markers clear of it", j["homing"]["how"] == "safe_z_home" and j["homing"]["xy"] == [175.0, 175.0] and j["homing"]["risks"] == [] and j["homing"]["layout_moved"] is False, j.get("homing"))
r = cc.post("/api/camera/calibration/home")
check("home: G28 sent (the motors already kept on: the blobs made the idle timeout longer)", r.status_code == 200 and fake.scripts == ["G28"] and fake.state["homed"] == "xyz"
      and mc.camera_cal._idle_was == 600, (fake.scripts, mc.camera_cal._idle_was))
r = cc.post("/api/camera/calibration/goto", json={"target": "nope"})
check("an unknown point: 400", r.status_code == 400)
del fake.scripts[:]
r = cc.post("/api/camera/calibration/goto", json={"target": "tip1"})
check("goto: up first (above the tallest marker), then across, then down to the point (never dragged over the markers)", r.status_code == 200
      and fake.state["position"] == [tg[0]["x"], tg[0]["y"], 13.0] and fake.scripts[0].splitlines()[1] == "G0 Z15.00 F900"
      and fake.scripts[0].splitlines()[2].startswith("G0 X%.2f Y%.2f" % (tg[0]["x"], tg[0]["y"])), (fake.scripts, fake.state["position"]))
check("tap: u, v must be fractions", cc.post("/api/camera/calibration/point", json={"target": "tip1", "u": 1.5, "v": 0.2}).status_code == 400)
for t in tg:
    cc.post("/api/camera/calibration/goto", json={"target": t["id"]})
    pos = fake.state["position"]
    frame = [pos[0], pos[1], 0.0] if t["kind"] == "nozzle" else [t["x"], t["y"], 10.0 - pos[2]]
    u, v = true_tap(frame)
    r = cc.post("/api/camera/calibration/point", json={"target": t["id"], "u": u, "v": v})
check("markers: the nozzle is parked at the back and the bed lowered when the markers are tapped", tg[-1]["kind"] == "mark" and fake.state["position"][1] == 345.0 and fake.state["position"][2] == tg[-1]["z"], fake.state["position"])
pts = mc.camera_cal.draft["points"]
check("12 points kept (in the draft, also after a reload): nozzle at height 0, marker tips at 10 - Z", len(pts) == 12 and pts["tip1"]["frame"][2] == 0.0 and pts["mark1"]["frame"][2] == round(10.0 - tg[6]["z"], 6) and os.path.isfile(os.path.join(dcal, "camera_draft.json")), list(pts.items())[:2])
check("save before calculating: refused", cc.post("/api/camera/calibration/save").status_code == 400)
r = cc.post("/api/camera/calibration/fit")
fit = r.get_json().get("fit") or {}
check("fit: a good calibration (a few pixels), nothing to redo, the camera found where it is", r.status_code == 200 and fit["quality"] == "good" and fit["rms_px"] < 4 and fit["redo"] == []
      and abs(fit["camera_position"][1] + 60) < 15 and abs(fit["camera_position"][2] - 120) < 15, {k: fit.get(k) for k in ("quality", "rms_px", "redo", "camera_position", "model")})
r = cc.post("/api/camera/calibration/save")
j = cc.get("/api/camera/calibration").get_json()
check("save: camera.json and the reference picture; usable; the draft is gone", r.status_code == 200 and j["saved"]["quality"] == "good" and j["saved"]["points"] == 12 and j["usable"] is True
      and os.path.isfile(os.path.join(dcal, "camera.json")) and os.path.isfile(os.path.join(dcal, "camera_reference.jpg")) and not j["draft"], j["saved"])
fake.state["position"] = [100.0, 200.0, 25.0]
ov = cc.get("/api/camera/overlay").get_json()
truth, _ = _cm.project(TRUE_CAM, [[100.0, 200.0, 0.0]])
check("overlay: the nozzle drawn where it really is (within 1% of the picture)", ov["ok"] and abs(ov["nozzle"][0] - truth[0][0]) < 0.01 and abs(ov["nozzle"][1] - truth[0][1]) < 0.01, (ov.get("nozzle"), truth[0]))
check("... with the toolhead outline around it and the bed outline (bed lowered by Z = 25)", len(ov["toolhead"]) >= 4 and len(ov["bed"]) >= 30 and ov["z_moves"] == "bed")
w = cc.post("/api/camera/check").get_json()
check("camera check: unchanged picture -> ok", w["watch"]["state"] == "ok", w)
fake.state["cam_shift"] = (24, 10)
w = cc.post("/api/camera/check").get_json()
j = cc.get("/api/camera/calibration").get_json()
check("camera moved: 'moved', the calibration is no longer used (usable false)", w["watch"]["state"] == "moved" and j["usable"] is False, (w, j["usable"]))
fake.state["render"] = lambda st: fakes.jpeg(fakes.frame(base=0))
w = cc.post("/api/camera/check").get_json()
check("a black picture says nothing: it stays 'moved' (an unclear look does not clear it)", w["watch"]["state"] == "moved", w)
fake.state["render"] = render_camera
fake.state["cam_shift"] = (0, 0)
w = cc.post("/api/camera/check").get_json()
check("camera put back: ok again", w["watch"]["state"] == "ok", w)
mb = load_brain(NEW_BRAIN, dcal, fake, brain_json={"values": {"enabled": False}})
check("after a restart the calibration is read again", mb.camera_cal.usable() is True and mb.camera_cal.saved["z_moves"] == "bed")
fake.state["gcode_fail"] = "Must home axis first"
r = cc.post("/api/camera/calibration/jog", json={"dx": 10})
check("Klipper refuses a command: 409 with Klipper's words", r.status_code == 409 and "Must home axis first" in r.get_json()["error"], r.get_json())
fake.state["gcode_fail"] = None
check("jog: at most 50 mm", cc.post("/api/camera/calibration/jog", json={"dz": 80}).status_code == 400)
set_cookie(cc, "klippeye_lang", "it")
_it = cc.post("/api/camera/calibration/goto", json={"target": "x"}).get_json()["error"]
delete_cookie(cc, "klippeye_lang")
check("the messages are translated (Italian page)", "punto sconosciuto" in _it.lower(), _it)

# --- a printer where Z moves the toolhead: nozzle at two heights
cc.post("/api/camera/calibration/options", json={"z_moves": "toolhead"})
tg2 = cc.get("/api/camera/calibration").get_json()["targets"]
check("Z moves the toolhead: 12 nozzle points, 6 low (Z 5) and 6 high", [t["kind"] for t in tg2] == ["nozzle"] * 12 and {t["z"] for t in tg2[:6]} == {5.0} and len({t["z"] for t in tg2[6:]}) == 1 and tg2[6]["z"] > 20, tg2)
TRUE_CAM2 = dict(TRUE_CAM, params=list(TRUE_CAM["params"][:5]) + list(_cm.rotation_to_vector(_look_at(_core.np.array([0.0, -50.0, 200.0]), [175.0, 175.0, 0.0])[0])) + list(_look_at(_core.np.array([0.0, -50.0, 200.0]), [175.0, 175.0, 0.0])[1]))
for t in tg2:
    cc.post("/api/camera/calibration/goto", json={"target": t["id"]})
    uv, _ = _cm.project(TRUE_CAM2, [fake.state["position"]])
    cc.post("/api/camera/calibration/point", json={"target": t["id"], "u": float(uv[0][0]), "v": float(uv[0][1])})
fit2 = cc.post("/api/camera/calibration/fit").get_json()["fit"]
check("... the fit is good with exact taps", fit2["quality"] == "good" and fit2["rms_px"] < 1, {k: fit2[k] for k in ("quality", "rms_px", "model")})
cc.post("/api/camera/calibration/forget", json={"target": "high1"})
cc.post("/api/camera/calibration/forget", json={"target": "high2"})
cc.post("/api/camera/calibration/forget", json={"target": "high3"})
cc.post("/api/camera/calibration/forget", json={"target": "high4"})
cc.post("/api/camera/calibration/forget", json={"target": "high5"})
r = cc.post("/api/camera/calibration/fit")
check("7 points: not enough (400 'at least 8 points')", r.status_code == 400 and "8 points" in r.get_json()["error"], r.get_json())
for t in tg2[6:11]:
    cc.post("/api/camera/calibration/goto", json={"target": t["id"]})
    cc.post("/api/camera/calibration/point", json={"target": t["id"], "u": 0.5, "v": 0.5})   # all tapped on the same spot: wrong
_rb = cc.post("/api/camera/calibration/fit")
bad = _rb.get_json().get("fit") or {}
check("wrong taps: no camera fits (400), or the fit says 'poor' / names the points to redo",
      (_rb.status_code == 400 and "no camera fits" in _rb.get_json()["error"]) or bad.get("quality") == "poor" or bad.get("redo"), (_rb.get_json().get("error"), {k: bad.get(k) for k in ("quality", "rms_px", "redo")}))
if bad.get("quality") == "poor":
    check("... save refused", cc.post("/api/camera/calibration/save").status_code == 400)
cc.post("/api/camera/calibration/reset")
check("reset: the draft is gone, the saved calibration stays", not mc.camera_cal.draft and mc.camera_cal.saved is not None)
r = cc.delete("/api/camera/calibration")
check("DELETE: the saved calibration is forgotten", r.status_code == 200 and cc.get("/api/camera/calibration").get_json()["saved"] is None and not os.path.exists(os.path.join(dcal, "camera.json")))
fake.state.update({"render": None, "print_state": "printing", "homed": "xyz"})

print("== 1.15.0: machine masks (phase 4b): the toolhead and the gantry left out")
import machine_masks as _mm  # noqa: E402
MCAM = dict(TRUE_CAM, z_moves="bed", quality="good")
# the real printer of this test: its toolhead and gantry (what the camera sees) and the shape the person set (a bit larger)
REAL_SHAPE = _mm.clean_shape({"toolhead": {"left": 25, "right": 25, "front": 30, "back": 30, "top": 60, "below": 1}, "gantry": {"behind": 25, "depth": 30, "low": 10, "high": 50}})
SET_SHAPE = _mm.clean_shape({"x_range": [0, 350]})
_tex2 = _core.cv2.GaussianBlur((_rng.random((CAM_H, CAM_W)) * 120 + 60).astype(_core.np.uint8), (5, 5), 0)


def render_machine(pos, failure=False):
    """The camera picture with the toolhead and the gantry at `pos` and, when `failure`, a lump of plastic on the bed."""
    img = _core.cv2.cvtColor(_tex2, _core.cv2.COLOR_GRAY2BGR)
    if failure:
        uv, _ = _cm.project(MCAM, [[320.0, 60.0, -pos[2]]])
        _core.cv2.circle(img, (int(uv[0][0] * CAM_W), int(uv[0][1] * CAM_H)), 75, (240, 240, 240), -1)
    parts = _mm.polygons(MCAM, REAL_SHAPE, pos, (0, 350))
    for poly, colour in [(p, (90, 60, 30)) for p in parts["gantry"]] + [(p, (25, 25, 25)) for p in parts["toolhead"]]:
        _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], colour)
    return img


_spots = [(60, 110), (290, 150), (175, 230), (60, 260)]   # four parts on the plate: the toolhead stays half a minute at each
_mrng = _core.np.random.default_rng(3)
_path = []
for _i in range(160):
    _sx, _sy = _spots[(_i // 10) % len(_spots)]
    _p = [_sx + _mrng.normal(0, 8), _sy + _mrng.normal(0, 8), 5.0]
    _path.append((_p, [_p[0] + _mrng.normal(0, 4), _p[1] + _mrng.normal(0, 4), 5.0]))


def run_masks(masks, failure_from=None):
    judge = _core.FrameJudge()
    judge.verbose = False
    alarms = []
    for i, (before, after) in enumerate(_path):
        now = i * 3.0
        if now < judge.cooldown_until:
            continue
        ignore = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [before, after], 540, 360) if masks else None
        _, trig = judge.judge(render_machine(before, failure_from is not None and i >= failure_from), now, ignore)
        if trig:
            alarms.append(i)
    return alarms, judge


poly = _mm.polygons(MCAM, SET_SHAPE, [175.0, 175.0, 5.0], (0, 350))
_tip, _ = _cm.project(MCAM, [[175.0, 175.0, 0.0]])
check("the shape: the toolhead outline around the nozzle tip, the gantry in 10 pieces across the picture", len(poly["toolhead"]) == 1 and len(poly["gantry"]) == 10
      and min(u for u, v in poly["toolhead"][0]) < _tip[0][0] < max(u for u, v in poly["toolhead"][0]) and max(u for p in poly["gantry"] for u, v in p) - min(u for p in poly["gantry"] for u, v in p) > 0.35, poly["toolhead"])
_m = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [[175.0, 175.0, 5.0], [215.0, 175.0, 5.0]], 540, 360)
_real = _core.cv2.resize(_core.cv2.cvtColor(render_machine([195.0, 175.0, 5.0]), _core.cv2.COLOR_BGR2GRAY), (540, 360)) < 30
check("the mask covers the toolhead between the two positions of a check (before and after the picture)", _m.shape == (360, 540) and _m[_real].min() == 255, int((_m[_real] == 0).sum()))
check("no position: no mask (the monitor works as before)", _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [None, None], 540, 360) is None)
check("a wrong size is refused (with the limits)", isinstance(_raises(lambda: _mm.clean_shape({"toolhead": {"left": -5}})), _mm.ShapeError))
check("old calibrations: the shape from the toolhead size (width 80 -> 40 each side)", _mm.from_toolhead_box({"width": 80, "depth": 60, "height": 50})["toolhead"]["left"] == 40.0)
a_off, _ = run_masks(False)
a_on, j_on = run_masks(True)
check("without masks the toolhead moving between parts raises false alarms", len(a_off) >= 2, a_off)
check("with the masks: no false alarm at all", a_on == [] and j_on.stats["masked"] > 0, (a_on, j_on.stats.get("masked")))
a_fail, _ = run_masks(True, 80)
check("... and a real failure (a lump on the bed from check 80) is still caught, within a few checks", a_fail and 80 < a_fail[0] <= 86, a_fail)

# --- the backend: shape, overlay, the mask of the live monitor
dmk = tmp()
os.makedirs(dmk, exist_ok=True)
json.dump(dict(MCAM, saved=int(time.time()), rms_px=1.0, rms=0.001, points={}, toolhead={"width": 60, "depth": 70, "height": 70}, watch={"state": "ok"}), open(os.path.join(dmk, "camera.json"), "w"))
fake.state.update({"render": None, "print_state": "standby", "position": [175.0, 175.0, 5.0], "homed": "xyz"})
mk = load_brain(NEW_BRAIN, dmk, fake, brain_json={"values": {"enabled": False}})
ck = mk.app.test_client()
j = ck.get("/api/camera/calibration").get_json()
check("GET: the shape (from the toolhead size of the calibration, gantry on)", j["shape"]["toolhead"]["left"] == 30.0 and j["shape"]["toolhead"]["front"] == 35.0 and j["shape"]["gantry"]["on"] is True, j.get("shape"))
r = ck.post("/api/camera/shape", json={"toolhead": {"left": 45}, "gantry": {"depth": 25}})
j = r.get_json()
check("POST shape: only the given sizes change; kept in machine_shape.json", r.status_code == 200 and j["shape"]["toolhead"]["left"] == 45.0 and j["shape"]["toolhead"]["right"] == 30.0
      and j["shape"]["gantry"]["depth"] == 25.0 and json.load(open(os.path.join(dmk, "machine_shape.json")))["toolhead"]["left"] == 45.0, j)
set_cookie(ck, "klippeye_lang", "it")
r = ck.post("/api/camera/shape", json={"toolhead": {"top": 900}})
delete_cookie(ck, "klippeye_lang")
check("a wrong size: 400 with the limits, in Italian", r.status_code == 400 and r.get_json()["error"] == "ogni misura deve essere da 0 a 400 mm", r.get_json())
ov = ck.get("/api/camera/overlay").get_json()
check("overlay: the toolhead and the gantry (10 pieces) drawn, with the shape", ov["ok"] and len(ov["toolhead"]) > 2 and len(ov["gantry"]) == 10 and ov["shape"]["toolhead"]["left"] == 45.0, {k: ov.get(k) for k in ("toolhead", "shape")})
r = ck.post("/api/camera/bed_corner", json={"corner": "x9y9", "u": 0.5, "v": 0.5})
check("1.136.0: POST bed_corner: an unknown corner is 400", r.status_code == 400 and r.get_json()["ok"] is False, r.get_json())
corner = ov["bed_corners"]["x1y1"]
r = ck.post("/api/camera/bed_corner", json={"corner": "x1y1", "u": corner[0], "v": corner[1]})
check("... the corner where it is: ok, the bed area set by the person", r.status_code == 200 and r.get_json()["ok"] and mk.camera_cal.bed_area()[1] == "person", r.get_json())
_views, _real_view = [], mk.monitor._view_changed
mk.monitor._view_changed = lambda: _views.append(1)
ck.post("/api/camera/bed_corner", json={"corner": "x1y1", "u": corner[0], "v": corner[1]})
ck.post("/api/camera/calibration/correction", json={"undo": True})
ck.post("/api/camera/check")
mk.monitor._view_changed = _real_view
check("1.156.0: a dragged corner, an undone correction and a check of the camera describe the false alarms on the new view again", len(_views) == 3, _views)
r = ck.post("/api/camera/bed_corner", json={"corner": "x1y1", "u": None, "v": "a"})
check("... u or v missing or not a number: 400, not 500", r.status_code == 400 and "fractions" in r.get_json()["error"], (r.status_code, r.get_json()))
mk.camera_cal.set_shape({"bed": None})
mm1 = mk.camera_cal.monitor_mask([[175.0, 175.0, 5.0], [180.0, 175.0, 5.0]], 540, 360)
check("the live monitor gets a mask; the printer's X travel is kept for the replay", mm1 is not None and mm1.shape == (360, 540) and mm1.any()
      and json.load(open(os.path.join(dmk, "machine_shape.json")))["x_range"] == fake.state["axis_min"][:1] + fake.state["axis_max"][:1])
mk.camera_cal.watch = {"state": "moved"}
check("camera moved: no mask (never half masks)", mk.camera_cal.monitor_mask([[175.0, 175.0, 5.0]], 540, 360) is None)
mk.camera_cal.watch = {"state": "ok"}
check("the setting 'Leave out the toolhead and the gantry' (on by default)", any(c["key"] == "machine_masks" and c["default"] is True for c in mk.monitor_config.CONFIG_SPEC))
fake.state["position"] = [175.0, 175.0, 10.0]

# --- the replay with the masks, on a recording with the toolhead positions
drm = tmp()
os.makedirs(drm, exist_ok=True)
for name in ("camera.json", "machine_shape.json"):
    shutil.copy(os.path.join(dmk, name), os.path.join(drm, name))
json.dump(SET_SHAPE, open(os.path.join(drm, "machine_shape.json"), "w"))
rec = _rec.Recorder(os.path.join(drm, "recordings"), _core.cv2, "1.15.0")
rec.configure(True, 500)
rec.observe("printing", "four_parts.gcode", 5000.0, {})
for i, (before, after) in enumerate(_path):
    rec.add_frame(render_machine(before), 5000.0 + i * 3.0, {"live": [round(v, 1) for v in before], "live2": [round(v, 1) for v in after], "score": None, "trig": False})
rec.observe("complete", "", 5000.0 + 3 * len(_path))
rec.set_label(rec.ids()[0], "ok")
_mj = os.path.join(tmp(), "mm.json")
rp = _sub2.run([sys.executable, REPLAY, "--data", drm, "--json", _mj], capture_output=True, text=True, timeout=300)
res_on = json.load(open(_mj))
rp_off = _sub2.run([sys.executable, REPLAY, "--data", drm, "--set", "machine_masks=off", "--json", _mj], capture_output=True, text=True, timeout=300)
res_off = json.load(open(_mj))
check("replay: the masks are used on every recorded picture (they have the position) and the table says so", rp.returncode == 0 and res_on["total"]["masks"] == "on"
      and res_on["total"]["masked_frames"] == len(_path) and "Toolhead and gantry left out: yes" in rp.stdout, (res_on["total"], rp.stdout[-400:], rp.stderr[-400:]))
check("replay: fewer false alarms with the masks than with machine_masks=off", res_off["total"]["masks"] == "off" and res_on["total"]["false"] < res_off["total"]["false"],
      (res_on["total"]["false"], res_off["total"]["false"]))

print("== 1.16.0: expected zone (phase 4c), masks that do not hide a failure, fast moves")
import print_zone as _pz  # noqa: E402
_g6 = fakes.sliced_markers([0.0, 0.0, -5.0], [350.0, 350.0, 340.0], 0, 0)
_objs = _pz.objects_from_gcode(_g6)
check("objects from the G-code: one per printed object (6 pyramids), the skirt left out", len(_objs) == 6 and all(len(o["polygon"]) >= 3 for o in _objs)
      and max(max(p[0] for p in o["polygon"]) - min(p[0] for p in o["polygon"]) for o in _objs) < 25, [o["polygon"] for o in _objs[:1]])
check("... the same reading the file line by line (a big file is never held in memory)", _pz.objects_from_gcode(iter(_g6.splitlines())) == _objs)
check("objects from Klipper's exclude_object (those with a polygon)", _pz.objects_from_exclude([{"name": "A", "polygon": [[1, 2], [3, 4], [5, 1]]}, {"name": "B"}, "x"]) == [{"name": "A", "polygon": [[1.0, 2.0], [3.0, 4.0], [5.0, 1.0]]}])
_pm = _pz.part_mask(_core.cv2, _core.np, MCAM, [{"name": "p", "polygon": [[155, 155], [195, 155], [195, 195], [155, 195]]}], 5.0, 270, 180)
check("1.123: the part as the camera sees it (to know when the toolhead hides it); nothing before the first layer",
      _core.cv2.countNonZero(_pm) > 50 and _core.cv2.countNonZero(_pz.part_mask(_core.cv2, _core.np, MCAM, [{"name": "p", "polygon": [[155, 155], [195, 155], [195, 195]]}], 0.0, 270, 180)) == 0)
_parts = _pz.outlines(MCAM, [{"name": "p", "polygon": [[155, 155], [195, 155], [195, 195], [155, 195]]}], 5.0, [0, 0], [350, 350])
check("outlines: the watched bed (in pieces) and the expected zone of the object", len(_parts["watched"]) >= 12 and len(_parts["expected"]) == 1, (len(_parts["watched"]), len(_parts["expected"])))
_fast = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [[60.0, 60.0, 5.0], [280.0, 280.0, 5.0]], 540, 360)
_box = _core.np.zeros((360, 540), _core.np.uint8)
for _poly in _mm.polygons(MCAM, SET_SHAPE, [60.0, 60.0, 5.0], (0, 350), [280.0, 280.0, 5.0], parts=("toolhead",))["toolhead"]:
    _core.cv2.fillPoly(_box, [(_core.np.array(_poly) * [540, 360]).astype(_core.np.int32)], 255)
_gantry_only = _mm.mask(_core.cv2, _core.np, MCAM, dict(SET_SHAPE, toolhead=dict(SET_SHAPE["toolhead"], left=0, right=0, front=0, back=0, top=0, below=0)), [[60.0, 60.0, 5.0], [280.0, 280.0, 5.0]], 540, 360)
check("a fast diagonal move (220 mm in X and Y while the picture is taken): the toolhead is covered along its way, not by one big rectangle",
      _core.cv2.countNonZero(_core.cv2.bitwise_and(_fast, _core.cv2.bitwise_not(_gantry_only))) < 0.6 * _core.cv2.countNonZero(_box), (_core.cv2.countNonZero(_fast), _core.cv2.countNonZero(_box)))

# the toolhead passing over a failure must not hide it (a mask in some checks = "not seen", not "unchanged")
_jb = _core.FrameJudge()
_jb.verbose = False
_base = _core.cv2.cvtColor(_tex2, _core.cv2.COLOR_GRAY2BGR)
_hit = []
for _i in range(60):
    _img = _base.copy()
    if _i >= 30:
        _core.cv2.rectangle(_img, (280, 190), (440, 340), (250, 250, 250), -1)   # a failure in the outer band, from check 30
    _ign = _core.np.zeros((360, 540), _core.np.uint8)
    if _i % 2:
        _core.cv2.rectangle(_ign, (110, 70), (240, 190), 255, -1)   # every other check the toolhead covers it
    if _i * 3.0 >= _jb.cooldown_until and _jb.judge(_img, _i * 3.0, _ign)[1]:
        _hit.append(_i)
check("a failure covered by the toolhead every other check is still caught", _hit and 30 < _hit[0] <= 36, _hit)

# the whole bed watched outside the parts: a growing part does not count, plastic next to it does
_PART = [[155, 155], [195, 155], [195, 195], [155, 195]]
_OBJ = [{"name": "p", "polygon": _PART}]


def render_print(pos, height, failure=False):
    img = _core.cv2.cvtColor(_tex2, _core.cv2.COLOR_GRAY2BGR)
    poly = _pz.prism_outline(MCAM, _PART, -pos[2], -pos[2] + height)
    _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], (40, 140, 200))
    if failure:
        uv, _ = _cm.project(MCAM, [[215.0, 165.0, -pos[2]]])
        _core.cv2.circle(img, (int(uv[0][0] * CAM_W), int(uv[0][1] * CAM_H)), 60, (240, 240, 240), -1)
    parts = _mm.polygons(MCAM, REAL_SHAPE, pos, (0, 350))
    for poly, colour in [(p, (90, 60, 30)) for p in parts["gantry"]] + [(p, (25, 25, 25)) for p in parts["toolhead"]]:
        _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], colour)
    return img


_prng = _core.np.random.default_rng(11)
_ppath = []
for _i in range(200):
    _h = 0.3 + _i * 0.05
    _ppath.append((_h, [155 + _prng.random() * 40, 155 + _prng.random() * 40, _h], [155 + _prng.random() * 40, 155 + _prng.random() * 40, _h]))


def run_zone(use_zone, failure_from=None):
    judge = _core.FrameJudge()
    judge.verbose = False
    alarms = []
    for i, (height, before, after) in enumerate(_ppath):
        now = i * 3.0
        if now < judge.cooldown_until:
            continue
        ignore = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [before, after], 540, 360)
        zone = _pz.masks(_core.cv2, _core.np, MCAM, _OBJ, before[2], [0, 0], [350, 350], 540, 360) if use_zone else None
        if judge.judge(render_print(before, height, failure_from is not None and i >= failure_from), now, ignore, zone)[1]:
            alarms.append(i)
    return alarms


check("outer band only (as before): plastic next to the part, in the middle of the picture, is NOT seen", run_zone(False, 100) == [])
check("whole bed outside the part: the part growing for 10 minutes raises no alarm", run_zone(True) == [])
_zf = run_zone(True, 100)
check("... and the plastic next to it is caught within a few checks", _zf and 100 < _zf[0] <= 110, _zf)

# 1.70: the part itself is watched below the layer being printed: a string in front of the part (inside its outline)
_WIDE = [[80.0, 140.0], [270.0, 140.0], [270.0, 190.0], [80.0, 190.0]]   # a long part, growing to 30 mm
_WOBJ = [{"name": "w", "polygon": _WIDE}]
_wrng = _core.np.random.default_rng(5)
_wpath = []
for _i in range(200):
    _h = 0.3 + _i * 0.15
    _wpath.append((_h, [80 + _wrng.random() * 190, 165 + _wrng.random() * 25, _h], [80 + _wrng.random() * 190, 165 + _wrng.random() * 25, _h]))


def render_string(pos, height, string=False):
    img = _core.cv2.cvtColor(_tex2, _core.cv2.COLOR_GRAY2BGR)
    poly = _pz.prism_outline(MCAM, _WIDE, -pos[2], -pos[2] + height)
    _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], (40, 140, 200))
    if string:   # strings across the front face of the part, low down (printed long ago)
        uv, _ = _cm.project(MCAM, [[95.0, 140.0, -pos[2] + 4.0], [150.0, 140.0, -pos[2] + 9.0], [110.0, 140.0, -pos[2] + 13.0], [165.0, 140.0, -pos[2] + 6.0]])
        pts = [(int(u * CAM_W), int(v * CAM_H)) for u, v in uv]
        for p0, p1 in zip(pts, pts[1:]):
            _core.cv2.line(img, p0, p1, (245, 245, 245), 6)
    parts = _mm.polygons(MCAM, REAL_SHAPE, pos, (0, 350))
    for poly, colour in [(p, (90, 60, 30)) for p in parts["gantry"]] + [(p, (25, 25, 25)) for p in parts["toolhead"]]:
        _core.cv2.fillPoly(img, [(_core.np.array(poly) * [CAM_W, CAM_H]).astype(_core.np.int32)], colour)
    return img


def run_inside(inside, string_from=None):
    judge = _core.FrameJudge()
    judge.verbose = False
    judge.inside_parts = inside
    alarms = []
    for i, (height, before, after) in enumerate(_wpath):
        now = i * 3.0
        if now < judge.cooldown_until:
            continue
        ignore = _mm.mask(_core.cv2, _core.np, MCAM, SET_SHAPE, [before, after], 540, 360)
        zone = _pz.masks(_core.cv2, _core.np, MCAM, _WOBJ, before[2], [0, 0], [350, 350], 540, 360)
        if judge.judge(render_string(before, height, string_from is not None and i >= string_from), now, ignore, zone)[1]:
            alarms.append(i)
    return alarms


_zm3 = _pz.masks(_core.cv2, _core.np, MCAM, _WOBJ, 20.0, [0, 0], [350, 350], 540, 360)
check("1.70: the zone has a third picture, the part already printed (inside the expected zone, without the slice being printed)",
      len(_zm3) == 3 and _zm3[2].any() and not _core.cv2.countNonZero(_core.cv2.bitwise_and(_zm3[2], _core.cv2.bitwise_not(_zm3[1]))), len(_zm3))
check("1.70: ... empty in the first millimetres (nothing settled yet)", not _pz.masks(_core.cv2, _core.np, MCAM, _WOBJ, 1.0, [0, 0], [350, 350], 540, 360)[2].any())
check("1.70: the part growing for 10 minutes still raises no alarm with the part watched", run_inside(True) == [])
_si = run_inside(True, 140)
check("1.70: a string in front of the part, inside its outline, is caught within a few checks", _si and 140 < _si[0] <= 150, _si)
check("1.70: ... and was missed before (the part not watched)", run_inside(False, 140) == [])
check("1.70: the setting 'Watch the parts too' (on by default)", any(c["key"] == "inside_parts" and c["default"] is True for c in mk.monitor_config.CONFIG_SPEC))


# the backend: where the objects come from, the zone of the live monitor, the overlay, the recording
det = mk.monitor.detector
det.expected_zone = True
det._update_zone("a.gcode", {"objects": [{"name": "P", "polygon": _PART}]})
check("live: the objects from exclude_object", det.zone["source"] == "exclude_object" and det.zone["objects"][0]["name"] == "P")
fake.state.setdefault("gcodes", {})["six parts.gcode"] = _g6
det._update_zone("six parts.gcode", {"objects": []})
wait_for(lambda: det.zone.get("file") == "six parts.gcode" and det.zone_reading is None, 20)
check("live: without exclude_object the G-code of the print is read in the background (6 objects)", det.zone.get("source") == "gcode" and len(det.zone["objects"]) == 6, {k: det.zone.get(k) for k in ("file", "source", "why")})
det.meta = {"live": [175.0, 175.0, 5.0], "live2": [176.0, 175.0, 5.0], "pos": [175.0, 175.0, 5.0]}
_zm = det._zone_masks()
check("live: the zone of a check (watched and expected pictures, 540x360)", _zm is not None and _zm[0].shape == (360, 540) and _zm[0].any() and _zm[1].any() and det.meta["zone"] is True and det.stats["zone"] == "gcode")
det.expected_zone = False
check("switched off: no zone (the outer band, as before)", det._zone_masks() is None)
det.expected_zone = True
ov = ck.get("/api/camera/overlay").get_json()
check("overlay: the expected zone of the print running now (6 objects, from the G-code)", ov["zone"] and ov["zone"]["source"] == "gcode" and ov["zone"]["objects"] == 6 and len(ov["zone"]["expected"]) == 6, ov.get("zone"))
check("the setting 'Watch the whole bed, except where the parts are' (on by default)", any(c["key"] == "expected_zone" and c["default"] is True for c in mk.monitor_config.CONFIG_SPEC))
det.zone = {}

# the replay with the zone: a recording that kept its objects and positions
drz = tmp()
os.makedirs(drz, exist_ok=True)
shutil.copy(os.path.join(dmk, "camera.json"), os.path.join(drz, "camera.json"))
json.dump(dict(SET_SHAPE, limits=[[0.0, 0.0], [350.0, 350.0]]), open(os.path.join(drz, "machine_shape.json"), "w"))
recz = _rec.Recorder(os.path.join(drz, "recordings"), _core.cv2, "1.16.0")
recz.configure(True, 500)
recz.observe("printing", "part.gcode", 7000.0, {})
recz.note_zone({"source": "gcode", "objects": _OBJ})
for i, (height, before, after) in enumerate(_ppath):
    recz.add_frame(render_print(before, height, i >= 100), 7000.0 + i * 3.0, {"live": [round(v, 2) for v in before], "live2": [round(v, 2) for v in after], "score": None, "trig": False})
recz.observe("complete", "", 7000.0 + 3 * len(_ppath))
recz.set_label(recz.ids()[0], "failed", 7300.0)
_zj = os.path.join(tmp(), "zz.json")
rpz = _sub2.run([sys.executable, REPLAY, "--data", drz, "--json", _zj], capture_output=True, text=True, timeout=300)
resz = json.load(open(_zj))
_sub2.run([sys.executable, REPLAY, "--data", drz, "--set", "expected_zone=off", "--json", _zj], capture_output=True, text=True, timeout=300)
resz_off = json.load(open(_zj))
check("replay: with the recorded objects the failure next to the part is caught, without false alarms before it", rpz.returncode == 0 and resz["sessions"][0]["seen"] is True
      and resz["sessions"][0]["false"] == 0 and resz["total"]["zoned_frames"] >= 150 and "Whole bed watched outside the parts: yes" in rpz.stdout, (resz["sessions"][0], rpz.stdout[-300:], rpz.stderr[-500:]))
check("replay --set expected_zone=off: the same failure is missed (outer band only)", resz_off["total"]["zone"] == "off" and resz_off["sessions"][0]["seen"] is False, resz_off["sessions"][0])


print("== 1.201.10: a judgement taken back, and «it failed» without the moment")
dj = tmp()
mj = load_brain(NEW_BRAIN, dj, fake, brain_json={"values": {"enabled": False}})
cj = mj.app.test_client()
_trained = []
mj.monitor.train_personal_later = lambda why="": _trained.append(why)
_T = time.time() - 4000


def _recording(sid, count):
    folder = os.path.join(mj.monitor.recorder.root, sid)
    os.makedirs(folder)
    with open(os.path.join(folder, "frames.jsonl"), "w") as f:
        for n in range(1, count + 1):
            _core.cv2.imwrite(os.path.join(folder, "%06d.jpg" % n), _core.np.full((36, 54, 3), 90, _core.np.uint8))
            f.write(json.dumps({"n": n, "t": _T + n * 30}) + "\n")
    json.dump({"id": sid, "file": "x.gcode", "started": _T, "ended": _T + 3000, "end_state": "cancelled", "frames": count, "bytes": 1,
               "label": {"outcome": None, "failed_at": None}, "alerts": [], "live_triggers": []}, open(os.path.join(folder, "session.json"), "w"))


def _wait(fn):
    for _ in range(100):
        if fn():
            return True
        time.sleep(0.05)
    return False


def _copies(prefix):
    return [e for e in _pl._kept_labels(dj).values() if e["key"].startswith(prefix)]


_sid = "20261201-100000-x"
_recording(_sid, 40)
cj.post("/api/recordings/%s/label" % _sid, json={"outcome": "ok"})
_had = _wait(lambda: _copies("rec/%s/" % _sid))
del _trained[:]
r = cj.post("/api/recordings/%s/label" % _sid, json={"outcome": None})
check("1.201.10: the label taken away: its copies are gone and the layer trains again", _had and r.status_code == 200 and not _copies("rec/%s/" % _sid)
      and not _pl.examples_of(dj) and len(_trained) == 1, (_had, len(_copies("rec/%s/" % _sid)), _trained))

mj.monitor.reviews.observe("printing", "y.gcode", _T)
mj.monitor.reviews.observe("cancelled", "", _T + 3000)
_rid = mj.monitor.reviews.pending(_T + 3100)["id"]
mj.monitor.recorder.set_label(_sid, "ok")   # not the route: its copy thread would race the rename
os.rename(os.path.join(mj.monitor.recorder.root, _sid), os.path.join(mj.monitor.recorder.root, _rid))
_s = json.load(open(os.path.join(mj.monitor.recorder.root, _rid, "session.json")))
json.dump(dict(_s, id=_rid, file="y.gcode"), open(os.path.join(mj.monitor.recorder.root, _rid, "session.json"), "w"))
mj.monitor.keep_examples_now()
_had = _copies("rec/%s/" % _rid)
r = cj.post("/api/print/review/" + _rid, json={"outcome": "failed", "problems": ["spaghetti"], "failed_at": None})
_label = mj.monitor.recorder.load(_rid)["label"]
time.sleep(0.5)
check("... «it failed» without the moment: the recording is failed with no moment, and no picture of it is an example, not even an old «fine» copy",
      _had and r.status_code == 200 and _label["outcome"] == "failed" and _label["failed_at"] is None and not _pl.examples_of(dj) and not _copies("rec/"),
      (r.get_json(), _label, len(_copies("rec/"))))
r = cj.post("/api/recordings/%s/label" % _rid, json={"outcome": "failed", "failed_at": None})
check("... the recording's own route takes «failed» with no moment too", r.status_code == 200 and r.get_json()["label"]["failed_at"] is None, r.get_json())
r = cj.post("/api/recordings/%s/label" % _rid, json={"outcome": "failed", "failed_at": 5})
check("... a moment outside the recording is still refused", r.status_code == 400, r.get_json())
cj.post("/api/recordings/%s/label" % _rid, json={"outcome": "failed", "failed_at": _T + 600})
r = cj.post("/api/print/review/" + _rid, json={"outcome": "failed", "problems": ["spaghetti"], "failed_at": None})
_label = mj.monitor.recorder.load(_rid)["label"]
check("... the moment marked on the recording is kept when the answer has none", r.status_code == 200 and _label["outcome"] == "failed" and _label["failed_at"] == round(_T + 600, 2), _label)
finish()
