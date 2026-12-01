# Without a calibration: the whole rectangle or the outer band?

Status: measured on both cameras (new camera 1 Dec morning, old camera 1 Dec evening). No code change.

## Question

With no camera calibration the monitor watches the outer band of the watched rectangle (`FrameJudge._periphery_mask`,
`border` 25, a quarter of the rectangle's height and width on each side). Would the whole rectangle (`border` 50) catch
more failures, or raise more false alarms?

## Method

- Data: the owner's new camera, 5 judged prints of 24 Nov 2026, 1.62 h, 2 failed (1.50 h count as known). Never committed.
- Without a calibration there are no toolhead or gantry masks, no expected zone and no purge marks, and the rectangle is
  the `roi` of the settings. The replay is the same: `scripts/replay.py` (`measure()`) on a copy of the data folder that
  holds only the recordings (no `camera.json`, no `machine_shape.json`), so `load_masks` answers None. The recordings
  have no `purge.png`, so nothing is left out there either.
- Each print is judged with the thresholds it was recorded with (sensitivity 28, score threshold 1.0, 2 persistent
  checks, 5 s checks, `roi` 20,20,60,60). Only `border` is changed: 25 (today), 37.5, 50 (the whole rectangle), 12.5.
  The score is a share of the rectangle's area in every case, so the thresholds compare directly.
- A second sweep changes `score_threshold` (1 to 12) for borders 25, 37.5 and 50, to compare the bands at the same
  false-alarm rate.
- Scratch scripts and outputs: a scratch folder outside the repository (`run.py`, `sweep.py`, `result_nocal.json`,
  `sweep.json`, `calibrated.txt`). Not in the repository.

## Numbers

As recorded (threshold 1.0), no calibration:

| Border | Alarms | False per hour | Failures seen | Mean delay |
|---|---|---|---|---|
| 12.5 | 30 | 18.7 | 1 of 2 | 0 s |
| 25 (today) | 56 | 34.0 | 1 of 2 | 61 s |
| 37.5 | 63 | 34.6 | 2 of 2 | 22 s |
| 50 (whole rectangle) | 64 | 35.3 | 2 of 2 | 22 s |

Same thresholds, score threshold swept (false per hour, failures seen):

| Score threshold | Border 25 | Border 37.5 | Border 50 |
|---|---|---|---|
| 1 | 46.0, 1 of 2 | 46.6, 2 of 2 | 47.3, 2 of 2 |
| 2 | 18.0, 1 of 2 | 20.7, 1 of 2 | 20.7, 1 of 2 |
| 3 | 5.3, 0 of 2 | 7.3, 0 of 2 | 7.3, 0 of 2 |
| 5 | 0.7, 0 of 2 | 1.3, 0 of 2 | 1.3, 0 of 2 |
| 8 and up | 0, 0 of 2 | 0, 0 of 2 | 0, 0 of 2 |

For reference, the same prints with the calibration (toolhead and gantry masks on; the expected zone was in use in 0 of
948 pictures because these recordings kept no objects): 4.7 false alarms per hour, 0 of 2 failures seen.

## Reading

- The band and the whole rectangle are within a few percent of each other in false alarms (34.0 against 35.3 per hour).
  Border 37.5 and 50 are nearly the same, so the change is in the first 12.5 points of the band.
- The extra catch at the lowest threshold (2 of 2 against 1 of 2) is one print, and at that rate an alarm comes every
  50 to 100 seconds, so an alarm landing after the failure moment says little. Two prints are not a result. At every
  threshold from 2 up, no band catches more than the other.
- What moves the numbers is not the band. Without a calibration the toolhead is not masked, and 34 false alarms an hour
  fall to 4.7 with the masks. Whichever band is chosen, the uncalibrated monitor is noisy on this camera.

## Conclusion

No clear gain from the whole rectangle on this set: not enough to change a default, and the extra false alarms are
small but real (+4% to +15% at the same threshold). `border` stays 25. No code change, no release.

## To re-run when the old camera's set is available

The old camera's 38 labelled prints (16 failed, 11.9 h of fine prints) are on the owner's PC, which was offline:
`C:\Users\coroz\Downloads\klippeye-misura.z01` and `.zip` (split zip: `zip -s 0 klippeye-misura.zip --out all.zip`), and
`klippeye-data.zip`. Steps:

1. Unzip into a folder of its own, keep only `recordings/` (and `reviews/`), no `camera.json`.
2. `python3 run.py <folder>` and `sweep.py <folder>` (from the scratch folder) (they call `replay.measure` with
   `border` 25, 37.5, 50 and the threshold sweep).
3. Decide on the sum of both cameras: change the default only if the whole rectangle (or 37.5) catches more failures at
   the same false-alarm rate on the larger set, and costs no more than about 10% more false alarms. Re-check that
   `monitor_core.apply_config` keeps `border` in percent and that a settings test pins the default.
4. If it changes: a test that fails first, `VERSION` 1.163.1, CHANGELOG.

## The old camera's set (1 Dec, evening)

The owner's PC came back on. `klippeye-misura` joined and unzipped, `camera.json` left out (no calibration), the same
`run.py` and `sweep.py`. It holds 19 recordings (8 failed, 6.9 h; 6.0 h of known fine time); the other prints of the
38 are answers without a recording and the replay cannot use them. Without a calibration there are no masks, so the
false-alarm rates are very high on both rows.

| Watched area (threshold as today) | False alarms/h | Failures seen | Mean delay |
|---|---|---|---|
| band 12.5 | 104.6 | 4 of 8 | 17 s |
| outer band 25 (today) | 129.7 | 6 of 8 | 49 s |
| band 37.5 | 148.4 | 8 of 8 | 27 s |
| whole rectangle 50 | 159.3 | 8 of 8 | 20 s |

At today's threshold the whole rectangle sees two more failures, for 23% more false alarms. At a matched false-alarm
rate it sees none more: band 25 at threshold 8 gives 14.4/h and 3 of 8; the whole rectangle needs threshold 12 for a
comparable rate (27.4/h) and also sees 3 of 8; at threshold 5 / 8 the pairs are 49.9/h 3 of 8 against 72.8/h 3 of 8.

Same conclusion as on the new camera: no gain that survives a fair comparison, `border` stays 25.
