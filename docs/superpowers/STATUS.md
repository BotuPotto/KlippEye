# Where each topic stands

What is open, what the owner decided, what was never tried. The history of every change is in `CHANGELOG.md` and in the
plans. Update this at the end of each piece of work, and take out what is closed.

Last update: 31 December 2026, release 1.213.2, app 1.10.5. The online AI can watch a print
(`specs/2026-12-28-online-method-design.md`; the measured numbers are in `.claude/rules/ai-monitor.md`). No plan is
running: `plans/2026-12-30-layer-pause-files-materials.md` is done.

## Waiting for the owner

- How the online AI does on real prints, one look a minute with Gemini Decision 2 (1.207.0). The minimum confidence saved on
  the owner's Raspberry is the old one until «Automatic» is tapped.
- Google's rules for the Gemini API (in force since 23 March 2026) allow «only Paid Services when making API Clients available
  to users» in the European Economic Area, Switzerland and the United Kingdom, and say the API is «not for consumer use». In
  KlippEye each person uses a key of their own; whether that is allowed on the free plan is not clear. To settle before
  KlippEye is given to others with Gemini as the first service it suggests.
- About 10 more judged prints with the new camera («How did the print go?»). Then the choice for the motion layer and the
  per-printer learning below.
- How the monitor behaves with the current model (a trial since 1.135.0): ask after some prints. If it misses failures,
  put 20261116-1408 back from git in a patch release.
- After updating to 1.203.1 or later: on port 80 run `klippeye web main` once (the site file changed). With HTTPS on, the
  certificate is new: accept it in the browser, and in the app open Addresses and save. Install app 1.10.5 when it asks (a
  printer removed with an older app keeps notifying: add it and remove it again). Run the camera check from the
  calibration page once: an old «moved» state keeps masks and zones off until a good look.
- A native reader for the nl, cs, ja and tr translations, which are machine-made.
- Someone who never saw KlippEye following the install chapter on a real Raspberry.
- Not KlippEye: the Logitech C920 case (claude.ai chat, Fusion 360 script C920_M12_progetto.py) needs the lens holder's
  holes and the sensor's position measured on the real board.

## What the owner decided

- A print is watched by the online AI or by the Raspberry, as each person chooses, and pausing or cancelling by itself is
  their choice too: from the factory only a notification (28 Dec, 1.207.0).
- The mockups of the driver and probe cards are approved (25 Dec); LED Effect stays out for now.
- The same motions everywhere (1.202.0) and all six new looks (1.203.0) stay (24 Dec). A whole new UI does not: he turned
  down the three proposals of 24 Dec (the printer in 3D with each value on its part, the print as a video editor's timeline,
  an instrument panel with checklists), as he had the three demos of 17 Nov.
- Guests see the command buttons with the notice «Guests can only look»; hiding them is not wanted (24 Dec).
- The app's signing key stays in the repository, encrypted, with the password it has (24 Dec). Another place for it is
  still possible: `android/README.md`, «Signing».
- The names in the «Calibrate» menu stay in English (9 Dec).
- The pad's numbers are signed (+ up and right, − down and left) and written across their gap (1.191.1).
- When the online AI cannot answer, the local model judges alone (1.164.0; `.claude/rules/ai-monitor.md`).
- Kept on purpose when the compatibility code went: the Firebase channel and its refusal of a public topic, the fallback
  from waitress to Flask, the `vzbot` printer logo, second-printer instances (`--instance`).
- The tone of the Italian guide is approved (1 Dec).
- Still the owner's call: waitress accepts bodies up to 1 GiB (`SECURITY.md`).

## Only when the owner asks for it by name

The optional tasks of `plans/2026-12-01-missing-features.md`:

- O1, counting the taps of the 10 common actions. O2, power off after a print.
- O3, bed slingers with the camera on the frame, refused today (`bed_moves_in_y`). The way to do it:
  1. an option «the bed moves in Y»;
  2. a second set of points, a fixed detail on the bed tapped at several Y, fitted with `camera_model.fit_offset` (removed
     in 1.136.0, in git history before 7070fda) with base `(0, -y, 0)`, and the nozzle's points at `(x, 0, z)`;
  3. after the calibration everything on the bed shifts by the current Y (`frame_point`, the outlines of `print_zone`, the
     bed's box, the part, the local model's view of the bed), the toolhead's masks are at Y = 0;
  4. a step of the calibration, with its translations;
  5. tests with a simulated camera like `test_calibration_auto.py`. It cannot be tried on the owner's printer.

## The local model and the new camera

- The model in use is 20261118-2036 (threshold 0.90, temperature 2.965, levels 80/90). On the nine kept-out prints of the
  old camera (4 failed, 2.5 h, box `0,0.368,1,0.632`) the «monitor» row gives 0 false alarms an hour and catches 1 of 4;
  the model before it gave 10.5 an hour and 3 of 4. With the motion layer: 0 an hour and 2 of 4, before 4.8 and 2 of 4.
- The camera changed on 23 Nov 2026 (a wide front fisheye, calibrated with the 6 blobs). Everything measured before is for
  the old one. The new one's recordings are only for measuring, never for training.
- 30 Nov, 5 judged prints of the new camera (1.6 h, 2 failed; a third, `20261124-194453`, was judged failed only on 29 Dec): the motion layer gives 20 to 100 false alarms an hour,
  because the watched volume (the bed up to the nozzle plus `WATCH_ABOVE_MM`, 40) covers the rear rail, the light strip and
  the frame. The local model asks 0 to 0.7 times an hour and catches 0 of 2. Simulated, not done: `WATCH_ABOVE_MM` about 10
  with a lower score threshold (about 7 an hour, 1 of 2), ignoring the pixels near strong edges of the background (about 9
  an hour, 1 of 2), sensitivity 45 to 60 (7 to 15 an hour).
- Without a calibration, watching the whole rectangle is no better than its outer band, on either camera
  (`specs/2026-12-01-no-calibration-rectangle.md`).
- Learning on one printer (`specs/2026-12-01-per-printer-learning.md`): no gain on the new camera; on the old one a blend
  of 1.0 catches 2 of 4 kept-out failures with no more questions, and fine-tuning the head on failed examples 4 of 4 at 1.2
  questions an hour. The cameras disagree, so `BLEND` stays 0.25 until the full simulation with about 10 new prints.
- Training again: the data is ready on the owner's Drive. The spaghetti pasted by `--paste` looked fake: the next try pastes
  only the strands' own pixels and looks at the contact sheet before training (`ml/TRAINING-NOTES.md`).

## Measured for the AI monitor, not done

From the analysis of 26 to 28 Dec (on 1.206.1; public recordings and pictures of other people's printers, none calibrated).
On 29 Dec one 7.4 h recording and its 18 drawn tangles were run again on 1.208.6: the Raspberry's way gives the same results.
Nothing here is decided: ask the owner before starting one.

- Each zone of the local model's map against its own last 10 minutes, in place of the motion alarm and its rest: 25 of 36
  drawn tangles and 5 useless questions in 16 h, where the monitor gives 12 and 15. On real failures it is not proven: 4 of 8
  on one printer, with 3, 6 and 11 of 89 good sequences ringing in three counts. It would serve who lets the Raspberry watch.
- Longer background, shorter rest and a rectangle drawn on the bed: 29 of 36, but 43 useless questions. Not worth it.
- A camera frozen, dark or covered goes on as «scanning»: only a missing picture is told.
- How much of a print was really watched is never said.
- The nozzle that prints nothing (a clog) is seen by the camera late; Klipper's own values are not looked at. A filament
  sensor's runout is told already.
- Which object failed is not said, though the outlines are known and one object can be excluded by hand.
- Ten small networks tried as the local model: none is clearly better with so few real failures to learn from.

## Never tried on real hardware

- The Raspberry: that KlippEye restarts by itself after an update with the printer idle; the install on a real Arch or
  Fedora; the panel of a plugin that sometimes needs a second open; the order of the cards carried over from an old phone
  on two addresses; 1.203.1 with the newest Moonraker (tried on a computer, with the real Moonraker of 24 Dec and nginx).
- The plugins on a real printer: the words Shake&Tune writes in the console and the names of its graphs, Wobblescope's
  answers, the phase correction's verify sweep under a lowered speed limit (refused for now); the motor drivers card with TMC
  Autotune on a board (tried with the plugin's own file, and what it writes was given to the real Klipper with the real
  plugin); the calibrations of the probe card, and Beacon or an eddy probe at all (tried with their real code in the real
  Klipper, the boards and the bed made of software; the owner's Cartographer has given the card the precision of its touch).
- A phone: the dashboard inside the app (the simulated Android's web view stops at start with any page), the keyboard over
  the console's field and with a long menu (1.206.1 was tried on a simulated touch screen), rotation and split screen
  during an update, the signer check on Android 9, 10 and 14, how «hold to cancel» and the shake of a wrong password look,
  whether a swipe can start on the Home camera (an iframe takes the touch), the 3D view of a large G-code file, scrolling
  on a slow phone with the textures of the Layer and Alloy looks.
- An iPhone; a screen reader (TalkBack included); the disabled main button in the soft look.
- The pause at a layer (1.209.0) on a real printer with a real slicer: it was tried on the simulated printer, with the real
  Klipper and a file written for the test.
- G-code folders, rename and move (1.210.0) on a real printer and a phone: tried on the simulated printer, with the real
  Klipper and Moonraker, and in a browser.
- Several G-code files selected, moved and deleted (1.211.0) on a real printer and a phone: tried in a browser, and the
  Moonraker calls on the simulated printer.
- A material's chamber temperature and G-code (1.212.0) on a real printer with a real chamber heater and a phone: tried on
  the simulated printer, with the real Klipper, and in a browser.
- The online AI watching a real print (1.207.0). On the simulated printer, with the real Klipper and Moonraker, it was tried
  with a pretend service (the notice, the second look, the automatic pause and cancel, the Raspberry taking over when the
  service stops) and with Qwen3.5-4B on Ollama (the notice and the second look). Its question was tried with the real Gemini
  Decision 2 on the owner's judged prints and with open models on a computer, not through LM Studio.
- Services: Home Assistant itself (a real mosquitto broker was used); real answers of the other AI services; real Telegram,
  Discord, Pushover, Gotify and encrypted e-mail (only stand-ins).

## Known and left as they are

- With Moonraker on another machine the config editor, the logs, the shaper files and the macros do not work: they read
  the printer's files on this Raspberry, and would have to go through Moonraker's file API.
- What a plan left out is written in it: the app's findings 20 and 21 and the repository's 2 and 9 (plans of 14 Dec), the
  small things at the end of the plan of 22 Dec. The 80 «Nice» findings of 24 Nov were never gone through one by one; two
  whole audits came after.
- An effect that runs but draws black for long (a heater effect with the nozzle cold) shows the light on: a running effect
  counts as on, or the button would blink with the effects that pulse. The owner's effects never do it. Found on 30 Dec with
  the real klipper-led_effect; the way: off once the strip has been black for about 5 s, and «on» also stops the effects.
- The calibration's `method` parameter stays: a test pins its 400 for «detail».
- The 262 old branches were deleted from GitHub on 24 Dec. The 8 that were not wholly in `main` are in a git bundle the owner
  has, `secure-name` among them (a DuckDNS name with a Let's Encrypt certificate, the only work found nowhere else).
- `docs/GUIDE.md` and `GUIDA.md` have no chapter for the Motor drivers and Probe cards.

## Plans and audits

All done. The plan has the tasks and what was left out, the audit the findings.

| Date | What | Plan (`plans/`) | Audit (`docs/audits/`) | Releases |
|---|---|---|---|---|
| 30 Dec | pause at a layer, G-code folders, fuller materials | `2026-12-30-layer-pause-files-materials.md` | | 1.209.0 to 1.212.0 |
| 25 Dec | the motor drivers and the probe cards | `2026-12-25-drivers-and-probes.md` | | 1.204.0 to 1.206.0 |
| 22 Dec | full audit, 105 findings | `2026-12-22-full-audit-fixes.md` | `2026-12-22-full-audit.md` | 1.201.2 to 1.201.22, app 1.10.5 |
| 17 Dec | full audit, 70 findings, the backend split in parts | `2026-12-17-full-audit-fixes.md` | `2026-12-17-full-audit.md` | 1.198.9 to 1.198.23, app 1.10.4 |
| 17 Dec | the compatibility with old releases removed | `2026-12-17-remove-old-release-compat.md` | | 1.198.3 to 1.198.8, app 1.10.3 |
| 14 Dec | the repository's structure | `2026-12-14-repo-structure.md` | | 1.196.1 to 1.197.1 |
| 14 Dec | the app: HTTPS pin, bridge secret, robustness, 13 languages | `2026-12-14-not-checked-items.md` | | 1.197.3 to 1.197.6, app 1.10.0 to 1.10.2 |
| 9 Dec | hold to cancel, password feedback, swipe between pages | `2026-12-09-video-interactions.md` | | 1.189.0 to 1.191.1 |
| 8 Dec | interface audit, 17 findings | `2026-12-08-ui-audit-fixes.md` | `2026-12-08-ui-audit.md` | 1.187.2 to 1.188.4 |
| 8 Dec | tuning fixes | `2026-12-08-tuning-fixes.md` | | 1.185.0 to 1.187.1 |
| 7 Dec | tuning plugins | `2026-12-07-tuning-plugins.md` | | 1.176.0 to 1.184.1 |
| 1 Dec | missing features, 13 tasks | `2026-12-01-missing-features.md` | | 1.164.2 to 1.175.0 |
| 1 Dec | look and notes | `2026-12-01-look-and-notes.md` | | 1.158.0 to 1.164.0 |
| 24 Nov | full audit, every Must and Should | `2026-11-24-audit-fixes.md` | `2026-11-24-full-audit.md` | 1.137.0 to 1.157.1 |
