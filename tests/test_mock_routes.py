"""The browser tests' mock server answers only /api/ routes the backend really has (a route renamed in the backend would
leave the mock answering for a page that no longer works), with the same methods, and that it answers the routes the
dashboard calls. Plain regex, no import: the mock reads sys.argv.
Usage: python3 tests/test_mock_routes.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def ok(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra != "" and not cond else ""))


def rules(*paths):
    """{shape of the path: the methods it answers} (a route with no methods= answers GET)"""
    text = ""
    for path in paths:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            text += f.read() + "\n"
    found = {}
    for path_, rest in re.findall(r'@(?:app|bp)\.route\(\s*"([^"]+)"([^)]*)\)', text):
        methods = re.search(r"methods\s*=\s*\[([^\]]*)\]", rest)
        # <conv:name> and <name> both become <>: only the shape of the path matters
        found.setdefault(re.sub(r"<[^>]*>", "<>", path_), set()).update(re.findall(r'"(\w+)"', methods.group(1)) if methods else ["GET"])
    return found


def shape_matches(call, shapes):
    """Does a path the dashboard writes (maybe ending in "/" with an id added in the code) fit one of the routes?"""
    for shape in shapes:
        if re.match("^" + re.escape(shape).replace(re.escape("<>"), "[^/]*") + "$", call.rstrip("/")) or (call.endswith("/") and shape.startswith(call)):
            return True
    return False


# 1.198.23: the routes of the monitor, the camera and the updates are Blueprints (`@bp.route`) in backend/routes_*.py
backend = rules("backend/klippeye_backend.py", *["backend/" + n for n in sorted(os.listdir(os.path.join(ROOT, "backend"))) if n.startswith("routes_") and n.endswith(".py")])
mock = rules("tests/ui/mock_server.py")
extra = sorted(r for r in mock if r.startswith("/api/") and r not in backend)
ok("1.196.2: every /api/ route of the mock exists in the backend", not extra, extra)
# 1.198.20: a method the mock answers that the backend does not (a POST turned into a PUT would keep the page working here only)
wrong = sorted("%s %s" % (m, r) for r, ms in mock.items() if r in backend for m in ms - backend[r] if r.startswith("/api/"))
ok("1.198.20: every method the mock answers on an /api/ route the backend answers too", not wrong, wrong)

# 1.198.20: the /api/ paths the dashboard calls. The mock must answer them, or the browser tests never see that call, unless
# the call is listed here with the reason the tests leave it out (a new call must be added to the mock, or to this list).
NOT_MOCKED = {
    "/api/auth/": "the password and guest pages need the real access guard (tests/backend/test_app_access.py)",
    "/api/camera/gcode-files": "reads the printer's files",
    "/api/camera/overlay": "a picture drawn from a real calibration",
    "/api/camera/markers.stl": "a download of the printed markers",
    "/api/mqtt/test": "needs a real broker",
}
calls = set()
for folder, _dirs, files in os.walk(os.path.join(ROOT, "frontend", "src")):
    for name in files:
        if name.endswith(".js"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                calls.update(re.findall(r"""["'`](/api/[A-Za-z0-9_\-/.]*)""", f.read()))
unmocked = sorted(c for c in calls if not shape_matches(c, mock) and not any(c.startswith(p) for p in NOT_MOCKED))
ok("1.198.20: every /api/ route the dashboard calls is in the mock (or listed as left out)", not unmocked, unmocked)
unknown = sorted(c for c in calls if not shape_matches(c, backend))
ok("1.198.20: every /api/ route the dashboard calls exists in the backend", not unknown, unknown)

# 1.201.2: every Moonraker address the mock answers or the project writes is one Moonraker really has (the mock used to
# answer invented ones, and the tests passed where a real printer said 404). The list: tests/moonraker_endpoints.txt.
with open(os.path.join(ROOT, "tests", "moonraker_endpoints.txt"), encoding="utf-8") as f:
    real = {path: set(methods.split(",")) for methods, path in (line.split() for line in f if line.strip() and not line.startswith("#"))}


def real_entries(path):
    """The list's entries a path fits: "<...>" or "{...}" is a part added in the code, a final "/" a start of an address."""
    pattern = re.sub(r"<[^>]*>|\{[^}]*\}", "<>", path)
    regex = re.escape(pattern).replace("<>", ".+") + (".*" if pattern.endswith("/") else "")
    return [p for p in real if real[p] != {"WS"} and (re.match("^%s$" % regex, p) or re.match("^%s$" % re.escape(p).replace("<>", ".+"), pattern))]


moonraker_paths = ("/server", "/machine", "/printer", "/access")
invented = sorted("%s %s" % (m, r) for r, ms in mock.items() if r.startswith(moonraker_paths) for m in ms
                  if not any(m in real[p] for p in real_entries(r)))
ok("1.201.2: every Moonraker route and method of the mock is in Moonraker's list", not invented, invented)

written, rpc = set(), set()
for top in ("frontend/src", "backend", "notifier", "scripts"):
    for folder, _dirs, files in os.walk(os.path.join(ROOT, top)):
        for name in files:
            if "__pycache__" in folder:
                continue
            with open(os.path.join(folder, name), encoding="utf-8", errors="ignore") as f:
                text = f.read()
            # in quotes, after ${...} / {URL} / $URL, or in an nginx location: not the ones a comment quotes
            written.update(re.findall(r"""(?:["'`}]|_URL|location\s+[=~^*]*\s*)(/(?:server|machine|printer|access)/[^\s"'`?#$&)\\,;|]*)""", text))
            rpc.update(re.findall(r"""(?:method["']?\s*:\s*|\.call\(\s*|_send\(\s*)["']((?:server|machine|printer|access)\.[a-z0-9_.]+)["']""", text))
unknown = sorted(c for c in written if not real_entries(c))
ok("... and every Moonraker address the dashboard, the backend, the notifier and the scripts write", not unknown, unknown)


def rpc_names(path, methods):
    """The websocket names of an HTTP address: dots for slashes; several request types: get_, post_, delete_ before the last part."""
    parts = path.strip("/").split("/")
    if len(methods) == 1 or path.startswith("/printer/"):   # Klipper's webhooks have one name whatever the method
        return {".".join(parts)}
    return {".".join(parts[:-1] + [m.lower() + "_" + parts[-1]]) for m in methods}


names = set().union(*(rpc_names(p, ms) for p, ms in real.items()))
ok("... and every websocket method they call", rpc and not rpc - names, sorted(rpc - names))

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
