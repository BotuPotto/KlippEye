"""What every part of the backend tests needs: paths, check(), load_brain(), the fakes.

The parts (test_*.py) start with `from brain import *`; test_backend.py runs them all.
The detector tests use the real OpenCV with synthetic pictures: a white square that appears / disappears at the edge of
the watched area makes a "movement" of a known size, so each threshold can be checked against what it should do.
--quick (passed on by test_backend.py) skips the two slow runs (the comparison with the first detector's results at the real 3 s rhythm).
"""
import importlib.util
import inspect
import json
import socket
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
import subprocess
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stubs"))
import fakes  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))   # the repository
NEW_BRAIN = os.path.join(ROOT, "backend", "klippeye_backend.py")
sys.path.insert(0, os.path.join(ROOT, "backend"))   # the pure parts of the backend (ai_verdict.py, ...) are read as they are
QUICK = "--quick" in sys.argv

passed, failed = 0, 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print("  PASS  " + name)
    else:
        failed += 1
        print("  FAIL  " + name + ("   -> " + str(detail) if detail != "" else ""))


_modules = []


def set_cookie(client, key, value):
    """1.198.20: Werkzeug 2.2 (the Raspberry's) wants the server name first, Werkzeug 3 does not."""
    if "server_name" in inspect.signature(client.set_cookie).parameters:
        client.set_cookie("localhost", key, value)
    else:
        client.set_cookie(key, value)


def delete_cookie(client, key):
    if "server_name" in inspect.signature(client.delete_cookie).parameters:
        client.delete_cookie("localhost", key)
    else:
        client.delete_cookie(key)


def _raises(fn):
    """The exception `fn()` raises (None when it raises none)."""
    try:
        fn()
    except Exception as error:
        return error
    return None


def copy_backend(folder):
    """1.198.23: the service and its parts (backend/*.py) into `folder`/backend, where a test wants them beside no VERSION file."""
    os.makedirs(os.path.join(folder, "backend"), exist_ok=True)
    for name in os.listdir(os.path.dirname(NEW_BRAIN)):
        if name.endswith(".py"):
            shutil.copy(os.path.join(os.path.dirname(NEW_BRAIN), name), os.path.join(folder, "backend", name))


def load_brain(path, data_dir, fake=None, brain_json=None, name=None):
    """Imports a fresh copy of the Brain with its own data folder (and optionally a prepared monitor.json)."""
    os.makedirs(data_dir, exist_ok=True)
    if brain_json is not None:
        with open(os.path.join(data_dir, "monitor.json"), "w", encoding="utf-8") as f:
            json.dump(brain_json, f)
    os.environ["KLIPPEYE_DATA"] = data_dir
    modname = name or "brain_%d" % len(_modules)
    spec = importlib.util.spec_from_file_location(modname, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[modname] = module
    spec.loader.exec_module(module)
    _modules.append(module)
    if fake is not None:
        module.MOONRAKER_URL = fake.url
        module.CAMERA_NGINX_URL = fake.url + "/webcam"
    return module


def stop_all():
    for module in _modules:
        try:
            module.monitor.detector.stop()
        except Exception:
            pass


def wait_for(predicate, seconds, step=0.2):
    end = time.time() + seconds
    while time.time() < end:
        if predicate():
            return True
        time.sleep(step)
    return predicate()


def tmp():
    return tempfile.mkdtemp(prefix="brain_test_")



# Used by several parts: one fake Moonraker and camera per part (closed by finish()), and the helpers that build the
# detector's pictures and a Brain with the AI answering through a fake post.
fake = fakes.Fake()
BLOB = (230, 160, 100, 100)


EDGE = (230, 160, 100, 100)  # inside the outer band, top left of the area
CENTER = (500, 330, 100, 100)  # in the middle of the area: not suspicious
OUTSIDE = (20, 20, 100, 100)  # outside the watched area


def blink(rect, n, base=100):
    """n pictures alternating "white square" / "nothing": each comparison sees the square appear or vanish."""
    on, off = fakes.jpeg(fakes.frame(rect)), fakes.jpeg(fakes.frame())
    return [on if i % 2 == 0 else off for i in range(n)]


class _Quota:
    ok = False
    status_code = 429
    headers = {}
    text = "Rate limit reached on tokens per day (TPD): Limit 200000, Used 199000. Please try again in 20m40.2s."

    def json(self):
        return {"error": {"message": self.text}}


def fresh_ai(post):
    dd = tmp()
    b_ai = load_brain(NEW_BRAIN, dd, fake, brain_json={"values": {"enabled": False}})
    b_ai.requests.post = post
    b_ai.AI_CONFIG_PATH = os.path.join(dd, "ai.json")
    json.dump({"keys": {"groq": "k" * 30}}, open(b_ai.AI_CONFIG_PATH, "w"))
    cur = os.path.join(dd, "a.jpg")
    open(cur, "wb").write(fakes.jpeg(fakes.frame(BLOB)))
    b_ai.monitor.detector.last_ai_call = 0
    b_ai.monitor.AI_CONFIRM_DELAY_S = 0  # 1.102: the second look of a stop, at once in the tests
    return b_ai, cur


def ai_look(failing, kind="tangle", seen="", url=""):
    """A service's answer to the monitor's question (1.207.0): the chat services' JSON, or Gemini Decision's probabilities."""
    if url.endswith("/decisions"):
        body = {"answers": {"failing": {"noul": failing / 100.0}, "kind": {"probabilities": {kind: 0.9, "unclear": 0.1}}}}
    else:
        body = {"choices": [{"message": {"content": json.dumps({"seen": seen, "kind": kind, "failing": failing})}}]}

    class R:
        ok = True
        status_code = 200
        text = json.dumps(body)

        def json(self):
            return body
    return R()


FAILING = {"CONTINUE": 5, "PAUSE": 80, "CANCEL": 95}   # the probability each action comes from, with the minimum of the factory (70%)


def _chain_post(plan):
    """plan: {base url part: [answers]}: "429" (daily limit), "500", "down", or an action."""
    calls = []

    def _post(url, headers=None, json=None, timeout=None):
        who = "gemini" if "googleapis" in url else "groq"
        answers = plan[who]
        answer = answers[min(sum(1 for c in calls if c == who), len(answers) - 1)]
        calls.append(who)
        if answer == "down":
            raise __import__("requests").ConnectionError("no route")
        if answer in ("429", "500"):
            r = _Quota()
            r.status_code = int(answer)
            return r
        if answer == "html":   # 1.149.0: a 200 that is a web page, not JSON at all

            class H:
                ok = True
                status_code = 200
                text = "<html>gateway</html>"

                def json(self_inner):
                    raise ValueError("Expecting value: line 1 column 1 (char 0)")
            return H()
        if answer == "junk":   # 1.124: an answer that is not the JSON asked for

            class J:
                ok = True
                status_code = 200
                text = ""

                def json(self_inner):
                    return {"choices": [{"message": {"content": "I cannot tell from this picture."}}]}
            return J()

        return ai_look(FAILING[answer], "fine" if answer == "CONTINUE" else "tangle", who, url)
    return _post, calls


def _two_services(post, second_opinion=True):
    b, c = fresh_ai(post)
    json.dump({"version": 2, "keys": {"groq": "g" * 30, "gemini": "AIza" + "x" * 30}, "monitor": {"provider": "groq", "model": ""},
               "logs": {"provider": "groq", "model": ""}, "monitor_backups": [{"provider": "gemini", "model": ""}], "second_opinion": second_opinion},
              open(b.AI_CONFIG_PATH, "w"))
    b.monitor.detector._ai_picture = lambda suffix, _c=c: _c
    b.monitor.detector._local_on_file = lambda path: None   # 1.124: no local opinion of the new picture unless a test gives one
    b.moonraker_status = lambda query, timeout=3: {"print_stats": {"state": "printing", "filename": "x.gcode"}}
    return b, c


def finish():
    """Stops what the parts started and ends with the totals (exit 1 on a failure)."""
    stop_all()
    fake.close()
    print("\n%d PASS, %d FAIL" % (passed, failed))
    sys.stdout.flush()   # os._exit skips the flush
    os._exit(1 if failed else 0)   # a thread still inside OpenCV when Python closes aborts the process («terminate called», Python 3.9)


# `from brain import *` also hands over the underscore names and the modules (but not the counters)
__all__ = [n for n in dir() if not n.startswith("__") and n not in ("passed", "failed")]
