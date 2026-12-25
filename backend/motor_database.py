"""TMC Autotune's motor file (motor_database.cfg): where it is next to the plugin, and the motors in it (1.204.0)."""
import configparser
import os

# Klipper's option -> the name the dashboard uses, and how to read it
OPTIONS = (("resistance", "resistance", float), ("inductance", "inductance", float), ("holding_torque", "torque", float),
           ("max_current", "current", float), ("steps_per_revolution", "steps", int))


def find(klipper_path):
    """The database next to the real file behind klippy/plugins (Kalico) or klippy/extras/autotune_tmc.py, else None."""
    for folder in ("plugins", "extras") if klipper_path else ():
        plugin = os.path.join(klipper_path, "klippy", folder, "autotune_tmc.py")
        database = os.path.join(os.path.dirname(os.path.realpath(plugin)), "motor_database.cfg")
        if os.path.isfile(plugin) and os.path.isfile(database):
            return database
    return None


def read(path):
    """[{id, resistance, inductance, torque, current, steps}] sorted by id; an alias that is not deprecated has its motor's values."""
    parser = configparser.RawConfigParser(strict=False, inline_comment_prefixes=("#", ";"))
    with open(path, encoding="utf-8") as handle:
        parser.read_file(handle)
    motors, aliases = {}, {}
    for section in parser.sections():
        kind, _, name = section.partition(" ")
        if kind == "motor_constants":
            try:
                motors[name] = {key: number(parser.get(section, option)) for option, key, number in OPTIONS}
            except (ValueError, configparser.Error):
                continue  # one broken motor does not take the list with it
        elif kind == "motor_alias" and parser.get(section, "deprecated", fallback="false").strip().lower() not in ("true", "1", "yes", "on"):
            aliases[name] = parser.get(section, "motor", fallback="").strip()
    motors.update({name: motors[motor] for name, motor in aliases.items() if motor in motors})
    return [{"id": name, **motors[name]} for name in sorted(motors)]
