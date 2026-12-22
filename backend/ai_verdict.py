"""The AI monitor's pure rules: the boxes of the views, the prompt, how the verdict is read, downgraded and confirmed.
Moved out of klippeye_backend.py (1.196.3) as they were; no Flask, no module state."""
import re

from printers_peek import print_fraction
from texts import LANGUAGE_NAMES, bt

AI_CONFIRM_DELAY_S = 40  # 1.102: a stop the AI proposes is looked at again this much later, on a new picture
CROP_MARGIN = 0.5            # 1.124: a close look takes the box and half of its size around it on each side...
CROP_MIN = 0.3               # ...and at least 30% of the picture's height, so the model still sees what is around


def same_place(box, other, apart=0.08):
    """Whether two boxes (fractions of the picture) are about the same place: centres closer than `apart`."""
    if not box or not other:
        return False
    return (abs((box[0] + box[2] / 2.0) - (other[0] + other[2] / 2.0)) < apart
            and abs((box[1] + box[3] / 2.0) - (other[1] + other[3] / 2.0)) < apart)


BED_MARGIN = 0.04   # 1.130: around the bed's view, in shares of its size


def bed_rect(box, width, height, margin=BED_MARGIN):
    """The bed's view: `box` (x, y, w, h in fractions) with a small margin, inside the picture, not squared (the model
    stretches it to its size, as it was measured) -> (x0, y0, x1, y1) in pixels, or None when it would be almost the
    whole picture or too small to say anything."""
    if not box:
        return None
    x, y, w, h = (float(v) for v in box)
    x0, y0 = max(0, int((x - w * margin) * width)), max(0, int((y - h * margin) * height))
    x1, y1 = min(width, int((x + w * (1 + margin)) * width)), min(height, int((y + h * (1 + margin)) * height))
    if x1 - x0 < 32 or y1 - y0 < 32 or (x1 - x0) * (y1 - y0) > 0.92 * width * height:
        return None
    return x0, y0, x1, y1


def crop_rect(box, width, height, margin=CROP_MARGIN, minimum=CROP_MIN):
    """A square around `box` (x, y, w, h in fractions of the picture), with a margin, at least `minimum` of the picture's
    height and inside the picture -> (x0, y0, x1, y1) in pixels, or None."""
    if not box:
        return None
    x, y, w, h = (float(v) for v in box)
    side = max(w * width, h * height) * (1 + 2 * margin)
    side = int(min(max(side, minimum * height), width, height))
    if side < 16:
        return None
    cx, cy = (x + w / 2.0) * width, (y + h / 2.0) * height
    x0 = int(min(max(cx - side / 2.0, 0), width - side))
    y0 = int(min(max(cy - side / 2.0, 0), height - side))
    return x0, y0, x0 + side, y0 + side


EMPTY_BED_MIN_Z = 2.0  # 1.102: below this height (mm) a part can hardly be seen: «empty bed» is not trusted


def started_by_progress(progress, file_progress, minimum):
    """Has the print gone past `minimum` % (1.102)? `progress` is Klipper's display_status (the slicer's M73 when it sends
    it, else the file position), `file_progress` the file position. With M73 the slicer's figure decides: the start G-code
    (heating, mesh, purge) is often more than 1% of a short file, and before 1.102 the file position let the monitor start
    while the head was still moving over the empty bed."""
    with_m73 = abs(float(progress) - float(file_progress)) > 0.002
    if with_m73:
        return progress >= minimum / 100.0
    return progress >= minimum / 100.0 or file_progress >= minimum / 200.0


EMPTY_BED_MIN_CONFIDENCE = 85   # 1.121: «empty bed» needs this much at least, whatever the threshold of the other defects
EMPTY_BED_SMALL_MM = 20.0       # 1.121: a part whose longest side is shorter than this is too small to be judged missing


def largest_side(objects):
    """The longest side (mm) of the box of the biggest object of the print, or None when the objects are not known."""
    best = None
    for item in objects or []:
        points = item.get("polygon") or []
        if len(points) < 3:
            continue
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        side = max(max(xs) - min(xs), max(ys) - min(ys))
        best = side if best is None else max(best, side)
    return best


def empty_bed_doubt(z, with_reference, side, confidence, language="en", hidden=False):
    """Why «empty bed» is not trusted for this answer, or None when it is (1.121, before only the height counted).
    A part that came off and a part the camera cannot see look the same on ONE picture: the AI must see it gone, so
    the earlier picture is needed. A low or small part is hard to see at all; and the AI must be quite sure."""
    if hidden:
        return bt("The print head covers the part in this picture: «empty bed» is not trusted.", language)
    if z is not None and z < EMPTY_BED_MIN_Z:
        return bt("The print is still lower than {height} mm: the camera can hardly see it, «empty bed» is not trusted.", language, height="%g" % EMPTY_BED_MIN_Z)
    if not with_reference:
        return bt("With one picture the AI cannot tell a part that came off from one it cannot see: «empty bed» is not trusted.", language)
    if side is not None and side < EMPTY_BED_SMALL_MM:
        return bt("The part is smaller than {size} mm: too small for the camera to say it is gone, «empty bed» is not trusted.", language, size="%g" % EMPTY_BED_SMALL_MM)
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool) or confidence < EMPTY_BED_MIN_CONFIDENCE:
        return bt("The AI is not sure enough of an empty bed (it needs {threshold}%).", language, threshold=EMPTY_BED_MIN_CONFIDENCE)
    return None


def distrust_empty_bed(parsed, minimum, language="en", z=None, with_reference=True, side=None, hidden=False):
    """«Empty bed» is the most frequent false alarm: a first layer or a flat part is a film the camera hardly sees, a small
    or far part is a few pixels, the print head hides it... and the AI took it for an empty bed (1.102: a false CANCEL at
    76% of a 0.2 mm print). When empty_bed_doubt has a reason, the defect is set to not detected (`distrusted`), and a stop
    that rested on it alone becomes CONTINUE. The other defects stay as they are. -> (verdict, changed)"""
    if not isinstance(parsed, dict):
        return parsed, False
    empty = parsed.get("empty_bed")
    if not (isinstance(empty, dict) and empty.get("detected") is True):
        return parsed, False
    reason = empty_bed_doubt(z, with_reference, side, empty.get("confidence"), language, hidden)
    if reason is None:
        return parsed, False
    out = dict(parsed, empty_bed=dict(empty, detected=False, distrusted=True, why_distrusted=reason))
    action = normalize_action(parsed.get("action"))
    others = [v for k, v in out.items() if k in AI_DEFECT_KEYS and isinstance(v, dict) and v.get("detected") is True
              and isinstance(v.get("confidence"), (int, float)) and v.get("confidence") >= minimum]
    if action in ("PAUSE", "CANCEL") and not others:
        out["original_action"] = out.get("original_action") or action
        out["action"] = "CONTINUE"
        out["summary"] = reason + " " + str(parsed.get("summary", ""))
    return out, True


def part_hint(objects, z, picture_places=None):
    """One line for the AI about the part (1.121): how many objects, how big, how tall now, and where they are in the
    picture when the camera is calibrated. Without it the AI judged «empty bed» without knowing what to look for."""
    side = largest_side(objects)
    parts = []
    if objects and side is not None:
        parts.append("%d object(s) on the bed, the biggest about %.0f mm across" % (len(objects), side))
    if z is not None:
        parts.append("printed up to about %.1f mm high now" % z)
    if not parts:
        return ""
    text = "THE PART: " + "; ".join(parts) + "."
    if picture_places:
        names = []
        for u, v in picture_places[:4]:
            across = "left" if u < 0.36 else "right" if u > 0.64 else "middle"
            down = "top" if v < 0.36 else "bottom" if v > 0.64 else "middle"
            names.append("the %s %s" % (down, across) if across != down else "the middle")
        text += " In the picture it should be in " + ", ".join(dict.fromkeys(names)) + " (from the camera calibration)."
    if side is not None and side < EMPTY_BED_SMALL_MM or (z is not None and z < 5):
        text += " It is small or low: it may be only a few pixels, or hidden by the print head."
    return text


def confirm_stop(first, second, language="en"):
    """A stop proposed by the AI holds only if a second look, AI_CONFIRM_DELAY_S later on a new picture, proposes a stop
    too (1.102): a real failure stays (spaghetti grows, a part stays off the bed), a reflection, a shadow or the head
    passing over do not. `second` None: the second look could not be made (an error of the service): the first stands,
    so a real failure is never let go for that; a CANCEL becomes PAUSE (1.198.9: nobody looked at it twice). -> the verdict that counts."""
    if second is None:
        out = dict(first, confirmed=None)
        if normalize_action(first.get("action")) == "CANCEL":
            out["action"] = "PAUSE"
        return out
    if normalize_action(second.get("action")) in ("PAUSE", "CANCEL"):
        out = dict(first, confirmed=True)
        if normalize_action(second.get("action")) == "PAUSE" and normalize_action(first.get("action")) == "CANCEL":
            out["action"] = "PAUSE"  # the milder of the two
        return out
    out = dict(first, confirmed=False, original_action=first.get("original_action") or normalize_action(first.get("action")), action="CONTINUE")
    out["summary"] = bt("Not confirmed: {seconds} s later, on a new picture, the AI sees no problem.", language, seconds=AI_CONFIRM_DELAY_S) + " " + str(second.get("summary") or "")
    return out


def progress_pair(status, metadata=None):
    """(progress, file position), 0-1, as started_by_progress takes them. With the slicer's M73 the two differ and both
    are Klipper's. Without it the screen only repeats the file position, header and pictures included: both are then
    print_fraction, from the first byte of G-code (1.201.5)."""
    sd = status.get("virtual_sdcard") or {}
    shown = (status.get("display_status") or {}).get("progress") or 0
    size = sd.get("file_size") or 0
    file_progress = (sd.get("file_position") or 0) / size if size > 0 else 0
    if abs(shown - file_progress) <= 0.002:
        shown = file_progress = print_fraction(sd, metadata, shown)
    return shown, file_progress


def real_print_check(status, min_progress, hotend_tol, warmup, metadata=None):
    """Has the real print started (not the heating, the mesh, the purge)? -> (started, [what is still missing, notes]).
    `status`: Klipper's print_stats, display_status, virtual_sdcard, extruder, heater_bed, toolhead; `metadata`:
    Moonraker's, of the file being printed."""
    stats = status.get("print_stats") or {}
    extruder, bed = status.get("extruder") or {}, status.get("heater_bed") or {}
    progress, file_progress = progress_pair(status, metadata)
    duration = stats.get("total_duration") or 0
    started, reasons = True, []
    if not started_by_progress(progress, file_progress, min_progress):
        started = False
        reasons.append("progress %.1f%% <%g%%" % (progress * 100, min_progress))
    temperature, target = extruder.get("temperature") or 0, extruder.get("target") or 0
    if target > 0 and abs(temperature - target) > hotend_tol:
        started = False
        reasons.append("hotend %.0f/%.0fC not at temperature" % (temperature, target))
    if (bed.get("target") or 0) > 0 and abs((bed.get("temperature") or 0) - bed["target"]) > 10:
        reasons.append("bed %.0f/%.0fC not at temperature" % (bed.get("temperature") or 0, bed["target"]))  # written down, it does not block
    if duration < warmup:  # 90 s by default: heating and the mesh often take less than a minute
        started = False
        reasons.append("duration %.0fs <%ss" % (duration, warmup))
    position = (status.get("toolhead") or {}).get("position") or []
    if len(position) >= 3 and isinstance(position[2], (int, float)) and position[2] > 15:
        reasons.append("Z=%.1fmm high (mesh?)" % position[2])  # written down too
    return started, reasons


AI_DEFECT_KEYS = ("spaghetti", "empty_bed", "layer_shift", "warping")


def normalize_action(value):
    """The AI's advice as CONTINUE / PAUSE / CANCEL; "" when there is none."""
    text = str(value or "").upper()
    # 1.198.22: PAUSE spelled out on both sides («PAUSED» counts; an Italian «PAUSA» or «PAUSING» is no action, 1.198.5).
    # 1.198.9: written twice: Watcher._level in notifier/klippeye_notifier.py reads the first word the same way.
    # 1.149.0: the first word only: a copied template («CONTINUE|PAUSE|CANCEL») or a negation («PAUSE (do not cancel)») is no stop
    word = re.match(r"\W*(CANCEL|PAUSE|CONTIN)", text)
    if word:
        return {"CANCEL": "CANCEL", "PAUSE": "PAUSE"}.get(word.group(1), "CONTINUE")
    return "CONTINUE" if text.strip() else ""


def build_ai_prompt(score, state, filename, progress, hotend, ref_age=None, language="en", local=None, part=""):
    """The text for the AI: neutral (it does not say "it is spaghetti"), it explains what the camera sees, what a defect is
    and what is not, and asks to describe before deciding. The free texts come back in `language`. `local` (1.106): the
    local model's rating and why the AI is asked ({"score": %, "why": "motion+local" | "local_sure" | "local_doubt"}).
    `part` (1.121): the line of part_hint about the size and the place of the part."""
    if local and local.get("score") is not None and local.get("why") in ("local_sure", "local_doubt"):
        noticed = ("A small image model on the printer rates this picture %.0f%% likely to show a failed print (it can be wrong both ways). "
                   "We do NOT know whether there is a problem." % local["score"])
    else:
        noticed = ("The local check noticed a change that stays in the picture (score %s%%), but it is usually harmless: print head, the part growing, "
                   "shadows, reflections. We do NOT know whether there is a problem." % score)
        if local and local.get("score") is not None:
            noticed += " A small image model on the printer rates the picture %.0f%% likely to show a failed print (it can be wrong both ways)." % local["score"]
    pictures = ("I am sending TWO pictures: the first is BEFORE (about %d seconds ago), the second is NOW. Compare them: what counts is what changed and stays." % (ref_age or 0)
                if ref_age is not None else "I am sending ONE picture (now).")
    return f"""You are watching a 3D print (a Klipper printer). The camera is fixed: the print head, its cables and parts of the gantry may appear in the picture.

{noticed}

{pictures}

TELEMETRY: state {state}; file {filename}; progress {progress:.1f}%; nozzle {hotend:.0f} C.
{part}

REAL PROBLEMS (only if you see them clearly):
- spaghetti: tangled filament or filament detached from the part, strands in the air, a nest on the bed or around the nozzle;
- part detached from the bed, moved or fallen;
- layer shift (the part has a sharp sideways step);
- obvious warping (corners lifted from the bed);
- empty bed (the part came off): ONLY when the part is clearly visible in the BEFORE picture and missing or moved in the NOW picture. A part you cannot see is NOT an empty bed: it may be small, low, far, out of the picture or behind the print head. With one picture, never report an empty bed.

NOT PROBLEMS: the print head and its wiring, the gantry, skirt, brim and purge line, supports, visible infill, the part rising layer after layer, reflections, shadows, thin hairs (stringing).

How to proceed: 1) describe in one sentence what you see; 2) report a defect only if it is obvious; when in doubt the answer is CONTINUE. Confidence is the probability in % that the defect is real: below 50 if you are not sure.

Write "observation", "note" and "summary" in {LANGUAGE_NAMES.get(language, "English")}; keep the keys and the action words in English.

Answer ONLY with valid JSON:
{{
  "observation": "what you see, one sentence",
  "spaghetti": {{"detected": true/false, "confidence": 0-100, "note": "detail"}},
  "empty_bed": {{"detected": true/false, "confidence": 0-100}},
  "layer_shift": {{"detected": true/false, "confidence": 0-100}},
  "warping": {{"detected": true/false, "confidence": 0-100}},
  "action": "CONTINUE|PAUSE|CANCEL",
  "summary": "short sentence, at most 20 words"
}}
"""


def apply_min_confidence(parsed, minimum, language="en"):
    """If the AI suggests PAUSE/CANCEL but no defect has the minimum confidence, the verdict becomes CONTINUE (the original
    stays written in "original_action"). -> (verdict, downgraded)"""
    action = normalize_action(parsed.get("action"))
    if minimum <= 0 or action not in ("PAUSE", "CANCEL"):
        return parsed, False
    defects = [v for k, v in parsed.items() if k in AI_DEFECT_KEYS and isinstance(v, dict)]
    for d in defects:
        confidence = d.get("confidence")
        if d.get("detected") is True and isinstance(confidence, (int, float)) and not isinstance(confidence, bool) and confidence >= minimum:
            return parsed, False
    out = dict(parsed)
    out["original_action"] = action
    out["action"] = "CONTINUE"
    out["summary"] = bt("No defect is sure enough (threshold {threshold}%).", language, threshold=minimum) + " " + str(parsed.get("summary", ""))
    return out, True
