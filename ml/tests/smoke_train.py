"""The whole chain of the local model on synthetic pictures, with PyTorch (the CI's «Local model» job): the list of
pictures, a short training from nothing, the export checked against OpenCV, the measurement on a KlippEye data folder.
It does not say the model is good (a few minutes on drawings), only that every step works, fits the next and learns."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "backend"))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import datasets  # noqa: E402
import evaluate  # noqa: E402
import local_model  # noqa: E402
import synthetic  # noqa: E402
import train  # noqa: E402

root = tempfile.mkdtemp(prefix="ke-ml-smoke-")
paths = synthetic.make(root, n=80)
work, out = os.path.join(root, "work"), os.path.join(root, "model")
assert datasets.main(["--yolo", paths["yolo"], "--folders", paths["sorted"], "--klippeye", paths["klippeye"], "--out", work,
                      "--hard-cases", "0.3", "--mine", os.path.join(HERE, "..", "..", "models", "base")]) == 0
code = train.main(["--manifest", os.path.join(work, "manifest.csv"), "--out", out, "--epochs", "30", "--size", "96", "--batch", "16",
                   "--workers", "0", "--no-pretrained", "--lr", "3e-3"])
assert code == 0, "train.py: %s (2: OpenCV answers differently from PyTorch)" % code
info = json.load(open(os.path.join(out, "model.json")))
assert info["format"] == 1 and info["size"] == 96 and 0.3 <= info["threshold"] <= 0.99 and info["embedding"] == 1024, info
# 1.130: the scores made honest (the temperature inside the model), the threshold within the false alarms wanted
cal = info["measured"]["calibration_error"]
# (the calibration error itself is not compared: on these 50 pictures one picture moves it by 2 points)
assert info["temperature"] > 0 and 0 <= cal["before"] <= 100 and 0 <= cal["after"] <= 100, cal
_rng = np.random.default_rng(3)   # what the temperature promises: less log-loss, here on scores far too sure of themselves
_labels = (_rng.random(400) < 0.5).astype(float)
_logits = (_labels * 2 - 1) * 6 + _rng.normal(0, 5, 400)


def _log_loss(t):
    p = np.clip(1 / (1 + np.exp(-_logits / t)), 1e-7, 1 - 1e-7)
    return -np.mean(_labels * np.log(p) + (1 - _labels) * np.log(1 - p))


_t = train.fit_temperature(_logits, _labels)
assert _t > 1 and _log_loss(_t) < _log_loss(1.0), (_t, _log_loss(_t), _log_loss(1.0))
assert "false_alarm_rate" in info["measured"], info["measured"]
assert info["levels"]["doubt"] < info["levels"]["sure"] == round(info["threshold"] * 100), info["levels"]
assert train.levels_for(0.86) == {"doubt": 75, "sure": 86} and train.levels_for(0.3) == {"doubt": 20, "sure": 30}
assert abs(train.fit_temperature([4.0, -4.0, 4.0, -4.0], [1, 0, 0, 1]) - 8.0) < 0.5   # always half wrong: as unsure as can be
print("calibration:", cal, "threshold", info["threshold"])
# 1.134: a run cut after its last epoch resumes from the checkpoint and only finishes (no epoch trained again)
ckpt, out2 = os.path.join(root, "ckpt.pt"), os.path.join(root, "model-resumed")
small = ["--manifest", os.path.join(work, "manifest.csv"), "--epochs", "2", "--size", "64", "--batch", "16", "--workers", "0",
         "--no-pretrained", "--checkpoint", ckpt]
assert train.main(small + ["--out", os.path.join(root, "model-cut")]) == 0 and os.path.exists(ckpt)
import contextlib, io  # noqa: E401,E402
said = io.StringIO()
with contextlib.redirect_stdout(said):
    assert train.main(small + ["--out", out2]) == 0
assert "resuming after epoch 2/2" in said.getvalue() and "epoch 1/2" not in said.getvalue(), said.getvalue()
assert os.path.exists(os.path.join(out2, "model.onnx"))
assert b"\x22\x0bHardSigmoid" not in open(os.path.join(out2, "model.onnx"), "rb").read()   # 1.201.12: no such node, Debian 11's OpenCV has none
# 1.201.12: onnx_tidy.portable relabels to opset 10 only what it rewrote, and only what means the same there
import onnx  # noqa: E402
import onnx_tidy  # noqa: E402
from onnx import TensorProto, helper  # noqa: E402


def _tiny(*ops):
    nodes = [helper.make_node(op, ["x%d" % i], ["x%d" % (i + 1)], **({"alpha": 1 / 6, "beta": 0.5} if op == "HardSigmoid" else {})) for i, op in enumerate(ops)]
    ends = [[helper.make_tensor_value_info("x%d" % i, TensorProto.FLOAT, [1, 4])] for i in (0, len(ops))]
    onnx.save(helper.make_model(helper.make_graph(nodes, "t", *ends), opset_imports=[helper.make_opsetid("", 13)]), os.path.join(root, "tiny.onnx"))
    onnx_tidy.portable(os.path.join(root, "tiny.onnx"), os.path.join(root, "tiny-out.onnx"))
    return onnx.load(os.path.join(root, "tiny-out.onnx")).opset_import[0].version


assert _tiny("Softmax") == 13, "a model without HardSigmoid keeps its opset"
try:
    _tiny("HardSigmoid", "Softmax")
    raise AssertionError("a Softmax was relabelled to opset 10")
except ValueError:
    pass
assert _tiny("HardSigmoid") == 10
model = local_model.load(out, cv2, np)
score, embedding = model.predict(cv2.imread(os.path.join(paths["klippeye"], "recordings", "20261101-100000-good", "000001.jpg")))
assert 0.0 <= score <= 1.0 and embedding.shape == (1024,), (score, embedding.shape)
report = os.path.join(root, "report.json")
assert evaluate.main(["--model", out, "--data", paths["klippeye"], "--json", report]) == 0
data = json.load(open(report))["other"]   # 1.198.19: these ids are not kept out
assert len(data["prints"]) == 3 and len(data["table"]) >= 6, data["table"]
bad = [p for p in data["prints"] if p["id"].endswith("bad")][0]
good = [p for p in data["prints"] if p["id"].endswith("good")][0]
late = np.mean([s for t, s in bad["scored"][-20:]])
fine = np.mean([s for t, s in good["scored"]])
print("mean score: failed part %.3f, fine print %.3f" % (late, fine))
assert late > fine + 0.1, "even on drawings the model should tell a tangle from a tidy bed"
print("OK: the local model's chain works")
