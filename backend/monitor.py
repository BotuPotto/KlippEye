"""
KlippEye - the AI print monitor: the alert history, the camera pictures, the loop that watches a print (LightDetector), the
local model (LocalAi), the person's labels and what the monitor learns from them.

Moved out of klippeye_backend.py (1.198.23). The service (klippeye_backend.py) loads this file with its own `host`: what
belongs to the service (data folder, Moonraker's address, the camera calibration, access) is read from `host` when it is
used, so a test that changes one of them is seen here too. The routes of the monitor are in routes_monitor.py.
"""
import base64
import glob
import json
import os
import re
import shutil
import threading
import time
import traceback
import urllib.parse
from types import SimpleNamespace

import requests

import ai_services
import atomic
import monitor_core
from ai_verdict import AI_CONFIRM_DELAY_S, DECISION_QUESTIONS, bed_rect, build_ai_prompt, confirm_stop, crop_rect, largest_side, progress_pair, read_look, real_print_check, same_place, verdict_of
from monitor_config import LOCAL_DOUBT_DEFAULT, LOCAL_SURE_DEFAULT
from monitor_core import FrameJudge, OPENCV_HEIGHT, OPENCV_WIDTH
from texts import bt


# === THE PRINT MONITOR: the camera looked at while a print runs (OpenCV, optional) =====================================
from monitor_core import HAS_CV2, cv2, np  # noqa: E402
from recorder import Recorder  # noqa: E402  (the pictures of the prints, to measure the monitor)
import print_zone  # noqa: E402  (phase 4c: where the objects of the print are)
import purge_marks  # noqa: E402  (1.125: the marks of the purge, hidden from the local model)
if not HAS_CV2:
    print("[OPENCV] cv2/numpy not installed, detector off - install with: sudo apt install python3-opencv")

# --- alert history: what the monitor saw and what the AI said, with the pictures (to see how many were real) ---
ALERT_HISTORY_DIR = os.path.join(host.DATA_DIR, "alerts")
ALERT_HISTORY_KEEP = 40  # events with pictures
_history_lock = threading.Lock()


AI_RATE_RETRY_MAX_S = 30  # a 429 that asks to wait longer than this is not retried (the alarm says the AI was busy)
AI_QUOTA_PAUSE_S = 600  # 1.102: a 429 with no time given: the AI is left alone this long
PART_HIDDEN = 0.6        # 1.123: the toolhead and the gantry cover this much of the part in the picture: it is hidden
HIDDEN_WAIT_S = 90       # 1.123: a question to the AI put off because the part is hidden waits at most this long
CONFIRM_HIDDEN_WAIT_S = 30  # 1.123: the second look waits up to this long for the toolhead to leave the part
WATCH_CONFIRM_DELAY_S = 20  # 1.207.0: when the online AI watches, its second look comes this much after the first
ALARM_FINE_LOOKS = 5        # 1.207.0: ... and its alarm is over after so many fine looks in a row
LOCAL_CHANGE_MEMORY_S = 300  # 1.124: a change the motion detection saw is looked at closer by the local model for 5 minutes,
                             # also once the background has absorbed it (a part come off does not move any more)
LOCAL_SOON_S = 3             # 1.124: a new change: the local model looks at once, at most this often
LOCAL_WARMUP_S = 300         # 1.132: the first minutes of a print: the bed is almost empty, the local model alone asks less
LOCAL_BOOST_S = 60           # 1.124: after a doubtful look, the motion detection is more ready to raise an alarm for this long


def _retry_after_s(response):
    """How long an AI service that answered 429 asks to wait, in seconds (Retry-After, or "try again in 20s" in the text)."""
    try:
        header = response.headers.get("retry-after")
        if header:
            return max(0.0, float(header))
    except (TypeError, ValueError):
        pass
    match = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", response.text or "")
    if match:
        return int(match.group(1) or 0) * 60 + float(match.group(2))
    return None


_ai_error_detail = ai_services.error_detail  # the service's own words about an error (1.26.1)


def record_alert(event, image_path=None):
    """Adds an event to <data>/alerts/history.jsonl and copies its picture next to it. Must never make the monitor fail."""
    try:
        with _history_lock:
            os.makedirs(ALERT_HISTORY_DIR, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            event = dict(event, time=time.strftime("%Y-%m-%d %H:%M:%S"), id=stamp)
            if image_path and os.path.isfile(image_path):
                event["image"] = stamp + "-now.jpg"
                shutil.copyfile(image_path, os.path.join(ALERT_HISTORY_DIR, event["image"]))
            try:
                # the recording of the print this alarm belongs to, if it is being recorded; it keeps its own copy of the
                # picture (1.26.1: the history keeps only the last ALERT_HISTORY_KEEP, the recording all of them)
                recorder.attach_alert(event, image_path)
            except Exception as error:
                print(f"[RECORDER] alert not linked: {error}")
            log = os.path.join(ALERT_HISTORY_DIR, "history.jsonl")
            lines = []
            try:
                with open(log, encoding="utf-8") as fh:
                    lines = [l for l in fh.read().splitlines() if l.strip()]
            except OSError:
                pass
            lines.append(json.dumps(event, ensure_ascii=False))
            lines = lines[-ALERT_HISTORY_KEEP:]
            atomic.write_text(log, "\n".join(lines) + "\n")
            keep = set()
            for line in lines:
                try:
                    keep.add(json.loads(line).get("image"))
                except ValueError:
                    pass
            for name in os.listdir(ALERT_HISTORY_DIR):
                if name.endswith(".jpg") and name not in keep:
                    try:
                        os.remove(os.path.join(ALERT_HISTORY_DIR, name))
                    except OSError:
                        pass
            return event
    except Exception as error:
        print(f"[ALERTS] cannot write the alert history: {error}")
    return None


def read_alert_history(limit=20):
    try:
        with open(os.path.join(ALERT_HISTORY_DIR, "history.jsonl"), encoding="utf-8") as fh:
            rows = []
            for line in fh.read().splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
        return rows[-limit:][::-1]
    except OSError:
        return []


# The pictures on their way to the AI (the first look, the second), until record_alert() copies them into the history.
# In the data folder, which only the service user can read (they were in /tmp, open to every user, before the 1.116 review).
ALERT_PENDING_DIR = os.path.join(ALERT_HISTORY_DIR, "pending")


def prune_alert_images(keep=10, folder=None):
    """Keeps the last `keep` pictures on their way to the AI and removes the others (each is ~100 KB)."""
    try:
        files = sorted(glob.glob(os.path.join(folder or ALERT_PENDING_DIR, "klippeye_alert_*.jpg")), key=os.path.getmtime, reverse=True)
    except OSError:
        return
    for old in files[keep:]:
        try:
            os.remove(old)
        except OSError:
            pass


def alert_picture_path(suffix=""):
    os.makedirs(ALERT_PENDING_DIR, exist_ok=True)
    return os.path.join(ALERT_PENDING_DIR, "klippeye_alert_%d%s.jpg" % (int(time.time()), "_" + suffix if suffix else ""))


def ai_jpeg(frame):
    """`frame` at the size the AI gets it, as JPEG bytes. 1.207.0: with the camera's own proportions (it was squashed to 3:2)."""
    scale = min(1.0, host.AI_IMAGE_SIDE / max(frame.shape[:2]))
    resized = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    done, encoded = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), host.AI_IMAGE_QUALITY])
    if not done:
        raise ValueError("the picture could not be encoded")
    return encoded.tobytes()


def write_ai_picture(frame, path):
    with open(path, "wb") as handle:
        handle.write(ai_jpeg(frame))
    return path


PICTURE_MAX_BYTES = 6 * 1024 * 1024   # a camera's photo is 50 KB to a few MB


def fetch_picture(url, timeout=4):
    """1.148.0: one photo from a snapshot address, never a stream. `timeout` counts each read, not the whole answer, so an
    MJPEG stream (the address most camera pages show) never returned and filled the RAM. A stream is refused by its type,
    and any answer is read in pieces up to a size and a total time. -> (ok, status_code, headers, content) like requests;
    raises requests.RequestException."""
    deadline = time.time() + 2 * timeout
    headers = host.local_headers(url)
    with requests.get(url, timeout=timeout, stream=True, headers=headers, allow_redirects=not headers) as answer:   # the token never follows a redirect
        if answer.headers.get("Content-Type", "").lower().startswith("multipart/"):
            raise requests.RequestException("this is a video stream, not a photo address")
        # 1.201.22: ustreamer with its camera unplugged keeps answering 200 with a «NO SIGNAL» picture
        if answer.headers.get("X-UStreamer-Online", "").lower() == "false":
            raise requests.RequestException("the camera is not connected")
        pieces, size = [], 0
        for piece in answer.iter_content(65536):
            pieces.append(piece)
            size += len(piece)
            if size > PICTURE_MAX_BYTES or time.time() > deadline:
                raise requests.RequestException("the answer does not end: this is not a photo address")
        return SimpleNamespace(ok=answer.ok, status_code=answer.status_code, headers=answer.headers, content=b"".join(pieces))


def camera_frame(timeout=5):
    """A picture from the camera, decoded (None when the camera does not answer with one)."""
    answer = fetch_picture(host.snapshot_url(), timeout)
    if not answer.ok or len(answer.content) < 1000:
        return None
    return cv2.imdecode(np.frombuffer(answer.content, np.uint8), cv2.IMREAD_COLOR)


class LightDetector(FrameJudge):
    """The live monitor: a thread that, while a real print runs, takes a camera picture every few seconds, has it judged
    (FrameJudge, monitor_core.py) and on a trigger saves the picture and asks the AI."""

    def __init__(self):
        FrameJudge.__init__(self)
        self.enabled = True  # AUTO-ENABLED
        self.running = False
        self.thread = None
        self.generation = 0  # every start() opens a new one: an old loop still asleep understands by itself that it must end
        self.last_ai_call = 0
        self._ai_busy = threading.Lock()   # 1.149.0: one AI analysis at a time (call_ai_analysis)
        self.print_real_at = None  # 1.132: when this print really started (the monitor's first check of it)
        self.local_state = {}  # 1.106: the local model's last look (score, when, runs of sure / doubtful looks, counts)
        self.local_vec = None  # 1.125: how the model described the picture of its last look (the view that counted)
        self.purge = None      # 1.125: {"before", "before_pos", "marks", "done", "share"} of this print
        self.ai_down = set()  # 1.198.22: the services whose last question failed, not for a limit (the status does not say «limit used up»)
        self.ai_fails = {}    # 1.201.3: "service/model" -> its failures in a row: the second one rests it
        self.ai_quota = {}  # 1.102/1.104: "service/model" -> the time its limit is used up until (429): not asked before
        self.last_analysis = None  # last AI result, formatted; None again at the start and at the end of every print (1.25)
        self.in_print = False  # a print (printing or paused) was running at the last look
        self.meta = {}  # what the printer was doing at the last round (layer, position, progress): goes with the recorded picture
        self.next_cool_frame = 0.0
        self.print_seen = None   # 1.198.10: (file, total_duration) at the last look
        self.next_state_read = 0.0
        self.check_error = None  # 1.201.3: the last error of the state read, written in the log once
        self.ask_local = None    # 1.198.10: the local model's look of a question put off while the toolhead hides the part
        self.cpu_mark = None  # (wall time, process CPU time) at the start of the current measuring window
        self.check_ms = None
        self.zone = {}  # phase 4c: {"file", "source": "exclude_object" | "gcode" | None, "objects": [...], "why"}
        self.zone_reading = None  # the file whose G-code is being read for the zone
        self._zone_cache = (None, None)  # ((objects id, Z), masks)
        self.ask_waiting = None  # 1.123: when a question to the AI was put off because the toolhead hid the part
        self.next_look = 0.0     # 1.207.0: when the online AI looks next, while it watches
        self.alarm = None        # 1.207.0: its alarm still open (the last_analysis it made), or None

    def _measure(self, judge_seconds):
        """How heavy the monitor is: the time of one check (decoding + judging, averaged) and the CPU the whole backend used
        over the last minute, in % of one core. Both go to the status (/api/print/detector/status) and to the recording."""
        ms = judge_seconds * 1000.0
        self.check_ms = ms if self.check_ms is None else self.check_ms * 0.9 + ms * 0.1
        self.stats["check_ms"] = round(self.check_ms, 1)
        now, cpu = time.time(), sum(os.times()[:2])
        if self.cpu_mark is None:
            self.cpu_mark = (now, cpu)
        elif now - self.cpu_mark[0] >= 60:
            self.stats["cpu_percent"] = round(100.0 * (cpu - self.cpu_mark[1]) / (now - self.cpu_mark[0]), 1)
            self.cpu_mark = (now, cpu)
            recorder.note_cpu(self.check_ms, self.stats["cpu_percent"])

    def _follow_print(self, state):
        """A print starts or ends: the alarms of the print before are closed (1.25), so the dashboard's AI badge and the
        verdict on the page belong to this print only. They stay in the alert history and in the recordings."""
        printing = state in ("printing", "paused")
        if printing and not self.in_print:  # 1.124: the highest scores and the doubts belong to one print
            self.reset_peak()
            self.purge = None   # 1.125: each print has its purge
            self.stats["purge"] = None
            # 1.198.10: the runs of sure / doubtful looks and the motion count belong to one print too
            for key in ("peak", "doubt_until", "views", "best", "change_seen", "known", "known_looks", "sure_run", "doubt_run", "next"):
                self.local_state.pop(key, None)
            self.trigger_count = 0
            self.cooldown_until = 0   # 1.198.22: the rest after an alarm was the print before's: a queued print is watched at once
            self.print_real_at = None   # the warm-up, the objects and the background are the new print's own
            self.zone, self.zone_reading = {}, None
            self.ask_waiting = self.ask_local = None   # 1.201.3: a question put off is the print before's too
            self.alarm = self.stats["look"] = None
            self._reset_reference()
            self._local_stats()
        if printing != self.in_print:
            if self.last_analysis is not None:
                print("[OPENCV] print %s: the last AI alarm is closed" % ("started" if printing else "ended"))
            self.last_analysis = None
            self.in_print = printing

    def _follow_state(self, ps):
        """1.198.10: print_stats read once per pass, rest after an alarm included (a queued print starts inside it):
        follows the print and the recordings. A new file, or a total_duration that went back down while still printing,
        is a new print: the old one ends first."""
        state, name, duration = ps.get("state", ""), ps.get("filename", ""), ps.get("total_duration") or 0
        last, self.print_seen = self.print_seen, (name, duration)
        if state in ("printing", "paused") and self.in_print and last and (name != last[0] or duration < last[1]):
            self._follow_print("standby")
            recorder.observe("standby", name, time.time())
            reviews.observe("standby", name, time.time())
        self._follow_print(state)
        now = time.time()   # one moment: a print's recording and its review get the same id
        recorder.observe(state, name, now, host.backend_config.snapshot())
        reviews.observe(state, name, now)  # 1.103: «how did it go?» at the end

    def _record_during_cooldown(self):
        """After an alarm the monitor rests, but the recording goes on (a replay with a shorter pause needs those pictures)."""
        now = time.time()
        if now < self.next_cool_frame or recorder.session is None:
            return
        self.next_cool_frame = now + self.check_interval
        try:
            frame = camera_frame(timeout=4)
            if frame is not None:
                recorder.add_frame(frame, now, dict(self.meta, score=None, trig=False, cool=True))
                reviews.add_frame(frame, now, self.meta)
        except Exception as error:
            print(f"[RECORDER] picture during the pause not taken: {error}")

    def _uses_calibration(self):
        return (self.machine_masks or self.expected_zone) and host.camera_cal.usable()

    def _position_now(self, key):
        """Klipper's live position of the toolhead into self.meta[key] (just before / just after the picture)."""
        try:
            status = host.moonraker_status("motion_report=live_position", timeout=2)
            live = (status.get("motion_report") or {}).get("live_position") or []
            self.meta[key] = [round(float(v), 1) for v in live[:3]] if len(live) >= 3 else self.meta.get(key)
        except Exception:
            if key == "live2":
                self.meta[key] = None

    def _machine_mask(self):
        """The machine mask of this check (phase 4b): the toolhead and the gantry where they were just before the picture
        and just after it (self.meta["live"], ["live2"]), and on the way between, at the size the monitor looks at.
        None without a usable calibration."""
        self.meta["masked"] = False
        if not self.machine_masks or not host.camera_cal.usable():
            return None
        try:
            mask = host.camera_cal.monitor_mask([self.meta.get("live"), self.meta.get("live2")], OPENCV_WIDTH // 2, OPENCV_HEIGHT // 2)
        except Exception as error:
            print(f"[OPENCV] machine mask not made: {error}")
            return None
        self.meta["masked"] = mask is not None
        return mask

    def _update_zone(self, filename, exclude):
        """Where the objects of this print are (phase 4c, print_zone.py): Klipper's exclude_object when the slicer labels
        them, otherwise the G-code of the print, read once in the background."""
        objects = print_zone.objects_from_exclude((exclude or {}).get("objects"))
        if objects:
            if self.zone.get("source") != "exclude_object" or self.zone.get("objects") != objects:
                self.zone = {"file": filename, "source": "exclude_object", "objects": objects}
                recorder.note_zone(self.zone)
            return
        if not filename or self.zone.get("file") == filename or self.zone_reading == filename:
            return
        self.zone_reading = filename

        def read():
            try:
                with requests.get(f"{host.MOONRAKER_URL}/server/files/gcodes/" + urllib.parse.quote(filename), timeout=60, stream=True) as r:
                    r.raise_for_status()
                    found = print_zone.objects_from_gcode(r.iter_lines(decode_unicode=True))
                zone = {"file": filename, "source": "gcode" if found else None, "objects": found, "why": "" if found else "the G-code extrudes nothing"}
            except Exception as error:
                zone = {"file": filename, "source": None, "objects": [], "why": str(error)[:200]}
            if self.zone_reading == filename:
                self.zone = zone
                self.zone_reading = None
                recorder.note_zone(zone)
                print(f"[OPENCV] expected zone of {filename}: {len(zone['objects'])} object(s) from {zone['source'] or 'nothing'}")
        threading.Thread(target=read, name="print-zone", daemon=True).start()

    def _zone_masks(self):
        """(watched, expected) pictures of this check, or None (the outer band, as before)."""
        self.meta["zone"] = False
        objects = self.zone.get("objects")
        position = self.meta.get("live") or self.meta.get("pos")
        if not self.expected_zone or not objects or not position:
            self.stats["zone"] = None
            return None
        key = (id(objects), round(float(position[2]), 1))
        if self._zone_cache[0] != key:
            try:
                self._zone_cache = (key, host.camera_cal.zone_masks(objects, float(position[2]), OPENCV_WIDTH // 2, OPENCV_HEIGHT // 2))
            except Exception as error:
                print(f"[OPENCV] expected zone not made: {error}")
                self._zone_cache = (key, None)
        zone = self._zone_cache[1]
        self.meta["zone"] = zone is not None
        self.stats["zone"] = self.zone.get("source") if zone is not None else None
        return zone

    def start(self):
        if not HAS_CV2:
            print("[OPENCV] Cannot start: cv2 missing")
            return
        if self.running:
            return
        self.enabled = True
        self.running = True
        self.generation += 1
        self.thread = threading.Thread(target=self.loop, args=(self.generation,), daemon=True)
        self.thread.start()
        print("[OPENCV] Light detector started")

    def stop(self):
        self.enabled = False
        self.running = False
        self.generation += 1
        self.stats["status"] = "stopped"
        print("[OPENCV] Light detector stopped")

    def _nap(self, generation, seconds):
        """Sleeps `seconds` but wakes up at once when the detector was stopped or restarted: an old loop does not linger."""
        end = time.time() + seconds
        while time.time() < end and self.running and generation == self.generation:
            time.sleep(min(0.1, max(0.0, end - time.time())))

    def loop(self, generation=None):
        if generation is None:
            generation = self.generation
        while self.running and generation == self.generation:
            try:
                if not HAS_CV2:
                    self.stats["status"] = "cv2 not installed"
                    self._nap(generation, 5)
                    continue
                if not self.enabled:
                    self._nap(generation, 1)
                    continue
                # Cooldown check
                if time.time() < self.cooldown_until:
                    self.stats["status"] = f"cooldown {int(self.cooldown_until - time.time())}s"
                    if time.time() >= self.next_state_read:   # 1.198.10: a print that starts inside the rest is followed
                        self.next_state_read = time.time() + max(self.check_interval, 3)
                        try:
                            self._follow_state(host.moonraker_status("print_stats").get("print_stats") or {})
                        except Exception as error:  # a help only
                            print(f"[DETECTOR] print state during the rest: {error}")
                    self._record_during_cooldown()
                    self._nap(generation, 1)
                    continue
                # is a print running, and has it really started?
                try:
                    last_error, self.check_error = self.check_error, None
                    status = host.moonraker_status("print_stats&extruder&display_status&virtual_sdcard&toolhead&heater_bed&motion_report=live_position&exclude_object=objects")
                    ps = status.get("print_stats") or {}
                    state = ps.get("state", "")
                    self._follow_state(ps)
                    if host.camera_cal.maybe_check():  # has the camera moved since its calibration? (every 10 minutes)
                        _view_changed()   # 1.156.0: a correction changes where the bed is in the picture

                    if state != "printing":
                        self._reset_reference()  # a new print starts with a new background
                        if state != "paused":
                            self.zone, self.zone_reading = {}, None  # the next print has its own objects
                            self.print_real_at = None
                        self.stats["status"] = f"idle (state={state})"
                        self.stats["real_print_started"] = False
                        self.stats["real_print_reason"] = f"state={state}"
                        self._nap(generation, 5)
                        continue

                    v_sd = status.get("virtual_sdcard") or {}
                    metadata = host.print_metadata(ps.get("filename"), v_sd.get("file_size"))
                    real_started, reasons = real_print_check(status, self.min_progress, self.hotend_tol, self.warmup, metadata)
                    progress = progress_pair(status, metadata)[0]  # 0-1
                    self.stats["real_print_started"] = real_started
                    info = ps.get("info") or {}
                    position = (status.get("toolhead") or {}).get("position") or []
                    live = (status.get("motion_report") or {}).get("live_position") or []
                    self.meta = {"layer": info.get("current_layer"), "layers": info.get("total_layer"),
                                 "pos": [round(float(v), 1) for v in position[:3]] if len(position) >= 3 else None,
                                 "live": [round(float(v), 1) for v in live[:3]] if len(live) >= 3 else None,  # where the toolhead really is (phase 4: masks)
                                 "progress": round(float(progress) * 100, 1)}
                    self.stats["real_print_reason"] = "; ".join(reasons) if reasons else "ok - real print"
                    if self.expected_zone and host.camera_cal.usable():
                        self._update_zone(ps.get("filename", ""), status.get("exclude_object"))
                    self.stats["progress"] = progress
                    self.stats["file_progress"] = (v_sd.get("file_position") or 0) / v_sd["file_size"] if (v_sd.get("file_size") or 0) > 0 else 0
                    self.stats["total_duration"] = ps.get("total_duration") or 0

                    if not real_started:
                        self._purge_before(live or position)   # 1.125: the empty bed, to find the purge later
                        self.stats["status"] = f"heating/mesh - waiting for the real print ({'; '.join(reasons)[:80]})"
                        self._nap(generation, 3)
                        continue

                    if self.print_real_at is None:
                        self.print_real_at = self.next_look = time.time()

                except Exception as e:
                    self.check_error = re.sub(r"0x[0-9a-f]+", "", str(e))   # the object's address changes every time
                    if self.check_error != last_error:
                        print(f"[DETECTOR] real_print check err: {e}")
                    if isinstance(e, requests.RequestException):
                        self.stats["status"] = "Moonraker does not answer"   # 1.148.0
                    self._nap(generation, 3)
                    continue

                # 1.207.0: the online AI watches (the person's choice, while a service can answer): between two of its
                # looks the camera is read only for a recording
                watch = self.ai_watch and self._online_ai_usable()
                self.stats["watch"] = None if not self.ai_watch else "online" if watch else "reserve"
                self.stats["watch_back"] = self._online_back() if self.stats["watch"] == "reserve" else None
                busy = self._ai_busy.locked()
                due = watch and not busy and time.time() >= self.next_look
                if watch and not busy:
                    self.stats["status"] = "the online AI watches"
                if watch and not due and recorder.session is None:
                    self._nap(generation, self.check_interval)
                    continue

                # the camera's picture
                try:
                    calibrated = self._uses_calibration()
                    if calibrated:
                        self._position_now("live")  # where the toolhead is right before the picture...
                    r = fetch_picture(host.snapshot_url(), 4)
                    if calibrated:
                        self._position_now("live2")  # ...and right after it (it moves while the picture is taken)
                    if not r.ok or len(r.content) < 1000:
                        self.stats["status"] = "no picture from the camera"   # 1.148.0: the monitor says it is blind
                        self._nap(generation, 2)
                        continue
                    decode_started = time.time()
                    img_arr = np.frombuffer(r.content, np.uint8)
                    frame = cv2.imdecode(img_arr, cv2.IMREAD_COLOR)
                    decode_seconds = time.time() - decode_started
                    if frame is None:
                        self.stats["status"] = "no picture from the camera"
                        self._nap(generation, 2)
                        continue
                except Exception as e:
                    print(f"[OPENCV] snapshot fail: {e}")
                    self.stats["status"] = "no picture from the camera"
                    self._nap(generation, 3)
                    continue

                now = time.time()
                ignore = self._machine_mask()
                zone = self._zone_masks()
                self._purge_find(frame, zone)
                if watch:
                    self._watch(frame, now, due)
                    self._measure(time.time() - now + decode_seconds)
                    self._nap(generation, self.check_interval)
                    continue
                marks = (self.purge or {}).get("marks")
                ignore = monitor_core.prepare_check(ignore, marks)   # 1.125: the purge is no change for the motion detection either
                # 1.124: while the local model has a doubt, the motion detection raises an alarm sooner
                self.boost = bool(self.local_enabled and now < self.local_state.get("doubt_until", 0))
                self.stats["boost"] = self.boost
                score, triggered = self.judge(frame, now, ignore, zone)
                ask = self._local_look(frame, now, triggered)   # 1.106: the local model's opinion and whether to ask online
                ask = self._put_off_when_hidden(ask, now)        # 1.123: not while the toolhead hides the part
                recorder.add_frame(frame, now, dict(self.meta, score=None if score is None else round(score, 2), trig=triggered,
                                                    local=self.local_state.get("score") if self.local_state.get("at") == now else None))
                reviews.add_frame(frame, now, self.meta)  # a small picture a minute at most, for «how did it go?»
                self._measure(time.time() - now + decode_seconds)  # decoding, judging and (when on) recording
                if score is None and not ask:  # the comparison is not ready yet, or this check is to be ignored (light change)
                    self._nap(generation, self.check_interval)
                    continue

                if triggered:
                    recorder.note_trigger(now)
                if ask:
                    recorder.note_ask(now)   # 1.198.10: the alert is linked to this frame, motion or not
                    # the picture just judged goes to the AI, in the background (the loop does not wait)
                    try:
                        local = self._local_dict(now) or self.ask_local   # 1.198.10: a put-off question keeps its original look
                        self._send_to_ai(frame, local)
                    except Exception as e:
                        print(f"[OPENCV] save alert fail: {e}")

                if self.ask_waiting is None:
                    self.ask_local = None
                self._nap(generation, self.check_interval)  # a check every 3 s by default (dashboard: Monitor thresholds > How often it looks at the camera)

            except Exception as e:
                print(f"[OPENCV] loop error: {e}")
                self._nap(generation, 3)

    def _send_to_ai(self, frame, local=None, watch=False):
        prune_alert_images(keep=20)
        path = write_ai_picture(frame, alert_picture_path())
        threading.Thread(target=self.call_ai_analysis, args=(path, local, watch), daemon=True).start()

    def _watch(self, frame, now, due):
        """1.207.0: a check while the online AI watches. `due`: it is time for its look, which waits for the toolhead to
        leave the part, for half the time between two looks at most. The motion detection and the local model rest: their
        background starts anew when they take over."""
        self._reset_reference()
        recorder.add_frame(frame, now, dict(self.meta, score=None, trig=False))
        reviews.add_frame(frame, now, self.meta)
        if not due or (now < self.next_look + self.ai_every / 2 and self._hides_part()):
            return
        self.next_look = now + self.ai_every
        recorder.note_ask(now)
        self._send_to_ai(frame, watch=True)

    def _local_stats(self):
        state = self.local_state
        self.stats["local"] = {k: state.get(k) for k in ("score", "checks", "filtered", "asked", "peak", "views", "best", "known", "known_looks")}

    @staticmethod
    def _outlines(objects, z):
        """print_zone.outlines of `objects` at height z ("expected": where they are, "watched": the bed), in fractions of
        the picture; None when the camera is not calibrated and saved (the three helpers below need the same checks)."""
        known = host.camera_cal.bed_area()[0]
        if not known or not host.camera_cal.usable() or not host.camera_cal.saved:
            return None
        return print_zone.outlines(host.camera_cal.calibration(), objects, z, known[0], known[1])

    @staticmethod
    def _box_of(polygons):
        """The box (x, y, w, h in fractions, kept inside the picture) round the points of these polygons; None without points."""
        points = [p for polygon in polygons for p in (polygon or [])]
        if not points:
            return None
        xs, ys = [min(max(p[0], 0.0), 1.0) for p in points], [min(max(p[1], 0.0), 1.0) for p in points]
        return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    def _part_box(self):
        """Where the printed objects are in the picture (x, y, w, h in fractions), from the camera calibration; or None."""
        try:
            objects, z = self.zone.get("objects"), self._height_now()
            outlines = self._outlines(objects, z) if objects and z is not None else None
            return self._box_of(outlines["expected"]) if outlines else None
        except Exception as error:  # a help only
            print("[LOCAL] where the part is: %s" % error)
            return None

    def _bed_box(self, z=None):
        """1.130: where the watched bed is in the picture (x, y, w, h in fractions: the bed and the space above it up to the
        nozzle, from the camera calibration), or None. z: the height (mm) to look up to; default the nozzle's now."""
        try:
            z = self._height_now() if z is None else z
            outlines = self._outlines([], z if z is not None else 0.0)
            box = self._box_of(outlines["watched"]) if outlines else None
            return box if box and box[2] > 0.05 and box[3] > 0.05 else None
        except Exception as error:  # a help only
            print("[LOCAL] where the bed is: %s" % error)
            return None

    def local_views(self, frame, now=None):
        """The pictures the local model judges (1.124): the whole picture; with a calibrated camera, a closer look at the
        printed part; when the motion detection saw a change in the last minutes, a closer look at it.
        1.130: with a calibrated camera, the bed (and the space above it) instead of the whole picture: the frame, the
        cables and the toolhead around it look like tangles to the model, and the picture's highest view is the score.
        -> [(name, picture)]."""
        now = time.time() if now is None else now
        height, width = frame.shape[:2]
        bed = bed_rect(self._bed_box(), width, height)
        views = [("bed", frame[bed[1]:bed[3], bed[0]:bed[2]])] if bed else [("whole", frame)]
        for name, box in (("part", self._part_box()),
                          ("change", self.change_box if self.change_at is not None and now - self.change_at <= LOCAL_CHANGE_MEMORY_S else None)):
            rect = crop_rect(box, width, height)
            if rect and (rect[2] - rect[0]) < 0.95 * min(width, height) + 1:
                views.append((name, frame[rect[1]:rect[3], rect[0]:rect[2]]))
        return views

    def local_judge(self, frame, now=None, cover=True):
        """The local model on local_views(): -> (score 0..100: the highest view, {view: score}, the view that gave it)
        or None (no model, or it failed on every view)."""
        return self.local_look(frame, now, cover)[0]

    def local_look(self, frame, now=None, cover=True):
        """local_judge with the embedding of the view that counted: -> (result, vector). 1.144.0: returned, not kept in an
        attribute: a web request judging a picture must not change the vector the monitor's own look is about to use."""
        model = local_ai.model
        version = model.version if model is not None else None
        scores, vectors = {}, {}
        for name, picture in self.local_views(self._without_purge(frame) if cover else frame, now):
            result = local_ai.predict(picture)
            if result is None:
                continue
            scores[name] = round(personal.blend(result[0], result[1], version) * 100, 1)
            vectors[name] = result[1]
        if not scores:   # 1.148.0: no model, or it failed on every view (with a calibration the first view is not «whole»)
            return None, None
        best = max(scores, key=scores.get)
        return (scores[best], scores, best), vectors.get(best)

    def _without_purge(self, frame):
        """1.125: the picture with the marks of this print's purge covered by the empty bed (unchanged without marks)."""
        purge = self.purge or {}
        if purge.get("marks") is None or purge.get("before") is None:
            return frame
        try:
            return purge_marks.cover(cv2, np, frame, purge["before"], purge["marks"])
        except Exception as error:  # a help only
            print("[LOCAL] purge not covered: %s" % error)
            return frame

    def _purge_before(self, position):
        """1.125: the bed at the start of the print (heating: the purge not printed yet), once per print, with a usable
        calibration only (without it the part's first layer could not be told from a purge line)."""
        if self.purge is not None or not self.expected_zone or not host.camera_cal.usable():
            return
        self.purge = {"done": False}
        try:
            r = fetch_picture(host.snapshot_url(), 4)
            frame = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR) if r.ok else None
        except Exception:
            frame = None
        if frame is not None:
            self.purge.update(before=frame, before_pos=[round(float(v), 1) for v in position[:3]] if len(position or []) >= 3 else None)

    def _purge_find(self, frame, zone):
        """1.125: at the first check of the real print, the marks of the purge (purge_marks.py)."""
        purge = self.purge
        if not purge or purge.get("done") or purge.get("before") is None:
            return
        if zone is None:
            if not self.zone.get("objects"):
                return   # the objects are not known yet: the next check
            purge["done"] = True
            return
        purge["done"] = True
        try:
            machine = host.camera_cal.monitor_mask([p for p in (purge.get("before_pos"), self.meta.get("live"), self.meta.get("live2")) if p],
                                              OPENCV_WIDTH // 2, OPENCV_HEIGHT // 2)
            marks = purge_marks.find(cv2, np, purge["before"], frame, zone[0], zone[1], machine)
        except Exception as error:
            print("[OPENCV] purge marks not found: %s" % error)
            marks = None
        purge["marks"] = marks
        purge["share"] = round(purge_marks.share(np, marks, zone[0]) * 100, 2) if marks is not None else 0
        self.stats["purge"] = purge["share"] or None
        recorder.note_purge(marks)   # 1.148.0: the replay leaves them out too
        if marks is not None:
            print("[OPENCV] purge marks found: %.1f%% of the bed, hidden from the local model and the motion detection" % purge["share"])
        else:
            purge.pop("before", None)   # nothing to cover: the picture is not kept

    def _local_look(self, frame, now, triggered):
        """The local model (1.106). It looks at every alarm of the motion detection and by itself every local_every
        seconds; -> whether to ask the online AI now (the reason in self.local_state["why"]):
          an alarm of the motion detection: when the model is at least «in doubt» (or always, with local_filter off);
          by itself: two «sure» looks in a row, or three «in doubt» in a row.
        1.132: in the first LOCAL_WARMUP_S of the print, by itself only three «sure» looks in a row: the bed is still
        almost empty, with a first small layer under the toolhead, and the model took that for a failure (measured on
        labelled recordings: most of the times it asked by itself when the print was fine were in those minutes).
        Without a model (or switched off) only the motion detection decides, as before."""
        state = self.local_state
        # 1.124: a change the motion detection has just seen is judged at once, closer, without waiting for local_every
        # (a change that stays is seen again at every check: only a new one, or one in another place, is looked at at once)
        fresh = (self.change_at is not None and self.change_at >= now - 0.5 and now - state.get("at", 0) >= LOCAL_SOON_S
                 and not same_place(self.change_box, state.get("change_seen")))
        due = triggered or fresh or now >= state.get("next", 0)
        result, vector = self.local_look(frame, now) if (self.local_enabled and due) else (None, None)
        if result is None:
            state["why"] = "motion" if triggered and self.ai_online else None
            return bool(triggered) and self.ai_online
        score, views, best = result
        self.local_vec = vector   # the monitor's own look (the loop's thread only)
        if (fresh or triggered) and self.change_box is not None:
            state["change_seen"] = self.change_box
        state.update(score=score, views=views, best=best, at=now, next=now + self.local_every, checks=state.get("checks", 0) + 1,
                     peak=max(state.get("peak") or 0, score))
        sure, doubt = score >= self.local_sure, score >= self.local_doubt
        # 1.125: a scene already marked as a false alarm (by the person, or «fine» for the online AI) is no doubt
        known = false_memory.match(self.local_vec, score, memory_version(), now) if doubt else None
        state["known"] = {"source": known["source"], "score": known["score"]} if known else None
        if known:
            sure = doubt = False
            state["known_looks"] = state.get("known_looks", 0) + 1
        if doubt:
            state["doubt_until"] = now + LOCAL_BOOST_S
        state["sure_run"] = state.get("sure_run", 0) + 1 if sure else 0
        state["doubt_run"] = state.get("doubt_run", 0) + 1 if doubt else 0
        self._local_stats()
        if not self._online_ai_usable():
            # 1.119, 1.164.0 (owner, 1 Dec): no online AI can answer (switched off, no key, quota used up, no service
            # answers): the local model judges alone. 1.201.3: an alarm of the motion detection, which asks nobody, takes
            # back the rest it started and keeps the runs: a failure that moves raises one at every third check
            if triggered:
                self.cooldown_until = min(self.cooldown_until, now)
            if state["sure_run"] >= 3 and now >= self.cooldown_until:
                state["sure_run"] = state["doubt_run"] = 0
                self.cooldown_until = now + self.cooldown_sec
                self._local_verdict(score, frame)
                self._local_stats()
            state["why"] = None
            return False
        why = None
        early = self.print_real_at is not None and now - self.print_real_at < LOCAL_WARMUP_S
        state["early"] = early
        if triggered:
            if doubt or not self.local_filter:
                why = "motion+local"
            else:
                state["filtered"] = state.get("filtered", 0) + 1
                print("[LOCAL] alarm of the motion detection, the local model gives %.0f%%: the online AI is not asked" % score)
        else:
            why = monitor_core.ask_rule(state["sure_run"], state["doubt_run"], early)
        if why and why != "motion+local" and now < self.cooldown_until:
            why = None   # resting after an alarm: the local model waits too
        if why:
            state["asked"] = state.get("asked", 0) + 1
            state["sure_run"] = state["doubt_run"] = 0
            if why != "motion+local":
                self.cooldown_until = max(self.cooldown_until, now + self.cooldown_sec)
        state["why"] = why
        self._local_stats()
        return bool(why)

    def _online_ai_usable(self):
        if not self.ai_online:
            return False
        try:
            return bool(self._free_targets(ai_services.resolve_chain(host._read_ai_file(), "monitor")))
        except ai_services.AiError:
            return False

    def _online_back(self):
        """When the first online service can be asked again, "HH:MM"; "" when none has a key."""
        try:
            chain = ai_services.resolve_chain(host._read_ai_file(), "monitor")
        except ai_services.AiError:
            return ""
        return time.strftime("%H:%M", time.localtime(min(self.ai_quota.get(t["provider"] + "/" + t["model"], time.time()) for t in chain)))

    def minimum_confidence(self, target=None):
        """From which probability the online AI's answer is a problem: the person's number, or the one measured for that
        kind of service (1.207.0). No `target`: the monitor's first service."""
        if target is None and not self.ai_min_confidence:
            try:
                target = ai_services.resolve_chain(host._read_ai_file(), "monitor")[0]
            except ai_services.AiError:
                pass
        return self.ai_min_confidence or ai_services.alarm_from(target)

    def _local_verdict(self, score, frame):
        """The local model is sure and no online AI can answer or the online AI is switched off: a pause
        proposed by the local model alone, as the AI's verdicts are (the notifier and the automatic pause act on it)."""
        recorder.note_ask(time.time())   # 1.198.10: the alert of this verdict is linked to this frame
        language = host.shared_language()
        if self.ai_online:
            summary = bt("The local model is sure there is a failure ({score}%) and no online AI can answer: check the print.", language, score="%.0f" % score)
        else:
            summary = bt("The local model is sure there is a failure ({score}%): check the print.", language, score="%.0f" % score)
        try:
            path = write_ai_picture(frame, alert_picture_path("local"))
        except Exception:
            path = None
        verdict = {"action": "PAUSE", "summary": summary, "local_only": True,
                   "local_reason": "unavailable" if self.ai_online else "off",  # 1.141.0: the notifier acts on it only for these two reasons
                   "spaghetti": {"detected": True, "confidence": int(score)}}
        self.last_analysis = {"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "model": "local:" + ((local_ai.model and local_ai.model.version) or ""),
                              "progress": (self.meta or {}).get("progress"), "analysis": verdict, "raw": ""}
        recorded = record_alert({"outcome": "local model", "action": "PAUSE", "confidence": int(score), "summary": summary,
                                 "model": self.last_analysis["model"], "local_score": score, "trigger": "local_alone"}, path) if path else None
        if recorded:
            self.last_analysis["alert_id"] = recorded.get("id")
            self.last_analysis["image"] = recorded.get("image")
        self.stats["status"] = "local model: PAUSE proposed (%.0f%%)%s" % (score, ", no online AI" if self.ai_online else "")
        print("[LOCAL] sure (%.0f%%), no online AI: a pause proposed by the local model" % score)

    def _ai_picture(self, suffix):
        """A new camera picture, sized as the AI gets them, saved for the AI (1.102: the second look). -> path or None."""
        try:
            frame = camera_frame()
            return write_ai_picture(frame, alert_picture_path(suffix)) if frame is not None else None
        except Exception as error:
            print(f"[OPENCV] picture for the second look not taken: {error}")
            return None

    def _part_hidden(self):
        """How much of the printed part the toolhead and the gantry hide in the picture now (0..1), from the camera
        calibration, the objects of the print and where the toolhead is. None when it cannot be known (no calibration,
        no objects, no position, a part too small to measure)."""
        try:
            objects, z, position = self.zone.get("objects"), self._height_now(), (self.meta or {}).get("live")
            if not objects or z is None or not position or not host.camera_cal.usable() or not host.camera_cal.saved:
                return None
            width, height = OPENCV_WIDTH // 4, OPENCV_HEIGHT // 4
            head = host.camera_cal.monitor_mask([position], width, height)
            part = print_zone.part_mask(cv2, np, host.camera_cal.calibration(), objects, z, width, height)
            area = cv2.countNonZero(part)
            if head is None or area < 12:
                return None
            if head.shape != part.shape:
                head = cv2.resize(head, (width, height), interpolation=cv2.INTER_NEAREST)
            return cv2.countNonZero(cv2.bitwise_and(head, part)) / float(area)
        except Exception as error:  # a help only: never in the way of the monitor
            print("[OPENCV] is the part hidden by the toolhead: %s" % error)
            return None

    def _hides_part(self):
        hidden = self._part_hidden()
        return hidden is not None and hidden >= PART_HIDDEN

    def _local_dict(self, now):
        """What the local model said at this check (for the history and its memory), or None when it did not look now."""
        return ({"score": self.local_state.get("score"), "why": self.local_state.get("why"), "vector": self.local_vec,
                 "model": memory_version()} if self.local_state.get("at") == now else None)

    def _put_off_when_hidden(self, ask, now):
        """1.123: a question for the online AI while the toolhead hides the part is put off (the AI would see an empty
        bed, and the call is spent for nothing) and asked at the first round the part shows again. 1.201.3: after
        HIDDEN_WAIT_S it is asked anyway: a part that is always hidden was never asked about. A question waiting when no
        service can be asked any more is dropped: its rest would be 90 s in which nobody looks.
        -> whether to ask now."""
        if not ask and self.ask_waiting is None:
            return False   # no question: the services are not read
        if not self._online_ai_usable():
            self.ask_waiting = self.ask_local = None
            return ask
        waited = self.ask_waiting is not None and now - self.ask_waiting > HIDDEN_WAIT_S
        if ask:
            if not waited and self._hides_part():
                self.ask_waiting = self.ask_waiting or now
                self.ask_local = self.ask_local or self._local_dict(now)
                # 1.132.4: the rest starts when the question goes: during it the loop does not look, the question would be lost
                self.cooldown_until = min(self.cooldown_until, now)
                self.stats["ai_put_off"] = self.stats.get("ai_put_off", 0) + 1
                self.stats["status"] = "the toolhead hides the part: the AI is asked when it moves"
                return False
            self.ask_waiting = self.ask_local = None
            return True
        if self.ask_waiting is not None and (waited or not self._hides_part()):
            self.ask_waiting = None
            self.cooldown_until = max(self.cooldown_until, now + self.cooldown_sec)
            return True
        return False

    def _height_now(self):
        """The nozzle's height (mm) at the last round, or None."""
        for key in ("live", "pos"):
            value = (self.meta or {}).get(key)
            if isinstance(value, list) and len(value) >= 3 and isinstance(value[2], (int, float)):
                return float(value[2])
        return None

    def _ask_ai(self, target, *args, **kwargs):
        """One question to the AI (see _ask_ai_once). 1.149.0: whatever goes wrong inside (a 200 that is a web page, a
        retry after a 429 that fails) is an answer of {"ok": False}: the chain goes on and the analysis is never lost."""
        try:
            return self._ask_ai_once(target, *args, **kwargs)
        except Exception as error:
            print(f"[OPENCV] {target['name']}: the question failed: {error}")
            return {"ok": False, "status": 0, "error": "%s: %s" % (target["name"], str(error)[:200])}

    def _ask_ai_once(self, target, img_path, language):
        """One question to a service about a picture. -> {"ok": True, "parsed": the verdict (verdict_of) or None when the
        answer cannot be read, "answer": its text} or {"ok": False, "status", "error"}."""
        with open(img_path, "rb") as handle:
            picture = base64.b64encode(handle.read()).decode("ascii")
        z, side, hidden = self._height_now(), largest_side(self.zone.get("objects")), self._hides_part()

        def ask():
            if ai_services.decides(target):
                return ai_services.decide(target, picture, DECISION_QUESTIONS)
            return ai_services.chat(target, [{"role": "user", "content": [
                {"type": "text", "text": build_ai_prompt(language)},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + picture}}]}], temperature=0.1, max_tokens=900, json_mode=True)

        quota_key = target["provider"] + "/" + target["model"]
        try:
            r = ask()
        except requests.RequestException as error:   # 1.104: down, too slow: the next service of the chain is asked
            print(f"[OPENCV] {target['name']} does not answer: {error}")
            return {"ok": False, "status": 0, "down": isinstance(error, requests.ConnectionError), "error": "%s: %s" % (target["name"], str(error)[:200])}
        if r.status_code == 429:
            # 1.26.1: too many requests (the limits of the AI service's plan, per minute or per day). A short wait asked
            # by the service: wait it and ask once more; a long one (daily limit): give up, and (1.102) leave the AI
            # alone until then, instead of asking at every alarm (one print used to fill the alarm list with these)
            wait = _retry_after_s(r)
            if wait is not None and wait <= AI_RATE_RETRY_MAX_S:
                print(f"[OPENCV] the AI service asks to wait {wait:.0f}s (429): asking again")
                time.sleep(wait + 1)
                r = ask()
            else:
                self.ai_quota[quota_key] = time.time() + (wait if wait is not None else AI_QUOTA_PAUSE_S)
                print("[OPENCV] %s: the limit is used up, not asked again until %s" % (quota_key, time.strftime("%H:%M", time.localtime(self.ai_quota[quota_key]))))
        if not r.ok:
            print(f"[OPENCV] IA error {r.status_code}: {r.text[:500]}")
            return {"ok": False, "status": r.status_code, "error": ai_services.error_detail(r)}
        decision = ai_services.decides(target)
        answer = r.text if decision else ai_services.answer_text(r)
        look = ai_services.decision_look(r) if decision else read_look(answer)
        print(f"[OPENCV] {target['name']}: {answer[:300]}")
        return {"ok": True, "answer": answer, "parsed": verdict_of(look, self.minimum_confidence(target), language, z, side, hidden) if look else None}

    def _local_on_file(self, path):
        """The local model's score (0..100) of a saved picture, or None (no model, switched off, not readable)."""
        if not self.local_enabled or local_ai.model is None or not path:
            return None
        try:
            frame = cv2.imread(path)
            result = self.local_judge(frame) if frame is not None else None
            return result[0] if result else None
        except Exception as error:  # a help only
            print("[LOCAL] the picture of the second look not judged: %s" % error)
            return None

    def _free_targets(self, chain, now=None):
        """The services of the chain whose limit is not used up (1.104)."""
        now = time.time() if now is None else now
        return [t for t in chain if self.ai_quota.get(t["provider"] + "/" + t["model"], 0) <= now]

    def _count_failure(self, key, result):
        """A service that cannot answer is left alone as after a 429, so the local model can judge alone. 1.198.9: at
        once with no connection (a read timeout is not) or a key refused; 1.201.3: at once with a model that is gone (404),
        and at the second failure in a row of any other kind (400, 5xx, timeout, an answer that cannot be read).
        A 429 whose own waiting time is running is not a failure: the service said when to ask again."""
        failed = not result["ok"] or result["parsed"] is None
        (self.ai_down.add if failed and result.get("status") != 429 else self.ai_down.discard)(key)
        if not failed:
            self.ai_fails.pop(key, None)
            return
        if result.get("status") == 429 and self.ai_quota.get(key, 0) > time.time():
            return
        at_once = not result["ok"] and (result.get("down") or result["status"] in (401, 403, 404))
        self.ai_fails[key] = self.ai_fails.get(key, 0) + (0 if at_once else 1)
        if at_once or self.ai_fails[key] >= 2:
            self.ai_quota[key] = max(self.ai_quota.get(key, 0), time.time() + AI_QUOTA_PAUSE_S)   # a longer 429 stays

    def _ask_chain(self, chain, *args):
        """Asks the services of `chain` in order until one answers (1.104: its limit used up, down, a key refused: the next
        one). -> (result, target that answered or the last asked, [errors of those that did not])."""
        errors = []
        result, target = {"ok": False, "status": 0, "error": "no AI service"}, None
        unreadable = None
        for target in chain:
            if self.ai_quota.get(target["provider"] + "/" + target["model"], 0) > time.time():
                continue
            result = self._ask_ai(target, *args)
            self._count_failure(target["provider"] + "/" + target["model"], result)
            if result["ok"] and result["parsed"] is not None:
                return result, target, errors
            if result["ok"]:   # 1.149.0: an answer that cannot be read is no answer: the next service is asked
                unreadable = unreadable or (result, target)
                result = dict(result, status=200, error="answer not readable")
            errors.append({"service": target["name"], "model": target["model"], "status": result["status"], "error": result["error"]})
            print(f"[OPENCV] {target['name']} / {target['model']} could not answer ({result['status']}): the next service")
        if unreadable:   # none gave a verdict, and one of them did answer: the history says its answer was not readable
            return unreadable[0], unreadable[1], errors
        return result, target, errors

    def call_ai_analysis(self, img_path, local=None, watch=False):
        """Asks the online AI about a picture, with nobody involved: a doubt of the Raspberry (_analyse_with_ai) or, when the
        online AI watches, a timed look (_look_with_ai). One at a time (1.149.0): an alarm that comes while one is running
        (a second look takes up to a minute, `ai_cooldown` can be 30 s) is covered by it, instead of a second paid question
        and a verdict that goes back."""
        if not self.ai_online:  # switched off while the question was on its way: nothing leaves the Raspberry
            return
        if not self._ai_busy.acquire(blocking=False):
            print("[OPENCV] an AI analysis is already running: this alarm waits for its verdict")
            return
        try:
            if watch:
                self._look_with_ai(img_path)
            else:
                self._analyse_with_ai(img_path, local)
        except Exception as e:
            print(f"[OPENCV] AI call fail: {e}")
            traceback.print_exc()
        finally:
            self._ai_busy.release()

    def _look_again(self, first, target, chain, ai_cfg, language, delay, with_local=True):
        """1.102: a stop the AI proposes is looked at again `delay` seconds later on a new picture, and holds only if that
        look proposes a stop too. 1.104: by another service of the chain when there is one (a second opinion).
        -> (the verdict that counts, what the second look said or None); (None, the print's state) when it no longer runs."""
        self.stats["status"] = "AI: a problem is being checked again"
        print(f"[OPENCV] the AI proposes {first['action']}: looking again in {delay}s")
        time.sleep(delay)
        waited = 0
        while waited < CONFIRM_HIDDEN_WAIT_S and self._hides_part():  # 1.123: not on a picture where the part is hidden
            time.sleep(3)
            waited += 3
        second = said = None
        try:
            still = (host.moonraker_status("print_stats").get("print_stats") or {}).get("state")
        except Exception:
            still = None
        if still in ("complete", "cancelled", "error", "paused"):
            # 1.124: the print ended: there is nothing left to stop. 1.198.9: the person paused it meanwhile: nothing left to
            # pause, and a CANCEL must not follow
            print(f"[OPENCV] second look not made: the print is {still}")
            return None, still
        again = self._ai_picture("confirm") if still == "printing" else None
        if again:
            fresh_local = self._local_on_file(again) if with_local else None   # 1.124: the local model's opinion of the new picture
            # 1.104: a second opinion, from another service of the chain when there is one (and it is wanted);
            # the first one if that cannot answer. 1.124: an answer that cannot be read is no answer: the next one
            others = [t for t in self._free_targets(chain) if t is not target]
            order = (others + [target]) if (ai_cfg.get("second_opinion") is not False and others) else ([target] + others)
            for candidate in order:
                look, second_target, _ = self._ask_chain([candidate], again, language)
                second = look["parsed"] if look["ok"] else None
                if second is not None:
                    break
            self.last_ai_call = time.time()
            if second is not None:
                said = {"action": second["action"], "summary": second["summary"], "failing": second["failing"],
                        "model": second_target["model"], "service": second_target["name"], "minimum": self.minimum_confidence(second_target),
                        "local_score": fresh_local}
                # 1.124: another service that sees nothing does not let a failure go when the local model is sure
                # of it on the same new picture: the two looks that agree win
                if (second_target is not target and second["action"] == "CONTINUE"
                        and fresh_local is not None and self.local_enabled and fresh_local >= self.local_sure):
                    second = dict(second, action=first["action"])
                    said["local_decided"] = True
                    print(f"[OPENCV] the second opinion sees nothing, the local model is sure ({fresh_local:.0f}%): the stop holds")
        final = confirm_stop(first, second, language, delay)
        print(f"[OPENCV] second look: {'confirmed' if final['confirmed'] else 'not confirmed' if final['confirmed'] is False else 'not made'}")
        return final, said

    def _publish(self, verdict, answer, target, img_path, look=None, **event):
        """Writes the verdict in the alert history and hands it to the dashboard and the notifier. -> self.last_analysis"""
        filename, progress = (self.print_seen or ("",))[0], (self.meta or {}).get("progress")
        downgraded = bool(verdict.get("original_action")) and verdict["action"] == "CONTINUE"
        recorded = record_alert(dict({
            "outcome": "analysed" + (" (downgraded)" if downgraded else ""), "progress": progress, "filename": filename,
            "model": target["model"], "service": target["name"], "action": verdict["action"], "original_action": verdict.get("original_action"),
            "confidence": verdict["failing"], "summary": verdict["summary"]}, **event), img_path) or {}
        self.last_analysis = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "model": target["model"], "progress": progress, "filename": filename,
            "analysis": verdict, "min_confidence": self.minimum_confidence(target),  # 1.198.9: the notifier counts a defect only at or above it
            "raw": answer, "look": look,   # 1.207.0: 1 tells and never acts, 2 may act; None: asked in doubt, already looked at twice
            "alert_id": recorded.get("id"), "image": recorded.get("image")}   # the dashboard asks the person about this alarm with its picture
        self.stats["status"] = f"AI: {verdict['action']} - {verdict['summary'][:40]}"
        return self.last_analysis

    def _look_with_ai(self, img_path):
        """1.207.0: a look of the online AI that watches the print. A problem is told at once; a second look on a new picture
        allows the automatic pause or cancel. The alarm stays open, and is not told again, until ALARM_FINE_LOOKS looks in
        a row are fine; the person's «false alarm» or «ignore» settles it."""
        this_print, ai_cfg, language = self.print_real_at, host._read_ai_file(), host.shared_language()
        chain = ai_services.resolve_chain(ai_cfg, "monitor")
        first, target, _ = self._ask_chain(self._free_targets(chain), img_path, language)
        if target is None or self.print_real_at != this_print:
            return   # no service was left, or the print it was about has ended
        verdict = first["parsed"] if first["ok"] else None
        look = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "count": (self.stats.get("look") or {}).get("count", 0) + 1,
                "service": target["name"], "model": target["model"], "minimum": self.minimum_confidence(target)}
        if verdict is None:
            self.stats["look"] = dict(look, error=first.get("error") or "answer not readable")
            return
        self.stats["look"] = dict(look, failing=verdict["failing"], action=verdict["action"], summary=verdict["summary"])
        alarm = self.alarm
        if verdict["action"] == "CONTINUE":
            if alarm:
                alarm["fine"] = alarm.get("fine", 0) + 1
                if alarm["fine"] >= ALARM_FINE_LOOKS:
                    self.alarm = self.last_analysis = None
            return
        if alarm is None:
            alarm = self.alarm = self._publish(verdict, first["answer"], target, img_path, look=1, trigger="watch")
        alarm["fine"] = 0
        settled = ("false", "ignore")
        if alarm["analysis"].get("confirmed") or alarm.get("answer") in settled:
            return
        final, said = self._look_again(verdict, target, chain, ai_cfg, language, WATCH_CONFIRM_DELAY_S, with_local=False)
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        if said and final:
            self.stats["look"] = dict(look, at=now, **{k: said[k] for k in ("service", "model", "minimum", "failing", "action", "summary")})
        if final is None or final["confirmed"] is None or self.print_real_at != this_print or alarm.get("answer") in settled:
            return   # nothing changes: the next look tries again
        alarm.update(analysis=final, look=2, timestamp=now)
        self.last_analysis = alarm
        update_alert(alarm.get("alert_id"), confirmed=final["confirmed"], second_look=said)

    def _analyse_with_ai(self, img_path, local=None):
        """A doubt of the Raspberry (the motion detection, the local model) for the online AI. 1.104: the services of the
        chain (the monitor's, then its backups) are asked in order until one answers. 1.102: a stop it proposes is looked
        at again (_look_again), and the dashboard and the notifications hear nothing until that is done."""
        score, now = self.stats.get("last_score", 0), time.time()
        try:
            ai_cfg = host._read_ai_file()
            chain = ai_services.resolve_chain(ai_cfg, "monitor")
        except ai_services.AiError:
            print("[OPENCV] No API key for the AI call")
            record_alert({"outcome": "skipped: no AI key", "score": score}, img_path)
            return
        free = self._free_targets(chain, now)
        if not free:
            # every service's limit is used up (429): no question until the first is back, no alarm for each check
            back = self._online_back()
            unreachable = all(t["provider"] + "/" + t["model"] in self.ai_down for t in chain)
            self.stats["status"] = f"AI: the service cannot answer, trying again at {back}" if unreachable else f"AI: the service's limit is used up, back at {back}"
            print(f"[OPENCV] AI not asked: the limit of every service is used up until {back}")
            return
        if now - self.last_ai_call < self.ai_cooldown:
            # the AI is resting (pause between two analyses): this alarm is not lost, the monitor rests until the AI can
            # look again and then checks afresh (before 1.19 the alarm was written as "skipped" and the monitor rested
            # its own pause on top: a real failure could wait three or four minutes for its analysis)
            free_at = min(self.last_ai_call, now) + self.ai_cooldown   # a clock that went back cannot freeze the monitor
            self.cooldown_until = max(self.cooldown_until, free_at)
            print(f"[OPENCV] AI resting, the monitor waits {int(free_at - now)}s and looks again")
            return
        self.last_ai_call = now
        print(f"[OPENCV] calling the AI for {img_path}")
        language = host.shared_language()
        first, target, errors = self._ask_chain(free, img_path, language)
        verdict = first["parsed"] if first["ok"] else None
        if verdict is None and not self._online_ai_usable():
            # 1.201.3: nobody answered this question: its rest ends, so the local model can judge alone now
            self.cooldown_until = min(self.cooldown_until, time.time())
        asked = {"score": score, "model": target["model"] if target else ""}
        if not first["ok"]:
            record_alert(dict(asked, outcome=f"AI error {first['status']}", error=first["error"], tried=errors if len(errors) > 1 else None), img_path)
            return
        if verdict is None:
            # An answer that is not the JSON asked for says nothing about the print: it is written in the history
            # and no verdict comes of it. (Before the 1.116 review it counted as a PAUSE: the notifications said
            # «defects found», and the automatic pause could stop a good print for a badly written answer.)
            self.stats["status"] = "AI: the answer could not be read"
            record_alert(dict(asked, outcome="AI answer not readable", summary=first["answer"][:200]), img_path)
            return
        said = None
        if verdict["action"] != "CONTINUE":
            final, said = self._look_again(verdict, target, chain, ai_cfg, language, AI_CONFIRM_DELAY_S)
            if final is None:
                record_alert(dict(asked, outcome="print %s before the second look" % ("paused" if said == "paused" else "ended"),
                                  action=verdict["action"], summary=verdict["summary"]), img_path)
                return
            verdict = final
        published = self._publish(verdict, first["answer"], target, img_path, score=score, backup=target is not chain[0] or None,
                                  filter=self.persistent_filter, confirmed=verdict.get("confirmed"), second_look=said,
                                  local_score=(local or {}).get("score"), trigger=(local or {}).get("why") or "motion")
        # 1.125: the online AI sees no problem where the local model had a doubt: the local model learns it, for a while
        # 1.132.4: not a stop the second look did not confirm: the first look saw a problem there
        # 1.207.0: nor a picture the AI finds more likely failing than not, under the minimum confidence
        if (verdict["action"] == "CONTINUE" and not verdict.get("original_action") and verdict["failing"] < 50 and local
                and local.get("vector") is not None and (local.get("score") or 0) >= self.local_doubt):
            false_memory.add(local["vector"], local["score"], "online", published["alert_id"] or round(time.time()), local.get("model"))


RECORDINGS_DIR = os.path.join(host.DATA_DIR, "recordings")
recorder = Recorder(RECORDINGS_DIR, cv2 if HAS_CV2 else None, host.RELEASE)
detector = LightDetector()
detector.apply_config(host.backend_config.snapshot())  # the saved thresholds (or the defaults) apply from the first check
recorder.configure(host.backend_config.snapshot()["record"], host.backend_config.snapshot()["record_max_mb"])
from print_review import PrintReviews  # noqa: E402  (1.103: how each print went)
from personal_layer import PersonalLayer, forget_kept, keep_examples  # noqa: E402  (1.107: the local model's layer of each printer)
import local_model  # noqa: E402  (1.106: the local model)

LOCAL_MODEL_OWN_DIR = os.path.join(host.DATA_DIR, "model")             # a model trained by the person (ml/), if any
LOCAL_MODEL_BASE_DIR = os.path.join(host.REPO_DIR, "models", "base")   # the model that comes with KlippEye


class LocalAi:
    """The local model in use (1.106): the person's own (data folder → model/) or the one that comes with KlippEye
    (models/base/); none: the monitor works without. Loaded once, again with reload()."""

    def __init__(self):
        self.lock = threading.Lock()
        self.model, self.source, self.error = None, None, ""
        self.reload()

    def reload(self):
        with self.lock:
            self.model, self.source, self.error = None, None, ""
            if not HAS_CV2:
                self.error = "OpenCV missing"
                return
            for source, folder in (("own", LOCAL_MODEL_OWN_DIR), ("base", LOCAL_MODEL_BASE_DIR)):
                try:
                    model = local_model.load(folder, cv2, np)
                except local_model.ModelError as error:
                    self.error = "%s: %s" % (folder, error)
                    print("[LOCAL] model not usable: %s" % self.error)
                    continue
                if model is not None:
                    self.model, self.source = model, source
                    print("[LOCAL] model %s (%s) from %s" % (model.version, source, folder))
                    return

    def predict(self, frame):
        """-> (score 0..1, embedding) or None (no model, or it failed: said once in the log)."""
        with self.lock:
            model = self.model
        if model is None:
            return None
        try:
            return model.predict(frame)
        except Exception as error:  # noqa: BLE001 - the monitor goes on without it
            if not self.error:
                print("[LOCAL] the model failed: %s" % error)
            self.error = str(error)[:200]
            return None

    def info(self):
        model = self.model
        if model is None:
            return {"available": False, "error": self.error}
        return {"available": True, "source": self.source, "version": model.version, "threshold": model.threshold, "size": model.size,
                "trained_on": model.info.get("trained_on"), "measured": model.info.get("measured"), "error": self.error}


local_ai = LocalAi()


def model_levels():
    """1.130: the «in doubt» and «sure» levels the local model in use was measured with (model.json "levels", in %), or
    None: a model whose scores are calibrated says where its doubt and its certainty start."""
    model = local_ai.model
    levels = (model.info.get("levels") if model is not None else None) or None
    try:
        doubt, sure = int(levels["doubt"]), int(levels["sure"])
    except (TypeError, KeyError, ValueError):
        return None
    return (doubt, sure) if 5 <= doubt < sure <= 99 else None


def effective_config(values):
    """The settings the monitor uses: the saved ones, except «in doubt from» and «sure from» while they are still the
    defaults (35 %, 80 %): then the local model's own levels, when it has them (1.130)."""
    levels = model_levels()
    if levels and values.get("local_doubt") == LOCAL_DOUBT_DEFAULT and values.get("local_sure") == LOCAL_SURE_DEFAULT:
        values = dict(values, local_doubt=levels[0], local_sure=levels[1])
    return values


detector.apply_config(effective_config(host.backend_config.snapshot()))   # 1.130: with the local model's levels, now it is loaded
personal = PersonalLayer(host.DATA_DIR, np, cv2 if HAS_CV2 else None)   # 1.107: what this printer learned (optional)
from false_alarms import FalseAlarms  # noqa: E402  (1.125: the false alarms the local model learns live)
false_memory = FalseAlarms(host.DATA_DIR, np, cv2 if HAS_CV2 else None)
personal.configure(host.backend_config.snapshot()["personal_learning"])


_keep_lock = threading.Lock()


def keep_examples_now():
    """1.125: the examples of the answers and the labelled recordings copied apart (personal_layer.keep_examples), so
    deleting recordings or old answers takes nothing from the personal layer. Also when the layer is off: what the
    person taught is there the day it is switched on."""
    with _keep_lock:
        try:
            return keep_examples(host.DATA_DIR, cv2 if HAS_CV2 else None)
        except Exception as error:  # a help only
            print("[PERSONAL] examples not kept apart: %s" % error)
            return 0


def forget_examples(prefix):
    """1.201.10: drops the kept copies of a print whose judgement changes (keep_examples makes them again from the new
    one). -> how many."""
    with _keep_lock:
        try:
            return forget_kept(host.DATA_DIR, prefix)
        except OSError as error:  # a help only
            print("[PERSONAL] copies not forgotten: %s" % error)
            return 0


def keep_examples_later():
    threading.Thread(target=keep_examples_now, name="keep-examples", daemon=True).start()


def personal_view():
    """1.130: the part of the picture the monitor's main view is (the bed, rounded), for the personal layer's examples."""
    box = detector._bed_box(z=0.0) if HAS_CV2 else None   # the bed alone: the nozzle's height of the last print would change it
    return tuple(round(float(v), 3) for v in box) if box else None


def memory_version():
    """The false alarms' embeddings are valid for this base model and this view of the pictures (1.132.2: after a
    calibration the monitor looks at another part of the picture, and they are described again), or None."""
    model = local_ai.model
    if model is None:
        return None
    view = personal_view()
    return model.version if not view else "%s|%s" % (model.version, ",".join("%.3f" % v for v in view))


def personal_stale():
    """1.130: the personal layer was taught to another base model, or on another view of the pictures."""
    layer, model = personal.layer, local_ai.model
    if not layer or model is None:
        return False
    view = personal_view()
    return layer.get("version") != model.version or tuple(layer.get("view") or ()) != tuple(view or ())


_train_lock = threading.Lock()
_training = {"busy": False, "again": None}


def train_personal_later(why=""):
    """Trains the personal layer again in the background (after an answer, an import, a new base model): only when it
    is on and there is a model; one training at a time. 1.201.10: asked while one runs (a label taken back), it trains
    once more when that one ends. -> whether it starts now."""
    if not (personal.enabled and local_ai.model is not None):
        return False
    with _train_lock:
        if _training["busy"]:
            _training["again"] = why
            return False
        _training["busy"] = True

    def run(why):
        while why is not None:
            try:
                personal.view = personal_view()   # 1.130: the examples looked at as the monitor looks: the bed
                info = personal.train(local_ai.model)
                print("[PERSONAL] trained%s: %s" % (" (" + why + ")" if why else "", {k: info.get(k) for k in ("trained", "examples", "failed", "fine", "error")}))
            except Exception as error:  # a help only
                print("[PERSONAL] not trained: %s" % error)
            with _train_lock:
                why, _training["again"] = _training["again"], None
                _training["busy"] = why is not None
    threading.Thread(target=run, args=(why,), daemon=True).start()
    return True


REVIEWS_DIR = os.path.join(host.DATA_DIR, "reviews")
reviews = PrintReviews(REVIEWS_DIR, cv2 if HAS_CV2 else None)
reviews.configure(host.backend_config.snapshot()["print_review"])


def set_backend_config(changes):
    """Changes thresholds: checks them, saves them in monitor.json and puts them in use. -> (errors, changed keys)."""
    errors, changed = host.backend_config.update(changes)
    if errors:
        return errors, changed
    values = host.backend_config.snapshot()
    detector.apply_config(effective_config(values))
    recorder.configure(values["record"], values["record_max_mb"])
    reviews.configure(values["print_review"])
    personal.configure(values["personal_learning"])
    if "personal_learning" in changed and values["personal_learning"]:
        train_personal_later("switched on")
    if "enabled" in changed:
        if values["enabled"]:
            detector.start()
        else:
            detector.stop()
    return errors, changed


ALERT_LABELS = ("false", "right")
ALERT_ANSWERS = ("right", "false", "ignore")


def update_alert(alert_id, **changes):
    """Changes an entry of the alert history (None takes a value away). -> the entry, or None when it is not there (any more)."""
    with _history_lock:
        log = os.path.join(ALERT_HISTORY_DIR, "history.jsonl")
        try:
            with open(log, encoding="utf-8") as fh:
                lines = [l for l in fh.read().splitlines() if l.strip()]
        except OSError:
            return None
        found = None
        for index, line in enumerate(lines):
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("id") == alert_id:
                found = {k: v for k, v in dict(entry, **changes).items() if v is not None or k not in changes}
                lines[index] = json.dumps(found, ensure_ascii=False)
        if found is not None:
            atomic.write_text(log, "\n".join(lines) + "\n")
        return found


def label_alert(alert_id, label, session=None):
    """The person's verdict on an alarm: "false" (false alarm), "right" (there was a problem) or None (not said).
    Written in the alert history and in the recording of that print. -> the entry, or None when there is no such alarm.
    1.26.2: an alarm that already left the history (it keeps the last ALERT_HISTORY_KEEP) is labelled in its recording
    (`session`, or the recording that has it)."""
    found = update_alert(alert_id, label=label)
    if found is None:
        for sid in ([session] if session else []) + [i for i in reversed(recorder.ids()) if i != session]:
            entry = recorder.label_alert(sid, alert_id, label)
            if entry is not None:
                return entry
        return None
    if found.get("session"):
        recorder.label_alert(found["session"], alert_id, label)
    _learn_from_label(found, label)
    return found


def _learn_from_label(entry, label):
    """1.125: the person's «false alarm» teaches the local model that scene (false_alarms.py) until forgotten; «right»
    forgets it and the same scene; no label any more forgets that alarm."""
    try:
        alert_id = entry.get("id")
        if label != "false":
            vector = _alarm_vector(entry) if label == "right" else None
            false_memory.forget(key=alert_id, near=vector, model=memory_version())
            return
        vector = _alarm_vector(entry)
        if vector is not None:
            score = entry.get("local_score")
            if not isinstance(score, (int, float)) and entry.get("outcome") == "local model":
                score = entry.get("confidence")   # an alarm of the local model alone: its score
            if not isinstance(score, (int, float)):
                score = detector.local_state.get("score") or detector.local_sure
            false_memory.add(vector, max(float(score), float(detector.local_doubt)), "person", alert_id, memory_version(),
                             picture=cv2.imread(os.path.join(ALERT_HISTORY_DIR, os.path.basename(entry["image"]))))
    except Exception as error:  # a help only
        print("[LOCAL] false alarm not learned: %s" % error)


def refresh_false_alarms():
    """1.125: with a new base model, the person's false alarms are described again from their small pictures."""
    model = local_ai.model
    if model is None or not HAS_CV2:
        return
    try:
        false_memory.refresh(memory_version(), lambda picture: detector.local_look(picture, cover=False)[1])
    except Exception as error:  # a help only
        print("[LOCAL] false alarms not described again: %s" % error)


def _alarm_vector(entry):
    """How the local model describes the alarm's picture (the view that counts), or None."""
    if local_ai.model is None or not HAS_CV2 or not entry.get("image"):
        return None
    frame = cv2.imread(os.path.join(ALERT_HISTORY_DIR, os.path.basename(entry["image"])))
    # the purge of the print running now is not the purge of that alarm's print: not covered
    return detector.local_look(frame, cover=False)[1] if frame is not None else None


def _view_changed():
    """1.132.2: a calibration saved or forgotten: the monitor looks at another part of the picture, so the false alarms
    and the personal layer are described again on that view. -> nothing (for _camera_call)."""
    threading.Thread(target=refresh_false_alarms, name="false-alarms", daemon=True).start()
    if personal_stale():
        train_personal_later("new calibration")
