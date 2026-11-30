"""
The judging part of KlippEye's AI print monitor: given the camera pictures of a print, one after the other, it decides when
something suspicious stays in the picture long enough to call the AI (a "trigger").

It is used in two places, so that they always judge the same way:
  * the backend (klippeye_backend.py, LightDetector), live, on the pictures of the camera;
  * the replay (scripts/replay.py), on the pictures recorded during earlier prints (recorder.py), to count how many alarms a
    given set of thresholds would have raised.
Time is passed in (`now`), never read here, so a replay runs as fast as the computer allows. Needs OpenCV and numpy.

The machine masks (phase 4b, machine_masks.py): with each picture the caller may give `ignore`, the parts of the picture
where the toolhead and the gantry are at that moment. They are left out of everything: of the comparison, of the background
(each background picture keeps its own mask and the background is the median of the pictures that saw that point free) and
of the "the whole picture changed" check.
"""
import math
import os
import time
from collections import deque

try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except ImportError:  # the backend still starts without them; the monitor stays off
    cv2 = None
    np = None
    HAS_CV2 = False


def opencv_threads(cores=None):
    """1.129: how many cores OpenCV (the camera checks and the local model) may use at once: at most 2, and always one
    left free on a Raspberry with 2 or more, so that Klipper is never kept waiting by a picture being judged. The
    environment variable KLIPPEYE_CV_THREADS (1..8) chooses another number."""
    wanted = os.environ.get("KLIPPEYE_CV_THREADS", "")
    if wanted.isdigit() and 1 <= int(wanted) <= 8:
        return int(wanted)
    cores = cores or os.cpu_count() or 1
    return max(1, min(2, cores - 1))


if HAS_CV2:
    try:
        cv2.setNumThreads(opencv_threads())
    except Exception:  # noqa: BLE001 - an OpenCV built without threads: nothing to limit
        pass

OPENCV_WIDTH = 1080   # the pictures are looked at in this size (the filter works at half of it)
OPENCV_HEIGHT = 720
REFERENCE_SAMPLES = 7  # background pictures (median)
REFERENCE_MIN = 5  # below this number the comparison is not ready
GLOBAL_STREAK_MAX = 10  # checks in a row with a "global" change before it counts as real
INSIDE_WEIGHT = 0.5  # 1.70: a change on the part counts half: a share of the part, not of the whole bed
INSIDE_MIN_PX = 150  # a part this small in the picture (half resolution) is not looked inside
BOOST_SCORE = 0.6  # 1.124: with the local model in doubt, a suspicious check needs only 60% of the usual change


def prepare_check(ignore, marks):
    """1.157.1: what a check leaves out: the toolhead and gantry mask and the purge's marks joined into one mask (either
    may be None). The live monitor and scripts/replay.py both call this, so a measured check is the check that runs."""
    if marks is None:
        return ignore
    if ignore is None:
        return marks
    return cv2.bitwise_or(ignore, cv2.resize(marks, (ignore.shape[1], ignore.shape[0]), interpolation=cv2.INTER_NEAREST))


def ask_rule(sure_run, doubt_run, early):
    """1.157.1: when the local model asks the online AI by itself (the monitor's `_local_look` and ml/evaluate.py share
    it): three «sure» looks in a row in the first minutes of a print (`early`), later two «sure» or three «in doubt».
    -> "local_sure", "local_doubt" or None."""
    if sure_run >= (3 if early else 2):
        return "local_sure"
    if doubt_run >= 3 and not early:
        return "local_doubt"
    return None


class FrameJudge:
    """The thresholds and the memory of the monitor (background, recent changes, counters) and the decision for one picture."""

    def __init__(self):
        self.verbose = True  # live: a line in the log for every anomaly; the replay is quiet
        self.last_frames = deque(maxlen=5)
        self.roi = None
        # The thresholds below are the defaults; apply_config() puts the saved ones (monitor.json).
        self.sensitivity = 35
        self.trigger_count = 0
        self.trigger_threshold = 3
        self.cooldown_until = 0
        self.cooldown_sec = 90
        self.ai_cooldown = 120
        self.score_threshold = 2.5  # % of the outer band that must move
        self.check_interval = 3  # seconds between two checks
        self.border = 0.25  # width of the outer band, fraction of the watched area
        self.warmup = 90  # seconds of printing before checking starts
        self.min_progress = 2  # % of progress before checking starts
        self.hotend_tol = 8  # how far the nozzle may be from its target temperature
        self.ai_model = ""
        self.persistent_filter = True  # the filter against false alarms (see _persistent_score)
        self.persist_checks = 3
        self.machine_masks = True  # leave out the toolhead and the gantry (the caller gives the mask: machine_masks.py)
        self.expected_zone = True  # watch the whole bed except the objects (the caller gives the zone: print_zone.py)
        self.inside_parts = True  # 1.70: inside the zone, the part already printed is watched too (print_zone.py, "settled")
        self.reference_seconds = 60
        self.global_change = 30.0
        self.ai_min_confidence = 70
        self.ai_send_reference = True
        self.ai_online = True   # 1.119: off = the local model alone, no picture goes to an online service
        self.local_enabled, self.local_filter, self.local_alone = True, True, False   # 1.106: the local model
        self.local_every, self.local_doubt, self.local_sure = 15, 35, 80
        self.recent_masks = deque(maxlen=2 * 3)  # (changed, seen) of the last checks: twice persist_checks (see _persistent)
        self.ref_small = deque(maxlen=REFERENCE_SAMPLES)  # (time, small grey picture) for the background
        self.ref_jpegs = deque(maxlen=REFERENCE_SAMPLES)  # (time, picture as the camera sent it) to show the AI "how it was before"
        self.ref_ignore = deque(maxlen=REFERENCE_SAMPLES)  # the machine mask of each background picture (or None)
        self.bg = None
        self.bg_unknown = None  # points that no background picture saw free of the toolhead (not compared)
        self.last_ignore = None  # the mask of the previous picture (the comparison without the filter)
        self.global_streak = 0
        self.global_streak_max = GLOBAL_STREAK_MAX
        # 1.124: what the motion detection tells the local model, and back
        self.change_box = None  # (x, y, w, h) in fractions of the picture: the biggest change that stayed, at the last check that had one
        self.change_at = None   # when that was (seconds)
        self._now = None
        self.boost = False      # the local model has a doubt: an alarm needs a smaller change and one suspicious check fewer
        self.stats = {
            "frames_checked": 0,
            "anomalies": 0,
            "last_trigger": None,
            "last_score": 0,
            "peak_score": 0,
            "status": "idle - waiting for a print",
        }

    def log(self, text):
        if self.verbose:
            print(text)

    def apply_config(self, values):
        """Puts the thresholds in use (the settings of monitor.json). They apply from the next check, nothing is restarted.
        A key that is missing keeps its value (the replay may give only some)."""
        get = values.get
        self.sensitivity = get("sensitivity", self.sensitivity)
        self.score_threshold = get("score_threshold", self.score_threshold)
        self.trigger_threshold = get("trigger_count", self.trigger_threshold)
        self.check_interval = get("check_interval", self.check_interval)
        self.border = get("border", self.border * 100.0) / 100.0
        self.cooldown_sec = get("cooldown", self.cooldown_sec)
        self.ai_cooldown = get("ai_cooldown", self.ai_cooldown)
        self.warmup = get("warmup_seconds", self.warmup)
        self.min_progress = get("min_progress", self.min_progress)
        self.hotend_tol = get("hotend_tolerance", self.hotend_tol)
        self.ai_model = get("ai_model", self.ai_model)
        self.persistent_filter = get("persistent_filter", self.persistent_filter)
        self.machine_masks = get("machine_masks", self.machine_masks)
        self.expected_zone = get("expected_zone", self.expected_zone)
        self.inside_parts = get("inside_parts", self.inside_parts)
        persist = get("persist_checks", self.persist_checks)
        if persist != self.persist_checks or self.recent_masks.maxlen != 2 * persist:
            self.recent_masks = deque(maxlen=2 * persist)
        self.persist_checks = persist
        self.reference_seconds = get("reference_seconds", self.reference_seconds)
        self.global_change = get("global_change", self.global_change)
        self.ai_min_confidence = get("ai_min_confidence", self.ai_min_confidence)
        self.ai_send_reference = get("ai_send_reference", self.ai_send_reference)
        self.ai_online = get("ai_online", self.ai_online)
        self.local_enabled = get("local_enabled", self.local_enabled)
        self.local_filter = get("local_filter", self.local_filter)
        self.local_alone = get("local_alone", self.local_alone)
        self.local_every = get("local_every", self.local_every)
        self.local_doubt = get("local_doubt", self.local_doubt)
        self.local_sure = get("local_sure", self.local_sure)
        # 1.148.0: a light that stays on is a «global» change until the background has followed it: 4 of the 7 background
        # pictures, one every few checks (10 checks gave up before: a false alarm at every light change)
        spacing = math.ceil(max(self.check_interval, self.reference_seconds / REFERENCE_SAMPLES) / max(self.check_interval, 0.1))
        self.global_streak_max = max(GLOBAL_STREAK_MAX, (REFERENCE_SAMPLES // 2 + 1) * spacing + 1)
        if "roi" in values:
            x, y, w, h = values["roi"]  # in % of the picture -> pixels of the resized picture (1080x720)
            self.roi = (int(OPENCV_WIDTH * x / 100), int(OPENCV_HEIGHT * y / 100), int(OPENCV_WIDTH * w / 100), int(OPENCV_HEIGHT * h / 100))

    def judge(self, frame, raw, now, ignore=None, zone=None):
        """One check of one picture (`frame` decoded by OpenCV, `raw` as the camera sent it) taken at `now` (seconds).
        `ignore`: the machine mask of this picture (uint8, any size, 255 = leave out) or None.
        `zone`: (watched, expected) pictures of the expected zone (print_zone.masks) or None (the outer band, as before).
        -> (score in % or None when there is nothing to count yet, True when this check triggers the alarm).
        After a trigger the monitor rests until `cooldown_until`: the caller does not judge pictures before then."""
        score = self._persistent_score(frame, raw, now, ignore, zone) if self.persistent_filter else self._motion_score(frame, ignore)
        if score is None:  # the comparison is not ready yet, or this check is to be ignored (light change)
            return None, False
        self.stats["last_score"] = round(score, 2)
        self.stats["peak_score"] = max(self.stats.get("peak_score") or 0, round(score, 2))
        threshold, needed = self.limits()
        # threshold: more than 2.5% (default) of the outer pixels moving = suspicious
        if score > threshold:
            self.trigger_count += 1
            self.stats["anomalies"] += 1
            self.log(f"[OPENCV] Anomaly {self.trigger_count}/{needed} score={score:.2f}%")
        else:
            self.trigger_count = max(0, self.trigger_count - 1)
        if self.trigger_count < needed:
            return score, False
        self.log(f"[OPENCV] TRIGGER score={score:.2f}%")
        self.stats["last_trigger"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
        self.stats["status"] = f"TRIGGERED score={score:.2f}%"
        self.cooldown_until = now + self.cooldown_sec
        self.trigger_count = 0
        return score, True

    def limits(self):
        """(score threshold, suspicious checks needed) in use now: lower while the local model has a doubt (`boost`)."""
        if self.boost:
            return self.score_threshold * BOOST_SCORE, max(1, self.trigger_threshold - 1)
        return self.score_threshold, self.trigger_threshold

    def reset_peak(self):
        self.stats["peak_score"] = 0
        self.change_box = self.change_at = None

    def _note_change(self, persistent, offset=(0, 0), now=None):
        """The biggest patch of `persistent` (a part of the half-size picture starting at `offset`) as a box in fractions
        of the whole picture: where the local model is asked to look closer (1.124)."""
        if persistent is None or not cv2.countNonZero(persistent):
            return
        contours = cv2.findContours(persistent, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]
        if not contours:
            return
        x, y, w, h = cv2.boundingRect(max(contours, key=cv2.contourArea))
        width, height = OPENCV_WIDTH / 2.0, OPENCV_HEIGHT / 2.0
        self.change_box = ((x + offset[0]) / width, (y + offset[1]) / height, w / width, h / height)
        self.change_at = time.time() if now is None else now

    @staticmethod
    def _fit_mask(ignore, shape):
        """The machine mask at the size of the picture being looked at (None stays None)."""
        if ignore is None:
            return None
        h, w = shape[:2]
        if ignore.shape[:2] != (h, w):
            ignore = cv2.resize(ignore, (w, h), interpolation=cv2.INTER_NEAREST)
        return ignore

    def _note_masked(self, ignore):
        self.stats["masked"] = None if ignore is None else round(cv2.countNonZero(ignore) * 100.0 / ignore.size, 1)

    def _motion_score(self, frame, ignore=None):
        """The older detection (filter off): how much the outer band moves between two pictures in a row, in % of the area."""
        small = cv2.resize(frame, (OPENCV_WIDTH, OPENCV_HEIGHT))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (21, 21), 0)
        self.last_frames.append(gray)
        self.stats["frames_checked"] += 1
        self.stats["status"] = "scanning"
        if len(self.last_frames) < 3:
            return None
        prev = self.last_frames[-2]  # compare with the previous picture (simple background subtraction)
        diff = cv2.absdiff(prev, gray)
        thresh = cv2.threshold(diff, self.sensitivity, 255, cv2.THRESH_BINARY)[1]
        thresh = cv2.dilate(thresh, None, iterations=2)
        now_mask, before = self._fit_mask(ignore, thresh.shape), self.last_ignore
        self.last_ignore = now_mask
        both = now_mask if before is None or now_mask is None else cv2.bitwise_or(now_mask, before)
        self._note_masked(both)
        if both is not None:
            thresh = cv2.bitwise_and(thresh, cv2.bitwise_not(both))  # where the toolhead is now or was in the previous picture
        return self._periphery_score(thresh, 1.0)

    def _roi_rect(self, shape, scale):
        """The watched area (pixels of the 1080x720 picture) at the scale of the picture being looked at."""
        h, w = shape[:2]
        if self.roi is None:
            return int(w * 0.2), int(h * 0.2), int(w * 0.6), int(h * 0.6)
        x, y, rw, rh = self.roi
        return int(x * scale), int(y * scale), int(rw * scale), int(rh * scale)

    def _periphery_mask(self, h, w):
        border = self.border  # outer band: 25% by default
        mask = np.zeros((h, w), np.uint8)
        mask[:int(h * border), :] = 255  # top
        mask[int(h * (1 - border)):, :] = 255  # bottom
        mask[:, :int(w * border)] = 255  # left
        mask[:, int(w * (1 - border)):] = 255  # right
        return mask

    def _periphery_score(self, thresh, scale):
        """% of the watched area covered by "changed" points in the outer band."""
        x, y, rw, rh = self._roi_rect(thresh.shape, scale)
        roi_thresh = thresh[y:y + rh, x:x + rw]
        h_roi, w_roi = roi_thresh.shape
        if h_roi == 0 or w_roi == 0:
            return 0.0
        moved = cv2.bitwise_and(roi_thresh, roi_thresh, mask=self._periphery_mask(h_roi, w_roi))
        return (cv2.countNonZero(moved) / (w_roi * h_roi)) * 100

    def _reset_reference(self):
        self.ref_small.clear()
        self.ref_jpegs.clear()
        self.ref_ignore.clear()
        self.recent_masks.clear()
        self.bg = None
        self.bg_unknown = None
        self.last_ignore = None
        self.global_streak = 0

    def _persistent_score(self, frame, raw, now=None, ignore=None, zone=None):
        """
        The filter against false alarms. Instead of comparing two pictures in a row (the passing print head is enough to trigger):
          1. the BACKGROUND is the median of 7 pictures spread over the last `reference_seconds`: what stays in a place only
             for a moment (print head, hand, reflection) is not part of it;
          2. the average brightness is aligned to the background's (the camera adjusting its exposure is not movement);
          3. if more than `global_change`% of the whole picture changes at once (light, camera moved) the check is ignored, but
             if it lasts as long as the background needs to follow it (`global_streak_max` checks, see apply_config) it is a real change;
          4. only what changed against the background, in the outer band of the area, in ALL the last `persist_checks` checks counts;
          5. the machine masks (`ignore`) are left out of all of it;
          6. with an expected zone (`zone` = (watched, expected) pictures, print_zone.py) the whole watched area counts except
             the expected zone, instead of the outer band of the rectangle.
        It works at half resolution: 4 times fewer points to look at. -> % of the area, or None (nothing to count now).
        """
        now = time.time() if now is None else now
        self._now = now
        small = cv2.resize(frame, (OPENCV_WIDTH // 2, OPENCV_HEIGHT // 2), interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (11, 11), 0)
        ignore = self._fit_mask(ignore, gray.shape)
        self._note_masked(ignore)
        self.stats["frames_checked"] += 1
        if self.ref_small and now - self.ref_small[-1][0] > 2 * self.reference_seconds:
            self._reset_reference()  # a long pause: the old background is no longer valid
        result = None
        if self.bg is not None and self.bg.shape == gray.shape:
            result = self._compare_with_background(gray, ignore, zone)
        else:
            self.stats["status"] = "preparing the comparison (%d/%d pictures)" % (len(self.ref_small), REFERENCE_MIN)
        step = max(self.check_interval, self.reference_seconds / REFERENCE_SAMPLES)
        if not self.ref_small or now - self.ref_small[-1][0] >= step:
            self.ref_small.append((now, gray))
            self.ref_jpegs.append((now, raw))
            self.ref_ignore.append(ignore)
            if len(self.ref_small) >= REFERENCE_MIN:
                self._make_background()
        return result

    def _make_background(self):
        """The median of the background pictures; with machine masks, for each point only the pictures that saw it free."""
        stack = np.stack([g for _, g in self.ref_small])
        masks = list(self.ref_ignore)
        if all(m is None for m in masks) or any(m is not None and m.shape != stack.shape[1:] for m in masks):
            self.bg, self.bg_unknown = np.median(stack, axis=0).astype(np.uint8), None
            return
        hidden = np.stack([np.zeros(stack.shape[1:], bool) if m is None else m > 0 for m in masks])
        values = np.where(hidden, 999, stack.astype(np.int16))
        values.sort(axis=0)
        free = (~hidden).sum(axis=0)
        pick = np.maximum(free - 1, 0) // 2  # the (lower) median of the free values, which come first after sorting
        bg = np.take_along_axis(values, pick[None], axis=0)[0]
        unknown = free == 0
        self.bg = np.where(unknown, 0, bg).astype(np.uint8)
        self.bg_unknown = unknown.astype(np.uint8) * 255 if unknown.any() else None

    def _compare_with_background(self, gray, ignore=None, zone=None):
        leave_out = ignore
        if self.bg_unknown is not None:
            leave_out = self.bg_unknown if leave_out is None else cv2.bitwise_or(leave_out, self.bg_unknown)
        keep = None if leave_out is None else cv2.bitwise_not(leave_out)
        if keep is None:
            shift = float(gray.mean()) - float(self.bg.mean())
        else:
            shift = float(cv2.mean(gray, mask=keep)[0]) - float(cv2.mean(self.bg, mask=keep)[0])
        if abs(shift) > 1:
            gray = cv2.subtract(gray, round(shift)) if shift > 0 else cv2.add(gray, round(-shift))   # stops at 0 and 255 (no mirrored blacks)
        thresh = cv2.threshold(cv2.absdiff(self.bg, gray), self.sensitivity, 255, cv2.THRESH_BINARY)[1]
        if keep is not None:
            thresh = cv2.bitwise_and(thresh, keep)
        visible = thresh.size if keep is None else max(1, cv2.countNonZero(keep))
        changed = cv2.countNonZero(thresh) * 100.0 / visible
        self.stats["global_change"] = round(changed, 1)
        if changed > self.global_change:
            self.global_streak += 1
            self.recent_masks.clear()
            if self.global_streak < self.global_streak_max:
                self.stats["ignored_global"] = self.stats.get("ignored_global", 0) + 1
                self.stats["status"] = f"light change or camera moved ({changed:.0f}% of the picture): ignored"
                return None
            self.stats["status"] = "scanning (large lasting change)"
            return changed  # it lasted many checks: not a flash of light
        self.global_streak = 0
        thresh = cv2.dilate(thresh, None, iterations=1)
        if keep is not None:
            thresh = cv2.bitwise_and(thresh, keep)
        if zone is not None:
            return self._zone_score(thresh, keep, zone)
        x, y, rw, rh = self._roi_rect(thresh.shape, 0.5)
        roi = thresh[y:y + rh, x:x + rw]
        if roi.size == 0:
            return 0.0
        seen = None if keep is None else keep[y:y + rh, x:x + rw]
        persistent = self._persistent(roi, seen)
        self.stats["status"] = "scanning"
        if persistent is None:
            return 0.0
        h_roi, w_roi = persistent.shape
        stays = cv2.bitwise_and(persistent, persistent, mask=self._periphery_mask(h_roi, w_roi))
        self._note_change(stays, (x, y), self._now)
        return (cv2.countNonZero(stays) / (w_roi * h_roi)) * 100

    def _persistent(self, changed, seen):
        """What changed in ALL the last `persist_checks` checks. A point hidden by the machine masks in a check (`seen` = 0
        there) does not break the chain: hidden is "not known", not "unchanged" (the toolhead passing over a failure must not
        hide it). For each point the last `persist_checks` checks in which it was SEEN count, looking back at most twice as
        far; a point never hidden is judged exactly as before (the last `persist_checks` checks).
        -> the persistent picture, or None while there are not enough checks yet."""
        if self.recent_masks and self.recent_masks[-1][0].shape != changed.shape:
            self.recent_masks.clear()  # the area was changed from the menu
        self.recent_masks.append((changed, seen))
        need = self.persist_checks
        if len(self.recent_masks) < need:
            return None
        window = list(self.recent_masks)
        if all(v is None for _, v in window[-need:]):
            persistent = window[-1][0]
            for other, _ in window[-need:-1]:
                persistent = cv2.bitwise_and(persistent, other)
            return persistent
        ok = np.ones(changed.shape, bool)
        remaining = np.full(changed.shape, need, np.int8)
        for c, v in reversed(window):
            use = (remaining > 0) if v is None else (v > 0) & (remaining > 0)
            ok &= ~use | (c > 0)
            remaining -= use
        return (ok & (remaining <= 0)).astype(np.uint8) * 255

    def _zone_score(self, thresh, keep, zone):
        """Phase 4c (print_zone.py): the whole watched area (the volume above the bed) except the expected zone (the
        objects up to the height being printed): a change that stays there is plastic where no part should be.
        1.70: with a third picture (the part already printed, `settled`) the part is watched too: it does not change any
        more, so what stays changed there (a string, spaghetti in front of it) counts. Its edges are left out (a bed that
        moves in Z shifts them a little), and it is measured against the part's own visible area, not the whole bed: a
        thin string is a small share of the bed but a clear share of the part.
        -> % of the watched area (or of the part, halved, when that is higher)."""
        fitted = [self._fit_mask(m, thresh.shape) for m in zone]
        watched, expected = fitted[0], fitted[1]
        area = cv2.bitwise_and(watched, cv2.bitwise_not(expected))
        inside = None
        hidden_part = False
        if self.inside_parts and len(fitted) > 2 and fitted[2] is not None:
            inside = cv2.bitwise_and(cv2.erode(fitted[2], np.ones((7, 7), np.uint8)), watched)
            if keep is not None:
                inside = cv2.bitwise_and(inside, keep)
            if cv2.countNonZero(inside) < INSIDE_MIN_PX:
                # the part is there but hidden now (the toolhead in front of it): this check knows nothing about it
                hidden_part = cv2.countNonZero(fitted[2]) >= INSIDE_MIN_PX
                inside = None
        both = area if inside is None else cv2.bitwise_or(area, inside)
        changed = cv2.bitwise_and(thresh, both)
        seen = both if keep is None else cv2.bitwise_and(both, keep)
        persistent = self._persistent(changed, seen)
        self.stats["status"] = "scanning (whole bed, and the parts below the layer being printed)" if inside is not None else "scanning (whole bed, outside the parts)"
        total = cv2.countNonZero(watched)
        self.stats["zone_watched"] = round(total * 100.0 / watched.size, 1)
        if persistent is None or total == 0:
            return 0.0
        self._note_change(persistent, (0, 0), self._now)
        score = cv2.countNonZero(cv2.bitwise_and(persistent, area)) * 100.0 / total
        if hidden_part and score <= self.limits()[0]:  # 1.133.1: the threshold in use (lower while the local model doubts)
            return None  # neither a yes nor a no: an alarm building up on the part is not lowered by it
        if inside is not None:
            part = cv2.countNonZero(cv2.bitwise_and(persistent, inside)) * 100.0 / cv2.countNonZero(inside)
            self.stats["inside_change"] = round(part, 1)
            score = max(score, part * INSIDE_WEIGHT)
        return score
