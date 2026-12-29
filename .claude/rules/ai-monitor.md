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

- Two ways of watching, the person's choice (1.207.0, `ai_watch`): the Raspberry, which asks the online AI when in doubt
  if `ai_online` is on, or the online AI with one picture every `ai_every` (60 s). The Raspberry is the default: sending a
  picture a minute has to be chosen. From the factory both only tell; the pause and the cancel are the person's choice.
- While an online service can answer, a verdict of the local model alone never pauses or cancels: it is only a notice.
- When the online AI is switched off («off») or no service of the chain can answer («unavailable»: no key, quota used
  up, no connection), three «sure» looks in a row make a verdict (`_local_verdict`, which writes `local_only` and
  `local_reason` in `last_analysis`). It is always a PAUSE, never a CANCEL. The notifier treats it like an online one
  (`AiVerdict.local`, `LOCAL_MAY_ACT`), so it pauses only if the person switched the automatic pause on. There is no other
  switch for this. A local-only verdict never counts towards the confirmations of an online one.
- When in doubt the print goes on: an answer that cannot be read is never a stop.

## When the online AI watches

The design is in `docs/superpowers/specs/2026-12-28-online-method-design.md`. The same loop runs; `_watch` takes the place
of points 1 to 5 below, so motion detection and local model rest and their background starts anew when they take over.

- `_look_with_ai`: a look every `ai_every`, which waits for the toolhead to leave the part for half that time at most. The
  first look that sees a problem is published and told at once (`look: 1`), and the notifier never acts on it. 20 s later
  (`WATCH_CONFIRM_DELAY_S`) a second look on a new picture, by another service when there is one, publishes it again as
  `look: 2` with `confirmed` true or false; only a confirmed one can pause or cancel. A second look that could not be made
  changes nothing: the next timed look tries again.
- The notifier does not send the same kind of notice twice in 3 minutes (`cooldown_seconds`), so a first look can go untold.
  A confirmed one never does: it is told once, unless its first look was.
- The alarm stays open (`self.alarm`), and is not told again, until `ALARM_FINE_LOOKS` (5) looks in a row are fine. The
  person's «false» or «ignore», from the print card or from the history, settles it.
- With no service able to answer `stats["watch"]` is `reserve` and the Raspberry watches as below, until one can.
- `stats["look"]` holds the last look, for the panel and the strip.

## One check

The loop is `LightDetector.loop` in `backend/monitor.py`: one check every `check_interval` (3 s) while a real print runs
(`real_print_check` in `ai_verdict.py`: warm-up seconds, minimum progress, hotend at temperature). This is what the
Raspberry does when it watches.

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
     (`_count_failure`); a 429 says its own time. Saving anything about the services ends every rest.
   - The question and the rules on the answer are in `ai_verdict.py`, one for every service (see below). The code turns the
     probability into the action: at or above the minimum a PAUSE, from `CANCEL_FROM` (90) with a known kind of failure a
     CANCEL. `detached_doubt` lets a «detached» go when the head covers the part, the print is under 2 mm, the part under
     20 mm or the answer under 85%.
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

## Its settings pages

- `59h-ai-monitor-settings.js`: the main page, and Local model (a page of its own since 1.208.0). Camera calibration, Monitor
  thresholds and Recordings have their files. `AI_SUBPAGES` in `59-settings.js` lists the four.
- `judgeNow` says who can judge a print with the settings chosen: «online», «local» or «nobody». A sentence that holds for
  one of them only (the second look, the time between two checks, the minimum confidence) depends on it.
- The texts say «OpenCV», never «motion detection», and give to OpenCV alone what holds for it alone: the masks of toolhead
  and gantry, the rectangle, the whole bed watched. The local model looks at the whole picture, or at the calibrated bed.
- An explanation names a page as the screen does, with its real place (a help said «Settings → Camera calibration»).

## Known limits

- Marks outside the parts in the first minutes count as purge and stay hidden for the whole print.
- Never simulated: the purge comparison when the bed moves in Z between the heating and the start. The 12% limit should
  switch it off.
- `scripts/replay.py` rests for `cooldown` after every motion trigger, as the live monitor does while an online service can
  answer; live, with nobody to ask, there is no such rest. The loop's state is not a pure function. Changing either changes
  the measured numbers in `docs/superpowers/STATUS.md`.
- Without a calibration the rest takes most of the print when the Raspberry watches: the toolhead raises an alarm, the local
  model drops it, the 90 s start all the same (93% of a public 7.4 h recording, the same with 1.206.1 and 1.208.6).
- Tried on the old camera and rejected: covering the toolhead or the gantry for the local model, a view cut to the
  objects, a threshold per print, a heavier model.
- The thresholds and weights come from measurements on recordings: measure again before changing one
  (`.claude/rules/local-model.md`).

## The question to the online AI

One picture and a fixed question, for a look and for a doubt, for a computer at home and for an online service. The only
thing it says of this print is the height. Gemini Decision takes it as two questions (a yes/no with its probability, a
choice of kind); a chat model answers with a JSON: `seen` (what it sees, first), `kind` (fine, tangle, detached, blob,
unclear), `failing` (0 to 100) and, when the dashboard is not in English, `translation` (the sentence in the person's
language, last: 1.207.1).

- An empty bed is normal only at the start. From `EMPTY_BED_ASK_Z` (5 mm) up the question says how high the print is and
  calls an empty bed a failure (1.207.2). Of Gemini Decision's two questions only the kind says it (1.207.3), because in the
  yes/no it disturbed more good prints; `decision_failing` then makes a «detached» from 85% (`EMPTY_BED_MIN_CONFIDENCE`) a
  failure of at least 90%. `height_reached` is the lowest nozzle of the last 20 checks (a minute), counted
  from the first extrusion, because the nozzle heats, parks and hops higher than the print. With one object printed at a
  time it goes back to zero at each object, and the question with it. A print that ends under 5 mm keeps the first question.
- `ai_min_confidence` 0 is «automatic»: `alarm_from` gives 90 for Gemini Decision and 70 for the chat models.
- Two defects only, `spaghetti` (tangle and blob) and `empty_bed` (detached). Layer shift and warping went in 1.207.0: no
  judged picture shows one, so nobody could say how often the answer is right.

Measured on 28 Dec 2026. Public photos of other people's prints, one look each:

| Model and question | From | Failures caught | Good prints disturbed |
|---|---|---|---|
| Gemini Decision 2 | 90% | 13 of 16 | 1 of 23 |
| Gemini Decision 2 | 70% | 13 of 16 | 4 of 23 |
| Qwen3.5-4B, this question in English | 70% | 10 of 15 | 2 of 22 |
| Qwen3.5-4B, the question until 1.206.1 | 70% | 3 of 15 | 1 of 22 |

The old question listed four defects with a confidence each, the picture of a minute before and the state of the print. The
short one also takes half the time and a third of the answer. On 24 judged prints of the owner, one look a minute, Decision
2 from 90% tells 10 of 11 failures (9 when a second look must agree) and disturbs none of the 13 good ones. One of the 10 is
`20261124-194453`, judged good until 29 Dec: it is told from minute 11, at 96 to 98%, and the owner sees the failure at
minute 14 and nothing wrong from 8 to 13. Of 6 other failures the local model never saw in training Decision catches 5, the
local model alone 1. `ml/try_decision.py` measures it again on the recordings of a printer.

The language: Qwen3.5-4B on Ollama, for a person who reads Italian, from 70%, on 72 public photos (27 failed, 45 good; the 39
of the table are among them). With `seen` in Italian (1.207.0) 16 failures and 2 good prints disturbed, area under the curve
0.85; judged in English and translated at the end 17 and 1, area 0.92, 36 s an answer in place of 31. Small models vary: the
same question on the same 39 photos through two programs landed on the other side of 70% for 6 of them, so one or two photos
of difference say nothing. Compare areas, on as many photos as there are.

The height, with Qwen3.5-4B on public pictures: of 5 empty beds it reports 5 (0 of the 3 asked without the height). Of 6 good
prints said to be 5 mm high, with a part that is hard to see, it disturbs 1. On the 39 photos, all said to be of a print 35 mm
high, it catches 12 of 16 failures from 70% and disturbs 3 of 23 good prints (11 and 2 without the height), area 0.833 (0.898).
All said to be 6 mm high: 10 and 3, area 0.825. Both times it loses the same two failures and disturbs the same flat print; most
of the good prints there are flat, so the height said is false for them.

The height, with Gemini Decision 2 on the owner's Raspberry (29 Dec 2026, `ml/try_decision.py`), the same photos said to be 35
mm high:

| | Empty beds, of 5 | Failures, of 16 | Good prints disturbed, of 23 |
|---|---|---|---|
| from 90%, without the height | 0 | 13 | 1 |
| from 90%, with it in both questions (1.207.2) | 3 | 13 | 3 |
| from 90%, with it in the kind only (1.207.3) | 5 | 13 to 15 | 1 |
| from 70%, without the height | 0 | 13 | 4 |
| from 70%, with it in both questions | 4 | 14 | 6 |

The row of 1.207.3 is counted on the answers of the other two, given in separate requests, and the 85% was chosen on these
same pictures. The request as the monitor sends it was tried the same day, on them and on 27 pictures that nothing was chosen
on (18 good prints, 9 empty beds). From 90%:

| | Empty beds | Failures | Good prints disturbed |
|---|---|---|---|
| the pictures of the table above | 4 of 5 | 13 of 16 | 1 of 23 |
| the 27 new ones | 8 of 9 | | 0 of 18 |
| all, without the height | 0 of 14 | 13 of 16 | 1 of 41 |

From 70% it disturbs 4 good prints of 41 and sees no failure more. The judged prints give the numbers above again: 10 failures
of 11, none of the 13 good ones disturbed, 9 of 11 when a second look must agree.

On the owner's 5 recordings, where the height is the true one (44 looks), none of these ways changes the warnings from 90%.
The other 19 judged prints keep no height. The number and the place of the objects were not measured: the script did not know
them on those recordings.

Tried and left out: the picture of a minute before (Gemma 4 12B lost 4 of 6 failures with it), a JSON template in the question
(Gemma filled it in wrongly: the keys are listed in words), a rise from the looks before (no better). Also a closer picture of
the bed (Qwen3.5-4B on the 39 photos: area 0.904, 0.898 with the whole one; Gemini Decision with the height, from 90%: 0 empty
beds of 5 in place of 3, nothing better, 1.8 times the tokens), «empty» as one more kind with the height kept by the code (the
bed of 2 good prints of 3 came out empty), and the height said only among the failures («The print is already 35 mm high, so an
empty bed is a failure too»: 5 empty beds of 5, but 3 of the 6 good prints disturbed).

## Online AI services

- Free quotas on the services' own pages: Gemini Decision 1 and 2 200 requests a minute, 50K tokens a minute, 10,000 a day
  (28 Dec 2026); Groq qwen3.8-27b 10 requests a minute, 100 a day, 8K tokens a minute, 200K a day (22 Dec 2026); OpenRouter's
  free models 50 a day, 1,000 once 10 dollars were bought; Gemini 3.8 Flash 20 a day, Flash-Lite 500 a day, Gemma 4 31B with
  the same key 14,400 a day (Nov 2026). One look a minute is 1,440 a day. `free_looks` in `PROVIDERS` is what the page counts
  with. Mistral's free mode is not for programs. GPT-4o mini ends on 14 January 2027.
- Gemini Decision (`DECISION_MODEL`, `gemini-decision-2`) is the default of a Google key for the monitor, and answers
  nothing but this question: the logs use `gemini-3.8-flash`. One look is 1,406 tokens and about a second.
- Ollama and LM Studio go through «custom» (`/v1/chat/completions`). `extras` (JSON mode, no thinking) are tried again
  without when the server refuses them. Ollama's context size is set in its Modelfile, not in the request. Tried with
  Ollama 0.40.26 and `qwen3.5:4b` (28 Dec 2026): it takes the request as it is and answers without thinking first.
- `room` in `PROVIDERS` is what is added to the answer's tokens for models that think first: 3000, but 2000 for Fireworks
  (it refuses over 4096 without a stream) and 0 for Groq (its free plan counts the room asked) and «custom».
- Models retire: check the provider's page before trusting a name in `PROVIDERS`.
