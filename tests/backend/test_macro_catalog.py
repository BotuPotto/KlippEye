"""Review 1.116: backend/macro_catalog.py (what /api/macros/list answers): the parameters of a macro and their defaults,
the three sources (Klipper's configuration, its object list, the files) and which one wins. No network: a fake http."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "backend"))
import macro_catalog as mc  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:400]) if (extra != "" and not cond) else ""), flush=True)


class Answer:
    def __init__(self, body, ok=True):
        self.ok, self._body = ok, body

    def json(self):
        return self._body


class Http:
    def __init__(self, config=None, objects=None, files=None, down=False):
        self.config, self.objects, self.files, self.down = config or {}, objects or [], files or [], down

    def get(self, url, timeout=None):
        if self.down:
            raise OSError("connection refused")
        if "objects/query?configfile" in url:
            return Answer({"result": {"status": {"configfile": {"config": self.config}}}})
        if url.endswith("/printer/objects/list"):
            return Answer({"result": {"objects": self.objects}})
        if "files/list?root=config" in url:
            return Answer({"result": [{"path": path} for path in self.files]})
        raise AssertionError(url)


params = mc.params_of("{% set s = params.SPEED|default(50)|int %}\nG1 X{params.X} F{params.speed} ; {params.T|default(\"a b\")} {params.F|float|default(1.5)}")
check("the parameters in order, once each, upper case", [p["name"] for p in params] == ["SPEED", "X", "T", "F"], params)
check("... their defaults and types", [(p["default"], p["type"]) for p in params] == [("50", "int"), ("", "text"), ("a b", "text"), ("1.5", "float")], params)
check("... a default belongs to its own parameter, not to one before it on the same line", params[1]["default"] == "")
check("no parameters: none", mc.params_of("G28\nG1 Z10") == [])

root = tempfile.mkdtemp()
config = os.path.join(root, "config")
os.makedirs(os.path.join(config, "macros"))
os.makedirs(os.path.join(config, ".git"))
with open(os.path.join(config, "printer.cfg"), "w") as handle:
    handle.write("[include macros/*.cfg]\n[gcode_macro PARK]\ndescription: Park the head\ngcode:\n  G1 X{params.X|default(10)} Y{params.Y}\n\n[printer]\nkinematics: corexy\n")
with open(os.path.join(config, "macros", "extra.cfg"), "w") as handle:
    handle.write("[gcode_macro _HELPER]\ngcode:\n  M400\n[gcode_macro NOT_LOADED]\ngcode:\n  M117 {params.MSG}\n[gcode_macro PARK]\ngcode:\n  G28\n")
with open(os.path.join(config, ".git", "old.cfg"), "w") as handle:
    handle.write("[gcode_macro FROM_GIT]\ngcode:\n  G28\n")
with open(os.path.join(config, "printer-20240101_120000.cfg"), "w") as handle:
    handle.write("[gcode_macro FROM_BACKUP]\ngcode:\n  G28\n")

found = mc.macros_in_text(open(os.path.join(config, "printer.cfg")).read(), os.path.join(config, "printer.cfg"))
check("a file's macro: its name, file, description, parameters; the section after it is not read into it",
      len(found) == 1 and found[0]["name"] == "PARK" and found[0]["file"] == "printer.cfg" and found[0]["description"] == "Park the head"
      and [p["name"] for p in found[0]["params"]] == ["X", "Y"] and found[0]["has_params"] is True, found)

http = Http(config={"gcode_macro PARK": {"gcode": "G1 X{params.X|default(5)}", "description": "From Klipper"}, "gcode_macro _HIDDEN": {"gcode": ""}, "printer": {}},
            objects=["gcode_macro PARK", "gcode_macro FROM_EXTENSION", "gcode_macro _HIDDEN", "toolhead"],
            files=["printer.cfg", "macros/extra.cfg", "printer-20240101_120000.cfg", "missing.cfg", "notes.txt"])
macros = mc.catalog("http://moonraker", http, config, [os.path.join(config, "shaketune")])
by_name = {macro["name"]: macro for macro in macros}
check("the three sources together, sorted by name; helpers (_) and dated copies left out", [m["name"] for m in macros] == ["FROM_EXTENSION", "NOT_LOADED", "PARK"], [m["name"] for m in macros])
check("... Klipper's own configuration wins over the files", by_name["PARK"]["source"] == "configfile" and by_name["PARK"]["description"] == "From Klipper" and by_name["PARK"]["params"][0]["default"] == "5", by_name["PARK"])
check("... a macro registered by an extension: from the object list", by_name["FROM_EXTENSION"]["source"] == "objects/list" and by_name["FROM_EXTENSION"]["params"] == [])
check("... a macro of a file Klipper has not loaded: from the file", by_name["NOT_LOADED"]["source"] == "filesystem" and by_name["NOT_LOADED"]["file"] == "extra.cfg")
check("... no G-code in the answer (the dashboard does not use it)", all("gcode" not in macro for macro in macros))

few = mc.catalog("http://moonraker", Http(), config, [])
check("Moonraker lists no files: the configuration folder is walked (not .git, not the dated copies)", [m["name"] for m in few] == ["NOT_LOADED", "PARK"], [m["name"] for m in few])
down = mc.catalog("http://moonraker", Http(down=True), config, [])
check("Moonraker down: the files are still read", "PARK" in [m["name"] for m in down])

shaketune = os.path.join(root, "klippain_shaketune")
os.makedirs(shaketune)
with open(os.path.join(shaketune, "commands.py"), "w") as handle:
    handle.write("def axes_shaper_calibration(gcmd):\n    pass\n")
with_st = {m["name"]: m for m in mc.catalog("http://moonraker", http, config, [shaketune, os.path.join(root, "nowhere")])}
check("Shake&Tune's folder is there: its commands are listed by name", all(name in with_st for name in mc.SHAKETUNE_COMMANDS) and with_st["BELT_TUNING"]["source"] == "shaketune_scan")
check("... without it they are not", "BELT_TUNING" not in by_name)

print("== 1.201.7: the macros KlippEye writes, rendered as Klipper does")
import re  # noqa: E402

import jinja2  # noqa: E402
import printer_macros as pm  # noqa: E402


def extrusions(kind, **lengths):
    """The E values of the template's G1 moves, rendered with Klipper's Jinja delimiters."""
    name, text = pm.template(kind)
    variables = {k: float(v) for k, v in re.findall(r"^variable_(\w+): *([\d.]+)", text, re.MULTILINE)}
    variables.update(lengths)
    body = "\n".join(line for line in text.split("\ngcode:\n", 1)[1].splitlines() if not line.strip().startswith("#"))
    printer = {"gcode_macro " + name: variables, "extruder": {"temperature": 250.0}, "toolhead": {"extruder": "extruder"}}
    out = jinja2.Environment("{%", "%}", "{", "}").from_string(body).render(printer=printer, params={})
    return [float(value) for value in re.findall(r"^\s*G1 E(-?[\d.]+)", out, re.MULTILINE)]


for length in (80, 300):
    moves = extrusions("unload", length=length)
    check("1.201.7: unload %d mm: no move over 45 mm, and they add up" % length, max(map(abs, moves)) <= 45 and abs(sum(moves[2:]) + length) < 0.001, moves)
    moves = extrusions("load", fast_length=length, slow_length=length)
    check("... load %d mm fast and %d mm slow the same" % (length, length), max(moves) <= 45 and abs(sum(moves) - 2 * length) < 0.001, moves)
written = "".join(text for _name, text in map(pm.template, pm.TEMPLATES))
check("1.201.21: load and unload read the temperature of the extruder in use",
      all("printer[printer.toolhead.extruder].temperature < t - 5" in pm.template(name)[1] and "printer.extruder" not in pm.template(name)[1] for name in ("load", "unload")))
check("... no template needs [respond]", "RESPOND" not in written and 'action_respond_info("KLIPPEYE_LIGHT_ON' in written)

print("== 1.209.0: pause at a layer, the three macros as Klipper runs them")
import ast  # noqa: E402

VERSION_PAUSE = "1.209.0"


class Klipper:
    """A tiny Klipper: renders a macro of the template, then applies SET_GCODE_VARIABLE and runs the other commands."""

    def __init__(self):
        name, text = pm.template("layer_pause")
        self.name, self.body, self.variables = name, {}, {}
        for part in re.split(r"(?m)^(?=\[)", text):
            found = pm.SECTION.findall(part)
            if not found:
                continue
            self.body[found[0]] = part.split("\ngcode:\n", 1)[1]
            self.variables[found[0]] = {k: ast.literal_eval(v) for k, v in re.findall(r"^variable_(\w+): *(.+)$", part, re.MULTILINE)}
        self.calls, self.base = [], []
        self.info = {"total_layer": None, "current_layer": None}
        self.now, self.start = 100.0, 100.0
        self.rate = 1.0   # how fast the board's clock runs

    def new_print(self, after=120):
        """The print on the bed is cancelled or over, and another begins (the same file or another one)."""
        self.now += after
        self.start = self.now
        self.info = {"total_layer": None, "current_layer": None}

    def run(self, line):
        name, _, rest = line.partition(" ")
        params = dict(word.split("=", 1) for word in rest.split())
        if name == "SET_PRINT_STATS_INFO_BASE":
            self.base.append(rest)
            total = params.get("TOTAL_LAYER")
            if total is not None:
                self.info = {"total_layer": int(total), "current_layer": 0}
            if "CURRENT_LAYER" in params and self.info["total_layer"] is not None:
                self.info["current_layer"] = int(params["CURRENT_LAYER"])
            return
        if name not in self.body:
            self.calls.append(name)
            return
        printer = {"gcode_macro " + n: dict(v) for n, v in self.variables.items()}
        printer["print_stats"] = {"info": dict(self.info), "total_duration": self.now - self.start}
        printer["toolhead"] = {"estimated_print_time": self.now * self.rate + 7.0}
        printer["virtual_sdcard"] = {"file_size": 1000}   # the same file every time
        out = jinja2.Environment("{%", "%}", "{", "}").from_string(self.body[name]).render(
            self.variables[name], printer=printer, params=params, rawparams=rest)
        for command in (c.strip() for c in out.splitlines()):
            if not command or command.startswith("#"):
                continue
            if command.startswith("SET_GCODE_VARIABLE "):
                words = dict(word.split("=", 1) for word in shlex.split(command)[1:])
                self.variables[words["MACRO"]][words["VARIABLE"]] = ast.literal_eval(words["VALUE"])
            else:
                self.run(command)

    def layer(self, n):
        self.now += 60
        self.run("SET_PRINT_STATS_INFO CURRENT_LAYER=%d" % n)

    def print_to(self, first, last):
        """The layers at which a macro was called: [(layer, name)]."""
        fired = []
        for n in range(first, last + 1):
            before = len(self.calls)
            self.layer(n)
            fired += [(n, call) for call in self.calls[before:]]
        return fired


def printing(at=5, total=40):
    k = Klipper()
    k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=%d" % total)
    k.print_to(1, at)
    return k


import shlex  # noqa: E402

k = Klipper()
check(VERSION_PAUSE + ": three macros, the first is SET_PAUSE_AT_LAYER", k.name == "SET_PAUSE_AT_LAYER" and sorted(k.body) == ["SET_PAUSE_AT_LAYER", "SET_PAUSE_NEXT_LAYER", "SET_PRINT_STATS_INFO"], sorted(k.body))
check("... SET_PRINT_STATS_INFO takes the place of Klipper's", "\nrename_existing: SET_PRINT_STATS_INFO_BASE\n" in pm.template("layer_pause")[1])
check("... its variables", k.variables["SET_PRINT_STATS_INFO"] == {"pause_next_layer": {"enable": False, "call": "PAUSE"}, "pause_at_layer": {"enable": False, "layer": 0, "call": "PAUSE"}, "started": 0}, k.variables["SET_PRINT_STATS_INFO"])
k = printing()
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12")
check("... 12 asked at layer 5: PAUSE when 12 begins, once", k.print_to(6, 20) == [(12, "PAUSE")], k.calls)
check("... every line still reaches Klipper's own command with its parameters", k.base[0] == "TOTAL_LAYER=40" and k.base[-1] == "CURRENT_LAYER=20" and len(k.base) == 21, k.base[:3])
k = printing()
k.run("SET_PAUSE_AT_LAYER LAYER=12")
k.print_to(6, 11)
check("... the slicer jumps from 11 to 13: PAUSE at 13", k.print_to(13, 15) == [(13, "PAUSE")], k.calls)
k = printing()
k.run("SET_PAUSE_NEXT_LAYER ENABLE=1")
k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=40")
check("... next layer: a line with only TOTAL_LAYER does not call it", k.calls == [], k.calls)
k = printing()
k.run("SET_PAUSE_NEXT_LAYER")
check("... next layer: PAUSE at the first CURRENT_LAYER, once", k.print_to(6, 9) == [(6, "PAUSE")], k.calls)
k = printing()
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12")
k.run("SET_PAUSE_AT_LAYER ENABLE=0")
k.run("SET_PAUSE_NEXT_LAYER ENABLE=1")
k.run("SET_PAUSE_NEXT_LAYER ENABLE=0")
check("... ENABLE=0 takes each away", k.print_to(6, 20) == [], k.calls)
k = printing()
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12")
k.new_print()
k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=40")
check("... set, cancelled, printed again: no pause in the new print", k.print_to(1, 40) == [], k.calls)
k = printing()
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12")
k.new_print()
check("... a new print without TOTAL_LAYER: no pause either", k.print_to(1, 40) == [], k.calls)
for total_first in (True, False):
    k = Klipper()
    k.new_print()
    k.now += 30   # heating
    k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12")
    k.run("SET_PAUSE_NEXT_LAYER ENABLE=1")
    k.new_print()   # cancelled before the first layer
    if total_first:
        k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=40")
    check("... asked while heating, cancelled, the same file again, %s TOTAL_LAYER: no pause" % ("with" if total_first else "without"), k.print_to(1, 40) == [], k.calls)
k = Klipper()
k.new_print()
k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=40")
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12")
k.new_print()
k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=40")
check("... asked between TOTAL_LAYER and the first layer, then cancelled: not carried over", k.print_to(1, 40) == [], k.calls)
k = Klipper()
k.new_print()
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=3")
k.new_print(after=7)   # cancelled and started again at once
check("... the same file started again seconds later is another print", k.print_to(1, 8) == [], k.calls)
k = printing(at=30)
k.new_print()   # the next print heats: the slicer has said no layer yet
k.now += 300
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12")
k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=40")
check("... set before the new print's first layer line: kept, though the last print ended higher", k.print_to(1, 20) == [(12, "PAUSE")], k.calls)
k = printing()
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12")
k.print_to(6, 8)
k.now += 3600   # paused for an hour, then resumed: the two clocks drifted a little
k.start -= 0.5
check("... paused for an hour and resumed: it still fires", k.print_to(9, 20) == [(12, "PAUSE")], k.calls)
k = Klipper()
k.rate = 1.01   # a board on its internal oscillator
k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=60")
k.run("SET_PAUSE_AT_LAYER LAYER=50")
for n in range(1, 41):
    k.now += 30   # 90 s a layer: about an hour to here
    k.layer(n)
k.now += 600   # paused for 10 minutes: this clock gains 6 s
check("... a clock 1 % fast and a 10-minute pause an hour in: still pauses at 50", k.print_to(41, 55) == [(50, "PAUSE")], k.calls)
k = printing()
k.run("SET_PAUSE_NEXT_LAYER ENABLE=1")
k.new_print()   # cancelled with «next layer» on: the next file's start G-code asks for a layer
k.run("SET_PAUSE_AT_LAYER LAYER=10")
k.run("SET_PRINT_STATS_INFO TOTAL_LAYER=40")
check("... «next layer» left by a cancelled print goes when the new one asks for a layer", k.print_to(1, 20) == [(10, "PAUSE")], k.calls)
k = printing()
k.run("SET_PAUSE_AT_LAYER LAYER=12")
k.new_print()
k.run("SET_PAUSE_NEXT_LAYER")
check("... and a layer left behind goes when the new one asks for the next", k.print_to(1, 20) == [(1, "PAUSE")], k.calls)
k = printing()
k.run("SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12 MACRO=M600")
check("... MACRO=M600 is called in place of PAUSE", k.print_to(6, 20) == [(12, "M600")], k.calls)
k = printing()
k.run("SET_PAUSE_NEXT_LAYER MACRO=M600")
check("... for the next layer too", k.print_to(6, 8) == [(6, "M600")], k.calls)
k = printing()
k.run("SET_PAUSE_AT_LAYER ENABLE=1")
check("... without LAYER nothing is set", k.print_to(6, 8) == [], k.calls)

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
