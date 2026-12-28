"""
KlippEye - the settings of the AI monitor: what each one is (CONFIG_SPEC) and the file that keeps them (MonitorConfig).

Moved out of klippeye_backend.py (1.198.23). CONFIG_SPEC and CONFIG_GROUPS hold literals only: the browser tests' mock
server (tests/ui/mock_server.py) and frontend/tools/i18n.py read them from this file as plain data.
"""
import copy
import json
import math
import os
import re
import threading
import time

from atomic import write_json_atomic


# The thresholds of the AI monitor. The backend is the only source of the limits: the dashboard draws the menu from this
# list (labels, units, minimums and maximums), so a new threshold appears in the menu without touching the dashboard.
# Labels and help texts are in English; the dashboard shows them in its own language (frontend/src/i18n/*.json).
CONFIG_GROUPS = [
    {"id": "monitor", "title": "Monitor", "note": ""},
    {"id": "rilevamento", "title": "Motion detection",
     "note": "Every few seconds the KlippEye service compares the camera picture with the earlier ones: if enough of it changes, and it happens several times, it asks the AI to look at the picture. With the camera calibrated it looks at the whole bed outside the parts; without, only at the outer band of a rectangle."},
    {"id": "filtro", "title": "False alarms",
     "note": "The filter compares the current picture with a «background» made of several pictures of the last minutes (the passing toolhead is not part of it) and counts only the changes that stay for several checks in a row. It also ignores light changes."},
    {"id": "area", "title": "Watched area", "note": "The rectangle where the KlippEye service looks for suspicious movement. By default it is the central 60% of the picture. With the camera calibrated and the objects of the print known, the whole bed is watched instead (False alarms → Watch the whole bed)."},
    {"id": "tempi", "title": "Pauses and usage", "note": "The AI analysis uses an online service: these pauses avoid calling it too often."},
    {"id": "avvio", "title": "When it starts checking",
     "note": "During heating, mesh or purge the real print has not started yet: the monitor waits."},
    {"id": "ia", "title": "AI model", "note": ""},
    {"id": "local", "title": "Local model",
     "note": "A small image model that runs on the Raspberry itself (no internet, no cost) and rates how likely each picture shows a failed print: the whole picture, or the bed and, closer, the part when the camera is calibrated, and closer the places where OpenCV saw a change. It looks by itself every few seconds and judges the alarms of the motion detection: the online AI is asked when it is sure or in doubt. Without a model installed these settings have no effect."},
    {"id": "recording", "title": "Recording",
     "note": "While a print runs the KlippEye service keeps the pictures the monitor looked at (small, about 30 KB each) with layer, position and score, so that the monitor can be measured afterwards. The oldest prints are deleted when the space is full."},
]

LOCAL_DOUBT_DEFAULT, LOCAL_SURE_DEFAULT = 35, 80   # the local model's levels by default (1.130: or its own, see model_levels)
# (CONFIG_SPEC below repeats the numbers: it is read as plain data by the tests' mock server)

CONFIG_SPEC = [
    {"key": "enabled", "type": "bool", "default": True, "group": "monitor", "label": "Monitor on",
     "help": "When off, the KlippEye service does not watch the camera and does not call the AI."},
    {"key": "sensitivity", "type": "int", "default": 35, "min": 5, "max": 100, "step": 1, "unit": "", "group": "rilevamento",
     "label": "Change threshold",
     "help": "How much a point of the picture must differ from the background to count as changed. HIGHER = less sensitive (fewer false alarms); lower = more sensitive."},
    {"key": "score_threshold", "type": "float", "default": 2.5, "min": 0.5, "max": 30, "step": 0.5, "decimals": 1, "unit": "%", "group": "rilevamento",
     "label": "Changed area for a suspicious check",
     "help": "How much of the watched area must stay changed for a check to be suspicious: the bed outside the parts with a calibrated camera, otherwise the outer band of the rectangle. Lower = more sensitive. While the local model has a doubt, 60% of it is enough."},
    {"key": "trigger_count", "type": "int", "default": 3, "min": 1, "max": 10, "step": 1, "unit": "", "group": "rilevamento",
     "label": "Suspicious checks before the alarm",
     "help": "How many suspicious checks are needed for an alarm. Every normal check takes one away. While the local model has a doubt, one fewer is enough."},
    {"key": "check_interval", "type": "int", "default": 3, "min": 1, "max": 30, "step": 1, "unit": "s", "group": "rilevamento",
     "label": "How often it looks at the camera",
     "help": "Longer = less work for the Raspberry, but a problem is noticed later."},
    {"key": "border", "type": "int", "default": 25, "min": 10, "max": 45, "step": 1, "unit": "%", "group": "rilevamento",
     "label": "Width of the outer band",
     "help": "The movement that counts is the one at the edges of the watched area (spaghetti in the air), not the one in the middle where it prints. Measured in % of the area."},
    {"key": "persistent_filter", "type": "bool", "default": True, "group": "filtro", "label": "Ignore passing movements (recommended)",
     "help": "On: only what changes and stays counts (spaghetti, part come off); the passing toolhead, shadows and light changes do not trigger the alarm. Off: the older detection (a movement at the edges is enough)."},
    {"key": "machine_masks", "type": "bool", "default": True, "group": "filtro", "label": "Leave out the toolhead and the gantry",
     "help": "With a good camera calibration (Settings → Camera calibration) the monitor knows where the toolhead and the gantry are at every check and does not look there. Without a calibration, or when the camera has moved, it has no effect."},
    {"key": "expected_zone", "type": "bool", "default": True, "group": "filtro", "label": "Watch the whole bed, except where the parts are",
     "help": "With a good camera calibration the monitor knows where the objects of the print are (from Klipper's exclude_object or from the G-code) and watches the whole bed around them, not only the edges of the watched area: plastic that appears where no part should be counts. Without a calibration it has no effect."},
    {"key": "inside_parts", "type": "bool", "default": True, "group": "filtro", "label": "Watch the parts too, below the layer being printed",
     "help": "With the whole bed watched: what is already printed does not change any more, so a string or spaghetti in front of a part (inside its outline) counts too. Only the layers being printed now are left out. Off: the parts are not looked at, as before 1.70."},
    {"key": "persist_checks", "type": "int", "default": 3, "min": 2, "max": 6, "step": 1, "unit": "", "group": "filtro",
     "label": "Checks in a row the change must stay for",
     "help": "Higher = fewer false alarms but a problem is noticed a few seconds later (checks × interval)."},
    {"key": "reference_seconds", "type": "int", "default": 60, "min": 20, "max": 300, "step": 10, "unit": "s", "group": "filtro",
     "label": "Time covered by the background",
     "help": "The background is made from the pictures of the last N seconds. Longer = the toolhead and slow movements weigh less, but a long-lasting problem is «absorbed» later."},
    {"key": "global_change", "type": "float", "default": 30, "min": 5, "max": 100, "step": 5, "decimals": 0, "unit": "%", "group": "filtro",
     "label": "Light change: ignore if more than this changes",
     "help": "If more than this part of the whole picture changes at once (light on or off, camera moved, toolhead right in front of the lens) the check is ignored. If it lasts more than about thirty seconds it counts as a real change."},
    {"key": "ai_watch", "type": "bool", "default": False, "group": "ia", "label": "The online AI watches the print",
     "help": "On: while a print runs, a picture of the camera goes to the online AI at regular times and it says how likely the print is failing. The Raspberry watches by itself only while no online service can answer. Off: the Raspberry watches."},
    {"key": "ai_every", "type": "int", "default": 60, "min": 30, "max": 300, "step": 30, "unit": "s", "group": "ia",
     "label": "How often the online AI looks",
     "help": "When it sees a problem it looks again on a new picture 20 seconds later. A shorter time notices a failure sooner and uses up the service's daily limit sooner."},
    {"key": "ai_min_confidence", "type": "int", "default": 70, "min": 30, "max": 95, "step": 5, "unit": "%", "group": "ia",
     "label": "Minimum AI confidence to report a problem",
     "help": "The online AI says how likely the print is failing: from this value on it is a problem. Higher = fewer false alarms, but a real failure may be let through."},
    {"key": "ai_online", "type": "bool", "default": True, "group": "ia", "label": "Ask the online AI when in doubt",
     "help": "On: a picture goes to the online AI only when the Raspberry sees something odd, and the AI decides. Off: no picture of the camera goes to an online AI and the local model judges alone: when it is sure for three looks in a row it proposes a pause. Without a local model the monitor then cannot judge anything. The analysis of the logs is not affected."},
    {"key": "local_enabled", "type": "bool", "default": True, "group": "local", "label": "Use the local model",
     "help": "Off: the monitor works as without it (the motion detection alone decides when to ask the online AI)."},
    {"key": "local_filter", "type": "bool", "default": True, "group": "local", "label": "Ask the online AI only if the local model has a doubt",
     "help": "An alarm of the motion detection goes to the online AI only when the local model rates the picture at least «In doubt from»: fewer calls and fewer false alarms. Off: every alarm goes to the online AI, with the local model's opinion."},
    {"key": "local_every", "type": "int", "default": 15, "min": 5, "max": 120, "step": 5, "unit": "s", "group": "local",
     "label": "How often the local model looks by itself",
     "help": "Besides every change OpenCV sees, which it looks at at once. Each look takes a fraction of a second of the Raspberry."},
    {"key": "local_doubt", "type": "int", "default": 35, "min": 5, "max": 95, "step": 5, "unit": "%", "group": "local",
     "label": "In doubt from",
     "help": "From this rating the local model has a doubt: an alarm of the motion detection goes to the online AI, three doubtful looks in a row ask it too, and for a minute OpenCV raises an alarm sooner. In the first five minutes of the print the doubtful looks alone do not ask it."},
    {"key": "local_sure", "type": "int", "default": 80, "min": 10, "max": 99, "step": 1, "unit": "%", "group": "local",
     "label": "Sure from",
     "help": "From this rating the local model is sure there is a failure: two sure looks in a row ask the online AI at once, even without an alarm of the motion detection. In the first five minutes of the print it waits for three: the bed is still almost empty."},
    {"key": "personal_learning", "type": "bool", "default": False, "group": "local", "label": "Learn from this printer's prints",
     "help": "The local model also learns from your answers to «How did the print go?» and from the labelled recordings: a small layer of its own, trained on the Raspberry in a few seconds after each answer. The pictures stay on this printer."},
    {"key": "roi", "type": "area", "default": [20, 20, 60, 60], "group": "area", "label": "Watched area",
     "help": "Left, top, width and height in % of the picture."},
    {"key": "cooldown", "type": "int", "default": 90, "min": 10, "max": 3600, "step": 10, "unit": "s", "group": "tempi",
     "label": "Pause after an alarm",
     "help": "After an alarm the monitor waits this long before watching again."},
    {"key": "ai_cooldown", "type": "int", "default": 120, "min": 30, "max": 3600, "step": 10, "unit": "s", "group": "tempi",
     "label": "Pause between two AI analyses",
     "help": "Minimum time between two calls to the online service. Longer = less usage and less risk of hitting limits."},
    {"key": "warmup_seconds", "type": "int", "default": 90, "min": 0, "max": 1800, "step": 10, "unit": "s", "group": "avvio",
     "label": "Wait after the print starts",
     "help": "Checking starts only after these seconds of printing (heating, mesh and purge do not count)."},
    {"key": "min_progress", "type": "float", "default": 2, "min": 0, "max": 20, "step": 0.5, "decimals": 1, "unit": "%", "group": "avvio",
     "label": "Minimum progress",
     "help": "Checking starts only when the print has progressed at least this much."},
    {"key": "hotend_tolerance", "type": "int", "default": 8, "min": 2, "max": 50, "step": 1, "unit": "°C", "group": "avvio",
     "label": "Maximum nozzle deviation",
     "help": "If the nozzle is further than this from its target temperature, the real print has not started yet."},
    {"key": "record", "type": "bool", "default": False, "group": "recording", "label": "Record the prints",
     "help": "Keeps the monitor's pictures of every print in the data folder: with them you mark the alarms and measure how many are false (Settings → Recordings)."},
    {"key": "record_max_mb", "type": "int", "default": 2000, "min": 200, "max": 50000, "step": 100, "unit": "MB", "group": "recording",
     "label": "Space for the recordings",
     "help": "A four-hour print takes about 150 MB. Over this limit the oldest prints are deleted; with less than 1 GB free on the disk nothing is recorded."},
    {"key": "print_review", "type": "bool", "default": True, "group": "recording", "label": "Ask how each print went",
     "help": "When a print ends the dashboard asks whether it went fine or had a problem (which, and from when). It keeps a few small pictures of each print: the answers teach the AI monitor what a failure looks like on this printer."},
]
SPEC_BY_KEY = {spec["key"]: spec for spec in CONFIG_SPEC}


def config_defaults():
    return {spec["key"]: copy.deepcopy(spec["default"]) for spec in CONFIG_SPEC}


def coerce_config_value(spec, raw):
    """Checks a value and brings it to the right form. Raises ValueError with the reason (in English: the dashboard shows it)."""
    kind = spec["type"]
    if kind == "bool":
        if isinstance(raw, bool):
            return raw
        raise ValueError("must be yes or no")
    if kind in ("int", "float"):
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            raise ValueError("must be a number")
        try:
            number = float(raw.strip().replace(",", ".")) if isinstance(raw, str) else float(raw)
        except ValueError:
            raise ValueError("must be a number") from None
        if not math.isfinite(number):
            raise ValueError("must be a number")
        if kind == "int":
            if abs(number - round(number)) > 1e-9:
                raise ValueError("must be a whole number")
            number = int(round(number))
        else:
            number = round(number, spec.get("decimals", 2))
        if number < spec["min"] or number > spec["max"]:
            raise ValueError("must be between %s and %s" % (spec["min"], spec["max"]))
        return number
    if kind == "text":
        if not isinstance(raw, str):
            raise ValueError("must be a text")
        text = raw.strip()
        if len(text) > spec.get("maxlen", 80) or not re.fullmatch(spec.get("pattern", r"[^\x00-\x1f]*"), text):
            raise ValueError("has characters that are not allowed or is too long")
        return text
    if kind == "area":
        if not isinstance(raw, (list, tuple)) or len(raw) != 4:
            raise ValueError("needs four numbers: left, top, width, height")
        parts = []
        for item in raw:
            if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item):
                raise ValueError("needs four numbers: left, top, width, height")
            parts.append(round(float(item), 1))
        x, y, w, h = parts
        if x < 0 or y < 0 or w < 10 or h < 10 or x + w > 100.05 or y + h > 100.05:
            raise ValueError("the area must be inside the picture and at least 10% wide and high")
        return [x, y, w, h]
    raise ValueError("unknown type")


class MonitorConfig:
    """The thresholds in use and the file where they stay. Everything goes through here, always under the lock."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.values = config_defaults()
        self.saved = False  # there is a file we read or wrote
        self.save_error = ""
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                document = json.load(f)
        except FileNotFoundError:
            return
        except (OSError, ValueError) as error:
            self._set_aside("unreadable (%s)" % error)
            return
        stored = document.get("values") if isinstance(document, dict) else None
        if not isinstance(stored, dict):
            self._set_aside("is not a list of settings")
            return
        for spec in CONFIG_SPEC:
            if spec["key"] not in stored:
                continue
            try:
                self.values[spec["key"]] = coerce_config_value(spec, stored[spec["key"]])
            except ValueError as error:
                print("[CONFIG] %s: '%s' ignored (%s), using %r" % (self.path, spec["key"], error, self.values[spec["key"]]))
        # 1.152.0: the page refuses «sure» at or below «in doubt»; a hand-edited file gets the same rule
        if self.values["local_sure"] <= self.values["local_doubt"]:
            print("[CONFIG] %s: «Sure from» is not above «In doubt from», using the defaults for both" % self.path)
            self.values["local_doubt"], self.values["local_sure"] = LOCAL_DOUBT_DEFAULT, LOCAL_SURE_DEFAULT
        self.saved = True

    def _set_aside(self, why):
        """A damaged file must not stop the backend: it is set aside (it can be looked at) and the default values are used."""
        target = "%s.damaged-%d" % (self.path, int(time.time()))
        try:
            os.replace(self.path, target)
        except OSError:
            target = "(not moved)"
        print("[CONFIG] %s %s: using the default values. Copy: %s" % (self.path, why, target))

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.values)

    def update(self, changes):
        """Applies `changes` {key: value}. Returns (errors, changed keys); with an error nothing changes."""
        errors, clean = {}, {}
        for key, raw in changes.items():
            spec = SPEC_BY_KEY.get(key)
            if spec is None:
                errors[key] = "unknown setting"
                continue
            try:
                clean[key] = coerce_config_value(spec, raw)
            except ValueError as error:
                errors[key] = str(error)
        if errors:
            return errors, []
        with self.lock:  # 1.152.0: one lock from the check to the save, so two requests cannot make a wrong pair together
            merged = dict(self.values, **clean)
            # 1.124: «sure» must stay above «in doubt», or the local model would be sure before it has a doubt
            if merged.get("local_sure", 80) <= merged.get("local_doubt", 35):
                key = "local_sure" if "local_sure" in clean else "local_doubt"
                return {key: "«Sure from» must be higher than «In doubt from»"}, []
            changed = [key for key, value in clean.items() if self.values.get(key) != value]
            for key in changed:
                self.values[key] = clean[key]
            if changed or not self.saved:
                self._save()
        return {}, changed

    def reset(self, keys=None):
        defaults = config_defaults()
        wanted = [key for key in (keys if keys else defaults) if key in defaults]
        return self.update({key: defaults[key] for key in wanted})

    def _save(self):
        try:
            write_json_atomic(self.path, {"values": self.values})
            self.saved, self.save_error = True, ""
        except OSError as error:
            self.save_error = str(error)
            print("[CONFIG] cannot save %s: %s" % (self.path, error))
