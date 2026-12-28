"""Unit tests of the pure logic of klippeye_notifier.py (Watcher, verdict reading, RS256, message). Usage: python3 test_watcher.py"""
import json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "notifier"))
import klippeye_notifier as vn

FAILS = []
def ok(name, cond, extra=""):
    if not cond: FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" else ""))

# the Italian texts the notifications were asked with (release 1.0): they stay the Italian ones
ITALIAN_TEXTS = {
    "error": "Stampante in errore! Riavviala.",
    "complete": "Stampa completata!",
    "cancelled": "Stampa annullata!",
    "paused": "Stampante in pausa!",
    "runout": "Filamento esaurito: cambia la bobina!",
    "ai_pause": "Difetti di stampa rilevati: controlla e metti in pausa la stampa!",
    "ai_cancel": "Difetti gravi rilevati: controlla e annulla la stampa",
}
def text(lang, key):
    return vn.message_text({}, lang, key)


USER_TEXTS = vn.MESSAGES  # with no language chosen the notifications are in English
RUNOUT = "echo: O2S: Printer paused due to filament runout!"

def cfg(**over):
    c = vn.merge(vn.DEFAULT_CONFIG, over)
    return c

class Sim:
    """Drives a Watcher with snapshots and a clock."""
    def __init__(self, **over):
        self.w = vn.Watcher(cfg(**over)); self.t = 1000.0
        self.lines = []; self.state = "standby"; self.klippy = "ready"; self.ai = None
        self.info = {}; self.settings = None
        self.log = []
    def step(self, dt=2.0, **kw):
        self.t += dt
        for k, v in kw.items(): setattr(self, k, v)
        snap = vn.Snapshot(klippy=self.klippy, print_state=self.state, lines=list(self.lines), ai=self.ai, settings=self.settings, info=dict(self.info))
        out = self.w.step(snap, self.t)
        self.log += [(self.t, n.kind, n.text) for n in out]
        return [n.kind for n in out]
    def line(self, text, when=None):
        self.lines.append((when if when is not None else 2e9 + len(self.lines), text))
def ai(key, action): return vn.AiVerdict(key=key, action=action)

# --------------------------------------------------------------------------------------------------- the texts
ok("the Italian texts are exactly the ones asked for", all(text("it", k) == v for k, v in ITALIAN_TEXTS.items()), {k: text("it", k) for k in ITALIAN_TEXTS if text("it", k) != ITALIAN_TEXTS[k]})
# the dashboard lists the same texts (Settings -> Notifications) in the same languages
import re as _re
_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
_dash = dict(_re.findall(r'id: "(\w+)", title: [^}]*?text: txn\("([^"]+)"\)', open(os.path.join(_root, "frontend", "src", "app", "16-settings.js"), encoding="utf-8").read()))
_it = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "it.json"), encoding="utf-8"))
ok("the dashboard shows the same English texts the service sends", len(_dash) == 9 and all(vn.MESSAGES[k] == v for k, v in _dash.items()), _dash)
ok("... and the same Italian ones", all(_it.get(v) == text("it", k) for k, v in _dash.items()), {k: _it.get(v) for k, v in _dash.items()})
_rules = dict(_re.findall(r'id: "(\w+)", title: [^}]*?defaultText: txn\("([^"]+)"\)', open(os.path.join(_root, "frontend", "src", "app", "16-settings.js"), encoding="utf-8").read()))
ok("1.7: the dashboard's defaults of your own notifications are the service's (English)", sorted(_rules) == sorted(vn.RULE_KINDS) and all(vn.MESSAGES["rule_" + k] == v for k, v in _rules.items()), _rules)
ok("... and Italian", all(_it.get(v) == text("it", "rule_" + k) for k, v in _rules.items()), {k: _it.get(v) for k, v in _rules.items()})
_es = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "es.json"), encoding="utf-8"))
ok("1.86: ... and Spanish", all(_es.get(v) == text("es", k) for k, v in _dash.items()) and all(_es.get(v) == text("es", "rule_" + k) for k, v in _rules.items()),
   {k: (_es.get(v), text("es", k)) for k, v in _dash.items() if _es.get(v) != text("es", k)})
_de = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "de.json"), encoding="utf-8"))
ok("1.87: ... and German", all(_de.get(v) == text("de", k) for k, v in _dash.items()) and all(_de.get(v) == text("de", "rule_" + k) for k, v in _rules.items()),
   {k: (_de.get(v), text("de", k)) for k, v in _dash.items() if _de.get(v) != text("de", k)})
_fr = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "fr.json"), encoding="utf-8"))
ok("1.88: ... and French", all(_fr.get(v) == text("fr", k) for k, v in _dash.items()) and all(_fr.get(v) == text("fr", "rule_" + k) for k, v in _rules.items()),
   {k: (_fr.get(v), text("fr", k)) for k, v in _dash.items() if _fr.get(v) != text("fr", k)})
_pt = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "pt.json"), encoding="utf-8"))
ok("1.95: ... and Portuguese (Brazil)", all(_pt.get(v) == text("pt", k) for k, v in _dash.items()) and all(_pt.get(v) == text("pt", "rule_" + k) for k, v in _rules.items()),
   {k: (_pt.get(v), text("pt", k)) for k, v in _dash.items() if _pt.get(v) != text("pt", k)})
_pl = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "pl.json"), encoding="utf-8"))
ok("1.96: ... and Polish", all(_pl.get(v) == text("pl", k) for k, v in _dash.items()) and all(_pl.get(v) == text("pl", "rule_" + k) for k, v in _rules.items()),
   {k: (_pl.get(v), text("pl", k)) for k, v in _dash.items() if _pl.get(v) != text("pl", k)})
_zh = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "zh.json"), encoding="utf-8"))
ok("1.97: ... and Simplified Chinese", all(_zh.get(v) == text("zh", k) for k, v in _dash.items()) and all(_zh.get(v) == text("zh", "rule_" + k) for k, v in _rules.items()),
   {k: (_zh.get(v), text("zh", k)) for k, v in _dash.items() if _zh.get(v) != text("zh", k)})
_ru = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "ru.json"), encoding="utf-8"))
ok("1.98: ... and Russian", all(_ru.get(v) == text("ru", k) for k, v in _dash.items()) and all(_ru.get(v) == text("ru", "rule_" + k) for k, v in _rules.items()),
   {k: (_ru.get(v), text("ru", k)) for k, v in _dash.items() if _ru.get(v) != text("ru", k)})
_uk = json.load(open(os.path.join(_root, "frontend", "src", "i18n", "uk.json"), encoding="utf-8"))
ok("1.99: ... and Ukrainian", all(_uk.get(v) == text("uk", k) for k, v in _dash.items()) and all(_uk.get(v) == text("uk", "rule_" + k) for k, v in _rules.items()),
   {k: (_uk.get(v), text("uk", k)) for k, v in _dash.items() if _uk.get(v) != text("uk", k)})
_same = {(lang, k) for lang in ("nl", "cs", "ja", "tr") for k in vn.MESSAGES if k != "rule_line" and text(lang, k) == vn.MESSAGES[k]}
ok("1.201.9: every message is written in Dutch, Czech, Japanese and Turkish", not _same, sorted(_same))
ok("... and the dashboard's choice of one of them is kept", [vn.dash_settings({"language": l})["language"] for l in ("nl", "cs", "ja", "tr", "xx")] == ["nl", "cs", "ja", "tr", None])

# --------------------------------------------------------------------------------------------------- starting up says nothing
s = Sim(); s.lines = [(1.0, RUNOUT)]; s.state = "complete"; s.ai = ai("old", "CANCEL")
ok("start: a finished print, an old runout line and an old verdict are not news", s.step() == [] and s.step() == [] and s.step() == [])
s = Sim(); s.klippy = "shutdown"; s.state = None
ok("start: Klipper already in shutdown -> silent", s.step() == [] and s.step() == [])
s = Sim(); s.klippy = None; s.state = None
ok("Moonraker down at the start, then a print state that was there all along -> silent", s.step() == [] and s.step(klippy="ready", state="complete") == [] and s.step() == [])
s = Sim(); s.ai = None
ok("AI monitor unreachable at the start, then an old verdict shows up -> silent", s.step() == [] and s.step(ai=ai("old", "PAUSE")) == [] and s.step() == [])

# --------------------------------------------------------------------------------------------------- print end states
def started(**kw):
    s = Sim(**kw); s.step(); s.step(state="printing"); return s
s = started(); ok("complete: printing -> complete", s.step(state="complete") == ["complete"] and s.log[-1][2] == USER_TEXTS["complete"])
ok("complete: nothing more while it stays complete", s.step() == [] and s.step() == [])
s = started(); ok("cancelled state", s.step(state="cancelled") == ["cancelled"] and s.log[-1][2] == USER_TEXTS["cancelled"])
s = started(); ok("cancelled by a reset: printing -> standby", s.step(state="standby") == ["cancelled"])
s = started(); s.step(state="paused"); s.step(); ok("cancelled from pause: paused -> standby", s.step(state="standby") == ["cancelled"])
s = Sim(); s.step(state="complete"); ok("complete -> standby (a macro resets the file) is not a cancel", s.step(state="standby") == [])
s = started(); ok("error state of a print", s.step(state="error") == ["error"] and s.log[-1][2] == USER_TEXTS["error"])

# --------------------------------------------------------------------------------------------------- pause
s = started(); a = s.step(state="paused", dt=1); b = s.step(dt=1); c = s.step(dt=3)
ok("pause: announced after the grace time (4 s), not before", a == [] and b == [] and c == ["paused"] and s.log[-1][2] == USER_TEXTS["paused"], (a, b, c))
ok("pause: only once", s.step() == [] and s.step() == [])
s = started(); s.step(state="paused", dt=1); ok("pause + resume within the grace time: nothing", s.step(state="printing", dt=1) == [] and s.step(dt=10) == [])
s = started(); s.step(state="paused", dt=1); ok("pause then cancel within the grace time: only 'interrotta'", s.step(state="cancelled", dt=1) == ["cancelled"] and s.step(dt=10) == [])
s = started(); s.step(state="paused", dt=1); s.step(dt=10); s.step(state="printing", dt=20); ok("a second pause later is announced again (cooldown 15 s passed)", s.step(state="paused", dt=1) == [] and s.step(dt=5) == ["paused"])

# --------------------------------------------------------------------------------------------------- filament runout
s = started(); s.line(RUNOUT); k1 = s.step(state="paused", dt=1); k2 = s.step(dt=10)
ok("runout: line and pause in the same step -> only the runout text", k1 == ["runout"] and k2 == [] and s.log[-1][2] == USER_TEXTS["runout"], s.log)
s = started(); s.line(RUNOUT); k1 = s.step(dt=1); k2 = s.step(state="paused", dt=1); k3 = s.step(dt=10)
ok("runout: line first, pause a moment later -> only the runout text", k1 == ["runout"] and k2 == [] and k3 == [], (k1, k2, k3))
s = started(); k1 = s.step(state="paused", dt=1); s.line(RUNOUT); k2 = s.step(dt=1); k3 = s.step(dt=10)
ok("runout: pause seen first, line within the grace time -> only the runout text", k1 == [] and k2 == ["runout"] and k3 == [], (k1, k2, k3))
s = started(); s.step(state="paused", dt=1); s.step(dt=5); s.line(RUNOUT); k = s.step(dt=1)
ok("runout line long after a normal pause: both are announced", [x[1] for x in s.log] == ["paused", "runout"], s.log)
s = started(events={"runout": False}); s.line(RUNOUT); a = s.step(state="paused", dt=1); b = s.step(dt=6)
ok("runout notices switched off: the pause is announced as a pause", a == [] and b == ["paused"], (a, b))
s = started(); s.line(RUNOUT); s.step(dt=1); s.line(RUNOUT); k = s.step(dt=1)
ok("the same runout twice within a minute -> once", [x[1] for x in s.log] == ["runout"], s.log)
s.step(dt=80); s.line(RUNOUT); ok("... and again after the cooldown", s.step(dt=1) == ["runout"])
s = started(); s.line("O2S: Filament runout is disabled in the sensor config file!"); ok("the 'runout disabled' line is not an alarm", s.step() == [])
s = started(); s.line("echo: something else"); ok("unrelated lines are ignored", s.step() == [])
s = started(); s.line("PAUSED DUE TO FILAMENT RUNOUT"); ok("the match ignores the case", s.step() == ["runout"])

# --------------------------------------------------------------------------------------------------- errors
s = Sim(); s.step(); ok("error: Klipper ready -> shutdown", s.step(klippy="shutdown") == ["error"] and s.log[-1][2] == USER_TEXTS["error"])
ok("error: shutdown -> error right after: not again", s.step(klippy="error") == [] and s.step() == [])
s = started(); s.step(klippy="shutdown"); ok("error: shutdown in a print, the print then turns 'error' -> one notice", [x[1] for x in s.log] == ["error"] and s.step(klippy="ready", state="error") == [])
s = started(); k1 = s.step(state="error"); k2 = s.step(klippy="shutdown")
ok("error: print 'error' first, shutdown a moment later -> one notice", k1 == ["error"] and k2 == [], (k1, k2))
s = Sim(); s.step(); s.step(klippy="shutdown"); s.step(klippy="startup"); s.step(klippy="ready"); s.step(dt=200)
ok("error: a new shutdown after the cooldown is announced again", s.step(klippy="shutdown") == ["error"])
s = Sim(); s.step(); ok("a normal restart (ready -> startup -> ready) is not an error", s.step(klippy="startup") == [] and s.step(klippy="disconnected") == [] and s.step(klippy="ready") == [])
s = started(); s.step(klippy="startup", state=None); ok("a restart in the middle of a print: it comes back 'standby' and that is NOT 'interrotta'", s.step(klippy="ready", state="standby") == [] and s.step() == [])
s = Sim(); s.step(); ok("Moonraker unreachable for a while: nothing", s.step(klippy=None, state=None, lines=[]) == [] and s.step() == [])
s = started(); s.step(klippy=None, state=None); ok("... and a print that ends meanwhile is announced when it is back", s.step(klippy="ready", state="complete") == ["complete"])

# --------------------------------------------------------------------------------------------------- AI
s = started(); s.ai = ai("v0", "CONTINUE"); s.step()
ok("AI: a new verdict that says CONTINUE is not announced", s.step(ai=ai("v1", "CONTINUE")) == [])
ok("AI: PAUSE", s.step(ai=ai("v2", "PAUSE")) == ["ai_pause"] and s.log[-1][2] == USER_TEXTS["ai_pause"])
ok("AI: the same verdict again: nothing", s.step() == [] and s.step() == [])
ok("AI: then CANCEL right away is announced (different notice)", s.step(ai=ai("v3", "CANCEL")) == ["ai_cancel"] and s.log[-1][2] == USER_TEXTS["ai_cancel"])
ok("AI: another PAUSE within 3 minutes: not repeated", s.step(ai=ai("v4", "PAUSE"), dt=10) == [])
ok("AI: ... and after 3 minutes it is", s.step(ai=ai("v5", "PAUSE"), dt=200) == ["ai_pause"])
s = started(); s.ai = ai("v0", "CONTINUE"); s.step()
ok("1.198.5: only the backend's own words are an action", s.step(ai=ai("v1", "PAUSA")) == [])
s = Sim(); s.ai = ai("v0", "CONTINUE"); s.step(); s.step()
ok("AI: a verdict while no print is running is ignored", s.step(ai=ai("v1", "CANCEL")) == [])
s = started(); s.ai = ai("none", ""); s.step(); ok("AI: no verdict yet, then a first one during the print -> announced", s.step(ai=ai("t|{...}", "PAUSE")) == ["ai_pause"])
s = started(); s.ai = ai("v0", "PAUSE"); s.step(); ok("AI: Brain unreachable (None) and back with the same verdict: nothing", s.step(ai=None) == [] and s.step(ai=ai("v0", "PAUSE")) == [])
s = started(); s.step(state="paused"); s.ai = ai("v0", "CONTINUE"); s.step(); ok("AI: during a pause the verdicts still count", "ai_cancel" in s.step(ai=ai("v1", "CANCEL")))

# --------------------------------------------------------------------------------------------------- switches
for kind, drive in (("complete", lambda s: s.step(state="complete")), ("cancelled", lambda s: s.step(state="cancelled")), ("error", lambda s: s.step(klippy="shutdown"))):
    s = started(events={kind: False}); ok(f"switched off: {kind}", drive(s) == [])
s = started(events={"ai_pause": False}); s.ai = ai("v0", "CONTINUE"); s.step(); ok("switched off: ai_pause (ai_cancel still on)", s.step(ai=ai("v1", "PAUSE")) == [] and s.step(ai=ai("v2", "CANCEL")) == ["ai_cancel"])
s = started(messages={"complete": "Fatto!"}); ok("a message can be changed in the config, the others stay", s.step(state="complete") == ["complete"] and s.log[-1][2] == "Fatto!" and vn.message_text(cfg(messages={"complete": "x"}), None, "error") == USER_TEXTS["error"])
s = started(language="it"); ok("language 'it' in notifier.json: Italian texts", s.step(state="complete") == ["complete"] and s.log[-1][2] == "Stampa completata!")
s = started(language="xx"); ok("an unknown language in notifier.json: English", s.step(state="complete") == ["complete"] and s.log[-1][2] == "Print completed!")

# --------------------------------------------------------------------------------------------------- the console lines
s = Sim(); s.lines = [(5000.0, "old")]; s.step(); s.line(RUNOUT, 4000.0)
ok("a line older than what was seen at the start is not new", s.step() == [])
s = Sim(); s.lines = [(5000.0, "a")]; s.step(); s.line(RUNOUT, 1000.0)
ok("the clock went back (time sync) -> start over from the new time, no false alarm", s.step() == [] and s.w.last_line_time == 5000.0, s.w.last_line_time)
s = Sim(); s.step(); s.lines = [(2e9, RUNOUT)]
ok("an empty console at the start: the first line is news", s.step() == ["runout"])

# --------------------------------------------------------------------------------------------------- reading the AI answer
cases = [
    ({"analysis": {"action": "PAUSE"}}, "PAUSE"),
    ({"analysis": {"action": " cancel "}}, "CANCEL"),
    ({"analysis": json.dumps({"action": "CONTINUE"})}, ""),
    ({}, ""),
]
for resp, want in cases:
    ok(f"ai_action({json.dumps(resp)[:70]}) = {want!r}", vn.ai_action(resp) == want, vn.ai_action(resp))

# --------------------------------------------------------------------------------------------------- RS256 (the Google sign-in) against a real implementation
try:
    from cryptography.hazmat.primitives.asymmetric import rsa, padding
    from cryptography.hazmat.primitives import hashes, serialization
    rng = random.Random(7)
    good = 0; total = 0
    for bits in (1024, 2048, 3072):
        key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
        for fmt, label in ((serialization.PrivateFormat.PKCS8, "PKCS8"), (serialization.PrivateFormat.TraditionalOpenSSL, "PKCS1")):
            pem = key.private_bytes(serialization.Encoding.PEM, fmt, serialization.NoEncryption()).decode()
            n, d = vn.rsa_private_numbers(pem)
            nums = key.private_numbers()
            ok(f"RSA {bits} {label}: modulus and private exponent read correctly", n == nums.public_numbers.n and d == nums.d)
            for _ in range(5):
                msg = bytes(rng.getrandbits(8) for _ in range(rng.randint(1, 300)))
                mine = vn.rs256_sign(msg, n, d)
                theirs = key.sign(msg, padding.PKCS1v15(), hashes.SHA256())
                total += 1; good += mine == theirs
                key.public_key().verify(mine, msg, padding.PKCS1v15(), hashes.SHA256())
    ok("RS256: 30 signatures identical to the cryptography library's (and they verify)", good == total, (good, total))
except ImportError:
    print("SKIP RS256 tests: cryptography not installed")
    ok("RS256: on GitHub the cryptography package is there (the check against it is not skipped)", not os.environ.get("GITHUB_ACTIONS"))  # 1.155.0

# --------------------------------------------------------------------------------------------------- the FCM message
msg = vn.build_message(cfg(topic="klippeye-abc"), vn.Notice("runout", USER_TEXTS["runout"]))["message"]
ok("message: topic, title and body", msg["topic"] == "klippeye-abc" and msg["notification"] == {"title": "KlippEye", "body": USER_TEXTS["runout"]}, msg)
ok("message: high priority, channel 'allarmi', tag and collapse key = kind, ttl 6 h", msg["android"]["priority"] == "HIGH" and msg["android"]["notification"]["channel_id"] == "allarmi" and msg["android"]["notification"]["tag"] == "runout" and msg["android"]["collapse_key"] == "runout" and msg["android"]["ttl"] == "21600s", msg["android"])
ok("message: channels by kind", {k: vn.build_message(cfg(topic="t"), vn.Notice(k, "x"))["message"]["android"]["notification"]["channel_id"] for k in vn.KIND_CHANNEL} == vn.KIND_CHANNEL)
AUTO_ONLY = {"ai_pause_auto", "ai_cancel_auto", "error_detail", "phase_done_change", "phase_failed", "phase_stopped", "phase_broken", "phase_verify_done", "phase_verify_change", "phase_verify_failed", "phase_verify_stopped"} | {"rule_" + k for k in vn.RULE_KINDS}
ok("every kind has a channel (the 'automatically' texts belong to the AI kinds, the 1.7 texts to error and to your own)", set(vn.MESSAGES) - AUTO_ONLY == set(vn.KIND_CHANNEL) - {"custom", "custom_high"} and AUTO_ONLY <= set(vn.MESSAGES))

# --------------------------------------------------------------------------------------------------- config
c = vn.merge(vn.DEFAULT_CONFIG, {"messages": {"complete": "Ok"}, "events": {"paused": False}, "topic": "t"})
ok("config: nested dictionaries are merged, not replaced", c["messages"] == {"complete": "Ok"} and c["events"]["paused"] is False and c["events"]["error"] is True)
ok("config: the defaults dictionary is not changed", vn.DEFAULT_CONFIG["events"]["paused"] is True and vn.DEFAULT_CONFIG["messages"] == {})


# =================================================================================================== version 1.1: the dashboard's settings
def doc(**kw):
    """A settings document like the dashboard writes it (only what the test changes)."""
    d = {"notifications": {}, "ai": {"defects": {}}, "_t": 5}
    for k, v in kw.items():
        if k in ("autoPause", "autoCancel", "confirmations", "minConfidence"): d["ai"][k] = v
        elif k == "defects": d["ai"]["defects"] = v
        elif k == "notifications": d["notifications"] = v
        else: d[k] = v
    return d
def verdict(key, action, **defects):
    """A verdict with details: defects as name=(detected, confidence)."""
    return vn.AiVerdict(key=key, action=action, defects=defects or None)

class Sim2(Sim):
    """Sim with the dashboard's settings and the actions the Watcher asks for."""
    def __init__(self, **over):
        super().__init__(**over); self.settings = None; self.actions = []
    def step(self, dt=2.0, **kw):
        self.t += dt
        for k, v in kw.items(): setattr(self, k, v)
        snap = vn.Snapshot(klippy=self.klippy, print_state=self.state, lines=list(self.lines), ai=self.ai, settings=self.settings, sensors=getattr(self, "sensors", None))
        out = self.w.step(snap, self.t)
        self.log += [(self.t, n.kind, n.text) for n in out]
        self.actions += [a.kind for a in self.w.take_actions()]
        return [n.kind for n in out]
    def printing(self):
        self.step(); self.step(state="printing"); self.step(ai=vn.AiVerdict(key="base", action="CONTINUE"))
def printing2(**over):
    s = Sim2(**over); s.printing(); return s

# ---- 1.18.0: the filament change from a sensor, from an announcing macro, from a line chosen in the dashboard
s = printing2(); s.sensors = {"filament_switch_sensor runout": True}; s.step()
ok("sensor: filament there -> nothing", s.step() == [])
s.sensors = {"filament_switch_sensor runout": False}
ok("sensor: the filament goes away during the print -> 'filament run out'", s.step() == ["runout"], s.log[-2:])
a = s.step(state="paused", dt=1); b = s.step(dt=6)
ok("... and the pause it causes is not announced again as a pause", a == [] and b == [], (a, b))
s = printing2(); s.sensors = {"filament_switch_sensor runout": True}; s.step(); s.step(state="standby"); s.sensors = {"filament_switch_sensor runout": False}
ok("sensor: no filament when NOT printing (spool changed by hand) -> nothing", s.step() == [])
s = printing2(); s.settings = {"functions": {"filament": {"sensor": False}}}; s.sensors = {"filament_switch_sensor runout": True}; s.step(); s.sensors = {"filament_switch_sensor runout": False}
ok("sensor switched off in the dashboard -> nothing from it", s.step() == [])
s = printing2(); s.line("echo: KlippEye: filament change (M600)")
ok("a macro announced by KlippEye's wrapper runs (M600 in the G-code) -> 'filament run out'", s.step() == ["runout"])
s = printing2(); s.settings = {"functions": {"filament": {"phrases": ["Cambio colore richiesto"]}}}; s.step(); s.line("// Cambio colore richiesto: inserisci il filamento rosso")
ok("a console line chosen in the dashboard -> 'filament run out'", s.step() == ["runout"])
ok("the dashboard's choices are cleaned (not a list, empty, too long)", vn.dash_settings({"functions": {"filament": {"sensor": "no", "phrases": ["", 5, "x" * 300, " ok "]}}})["filament"] == {"sensor": True, "phrases": ["x" * 120, "ok"]})

# ---- sanitising: the document comes from a browser
ok("settings: nothing stored -> every notification as in notifier.json, automatic actions off, 1 verdict, no filters",
   vn.dash_settings({}) == {"events": {}, "ai": {"auto_pause": False, "auto_cancel": False, "confirmations": 1, "defects": {k: True for k in vn.DASH_DEFECTS}}, "language": None,
                            "filament": {"sensor": True, "phrases": []}, "notify": {"texts": {}, "pause_delay": None, "rules": [], "printer": ""}, "stamp": 0})
for junk in (None, "x", 5, [], {"ai": "x", "notifications": 3}, {"ai": {"autoPause": "yes", "autoCancel": 1, "confirmations": "2", "minConfidence": 60, "defects": {"spaghetti": 0}}}):
    d = vn.dash_settings(junk)
    ok("settings: garbage %r changes nothing (no automatic action, defaults)" % (junk,), not d["ai"]["auto_pause"] and not d["ai"]["auto_cancel"] and d["ai"]["confirmations"] == 1 and all(d["ai"]["defects"].values()) and d["events"] == {}, d)
ok("settings: only a real true switches an automatic action on (not 1, not 'true')", vn.dash_settings({"ai": {"autoPause": True}})["ai"]["auto_pause"] is True and not vn.dash_settings({"ai": {"autoPause": 1}})["ai"]["auto_pause"] and not vn.dash_settings({"ai": {"autoCancel": "true"}})["ai"]["auto_cancel"])
ok("settings: confirmations only 1-3, an old minConfidence is ignored (1.19: one threshold, the backend's), True is not a number", vn.dash_settings({"ai": {"confirmations": 3, "minConfidence": 85}})["ai"]["confirmations"] == 3 and "min_confidence" not in vn.dash_settings({"ai": {"minConfidence": 85}})["ai"] and vn.dash_settings({"ai": {"confirmations": 9, "minConfidence": 60}})["ai"]["confirmations"] == 1 and vn.dash_settings({"ai": {"confirmations": True}})["ai"]["confirmations"] == 1)
ok("settings: a notification switch must be a real boolean", vn.dash_settings({"notifications": {"error": False, "paused": "no", "complete": 0, "bogus": False}})["events"] == {"error": False})

# ---- the language of the notifications chosen in the dashboard (1.3)
ok("settings: the language is one the service has, else not chosen", vn.dash_settings({"language": "it"})["language"] == "it" and vn.dash_settings({"language": "fr"})["language"] == "fr" and vn.dash_settings({"language": "pt"})["language"] == "pt" and vn.dash_settings({"language": "xx"})["language"] is None and vn.dash_settings({"language": 1})["language"] is None)
s = Sim2(); s.step(); s.step(state="printing"); s.settings = doc(language="it")
ok("language: Italian chosen in the dashboard -> Italian push", s.step(state="complete") == ["complete"] and s.log[-1][2] == "Stampa completata!", s.log)
s = Sim2(language="it"); s.step(); s.step(state="printing"); s.settings = doc(language="en")
ok("language: the dashboard's choice wins over notifier.json", s.step(state="complete") == ["complete"] and s.log[-1][2] == "Print completed!", s.log)
s = Sim2(messages={"complete": "Finito"}); s.step(); s.step(state="printing"); s.settings = doc(language="it")
ok("language: a text written in notifier.json wins over the language", s.step(state="complete") == ["complete"] and s.log[-1][2] == "Finito", s.log)
s = Sim2(); s.printing(); s.settings = doc(language="it", autoPause=True); s.step(ai=verdict("p1", "PAUSE")); s.w.report_action("pause", True); s.step(state="paused")
ok("language: the 'automatically' text is Italian too", [x[2] for x in s.log if x[1] == "ai_pause"] == ["Difetti di stampa rilevati: stampa messa in pausa automaticamente."], s.log)

# ---- the notification switches of the dashboard win over notifier.json
s = started2 = Sim2(); s.step(); s.step(state="printing"); s.settings = doc(notifications={"complete": False})
ok("switch: 'Print completed' off in the dashboard -> no push", s.step(state="complete") == [] and s.step() == [])
s = Sim2(events={"complete": False}); s.step(); s.step(state="printing"); s.settings = doc(notifications={"complete": True})
ok("switch: on in the dashboard wins over 'false' in notifier.json", s.step(state="complete") == ["complete"])
s = Sim2(events={"complete": False}); s.step(); s.step(state="printing"); s.settings = {}
ok("switch: nothing stored in the dashboard -> notifier.json decides", s.step(state="complete") == [])
s = Sim2(); s.step(); s.step(state="printing"); s.settings = doc(notifications={"complete": False}); s.step(); s.settings = None
ok("switch: settings not readable for a moment (None) -> the last ones stay", s.step(state="complete") == [])
s = Sim2(); s.step(); s.step(state="printing"); s.settings = doc(notifications={"complete": False}); s.step(); s.settings = {}
ok("switch: the document emptied -> back to notifier.json (on)", s.step(state="complete") == ["complete"])

# ---- the filters on the AI verdict: nothing changes while they are at their defaults
s = printing2(); s.settings = doc()
ok("filters at their defaults: a PAUSE verdict notifies, whatever its details", s.step(ai=verdict("a", "PAUSE", empty_bed=(False, 0))) == ["ai_pause"])
s = printing2(); s.settings = doc(minConfidence=70)
ok("1.19: an old minConfidence of the dashboard no longer hides a PAUSE (the backend's threshold already decided)", s.step(ai=verdict("a", "PAUSE", empty_bed=(True, 61), spaghetti=(False, 10))) == ["ai_pause"])
s = printing2(); s.settings = doc(defects={"empty_bed": False})
ok("defect off: a PAUSE caused only by the empty bed is ignored", s.step(ai=verdict("a", "PAUSE", empty_bed=(True, 90), spaghetti=(False, 5))) == [])
ok("... but spaghetti at the same time counts", s.step(ai=verdict("b", "CANCEL", empty_bed=(True, 90), spaghetti=(True, 80))) == ["ai_cancel"])
s = printing2(); s.settings = doc(defects={"empty_bed": False, "spaghetti": False})
ok("both defects off: neither is told", s.step(ai=verdict("a", "PAUSE", empty_bed=(True, 99), spaghetti=(True, 99))) == [])
s = printing2(); s.settings = doc(defects={"empty_bed": False})
low = vn.AiVerdict(key="a", action="PAUSE", defects={"spaghetti": (True, 30.0), "empty_bed": (True, 90.0)}, min_confidence=50)
ok("1.198.9: empty bed filtered out, spaghetti at 30 % under the minimum 50: the stop is ignored", s.step(ai=low) == [])
ok("... spaghetti at the minimum counts", s.step(ai=vn.AiVerdict(key="b", action="PAUSE", defects={"spaghetti": (True, 50.0)}, min_confidence=50)) == ["ai_pause"])
ok("1.198.9: the minimum is read from the backend's answer (none: 0)", vn.ai_min_confidence({"min_confidence": 70}) == 70 and vn.ai_min_confidence({}) == 0)

# ---- verdicts in a row
s = printing2(); s.settings = doc(confirmations=2)
ok("2 in a row: the first PAUSE verdict only waits", s.step(ai=verdict("a", "PAUSE")) == [])
ok("... the second one notifies", s.step(ai=verdict("b", "PAUSE")) == ["ai_pause"])
s = printing2(); s.settings = doc(confirmations=2)
s.step(ai=verdict("a", "PAUSE")); s.step(ai=verdict("b", "CONTINUE"))
ok("2 in a row: a CONTINUE in between starts the count again", s.step(ai=verdict("c", "PAUSE")) == [] and s.step(ai=verdict("d", "PAUSE")) == ["ai_pause"])
s = printing2(); s.settings = doc(confirmations=3)
ok("3 in a row", s.step(ai=verdict("a", "PAUSE")) == [] and s.step(ai=verdict("b", "PAUSE")) == [] and s.step(ai=verdict("c", "PAUSE")) == ["ai_pause"])
s = printing2(); s.settings = doc(confirmations=2)
ok("2 in a row: PAUSE then CANCEL counts as pause (the lower of the two)", s.step(ai=verdict("a", "PAUSE")) == [] and s.step(ai=verdict("b", "CANCEL")) == ["ai_pause"])
s = printing2(); s.settings = doc(confirmations=2)
ok("2 in a row: CANCEL twice -> the cancel notice", s.step(ai=verdict("a", "CANCEL")) == [] and s.step(ai=verdict("b", "CANCEL")) == ["ai_cancel"])
s = printing2(); s.settings = doc(confirmations=2)
s.step(ai=verdict("a", "PAUSE")); s.step(state="complete"); s.step(state="printing"); s.step()
ok("2 in a row: the verdicts of the last print do not carry over to a new one", s.step(ai=verdict("b", "PAUSE")) == [])
s = printing2(); s.settings = doc(confirmations=2); s.step(ai=verdict("a", "PAUSE"))
ok("2 in a row: the same verdict seen again is not a second one", s.step(ai=verdict("a", "PAUSE")) == [] and s.step() == [])

# ---- 1.207.0: the online AI watches the print: its first look is told, only its second can act
def look(n, action, alarm="A"): return vn.AiVerdict(key="%s%d%s" % (alarm, n, action), action=action, look=n, alarm=alarm)
s = printing2(); s.settings = doc(confirmations=3)
ok("1.207.0: the first look is told at once, whatever the verdicts in a row", s.step(ai=look(1, "CANCEL")) == ["ai_cancel"])
ok("... the second agrees: nothing new to tell, nothing done (both automatic actions are off)", s.step(ai=look(2, "CANCEL"), dt=200) == [] and s.actions == [])
ok("... another alarm is told", s.step(ai=look(1, "PAUSE", "B"), dt=200) == ["ai_pause"])
s = printing2(); s.settings = doc(autoPause=True, autoCancel=True)
ok("1.207.0: automatic pause and cancel on: the first look is told and not acted on", s.step(ai=look(1, "CANCEL")) == ["ai_cancel"] and s.actions == [], s.actions)
s.step(ai=look(2, "CANCEL")); ok("... the second acts", s.actions == ["cancel"], s.actions)
s = printing2(); s.step(ai=look(1, "PAUSE")); s.step(ai=look(2, "CONTINUE"))
ok("1.207.0: not confirmed, and confirmed a minute later: told again, though the same notice went out a moment ago", s.step(ai=look(2, "PAUSE"), dt=60) == ["ai_pause"], s.log)
ok("... another alarm soon after: its first look waits, not to disturb twice in three minutes", s.step(ai=look(1, "PAUSE", "C"), dt=60) == [], s.log)
ok("... and its second look, that confirms it, is told", s.step(ai=look(2, "PAUSE", "C"), dt=20) == ["ai_pause"], s.log)
s = printing2(); s.settings = doc(defects={"empty_bed": False})
ok("1.207.0: a defect switched off is not told at the first look either", s.step(ai=vn.AiVerdict(key="d", action="CANCEL", look=1, alarm="D", defects={"empty_bed": (True, 95.0)})) == [])
ok("... and the second look tells what the first did not", s.step(ai=vn.AiVerdict(key="d2", action="PAUSE", look=2, alarm="D", defects={"spaghetti": (True, 95.0)})) == ["ai_pause"])

# ---- automatic pause / cancel
s = printing2(); s.settings = doc(autoPause=True)
k = s.step(ai=verdict("a", "PAUSE"))
ok("auto pause ON: a PAUSE verdict asks for a pause, and no notice goes out yet", k == [] and s.actions == ["pause"], (k, s.actions))
s.w.report_action("pause", True); s.step(state="paused", dt=0.1); k = s.step(dt=0.1)
ok("... when it is done the notice says it was done automatically (the ai_pause kind, the 'automatically' text)", [x for x in s.log if x[1] == "ai_pause"] and s.log[-1][2] == vn.MESSAGES["ai_pause_auto"] and s.log[-1][1] == "ai_pause", s.log)
s.step(dt=10); s.step(dt=10)
ok("... and the plain 'Printer paused' is NOT sent on top (the pause was ours)", [x[1] for x in s.log] == ["ai_pause"], s.log)
ok("... and the dashboard is told what happened", s.w.last_action and s.w.last_action["kind"] == "pause" and s.w.last_action["ok"] is True, s.w.last_action)
s.step(state="printing"); n = len(s.actions)
s.step(ai=verdict("b", "PAUSE"), dt=200)
ok("... once per print: after the person resumed, a new PAUSE verdict only notifies", s.actions == ["pause"] and [x[1] for x in s.log][-1] == "ai_pause" and s.log[-1][2] == vn.MESSAGES["ai_pause"], (s.actions, s.log[-1]))
s.step(state="complete"); s.step(state="printing"); s.step(ai=vn.AiVerdict(key="z", action="CONTINUE")); k = s.step(ai=verdict("c", "PAUSE"), dt=200)
ok("... and in the next print it is available again", s.actions == ["pause", "pause"], s.actions)

s = printing2(); s.settings = doc(autoPause=True)
s.step(ai=verdict("a", "PAUSE")); s.w.report_action("pause", False); k = s.step(dt=0.1)
ok("auto pause that FAILS (print still going): the ordinary notice goes out, so the person acts", k == ["ai_pause"] and s.log[-1][2] == vn.MESSAGES["ai_pause"], s.log)
k = s.step(ai=verdict("b", "PAUSE"), dt=200)
ok("... and the next verdict may try again", s.actions == ["pause", "pause"], s.actions)

s = printing2(); s.settings = doc(autoPause=True)
s.step(ai=verdict("a", "PAUSE")); s.step(state="paused", dt=0.1); s.w.report_action("pause", False); s.step(dt=0.1)
ok("auto pause: Klipper answered with an error but the print IS paused -> counts as done", s.log[-1][2] == vn.MESSAGES["ai_pause_auto"], s.log)

s = printing2(); s.settings = doc()
s.step(ai=verdict("a", "PAUSE")); s.step(ai=verdict("b", "CANCEL"), dt=200)
ok("auto actions OFF (the default): nothing is ever paused or cancelled, only notices", s.actions == [] and [x[1] for x in s.log] == ["ai_pause", "ai_cancel"], (s.actions, s.log))

s = printing2(); s.settings = doc(autoCancel=True)
k = s.step(ai=verdict("a", "PAUSE"))
ok("auto cancel only: a PAUSE verdict is NOT cancelled (just notified)", s.actions == [] and k == ["ai_pause"], (s.actions, k))
k = s.step(ai=verdict("b", "CANCEL"), dt=200)
ok("auto cancel ON: a CANCEL verdict asks for the cancel, no notice yet", s.actions == ["cancel"] and k == [], (s.actions, k))
s.step(state="cancelled", dt=0.1); s.w.report_action("cancel", True); s.step(dt=0.1)
ok("... then: the 'automatically' text, and no plain 'Print cancelled!' on top", [x[1] for x in s.log] == ["ai_pause", "ai_cancel"] and s.log[-1][2] == vn.MESSAGES["ai_cancel_auto"], s.log)
s.step(dt=10)

s = printing2(); s.settings = doc(autoPause=True)
s.step(ai=verdict("a", "CANCEL"))
ok("auto pause only: a CANCEL verdict pauses (the careful half) instead of cancelling", s.actions == ["pause"], s.actions)
s.step(state="paused", dt=0.1); s.w.report_action("pause", True); s.step(dt=0.1)
k = s.step(ai=verdict("b", "CANCEL"), dt=200)
ok("... and when it still says CANCEL the person is told, nothing is cancelled", s.actions == ["pause"] and k == ["ai_cancel"] and s.log[-1][2] == vn.MESSAGES["ai_cancel"], (s.actions, s.log[-1]))

s = printing2(); s.settings = doc(autoPause=True, autoCancel=True)
s.step(ai=verdict("a", "CANCEL"))
ok("both ON: CANCEL cancels (it does not pause first)", s.actions == ["cancel"], s.actions)
s = printing2(); s.settings = doc(autoPause=True, autoCancel=True)
s.step(ai=verdict("a", "PAUSE"))
ok("both ON: PAUSE pauses", s.actions == ["pause"], s.actions)
s.step(state="paused", dt=0.1); s.w.report_action("pause", True); s.step(dt=0.1); s.step(ai=verdict("b", "CANCEL"), dt=200)
ok("both ON: after the auto pause, a CANCEL verdict cancels the paused print", s.actions == ["pause", "cancel"], s.actions)

s = printing2(); s.settings = doc(autoPause=True, autoCancel=True, confirmations=2)
s.step(ai=verdict("a", "CANCEL"))
ok("automatic actions also wait for the verdicts in a row", s.actions == [])
s.step(ai=verdict("b", "CANCEL")); ok("... and happen on the second", s.actions == ["cancel"], s.actions)
s = printing2(); s.settings = doc(autoPause=True, autoCancel=True, defects={"empty_bed": False})
s.step(ai=verdict("a", "CANCEL", empty_bed=(True, 99)))
ok("automatic actions respect the defect filter (empty bed switched off -> nothing)", s.actions == [])

s = Sim2(); s.settings = doc(autoPause=True, autoCancel=True); s.step(); s.step(ai=verdict("x", "CANCEL"))
s.step(ai=verdict("a", "CANCEL")); ok("no print running (standby): a verdict never pauses or cancels anything", s.actions == [] and s.log == [], (s.actions, s.log))
s = Sim2(); s.settings = doc(autoPause=True, autoCancel=True); s.step(state="complete"); s.step(ai=verdict("x", "CONTINUE")); s.step(ai=verdict("a", "CANCEL"))
ok("a finished print (complete): same", s.actions == [], s.actions)
s = Sim2(); s.settings = doc(autoPause=True, autoCancel=True); s.step(state="paused"); s.step(ai=verdict("x", "CONTINUE")); s.step(ai=verdict("a", "PAUSE"))
ok("print already paused when the service started: PAUSE does not pause again (it only notifies)", s.actions == [] and [x[1] for x in s.log] == ["ai_pause"], (s.actions, s.log))
s = Sim2(); s.settings = doc(autoPause=True); s.klippy = None; s.state = None; s.step(); s.step(ai=verdict("x", "CONTINUE")); s.step(ai=verdict("a", "PAUSE"))
ok("Moonraker not reachable (state unknown): it does not act blindly", s.actions == [], s.actions)

s = printing2(); s.settings = doc(autoPause=True, notifications={"ai_pause": False})
s.step(ai=verdict("a", "PAUSE")); s.step(state="paused", dt=0.1); s.w.report_action("pause", True); k = s.step(dt=0.1)
ok("auto pause with the 'IA: difetti' notification switched off: it pauses, and says nothing", s.actions == ["pause"] and k == [] and s.log == [], (s.actions, s.log))

# ---- reading the details of a verdict, as the Brain delivers it (see the dashboard mock)
inner = json.dumps({"spaghetti": {"detected": False, "confidence": 12}, "empty_bed": {"detected": True, "confidence": 61}, "failing": 61, "kind": "detached", "action": "PAUSE", "summary": "x"})
want = {"spaghetti": (False, 12.0), "empty_bed": (True, 61.0)}
ok("details: the analysis is already the object", vn.ai_defects({"analysis": json.loads(inner)}) == want)
ok("details: plain words -> None", vn.ai_defects({"analysis": "All fine."}) is None and vn.ai_defects({}) is None and vn.ai_defects({"analysis": {"action": "PAUSE"}}) is None)
ok("details: a confidence that is not a number counts as 0, 'detected' must be a real true", vn.ai_defects({"analysis": {"spaghetti": {"detected": "yes", "confidence": "high"}}}) == {"spaghetti": (False, 0.0)})

# ---- version 1.2: the service notices that an update replaced its own file
import tempfile, threading, time
tmpdir = tempfile.mkdtemp()
src = os.path.join(tmpdir, "prog.py")
open(src, "w").write("x = 1\n")
sw = vn.SelfWatch(src)
ok("self-watch: untouched file -> no change", sw.changed() is False)
time.sleep(0.02)
open(src, "w").write("x = 2\n")
ok("self-watch: replaced file with valid code -> changed", sw.changed() is True)
sw2 = vn.SelfWatch(src)
time.sleep(0.02)
open(src, "w").write("def broken(:\n")
ok("self-watch: replaced by a file that is NOT valid python -> keeps running (no change)", sw2.changed() is False)
ok("self-watch: ... and says so only once", (sw2.changed(), sw2.changed()) == (False, False))
time.sleep(0.02)
open(src, "w").write("x = 3\n")
ok("self-watch: ... then fixed -> changed", sw2.changed() is True)
sw3 = vn.SelfWatch(os.path.join(tmpdir, "missing.py"))
ok("self-watch: a missing file never counts as a change", sw3.changed() is False)
os.remove(src)
ok("self-watch: file removed during the update -> no change (waits for the new one)", sw.changed() is False)

# run() ends by itself when its file changes (against a fake Moonraker that answers nothing: the loop still turns)
cfg2 = cfg(poll_seconds=0.2, moonraker_url="http://127.0.0.1:9", brain_url="http://127.0.0.1:9")
watched = os.path.join(tmpdir, "watched.py")
open(watched, "w").write("y = 1\n")
stop = threading.Event()
runner = threading.Thread(target=lambda: vn.run(cfg2, True, stop, watch_file=watched), daemon=True)
runner.start()
time.sleep(1.0)
ok("run(): file untouched -> keeps running", runner.is_alive() and not stop.is_set())
time.sleep(0.02)
open(watched, "w").write("y = 2\n")
time.sleep(1.0)
ok("1.175.0: run(): file replaced but Moonraker does not answer (a print may be running) -> keeps running", runner.is_alive() and not stop.is_set())
_real_snapshot = vn.PrinterReader.snapshot
vn.PrinterReader.snapshot = lambda self, now: vn.Snapshot(klippy="ready", print_state="standby")
runner.join(5)
vn.PrinterReader.snapshot = _real_snapshot
ok("run(): file replaced, nothing printing -> the service ends by itself (systemd restarts it)", not runner.is_alive() and stop.is_set())
ok("version is 1.7", vn.__version__ == "1.7", vn.__version__)

# ---- 1.175.0: a new release in KlippEye's VERSION file stops the service (systemd starts the new one), never while a print runs
vfile = os.path.join(tmpdir, "VERSION")
open(vfile, "w").write("1.0.0\n")
vw = vn.VersionWatch(vfile)
ok("1.175.0: version watch: same release -> no change", vw.changed(0.0) is False)
open(vfile, "w").write("1.0.1\n")
ok("... a new release is seen only at the next look, a minute later", vw.changed(1.0) is False and vw.changed(61.0) is True)
os.remove(vfile)
ok("... a missing file (git replacing it) is no change", vn.VersionWatch(vfile).changed(0.0) is False)
open(vfile, "w").write("1.0.0\n")
checks_every, real_snapshot = vn.VERSION_CHECK_SECONDS, vn.PrinterReader.snapshot
vn.VERSION_CHECK_SECONDS = 0.1
printer = {"state": "printing"}
vn.PrinterReader.snapshot = lambda self, now: vn.Snapshot(klippy="ready", print_state=printer["state"])
stop = threading.Event()
runner = threading.Thread(target=lambda: vn.run(cfg2, True, stop, version_file=vfile), daemon=True)
runner.start()
time.sleep(0.6)
ok("... run(): same release -> keeps running", runner.is_alive() and not stop.is_set())
open(vfile, "w").write("1.0.1\n")
time.sleep(1.0)
ok("... a new release while printing -> keeps running (the automatic pause / cancel stay)", runner.is_alive() and not stop.is_set())
printer["state"] = None   # Moonraker or Klipper not answering, a query timing out
time.sleep(1.0)
ok("... then a reading that says nothing (no answer, timeout) -> still keeps running", runner.is_alive() and not stop.is_set())
printer["state"] = "complete"
runner.join(5)
ok("... the print ends -> the service ends by itself", not runner.is_alive() and stop.is_set())
printer["state"] = "printing"
sent = []
def slow_send(notice): time.sleep(0.5); sent.append(notice.kind)
runner = threading.Thread(target=lambda: vn.run(cfg2, False, threading.Event(), outbox_sender=slow_send, version_file=vfile), daemon=True)
runner.start()
time.sleep(0.6)
open(vfile, "w").write("1.0.2\n")
time.sleep(0.4)
printer["state"] = "complete"
runner.join(5)
ok("1.201.23: ... and 'Print completed!' goes out before it ends", not runner.is_alive() and sent == ["complete"], sent)
vn.VERSION_CHECK_SECONDS, vn.PrinterReader.snapshot = checks_every, real_snapshot

# ---- 1.6: ntfy and the channels
import tempfile
cfg = vn.merge(vn.DEFAULT_CONFIG, {"ntfy": {"enabled": True, "topic": "klippeye-abc_DEF-123", "click": "http://pi.local/"}})
ok("ntfy: ready with a topic and enabled", vn.ntfy_ready(cfg))
ok("ntfy: not ready when switched off, or with a topic ntfy would refuse", not vn.ntfy_ready(vn.merge(vn.DEFAULT_CONFIG, {"ntfy": {"enabled": False, "topic": "abc"}})) and not vn.ntfy_ready(vn.merge(vn.DEFAULT_CONFIG, {"ntfy": {"enabled": True, "topic": "a/b"}})))
m = vn.build_ntfy(cfg, vn.Notice("error", "Errore della stampante: è in shutdown"))
ok("ntfy message: topic, title, text as given, urgent priority, a tag, the page to open", m == {"topic": "klippeye-abc_DEF-123", "title": "KlippEye", "message": "Errore della stampante: è in shutdown", "priority": 5, "tags": ["rotating_light"], "click": "http://pi.local/"}, m)
ok("ntfy message: a completed print has the default priority", vn.build_ntfy(cfg, vn.Notice("complete", "x"))["priority"] == 3)
ok("every kind of notification has an ntfy priority", all(kind in vn.KIND_NTFY for kind in vn.KIND_CHANNEL))
d = tempfile.mkdtemp()
cfg_path = os.path.join(d, "notifier.json")
none = vn.load_config(cfg_path)
ok("no notifier.json: the defaults, no channel", vn.make_senders(none) == [] and none["_path"] == cfg_path)
channels = vn.Channels(none)
channels.send(vn.Notice("complete", "x"))
ok("no channel: sending does nothing and raises nothing", channels.senders == [])
json.dump({"ntfy": {"enabled": True, "topic": "klippeye-test"}}, open(cfg_path, "w"))
channels.refresh()
ok("notifier.json written while running: the new channel is used without a restart", [name for name, _ in channels.senders] == ["ntfy"], channels.senders)
calls = []
def good(notice): calls.append(("good", notice.kind))
def bad(notice):
    calls.append(("bad", notice.kind))
    raise vn.SendError("down", retry=True)
channels.senders = [("ntfy", good), ("firebase", bad)]
channels.stamp = channels._stamp()
n = vn.Notice("complete", "x")
try:
    channels.send(n); raised = None
except vn.SendError as error:
    raised = error
ok("one channel failing: the error says which, and is to be retried", raised is not None and raised.retry and "firebase" in str(raised), raised)
try: channels.send(n)
except vn.SendError: pass
ok("... the retry does not send it again through the channel that had it", calls == [("good", "complete"), ("bad", "complete"), ("bad", "complete")], calls)
json.dump([1], open(cfg_path, "w"))
channels.refresh()
ok("a damaged notifier.json while running: the channels stay as they were", [name for name, _ in channels.senders] == ["ntfy", "firebase"])


# --------------------------------------------------------------------------------------------------- 1.7: texts, error message, your own
ok("fill: the placeholders, an unknown one left, an empty one dropped neatly", vn.fill("{file}: {progress}% {nope}", {"file": "Benchy", "progress": 42}) == "Benchy: 42% {nope}" and vn.fill("Error: {message}", {"message": ""}) == "Error")
ok("durations: 3725 s -> 1h 02m, 300 s -> 5 min", vn.duration_text(3725) == "1h 02m" and vn.duration_text(300) == "5 min")
cfg = lambda **over: vn.merge(vn.DEFAULT_CONFIG, over)  # (the name was used for a config further up)
s = Sim(); s.step()
s.info = {"klippy_message": "MCU 'mcu' shutdown: Timer too close\nOnce the underlying issue is corrected..."}
ok("error: the notification carries Klipper's own message", s.step(klippy="shutdown") == ["error"] and s.log[-1][2] == "Printer error: MCU 'mcu' shutdown: Timer too close", s.log[-1:])
s = Sim(); s.step(); s.line("!! Move out of range: 400.000 0.000 5.000 [0.000]"); s.step(state="printing"); s.info = {"print_message": ""}
ok("a print ending in error: the last !! line of the console", s.step(state="error") == ["error"] and s.log[-1][2] == "Printer error: Move out of range: 400.000 0.000 5.000 [0.000]", s.log[-1:])
s = Sim(language="it"); s.step(); s.info = {"klippy_message": "Lost communication with MCU 'mcu'"}
ok("... in Italian", s.step(klippy="error") == ["error"] and s.log[-1][2] == "Stampante in errore: Lost communication with MCU 'mcu'", s.log[-1:])
s = Sim(); s.step(); s.info = {}
ok("... no message known: the usual text", s.step(klippy="shutdown") == ["error"] and s.log[-1][2] == vn.MESSAGES["error"])
s = Sim(); s.settings = {"notify": {"texts": {"complete": "{file} pronto in {elapsed}!", "error": "Guasto: {message}"}}}
s.info = {"file": "parts/Benchy_0.2mm.gcode", "print_duration": 3725, "progress": 1.0}
s.step(); s.step(state="printing")
ok("your text for 'complete', with the file's name and the time", s.step(state="complete") == ["complete"] and s.log[-1][2] == "Benchy_0.2mm pronto in 1h 02m!", s.log[-1:])
s.info = {"klippy_message": "Heater extruder not heating at expected rate"}
ok("your text for 'error' with {message}", s.step(klippy="shutdown") == ["error"] and s.log[-1][2] == "Guasto: Heater extruder not heating at expected rate", s.log[-1:])
s = Sim(); s.settings = {"notify": {"pauseDelay": 0}}; s.step(); s.step(state="printing")
ok("the pause's delay from the dashboard (0 s: at once)", s.step(state="paused") == ["paused"])

RULES = [{"id": "start", "kind": "started"}, {"id": "half", "kind": "progress", "value": 50, "text": "{file} a metà ({progress}%)"},
         {"id": "end10", "kind": "remaining", "value": 10, "high": True}, {"id": "l3", "kind": "layer", "value": 3},
         {"id": "m118", "kind": "line", "value": "COLOR CHANGE"}, {"id": "bed", "kind": "temp", "value": "heater_bed"},
         {"id": "off", "kind": "progress", "value": 10, "on": False}, {"id": "BAD ID", "kind": "started"}, {"id": "x", "kind": "nope"}]
s = Sim(); s.settings = {"notify": {"rules": RULES}}
s.info = {"file": "Benchy.gcode", "progress": 0.0, "print_duration": 0, "layer": 0, "total_layers": 100, "heaters": {"heater_bed": (25.0, 0.0)}}
s.step()
ok("the rules are cleaned: a bad id or kind is dropped, one switched off is kept off", [r["id"] for r in s.w.dash["notify"]["rules"]] == ["start", "half", "end10", "l3", "m118", "bed", "off"])
s.info["heaters"] = {"heater_bed": (25.0, 60.0)}; s.step()
s.info["heaters"] = {"heater_bed": (59.2, 60.0)}
ok("bed at temperature: 'Bed at temperature: 59°C'", s.step() == ["custom"] and s.log[-1][2] == "Bed at temperature: 59°C", s.log[-1:])
ok("... once for that target", s.step() == [])
ok("print started: 'Print started: Benchy'", s.step(state="printing") == ["custom"] and s.log[-1][2] == "Print started: Benchy", s.log[-1:])
s.info.update(progress=0.2, print_duration=600, layer=2)
ok("nothing yet at 20 %, layer 2 (the rule switched off at 10 % says nothing)", s.step() == [])
s.info.update(progress=0.3, print_duration=900, layer=3)
ok("layer 3 reached", s.step() == ["custom"] and s.log[-1][2] == "Benchy: layer 3 of 100", s.log[-1:])
s.info.update(progress=0.5, print_duration=1500, layer=50)
ok("50 %: your text", s.step() == ["custom"] and s.log[-1][2] == "Benchy a metà (50%)", s.log[-1:])
ok("... once a print", s.step() == [])
s.line("// COLOR CHANGE now")
ok("a console line with your words", s.step() == ["custom"] and s.log[-1][2] == "COLOR CHANGE now", s.log[-1:])
s.info.update(progress=0.98, print_duration=2940)
ok("about 1 min left (≤ 10): an important one", s.step() == ["custom_high"] and s.log[-1][2] == "Benchy: about 1 min left", s.log[-1:])
s.step(state="complete"); s.step(state="standby")
s.info.update(progress=0.0, print_duration=0, layer=0)
s.step(state="printing")
s.info.update(progress=0.55, print_duration=100, layer=60)
ok("a new print: the rules go out again (half, layer, little time left)", sorted(s.step()) == ["custom", "custom", "custom_high"], s.log[-3:])
msg = vn.build_message(cfg(topic="t"), vn.Notice("custom_high", "x"))
ok("your own notifications: channel 'avvisi', the important ones 'allarmi'; ntfy priority 4 / 5", vn.KIND_CHANNEL["custom"] == "avvisi" and msg["message"]["android"]["notification"]["channel_id"] == "allarmi" and vn.KIND_NTFY["custom"][0] == 4 and vn.KIND_NTFY["custom_high"][0] == 5)
ok("printer_info reads Moonraker's objects", vn.printer_info({"print_stats": {"filename": "a.gcode", "print_duration": 10.5, "info": {"current_layer": 4, "total_layer": 9}, "message": "x"}, "virtual_sdcard": {"progress": 0.25}, "extruder": {"temperature": 200.1, "target": 210}, "heater_bed": {"temperature": 60, "target": 60}})
   == {"file": "a.gcode", "print_duration": 10.5, "progress": 0.25, "layer": 4, "total_layers": 9, "print_message": "x", "filament_used": None, "metadata": {}, "heaters": {"extruder": (200.1, 210.0), "heater_bed": (60.0, 60.0)}})
_found = {"print_stats": {"filename": "a.gcode"}, "virtual_sdcard": {"progress": 0.56, "file_position": 5600}, "display_status": {"progress": 0.56}}
ok("1.201.5: the notifier's progress counts from the first byte of G-code", vn.printer_info(_found, {"gcode_start_byte": 5600, "gcode_end_byte": 10000})["progress"] == 0, vn.printer_info(_found, {"gcode_start_byte": 5600, "gcode_end_byte": 10000}))
ok("... without metadata, Klipper's", vn.printer_info(_found)["progress"] == 0.56)

# 1.201.9: the time left is the page's (the average of file, filament and slicer), in the notices and in the rule
_left = {"file": "a.gcode", "print_duration": 599, "progress": 0.25, "filament_used": 1000, "metadata": {"filament_total": 2000, "estimated_time": 1198}}
s = Sim(); s.info = {}; s.settings = {"notify": {"rules": [{"id": "r", "kind": "remaining", "value": 20, "on": True}]}}
s.step(); s.step(state="printing"); s.info = dict(_left)
s.step()  # file 1797 s, filament 599 s, slicer 599 s (weighs 0.75): 1035 s, where the file alone says 30 minutes
ok("1.201.9: «20 minutes left» goes out when Home shows it, not when the file's progress alone does", s.log and s.log[-1][2] == "a: about 17 min left", s.log)
ok("... seconds read as on the page: 599 s is «9 min», never «0 min»", vn.duration_text(599) == "9 min" and vn.duration_text(20) == "1 min" and vn.duration_text(3725) == "1h 02m", (vn.duration_text(599), vn.duration_text(20)))
_pi = vn.printer_info({"print_stats": {"filament_used": 12.5}}, {"estimated_time": 60})
ok("... printer_info carries the filament used and the metadata", _pi["filament_used"] == 12.5 and _pi["metadata"] == {"estimated_time": 60}, _pi)

# 1.201.9: the slicer said 4 h, the print takes 3: the rule still goes out near the end
s = Sim(); s.info = {}; s.settings = {"notify": {"rules": [{"id": "r", "kind": "remaining", "value": 10, "on": True}]}}
s.step(); s.step(state="printing"); s.info = {"file": "a.gcode", "print_duration": 5400, "progress": 0.5, "metadata": {"estimated_time": 14400}}
s.step(); _early = list(s.log)
s.info.update(print_duration=10368, progress=0.96)  # 7 minutes from the end; the plain average said 37
s.step()
ok("1.201.9: «10 minutes left» goes out near the end of a print the slicer expected to be longer", _early == [] and s.log and s.log[-1][2] == "a: about 9 min left", (_early, s.log))

# 1.201.9: a Chinese colon with nothing after it goes
ok("1.201.9: «打印已开始：» with no file loses the colon; with one it keeps it", vn.fill("打印已开始：{file}", {}) == "打印已开始" and vn.fill("打印已开始：{file}", {"file": "a"}) == "打印已开始：a", vn.fill("打印已开始：{file}", {}))

# ---- 1.141.0: queue prints, announced automatic pauses, the local model's verdict alone
def step_file(s, file, ai=None, state="printing", dt=2.0):
    s.t += dt; s.state = state
    out = s.w.step(vn.Snapshot(klippy="ready", print_state=state, ai=ai, settings=s.settings, info={"file": file}), s.t)
    s.log += [(s.t, n.kind, n.text) for n in out]
    s.actions += [a.kind for a in s.w.take_actions()]
    return [n.kind for n in out]
s = Sim2(); s.settings = doc(autoPause=True, confirmations=1)
step_file(s, "a.gcode", state="standby"); step_file(s, "a.gcode", ai=verdict("k0", "CONTINUE"))
step_file(s, "a.gcode", ai=verdict("k1", "PAUSE")); s.w.report_action("pause", True)
step_file(s, "a.gcode", ai=verdict("k1", "PAUSE"), state="paused"); step_file(s, "a.gcode", ai=verdict("k1", "PAUSE"), dt=60)
s.actions.clear()
_out = step_file(s, "b.gcode", ai=verdict("k1", "PAUSE"))
ok("1.141.0: the queue starts the next file between two polls: 'Print completed' for the first", _out == ["complete"], (_out, s.log[-1:]))
step_file(s, "b.gcode", ai=verdict("k2", "PAUSE"), dt=200)
ok("... and the next print's first PAUSE verdict gets its automatic pause", s.actions == ["pause"], s.actions)
s = Sim2(); s.settings = doc(autoPause=True, confirmations=2)
step_file(s, "a.gcode", state="standby"); step_file(s, "a.gcode", ai=verdict("k0", "CONTINUE"))
step_file(s, "a.gcode", ai=verdict("k1", "PAUSE")); step_file(s, "b.gcode", ai=verdict("k1", "PAUSE")); step_file(s, "b.gcode", ai=verdict("k2", "PAUSE"))
ok("... one verdict of the first file and one of the next are not two in a row", s.actions == [], s.actions)

s = Sim2(); s.settings = doc(autoPause=True, confirmations=1); s.printing()
s.step(ai=verdict("p1", "PAUSE")); s.w.report_action("pause", False); s.step(ai=verdict("p1", "PAUSE"))
s.step(dt=100, ai=verdict("p2", "PAUSE")); s.w.report_action("pause", True)
s.step(state="paused", ai=verdict("p2", "PAUSE"))
ok("1.141.0: a pause that failed and then worked inside the quiet time is announced", [x[2] for x in s.log if x[1] == "ai_pause"][-1:] == [USER_TEXTS["ai_pause_auto"]], s.log)

def local(key, reason=None):
    return vn.AiVerdict(key=key, action="PAUSE", local=reason or "")
for _why, _acts in (("off", ["pause"]), ("unavailable", ["pause"]), (None, []), ("something else", [])):
    s = printing2(); s.settings = doc(autoPause=True, confirmations=1); s.step(ai=local("l1", _why))
    ok("1.141.0: the local model alone (online AI reason: %s): automatic pause %s" % (_why, "yes" if _acts else "no"), s.actions == _acts, s.actions)
s = printing2(); s.settings = doc(autoPause=True, confirmations=1); s.step(ai=local("l1", None))
ok("... a pause by the local model alone that may not act still sends the notice", [x[1] for x in s.log] == ["ai_pause"], s.log)
s = printing2(); s.settings = doc(autoPause=True, confirmations=2); s.step(ai=local("l1", None)); s.step(ai=verdict("o1", "PAUSE"))
ok("... and it does not count as a confirmation next to an online verdict", s.actions == [], s.actions)
s = printing2(); s.settings = doc(autoPause=True, confirmations=1); s.step(ai=verdict("o1", "PAUSE"))
ok("... an online verdict acts as before", s.actions == ["pause"], s.actions)
ok("... the notifier reads it from last_analysis: the reason, '' when it is missing, None for an online verdict",
   (vn.ai_local({"analysis": {"action": "PAUSE", "local_only": True, "local_reason": "off"}}), vn.ai_local({"analysis": {"action": "PAUSE"}}), vn.ai_local({"analysis": {"local_only": True}})) == ("off", None, ""))

import time as _time
_got = []
def _send(n):
    if "ntfy" not in n.sent_to: n.sent_to.add("ntfy"); _got.append(n.kind)
    if "fcm" not in n.sent_to: raise vn.SendError("down", retry=True)
_ob = vn.Outbox(_send, give_up_seconds=60.0); _ob.retry_first = 0.6; _ob.start()
_ob.put(vn.Notice("ai_pause", "first")); _time.sleep(0.2); _ob.put(vn.Notice("error", "second")); _time.sleep(0.4); _ob.stop.set()
ok("1.141.0: a notice that is being retried does not hold the next one back", _got[:2] == ["ai_pause", "error"], _got)
_tries = []
def _down(n): _tries.append(n.kind); raise vn.SendError("down", retry=True)
_ob = vn.Outbox(_down, give_up_seconds=60.0); _ob.retry_first = 30.0; _ob.start()
_ob.put(vn.Notice("complete", "third")); _time.sleep(0.3); _ob.stop.set(); _ob.thread.join(3)
ok("1.201.23: the service stops: a notice that waits for its retry gets one last try, and the sender ends", _tries == ["complete"] * 2 and not _ob.thread.is_alive(), _tries)

# ---- 1.157.0: the monitor is blind (no camera picture / Moonraker silent): one notice after a while, one when it sees again
def blind_step(s, blind, dt=5.0, state="printing"):
    s.t += dt
    out = s.w.step(vn.Snapshot(klippy="ready", print_state=state, monitor_blind=blind, settings=s.settings, info={"file": "a.gcode"}), s.t)
    s.log += [(s.t, n.kind, n.text) for n in out]
    return [n.kind for n in out]
def blind_for(s, seconds, blind=True, **kw):
    got = []
    for _ in range(int(seconds / 5)): got += blind_step(s, blind, **kw)
    return got
s = Sim2(); blind_step(s, False, state="standby"); blind_step(s, False)
ok("1.157.0: blind for less than the wait: no notice", blind_for(s, vn.BLIND_AFTER_S - 10) == [], s.log)
ok("... a short blindness that ends is not told, and its timer starts again", blind_for(s, 5, blind=False) == [] and blind_for(s, vn.BLIND_AFTER_S - 10) == [])
ok("... blind for the whole wait: one notice, in English", blind_for(s, 20) == ["monitor_blind"] and s.log[-1][2] == vn.MESSAGES["monitor_blind"], s.log)
ok("... no repeat while it stays blind", blind_for(s, 600) == [])
ok("... and one 'sees again' notice when it recovers, once", blind_step(s, False) == ["monitor_back"] and blind_for(s, 60, blind=False) == [])
s = Sim2(); blind_step(s, False, state="standby"); blind_step(s, False); blind_for(s, vn.BLIND_AFTER_S + 10)
ok("... a print that ends while blind: no 'sees again' later", blind_step(s, True, state="complete") == ["complete"] and blind_step(s, False, state="standby") == [])
s = Sim2(); blind_step(s, False, state="standby")
ok("... no notice when no print runs", blind_for(s, 400, state="standby") == [])
s = Sim2(); blind_step(s, False, state="standby"); blind_step(s, False); blind_for(s, vn.BLIND_AFTER_S - 10)
ok("... a backend that cannot be read (None) neither tells nor resets", blind_step(s, None) == [] and blind_for(s, 20) == ["monitor_blind"])
ok("... it never asks the printer to do anything", s.w.take_actions() == [])
s = Sim2(events={"monitor_blind": False}); blind_step(s, False, state="standby"); blind_step(s, False)
ok("... it can be switched off in notifier.json (events)", blind_for(s, vn.BLIND_AFTER_S + 20) == [], s.log)
ok("... both texts exist in every language, with no placeholder", all(text(l, k) and "{" not in text(l, k) for l in vn.LANGUAGES for k in ("monitor_blind", "monitor_back")))
_real = vn.http_json
try:
    for _text, _want in (("no picture from the camera", True), ("Moonraker does not answer", True), ("scanning", False)):
        vn.http_json = lambda *a, _t=_text, **k: (200, {"ok": True, "stats": {"status": _t}})
        ok("1.157.0: the notifier reads the backend's status '%s'" % _text, vn.PrinterReader(vn.DEFAULT_CONFIG)._read_blind() is _want)
    def _down(*a, **k): raise OSError("down")
    vn.http_json = _down
    ok("... None when the backend does not answer", vn.PrinterReader(vn.DEFAULT_CONFIG)._read_blind() is None)
finally:
    vn.http_json = _real

_report = json.load(open(os.path.join(_root, "tests", "ui", "fixtures", "verify-20261205-210649.json")))
# ---- 1.180.0: the phase correction plugin: a run ends, a profile stops fitting, the plugin breaks
def phase(finished=None, **kw):
    status = {"last_run": {"mode": "calibrate", "finished": finished, "ok": True} if finished else None, "profile_ok": True, "profile_problems": {}, "broken": None}
    status.update(kw)
    return status
def phase_step(s, status, change=None):
    s.t += 2.0
    out = s.w.step(vn.Snapshot(klippy="ready", print_state="standby", phase=status, phase_change=change, settings=s.settings), s.t)
    s.log += [(s.t, n.kind, n.text) for n in out]
    return [n.kind for n in out]
s = Sim()
ok("1.180.0: the first reading, with a run already finished, sends nothing", phase_step(s, phase(100.0)) == [] and phase_step(s, phase(100.0)) == [])
run = {"mode": "calibrate", "finished": 200.0, "ok": True, "report": "verify-1.json"}
ok("... a new 'finished' sends one phase_done with the figure", phase_step(s, phase(last_run=run), "\u221284 %") == ["phase_done"] and s.log[-1][2] == "Phase correction: calibration finished, motor vibration \u221284 %", s.log)
ok("... the same run again sends nothing", phase_step(s, phase(last_run=run), "\u221284 %") == [])
ok("... a calibration with no verify report: the plain text", phase_step(s, phase(last_run={"mode": "calibrate", "finished": 300.0, "ok": True})) == ["phase_done"] and s.log[-1][2] == vn.MESSAGES["phase_done"], s.log)
ok("... a failed run says why", phase_step(s, phase(last_run={"finished": 400.0, "ok": False, "error": "no accelerometer"})) == ["phase_done"] and s.log[-1][2] == "Phase correction: calibration failed: no accelerometer", s.log)
ok("... a stopped run says so", phase_step(s, phase(last_run={"finished": 500.0, "ok": False, "stopped": True})) == ["phase_done"] and s.log[-1][2] == vn.MESSAGES["phase_stopped"], s.log)
ok("... profile_ok true to false: one phase_off with the motor and the problem", phase_step(s, phase(last_run={"finished": 500.0, "stopped": True}, profile_ok=False, profile_problems={"stepper_y": ["mres 2->3"]})) == ["phase_off"] and s.log[-1][2] == "Phase correction switched off for stepper_y: mres 2->3", s.log)
ok("... and only once", phase_step(s, phase(last_run={"finished": 500.0, "stopped": True}, profile_ok=False, profile_problems={"stepper_y": ["mres 2->3"]})) == [])
ok("... broken from null to a text: one phase_off", phase_step(s, phase(last_run={"finished": 500.0, "stopped": True}, profile_ok=False, broken="stepper table missing")) == ["phase_off"] and s.log[-1][2] == "Phase correction switched off: stepper table missing", s.log)
n = len(s.log)
ok("... an answer without phase_correction sends nothing and keeps what it knew", phase_step(s, None) == [] and phase_step(s, phase(last_run={"finished": 500.0, "stopped": True}, profile_ok=False, broken="stepper table missing")) == [] and len(s.log) == n)
ok("1.180.0: a failed run with no reason has no dangling colon", phase_step(s, phase(last_run={"finished": 600.0, "ok": False})) == ["phase_done"] and s.log[-1][2] == "Phase correction: calibration failed", s.log)
ok("... a verification says «verification»: figure, plain, failed, stopped", [phase_step(s, phase(last_run={"mode": "verify", "finished": f, "ok": ok_, "stopped": st, "error": er}), ch) and s.log[-1][2] for f, ok_, st, er, ch in ((700.0, True, False, None, "\u22125 %"), (701.0, True, False, None, None), (702.0, False, False, "x", None), (703.0, False, True, None, None))] == ["Phase correction: verification finished, motor vibration \u22125 %", "Phase correction: verification finished", "Phase correction: verification failed: x", "Phase correction: verification stopped"], s.log[-4:])
s = Sim(); phase_step(s, phase(1.0))
ok("... profile_ok false with no problem named: the plain 'switched off', no dangling 'for'", phase_step(s, phase(1.0, profile_ok=False)) == ["phase_off"] and s.log[-1][2] == "Phase correction switched off", s.log)
ok("... a change that rounds to zero has no sign", vn.phase_change_text({"by_arm": {"on": {"m": {"disp_harm": {"total": {"change": 0.003}}}}}}) == "0 %")
# the reader: the report is fetched once per new "finished", from the config root, only for a verify file
_calls = []
def _fake(status_code, body):
    def f(url, *a, **k): _calls.append(url); return status_code, body
    return f
_old_http = vn.http_json
def _reading(reader, run, **kw): return reader._read_phase_change(dict({"last_run": run}, **kw))
try:
    vn.http_json = _fake(200, _report)
    rd = vn.PrinterReader(vn.DEFAULT_CONFIG)
    run1 = {"finished": 1.0, "report": "verify-a.json"}
    ok("1.180.0: reader: the first reading only records (no fetch)", _reading(rd, run1) is None and _calls == [])
    run2 = {"finished": 2.0, "report": "phase_correction/verify-b.json"}
    got = _reading(rd, run2)
    ok("... a new finished fetches the verify report from the config root's default folder", got and got.startswith("stepper_x") and _calls == [rd.moonraker + "/server/files/config/phase_correction/verify-b.json"], _calls)
    ok("... the same finished again: no second fetch, same figure", _reading(rd, run2) == got and len(_calls) == 1)
    del _calls[:]
    ok("... a calibration report is not fetched", _reading(rd, {"finished": 3.0, "report": "calibration-c.json"}) is None and _calls == [])
    ok("... results_root and results_path are used", _reading(rd, {"finished": 4.0, "report": "verify-d.json"}, results_root="gcodes", results_path="my dir/pc") and _calls == [rd.moonraker + "/server/files/gcodes/my%20dir/pc/verify-d.json"], _calls)
    vn.http_json = _fake(404, {})
    ok("... a 404 gives no figure (the plain text)", _reading(rd, {"finished": 5.0, "report": "verify-e.json"}) is None)
finally:
    vn.http_json = _old_http
s = Sim(events={"phase_done": False})
phase_step(s, phase(1.0))
ok("... both events have a switch, on by default: phase_done off says nothing, phase_off still goes", phase_step(s, phase(2.0, profile_ok=False)) == ["phase_off"] and vn.DEFAULT_CONFIG["events"]["phase_done"] is True and vn.DEFAULT_CONFIG["events"]["phase_off"] is True)
ok("... the figure is read from the verify report, each motor named when there are several", vn.phase_change_text(_report).startswith("stepper_x \u221286 %, stepper_y") and vn.phase_change_text({"by_arm": {"on": {"stepper_x": {"disp_harm": {"total": {"change": -0.84}}}}}}) == "\u221284 %" and vn.phase_change_text({}) is None)
ok("... the texts exist in every language", all(l == "en" or text(l, k) != vn.MESSAGES[k] for l in vn.LANGUAGES for k in ("phase_done", "phase_done_change", "phase_failed", "phase_stopped", "phase_off", "phase_broken", "phase_verify_done", "phase_verify_change", "phase_verify_failed", "phase_verify_stopped")))

# 1.175.0: server.json next to notifier.json (install.sh --moonraker / --instance --port) gives the default addresses
import tempfile as _tf
_d = _tf.mkdtemp()
json.dump({"moonraker_url": "http://192.168.1.50:7125", "port": 8086}, open(os.path.join(_d, "server.json"), "w"))
_c = vn.load_config(os.path.join(_d, "notifier.json"))
ok("1.175.0: server.json gives Moonraker's address and the backend's port", (_c["moonraker_url"], _c["brain_url"]) == ("http://192.168.1.50:7125", "http://127.0.0.1:8086"), _c["moonraker_url"])
json.dump({"moonraker_url": "http://127.0.0.1:7777"}, open(os.path.join(_d, "notifier.json"), "w"))
_c = vn.load_config(os.path.join(_d, "notifier.json"))
ok("... an address written in notifier.json wins", _c["moonraker_url"] == "http://127.0.0.1:7777" and _c["brain_url"] == "http://127.0.0.1:8086", _c["moonraker_url"])
_c = vn.load_config(os.path.join(_tf.mkdtemp(), "notifier.json"))
ok("... no server.json: the addresses of always", (_c["moonraker_url"], _c["brain_url"]) == ("http://127.0.0.1:7125", "http://127.0.0.1:8085"))

# ---- 1.198.13: a damaged notifier.json, failed actions of any kind, a late cancel, a verdict made during a restart
_d = _tf.mkdtemp()
open(os.path.join(_d, "notifier.json"), "w").write('{"ntfy": {')
_c = vn.load_config(os.path.join(_d, "notifier.json"), strict=False)
try:
    vn.load_config(os.path.join(_d, "notifier.json")); _strict = False
except ValueError:
    _strict = True
ok("1.198.13: a damaged notifier.json: the running service starts with the defaults, --check still says no", _c["poll_seconds"] == vn.DEFAULT_CONFIG["poll_seconds"] and _strict)

import http.client as _hc
s = Sim2(); s.settings = doc(autoCancel=True, confirmations=1); s.printing()
s.step(ai=verdict("c1", "CANCEL")); s.w.report_action("cancel", None); s.step()
s.step(ai=verdict("c2", "CANCEL"))
ok("1.198.13: a cancel that timed out is not sent again while the state still says printing, and the person is told", s.actions == ["cancel"] and "ai_cancel" in [x[1] for x in s.log], (s.actions, s.log))
s = Sim2(); s.settings = doc(autoCancel=True, confirmations=2); s.printing()
s.step(ai=verdict("c1", "CANCEL")); s.step(ai=verdict("c2", "CANCEL")); s.w.report_action("cancel", False); s.step()
s.step(ai=verdict("c3", "CANCEL"))
ok("... a cancel that failed needs fresh verdicts: one is not enough after it", s.actions == ["cancel"], s.actions)

for _action, _acts, _notified in (("PAUSE", [], ["ai_pause"]), ("CONTINUE", [], [])):
    s = Sim2(); s.settings = doc(autoPause=True, confirmations=1); s.step(); s.step(state="printing")
    _v = vn.AiVerdict(key="r0", action=_action, age=20.0)
    ok("1.198.13: the first verdict after a start, %s, 20 s old: %s, never acted on" % (_action, "notified" if _notified else "nothing"), (s.step(ai=_v), s.actions) == (_notified, _acts), s.log)
s = Sim2(); s.settings = doc(autoPause=True, confirmations=1); s.step(); s.step(state="printing")
ok("... one that is old is not told", s.step(ai=vn.AiVerdict(key="r0", action="PAUSE", age=600.0)) == [])
_now = _time.time()
ok("... the backend's timestamp gives the age", abs(vn.ai_age({"timestamp": _time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime(_now - 30))}) - 30) < 3 and vn.ai_age({}) is None)

# ---- 1.198.13 fix round: an answer that did not come is unknown, the print's state decides
s = Sim2(); s.settings = doc(autoCancel=True, confirmations=1); s.printing()
s.step(ai=verdict("u1", "CANCEL")); s.w.report_action("cancel", None)
_quiet = s.step()
_la = s.w.last_action
s.step(state="cancelled"); _done = s.step()
ok("1.198.13: a timeout says nothing at once; when the print then cancels it is the success notice, not 'failed'",
   _quiet == [] and _la is None and "ai_cancel" in [x[1] for x in s.log] and s.w.last_action["ok"] is True and "Serious" not in "" and s.log[-1][2] == USER_TEXTS["ai_cancel_auto"], (_quiet, _la, s.log[-2:]))
s = Sim2(); s.settings = doc(autoCancel=True, confirmations=1); s.printing()
s.step(ai=verdict("u1", "CANCEL")); s.w.report_action("cancel", None)
s.step(); _early = s.step(dt=60); _late = s.step(dt=70); _again = s.step(dt=10)
ok("... still printing after the 120 s grace: 'failed' once, last_action not ok", _early == [] and _late == ["ai_cancel"] and _again == [] and s.w.last_action["ok"] is False and s.log[-1][2] != USER_TEXTS["ai_cancel_auto"], (_early, _late, _again))
_got2 = []; _stop2 = threading.Event(); _snaps = [vn.Snapshot(klippy="ready", print_state="standby", settings=doc(autoPause=True)), vn.Snapshot(klippy="ready", print_state="printing", settings=doc(autoPause=True)), vn.Snapshot(klippy="ready", print_state="printing", settings=doc(autoPause=True), ai=verdict("a", "CONTINUE")), vn.Snapshot(klippy="ready", print_state="printing", settings=doc(autoPause=True), ai=verdict("b", "PAUSE"))]
_real = (vn.PrinterReader.snapshot, vn.PrinterReader.act)
vn.PrinterReader.snapshot = lambda self, now: _snaps.pop(0) if len(_snaps) > 1 else _snaps[0]
vn.PrinterReader.act = lambda self, kind: (_ for _ in ()).throw(_hc.IncompleteRead(b""))
_watchers = []
_oldW = vn.Watcher
class _W(_oldW):
    def __init__(self, c): super().__init__(c); _watchers.append(self)
vn.Watcher = _W
_t = threading.Thread(target=lambda: vn.run(cfg(poll_seconds=0.2), False, _stop2, outbox_sender=lambda n: _got2.append(n.kind)), daemon=True); _t.start()
_time.sleep(3); _stop2.set(); _t.join(5); vn.Watcher = _oldW; vn.PrinterReader.snapshot, vn.PrinterReader.act = _real
ok("... an IncompleteRead from act takes the same unknown path: no notice at once, a pending action", _got2 == [] and "pause" in _watchers[0].pending_action, (_got2, _watchers[0].pending_action))
_future = _time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime(_time.time() + 3600))
s = Sim2(); s.settings = doc(autoPause=True, confirmations=1); s.step(); s.step(state="printing")
ok("... a verdict stamped an hour ahead (a clock stepped back) is not fresh: no notice", s.step(ai=vn.AiVerdict(key="f", action="PAUSE", age=vn.ai_age({"timestamp": _future}))) == [])

print("\nFAILED: %d %s" % (len(FAILS), FAILS) if FAILS else "\nALL PASS")
sys.exit(1 if FAILS else 0)
