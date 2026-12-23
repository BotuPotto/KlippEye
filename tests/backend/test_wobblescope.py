"""Release 1.182.0: backend/wobblescope.py and /api/wobblescope/*: the narrow proxy to Wobblescope (port 7140) and a saved
result turned into the input shaper chart's lists. A fake Wobblescope on a local port; no network."""
import importlib.util
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, os.path.join(ROOT, "backend"))
os.environ["KLIPPEYE_DATA"] = tempfile.mkdtemp(prefix="wobble_")
spec = importlib.util.spec_from_file_location("kb", os.path.join(ROOT, "backend", "klippeye_backend.py"))
kb = importlib.util.module_from_spec(spec)
sys.modules["kb"] = kb
spec.loader.exec_module(kb)
import access  # noqa: E402
import wobblescope as wb  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:400]) if (extra != "" and not cond) else ""), flush=True)


# shortcut: the fixture is written from Wobblescope's Rust types (ResultDetail, ResultRecord v3, Recommendation), not from a real
# reply; replace it with a reply of GET /api/results/<id> from the owner's Pi when he sends one.
with open(os.path.join(HERE, "fixtures", "wobblescope_result.json"), encoding="utf-8") as handle:
    RECORD = json.load(handle)["record"]

data = wb.to_shaper_data(RECORD, "x", 0)
check("1.182.0: the PSD lists of the chip's first dataset, up to 200 Hz", data["freq"][:3] == [0.0, 5.0, 10.0] and len(data["freq"]) == 21 and set(data["psd"]) == {"x", "y", "z", "sum"} and data["psd"]["sum"][10] == max(data["psd"]["sum"]) and data["axis"] == "x" and data["chip"] == "adxl345", data["freq"])
check("1.182.0: the shapers of recommendation.all with their figures and a response on the PSD's frequencies",
      [one["name"] for one in data["shapers"]] == ["zv", "mzv", "ei"] and data["shapers"][1]["freq"] == 50.2 and data["shapers"][1]["vibrs"] == 0.031 and data["shapers"][1]["vibrations"] == 3.1
      and data["shapers"][1]["smoothing"] == 0.062 and data["shapers"][1]["max_accel"] == 6400 and all(len(one["response"]) == len(data["freq"]) for one in data["shapers"]), data["shapers"][1])
check("1.182.0: best is the recommended shaper, for_performance the performance one", data["recommended"] == "mzv" and data["performance"] == "zv", (data["recommended"], data["performance"]))
check("1.182.0: the damping ratio the fit used, and the peaks and bands the chart draws", data["damping"] == 0.07 and data["resonance"]["damping"] == 0.07 and data["peaks"] and data["peaks"][0]["freq"] == 50.0 and data["bands"]["warning"] > data["bands"]["relax"] > 0, data["peaks"])
short = json.loads(json.dumps(RECORD))
short["axes"][0]["analysis"]["per_chip"][0]["recommendation"]["settings"].pop("damping_ratio")
check("1.182.0: without the effective damping, the fit_params one", wb.to_shaper_data(short, "x", 0)["damping"] == 0.07)
check("1.182.0: the axes and chips of a result", wb.layout(RECORD) == {"x": ["adxl345"]})
for axis, chip in (("y", 0), ("x", 1), ("x", -1)):
    try:
        wb.to_shaper_data(RECORD, axis, chip)
        failed = False
    except ValueError:
        failed = True
    check("1.182.0: no such axis or chip (%s, %d): ValueError" % (axis, chip), failed)

check("1.182.0: the calls the card needs are allowed", all(wb.allowed(m, p) for m, p in (("GET", "status"), ("GET", "chips"), ("GET", "results"), ("GET", "results/abc-1"), ("GET", "sessions/inputshaper-1"), ("POST", "tests"), ("POST", "tests/inputshaper-1/emergency-stop"))))
check("1.182.0: anything else is not: DELETE, settings, storage, the printer, imports, a path going up",
      not any(wb.allowed(m, p) for m, p in (("DELETE", "results/abc"), ("DELETE", "sessions/abc"), ("GET", "settings"), ("GET", "storage"), ("POST", "printer/emergency-stop"), ("POST", "printer/home"), ("POST", "imports"),
                                            ("PUT", "sessions/abc/name"), ("PATCH", "sessions/abc"), ("GET", "results/../settings"), ("GET", "results/abc/samples/0/0"), ("POST", "tests/abc/emergency-stop/x"), ("POST", "axes-map"), ("GET", ""))))

# a fake Wobblescope
SEEN = []
SESSIONS = {"inputshaper-1": {"summary": {"id": "inputshaper-1", "outcome": "Complete"}, "meta": {}}}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        SEEN.append(("GET", self.path))
        path = self.path[len("/api/"):]
        if path == "status":
            self.reply(200, {"version": "0.4.1"})
        elif path == "chips":
            self.reply(403, {"error": "untrusted_client", "message": "this address is not in trusted_clients"})
        elif path.startswith("sessions/") and path[9:] in SESSIONS:
            self.reply(200, SESSIONS[path[9:]])
        else:
            self.reply(404, {"error": "not_found", "message": "no such session"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        SEEN.append(("POST", self.path, json.loads(self.rfile.read(length) or b"null")))
        self.reply(202, {"id": "inputshaper-2"})


server = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
wb.BASE = "http://127.0.0.1:%d/api/" % server.server_port
client = kb.app.test_client()

answer = client.get("/api/wobblescope/status")
check("1.182.0: a GET status is forwarded", answer.status_code == 200 and answer.get_json() == {"version": "0.4.1"} and SEEN[-1] == ("GET", "/api/status"), answer.get_data())
answer = client.post("/api/wobblescope/tests", json={"chips": ["adxl345"], "kind": "axes", "axes": ["x"], "mode": "sweep", "overrides": {}})
check("1.182.0: a POST tests is forwarded with its body, the 202 and the id come back", answer.status_code == 202 and answer.get_json() == {"id": "inputshaper-2"} and SEEN[-1][2]["axes"] == ["x"], answer.get_data())
answer = client.get("/api/wobblescope/sessions/inputshaper-9")
check("1.182.0: a session not sealed yet is the plugin's 404 with its message as the error", answer.status_code == 404 and answer.get_json() == {"error": "no such session"}, answer.get_data())
check("1.182.0: a sealed session comes back whole", client.get("/api/wobblescope/sessions/inputshaper-1").get_json()["summary"]["outcome"] == "Complete")
before = len(SEEN)
refused = [client.delete("/api/wobblescope/results/abc"), client.get("/api/wobblescope/settings"), client.post("/api/wobblescope/printer/home"), client.put("/api/wobblescope/sessions/x/name")]
check("1.182.0: DELETE, GET settings, the printer's calls are 404 and never reach Wobblescope", [r.status_code for r in refused] == [404] * 4 and len(SEEN) == before, [r.status_code for r in refused])
answer = client.get("/api/wobblescope/chips")
check("1.182.0: a 403 from Wobblescope (Moonraker's trusted clients) is a 502 with a reason", answer.status_code == 502 and "refused" in answer.get_json()["error"], answer.get_data())
server.shutdown()
server.server_close()
answer = client.get("/api/wobblescope/status")
check("1.182.0: a service that is down is a 502 with a reason", answer.status_code == 502 and "not reachable" in answer.get_json()["error"], answer.get_data())

# a start that is slow is not a start that failed: the printer may already shake
import socket as _socket
mute = _socket.socket()
mute.bind(("127.0.0.1", 0))
mute.listen(1)  # accepts the connection and never answers
wb.BASE = "http://127.0.0.1:%d/api/" % mute.getsockname()[1]
wb.START_TIMEOUT, wb.TIMEOUT = 0.5, 0.5
answer = client.post("/api/wobblescope/tests", data=b"{}", content_type="application/json")
check("1.182.0: a start that times out is a 504 marked maybe_started, not 'not reachable'", answer.status_code == 504 and answer.get_json().get("maybe_started") is True and "may have started" in answer.get_json()["error"], answer.get_data())
# 1.201.12: red on Python 3.9 only (Debian 11), where socket.timeout is not TimeoutError: CI runs it there
check("1.201.12: a late Wobblescope reads «did not answer in time», on Python 3.9 too", "did not answer in time" in client.post("/api/wobblescope/tests", data=b"{}", content_type="application/json").get_json()["error"])
answer = client.get("/api/wobblescope/chips")
check("1.182.0: a read that times out stays the plain 502", answer.status_code == 502 and "not reachable" in answer.get_json()["error"], answer.get_data())
answer = client.post("/api/wobblescope/tests/abc/emergency-stop", data=b"{}", content_type="application/json")
check("1.184.1: an emergency stop that times out is not reported as a test that may have started", answer.status_code == 502 and "may have started" not in answer.get_json()["error"], answer.get_data())
mute.close()

# a guest looks, never commands (the guard calls access.guest_may before any route)
check("1.182.0: a guest may read what Wobblescope has, never POST a test or its stop",
      access.guest_may("GET", "/api/wobblescope/results") and access.guest_may("GET", "/api/wobblescope_result/abc", {"axis": "x"}) and not access.guest_may("POST", "/api/wobblescope/tests")
      and not access.guest_may("POST", "/api/wobblescope/tests/abc/emergency-stop") and not access.guest_may("DELETE", "/api/wobblescope/results/abc"))

# a saved result as the chart reads it
SAVED = {"record": RECORD, "meta": {}}
wb.call = lambda method, path, body=None: (200, SAVED) if path == "results/abc" else (404, {"error": "not_found", "message": "no such result"})
answer = client.get("/api/wobblescope_result/abc?axis=x&chip=0")
check("1.182.0: /api/wobblescope_result: the layout and the chart's lists", answer.status_code == 200 and answer.get_json()["layout"] == {"x": ["adxl345"]} and answer.get_json()["data"]["recommended"] == "mzv", answer.get_data())
answer = client.get("/api/wobblescope_result/abc")
check("1.182.0: without an axis, the first axis of the result and chip 0", answer.get_json()["data"]["axis"] == "x" and answer.get_json()["data"]["chip"] == "adxl345", answer.get_data())
check("1.182.0: an axis the result does not have is a 400, a result that is not there its 404",
      client.get("/api/wobblescope_result/abc?axis=y").status_code == 400 and client.get("/api/wobblescope_result/zzz").status_code == 404)

print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
sys.exit(1 if FAILS else 0)
