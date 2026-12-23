"""
KlippEye 1.182.0 - Wobblescope, the resonance service on port 7140. KlippEye starts its test and reads what the person
saved there; it cannot analyse a session (that runs in Wobblescope's own page). `allowed` and `call` are the narrow
proxy (only what the card needs), `to_shaper_data` turns a saved result into the lists the input shaper chart draws.
Standard library only.
"""
import bisect
import json
import re
import socket
import urllib.error
import urllib.request

import shaper_data

BASE = "http://127.0.0.1:7140/api/"
TIMEOUT = 4
START_TIMEOUT = 20  # 1.182.0: a POST (start, stop) may be slow; a timeout there is not proof that nothing moved
PART_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")  # no "." or ".." part: a path never leaves /api/


def allowed(method, path):
    """True for the few calls the card makes: reads of status, chips, results and sessions; a test and its emergency stop."""
    parts = str(path).strip("/").split("/")
    if not all(PART_RE.match(part) for part in parts):
        return False
    if method == "GET":
        return parts in (["status"], ["chips"], ["results"]) or (len(parts) == 2 and parts[0] in ("results", "sessions"))
    return method == "POST" and (parts == ["tests"] or (len(parts) == 3 and parts[0] == "tests" and parts[2] == "emergency-stop"))


def call(method, path, body=None):
    """(status, json) of Wobblescope's answer; status 0 when nothing answers ({"timeout": True} when it was only slow). Its errors are {"error": code, "message": text}."""
    request = urllib.request.Request(BASE + path.strip("/"), data=body, method=method, headers={"Content-Type": "application/json"} if body else {})
    try:
        with urllib.request.urlopen(request, timeout=START_TIMEOUT if method == "POST" else TIMEOUT) as answer:
            return answer.status, json.loads(answer.read() or b"null")
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read())
        except ValueError:
            return error.code, {}
    except (OSError, ValueError) as error:  # refused, timed out, or not JSON
        late = (TimeoutError, socket.timeout)  # two classes before Python 3.10 (Debian 11 has 3.9)
        slow = isinstance(error, late) or isinstance(getattr(error, "reason", None), late)
        return 0, {"timeout": True} if slow else {}


def _resample(grid, values, freq):
    """`values` given on `grid` (rising) at the frequencies `freq`: linear, the end values held outside."""
    out = []
    for f in freq:
        i = bisect.bisect_left(grid, f)
        if i == 0 or not values:
            out.append(values[0] if values else 0.0)
        elif i >= len(grid) or i >= len(values):
            out.append(values[min(len(grid), len(values)) - 1])
        else:
            span = grid[i] - grid[i - 1]
            out.append(values[i - 1] + (values[i] - values[i - 1]) * ((f - grid[i - 1]) / span if span else 0.0))
    return out


def layout(record):
    """{axis: [chip names]} of a saved result, axes in lower case."""
    return {str(one.get("axis", "")).lower(): [chip.get("chip") for chip in one["analysis"]["per_chip"]] for one in record.get("axes", [])}


def to_shaper_data(record, axis, chip_index):
    """A saved result's `axis` and chip as the chart reads it (the shape of shaper_data.read: freq, psd, shapers with
    response, the two recommendations by name, the damping ratio). ValueError when the result has no such axis or chip."""
    snapshot = next((one for one in record.get("axes", []) if str(one.get("axis", "")).lower() == axis), None)
    chips = snapshot["analysis"]["per_chip"] if snapshot else []
    if not 0 <= chip_index < len(chips) or not chips[chip_index].get("recommendation") or not chips[chip_index].get("datasets"):
        raise ValueError("no such axis or chip in this result")
    chip = chips[chip_index]
    rec = chip["recommendation"]
    dataset = chip["datasets"][0][1]  # shortcut: the first probe point stands for the chip; a result with several points is drawn from its first, show a point choice when someone needs it
    keep = [i for i, f in enumerate(dataset["freq_bins"]) if f <= shaper_data.MAX_FREQ]
    freq = [round(dataset["freq_bins"][i], 2) for i in keep]
    psd = {key: [dataset["psd_" + key][i] for i in keep] for key in ("x", "y", "z", "sum") if dataset.get("psd_" + key)}
    total = psd.get("sum") or [0.0] * len(freq)
    shapers = [{"name": one["name"], "freq": round(one["freq"], 1), "vibrs": one["vibrs"], "vibrations": round(one["vibrs"] * 100, 1), "smoothing": round(one["smoothing"], 3),
                "max_accel": int(round(one["max_accel"])), "response": [round(v, 3) for v in _resample(rec["freq_bins"], one["vals"], freq)]} for one in rec["all"]]
    settings = rec.get("settings") or {}
    damping = settings.get("damping_ratio") or (record.get("fit_params") or {}).get("damping_ratio")
    top = max(total, default=0.0)
    performance = rec.get("for_performance")
    return {"axis": axis, "chip": chip["chip"], "freq": freq, "psd": psd, "shapers": shapers, "recommended": rec["best"]["name"], "performance": performance["name"] if performance else None,
            "damping": damping, "resonance": {"freq": settings.get("resonance_freq"), "damping": damping}, "peaks": shaper_data.find_peaks(freq, total),
            "bands": {"relax": top * shaper_data.PEAKS_DETECTION, "warning": top * shaper_data.PEAKS_EFFECT}}
