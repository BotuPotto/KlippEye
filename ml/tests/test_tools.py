"""The local model's tools without PyTorch (runs everywhere: tests/run_all.sh): the YOLO class names, the pictures each
source gives with their labels, the split by group, the alarms counted by ml/evaluate.py, backend/local_model.py with a
missing or broken model."""
import base64
import csv
import json
import math
import os
import random
import re
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "backend"))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import datasets  # noqa: E402
import evaluate  # noqa: E402
import hard_cases  # noqa: E402
import local_model  # noqa: E402
import synthetic  # noqa: E402
import try_decision  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:400]) if not cond and extra != "" else ""))


root = tempfile.mkdtemp(prefix="ke-ml-")
paths = synthetic.make(root)

check("data.yaml names: a list on one line", datasets._yaml_names("names: ['spaghetti', \"print\"]\n") == ["spaghetti", "print"])
check("... a list on lines, a mapping", datasets._yaml_names("names:\n  - a\n  - b\nnc: 2\n") == ["a", "b"] and datasets._yaml_names("names:\n  0: x\n  1: y\n") == ["x", "y"])
check("... a list on lines not indented, as Roboflow writes it (the next key ends it)",
      datasets._yaml_names("names:\n- spaghetti\n- stringing\n- zits\nnc: 3\nroboflow:\n  workspace: x\n") == ["spaghetti", "stringing", "zits"])

rows = datasets.from_yolo(paths["yolo"], os.path.join(root, "work"), set(), False, cv2)
fails = [r for r in rows if r[1] == 1 and r[3] == "yolo"]
crops = [r for r in rows if r[3] == "yolo-crop"]
background = [r for r in rows if r[3] == "yolo-bg"]
check("YOLO: a photo with a small spaghetti box: its box cut out (not kept whole); one with only a «print» box is a fine print",
      len(fails) == 0 and len(crops) == 30 and all(os.path.isfile(r[0]) for r in crops) and len([r for r in rows if r[1] == 0 and r[3] == "yolo"]) == 30, (len(fails), len(crops), len(rows)))
check("... pieces of the failed photos away from every box: fine examples at the same scale",
      0 < len(background) <= 30 * datasets.BACKGROUND_CROPS and all(r[1] == 0 and os.path.isfile(r[0]) for r in background), len(background))
check("... Roboflow's copies of one photo share a group", all(r[2].startswith("yolo:photo") and ".rf." not in r[2] for r in rows))
every = datasets.from_yolo(paths["yolo"], os.path.join(root, "w2"), {"print"}, False, cv2)
check("... --fail-classes print: every photo has a failure cut out, none is a whole fine print",
      len({r[2] for r in every if r[3] == "yolo-crop"}) == len({r[2] for r in every}) and not [r for r in every if r[3] == "yolo" and r[1] == 0])
big = os.path.join(root, "big")
os.makedirs(os.path.join(big, "train", "images")); os.makedirs(os.path.join(big, "train", "labels"))
open(os.path.join(big, "data.yaml"), "w").write("names:\n- spaghetti\nnc: 1\n")
cv2.imwrite(os.path.join(big, "train", "images", "b.jpg"), synthetic.picture(True, __import__("random").Random(1))[0])
open(os.path.join(big, "train", "labels", "b.txt"), "w").write("0 0.5 0.5 0.6 0.6\n")
check("... a failure covering much of the photo: the photo is kept whole too",
      [r[3] for r in datasets.from_yolo(big, os.path.join(root, "w4"), set(), False, cv2) if r[1] == 1].count("yolo") == 1)
many = [("p%d" % i, i % 2, "g%d" % (i // 3), "x") for i in range(30)]
kept = datasets.cap_groups(many, 10, 7)
check("a cap per collection: whole groups, about the cap", 10 <= len(kept) < 13 and all(len([r for r in kept if r[2] == g]) == 3 for g in {r[2] for r in kept}), len(kept))
kinds = {n: datasets.kind_of(n) for n in ("spaghetti", "Spagetti", "failure", "detached", "layer_shift", "Warping", "blob", "defect", "error", "stringing",
                                         "zits", "under_extrusion", "nozzle", "Print", "part", "good", "normal", "extruder", "weird")}
check("class names: failures, defects of quality (left out), a normal print / the printer's parts",
      [n for n, k in kinds.items() if k == 1] == ["spaghetti", "Spagetti", "failure", "detached", "layer_shift", "Warping", "blob", "defect", "error", "weird"]
      and [n for n, k in kinds.items() if k is None] == ["stringing", "zits", "under_extrusion"], kinds)
cls_root = os.path.join(root, "cls")
for split, cls, n in (("train", "good", 4), ("train", "spaghetti", 3), ("valid", "stringing", 2), ("valid", "Normal", 1)):
    os.makedirs(os.path.join(cls_root, split, cls), exist_ok=True)
    for i in range(n):
        cv2.imwrite(os.path.join(cls_root, split, cls, "%s%d_jpg.rf.%d.jpg" % (cls, i, i)), synthetic.picture(False, __import__("random").Random(i))[0])
rows = datasets.from_classes(cls_root)
check("class folders: good / Normal fine, spaghetti failed, stringing left out", sorted((r[1]) for r in rows) == [0] * 5 + [1] * 3, [(r[0][-20:], r[1]) for r in rows])
auto_root = os.path.join(root, "auto")
os.makedirs(auto_root)
os.symlink(paths["yolo"], os.path.join(auto_root, "a__yolo"))
os.symlink(cls_root, os.path.join(auto_root, "b__cls"))
rows = datasets.from_auto(auto_root, os.path.join(root, "w3"), set(), False, cv2)
check("--auto: each downloaded dataset read as what it is (YOLO, class folders)", {r[3] for r in rows} == {"yolo", "yolo-crop", "yolo-bg", "classes"}, {r[3] for r in rows})
pasted = hard_cases.paste(rows, os.path.join(root, "pasted"), 1.0, cv2, np)
_target_groups = {r[2] for r in rows if r[1] == 0 and r[3] not in ("yolo-bg", "yolo-crop")}
check("1.134: paste: as many public failures (failed) as pieces of clean bed (fine), each in its target's group (1.198.19), the picture changed",
      pasted and sum(r[1] for r in pasted) * 2 == len(pasted) and {r[2] for r in pasted} <= _target_groups
      and all(cv2.imread(r[0]) is not None for r in pasted), [(r[1], r[3]) for r in pasted])

rows = datasets.from_folders(paths["sorted"])
check("folders: ok/ fine, fail/ failed", len([r for r in rows if r[1] == 0]) == 20 and len([r for r in rows if r[1] == 1]) == 20)

rows = datasets.from_klippeye(paths["klippeye"])
good = [r for r in rows if r[2] == "rec:20261101-100000-good"]
bad = [r for r in rows if r[2] == "rec:20261101-120000-bad"]
rev = [r for r in rows if r[2].startswith("rev:")]
check("KlippEye: a fine recording gives fine pictures (one in %d)" % datasets.OK_EVERY, len(good) == 15 and all(r[1] == 0 for r in good), len(good))
check("... a failed one: fine before its moment, failed from a minute after it, nothing in between",
      [r[1] for r in bad].count(0) == 8 and [r[1] for r in bad].count(1) == 25, ([r[1] for r in bad].count(0), [r[1] for r in bad].count(1)))
check("... a reviewed print: its pictures before the moment fine, from a minute after failed", [r[1] for r in rev] == [0] * 6 + [1] * 5, [r[1] for r in rev])

out = os.path.join(root, "work")
code = datasets.main(["--yolo", paths["yolo"], "--folders", paths["sorted"], "--klippeye", paths["klippeye"], "--out", out])
manifest = list(csv.DictReader(open(os.path.join(out, "manifest.csv"))))
groups = {}
for row in manifest:
    groups.setdefault(row["group"], set()).add(row["split"])
check("the manifest: every source, both kinds, a group never split between training and measuring",
      code == 0 and {r["source"] for r in manifest} == {"yolo", "yolo-crop", "yolo-bg", "folders", "klippeye"} and all(len(s) == 1 for s in groups.values())
      and {r["split"] for r in manifest} == {"train", "val"}, (code, len(manifest)))

check("alarms: over the threshold for N pictures in a row, then quiet for the cooldown",
      evaluate.alarms([(0, .9), (10, .9), (20, .2), (30, .95), (40, .95), (200, .99), (210, .99)], 0.8, 2, 120) == [10, 200]
      and evaluate.alarms([(0, .9), (10, .9)], 0.8, 1, 120) == [0])
_sure = [(t, .9) for t in range(0, 60, 5)]   # a picture every 5 s, all «sure»
check("1.132: monitor_asks: a look every 15 s, in the first minutes three sure looks in a row, then two; three doubtful ones",
      evaluate.monitor_asks(_sure, 75, 86, 15, 300, 120) == [30]
      and evaluate.monitor_asks([(t + 400, s) for t, s in _sure], 75, 86, 15, 0, 120) == [415]
      and evaluate.monitor_asks([(t, .8) for t in range(0, 60, 5)], 75, 86, 15, 0, 120) == [30]
      and evaluate.monitor_asks([(t, .8) for t in range(0, 60, 5)], 75, 86, 15, 300, 120) == [])
check("... the levels: model.json's, else as ml/train.py chooses them", evaluate.levels_of({"levels": {"doubt": 70, "sure": 88}}, .9) == (70, 88)
      and evaluate.levels_of({}, 0.86) == (75, 86))
prints = evaluate.labelled_prints.prints_of(paths["klippeye"])
check("evaluate: the labelled prints of a data folder (two recordings, one review)", sorted(p["kind"] for p in prints) == ["recording", "recording", "review"])
looks = [(t, 0.95 if 600 <= t < 615 else 0.2) for t in range(0, 1200, 15)]
check("1.135: ... with motion: a trigger is asked about only when the latest look is at least in doubt",
      evaluate.whole_asks(looks, [300, 605], 75, 86, None) == [605], evaluate.whole_asks(looks, [300, 605], 75, 86, None))
asks = evaluate.whole_asks([(t, 0.8) for t in range(0, 1800, 15)], [0, 300, 700], 75, 86, None)
check("... and after an ask on a fine print the online «fine» keeps the next ones away for 10 minutes",
      asks[0] == 0 and all(b - a >= 600 for a, b in zip(asks, asks[1:])) and len(asks) >= 2, asks)
asks = evaluate.whole_asks([(t, 0.8) for t in range(0, 1800, 15)], [0, 300, 700], 75, 86, 0)
check("... while once the print has failed only the usual rest", any(b - a < 600 for a, b in zip(asks, asks[1:])), asks)
check("1.135: ... a print both recorded and reviewed counted once, by its recording; a review alone kept",
      [p["id"] for p in evaluate.same_print_once([{"id": "r", "kind": "recording", "started": 1000}, {"id": "v", "kind": "review", "started": 1100},
                                                  {"id": "w", "kind": "review", "started": 5000}])] == ["r", "w"])

# 1.201.12: the shipped model reads on Debian 11 (OpenCV 4.5.1) too. The numbers are what the file of 1.135.0, which still
# had HardSigmoid, gave for the same four synthetic pictures: the logit, three numbers of the embedding and its sum / 1000
base = os.path.join(HERE, "..", "..", "models", "base")
check("1.201.12: models/base/model.onnx has no HardSigmoid node", b"\x22\x0bHardSigmoid" not in open(os.path.join(base, "model.onnx"), "rb").read())   # the op_type field; tensor names keep the word
shipped, rng, got = local_model.load(base, cv2, np), random.Random(3), []
for i in range(4):
    score, emb = shipped.predict(synthetic.picture(i % 2 == 0, rng)[0])
    got.append([math.log(score / (1 - score))] + ([float(emb[k]) for k in (100, 500, 1000)] + [float(emb.sum()) / 1000] if emb is not None else []))
were = [[10.36531, 0.0, 0.0, 0.0, 0.90909], [-0.72189, -0.02766, 0.49897, -0.23158, -0.15935],
        [10.37133, 0.0, 0.0, 0.0, 0.97429], [0.21531, -0.34065, -0.29514, 0.0, -0.13020]]
check("... and gives the same score and embedding as before the rewrite",
      all(len(g) == 5 and max(abs(a - b) for a, b in zip(g, w)) < 1e-4 for g, w in zip(got, were)), got)

check("local_model: no folder or no model.onnx: None (the monitor works without)", local_model.load("", cv2, np) is None and local_model.load(root, cv2, np) is None)
broken = os.path.join(root, "broken")
os.makedirs(broken)
open(os.path.join(broken, "model.onnx"), "wb").write(b"not a model")
open(os.path.join(broken, "model.json"), "w").write('{"format": 1, "size": 96}')
try:
    local_model.load(broken, cv2, np)
    raised = False
except local_model.ModelError:
    raised = True
check("... a broken model: ModelError (said, not a crash)", raised)
open(os.path.join(broken, "model.json"), "w").write('{"format": 9}')
try:
    local_model.load(broken, cv2, np)
    raised = False
except local_model.ModelError as error:
    raised = "format" in str(error)
check("... a model.json of another format: refused", raised)

# ---------------------------------------------------------------- 1.130: a model for every printer
import download  # noqa: E402

check("1.130: «Successful Print», «Normal print», «No defect» are fine; «Print Failure» failed",
      [datasets.kind_of(n) for n in ("Successful Print", "Normal print", "good_print", "No Defect", "Print Failure")] == [0, 0, 0, 0, 1],
      [datasets.kind_of(n) for n in ("Successful Print", "Normal print", "good_print", "No Defect", "Print Failure")])
check("pictures nobody labelled («Unlabeled», «background») are left out, not counted as failures",
      [datasets.kind_of(n) for n in ("Unlabeled", "background", "None")] == [None] * 3)
check("licences: CC BY 4.0, MIT, public domain shareable; ShareAlike, NonCommercial, private not",
      [download.licence_is_open(t) for t in ("CC BY 4.0", "MIT", "Public Domain")] == [True] * 3
      and not any(download.licence_is_open(t) for t in ("CC BY-SA 4.0", "CC BY-NC 4.0", "Private", "see the dataset's page", "")))
check("1.150.0: ... written with spaces, or with a remark, or ODbL, GPL, not found: not shareable either (an allow-list)",
      not any(download.licence_is_open(t) for t in ("CC BY NC 4.0", "CC BY SA 4.0", "CC BY ND 4.0", "CC BY 4.0 (non-commercial use only)", "ODbL v1.0", "GPL-3.0")))

# 1.150.0: download.py with a Roboflow that writes small folders: a licence that does not let the model be shared leaves
# the dataset out, a folder cut short is downloaded again
import types  # noqa: E402


def fake_roboflow(licences, made):
    class Version:
        def __init__(self, slug):
            self.slug = slug

        def download(self, fmt, location, overwrite):
            os.makedirs(location, exist_ok=True)
            made.append(self.slug)
            open(os.path.join(location, "README.roboflow.txt"), "w").write("License: %s\n" % licences[self.slug])

    class Project:
        type = "classification"

        def __init__(self, slug):
            self.slug = slug

        def versions(self):
            return [types.SimpleNamespace(version="proj/1")]

        def version(self, number):
            return Version(self.slug)

    class Workspace:
        def __init__(self, name):
            self.name = name

        def project(self, name):
            return Project(self.name + "/" + name)

    module = types.ModuleType("roboflow")
    module.Roboflow = lambda api_key: types.SimpleNamespace(workspace=Workspace)
    return module


licences = {"w/open": "CC BY 4.0", "w/spaced": "CC BY NC 4.0", "w/unknown": "", "w/cut": "CC BY 4.0"}
sources = os.path.join(root, "sources.json")
json.dump({"roboflow": sorted(licences)}, open(sources, "w"))
dl_out, made = os.path.join(root, "dl"), []
os.makedirs(os.path.join(dl_out, "w__cut"))
open(os.path.join(dl_out, "w__cut", "half.jpg"), "w").write("x")   # a download killed in the middle: no klippeye-source.json
sys.modules["roboflow"] = fake_roboflow(licences, made)
download.main(["--key", "k", "--sources", sources, "--out", dl_out])
check("1.150.0: download.py: a dataset with a licence that does not let the model be shared, or none found, is left out",
      sorted(d for d in os.listdir(dl_out) if os.path.isdir(os.path.join(dl_out, d))) == ["w__cut", "w__open"], sorted(os.listdir(dl_out)))
check("... a folder with no klippeye-source.json (a download cut short) is downloaded again, a finished one is not",
      "w/cut" in made and os.path.isfile(os.path.join(dl_out, "w__cut", "klippeye-source.json")), made)
made.clear()
download.main(["--key", "k", "--sources", sources, "--out", dl_out])
check("... and the second run downloads only what was left out", "w/open" not in made and "w/cut" not in made, made)
del sys.modules["roboflow"]

multi = os.path.join(root, "multi", "train")
os.makedirs(multi)
for i in range(5):
    cv2.imwrite(os.path.join(multi, "m%d_jpg.rf.%d.jpg" % (i, i)), np.full((40, 40, 3), 90, np.uint8))
with open(os.path.join(multi, "_classes.csv"), "w") as handle:
    handle.write("filename, Print Failure, Successful Print\n" + "".join("m%d_jpg.rf.%d.jpg,%d,%d\n" % (i, i, f, o) for i, (f, o) in enumerate([(1, 0), (0, 1), (0, 1), (0, 0), (1, 1)])))
rows = datasets.from_multiclass(os.path.join(root, "multi"))
check("multi-label (Roboflow «multiclass»): failure -> failed, only «Successful Print» -> fine, nothing -> left out, both -> failed",
      sorted(r[1] for r in rows) == [0, 0, 1, 1] and all(r[3] == "multiclass" for r in rows), [(os.path.basename(r[0]), r[1]) for r in rows])

# the Bambu timelapses: pictures taken from each video, a print whose end looks failed left out, failed.txt honoured
videos = []
for name, bad in (("printA", False), ("printB", False), ("printC", True)):
    path = os.path.join(root, "videos", "contributor", name + ".avi")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 10, (96, 64))
    for k in range(40):
        frame = np.full((64, 96, 3), 70 + k, np.uint8)
        if bad and k > 30:
            frame[:] = 255
        writer.write(frame)
    writer.release()
    videos.append(path)


class Judge:
    threshold = 0.5

    def predict(self, image):
        return (0.9 if image.mean() > 200 else 0.1), None


real_load = local_model.load
local_model.load = lambda folder, cv2_, np_: Judge()
data = os.path.join(root, "data")
# 1.198.19: the licence is the dataset card's own; the same timelapse found twice (train/ and originals/) counts once
twin = os.path.join(root, "videos2", "contributor", "printA.avi")
os.makedirs(os.path.dirname(twin), exist_ok=True)
shutil.copy(videos[0], twin)
check("1.198.19: Bambu: no licence on the dataset card, no pictures taken", download.bambu(data, root, 0.5, videos=videos + [twin]) is None
      and not os.path.exists(os.path.join(data, download.BAMBU_FOLDER, "frames")))
os.makedirs(os.path.join(data, download.BAMBU_FOLDER, "source"))
open(os.path.join(data, download.BAMBU_FOLDER, "source", "README.md"), "w").write("---\nlicense: cc-by-4.0\n---\n")
line = download.bambu(data, root, 0.5, videos=videos + [twin])
local_model.load = real_load
check("1.198.19: ... read from the card, a timelapse found twice counted once", line and "cc-by-4.0" in line and "2 prints" in line, line)
given = []
real_bambu = download.bambu
download.bambu = lambda out, model_dir, doubt, videos=None: given.append(model_dir) or "line"
download.main(["--bambu-only", "--out", os.path.join(root, "nomodel")])
download.bambu = real_bambu
check("1.198.19: download.py --bambu scores nothing with a model unless --model is given", given == [""], given)
frames = os.path.join(data, download.BAMBU_FOLDER, "frames")
kept = sorted(os.listdir(frames))
check("Bambu: %d pictures from each timelapse, the last one kept apart to look at, a print whose end looks failed left out" % download.BAMBU_FRAMES,
      len(kept) == 2 and all(len(os.listdir(os.path.join(frames, k))) == download.BAMBU_FRAMES for k in kept)
      and len(os.listdir(os.path.join(data, download.BAMBU_FOLDER, "last-pictures"))) == 3 and "printC" in open(os.path.join(data, download.BAMBU_FOLDER, "doubtful.txt")).read()
      and line and "cc-by-4.0" in line, (kept, line))
with open(os.path.join(data, download.BAMBU_FOLDER, "failed.txt"), "a") as handle:
    handle.write(kept[0] + "\n")
rows = datasets.from_auto(data, os.path.join(root, "work2"), set(), False, cv2)
check("... read by --auto as prints going well (fine), one group per print, the ones in failed.txt left out",
      rows and all(r[3] == "frames" for r in rows) and {r[2] for r in rows if r[1] == 0} == {"frames:" + kept[1]}, {r[2] for r in rows})
check("1.135: ... a print in failed.txt gives its last picture as a failure",
      [(os.path.basename(r[0]), r[2]) for r in rows if r[1] == 1] == [(kept[0] + ".jpg", "frames:" + kept[0])], [r for r in rows if r[1] == 1])

# the look-alikes
fine_rows = [(p, 0, "g%d" % i, "folders") for i, p in enumerate(sorted(datasets.images_in(os.path.join(paths["sorted"], "mine", "ok"))))]
failed_rows = [(p, 1, "f%d" % i, "folders") for i, p in enumerate(sorted(datasets.images_in(os.path.join(paths["sorted"], "mine", "fail"))))]
drawn = hard_cases.make(fine_rows + failed_rows, os.path.join(root, "hard"), 0.5, cv2, np)
on_fine = [r for r in drawn if r[1] == 0]
on_failed = [r for r in drawn if r[1] == 1]
check("look-alikes: drawn on half the fine pictures (fine) and on a few failed ones (still failed), every kind, the group of their picture",
      len(on_fine) == len(fine_rows) // 2 and 0 < len(on_failed) <= len(on_fine) * 0.2 + 1 and {r[3] for r in drawn} == {"hard-" + k for k in hard_cases.KINDS}
      and {r[2] for r in on_fine} <= {r[2] for r in fine_rows}, (len(on_fine), len(on_failed), {r[3] for r in drawn}))
first = cv2.imread(fine_rows[0][0])
changed = [float(np.mean(cv2.absdiff(hard_cases.draw(first, k, "s", cv2, np), first))) for k in hard_cases.KINDS]
check("... each kind changes the picture, a little (a detail, not a new picture)", all(0.05 < c < 25 for c in changed), changed)
check("... the same seed draws the same", np.array_equal(hard_cases.draw(first, "strand", "s", cv2, np), hard_cases.draw(first, "strand", "s", cv2, np)))

out = os.path.join(root, "work3")
code = datasets.main(["--folders", paths["sorted"], "--hard-cases", "0.3", "--mine", os.path.join(HERE, "..", "..", "models", "base"), "--out", out])
manifest = list(csv.DictReader(open(os.path.join(out, "manifest.csv"))))
check("datasets.py --hard-cases --mine: look-alikes in the list, a weight per picture (fine pictures the model doubts weigh more)",
      code == 0 and any(r["source"].startswith("hard-") for r in manifest) and all(r["weight"] in ("1", "2", "3") for r in manifest), (code, manifest[:2]))

# 1.150.0: the prints kept for measuring never reach the training list
def judged(folder, kind, sid, started, outcome="ok"):
    where = os.path.join(folder, "recordings" if kind == "recording" else "reviews", sid)
    os.makedirs(where, exist_ok=True)
    frames = [{"n": k, "t": started + k * 60} for k in range(1, 9)]
    for f in frames:
        cv2.imwrite(os.path.join(where, ("%06d.jpg" if kind == "recording" else "%04d.jpg") % f["n"]), np.zeros((20, 20, 3), np.uint8))
    label = {"outcome": outcome, "failed_at": started + 120 if outcome == "failed" else None}
    if kind == "recording":
        open(os.path.join(where, "frames.jsonl"), "w").write("\n".join(json.dumps(f) for f in frames))
        json.dump({"id": sid, "started": started, "label": label}, open(os.path.join(where, "session.json"), "w"))
    else:
        json.dump({"id": sid, "started": started, "thumbs": frames, "answer": label}, open(os.path.join(where, "review.json"), "w"))


listed = datasets.kept_out_prefixes()
check("1.150.0: models/base/kept-out.txt lists the 9 prints kept for measuring", len(listed) == 9 and "20261113-164121" in listed and "20261118-160816" in listed, listed)
mixed = os.path.join(root, "mixed")
judged(mixed, "recording", "20261113-164121-benchy", 1793500000)
judged(mixed, "review", "20261113-164124-benchy", 1793500003)       # the answer about the same print, a few seconds later
judged(mixed, "review", "20261120-100000-cube", 1793900000, "failed")
judged(mixed, "recording", "20261121-100000-vase", 1794000000)
judged(mixed, "review", "20261121-100002-vase", 1794000002)         # a print recorded and answered, not kept out
groups = {r[2] for r in datasets.from_klippeye(mixed)}
check("1.150.0: --klippeye leaves out a listed print and the answer about it; a print recorded and answered is one group",
      groups == {"rev:20261120-100000-cube", "rec:20261121-100000-vase"}, groups)
out = os.path.join(root, "work-kept")
code = datasets.main(["--klippeye", mixed, "--out", out])
manifest = list(csv.DictReader(open(os.path.join(out, "manifest.csv"))))
check("... the manifest of datasets.py holds nothing of a listed print", code == 0 and manifest and not any("164121" in r["path"] or "164124" in r["path"] for r in manifest), len(manifest))
only = os.path.join(root, "only-kept")
judged(only, "recording", "20261113-164121-benchy", 1793500000)
check("... nothing left: said, not an empty list", datasets.main(["--klippeye", only, "--out", os.path.join(root, "work-none")]) != 0)

import contextlib  # noqa: E402
import io  # noqa: E402

# 1.198.19: evaluate.py tells the kept-out prints (never trained on) from the others by itself, no --trained
mixed2 = os.path.join(root, "mixed2")
judged(mixed2, "recording", "20261113-164121-benchy", 1793500000)
judged(mixed2, "recording", "20261121-100000-vase", 1794000000)
report, buffer = os.path.join(root, "report.json"), io.StringIO()
with contextlib.redirect_stdout(buffer):
    evaluate.main(["--model", os.path.join(HERE, "..", "..", "models", "base"), "--data", mixed2, "--every", "20", "--json", report])
details = json.load(open(report))
check("1.198.19: evaluate.py reports the kept-out print apart from the other one, with no --trained",
      [p["id"][:15] for p in details["kept_out"]["prints"]] == ["20261113-164121"]
      and [p["id"][:15] for p in details["other"]["prints"]] == ["20261121-100000"]
      and "WARNING" in buffer.getvalue() and details["kept_out"]["table"] and details["other"]["table"], buffer.getvalue()[:300])
check("... and the «monitor» row says what it leaves out", "false-alarm memory" in buffer.getvalue() and "personal layer" in buffer.getvalue())

# 1.198.19: a manifest never holds a kept-out print, whichever way it was built
guard = os.path.join(root, "guard")
for sid in ("20261113-164121-benchy", "20261121-100000-vase"):
    for kind in ("ok", "fail"):
        os.makedirs(os.path.join(guard, "recordings", sid, kind), exist_ok=True)
        cv2.imwrite(os.path.join(guard, "recordings", sid, kind, "a.jpg"), np.zeros((20, 20, 3), np.uint8))
out = os.path.join(root, "work-guard")
with contextlib.redirect_stdout(io.StringIO()) as said:
    code = datasets.main(["--folders", guard, "--out", out])
check("1.198.19: --folders over a kept-out print stops with an error and writes no manifest",
      code != 0 and not os.path.exists(os.path.join(out, "manifest.csv")) and "20261113-164121" in said.getvalue(), (code, said.getvalue()))

# 1.198.19: a pasted picture is in the group of the picture it was pasted on, not of the piece
base = []
for n in range(4):
    pic = os.path.join(root, "base%d.jpg" % n)
    cv2.imwrite(pic, np.full((200, 300, 3), 90, np.uint8))
    base.append((pic, 0, "print:%d" % n, "folders"))
piece = os.path.join(root, "piece.jpg")
cv2.imwrite(piece, np.full((60, 80, 3), 200, np.uint8))
pieces = [(piece, 1, "photo:crop", "yolo-crop"), (piece, 0, "photo:bg", "yolo-bg")]
pasted = hard_cases.paste(base + pieces, os.path.join(root, "pasted"), 1.0, cv2, np)
odd = os.path.join(root, "odd", "20261113-164121-benchy", "ok")
os.makedirs(odd)
cv2.imwrite(os.path.join(odd, "a.jpg"), np.zeros((20, 20, 3), np.uint8))
with contextlib.redirect_stdout(io.StringIO()):
    code = datasets.main(["--folders", os.path.join(root, "odd"), "--out", os.path.join(root, "work-odd")])
check("1.198.19: the guard also finds a kept-out id in any folder name, and in a group", code != 0
      and datasets.kept_out_rows([("/x/y.jpg", 0, "rec:20261113-164121-benchy", "klippeye")], datasets.kept_out_prefixes()) == ["20261113-164121-benchy"])
os.makedirs(os.path.join(dl_out, "w__bad"), exist_ok=True)
open(os.path.join(dl_out, "w__bad", "klippeye-source.json"), "w").write("{broken")
check("1.198.19: a model's provenance holds the git commit, the seed, the manifest's SHA-256 and the dataset versions",
      (lambda p: p["seed"] == 7 and len(p["manifest_sha256"]) == 64 and p["git_commit"] and p["datasets"].get("w/open") == 1)(
          datasets.provenance(os.path.join(root, "work-kept", "manifest.csv"), 7, dl_out)), datasets.provenance(os.path.join(root, "work-kept", "manifest.csv"), 7, dl_out))
check("1.198.22: a manifest's old pasted rows (in their piece's group) are found, the new ones (in their target's) are not",
      len(datasets.old_paste_rows(pieces + [(piece, 1, "photo:crop", "paste-failed")])) == 1 and datasets.old_paste_rows(pieces + pasted) == []
      and len(datasets.old_paste_rows([("p.jpg", 1, "", "paste-clean")])) == 1)
check("1.198.19: paste() gives each new row the group of its target picture",
      pasted and all(r[2] in {b[2] for b in base} for r in pasted), [r[2] for r in pasted])

_unknown = {"outcome": "failed", "failed_at": None, "scored": [(0, .9), (3600, .1)]}
check("1.201.10: a failed print without the moment is left out of the count: caught or not cannot be said",
      evaluate.count([_unknown], lambda scored: [5]) == (0.0, 0, 0.0, 0, 0, None), evaluate.count([_unknown], lambda scored: [5]))
# the trial of Gemini Decision 2: four prints of 30 minutes with a picture every 10 s, whose counts are worked out by hand
_likely = {"flash": lambda k: .8 if k == 60 else .02, "always": lambda k: .85, "caught": lambda k: .05 if k < 120 else .6 if k < 132 else .95, "missed": lambda k: .1}
_prints = [{"id": name, "outcome": outcome, "failed_at": failed_at, "pictures": [(k, 1000 + 10 * k, None) for k in range(180)]}
           for name, outcome, failed_at in (("flash", "ok", None), ("always", "ok", None), ("caught", "failed", 2200), ("missed", "failed", 2200))]
_asked = []


def _look(one, i):
    _asked.append((one["id"], i))
    return {"failing": _likely[one["id"]](i)}


_rows = [re.split(r"  +", line) for line in try_decision.table([(one, {"plain": try_decision.follow(one, 60, _look)}) for one in _prints]).split("\n")[2:]]
check("try_decision: one look, then a second look too: caught, how late, good prints disturbed, wrong warnings", _rows == [
    ["plain", "50%", "1 of 2", "0.0 min", "2 of 2", "31", "1 of 2", "1 of 2"], ["plain", "70%", "1 of 2", "2.0 min", "2 of 2", "31", "1 of 2", "1 of 2"],
    ["plain", "90%", "1 of 2", "2.0 min", "0 of 2", "0", "1 of 2", "0 of 2"]], _rows)
check("... the second look is asked only after a suspicion, 20 s later", ("flash", 62) in _asked and len([a for a in _asked if a[0] == "flash"]) == 31 and len([a for a in _asked if a[0] == "missed"]) == 30, len(_asked))
_long = dict(_prints[3], failed_at=1000 + 36000, pictures=[(k, 1000 + 10 * k, None) for k in range(3780)])
_looks = try_decision.looks_of(_long, 60)
check("... ten good hours are thinned to 60 looks, the half hour after the failure is not", (len([i for i in _looks if i < 3600]), len([i for i in _looks if i >= 3600])) == (60, 30), len(_looks))
_sent = []
try_decision.fetch = lambda request: (_sent.append(request), (b'{"answers": {"failing": {"type": "noul", "noul": 0.97, "confidence": 0.97}, "kind": {"type": "choice", "choice": "tangle", '
                                                              b'"probabilities": {"fine": 0.1, "tangle": 0.9}, "confidence": 0.9}}, "usage": {"total_tokens": 1371}}', 0.5))[1]
_said, _body = try_decision.ask("the-key", {}, [b"\xff\xd8picture"]), json.loads(_sent[0].data)
check("... the question goes in the documented form, with the key in its own header only", _said == {"failing": .97, "kind": {"fine": .1, "tangle": .9}, "tokens": 1371, "s": .5}
      and _body["input"] == [{"type": "image", "data": "/9hwaWN0dXJl", "mime_type": "image/jpeg", "resolution": "high"}] and b"the-key" not in _sent[0].data
      and _sent[0].unredirected_hdrs == {"X-goog-api-key": "the-key"} and "the-key" not in _sent[0].full_url, (_said, _body["input"]))

# the whole trial on a pretend printer: its camera looks straight down from 600 mm, one print fails after 4 minutes, the other goes
# well but for a flash; and a pretend Google that sees a failure in a bright picture and, once the question says the height, in a dark one
_data, _day = os.path.join(root, "trial"), 1000000
_scene = cv2.resize(np.random.default_rng(1).integers(60, 150, (90, 160, 3), np.uint8), (1280, 720), interpolation=cv2.INTER_CUBIC)
_seen = {name: cv2.imencode(".jpg", cv2.resize(cv2.convertScaleAbs(_scene, alpha=share, beta=more), (540, 360), interpolation=cv2.INTER_AREA))[1].tobytes()
         for name, share, more in (("fine", 1, 0), ("bright", 1, 100), ("dark", .1, 0))}


def _put(name, content):
    os.makedirs(os.path.dirname(os.path.join(_data, name)), exist_ok=True)
    with open(os.path.join(_data, name), "wb") as handle:
        handle.write(content if isinstance(content, bytes) else json.dumps(content).encode())


_put("ai.json", {"keys": {"gemini": "the-key"}})
_put("camera.json", {"model": "pinhole", "width": 1280, "height": 720, "quality": "good", "z_moves": "toolhead", "params": [700, 640, 360, 0, 0, math.pi, 0, 0, -175, 175, 600]})
_put("machine_shape.json", {"bed": [[0, 0], [350, 350]]})
_put("camera_reference.jpg", cv2.imencode(".jpg", _scene)[1].tobytes())
for _name, _label, _bright in (("bad", {"outcome": "failed", "failed_at": _day + 240}, range(80, 160)), ("good", {"outcome": "ok"}, [60])):
    _put("recordings/%s/session.json" % _name, {"id": _name, "started": _day, "label": _label, "zone": {"objects": [{"name": "a", "polygon": [[100, 100], [140, 100], [140, 160], [100, 160]]}]}})
    _put("recordings/%s/frames.jsonl" % _name, "\n".join(json.dumps({"n": k, "t": _day + 3 * k, "live": [150, 150, 40 if k % 7 else .1 * k]}) for k in range(160)).encode())
    for k in range(160):
        _put("recordings/%s/%06d.jpg" % (_name, k), _seen["bright" if k in _bright else "fine"])
_put("film.avi", b"")
_film = cv2.VideoWriter(os.path.join(_data, "film.avi"), cv2.VideoWriter_fourcc(*"MJPG"), 5, (540, 360))
for _name in ("dark", "fine", "bright"):
    _film.write(cv2.imdecode(np.frombuffer(_seen[_name], np.uint8), cv2.IMREAD_COLOR))
_film.release()
_words = []


def _google(request):
    if isinstance(request, str):
        with open(os.path.join(_data, "film.avi"), "rb") as film:
            return (film.read() if request.endswith(".avi") else _seen["fine"]), 0.1
    body = json.loads(request.data)
    _words.append((body["questions"]["failing"]["instructions"], len(body["input"])))
    light = cv2.imdecode(np.frombuffer(base64.b64decode(body["input"][0]["data"]), np.uint8), cv2.IMREAD_COLOR).mean()
    failing = light > 160 or (light < 40 and "mm of height" in _words[-1][0])
    return json.dumps({"answers": {"failing": {"noul": .95 if failing else .05}}, "usage": {"total_tokens": 1}}).encode(), 0.1


def _trial():
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        try_decision.main()
    return said.getvalue()


try_decision.fetch, try_decision.OUT = _google, os.path.join(_data, "answers.jsonl")
try_decision.PUBLIC = "0 a/photo.png\n1 b/film.avi 2\n1 b/film.avi 0\n"
sys.argv = ["try_decision.py", "--data", _data]
_first, _many = _trial(), len(_words)
_public, _all, _placed = (part.split("\n") for part in _first.split("\n\n")[1:4])
check("1.207.2: try_decision: an empty bed is a failure only for the questions that say the height",
      [re.split(r"  +", line)[2:] for line in _public[2:]] == [["1 of 1", "0 of 1", "0 of 1"]] * 3 + [["1 of 1", "0 of 1", "1 of 1"]] * 6, _public)
check("... the prints, with a row for each question and each level", [line[:15].split("  ")[0] for line in _placed[3::3]] == list(try_decision.WAYS)
      and (len(_all), len(_placed)) == (9, 15) and {tuple(re.split(r"  +", line)[2:]) for line in _all[3:] + _placed[3:]}
      == {("1 of 1", "0.0 min", "1 of 1", "1", "1 of 1", "0 of 1")}, (_all, _placed))
_known = try_decision.known_of(next(p for p in try_decision.labelled_prints.prints_of(_data) if p["id"] == "good"), _data)
_box, _crop = _known(100)["box"], _known(100)["crop"]
check("... the height is the lowest of the nozzle's last 20 checks, not known before", (_known(18)["height"], _known(19)["height"], _known(100)["height"]) == (None, 0.0, 8.4), _known(100))
# the object is 40 x 60 mm, at 100-140 mm in X and 100-160 in Y: seen from 600 mm above the bed it is at 43-47% of the width and 52-62% of the height
check("... where the object is in the picture, with a little room around, and its close-up", .40 < _box[0] < .432 and .467 < _box[0] + _box[2] < .50 and .48 < _box[1] < .524
      and .621 < _box[1] + _box[3] < .66 and _crop[0] < 540 * _box[0] and _crop[2] > 540 * (_box[0] + _box[2]) and _crop[2] - _crop[0] < 200, _known(100))
_said = {(re.sub(r"\d+", "#", words.split(". ")[1]), pictures) for words, pictures in _words if "mm of height" in words}
check("... and the question says so, with the close-up as a second picture; below 5 mm no height is said", _said == {
    ("The print has already reached # mm of height", 1), ("The second picture is a closer view of the printed part", 2),
    ("# object is being printed, between #% and #% of the width of the picture and between #% and #% of its height", 1)}
    and min(int(mm) for words, _pictures in _words for mm in re.findall(r"(\d+) mm", words)) >= 5, _said)
check("... a second run asks nothing and says the same", _trial().split("\n\n")[1:4] == _first.split("\n\n")[1:4] and len(_words) == _many, len(_words) - _many)
_put("camera_reference.jpg", cv2.imencode(".jpg", _scene[::-1])[1].tobytes())
_moved = try_decision.known_of(next(p for p in try_decision.labelled_prints.prints_of(_data) if p["id"] == "good"), _data)(100)
check("... with the camera elsewhere only the height is known", _moved == {"height": 8.4}, _moved)
print("%d FAIL" % len(FAILS))
sys.exit(1 if FAILS else 0)
