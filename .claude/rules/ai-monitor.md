---
paths:
  - "backend/monitor*.py"
  - "backend/ai_*.py"
  - "backend/routes_monitor.py"
  - "backend/routes_camera.py"
  - "backend/local_model.py"
  - "backend/personal_layer.py"
  - "backend/labelled_prints.py"
  - "backend/false_alarms.py"
  - "backend/recorder.py"
  - "backend/print_review.py"
  - "backend/print_zone.py"
  - "backend/machine_masks.py"
  - "backend/purge_marks.py"
  - "backend/camera_*.py"
  - "backend/nozzle_finder.py"
  - "backend/homing_safety.py"
  - "notifier/klippeye_notifier.py"
  - "scripts/replay.py"
  - "ml/evaluate.py"
---

# The AI monitor

How the parts fit, what the owner decided and what is known not to work. The numbers in brackets are the defaults.

## What the owner decided

- While an online service can answer, a verdict of the local model alone never pauses or cancels: it is only a notice.
- When the online AI is switched off («off») or no service of the chain can answer («unavailable»: no key, quota used
  up, no connection), three «sure» looks in a row make a verdict (`_local_verdict`, which writes `local_only` and
  `local_reason` in `last_analysis`). The notifier treats it like an online one (`AiVerdict.local`, `LOCAL_MAY_ACT`), so
  the automatic pause or cancel act on it only if the person switched them on. There is no other switch for this. A
  local-only verdict never counts towards the confirmations of an online one.
- When in doubt the print goes on: an answer that cannot be read is never a stop.

## One check

The loop is `LightDetector.loop` in `backend/monitor.py`: one check every `check_interval` (3 s) while a real print runs
(`real_print_check` in `ai_verdict.py`: warm-up seconds, minimum progress, hotend at temperature).

1. Motion detection (`FrameJudge.judge` in `monitor_core.py`). The background is the median of 7 pictures over
   `reference_seconds` (60 s), with the brightness aligned. A change of the whole picture (over `global_change`%) is
   ignored until the background has followed it (`global_streak_max`, 13 checks). Only what changed in all the last
   `persist_checks` checks (3) counts, and a point hidden by the toolhead does not break the chain (`_persistent`). With
   a calibrated camera and known objects it watches the whole bed outside the expected zone of the part, and the part
   already printed at half weight (`_zone_score`, `print_zone.py`); otherwise the outer band of the watched rectangle.
   `trigger_count` suspicious checks in a row (3) are a trigger, followed by a rest of `cooldown` (90 s). While the
   local model has a doubt the thresholds are lower (`boost`).
2. Masks, joined by `monitor_core.prepare_check` (`scripts/replay.py` calls it too): the toolhead and the gantry along
   their path between the two positions read around the picture (`machine_masks.py`, needs the calibration), and the
   purge marks, found by comparing the bed before the print with the first real check (`purge_marks.py`; when more than
   12% of the bed changed they are not trusted).
3. Local model (`_local_look`, `local_judge`, `local_model.py`). It judges the bed (`bed_rect` of `_bed_box` with a
   calibrated camera, otherwise the whole picture), the part from closer, and the last change for 5 minutes; the highest
   score counts. The purge is covered with a picture of the empty bed. It looks every `local_every` (15 s) by itself and
   at once on a new change. A motion trigger goes online only if the model is at least «in doubt» (`local_filter`). By
   itself it asks after two «sure» looks in a row or three «in doubt», in the first 5 minutes of a print
   (`LOCAL_WARMUP_S`) only after three «sure» (`monitor_core.ask_rule`, shared with `ml/evaluate.py`). While nobody can
   answer, a motion trigger asks nothing, starts no rest and keeps the runs. `local_doubt` and `local_sure` follow the
   model's own levels (`model.json`, "levels") as long as the settings are at 35/80 (`effective_config`).
4. Personal layer (`personal_layer.py`, the optional `personal_learning`): a logistic layer on the embeddings, trained
   on the answers to «How did the print go?» and on labelled recordings. Its examples are copies kept apart
   (`personal/kept/`, at most 4000), so deleting recordings loses nothing. It is trained again when the model or the
   view changes (`personal_stale`; `personal_view` is the bed at height 0). Its weight in the score, `BLEND`, is 0.25:
   from 0.4 up the monitor stopped asking about real failures.
5. False-alarm memory (`false_alarms.py`): the alarms the person marked «false», until forgotten, and the scenes the
   online AI called fine from the start, for 10 minutes. A stop that was not confirmed is never learned. The memory is
   keyed by `memory_version()` (model version and view) and refreshed when the model or the calibration changes
   (`_view_changed`).
6. Online AI (`call_ai_analysis`, one analysis at a time: `_ai_busy` drops an alarm that comes during one).
   - `_ask_chain` asks the services of the chain in order (`ai_services.py`). An error or an answer without a verdict
     moves on to the next service; «answer not readable» is written only when none gave a verdict. A service is left
     alone for 10 minutes at once on 401, 403, 404 or no connection, otherwise at the second failure in a row
     (`_count_failure`); a 429 says its own time.
   - The prompt and the rules on the answer are in `ai_verdict.py`. `build_ai_prompt` is neutral, says what is a problem
     and what is not, wants JSON only and never an «empty bed» from one picture; the picture of a minute before goes
     with it when allowed. The action is the first word (`normalize_action`). `apply_min_confidence` and
     `distrust_empty_bed` can only make a verdict milder.
   - A PAUSE or CANCEL is looked at again 40 s later on a new picture, by another service when there is one
     (`confirm_stop`). The milder of the two answers counts. Another service that sees nothing does not undo the stop
     when the local model is «sure» on that same picture. Without a second look a CANCEL becomes a PAUSE.
   - A question while the toolhead hides the part waits, and is asked anyway after `HIDDEN_WAIT_S` (90 s); the rest
     starts when it goes (`_put_off_when_hidden`).
   - The result goes to `record_alert` (the alert history, where the person marks it right or false) and to
     `last_analysis`, which the notifier and the dashboard read.
7. Automatic pause and cancel (`notifier/klippeye_notifier.py`): only when the person switched them on, after N verdicts
   in a row, for the kinds of defect chosen, once per print.

## Camera calibration and recordings

- `camera_calibration.py` is the flow, `camera_model.py` the maths: pairs of machine point and pixel, fisheye or pinhole
  with radial distortion, a DLT start refined with Levenberg–Marquardt. The only method is «markers» (6 blobs of
  filament or the printed pyramids). `camera_watch.py` notices that the camera moved and corrects it.
- A bed that moves in Y with the camera on the frame is refused (`bed_moves_in_y`); a camera on the bed works. How it
  could be done is in `docs/superpowers/STATUS.md`.
- `recorder.py` keeps small pictures and the score of every check, and the purge marks once (`purge.png`: the replay
  leaves them out as the live monitor does). `session.json` has the objects (`zone`), `frames.jsonl` the toolhead's
  positions (`live`, `live2`) and the motion triggers (`trig`). Over `record_max_mb` the oldest are deleted.

## Known limits

- Marks outside the parts in the first minutes count as purge and stay hidden for the whole print.
- Never simulated: the purge comparison when the bed moves in Z between the heating and the start. The 12% limit should
  switch it off.
- The replay has no rest after a motion trigger, and the loop's state is not a pure function. Changing either changes the
  measured numbers in `docs/superpowers/STATUS.md`.
- Tried on the old camera and rejected: covering the toolhead or the gantry for the local model, a view cut to the
  objects, a threshold per print, a heavier model.
- The thresholds and weights come from measurements on recordings: measure again before changing one
  (`.claude/rules/local-model.md`).

## Online AI services

- Free quotas on the services' own pages: Groq qwen3.8-27b 10 requests a minute, 100 a day, 8K tokens a minute, 200K a
  day (22 Dec 2026); Gemini 3.8 Flash 20 a day, Flash-Lite 500 a day, Gemma 4 31B with the same key 14,400 a day (Nov
  2026). The chain advised to the owner: Gemma 4, Gemini 3.8 Flash, Groq, Claude Haiku 5.5 (paid). GPT-4o mini ends on
  14 January 2027.
- `room` in `PROVIDERS` is what is added to the answer's tokens for models that think first: 3000, but 2000 for Fireworks
  (it refuses over 4096 without a stream) and 0 for Groq (its free plan counts the room asked) and «custom».
- Models retire: check the provider's page before trusting a name in `PROVIDERS`.
