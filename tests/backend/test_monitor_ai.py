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

print("== AI: request with the earlier picture, neutral text, minimum confidence, alert history")
prompt1 = mm.monitor.build_ai_prompt(3.1, "printing", "x.gcode", 12.0, 210.0, None)
prompt2 = mm.monitor.build_ai_prompt(3.1, "printing", "x.gcode", 12.0, 210.0, 55, "it")
check("the text (in English) does not say 'spaghetti suspected' nor 'VzBot' and says what is NOT a problem", "suspect" not in prompt1 and "VzBot" not in prompt1 and "NOT PROBLEMS" in prompt1 and "print head" in prompt1 and "when in doubt" in prompt1, prompt1[:300])
check("with the earlier picture the text explains 'before'/'now' (about 55 s), without it says 'ONE picture'", "TWO pictures" in prompt2 and "55 seconds" in prompt2 and "ONE picture" in prompt1)
check("the answer format: keys and verdict words in English (+ 'observation')", all(k in prompt1 for k in ('"spaghetti"', '"empty_bed"', '"layer_shift"', '"warping"', '"action"', '"summary"', '"observation"', "CONTINUE|PAUSE|CANCEL")))
check("the free texts in the chosen language: English by default, Italian if asked", 'in English;' in prompt1 and 'in Italian;' in prompt2)
check("normalize_action: any case", [mm.monitor.normalize_action(v) for v in ("PAUSE", "pause", "CANCEL", "continue", "", None)] == ["PAUSE", "PAUSE", "CANCEL", "CONTINUE", "", ""])

seen_calls = []


def ai_reply(defect_confidence=40, action="PAUSE", fail_two=False):
    def _post(url, headers=None, json=None, timeout=None):
        images = [c for c in json["messages"][1]["content"] if c.get("type") == "image_url"]
        seen_calls.append(len(images))

        class R:
            ok = True
            status_code = 200
            text = "rifiutato"

            def json(self_inner):
                return {"choices": [{"message": {"content": __import__("json").dumps({"observation": "the head", "spaghetti": {"detected": True, "confidence": defect_confidence},
                                                                                        "empty_bed": {"detected": False, "confidence": 0}, "action": action, "summary": "forse un problema"})}}]}
        r = R()
        if fail_two and len(images) == 2:
            r.ok, r.status_code = False, 400
        return r
    return _post


del seen_calls[:]
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=40))
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("with the earlier picture: the AI receives TWO pictures", seen_calls == [2], seen_calls)
check("... defect with confidence 40% under the 70% threshold: PAUSE becomes CONTINUE and the original (PAUSE) stays written",
      b_ai.monitor.detector.last_analysis["analysis"]["action"] == "CONTINUE" and b_ai.monitor.detector.last_analysis["analysis"]["original_action"] == "PAUSE" and "threshold 70%" in b_ai.monitor.detector.last_analysis["analysis"]["summary"], b_ai.monitor.detector.last_analysis)
check("... and /api/print/last_analysis shows it like that (and says 'forse un problema' in the summary)", "forse un problema" in b_ai.app.test_client().get("/api/print/last_analysis").get_json()["analysis"]["summary"])
hist = b_ai.monitor.read_alert_history()
check("history: one event with outcome downgraded, verdict, observation and the two pictures copied",
      len(hist) == 1 and "downgraded" in hist[0]["outcome"] and hist[0]["action"] == "CONTINUE" and hist[0]["original_action"] == "PAUSE" and hist[0]["observation"] == "the head"
      and os.path.isfile(os.path.join(b_ai.monitor.ALERT_HISTORY_DIR, hist[0]["image"])) and os.path.isfile(os.path.join(b_ai.monitor.ALERT_HISTORY_DIR, hist[0]["reference"])), hist)
cl_ai = b_ai.app.test_client()
j = cl_ai.get("/api/print/alerts/history").get_json()
check("/api/print/alerts/history lists the alarms (newest first)", j["ok"] and len(j["alerts"]) == 1 and j["alerts"][0]["id"] == hist[0]["id"])
r = cl_ai.get("/api/print/alerts/image/" + hist[0]["image"])
check("/api/print/alerts/image/<name> sends the picture (jpeg)", r.status_code == 200 and r.mimetype == "image/jpeg" and r.data[:2] == b"\xff\xd8")
r.close()
check("... e rifiuta nomi strani (niente percorsi): 404", all(cl_ai.get("/api/print/alerts/image/" + n).status_code == 404 for n in ("..%2F..%2Fai.json", "ai.json", "20260101-000000-now.png", "x-now.jpg")))

b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=85))
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("defect with confidence 85% over the threshold: stays PAUSE", b_ai.monitor.detector.last_analysis["analysis"]["action"] == "PAUSE" and "original_action" not in b_ai.monitor.detector.last_analysis["analysis"])
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=40))
b_ai.monitor.set_backend_config({"ai_min_confidence": 30})
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("ai_min_confidence=30 (the lowest): a defect at 40% stays PAUSE", b_ai.monitor.detector.last_analysis["analysis"]["action"] == "PAUSE")
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=40, action="PAUSE"))
b_ai._SHARED_LANGUAGE.update(value="it", at=time.time())
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("1.6: answer in English (PAUSE, observation) and notification language Italian: the downgrade reason is in Italian",
      b_ai.monitor.detector.last_analysis["analysis"]["action"] == "CONTINUE" and b_ai.monitor.detector.last_analysis["analysis"]["original_action"] == "PAUSE"
      and "soglia 70%" in b_ai.monitor.detector.last_analysis["analysis"]["summary"] and b_ai.monitor.read_alert_history()[0]["observation"] == "the head", b_ai.monitor.detector.last_analysis)
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=40))
b_ai.monitor.set_backend_config({"ai_send_reference": False})
del seen_calls[:]
b_ai.monitor.detector.call_ai_analysis(cur, None, None)
check("without the earlier picture (or with the option off): a single picture", seen_calls == [1], seen_calls)
b_ai, cur, prev = fresh_ai(ai_reply(defect_confidence=85, fail_two=True))
del seen_calls[:]
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("the service refuses two pictures (400): it retries with one by itself and the analysis arrives anyway", seen_calls == [2, 1] and b_ai.monitor.detector.last_analysis["analysis"]["action"] == "PAUSE" and b_ai.monitor.detector.last_analysis["with_reference"] is False, (seen_calls, b_ai.monitor.detector.last_analysis))
check("... and the history marks it ('senza foto di prima', without copying that one)", b_ai.monitor.read_alert_history()[0]["with_reference"] is False and "reference" not in b_ai.monitor.read_alert_history()[0])

b_ai, cur, prev = fresh_ai(ai_reply())
b_ai.monitor.detector.last_ai_call = time.time() - 30
b_ai.monitor.detector.cooldown_until = time.time() + 5
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("1.19: the AI is resting: no 'skipped' entry, the monitor waits until the AI can look and checks again",
      b_ai.monitor.read_alert_history() == [] and abs(b_ai.monitor.detector.cooldown_until - (b_ai.monitor.detector.last_ai_call + b_ai.monitor.detector.ai_cooldown)) < 1, (b_ai.monitor.read_alert_history()[:1], b_ai.monitor.detector.cooldown_until - time.time()))

# ---------------------------------------------------------------------------------------------------------------------
print("== 1.102: the monitor's start with M73, «empty bed» on a flat print, the second look of a stop, the service's limit")
import ai_verdict  # noqa: E402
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
_empty = {"empty_bed": {"detected": True, "confidence": 95}, "spaghetti": {"detected": False, "confidence": 0}, "action": "CANCEL", "summary": "bed empty"}
v, changed = b_ai.monitor.distrust_empty_bed(_empty, 70, "it", z=0.2)
check("1.102: «empty bed» on a print 0.2 mm high: not trusted, CANCEL becomes CONTINUE (the original kept), the reason in the language",
      changed and v["action"] == "CONTINUE" and v["original_action"] == "CANCEL" and v["empty_bed"]["detected"] is False and "2 mm" in v["summary"] and "piatto vuoto" in v["summary"], v)
check("... 5 mm high, or the height unknown: as the AI said",
      b_ai.monitor.distrust_empty_bed(_empty, 70, z=5.0)[0]["action"] == "CANCEL" and b_ai.monitor.distrust_empty_bed(_empty, 70, z=None)[0]["action"] == "CANCEL")
_both = dict(_empty, spaghetti={"detected": True, "confidence": 90})
check("... spaghetti seen too on the flat print: the stop stays", b_ai.monitor.distrust_empty_bed(_both, 70, z=0.2)[0]["action"] == "CANCEL")
print("== 1.121: «empty bed» needs the earlier picture, a part big enough and a sure AI")
de = b_ai.monitor.distrust_empty_bed
v, changed = de(_empty, 70, "it", z=8.0, with_reference=False, side=60)
check("1.121: one picture only: «empty bed» not trusted, the stop becomes CONTINUE, the reason in the language",
      changed and v["action"] == "CONTINUE" and v["empty_bed"]["detected"] is False and "una foto" in v["summary"], v)
v, changed = de(_empty, 70, "en", z=8.0, with_reference=True, side=12)
check("... a part 12 mm across: too small to say it is gone", changed and v["action"] == "CONTINUE" and "20 mm" in v["summary"], v)
v, changed = de(dict(_empty, empty_bed={"detected": True, "confidence": 80}), 70, "en", z=8.0, with_reference=True, side=60)
check("... 80% sure (the other defects need 70%): «empty bed» needs 85%", changed and v["action"] == "CONTINUE" and "85%" in v["summary"], v)
v, changed = de(_empty, 70, "en", z=8.0, with_reference=True, side=60)
check("... two pictures, a big part 8 mm high, 95% sure: the stop stays", not changed and v["action"] == "CANCEL", v)
v, changed = de(_empty, 70, "en", z=8.0, with_reference=True, side=None)
check("... the objects unknown: only the other rules count", not changed and v["action"] == "CANCEL")
check("... spaghetti seen too: the stop stays, «empty bed» is still marked not trusted",
      de(_both, 70, "en", z=8.0, with_reference=False)[0]["action"] == "CANCEL" and de(_both, 70, "en", with_reference=False)[0]["empty_bed"]["distrusted"] is True)
_square = [{"name": "cube", "polygon": [[100, 100], [130, 100], [130, 125], [100, 125]]}, {"name": "pin", "polygon": [[10, 10], [14, 10], [14, 14]]}]
check("1.121: the longest side of the biggest object", b_ai.monitor.largest_side(_square) == 30 and b_ai.monitor.largest_side([]) is None and b_ai.monitor.largest_side(None) is None)
_hint = b_ai.monitor.part_hint(_square, 3.2, [(0.2, 0.8), (0.5, 0.5)])
check("... the line for the AI: how many, how big, how tall, where in the picture, and a warning when low",
      "2 object(s)" in _hint and "30 mm" in _hint and "3.2 mm" in _hint and "bottom left" in _hint and "the middle" in _hint and "few pixels" in _hint, _hint)
check("... nothing known: no line", b_ai.monitor.part_hint(None, None) == "")
_prompt = b_ai.monitor.build_ai_prompt(10, "printing", "a.gcode", 50, 210, 60, "en", None, _hint)
check("... the line is in the question, and «empty bed» asks for the part to be seen gone on the earlier picture",
      _hint in _prompt and "clearly visible in the BEFORE picture" in _prompt and "never report an empty bed" in _prompt)
v, changed = de(_empty, 70, "en", z=8.0, with_reference=True, side=60, hidden=True)
check("1.123: the print head in front of the part: «empty bed» not trusted", changed and v["action"] == "CONTINUE" and "print head" in v["summary"], v)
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
_stop = {"spaghetti": {"detected": True, "confidence": 90}, "action": "CANCEL", "summary": "nest"}
v = b_ai.monitor.confirm_stop(_stop, {"action": "CONTINUE", "summary": "all fine"}, "it")
check("1.102: confirm_stop: the second look sees nothing: CONTINUE, the proposal kept, why in the language",
      v["action"] == "CONTINUE" and v["original_action"] == "CANCEL" and v["confirmed"] is False and "Non confermato" in v["summary"], v)
check("... it sees a problem too: the stop holds (the milder of the two); no second look: the first stands",
      b_ai.monitor.confirm_stop(_stop, {"action": "PAUSE"})["action"] == "PAUSE" and b_ai.monitor.confirm_stop(_stop, {"action": "PAUSE"})["confirmed"] is True
      and b_ai.monitor.confirm_stop(dict(_stop, action="PAUSE"), None)["action"] == "PAUSE" and b_ai.monitor.confirm_stop(_stop, None)["confirmed"] is None)
check("1.198.9: no second look made: a CANCEL becomes the careful PAUSE", b_ai.monitor.confirm_stop(_stop, None)["action"] == "PAUSE")
_bare = {"action": "PAUSE", "summary": "strings"}
check("1.198.9: a stop with no defect details is no stop when a minimum is set (the original stays written)",
      b_ai.monitor.apply_min_confidence(_bare, 70)[0]["action"] == "CONTINUE" and b_ai.monitor.apply_min_confidence(_bare, 70)[0]["original_action"] == "PAUSE")


def ai_sequence(actions):
    calls = []

    def _post(url, headers=None, json=None, timeout=None):
        action = actions[min(len(calls), len(actions) - 1)]
        calls.append(action)

        class R:
            ok = True
            status_code = 200
            text = ""

            def json(self_inner):
                return {"choices": [{"message": {"content": __import__("json").dumps({"observation": "x", "spaghetti": {"detected": action != "CONTINUE", "confidence": 90},
                                                                                        "action": action, "summary": "look %d" % len(calls)})}}]}
        return R()
    return _post, calls


for actions, final, confirmed in ((["PAUSE", "CONTINUE"], "CONTINUE", False), (["PAUSE", "PAUSE"], "PAUSE", True)):
    post, calls = ai_sequence(actions)
    b_ai, cur, prev = fresh_ai(post)
    b_ai.monitor.detector._ai_picture = lambda suffix, _cur=cur: _cur
    b_ai.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "printing", "filename": "x.gcode"}}
    b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
    h0 = (b_ai.monitor.read_alert_history() or [{}])[0]
    check("1.102: the AI proposes a stop, the second look says %s: %s (one alarm written, with the second look)" % (actions[1], final),
          len(calls) == 2 and b_ai.monitor.detector.last_analysis["analysis"]["action"] == final and h0.get("confirmed") is confirmed
          and h0.get("action") == final and (h0.get("second_look") or {}).get("action") == actions[1] and len(b_ai.monitor.read_alert_history()) == 1, (calls, h0))
post, calls = ai_sequence(["CONTINUE"])
b_ai, cur, prev = fresh_ai(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("... CONTINUE at the first look: no second look", calls == ["CONTINUE"])


_quota_posts = []
b_ai, cur, prev = fresh_ai(lambda url, headers=None, json=None, timeout=None: (_quota_posts.append(1), _Quota())[1])
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
left_s = max(b_ai.monitor.detector.ai_quota.values() or [0]) - time.time()
b_ai.monitor.detector.last_ai_call = 0
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("1.102: the service's daily limit is used up (429, try again in 20 min): one alarm says so, then the AI is left alone until then (no call, no alarm)",
      len(_quota_posts) == 1 and 1200 < left_s < 1250 and len(b_ai.monitor.read_alert_history()) == 1 and "used up" in b_ai.monitor.detector.stats.get("status", ""), (len(_quota_posts), left_s, b_ai.monitor.read_alert_history()))


def _no_network(url, headers=None, json=None, timeout=None):
    raise _requests.ConnectionError("network is down")


b_ai, cur, prev = fresh_ai(_no_network)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
b_ai.monitor.detector.last_ai_call = 0
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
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
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.104: Groq's daily limit used up: Gemini answers the same alarm (written as a backup)",
      calls == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini" and h0.get("backup") is True, (calls, h0))
b_ai.monitor.detector.last_ai_call = 0
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("... the next alarm goes straight to Gemini (Groq left alone until its time)", calls == ["groq", "gemini", "gemini"], calls)
post, calls = _chain_post({"groq": ["down"], "gemini": ["500"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.104: neither answers (one down, one in error): one alarm, with what each said", calls == ["groq", "gemini"] and h0.get("outcome", "").startswith("AI error") and len(h0.get("tried") or []) == 2, h0)
post, calls = _chain_post({"groq": ["CANCEL", "CANCEL"], "gemini": ["CANCEL"]})
b_ai, cur, prev = _two_services(post)
b_ai.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "paused", "filename": "x.gcode"}}
b_ai.monitor.detector.last_analysis = None
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.198.9: the person paused during the second look: no second question, no verdict, written as such",
      calls == ["groq"] and b_ai.monitor.detector.last_analysis is None and h0.get("outcome") == "print paused before the second look", (calls, h0))
post, calls = _chain_post({"groq": ["CANCEL", "html"], "gemini": ["html"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("1.198.9: a CANCEL whose second look gets only web pages is a PAUSE, and the minimum confidence travels with the verdict",
      b_ai.monitor.detector.last_analysis["analysis"]["action"] == "PAUSE" and b_ai.monitor.detector.last_analysis["min_confidence"] == 70
      and b_ai.app.test_client().get("/api/print/last_analysis").get_json()["min_confidence"] == 70, b_ai.monitor.detector.last_analysis)
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.104: Groq proposes a pause, the second look is Gemini's (second opinion): it sees nothing, CONTINUE",
      calls == ["groq", "gemini"] and h0.get("action") == "CONTINUE" and (h0.get("second_look") or {}).get("service") == "Google Gemini", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post, second_opinion=False)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("... second opinion off: the second look is Groq's again", calls == ["groq", "groq"] and b_ai.monitor.read_alert_history()[0].get("action") == "PAUSE", calls)
post, calls = _chain_post({"groq": ["PAUSE", "PAUSE"], "gemini": ["junk"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.124: the second opinion's answer cannot be read: the next service is asked (Groq again), its look counts",
      calls == ["groq", "gemini", "groq"] and h0.get("action") == "PAUSE" and h0.get("confirmed") is True and (h0.get("second_look") or {}).get("service") == "Groq", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector._local_on_file = lambda path: 92.0
b_ai.monitor.detector.local_enabled, b_ai.monitor.detector.local_sure = True, 80
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.124: the second opinion sees nothing but the local model is sure (92%) on the same new picture: the stop holds",
      calls == ["groq", "gemini"] and h0.get("action") == "PAUSE" and h0.get("confirmed") is True and (h0.get("second_look") or {}).get("local_decided") is True
      and (h0.get("second_look") or {}).get("local_score") == 92.0, h0)
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector._local_on_file = lambda path: 50.0
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("... the local model only in doubt (50%): the second opinion decides, CONTINUE", b_ai.monitor.read_alert_history()[0].get("action") == "CONTINUE")
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post, second_opinion=False)
b_ai.monitor.detector._local_on_file = lambda path: 92.0
_asked = []
_orig_ask = b_ai.monitor.detector._ask_ai
b_ai.monitor.detector._ask_ai = lambda *a: (_asked.append(a[-1]), _orig_ask(*a))[1]
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("1.124: the second look tells the AI the local model's opinion of the NEW picture", len(_asked) == 2 and (_asked[1] or {}).get("score") == 92.0, _asked)
post, calls = _chain_post({"groq": ["PAUSE"], "gemini": ["PAUSE"]})
b_ai, cur, prev = _two_services(post)
b_ai.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "cancelled", "filename": "x.gcode"}}
b_ai.monitor.detector.last_analysis = None
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = b_ai.monitor.read_alert_history()[0]
check("1.124: the print ended while waiting for the second look: no second question, no alarm, written as such",
      calls == ["groq"] and b_ai.monitor.detector.last_analysis is None and h0.get("outcome") == "print ended before the second look", (calls, h0))

# 1.149.0: the online AI chain
post, calls = _chain_post({"groq": ["html"], "gemini": ["CONTINUE"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = (b_ai.monitor.read_alert_history() or [{}])[0]
check("1.149.0: a 200 answer that is not JSON no longer ends the analysis: the backup answers and it is recorded",
      calls == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini", (calls, h0))
post, calls = _chain_post({"groq": ["PAUSE", "html"], "gemini": ["html"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = (b_ai.monitor.read_alert_history() or [{}])[0]
check("1.149.0: a first PAUSE whose second look only gets web pages is kept (not confirmed), not thrown away",
      h0.get("action") == "PAUSE" and h0.get("confirmed") is None and (b_ai.monitor.detector.last_analysis or {}).get("analysis", {}).get("action") == "PAUSE", (calls, h0))
post, calls = _chain_post({"groq": ["junk"], "gemini": ["PAUSE"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
h0 = (b_ai.monitor.read_alert_history() or [{}])[0]
check("1.149.0: an answer that cannot be read does not end the chain: the backup is asked and its verdict counts",
      calls[:2] == ["groq", "gemini"] and h0.get("outcome") == "analysed" and h0.get("service") == "Google Gemini" and h0.get("backup") is True, (calls, h0))
post, calls = _chain_post({"groq": ["junk"], "gemini": ["junk"]})
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
check("... every service unreadable: one «not readable» entry and no verdict",
      calls == ["groq", "gemini"] and [x.get("outcome") for x in b_ai.monitor.read_alert_history()] == ["AI answer not readable"] and b_ai.monitor.detector.last_analysis is None, (calls, b_ai.monitor.read_alert_history()))
check("1.198.22: normalize_action reads «PAUSA» (Italian) as no stop, as the notifier does (rule written twice)", mm.monitor.normalize_action("PAUSA") == "CONTINUE" and mm.monitor.normalize_action("PAUSE now") == "PAUSE")
check("1.149.0: normalize_action reads the first action word only (a copied template, a negation)",
      [mm.monitor.normalize_action(v) for v in ("CONTINUE|PAUSE|CANCEL", "PAUSE (do not cancel)", "Continue, no need to pause", "\"Cancel\"", " pause")] == ["CONTINUE", "PAUSE", "CONTINUE", "CANCEL", "PAUSE"])
post, calls = _chain_post({"groq": ["CONTINUE"], "gemini": ["CONTINUE"]})
_gate, _inside = threading.Event(), threading.Event()


def _slow_post(url, **kw):
    _inside.set()
    _gate.wait(3)
    return post(url, **kw)


b_ai, cur, prev = _two_services(_slow_post)
_first = threading.Thread(target=b_ai.monitor.detector.call_ai_analysis, args=(cur, prev, 60), daemon=True)
_first.start()
_inside.wait(3)
b_ai.monitor.detector.last_ai_call = 0   # the cooldown has run out while the first analysis is still on its way
_t0 = time.time()
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
_second_took = time.time() - _t0
_gate.set()
_first.join(5)
check("1.149.0: a second analysis does not start while one is running (one question, one alert)",
      calls == ["groq"] and _second_took < 1 and len(b_ai.monitor.read_alert_history()) == 1, (calls, _second_took, b_ai.monitor.read_alert_history()))
b_ai, cur, prev = _two_services(post)
b_ai.monitor.detector.call_ai_analysis(cur, prev, 60)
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

b_ai, cur, prev = fresh_ai(ai_reply())
for i in range(45):
    b_ai.monitor.record_alert({"outcome": "test %d" % i}, cur, prev)
    time.sleep(0.002) if i % 7 == 0 else None
lines = open(os.path.join(b_ai.monitor.ALERT_HISTORY_DIR, "history.jsonl")).read().splitlines()
jpgs = [n for n in os.listdir(b_ai.monitor.ALERT_HISTORY_DIR) if n.endswith(".jpg")]
check("the history keeps the last 40 events and deletes the others' pictures", len(lines) == 40 and len(jpgs) <= 80, (len(lines), len(jpgs)))
bad_dir = tmp()
b_ai.monitor.ALERT_HISTORY_DIR = os.path.join(bad_dir, "file")
open(b_ai.monitor.ALERT_HISTORY_DIR, "w").write("x")
try:
    b_ai.monitor.record_alert({"outcome": "x"}, cur, prev)
    _alert_error = None
except Exception as e:
    _alert_error = e
check("history folder not writable: no exception (the monitor does not stop)", _alert_error is None, _alert_error)

check("new settings: default values (filter on, 3 checks, 60 s, 30%, confidence 70%, earlier picture on)",
      (lambda v: v["persistent_filter"] is True and v["persist_checks"] == 3 and v["reference_seconds"] == 60 and v["global_change"] == 30 and v["ai_min_confidence"] == 70 and v["ai_send_reference"] is True)(mm.backend_config.snapshot()))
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

finish()
