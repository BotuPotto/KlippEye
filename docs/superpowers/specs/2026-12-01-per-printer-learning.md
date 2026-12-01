# Per-printer learning on the Pi, and runtimes other than OpenCV DNN (1 Dec 2026)

Answers the owner's note of 23 Nov, item 4. Two questions: (A) how the learning on the Pi can give each printer a gain,
like the owner's 10 judged prints gave the base model; (B) which other inference library installs on a 32-bit Raspberry
Pi OS Bookworm (armhf, Python 3.11) without compiling.

Short answer. (A) On the new camera's 5 judged prints, nothing we tried beats the base model, and the head fine-tune is
worse. The data is too small to say more, and the numbers point at one thing: the monitor's problem on this camera is
missed failures, not false asks, and a printer's own failed examples do not carry over from one failure to another.
(B) Stay on OpenCV DNN. The only runtimes that install at all are not in apt, and no number says speed is the problem.
No code change follows from this study.

## A. Per-printer learning

### What exists today

- **Personal layer** (`backend/personal_layer.py`, setting `personal_learning`). A logistic regression on the base
  model's 1024-number embedding, trained on the person's answers to «How did the print go?» and on labelled recordings
  (a failed picture one in 2, a fine one one in 4; at most 3000 examples). Blended with the base score at `BLEND` 0.25.
  Needs 5 failed and 20 fine examples, else it stays off. Trained again when the model or the view changes.
- **Kept examples** (`personal/kept/`, up to 4000): deleting a recording does not take its examples away.
- **False-alarm memory** (`backend/false_alarms.py`): scenes marked «false», and scenes the online AI called fine from
  the start (10 min), are not asked about again.
- Not per printer today: the model's threshold and levels (80/90), the motion settings, the temperature.

### The data

The new camera's 5 judged recordings of 24 Nov (in a scratch folder outside the repository, the owner's, never committed, never
trained on): three fine `calicat` prints, one failed OrcaCube, one failed Cilindro. 948 pictures, bed box
`0.031,0,0.969,0.675`, base model 20261118-2036. Labels as the personal layer reads them (`labelled_prints.label_at`):
fine before the moment the person chose, failed from 60 s after it, the minute between is unknown. That gives about 870
fine pictures (1.5 h) and only **59 failed ones: 40 from the Orca, 19 from the Cilindro**. Pictures of one print follow
each other, so the real number of independent examples is far smaller than 948.

Method: every picture is scored once (score and embedding cached). Each variant is trained on 4 prints and tested on the
fifth (leave one print out, 5 folds), then judged with the monitor's own rule (`ml/evaluate.py` `monitor_asks`, doubt 80,
sure 90, a look every 15 s, warm-up 300 s). The base model is never changed.

### Results

Monitor rule, all folds together (fine part of the prints: 1.50 h; 2 failed prints):

| Variant | False asks in 1.5 h | Failures caught |
|---|---|---|
| base model | 1 (0.7 an hour) | 0 of 2 |
| personal layer, blend 0.25 (today) | 1 | 0 of 2 |
| personal layer, blend 0.5 / 1.0 | 1 / 1 | 0 of 2 |
| per-printer threshold from the other fine prints only (99th percentile) | 1 | 0 of 2 |
| Platt scaling (a, b on the logit) from the other prints | 1 | 0 of 2 |
| head fine-tune (weights started from the base head, pulled back to it) | 2 | 0 of 2 |
| head fine-tune, no fine prints in training | 4 | 1 of 2 (148 s) |

Ranking quality inside each held-out print (AUC of fine pictures against failed ones of the same print; 0.5 is chance):

| Held-out print | base | personal 0.25 | head fine-tune |
|---|---|---|---|
| OrcaCube (failed) | 0.95 | 0.97 | 0.69 |
| Cilindro (failed) | 0.48 | 0.60 | 0.43 |

What this says:

1. **False asks are already low on this camera** (1 in 1.5 h on the monitor row; the three fine prints' highest scores are
   0.95, 0.58 and 0.83). A per-printer threshold or a fine-only calibration has almost nothing to remove. It changed
   nothing.
2. **The weak side is recall.** The base model ranks the Orca's failed pictures well (AUC 0.95) but only just reaches 0.81
   at its top, under the «sure» level, so 0 of 2. On the Cilindro it has no signal (AUC 0.48: its scores stay near 0.05).
3. **A printer's failed examples do not transfer between failures.** A layer trained on the Orca's failed pictures and
   three fine prints ranks the Cilindro at 0.81. The reverse, trained on 19 Cilindro pictures, ranks the Orca at 0.35,
   worse than chance. With one failed print in training the layer learns that print, not «failure».
4. **The head fine-tune hurts.** With a weak pull to the base weights it pushes every held-out picture towards «fine»
   (failed median 0.00) and produces more false asks. Calibrations fitted on one failed print (Platt) can flip the
   sign: pooled AUC 0.47.
5. **More negatives (every judged fine print) did not change the picture.** With 1, 2 or 3 fine prints added to the failed
   ones, the personal layer's numbers stay the same (1 false ask, 0 of 2; AUC 0.65 to 0.67 pooled at blend 0.5). Fine
   prints are cheap and safe, but on this camera the fine side is not the problem.
6. **Upper bound.** Trained and tested on all 5 prints together, the layer separates the pictures (AUC 0.94). The
   information is in the embedding; it is the amount of failed examples that is missing.

So the current design (blend 0.25) is the right cautious one: no harm, no measurable gain with 2 failed prints. Raising
`BLEND` is not supported (0.5 lowers pooled AUC from 0.76 to 0.67; 1.0 to 0.31).

### Fine-tuning on the Pi: cost

- **Last layer only** (the head, 1025 numbers): needs only the cached embeddings. The model's logit is exactly linear in
  the embedding (recovered from our pictures with zero residual), so no ONNX surgery is needed. The logistic fit of
  3000 x 1024 for 400 steps took 0.76 s on this x86 machine. On a Pi 4 (armv7, float64 numpy, no tuned BLAS) expect about
  10 times that, 8 to 15 s; a Pi 3 about 20 to 30 s. These are estimates from the ratio, not measured. Memory: 3000 x 1024
  floats is 25 MB in float64. The cost that matters is the embeddings of new pictures: one forward pass each, which the
  monitor already pays.
- **Last blocks** (conv layers): MobileNetV3-Small is about 56 million multiply-adds at 224 x 224 (2.5 M parameters, the
  published figures). The last 1x1 conv and the pooling head are about 6% of it. Training them needs the 7 x 7 x 96
  feature maps cached (19 KB a picture, 56 MB for 3000), a hand-written backward pass in numpy (torch has no armhf
  build in apt), and about 10 million multiply-adds a picture for forward and backward: 3000 pictures x 20 epochs is
  roughly 1.2 teraflop, 10 to 20 minutes on a Pi 4, 30 to 60 on a Pi 3, at Nice 10. Possible, but the head result above
  says that more capacity on 59 failed pictures overfits further. Not worth building before there are more failed
  examples.

### Per-printer motion settings

Not re-run here (it needs the replay on the new camera, and the 30 Nov numbers stand). From CLAUDE.md «Camera change»:
the motion layer gave 20 to 100 false alarms an hour on this camera because the watched volume projects over the rear
rail and the light strip; 96 to 100% of the persistent changed pixels were above the bed plane and 70 to 97% within 3 px
of a background edge. That is a per-printer property that the printer's own false alarms show directly, with no failed
example needed: «ignore pixels near strong background edges» simulated at about 9 false/h, 1 of 2; `WATCH_ABOVE_MM` 10
with a lower threshold about 7/h, 1 of 2. This is the per-printer learning with the best case: it learns from the
person's «false» marks and from fine prints, which are the cheap data. It still waits for the owner's about 10 more
judged prints.

### What is too small to claim

5 prints, 2 failures, 59 failed pictures from two scenes, one camera. No confidence interval means anything. «No gain»
here means «none visible», not «none». One fold per failed print is an extreme test too: the layer sees one failed
print instead of the 10 to 20 a printer would have after some months.

### To re-run on the old camera's 38 prints

The owner's PC is offline now. Files: `C:\Users\coroz\Downloads\klippeye-misura.z01` and `.zip` (join with
`zip -s 0`; 38 labelled prints, 16 failed, 11.9 h fine) and `klippeye-data.zip` (14 prints). Bed box
`0,0.368,1,0.632`. Careful: 10 of these prints are in the base model's training and 9 are kept out
(`models/base/kept-out.txt`). For a fair per-printer test use leave-one-print-out on the 9 kept-out ones plus the 19
never-trained ones only, and report the trained ones apart (they are flattering). Same variants as above, plus a layer
trained with 5, 10 and 16 failed prints, to see where the layer starts to help.

## B. Runtimes for a 32-bit Raspberry Pi OS Bookworm

Checked on 1 Dec 2026 from the package pages (PyPI file lists, piwheels, packages.debian.org). The container has no
route to PyPI for installs and no ARM hardware, so nothing could be installed or timed for armhf.

| Runtime | Installs on Bookworm armhf, Python 3.11 without compiling? | From our ONNX |
|---|---|---|
| OpenCV DNN 4.6 (today) | Yes, `python3-opencv` in apt. | `readNetFromONNX`, nothing to convert. |
| onnxruntime | No. Not in Debian bookworm; no armv7l wheel on PyPI (the file list has none); piwheels has no Bookworm / 3.11 build for any version. | Native. |
| tflite-runtime | Not in apt. PyPI has `tflite_runtime-2.14.0-cp311-cp311-manylinux_2_34_armv7l.whl` (2023, last release; glibc 2.34, Bookworm has 2.36). pip wheel, not apt. piwheels shows nothing for Bookworm. | Convert on a PC (`onnx2tf` or TensorFlow), ship `model.tflite`. Opset and the 1024-number second output need checking. |
| ai-edge-litert (TFLite's successor) | No armv7l wheel seen in the first 100 of 339 files; its published platforms are x86_64, aarch64 and macOS as far as the lists show. Not complete, so «not seen» rather than «no». | As tflite. |
| ncnn | Not in Debian bookworm. piwheels has `linux_armv7l` cp311 wheels for 1.0.20260114 and 1.0.20260526 (not the newer 1.0.20261020). PyPI's own list shows aarch64 and macOS wheels only. A piwheels wheel, not apt. | `onnx2ncnn` (a build tool) or PNNX, on a PC; ship `.param` and `.bin`. |
| OpenVINO | No. PyPI wheels are x86_64 and aarch64 (first page of the list; not exhaustive). Not in apt. | Native ONNX. |
| TVM, MNN, Paddle Lite | No package found for armv7l Python 3.11; they are built from source on the device (TVM, MNN) or ship their own runtime build (Paddle Lite). Not checked wheel by wheel. | Compile the model per target. |

**Speed.** What could be measured, on this x86 Xeon (2.1 GHz), one 224 x 224 picture, our model: OpenCV DNN **5.0.0**
(not the Pi's 4.6) 4.8 ms with 1 thread, 3.5 ms with 2; onnxruntime 1.29 1.9 ms with 1 or 2 threads. So onnxruntime is
about 2.5 times faster than OpenCV DNN on x86. This is a relative indication only: a different CPU, a different
OpenCV, and the Pi's NEON kernels differ from x86's. No number exists here for tflite or ncnn: they could not be
installed, and we do not guess one.
For scale on the real Pi: the whole monitor check (motion, masks, model) took 435 to 822 ms in the live run of 24 Nov
(`live_cpu.check_ms` in the recordings), once every 3 s, at Nice 10. The local model looks once every 15 s. Even a
runtime three times faster would save well under a second of CPU in each 15 s.

Rule check: «no new dependency that is not in Raspberry Pi OS's apt». Only OpenCV DNN meets it. tflite-runtime and ncnn
would be pip or piwheels dependencies, built by someone else, with one frozen version (tflite 2.14.0, 2023) or an
older build than the latest (ncnn), and a second model file to keep in step with the ONNX.

## Ranking and the next step

1. **Keep OpenCV DNN.** Meets the rule, nothing to convert, nothing measured says it is the bottleneck. Measure first with
   `klippeye benchmark` on a Pi 3 (the model alone), before any runtime is considered.
2. **ncnn** from piwheels, only if the Pi 3 benchmark shows the model is too slow. The most plausible gain on ARM, with
   the cost of a conversion step and a non-apt wheel (one the project would have to pin and test).
3. **tflite-runtime 2.14.0**: installs from PyPI, but frozen in 2023, and a conversion through TensorFlow.
4. onnxruntime, OpenVINO, ai-edge-litert, TVM, MNN, Paddle Lite: nothing installs on this system.

Per-printer learning, in the order the numbers support:

1. **Do not raise `BLEND`, do not add a head fine-tune or a Platt calibration.** Each is worse or equal on the 5 prints.
2. **Next change that the numbers support: per-printer motion masks learned from the person's «false» marks** (the pixels
   near strong edges that fire again and again), since the motion layer is where this camera loses (20 to 100 false
   alarms an hour) and it needs no failed example. It needs the about 10 more judged prints before it is chosen and
   measured with `scripts/replay.py`, as the CLAUDE.md «Waiting for the owner» list says.
3. For recall: failed examples are the scarce part. The export / import of examples between printers already exists
   (`personal_layer.export` / `import_zip`); a shared set of failed pictures from other printers is the one source that
   would show the layer many different failures. Re-run this study with it before building anything.

No code is changed by this study, so there is no release.

## The old camera's set (1 Dec, evening)

`embed.py` on the 19 recordings of `klippeye-misura` (bed box `0,0.368,1,0.632`), then `lopo.py` with every fold
trained on the other 18 prints and the results counted on two subsets: the 9 prints kept out of the base model's
training (the fair test) and the 10 it was trained on (flattering). The monitor's rule, doubt 80, sure 90.

| Variant | Kept out (4 failed, 2.5 h fine): asks/h, caught | Trained on (4 failed, 3.5 h fine): asks/h, caught |
|---|---|---|
| base model | 0.0, 1 of 4 | 0.0, 3 of 4 |
| personal layer, blend 0.25 (today) | 0.0, 1 of 4 | 0.0, 3 of 4 |
| personal layer, blend 0.5 | 0.0, 1 of 4 | 0.0, 3 of 4 (faster: 119 s against 242 s) |
| personal layer, blend 1.0 | 0.0, 2 of 4 | 0.0, 3 of 4 |
| Platt on the logit | 0.0, 2 of 4 | 0.0, 3 of 4 |
| head fine-tune, prior 0.01 | 4.0, 3 of 4 | 2.9, 4 of 4 |
| head fine-tune on the failed prints only | 1.2, 4 of 4 | 0.0, 4 of 4 |

What it says, with 4 failed prints per side:

- On the old camera a stronger per-printer layer catches more failures with no more false asks (blend 1.0 and Platt:
  2 of 4 against 1 of 4). On the new camera the same variants gave nothing. The two cameras disagree.
- The head fine-tune catches the most (3 or 4 of 4) but asks 1 to 4 times an hour on fine prints; on the new camera it
  was worse than the base model.
- The ranking of the pictures gets worse with every variant but the head fine-tunes (AUC on the kept-out prints 0.75
  for the base model, 0.58 to 0.65 for the layer), so the gain comes from moving the scores of the failed prints over
  the line, not from a better order.
- The 1.134.3 simulation found the monitor stopped asking about real failures at blend 0.4 and above, on the full loop
  with the online calls and the false-alarm memory; this offline count has neither. A blend change needs that full
  simulation again before it ships.

No code change. `BLEND` stays 0.25. Candidate to test once about 10 new-camera prints are judged: blend 0.5 to 1.0
and the head fine-tune on failed examples only, both through the full simulation, on both cameras.
