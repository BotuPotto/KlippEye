#!/usr/bin/env python3
"""
A simulated printer to try KlippEye on: the real Klipper and Moonraker, a board made of software, a camera, and the
KlippEye of this checkout.

    python3 tests/e2e/setup.py              (once: Moonraker in tests/e2e/.work/)
    python3 tests/e2e/simprinter.py setup   (once: Klipper in tests/e2e/.work/, built; it needs git, gcc and make)
    python3 tests/e2e/simprinter.py start   (Moonraker on 7125, the camera on 8080, KlippEye on 8085)
    python3 tests/e2e/simprinter.py stop

The board is Klipper's firmware for Linux with its pins made of software (simprinter/gpio.c and analog.c). What the printer
keeps, printer.cfg, G-code files, logs and KlippEye's settings, is in tests/e2e/.work/printer/: delete that folder for a
new printer. The filament runs out while the file /tmp/simprinter_no_filament exists.
"""
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request

from setup import HERE, WORK, fetch, run

ROOT = os.path.dirname(os.path.dirname(HERE))
KLIPPER_REPO = "https://github.com/Klipper3d/klipper.git"
KLIPPER_COMMIT = "9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247"  # 2026-12-11
KLIPPER = os.path.join(WORK, "klipper")
KLIPPY_ENV = os.path.join(WORK, "klippy-venv")
PRINTER = os.path.join(WORK, "printer")
DATA = os.path.join(PRINTER, "printer_data")
BOARD = os.path.join(PRINTER, "board")   # the serial port of the board
PIDS = os.path.join(PRINTER, "pids.json")
MOONRAKER, KLIPPEYE = "http://127.0.0.1:7125", "http://127.0.0.1:8085"
PORTS = {"Moonraker": 7125, "the camera": 8080, "KlippEye": 8085}
# Klipper stops a board that answers late. A program on a busy computer does now and then, so it gets 3 seconds.
CHANGES = (("timer.c", "timer_from_us(100000)", "timer_from_us(3000000)"),
           ("../sched.c", "timer_is_before(waketime, timer_read_time())", "timer_is_before(waketime + 150000000, timer_read_time())"),
           ("../stepper.c", "-timer_from_us(1000)", "-timer_from_us(3000000)"),
           ("Makefile", "-lutil -lrt", "-lutil -lm -lrt"))
MOONRAKER_CONF = """[server]
host: 127.0.0.1
port: 7125
klippy_uds_address: %s

[machine]
provider: none
validate_service: False
validate_config: False

[authorization]
trusted_clients:
  127.0.0.1

[octoprint_compat]

[history]

[announcements]
"""


def setup():
    fetch(KLIPPER_REPO, KLIPPER_COMMIT, KLIPPER)
    subprocess.run(["git", "-C", KLIPPER, "checkout", "-q", "--", "src"], check=True)
    linux = os.path.join(KLIPPER, "src", "linux")
    for name in ("gpio.c", "analog.c"):
        shutil.copy(os.path.join(HERE, "simprinter", name), linux)
    for name, old, new in CHANGES:
        path = os.path.join(linux, name)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if text.count(old) != 1:
            sys.exit("%s of Klipper is not the one expected: %r" % (name, old))
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new))
    with open(os.path.join(KLIPPER, ".config"), "w") as f:
        f.write("CONFIG_LOW_LEVEL_OPTIONS=y\nCONFIG_MACH_LINUX=y\n")
    run(["make", "-s", "-C", KLIPPER, "olddefconfig"], check=True)
    run(["make", "-s", "-j4", "-C", KLIPPER], check=True)
    if not os.path.isdir(KLIPPY_ENV):
        run([sys.executable, "-m", "venv", KLIPPY_ENV], check=True)
    run([os.path.join(KLIPPY_ENV, "bin", "pip"), "install", "-q", "--disable-pip-version-check",
         "cffi", "greenlet", "pyserial", "msgspec", "Jinja2==2.11.3", "markupsafe==2.0.1"], check=True)
    print("Ready: python3 tests/e2e/simprinter.py start")


def ask(url, data=None):
    request = urllib.request.Request(url, None if data is None else json.dumps(data).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=5) as answer:
        return answer.read()


def start():
    stop()
    for name, port in PORTS.items():
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                sys.exit("port %d (%s) is already in use on this computer: stop what uses it first" % (port, name))
    own = os.path.join(PRINTER, "klippeye")
    for folder in [own] + [os.path.join(DATA, name) for name in ("config", "gcodes", "logs", "comms")]:
        os.makedirs(folder, exist_ok=True)
    open(os.path.join(own, "no-repair"), "w").close()   # KlippEye must not put back the files being worked on
    config, logs = os.path.join(DATA, "config"), os.path.join(DATA, "logs")
    klippy_socket = os.path.join(DATA, "comms", "klippy.sock")
    printer_cfg = os.path.join(config, "printer.cfg")
    new_printer = not os.path.exists(printer_cfg)
    if new_printer:
        with open(os.path.join(HERE, "simprinter", "printer.cfg"), encoding="utf-8") as f:
            text = f.read().replace("@BOARD@", BOARD).replace("@GCODES@", os.path.join(DATA, "gcodes"))
        with open(printer_cfg, "w", encoding="utf-8") as f:
            f.write(text)
        with open(os.path.join(config, "moonraker.conf"), "w") as f:
            f.write(MOONRAKER_CONF % klippy_socket)
    with open(os.path.join(WORK, "pythonpath")) as f:
        moonraker_path = f.read().strip()
    pids = {}

    def program(name, command, **env):
        with open(os.path.join(logs, name + ".out"), "w") as out:
            pids[name] = subprocess.Popen(command, env=dict(os.environ, **env), stdout=out, stderr=subprocess.STDOUT, start_new_session=True).pid
        with open(PIDS, "w") as f:
            json.dump(pids, f)

    program("board", [os.path.join(KLIPPER, "out", "klipper.elf"), "-I", BOARD])
    until(lambda: os.path.exists(BOARD), "the board", logs)
    program("klipper", [os.path.join(KLIPPY_ENV, "bin", "python"), os.path.join(KLIPPER, "klippy", "klippy.py"), printer_cfg,
                        "-l", os.path.join(logs, "klippy.log"), "-a", klippy_socket])
    program("moonraker", [os.path.join(WORK, "venv", "bin", "python"), "-m", "moonraker", "-d", DATA], PYTHONPATH=moonraker_path)
    program("camera", [sys.executable, os.path.abspath(__file__), "camera"])
    program("klippeye", [sys.executable, os.path.join(ROOT, "backend", "klippeye_backend.py")], KLIPPEYE_DATA=own)
    until(lambda: json.loads(ask(MOONRAKER + "/printer/info"))["result"]["state"] == "ready", "Klipper", logs)
    until(lambda: ask(KLIPPEYE + "/"), "KlippEye", logs)
    if new_printer:   # the camera's address, as a person chooses it in Settings -> Camera
        camera = {"method": "mjpeg", "urls": {"mjpeg": "http://127.0.0.1:8080/?action=stream"}}
        ask(MOONRAKER + "/server/database/item", {"namespace": "klippeye", "key": "settings.camera", "value": camera})
    print("The printer is ready: %s (Moonraker: %s; logs: %s)" % (KLIPPEYE, MOONRAKER, logs))


def until(ready, name, logs, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if ready():
                return
        except (OSError, ValueError, KeyError):
            pass   # not up yet
        time.sleep(0.3)
    sys.exit("%s did not start in %d s: see %s" % (name, seconds, logs))


def command(pid):
    """The command line of a process, "" once it has ended: it can end between the opening of the file and its reading."""
    try:
        with open("/proc/%d/cmdline" % pid) as f:
            return f.read()
    except OSError:
        return ""


def stop():
    """Stops the programs `start` left running, and only those: a number of an old run can belong to another program by now."""
    try:
        with open(PIDS) as f:
            pids = json.load(f)
    except (OSError, ValueError):
        return
    ours = [pid for pid in pids.values() if ROOT in command(pid)]
    for pid in ours:
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            pass   # already gone
    end = time.time() + 10
    while time.time() < end and any(command(pid) for pid in ours):
        time.sleep(0.2)
    os.remove(PIDS)


def camera():
    """A picture that changes a little (a bed, a part, a toolhead that goes to and fro), as a stream and as a single photo."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    import cv2
    import numpy as np

    bed = np.full((480, 640, 3), (60, 62, 66), np.uint8)
    cv2.rectangle(bed, (80, 180), (560, 440), (90, 92, 96), -1)
    cv2.rectangle(bed, (260, 260), (380, 340), (40, 120, 220), -1)

    def photo():
        picture, x = bed.copy(), int(320 + 200 * np.sin(time.time() / 3))
        cv2.rectangle(picture, (x - 30, 60), (x + 30, 200), (30, 30, 34), -1)
        return cv2.imencode(".jpg", picture)[1].tobytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            stream = "stream" in self.path
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame" if stream else "image/jpeg")
            self.end_headers()
            try:
                while stream:
                    data = photo()
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n%s\r\n" % (len(data), data))
                    time.sleep(0.2)
                self.wfile.write(photo())
            except OSError:
                pass   # the page was closed

    ThreadingHTTPServer(("127.0.0.1", PORTS["the camera"]), Handler).serve_forever()


if __name__ == "__main__":
    commands = {"setup": setup, "start": start, "stop": stop, "camera": camera}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
