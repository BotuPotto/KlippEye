"""
KlippEye 1.181.0 - what Shake&Tune said, kept. The plugin prints its numbers only in Klipper's console (its graphs are PNG
files): the console forgets when Klipper restarts and klippy.log rotates, so every result read is stored in
tune_results.json (the last 20 of each kind) and shown from there afterwards. Standard library only.
"""
import json
import os
import re
import time

import atomic

KEEP = 20  # results kept per kind
FILE = "tune_results.json"
SUBFOLDERS = {"shaper": "input_shaper", "belts": "belts", "vibrations": "vibrations"}  # Shake&Tune's result folders
AXIS_RE = re.compile(r"^\W*(\w+) axis frequency profile generation", re.I)
SHAPER_RE = re.compile(r"(Best shaper|For performance|For low vibrations):\s*(\w+)\s*@\s*([\d.]+)\s*Hz(?:.*?damping ratio of ([\d.]+))?", re.I)
BELTS_RE = re.compile(r"Belts estimated similarity:\s*([\d.]+)\s*%", re.I)
HEALTH_RE = re.compile(r"Mechanical health:\s*(.+)", re.I)
SYMMETRY_RE = re.compile(r"(?:symmetry|balance)\D{0,30}([\d.]+)\s*%", re.I)  # shortcut: Shake&Tune's wording not seen on a printer, None when it differs
RANGES_RE = re.compile(r"Lowest vibrations speeds", re.I)
RANGE_RE = re.compile(r"^\W*\d+:\s*([\d.]+)\s*to\s*([\d.]+)\s*mm/s", re.I)


def _shaper_entry(axis, found, now):
    """One axis' result from its «Best shaper» or «For performance» / «For low vibrations» lines."""
    pick = lambda key: {"type": found[key][0], "freq": found[key][1]}  # noqa: E731
    best = next(key for key in ("low vibrations", "best", "performance") if key in found)
    damping = found[best][2]
    return {"tool": "shaketune", "kind": "shaper", "axis": axis, "best": pick(best), "performance": dict(pick("performance"), damping=found["performance"][2]) if "performance" in found and best != "performance" else None,
            "damping": damping, "time": now}


def parse(lines):
    """Shake&Tune's results in these console lines (messages may hold several lines), in the order they were said."""
    now = time.time()
    out = []
    axis, found, current = None, {}, None  # current: the belts or vibrations result still being filled in

    def close_axis():
        if axis and found:
            out.append(_shaper_entry(axis, found, now))

    for message in lines:
        for line in str(message).splitlines():
            head = AXIS_RE.match(line)
            if head:
                close_axis()
                axis, found, current = head.group(1).lower(), {}, None
                continue
            shaper = SHAPER_RE.search(line)
            if shaper and axis:
                key = {"best shaper": "best", "for performance": "performance", "for low vibrations": "low vibrations"}[shaper.group(1).lower()]
                found[key] = (shaper.group(2).lower(), float(shaper.group(3)), float(shaper.group(4)) if shaper.group(4) else None)
                continue
            belts = BELTS_RE.search(line)
            if belts:
                close_axis()
                axis, found = None, {}
                current = {"tool": "shaketune", "kind": "belts", "similarity": float(belts.group(1)), "health": "", "time": now}
                out.append(current)
                continue
            health = HEALTH_RE.search(line)
            if health and current and current["kind"] == "belts":
                current["health"] = health.group(1).strip()
                continue
            if RANGES_RE.search(line):
                close_axis()
                axis, found = None, {}
                current = {"tool": "shaketune", "kind": "vibrations", "good_speeds": [], "symmetry": None, "time": now}
                out.append(current)
                continue
            span = RANGE_RE.match(line)
            if span and current and current["kind"] == "vibrations":
                current["good_speeds"].append([float(span.group(1)), float(span.group(2))])
                continue
            symmetry = SYMMETRY_RE.search(line)
            if symmetry and current and current["kind"] == "vibrations":
                current["symmetry"] = float(symmetry.group(1))
    close_axis()
    return out


PROBE_RE = re.compile(r"(touch|probe) accuracy results:", re.I)
PROBE_SAMPLES_RE = re.compile(r"accuracy at X:.*\(samples=(\d+)", re.I)
PROBE_RANGE_RE = re.compile(r"\brange ([\d.]+)")


def parse_probe(entries):
    """1.205.0: the precision tests of a probe in Moonraker's console records ({message, time}), each with the record's time.
    A result's lines may be one message or several, with «// » or without."""
    out = []
    samples, method, when = None, None, None
    for entry in entries:
        for line in str(entry.get("message", "")).splitlines():
            count = PROBE_SAMPLES_RE.search(line)
            if count:
                samples = int(count.group(1))
                continue
            head = PROBE_RE.search(line)
            if head:
                method, when = head.group(1).lower(), entry.get("time")
            span = PROBE_RANGE_RE.search(line)
            if method and span:
                out.append({"tool": "probe", "kind": "probe", "method": method, "range": float(span.group(1)), "samples": samples, "time": when})
                samples, method = None, None
    return out


def _key(result):
    return json.dumps({k: v for k, v in result.items() if k != "time"}, sort_keys=True)


class Store:
    """tune_results.json in the person's data folder."""

    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, FILE)

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            return [one for one in data if isinstance(one, dict)] if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def merge(self, found):
        """The stored results plus the new ones (what the console says again is kept once, with its first time; a result equal to an older one but after others is new); the last KEEP of each kind."""
        stored = self.read()
        added = []
        for kind in dict.fromkeys(one.get("kind") for one in found):  # per kind: what the console says again is not new, a repeat after others is
            if kind == "probe":  # 1.205.0: it has the console's time, which tells two equal runs apart
                times = {one.get("time") for one in stored if one.get("kind") == kind}
                added += [one for one in [x for x in found if x.get("kind") == kind][-KEEP:] if one["time"] not in times]  # the last KEEP first: what the store trimmed stays out
                continue
            have = [_key(one) for one in stored if one.get("kind") == kind]
            new = [one for one in found if one.get("kind") == kind]
            new = new[-KEEP:]  # 1.184.1: more than the store keeps would never match what it holds, and be added again at every read
            keys = [_key(one) for one in new]
            if any(have[i : i + len(keys)] == keys for i in range(len(have) - len(keys) + 1)):
                continue
            overlap = next(n for n in range(min(len(have), len(keys)), -1, -1) if have[len(have) - n :] == keys[:n])
            added += new[overlap:]
        if not added:
            return stored
        merged = stored + added
        count = {}
        kept = []
        for one in reversed(merged):
            count[one.get("kind")] = count.get(one.get("kind"), 0) + 1
            if count[one.get("kind")] <= KEEP:
                kept.append(one)
        kept.reverse()
        try:
            atomic.write_text(self.path, json.dumps(kept))
        except OSError:  # a help only: the results of this read are still shown
            pass
        return kept


def pictures(folder):
    """{kind: [PNG names, newest first]} of Shake&Tune's result folder (<folder>/input_shaper, belts, vibrations)."""
    out = {}
    for kind, sub in SUBFOLDERS.items():
        try:
            names = [name for name in os.listdir(os.path.join(folder, sub)) if name.lower().endswith(".png")]
            out[kind] = sorted(names, key=lambda name: os.path.getmtime(os.path.join(folder, sub, name)), reverse=True)
        except OSError:
            out[kind] = []
    return out
