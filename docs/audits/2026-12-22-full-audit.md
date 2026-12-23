# Full audit, 22 Dec 2026

The owner asked for a complete check of the project from top to bottom (code, look, logic, animations, functions,
repository, tests), a plan to fix what is found, and the fixes. Release audited: 1.201.1 (`main` at 2d775a5).
Fix plan: `docs/superpowers/plans/2026-12-22-full-audit-fixes.md`.

## What this repo does

A Flask service on the printer's Raspberry Pi that serves a one-page React dashboard, proxies Moonraker, and watches
prints with a camera (motion detection, a local model, online AI services). A separate notifier sends alerts and can
pause or cancel a print; an Android app wraps the dashboard.

Load assumed: one Raspberry (32-bit, Python 3.11, OpenCV 4.6), one to three phones or tabs open, the monitor checking
every 3 s during prints, months without a restart. Security is judged as for any Klipper owner who installs it at home,
sometimes reached through a VPN, with the optional password and guest link.

## How it was checked

- **Read in full**: the backend, the notifier, the install and update scripts, every JavaScript and CSS source of the
  dashboard, the Android app, `ml/`, the workflows, the English documentation.
- **A simulated printer**: the real Klipper (9ef7a5b, on a simulated board), the real Moonraker (b559b9a), KlippEye, a
  camera and nginx, driven from the page in a browser: upload, start, pause, resume, cancel, exclude an object, the
  queue, history, configuration files, emergency stop, macros, cameras, notifications to a fake ntfy server. This is
  what the tests' mock cannot show, and the worst findings below come from it.
- **Suites**: everything but the browser (0 groups failed), the 93 browser tests (all pass except the two checks of
  `settings_test` that fail in this container on `main` too), the install and update test (184 checks, 0 failed).
- **Other systems**: the backend and notifier tests with the package versions of Debian 11 and Debian 13; port 80 with a
  real nginx, with and without password, guest link and HTTPS.
- **The look**: every page and about 50 dialogs at 320, 360, 390, 1100 and 1440 px, in light and dark, in several
  languages; the contrast of small texts measured in the 14 looks; keyboard focus on 17 pages.
- **Outside the repository**: the sources of Klipper and Moonraker, the official pages of the nine AI services, of
  ZeroTier, ntfy, Telegram and Pushover, Apple's rules for certificates.

«Seen» means reproduced on the simulated printer, in the browser or with a script; «read» means found in the code.

Numbers 81 to 105 were found later, while the fixes were being made: the same checks went on with an accessibility checker,
wrong data sent to every route, the dictionaries compared with themselves, and the simulated printer set up as other
printers (a minimal one, a delta, two extruders, no camera).

## Findings

### Must fix

**1. The cameras page never saves anything on a real printer** (seen)
- Where: `frontend/src/app/59p-cameras-settings.js:35,42`.
- What this is: Settings → Camera adds, changes and removes the cameras kept by Moonraker.
- Problem: it writes to `/server/webcams/post_item` and `/server/webcams/delete_item`. Those are the names of
  Moonraker's websocket methods; over HTTP the address is `/server/webcams/item`. Tapping any switch answers «Not saved:
  Not Found». The tests pass because `tests/ui/mock_server.py` serves the wrong addresses too.
- Fix: the right address, the same in the mock, and a test that compares every Moonraker address the project uses or
  fakes with Moonraker's own list.
- If we skip it: nobody can manage a second camera from KlippEye.

**2. The local model never judges alone while the picture keeps moving** (seen, simulation)
- Where: `backend/monitor.py`, `_local_look`.
- What this is: when no online service can answer (no key, quota used up, no internet), three «sure» looks of the local
  model must propose the pause (the owner's rule of 1 Dec).
- Problem: a motion trigger with a doubt sets `why = "motion+local"`, which skips that rule, clears the count of sure
  looks, rests 90 s and asks nobody. Spaghetti moves, so it always triggers: 30 simulated minutes at score 95 gave 19
  questions to nobody and no verdict. With the online AI switched off the first verdict comes after 96 s instead of 30.
- Fix: when nobody can answer, do not ask, do not clear the count and do not rest.
- If we skip it: a failed print goes on to the end, exactly when there is no other help.

**3. Five of the nine AI services do not work with the model KlippEye proposes** (official pages, 22 Dec)
- Where: `backend/ai_services.py`, `PROVIDERS` and `chat`.
- Problem: Together, Fireworks and Meta no longer serve the default models; OpenRouter's monitor model has an id that
  does not exist; OpenAI switches `gpt-4o-mini` off on 14 January 2027, and its newer models refuse `max_tokens` and
  `temperature`, so choosing one from the list fails at every question. Fireworks' page for the key is a 404 and Meta's
  service moved to another address. With finding 6, the monitor then never judges.
- Fix: the models served today, OpenAI's `max_completion_tokens`, the new addresses.
- If we skip it: who uses one of these services gets «AI error» at each alarm.

**4. An input shaper saved in KlippEye is undone by the next SAVE_CONFIG** (seen)
- Where: `frontend/src/app/57b-shaper.js:228`, `saveShaperSetting`.
- What this is: «Save» writes the chosen shaper in printer.cfg and applies it at once, «no restart needed».
- Problem: Klipper keeps its own copy of the saved block in memory and writes it back whole. «ei 61.8» saved from the
  page, then a bed mesh saved with SAVE_CONFIG: the file and the printer are back to «mzv 50.0», with no message. After
  a measurement Klipper also holds its own pick, and SAVE_CONFIG writes that one over the person's choice.
- Fix: after «Save» ask to restart Klipper and say why; never during a print.
- If we skip it: people print with a shaper they did not choose and cannot tell.

**5. «Time left» is cut on every phone** (seen)
- Where: `frontend/src/css/45-print-progress.css:56-59`, `PrintBigFigures`.
- Problem: «3 h 47 min» needs 168 px and has 122 at 390 px wide, 142 at 430. Above one hour the most important number of
  the print card reads «3 h 47…» in every language; in English «Ends at» is cut too. The same happens in the tiles of
  Files → History → Statistics.
- Fix: small units, smaller figures on phones, and a test that no figure is wider than its box.
- If we skip it: the first thing everybody looks at during a print is unreadable.

### Should fix: the monitor

**6. A service that fails in another way is never out of use** (read). Only «cannot connect», 401 and 403 put a service
to rest. One that answers 404 (retired model), 400, 5xx or times out stays «usable»: each alarm ends in «AI error» and
the local model never judges alone. Fix: when the whole chain has just failed, count nobody as usable for ten minutes or
until one answers.

**7. A question about a part the toolhead always hides is thrown away** (seen, simulation). `_put_off_when_hidden` drops
it after 90 s: with the part always covered, 0 questions in 30 minutes. Fix: after the wait, ask anyway.

**8. Models that think can spend the whole answer thinking** (official pages). The monitor allows 900 tokens for the
answer; Gemini 3.8 Flash, Claude Haiku 5.5 and GPT-6 count their thinking in it, and an answer cut there is «not
readable». Fix: more room for the services that think, the same as today for Groq (its free plan counts the room asked).

**9. The badge says «waiting for a print» during an alarm** (seen). `headerBadgeFor` looks for «idle», «complete» or
«error» anywhere in the status, and the status holds the AI's own words («the print is not complete»). Fix: read only
the monitor's own lines, from their start.

**10. A label taken away leaves its pictures in the personal layer** (seen). In `api_recording_label` the branch that
forgets the copies is never reached: the layer goes on learning from a judgement the person removed.

**11. «It failed», without the moment, teaches the opposite** (seen). The recording is marked failed at its last second,
so its 25 examples enter the personal layer as «fine». The dashboard sends no moment whenever the slider is not touched.
Fix: keep «failed» with no moment and learn nothing from its pictures.

**12. One torn line hides a judged recording** (seen). After a power cut the last line of `frames.jsonl` is half
written, and `labelled_prints` drops the whole recording. Fix: skip the line.

**13. Parts with straight walls have no expected zone** (seen). Without object labels the zone is built from the end
point of each move only: a hollow 100 mm box gives a zone of 1×1 mm or none, and its walls count as false alarms. Fix:
points along the move.

### Should fix: talking to Moonraker

**14. «Unknown» instead of the reason** (seen). With Tornado 6.5.3 and later, every refusal with a line break in it
reaches the page as «Unknown»: Klipper's «Extrude below minimum temp. See the 'min_extrude_temp' config option…» is one
of them. The text is still in the answer's `traceback`. Fix: put it back in the proxy and in the backend's own calls.

**15. Addresses that do not exist** (seen). `/server/files/content`, `/machine/files/upload`, `/printer/config`,
`/machine/save_config` and the method `server.gcode_store.subscribe` are not Moonraker's. Opening a file always starts
with a 404; a refused save shows the last try's error instead of the first; the console, believing the websocket is not
live, reads the whole store twice a second.

**16. SAVE_CONFIG from the top bar** (seen) sends two requests, reads neither answer and says «sent, restarting» when
Klipper refused. During a print it does not say that the print will be lost.

**17. Any error with «print» in it reads «a print is running»** (read), for example one that quotes the folder
`printer_data`. Fix: Moonraker's real words («Klippy is printing», «currently updating», «currently in use»).

**18. On port 80 a phone on the VPN is refused** (seen). KlippEye passes the phone's own address on, and Moonraker
answers 401 to an address outside its trusted networks (Tailscale's are). On port 8085 the same phone works. Fix: stop
passing `X-Forwarded-For` and `X-Real-IP`: KlippEye has already decided who may enter.

**19. The owner's session cookie reaches the camera and Moonraker** (seen, port 80 with the password on). A camera on
another machine receives it with each picture. Fix: take the cookie out in the nginx site.

**83. A page on another website can command the printer when no password is set** (seen). Moonraker runs Klipper's
commands with a GET too, and over plain http a browser does not say which page a GET comes from: an image or a link with
`/printer/emergency_stop` in it, opened at home, stops the printer. The guide promises that such commands are refused.
Fix: a GET under `/printer/` only reads.

### Should fix: commands

**20. A retained MQTT «pause» runs again at each reconnection** (read). The client ignores the message's retain bit.
Fix: drop retained messages on the command topics.

**21. A refused command looks done** (seen). «Extrude 5 mm» with a cold nozzle, a macro, a mesh action or the vibration
profile show the success message at once, and the console writes an «ok» that nobody said. Fix: the message after
Klipper's answer.

**22. Pause, Resume and Cancel give no sign that the tap arrived** (seen) while Klipper is busy heating or homing: up to
10 s, and more taps are ignored in silence. Fix: a busy button until the answer or the new state.

**23. The fan** (seen). A drag the browser interrupts leaves its listeners behind, and the next tap anywhere on the page
sets the fan («M106 S255»). The number box sends every keystroke: typing 80 sends 8 % first, clearing it stops the fan.

**24. The temperature window** (seen): an empty box and «Set» switch the heater off, 999 is sent as it is, and a refusal
is not shown. The other window (chart) already checks all this.

**25. Names with spaces** (seen). `SET_FAN_SPEED FAN=Chamber fan` is «Malformed command»: Klipper knows the object by one
word only, the last or the second depending on its kind.

**26. Camera calibration** (seen / read). A refused jog leaves Klipper in relative moves (`G91` with no `G90`); leaving
the page keeps the one-hour idle timeout, so heaters and motors stay on longer than the printer's owner chose.

**27. KLIPPEYE_UNLOAD_FILAMENT stops half way** (seen): 80 mm in one move is over Klipper's default limit of 50, after
heating and pulling 15 mm. Fix: shorter moves.

**28. No announcement without `[respond]`** (seen). `RESPOND` exists only with that section: without it the filament
change is never notified. Fix: `action_respond_info`, always there.

**29. The queue promises what Moonraker does not do** (seen). By default Moonraker does not start the next job by itself:
«Start the queue» during a print says «Queue started» and nothing ever starts; «Add and print» does not print. Fix: read
Moonraker's setting and say how it is.

**30. A scheduled print whose start answers late is written «missed»** (seen) although it started.

### Should fix: what the pages show

**31. Progress counts the file's header** (seen). With the picture in the file, a print shows 10 % while the nozzle is
still heating, and the notifier sent «56 % done» one second after the start. The AI monitor compares the same number with
its «minimum progress», so with such a file it starts watching during the bed mesh, when the bed is still empty. Fix:
Moonraker's own formula with `gcode_start_byte` and `gcode_end_byte`, in every place that shows or uses the number.

**96. The time left differs between the page and the phone** (seen). Home averages three estimates (file, filament, slicer), the
notifications and Home Assistant use the file alone. At 9 % of an 8 minute print Home said 9 minutes and the notification
«10 minutes left» still waited. Fix: one rule for all of them.

**32. Filament weight** (seen): 1.24 g per metre is wrong (it is about 3), so a 4 g print reads «2g». Moonraker already
gives the slicer's weight.

**33. States** (seen): a paused print is still titled «Printing» on the phone; with Klipper in shutdown the computer's
top bar says «Ready» in green.

**34. Opened with the printer off** (seen), the page shows 0.0° and X 125.0 Y 125.0 Z 5.0 as if they were real.

**35. «How did it go?»** (seen) is the main button of the finished card also when there is nothing to judge (a tap
answers «Nothing to answer»), and it touches the line above.

**36. Cards that never end loading** (seen): Host and Updates, when Moonraker does not answer. The MCU card says
«Connected» in green in any state (read).

**37. The power menu** (read) says «A print is running: it will fail!» also for services that do not touch the print.

**38. The page can reload during an upload** (read): after ten minutes in the background, or when Klipper comes back.

**39. Messages that never appear** (seen): `toast.error` and `toast.success` do not exist, so «Learn now», «Import» and
«Forget» in the AI pages end with a script error.

**40. Text lost on closing** (seen): a note in the history is saved only when its field loses focus; Escape and the
phone's back button lose it. The same pattern is in the notification texts, the console filter, macros and materials.

**41. Materials** (seen): after renaming one, the tap on its temperature loses the keyboard.

**42. Settings menu** (seen): the «Home Assistant / MQTT» line shows the AI monitor's summary.

**43. The history** (read) is read whole, up to 2000 jobs, every 30 s while its page is open.

**98. A printer with many files** (measured, processor slowed 4 times). The Files page draws every file at once: with 1000 files it
does not answer for 1.4 to 2.8 s. Sorting by print time reads each file's data one by one and draws the whole list again
each time: with 300 files 83 s, 647 requests. Long lists also cost while nobody touches the page: every row builds a new date
formatter at each redraw, about once a second, and 300 configuration files or 400 timelapse videos keep half of the slowed
processor busy (4 to 7 % on the other pages). Fix: 60 rows and «Show more»; the data folder by folder, in one request each; one
date formatter kept in memory.

**44. iPhones before iOS 16.4** (read) get a blank page: two expressions use a syntax their Safari cannot read.

**45. Messages at the bottom** (read) are not announced by screen readers.

### Should fix: languages

**46. Notifications in Dutch, Czech, Japanese and Turkish are in English** (read). The texts are kept in a second table in
the notifier, with ten languages.

**47. Italian words in every language** (seen): the log report («avviso», «nota», «voce»), «g» for days, «predefinito»,
«foto/s», «ESITO». English ones in every language: «Layer», «Console», «Password», «Download», «Home», and others.

**48. The log report's colours and counts** (read) work only in Italian and English, and «API key not set» is recognised
only in those two.

**49. Log dates** (seen) are always day/month: 05/10 reads as May 10 in English.

**50. The ZeroTier guide** (official pages) describes the old site: a new account finds other names at
central.zerotier.com.

**81. Dictionaries that disagree with themselves** (measured), about 180 texts: 19 Dutch ones lost the space at their start,
so two words stick together; six languages mix «tu» and «vous»; the Portuguese is Brazilian with some European words;
Polish and Chinese mix two kinds of quotes.

**97. «One» written with the plural** (read), in nine places: the second file of the queue goes «after the 1 already
waiting», one package to update is «1 packages», deleting one recording says «the pictures of 1 prints». The other counts
have a text of their own for one.

### Should fix: the look

**51. Small texts on the glow** (measured): 2.7 to 3.8 in Aurora dark, 3.3 to 3.5 in Dusk dark, just under 4.5 in six
others (4.5 is the readable minimum).

**52. At 1100 px the state covers the «System» tab** (measured) during a print, by up to 40 px in Italian.

**53. The temperature chart's hours run into each other** (seen) with a 12-hour clock.

**54. The nozzle's target goes to a second row** (seen) at 100° and above, only in that tile.

**55. Warning and danger bars in the look Cloud** (seen) have the accent's gradient.

**56. The save bar of the timelapse settings** (seen) is see-through: its text lies on the fields under it.

**92. Questions taller than the screen cannot be answered** (measured). The «Confirm print» window with its warnings, and the
one of a maintenance reminder, are centred and do not scroll. On a 320 x 568 phone, or on any phone held sideways, «Cancel»
and «Print» end up below the screen; at 360 x 640 they are cut.

**94. Home rearranges itself while it opens** (measured). Opened on the phone during a print, it first draws the cards for «nothing
prints» and after 0.8 s puts the print card on top (layout shift 0.51: 0.1 is good, over 0.25 is poor). At rest «Next prints»
arrives a second late and pushes the cards under it by 288 px. Fix: Home waits for the first answer, for 0.8 s at most, and
«Next prints» keeps its place while its files are read.

**95. A light page opens black** (measured). The mode is applied by the page's script, which comes last: with «Light» chosen
every opening is black for 0.75 s and then jumps to white (2.4 s the first time; processor 4 times slower, 20 Mbit/s). Nothing
says that the page is loading. Fix: the mode and the look are read before the page is painted, and the logo appears when the
wait is over 0.4 s.

**99. The name in the top bar is cut on large phones** (measured). From 421 to 468 px of width (the largest phones on the
market are 430 and 440) «KlippEye» reads «Kl…», and from 341 to 352 px it loses its last letters. The smaller buttons
of the bar stop at 420 px and at 340 px. Fix: up to 479 and 359 px.

**100. Texts that lie on one another** (measured in ten languages). During a print the badge «Online AI: CONTINUE» covers the
monitor's state in the strip of Home: at 320 px in every language, in Russian and Ukrainian up to 375 px. In German and
Italian the text of «Pause the queue» leaves its button and lies on «Empty»; in German the four home buttons of the Motion
card lie on one another; in French two headers of the temperatures table do. Fix: a shorter badge on narrow screens, buttons
as wide as their text, shorter words.

**101. Short words with the wrong meaning** (read in the 13 dictionaries). An English word with two meanings got the wrong one.
The state «Open» of an endstop is the command «open it» in every language but Italian. The red button «Checked: home», which homes the
printer, says «start page» in German, French and Spanish. The heaters' «Power» is the electricity supply in ten languages,
«750 g left» is the left-hand side in four, the queue's button «Empty» is an adjective in nine. Fix: about twenty words.

**102. The PID result is stuck to its names** (seen in a test's picture). After «Calibrate PID» the window writes «Kp22.865»,
«Ki1.292», «Kd101.178»: the row (`43b-pid.js`) has no space between the name and the number. Fix: the name on the left,
the value on the right, as in the other lists.

**103. «Time left» stays high at the end of a print** (measured on simulated prints). Home averages three estimates: the
file's progress, the filament and the slicer's total. When the slicer expects 4 hours and the print takes 3, the first two
fall to zero and the third stays at one hour, so Home says «21 min» with 2 minutes left. A notification rule «10 minutes
left» that reads the same figure would never fire. Fix: the slicer's estimate counts less as the print goes on.

**104. The history stops at 200 prints** (read, in Moonraker's code). Moonraker's `count` is the number of jobs in the
answer, and the page took it for the total: it stopped after the first page of 200. The list, its search, the statistics
and the charts left out everything older without saying so. Should, dashboard. Fix: stop only on a page shorter than asked
(2000 jobs at most).

**105. A file listed before Moonraker has read it stays without its figures** (read). The answer of
`/server/files/metadata` is then a 404, which the page kept as empty metadata: no time, weight or picture while the page
stays open. With `enable_object_processing` the scan of a large file lasts minutes. Nice, dashboard. Fix: do not keep an
answer that is an error.

### Should fix: systems, install, documents

**57. Debian 11** (seen), which the guide says is supported: the app's icons and the plugins' pages answer 500 (Flask 1.1);
the local model does not load (OpenCV 4.5.1 has no HardSigmoid), so there is no local monitor; Wobblescope's late
answers read «not reachable» (Python 3.9). CI tests Debian 12 only. A form of the same model that every version reads,
with the same results to four decimals, was tried.

**58. Without IPv6** (seen) `klippeye web main` is refused: nginx cannot open `[::]:80`.

**59. After a power cut that damages git** (seen) `klippeye update --force`, the remedy the log advises, fails and blames
the internet connection.

**60. The HTTPS certificate** (Apple's page): ten years and no «server» purpose. iPhones and Macs refuse one over 825 days
or without it.

**61. What leaves the Raspberry** (read). The guide's list leaves out Telegram, Discord, Pushover, e-mail and Gotify
(four of them get a camera picture), Firebase, MQTT and the app's download; README and SECURITY.md say that no picture
leaves with the local model only, which is no longer true with those services.

**62. Two outdated lines in the guide** (read): in the app a plugin's page opens in the browser since 1.10.4; the scenes
called fine are remembered for ten minutes, not hours.

### Should fix: printers different from the owner's

**85. Only two fans can be changed** (seen), the ones called «Part Fan» and «Aux Fan». Any other `[fan_generic]` (chamber,
exhaust, filter) is shown without its slider, though Klipper lets a person drive it.

**86. A heater or a sensor with a space in its name is not shown** (seen): `[heater_generic Chamber heater]` is missing from
the temperatures, so nobody sees that it is on.

**87. A delta has the wrong limits** (seen). They are read from `[stepper_x]`, which a delta does not have: the page sends
«X 200» where Klipper stops at 100, and turns -50 into 0.

**88. With two extruders «Nozzle» shows one and changes the other** (seen): `M104` acts on the extruder in use. «Cool down»
after a print leaves the second nozzle and a heated chamber on; the macros that load and unload look at the first
nozzle's temperature.

**89. Without a camera the picture is an error's raw text** (seen). The camera as it comes is a WebRTC page: when nothing
answers there, Home shows `{"error": …}` in a black box. The other kinds of camera say «Camera not reachable…».

**90. A file with several materials shows a raw list** (seen): «["PLA","PETG"]» in the file's details, the history and the
computer's file page. The spool card compares its spool with that text and says that the material differs.

**91. What printer.cfg lacks for printing is told nowhere** (seen): without `[pause_resume]` Pause and Cancel do nothing, and
without `[display_status]` the slicer's progress is lost. Moonraker says it in `/server/info`
(`missing_klippy_requirements`); the dashboard reads that answer and drops the field. In the same card Moonraker's own
warnings show their line breaks as «<br/>».

**93. A Moonraker that asks for a login is told nowhere** (seen). When `moonraker.conf` does not list the Raspberry itself in
`trusted_clients`, or has `force_logins: True`, Moonraker refuses every request of KlippEye. Home then shows 0.0° and «waiting
for Klipper data», Files «0 files», and nothing says why. Fix: a banner that names the two lines to change, and the same in
the diagnosis.

### Nice to have

63. **Monitor**: «real_print check err» in the log every few seconds while Klipper is off; the AI page says the calibration
is not used when only the masks are off; the personal layer is measured on neighbours of its own training pictures.
64. **MQTT**: no check that the broker still answers; pause and resume run in the thread that reads.
65. **Notifier**: a service that refuses the picture loses the notice (try again without it); e-mails have no `Date` and
`Message-ID`; a Chinese colon is left at the end when there is no text after it.
66. **Port 80 and HTTPS**: `web restore` puts back an old copy of the site and loses what was added since; a damaged
`https.json` stops the service at start; the page sends to port 8085 also for a second printer's KlippEye.
67. **Cameras**: importing one from the printer drops its rotation and says nothing.
68. **Commands**: emergency stop waits 0.1 s before sending; «Restart Klipper now» and maintenance «Remove» fail in
silence; «Cool down» does not ask when the print's state cannot be read; a pin slider jumps back when dragged twice;
moving a queue row while another leaves moves the wrong one; the calibration's size dots send values out of order.
69. **Forms**: password fields are not a form (Enter does nothing); a decimal comma in a material is saved as 0; a Z-offset
step can be lost; Escape while typing closes the whole guided set-up; the desktop editor keeps the old path of a file
renamed or deleted from the list; the G-code viewer's arrow keys go past the last layer.
70. **Lightness**: one request per light every 1.5 s, doubled in full screen; the whole bed mesh every 2.5 s; the detail
of an ended recording every 30 s; on port 8085 the page tries a websocket that is not there every few seconds.
71. **Texts**: «press «All right» at the bottom» (it is at the top); the guide's «zoom in with two fingers», which the app
does not allow; decimal points in every language in two lists; «Tonight 23:00» next to 12-hour times; the group colour
«Violet» that follows the accent.
72. **Pictures and layout**: square corners on «Guided set-up»; grey arrows in number fields on the computer; the camera
picker's empty gap with several cameras; «Cancel print» alone on a row at 1100 px; texts touching the button's edge
(German, three places); the snowflake of Temperatures alone at 360 px; the «not answering» pill over the page's title;
«Updated» twice; the small clock in the file menu; no space above «Exclude»'s question; 3D mesh labels one over the
other; wide titles of Dusk and Phosphor that push buttons to a second row; the previews of the looks in Block, Visor,
Phosphor and Paper, and in light mode; a hint 6 px off; Config's «/» and «..» chips.
73. **After a Moonraker restart** the temperature chart starts with a line from 0°.
74. **CSS**: two variables that do not exist; a rule written twice; comments that no longer match.
75. **Keyboard and screen readers**: no visible focus on three fields; the fan's lock, the pad's home button and ring, the
colour wheel and the calibration's magnifier not reachable; progress bars, fan slider, 3D view, macro fields and the
print's «Recent files» button without a proper name; card titles are not headings; buttons marked as list items.
76. **Android app**: removing a printer keeps its notifications; «Open in a new tab» replaces the dashboard with the
picture; two printers on the same ntfy server use the first one's token.
77. **`ml/`**: the training notes start from a file that `train.py` now refuses; the Colab notebook linked from the English
README is in Italian and describes the old rule for doubtful pictures.
78. **CI**: `release.yml` uses `actions/checkout` without a pinned commit, with write permission.
79. **Leftovers**: compatibility code for old layouts and lights in the dashboard, the fallback word «sviluppo», hidden
empty blocks, header comments with old Italian page names.
80. **Documents**: CONTRIBUTING names two of the notifier's seven services; DESIGN.md forbids capitals that three looks use;
CLAUDE.md's Groq quota (now 100 questions a day).
82. **Wrong data** sent to the service (17,354 requests to its 133 routes): nothing is damaged and nothing outside its folder
is read, but 14 routes answer 500 where 400 is right (a JSON body that is not an object, a port `Infinity`).
84. **The system's high-contrast mode**: no switch or slider can be seen, buttons have no edge, and nothing says which page
or choice is the selected one.

## Decisions to keep, and the owner's calls

- Kept: one page with all languages; commands have no time limit; «Files», «Host» and other words left in English in
  some languages; the AI's question scrolls below the camera on the computer (1.67); the menu «Calibrate» in English.
- The owner's call: a guest sees the command buttons and gets «Guests can only look» on a tap. Hiding them would touch
  every page; the plan has it as an optional task.
- The app's target SDK (34) and its foreground service are fine outside the Play Store.

## Verdict

The base is sound: 184 install checks, the browser suite and the access rules hold, and nothing found here opens the
door to a stranger. What fails is where KlippEye meets the real Moonraker and Klipper, because the tests'
mock agreed with the mistakes. Fix the five Must first, then make the mock honest (14, 15), then the rest by area.

`Lean:` about 400 lines and no dependency can go (the notifier's language tables, the fallbacks to addresses that do not
exist, old-layout compatibility).

`Not checked:` a real Raspberry, a real phone, a real iPhone, real sends to Telegram, Discord, Pushover, Gotify and e-mail,
real answers of the AI services (no keys here), the Android build, training a model.
