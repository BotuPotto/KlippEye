"""
KlippEye - the camera's routes: the photo, the calibration steps and the overlay. Moved out of klippeye_backend.py
(1.198.23) as they were; the service registers `bp`. The access guard (a before_request of the service's app) runs for
these routes as for the others.
"""
import requests
from flask import Blueprint, jsonify, request, Response

import camera_calibration as _camcal
import camera_snapshot
import print_zone
from monitor_core import HAS_CV2
from texts import bt, btn

bp = Blueprint("camera", __name__)


# === SNAPSHOT (1.23.0): the camera's photo, as the Raspberry itself gets it ==================================================
SNAPSHOT_MESSAGES = (btn("the camera did not send a photo ({detail})"), btn("not a camera address"))


@bp.route("/api/camera/snapshot", methods=["GET", "POST"])
def api_camera_snapshot():
    """The photo the AI monitor would take now; POST {url} tries an address before saving it: the "Try" of Settings -> Camera."""
    # 1.201.11: never by GET: a picture tag on any website would make the Raspberry ask any address, Moonraker's included
    if request.method != "POST" and "url" in request.args:
        return jsonify({"ok": False, "error": "Method Not Allowed"}), 405
    given = (request.get_json(silent=True) or {}).get("url") if request.method == "POST" else None
    if given is not None and not camera_snapshot.clean(given):
        return jsonify({"ok": False, "error": bt("not a camera address", host._lang())}), 400
    url = camera_snapshot.absolute(camera_snapshot.clean(given), host._camera_origin()) if given else host.snapshot_url(fresh=True)
    try:
        r = monitor.fetch_picture(url, 8)
        content_type = r.headers.get("Content-Type", "")
        if not r.ok or len(r.content) < 500 or not content_type.startswith("image/"):
            detail = "HTTP %s, %s, %d bytes" % (r.status_code, content_type or "?", len(r.content))
            return jsonify({"ok": False, "url": url, "error": bt("the camera did not send a photo ({detail})", host._lang(), detail=detail)}), 502
    except requests.RequestException as error:
        return jsonify({"ok": False, "url": url, "error": bt("the camera did not send a photo ({detail})", host._lang(), detail=str(error)[:160])}), 502
    response = Response(r.content, mimetype=content_type)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Snapshot-Url"] = url
    return response


CAMERA_MESSAGES = (  # what camera_calibration.py and camera_model.py may answer, for the dictionaries (bt translates them)
    btn("Klipper is not ready"), btn("the printer is printing"), btn("home the printer first"), btn("z_moves must be bed or toolhead"),
    btn("the toolhead size must be 10 to 300 mm"), btn("each size must be {low} to {high} mm"), btn("unknown point"), btn("a step is at most 50 mm"),
    btn("u and v must be fractions of the picture (0..1)"), btn("the markers are only for printers where Z moves the bed"),
    btn("choose the file that printed the markers"), btn("this file is too big to be the markers file"),
    btn("temperatures: nozzle 170 to 300 °C, bed 0 to 120 °C"), btn("this file extrudes nothing"),
    btn("this file has no markers: print the KlippEye markers file"), btn("the markers file was not recognised: {found} markers found instead of 6"),
    btn("no picture from the camera"), btn("at least 8 points are needed"), btn("calculate the calibration first"),
    btn("the calibration is not good enough: redo the points marked in red"), btn("the camera picture changed size: calculate again"),
    btn("the points must be at two heights at least 10 mm apart"), btn("the points are all on one plane"),
    btn("no camera fits these points: check that each tap is on the nozzle tip"), btn("the camera is not calibrated"),
    btn("Klipper refused the command: {message}"),
    btn("homing could hit the markers on the bed"),
    btn("tap the nozzle by hand at one point first: KlippEye then finds it at the others"), btn("only the nozzle points can be found by themselves"),
    btn("the method must be markers"),
    btn("that point of the picture is not on the bed"),
    btn("the nozzle tip does not move in the picture when Y moves: the bed moves forward and back (a bed slinger) and the camera is on the frame. These printers are not supported yet"),
)


def _camera_call(work, needs_numpy=True):
    """Runs one calibration step: 409 when the printer cannot do it now, 400 when the request is wrong, 502 when Klipper or
    the camera do not answer."""
    if needs_numpy and _camcal.camera_model.np is None:  # numpy missing (1.23.0: the backend starts anyway)
        return jsonify({"ok": False, "error": bt("numpy is not installed on the Raspberry: run  bash ~/klippeye/scripts/install.sh  again (it installs it)", host._lang())}), 409
    try:
        return jsonify(dict(work() or {}, ok=True))
    except _camcal.NotReady as error:
        return jsonify({"ok": False, "error": bt(error.text, host._lang(), **error.values)}), 409
    except ValueError as error:
        return jsonify({"ok": False, "error": bt(str(error), host._lang(), **getattr(error, "values", {}))}), 400
    except requests.RequestException as error:
        return jsonify({"ok": False, "error": bt("Klipper does not answer: {error}", host._lang(), error=error)}), 502


def _camera_body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


@bp.before_request
def _calibration_in_use():
    """1.201.7: each request of the calibration keeps the long idle timeout for twenty minutes more."""
    if request.method == "POST" and request.path.startswith("/api/camera/calibration"):
        host.camera_cal.touch()


@bp.route("/api/camera/calibration", methods=["GET"])
def api_camera_calibration():
    """The saved calibration, the points being taken, the points to take and the printer (homed, limits, position)."""
    def work():
        out = host.camera_cal.summary()
        try:
            printer = host.camera_cal.printer()
            out["printer"] = printer
            out["targets"] = host.camera_cal.target_list(printer)
            out["guess"] = host.camera_cal.guess() if not host.camera_cal.z_moves() else None
            out["homing"] = host.camera_cal.homing_summary(printer) if host.camera_cal.z_moves() == "bed" else None   # 1.29.1
        except Exception as error:
            out["printer"] = None
            out["printer_error"] = str(error)[:200]
            out["targets"] = []
        out["has_cv2"] = HAS_CV2
        out["has_numpy"] = _camcal.camera_model.np is not None
        return out
    response = _camera_call(work, needs_numpy=False)
    if isinstance(response, Response):
        response.headers["Cache-Control"] = "no-store"
    return response


@bp.route("/api/camera/calibration/leave", methods=["POST"])
def api_camera_leave():
    """1.201.7: the page was left: the printer's own idle timeout comes back at once."""
    return _camera_call(lambda: host.camera_cal.restore_idle(), needs_numpy=False)


@bp.route("/api/camera/calibration/options", methods=["POST"])
def api_camera_options():
    body = _camera_body()
    return _camera_call(lambda: {"draft": host.camera_cal.set_options(body.get("z_moves"), body.get("toolhead"), body.get("method"))})


@bp.route("/api/camera/calibration/home", methods=["POST"])
def api_camera_home():
    """G28. With the markers on the bed (Z moving the bed) homing could hit one: 409 with "risks" (homing_safety.py) unless
    {"force": true} (the person checked)."""
    force = _camera_body().get("force") is True
    try:
        host.camera_cal.home(force)
    except _camcal.HomingRisk as risk:
        return jsonify({"ok": False, "error": bt(risk.text, host._lang()), "risks": risk.risks}), 409
    except _camcal.NotReady as error:
        return jsonify({"ok": False, "error": bt(error.text, host._lang(), **error.values)}), 409
    except requests.RequestException as error:
        return jsonify({"ok": False, "error": bt("Klipper does not answer: {error}", host._lang(), error=error)}), 502
    return jsonify({"ok": True})


@bp.route("/api/camera/calibration/goto", methods=["POST"])
def api_camera_goto():
    body = _camera_body()
    return _camera_call(lambda: host.camera_cal.goto(str(body.get("target", ""))))


@bp.route("/api/camera/calibration/jog", methods=["POST"])
def api_camera_jog():
    body = _camera_body()
    return _camera_call(lambda: host.camera_cal.jog(body.get("dx", 0), body.get("dy", 0), body.get("dz", 0)))


@bp.route("/api/camera/calibration/marks", methods=["POST"])
def api_camera_marks():
    """The quick markers: {"nozzle": °C, "bed": °C}; the printer leaves six small discs of filament."""
    body = _camera_body()
    return _camera_call(lambda: {"marks": host.camera_cal.make_marks(body.get("nozzle", 210), body.get("bed", 60))})


@bp.route("/api/camera/calibration/markers", methods=["POST"])
def api_camera_markers():
    """{"file": path}: the G-code that printed the markers; where the six pyramids are is read from it."""
    body = _camera_body()
    return _camera_call(lambda: {"markers": host.camera_cal.use_marker_file(body.get("file"))})


@bp.route("/api/camera/gcode-files", methods=["GET"])
def api_camera_gcode_files():
    return _camera_call(lambda: {"files": host.camera_cal.gcode_files()})


@bp.route("/api/camera/markers.stl", methods=["GET"])
def api_camera_markers_stl():
    """The six pyramids to print (sized for this printer's bed): slice it with your usual settings and print it."""
    try:
        data = host.camera_cal.markers_stl()
    except Exception as error:
        return jsonify({"ok": False, "error": bt("Klipper does not answer: {error}", host._lang(), error=error)}), 502
    return Response(data, mimetype="model/stl", headers={"Content-Disposition": 'attachment; filename="klippeye-camera-markers.stl"', "Cache-Control": "no-store"})


@bp.route("/api/camera/calibration/point", methods=["POST"])
def api_camera_point():
    body = _camera_body()
    return _camera_call(lambda: {"point": host.camera_cal.add_point(str(body.get("target", "")), body.get("u"), body.get("v"))})


@bp.route("/api/camera/calibration/forget", methods=["POST"])
def api_camera_forget_point():
    body = _camera_body()
    return _camera_call(lambda: host.camera_cal.forget_point(str(body.get("target", ""))))


@bp.route("/api/camera/calibration/find", methods=["POST"])
def api_camera_find():
    """1.29 {"target": id}: goes to that nozzle point and looks for the nozzle tip by itself (the template of the one tapped
    by hand). -> the proposal; it becomes a point with /accept (or with a tap)."""
    body = _camera_body()
    return _camera_call(lambda: {"proposal": host.camera_cal.find_tip(str(body.get("target", "")))})


@bp.route("/api/camera/calibration/find-all", methods=["POST"])
def api_camera_find_all():
    """1.29: every nozzle point not taken yet, in the background ({"stop": true} stops after the point being done)."""
    body = _camera_body()
    return _camera_call(lambda: {"auto": host.camera_cal.stop_finding() if body.get("stop") is True else host.camera_cal.find_all()})


@bp.route("/api/camera/calibration/accept", methods=["POST"])
def api_camera_accept():
    """1.29: the proposals found become points ({"targets": [...]} for some of them)."""
    body = _camera_body()
    ids = body.get("targets") if isinstance(body.get("targets"), list) else None
    return _camera_call(lambda: host.camera_cal.accept(ids))


@bp.route("/api/camera/calibration/fit", methods=["POST"])
def api_camera_fit():
    if not HAS_CV2:
        return jsonify({"ok": False, "error": bt("OpenCV is missing on the Raspberry", host._lang())}), 500
    return _camera_call(lambda: {"fit": host.camera_cal.fit()})


@bp.route("/api/camera/calibration/save", methods=["POST"])
def api_camera_save():
    def save():
        saved = host.camera_cal.save() and host.camera_cal.summary()["saved"]
        if saved:
            monitor._view_changed()
        return {"saved": saved}
    return _camera_call(save)


@bp.route("/api/camera/calibration/reset", methods=["POST"])
def api_camera_reset():
    return _camera_call(lambda: host.camera_cal.reset())


@bp.route("/api/camera/calibration", methods=["DELETE"])
def api_camera_forget():
    def forget():
        done = host.camera_cal.forget()
        monitor._view_changed()
        return done
    return _camera_call(forget)


@bp.route("/api/camera/shape", methods=["POST"])
def api_camera_shape():
    """The size of the toolhead and of the gantry around the nozzle (mm): {"toolhead": {left, right, front, back, top, below},
    "gantry": {on, behind, depth, low, high}}; the values not given stay. The masks of the monitor use it at once."""
    return _camera_call(lambda: {"shape": host.camera_cal.set_shape(_camera_body())})


@bp.route("/api/camera/bed_corner", methods=["POST"])
def api_camera_bed_corner():
    """1.136.0: {"corner": "x0y0" | "x1y0" | "x1y1" | "x0y1", "u", "v"}: a corner of the watched bed dragged on the live
    picture (fractions of the camera's own picture); the other two edges stay."""
    body = _camera_body()
    def drag():
        area = host.camera_cal.set_bed_corner(body.get("corner"), body.get("u"), body.get("v"))
        monitor._view_changed()   # 1.156.0: the watched bed changed: the false alarms are described on the new view
        return {"bed": area}
    return _camera_call(drag)


@bp.route("/api/camera/calibration/correction", methods=["POST"])
def api_camera_correction_undo():
    """1.127: {"undo": true}: the correction of a small move of the camera is not trusted: it goes (calibrate again)."""
    def undo():
        watch = host.camera_cal.undo_correction()
        monitor._view_changed()
        return {"watch": watch, "usable": host.camera_cal.usable()}
    return _camera_call(undo)


@bp.route("/api/camera/overlay", methods=["GET"])
def api_camera_overlay():
    """Where the nozzle, the toolhead and the bed are in the picture right now (saved calibration, or ?draft=1 the one
    just calculated): to see on the live picture whether the calibration is right."""
    def work():
        overlay = host.camera_cal.overlay(use_draft=request.args.get("draft") == "1")
        if overlay is None:
            raise ValueError("the camera is not calibrated")
        # phase 4c: the objects of the print running now (where the part is expected), when they are known
        objects, known = monitor.detector.zone.get("objects"), host.camera_cal.bed_area()[0]
        overlay["zone"] = None
        if objects and known and host.camera_cal.saved and request.args.get("draft") != "1":
            parts = print_zone.outlines(host.camera_cal.calibration(), objects, overlay["position"][2], known[0], known[1])
            overlay["zone"] = {"source": monitor.detector.zone.get("source"), "objects": len(objects),
                               "expected": [[[round(u, 4), round(v, 4)] for u, v in p] for p in parts["expected"]]}
        return overlay
    response = _camera_call(work)
    if isinstance(response, Response):
        response.headers["Cache-Control"] = "no-store"
    return response


@bp.route("/api/camera/check", methods=["POST"])
def api_camera_check():
    """Has the camera moved since the calibration? Compares a new picture with the one taken then."""
    if not HAS_CV2:
        return jsonify({"ok": False, "error": bt("OpenCV is missing on the Raspberry", host._lang())}), 500
    def check():
        watch = host.camera_cal.check_moved()
        monitor._view_changed()
        return {"watch": watch}
    return _camera_call(check)


# === THE CAMERA PICTURE AND THE AI'S ANALYSIS ASKED BY HAND =============================================================

@bp.route("/api/print/snapshot", methods=["GET"])
def api_print_snapshot():
    """The camera's picture, as the camera made it. 1.198.11: one photo through fetch_picture, never a stream held open."""
    try:
        answer = monitor.fetch_picture(host.snapshot_url(), 5)
    except requests.RequestException as error:
        return jsonify({"error": str(error)}), 502
    return Response(answer.content, status=answer.status_code, content_type=answer.headers.get("Content-Type"))
