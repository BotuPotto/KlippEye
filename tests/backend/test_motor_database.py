"""Release 1.204.0: backend/motor_database.py: TMC Autotune's motor file, found next to the plugin and read. No network, no Flask."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "..", "backend"))
import motor_database as md  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:400]) if (extra != "" and not cond) else ""), flush=True)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def motor(name, resistance="1.5", torque="0.55"):
    return ("[motor_constants %s]\nresistance: %s   # ohm\ninductance: 0.0015 ; henry\nholding_torque: %s\nmax_current: 2.5\n"
            "steps_per_revolution: 200\n\n" % (name, resistance, torque))


DB = ("# Motor database\n" + motor("ldo-42sth48-2504ac") + motor("moons-ms17hd6p420i-9T", "2.1", "0.4") + motor("broken-one", "lots")
      + "[motor_alias ldo-42sth48-2504ah]\n# the same motor\nmotor: ldo-42sth48-2504ac\ndeprecated: false\n\n"
      + "[motor_alias ldo-old-name]\nmotor: ldo-42sth48-2504ac\ndeprecated: true\n\n[motor_alias nothing]\nmotor: not-there\n")

root = tempfile.mkdtemp()
plugin, klipper = os.path.join(root, "plugin"), os.path.join(root, "klipper")
write(os.path.join(plugin, "autotune_tmc.py"), "# the plugin\n")
write(os.path.join(plugin, "motor_database.cfg"), DB)
os.makedirs(os.path.join(klipper, "klippy", "extras"))
check("1.204.0: no plugin in Klipper: None", md.find(klipper) is None and md.find(None) is None and md.find("") is None)
os.symlink(os.path.join(plugin, "autotune_tmc.py"), os.path.join(klipper, "klippy", "extras", "autotune_tmc.py"))
found = md.find(klipper)
check("... the file next to what the link points at", found == os.path.join(os.path.realpath(plugin), "motor_database.cfg"), found)
write(os.path.join(klipper, "klippy", "plugins", "autotune_tmc.py"), "")
check("... klippy/plugins without the database: extras still found", md.find(klipper) == found, md.find(klipper))
write(os.path.join(klipper, "klippy", "plugins", "motor_database.cfg"), DB)
check("... klippy/plugins wins over extras", md.find(klipper) == os.path.join(os.path.realpath(klipper), "klippy", "plugins", "motor_database.cfg"), md.find(klipper))

motors = md.read(found)
ids = [one["id"] for one in motors]
check("... sorted by id; a broken motor, a deprecated alias and an alias of nothing left out", ids == ["ldo-42sth48-2504ac", "ldo-42sth48-2504ah", "moons-ms17hd6p420i-9T"], ids)
check("... the numbers as numbers", motors[0] == {"id": "ldo-42sth48-2504ac", "resistance": 1.5, "inductance": 0.0015, "torque": 0.55, "current": 2.5, "steps": 200}, motors[0])
check("... the alias has its motor's values", {**motors[1], "id": ""} == {**motors[0], "id": ""}, motors[1])

if FAILS:
    print("FAILED: %d" % len(FAILS))
    sys.exit(1)
