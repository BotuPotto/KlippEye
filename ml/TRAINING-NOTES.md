# Training the base model: runbook for Claude

Notes for a Claude session that trains or measures the base model in `models/base/`. `ml/README.md` is the
user-facing guide; this file holds the owner's setup (Colab, Kaggle, his Google Drive) and what was tried.
`CLAUDE.md` points here; what may be trained on and how to measure is in `.claude/rules/local-model.md`.

## Where to start

The model in use is **20261118-2036** (`models/base/model.json`, shipped in 1.135.0): trained on Kaggle without `--paste`,
with 10 of the owner's judged prints. `models/base/README.md` has its figures; measure a new one against it.

The data on Drive (`prepared.zip`, see the history below) holds pasted pictures from before 1.198.19, so `ml/train.py`
stops on its list. Its `ml/data` is still good: unzip it, then make the list again with step 5 of the Colab part
(add `--klippeye` for the owner's prints) before training.

## Colab (training the base model)

- The free GPU (T4) has a daily limit. When it is used up, the runtime is cut or no GPU is given: wait for the next day.
- In the built-in browser open `https://colab.research.google.com/github/BotuPotto/KlippEye/blob/<branch>/ml/KlippEye_local_model.ipynb`,
  confirm «Esegui comunque». Add **one-line** code cells (Colab auto-indents typed lines): Escape, `b`, type,
  Shift+Enter; cells queue, so all steps can be typed at once. Output cut by `tail` appears only at the end.
  1. `!git clone -q https://github.com/BotuPotto/KlippEye -b <branch> && pip install -q -r KlippEye/ml/requirements.txt
     roboflow huggingface_hub && nvidia-smi -L`
  2. `%cd KlippEye`
  3. `import os; from google.colab import userdata; os.environ["ROBOFLOW_API_KEY"]=userdata.get("ROBOFLOW_API_KEY")`
  4. `!mkdir -p ml/data/bambu-timelapses && cp models/base/bambu-failed.txt ml/data/bambu-timelapses/failed.txt &&
     python ml/download.py --bambu 2>&1 | tail -20`
  5. `!python ml/datasets.py --auto ml/data --hard-cases 0.3 --mine models/base --out ml/work 2>&1 | tail -25`
  6. `!python ml/train.py --manifest ml/work/manifest.csv --out ml/out/model2 --epochs 15 --workers 2 2>&1 | grep -v Warning | tail -40`
  7. zip `ml/out/model2` with `ml/data/CREDITS.md` (after a list made with `--paste`, also a contact sheet of 40
     pasted pictures, `ml/contact_sheet.py`), then `files.download` → it lands in the Downloads folder (maybe first under a `.tmp` name).
- Bambu timelapses are filtered by hand (`failed.txt`, from `models/base/bambu-failed.txt`); since 1.198.19 `download.py`
  scores nothing with a model unless `--model DIR` is given, so `--model ''` is no longer needed.
- The data chain: `download.py` (Roboflow datasets of `ml/sources.json` + Bambu timelapses on Hugging Face, licence
  filter) → `datasets.py` (manifest with weights; `--hard-cases` draws purge lines/blobs/strands/brims on fine pictures;
  `--paste` pastes public spaghetti and clean bed pieces; `--mine` weighs the current model's mistakes) → `train.py`
  (MobileNetV3-Small, temperature scaling baked into the head, threshold for ≤3% false alarms, levels, ONNX tidied for
  OpenCV 4.6) → `evaluate.py`.

## History of the training runs (Nov 2026)

- `--paste` (public spaghetti on fine pictures + clean bed pieces as counterweight) came with #182, but the shipped
  model was trained without it (the patches looked fake). `--paste 0.2` gives ~660 +
  660 pictures (20% of ~3,300 whole fine pictures).
- **The data is ready** (17 Nov, CPU run): `MyDrive/klippeye-training/prepared.zip` in the owner's Google Drive (7.3 GB,
  `ml/data` + `ml/work`, manifest paths relative; 47,972 pictures: 28,234 failed / 19,738 fine, 658 pasted failures +
  658 clean pieces, 4,403 look-alikes). Do **not** redo step 4 of the Colab part (step 5, the list, must be redone: see the top). On 17 Nov Colab gave a GPU only in the evening, on 18 Nov none.
- Resume with a T4: Escape, ctrl+shift+p, «tipo di runtime», T4, «Salva», run a cell. Allocation can take minutes. If
  «Nessun backend con GPU disponibile» / «Impossibile connettere al backend GPU» appears, press «Annulla» / «Chiudi»,
  never «Connetti» / «Connetti senza GPU» (that is a CPU runtime). Retry every ~3 h (`send_later`). With a GPU, one-line
  cells, never ctrl+F10 (the notebook's own cells follow):
  1. `from google.colab import drive; drive.mount('/content/drive')`: the owner must click «Connetti a Google Drive».
  2. `!git clone -q https://github.com/BotuPotto/KlippEye -b main && pip install -q -r KlippEye/ml/requirements.txt && nvidia-smi -L`
  3. `%cd /content/KlippEye`
  4. `!unzip -q /content/drive/MyDrive/klippeye-training/prepared.zip`, then step 5 of the Colab part (a new list)
  5. step 6 of the Colab part **without** `| tail -40` (each epoch shows) and with
     `--checkpoint /content/drive/MyDrive/klippeye-training/ckpt.pt` (saved after every epoch,
     resumed when it exists). 17 Nov: the free runtime was cut after 1 h 30 min of training with no one touching the
     page, and the run was lost. During training click inside the notebook every ~20 min (`send_later`); if it is cut
     anyway, reconnect and run the same cells again. Then step 7; copy `model2.zip` to the Drive folder too.
  Close the Colab tab whenever nothing runs (the owner's request: an idle page wastes the free quota).
  Measure with `klippeye-data.zip` in the PC's Downloads folder (`.claude/rules/local-model.md`). Afterwards tell the owner he can delete
  `klippeye-training` from Drive.
- **18 Nov: trained on Kaggle, not shipped.** Colab gave no GPU (daily limit) so `ml/KlippEye_kaggle.ipynb` (branch
  `paste-failures`; «Save & Run All» runs in the background up to 12 h, 30 GPU h a week, T4 x2, 55 min for 15 epochs)
  trained from `prepared.zip` (Drive id in the notebook's first cell, typed in Kaggle, never committed). Model
  20261118-1834 on the owner's 14 prints, bed box: «monitor» row 0 false asks in 3.7 h but **2 of 5** failures caught
  (base 20261116-1408: 0.27/h, 3 of 5); at its own threshold 2 of 5 (base 4 of 5). Worse, so `models/base` stays.
  On the larger set `klippeye-misura.zip` (owner's Downloads, split zip, join with `zip -s 0`; 38 labelled prints,
  16 failed, 11.9 h of fine prints) with the calibration's bed box `0,0.368,1,0.632` (the monitor's real view; the
  0.15,… box above is older): the two curves are about the same. Base: 0.95 → 0.42/h, 6 of 16; 0.90 → 3.8/h, 8;
  0.86 → 9.0/h, 9; «monitor» 6.1/h, 7 of 16. New: 0.95 → 0.6/h, 5; 0.80 → 4.7/h, 8; 0.70 → 8.7/h, 11; «monitor»
  1.0/h, 5 of 16. No clear gain, and the pasted pieces are wrong, so not shipped.
  Why: the contact sheet shows the pasted pieces are **round patches** cut around the boxes, often not spaghetti at
  all (black or white discs, pieces of another scene): the model learns «a foreign round patch», which never happens
  on a real printer. Next try: paste only the spaghetti's own pixels (a mask from the colour/edges inside the box, or
  skip boxes whose patch does not look like strands), check the sheet **before** training, then train on Kaggle again.
  Colab's own rule: no second account to get round its limits (FAQ), Kaggle is a separate service and is fine.
- **23 Nov: 20261118-2036 shipped in 1.135.0 as a trial** (Kaggle, no `--paste`, `--klippeye` with 10 of the owner's
  prints, failed Bambu last pictures). Ask the owner after some prints how the monitor behaves; if worse (missed
  failures), restore 20261116-1408 from git (`git show <commit>:models/base/model.onnx`) in a patch release.
- **Next**: train (the Colab part above) → measure against `models/base` on the owner's recordings → ship only if better
  (new `models/base/*`, `CREDITS.md`, measurements in `models/base/README.md`, CHANGELOG). Try `--paste` again only with
  pieces that do not look fake: check the contact sheet before training. Distillation only if not enough.

- Known limit (audit 17 Nov): `ml/train.py` picks the epoch, the temperature and the threshold on the same held-out
  pictures, and writes its «measured» from them too, so the figures are optimistic. Only `ml/evaluate.py` on the owner's prints decides.

