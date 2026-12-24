"""
KlippEye - the update routes: the channel (stable or dev), the diagnosis and the version. Moved out of
klippeye_backend.py (1.198.23) as they were; the service registers `bp`. The access guard (a before_request of the
service's app) runs for these routes as for the others.
"""
import os
import re
import signal
import subprocess
import sys
import time

import requests
from flask import Blueprint, jsonify, request, Response

from monitor_core import HAS_CV2
from texts import bt

bp = Blueprint("updates", __name__)


# === UPDATE CHANNEL: which commits Moonraker's update manager installs ===========================================
# "stable": only the releases tagged vX.Y.Z on GitHub (the release workflow tags a release once all its tests passed);
# "dev": every change of the branch as soon as it is on GitHub. It is the "channel:" line of the [update_manager klippeye]
# section of moonraker.conf, read and written through Moonraker's own file API, after
# which Moonraker restarts to read it again.
UPDATE_CHANNELS = ("stable", "dev")
_UM_SECTION = re.compile(r"^\[update_manager\s+klippeye\s*\]\s*$")


def _update_section(lines):
    """(start, end) line indexes of KlippEye's update manager section (end excluded), or None."""
    start = None
    for i, line in enumerate(lines):
        if start is None:
            if _UM_SECTION.match(line):
                start = i
        elif re.match(r"^\s*\[", line):
            return start, i
    return (start, len(lines)) if start is not None else None


def update_channel_of(conf):
    """The channel written for KlippEye in moonraker.conf ("dev" when there is no channel line, Moonraker's own default), or None."""
    lines = conf.split("\n")
    where = _update_section(lines)
    if where is None:
        return None
    for line in lines[where[0] + 1:where[1]]:
        m = re.match(r"^\s*channel\s*[:=]\s*(\S+)", line)
        if m:
            return m.group(1).strip().lower()
    return "dev"


def with_update_channel(conf, channel):
    """moonraker.conf with KlippEye's channel set to `channel` (the line is replaced, or added after "type:")."""
    lines = conf.split("\n")
    where = _update_section(lines)
    if where is None:
        raise ValueError("no [update_manager klippeye] section")
    start, end = where
    for i in range(start + 1, end):
        if re.match(r"^\s*channel\s*[:=]", lines[i]):
            lines[i] = "channel: " + channel
            return "\n".join(lines)
    at = next((i + 1 for i in range(start + 1, end) if re.match(r"^\s*type\s*[:=]", lines[i])), start + 1)
    lines.insert(at, "channel: " + channel)
    return "\n".join(lines)


def _read_moonraker_conf():
    r = requests.get(host.MOONRAKER_URL + "/server/files/config/moonraker.conf", timeout=8)
    r.raise_for_status()
    # 1.201.22: Moonraker names no encoding and `requests` guesses wrong for one accented letter: a file that is not UTF-8 is refused
    return r.content.decode("utf-8")


def _print_state():
    """Klipper's print_stats state. 1.142.0: an error answer (Klipper not ready) or no Moonraker means nothing prints: "";
    a slow or unreadable answer is "unknown" (it may be printing)."""
    try:
        got = requests.get(host.MOONRAKER_URL + "/printer/objects/query?print_stats=state", timeout=4)
        if got.ok:
            return got.json()["result"]["status"]["print_stats"]["state"]
    except requests.exceptions.Timeout:
        return "unknown"
    except requests.exceptions.ConnectionError:
        pass
    except Exception:  # noqa: BLE001
        return "unknown"
    return ""


VERSION_CHECK_S = 60  # 1.175.0: how often the VERSION file is read (lightness on the Pi)


def new_release_to_run():
    """1.175.0: the release in the VERSION file when it is not the one running and Klipper says no print runs, else None. Another printer's KlippEye has no update entry of its own: an update made from the
    first printer's dashboard reaches it this way."""
    # shortcut: a new release is seen by VERSION only; a dev commit without a bump leaves another printer's KlippEye on the
    # old code until the next bump. Watch the git commit too if the dev channel ever ships commits without a bump.
    found = host._read_release()
    if found in (host.RELEASE, "development"):
        return None
    # only a state Klipper gave says nothing prints: no answer, Klipper not ready, slow or unreadable all wait
    return found if _print_state() not in ("", "printing", "paused", "unknown") else None


def _restart_on_new_release():
    while True:
        time.sleep(VERSION_CHECK_S)
        found = new_release_to_run()
        if found:
            print(f"[UPDATE] KlippEye {found} is on disk, this is {host.RELEASE}: stopping, systemd starts the new one")
            os.kill(os.getpid(), signal.SIGTERM)  # what `systemctl restart` sends; Restart=always starts it again
            return


@bp.route("/api/update/channel", methods=["GET"])
def api_update_channel():
    try:
        channel = update_channel_of(_read_moonraker_conf())
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": bt("Cannot read moonraker.conf: {error}", host._lang(), error=e)}), 502
    return jsonify({"ok": True, "channel": channel, "listed": channel is not None, "channels": list(UPDATE_CHANNELS)})


@bp.route("/api/update/channel", methods=["POST"])
def api_update_channel_set():
    lang = host._lang()
    channel = str((request.get_json(silent=True) or {}).get("channel", "")).lower()
    if channel not in UPDATE_CHANNELS:
        return jsonify({"ok": False, "error": bt("Unknown update channel.", lang)}), 400
    state = _print_state()  # unknown counts as printing: Moonraker restarts here
    if state in ("printing", "paused"):
        return jsonify({"ok": False, "error": bt("The printer is printing: change the update channel when the print ends (Moonraker restarts).", lang)}), 409
    if state == "unknown":
        return jsonify({"ok": False, "error": bt("Moonraker is slow to answer, so the printer may be printing: change the update channel in a moment (Moonraker restarts).", lang)}), 409
    try:
        conf = _read_moonraker_conf()
        if update_channel_of(conf) is None:
            return jsonify({"ok": False, "error": bt("moonraker.conf has no [update_manager klippeye] section: run scripts/install.sh again.", lang)}), 409
        if update_channel_of(conf) == channel:
            return jsonify({"ok": True, "channel": channel, "changed": False})
        try:  # a copy of the file as it was, next to the installer's backups
            backup = os.path.join(host.DATA_DIR, "backup", "moonraker.conf-%s" % time.strftime("%Y%m%d-%H%M%S"))
            os.makedirs(os.path.dirname(backup), exist_ok=True)
            with open(backup, "w", encoding="utf-8") as fh:
                fh.write(conf)
        except OSError:
            pass
        r = requests.post(host.MOONRAKER_URL + "/server/files/upload", data={"root": "config"},
                          files={"file": ("moonraker.conf", with_update_channel(conf, channel).encode("utf-8"), "text/plain")}, timeout=15)
        r.raise_for_status()
        requests.post(host.MOONRAKER_URL + "/server/restart", timeout=10)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": bt("Cannot change moonraker.conf: {error}", lang, error=e)}), 502
    print(f"[UPDATE] channel set to {channel}; Moonraker restarts")
    return jsonify({"ok": True, "channel": channel, "changed": True})


DIAGNOSE_SCRIPT = os.path.join(host.REPO_DIR, "scripts", "diagnose.py")


@bp.route("/api/diagnose", methods=["GET"])
def api_diagnose():
    """The diagnostic report of scripts/diagnose.py as a text file (no secrets in it: see the script)."""
    if not os.path.isfile(DIAGNOSE_SCRIPT):
        return jsonify({"ok": False, "error": bt("scripts/diagnose.py is missing: update KlippEye.", host._lang())}), 404
    try:
        r = subprocess.run([sys.executable, DIAGNOSE_SCRIPT, "--repo", host.REPO_DIR, "--data", host.DATA_DIR, "--service", host.SERVICE_NAME,
                            "--backend", "http://127.0.0.1:%d" % host.PORT, "--moonraker", host.MOONRAKER_URL],
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        text = r.stdout or r.stderr
    except Exception as e:  # noqa: BLE001
        text = "The diagnostic report failed: %s\n" % e
    name = "klippeye-diagnose-%s.txt" % time.strftime("%Y%m%d-%H%M")
    return Response(text, mimetype="text/plain", headers={"Content-Disposition": 'attachment; filename="%s"' % name, "Cache-Control": "no-store"})


@bp.route("/api/version", methods=["GET"])
def api_version():
    """Who am I: release (VERSION file), interface level, repository commit, how long I have been up."""
    if host.slicer_client():  # 1.94: a slicer checking its connection: Moonraker answers it
        return host.proxy_moonraker("api/version")
    return jsonify({
        "ok": True,
        "release": host.RELEASE,
        "api": host.API_LEVEL,
        "git": host._git_info(),
        "started": int(host.START_TS),
        "uptime": int(time.time() - host.START_TS),
        "python": sys.version.split()[0],
        "has_cv2": HAS_CV2,
        "server": host.SERVER_NAME,
        "data_dir": host.DATA_DIR,
        "service": host.SERVICE_NAME,  # 1.175.0: klippeye-NAME for a second printer's KlippEye (install.sh --instance)
        "frontend": host.find_frontend(),
        "repair": host.read_repair_mark(),  # the last self-repair of the files (after a power loss), if any
    })
