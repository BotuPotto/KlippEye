# The AI monitor's local model

*In italiano: [LEGGIMI.md](LEGGIMI.md).*

The local model is a small image model that runs on the Raspberry, without internet and at no cost, and says how likely a
picture shows a failed print (spaghetti, a part off the bed…). KlippEye already comes with one (`models/base/`): this folder
holds the tools that make it. You only need them to train a model of your own, on a computer or on Google Colab, with public
pictures and, if you like, your own; then you measure it on your prints before using it.

The network is MobileNetV3-Small (BSD licence): it starts from what it already knows about pictures (ImageNet) and learns
only what a failed print looks like. On the Raspberry it runs with OpenCV, already installed with KlippEye.

The simplest way: open [the Colab notebook](https://colab.research.google.com/github/BotuPotto/KlippEye/blob/main/ml/KlippEye_local_model.ipynb)
and run its cells from top to bottom (a free Roboflow key is all it needs).
When Colab has no free GPU left, `ml/KlippEye_kaggle.ipynb` trains on Kaggle from the data the Colab notebook
prepared (zipped and shared from Google Drive); it runs in the background, so a closed page does not stop it.

1. Pictures of failed prints and of fine prints:
   - every public dataset of `ml/sources.json` at once: `ROBOFLOW_API_KEY=… python ml/download.py` (into `ml/data/`, with
     `CREDITS.md` listing each licence), then `python ml/datasets.py --auto ml/data …`. The classes are read by their
     names: failures that ruin a print count as failed, normal prints as fine, quality defects are left out;
   - public datasets: [Roboflow Universe](https://universe.roboflow.com), search «3D print failure», «spaghetti»; Download
     Dataset → YOLOv8 format. Check each dataset's licence (many are CC BY 4.0). For example
     [FDM Failures – Spaghetti](https://universe.roboflow.com/bu-engme500-vision-project/fdm-failures-spaghetti),
     [3D Printing Defects](https://universe.roboflow.com/3d-printing-monitoring-system-team-129-spring-2024-survm/3d-printing-defects-e2fsz),
     [3D Print Failure Detection](https://universe.roboflow.com/om-sakharkar-d0y3z/3d-print-failure-detection-pbxw5);
   - your own prints: copy KlippEye's data folder from the Raspberry (`scp -r pi@ADDRESS:~/printer_data/klippeye ./klippeye-data`):
     the labelled recordings and the answers to «How did the print go?»;
   - pictures you sorted: a folder with `ok/` and `fail/`;
   - prints going well, from many printers (1.130): `python ml/download.py --bambu` (or `--bambu-only`, no Roboflow key)
     also downloads the [Bambu Timelapse Dataset](https://huggingface.co/datasets/v2thegreat/bambu-timelapse-dataset)
     (the licence is read from a one-line `license:` in the dataset's own README, and the dataset is left out when it is missing or not open; ~3 GB) and takes
     8 pictures from each timelapse; one found twice counts once. No model scores the timelapses unless you pass
     `--model DIR` (a timelapse whose last picture that model takes for a failure goes to `doubtful.txt`): the model
     being replaced would choose part of its own training data. Name the failed ones in
     `ml/data/bambu-timelapses/failed.txt` after looking at `last-pictures/` (`python ml/contact_sheet.py ml/data/bambu-timelapses/last-pictures` puts them
     on numbered sheets). `--auto` reads them as fine prints.

   The base model, the one shipped to everyone, is trained on public, varied pictures and, since 1.135.0, on a few
   judged prints of the author's printer (`models/base/CREDITS.md`). Each printer's own prints go to its personal layer,
   which KlippEye learns on the Raspberry. Collections whose licence does not let the model be shared (ShareAlike,
   NonCommercial, private) are deleted again by `download.py`. Since 1.150.0 it keeps a collection only when its licence is
   known to be open (CC BY 4.0, CC0, public domain, MIT, Apache): a licence written with spaces, ODbL, GPL or one that is not
   found is left out too, and the log says so (`--any-licence` keeps everything). A collection whose download was cut short
   is fetched again on the next run.

   Prints kept for measuring (1.150.0): `models/base/kept-out.txt` lists them, one start of an id per line. `datasets.py
   --klippeye` skips each one and the answer given about the same print, and says how many it skipped. A print that was
   recorded and answered is now one print there too, as in `evaluate.py`. 1.198.19: the guard works for every source:
   when a picture's path holds `/recordings/<id>/` or `/reviews/<id>/` of a listed print (a `--folders` copy of the
   recordings, say), `datasets.py` stops before writing the list, and `train.py` refuses a list that holds one (a
   `prepared.zip` made elsewhere). A pasted picture (`--paste`) takes the group of the picture it was pasted on, so a
   near-copy of a training picture never lands in the pictures kept aside. The Kaggle notebook clones `main`.
2. The list of pictures: `pip install -r ml/requirements.txt` then
   `python ml/datasets.py --yolo ./spaghetti --klippeye ./klippeye-data --out ml/work`
   (`--fail-classes a,b` to name the failure classes of a dataset; `--empty-is-ok` when its pictures without boxes are fine prints).
   For a model that works on every printer add `--hard-cases 0.3` (look-alikes of a failure that are not failures: a
   purge line, a purge blob, a single loose strand, a brim outline; drawn on 30% of the fine pictures, and on a few failed
   ones too, so that a drawing says nothing by itself) and `--mine models/base` (the fine pictures the current model takes
   for failures weigh 3 times as much in training: its mistakes). `--paste 0.2` pastes the spaghetti cut out of the public
   photos on 20% of the fine pictures (failed) and as many pieces of clean bed the same way (fine): failures in new places.
   Today's pasted pieces are round patches that look fake, so the shipped model was trained without it.
   Public datasets are nearly all failures: pieces of the same photos away from the boxes become the fine examples, the
   whole photo is kept only when the failure covers at least a fifth of it, and each dataset gives at most 3000 pictures
   (`--max-per-dataset`).
3. Training: `python ml/train.py --manifest ml/work/manifest.csv --out ml/out/model`. It takes minutes to an hour on a CPU,
   much less on [Google Colab](https://colab.research.google.com) with its free GPU. It writes `model.onnx` + `model.json`
   and checks that OpenCV answers as PyTorch does. The scores are calibrated (temperature scaling, put inside the model:
   a 70% is right about 7 times in 10), and the threshold is the lowest that keeps 9 alarms out of 10 right while taking
   at most 3 fine pictures in 100 for failures.
4. Measuring: `python ml/evaluate.py --model ml/out/model --data ./klippeye-data` gives, for several thresholds, the false
   alarms per hour on fine prints and the failed prints caught (and how late). It also runs on the Raspberry. Since
   1.198.19 it writes one table for the kept-out prints (`models/base/kept-out.txt`, in no training list: the measure to
   trust) and one for the others, which the model may have learned from (too good), with no flag to set. The
   «monitor» and «+ motion» rows are the model's own rule: the false-alarm memory and the personal layer, which the
   monitor on the Raspberry adds, are not in them. `model.json` keeps a `provenance` entry (git commit, seed, SHA-256
   of the list of pictures, version of each downloaded dataset).

`ml/try_decision.py` measures the online AI instead: it shows Gemini Decision 2 public pictures and the prints you judged,
one look a minute, and counts the failures it catches and the good prints it disturbs. It runs on the Raspberry with the
Gemini key saved in KlippEye: `python3 ~/klippeye/ml/try_decision.py`. The pictures go to Google; the printer is not touched.

`ml/tests/test_tools.py` (no PyTorch, part of `tests/run_all.sh`) and `ml/tests/smoke_train.py` (the CI's «Local model»
job) check the chain on synthetic pictures.
