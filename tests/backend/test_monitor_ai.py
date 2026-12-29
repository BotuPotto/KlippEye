#!/usr/bin/env python3
"""Backend tests: The monitor's AI requests: pictures, neutral text, minimum confidence, backup services.

    python3 test_monitor_ai.py [--quick]
"""
from brain import *  # noqa: F401,F403
import requests as _requests  # noqa: E402

# the Brain the earlier checks of this part use (an AI-key-less one with the monitor off)
mm = load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": False}})
# the detector part before this one ended with the fake printer in standby; the AI checks below ran in that state
fake.state["print_state"] = "standby"

print("== AI: the question, how the answer is read, the minimum confidence, the alert history")
import ai_verdict  # noqa: E402
prompt1, prompt2 = ai_verdict.build_ai_prompt(), ai_verdict.build_ai_prompt("it")
check("1.207.0: the question names no printer, says what a failure is and what is normal, and asks for three keys",
      "VzBot" not in prompt1 and "Not failing:" in prompt1 and "print head" in prompt1 and all(k in prompt1 for k in ('"seen"', '"kind"', '"failing"')), prompt1)
check("1.207.1: the model looks and judges in English, and only then puts its sentence in the person's language", "in English," in prompt2
      and prompt2.index('"failing"') < prompt2.index('"translation"') < prompt2.index("in Italian") and "translation" not in prompt1, prompt2)
_q = ai_verdict.decision_questions()
check("... Gemini Decision gets the same words", _q["failing"]["criteria"]["true_description"].lower() in prompt1.lower() and _q["failing"]["criteria"]["false_description"].lower() in prompt1.lower()
      and [k for k in _q["kind"]["criteria"]] == ["fine", "tangle", "detached", "blob", "unclear"])
_tall, _qt = ai_verdict.build_ai_prompt("en", 35.6), ai_verdict.decision_questions(35.6)
check("1.207.2: a print from 5 mm up: the question says its height, and an empty bed is a failure", "already reached 35 mm" in _tall and "or gone, with the bed empty" in _tall
      and "nothing is printed yet" in prompt1 and "nothing is printed yet" not in _tall and ai_verdict.build_ai_prompt("en", 4.9) == prompt1, _tall)
check("1.207.3: of Gemini Decision's two questions only the kind says the height, and calls an empty bed «detached»", _qt["failing"] == _q["failing"]
      and "already reached 35 mm" in _qt["kind"]["instructions"] and "empty" in _q["kind"]["criteria"]["fine"] and "empty" not in _qt["kind"]["criteria"]["fine"]
      and "empty" in _qt["kind"]["criteria"]["detached"] and ai_verdict.decision_questions(4.9) == _q, _qt)
_df = [ai_verdict.decision_failing(.02, {"detached": gone}, height) for gone, height in ((.85, 5.0), (.93, 40), (.84, 40), (.93, 4.9), (.93, None))]
check("... from 85% that is a failure the yes/no does not see: a sure one, never less than 90%. Less sure, or under 5 mm, the yes/no decides alone",
      _df == [.9, .93, .02, .02, .02] and ai_verdict.decision_failing(.97, {"detached": .9}, 40) == .97 and ai_verdict.decision_failing(.4, {}, 40) == .4, _df)
_rl = ai_verdict.read_look
check("1.207.0: an answer inside a code block, after a thought that has brackets too, with a percent sign or as a fraction",
      _rl('<think>{maybe}</think> ```json\n{"seen": "a nest", "kind": "Tangle", "failing": "95%"}\n```') == {"seen": "a nest", "kind": "tangle", "failing": 95.0} and _rl('{"failing": 0.8}')["failing"] == 80.0)
check("1.207.1: the person reads the translation, or the English sentence when there is none",
      [_rl('{"seen": "a nest", "kind": "tangle", "failing": 95%s}' % more)["seen"] for more in (', "translation": "un nido"', "")] == ["un nido", "a nest"])
check("... words, no number, a number out of range, nothing: not readable", [_rl(x) for x in ("I cannot tell", '{"kind": "tangle"}', '{"failing": "high"}', '{"failing": 400}', "", None)] == [None] * 6)


def _verdict(failing, kind="tangle", minimum=70, seen="", language="en", **place):
    return ai_verdict.verdict_of({"kind": kind, "failing": failing, "seen": seen}, minimum, language, **place)


check("1.207.0: the action comes from the probability: under the minimum CONTINUE, from it PAUSE, from 90% CANCEL",
      [_verdict(f)["action"] for f in (69, 70, 89, 90)] == ["CONTINUE", "PAUSE", "PAUSE", "CANCEL"] and _verdict(85, minimum=90)["action"] == "CONTINUE")
check("... a view the AI cannot tell is never a CANCEL", _verdict(97, "unclear")["action"] == "PAUSE" and _verdict(97, "whatever")["action"] == "PAUSE")
check("... the defect of the settings it counts as, and its confidence", _verdict(80)["spaghetti"] == {"detected": True, "confidence": 80} and _verdict(80, "blob")["spaghetti"]["detected"]
      and _verdict(92, "detached")["empty_bed"] == {"detected": True, "confidence": 92} and _verdict(20)["spaghetti"]["detected"] is False)
check("... the AI's own sentence, or ours in the language for one that answers with numbers only",
      _verdict(80, seen="a nest")["summary"] == "a nest" and "spaghetti" in _verdict(80, language="it")["summary"] and _verdict(80, language="it")["summary"] != _verdict(80)["summary"]
      and _verdict(3, "blob")["summary"] == _verdict(3, "fine")["summary"])

b_ai, cur = fresh_ai(lambda url, **kw: (_sent.append(kw["json"]), ai_look(60, "tangle", "forse un problema"))[1])
_sent = []
b_ai.monitor.detector.call_ai_analysis(cur)
_content = _sent[0]["messages"][0]["content"]
check("1.207.0: one question with one picture, the same text the measurement used", len(_sent) == 1 and len(_sent[0]["messages"]) == 1 and [c["type"] for c in _content] == ["text", "image_url"] and _content[0]["text"] == prompt1, _sent)
check("... failing at 60% under the 70% minimum: CONTINUE", b_ai.monitor.detector.last_analysis["analysis"]["action"] == "CONTINUE" and b_ai.monitor.detector.last_analysis["analysis"]["failing"] == 60, b_ai.monitor.detector.last_analysis)
check("... and /api/print/last_analysis shows it like that (and says 'forse un problema' in the summary)", "forse un problema" in b_ai.app.test_client().get("/api/print/last_analysis").get_json()["analysis"]["summary"])
hist = b_ai.monitor.read_alert_history()
check("history: one event with the verdict, how likely, the words and the picture copied",
      len(hist) == 1 and hist[0]["outcome"] == "analysed" and hist[0]["action"] == "CONTINUE" and hist[0]["confidence"] == 60 and hist[0]["summary"] == "forse un problema"
      and os.path.isfile(os.path.join(b_ai.monitor.ALERT_HISTORY_DIR, hist[0]["image"])) and "reference" not in hist[0], hist)
cl_ai = b_ai.app.test_client()
j = cl_ai.get("/api/print/alerts/history").get_json()
check("/api/print/alerts/history lists the alarms (newest first)", j["ok"] and len(j["alerts"]) == 1 and j["alerts"][0]["id"] == hist[0]["id"])
r = cl_ai.get("/api/print/alerts/image/" + hist[0]["image"])
check("/api/print/alerts/image/<name> sends the picture (jpeg)", r.status_code == 200 and r.mimetype == "image/jpeg" and r.data[:2] == b"\xff\xd8")
r.close()
check("... e rifiuta nomi strani (niente percorsi): 404", all(cl_ai.get("/api/print/alerts/image/" + n).status_code == 404 for n in ("..%2F..%2Fai.json", "ai.json", "20260101-000000-now.png", "x-now.jpg")))

b_ai, cur = fresh_ai(lambda url, **kw: ai_look(40))
b_ai.monitor.set_backend_config({"ai_min_confidence": 30})
b_ai.monitor.detector.call_ai_analysis(cur)
check("ai_min_confidence=30 (the lowest): failing at 40% is a PAUSE", b_ai.monitor.detector.last_analysis["analysis"]["action"] == "PAUSE")
from monitor_core import cv2, np  # noqa: E402
_wide = np.zeros((1080, 1920, 3), np.uint8)


def _shape(frame):
    return cv2.imdecode(np.frombuffer(b_ai.monitor.ai_jpeg(frame), np.uint8), cv2.IMREAD_COLOR).shape[:2]


check("1.207.0: the picture keeps the camera's proportions, at most 1080 on the longer side and never enlarged", _shape(_wide) == (608, 1080) and _shape(_wide[:480, :640]) == (480, 640) and _shape(_wide[:, :720]) == (1080, 720),
      (_shape(_wide), _shape(_wide[:480, :640])))

b_ai, cur = fresh_ai(lambda url, **kw: ai_look(80))
b_ai.monitor.detector.last_ai_call = time.time() - 30
b_ai.monitor.detector.cooldown_until = time.time() + 5
b_ai.monitor.detector.call_ai_analysis(cur)
check("1.19: the AI is resting: no 'skipped' entry, the monitor waits until the AI can look and checks again",
      b_ai.monitor.read_alert_history() == [] and abs(b_ai.monitor.detector.cooldown_until - (b_ai.monitor.detector.last_ai_call + b_ai.monitor.detector.ai_cooldown)) < 1, (b_ai.monitor.read_alert_history()[:1], b_ai.monitor.detector.cooldown_until - time.time()))

# ---------------------------------------------------------------------------------------------------------------------
print("== 1.102: the monitor's start with M73, «empty bed» on a flat print, the second look of a stop, the service's limit")
sbp = ai_verdict.started_by_progress
check("1.102: with the slicer's M73 its figure decides (0% while the file is at 1.5%: not started yet); without, the file as before",
      not sbp(0.0, 0.015, 2) and sbp(0.02, 0.03, 2) and sbp(0.012, 0.012, 2) and not sbp(0.005, 0.005, 2) and sbp(0.0, 0.0, 0))
# 1.201.5: a 1 MB file whose first 100 KB are header and picture, 120 s in, nozzle at its target, no M73
_META = {"gcode_start_byte": 100000, "gcode_end_byte": 1000000}


def _real(position, meta=_META, display=None):
    figure = position / 1000000
    return ai_verdict.real_print_check({"print_stats": {"total_duration": 120}, "extruder": {"temperature": 150, "target": 150},
                                        "display_status": {"progress": figure if display is None else display},
                                        "virtual_sdcard": {"progress": figure, "file_position": position, "file_size": 1000000}}, 2, 8, 90, meta)


check("1.201.5: the header is not print: at the first command the real print has not started", _real(100000) == (False, ["progress 0.0% <2%"]), _real(100000))
check("... at 2% of the G-code it has; without metadata as before",
      _real(118000)[0] and _real(100000, None)[0] and not _real(9000, None)[0] and _real(10000, None)[0], (_real(118000), _real(100000, None)))
check("... with the slicer's M73 that figure still decides", _real(100000, display=0.03)[0] and not _real(200000, display=0.0)[0])

# the service reads the metadata of the file being printed: once, kept by name and size, 404 kept, an unreachable Moonraker not
_name = "sub dir/a #1 100% + b.gcode"
fake.state["metadata"] = {_name: _META}
del fake.metadata_asked[:]
check("1.201.5: print_metadata asks Moonraker for the file (name quoted) and keeps the last one",
      mm.print_metadata(_name, 10) == _META and mm.print_metadata(_name, 10) == _META and fake.metadata_asked == [_name], fake.metadata_asked)
check("... the same name with another size is another file", mm.print_metadata(_name, 11) == _META and len(fake.metadata_asked) == 2)
check("... a file without metadata is asked once", mm.print_metadata("x.gcode", 5) == {} and mm.print_metadata("x.gcode", 5) == {} and len(fake.metadata_asked) == 3, fake.metadata_asked)
_url, mm.MOONRAKER_URL = mm.MOONRAKER_URL, "http://127.0.0.1:1"
_down = mm.print_metadata(_name, 12)
mm.MOONRAKER_URL = _url
check("... Moonraker not reachable: nothing kept, asked again", _down == {} and mm.print_metadata(_name, 12) == _META, (_down, fake.metadata_asked))
check("... no file: nothing asked", mm.print_metadata("", 0) == {} and len(fake.metadata_asked) == 4, fake.metadata_asked)
_clock, _time = [1000.0], mm.time
mm.time = type("Clock", (), {"monotonic": staticmethod(lambda: _clock[0]), "time": staticmethod(_time.time)})
del fake.metadata_asked[:]
mm.print_metadata("late.gcode", 5)
_clock[0] += 59
mm.print_metadata("late.gcode", 5)
_young = len(fake.metadata_asked)
_clock[0] += 2
fake.state["metadata"]["late.gcode"] = _META
_late = mm.print_metadata("late.gcode", 5)
_clock[0] += 3600
check("1.201.5: «no metadata» is asked again after 60 s (Moonraker may still be reading the file); what was found stays",
      _young == 1 and _late == _META and mm.print_metadata("late.gcode", 5) == _META and len(fake.metadata_asked) == 2, (_young, _late, fake.metadata_asked))
mm.time = _time
fake.state.pop("metadata")
print("== a detached part is trusted only when the camera could have seen it")
v = _verdict(95, "detached", language="it", z=0.2)
check("1.102: «detached» on a print 0.2 mm high: not trusted, CANCEL becomes CONTINUE (the original kept), the reason in the language",
      v["action"] == "CONTINUE" and v["original_action"] == "CANCEL" and v["empty_bed"]["detected"] is False and "2 mm" in v["summary"] and "staccat" in v["summary"], v)
check("... 5 mm high, or the height unknown: as the AI said", _verdict(95, "detached", z=5.0)["action"] == "CANCEL" and _verdict(95, "detached")["action"] == "CANCEL")
check("... a tangle on the flat print: the stop stays", _verdict(95, z=0.2, side=12, hidden=True)["action"] == "CANCEL")
v = _verdict(95, "detached", z=8.0, side=12)
check("1.121: a part 12 mm across: too small to say it is gone", v["action"] == "CONTINUE" and "20 mm" in v["summary"], v)
v = _verdict(80, "detached", z=8.0, side=60)
check("... 80% sure (the other defects need 70%): it needs 85%", v["action"] == "CONTINUE" and "85%" in v["summary"], v)
check("... a big part 8 mm high, 95% sure: the stop stays", _verdict(95, "detached", z=8.0, side=60)["action"] == "CANCEL")
_square = [{"name": "cube", "polygon": [[100, 100], [130, 100], [130, 125], [100, 125]]}, {"name": "pin", "polygon": [[10, 10], [14, 10], [14, 14]]}]
check("1.121: the longest side of the biggest object", ai_verdict.largest_side(_square) == 30 and ai_verdict.largest_side([]) is None and ai_verdict.largest_side(None) is None)
v = _verdict(95, "detached", z=8.0, side=60, hidden=True)
check("1.123: the print head in front of the part: not trusted", v["action"] == "CONTINUE" and "print head" in v["summary"], v)
print("== 1.123: a question to the online AI is put off while the toolhead hides the part")
_d = b_ai.monitor.detector
_d.ai_online, _d.ask_waiting = True, None
_hide = {"on": True}
_d._hides_part = lambda: _hide["on"]
check("1.123: the part hidden: not asked now, the question waits", _d._put_off_when_hidden(True, 1000.0) is False and _d.ask_waiting == 1000.0)
check("... still hidden at the next round: still waiting", _d._put_off_when_hidden(False, 1003.0) is False and _d.ask_waiting == 1000.0)
_hide["on"] = False
_d.cooldown_until, _d.cooldown_sec = 1000.0 + 90, 90   # the rest a local «sure» starts with its question
_d.ask_waiting, _hide["on"] = None, True
_d._put_off_when_hidden(True, 1000.0)
check("1.132.4: put off, the question does not start the monitor's rest (it would not look again, and the question would be lost)", _d.cooldown_until <= 1000.0, _d.cooldown_until)
_hide["on"] = False
check("... the head moved away: asked at once, nothing waits any more, and the rest starts now", _d._put_off_when_hidden(False, 1006.0) is True and _d.ask_waiting is None
      and _d.cooldown_until == 1006.0 + 90, _d.cooldown_until)
_d.cooldown_until = 0
_hide["on"] = True
_d._put_off_when_hidden(True, 2000.0)
_hide["on"] = False
_hide["on"] = True
check("1.201.3: ... the head still in front after 90 s: asked anyway, and the rest starts", _d._put_off_when_hidden(False, 2000.0 + b_ai.monitor.HIDDEN_WAIT_S + 1) is True and _d.ask_waiting is None
      and _d.cooldown_until == 2000.0 + b_ai.monitor.HIDDEN_WAIT_S + 1 + 90, (_d.cooldown_until, _d.ask_waiting))
_d._put_off_when_hidden(True, 2500.0)
check("... also when every check raises an alarm while the part stays hidden", _d._put_off_when_hidden(True, 2500.0 + b_ai.monitor.HIDDEN_WAIT_S + 1) is True and _d.ask_waiting is None, _d.ask_waiting)
_d._put_off_when_hidden(True, 2600.0)
_d.in_print = False
_d._follow_print("printing")
check("... a question still waiting does not pass to the next print", _d.ask_waiting is None)
_d._follow_print("standby")
_hide["on"] = False
_d.cooldown_until = 0
check("... the part visible: asked as before; no question: nothing", _d._put_off_when_hidden(True, 3000.0) is True and _d._put_off_when_hidden(False, 3003.0) is False)
_d.ai_online = False
_hide["on"] = True
check("... with the local model only nothing goes online anyway: untouched", _d._put_off_when_hidden(True, 4000.0) is True)
_d.ai_online = True
_hide["on"] = True
_d._put_off_when_hidden(True, 4500.0)
_hide["on"], _d.cooldown_until = False, 0
_d._online_ai_usable = lambda: False
check("1.201.3: the last service goes away while a question waits: dropped, no rest starts", _d._put_off_when_hidden(False, 4503.0) is False and _d.ask_waiting is None and _d.ask_local is None and _d.cooldown_until == 0, (_d.ask_waiting, _d.cooldown_until))
del _d._online_ai_usable
del _d._hides_part
check("... without a calibration it cannot be known: asked as before", _d._part_hidden() is None and _d._put_off_when_hidden(True, 5000.0) is True)
_stop = _verdict(95, seen="nest")
v = ai_verdict.confirm_stop(_stop, _verdict(3, "fine", seen="all fine"), "it", 20)
check("1.102: confirm_stop: the second look sees nothing: CONTINUE, the proposal kept, why in the language",
      v["action"] == "CONTINUE" and v["original_action"] == "CANCEL" and v["confirmed"] is False and "Non confermato" in v["summary"] and "20 s" in v["summary"] and "all fine" in v["summary"], v)
v = ai_verdict.confirm_stop(_stop, _verdict(80))
check("... it sees a problem too: the stop holds, the milder of the two", v["action"] == "PAUSE" and v["confirmed"] is True and ai_verdict.confirm_stop(_stop, _stop)["action"] == "CANCEL", v)
v = ai_verdict.confirm_stop(_stop, None)
check("1.198.9: no second look made: a CANCEL becomes the careful PAUSE", v["action"] == "PAUSE" and v["confirmed"] is None, v)


def ai_sequence(actions):
    calls = []

    def _post(url, headers=None, json=None, timeout=None):
        action = actions[min(len(calls), len(actions) - 1)]
        calls.append(action)
        return ai_look(FAILING[action], "fine" if action == "CONTINUE" else "tangle", "look %d" % len(calls))
    return _post, calls


for actions, final, confirmed in ((["PAUSE", "CONTINUE"], "CONTINUE", False), (["PAUSE", "PAUSE"], "PAUSE", True)):
    post, calls = ai_sequence(actions)
    b_ai, cur = fresh_ai(post)
    b_ai.monitor.detector._ai_picture = lambda suffix, _cur=cur: _cur
    b_ai.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "printing", "filename": "x.gcode"}}
    b_ai.monitor.detector.call_ai_analysis(cur)
    h0 = (b_ai.monitor.read_alert_history() or [{}])[0]
    check("1.102: the AI proposes a stop, the second look says %s: %s (one alarm written, with the second look)" % (actions[1], final),
          len(calls) == 2 and b_ai.monitor.detector.last_analysis["analysis"]["action"] == final and h0.get("confirmed") is confirmed
          and h0.get("action") == final and (h0.get("second_look") or {}).get("action") == actions[1] and len(b_ai.monitor.read_alert_history()) == 1, (calls, h0))
post, calls = ai_sequence(["CONTINUE"])
b_ai, cur = fresh_ai(post)
b_ai.monitor.detector.call_ai_analysis(cur)
check("... CONTINUE at the first look: no second look", calls == ["CONTINUE"])


_quota_posts = []
b_ai, cur = fresh_ai(lambda url, headers=None, json=None, timeout=None: (_quota_posts.append(1), _Quota())[1])
b_ai.monitor.detector.call_ai_analysis(cur)
left_s = max(b_ai.monitor.detector.ai_quota.values() or [0]) - time.time()
b_ai.monitor.detector.last_ai_call = 0
b_ai.monitor.detector.call_ai_analysis(cur)
check("1.102: the service's daily limit is used up (429, try again in 20 min): one alarm says so, then the AI is left alone until then (no call, no alarm)",
      len(_quota_posts) == 1 and 1200 < left_s < 1250 and len(b_ai.monitor.read_alert_history()) == 1 and "used up" in b_ai.monitor.detector.stats.get("status", ""), (len(_quota_posts), left_s, b_ai.monitor.read_alert_history()))


def _no_network(url, headers=None, json=None, timeout=None):
    raise _requests.ConnectionError("network is down")


b_ai, cur = fresh_ai(_no_network)
b_ai.monitor.detector.call_ai_analysis(cur)
b_ai.monitor.detector.last_ai_call = 0
b_ai.monitor.detector.call_ai_analysis(cur)
check("1.198.22: every service rests because the network is down: the status says it cannot answer, not that the limit is used up",
      "cannot answer" in b_ai.monitor.detector.stats.get("status", ""), b_ai.monitor.detector.stats.get("status"))
# ---------------------------------------------------------------------------------------------------------------------
print("== 1.104: backup services for the monitor, a second opinion from another one")
import ai_services as _ais  # noqa: E402
_cfg = {"version": 2, "keys": {"groq": "g" * 30, "gemini": "AIza" + "x" * 30},
        "monitor": {"provider": "groq", "model": ""}, "logs": {"provider": "groq", "model": ""},
        "monitor_backups": [{"provider": "gemini", "model": ""}, {"provider": "mistral", "model": ""}, {"provider": "groq", "model": ""}, {"provider": "nope"}]}
_chain = _ais.resolve_chain(_cfg, "monitor")
check("1.104: the chain: the monitor's service, then its backups that can be used (Mistral has no key, Groq again and an unknown one left out)",
      [t["provider"] for t in _chain] == ["groq", "gemini"] and _chain[1]["model"] == _ais.PROVIDERS["gemini"]["monitor"], [t["provider"] for t in _chain])
check("... the logs have no backups", [t["provider"] for t in _ais.resolve_chain(_cfg, "logs")] == ["groq"])
_sum = _ais.summary(_cfg)
check("1.104: summary: the backups with whether they can be used, the second opinion on by default, the max",
      [(b["provider"], b["usable"]) for b in _sum["monitor_backups"]] == [("gemini", True), ("mistral", False), ("groq", True)] and _sum["second_opinion"] is True and _sum["max_backups"] == 3, _sum["monitor_backups"])
_new, _err = _ais.apply(_cfg, {"monitor_backups": [{"provider": "gemini", "model": "gemini-x"}], "second_opinion": False})
check("1.104: apply: the backups replaced, the second opinion switched off", _err is None and _new["monitor_backups"] == [{"provider": "gemini", "model": "gemini-x"}] and _new["second_opinion"] is False, (_new, _err))
check("... four backups, an unknown service, a bad model: refused",
      _ais.apply(_cfg, {"monitor_backups": [{"provider": "groq"}] * 4})[1] == "bad_backups" and _ais.apply(_cfg, {"monitor_backups": [{"provider": "zz"}]})[1] == "unknown"
      and _ais.apply(_cfg, {"monitor_backups": [{"provider": "groq", "model": "a b"}]})[1] == "bad_model")


post, calls = _chain_post({"groq": ["429"], "gemini": ["CONTINUE"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.104: Groq's daily limit used up: Gemini answers the same alarm (written as a backup)",
      calls == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini" and h0.get("backup") is True, (calls, h0))
b_ai.monitor.detector.last_ai_call = 0
b_ai.monitor.detector.call_ai_analysis(cur)
check("... the next alarm goes straight to Gemini (Groq left alone until its time)", calls == ["groq", "gemini", "gemini"], calls)
post, calls = _chain_post({"groq": ["down"], "gemini": ["500"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.104: neither answers (one down, one in error): one alarm, with what each said", calls == ["groq", "gemini"] and h0.get("outcome", "").startswith("AI error") and len(h0.get("tried") or []) == 2, h0)
post, calls = _chain_post({"groq": ["CANCEL", "CANCEL"], "gemini": ["CANCEL"]})
b_ai, cur = _two_services(post)
b_ai.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "paused", "filename": "x.gcode"}}
b_ai.monitor.detector.last_analysis = None
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.198.9: the person paused during the second look: no second question, no verdict, written as such",
      calls == ["groq"] and b_ai.monitor.detector.last_analysis is None and h0.get("outcome") == "print paused before the second look", (calls, h0))
post, calls = _chain_post({"groq": ["CANCEL", "html"], "gemini": ["html"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
check("1.198.9: a CANCEL whose second look gets only web pages is a PAUSE, and the minimum confidence travels with the verdict",
      b_ai.monitor.detector.last_analysis["analysis"]["action"] == "PAUSE" and b_ai.monitor.detector.last_analysis["min_confidence"] == 70
      and b_ai.app.test_client().get("/api/print/last_analysis").get_json()["min_confidence"] == 70, b_ai.monitor.detector.last_analysis)
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.104: Groq proposes a pause, the second look is Gemini's (second opinion): it sees nothing, CONTINUE",
      calls == ["groq", "gemini"] and h0.get("action") == "CONTINUE" and (h0.get("second_look") or {}).get("service") == "Google Gemini", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur = _two_services(post, second_opinion=False)
b_ai.monitor.detector.call_ai_analysis(cur)
check("... second opinion off: the second look is Groq's again", calls == ["groq", "groq"] and b_ai.monitor.read_alert_history()[0].get("action") == "PAUSE", calls)
post, calls = _chain_post({"groq": ["PAUSE", "PAUSE"], "gemini": ["junk"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.124: the second opinion's answer cannot be read: the next service is asked (Groq again), its look counts",
      calls == ["groq", "gemini", "groq"] and h0.get("action") == "PAUSE" and h0.get("confirmed") is True and (h0.get("second_look") or {}).get("service") == "Groq", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector._local_on_file = lambda path: 92.0
b_ai.monitor.detector.local_enabled, b_ai.monitor.detector.local_sure = True, 80
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.124: the second opinion sees nothing but the local model is sure (92%) on the same new picture: the stop holds",
      calls == ["groq", "gemini"] and h0.get("action") == "PAUSE" and h0.get("confirmed") is True and (h0.get("second_look") or {}).get("local_decided") is True
      and (h0.get("second_look") or {}).get("local_score") == 92.0, h0)
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector._local_on_file = lambda path: 50.0
b_ai.monitor.detector.call_ai_analysis(cur)
check("... the local model only in doubt (50%): the second opinion decides, CONTINUE", b_ai.monitor.read_alert_history()[0].get("action") == "CONTINUE")
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["PAUSE"]})
b_ai, cur = _two_services(post)
b_ai.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "cancelled", "filename": "x.gcode"}}
b_ai.monitor.detector.last_analysis = None
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.124: the print ended while waiting for the second look: no second question, no alarm, written as such",
      calls == ["groq"] and b_ai.monitor.detector.last_analysis is None and h0.get("outcome") == "print ended before the second look", (calls, h0))

# 1.149.0: the online AI chain
post, calls = _chain_post({"groq": ["html"], "gemini": ["CONTINUE"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = (b_ai.monitor.read_alert_history() or [{}])[0]
check("1.149.0: a 200 answer that is not JSON no longer ends the analysis: the backup answers and it is recorded",
      calls == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE", "html"], "gemini": ["html"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = (b_ai.monitor.read_alert_history() or [{}])[0]
check("1.149.0: a first PAUSE whose second look only gets web pages is kept (not confirmed), not thrown away",
      h0.get("action") == "PAUSE" and h0.get("confirmed") is None and (b_ai.monitor.detector.last_analysis or {}).get("analysis", {}).get("action") == "PAUSE", (calls, h0))
post, calls = _chain_post({"groq": ["junk"], "gemini": ["PAUSE"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
h0 = (b_ai.monitor.read_alert_history() or [{}])[0]
check("1.149.0: an answer that cannot be read does not end the chain: the backup is asked and its verdict counts",
      calls[:2] == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini" and h0.get("backup") is True, (calls, h0))
post, calls = _chain_post({"groq": ["junk"], "gemini": ["junk"]})
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
check("... every service unreadable: one «not readable» entry and no verdict",
      calls == ["groq", "gemini"] and [x.get("outcome") for x in b_ai.monitor.read_alert_history()] == ["AI answer not readable"] and b_ai.monitor.detector.last_analysis is None, (calls, b_ai.monitor.read_alert_history()))
post, calls = _chain_post({"groq": ["CONTINUE"], "gemini": ["CONTINUE"]})
_gate, _inside = threading.Event(), threading.Event()


def _slow_post(url, **kw):
    _inside.set()
    _gate.wait(3)
    return post(url, **kw)


b_ai, cur = _two_services(_slow_post)
_first = threading.Thread(target=b_ai.monitor.detector.call_ai_analysis, args=(cur,), daemon=True)
_first.start()
_inside.wait(3)
b_ai.monitor.detector.last_ai_call = 0   # the cooldown has run out while the first analysis is still on its way
_t0 = time.time()
b_ai.monitor.detector.call_ai_analysis(cur)
_second_took = time.time() - _t0
_gate.set()
_first.join(5)
check("1.149.0: a second analysis does not start while one is running (one question, one alert)",
      calls == ["groq"] and _second_took < 1 and len(b_ai.monitor.read_alert_history()) == 1, (calls, _second_took, b_ai.monitor.read_alert_history()))
b_ai, cur = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur)
check("... and the next one is asked normally once it ended", len(b_ai.monitor.read_alert_history()) == 1 and b_ai.monitor.detector._ai_busy.acquire(blocking=False))
b_ai.monitor.detector._ai_busy.release()
_providers = ["groq", "gemini", "openai", "anthropic", "mistral", "openrouter", "meta", "together", "fireworks"]
_real_apply = b_ai.ai_services.apply
def _slow_apply(cfg, body):
    time.sleep(0.05)   # every client has read the file before any of them writes: the race, made certain
    return _real_apply(cfg, body)
b_ai.ai_services.apply = _slow_apply
_barrier = threading.Barrier(len(_providers))
def _save_key(provider):
    _barrier.wait()
    b_ai.app.test_client().post("/api/ai/config", json={"key": {"provider": provider, "api_key": provider + "-key-" + "x" * 20}})
_savers = [threading.Thread(target=_save_key, args=(pid,)) for pid in _providers]
for _t in _savers:
    _t.start()
for _t in _savers:
    _t.join(20)
b_ai.ai_services.apply = _real_apply
_kept = sorted(json.load(open(b_ai.AI_CONFIG_PATH))["keys"])
check("1.149.0: nine clients saving nine keys at the same moment: all nine are on disk", _kept == sorted(_providers), _kept)

b_ai, cur = fresh_ai(lambda url, **kw: ai_look(80))
for i in range(45):
    b_ai.monitor.record_alert({"outcome": "test %d" % i}, cur)
    time.sleep(0.002) if i % 7 == 0 else None
lines = open(os.path.join(b_ai.monitor.ALERT_HISTORY_DIR, "history.jsonl")).read().splitlines()
jpgs = [n for n in os.listdir(b_ai.monitor.ALERT_HISTORY_DIR) if n.endswith(".jpg")]
check("the history keeps the last 40 events and deletes the others' pictures", len(lines) == 40 and len(jpgs) <= 40, (len(lines), len(jpgs)))
bad_dir = tmp()
b_ai.monitor.ALERT_HISTORY_DIR = os.path.join(bad_dir, "file")
open(b_ai.monitor.ALERT_HISTORY_DIR, "w").write("x")
try:
    b_ai.monitor.record_alert({"outcome": "x"}, cur)
    _alert_error = None
except Exception as e:
    _alert_error = e
check("history folder not writable: no exception (the monitor does not stop)", _alert_error is None, _alert_error)

check("new settings: default values (filter on, 3 checks, 60 s, 30%, the confidence left to KlippEye; the Raspberry watches, a look a minute when the online AI does)",
      (lambda v: v["persistent_filter"] is True and v["persist_checks"] == 3 and v["reference_seconds"] == 60 and v["global_change"] == 30 and v["ai_min_confidence"] == 0 and v["ai_watch"] is False and v["ai_every"] == 60)(mm.backend_config.snapshot()))
r = mm.app.test_client().post("/api/backend/config", json={"values": {"persist_checks": 5, "reference_seconds": 90, "ai_min_confidence": 55, "persistent_filter": False}})
check("... they change from the menu and reach the detector", r.status_code == 200 and mm.monitor.detector.persist_checks == 5 and mm.monitor.detector.recent_masks.maxlen == 10 and mm.monitor.detector.reference_seconds == 90
      and mm.monitor.detector.ai_min_confidence == 55 and mm.monitor.detector.persistent_filter is False, r.get_json())
r = mm.app.test_client().post("/api/backend/config", json={"values": {"persist_checks": 1, "reference_seconds": 5, "global_change": 500, "ai_min_confidence": 101}})
check("... values out of range: 400 with one error per entry", r.status_code == 400 and set(r.get_json()["errors"]) == {"persist_checks", "reference_seconds", "global_change", "ai_min_confidence"}, r.get_json())


print("== 1.198.10: between prints")
import labelled_prints as _lp  # noqa: E402
import recorder as _recm  # noqa: E402
import ai_precision as _aip  # noqa: E402
_d = b_ai.monitor.detector
_d.in_print, _d.trigger_count, _d.cooldown_until = False, 2, time.time() + 3600
_d.local_state.update(sure_run=2, doubt_run=1, next=5.0)
_d._follow_print("printing")
check("1.198.10: a new print starts without the last one's runs of sure looks and motion count",
      not any(k in _d.local_state for k in ("sure_run", "doubt_run", "next")) and _d.trigger_count == 0, _d.local_state)
check("1.198.22: ... and without the rest after the last print's alarm (an hour long), so a queued print is watched", _d.cooldown_until == 0)
_rec = _recm.Recorder(os.path.join(tmp(), "recordings"))
_rec.configure(True, 100)
_saved = (b_ai.monitor.recorder, b_ai.monitor.reviews)
b_ai.monitor.recorder = _rec
_d.in_print, _d.last_analysis, _d.purge, _d.print_real_at, _d.print_seen = False, None, None, None, None
_d._follow_state({"state": "printing", "filename": "a.gcode", "total_duration": 300})
_first = _rec.session and _rec.session["id"]
_d.last_analysis, _d.purge, _d.print_real_at = {"analysis": {}}, {"marks": 1}, 12345.0
_d._follow_state({"state": "printing", "filename": "b.gcode", "total_duration": 4})   # the queue started it inside the rest
check("1.198.10: a new file inside the rest: the verdict, the purge and the warm-up are cleared and a new recording starts",
      _d.last_analysis is None and _d.purge is None and _d.print_real_at is None and _rec.session and _rec.session["id"] != _first, (_first, _rec.session))
_first = _rec.session["id"]
time.sleep(1.1)   # a recording's name has the second in it
_d._follow_state({"state": "printing", "filename": "b.gcode", "total_duration": 2})   # the same file again: total_duration went down
check("... the same file, total_duration down while still printing: also a new print", _rec.session["id"] != _first)
_rec.session["frames"] = 5
_rec.note_trigger(100.0)
_rec.session["frames"] = 9
_rec.note_ask(200.0)
_event = {"id": "20261218-100000"}
_rec.attach_alert(_event)
check("1.198.10: a question with no motion trigger links its alert to its own frame; live_triggers stays motion only",
      _event.get("frame") == 9 and len(_rec.session["live_triggers"]) == 1, (_event, _rec.session["live_triggers"]))
b_ai.monitor.recorder, b_ai.monitor.reviews = _saved
_d.ai_online, _d.ask_waiting, _d.ask_local = True, None, None
_d.local_state.update(at=7000.0, score=90.0, why="local_sure")
_hide = {"on": True}
_d._hides_part = lambda: _hide["on"]
_d._put_off_when_hidden(True, 7000.0)
_hide["on"] = False
_d.local_state["at"] = 7003.0   # the model did not look again this round
_go = _d._put_off_when_hidden(False, 7006.0)
check("1.198.10: a question put off 6 s keeps the local model's score for the prompt",
      _go is True and not _d._local_dict(7006.0) and (_d.ask_local or {}).get("score") == 90.0, _d.ask_local)
del _d._hides_part
_d.ask_waiting = _d.ask_local = None
_calls = []
_orig_lines = _lp._json_lines
_lp._json_lines = lambda path: (_calls.append(path), _orig_lines(path))[1]
_dd = tmp()
for _name, _label in (("20261201-000000", None), ("20261202-000000", {"outcome": "ok"})):
    os.makedirs(os.path.join(_dd, "recordings", _name))
    json.dump({"id": _name, "label": _label}, open(os.path.join(_dd, "recordings", _name, "session.json"), "w"))
    open(os.path.join(_dd, "recordings", _name, "frames.jsonl"), "w").write("")
_lp.prints_of(_dd)
_lp._json_lines = _orig_lines
check("1.198.10: prints_of reads the frames of a judged recording only", len(_calls) == 1 and "20261202" in _calls[0], _calls)
_rows = [{"id": "1", "action": "PAUSE", "label": "right"}, {"id": "2", "action": "PAUSE", "label": "right", "trigger": "local_alone"}]
check("1.198.10: the precision table leaves out the local model's own verdicts", _aip.precision(_rows, 70)["judged"] == 1)
_cal = b_ai.camera_cal
_old = (_cal.saved, _cal.watch, _cal.last_watch)
_cal.saved, _cal.last_watch = {"shift_fix": None}, 0
_cal.watch = {"state": "ok"}
_cal.check_moved = lambda: None
_same = _cal.maybe_check()
_cal.last_watch = 0
_cal.check_moved = lambda: setattr(_cal, "watch", {"state": "moved"})
_changed = _cal.maybe_check()
_cal.saved, _cal.watch, _cal.last_watch = _old
del _cal.check_moved
check("1.198.10: the camera check says «changed» only when the state or the correction changed", _same is False and _changed is True, (_same, _changed))


# ---------------------------------------------------------------------------------------------------------------------
print("== 1.207.0: the online AI watches the print: told at the first look, looked at twice before anything can stop")


def watching(answers):
    """A print watched by the AI, which answers in turn (the last answer for ever): how likely the failure is, or "500" /
    "junk"; a function is called first and gives the answer. -> (backend, detector, a look, [what the dashboard knew at each question])"""
    asked = []

    def _post(url, headers=None, json=None, timeout=None):
        known = b.monitor.detector.last_analysis
        answer = answers[min(len(asked), len(answers) - 1)]
        asked.append(known and (known["look"], known["analysis"]["action"]))
        answer = answer() if callable(answer) else answer
        if isinstance(answer, str):
            return _chain_post({"groq": [answer]})[0](url)
        return ai_look(answer, "fine" if answer < 50 else "tangle", "look %d" % len(asked))
    b, c = fresh_ai(_post)
    b.monitor.WATCH_CONFIRM_DELAY_S = 0
    b.monitor.set_backend_config({"ai_watch": True})
    b.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "printing", "filename": "x.gcode"}}
    det = b.monitor.detector
    det._ai_picture = lambda suffix: c
    det.print_real_at, det.print_seen = 1000.0, ("x.gcode", 60)

    def look(times=1):
        for _ in range(times):
            det.call_ai_analysis(c, watch=True)
        return det.last_analysis
    return b, det, look, asked


b, det, look, asked = watching([95, 95, 95, 5, 5, 5, 5, 95, 5, 5, 5, 5, 5, 95])
la = look()
h = b.monitor.read_alert_history()
check("1.207.0: a problem is told at the first look (look 1), before the second one is asked", asked == [None, (1, "CANCEL")], asked)
check("... the second look agrees: look 2, confirmed: the notifier may act", la["look"] == 2 and la["analysis"]["action"] == "CANCEL" and la["analysis"]["confirmed"] is True
      and b.app.test_client().get("/api/print/last_analysis").get_json()["look"] == 2, la)
check("... one alarm in the history, with both looks", len(h) == 1 and h[0]["action"] == "CANCEL" and h[0]["trigger"] == "watch" and h[0]["filename"] == "x.gcode"
      and h[0]["confirmed"] is True and h[0]["second_look"]["failing"] == 95 and h[0]["id"] == la["alert_id"], h)
look(6)   # bad again, four fine ones, bad: the same alarm
check("... still bad a minute later, or after four fine looks: the same alarm, no second look", len(asked) == 8 and det.last_analysis is la and len(b.monitor.read_alert_history()) == 1, asked)
look(5)
check("... five fine looks in a row close it", det.last_analysis is None and det.alarm is None and det.stats["look"]["failing"] == 5, det.stats.get("look"))
time.sleep(1.1)   # an alarm's name is its second
look()
check("... and the next bad one is a new alarm", len(b.monitor.read_alert_history()) == 2 and det.last_analysis["alert_id"] != la["alert_id"])

b, det, look, asked = watching([80, 5, 80, 80])
la = look()
h = b.monitor.read_alert_history()
check("1.207.0: the second look sees nothing: the print goes on, the history keeps what was told", la["look"] == 2 and la["analysis"]["action"] == "CONTINUE" and la["analysis"]["confirmed"] is False
      and h[0]["action"] == "PAUSE" and h[0]["confirmed"] is False, (la, h))
la = look()
h = b.monitor.read_alert_history()
check("... bad again a minute later: looked at twice again, and confirmed in the same alarm", len(asked) == 4 and la["analysis"]["action"] == "PAUSE" and la["analysis"]["confirmed"] is True and len(h) == 1 and h[0]["confirmed"] is True, (asked, h))

b, det, look, asked = watching([95, "500"])
la = look()
check("1.207.0: the second look could not be made: still look 1, nothing may stop the print", len(asked) == 2 and la["look"] == 1 and "confirmed" not in b.monitor.read_alert_history()[0], (asked, la))
b, det, look, asked = watching([95])
b.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "paused", "filename": "x.gcode"}}
check("... nor when the person paused meanwhile", look()["look"] == 1 and len(asked) == 1, asked)

b, det, look, asked = watching([80, lambda: b.app.test_client().post("/api/print/last_analysis/answer", json={"answer": "false"}) and 95])
look(3)
check("1.207.0: «false alarm» settles it, also when it comes during the second look: the bad looks after it are silent",
      det.last_analysis["look"] == 1 and len(asked) == 4 and len(b.monitor.read_alert_history()) == 1 and b.monitor.read_alert_history()[0]["label"] == "false", (asked, det.last_analysis))
b, det, look, asked = watching([80, lambda: b.app.test_client().post("/api/print/alerts/%s/label" % det.alarm["alert_id"], json={"label": "false"}) and 95])
look(2)
check("... also when it is said in the history of the alarms", det.last_analysis["look"] == 1 and det.last_analysis.get("answer") == "false" and len(asked) == 3, (asked, det.last_analysis))

for _answer in ("500", "junk"):
    b, det, look, asked = watching([_answer])
    look()
    check("1.207.0: an answer that is an error or cannot be read (%s) is no look: said in the status, no alarm" % _answer,
          det.last_analysis is None and b.monitor.read_alert_history() == [] and det.stats["look"].get("error") and "failing" not in det.stats["look"], det.stats.get("look"))
b, det, look, asked = watching([lambda: setattr(det, "print_real_at", 2000.0) or 95])
check("1.207.0: the print ended while the AI looked: nothing is told", look() is None and b.monitor.read_alert_history() == [] and len(asked) == 1)

b, det, look, asked = watching([69, 70, 70])
look(2)
check("1.207.0: the minimum confidence left to KlippEye: 70% for a service that chats, and the looks are counted",
      det.last_analysis["min_confidence"] == 70 and det.last_analysis["analysis"]["failing"] == 70 and det.stats["look"]["count"] == 2 and det.stats["look"]["minimum"] == 70, det.stats["look"])
_kinds = [{"provider": "gemini", "model": "gemini-decision-2"}, {"provider": "gemini", "model": "gemini-3.8-flash"}]
_auto = [det.minimum_confidence(t) for t in _kinds]
b.monitor.set_backend_config({"ai_min_confidence": 60})
check("... 90% for Gemini Decision; the person's own number holds for all", _auto == [90, 70] and [det.minimum_confidence(t) for t in _kinds] == [60, 60], _auto)
det.ai_quota = {"groq/qwen/qwen3.8-27b": time.time() + 3600}
check("1.207.0: when the online AI can be asked again, for the dashboard; with no key, no time", len(det._online_back()) == 5
      and b.app.test_client().post("/api/ai/config", json={"key": {"provider": "groq", "delete": True}}).status_code == 200 and det._online_back() == "", det._online_back())

_sent = []
det._send_to_ai = lambda frame, local=None, watch=False: _sent.append(watch)
det.next_look, _hide = 5000.0, {"on": False}
det._hides_part = lambda: _hide["on"]
_picture = fakes.frame()
det._watch(_picture, 5001.0, True)
det._watch(_picture, 5004.0, False)
check("1.207.0: a look, then the next a minute later", _sent == [True] and det.next_look == 5061.0, (_sent, det.next_look))
_hide["on"] = True
det._watch(_picture, 5061.0, True)
det._watch(_picture, 5090.0, True)
_waited = len(_sent)
det._watch(_picture, 5091.0, True)
check("... it waits for the toolhead to leave the part, half a minute at most", _waited == 1 and len(_sent) == 2, (_waited, _sent))

# the whole loop on the fake printer: seven rounds with the AI, three without
fake.state.update({"print_state": "printing", "progress": 0.5, "file_position": 5000, "file_size": 10000, "total_duration": 500.0, "frames": [fakes.jpeg(fakes.frame())]})
fake.snapshots, _questions = 0, []
b, cur = fresh_ai(lambda url, **kw: (_questions.append(url), ai_look(5, "fine"))[1])
b.monitor.set_backend_config({"ai_watch": True, "local_enabled": False, "record": False, "print_review": False})
det = b.monitor.detector
_rounds = []


def _round(generation, seconds):
    det._ai_busy.acquire()   # the question of this round, if any, is over
    det._ai_busy.release()
    time.sleep(0.05)
    _rounds.append((det.stats.get("watch"), det.stats["status"], fake.snapshots, det.stats["frames_checked"]))
    if len(_rounds) == 7:
        det.ai_quota = {"groq/qwen/qwen3.8-27b": time.time() + 600}
    det.running = len(_rounds) < 10


det._nap, det.running, det.enabled = _round, True, True
det.loop()
check("1.207.0: the loop with the AI watching: one photo and one question in seven rounds, no motion detection", len(_questions) == 1 and [r[0] for r in _rounds[:7]] == ["online"] * 7
      and _rounds[6][2:] == (1, 0) and _rounds[6][1] == "the online AI watches", (_questions, _rounds))
check("... its limit is used up: the Raspberry watches meanwhile, a photo each round", [r[0] for r in _rounds[7:]] == ["reserve"] * 3 and _rounds[9][2] == 4, _rounds)
det.running = False

# 1.207.2: how high the print has got: the head parked at 50 mm while it heats, then a layer at 12 mm, a hop at every other check and the head parked again
_heights, _reached = [(50.0, 1e-14)] * 25 + [(12.0, 2.0), (12.6, 4.0)] * 10 + [(40.0, 90.0)] * 15, []


def _climb(generation, seconds):
    _reached.append(ai_verdict.height_reached(det.heights))
    if len(_reached) < len(_heights):
        fake.state["z"], fake.state["print_duration"] = _heights[len(_reached)]
    det.running = len(_reached) < len(_heights)


det._nap, det.running, det.enabled = _climb, True, True
fake.state["z"], fake.state["print_duration"] = _heights[0]
det._follow_print("standby")
det.loop()
det.running = False
check("1.207.2: the height the print has reached: not known while nothing is extruded nor for the first 20 checks, then the lowest of the last 20",
      _reached == [None] * 44 + [12.0] * 16, _reached)
det._follow_print("standby")
det._follow_print("printing")
check("... the next print starts from nothing", ai_verdict.height_reached(det.heights) is None, det.heights)
del _questions[:]
b, cur = fresh_ai(lambda url, **kw: (_questions.append(kw["json"]), ai_look(5, "fine"))[1])
b.monitor.detector.heights = [12.4] * 20
b.monitor.detector.call_ai_analysis(cur)
check("... and the online AI is told", "already reached 12 mm" in _questions[0]["messages"][0]["content"][0]["text"], _questions)
_empty = []
for _high in ([12.4] * 20, []):   # Gemini Decision looks at an empty bed: 2% failing, 90% «detached»
    b, cur = fresh_ai(lambda url, **kw: ai_look(2, "detached", url=url))
    with open(b.AI_CONFIG_PATH, "w") as handle:
        json.dump({"keys": {"gemini": "AIza" + "g" * 35}}, handle)
    b.monitor.detector.heights = _high
    b.monitor.detector.call_ai_analysis(cur)
    _empty.append([b.monitor.detector.last_analysis["analysis"].get(k) for k in ("action", "failing", "kind")])
check("1.207.3: an empty bed for Gemini Decision: a problem from 5 mm up, normal before", _empty == [["CANCEL", 90, "detached"], ["CONTINUE", 2, "detached"]], _empty)
fake.state.update({"print_state": "standby", "z": 5.0})
del fake.state["print_duration"]


# ---------------------------------------------------------------------------------------------------------------------

finish()
