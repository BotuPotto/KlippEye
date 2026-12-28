"""
KlippEye - the monitor's routes: its settings, status and alert history, the local model, how each print went, the
recordings and the measuring. Moved out of klippeye_backend.py (1.198.23) as they were; the service registers `bp`.
The access guard (a before_request of the service's app) runs for these routes as for the others.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

from flask import Blueprint, jsonify, request, Response

from monitor_config import config_defaults, CONFIG_GROUPS, CONFIG_SPEC
from monitor_core import HAS_CV2
from print_review import PROBLEMS as REVIEW_PROBLEMS
from recorder import ID_RE as RECORDING_ID_RE
from texts import bt

bp = Blueprint("monitor", __name__)


def backend_config_reply(ok=True, status=200, **extra):
    body = {
        "ok": ok,
        "api": host.API_LEVEL,
        "values": host.backend_config.snapshot(),
        "saved": host.backend_config.saved,
        "save_error": host.backend_config.save_error,
    }
    body.update(extra)
    return jsonify(body), status


@bp.route("/api/backend/config", methods=["GET"])
def api_backend_config_get():
    """The AI monitor thresholds with all it takes to draw the menu (labels, limits, defaults)."""
    return backend_config_reply(
        defaults=config_defaults(),
        groups=CONFIG_GROUPS,
        spec=[{k: v for k, v in spec.items() if k != "pattern"} for spec in CONFIG_SPEC],
        path=host.MONITOR_CONFIG_PATH,
        running=monitor.detector.running,
        has_cv2=HAS_CV2,
    )


@bp.route("/api/backend/config", methods=["POST"])
def api_backend_config_set():
    """{"values": {key: value, ...}}: only the given keys. When a value is wrong nothing changes (400 + errors)."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return backend_config_reply(False, 400, errors={"_": "a JSON object is needed"})
    changes = body.get("values") if isinstance(body.get("values"), dict) else body
    errors, changed = monitor.set_backend_config(changes)
    if errors:
        return backend_config_reply(False, 400, errors=errors)
    return backend_config_reply(changed=changed)


@bp.route("/api/backend/config/reset", methods=["POST"])
def api_backend_config_reset():
    """Back to the defaults: all of them, or only {"keys": [...]}."""
    body = request.get_json(silent=True) or {}
    keys = body.get("keys") if isinstance(body.get("keys"), list) else None
    if keys and not all(isinstance(key, str) for key in keys):
        return backend_config_reply(False, 400, errors={"keys": "names only"})
    defaults = config_defaults()
    errors, changed = monitor.set_backend_config({key: defaults[key] for key in (keys or defaults) if key in defaults})
    if errors:
        return backend_config_reply(False, 400, errors=errors)
    return backend_config_reply(changed=changed)


@bp.route("/api/print/detector/status", methods=["GET"])
def api_detector_status():
    answer = {
        "ok": True,
        "enabled": monitor.detector.enabled,
        "running": monitor.detector.running,
        "has_cv2": HAS_CV2,
        "stats": dict(monitor.detector.stats),
        "real_print_started": monitor.detector.stats.get("real_print_started", False),
        "real_print_reason": monitor.detector.stats.get("real_print_reason", ""),
        "progress": monitor.detector.stats.get("progress", 0),
        "roi": monitor.detector.roi,
        "sensitivity": monitor.detector.sensitivity,
        "local_available": monitor.local_ai.model is not None,   # 1.124: the dashboard shows the local model's score next to OpenCV's
        "local_enabled": monitor.detector.local_enabled,
        "local_doubt": monitor.detector.local_doubt,   # 1.198.10: the Home strip needs only these two, not the model's page
        "local_sure": monitor.detector.local_sure,
        "score_threshold": monitor.detector.limits()[0],
    }
    if request.args.get("with") == "last_analysis":  # 1.198.15: the Home strip asks once, not twice
        try:
            answer["last"] = last_analysis_payload()
        except Exception as error:  # a bad analysis never breaks the badge's status call
            answer["last"] = {"ok": False, "error": str(error)}
    return jsonify(answer)

@bp.route("/api/print/alerts/history", methods=["GET"])
def api_alert_history():
    """The monitor's last alerts (with the AI verdict and the picture names), newest first."""
    try:
        limit = max(1, min(monitor.ALERT_HISTORY_KEEP, int(request.args.get("limit", 20))))
    except ValueError:
        limit = 20
    return jsonify({"ok": True, "alerts": monitor.read_alert_history(limit)})


@bp.route("/api/print/alerts/image/<name>", methods=["GET"])
def api_alert_image(name):
    if not re.fullmatch(r"\d{8}-\d{6}-now\.jpg", name):
        return jsonify({"ok": False, "error": "invalid name"}), 404
    path = os.path.join(monitor.ALERT_HISTORY_DIR, name)
    if not os.path.isfile(path):
        return jsonify({"ok": False, "error": "picture not found"}), 404
    return host.send_file(path, mimetype="image/jpeg", max_age=0)


def last_analysis_payload():
    """The last AI analysis as the dashboard reads it (also inside the detector status, with=last_analysis)."""
    if not monitor.detector.last_analysis:
        return {"ok": True, "has_analysis": False, "stats": dict(monitor.detector.stats)}
    la = monitor.detector.last_analysis
    return {
        "ok": True,
        "has_analysis": True,
        "timestamp": la.get("timestamp"),
        "model": la.get("model"),
        "progress": la.get("progress"),
        "filename": la.get("filename"),
        "analysis": la.get("analysis"),
        "look": la.get("look"),   # 1.207.0: the online AI watches: 1 = the first look (told, never acted on), 2 = looked at twice
        "min_confidence": la.get("min_confidence"),
        "raw": (la.get("raw") or "")[:1000],
        "alert_id": la.get("alert_id"),
        "image": la.get("image"),
        "answer": la.get("answer"),   # the person's answer from the print card: "right" | "false" | "ignore" | None
        "stats": dict(monitor.detector.stats)
    }


@bp.route("/api/print/last_analysis", methods=["GET"])
def api_print_last_analysis():
    """The last AI analysis as JSON, for the dashboard"""
    try:
        return jsonify(last_analysis_payload())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/print/last_analysis/answer", methods=["POST"])
def api_last_analysis_answer():
    """{"answer": "right" | "false" | "ignore"}: the person's answer to the alarm of this print, from the print card (1.25).
    "right" and "false" also label the alarm (alert history, recording: what "Measure now" uses); "false" and "ignore" put
    the AI badge back to green until the next alarm."""
    body = request.get_json(silent=True)
    answer = body.get("answer") if isinstance(body, dict) else None
    if answer not in monitor.ALERT_ANSWERS:
        return jsonify({"ok": False, "error": "answer must be right, false or ignore"}), 400
    la = monitor.detector.last_analysis
    if not la:
        return jsonify({"ok": False, "error": "no alarm to answer"}), 409
    la["answer"] = answer
    if answer in monitor.ALERT_LABELS and la.get("alert_id"):
        monitor.label_alert(la["alert_id"], answer)
    return jsonify({"ok": True, "answer": answer, "alert_id": la.get("alert_id")})


@bp.route("/api/print/alerts/<alert_id>/label", methods=["POST"])
def api_alert_label(alert_id):
    """{"label": "false" | "right" | null}: was this alarm a false alarm or a real problem?"""
    body = request.get_json(silent=True)
    label = body.get("label") if isinstance(body, dict) else "?"
    if label not in monitor.ALERT_LABELS + (None,) or not re.fullmatch(r"\d{8}-\d{6}", alert_id):
        return jsonify({"ok": False, "error": "label must be false, right or null"}), 400
    session = body.get("session") if isinstance(body.get("session"), str) and RECORDING_ID_RE.fullmatch(body.get("session")) else None
    entry = monitor.label_alert(alert_id, label, session)
    if entry is None:
        return jsonify({"ok": False, "error": "no such alarm"}), 404
    la = monitor.detector.last_analysis
    if la and la.get("alert_id") == alert_id:
        la["answer"] = label   # 1.207.0: the alarm of this print, answered from the history and not from the print card
    return jsonify({"ok": True, "alert": entry})


# ---------------------------------------------------------------------------------------------------------------------
# HOW EACH PRINT WENT (1.103): the question at the end of a print (print_review.py)
# ---------------------------------------------------------------------------------------------------------------------
def _review_public(review):
    if not review:
        return None
    return {k: review.get(k) for k in ("id", "file", "started", "ended", "end_state", "thumbs", "answer")}


@bp.route("/api/local_model", methods=["GET", "POST"])
def api_local_model():
    """The local model (1.106): GET whether there is one (the person's own or KlippEye's), its version, how it was
    measured, and its last look; POST {"reload": true} reads the model folders again (after copying a new model)."""
    if request.method == "POST" and (request.get_json(silent=True) or {}).get("test"):
        return _local_model_test()
    if request.method == "POST" and (request.get_json(silent=True) or {}).get("forget_false_alarms"):
        gone = monitor.false_memory.forget()   # 1.125: what it learned from false alarms, forgotten
        return jsonify({"ok": True, "forgotten": gone, "false_alarms": monitor.false_memory.info()})
    if request.method == "POST":
        monitor.local_ai.reload()
        monitor.detector.apply_config(monitor.effective_config(host.backend_config.snapshot()))   # 1.130: another model, maybe other levels
        if monitor.personal_stale():
            monitor.train_personal_later("new base model")   # the embeddings change with the model: computed again
        monitor.refresh_false_alarms()
    state = monitor.detector.local_state
    levels = monitor.model_levels()
    return host._no_store(jsonify(dict(monitor.local_ai.info(), ok=True, enabled=monitor.detector.local_enabled, personal=monitor.personal.info(),
                                  bed_view=monitor.personal_view(),   # 1.130: the bed's box the local model judges (x, y, w, h) or None
                                  levels={"doubt": monitor.detector.local_doubt, "sure": monitor.detector.local_sure, "model": list(levels) if levels else None,
                                          "from_model": bool(levels) and (monitor.detector.local_doubt, monitor.detector.local_sure) == levels},
                                  false_alarms=monitor.false_memory.info(monitor.memory_version()),
                                  last={k: state.get(k) for k in ("score", "at", "checks", "filtered", "asked", "why")},
                                  folders={"own": monitor.LOCAL_MODEL_OWN_DIR, "base": monitor.LOCAL_MODEL_BASE_DIR})))


def _local_model_test():
    """1.124: the local model on the camera's picture now (the same views as during a print): to see whether it
    recognises a defect put in front of the camera."""
    lang = host._lang()
    if monitor.local_ai.model is None:
        return jsonify({"ok": False, "error": bt("There is no local model in use", lang)}), 409
    try:
        frame = monitor.camera_frame(timeout=6)
    except Exception:
        frame = None
    if frame is None:
        return jsonify({"ok": False, "error": bt("No picture from the camera", lang)}), 502
    result, vector = monitor.detector.local_look(frame)
    if result is None:
        return jsonify({"ok": False, "error": bt("The local model could not judge the picture", lang)}), 500
    score, views, best = result
    known = monitor.false_memory.match(vector, score, monitor.memory_version()) if score >= monitor.detector.local_doubt else None
    return host._no_store(jsonify({"ok": True, "score": score, "views": views, "best": best,
                              "known": {"source": known["source"], "score": known["score"]} if known else None,
                              "doubt": monitor.detector.local_doubt, "sure": monitor.detector.local_sure}))


@bp.route("/api/local_model/personal", methods=["POST"])
def api_local_model_personal():
    """The personal layer (1.107). {"train": true}: trains it now (and waits, a few seconds); {"forget_imported": true}:
    removes the examples brought from another printer (and trains again). -> the layer's state."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "a JSON object is needed"}), 400
    if body.get("forget_imported"):
        monitor.personal.forget_imported()
    if body.get("train") or body.get("forget_imported"):
        if monitor.local_ai.model is None:
            return jsonify({"ok": False, "error": "no local model installed", "personal": monitor.personal.info()}), 409
        monitor.personal.view = monitor.personal_view()
        monitor.personal.train(monitor.local_ai.model)
    return jsonify({"ok": True, "personal": monitor.personal.info()})


@bp.route("/api/local_model/personal/export", methods=["GET"])
def api_local_model_personal_export():
    """A zip of what this printer learned: the small pictures and whether each shows a failure (for another printer)."""
    data = monitor.personal.export(socket.gethostname())
    response = Response(data, mimetype="application/zip")
    response.headers["Content-Disposition"] = 'attachment; filename="klippeye-examples-%s.zip"' % time.strftime("%Y%m%d")
    return host._no_store(response)


@bp.route("/api/local_model/personal/import", methods=["POST"])
def api_local_model_personal_import():
    """The zip made by the export of another printer (the file in the body, or a form field "file"): its examples are
    added to this printer's, and the layer is trained again."""
    upload = request.files.get("file")
    data = upload.read(64 * 1024 * 1024 + 1) if upload else request.get_data(cache=False)
    if not data:
        return jsonify({"ok": False, "error": "no file"}), 400
    if len(data) > 64 * 1024 * 1024:
        return jsonify({"ok": False, "error": "the file is too large"}), 413
    try:
        count = monitor.personal.import_zip(data, (upload.filename if upload else "") or request.args.get("origin", ""))
    except ValueError as error:
        return jsonify({"ok": False, "error": str(error)}), 400
    monitor.train_personal_later("examples imported")
    return jsonify({"ok": True, "imported": count, "personal": monitor.personal.info()})


@bp.route("/api/print/review", methods=["GET"])
def api_print_review():
    """{"ok", "review": the last print that ended and is not answered yet, or null; "problems": the kinds to choose from}."""
    return jsonify({"ok": True, "enabled": monitor.reviews.enabled, "review": _review_public(monitor.reviews.pending()), "problems": list(REVIEW_PROBLEMS)})


@bp.route("/api/print/review/<rid>/<int:n>.jpg", methods=["GET"])
def api_print_review_picture(rid, n):
    path = monitor.reviews.picture(rid, n)
    if not path:
        return jsonify({"ok": False, "error": "no such picture"}), 404
    return host.send_file(path, mimetype="image/jpeg", max_age=86400)


def _alerts_of_print(review):
    """The alarms raised during a print (alert history), by file and time."""
    start, end = review.get("started") or 0, review.get("ended") or time.time()
    out = []
    for entry in monitor.read_alert_history(monitor.ALERT_HISTORY_KEEP):
        when = entry.get("trigger_time")
        if not isinstance(when, (int, float)):
            try:
                when = time.mktime(time.strptime(entry.get("time", ""), "%Y-%m-%d %H:%M:%S"))
            except (TypeError, ValueError):
                continue
        if start - 5 <= when <= end + 5 and (not entry.get("filename") or entry.get("filename") == review.get("file")):
            out.append(dict(entry, _when=when))
    return out


@bp.route("/api/print/review/<rid>", methods=["POST"])
def api_print_review_answer(rid):
    """{"outcome": "ok" | "failed" | "skipped", "problems": [...], "failed_at": time or null}. A print that went fine also
    marks its alarms not judged yet as false alarms; a failed one marks those from failed_at on as real problems. The
    recording of the same print (if any) gets the same label."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "a JSON object is needed"}), 400
    try:
        review = monitor.reviews.answer(rid, body.get("outcome"), body.get("problems"), body.get("failed_at"))
    except KeyError:
        return jsonify({"ok": False, "error": "no such print"}), 404
    except ValueError as error:
        return jsonify({"ok": False, "error": str(error)}), 400
    answer = review["answer"]
    forgot = monitor.forget_examples("rev/%s/" % rid)   # an answer given before is taken back
    marked = 0
    if answer["outcome"] in ("ok", "failed"):
        for entry in _alerts_of_print(review):
            if entry.get("label") in monitor.ALERT_LABELS:
                continue
            if answer["outcome"] == "ok":
                label = "false"
            elif answer["failed_at"] is not None:
                label = "right" if entry["_when"] >= answer["failed_at"] - 30 else "false"
            else:
                continue  # failed, but from when is not known: the alarms stay for the person to judge
            if monitor.label_alert(entry["id"], label, entry.get("session")):
                marked += 1
        # 1.144.0: every recording of this print (a restart splits one in two), each with the moment only where it falls
        for sid in reversed(monitor.recorder.ids()[-30:]):
            session = monitor.recorder.load(sid)
            if not session or session.get("file") != review.get("file"):
                continue
            began, ended = session.get("started") or 0, session.get("ended") or time.time()
            if began > (review.get("ended") or time.time()) + 600 or ended < review["started"] - 600:
                continue
            try:
                when = answer["failed_at"]
                outcome = answer["outcome"]
                if outcome == "failed" and when is None and (session.get("label") or {}).get("failed_at") is not None:
                    continue   # the moment marked on the recording says more than an answer without one
                if outcome == "failed" and when is not None:   # no moment: none for the recording either, nothing is learned
                    if when < began - 1:
                        when = began   # the failure was before this part: all of it
                    elif when > ended + 1:
                        outcome = "ok"   # this part went fine: the failure came later
                monitor.recorder.set_label(sid, outcome, when if outcome == "failed" else None)
                forgot += monitor.forget_examples("rec/%s/" % sid)
            except (KeyError, ValueError) as error:
                print("[REVIEW] recording not labelled: %s" % error)
    if forgot or answer["outcome"] in ("ok", "failed"):
        monitor.keep_examples_later()
        monitor.train_personal_later("print answered")
    return jsonify({"ok": True, "review": _review_public(review), "alarms_marked": marked})


import ai_precision  # noqa: E402  (1.28: how often the AI's verdict matches the real print)


@bp.route("/api/print/alerts/precision", methods=["GET"])
def api_alert_precision():
    """The judged alarms (alert history and recordings) against the AI's verdicts: right and wrong stops, problems missed,
    and what each minimum confidence would have given (ai_precision.py)."""
    sessions = [monitor.recorder.load(sid) for sid in monitor.recorder.ids()]
    alerts = ai_precision.merge(monitor.read_alert_history(monitor.ALERT_HISTORY_KEEP), [s for s in sessions if s])
    return host._no_store(jsonify(dict(ai_precision.precision(alerts, monitor.detector.minimum_confidence()), ok=True)))


# === RECORDINGS: the pictures of the prints, to measure the monitor (recorder.py, scripts/replay.py) ================
REPLAY_SCRIPT = os.path.join(host.REPO_DIR, "scripts", "replay.py")
MEASURE_PATH = os.path.join(monitor.RECORDINGS_DIR, "measure.json")
_measure = {"process": None, "started": None}
_measure_lock = threading.Lock()


@bp.route("/api/recordings", methods=["GET"])
def api_recordings():
    """The recordings (newest first), the space they take and what the recorder is doing."""
    return host._no_store(jsonify(dict(monitor.recorder.summary(), ok=True)))


@bp.route("/api/recordings/<sid>", methods=["GET"])
def api_recording(sid):
    """One recording: its session.json and the list of its pictures (number, time, score, alarm, layer, progress)."""
    session = monitor.recorder.load(sid)
    if session is None:
        return jsonify({"ok": False, "error": "no such recording"}), 404
    frames = [{k: f.get(k) for k in ("n", "t", "score", "trig", "cool", "layer", "layers", "progress")} for f in monitor.recorder.frames(sid)]
    # 1.26: the alarms of this print with their pictures and labels as the alert history has them (the recording keeps a
    # copy made before the pictures were saved), so they can be judged right here
    # 1.26.1: "picture" is the address of the picture to show: the one in the history, else the recording's copy, else the
    # recorded frame of the alarm (when the picture's copy could not be made)
    history = {entry.get("id"): entry for entry in monitor.read_alert_history(monitor.ALERT_HISTORY_KEEP)}
    alerts = []
    for alert in session.get("alerts") or []:
        known = history.get(alert.get("id")) or {}
        merged = dict(alert, image=known.get("image") or alert.get("image"), label=known.get("label", alert.get("label")))
        for key in ("summary", "action", "original_action", "confidence", "confirmed", "second_look", "outcome", "error"):
            if merged.get(key) in (None, "") and known.get(key) not in (None, ""):
                merged[key] = known[key]
        if merged.get("image"):
            merged["picture"] = "/api/print/alerts/image/" + merged["image"]
        elif monitor.recorder.alert_picture_path(sid, str(alert.get("id") or "")):
            merged["picture"] = "/api/recordings/%s/alerts/%s.jpg" % (sid, alert.get("id"))
        elif isinstance(alert.get("frame"), int) and monitor.recorder.frame_path(sid, alert["frame"]):
            merged["picture"] = "/api/recordings/%s/frames/%d.jpg" % (sid, alert["frame"])
        else:
            merged["picture"] = None
        alerts.append(merged)
    session = dict(session, alerts=alerts)
    return host._no_store(jsonify({"ok": True, "session": session, "frames": frames}))


@bp.route("/api/recordings/<sid>/frames/<int:n>.jpg", methods=["GET"])
def api_recording_frame(sid, n):
    path = monitor.recorder.frame_path(sid, n)
    if path is None:
        return jsonify({"ok": False, "error": "no such picture"}), 404
    return host.send_file(path, mimetype="image/jpeg", max_age=3600)


@bp.route("/api/recordings/<sid>/alerts/<aid>.jpg", methods=["GET"])
def api_recording_alert_picture(sid, aid):
    """The picture the AI saw for one alarm of a recording (1.26.1)."""
    path = monitor.recorder.alert_picture_path(sid, aid)
    if path is None:
        return jsonify({"ok": False, "error": "no such picture"}), 404
    return host.send_file(path, mimetype="image/jpeg", max_age=3600)


@bp.route("/api/recordings/<sid>/label", methods=["POST"])
def api_recording_label(sid):
    """{"outcome": "ok" | "failed" | null, "failed_at": time (seconds, only with "failed")}: how the print really went."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "a JSON object is needed"}), 400
    try:
        label = monitor.recorder.set_label(sid, body.get("outcome"), body.get("failed_at"))
    except KeyError:
        return jsonify({"ok": False, "error": "no such recording"}), 404
    except ValueError as error:
        return jsonify({"ok": False, "error": str(error)}), 400
    monitor.forget_examples("rec/%s/" % sid)   # what was said before is taken back
    monitor.keep_examples_later()
    monitor.train_personal_later("recording labelled")
    return jsonify({"ok": True, "label": label})


@bp.route("/api/recordings/<sid>", methods=["DELETE"])
def api_recording_delete(sid):
    monitor.keep_examples_now()   # 1.125: its examples stay with the personal layer
    if not monitor.recorder.delete(sid):
        return jsonify({"ok": False, "error": "no such recording"}), 404
    return jsonify({"ok": True})


@bp.route("/api/recordings/delete", methods=["POST"])
def api_recordings_delete_many():
    """1.125: {"ids": [...]}: several recordings deleted at once (their examples kept apart first). -> the ones deleted
    and the ones not found."""
    body = request.get_json(silent=True)
    ids = body.get("ids") if isinstance(body, dict) else None
    if not isinstance(ids, list) or not ids or len(ids) > 500 or not all(isinstance(i, str) and RECORDING_ID_RE.fullmatch(i) for i in ids):
        return jsonify({"ok": False, "error": "ids must be a list of recordings"}), 400
    monitor.keep_examples_now()
    deleted, missing = [], []
    for sid in dict.fromkeys(ids):
        (deleted if monitor.recorder.delete(sid) else missing).append(sid)
    return jsonify({"ok": True, "deleted": deleted, "missing": missing})


def _measure_state():
    process = _measure["process"]
    if process is not None and process.poll() is None:
        return {"state": "running", "started": _measure["started"]}
    try:
        with open(MEASURE_PATH, encoding="utf-8") as f:
            result = json.load(f)
        return {"state": "done" if result.get("ok") else "error", "started": _measure["started"], "result": result}
    except (OSError, ValueError):
        return {"state": "error" if process is not None else "idle", "started": _measure["started"]}


@bp.route("/api/recordings/measure", methods=["GET"])
def api_measure_get():
    """The last measurement of the monitor on the recordings (scripts/replay.py --json)."""
    return host._no_store(jsonify(dict(_measure_state(), ok=True)))


@bp.route("/api/recordings/measure", methods=["POST"])
def api_measure_start():
    """Runs the monitor again on the recordings with the thresholds in use, at low priority (it takes a minute or two).
    {"ids": [...]} (1.26): only those recordings; none given: all of them. {"compare": true} (1.28): also the variants that
    show what the G-code zone and the masks weigh and whether the thresholds have margin (several replays: a few minutes).
    The answer comes with GET."""
    body = request.get_json(silent=True)
    ids = body.get("ids") if isinstance(body, dict) else None
    compare = isinstance(body, dict) and body.get("compare") is True
    if ids is not None:
        if not isinstance(ids, list) or not ids or len(ids) > 500 or any(not isinstance(i, str) or monitor.recorder.load(i) is None for i in ids):
            return jsonify({"ok": False, "error": bt("choose at least one recording", host._lang())}), 400
    with _measure_lock:
        if _measure_state()["state"] == "running":
            return jsonify({"ok": True, "state": "running"})
        if not os.path.isfile(REPLAY_SCRIPT):
            return jsonify({"ok": False, "error": "scripts/replay.py is missing"}), 500
        try:
            os.makedirs(monitor.RECORDINGS_DIR, exist_ok=True)
            try:
                os.remove(MEASURE_PATH)
            except OSError:
                pass
            command = [sys.executable, REPLAY_SCRIPT, "--data", host.DATA_DIR, "--current", "--json", MEASURE_PATH]
            for sid in ids or []:
                command += ["--session", sid]
            if compare:
                command.append("--compare")
            if shutil.which("nice"):
                command = ["nice", "-n", "15"] + command
            _measure["process"] = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            _measure["started"] = int(time.time())
        except OSError as error:
            return jsonify({"ok": False, "error": str(error)}), 500
    return jsonify({"ok": True, "state": "running"})
