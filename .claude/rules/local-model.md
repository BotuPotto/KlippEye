---
paths:
  - "ml/**"
  - "models/**"
---

# The local model: training and measuring

`ml/README.md` explains the tools to a user, `ml/TRAINING-NOTES.md` is the training runbook (Colab, Kaggle, the runs tried
so far), `docs/superpowers/STATUS.md` has the model in use, its figures and what to try next.

## What may be trained on

- Public, varied pictures under licences that let the model be shared: `ml/download.py` drops ShareAlike,
  NonCommercial, NoDerivatives and private ones, and `models/base/CREDITS.md` lists the sources. Ten of the owner's
  judged prints are in the training too, by the owner's choice.
- Never the nine kept-out recordings in `models/base/kept-out.txt` (`ml/datasets.py --klippeye` skips them), and never a
  recording of the camera in use since 23 Nov 2026: that one is the independent test.
- The recordings are the owner's: never commit them.

## Measuring

- On the owner's prints: `python3 ml/evaluate.py --model <folder> --data <unzipped>/klippeye --box <x,y,w,h> --json
  out.json`. Read the «monitor» row, which is the monitor's real rule. The bed's box is `bed_view` in
  `GET /api/local_model`; it changes with the camera and its calibration.
- `ml/train.py` picks the epoch, the temperature and the threshold on the same pictures it reports, so its figures are
  optimistic. Only `ml/evaluate.py` on the owner's prints decides.
- The motion layer is measured on recordings with `scripts/replay.py`.

## Getting the owner's recordings

- On the Pi: `cd ~/printer_data/klippeye && zip -r -s 25m ~/klippeye-misura.zip camera.json machine_shape.json
  recordings reviews` (an upload to the chat takes at most 30 MB a file). Then, in PowerShell on the PC:
  `scp "pi@raspberrypi.local:~/klippeye-misura.z*" "$HOME\Downloads"`. The password of the Pi is typed by the owner.
- Or from the page itself, with a small script in the browser: `/api/recordings`, `/api/recordings/<id>`,
  `/api/recordings/<id>/frames/<n>.jpg`.
- Already in the PC's Downloads folder: `klippeye-misura.z01` to `.zip` (38 prints of the old camera), `klippeye-data.zip`
  (16 Nov 2026: 14 judged prints, 9 fine, 5 failed), `klippeye-nuova.zip` (the new camera).
