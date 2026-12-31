#!/usr/bin/env python3
"""Backend tests: Folders, printer functions, notifications, snapshot address, more printers, web server and the rest.

    python3 test_services.py [--quick]
"""
from brain import *  # noqa: F401,F403
import re

sys.path.insert(0, os.path.join(ROOT, "backend"))
import recorder as _rec  # noqa: E402
import monitor_core as _core  # noqa: E402

print("== 1.17.0: any user, any folders (phase 5a)")
import printer_paths as _pp  # noqa: E402
_proot = tmp()
for _d in ("cfg", "lg"):
    os.makedirs(os.path.join(_proot, _d), exist_ok=True)
open(os.path.join(_proot, "lg", "klippy.log"), "w").write("Klipper state: Ready\n")
open(os.path.join(_proot, "cfg", "macros.cfg"), "w").write("[gcode_macro MY_PARK]\ngcode:\n  G28\n")
_pp.forget()
fake.state["roots"] = {"config": os.path.join(_proot, "cfg"), "logs": os.path.join(_proot, "lg"), "gcodes": os.path.join(_proot, "gc")}
_pb = load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": False}})
_pbc = _pb.app.test_client()
check("the folders come from Moonraker (its file roots), whatever the user", _pb._config_dir() == os.path.join(_proot, "cfg") and _pb._logs_dir() == os.path.join(_proot, "lg")
      and _pp.shaketune_dirs(_pb.MOONRAKER_URL, _pb.requests)[0] == os.path.join(_proot, "cfg", "shaketune"), (_pb._config_dir(), _pb._logs_dir()))
_mj = _pbc.get("/api/macros/list").get_json()
check("the macros of the files of that folder are listed (review 1.116)", _mj["ok"] and [m["name"] for m in _mj["macros"]] == ["MY_PARK"]
      and _mj["macros"][0]["file"] == "macros.cfg" and _mj["macros"][0]["source"] == "filesystem", _mj)
_lj = _pbc.get("/api/logs/list").get_json()
check("the logs page lists the logs of that folder", _lj.get("dir") == os.path.join(_proot, "lg") and [f["name"] for f in _lj["files"]] == ["klippy.log"], _lj)
_codes = {n: _pbc.get("/api/logs/download", query_string={"file": n}).status_code
          for n in ("klippy.log", "../cfg/macros.cfg", "..\\cfg\\macros.cfg", os.path.join(_proot, "cfg", "macros.cfg"), "..", "")}
check("1.132.1: a log downloads; a path out of the logs folder (the config, the AI keys next to it) never does",
      _codes == {"klippy.log": 200, "../cfg/macros.cfg": 400, "..\\cfg\\macros.cfg": 400, os.path.join(_proot, "cfg", "macros.cfg"): 400, "..": 400, "": 400}, _codes)
_pp.forget()
fake.state["roots"] = None
_home = tmp()
os.makedirs(os.path.join(_home, "klipper_config"))
_old_home = os.environ.get("HOME")
os.environ["HOME"] = _home
check("Moonraker not answering: the usual places in the user's home (also the old ~/klipper_config)", _pp.config_dir() == os.path.join(_home, "klipper_config")
      and _pp.logs_dir() == os.path.join(_home, "printer_data", "logs"))
_pdb = os.path.join(tmp(), "pd-b")
os.makedirs(os.path.join(_pdb, "config"))
os.makedirs(os.path.join(_home, "printer_data", "config"))
check("1.175.0: Moonraker not answering: a second printer's KlippEye takes the config and logs next to its own data folder, never the first printer's",
      _pp.config_dir(data_dir=os.path.join(_pdb, "klippeye")) == os.path.join(_pdb, "config") and _pp.logs_dir(data_dir=os.path.join(_pdb, "klippeye")) == os.path.join(_pdb, "logs")
      and _pp.config_dir(data_dir=os.path.join(_home, "printer_data", "klippeye")) == os.path.join(_home, "printer_data", "config"), _pp.config_dir(data_dir=os.path.join(_pdb, "klippeye")))
if _old_home is not None:
    os.environ["HOME"] = _old_home
_pp.forget()

print("== 1.18.0: printer functions (phase 5b): KlippEye's own macros")
_cfgdir = tmp()
os.makedirs(_cfgdir, exist_ok=True)
_PRINTER_CFG = "[include macros.cfg]\n[printer]\nkinematics: corexy\n\n#*# <---------------------- SAVE_CONFIG ---------------------->\n#*# DO NOT EDIT THIS BLOCK OR BELOW.\n#*#\n#*# [probe]\n#*# z_offset = 1.2\n"
open(os.path.join(_cfgdir, "printer.cfg"), "w").write(_PRINTER_CFG)
_pp.forget()
fake.state["roots"] = {"config": _cfgdir, "logs": _cfgdir}
fake.state["commands"] = ["G28", "M600", "PARK", "FILAMENT_CHANGE_STATE1"]
_dm = tmp()
_mb = load_brain(NEW_BRAIN, _dm, fake, brain_json={"values": {"enabled": False}})
_mc = _mb.app.test_client()
j = _mc.get("/api/printer-macros").get_json()
check("nothing made yet: no macros, not included", j["ok"] and j["macros"] == {} and j["wraps"] == [] and j["included"] is False and j["file"] == os.path.join(_cfgdir, "klippeye_macros.cfg"), j)
t = _mc.get("/api/printer-macros/template?kind=park").get_json()
check("template: KLIPPEYE_PARK, homes if needed, uses Klipper's travel (no fixed size)", t["name"] == "KLIPPEYE_PARK" and "axis_maximum" in t["text"] and "G28" in t["text"] and "[gcode_macro KLIPPEYE_PARK]" in t["text"])
check("template: unknown function -> 400", _mc.get("/api/printer-macros/template?kind=coffee").status_code == 400)
r = _mc.post("/api/printer-macros/macro", json={"name": "KLIPPEYE_PARK", "text": t["text"]})
cfg_now = open(os.path.join(_cfgdir, "printer.cfg")).read()
check("create: klippeye_macros.cfg written, [include] added BEFORE the SAVE_CONFIG block, the rest untouched", r.status_code == 200 and r.get_json()["restart_needed"] and r.get_json()["include_added"]
      and "[gcode_macro KLIPPEYE_PARK]" in open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read()
      and cfg_now.index("[include klippeye_macros.cfg]") < cfg_now.index("#*# <----") and cfg_now.startswith("[include macros.cfg]\n[printer]\nkinematics: corexy\n")
      and cfg_now.endswith(_PRINTER_CFG[_PRINTER_CFG.index("#*# <----"):]), cfg_now)
check("... a backup of printer.cfg in the data folder", any(n.startswith("printer.cfg.") for n in os.listdir(os.path.join(_dm, "backups"))))
_mc.post("/api/printer-macros/macro", json={"name": "KLIPPEYE_PARK", "text": t["text"].replace("variable_lift: 10", "variable_lift: 20")})
check("saved again: the include is not added twice", open(os.path.join(_cfgdir, "printer.cfg")).read().count("[include klippeye_macros.cfg]") == 1
      and "variable_lift: 20" in open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read())
set_cookie(_mc, "klippeye_lang", "it")
r = _mc.post("/api/printer-macros/macro", json={"name": "PARK", "text": "[gcode_macro PARK]\ngcode:\n  G28\n"})
check("a name that already exists in the printer is refused (it would silently replace the person's macro), in Italian", r.status_code == 400 and "esiste già" in r.get_json()["error"], r.get_json())
r = _mc.post("/api/printer-macros/macro", json={"name": "X1", "text": "[printer]\nmax_velocity: 9999\n[gcode_macro X1]\ngcode:\n"})
check("only [gcode_macro] sections can be saved (not [printer], not [include])", r.status_code == 400 and "gcode_macro" in r.get_json()["error"], r.get_json())
r = _mc.post("/api/printer-macros/wraps", json={"names": ["M600", "NOT_THERE"]})
check("an announcer for a macro the printer does not have is refused (Klipper would not start)", r.status_code == 400 and "NOT_THERE" in r.get_json()["error"] and "Klipper non partirebbe" in r.get_json()["error"], r.get_json())
delete_cookie(_mc, "klippeye_lang")
r = _mc.post("/api/printer-macros/wraps", json={"names": ["m600", "FILAMENT_CHANGE_STATE1"]})
_file = open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read()
check("announcers: a wrapper per macro, with rename_existing, the KlippEye line, then the original with its parameters", r.status_code == 200 and r.get_json()["wraps"] == ["M600", "FILAMENT_CHANGE_STATE1"]
      and "[gcode_macro M600]\nrename_existing: KLIPPEYE_ORIGINAL_M600" in _file and '{action_respond_info("KlippEye: filament change (M600)")}' in _file and "KLIPPEYE_ORIGINAL_M600 {rawparams}" in _file, _file[-500:])
check("1.201.7: the wrapper needs no [respond]: no RESPOND in the file", "RESPOND" not in _file, _file)
_notifier_tag = re.search(r'^FILAMENT_TAG = "([^"]+)"', open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "notifier", "klippeye_notifier.py")).read(), re.M).group(1)
check("... and the notifier still knows the line it writes", _notifier_tag.lower() in "// klippeye: filament change (m600)" and _notifier_tag in _file, _notifier_tag)
fake.state["commands"] = "down"
r = _mc.post("/api/printer-macros/wraps", json={"names": ["M600", "PARK"]})
check("Klipper not answering: announcers are not added (they could not be checked)", r.status_code == 400 and "Klipper" in r.get_json()["error"])
fake.state["commands"] = ["G28", "M600"]
check("after a restart of the backend the macros are still known", load_brain(NEW_BRAIN, _dm, fake, brain_json={"values": {"enabled": False}}).printer_macros_store.summary()["wraps"] == ["M600", "FILAMENT_CHANGE_STATE1"])
# 1.143.0: a macro of the person's own cannot be wrapped (Klipper merges two sections of one name and refuses to start)
open(os.path.join(_cfgdir, "macros.cfg"), "w").write("[gcode_macro M600]\ngcode:\n  PAUSE\n")
set_cookie(_mc, "klippeye_lang", "it")
r = _mc.post("/api/printer-macros/wraps", json={"names": ["M600", "FILAMENT_CHANGE_STATE1"]})
check("1.143.0: a macro of the person's own (M600 in macros.cfg) is refused as an announcer, in Italian", r.status_code == 400 and "M600" in r.get_json()["error"] and "action_respond_info" in r.get_json()["error"], r.get_json())
delete_cookie(_mc, "klippeye_lang")
fake.state["commands"] = "down"
r = _mc.post("/api/printer-macros/wraps", json={"names": ["FILAMENT_CHANGE_STATE1"]})
_file = open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read()
check("1.143.0: taking an announcer away works even when Klipper does not start, and heals a file that stopped it", r.status_code == 200 and "[gcode_macro M600]" not in _file and "[gcode_macro FILAMENT_CHANGE_STATE1]" in _file, (r.get_json(), _file[-300:]))
fake.state["commands"] = ["G28", "M600"]
os.remove(os.path.join(_cfgdir, "macros.cfg"))
_mc.post("/api/printer-macros/wraps", json={"names": ["m600", "FILAMENT_CHANGE_STATE1"]})
r = _mc.post("/api/printer-macros/wraps", json={"names": []})
check("announcers removed: the wrappers leave the file, the created macro stays", "rename_existing" not in open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read() and "KLIPPEYE_PARK" in open(os.path.join(_cfgdir, "klippeye_macros.cfg")).read())
_mb.camera_cal.gcode = lambda script, timeout: _sent.append(script)
_sent = []
_mb.camera_cal._idle_was = 900
_r = _mc.post("/api/camera/calibration/leave")
check("1.201.7: leaving the calibration page puts the printer's idle timeout back", _r.status_code == 200 and _sent == ["SET_IDLE_TIMEOUT TIMEOUT=900"] and _mb.camera_cal._idle_timer is None, (_r.get_json(), _sent))
_lk = tmp()
os.makedirs(os.path.join(_lk, "repo"))
os.makedirs(os.path.join(_lk, "config"))
open(os.path.join(_lk, "repo", "printer.cfg"), "w").write("[printer]\nkinematics: corexy\n")
os.symlink(os.path.join(_lk, "repo", "printer.cfg"), os.path.join(_lk, "config", "printer.cfg"))
_mb.printer_macros.PrinterMacros(tmp(), lambda: os.path.join(_lk, "config"), lambda: []).set_macro("KLIPPEYE_PARK", t["text"])
# 1.198.12: after a restart Klipper knows the helper section of a saved macro; saving that macro again is not «already exists»
_hm = "[gcode_macro KLIPPEYE_PARK]\ngcode:\n  _KLIPPEYE_HELPER\n\n[gcode_macro _KLIPPEYE_HELPER]\ngcode:\n  G28\n"
_hms = _mb.printer_macros.PrinterMacros(tmp(), lambda: os.path.join(_lk, "config"), lambda: _hknown)
_hknown = []
_hms.set_macro("KLIPPEYE_PARK", _hm)
_hknown += ["KLIPPEYE_PARK", "_KLIPPEYE_HELPER"]
try:
    _hms.set_macro("KLIPPEYE_PARK", _hm.replace("G28", "G28 X"))
    _again = True
except _mb.printer_macros.MacroError as _e:
    _again = str(_e)
check("1.198.12: a KlippEye macro with a helper section can be saved again once Klipper knows both", _again is True, _again)
try:
    _hms.set_macro("KLIPPEYE_B", "[gcode_macro KLIPPEYE_B]\ngcode:\n  G28\n\n[gcode_macro _KLIPPEYE_HELPER]\ngcode:\n  G28\n")
    _dup = False
except _mb.printer_macros.MacroError:
    _dup = True
check("1.198.12: ... but another macro cannot claim that helper (Klipper would not start with it twice)", _dup)
check("1.143.0: printer.cfg kept as a link into a config repository stays a link and the repository's file gets the include",
      os.path.islink(os.path.join(_lk, "config", "printer.cfg")) and "klippeye_macros" in open(os.path.join(_lk, "repo", "printer.cfg")).read())
# 1.209.0: pause at a layer: one of its macros takes the place of a command of Klipper (rename_existing)
_lp = _mb.printer_macros.PrinterMacros(tmp(), lambda: os.path.join(_lk, "config"), lambda: _lpknown)
_lpknown = ["G28", "SET_PRINT_STATS_INFO", "M117"]
_lpname, _lptext = _mb.printer_macros.template("layer_pause")


def _refused(work):
    try:
        work()
        return ""
    except _mb.printer_macros.MacroError as _e:
        _text = str(_e)
        for _k, _v in _e.values.items():
            _text = _text.replace("{%s}" % _k, str(_v))
        return _text


_got = _refused(lambda: _lp.set_macro(_lpname, _lptext))
check("1.209.0: the layer pause is saved though Klipper has SET_PRINT_STATS_INFO", _got == "" and "SET_PRINT_STATS_INFO_BASE" in _lp.render(), _got)
_lpknown += ["SET_PAUSE_AT_LAYER", "SET_PAUSE_NEXT_LAYER", "SET_PRINT_STATS_INFO_BASE"]
_got = _refused(lambda: _lp.set_macro(_lpname, _lptext))
check("... and saved again once Klipper knows all four", _got == "", _got)
open(os.path.join(_lk, "config", "mine.cfg"), "w").write("[gcode_macro set_print_stats_info]\nrename_existing: _MINE\ngcode:\n  _MINE {rawparams}\n")
_got = _refused(lambda: _lp.set_macro(_lpname, _lptext))
check("... never over a [gcode_macro SET_PRINT_STATS_INFO] of the person's own", "SET_PRINT_STATS_INFO" in _got, _got)
check("1.212.0: ... and the words say which file it is in and what to do, not to choose another name", "mine.cfg" in _got and "remove" in _got and "another name" not in _got, _got)
os.remove(os.path.join(_lk, "config", "mine.cfg"))
_got = _refused(lambda: _lp.set_macro("M117", "[gcode_macro M117]\ngcode:\n  G28\n"))
check("... a plain section named like a command of Klipper is still refused", "already exists" in _got, _got)
_old = _mb.printer_macros.PrinterMacros(tmp(), lambda: os.path.join(_lk, "config"), lambda: ["G28", "M117"])
_got = _refused(lambda: _old.set_macro(_lpname, _lptext))
check("... on a Klipper without SET_PRINT_STATS_INFO nothing is written: it would not start", "not a command of your printer" in _got and "SET_PRINT_STATS_INFO" in _got and _old.macros == {}, _got)
_got = _refused(lambda: _old.set_macro("M600", "[gcode_macro M600]\nrename_existing: M600_BASE\ngcode:\n  M600_BASE\n"))
check("... a G or M code, which Klipper does not list, can still be wrapped", _got == "", _got)
_pp.forget()
fake.state["roots"] = None
fake.state["commands"] = None

print("== 1.19.0: AI monitor reorganised")
_ro = os.path.join(tmp(), "recordings")
_r1 = _rec.Recorder(_ro, _core.cv2, "1.19.0")
_r1.configure(True, 500)
_r1.observe("printing", "cut.gcode", 9000.0, {})
for _i in range(3):
    _r1.add_frame(fakes.frame(EDGE), 9000.0 + _i * 3, {"score": None, "trig": False})
_sid = _r1.session["id"]
# the power goes: no close. At the next start the recording is closed at its last picture
_r2 = _rec.Recorder(_ro, _core.cv2, "1.19.0")
_s = _r2.load(_sid)
check("a recording left open by a power cut is closed at the next start (no more 'recording' for ever)", _s["ended"] == 9006.0 and _s["end_state"].startswith("interrupted") and _s["frames"] == 3, _s)
_spec = {c["key"]: c for c in load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": False}}).monitor_config.CONFIG_SPEC}["ai_min_confidence"]
check("one confidence threshold, up to 95 (100 let no failure through); 1.207.0: 0, from the factory, is the one measured for the service", _spec["min"] == 0 and _spec["max"] == 95 and _spec["default"] == 0)
_dk = tmp()
_bk = load_brain(NEW_BRAIN, _dk, fake, brain_json={"values": {"enabled": False}})
_ck = _bk.app.test_client()
_ck.post("/api/ai/config", json={"key": {"provider": "groq", "api_key": "gsk_" + "x" * 40}})
_usable = lambda: (lambda g: g["logs"]["usable"] or g["monitor"]["usable"])(_ck.get("/api/ai/config").get_json())
_was = _usable()
r = _ck.post("/api/ai/config", json={"key": {"provider": "groq", "delete": True}})
check("the AI key can be deleted from the dashboard", _was is True and r.status_code == 200 and _usable() is False)

print("== 1.20.0: notifications without Firebase (ntfy)")
import threading as _th
from http.server import BaseHTTPRequestHandler as _BH, ThreadingHTTPServer as _TS
_ntfy_got = []
class _Ntfy(_BH):
    def log_message(self, *a): pass
    def do_POST(self):
        _ntfy_got.append(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()))
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"id":"1"}')
_ns = _TS(("127.0.0.1", 0), _Ntfy); _th.Thread(target=_ns.serve_forever, daemon=True).start()
_dn = tmp()
_bn = load_brain(NEW_BRAIN, _dn, fake, brain_json={"values": {"enabled": False}})
_cn = _bn.app.test_client()
j = _cn.get("/api/notifications/channels").get_json()
check("no notifier.json yet: ntfy off, Firebase off, the command that installs the service", j["ok"] and j["ntfy"]["enabled"] is False and j["ntfy"]["topic"] == "" and j["firebase"]["on"] is False and j["install_command"].endswith("scripts/install.sh"), j)
r = _cn.post("/api/notifications/ntfy", json={"enabled": True, "click": "http://192.168.1.50:8085/"})
j = r.get_json()
_topic = j["ntfy"]["topic"]
check("ntfy turned on: a private random topic, on ntfy.sh, and the link that subscribes the ntfy app", r.status_code == 200 and j["ntfy"]["enabled"] and _topic.startswith("klippeye-") and len(_topic) == 25
      and j["ntfy"]["server"] == "https://ntfy.sh" and j["ntfy"]["link"] == "ntfy://ntfy.sh/%s?display=KlippEye" % _topic, j)
_file = json.load(open(os.path.join(_dn, "notifier.json")))
check("... written into notifier.json for the service, readable only by its user", _file["ntfy"]["topic"] == _topic and _file["ntfy"]["enabled"] is True and _file["ntfy"]["click"] == "http://192.168.1.50:8085/" and (os.stat(os.path.join(_dn, "notifier.json")).st_mode & 0o077) == 0, _file)
check("two installations never get the same topic", _cn.post("/api/notifications/ntfy", json={"new_topic": True}).get_json()["ntfy"]["topic"] not in (_topic, ""))
json.dump(dict(json.load(open(os.path.join(_dn, "notifier.json"))), topic="my-firebase-topic", title="Voron"), open(os.path.join(_dn, "notifier.json"), "w"))
r = _cn.post("/api/notifications/ntfy", json={"enabled": False})
_file = json.load(open(os.path.join(_dn, "notifier.json")))
check("turned off: the topic stays (the phone does not need pairing again), the other entries of the file are kept", _file["ntfy"]["enabled"] is False and _file["ntfy"]["topic"] and _file["topic"] == "my-firebase-topic" and _file["title"] == "Voron" and r.get_json()["firebase"]["topic_set"] is True and r.get_json()["firebase"]["on"] is False, _file)
set_cookie(_cn, "klippeye_lang", "it")
r = _cn.post("/api/notifications/ntfy", json={"server": "ftp://x"})
check("a server address that is not http(s) is refused, in Italian", r.status_code == 400 and "http://" in r.get_json()["error"] and r.get_json()["error"] != "the server address must start with http:// or https://", r.get_json())
delete_cookie(_cn, "klippeye_lang")
r = _cn.post("/api/notifications/ntfy", json={"enabled": True, "server": "http://127.0.0.1:%d/" % _ns.server_address[1], "token": "tk_abc"})
j = r.get_json()
check("a server of your own (http): the link asks the app for http, the token is never sent back", j["ntfy"]["server"] == "http://127.0.0.1:%d" % _ns.server_address[1] and j["ntfy"]["link"].endswith("&secure=false") and j["ntfy"]["has_token"] is True and "tk_abc" not in json.dumps(j), j)
r = _cn.post("/api/notifications/test")
j = r.get_json()
check("test notification: sent by the notification service's own code through ntfy (Firebase without its key: not tried)", r.status_code == 200 and [(x["channel"], x["ok"]) for x in j["results"]] == [("ntfy", True)] and _ntfy_got and _ntfy_got[-1]["topic"] == json.load(open(os.path.join(_dn, "notifier.json")))["ntfy"]["topic"], (j, _ntfy_got))
open(os.path.join(_dn, "notifier.json"), "w").write("{broken")
r = _cn.post("/api/notifications/ntfy", json={"enabled": True})
check("a damaged notifier.json is not overwritten: the dashboard says so", r.status_code == 400 and "damaged" in r.get_json()["error"] and open(os.path.join(_dn, "notifier.json")).read() == "{broken", r.get_json())
_ns.shutdown()

print("== 1.21.0: the KlippEye app receives by itself (phase 5d)")
_da = tmp()
_ba = load_brain(NEW_BRAIN, _da, fake, brain_json={"values": {"enabled": False}})
_ca = _ba.app.test_client()
j = _ca.get("/api/notifications/app").get_json()
check("app: nothing set up -> no ntfy, no Firebase topic", j["ok"] and j["ntfy"] is None and j["firebaseTopic"] == "", j)
_ca.post("/api/notifications/ntfy", json={"enabled": True, "server": "https://ntfy.example.org", "token": "tk_x"})
j = _ca.get("/api/notifications/app").get_json()
check("app: ntfy on -> server, topic and token (the app listens by itself)", j["ntfy"]["server"] == "https://ntfy.example.org" and j["ntfy"]["topic"].startswith("klippeye-") and j["ntfy"]["token"] == "tk_x" and j["firebaseTopic"] == "", j)
_cfg = json.load(open(os.path.join(_da, "notifier.json")))
json.dump(dict(_cfg, topic="vzbot-pp3zt27qxb49fw3fsbvv"), open(os.path.join(_da, "notifier.json"), "w"))
j = _ca.get("/api/notifications/app").get_json()
check("app: a Firebase topic without the Firebase key on this Raspberry is never given (Firebase is the maintainer's only)", j["firebaseTopic"] == "", j)
open(os.path.join(_da, "service-account.json"), "w").write("{}")
j = _ca.get("/api/notifications/app").get_json()
_saved = json.load(open(os.path.join(_da, "notifier.json")))
check("app: with the key, the old PUBLIC topic is replaced by a secret one, saved for the notification service", j["firebaseTopic"].startswith("klippeye-fb-") and len(j["firebaseTopic"]) == 28 and _saved["topic"] == j["firebaseTopic"] and _saved["ntfy"]["token"] == "tk_x", (j, _saved))
check("... and stays the same the next time", _ca.get("/api/notifications/app").get_json()["firebaseTopic"] == j["firebaseTopic"])

print("== 1.171.0: Telegram, Discord, e-mail, Pushover, Gotify")
_svc_got = []
class _Svc(_BH):
    def log_message(self, *a): pass
    def do_POST(self):
        _svc_got.append((self.path, self.headers.get("X-Gotify-Key"), self.rfile.read(int(self.headers.get("Content-Length") or 0))))
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"id":1}')
_ss = _TS(("127.0.0.1", 0), _Svc); _th.Thread(target=_ss.serve_forever, daemon=True).start()
_sb = "http://127.0.0.1:%d" % _ss.server_address[1]
_ds = tmp()
_cs9 = load_brain(NEW_BRAIN, _ds, fake, brain_json={"values": {"enabled": False}}).app.test_client()
j = _cs9.get("/api/notifications/channels").get_json()
check("1.171.0: no notifier.json: every other service off, nothing filled in", all(j["services"][n]["on"] is False for n in ("telegram", "discord", "email", "pushover", "gotify")) and j["services"]["telegram"]["token"] == "", j.get("services"))
r = _cs9.post("/api/notifications/service/telegram", json={"token": "123456:ABC-def_ghi", "chat_id": "-100200"})
j = r.get_json()
check("... Telegram saved: on, the chat shown, the bot token only as «set»", r.status_code == 200 and j["services"]["telegram"] == {"token": "set", "chat_id": "-100200", "on": True} and "ABC-def" not in r.get_data(as_text=True), j)
r = _cs9.get("/api/notifications/channels")
check("... a GET never gives the token back", r.get_json()["services"]["telegram"]["token"] == "set" and "ABC-def" not in r.get_data(as_text=True))
_file = json.load(open(os.path.join(_ds, "notifier.json")))
check("... written into notifier.json for the service, readable only by its user", _file["telegram"] == {"token": "123456:ABC-def_ghi", "chat_id": "-100200"} and (os.stat(os.path.join(_ds, "notifier.json")).st_mode & 0o077) == 0, _file)
_cs9.post("/api/notifications/service/telegram", json={"token": "set", "chat_id": "-100300"})
check("... saving the form again with «set» keeps the token", json.load(open(os.path.join(_ds, "notifier.json")))["telegram"] == {"token": "123456:ABC-def_ghi", "chat_id": "-100300"})
r = _cs9.post("/api/notifications/service/telegram", json={"chat_id": "not a chat"})
check("... a chat id that is not one is refused, the file stays", r.status_code == 400 and "chat_id" in r.get_json()["error"] and json.load(open(os.path.join(_ds, "notifier.json")))["telegram"]["chat_id"] == "-100300", r.get_json())
r = _cs9.post("/api/notifications/service/email", json={"host": "smtp.example.org", "port": "70000", "to": "me@example.org"})
check("... an e-mail port out of range is refused", r.status_code == 400 and "port" in r.get_json()["error"], r.get_json())
r = _cs9.post("/api/notifications/service/email", json={"host": "smtp.example.org", "port": "587", "tls": "starttls", "user": "me@example.org", "password": "p4ss word", "to": "me@example.org, you@example.org"})
check("... e-mail saved, the password only as «set»", r.status_code == 200 and r.get_json()["services"]["email"]["password"] == "set" and r.get_json()["services"]["email"]["on"] and "p4ss" not in r.get_data(as_text=True), r.get_json())
check("... an unknown service: 400 (404 means a backend older than the dashboard)", _cs9.post("/api/notifications/service/fax", json={}).status_code == 400)
_bad = [_cs9.post("/api/notifications/service/discord", json={"webhook": w}).status_code for w in ("https://discord.com/api/webhooks/1/a\x01b", "https://discord.com:abc/x", "https://discord.com/a b")]
check("1.171.0 review: a webhook with a control character, a port that is not a number or a space is refused at save", _bad == [400, 400, 400] and "discord" not in json.load(open(os.path.join(_ds, "notifier.json"))), _bad)
_cs9.post("/api/notifications/service/gotify", json={"server": _sb + "/gotify", "app_token": "gtoken"})
_cs9.post("/api/notifications/service/discord", json={"webhook": _sb + "/discord/1/abc"})
r = _cs9.post("/api/notifications/test", json={"channel": "gotify"})
check("... «Send a test» of one service: only Gotify, through the service's own code", r.status_code == 200 and [(x["channel"], x["ok"]) for x in r.get_json()["results"]] == [("gotify", True)] and [p[:2] for p in _svc_got] == [("/gotify/message", "gtoken")], (r.get_json(), _svc_got))
r = _cs9.post("/api/notifications/test", json={"channel": "discord"})
check("... and only Discord", [(x["channel"], x["ok"]) for x in r.get_json()["results"]] == [("discord", True)] and _svc_got[-1][0] == "/discord/1/abc", (r.get_json(), _svc_got))
r = _cs9.post("/api/notifications/service/telegram", json={"remove": True})
check("... a service removed: off, its settings gone from the file", r.get_json()["services"]["telegram"]["on"] is False and "telegram" not in json.load(open(os.path.join(_ds, "notifier.json"))))
_b9 = load_brain(NEW_BRAIN, _ds, fake, brain_json={"values": {"enabled": False}})
_a9 = _b9.app.test_client(); _a9.post("/api/auth/password", json={"new": "segreta123"}); _a9.post("/api/auth/guest", json={"current": "segreta123", "new": "guarda1234"})
_g9 = _b9.app.test_client(); _g9.post("/api/auth/login", json={"password": "guarda1234"})
check("... a guest may not read nor change them (403)", _g9.get("/api/version").status_code == 200 and _g9.get("/api/notifications/channels").status_code == 403 and _g9.post("/api/notifications/service/gotify", json={"app_token": "x"}).status_code == 403
      and _g9.post("/api/notifications/test", json={"channel": "gotify"}).status_code == 403)
_ss.shutdown()

print("== 1.23.0: snapshot address, dependencies")
import camera_snapshot as _cs  # noqa: E402
_auto = [("webrtc", "/webcam/webrtc", "/webcam/?action=snapshot"), ("webrtc", "/webcam2/webrtc", "/webcam2/?action=snapshot"),
         ("mjpeg", "/webcam/?action=stream", "/webcam/?action=snapshot"), ("mjpeg", "http://10.0.0.9:8080/?action=stream", "http://10.0.0.9:8080/?action=snapshot"),
         ("mjpeg", "/webcam/stream", "/webcam/?action=snapshot"), ("adaptive", "/webcam/?action=snapshot", "/webcam/?action=snapshot"),
         ("adaptive", "/cam/shot.jpg", "/cam/shot.jpg"), ("iframe", "/webcam/webrtc", "/webcam/?action=snapshot"), ("iframe", "http://x.lan/page.html", "/webcam/?action=snapshot"),
         ("webrtc", "", "/webcam/?action=snapshot"), ("webrtc", "javascript:alert(1)", "/webcam/?action=snapshot")]
_bad = [(m, a, e, _cs.automatic(m, a)) for m, a, e in _auto if _cs.automatic(m, a) != e]
check("automatic snapshot address for %d camera addresses (the dashboard's defaultSnapshot has the same rules)" % len(_auto), not _bad, _bad)
check("the chosen one wins; nonsense is the automatic one; nothing saved: the crowsnest default",
      _cs.chosen({"camera": {"method": "webrtc", "urls": {"webrtc": "/webcam2/webrtc"}, "snapshot": "/snap/now.jpg"}}) == "/snap/now.jpg"
      and _cs.chosen({"camera": {"method": "webrtc", "urls": {"webrtc": "/webcam2/webrtc"}, "snapshot": "ftp://x"}}) == "/webcam2/?action=snapshot"
      and _cs.chosen({}) == "/webcam/?action=snapshot" and _cs.chosen(None) == "/webcam/?action=snapshot")
check("a path is asked to the Raspberry's own nginx, a full address as it is", _cs.absolute("/webcam/?action=snapshot") == "http://127.0.0.1/webcam/?action=snapshot" and _cs.absolute("http://10.0.0.9:8080/snap") == "http://10.0.0.9:8080/snap")
_ds = tmp()
_bs = load_brain(NEW_BRAIN, _ds, fake, brain_json={"values": {"enabled": False}})
_csc = _bs.app.test_client()
r = _csc.get("/api/camera/snapshot")
check("«Try»: the photo exactly as the Raspberry gets it, from the default crowsnest address", r.status_code == 200 and r.mimetype == "image/jpeg" and len(r.data) > 1000 and r.headers["X-Snapshot-Url"].endswith("/webcam/?action=snapshot"), (r.status_code, r.headers.get("X-Snapshot-Url")))
r = _csc.post("/api/camera/snapshot", json={"url": "/webcam/nothing-here"})
check("... an address that gives no photo: why, in plain words", r.status_code == 502 and "did not send a photo" in r.get_json()["error"] and "404" in r.get_json()["error"], r.get_json())
check("... an address that is not one is refused", _csc.post("/api/camera/snapshot", json={"url": "javascript:x"}).status_code == 400)
check("the monitor takes its photos from the chosen address", _bs.snapshot_url().endswith("/webcam/?action=snapshot") and _bs.snapshot_url().startswith(fake.url))
_calls = []
def _old_flask(path, **options):
    _calls.append(sorted(options))
    if "download_name" in options or "max_age" in options:
        raise TypeError("send_file() got an unexpected keyword argument 'download_name'")
    return "sent"
_real = _bs._flask_send_file
_bs._flask_send_file = _old_flask
_res = _bs.send_file("/x", as_attachment=True, download_name="a.apk", max_age=0)
_bs._flask_send_file = _real
check("Flask 1.x (Debian 11): downloads still work (attachment_filename / cache_timeout)", _res == "sent" and _calls[-1] == ["as_attachment", "attachment_filename", "cache_timeout"], _calls)
_probe = subprocess.run([sys.executable, "-c", """
import builtins, importlib.util, os, sys
real = builtins.__import__
def hide(name, *a, **k):
    if name.split('.')[0] in ('numpy', 'cv2'): raise ImportError(name)
    return real(name, *a, **k)
builtins.__import__ = hide
spec = importlib.util.spec_from_file_location('kb', sys.argv[1]); m = importlib.util.module_from_spec(spec); sys.modules['kb'] = m; spec.loader.exec_module(m)
c = m.app.test_client()
print('RESULT', c.get('/api/version').status_code, c.get('/api/camera/calibration').get_json().get('has_numpy'), c.get('/api/camera/overlay').status_code, flush=True)
os._exit(0)
""", NEW_BRAIN], capture_output=True, text=True, timeout=90, env=dict(os.environ, KLIPPEYE_DATA=tmp()))
check("without numpy and OpenCV the backend starts (1.23.0); the calibration says what to install", "RESULT 200 False 409" in _probe.stdout, (_probe.stdout[-300:], _probe.stderr[-300:]))

print("== 1.25.0: the alarm of this print, and the person's answer")
_da = tmp()
_ba = load_brain(NEW_BRAIN, _da, fake, brain_json={"values": {"enabled": False}})
_ca = _ba.app.test_client()
_img = os.path.join(_da, "alarm.jpg"); open(_img, "wb").write(fakes.jpeg(fakes.frame()))
_ev = _ba.monitor.record_alert({"outcome": "analysed", "action": "PAUSE", "summary": "spaghetti"}, _img)
check("record_alert gives back the alarm it wrote (its id and its picture)", _ev and _ev.get("id") and _ev.get("image", "").endswith("-now.jpg"), _ev)
_ba.monitor.detector.last_analysis = {"timestamp": "t", "analysis": {"action": "PAUSE", "summary": "spaghetti"}, "alert_id": _ev["id"], "image": _ev["image"]}
j = _ca.get("/api/print/last_analysis").get_json()
check("the dashboard gets the alarm's id and picture, no answer yet", j["has_analysis"] and j["alert_id"] == _ev["id"] and j["image"] == _ev["image"] and j["answer"] is None, j)
check("an answer that is not one is refused", _ca.post("/api/print/last_analysis/answer", json={"answer": "maybe"}).status_code == 400)
r = _ca.post("/api/print/last_analysis/answer", json={"answer": "false"})
_hist = _ca.get("/api/print/alerts/history").get_json()["alerts"]
check("«False alarm» from the print card: kept with the alarm, and the alarm is labelled false (what «Measure now» uses)", r.status_code == 200 and _ca.get("/api/print/last_analysis").get_json()["answer"] == "false" and _hist[0]["id"] == _ev["id"] and _hist[0].get("label") == "false", _hist[:1])
_ca.post("/api/print/last_analysis/answer", json={"answer": "ignore"})
check("«Ignore»: answered, the label stays the person's last real verdict", _ca.get("/api/print/last_analysis").get_json()["answer"] == "ignore" and _ca.get("/api/print/alerts/history").get_json()["alerts"][0].get("label") == "false")
_ba.monitor.detector.in_print = True
_ba.monitor.detector._follow_print("printing")
check("the same print goes on: the alarm stays", _ba.monitor.detector.last_analysis is not None)
_ba.monitor.detector._follow_print("complete")
check("the print ends: the alarm is closed (has_analysis false), it stays in the history", _ca.get("/api/print/last_analysis").get_json()["has_analysis"] is False and _ca.get("/api/print/alerts/history").get_json()["alerts"][0]["id"] == _ev["id"])
_ba.monitor.detector.last_analysis = {"analysis": {"action": "PAUSE"}}
_ba.monitor.detector._follow_print("printing")
check("a new print starts: an alarm left over is closed too", _ba.monitor.detector.last_analysis is None and _ba.monitor.detector.in_print is True)
check("no alarm: answering says so", _ca.post("/api/print/last_analysis/answer", json={"answer": "false"}).status_code == 409)

print("== 1.61: more printers (this printer for another dashboard; another printer through this service)")
j = _ca.get("/api/printers/self").get_json()
check("/api/printers/self: state, file, progress, temperatures, the release", j["ok"] and j["state"] in ("printing", "complete", "standby") and j["filename"] and 0 <= j["progress"] <= 1 and j["extruder"] and j["release"] == _ba.RELEASE, j)
import mqtt_bridge  # noqa: E402
_keep = dict(fake.state)
fake.state.update(filename="wired.gcode", file_position=6000, file_size=12000, progress=0.5, metadata={"wired.gcode": {"gcode_start_byte": 4000, "gcode_end_byte": 12000}})
j = _ca.get("/api/printers/self").get_json()
check("1.201.5: /api/printers/self counts from the file's first byte of G-code", j["progress"] == 0.25, j)
_st = mqtt_bridge.build_state(_ba._mqtt_read_status(dict(mqtt_bridge.PRINT_OBJECTS)))
check("... and so does what MQTT reads from Moonraker", _st["progress"] == 25.0, _st)
fake.state.clear()
fake.state.update(_keep)
check("peek: not an address -> says so", _ca.get("/api/printers/peek?host=a%20b").get_json() == {"ok": False, "error": "address"})
r = _ca.get("/api/printers/peek?host=8.8.8.8")
check("peek: an address outside the home network is never asked", r.get_json() == {"ok": False, "error": "outside"}, r.get_json())
j = _ca.get("/api/printers/peek?host=127.0.0.1:%d" % fake.port).get_json()
check("peek: something that is not a KlippEye (a 404) says so", j == {"ok": False, "error": "not_klippeye"}, j)
j = _ca.get("/api/printers/peek?host=127.0.0.1:1").get_json()
check("peek: nobody answers -> unreachable", j == {"ok": False, "error": "unreachable"}, j)

# 1.74: the web server: waitress when it is there, Flask's own server otherwise
import types as _types
_served = []
_bk = load_brain(NEW_BRAIN, tmp(), fake)
_orig_run = _bk.app.run
_bk.app.run = lambda **kw: _served.append(("flask", kw))
_saved_waitress = sys.modules.get("waitress")
sys.modules["waitress"] = _types.SimpleNamespace(serve=lambda app, **kw: _served.append(("waitress", kw)))
_bk.serve_forever()
check("1.74: with waitress the service runs on it, with a fixed number of threads", _served and _served[-1][0] == "waitress" and _served[-1][1].get("threads") == _bk.SERVER_THREADS and _bk.SERVER_NAME == "waitress", _served)
sys.modules["waitress"] = None  # an import that fails, as without the package
_bk.serve_forever()
check("1.74: without waitress: Flask's own server, threaded, and /api/version says so", _served[-1][0] == "flask" and _served[-1][1].get("threaded") is True and _bk.SERVER_NAME == "flask" and _bk.app.test_client().get("/api/version").get_json().get("server") == "flask", _served)
if _saved_waitress is None:
    sys.modules.pop("waitress", None)
else:
    sys.modules["waitress"] = _saved_waitress
_bk.app.run = _orig_run

# 1.80: the input shaper graphs: the files SHAPER_CALIBRATE leaves in /tmp, listed and read (backend/shaper_data.py)
_shd = tmp()
_csv = ["freq,psd_x,psd_y,psd_z,psd_xyz,zv(60.0),mzv(52.0)"]
for _i in range(300):
    _f = 5 + _i * 0.78
    _p = 1000.0 / (1 + ((_f - 50) / 3) ** 2) + 10
    _csv.append("%.1f,%.3e,%.3e,%.3e,%.3e,%.3f,%.3f" % (_f, _p, _p / 10, _p / 20, _p * 1.1, 1.0 if _f < 45 else 0.3, 1.0 if _f < 40 else 0.02))
open(os.path.join(_shd, "calibration_data_x_20261109_221500.csv"), "w").write("\n".join(_csv) + "\n")
open(os.path.join(_shd, "calibration_data_y_20261109_222300.csv"), "w").write("freq,psd_x\n")
open(os.path.join(_shd, "adxl345-x.csv"), "w").write("#time,accel_x\n")
os.environ["KLIPPEYE_SHAPER_DIRS"] = _shd
j = _ca.get("/api/shaper/files").get_json()
check("1.80: the shaper files: the two calibration files (not the raw accelerometer one), with their axis", sorted((f["name"][:18], f["axis"]) for f in j["files"]) == [("calibration_data_x", "x"), ("calibration_data_y", "y")], j)
import shaper_data as _shdata
import shaper_fit as _shfit
_shdata.KLIPPER_FOUND.clear()
_shdata.FIT_CACHE.clear()
j = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv&mode=klipper").get_json()
_an = j.get("analysis") or {}
check("1.80: a file read: the frequencies up to 200 Hz, the four vibrations, the peak at 50 Hz",
      j["axis"] == "x" and max(j["freq"]) <= 200 and len(j["freq"]) == len(j["psd"]["sum"]) and sorted(j["psd"]) == ["sum", "x", "y", "z"] and abs(j["peak"]["freq"] - 50) < 1, {k: j.get(k) for k in ("axis", "peak")})
check("1.90: no Klipper messages (no Moonraker, no klippy.log): Klipper's fitting run again on the file (ζ 0.1): the five shapers, each with its figures and response",
      _an.get("mode") == "klipper" and _an.get("source") == "computed" and _an.get("damping") == 0.1 and [sh["name"] for sh in _an["shapers"]] == ["zv", "mzv", "ei", "2hump_ei", "3hump_ei"]
      and all(sh["smoothing"] > 0 and sh["max_accel"] % 100 == 0 and len(sh["response"]) == len(j["freq"]) for sh in _an["shapers"]) and _an["low_vibrations"]["name"] in ("zv", "mzv", "ei", "2hump_ei", "3hump_ei"),
      {k: _an.get(k) for k in ("mode", "source", "low_vibrations", "performance")} if _an else j)
check("1.90: ω0 and ζ (half-power bandwidth at peak/√2), the peaks, the bands; the measured damping offered", abs(j["resonance"]["freq"] - 50) < 1 and 0.02 < j["resonance"]["damping"] < 0.08 and j["measured_available"] is True
      and len(j["peaks"]) == 1 and abs(j["peaks"][0]["freq"] - 50) < 1 and 0 < j["bands"]["relax"] < j["bands"]["warning"] and j["scv"] == 5.0, {k: j.get(k) for k in ("resonance", "peaks", "bands", "scv", "measured_available")})
_mz = _shfit.init_shaper("mzv", 52.0)
check("1.90: Klipper's shapers, smoothing and max accel (MZV 52 Hz: 0.075, 8000 mm/s² rounded)", round(_shfit.smoothing(_mz), 3) == 0.075 and round(_shfit.max_accel(_mz) / 100) * 100 == 8000
      and [round(a, 5) for a in _shfit.init_shaper("ei", 50.0, 0.1)[0]] == [0.35488, 0.453, 0.19212], [_shfit.smoothing(_mz), _shfit.max_accel(_mz), _shfit.init_shaper("ei", 50.0, 0.1)[0]])
_jm = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv").get_json()
_js = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv&max_smoothing=0.07").get_json()
check("1.90: by default the measured damping: the shapers fitted again with it, max accel to the 10, the largest smoothing given; the allowed smoothing used", _jm["analysis"]["mode"] == "measured" and _jm["analysis"]["damping"] == _jm["resonance"]["damping"] and _jm["analysis"]["source"] == "computed"
      and all(sh["max_accel"] % 10 == 0 for sh in _jm["analysis"]["shapers"]) and _jm["analysis"]["max_smoothing_computed"] == max(sh["smoothing"] for sh in _jm["analysis"]["shapers"]) and _jm["analysis"]["max_smoothing"] is None
      and _js["analysis"]["max_smoothing"] == 0.07 and all(sh["smoothing"] <= 0.07 for sh in _js["analysis"]["shapers"] if sh["name"] != "zv")
      and [sh["freq"] for sh in _jm["analysis"]["shapers"]] != [sh["freq"] for sh in _an["shapers"]], [_jm["analysis"]["damping"], [(sh["name"], sh["freq"]) for sh in _jm["analysis"]["shapers"]]])
_j2 = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv&scv=8&mode=klipper").get_json()
_j3 = _ca.get("/api/shaper/data?name=calibration_data_x_20261109_221500.csv&scv=abc&mode=klipper").get_json()
check("1.89: the printer's square corner velocity used; a value out of range: the default", _j2["scv"] == 8.0 and [sh["smoothing"] for sh in _j2["analysis"]["shapers"]] != [sh["smoothing"] for sh in _an["shapers"]] and _j3["scv"] == 5.0, [_j2["scv"], _j3["scv"]])
check("1.90: performance: the highest max accel among the shapers under 5 % vibrations, only when it beats the choice",
      _shfit.performance_pick([{"name": "zv", "vibrations": 9.0, "max_accel": 14000}, {"name": "mzv", "vibrations": 2.0, "max_accel": 9000}, {"name": "ei", "vibrations": 0.0, "max_accel": 8000}], "ei") == "mzv"
      and _shfit.performance_pick([{"name": "mzv", "vibrations": 6.0, "max_accel": 9000}, {"name": "ei", "vibrations": 0.0, "max_accel": 8000}], "ei") is None
      and _shfit.performance_pick([{"name": "mzv", "vibrations": 1.0, "max_accel": 7000}, {"name": "ei", "vibrations": 0.0, "max_accel": 8000}], "ei") is None)
_klines = ["// Calculating the best input shaper parameters for x axis", "// Fitted shaper 'zv' frequency = 60.0 Hz (vibrations = 12.3%, smoothing ~= 0.047)",
           "// To avoid too much smoothing with 'zv', suggested max_accel <= 14600 mm/sec^2", "// Fitted shaper 'mzv' frequency = 52.0 Hz (vibrations = 1.4%, smoothing ~= 0.075)\n// To avoid too much smoothing with 'mzv', suggested max_accel <= 8000 mm/sec^2",
           "// Recommended shaper_type_x = zv, shaper_freq_x = 60.0 Hz", "// Shaper calibration data written to /tmp/calibration_data_x_20261109_221500.csv file"]
_shdata.KLIPPER_FOUND.clear()
_k = _shdata.read("calibration_data_x_20261109_221500.csv", [_shd], mode="klipper", sources=[lambda: (_ for _ in ()).throw(OSError("no Moonraker")), lambda: [l.replace("// ", "") for l in _klines]])
check("1.89: Klipper's messages (here from klippy.log, Moonraker unreachable): its figures and its choice, as they are, with the file's responses", _k["analysis"]["source"] == "console" and _k["analysis"]["low_vibrations"] == {"name": "zv", "freq": 60.0}
      and [(sh["name"], sh["vibrations"], sh["smoothing"], sh["max_accel"]) for sh in _k["analysis"]["shapers"]] == [("zv", 12.3, 0.047, 14600), ("mzv", 1.4, 0.075, 8000)] and all(len(sh["response"]) == len(_k["freq"]) for sh in _k["analysis"]["shapers"]), _k["analysis"])
_shdata.KLIPPER_FOUND.clear()
_k = _shdata.read("calibration_data_x_20261109_221500.csv", [_shd], mode="klipper", sources=[lambda: [l.replace("calibration_data_x_20261109_221500", "calibration_data_x_20261108_100000") for l in _klines]])
check("1.89: Klipper's messages about another measurement: not used", _k["analysis"]["source"] == "computed", _k["analysis"].get("source"))
_shdata.KLIPPER_FOUND.clear()
check("1.80: a file without rows: 400", _ca.get("/api/shaper/data?name=calibration_data_y_20261109_222300.csv").status_code == 400)
check("1.80: a name outside the list, or with a folder: refused", all(_ca.get("/api/shaper/data?name=" + n).status_code == 400 for n in ("..%2Fetc%2Fpasswd", "printer.cfg", "adxl345-x.csv", "")) and _ca.get("/api/shaper/data?name=calibration_data_z_20261109_000000.csv").status_code == 404)
os.environ.pop("KLIPPEYE_SHAPER_DIRS")

# 1.181.0: Shake&Tune's results: read from the console, kept in tune_results.json, still there when the console is empty
_tune_cfg = tmp()
os.makedirs(os.path.join(_tune_cfg, "ShakeTune_results", "input_shaper"))
open(os.path.join(_tune_cfg, "ShakeTune_results", "input_shaper", "shaper_calibration_x_20261207_101500.png"), "w").write("x")
_tune_saved = (_ba._shaper_console_lines, _ba._shaper_log_lines, _ba._config_dir)
_ba._config_dir = lambda: _tune_cfg
_ba._shaper_log_lines = lambda: []
_ba._shaper_console_lines = lambda: ["X axis frequency profile generation...", "-> Best shaper: MZV @ 54.2 Hz (with a damping ratio of 0.080)"]
j = _ca.get("/api/tune/results?kind=shaper").get_json()
check("1.181.0: /api/tune/results: the result read from the console, the graph names, the folder", len(j["results"]) == 1 and j["results"][0]["best"] == {"type": "mzv", "freq": 54.2} and j["pngs"]["shaper"] == ["shaper_calibration_x_20261207_101500.png"] and j["folder"] == "ShakeTune_results", j)
_ba._shaper_console_lines = lambda: []
j = _ca.get("/api/tune/results").get_json()
check("1.181.0: the console empty (Klipper restarted): the stored result is still returned", len(j["results"]) == 1 and j["results"][0]["damping"] == 0.08, j)
check("1.181.0: a guest may read the results", _ba.access.guest_may("GET", "/api/tune/results"))
_saved_records, _ba._console_records = _ba._console_records, lambda: [{"message": "touch accuracy results:\nmaximum 1, minimum 1, range 0.004000,", "time": 5.0}]
j = _ca.get("/api/tune/results?kind=probe").get_json()
check("1.205.0: ?kind=probe reads the probe's precision tests from the console", j == {"results": [{"tool": "probe", "kind": "probe", "method": "touch", "range": 0.004, "samples": None, "time": 5.0}]}, j)
_ba._console_records = _saved_records
_ba._shaper_console_lines, _ba._shaper_log_lines, _ba._config_dir = _tune_saved
os.remove(os.path.join(_ba.DATA_DIR, "tune_results.json"))

# 1.81: the earlier versions of the config files (backend/config_versions.py)
_cvdir = tmp()
os.makedirs(os.path.join(_cvdir, "macros"))
for _n in ("printer.cfg", "big.cfg", "macros/park.cfg"):
    open(os.path.join(_cvdir, _n), "w").write("[x]\n")
_cv_saved = _ba._config_dir
_ba._config_dir = lambda: _cvdir
r = _ca.post("/api/config/versions", json={"path": "printer.cfg", "content": "[printer]\nkinematics: corexy\n"})
_v1 = r.get_json()["version"]
check("1.81: a version kept: id, size, 2 lines", r.status_code == 200 and _v1["size"] == 29 and _v1["lines"] == 2 and _v1["reason"] == "save", r.get_json())
check("1.81: the same text again is not kept twice", _ca.post("/api/config/versions", json={"path": "/config/printer.cfg", "content": "[printer]\nkinematics: corexy\n"}).get_json()["version"] is None)
time.sleep(0.01)
_v2 = _ca.post("/api/config/versions", json={"path": "printer.cfg", "content": "[printer]\nkinematics: cartesian\n"}).get_json()["version"]
j = _ca.get("/api/config/versions?path=printer.cfg").get_json()
check("1.81: the list, newest first", [v["id"] for v in j["versions"]] == [_v2["id"], _v1["id"]], j)
check("1.81: a version read back", _ca.get("/api/config/versions/%s?path=printer.cfg" % _v1["id"]).get_json()["content"] == "[printer]\nkinematics: corexy\n")
check("1.81: another file has its own list", _ca.get("/api/config/versions?path=macros/park.cfg").get_json()["versions"] == [])
check("1.81: a version of another file is not found", _ca.get("/api/config/versions/%s?path=macros/park.cfg" % _v1["id"]).status_code == 404)
check("1.81: bad paths and ids refused", all(_ca.post("/api/config/versions", json={"path": bad, "content": "x"}).status_code == 400 for bad in ("../x.cfg", "", "a//b", None))
      and _ca.get("/api/config/versions/..%2Fx?path=printer.cfg").status_code in (400, 404))
import config_versions as _cv
_store = _cv.ConfigVersions(tmp())
for _i in range(_cv.MAX_VERSIONS + 5):
    _store.add("a.cfg", "text %d" % _i)
check("1.81: only the last %d versions are kept (files too)" % _cv.MAX_VERSIONS, len(_store.list("a.cfg")) == _cv.MAX_VERSIONS and _store.read("a.cfg", _store.list("a.cfg")[0]["id"]) == "text %d" % (_cv.MAX_VERSIONS + 4)
      and len([n for n in os.listdir(_store._folder("a.cfg")) if n.endswith(".txt")]) == _cv.MAX_VERSIONS)
_nv = len(os.listdir(_ba.config_versions_store.root))
_bogus = [_ca.post("/api/config/versions", json={"path": n, "content": "x"}).status_code for n in ("nothere.cfg", "macros", "a/b/c.cfg")]
check("1.198.12: a version of a path that is not an existing config file is refused, and no folder is made", _bogus == [400, 400, 400] and len(os.listdir(_ba.config_versions_store.root)) == _nv, _bogus)
check("1.81: too large a text refused", _ca.post("/api/config/versions", json={"path": "big.cfg", "content": "x" * (_cv.MAX_BYTES + 1)}).status_code == 413)
_ba._config_dir = _cv_saved

# 1.82: the guest password (backend/access.py): roles in the tokens, what a guest may ask
import access as _acc
_st = _acc.default_settings()
check("1.82: no guest without the main password", _acc.verify_guest_password(_acc.set_guest_password(dict(_st), "guarda123"), "guarda123") is False)
_st = _acc.set_guest_password(_acc.set_password(_st, "segreta123"), "guarda123")
check("1.82: the guest password opens as guest, the main one as admin", _acc.verify_guest_password(_st, "guarda123") and not _acc.verify_guest_password(_st, "segreta123") and _acc.verify_password(_st, "segreta123") and not _acc.verify_password(_st, "guarda123"))
_tg, _ta = _acc.make_token(_st, role="guest"), _acc.make_token(_st)
check("1.82: token roles", _acc.token_role(_st, _tg) == "guest" and _acc.token_role(_st, _ta) == "admin")
_st2 = _acc.set_guest_password(dict(_st), "altra1234")
check("1.82: a new guest password logs the guests out, not the admins", _acc.token_role(_st2, _tg) is None and _acc.token_role(_st2, _ta) == "admin")
check("1.82: removing the main password removes the guests too", _acc.clear_password(dict(_st))["guest_enabled"] is False)
_tampered = _tg.split(".")[0][:-2] + "xx." + _tg.split(".")[1]
check("1.82: a changed token is not valid", _acc.token_role(_st, _tampered) is None)
_may = _acc.guest_may
check("1.82: a guest may look", all(_may("GET", p, a) for p, a in (("/", {}), ("/printer/objects/query", {"print_stats": ""}), ("/server/files/list", {}), ("/server/files/list", {"root": "gcodes"}),
      ("/server/files/gcodes/a.gcode", {}), ("/webcam/?action=snapshot", {}), ("/api/shaper/files", {}), ("/server/files/directory", {"path": "gcodes/sub"}), ("/server/history/list", {}), ("/server/database/item", {"namespace": "klippeye"}))) and _may("POST", "/api/auth/logout"))
check("1.82: a guest may not command, nor read the configuration, logs or settings",
      not any(_may(m, p, a) for m, p, a in (("POST", "/printer/gcode/script", {}), ("GET", "/printer/gcode/script", {"script": "G28"}), ("POST", "/api/gcode", {}), ("DELETE", "/server/files/gcodes/a.gcode", {}),
              ("GET", "/server/files/config/printer.cfg", {}), ("GET", "/server/files/list", {"root": "config"}), ("GET", "/server/files/directory", {"path": "config"}), ("GET", "/server/files/content", {"root": "config", "path": "printer.cfg"}),
              ("GET", "/api/logs/list", {}), ("GET", "/api/notifications/channels", {}), ("GET", "/api/ai/config", {}), ("GET", "/machine/update/status", {"refresh": "true"}),
              ("GET", "/printer/restart", {}), ("GET", "/server/database/item", {"namespace": "moonraker"}), ("GET", "/server/database/item", {}), ("POST", "/api/auth/password", {}), ("GET", "/server/files/gcodes/../config/printer.cfg", {}))))
check("1.166.0: a guest may read Moonraker's announcements, not dismiss one",
      _may("GET", "/server/announcements/list", {}) and not _may("POST", "/server/announcements/dismiss", {"entry_id": "a"}) and not _may("GET", "/server/announcements/dismiss", {"entry_id": "a"}))
check("1.134.1: a guest may start a camera's WebRTC stream (POST), nothing else through it",
      _may("POST", "/webcam/webrtc") and _may("POST", "/webcam2/webrtc") and not _may("POST", "/webcam/../printer/gcode/script") and not _may("POST", "/printer/gcode/script"))
_cam = load_brain(NEW_BRAIN, tmp(), fake, brain_json={"values": {"enabled": False}}).app.test_client()
_before = len(fake.posts)
_r1 = _cam.post("/webcam/webrtc", json={"type": "request"})
_r2 = _cam.post("/webcam2/webrtc", json={"type": "request"})
check("... the camera proxy passes a WebRTC page's POST on, for /webcam and /webcam2", _r1.status_code == 200 and _r2.status_code == 200 and fake.posts[_before:] == ["/webcam/webrtc", "/webcam2/webrtc"], (fake.posts[_before:], _r1.status_code, _r2.status_code))

# 1.84: klippeye benchmark (scripts/benchmark.py): a busy process named like the KlippEye service is measured
_busy = subprocess.Popen([sys.executable, "-c", "import time\nt = time.time() + 6\nwhile time.time() < t: pass", "klippeye_backend.py"])
try:
    _bench = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "benchmark.py"), "--seconds", "2", "--json", "--no-monitor"], capture_output=True, text=True, timeout=60)
    _bj = json.loads(_bench.stdout)
    _kg = _bj["groups"]["KlippEye"]
    check("1.84: benchmark: the KlippEye group found and busy (one core almost full), its memory, the Raspberry's figures",
          _kg["processes"] >= 1 and _kg["cpu_core_percent"] > 40 and _kg["rss_mb"] > 1 and _bj["system"]["memory_mb"] > 0 and _bj["verdict"], _bench.stdout[:600] + _bench.stderr[-300:])
    _bt = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "benchmark.py"), "--seconds", "2"], capture_output=True, text=True, timeout=120)
    check("1.84: benchmark: the text report, with the AI monitor timed (or said why not)", _bt.returncode == 0 and "KlippEye" in _bt.stdout and "AI monitor:" in _bt.stdout, _bt.stdout[-600:] + _bt.stderr[-300:])
finally:
    _busy.kill()

# 1.92: one live connection to Moonraker (backend/moonraker_live.py): the state the dashboards ask for, kept up to date
import moonraker_live as _ml  # noqa: E402
sys.path.insert(0, HERE)
from fake_moonraker_ws import FakeMoonrakerWS  # noqa: E402
_ml.SILENCE_S, _ml.RETRY_S = 2.0, (0.3, 0.5)
_fws = FakeMoonrakerWS({"extruder": {"temperature": 24.5, "target": 0.0, "power": 0.0}, "heater_bed": {"temperature": 22.0, "target": 0.0},
                        "print_stats": {"state": "standby", "filename": ""}, "toolhead": {"homed_axes": "", "position": [0, 0, 0, 0]},
                        "gcode_move": {"homing_origin": [0, 0, 0.05, 0]}, "virtual_sdcard": {"progress": 0}, "display_status": {"progress": 0},
                        "webhooks": {"state": "ready", "state_message": "Printer is ready"}, "fan": {"speed": 0.25}}, heartbeat=0.3)
_lb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"values": {"enabled": False}})
_lb._LIVE["live"] = _ml.MoonrakerLive("http://127.0.0.1:%d" % _fws.port, log=lambda *a: None)
_lc = _lb.app.test_client()
_before = _lc.get("/printer/objects/query?extruder=temperature,target&fan")
check("1.92: the first question goes to Moonraker as before (nothing live yet), and asks for those objects", _before.status_code in (200, 502) and wait_for(lambda: _lb._LIVE["live"].query({"extruder": None, "fan": None}) is not None, 5))
_hits = len(_fws.subscriptions)
_lc.get("/printer/objects/query?extruder=temperature,target&fan&nothere")
_ok = wait_for(lambda: _lb._LIVE["live"].query({"nothere": None}) is not None, 3)
_r = _lc.get("/printer/objects/query?extruder=temperature,target&fan&nothere")
check("1.92: then answered from the live copy: the fields asked, an unknown object left out as Moonraker does", _ok and _r.status_code == 200 and _r.get_json()["result"]["status"] == {"extruder": {"temperature": 24.5, "target": 0.0}, "fan": {"speed": 0.25}}, _r.get_json())
check("1.198.12: a name Klipper did not return is dropped from the list kept for the next subscription", "nothere" not in _lb._LIVE["live"].wanted and "fan" in _lb._LIVE["live"].wanted, sorted(_lb._LIVE["live"].wanted))
_fws.update({"extruder": {"temperature": 210.0, "target": 210.0}})
check("1.92: Moonraker's notifications keep it up to date", wait_for(lambda: _lc.get("/printer/objects/query?extruder=temperature").get_json()["result"]["status"].get("extruder", {}).get("temperature") == 210.0, 3))
_lc.get("/api/printer")
check("1.92: /api/printer from the live copy too (state from webhooks), once its objects are subscribed",
      wait_for(lambda: _lc.get("/api/printer").get_json().get("state") == "ready" and _lb._LIVE["live"].query({"webhooks": None, "toolhead": None}) is not None, 5) and _lc.get("/api/printer").get_json()["extruder"]["temperature"] == 210.0, _lc.get("/api/printer").get_json())
_fws.update({"phase_correction": {"enabled": True, "saved": True, "broken": False, "progress": {"index": 2, "total": 6}, "last_run": {"started": 5}, "settings": {"x": 1}}, "idle_timeout": {"state": "Printing", "printing_time": 3}})
_lc.get("/api/printer?with=phase_correction,idle_timeout,nothere")
_raw = lambda query: _lc.get("/api/printer" + query).get_json().get("raw", {})
check("1.185.0: /api/printer?with=phase_correction,idle_timeout returns both objects", wait_for(lambda: "idle_timeout" in _raw("?with=phase_correction,idle_timeout"), 5) and _raw("?with=phase_correction,idle_timeout")["phase_correction"] == {"enabled": True, "saved": True, "broken": False, "progress": {"index": 2, "total": 6}, "last_run": {"started": 5}} and _raw("?with=phase_correction,idle_timeout")["idle_timeout"] == {"state": "Printing"}, _raw("?with=phase_correction,idle_timeout"))
check("1.185.0: an unknown name in with is ignored", _lc.get("/api/printer?with=gcode_move,nothere").status_code == 200 and "gcode_move" in _raw("") and "nothere" not in _raw("?with=nothere"))
check("1.185.0: without with the answer has no phase_correction", "phase_correction" not in _raw("") and "idle_timeout" not in _raw(""), _raw(""))
check("1.92: the monitor's own questions too", _lb.moonraker_status("print_stats=state&extruder") == {"print_stats": {"state": "standby"}, "extruder": {"temperature": 210.0, "target": 210.0, "power": 0.0}})
check("1.92: configfile is never kept live", _lb._LIVE["live"].query({"configfile": None}) is None and "configfile" not in _lb._LIVE["live"].wanted)
# klipper-led_effect writes the strip's colours into the list Klipper already gave out: Klipper sees no change and tells nobody
_fws.objects.update({"neopixel LUCI": {"color_data": [[1.0, 1.0, 1.0, 0.0]]}, "led_effect IDLE": {"enabled": True}})
_strip = "/printer/objects/query?neopixel%20LUCI&led_effect%20IDLE"
_lc.get(_strip)
_ok = wait_for(lambda: _lb._LIVE["live"].query({"led_effect IDLE": None}) is not None, 3)
_asked = fake.status_calls
_lc.get(_strip)
check("1.211.1: a LED strip is asked of Moonraker every time, never answered from the live copy", _ok and fake.status_calls == _asked + 1 and _lb._LIVE["live"].query({"neopixel LUCI": None}) is None
      and not any("neopixel LUCI" in names for names in _fws.subscriptions), (_ok, fake.status_calls - _asked, _fws.subscriptions[-1]))
_fws.broadcast({"jsonrpc": "2.0", "method": "notify_klippy_disconnected", "params": []})
check("1.92: Klipper disconnected: the copy stops answering (Moonraker is asked again)", wait_for(lambda: _lb._LIVE["live"].query({"extruder": None}) is None, 2))
_fws.broadcast({"jsonrpc": "2.0", "method": "notify_klippy_ready", "params": []})
check("1.92: Klipper ready again: subscribed again, answering again", wait_for(lambda: _lb._LIVE["live"].query({"extruder": None}) is not None, 3) and len(_fws.subscriptions) > _hits)
_fws.drop_all()
check("1.92: the connection lost: not answering, then connected again by itself", wait_for(lambda: _lb._LIVE["live"].query({"extruder": None}) is None, 2) and wait_for(lambda: _lb._LIVE["live"].query({"extruder": None}) is not None, 6))
fake.state["metadata"] = {"live.gcode": {"gcode_start_byte": 4000, "gcode_end_byte": 12000}}
_fws.update({"print_stats": {"state": "printing", "filename": "live.gcode"}, "virtual_sdcard": {"progress": 0.5, "file_position": 6000, "file_size": 12000, "is_active": True}})
_lb._mqtt_read_status(dict(mqtt_bridge.PRINT_OBJECTS))  # asks for the objects, when the copy does not have them yet
check("1.201.5: ... also when MQTT reads the live copy", wait_for(lambda: _lb.live_query(dict(mqtt_bridge.PRINT_OBJECTS)) is not None
      and mqtt_bridge.build_state(_lb._mqtt_read_status(dict(mqtt_bridge.PRINT_OBJECTS)))["progress"] == 25.0, 5), _lb.live_query(dict(mqtt_bridge.PRINT_OBJECTS)))
fake.state.pop("metadata")
_lb._LIVE["live"].stop()
os.environ["KLIPPEYE_LIVE"] = "0"
_lb._LIVE["live"] = None
check("1.92: KLIPPEYE_LIVE=0 switches it off", _lb.live_status() is None and _lb.live_query({"extruder": None}) is None)
os.environ.pop("KLIPPEYE_LIVE")

# 1.93: HTTPS (backend/https_relay.py): the certificate, the relay and the headers it adds
import https_relay as _hr  # noqa: E402
import http.server as _hs  # noqa: E402
import ssl as _ssl  # noqa: E402
import urllib.request as _ur  # noqa: E402


class _Echo(_hs.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        body = json.dumps({"path": self.path, "xff": self.headers.get_all("X-Forwarded-For"), "proto": self.headers.get("X-Forwarded-Proto"), "connection": self.headers.get("Connection")}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


_echo = _hs.ThreadingHTTPServer(("127.0.0.1", 0), _Echo)
threading.Thread(target=_echo.serve_forever, daemon=True).start()
_hd = tmp()
_cert, _key = _hr.ensure_certificate(_hd, names=["printer", "printer.local"], addresses=["192.168.1.50"])
_san = subprocess.run(["openssl", "x509", "-in", _cert, "-noout", "-ext", "subjectAltName"], capture_output=True, text=True).stdout
check("1.93: the certificate: made for the Raspberry's names and addresses, key readable only by its owner, kept",
      "DNS:printer.local" in _san and "IP Address:192.168.1.50" in _san and "IP Address:127.0.0.1" in _san and (os.stat(_key).st_mode & 0o077) == 0
      and _hr.ensure_certificate(_hd) == (_cert, _key) and len(_hr.fingerprint(_cert).split(":")) == 32, _san)
_hport = 20000 + os.getpid() % 20000
_relay = _hr.HttpsRelay(_hport, _echo.server_address[1], _cert, _key, log=lambda *a: None)
_relay.start()
_ctx = _ssl.create_default_context(cafile=_cert)
_ans = json.loads(_ur.urlopen(_ur.Request("https://127.0.0.1:%d/a?b=1" % _hport, headers={"X-Forwarded-For": "6.6.6.6", "X-Forwarded-Proto": "http"}), context=_ctx).read())
check("1.93: through the relay: the request as it was, the client's X-Forwarded-* replaced by the relay's, one request per connection",
      _ans == {"path": "/a?b=1", "xff": ["127.0.0.1"], "proto": "https", "connection": "close"}, _ans)
_relay.stop()
_closed = False
try:
    socket.create_connection(("127.0.0.1", _hport), timeout=2).close()
except OSError:
    _closed = True
_again = _hr.HttpsRelay(_hport, 1, _cert, _key, log=lambda *a: None)
check("1.93: stopped: its port free at once", _closed and _raises(_again.start) is None)
_again.stop()
_echo.shutdown()
os.environ["KLIPPEYE_DATA"] = tmp()
_hb = load_brain(NEW_BRAIN, os.environ["KLIPPEYE_DATA"], fake=fake, brain_json={"values": {"enabled": False}})
_hc = _hb.app.test_client()
_st = _hc.get("/api/https").get_json()
check("1.93: /api/https: off at first, port 8443, no certificate yet", _st["enabled"] is False and _st["port"] == 8443 and _st["running"] is False and _st["fingerprint"] is None, _st)
check("1.93: a port out of range, or the service's own, refused", _hc.post("/api/https", json={"port": 80}).status_code == 400 and _hc.post("/api/https", json={"port": _hb.PORT}).status_code == 400)
_on = _hc.post("/api/https", json={"enabled": True, "port": _hport + 1}).get_json()
check("1.93: switched on: running at once, with its certificate; kept for the next start", _on["running"] is True and _on["fingerprint"] and _hb._https_settings() == {"enabled": True, "port": _hport + 1}, _on)
_off = _hc.post("/api/https", json={"enabled": False}).get_json()
check("1.93: switched off: stopped", _off["running"] is False and _off["enabled"] is False, _off)

_wrong = [(path, body) for path in ("/api/config/versions", "/api/https", "/api/update/channel", "/api/printer-macros/wraps", "/api/printer-macros/macro", "/api/local_model", "/api/mqtt", "/api/mqtt/test",
                                    "/api/auth/guest/remove", "/api/auth/password", "/api/backend/config/reset", "/api/schedule", "/api/web", "/api/camera/snapshot") for body in ('"x"', "5", "[1]", "[]")]
_wrong += [(path, '{"port": Infinity, "host": "a"}') for path in ("/api/https", "/api/mqtt", "/api/mqtt/test")]
_wrong += [("/api/backend/config/reset", '{"keys": [[1, 2]]}'), ("/api/camera/calibration/options", '{"toolhead": ""}'), ("/api/camera/calibration/options", '{"toolhead": [1]}')]
_hc.post("/api/backend/config", json={"values": {"sensitivity": 61}})
_codes = {(path, body): _hc.post(path, data=body, content_type="application/json").status_code for path, body in _wrong}
check("1.201.20: a body that is not an object, a port «Infinity», names that are not names: 400, never a crash", set(_codes.values()) == {400}, {k: v for k, v in _codes.items() if v != 400})
check("... and nothing was reset by them", _hc.get("/api/backend/config").get_json()["values"]["sensitivity"] == 61)

# 1.94: KlippEye at the Raspberry's own address (scripts/web_front.py on an nginx configuration like the usual ones)
_ng = tmp()
for _sub in ("sites-available", "sites-enabled", "conf.d"):
    os.makedirs(os.path.join(_ng, _sub))
open(os.path.join(_ng, "conf.d", "upstreams.conf"), "w").write("upstream apiserver {\n    server 127.0.0.1:7125;\n}\nupstream mjpgstreamer1 {\n    server 127.0.0.1:8080;\n}\n")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import web_front as _front  # noqa: E402
_ipv6 = os.path.exists("/proc/net/if_inet6")
open(os.path.join(_ng, "sites-available", "webui"), "w").write("""server {
    listen 80 default_server;
%s    root %s;
    server_name _;
    location / {
        try_files $uri $uri/ /index.html;
    }
    location ~ ^/(printer|api|access|machine|server)/ {
        proxy_pass http://apiserver$request_uri;
    }
    location /webcam/ {
        postpone_output 0;
        proxy_buffering off;
        proxy_pass http://mjpgstreamer1/;
    }
}
""" % ("    listen [::]:80 default_server;\n" if _ipv6 else "", _ng))
open(os.path.join(_ng, "sites-available", "webui2"), "w").write("server {\n    listen 81;\n    root %s;\n}\n" % _ng)
for _site in ("webui", "webui2"):
    os.symlink(os.path.join(_ng, "sites-available", _site), os.path.join(_ng, "sites-enabled", _site))
_nginx = shutil.which("nginx")
_conf = os.path.join(_ng, "nginx.conf")
open(_conf, "w").write("pid %s/nginx.pid;\nerror_log %s/error.log;\nevents {}\nhttp {\n    access_log off;\n" % (_ng, _ng)
                       + "".join("    %s_temp_path %s/%s;\n" % (kind, _ng, kind) for kind in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
                       + "    include %s/conf.d/*.conf;\n    include %s/sites-enabled/*;\n}\n" % (_ng, _ng))
# nginx -t also opens the ports it would listen on: below 1024 that needs root (sudo without a password, as on CI)
_root = "" if os.geteuid() == 0 else ("sudo -n " if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0 else None)
if _root is None:
    _nginx = None
# 1.155.0: on GitHub a missing nginx or sudo is a failure: without them the generated site is never checked by a real nginx -t
check("1.155.0: on GitHub, nginx and sudo without a password are there (the site is checked by a real nginx -t)", bool(_nginx) or not os.environ.get("GITHUB_ACTIONS"))
_wenv = dict(os.environ, KLIPPEYE_NGINX_DIR=_ng, KLIPPEYE_NGINX_RELOAD="true",
             KLIPPEYE_NGINX_TEST=("%s%s -t -q -p %s -c %s -e %s/error.log" % (_root, _nginx, _ng, _conf, _ng)) if _nginx else "true")
_wf = os.path.join(ROOT, "scripts", "web_front.py")
_web = lambda *args: subprocess.run([sys.executable, _wf] + list(args), capture_output=True, text=True, env=_wenv, timeout=60)
_r = _web("main")
_st = json.loads(_web("status").stdout)
_ms = open(os.path.join(_ng, "sites-available", "webui")).read()
_kpath = os.path.join(_ng, "sites-available", "klippeye")
_ks = open(_kpath).read() if os.path.exists(_kpath) else ""
check("1.94: «main»: the page on port 80 moved to the next free port (81 is taken), KlippEye on 80, a copy kept%s" % ("" if _nginx else " (nginx not installed here: its check skipped)"),
      _r.returncode == 0 and "listen 82 default_server;" in _ms and ("listen [::]:82 default_server;" in _ms or not _ipv6) and "listen 81;" in open(os.path.join(_ng, "sites-available", "webui2")).read()
      and _st["main"] is True and _st["moved"] == ["webui"] and os.path.islink(os.path.join(_ng, "sites-enabled", "klippeye")), _r.stdout + _r.stderr)
check("1.94: KlippEye's site: the camera as the previous page had it, Moonraker's WebSocket and uploads straight to Moonraker, the rest to the service",
      "proxy_pass http://mjpgstreamer1/;" in _ks and "location /websocket" in _ks and "location = /server/files/upload" in _ks and "location /api/files/" in _ks
      and "proxy_pass http://127.0.0.1:8085;" in _ks and "X-Forwarded-Proto $scheme" in _ks and "listen 443" not in _ks)
check("1.133.1: ... nginx asks KlippEye before the WebSocket, the two upload paths and (1.147.0) the camera (password, guests); 1.198.12: once, at server level",
      _ks.count("auth_request /_klippeye_auth;") == 1 and _ks.count("auth_request off;") == 2 and "location = /_klippeye_auth" in _ks and "proxy_pass http://127.0.0.1:8085/api/auth/check;" in _ks, _ks[:600])
_r2 = _web("main", "--https", os.path.join(_ng, "c.pem"), os.path.join(_ng, "k.pem")) if not _nginx else None
if _nginx:  # the real nginx checks the certificate files: a real one
    _hc_cert, _hc_key = _hr.ensure_certificate(os.path.join(_ng, "cert"), names=["printer"], addresses=[])
    _r2 = _web("main", "--https", _hc_cert, _hc_key)
_ks = open(_kpath).read() if os.path.exists(_kpath) else ""
check("1.94: with HTTPS: KlippEye also on 443 with the certificate; run again, nothing moves twice", _r2.returncode == 0 and "listen 443 ssl default_server;" in _ks and "listen 82 default_server;" in open(os.path.join(_ng, "sites-available", "webui")).read(), _r2.stdout + _r2.stderr)
# 1.175.1: a plugin installed after the move adds its panel to the moved page's site file: run again, it is on port 80 too
_wsite = os.path.join(_ng, "sites-available", "webui")
_wtext = open(_wsite).read()  # read before opening for writing: "w" empties the file at once
open(_wsite, "w").write(_wtext.replace("    location / {", "    location ^~ /server/phase-correction/ {\n        alias %s/;\n    }\n    location / {" % _ng, 1))
_r5 = _web("main")
_ks = open(_kpath).read() if os.path.exists(_kpath) else ""
check("1.175.1: a panel added later to the page that had port 80 is on KlippEye's site after «main» again (nginx accepts it)",
      _r5.returncode == 0 and "location ^~ /server/phase-correction/ {\n        alias %s/;" % _ng in _ks and _ks.count("location /webcam/") == 1, _r5.stdout + _r5.stderr + _ks)
_quoted = "server {\n" + "".join("    location %s {\n        proxy_pass http://apiserver;\n    }\n" % where for where in
                               ('"/printer"', "/printer/gcode/", "= /printer/emergency_stop", "^~ '/printer/'", '"/websocket"', "/server/phase-correction/", '"/webcam2/"', "/webcam2/")) + "}\n"
_copied = [block.split("{")[0].strip() for block in _front.merged(_quoted)]
check("1.201.20: a location in quotes, or deeper under /printer/, is not copied onto port 80; the panels' and the cameras' stay, once",
      _copied == ["location /server/phase-correction/", 'location "/webcam2/"'], _copied)
_r3 = _web("restore")
check("1.94: «restore»: the previous page back on port 80, KlippEye's site and the copies gone",
      _r3.returncode == 0 and "listen 80 default_server;" in open(os.path.join(_ng, "sites-available", "webui")).read() and not os.path.exists(os.path.join(_ng, "sites-available", "klippeye"))
      and not os.path.lexists(os.path.join(_ng, "sites-enabled", "klippeye")) and not os.path.exists(os.path.join(_ng, "klippeye-backup")), _r3.stdout + _r3.stderr)
_bad = dict(_wenv, KLIPPEYE_NGINX_TEST="false")
_r4 = subprocess.run([sys.executable, _wf, "main"], capture_output=True, text=True, env=_bad, timeout=60)
check("1.94: nginx refusing the new configuration: everything put back as it was",
      _r4.returncode == 1 and "put back" in _r4.stdout and "listen 80 default_server;" in open(os.path.join(_ng, "sites-available", "webui")).read() and not os.path.exists(os.path.join(_ng, "sites-available", "klippeye")), _r4.stdout)
# 1.201.11: the owner's cookie never leaves for Moonraker or a camera: the site's map, run by a real nginx
if _nginx:
    class _Cookies(_hs.BaseHTTPRequestHandler):
        def do_GET(self):
            body = (self.headers.get("Cookie") or "").encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    _cookies = _hs.ThreadingHTTPServer(("127.0.0.1", 0), _Cookies)
    threading.Thread(target=_cookies.serve_forever, daemon=True).start()
    with socket.socket() as _probe:
        _probe.bind(("127.0.0.1", 0))
        _cport = _probe.getsockname()[1]
    _map = re.search(r"^map \$http_cookie \$klippeye_cookie \{.*?^\}", _front.site_text([]), re.M | re.S)
    _cconf = os.path.join(_ng, "cookie.conf")
    open(_cconf, "w").write("daemon off;\npid %s/cookie.pid;\nerror_log %s/cookie.log;\nevents {}\nhttp {\n    access_log off;\n" % (_ng, _ng)
                            + "".join("    %s_temp_path %s/c_%s;\n" % (kind, _ng, kind) for kind in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
                            + (_map.group(0) if _map else "") + "\n    server {\n        listen 127.0.0.1:%d;\n        location / {\n"
                            "            proxy_set_header Cookie $klippeye_cookie;\n            proxy_pass http://127.0.0.1:%d;\n        }\n    }\n}\n" % (_cport, _cookies.server_address[1]))
    _proc = subprocess.Popen([_nginx, "-p", _ng, "-c", _cconf, "-e", _ng + "/cookie.log"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _got = {}
    for _sent_cookie in ("a=1; klippeye_session=x.y; b=2", "klippeye_session=x.y; b=2", "a=1; klippeye_session=x.y", "klippeye_session=x.y", "a=1; b=2", "xklippeye_session=1; a=2"):
        for _try in range(50):
            try:
                _got[_sent_cookie] = _ur.urlopen(_ur.Request("http://127.0.0.1:%d/" % _cport, headers={"Cookie": _sent_cookie}), timeout=2).read().decode()
                break
            except OSError:
                time.sleep(0.1)
    _proc.terminate()
    _proc.wait(10)
    _cookies.shutdown()
    check("1.201.11: through a real nginx, klippeye_session is taken out of the Cookie header (first, middle, last, alone); the others pass as they were",
          list(_got.values()) == ["a=1; b=2", "b=2", "a=1", "", "a=1; b=2", "xklippeye_session=1; a=2"], _got)

# the service's side: /api/web (the script run with sudo -n: replaced here) and the slicers' OctoPrint-style questions
_wb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"values": {"enabled": False}})
_wc = _wb.app.test_client()
_calls = []
_wb.web_run = lambda arguments: (_calls.append(arguments), (False, "sudo"))[1]
_wr = _wc.post("/api/web", json={"main": True})
check("1.94: /api/web without the administrator's rights: refused with the command to run", _wr.status_code == 409 and _wr.get_json()["command"] == "klippeye web main" and _calls == [["main"]], _wr.get_json())
_wb.web_run = lambda arguments: (_calls.append(arguments), (True, "done"))[1]
_wr = _wc.post("/api/web", json={"main": False})
check("1.94: /api/web give back: restore", _wr.status_code == 200 and _calls[-1] == ["restore"], _wr.get_json())
_v = _wc.get("/api/version", headers={"X-Api-Key": "", "User-Agent": "OrcaSlicer/2.3.0"})
_mine = _wc.get("/api/version").get_json()
check("1.94: /api/version: a slicer's question goes to Moonraker, the dashboard's stays KlippEye's", "release" in _mine and (_v.status_code != 200 or "release" not in (_v.get_json(silent=True) or {})), [_v.status_code, _v.data[:120]])
_seen = []
_orig_proxy = _wb.proxy_moonraker
_wb.proxy_moonraker = lambda path: (_seen.append(path), ("proxied", 200))[1]
_wc.post("/api/files/local", data=b"x")
_wc.get("/api/job")
_wc.get("/api/printer", headers={"X-Api-Key": "abc"})
check("1.94: OctoPrint's upload, job and printer questions go to Moonraker", _seen == ["api/files/local", "api/job", "api/printer"], _seen)
_wb.proxy_moonraker = _orig_proxy
# 1.133.1: an upload through the service goes on to Moonraker as it is read (a big G-code never whole in memory)
_sent = {}
_orig_request = _wb.requests.request
def _capture(method, url, data=None, headers=None, **kw):
    sent = _wb.requests.Request(method, url, data=data, headers=headers).prepare()  # the headers requests really sends
    _sent.update(url=url, streamed=hasattr(data, "read"), length=sent.headers.get("Content-Length"), chunked="Transfer-Encoding" in sent.headers,
                 timeout=kw.get("timeout"), body=data.read() if hasattr(data, "read") else data)
    raise _wb.requests.RequestException("captured")
_wb.requests.request = _capture
_wc.post("/api/printer/command", data=b'{"commands": ["G28"]}', content_type="application/json")
check("1.201.20: a slicer's JSON command still goes on to Moonraker with its body", _sent.get("body") == b'{"commands": ["G28"]}' and _sent.get("length") == "21", {k: v for k, v in _sent.items() if k != "url"})
_wc.post("/server/files/upload", data=b"G1 X1\n" * 1000, content_type="application/octet-stream")
check("1.133.1: an upload goes on to Moonraker as a stream, with its length (not chunked too) and the long wait", _sent.get("streamed") is True and _sent.get("length") == "6000" and _sent.get("chunked") is False
      and _sent.get("body") == b"G1 X1\n" * 1000 and _sent.get("timeout") == (5, 600), {k: v for k, v in _sent.items() if k != "body"})
_wc.get("/server/info")
check("... a question without a body is sent as before", _sent.get("streamed") is False and _sent.get("body") == b"", {k: v for k, v in _sent.items() if k != "body"})
_wb.requests.request = _orig_request

# 1.100.1 review: the logs read from their end (a log of hundreds of MB no longer read whole); /api/gcode
_lf = os.path.join(tmp(), "klippy.log")
with open(_lf, "w") as _h:
    for _i in range(300000):
        _h.write("line %d of a long log\n" % _i)
_rv = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"values": {"enabled": False}})
check("1.100.1: log_tail: the last lines of a big log, the first one read cut never shown", _rv.log_tail(_lf, 3) == ["line 299997 of a long log\n", "line 299998 of a long log\n", "line 299999 of a long log\n"]
      and _rv.log_tail(_lf, 2, block=5) == ["line 299998 of a long log\n", "line 299999 of a long log\n"])
_rc = _rv.app.test_client()
fake.scripts.clear()
_rc.post("/api/gcode", json={"script": "M115"})
_rc.post("/api/gcode", json={"gcode": "G28 X"})   # 1.198.22: not a way either
_rc.post("/api/gcode", data="M400", content_type="text/plain")   # 1.198.21: not a way any more
_rc.post("/api/gcode?script=M114")
_empty = _rc.post("/api/gcode", json={"other": 1})
check("1.198.21: /api/gcode takes {script} only: {gcode}, plain text and ?script= send nothing, nothing to send is refused", fake.scripts == ["M115"] and _empty.status_code == 400, fake.scripts)

# 1.201.22: a command longer than 5 s (a G28) is waited for as the proxy waits; past that wait it is not called a failure of the command
fake.state["gcode_delay"] = 6
_slow = _rc.post("/api/gcode", json={"script": "G28"})
check("1.201.22: /api/gcode waits for a command that takes 6 s", _slow.status_code == 200 and _slow.get_json()["result"] == "ok", (_slow.status_code, _slow.get_json()))
fake.state["gcode_delay"] = 2
_wait, _rv.moonraker_wait = _rv.moonraker_wait, lambda path, body: 0.5
_slow = _rc.post("/api/gcode", json={"script": "G28"})
_rv.moonraker_wait, fake.state["gcode_delay"] = _wait, 0
check("... past the wait: 502 and the proxy's words", _slow.status_code == 502 and _slow.get_json()["error"] == "Moonraker did not answer in time", (_slow.status_code, _slow.get_json()))
_url, _rv.MOONRAKER_URL = _rv.MOONRAKER_URL, "http://127.0.0.1:1"
_gone = _rc.post("/api/gcode", json={"script": "G28"})
_rv.MOONRAKER_URL = _url
check("... nobody there: «not reachable», never the library's words", _gone.status_code == 502 and _gone.get_json()["error"] == "Moonraker is not reachable", (_gone.status_code, _gone.get_json()))

# 1.201.2: Moonraker (Tornado 6.5.3 and later) calls a refusal with a line break «Unknown»: the words are in its traceback
_words = "Extrude below minimum temp\nSee the 'min_extrude_temp' config option for details"
fake.state["gcode_fail"] = {"code": 400, "message": "Unknown", "traceback": "Traceback (most recent call last):\n  File \"x.py\"\nmoonraker.utils.exceptions.ServerError: "
                            + _words + "\n\n\nThe above exception was the direct cause of the following exception:\n\nTraceback (most recent call last):\n..."}
_p = _rc.post("/printer/gcode/script", json={"script": "G1 E5"})
check("1.201.2: a refusal Moonraker calls «Unknown» reaches the page with Klipper's words", _p.status_code == 400 and _p.get_json()["error"]["message"] == _words, _p.get_json())
_g = _rc.post("/api/gcode", json={"script": "G1 E5"})
check("... /api/gcode passes the refusal on: the status and the words", _g.status_code == 400 and _g.get_json()["error"] == _words, (_g.status_code, _g.get_json()))
_why = []
for _call in (lambda: _rv._klipper_gcode("G1 E5", 5), lambda: _rv._schedule_start_print("a.gcode")):
    try:
        _call()
    except Exception as _e:
        _why.append(str(getattr(_e, "values", None) or _e))
check("... the calibration and a scheduled print say them too", len(_why) == 2 and all("min_extrude_temp" in w for w in _why), _why)
# 1.204.1: since December 2026 Moonraker calls every refusal by the status' own name; the words are only in the traceback
fake.state["gcode_fail"] = {"code": 400, "message": "Bad Request", "traceback": "Traceback (most recent call last):\n\n  File \"x.py\"\n\nmoonraker.utils.exceptions.ServerError: Must home axis first: 10.000 0.000 0.000 [0.000]\n"}
_p = _rc.post("/printer/gcode/script", json={"script": "G1 X10"})
_g = _rc.post("/api/gcode", json={"script": "G1 X10"})
check("1.204.1: a refusal Moonraker calls «Bad Request» reaches the page with Klipper's words",
      _p.get_json()["error"]["message"] == _g.get_json()["error"] == "Must home axis first: 10.000 0.000 0.000 [0.000]" and _p.status_code == _g.status_code == 400, (_p.get_json(), _g.get_json()))
# 1.201.8: a start Moonraker answers late (Klipper heating, homing) is a print that started, not a missed one
_sched = _rv.print_schedule.PrintSchedule(tmp(), lambda path, data: open(path, "w").write(json.dumps(data)), lambda: 1000)
_sched.add("a.gcode", 1000)
_post = _rv.requests.post


def _late(*a, **k):
    raise _rv.requests.ReadTimeout("read timeout=15")


_rv.requests.post = _late
try:
    _done = _sched.tick(lambda: {"klippy": "ready", "print": "standby"}, _rv._schedule_start_print)
finally:
    _rv.requests.post = _post
check("1.201.8: a scheduled print whose start answers late is «started»", [e["status"] for e in _done] == ["started"], _done)
fake.state["gcode_fail"] = None
_ok = _rc.post("/printer/gcode/script", json={"script": "M115"})
check("... a 200 passes unchanged", _ok.status_code == 200 and _ok.data == b'{"result":"ok"}', _ok.data)

# 1.100: Home Assistant / MQTT (backend/mqtt_client.py, mqtt_bridge.py, printer_lights.py) against a small broker
import printer_lights as _pl  # noqa: E402
import mqtt_bridge as _mb  # noqa: E402
import mqtt_client as _mq  # noqa: E402
import select  # noqa: E402
try:
    _mq.read_packet(__import__("io").BytesIO(b"\x30\xff\xff\xff\x7f" + b"\x00" * 100))  # a length of 268 MB
    _big = False
except _mq.MqttError as _e:
    _big = "too large" in str(_e)  # refused for its size, not because the short stream ended
check("1.198.12: read_packet refuses a packet over 64 KB (it does not wait for 268 MB)", _big)
from fake_mqtt_broker import FakeBroker  # noqa: E402

_objs = ["neopixel LUCI", "output_pin case_light", "output_pin buzzer", "led_effect idle", "extruder"]
_cf = {"settings": {"gcode_macro luci_on": {}, "gcode_macro luci_off": {}, "gcode_macro _hidden": {}, "gcode_macro park": {},
                    "led_effect idle": {"leds": "neopixel:LUCI (1-10)"}}}   # 1.198.22: the effects are read from settings, as the dashboard does
_outs = _pl.outputs_from(_objs, _cf)
_names = [("fan_generic", "Chamber fan", "fan"), ("heater_generic", "chamber heater", "heater"), ("output_pin", "Case light", "Case"),
          ("temperature_fan", "mcu fan", "mcu"), ("neopixel", "my strip", "strip"), ("filament_switch_sensor", "runout sensor", "sensor"),
          ("pwm_tool", "a b", "a"), ("servo", "a b", "a"), ("output_pin", "caselight", "caselight")]
check("1.201.7: names with spaces: the word Klipper knows each section by", [_pl.gcode_name(k, n) for k, n, _w in _names] == [w for _k, _n, w in _names], [_pl.gcode_name(k, n) for k, n, _w in _names])
check("... a light's commands carry that word", _pl.switch_commands({"kind": "output_pin", "name": "Case light", "effects": []}, {})[0] == "SET_PIN PIN=Case VALUE=1"
      and _pl.switch_commands({"kind": "neopixel", "name": "my strip", "effects": []}, {})[1].startswith("SET_LED LED=strip RED=0"))
check("1.100: the outputs that may be lights, with the effects drawn on them", [o["object"] for o in _outs] == ["neopixel LUCI", "output_pin case_light", "output_pin buzzer"]
      and _outs[0]["effects"] == ["led_effect idle"], _outs)
_found = _pl.resolve({"configured": False}, _outs, _pl.macros_from(_cf), {"STOP_LED_EFFECTS": ""})
check("1.100: as the dashboard: the LUCI macros (read on the LED of the same name), the pin named as a light; not the buzzer",
      [(l["id"], l["on"], l["object"]["object"] if l["object"] else None) for l in _found] == [("m-luci-on", "LUCI_ON", "neopixel LUCI"), ("o-output-pin-case-light", "SET_PIN PIN=case_light VALUE=1", "output_pin case_light")], _found)
_odd = _pl.outputs_from(["output_pin chamber_heater_relay", "output_pin psu_enabled", "output_pin caselight", "pca9632 status", "output_pin case_fan"], {})
check("1.153.0: pins that are not lights (a relay, «psu_enabled», a case fan) are not lights; «caselight» and a pca9632 are",
      [l["object"]["object"] for l in _pl.resolve({"configured": False}, _odd, [], {})] == ["output_pin caselight", "pca9632 status"], _pl.detect(_odd, []))
_mine = _pl.resolve({"configured": True, "items": [{"id": "x", "name": "Strip", "mode": "object", "object": "neopixel LUCI"}, {"id": "y", "mode": "gcode", "onGcode": "", "offGcode": "M5"}]}, _outs, [], {"STOP_LED_EFFECTS": ""})
check("1.100: the person's list: a LED switched with SET_LED (its effects stopped first); a light without both commands left out",
      len(_mine) == 1 and _mine[0]["off"].startswith('STOP_LED_EFFECTS LEDS="neopixel:LUCI"') and "SET_LED LED=LUCI RED=0" in _mine[0]["off"], _mine)
check("1.100: a light's state from its output or its effect", _pl.is_on({"neopixel LUCI": {"color_data": [[0, 0, 0, 0]]}, "led_effect idle": {"enabled": True}}, _mine[0]) is True
      and _pl.is_on({"neopixel LUCI": {"color_data": [[0, 0, 0, 0]]}, "led_effect idle": {"enabled": False}}, _mine[0]) is False and _pl.is_on({}, _mine[0]) is None)
check("1.100: settings checked: no address with it on, a topic with + refused, the scheme taken off the address",
      _raises(lambda: _mb.clean({"enabled": True})) is not None and _raises(lambda: _mb.clean({"base_topic": "a/+/b"})) is not None
      and _mb.clean({"host": "mqtt://ha.local:1883/".replace(":1883", ""), "port": "1884"})["host"] == "ha.local" and _mb.clean({"port": "1884"})["port"] == 1884)
_st = _mb.build_state({"print_stats": {"state": "printing", "filename": "Benchy.gcode", "print_duration": 600, "info": {"current_layer": 12, "total_layer": 100}},
                       "display_status": {"progress": 0.25}, "extruder": {"temperature": 215.04, "target": 215}, "webhooks": {"state": "ready"}}, {"state": "watching"}, now=1000)
check("1.100: the state published: progress, time left from the file, layer, temperatures", _st["progress"] == 25.0 and _st["remaining"] == 1800 and _st["layer"] == 12
      and _st["nozzle"] == 215.0 and _st["bed"] is None and _st["ai"] == "watching" and _st["ai_alarm"] is False and _st["eta"], _st)
check("1.100: Klipper in shutdown: state error", _mb.build_state({"print_stats": {"state": "printing"}, "webhooks": {"state": "shutdown"}})["state"] == "error")

_broker = FakeBroker("ha", "secret")
check("1.100: test of the connection: a wrong password said, the right one accepted",
      _mq.test_connection("127.0.0.1", _broker.port, "ha", "nope") == (False, "wrong user name or password") and _mq.test_connection("127.0.0.1", _broker.port, "ha", "secret") == (True, ""))
_ms = {"print_stats": {"state": "printing", "filename": "a.gcode", "print_duration": 600}, "display_status": {"progress": 0.5},
       "virtual_sdcard": {"progress": 0.5, "file_position": 6000}, "metadata": {"gcode_start_byte": 4000, "gcode_end_byte": 12000}}
_st = _mb.build_state(_ms)
check("1.201.5: MQTT publishes the figure from the G-code's first byte, and the time left from it", _st["progress"] == 25.0 and _st["remaining"] == 1800, _st)
check("... and asks Klipper for the position and the size", {"file_position", "file_size"} <= set(_mb.PRINT_OBJECTS["virtual_sdcard"]), _mb.PRINT_OBJECTS)
_sent = []
_status = {"print_stats": {"state": "printing", "filename": "Benchy.gcode", "print_duration": 600}, "display_status": {"progress": 0.5},
           "webhooks": {"state": "ready"}, "neopixel LUCI": {"color_data": [[1, 1, 1, 0]]}}
_mset = _mb.clean({"enabled": True, "host": "127.0.0.1", "port": _broker.port, "username": "ha", "password": "secret"})
_br = _mb.Bridge(_mset, lambda objects: _status, lambda: {"state": "watching", "alarm": False}, lambda: _found, lambda word: _sent.append(word) or True,
                 lambda script: _sent.append(script) or True, lambda: {"identifiers": ["klippeye_test"], "name": "Voron"}, node="voron", say=lambda t: {"State": "Stato"}.get(t, t))
_br.INTERVAL = 0.2
_br.start()
wait_for(lambda: "klippeye/voron/state" in _broker.retained, 10)   # the last one it publishes in a round
_cfg = {t: json.loads(v) for t, v in _broker.retained.items() if t.endswith("/config")}
check("1.100: connected: online, the values on their topics, the JSON state", _br.status()["connected"] and _broker.retained.get("klippeye/voron/availability") == b"online"
      and _broker.retained["klippeye/voron/status/progress"] == b"50.0" and _broker.retained["klippeye/voron/status/remaining"] == b"600"
      and json.loads(_broker.retained["klippeye/voron/state"])["file"] == "Benchy.gcode" and _broker.retained.get("klippeye/voron/status/layer") == b"None", sorted(_broker.retained))
check("1.100: Home Assistant's discovery: one device, names in the language of the notifications, pause / resume buttons, a light per light; no cancel button",
      _cfg["homeassistant/sensor/klippeye_voron/state/config"]["name"] == "Stato" and all(c["device"]["name"] == "Voron" for c in _cfg.values())
      and "homeassistant/button/klippeye_voron/pause/config" in _cfg and "homeassistant/button/klippeye_voron/cancel/config" not in _cfg
      and _cfg["homeassistant/light/klippeye_voron/light_m_luci_on/config"]["command_topic"] == "klippeye/voron/light/m-luci-on/set", sorted(_cfg))
check("1.100: the light's state from its LED", _broker.retained.get("klippeye/voron/light/m-luci-on/state") == b"ON")
_broker.publish("klippeye/voron/command", "resume")
_broker.publish("klippeye/voron/command", "cancel")
_broker.publish("klippeye/voron/command", "pause")
_broker.publish("klippeye/voron/light/m-luci-on/set", "OFF")
wait_for(lambda: len(_sent) >= 2, 5)
check("1.100: commands: pause while printing, the light's off macro; resume (not paused) and cancel (not allowed) ignored", sorted(_sent) == ["LUCI_OFF", "pause"], _sent)
_broker.drop_clients()
wait_for(lambda: _broker.retained.get("klippeye/voron/availability") == b"offline", 5)
_was_offline = _broker.retained.get("klippeye/voron/availability") == b"offline"
wait_for(lambda: _br.status()["connected"] and _broker.retained.get("klippeye/voron/availability") == b"online", 15)
check("1.100: the broker drops the connection: the last will says offline, then KlippEye connects again by itself", _was_offline and _broker.retained.get("klippeye/voron/availability") == b"online")
_br.stop(remove_discovery=True)
wait_for(lambda: _broker.retained.get("klippeye/voron/availability") == b"offline" and not [t for t in _broker.retained if t.endswith("/config")], 5)   # 1.201.22: not a fixed wait
check("1.100: switched off: offline, and the entities removed from Home Assistant", _broker.retained.get("klippeye/voron/availability") == b"offline"
      and not [t for t in _broker.retained if t.endswith("/config")], sorted(_broker.retained))
# the service's routes: the password is never sent back, a test with the saved one, saving applies at once
_mbk = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"values": {"enabled": False}})
_mc = _mbk.app.test_client()
_mbk._mqtt_read_lights = lambda: []
_g = _mc.get("/api/mqtt").get_json()
check("1.100: /api/mqtt: off at first, the default topic from the host name", _g["enabled"] is False and _g["running"] is None and _g["default_base_topic"].startswith("klippeye/") and "password" not in _g, _g)
check("1.100: on without an address: refused, in the language of the page", _mc.post("/api/mqtt", json={"enabled": True}, headers={"Accept-Language": "it"}).get_json()["error"] == "Scrivi l'indirizzo del broker.")
_p = _mc.post("/api/mqtt", json={"enabled": True, "host": "127.0.0.1", "port": _broker.port, "username": "ha", "password": "secret", "allow_cancel": True}).get_json()
check("1.100: saved: running, the password kept on the Raspberry (600) and not sent back", _p["enabled"] and _p["has_password"] and "password" not in _p and _p["running"] is not None
      and oct(os.stat(_mbk.MQTT_FILE).st_mode & 0o777) == "0o600" and json.load(open(_mbk.MQTT_FILE))["password"] == "secret", _p)
check("1.100: test with the saved password (the field left empty)", _mc.post("/api/mqtt/test", json={"host": "127.0.0.1", "port": _broker.port, "username": "ha"}).get_json() == {"ok": True, "error": ""})
wait_for(lambda: (_mc.get("/api/mqtt").get_json()["running"] or {}).get("connected"), 10)
check("1.100: the service's bridge connected to the broker", (_mc.get("/api/mqtt").get_json()["running"] or {}).get("connected") is True, _mc.get("/api/mqtt").get_json())
_mc.post("/api/mqtt", json={"enabled": False})
check("1.100: switched off from the page: stopped", _mc.get("/api/mqtt").get_json()["running"] is None)
_broker.close()

import types  # noqa: E402

# 1.201.9: retained commands, a broker that goes silent, a pause that takes its time
_broker = FakeBroker()
_broker.publish("klippeye/voron/command", "pause", retain=True)
_got = []
_cl = _mq.MqttClient("127.0.0.1", _broker.port, subscriptions=["klippeye/voron/command"], on_message=lambda *a: _got.append(a))
_cl.start()
wait_for(lambda: _got, 5)
_broker.publish("klippeye/voron/command", "pause")
wait_for(lambda: len(_got) == 2, 5)
_cl.stop()
_sent = []
_br = _mb.Bridge(_mb.clean({"host": "127.0.0.1"}), None, None, None, lambda word: _sent.append(word) or True, None, None, node="voron")
_br.last["state"] = "printing"
for _topic, _payload, _retain in _got:
    _br.on_message(_topic, _payload, _retain)
check("1.201.9: the client says which message is retained, and a retained «pause» does nothing: only the other one pauses",
      [a[2] for a in _got] == [True, False] and _br._actions.qsize() == 1, (_got, _br._actions.qsize()))
_broker.close()

_broker = FakeBroker()
_broker.mute = True  # it takes the connection, then never answers a ping
_cl = _mq.MqttClient("127.0.0.1", _broker.port, keepalive=2)
_t0 = time.time()
_cl.start()
wait_for(lambda: _cl.error, 12)
_took, _why = time.time() - _t0, _cl.error
_again = wait_for(lambda: len(_broker.connects) >= 2, 12)
check("1.201.9: a broker that stops answering: closed after one and a half keep-alives, connected again",
      _again and _took >= 3 and _why == "the broker stopped answering", (_again, _took, _why))
_cl.stop()
_broker.mute = False
_cl = _mq.MqttClient("127.0.0.1", _broker.port, keepalive=2)
_n = len(_broker.connects)
_cl.start()
time.sleep(5)
check("... one that answers its pings stays connected", len(_broker.connects) == _n + 1 and _cl.connected, (_broker.connects, _cl.error))
_cl.stop()
_broker.close()

_broker = FakeBroker()
_go, _started, _sent = _th.Event(), [], []


def _slow_action(word):
    _started.append(word)
    _go.wait(10)
    _sent.append(word)
    return True


_br = _mb.Bridge(_mb.clean({"enabled": True, "host": "127.0.0.1", "port": _broker.port}), lambda objects: _status, lambda: {}, lambda: _found, _slow_action,
                 lambda script: _sent.append(script) or True, lambda: {"identifiers": ["x"]}, node="voron")
_br.INTERVAL = 0.2
_br.start()
wait_for(lambda: _br.last.get("state") == "printing" and _br.lights, 10)
_broker.publish("klippeye/voron/command", "pause")
_broker.publish("klippeye/voron/command", "pause")
_broker.publish("klippeye/voron/light/m-luci-on/set", "OFF")
wait_for(lambda: _sent, 5)
check("1.201.9: while a pause waits for its macro a light command goes through; the second pause waits its turn",
      _sent == ["LUCI_OFF"] and _started == ["pause"], (_sent, _started))
_go.set()
wait_for(lambda: len(_sent) == 3, 5)
check("... and runs after it", _sent == ["LUCI_OFF", "pause", "pause"], _sent)
_br.stop()
_broker.close()

_broker = FakeBroker()
_cl = _mq.MqttClient("127.0.0.1", _broker.port, will=("k/availability", "offline", True), subscriptions=["k/command"])
_cl.connect_once()
select.select([_cl.sock], [], [], 5)  # the answer to the subscription is there, and nobody reads it
for _n in range(20):
    _cl.publish("k/%d" % _n, "x", retain=True)
_cl.publish("k/availability", "bye", retain=True)
_cl.stop()
wait_for(lambda: "k/availability" in _broker.retained, 5)
check("1.202.0: closed with an answer of the broker unread: all that was sent before gets there, and no last will",
      len(_broker.retained) == 21 and _broker.retained["k/availability"] == b"bye", _broker.retained)
_broker.close()

_go, _started, _now = _th.Event(), [], {"print_stats": {"state": "printing"}}
_br = _mb.Bridge(_mb.clean({"host": "127.0.0.1"}), lambda objects: _now, None, None, _slow_action, None, None, node="voron")
_br.last["state"] = "printing"
_acting = _th.Thread(target=_br._act, daemon=True)
_acting.start()
_br.on_message(_br.base + "/command", b"pause")
_br.on_message(_br.base + "/command", b"pause")
wait_for(lambda: _started, 5)
_now = {"print_stats": {"state": "paused"}}  # the first pause took; the person has not resumed yet
_go.set()
wait_for(lambda: (_br.last_command or {}).get("ok") is False, 5)
check("1.201.9: a command that waited looks at the print again: the second «pause» is not sent",
      _started == ["pause"] and (_br.last_command or {}).get("why") == "state paused", (_started, _br.last_command))
_br._actions.put(None)

_broker = FakeBroker()
_jump = [0]
_mq.time = types.SimpleNamespace(time=lambda: time.time() + _jump[0], monotonic=time.monotonic)
_cl = _mq.MqttClient("127.0.0.1", _broker.port, keepalive=2)
_cl.start()
wait_for(lambda: _cl.connected, 5)
_jump[0] = 3600  # the network sets the clock of a Raspberry without a clock battery
time.sleep(3)
check("1.201.9: a jump of the wall clock does not drop a healthy connection", len(_broker.connects) == 1 and _cl.connected, (_broker.connects, _cl.error))
_cl.stop()
_mq.time = time
_broker.close()

_ms = {"print_stats": {"state": "printing", "print_duration": 600, "filament_used": 1000}, "virtual_sdcard": {"progress": 0.25},
       "metadata": {"filament_total": 3000, "estimated_time": 1800}}
check("1.201.9: MQTT's time left is the page's: the average of file, filament and slicer", _mb.build_state(_ms)["remaining"] == 1418, _mb.build_state(_ms))

# 1.201.12: red with Flask 1.1.2 only (Debian 11, CI runs it there): a plugin's page sent with send_from_directory(max_age=...)
_pb = load_brain(NEW_BRAIN, tmp(), fake=fake)
_pd = tmp()
open(os.path.join(_pd, "index.html"), "w").write("panel")
_pb._PLUGIN_PAGES.update(pages=[{"id": "phase_correction", "dir": _pd}], at=time.monotonic())
_pr = _pb.app.test_client().get("/server/phase-correction/")
check("1.201.12: a plugin's page comes with 200, with Flask 1.1.2 too", _pr.status_code == 200 and _pr.data == b"panel", _pr.status_code)

# 1.204.0: TMC Autotune's motor list, and the drivers' live values on the /api/printer read
_mtb = load_brain(NEW_BRAIN, tmp(), fake=fake, brain_json={"values": {"enabled": False}})
_mtc = _mtb.app.test_client()
_kl = tmp()
fake.state["klipper_path"] = _kl
_j = _mtc.get("/api/tune/motors")
check("1.204.0: /api/tune/motors without the plugin: not installed, no motors, 200", _j.status_code == 200 and _j.get_json() == {"installed": False, "motors": []}, _j.get_json())
os.makedirs(os.path.join(_kl, "klippy", "extras"))
open(os.path.join(_kl, "klippy", "extras", "autotune_tmc.py"), "w").write("")
open(os.path.join(_kl, "klippy", "extras", "motor_database.cfg"), "w").write("[motor_constants ldo-a]\nresistance: 1.2\ninductance: 0.002\nholding_torque: 0.5\nmax_current: 2\nsteps_per_revolution: 200\n")
_j = _mtc.get("/api/tune/motors").get_json()
check("... with the plugin: installed and the motors", _j == {"installed": True, "motors": [{"id": "ldo-a", "resistance": 1.2, "inductance": 0.002, "torque": 0.5, "current": 2.0, "steps": 200}]}, _j)
check("... a guest may read it", _mtb.access.guest_may("GET", "/api/tune/motors"))
_mtb.MOONRAKER_URL = "http://127.0.0.1:1"
_j = _mtc.get("/api/tune/motors")
check("... Moonraker down: not installed, 200", _j.status_code == 200 and _j.get_json() == {"installed": False, "motors": []}, _j.get_json())
fake.state.pop("klipper_path")
_ex = _mtb.printer_extras("tmc2240 extruder,tmc5160 stepper_x,tmcx stepper_x,phase_correction,gcode_macro X")
check("... with= lets a driver through, with its current and temperature, and the plugin's profile_problems",
      _ex == {"tmc2240 extruder": ["run_current", "temperature"], "tmc5160 stepper_x": ["run_current", "temperature"], "phase_correction": _mtb.PRINTER_EXTRAS["phase_correction"]}
      and "profile_problems" in _ex["phase_correction"], _ex)

_names = ["idle_timeout", "manual_probe", "phase_correction", "bed_screws"] + ["temperature_sensor t%d" % n for n in range(12)] + ["tmc2209 stepper_z%d" % n for n in range(9)]
_ex = _mtb.printer_extras(",".join(_names))
check("... with= has room for the fixed names, twelve sensors and nine drivers", list(_ex) == _names, list(_names)[len(_ex):])
finish()
