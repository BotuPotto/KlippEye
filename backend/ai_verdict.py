"""The AI monitor's pure rules: the boxes of the views, the question, how the answer is read, judged and confirmed.
Moved out of klippeye_backend.py (1.196.3) as they were; no Flask, no module state."""
import json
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


EMPTY_BED_MIN_CONFIDENCE = 85   # 1.121: a detached part needs this much at least, whatever the threshold of the other defects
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


def detached_doubt(z, side, failing, language="en", hidden=False):
    """Why a «detached part» is not trusted for this answer, or None when it is (1.121, before only the height counted):
    a part that came off and a part the camera cannot see look the same."""
    if hidden:
        return bt("The print head covers the part in this picture: «detached part» is not trusted.", language)
    if z is not None and z < EMPTY_BED_MIN_Z:
        return bt("The print is still lower than {height} mm: the camera can hardly see it, «detached part» is not trusted.", language, height="%g" % EMPTY_BED_MIN_Z)
    if side is not None and side < EMPTY_BED_SMALL_MM:
        return bt("The part is smaller than {size} mm: too small for the camera to say it is gone, «detached part» is not trusted.", language, size="%g" % EMPTY_BED_SMALL_MM)
    if failing < EMPTY_BED_MIN_CONFIDENCE:
        return bt("The AI is not sure enough that the part came off (it needs {threshold}%).", language, threshold=EMPTY_BED_MIN_CONFIDENCE)
    return None


def confirm_stop(first, second, language="en", seconds=AI_CONFIRM_DELAY_S):
    """A stop proposed by the AI holds only if a second look, `seconds` later on a new picture, proposes a stop
    too (1.102): a real failure stays (spaghetti grows, a part stays off the bed), a reflection, a shadow or the head
    passing over do not. `second` None: the second look could not be made (an error of the service): the first stands,
    so a real failure is never let go for that; a CANCEL becomes PAUSE (1.198.9: nobody looked at it twice). -> the verdict that counts."""
    if second is None:
        return dict(first, confirmed=None, action="PAUSE")
    if second["action"] != "CONTINUE":   # the milder of the two
        return dict(first, confirmed=True, action="CANCEL" if first["action"] == second["action"] == "CANCEL" else "PAUSE")
    return dict(first, confirmed=False, original_action=first["action"], action="CONTINUE",
                summary=bt("Not confirmed: {seconds} s later, on a new picture, the AI sees no problem.", language, seconds=seconds) + " " + second["summary"])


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


# 1.207.0: one question for every service, about one picture. The words were measured on judged pictures of several
# printers (.claude/rules/ai-monitor.md has the numbers): measure again before changing them.
VIEW = "This is the view of a camera watching a 3D printer. "
FAILING = ("filament tangled like spaghetti, loose strands in the air or piled on the bed or on the part, a nest or a blob "
           "around the nozzle, or the part torn off the bed")
NORMAL = (" These are normal: the print head with its fan, wires and tubes, the gantry, a skirt, a brim, a purge line, "
          "supports, visible infill, thin hairs, reflections, objects around the printer.")
EMPTY_BED_ASK_Z = 5.0  # 1.207.2: a print this high (mm) stands on the bed: an empty one is a failure, not the start
HEIGHT_CHECKS = 20     # 1.207.2: a minute, with a check every 3 s


def height_reached(heights):
    """1.207.2: the height (mm) a print has surely reached: the lowest of the nozzle's at its last HEIGHT_CHECKS checks, because it
    heats, parks and hops higher than the print. None until they are known."""
    last = heights[-HEIGHT_CHECKS:]
    return min(last) if len(last) == HEIGHT_CHECKS and None not in last else None


def _words(height):
    """(the view, what is a failure, what is not, whether an empty bed is one) for a print that has reached `height` mm."""
    if height is None or height < EMPTY_BED_ASK_Z:
        return VIEW, FAILING + ".", "the print is going well, or nothing is printed yet." + NORMAL, False
    return (VIEW + "The print has already reached %d mm of height. " % height, FAILING + " or gone, with the bed empty.",
            "the print is going well." + NORMAL, True)


def decision_questions(height=None):
    """The same question for a Gemini Decision model, which answers with probabilities instead of words. 1.207.3: only the kind says
    the height, because in the yes/no it disturbed more good prints; decision_failing puts the two answers together."""
    view, _failing, _going_well, gone = _words(height)
    _view, failing, going_well, _gone = _words(None)
    return {
        "failing": {"type": "noul", "instructions": VIEW + "Is the print failing?", "criteria": {
            "true_description": failing[0].upper() + failing[1:], "false_description": going_well[0].upper() + going_well[1:]}},
        "kind": {"type": "choice", "instructions": view + "What does it show?", "criteria": {
            "fine": "A print going well." if gone else "A print going well, or an empty bed.",
            "tangle": "Filament tangled like spaghetti, loose strands in the air or piled on the bed or on the part.",
            "detached": "The part torn off the bed, moved or fallen over" + (", or an empty bed." if gone else "."),
            "blob": "A nest or a blob of plastic around the nozzle.",
            "unclear": "A view too dark, blurred or covered to tell."}},
    }


def decision_failing(failing, kinds, height):
    """1.207.3: how likely (0-1) a print that has reached `height` mm is failing, from Decision's yes/no and the probability of each
    kind. An empty bed is normal for the yes/no; from EMPTY_BED_ASK_Z up a «detached» that is sure enough is a sure failure."""
    gone = kinds.get("detached", 0)
    if _words(height)[3] and 100 * gone >= EMPTY_BED_MIN_CONFIDENCE:
        return max(failing, gone, CANCEL_FROM / 100)
    return failing


# what a kind of failure is among the defects of the settings («Defects to consider»); «unclear», or a word of the
# service's own, counts with the commonest one
DEFECTS = {"tangle": "spaghetti", "blob": "spaghetti", "detached": "empty_bed"}
CANCEL_FROM = 90   # from this probability a failure of a known kind is a CANCEL, below it a PAUSE


def build_ai_prompt(language="en", height=None):
    """The question for a chat model. 1.207.1: it looks and judges in English, where a small model is right more often, and
    puts its sentence in `language` at the end."""
    name = LANGUAGE_NAMES.get(language, "English")
    translated = name != "English"
    view, failing, going_well, _gone = _words(height)
    return (view + "Is the print failing?\n\nFailing: " + failing + "\nNot failing: " + going_well
            + "\n\nAnswer ONLY with a JSON object with these " + ("four" if translated else "three") + " keys:\n"
            + '"seen": one short sentence in English, what is on the bed and around the nozzle;\n'
            + '"kind": one word among fine, tangle, detached, blob, unclear;\n'
            + '"failing": a number from 0 to 100, how likely the print is failing'
            + (';\n"translation": the sentence of "seen" in ' + name + "." if translated else "."))


def read_look(text):
    """A chat model's answer to build_ai_prompt -> {"kind", "failing" (0-100), "seen"}, or None when it cannot be read."""
    try:
        data = json.loads(re.findall(r"\{[^{}]*\}", text)[-1])   # the last object: some think aloud first, or put it between ```
        failing = float(str(data["failing"]).strip(" %"))
    except (IndexError, KeyError, TypeError, ValueError):
        return None
    if 0 < failing < 1:
        failing *= 100   # 0.95 is 95%
    if not 0 <= failing <= 100:
        return None
    return {"kind": str(data.get("kind") or "").strip().lower(), "failing": failing, "seen": str(data.get("translation") or data.get("seen") or "").strip()}


def kind_text(kind, language="en"):
    """What a look saw, for a service that answers without words."""
    return {"fine": bt("The print looks fine.", language),
            "tangle": bt("The filament looks tangled, like spaghetti.", language),
            "detached": bt("The part looks torn off the bed, moved or fallen over.", language),
            "blob": bt("There is a nest or a blob of plastic around the nozzle.", language)}.get(kind) or bt("Something looks wrong with the print.", language)


def verdict_of(look, minimum, language="en", z=None, side=None, hidden=False):
    """One look -> the verdict the notifier and the dashboard read. The action comes from the probability, never from the
    service: from `minimum` % on it is a stop. A detached part the camera could not have seen well is not (detached_doubt)."""
    kind, failing = look["kind"], int(round(look["failing"]))
    stop, defect = failing >= minimum, DEFECTS.get(kind, "spaghetti")
    action = "CONTINUE" if not stop else "CANCEL" if failing >= CANCEL_FROM and kind in DEFECTS else "PAUSE"
    summary = look["seen"] or kind_text(kind if stop else "fine", language)
    verdict = {"action": action, "failing": failing, "kind": kind, "summary": summary, defect: {"detected": stop, "confidence": failing}}
    doubt = detached_doubt(z, side, failing, language, hidden) if stop and defect == "empty_bed" else None
    if doubt:
        verdict.update(action="CONTINUE", original_action=action, summary=doubt + " " + summary, empty_bed={"detected": False, "confidence": failing})
    return verdict
