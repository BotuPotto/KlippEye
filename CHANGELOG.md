# Changelog

## 1.213.2

- **Files** shows the preview, the time and the filament of every file. Before, it read them for the 8 newest files of a
  folder on a phone and the 24 newest on a computer, and the others had a generic icon and dashes. The page now asks
  Moonraker for a whole folder at once, and downloads a picture only when it comes near the screen.

## 1.213.1

- **Files** has its buttons laid out as **Config** does: one **New** menu with **New folder** and **Upload files**, and
  **Select** next to it. On a phone they now fit on the title's line; before, the three buttons took two lines more.
- While you select files on a phone, **All** and **Done** sit next to the count, with **Move to…** and **Delete** under
  them. On a computer they are all on one line.
- On a phone, **Pause at a layer** is now under **Pause** and **Cancel print**, next to **See the layers**.

## 1.213.0

- Deleting a print file that waits in the print queue or in the scheduled prints now says so in the question, with the
  names. Before, it was deleted without a word: a scheduled print then did not start, and the queue stopped when it got to
  the missing file. It works for one file, for several selected and for a folder that holds one. You can still delete it.

## 1.212.1

- The self-repair of the program files could remove a lock git had just taken, for example at the start of an update, and
  write «Removed the git lock left by a sudden power loss» when no power had been lost. It happened when git let go of a
  lock at the very moment the script looked at it. A lock that is gone is now left alone.

## 1.212.0

- **Materials set the chamber too, and run your G-code.** In **Settings → Materials** each material has a chamber
  temperature, shown when the printer has a chamber heater, and a **G-code** button for a few lines of your own, such as a
  fan speed or pressure advance. One tap in the temperature window sends nozzle, bed, chamber and then the G-code. A
  chamber at 0 switches the heater off, as a bed at 0 does. The spool in use still sets nozzle and bed only.
- A page left open on one device no longer undoes what you just changed in a material on another one, as long as every
  material has a name of its own and none was added, removed or renamed in between.
- The print card no longer says «Pause at layer 12» for a pause asked in a print you cancelled. Klipper drops that pause
  at the first layer, so layer 12 was printed without stopping. Now the card says nothing is set and you can set it again.
- **Create the macros** for **Pause at a layer** now refuses, and says why, on a Klipper without `SET_PRINT_STATS_INFO`.
  Before, it wrote a configuration Klipper would not start with. If a file in your configuration folder already has that
  section, it names the file.
- **Back to the defaults** no longer runs off the edge of a narrow phone in the longer languages.

## 1.211.1

- The light button could stay on after the light had gone off, and a tap on it said «The light did not respond». It happened
  with LED strips driven by `led_effect` effects, for example when Klipper switched the light off by itself after a while
  without printing. KlippEye now asks Klipper for the colours of a LED strip every time. The state sent to Home Assistant had
  the same fault and is right too.

## 1.211.0

- **Several print files at once.** **Files** has **Select**: tap the files, then **Move to…** or **Delete** them
  together. **All** takes every file in the folder, or every file the search finds. While you select, a tap never starts
  a print.
- Delete asks once. A file that cannot be deleted or moved, such as the one being printed, stays selected, and the page
  names it and says why. The others go.
- If a folder's read failed after you had already left it, the next folder that could not be read said nothing. It does now.

## 1.210.0

- **Folders for print files.** **Files** shows one folder at a time, with **Parent folder** to go back up and **New folder**
  next to **Upload**. What you upload goes into the folder on screen. A search still looks in every folder.
- **Rename and move.** A file's menu, and the panel on a computer, have **Rename** and **Move to…**. A folder's ⋯ menu has
  the same two and **Delete**, which asks first and removes everything inside.
- A file or folder that is in the print queue or among the scheduled prints cannot be renamed or moved until you take it
  out of there, and the file being printed cannot either. A new name has to keep the file's ending (`.gcode`), and a name
  that is already taken is refused.
- The configuration files are checked the same way now: a rename or a move can no longer replace a file that is already
  there, also when it appeared after the page listed the folder.

## 1.209.0

- **Pause at a layer.** The print card has a new button, to put in a nut or a magnet or to change the colour. Pause at the
  next layer, or at a layer you choose: the print stops when that layer begins. Klipper does the pausing, so it works with
  every page closed.
- It needs two Klipper macros, `SET_PAUSE_NEXT_LAYER` and `SET_PAUSE_AT_LAYER`. If your printer does not have them,
  Settings, Printer functions creates them. Your slicer has to tell Klipper the layers with `SET_PRINT_STATS_INFO`.

## 1.208.8

- In Settings, a page opened right after a change made on another one could show the old value for up to 15 seconds. For
  example: you switch off «Ask the online AI when in doubt», open Local model at once, and find there the switch that only
  makes sense with the online AI. The change itself was saved. Now the page shows it as soon as it is saved.
- The guides, `SECURITY.md` and the notes say what the AI monitor does today: the online AI can watch the whole print, and
  the local model alone only ever proposes a pause.

## 1.208.7

- When the AI monitor raises an alarm its badge at the top of the page hops three times. It went up and down at a constant speed and looked stiff. Now it slows down on the way up and speeds up as it falls.

## 1.208.6

The windows on a phone, looked at in every language on a small screen (320 px wide).

- *Move to…* for `printer.cfg`: the warning pushed «Cancel» and «Move here» out of the window. It now scrolls with the folders and the buttons stay.
- *Change spool* cut the name of the spool and hid its number, so two spools of the same filament looked the same. Both now show whole.
- *Details* of a file or of a past print shows the whole name, and a long label no longer squeezes the values: a date stays on one line.
- The layers of a running print, the timelapse and the pictures: the name takes up to three lines. Beside «Follow the print» only its start was left.
- *AI monitoring*: a long status such as «the service's limit is used up, back at 14:05» shows whole. On a phone nothing opened the dots that cut it.
- *Settings → Notifications* and *Macros*: the title of an alert, or of a group of macros, goes on a second line instead of ending with dots.
- *Exclude an object*: the list no longer touches the buttons, and a name breaks after a dash, a dot or an underscore.

## 1.208.5

The windows on a computer that had not been looked at in every language yet, and the pages of the settings with their forms open.

- A short press on «Cancel print» shows «Hold to cancel the print». On the phone it was written over «See the layers», on the computer over the edge of the card. It is now above the button, on a background of its own.
- In the configuration editor a name such as `moonraker.conf` ended with dots in Russian on a narrow window. It now takes two lines.
- *Settings*: with a wide font «Configurazione guidata» broke in the middle of the word, and so did the French and the Ukrainian name. «Start» is now under the text, as «To check» already was.
- *Settings → Appearance*, on a computer: the two columns of cards have the same width. In the second one «Unità multimateriale» and other long names broke in the middle of a word.
- The windows that name a file («Confirm print», its actions, *Delete the file?*) break a long name after a dash, a dot or an underscore, as the list of the files does.

## 1.208.4

The pages and the windows on a computer, looked at in every language and in every state of a print, from 1100 px to a full HD screen.

- *Files* with prints in the queue: the queue took the place of the files. At 1100 × 680 two prints left 135 px for them, and with ten the queue went on under the console, where it could not be reached. The queue and the scheduled print now scroll together with the files.
- *Files → Timelapse* without the plugin: the end of the instructions was under the console, with no way to scroll to it. Now they scroll.
- After a print a hidden label made the *Device* page taller than the window. It had no visible effect; the page now has the window's height.
- On a window about 1100 px wide the name of the file ended with dots in the card of the print, running or finished. It now goes on below.
- In the configuration editor «Modified» left no room for the file's name on a narrow window, in Russian, German, French, Polish and Ukrainian. It now goes under the name.
- The window that chooses the macros of a group cut «Done» and «Deselect all» on a low window and on a small phone. The list is now shorter there.
- The title of the open console was in the middle instead of on the left, and the table of «More details» touched «Pause» and «Cancel print».
- A file's layer height is written «0,2 mm» where the comma is used, and its weight «12 g» with a space, as in the file's details.

## 1.208.3

The windows that ask a question and the pages of a running print, looked at in every language on a small phone.

- *Cancel print* said that file, progress and heaters would be reset. The file stays on the Raspberry, and the heaters switch off only if the printer's `CANCEL_PRINT` macro does it. The question now says so.
- After an alarm of the AI monitor, «Real problem», «False alarm» and «Ignore» came out of their buttons on a 320 px phone in almost every language. The buttons now go one below the other when they need to.
- The actions of a file were taller than a small screen: the first and the last, «Cancel» included, could not be reached. The list now scrolls between the name and «Cancel».
- During a pause, or with no print running, the line of the AI monitor on Home still showed the «CONTINUE» of the last look, which reads like an order. It is now shown only while the monitor is watching. An alarm stays.
- A cancelled or failed print says «Stopped after» and the time. It said «Printed in».
- The print's question shows the whole name of the spool on a narrow phone, where a few letters were left of it, and «Change» goes under it. The diameter of a spool is written «1,75 mm» where the comma is used.
- Beside a long title the round button that closes a window was squeezed, and so was the check mark of «Checked: the file suits this printer». Every icon now keeps its size.
- The titles of the first setup are no longer cut on a narrow phone. The question of the PID calibration begins with a capital letter.

## 1.208.2

Small faults in the pages, found by looking at each of them in every language.

- The icon of a button no longer shrinks beside a long label. It happened on narrow phones in *Printer functions*, *Appearance*, *Notifications*, *Updates* and on the button that saves an input shaper.
- Two buttons side by side go one below the other when the longest word of one does not fit. At 320 px, in German, «Zurückziehen» (the extruder) came out of its button; in French and German the button that saves the Z offset had lost its icon.
- The box with a fan's percentage and the searches of *Files*, the history and the spools can be tapped everywhere. A tap on the «%», on the lens or on the edge did nothing.
- *Printer functions*: a function set to «Macro» or «G-code» with nothing chosen yet said «Runs the macro .». It now says that nothing is chosen and that the button is not shown. The sentence about a light starts with a capital letter.
- One thing is counted as one: «1 effect», «1 line», «1 backup file», «1 model», «1 example». In Italian, Spanish, French and Portuguese the numbers of updates, hidden files, broken pictures and learned false alarms are written so that they read well with 1 too.
- Instructions name a button as it is written on it: seven did not, in Turkish, Japanese, Dutch and Czech.

## 1.208.1

In *Settings → Printer functions* the line under each function is no longer cut on a phone. A longer one, such as «Macro · LUCI_ON / LUCI_OFF · round button», ended with dots in almost every language. It now goes on below.

## 1.208.0

The pages of *Settings → AI monitor* are clearer, and several sentences that were wrong are right. The monitor itself judges prints exactly as before.

What was wrong:

- With the local model alone the page promised that «the AI looks again at a new picture» before a pause. That second look exists only with the online AI. The page now says what happens instead: three sure looks in a row, and never more than a pause.
- «Checks in a row» always gave the time between two checks with the online AI (120 seconds). With the local model alone it is 90.
- «Second opinion from another service» described the rule of when the Raspberry watches also when the online AI does.
- Without a key and without a local model nobody can judge the print, and nothing said so. The warning came only with the online AI switched off.
- The page said that a part of the bed «is not watched». That holds for OpenCV: the local model looks at the whole picture, or at the whole bed with a calibrated camera.
- The «?» of «How the Raspberry looks at the print» opened the guide at the camera calibration, and a few explanations pointed to pages that are somewhere else.

What changed place:

- The local model has a page of its own, next to *Camera calibration* and *Monitor thresholds*, with its switches, what it learned and the learning from your prints. The main page is shorter.
- *Recordings* is in a group of its own, «Measure the AI monitor»: it measures whoever watches, also the online AI.
- «The local model filters OpenCV's alarms» shows only when the Raspberry may ask the online AI, because otherwise it does nothing.

What is said now:

- When a defect is switched off you get no notification and nothing is done, but you still see it on the dashboard.
- The menu says that the AI monitor is off, and *Recordings* says that nothing is recorded while it is.
- The line about the notification service calls it that, where it only said «service».
- «Motion detection» and «OpenCV» were two names for one thing. It is always «OpenCV» now.

Next to a long title of the settings, on a narrow phone, the area to tap of the «?» went 6 px past the title. It stays within it now.

Gemini Decision has now been tried with the two questions of 1.207.3. On public pictures it had never seen it recognised 8 empty beds of 9 and disturbed none of 18 good prints.

## 1.207.3

Gemini Decision now recognises an empty bed better, with fewer false alarms than 1.207.2. That release told it the height of the print in both of its questions, and it then wrongly reported 3 good public prints of 23 instead of 1. Now only the second question, «what does it show?», says the height and that an empty bed is a failure. From 5 mm up, when the answer is «a part that came off» with a probability of 85% or more, KlippEye counts it as a failure of at least 90%, which is where it starts to warn you with the minimum confidence on «Automatic».

Counted on the answers Decision had already given, that makes 5 empty beds of 5 (3 with 1.207.2), 1 good print of 23 wrongly reported, and at least 13 failures of 16 as before. The 85% was chosen on those same pictures, so on others it may do a little worse. The two questions as they are sent now have not been tried with Google yet.

One of the 14 good prints counted in 1.207.0 had failed after all, at minute 14, and Decision was warning from minute 11. So on those 24 prints it noticed 10 failures of 11 and disturbed none of the 13 good ones.

`ml/try_decision.py` now counts the answers as the monitor does. It also asks about 18 good prints and 9 empty beds of other people's printers that Decision has never seen, and no longer tries the closer picture, which did not help.

Nothing changes for the other online services or for a model on a computer of yours.

## 1.207.2

The online AI now notices a part that came off and is no longer on the bed. The question told it that an empty bed is normal, because at the start of a print it is. It said so for the whole print, so an empty bed after two hours of printing was normal too.

From 5 mm up the question now says how high the print is, and that an empty bed is a failure. On five pictures of an empty bed a small model (Qwen3.5-4B) now reports all five. Without the height it reported none of the three we asked it about. On six good prints with a part that is hard to see, it wrongly reported one. On 39 public photos of other people's prints it reports 12 failures of 16 when told that they are 35 mm high, and 10 when told 6 mm (11 before). Either way it wrongly reports 3 good prints of 23 (2 before). Gemini Decision has not been asked the new question yet.

The height is the lowest the nozzle has been in the last minute, so heating or parking the head high above the bed does not count. If you print one object at a time, the height starts again from zero at each object, and up to 5 mm an empty bed is normal again.

The service now receives that height too, besides the picture and the question.

## 1.207.1

A chat model that looks at the print, online or on a computer of yours, now judges the picture in English and translates its sentence into your language at the end. 1.207.0 asked for the sentence in your language first, and a small model judged a little worse that way. On 72 pictures of other people's printers, with the sentence in Italian, Qwen3.5-4B now recognises 17 failures of 27 (16 before) and disturbs 1 good print of 45 (2 before). On a computer without a graphics card its answer takes about 5 seconds more.

Nothing changes with Gemini Decision, which answers with numbers only, or with the dashboard in English.

## 1.207.0

The online AI can now watch the whole print. *Settings → AI monitor* starts with «Who watches the print»:

- «The online AI» gets a picture of the camera every minute (or every 30 seconds, 2 or 5 minutes) and says how likely the print is failing. While no service can answer, the Raspberry watches.
- «The Raspberry» works as before: it compares the pictures, rates them with its local model and asks the online AI when in doubt, if you allow it. It stays the choice until you change it, because the other one sends a picture a minute to an online service.

KlippEye still only tells you, until you choose otherwise. «When it sees a problem» has three choices in place of two switches: «Only a notification», «Automatic pause», «Automatic pause and cancel». With the online AI the notification comes at the first look that sees a problem. A pause or a cancel waits for a second look, at a new picture 20 seconds later. After «False alarm» you hear nothing more until five looks in a row are fine.

With a Google key the monitor now uses Gemini Decision 2, a model that answers questions like «is the print failing?» with a probability. The free plan allows about 10,000 looks a day, enough for printing day and night. On 24 prints of one printer, with a look every minute, it noticed 9 failures of 10 and disturbed 1 good print of 14.

The question for the AI is new, for the online services and for a model on a computer of yours. It goes with one picture, so the switch «Also send the earlier picture to the AI» is gone. It asks what the AI sees, which kind of problem it is and how likely the print is failing. On pictures of other people's printers a small model (Qwen3.5-4B) recognised 10 failures of 15 with it, and 3 with the old question.

«Minimum AI confidence» is «Automatic»: 90% for Gemini Decision, 70% for the other models. If you ever changed one of the monitor's settings, the value you had stays: tap «Automatic» to use the new one. Layer shift and warping are no longer among the defects, because there was no picture of one to measure how often the AI is right.

A service that refused the key was left alone for ten minutes even after you put the key right. Now it is asked again at the next look. An alarm answered in the list of the alarms is no longer asked again on the print card. The note about Google's free plan now says that in the European Economic Area, Switzerland and the United Kingdom the pictures are not used to improve Google's products. Mistral is no longer listed among the free services: its free plan is not for programs like KlippEye.

## 1.206.1

On a phone a long list closed as soon as it opened, so in the app you could not choose the motor of a driver. A list with more than 10 entries opened with the cursor in its search field. That brought up the keyboard, the keyboard made the window lower, and the list closed.

The list now opens without the keyboard, which comes up when you tap «Search». With the keyboard open, the list moves into the part of the screen that is left.

On a computer, a menu no longer closes when another box of the page scrolls, such as the console at a new line.

## 1.206.0

The **Probe** card now works with Beacon and with Klipper's own eddy current probes, so you can calibrate them from the dashboard too.

With Beacon, «Calibrate» runs the scan with contact or with paper and saves it. With several models, a menu on the card uses another one.

With an eddy probe it goes through the coil current, the scan and the touch. Klipper has to restart after each one, so the step's button turns into «Save and restart». If the probe is also the Z endstop, the card says what has to be done by hand the first time.

A step that is running now stays on the screen when the connection drops for a moment, with its emergency stop, and a search that ended meanwhile says how it went. Before you calibrate a model again, the card says that its saved Z offset starts again.

On the **Motor drivers** card, «Save and restart» no longer loses a calibration or a mesh that was waiting to be saved. Both cards now read delta and `generic_cartesian` printers correctly.

## 1.205.0

A new card, **Probe**, for printers with a Cartographer. It is on the Control page on a phone and on the Calibration page on a computer. It shows the scan and the touch, their models, and how precise the last test was.

«Calibrate» goes through the scan, the touch and the save, one step at a time. Each step asks first and homes the printer if needed. While the plugin looks for the touch threshold, a window shows how far apart the touches were for each threshold tried, with the emergency stop in it. «Verify» measures the precision at the middle of the bed. The results are kept, so they are there after Klipper restarts.

## 1.204.1

With a Moonraker updated after 10 December 2026, a refused command said only «Bad Request». The dashboard shows Klipper's own words again, for example «Must home axis first». The words were still in Moonraker's answer, in another place.

## 1.204.0

A new card, **Motor drivers**, sets up TMC Autotune: you choose the motor each driver drives instead of editing `printer.cfg`. It is on the Control page on a phone and on the Calibration page on a computer. It shows on printers with a TMC driver where TMC Autotune is installed or already in the config. KlippEye does not install the plugin.

Drivers set the same way share a row, for example X and Y. A tap asks for the motor, how it should work (auto, quiet or performance) and the voltage at the driver. «Review and save» lists what will change and the lines that will be written. «Save and restart» writes them, keeps the earlier version of the file and restarts Klipper.

On the way it keeps the sensitivity of sensorless homing and turns CoolStep off on the motors of the phase correction. It refuses a motor and voltage that would stop Klipper at start. When the phase correction must be calibrated again, the card says so.

## 1.203.1

The buttons of the dashboard work with the newest Moonraker too.

Moonraker's latest versions (since 7 December 2026) refuse a command when the page it comes from is not at Moonraker's own address. KlippEye passed the address of the page on with every command. With the dashboard open at a name like `raspberrypi.local:8085` the readings kept arriving, but pause, cancel, temperatures, settings and the emergency stop were refused with «Forbidden». The automatic pause of the AI monitor was not affected.

KlippEye checks by itself where a command comes from before it sends it to Moonraker, so it no longer passes that address on. Nothing to change in `moonraker.conf`.

If KlippEye is on port 80 (the address without `:8085`), run `klippeye web main` once after this update: at an address Moonraker does not know, such as `printer.home`, the uploads were refused as well.

## 1.203.0

Six new looks in *Settings → Appearance*, for the dark and the light theme, on the phone and on the computer.

- **Layer**: a printed part. The cards have the lines of the layers, the buttons those of the infill, and the plastic takes your colour.
- **Blueprint**: a technical drawing, white lines on a ground of your colour. What is chosen is hatched and the progress runs on a ruler. By day it is ink on white paper.
- **Circuit**: a circuit board in your colour. The cards are black chips with their pins, and the main buttons are gold.
- **Alloy**: the front of an instrument in brushed metal, with round knobs and the readings in dark windows.
- **Steady**: greys only. Your colour marks what you chose, and any other colour means that something needs you.
- **Darkroom**: only red on black, the camera too, to look at a print in the night. Full screen the camera keeps its colours. By day it is black on white.

## 1.202.0

The motions KlippEye already had now play wherever the same kind of thing is.

- The marker of the tab bar, which stretches from the old page to the new one, does the same for every choice of one among several: the buttons side by side («Files» and «Timelapse», the theme, the layouts), the steps of the Z-offset and of the motion pad, the colours, the looks, the open page of the settings on a computer, the points of the camera calibration, the lanes of the filament changer, the object to exclude, the file and the print open in their lists.
- A deleted row flies out and the others close up, a moved row slides to its place, a new one rises in. The queue, the history and the files did it already. Now printers, cameras, groups of macros, lights, schedules, timelapses, maintenance and materials do too. In the queue, moving a job no longer draws the whole list again.
- Sections that appeared at once now unfold: the print's details on a computer, the groups of the Tune card, the timelapse and log settings, the fine adjustments of the monitor, the parameters of the shaper and wobble tests and the colour wheels.
- A button whose words change after a tap («Send a test», «Try») runs to its new width. Rows, side by side buttons and small round buttons give under the finger and spring back like the large ones. The light that runs along the bar of a print also runs along uploads, updates and the computer's bar.

At rest the pages look the same as before, and with «reduce motion» everything still changes at once.

One fix besides: switching MQTT off right after a reconnection could leave KlippEye's entities in Home Assistant. The connection closed with an answer of the broker still unread, and the messages that remove them were lost.

## 1.201.23

- «Print completed!» is no longer lost when KlippEye was updated during the print: with `klippeye update` from the terminal, or from the other printer's dashboard when two share a Raspberry. The notifications service waits for the end of the print to restart, and it stopped before the notification had left. It now sends what it still has first, and waits 10 seconds at most.

## 1.201.22

Fixes found while reviewing the last releases.

- Without `[pause_resume]` in printer.cfg, Pause, Resume and Cancel now say what is missing. Klipper answers «ok» to a command it does not know, so the buttons seemed to work.
- With `automatic_transition` in the print queue, «Add and print» on a free printer starts the print, and during a print the dialog says the file prints when the printer is free. Moving a job up or down no longer brings back one that has already started, and a file Moonraker has not read yet gets its time and thumbnail at the next reading.
- What you type is kept when you leave at once: the Tune values, the console lines of the filament buttons, a Z-offset step and a colour. Escape in a Tune value or in a fan's number puts the old one back and sends nothing.
- A refused command tapped twice shows only the refusal. Two quick taps on the same step of the manual probe move twice.
- The power menu no longer offers Klipper's own helper when it is spelled `klipper-mcu`, and it warns before restarting a second Klipper (`klipper-1`, `klipper-voron`) during a print. While the dashboard does not yet know whether a print is running, it asks first.
- A light that runs a slow macro no longer says «Cannot switch the light» while Klipper is still working on it.
- A streamer whose camera is unplugged now counts as no photo, so the AI monitor does not judge its «NO SIGNAL» picture.
- Saving the update channel no longer changes accented letters in `moonraker.conf`. A file that is not UTF-8 is left as it is, with an error.
- A command sent through `/api/gcode` that takes more than a few seconds, like homing, is waited for.
- With a full memory card, HTTPS keeps the certificate it has when a new one cannot be made.
- In the panel that the AI badge opens, the status stays on «monitoring» during the pauses between checks and after a verdict.
- On a computer, the Updates card shows that a check is running and offers «Retry» when it cannot read the versions.

## 1.201.21

KlippEye works with printers set up differently.

- Every `[fan_generic]` fan can be changed, for example a chamber or exhaust fan. Drivers fans stay read only, and so does a fan that cools the hotend (hotend, heatbreak, heatsink, cold end or extruder in its name). A fan with «compartment» in its name is no longer called the part fan.
- Heaters and sensors with a space in their name appear in the temperatures card.
- The X, Y and Z limits come from Klipper itself, so a delta moves to negative positions and the small map of the bed is right.
- With two extruders, «Nozzle» now changes the nozzle it shows. «Cool down» after a print switches every heater off, and the load and unload macros KlippEye proposes read the extruder in use. A macro you saved earlier keeps its text.
- Without a heated bed, a material sets the nozzle alone.
- When the camera's page does not answer, Home says «Camera not reachable…» and tries again, instead of showing the error's text.
- A file with several materials reads «PLA, PETG», and the spool warning stays quiet when your spool is one of them.
- The System page says when printer.cfg lacks `[pause_resume]`, `[virtual_sdcard]` or `[display_status]`. Moonraker's warnings show their line breaks.
- When Moonraker asks for a login, a banner says what to add to `moonraker.conf`. The installer and `klippeye diagnose` say it too.

## 1.201.20

Small leftovers, and code that only read what very old releases had saved.

- KlippEye no longer converts layouts and light settings from releases that nobody has installed. The settings you have now stay as they are.
- A temperature typed with decimals, like 50.5, is sent as it is and shown with them, also from the chart's window and for PID calibration.
- In the dark themes and in several looks, soft red buttons, badges and the small boxes over charts now have the colour of their own look. Before, many of them sat on the same grey or brown.
- If Klipper refuses the new input shaper, the question after «Save» no longer says that it is already in use.
- Home no longer waits before drawing its cards when the print history does not answer.
- The Home Assistant / MQTT page and the print queue no longer let a late answer undo a newer one.
- `klippeye web main` no longer copies the old page's rules under `/printer/` onto port 80, also when they are written in quotes.
- `klippeye update` repairs itself after a power cut in the middle of `update --force`.
- A request with the wrong kind of content gets a clear refusal instead of an internal error.
- Builds that are not a release are now labelled «development» instead of an Italian word.

## 1.201.19

The guides say what leaves the Raspberry, all of it.

- The guide's list now has Telegram, Discord, e-mail, Pushover, Gotify, Firebase, MQTT and the app's download. Telegram, Discord, Pushover and e-mail get a picture from the camera with every notification, also with «Local model only».
- The settings and the help no longer say that no picture leaves the Raspberry with the local model only. They say that none goes to an online AI.
- In the app, a plugin's page on another port opens in the browser, and a scene the online AI called fine is remembered for ten minutes. The guide said otherwise.
- `SECURITY.md` says that without a password another page can show the dashboard inside its own.
- The Colab notebook for training the local model is now in English, with an Italian copy beside it.
- The help says that with a calibrated camera the local model looks at the bed, and that a scene the online AI called fine counts for ten minutes.
- The training notebooks and notes no longer paste cut-out spaghetti onto the pictures, because the pieces look fake.

## 1.201.18

Android app 1.10.5.

- A printer you remove from Settings → Your printers stops sending its notifications to the phone, also when you remove it on the computer: the app hears of it the next time you open it. A printer removed before the app is updated keeps notifying: add it again and remove it.
- Two printers on the same ntfy server with different access tokens both reach the phone. Until now the app read them all with one token.
- The image viewer in the app no longer has «Open in a new tab», which opened the picture over the dashboard.
- The guide to the camera calibration no longer asks you to zoom with two fingers, which the app cannot do. It points you to the magnified view.
- With two printers in the app, the last notifications no longer come a second time when Android closes the app and starts it again.
- Installing app 1.10.5 does not bring old notifications back. One sent while the app was being installed may not show.
- On the notifications page, «connected» now means the connection for the printer you are looking at.

## 1.201.17

The dashboard works from the keyboard and with a screen reader.

- You can unlock the fans with Space or Enter and set their speed with the arrow keys. While they are locked, their − and + buttons no longer answer the keyboard.
- The movement pad works with Tab and Enter. The home button in the middle homes on Enter and parks when you hold the key, as with a finger.
- A key held down presses any button once: extrusion, Z-offset, moves and macros are not queued again and again.
- The colour wheel follows the arrow keys. In the camera calibration, Enter opens the magnifier, the arrows move the point, Enter or Space keeps it and Escape closes it.
- You can see where the focus is in the file search and on the movement pad.
- Progress bars, the fan sliders, the 3D bed mesh, the number boxes and the fields of a macro have names. Card titles are headings, and the computer view has a main heading.
- Voice control finds the buttons by the words on them, and the help can be scrolled with the keyboard.
- In the high-contrast mode of Windows you can see switches, sliders, button edges and what is selected.

## 1.201.16

Easier to read, and tidier on every screen.

- The palest grey and the green, amber and red of the states are easier to read in every look, light and dark.
- The three greys of the text stay clearly apart, so titles, notes and hints read as three levels.
- Some of the glows behind Crystal, Aurora and Dusk are weaker, by as much as the small texts on them need, also where Aurora's glow drifts to. Aurora's lower glow and Dusk's pink glow on a light page are as before.
- «Cancel print» and the red labels can be read on an amber or red box too.
- On the computer, the camera's full screen button can be seen on a light page.
- A fan speed you were still typing when the fans locked is no longer sent to the printer.
- The warning and danger bars keep their own colour instead of your accent colour.
- A phone no longer flashes dark before a light page appears, and shows the logo if the page takes a moment to start.
- At 1100 px the state no longer touches the tabs while printing, and the printer's name stays whole, on phones too.
- On narrow phones, long words no longer cover each other or run past their buttons: the AI line during a print, the queue's buttons, the homing buttons, the tabs of the Files page, the tab bar (Turkish now calls that page «Konfig»), the settings title, the temperature list and the sort button.
- Number fields no longer show the browser's small arrows.
- Small fixes: the guided set-up button, the camera picker, the labels of the 3D bed mesh, the icons in the file menu and the configuration folders, the spacing of the exclude question, the offline notice (now above the tabs), and the previews of the looks in light and dark.
- The result of a PID calibration shows each number apart from its name.

## 1.201.15

The words are in your language.

- The log report's chips, colours and counts now work in every language. The AI marks each point with a level, and the page writes it as «Error», «Warning» or «Info» in yours. Error messages from the AI service are translated too, and a missing or refused key opens the instructions.
- English and Italian words left on the screen in other languages are translated: «Layer», «Console», «Download», «Password», «Timelapse», the units, the endstops' «Open», the heaters' «Power» and others.
- Dates and times follow your language. In US English the log list starts with the month, and the schedule shortcuts say «Tonight 11:00 PM».
- One job, one file or one alarm is now written in the singular.
- Translations are more consistent: one form of address per language, the same word for the camera and the toolhead, and Dutch spaces that were missing. Dutch, Czech, Japanese and Turkish are machine-made, so tell us if a sentence reads wrong.
- The ZeroTier guide follows today's site, central.zerotier.com, with «Member Devices» and «Authorize».
- The help says that commands from Home Assistant work only when you switch them on.
- At 320 px, the temperature chart's ranges and the tabs of the Files page fit in longer languages.

## 1.201.14

Pages that tell the truth, and a lighter page.

- When Moonraker does not answer, the Host and Updates cards on the System page now say so and offer «Retry». Before, they stayed on «Loading» forever. Without `[update_manager]` in moonraker.conf, the Updates card says that too.
- A board that Klipper has lost, or that reports no firmware version, now reads «Disconnected» instead of «Connected».
- While a print runs, the power menu says the print will fail only for Klipper, the firmware and the Raspberry. Restarting Moonraker, KlippEye, the camera or the notifications does not stop a print.
- The page no longer reloads by itself while a file is uploading, and says a file is still being sent.
- In the settings menu, «Home Assistant / MQTT» now shows its own state (off, connected or disconnected) once you have opened its page. Before, it showed the AI monitor's line.
- The print history now shows every print, up to 2000. It stopped at the newest 200, so the list, the search and the statistics missed the older ones.
- A file that Moonraker was still reading when the Files page first listed it now gets its time, weight and picture without reloading the page.
- Messages at the bottom of the screen are now read out by screen readers.
- iPhones older than iOS 16.4 no longer get a blank page.
- When the print file has been read to the end and the end macro is still running, the time left reads «--:--». It used to jump to the slicer's figure, for example from 20 seconds to 1 hour. Notifications and MQTT follow.
- The Files page and the timelapse list show 60 items and «Show more». With hundreds of files the page no longer freezes, and sorting by print time takes a few seconds instead of more than a minute.
- The page asks the Raspberry for less: one request for all the lights, the bed mesh and the print history only when they change, and on port 8085 the console reads one line while nothing is new.

## 1.201.13

Forms keep what you type.

- A history note, a notification text, a console filter, a macro name or a material typed and then closed with Escape or the phone's back button is now saved. Before, it was lost.
- Renaming a material and tapping its temperature keeps the keyboard open. A temperature typed as «210,5» is now 210.5 instead of 0, and is shown with your decimal comma.
- Enter in a password field now presses the button.
- Two quick taps on «Raise» or «Lower» in the Z-offset card now both reach the printer. The second one could be dropped.
- In the guided set-up, Escape while you type no longer leaves the step or closes the guide.
- On a computer, renaming or moving the file open in the editor now moves the editor with it. If you delete it, the editor says so and does not write it again. Ctrl+S right after the first letter now saves.
- The arrow keys in the G-code viewer stop at the last layer.
- On small screens and on a phone held sideways, «Confirm print» and the maintenance window now scroll, so you can reach their buttons.

## 1.201.12

Debian 11 and 13, and updating after a power cut.

- On Debian 11 the local model now loads, so you have the local monitor there too. It gives the same scores as before.
- On Debian 11 the icons of the page added to a home screen and the plugins' pages open instead of showing an error.
- On Debian 11 a slow Wobblescope now reads «did not answer in time» instead of «not reachable».
- If a power cut damaged git, `klippeye update --force` now downloads git's data again and updates. It used to fail and blame the internet connection. Your settings and recordings are not touched. `klippeye update` on its own tells you about the damage and names that command.
- The tests now also run with the Python and package versions of Debian 11 and 13.

## 1.201.11

Port 80 and HTTPS, and a page on another website can no longer command the printer.

If KlippEye is on port 80 (the address without `:8085`), run `klippeye web main` once after this update.

- With no password set, an image or a link on any website could make your printer run a command or stop it through KlippEye. Now only a `POST` commands through KlippEye. A script of yours that sends commands with a `GET` gets «405 Method Not Allowed» and has to use `POST`.
- The page that was on port 80 before KlippEye (now on 81, if you ran `klippeye web main`) still runs a command sent with a `GET`. So does Moonraker's port 7125. `SECURITY.md` says how to close both.
- On port 80 a phone on the VPN is no longer refused.
- On port 80 your login cookie no longer reaches the camera or Moonraker.
- If `klippeye web main` fails while KlippEye already has port 80, it stays there.
- `klippeye web main` works on a Raspberry without IPv6.
- `klippeye web restore` keeps what a plugin added to the previous page.
- The HTTPS certificate now lasts 800 days and is made again before it runs out, so iPhones and Macs can accept it. If HTTPS is on, you get a new certificate at this update. Each browser warns once, and the Android app says the certificate changed: open **Addresses** and save.
- A damaged HTTPS settings file no longer stops KlippEye from starting.
- A second printer's KlippEye no longer sends you to port 8085 when you switch HTTPS off.
- After you change `automatic_transition` in `moonraker.conf`, the print queue follows without reloading the page. If it is already on screen, go to another page and back.

## 1.201.10

The monitor learns only from what you said, and finds the walls of a part without object labels.

- When you clear a print's label, or change it, the personal layer forgets what the old answer had taught it.
- «It failed» without a moment now teaches nothing. Before, every picture of that print went in as a fine one. A moment you had already marked on the recording stays.
- A power cut while recording no longer hides the whole recording from the personal layer.
- A part with straight walls gets its expected zone, so its own walls no longer raise false alarms.
- The «right N% of the times» figure is now measured on whole prints the layer did not learn from. When there are too few prints for that, the page says «not measured».
- «Measure now» leaves a failed print with no moment out of «Failures caught», since it cannot tell whether an alarm caught it.
- The page of a finished recording reads it once instead of every 30 seconds.

## 1.201.9

Notifications and Home Assistant show the same time left as Home, and a few ways of losing a message are gone.

- The time left in a notification and in Home Assistant is now the one Home shows, and «Little time left» goes by it. Before, both counted from the file's progress alone.
- On Home, the slicer's estimate counts less as the print goes on. Near the end, a print that runs faster than the slicer expected no longer shows much more time than it needs.
- Notifications are written in Dutch, Czech, Japanese and Turkish. Until now they came in English.
- A «pause» left retained on the MQTT broker no longer runs again each time KlippEye connects.
- When the broker stops answering, KlippEye notices and connects again.
- While a pause from Home Assistant waits for its macro, KlippEye keeps answering the broker. A light pressed meanwhile changes once the pause is done.
- A «pause», «resume» or «cancel» that waited its turn is dropped if the print's state has changed in the meantime.
- When Telegram, Discord or Pushover will not take the photo, the text arrives by itself.
- E-mails have a date and a message ID.
- A Chinese notification no longer ends with a colon when there is nothing after it.

## 1.201.8

Buttons that send a command now say what became of it.

- A command Klipper refuses shows «Failed: » with Klipper's words. You no longer see a success message for it, and the console no longer writes an «ok» of its own.
- The success message comes with Klipper's answer, or after less than a second while the printer is still working.
- **Pause**, **Resume** and **Cancel print** show that they are waiting and cannot be tapped twice.
- The fan number box sends on Enter or when you leave it, not at each key. A drag your browser interrupts changes nothing.
- The temperature window keeps **Set** off for an empty box or a value over the heater's maximum.
- The print queue reads Moonraker's `automatic_transition` setting. When it is off, which is Moonraker's default, each job waits for you: tap **Print the next one**.
- A scheduled print that answers late is no longer marked as missed.
- The emergency stop is sent at once. **Cool down** asks first when KlippEye cannot tell whether a print is running.
- Fixed: «Learn now», «Import» and «Forget» in the AI settings ended with a script error and no message. «Restart Klipper now» and removing a maintenance reminder now say when they fail. A pin's slider and the size dots of the camera calibration keep the last value you gave them. Moving a job in the queue while another one leaves moves the job you tapped.

## 1.201.7

A shaper you save stays saved, names with spaces work, and the macros KlippEye writes no longer need extra settings in `printer.cfg`.

- After **Save** on the input shaper card, KlippEye asks to restart Klipper. Until then Klipper keeps the old values and writes them back at its next `SAVE_CONFIG`. During a print there is no question: restart after the print.
- Fans, heaters, lights, pins and sensors whose name has spaces now answer. Klipper knows each by one word of the name, and KlippEye sends that word.
- In the camera calibration, a refused move no longer leaves Klipper in relative moves. The longer idle timeout ends when you leave the page, or after 20 minutes without a tap.
- The unload and load macros that KlippEye proposes move at most 45 mm at a time, so Klipper no longer stops the unload half way.
- The filament change is announced without `RESPOND`, which needs a `[respond]` section in `printer.cfg`. The advice for your own macros says `{action_respond_info("…")}`.
- Macros KlippEye wrote before stay as they are until you save them. The filament change lines are written again when you save one of KlippEye's macros in **Settings › Printer functions**, or remove a command that announces the filament change and apply. A load or unload macro keeps your text: in its editor, split a move longer than 45 mm into shorter ones.

## 1.201.6

The print card and Home read better on a phone, and they no longer invent values.

- «Ends at» and «Time left» are whole on every phone, with smaller units. The tiles of Statistics too.
- A paused print says «Paused» instead of «Printing».
- When Klipper is stopped, starting, in error or not connected, the computer's top bar says so. It no longer says «Ready». The same when the printer stops answering while the page is open.
- Before the first reading, temperatures and positions show a dash, not 0. A printer without a heated bed has no bed tile, and the Bed mesh card needs a `[bed_mesh]` section.
- «How did it go?» shows only when there is something to answer, and the buttons of the finished card have room above them.
- A target of 100° or more stays beside the reading on phones of 360 px and more. On narrower ones it sits under it.
- The times under the temperature chart no longer overlap with a 12-hour clock, and after a restart the line no longer climbs from zero.
- Home waits for the printer's first answer, at most 0.8 seconds, and then draws its cards already in place. They move much less while the page loads. On a slow network the first card can appear later than before.

## 1.201.5

Print progress and filament weight now match the print.

- A file with a preview picture or a long header showed 10 % or more while the nozzle was still heating. Progress now counts from the first command of the G-code to the last one. Home, notifications, Home Assistant and the other printers' cards show the same figure, and the time left starts from it.
- The AI monitor uses that figure too, so it no longer starts watching an empty bed because of the header. When the slicer writes M73, its percentage still decides.
- When a file has no total weight from the slicer, KlippEye adds up the weight of each tool, or works it out from the length. Files, the print card, the history and the spool's warning all use this weight. A metre of 1.75 mm filament now counts as about 3 g. Before it was 1.24 g.

## 1.201.4

The AI services are set up as they are today.

- OpenAI, OpenRouter, Meta, Together and Fireworks have new default models. The old ones are gone or about to be: OpenAI switches `gpt-4o-mini` off on 14 January 2027.
- OpenAI's newer models now work. They refused the way KlippEye asked, so every question failed.
- Meta's service moved to a new address, with a new page for the key, and it has no free plan any more. A key saved for the old service may need to be replaced. The page for a Fireworks key moved too.
- Models that think before they answer now get more room for it, so their answer is less likely to arrive cut off and unreadable. Groq and your own server get the same room as before.
- The diagnosis file hides Meta keys.

The new models and addresses come from each service's own pages, read on 22 December. No key was available, so none of them has been tried with a real question.

## 1.201.3

The AI monitor now acts when no online service can answer.

- With the online AI switched off, without a key, with the daily limit used up or with the connection gone, a failure that keeps moving now gets its pause from the local model. Before, every movement put the monitor to rest for 90 seconds and asked a service that could not answer.
- A service that keeps failing is left alone for 10 minutes, so the next one or the local model can judge: at once when its model is gone (error 404), and at the second failure in a row for other errors, answers too slow or answers that cannot be read.
- A question held back because the print head hides the part is now asked after 90 seconds anyway. A part that was always hidden was never checked.
- The AI badge and the strip on Home no longer say «waiting for a print» during an alarm whose text holds words such as «complete» or «idle».
- With the toolhead and gantry masks off, the AI page now says that the whole bed is still watched.
- While Klipper is off, the log gets the same error once instead of every few seconds.

## 1.201.2

This release fixes places where KlippEye talked to Moonraker the wrong way. The tests' stand-in for Moonraker had accepted them, so they were never noticed.

- Settings → Camera now saves. Adding, changing, switching off and removing one of the printer's cameras answered «Not saved: Not Found».
- When Klipper refuses a command, you now read why. With a recent Moonraker a reason of two lines, such as «Extrude below minimum temp», arrived as «Unknown».
- Save configuration (SAVE_CONFIG) in the top bar says when Klipper refused it. During a print the question now warns that the print will fail.
- Opening a configuration file no longer asks first for an address that does not exist, and a refused save shows the server's reason.
- The console reads the stored lines every 3 seconds instead of twice a second while the live connection is open.
- An error that only contains «print», for example the folder `printer_data`, is no longer read as a print in progress.
- Importing a camera from the printer keeps a half turn (180°) as mirror and flip, and says what was imported. A quarter turn (90° or 270°) cannot be kept by the main camera: the camera is not imported and a message says so. You see it turned by choosing it in the camera card's menu.

## 1.201.1

The five looks added in 1.201.0 now apply their shape everywhere. Many parts of the dashboard draw their own corners: the light button, the camera picker, the fan steps, the round icon buttons, the status labels, the switches, the dialogs. Those parts kept round shapes inside the square looks. They now follow each look: square in Phosphor, almost square in Visor, slightly rounded in Paper and Block, softer in Dusk.

Block, Visor and Phosphor also outline those buttons the same way as the standard ones. In Block, a button that cannot be pressed loses its hard shadow. Dialog and menu titles use each look's title style.

Some things stay round on purpose, because the shape is part of what they show: the colour wheel, spool colours, the loading spinners and the calibration handles.

## 1.201.0

Five new looks in Settings → Appearance, all following your colour, in dark and light:

- Block: thick outlines and hard shadows that do not blur, bold titles, the chosen things in solid colour.
- Visor: a dark grid, thin lines with marked corners, titles in capitals and numbers that glow.
- Phosphor: a terminal screen. The text is monospaced and glows, frames are dashed, the chosen thing is in inverse video.
  On the light page it reads as a printout.
- Paper: warm paper and ink, serif titles and numbers, no glow and no shadow. At night the paper turns dark brown.
- Dusk: a violet sky turning pink, with buttons and bars that go from your colour to pink and glow.

The animations are the same as in every other look.

## 1.200.1

The Relief look is gone again: tried on the phone, it was not liked. A phone that had it chosen goes back to Classic.

## 1.200.0

A new look in Settings → Appearance: Relief. The page is one matt colour. Cards and buttons stand out of it, with a light
shadow on one side and a dark one on the other; fields, values, the console and the marker of the open page are sunk into
it, and a button sinks while you press it. It has a dark and a light version, follows your colour, and keeps every page,
card and motion as they are.

## 1.199.0

The dashboard's motions are tidied up. Nothing new to learn: the same things move, more evenly and with less work for the
phone.

- Settings: going back from a page, the list comes in from the left, the side you are going back to. Its lines no longer
  rise one by one again each time; they do that only when the menu opens. Opening the menu moves the panel alone, where
  before the page inside it also slid in from the right.
- A folding section and a folding card fade their content out before they close on it, and fade it in once they have
  opened, so the lines are never squeezed. The content of a section stays until it has finished closing (it went 200 ms
  early).
- A switch's knob moves with the same spring as the rest of the dashboard and stretches a little on its way.
- A menu closes back into its button instead of only fading. The short message above the tab bar slides away instead
  of vanishing, and the small notice at the bottom rises as it comes.
- Let go of «Cancel print» before the end and the red fill drains back slowly enough to see.
- Every spinner turns at the same speed (they turned in 0.7, 0.8 or 0.9 s), and the AI badge and the monitor's dot
  breathe at the same rhythm. A dot that warns of an alarm pulses twice as fast.
- A pressed control shrinks by one of three amounts, by its size (there were eight).
- The AI score bar on Home and the G-code viewer's loading bar grow without making the page lay itself out again, like
  the other progress bars.

## 1.198.23

Nothing changes in how KlippEye works for you. The service file is split into parts that are easier to find your way in.

- `klippeye_backend.py` went from 5,159 to 2,514 lines. It keeps start-up, the access guard, the Moonraker proxy and the
  other routes. The AI monitor is now `monitor.py` (1,463 lines) and its settings are `monitor_config.py` (265 lines).
  The routes of the monitor, the camera and the updates are Blueprints in `routes_monitor.py` (540 lines),
  `routes_camera.py` (308) and `routes_updates.py` (200).
- The routes, their methods and their answers are the same: the same 134 routes are registered before and after, and the
  password check runs for the new files as it did before.
- The tests read and patch the monitor through `<service>.monitor` and the update routes through
  `<service>.routes_updates`. The browser tests' mock server and the translation check read the settings list from
  `monitor_config.py`.

## 1.198.22

Fixes from the final review of the 17 Dec audit.

- With the password on, the camera address the service uses to fetch its own picture carries an internal key. The site on
  port 80 no longer passes it on to a camera block copied from the old page, so a camera on another device never sees it.
- `/api/gcode` takes only `script`, as 1.198.21 said. `/api/health` is gone: nothing called it.
- The AI monitor's «PAUSE» is read the same way by the service and by the notifier: «PAUSED» counts, «PAUSING» does not.
- A print queued right after an alarm is watched at once, even with a long «Pause after an alarm».
- Changing the language, and the «Reload» button on the software page, wait when you have unsaved edits, as a pull down to
  refresh does.
- When the network is down, the monitor's status says the AI service could not be reached, not that its limit is used up.
- A guest's GET with a body is passed on to Moonraker without it.
- The lights read the LED effects from the same part of Klipper's configuration in the service and in the dashboard.
- The model training stops when a manifest holds pasted pictures made before 1.198.19, which cannot be checked against
  the prints kept for measuring.
- Documents: SECURITY.md now says that the web server's 1 GiB body limit is left as it is, because a lower one would also
  cap G-code uploads through port 8085. The API guide lists `?with=` and what a guest cannot ask for in `/printer/objects`.

## 1.198.21

Nothing changes in how KlippEye works for you. The code is smaller and tidier.

- Removed, because nothing called them any more: the by-hand picture analysis (`/api/print/analyze`), the first monitor's start, stop and settings
  routes, the last-alarm picture route, the Italian answer key and the flat settings file the monitor still accepted, and
  the notifier's readers for verdicts written as text. `/api/gcode` takes only a JSON `script`. The dashboard used none of
  them.
- The monitor's three «where is the part, where is the bed» helpers share one outline step, and the recording-name check
  uses the recorder's own pattern. The tests give the same results as before.
- The settings code is split by page: each page of Settings is its own file, and the shared rows are in one more. The page
  looks and behaves as before.

## 1.198.20

CI and tests only: nothing changes in KlippEye on your printer.

- The tests now install the same package versions Raspberry Pi OS (Bookworm) has (`ci/requirements-pi.txt`: Flask 2.2,
  numpy 1.24, OpenCV 4.6). Code that needs a newer library fails in CI and not on the printer.
- Pushing a new commit to a pull request still cancels its old run, but a run on `main` is no longer cancelled by the next
  push, so a release is not left untagged.
- The browser tests run in four parts instead of two. The Android and model jobs run only when a pull request touches their
  files. Python packages and Chromium are cached. The Android build tools are pinned to a commit, and no job keeps the
  GitHub token in `.git/config` unless it needs it.
- The five slowest browser tests wait for the page to settle instead of sleeping for a fixed time, which removes a source
  of random failures.
- The 1,675-line copy of the first detector is gone; its results are constants in the detector test, which saves about
  22 s per run.
- The test that compares the browser tests' mock server with the backend now also compares HTTP methods, and fails when
  the dashboard calls an `/api/` route the mock lacks. It found a `GET` the mock allowed on `/api/logs/analyze`, which
  the backend only answers with `POST`.
- Three backend test files set a language cookie the Flask 3 way and failed on Flask 2.2, the one on the Raspberry. They now work on both.
- The oldest Python KlippEye accepts is now 3.9 (the one in Debian 11), in `install.sh`, the guides and ruff's target.

## 1.198.19

Training and measuring tools: the prints kept for measuring can no longer end up in a training list.

- The Kaggle notebook cloned an old branch that had no kept-out filter, so following it put all 9 kept-out prints into
  the training list. It now clones `main`.
- `ml/datasets.py` stops with an error when any list, from any source (`--folders`, `--frames`, `--classes`, `--yolo`),
  holds a picture of a kept-out print. `ml/train.py` refuses a list made elsewhere that holds one.
- `ml/evaluate.py` reports the kept-out prints and the others in two tables and no longer needs `--trained`. The other
  prints are marked as too good. The «monitor» rows say they leave out the false-alarm memory and the personal layer.
- A pasted failure (`--paste`) now belongs to the group of the picture it was pasted on. Before, it carried the group of
  the pasted piece, so a near-copy of a training picture could land in the pictures kept aside and flatter the numbers.
- `ml/download.py --bambu` no longer scores the timelapses with the model being replaced unless you pass `--model`.
  It reads the licence from the dataset's own card, leaves the dataset out when that licence is not open, and counts a
  timelapse found in two folders once.
- `model.json` now keeps the git commit, the seed, the SHA-256 of the list of pictures and the version of each dataset.

## 1.198.18

Android app 1.10.4. Update it from Settings → Updates → Android app once KlippEye is updated.

The app stops a camera frame from changing your alerts, survives Android killing its web view, and stops working in the pocket.

- A camera set to «Web page» shows another site's page inside the dashboard. That page could call the app's alert and address
  functions and point your alerts at its own server. Every call from the dashboard to the app now carries a secret that only
  the dashboard's own page can read.
- When Android was short of memory after hours of live video, it killed the page's engine and the whole app went down with it,
  and the alert listener stopped until you opened the app again. The app now builds a new page view and loads the dashboard
  again.
- With the app in the background, the page kept polling and the camera kept streaming. The page is now paused and starts again
  when you come back.
- The alert listener remembers when the last message arrived for each ntfy server. A server that was away no longer starts from
  another one's time, so it does not lose messages or ring an old one again. With no network it waits for Android to say the
  network is back instead of retrying every minute.
- A link to another port of the Raspberry opens outside the app, as links to other sites do.
- The Android build no longer gives Gradle and its libraries the signing password: the app is built unsigned and signed in a
  step of its own, and the workflow's checkout does not keep GitHub's token.

## 1.198.17

The look: the speed and flow rows appear once, file names stay whole, small buttons are easier to hit, and the page does less work while it moves.

- On a computer, during a print, Speed and Flow showed twice: in their own card and again in the Tune card set aside below.
  The Tune card set aside below now leaves out its Print rows (Speed and Flow) during a print and keeps the others.
- The file list on a phone has two columns below 420 px wide (three broke names like `Benchy_0.2mm_PLA.gcode` in the
  middle of a word). During a print, a file's button adds the file to the queue when the printer has one. Without a
  queue it is off and says that a print is running. It used to offer Print and leave Moonraker to refuse it.
- The small round button that sets a Tune value back to printer.cfg and the shaper table's «pick» buttons now answer a
  tap in a 44 px square around them, like the other small buttons.
- The Extruder card's macro buttons (Wipe and the like) are drawn as buttons of normal height in the middle of the
  heater's tile, not as one large empty tile.
- Progress bars fill with a scale instead of a width, and the Aurora look slides its glow with a transform instead of
  redrawing a background for ever. Both move without reflowing the page, which matters on a Raspberry's browser and a
  phone. The end of a filled bar is a little flatter.
- The settings panel on a phone no longer animates its size when a page opens inside it: it switches at once and the
  page slides in.
- With «reduce motion» on, the pulsing dots of the AI monitor and of the log, and the loading ring's growing dash,
  stand still.
- The tab icon drawn for another brand's logo and the browser bar's colour now read the dashboard's colour tokens. The
  accent wheel in Appearance is drawn from the same list of colours as the choices beside it. The browser bar now also
  follows the look you choose.
- The page carries fewer unused style rules: Tailwind's purge no longer keeps a rule just because its name appears in a
  comment.

## 1.198.16

Dialogs now work with the keyboard and a screen reader, and they all share one piece of code.

- When a dialog or a sheet opens, the focus moves into it. Tab stays inside, Escape closes it, and the focus goes back to
  the button you used. Before, Tab walked on behind the dialog. The full-screen views (camera, console, the viewers,
  the guided set-up) and a macro's prompt window do not keep Tab inside yet.
- Every dialog, sheet and menu panel says that it is a dialog and gives its name to a screen reader. The confirmations
  (Cancel print, Save config, Start the queue) did not.
- The list of earlier versions of a config file now leaves with the same short animation as the other dialogs.
- The window a macro opens with a prompt now lies above the sheets, as its comment always said. It was drawn below them.
- Nothing else looks different. Under the surface, 34 dialogs that each had their own copy of the backdrop, the scroll
  lock and the back button now use one `Layer`, and the stacking order comes from five named levels instead of numbers
  written by hand.

## 1.198.15

The dashboard asks the printer for less when it sits idle, and a camera nobody watches stops streaming.

- The temperature chart and the paper-test watch no longer read Moonraker on their own. They use the one snapshot the
  heater tiles already read each second, so the Raspberry answers fewer requests. The AI badge asks once for the
  monitor's state and the last verdict instead of twice.
- On a desktop screen, and with the queue, Spoolman, power devices and timelapse switched on, the idle dashboard now stays
  under five requests a second. It used to reach six.
- The power devices, pins and filament sensors are read every 10 s (it was 3 s). A switch you press here shows at once
  and is read again. The queue is read every 8 s (4 s before) and the tuning values every 4 s (2 s before).
- Every poll stops while the page is in the background, including the light details, the print review, the tuning
  card, the bed screws round, the paper test, the Home Assistant status and the update watch. The tuning values are read
  once even when two cards show them.
- A camera in MJPEG or WebRTC mode keeps its last picture when you leave the tab, and the stream closes. It opens again
  when you come back. The last picture is kept only for a camera on the dashboard's own address; a camera on another
  port shows a dark box meanwhile.

## 1.198.14

The dashboard no longer throws away your work, and a few broken or untranslated things are fixed.

- Pull-to-refresh, the reload after a Klipper restart and the reload after an update no longer run while the config
  editor holds unsaved changes. You get the unsaved-changes notice instead. A pull does not start inside a dialog or a
  sheet any more.
- A file in a folder with a space, `#`, `%` or `?` in its name now shows its thumbnail on Files, Home, the queue and the
  file panel.
- A Spoolman spool with no weight is shown as unknown. It no longer says «0 g left» or warns that the file needs more.
- Restarting Klipper from the editor during a print asks in the dashboard's own dialog, not the browser's. A log that
  cannot be opened shows a notice instead of a browser alert.
- Two quick taps on two logs open the one you tapped last, not the one that loaded last.
- The print's end time follows your device's format, not always `HH:MM DD/MM`.
- Translated at last: the update badges and the «behind» count, «Busy...», the home buttons, «Homing G28», «Endstop»,
  «Probe», «Live», «Console», «Editor» and the default name of a new camera. `Home` and Klipper's tool names stay in
  English on purpose.
- `i18n.py check` now fails on a new visible text outside `tx()` unless it is listed in `frontend/tools/i18n-allowed.txt`.

## 1.198.13

The notifier and the installer no longer fail quietly.

- A typo in `notifier.json` no longer stops the notifier for good. It logs the error and runs with the defaults, so the
  automatic pause keeps working. `klippeye notify check` still reports the file.
- An automatic pause or cancel that dies on a dropped connection now sends the «over to you» notice. A cancel that gets
  no answer in 90 seconds is not sent a second time while the print still shows as printing, and a failed action needs
  fresh verdicts before it tries again.
- A verdict made while the notifier restarts is no longer lost: if it is under a minute old and not CONTINUE, you get the
  notice. The notifier never acts on it.
- Running `install.sh` again no longer removes a working install when the backend is only slow to start. It waits 90
  seconds instead of 40, and on a re-run it warns and keeps both services.
- On Arch, the installer uses `pacman -S --needed`, which no longer upgrades only part of the system.
- `klippeye update` on the stable channel goes to the newest release, not to the newest commit of `main`.
- The repair at start no longer skips its work because some other git is running: only the lock's age counts.

## 1.198.12

Port 80 checks every page for the password, and a few small limits.

- With the password on and KlippEye on port 80, nginx now asks KlippEye once for the whole site. A plugin page copied
  from the old site, such as Wobblescope's, is no longer open to someone without the cookie. The login page, the app
  download and `/api/auth/*` still work, because KlippEye answers them itself.
- `klippeye web main` keeps the plugin pages of the old site when that site is not the first file nginx reads.
- A macro of yours with a helper section can be saved again after a restart, instead of failing with «already exists».
- Earlier versions of a config file are kept only for files that exist in the config folder.
- Home Assistant: a pause that parks the head is no longer reported as failed after 10 seconds, and a broker packet over
  64 KB is refused. A guest can no longer fill the live connection's list of objects with names Klipper does not have.
- Importing another printer's examples refuses an oversized `labels.json`.

## 1.198.11

Access: the camera works behind the password on port 80, and guests, big requests and the login page are tighter.

- With the password on and KlippEye on port 80, the monitor, the calibration and the notifier's photo get their pictures
  again. KlippEye now shows its own token to the Raspberry's nginx, and only to it, never to another address.
- A guest can no longer make the Raspberry fetch an address (`/api/camera/snapshot?url=`), list the config folder with a
  repeated or typed key (`root:str=config`) or read `printer.cfg` through `/printer/objects/query?configfile`.
- A request body over 8 MB is refused with 413 before anything reads it. File uploads to Moonraker, the slicers' upload
  and the import of another printer's examples are not limited.
- At most four camera views are served at once, and the next one gets a clear 503 instead of freezing the others. The
  single photo of `/api/print/snapshot` is read as one photo, never a stream that does not end. A second phone asking for the app while one
  download runs gets a 503 at once, not after two minutes.
- A guest may ask Klipper for `configfile` only with named fields (`settings`, `save_config_pending`), never the raw file text.
  The dashboard now asks for those fields, so a guest page loads as before.
- The login page and the access messages are now in all 13 languages (Dutch, Czech, Japanese and Turkish were missing).
- The public status page no longer lists the allowed host names. Asking the AI about a log or the print works with POST
  only, so a page elsewhere cannot spend your quota by opening an address. Two saves of the password or the
  notification channels from two tabs no longer undo each other.

## 1.198.10

The AI monitor starts each print clean, links its alarms to the right moment and stops reading every recording.

- A new print no longer inherits the last one's count of «sure» looks or motion checks. Before, the first layer could
  complete a count left over from the print before and propose a pause at once.
- A print that the queue starts during the rest after an alarm is now followed from its first second. It no longer keeps
  the old verdict, purge marks and warm-up, and its pictures go into their own recording.
- An alarm raised by the local model alone is linked to the recording frame of its own question. Before, it pointed at
  an old motion alarm or at nothing, so labelling and the precision page lost it.
- A question put off while the toolhead hides the part keeps the local model's score in the prompt.
- The precision page no longer counts the local model's own verdicts with the online AI's.
- The camera check reports a change only when the camera's state or its correction changed, so the personal layer and
  the false-alarm memory are not rebuilt in the middle of a print.
- The Home strip reads the local model's two levels from the monitor's status and no longer asks for the model page
  every minute. Listing the judged prints reads the pictures of judged recordings only.

## 1.198.9

The AI monitor no longer goes blind when the internet or an AI key fails, and it stops less often on weak evidence.

- When the internet is down, or an online AI service refuses its key (401, 403), that service is left alone for ten
  minutes, as after a «limit used up» answer. The local model then judges alone, and three sure looks propose a pause.
  Before, every question failed and the monitor said nothing for the rest of the print.
- When the second look cannot be made, a proposed cancel becomes a pause. If you paused the print yourself during that
  wait, the monitor writes «the print was paused before the second look» and does nothing more.
- A stop with no defect details is now downgraded to continue when a minimum confidence is set, as the setting says.
- The notifier counts a defect only at or above that minimum. With «empty bed» switched off, a weak spaghetti guess next
  to a strong empty bed no longer pauses the print.
- The notifier reads the first word of the verdict, so «CONTINUE (do not cancel)» is no longer a cancel.

## 1.198.8

The docs follow the cleanup of 1.198.3 to 1.198.7, and the last leftovers go.

- `klippeye help` no longer says that the Italian command names still work, and the `undo-install` command (called by
  nothing) is gone. `klippeye uninstall` and `install.sh --undo` stay.
- An old alarm outcome «skipped: AI cooldown» now shows the generic text; the backend has not written it since 1.19.
- In a WebView that is not the KlippEye app, downloads and file upload now say to open the dashboard in the app or the
  browser, not to update the app.

- The API list no longer has `/api/calibration/selected`.
- The app guide says what a dashboard without `updateApp` is (another WebView), not an old app.
- `CLAUDE.md` says that KlippEye is not distributed yet, so nothing is kept for older releases.

## 1.198.7

The Android app drops what only served older dashboards and older installs of itself, and two small dashboard fixes.

Android app 1.10.3

- The bridge no longer has the old `setAddresses`, `setCertificate` and `switchPrinter` calls without the secret: the app
  refuses to switch printer unless the page sends it.
- The app no longer empties the `aggiornamenti` cache folder of app 1.7 and earlier at start.
- The app no longer unsubscribes once from the Firebase topic that was written inside apps up to 1.2.0.

Dashboard

- A recording deleted on the Raspberry while its row was still on screen now says «This recording is no longer there»
  when you open it. Before, the page kept saying it was loading.
- The dashboard no longer checks the app's version number: inside the KlippEye app every feature is there, and any other
  WebView is treated as before.
- The Network page no longer has a note for an app too old to take the addresses; a WebView without the app's bridge
  gets the same note as a browser.

## 1.198.6

The dashboard drops what only served older KlippEye services, settings and phones. Nothing changes with the current
service. The notices «update KlippEye» for a service older than 1.0, 1.2.0 or 1.171 are gone: a service that does not
answer is now reported as «does not answer».

- The old «Calibrations» choice is no longer carried over into a macro group.
- Settings saved before 1.5.0 or 1.22, the `vz_` storage keys of before KlippEye and the copy of the last AI analysis kept
  by releases before 1.25 are no longer read or cleaned up.
- The AI key check reads the services list the service sends, not three fields kept for it (`configured`, `provider`,
  `key_preview`); the service stops sending them.
- The note under Updates, Android app, now says what to do: open the page on the phone and tap the button.

## 1.198.5

The notifier no longer understands the Italian verdict words of releases before 1.6.0. Nothing changes for the current
backend, which has always sent PAUSE, CANCEL and CONTINUE.

- A verdict that says `PAUSA` is no longer read as a pause. The backend has sent only CONTINUE, PAUSE and CANCEL since 1.6.0.

## 1.198.4

The backend drops what only served data and settings written by old releases. Nothing changes for an install made
with the current installer.

- A `brain.json`, an `allarmi` folder or a `storico.jsonl` in the data folder is no longer renamed to the current names,
  and the AI key and the calibration choice in the home folder are no longer copied in.
- The alert history no longer reads the Italian field names of 1.1.x or the `adesso` and `prima` pictures.
- The old «Calibrations» choice and its address (`/api/calibration/selected`) are gone.
- `ai.json` of the single-key shape of before 1.27 and the old ways of saving a key are no longer read. The «AI model»
  threshold of before 1.27 is gone: pick the model in Settings, AI monitor.
- The false-alarm memory no longer reads the `false_alarms.json` of before 1.144.0.
- Looking at another printer whose KlippEye is older than 1.61 now says «not KlippEye».
- The backend no longer lowers its own priority at start; the service file already does it (`Nice=10`).

## 1.198.3

KlippEye drops what only served installs of releases before 1.3.0. Nothing changes for an install made with the current
installer.

- The install and command scripts no longer carry the Italian command names (`klippeye stato`, `klippeye ripara`, ...),
  the `klippeye-notifiche` command, the old `scripts/ripara.sh`, or the `KLIPPEYE_BRAIN_URL` variable. Use
  `KLIPPEYE_BACKEND_URL`.
- The installer no longer accepts the Italian options `--annulla`, `--senza-moonraker` and `--aiuto`; use `--undo`,
  `--no-moonraker` and `--help`. `klippeye restart` no longer takes `brain`, `notifica` or `notifiche` as a service name;
  use `backend` or `notifier`.
- `repair.sh` no longer renames the log and mark files of old releases or adds a start-up drop-in to old service files;
  the installer no longer cleans one up.

## 1.198.2

- The Italian notification for a monitor that cannot see the print now says «monitor IA» and «telecamera», like the rest
  of the dashboard.
- The guide quotes the real message shown when KlippEye is opened by a name it does not know, and says that the guided
  set-up offers three themes (dark, light, as the device).
- Developer pages: the end-to-end test needs Python 3.10 (the Moonraker it runs asks for it), the whole test run takes
  close to two hours on a CI runner.

## 1.198.1

Documentation only; the program does not change.

- The guide and the dashboard reference use the names the dashboard really shows: in the configuration editor
  **Go to the section**, **Earlier versions** and **Search and replace**; on the System page **Moonraker announcements**,
  **MCU and firmware**, **System logs** and **Connected devices**.
- The user guide is shorter where it described internals: the input shaper and phase correction parts now say what you
  do and leave out the plugins' parameter lists. The Italian guide follows it.
- The ports never to open on the router now include 8443, the optional HTTPS entrance.
- The API page lists `POST /api/notifications/service/<name>`, says that the macro template takes `?kind=`, and separates
  the last alarm from the alarm history.
- Smaller fixes in the developer pages (the test runner's defaults, the end-to-end scenarios, the dashboard's vendored
  libraries), in the third-party notices (20 training datasets, the AndroidX WebKit library) and typos everywhere.

## 1.198.0

- **The System page now shows Moonraker's own warnings**, for example a section of `moonraker.conf` that points to a
  plugin you removed, and the components Moonraker could not load. Before, only Klipper's configuration warnings showed.
- **It also says when the Raspberry's power supply is too weak** (under-voltage), when its speed is capped or when it
  is too hot, now or since it started. A weak power supply can make a print fail, so it is worth a look.
- A warning from Moonraker, or a power or heat problem happening now, puts a dot on the System tab.
- Each line of the updates list now says why Moonraker refuses to update that program, or what it finds odd about it.
- Moonraker's own warnings are shown as Moonraker writes them, in English.

## 1.197.6

Android app 1.10.2. Update it from Settings → Updates → Android app once KlippEye is updated.

- The app's own screens now speak Dutch, Czech, Japanese and Turkish too, like the dashboard. The translations are
  machine-made: a native reader should check them.
- A second printer still on an older KlippEye can always send you back to the main printer. With app 1.10.0 and
  1.10.1 its menu could not.
- Inside, the bridge with the dashboard, the downloads and the ntfy listener now have their own files, and some unused
  code and permissions are gone. This changes nothing you see.

## 1.197.5

Android app 1.10.1. Update it from Settings → Updates → Android app once KlippEye is updated.

- **Old alerts no longer come back** when you follow printers on two ntfy servers. The app now remembers the last
  message of each server on its own. After the update the main server goes on from where it was.
- If the Raspberry stops answering while the dashboard is open, the app shows its own screen with Retry and Addresses
  instead of the phone's «Webpage not available» page.
- After the Raspberry makes a new HTTPS certificate, the app says so: open Addresses and save to accept it again.
- Split screen or unfolding the phone no longer reloads the dashboard, and an update download goes on. An update waiting for the «Install unknown apps» permission now goes on even if Android closed
  the app meanwhile.
- The keyboard no longer covers the fields at the bottom of the page.
- The app reopens its ntfy connection only when the topics changed, and it writes its state less often.
- Saving Addresses or opening another printer during a search stops the old search, so the last choice wins.

Please check on the phone, since this could not be tried without one: the console's command field stays above the
keyboard; the app starts without a white flash; the camera's full screen still hides the status and navigation bars.

## 1.197.4

Android app 1.10.0. Update it from Settings → Updates → Android app once KlippEye is updated.

- **A page inside the dashboard can no longer redirect the app.** Changing the addresses, the HTTPS certificate or the
  open printer now needs a secret that the app writes into the dashboard's own page. A camera's «Web page» frame
  cannot read it.
- **The app installs an update only when the file really is KlippEye**: the same app, signed with the same key, at the
  announced version. Any other file is deleted and the dashboard says it is damaged.
- When the home address stops answering, the app looks up the external address again before loading it. A Raspberry
  whose certificate the app knows is never opened over plain http.
- The phone itself (`localhost`) no longer counts as a home address.
- An ntfy server over plain http works only on your home network. On the internet it needs https, so the access
  token is never sent in clear text.
- Downloads come only from the dashboard's own address and port. Links that open other apps can no longer pass
  their own permissions.

## 1.197.3

- **The Android app no longer loses the dashboard when HTTPS is on without nginx.** The dashboard pinned the certificate
  even when it is served on port 8443, a port the app does not try, so the app said the dashboard did not answer. It
  now pins only when nginx serves HTTPS on port 443. A phone stuck this way recovers after you save Addresses once.
- The dashboard is ready for the next app: it hands over the app's secret with the calls that change where the app
  connects. Older apps are not affected.
- Four unused style rules are gone, and `ml/LEGGIMI.md` is again a translation of `ml/README.md`.

## 1.197.2

- **Stable releases are tagged even when a notes-only commit lands on main while the tests run.** Before, such a commit
  could leave a release without its tag, and stable-channel printers never got it.

## 1.197.1

- **Nothing changes for you.** The notes for whoever works on the code are shorter and sit in the right place: the
  dashboard's design system and its engineering notes are now in `frontend/DESIGN.md`, and the old Italian design notes
  are gone (the parts that were still true moved there).

## 1.197.0

- The app's file no longer travels with every update of KlippEye: the Raspberry downloads it from GitHub the first time
  a phone asks for it, checks its size and fingerprint, and keeps it. An app release no longer adds about 6 MB to the next update, and the copy of KlippEye on the Raspberry is about 6 MB smaller. A Raspberry
  without internet cannot get the app this way: Settings → Updates → Android app says why. The change starts with the
  next app release; until then the app stays where it is.

## 1.196.4

- **Nothing changes for you.** The backend's main test file is now six smaller files by area, with their checks and
  titles in English, and a short runner that still runs them all. The same checks run, none were added or dropped.

## 1.196.3

- **Nothing changes for you.** The backend's translated texts and the rules that read and check the AI's verdict now
  live in two small files (`texts.py`, `ai_verdict.py`) instead of the 5,600-line main file. The code is the same.

## 1.196.2

- **Nothing changes for you.** The browser tests are tidier: four pairs of test files that covered the same page are
  now one file each, two files have names that say what they test, and a new test fails when the test server answers
  for an `/api/` route the backend no longer has.

## 1.196.1

- **Nothing changes for you.** The repository is lighter: the old audit proof scripts and pictures are gone from it (the
  audit notes link to the commit that still has them), and the Android icon tool uses the one logo folder the dashboard
  uses. The automatic tests no longer run for changes to notes and plans only.

## 1.196.0

- **The update check shows that it is looking.** On the System page, «Check» now turns its icon while it asks for new
  versions and reads «Checking…». Until the answer comes, the Update, Update all and Go back buttons cannot be pressed,
  so an update never starts on a list that is being read again.
- **Swiping between pages slides the right way.** When you swipe to the next page, it now comes in from the right, and
  the previous page comes in from the left, as if the pages sat side by side. Before, the new page came in from the side
  your finger was moving towards.

## 1.195.1

- **Card names in the computer's layout, on a phone.** In Settings → Appearance → Cards, the computer's two columns were
  side by side on a phone, and the side column had no room left for the card names. On a narrow screen the two columns
  are now one under the other, every name is whole, and the arrow that moves a card to the other column points down or
  up. Dragging a card works there too: it lands in the column under your finger.

## 1.195.0

- **A floating side menu.** On the phone, the settings menu is now a panel that floats 10 px away from the screen's
  edges, with rounded corners on every side, and slides in from the left with a light spring. It stays opaque, so the
  text reads as before. When you open one of its pages it grows to the full screen as it used to.
- **The menu follows your finger.** Dragging the menu to the left moves it with your finger. Let go after a short drag
  and it springs back to its place; a quick swipe still closes it.

## 1.194.0

- **The Night motions on every look.** Whatever look you use, the marker of the open page now stretches as it moves to
  the next one: its front edge gets there first and the back edge catches up. A page's cards rise from below one after
  the other, a little further apart than before (they used to come from the side of the tab you left), and progress
  bars grow in when they appear. With reduced motion set on the device, these stay off as before.
- **New names for the looks.** The looks now have names of their own instead of names borrowed from phone and computer
  systems: Classic (the usual one), Crystal, Tint, Carbon, Line, Cloud, Smoke, Aurora and Night. Your choice is kept.

## 1.193.0

A new look, **Night**, in Settings → Appearance. It follows a dashboard design the owner sent as a video, keeping
KlippEye's pages, logo and colours.

- The page and the cards are dark glass tinted by your colour (the logo's violet unless you chose another), with a thin
  light line on top of each card. Corners are a little tighter and buttons are rounded rectangles; the main button is
  filled with a soft glow.
- The marker under the active tab stretches as it moves: its front edge gets to the new tab first and the back edge
  catches up. This works on the phone's tab bar and on the computer's top tabs.
- When you change page the cards rise from below, one after the other. Progress bars grow in when they appear.
- On a computer, a card lights up slightly under the mouse.
- With the system set to reduce motion, these movements are switched off like the others. In the light theme Night
  keeps its shapes and motions and uses the light colours.

## 1.192.0

Two small motions, from a video the owner sent about what makes an interface feel finished.

- **Buttons spring back.** A button still goes down quickly when you press it, and now springs back up with the same
  soft bounce as the rest of the dashboard when you let go. Before, it came back as fast as it went down, which felt
  stiff. This covers the buttons, chips, tiles, Z and movement buttons, the tab bar icons and the small round buttons.
- **Menu items arrive one after the other.** When a menu opens, its items fade in a few milliseconds apart instead of
  all at once, while the menu grows out of its button as before.

## 1.191.2

- **Movement pad.** On a phone, the last ring segment you tapped stayed lighter until you touched something else, so it
  had the same shade as the ring next to it and the rings stopped alternating in that quarter. Segments now light up
  only under a mouse; the violet while you press is unchanged.

## 1.191.1

The movement pad shows its signs again, and its rings are thicker.

- **Movement pad.** The up-right gap carries +1, +10, +50, +100 and the down-left gap −1, −10, −50, −100, as before
  1.187.2. Each number is now written across its gap instead of along it, so the numbers of two rings no longer touch.
  The gaps are wider to hold them, and the rings are thicker: the circle around the home button is a little smaller and
  the space between two rings is narrower. On a 320 px phone the numbers are larger, so the gaps are wider there too.

## 1.191.0

Swipe sideways to change page on the phone.

- Drag one finger left or right on a page to go to the next or the previous one. The page follows your finger and the
  marker in the tab bar slides with it. Let go past a quarter of the screen, or flick quickly, and the page changes;
  otherwise it springs back.
- It stays out of the way of everything that already uses a sideways drag: sliders, charts, the bed mesh, the G-code
  viewer, the photo viewer, rows that scroll sideways, the Cancel print button, and the very edge of the screen. Scrolling
  up and down and pull to refresh work as before. The computer layout is not changed.
- Sliding your finger off Cancel print now stops the hold, so a finger that slips away cannot cancel the print. A second
  finger during a swipe no longer leaves the page shifted, and a swipe on the full-screen camera, console or photo
  does not change page behind it.

## 1.190.0

A wrong password is easy to see.

- In Settings, Access, a wrong current or main password makes that field shake and turn red. A new password that is too
  short or does not match shakes the new password field. The message stays where it was.
- The button to change or turn on a password (and the guest one) shows a spinner while it works, then a check and
  "Done" for two seconds.
- The sign-in page shakes the form once after a wrong password and outlines the field. With reduced motion it does not move.
- The camera light button uses the same shake when the light does not follow.

## 1.189.0

Cancel print is held, not tapped.

- On the print card, hold **Cancel print** for about a second. A red fill grows across the button, the phone gives a
  short buzz, and the print is cancelled. Let go early and nothing happens; a short line under the button says to hold it.
- There is no confirmation window any more for a hold. A press with the keyboard or a screen reader still opens it, so it
  never cancels at once.
- A finger that starts to scroll while it rests on the button cancels nothing.

## 1.188.4

Small fixes for narrow phones and a few looks.

- On a phone narrower than 360 px, the Next prints card shows only the play icon on its buttons and drops the small
  preview, so file names are no longer cut to a few letters.
- Settings page titles fit on a 320 px screen in every language.
- File names and commands in notes break only when a line is full, not in the middle of every word.
- On a computer with a short window, the file's actions (download, details, layers, editor, delete) are all visible
  without scrolling.
- A disabled main button, such as «Save offset» during a print, now looks disabled, in every look.
- The print history numbers are no longer cut on a 320 px phone.
- The config editor's search panel uses the dashboard's look, and its labels are readable.
- The grey notes in the log analysis settings are easier to read.

## 1.188.3

Two lines that read oddly now say what they mean.

- **Services in the power menu.** A running service read «running • running». The detail systemd adds now shows only
  when it says something new (exited, restarting, reloading), and it is translated.
- **Input shaper chart.** The power of ten of the vibration scale sits beside the chart's title, not over the first
  number of the axis. A frequency label that would touch the one after it is left out, and the last label (in Hz) is
  always there.

## 1.188.2

Numbers and times read the same way everywhere.

- In Italian and the other languages that write a decimal comma, temperatures, positions, the Z-offset, weights,
  lengths, file sizes and mesh values show the comma («215,3°», «+0,125 mm»). Commands sent to the printer keep the dot.
- Times use one style: «45 s», «21 min», «1 h 05 min», and «2 d 3 h» past 48 hours. The print card no longer shows
  «21:00» for 21 minutes, and the upload, file, queue, schedule and history lists use the same style.

## 1.188.1

The AI monitor's status line is in your language and shows whole.

- The Status tile cut its text after 30 characters and left several lines in English: «scanning», «stopped», the rest
  after an alarm, «idle (state=…)», «triggered», the local model's pause proposal and the «AI: …» lines. They are now
  translated. The service's own words in an «AI: …» line stay as they are.
- A line too long for the tile ends with «…». Touch or hover it to read it all.

## 1.188.0

The order of your cards no longer resets.

- The order and the hidden cards of Home and Control are saved on the Raspberry with your other settings. Opening
  KlippEye at another address (the IP, `raspberrypi.local`, port 80, the VPN) shows the same order.
- A phone turned sideways keeps its order. There is no tablet layout any more: below 1100 px you get the phone layout,
  and Settings → Appearance offers Phone and Computer.
- A layout that an earlier version saved only on this device is sent to the Raspberry the first time the page opens.
  A tablet layout becomes the phone's when the phone had none.
- «Usual order, everything shown» asks before it resets.
- Settings → Appearance → Cards says that during a print Home shows only the cards that matter then.

## 1.187.2

The numbers on the movement pad no longer overlap when you add the 50 and 100 mm steps.

- **Movement pad.** Each number is the step alone, without a sign: the sign is already in the direction of the gap. With
  three or four rings every ring writes its number once, the even rings on the up-right gap and the odd rings on the
  down-left one, so two numbers on the same gap are two rings apart and stay readable on a 320 px phone.

## 1.187.1

The tuning cards follow the dashboard's look more closely.

- **The phase correction card.** The «No report yet» and «Not calibrated yet» lines sit in a padded well, like the input
  shaper's empty line. The panel button is as tall as the buttons beside it and keeps its label on one line. In the run
  dialog the «Verify afterwards» and «Fine sweep» ticks no longer sit on top of their words, the close button is a drawn
  icon and keeps its distance from the title.
- **Speeds with the least vibration.** When a label takes two lines, the field beside it no longer sits higher than its
  neighbour: the fields of a row line up.
- **The speeds the dialog lists are the plugin's own.** With the point count, the lowest and the highest speed left empty,
  the line under the fields and the placeholders show the default speeds of the plugin (or the list in its config), cut
  by the toolhead limit, and not a made-up list. The bare fine sweep shows the range of the motor's own electrical period.
  What you type works as before. The hint and the refusal for the top speed name the same rounded-down value.
- **The panel button on an https dashboard** opens the panel on the dashboard's own address and no longer on `https://host:80`.
- **«The printer is busy».** When Klipper is busy but no phase run is going (a jog, a homing typed in the console) the
  buttons say so, instead of «A measurement is running».
- **Panel folders in quotes.** KlippEye reads the panel's folder from the nginx entry also when its path is in quotes.

## 1.187.0

The phase correction panel opens on KlippEye's own address.

- **The «Printer» link of the panel lands on KlippEye.** KlippEye now serves the plugin's web panel itself, from the folder
  the plugin's nginx entry names, at `/server/phase-correction/` (and the older `/phase-correction/`). Its link back to `/`
  therefore opens KlippEye and no longer the page that moved to another port. Guests can read the panel's files; the
  panel's own commands go through the same password check as everything else.
- **No need to run `klippeye web main` again** after installing the plugin. When KlippEye's site is on port 80, the panel
  button in the dashboard points to port 80 at once. Without KlippEye's site it keeps the address it had.

## 1.186.0

Phase correction runs: choose the number of points and the top test speed.

- **The speeds are yours to set.** The run dialog of Calibrate and Verify asks for the number of points (2 to 15), the
  lowest and the highest motor speed, instead of Quick, Standard and Fine. A line under the fields lists the speeds the
  run will measure, and the estimate uses the real count. The highest speed cannot be above what the toolhead speed limit
  allows; the dialog says what that is.
- **The fine sweep follows a lowered limit.** Verify's fine sweep takes a range (16 to 120 mm/s by default) and keeps to
  the speed limit you set, so the refusal added in 1.184.1 is gone. Verify now starts at 10 mm/s by default, as the
  plugin does.

## 1.185.0

The phase correction and input shaper cards follow the printer live.

- **A run started elsewhere shows up within a second.** If you start a phase measurement from the console or from the
  plugin's own page, the card shows its progress and locks its buttons, and shows the result when it ends. The card no
  longer asks the printer every 2 seconds while a run goes: it follows the read the dashboard already makes each second.
- **Results appear when the printer stops being busy.** The input shaper card, the belts line and the speeds to avoid
  read their results when Klipper finishes a command, instead of every 60 seconds.

## 1.184.1

Fixes from the review of the tuning tools (phase correction, Shake&Tune, Wobblescope, belts, speeds).

- **One measurement at a time, on every device.** The measuring buttons now ask Klipper whether it is running a command,
  when you tap them and again when you confirm. A phase calibration, Klipper's own shaper test, a Shake&Tune run, the belts
  test and a vibrations profile all count, whatever device started them and however long they last. Before, a run longer
  than five minutes, or one started from another phone, did not lock the others, and a second shake queued up behind the
  first. Only a Wobblescope test still locks until it ends, because it runs in its own service.
- **Phase correction.** Between Start and the first progress (the printer homes first) the card says "Starting..." and
  locks, so a second tap cannot queue a second calibration. A failed status read in the middle of a run no longer hides
  the Stop button, and a Stop that fails now says so. The fine sweep of Verify is refused when you lowered the speed limit,
  because the plugin's documentation does not say the sweep keeps to it.
- **Shake&Tune results.** With more than 20 results of one kind in the console, every read added them again with a new date
  and rewrote the file. They are now added once, and the belts reminder no longer resets by itself.
- **Smaller ones.** The speeds group follows the same lock as the other cards, also before the first status read. The
  "Check the belts" reminder is found by a marker, so it can be in your language or renamed. The Wobblescope link on port
  7140 always uses http, which is what it serves. The list of plugin pages is kept for a minute on the Raspberry. A slow
  emergency stop no longer says that a test may have started.

## 1.184.0

Settings → Motion has a new group, **Speeds with the least vibration**, when Shake&Tune is installed. It lists the speed
ranges of the last vibrations profile, best first, with the symmetry and the graph. They are advice for your slicer: nothing
is written to the printer. **Make a new profile** runs `CREATE_VIBRATIONS_PROFILE` with the settings you fill in (highest
speed, step, size, height, acceleration; empty ones use Shake&Tune's own). It asks first, says that the printer homes and
shakes for several minutes, and is off during a print and while another measurement runs. Without a profile yet, only the
button shows.

## 1.183.0

The maintenance card, under History, has a **Belts** line when Shake&Tune is installed. It shows the last belt result:
how alike the two belts are, the mechanical health Shake&Tune reports, the date, and the graph. **Measure the belts** runs
`COMPARE_BELTS_RESPONSES` after a question that says the toolhead moves and the printer shakes. The printer homes first
only when it is not homed. It is off during a print or a pause, and while the input shaper card has a measurement running;
a belts run locks that card in the same way, so no shaper test starts during it.

**Add a reminder** adds "Check the belts" every 200 printing hours, once. When a newer belt result arrives, that reminder is
marked done. With Wobblescope alone the line only links to its page, because it keeps no belt numbers.

## 1.182.0

The input shaper card can measure with Wobblescope, when its page is found. The switch at the top gets a third tool. You
tick the chips that record (all by default), pick sweep or pulse, and may change the start and end frequency, the sweep
speed and the acceleration per Hz; a field left empty keeps the value Wobblescope reads from `printer.cfg`. The dialog says
the toolhead moves and the printer shakes. The printer has to be homed first, and nothing starts during a print or a pause,
or while another measurement runs.

While the test runs the card shows it, with an emergency stop behind a confirmation that says Klipper goes into shutdown.
KlippEye cannot analyse a test, because Wobblescope does that in its own page, so when the test ends the card offers
**Analyse in Wobblescope**. Save the result there and it appears in the card's list of saved results, drawn with the same
chart as the other tools, with its recommendations as choices. **Save** writes the type, frequency and damping ratio like
the others. If Wobblescope does not answer, or refuses KlippEye, the card says so in one line and the other tools keep
working. A guest can look but not measure, stop or save.

## 1.181.0

The input shaper card now saves the damping ratio. «Save» writes `damping_ratio_x` (or `_y`) next to the shaper type and
frequency, in the same `[input_shaper]` section, and applies all three at once. For Klipper's own result it is 0.1, the value
the shapers were fitted with; for the «Measured» choice it is the one measured on the curve.

If Shake&Tune is installed, a switch at the top of the card picks the tool that measures, Klipper or Shake&Tune, and
remembers it on this device. Shake&Tune has its own settings (start and end frequency, sweep speed, acceleration per Hz,
square corner velocity, max smoothing, measuring height); a field left empty uses the plugin's default. After a run the card
shows the plugin's graph for the axis and its recommendations as choices, for example the shaper for low vibrations and the
one for performance, and saves the one you pick with its damping. The plugin prints its numbers only in Klipper's console,
so KlippEye keeps them: a result is still there after Klipper restarts. A measurement is refused during a print or a pause
and while another one runs. A guest can look but not measure or save.

## 1.180.0

Your phone now hears from the phase correction plugin. When a calibration or a verification ends you get one message:
how much the motor vibration changed («Phase correction: calibration finished, motor vibration −84 %», each motor named
when there are several), the plugin's reason when the run failed, or «stopped». When the plugin switches a motor's
correction off because its profile no longer fits, or reports a fault, you get a second message that names the motor and
the problem. Both have a switch and an editable text in Settings → Notifications, and both are on by default. A text you write for the first replaces only the plain message; the figure, failed and stopped messages keep their own words. Nothing
is sent for what was already true when the notification service starts.

## 1.179.0

The phase correction card now shows what the plugin's verifications found. For each motor you see the newest report: how
much the motor vibration changed with the range it could be in («Motor vibration −84 % (−88 to −80)»), the change in all
vibration, and the speed where the correction helped least. A chart draws the vibration at each speed with the correction
off and on, and the range of the result as a band. **Open the picture** shows the plugin's own graph. A report made with
other tables than the ones loaded now says «older tables». A calibration newer than every verification says «estimate, not
verified», so a figure that was never measured is not taken for one. With no report the card says «No report yet». The
card reads the reports' folder when it opens and when a run ends, never in between.

## 1.178.0

The phase correction card can now run the measurements. Calibrate and Verify open a dialog with the settings that matter,
already filled with the printer's own values, and only what you change is sent to the plugin. You can pick the motor, how
many speed points to measure (quick, standard or fine), the lowest motor speed, the toolhead speed limit, the Z height,
the acceleration, the accelerometer when there are two or more, and the model. Verify has the number of repeats and the fine sweep.
If you never print slowly, raise the lowest speed to save time: the dialog says these are motor speeds and what happens
below the lowest point. «Verify afterwards» runs the verification once a good calibration has finished. The dialog shows
the estimated time. Start asks first, says that the whole bed must be clear and how fast the toolhead goes, and homes the
printer if it is not homed. It is refused during a print or another measurement. While a run goes on, the card shows
«Point 6 of 24, 40 mm/s, about 8 min left», reads the plugin every 2 seconds and stops reading when the run is over. A
button stops the run after the point it is on. When the run ends, the card says whether it finished, was stopped or failed,
with the plugin's reason. Guests see the progress and cannot start or stop anything.

## 1.177.0

Printers that use the klipper-phase-correction plugin get a new card on the Control page (on the computer, on Calibration).
It shows whether the correction is on and for how many motors, and a button turns it on or off after asking you first. If a
motor is off, the card says so next to that motor and gives the plugin's reason, for example a changed microstep setting. A
printer with no calibration saved yet says «Not calibrated yet» and has no switch. The switch is locked while a print or a
measurement runs. When the plugin is installed but does not answer, the card says so in one line. The card reads the plugin
once when it opens and again after Klipper restarts, never in between. Guests see the state and cannot switch it. When the
panel's page is found, a button opens it, also before a calibration is saved, because that is where you calibrate. The guide
has a Phase correction section.

## 1.176.0

The System page has a new card, Plugin pages, with a button for the phase correction panel and one for Wobblescope. Their
address depends on how the web server is set up (port 80, the port the previous page moved to, or Wobblescope's own
port 7140), and until now you had to know it. KlippEye reads it from the web server's sites and the buttons open the page in
a new tab. A page it cannot find gets no button, and without any the card is not there. Guests can see the buttons.
In the Android app these pages open in the app's own window.

## 1.175.1

With KlippEye at the Raspberry's main address, the pages that Klipper plugins add to the web server answered with a
Moonraker "404 Not Found". An example is the phase correction panel at `/server/phase-correction/`. KlippEye's site on
port 80 copied only the camera from the page that was there before. It now also copies the plugins' pages, behind the
same password as the camera. A plugin installed after the move writes its page into the old page's site, now on port 81,
so run `klippeye web main` once more and the page shows at the main address too.

## 1.175.0

KlippEye can now watch a printer whose Moonraker runs somewhere else. Install it with
`--moonraker http://HOST:PORT`: the dashboard, the notifications and the camera all use that address. The configuration
editor, the logs, the input shaper files and the printer functions' macros still need the printer's files on this
Raspberry. The address is kept in `server.json` in the data folder, so a later run or an update keeps it.

A second printer on the same Raspberry can have its own KlippEye. `install.sh --instance b --data ~/printer_2_data
--port 8086 --moonraker http://127.0.0.1:7126` adds the services `klippeye-b` and `klippeye-notifier-b`, with their own
data folder, their own port and their own HTTPS port (8444 here, next to the first printer's 8443). The installer refuses
a data folder or a port that another KlippEye already uses. The terminal commands take `--instance b` first:
`klippeye --instance b diagnose` reports that printer's services, and `klippeye --instance b uninstall` removes only that
one and leaves the program folder for the other. The hints in its dashboard name the same commands. The first printer's
install keeps the names, port, update entry and behaviour it had. The guide (chapter 2) shows the steps.

The program folder is shared, so only the first printer's dashboard updates it; the second printer's update page says
so. The backend and the notifications service now read the release in the program folder once a minute. When it changed,
they restart by themselves to run it, but only once Klipper says that no print is running: while a print runs, or while
Moonraker or Klipper does not answer, they wait. In the meantime the second printer's dashboard may say that the page is
newer than the service, until the print ends. This is how the second printer gets an update. On the first printer the
update restarts the backend itself, so it may restart a second time a minute later, and the notifications service
restarts once per release.

## 1.174.1

With **All cameras** switched on, the **Small window** entry in the camera's menu did nothing on the phone. It now opens
the window.

Smaller fixes:
- The set-up guide counts Telegram, Discord, e-mail, Pushover and Gotify as notifications, and Settings search finds them.
- On the System tab the two small markers (new announcements and the red count) no longer sit on top of each other.
- An announcement shows «Read» only when its address starts with http or https.
- The announcement list updates on every Moonraker announcement event, not only a new one.
- Removing a notification service and making a new ntfy address ask in the app's own dialog.
- A service name the backend does not know now answers 400, so the dashboard no longer reads it as an old backend.
- In 3D the G-code legend squares are grey, as the model is.
- A notification that could not be sent drops its photo, so waiting notices do not hold large pictures for hours.
- «Finished» on Home remembers only the last dismissed print (one stored value instead of one per print).
- Installing with pacman refreshes the package database first.

## 1.174.0

The G-code viewer can now show a file in 3D. Tap **3D** next to the layer number: the layers up to the one you chose
appear at an angle, that layer in the accent colour and the ones under it dimmed. Drag to turn it, pinch or use the mouse
wheel to zoom, and double tap to put it back. The slider still picks the top layer, so you can watch the part grow. On
very big files, turning, zooming or changing layer draws only some of the layers, then all of them once you stop.
Travel moves and the nozzle show in the flat view only.

## 1.173.0

The dashboard now speaks four more languages: Dutch, Czech, Japanese and Turkish. Pick one in Settings → Language, or let
*Automatic* follow your device. They were translated by machine, so some wording may sound odd. If you read one of them
natively, corrections are welcome. The sign-in page and the notifications still appear in English in these languages
until they are translated too.

## 1.172.0

The installer now works on Arch and Fedora based systems too. Where there is no `apt`, it installs what KlippEye needs
with `pacman` or `dnf`, under that system's package names. systemd is still needed: without it the installer stops at once,
before changing anything. On a system with another package manager it stops and lists the packages to install by hand,
with the command to run afterwards. The guide's install chapter has a short «Other systems» part.

## 1.171.0

Notifications can now also go to Telegram, Discord, e-mail, Pushover or Gotify, next to ntfy or instead of it. In
Settings → Notifications, tap **More services**, open a service, fill in its fields and save. Each service has its own
**Send a test**, and a short note says where to get its token. Telegram, Discord, Pushover and e-mail also get a photo
from the camera with the text. Tokens and passwords stay on the Raspberry: after saving, the page shows only that one is
saved, and guests cannot see them. The guide (chapter 6) says what each service asks for.

## 1.170.0

With two or more cameras, the camera menu has **All cameras**. It shows every camera at once, one under the other on a
phone and two side by side on a computer, each with its name. A tap on a camera goes back to watching only that one. To
spare the Raspberry, each camera in the grid refreshes at most five times a second, and a camera that streams video here
shows photos in the grid. The choice stays on this device.

## 1.169.0

The temperature window of the nozzle and the bed has **Calibrate PID**, so you no longer type `PID_CALIBRATE` in the
console. It appears when Klipper tunes that heater by PID. The target starts at your first material's temperature. For the
nozzle, set the part fan the way you print before you start, because the test runs with the fan as it is. **Start** asks
first. While Klipper measures, the window shows the live temperature and **Stop**, which asks and then makes an
emergency stop (Klipper shuts down and needs a firmware restart afterwards, because it cannot take another command while it
measures). Closing the window does not stop the test, and **Calibrate PID** brings the running window back. When Klipper reports the result the window shows Kp, Ki and Kd, and **Save
to config** asks the usual question before it sends `SAVE_CONFIG`. It is not offered during a print, and a print that
starts while the window waits for **Start** closes it.

## 1.168.0

The dashboard can now be added to a phone's home screen as an app, with the KlippEye icon and full screen. On iPhone use
Share → Add to Home Screen in Safari; on Android use the browser's menu → Add to Home screen. On Android the icon takes your printer's name; on iPhone it is called KlippEye. It is still the web
page, so it needs the Raspberry to be reachable, and it does not send
notifications on an iPhone. The guide has the steps (section 7).

## 1.167.0

Home now has a moment for the end of a print. For 30 minutes after a print finishes, is cancelled or stops with an error,
a card shows the file and how long it took. **How did it go?** takes you to the question about the print. **Print again**
asks, then starts the same file. **Cool down** asks, then sets the hotend and the bed to 0. **Done** closes the card for
that print, also after a reload. The card goes away by itself after 30 minutes, when a new print starts or when you
raise a heater's target. A cancelled or failed print has **Print again** and **Done** only. Without Moonraker's print
history there is no card. If you changed the order of the cards, the new one is at the end of the list: move it in
Settings → Appearance → Cards.

## 1.166.0

The System page now shows Moonraker's announcements: a Klipper change that needs a step from you, a security note.
Each one has a Read link to its page and a Dismiss button. An important one also puts a dot on the System tab. Guests
see them but cannot dismiss. The list is read when the dashboard opens and when Moonraker says it changed. An older
Moonraker with no announcements shows nothing.

## 1.165.0

The Config page now shows Klipper's configuration warnings. After a Klipper update, options that are deprecated or
renamed are reported by Klipper, but nothing showed them. A card above the files lists each warning with the file and
line of its section; Open takes you to that line in the editor. The Config tab shows how many there are. Without
warnings, or with a Klipper that does not report them, nothing appears.

## 1.164.3

The last colours written by hand in the dashboard now come from the colour tokens, so the dark and the light page
each use their own. The dark page looks the same. On the light page a few things are a little darker and easier to
read: the AI badge's dot, the cool-down snowflake, the start of the progress bar, the config editor's line numbers,
the X and Y letters of the bed mesh and the lines of the shaper chart. The temperature and shaper charts, the G-code
viewer and the bed mesh scale have their colours named once in the tokens.

A test (`tests/test_colours.py`) now fails when a hex or `rgb()` colour is written by hand. The few places that keep one
are listed in it with the reason: the editor's syntax colours, the previews of the looks, the accent choices and the
colours sent to the printer's light.

## 1.164.2

The step numbers on the movement pad are now at least 12 px on a 320 px phone. The pad is drawn smaller there and the
numbers came out at about 11 px; they now grow with it. Larger phones look the same.

## 1.164.1

The light switch no longer goes back on its own over a slow connection. From outside the home network (through a VPN,
say, with the camera using the upload) the light switched off, but the page's checks of its state did not come back in
time: after 12 seconds the switch turned itself back on and said «The light did not respond». Now it goes back only when
a check comes back and the light is still in the old state; while no check comes back, it keeps waiting.

## 1.164.0

When the online AI services run out of quota (or have no key), the local model now judges alone, the same way it does when
the online AI is switched off. Three «sure» looks in a row count as a verdict, and the automatic pause and cancel follow
their own switches as they do for the online AI: on, they act; off, you only get the notification.

The switch «Stop on the local model alone when the online AI cannot answer» is gone. Before, with it off (the default), a
monitor whose services had used up their quota only warned you, even with the automatic pause on.

## 1.163.3

The printer's logo and name in the top bar no longer have a thin outline around them. It still opens the list of your printers, with the small arrow and a light background when you touch it.

## 1.163.2

A second pass over the documentation and the help texts in the dashboard. The program does not change.

- The install chapter folds the advice on which port to pick into the question itself, and the two long paragraphs on the
  AI monitor's second look and the local model are now lists and short headings. Chapter 5 starts by saying that the
  monitor works with no key.
- The AI monitor part of the reference is a list of its groups instead of one long sentence.
- The guides for the API, the tests, the dashboard sources, the app and the model training are cleaned of owner-specific
  wording and of dashes, and the early Italian design notes are marked as history.
- The «?» texts in the dashboard match the guide: the AI help describes OpenCV, the local model and the online AI, the
  motion help no longer names one printer, and the app message points to `android/README.md`. All nine languages are updated.

## 1.163.1

The guides and the README are rewritten for someone who installs KlippEye for the first time, in English and Italian.
Nothing changes in the program.

- The user guide now says which port to pick at install (and how to change it later), what the stable and dev channels
  are, how Home follows the printer, how the strip under the camera reads, how uploads look, and when the local model may
  pause a print on its own. The last point is only when the online AI is switched off, or when no service can answer and
  you switched on «Stop on the local model alone when the online AI cannot answer».
- A new part of chapter 10 lists what leaves the Raspberry: the picture of an alarm to the online AI you chose, the end of
  a log when you ask for an analysis, the text of a notification to ntfy, and the request for new versions to GitHub.
- The page-by-page reference covers the AI strip, the new Home cards, uploads, menus and the AI keys that show first.
  The guide also says that the phone gets a message when the monitor cannot see the print for 3 minutes.
- Pictures are retaken in both languages, with three new ones: Home with nothing printing, the camera with the AI strip,
  and the Files page.
- The Italian pages follow the English ones heading by heading. A new test (`tests/test_docs.py`) fails when a link, a
  picture or a `#anchor` points to nothing, or when the two languages drift apart.
- Chapter 10 has a new title, so its link is now `#10-password-security-and-privacy` (`#10-password-sicurezza-e-privacy`
  in Italian).

## 1.163.0

Home shows what matters in each moment.

- A strip under the camera says what the AI monitor is doing: watching, paused, cannot see the print, off, or waiting
  for a print. While it watches, a small bar shows the local model's last score with its «doubt» and «sure» marks, and
  the last verdict of the online AI appears next to it. A tap opens the AI monitor.
- The print card shows two large figures: when the print ends and how much time is left. The other figures keep their
  place, without the two that moved up.
- While a print runs, the heaters card is folded and its title line shows the temperatures. One tap opens it, and it
  closes again at the next print. Outside a print nothing changes.
- When nothing prints, Home has a card with the next job of the queue and the three newest files. Print asks first,
  as everywhere. In a pause there is a card with Load, Unload and Park, only if your printer has those functions; each
  one asks before it runs. While printing there is a card with the speed and flow factors.
- The new cards are in Settings, Appearance, Cards, so you can move or hide them.
- On a computer, the cards that a print sets aside move to the end of the side column, under «Set aside for now», and
  are still there to use. Before, the computer's page ignored the moment.

## 1.162.0

The page follows a few rules of how people read screens.

- A row of buttons wider than the screen (the theme choice in Russian on a 320 px phone) now scrolls inside its box. The
  last button shows only in part at the edge, so it is clear that you can swipe.
- The guide opened with a «?» button now blurs the page under it, like every other dialog and sheet.
- On the AI monitor page, the warning that the notification service is missing now sits above the Pause and Cancel
  switches it is about, not at the top of the page.
- The temperature window of a heater that is off opens with the last temperature you set, or the first material's if
  there is none, instead of 0. A macro's form opens with the values you typed the last time. The camera calibration's
  marker temperatures start from the first material too.
- The steps of the timelapse install guide, of the phone notification set-up and of the camera calibration are joined
  by a line.
- The keys of the AI services show Groq, Gemini, OpenAI and Anthropic, and the ones you already use. The others are behind
  «More services».

## 1.161.0

Small things move the way you expect.

- A button that changes after you press it (Copy, then Copied) changes its width and its icon smoothly. The check mark
  pops in. Before, the text just switched.
- In the settings, a text field starts with its name inside it. When you tap the field or it has a value, the name
  moves up and gets smaller. It is still the field's real label, and the text you type stays at 16 px. The hint inside
  the field shows once the name has moved.
- In the guided set-up the steps are dots joined by a line. When you go on, the line fills in less than half a second and
  then the next dot grows and takes the accent colour. Going back empties the line.
- A job you remove from the print queue, a print you remove from the history, a file you delete and an upload row that
  goes away slide out and fade. The rows below move up as the gap closes. A file tile only shrinks and fades, because
  its place in the grid cannot close.
- In the photo viewer the picture follows your finger while you drag it and springs back when you let go. A drag does
  not hide the buttons the way a tap does.
- With reduced motion on, all of these happen at once. Nothing moves while the page is at rest.

## 1.160.0

Uploading files shows what is happening.

- While you drag files over the print files or the configuration files, the card answers before you let go: an accent
  border, a soft glow and «Release to upload», with the folder they will go into.
- Each file has its own row and its own bar with the percent, the time left and the speed. Two files go up at a time;
  the others wait in their rows. A file that fails never stops the rest.
- A file that failed stays in its row with the reason (for example, no space left) and a «Retry» button that sends only
  that file again. Nothing is chosen a second time.
- When a file has arrived the row shows its type and size, and a small preview for pictures. A few seconds after
  everything arrived the rows go away.
- The Files page now has an «Upload» button and takes files dragged from the computer, for print files.

## 1.159.0

Menus and choice lists work like one dropdown now.

- A menu opens upward when there is no room below, and stays inside the screen sideways.
- The keyboard works in every menu: the arrow keys move, Home and End jump to the first and last choice, Enter picks.
  Escape closes the menu and the focus goes back to the button that opened it.
- A menu with more than 10 choices (the printer switch with many printers, for example) has a search field at the top.
  The focus starts in it, typing hides the choices that do not match, and an empty result says «Nothing found».
- A menu opens in about 150 ms instead of the slower spring.
- The printer switch in the top bar has an outline and a 44 px touch area. The buttons that open a menu are as easy to hit.
- The measurement picker of the input shaper and the light pickers in Settings are menus of this kind, with the chosen
  value and an arrow, instead of the browser's own list.

## 1.158.0

Small refinements to the look of the dashboard.

- Rounded corners that sit inside other rounded corners now share the same centre. The menus (printer switch, camera
  menu) and the file tiles had inner corners a little too round for the gap around them; they are now the outer radius
  minus the outline and the gap. Where the gap is wide the inner box keeps its own radius. A new browser test measures
  nested corners on the phone and the computer layouts.
- No more capital-letter labels: the small group titles in Settings, Devices, the power sheet, the temperature table and
  the time-lapse list are written as normal text.
- About 100 colours written by hand in the style sheets now come from the shared colour variables (white, black, the
  status colours, a few blues and yellows). The dark page looks the same. About 95 one-off colours are left.

## 1.157.1

Nothing changes for you. This is a tidy-up of the AI monitor's code.

- The rule for «when does the local model ask the online AI by itself» and the step that joins the toolhead mask with
  the purge marks used to be written in three places: the live monitor, the replay (`scripts/replay.py`) and
  `ml/evaluate.py`. Now each is written once, in `backend/monitor_core.py` (`ask_rule`, `prepare_check`), so a measurement
  uses the rule that runs on the printer. On a synthetic recording and on 200 random score series the replay and the
  evaluation give the same alarms and asks as before.
- Removed code nobody called: `load_ai_config`, `shaper_pulses`, the unused `/api/macros/run` route (the dashboard sends
  macros through Moonraker) and the unused `/api/camera/calibration/template/<kind>` route.

## 1.157.0

Your phone now tells you when the AI monitor cannot see the print.

- Since 1.148.0 the dashboard says «no picture from the camera» or «Moonraker does not answer», but only if you are
  looking at it. During a long print you could think the monitor was watching when it was blind.
- Now the notifier reads that status while a print runs. If the monitor stays blind for 3 minutes, you get one
  notification. When it sees again, you get one more. A camera that drops a picture and comes back is not told.
- Nothing is sent when no print runs, and the notifier never pauses or cancels because of it. It only tells you.
- The two texts are in all 10 notification languages. They have no switch in the dashboard: to turn them off, set
  `"monitor_blind": false` and `"monitor_back": false` under `events` in `notifier.json`.

## 1.156.1

The phone's back button and the Escape key now close every dialog and sheet of the dashboard.

- Before, only the confirmations (1.153.0) answered. The power sheet, the temperature and position dialogs, the file's
  action sheet, the print confirmation, the folder and name sheets of the configuration files, the macro picker and its
  parameter sheet, the bed screws sheet, the update dialog, the photo viewer and the file editor stayed open when you
  pressed back: the app said it had handled it and nothing happened.
- Escape did nothing in most layers that already closed with back (file details, history, queue, spools, printers). It
  closes them now. It still leaves alone an open menu, the console's suggestions and the code editor, where it has its own
  meaning. An editor with unsaved changes asks before it closes.

## 1.156.0

The camera calibration is no longer wrong at the edges of the bed while it says «good».

- The fit now has a weak pull of the two lens terms towards zero, so twelve taps can no longer bend the lens into a
  curve that fits them and nothing else. On simulated cameras with 1 px of tap noise the worst error over the whole bed
  was 400 to 4,000 px (median) and every fit was still rated «good». It is now 4 to 11 px (median), and 2 fits of 20 in
  the worst lens are off by about 160 px. The error at the taps rises by 0.15 px.
- A fit whose lens curve turns back before the far corner of the picture is thrown away.
- The camera watch no longer says «moved» when fewer than half of the matched details move together. A look at the new
  camera had decided the camera had turned by 135 degrees from 25 of 63 matches, which switched the masks and the
  watched bed off.
- Dragging a bed corner, undoing a correction, checking the camera and a correction made by the camera watch now
  describe the kept false alarms on the new view. Before, the first drag made every false alarm stop matching.
- A delta printer starts without the gantry bar in its mask, so the monitor watches the bed near the nozzle's row. A
  printer that already has a saved shape keeps it.

## 1.155.1

Pause, Resume and Cancel no longer show a raw error when Klipper is slow.

- Pressing Cancel could show «Non riuscito: HTTPConnectionPool(host='127.0.0.1', port=7125): Read timed out». KlippEye
  waited only 10 seconds for Klipper to finish the cancel macro (parking moves, heaters off), and a slower printer ran out
  the wait while the macro was still running. Pause, Resume and Cancel now get up to 5 minutes, whether they come from the
  dashboard buttons, the notifier or a program using `/printer/print/*`. Other commands keep the 10 seconds.
- If the wait still runs out, the dashboard says «The printer is still working on it. Look at the print card.» and not
  «Failed». The action is not lost: Klipper carries on with it.
- When Moonraker does not answer in time or cannot be reached, the service sends a short text («Moonraker did not answer in
  time», «Moonraker is not reachable»). The library's error text no longer reaches the screen.

## 1.155.0

The tests and the release check more.

- A release is tagged only when the install and update test passed too. That test ran as a separate workflow that the
  release step never looked at; it is now a job of «Tests».
- The browser tests now run every `*_test.py` of `tests/ui/`. A hand-written list had left out five of them: print review,
  temperature presets, light and dark theme, tidy-up and the visual check. They add about 4 minutes.
- Seven checks that could not fail now check something (the retry of the screws tilt, the closing of the menu, the old
  app's badge and others), and three that proved nothing are gone.
- On GitHub, a check that is skipped counts as a failure: no nginx or sudo, no Playwright or Kotlin for the install test,
  no `cryptography` for the notifier. Before, they printed «skipped» and passed.

## 1.154.0

Small fixes to the look of the dashboard.

- The phone's tab bar and the page titles are translated. «Files» and «Config» used to stay in English in every language;
  now they read «Pliki» and «Konfig» in Polish, «Dateien» and «Konfig» in German, and so on. The computer's top tabs too.
- Small buttons answer a tap in a 44 px square around them, with the same look: the fold arrow of a card, the fan − and +,
  the round buttons in the top bar (emergency stop included), the AI badge, the «?» buttons and the menu of a file. Before,
  they were 28 to 40 px, easy to miss with a thumb.
- The name «KlippEye» in the top bar is no longer cut to «KlippE…» on phones 360 to 389 px wide. The bar uses 6 px gaps,
  and phones under 390 px get the smaller logo.
- A fan's name wraps onto more lines instead of being cut. In German, Polish and Russian two fans both read «Wentylato…».
- When the Raspberry or Moonraker does not answer, the strip «The printer does not answer: trying again…» shows after two
  reads, about 3 seconds, and the heater tiles keep the last temperatures. Before, they turned to «0.0°» with no sign, and the
  strip came after 15 seconds or never.

## 1.153.0

Small fixes in the dashboard.

- The phone's back button and Escape now close a confirmation (save config, cancel print and the others). Before, back did
  nothing visible and the box stayed open.
- The list of Moonraker's add-ons is read again when Klipper is back after a restart. The Timelapse section updates by
  itself; the queue, power devices and Spoolman look again the next time they open. Before, an add-on installed while the
  page was open showed up only after a reload.
- A pin called `chamber_heater_relay`, `psu_enabled` or a case fan is no longer offered as a light, here and in Home Assistant, so
  a tap or an automation cannot switch a relay by mistake. Names are matched as whole words («led», «lamp», «luci») and
  «light» anywhere, so `caselight` still works.
- A `pca9533` or `pca9632` LED output is now found as a light. The settings used to drop it because its name has digits.
- «Clear console» no longer depends on the phone's clock. With the clock a few minutes off, new lines stayed hidden after
  the clear or cleared lines came back.
- A file sliced again under the same name shows its new time, layers and picture when the next print starts. Before, the
  old figures stayed until the page was reloaded.
- When a camera photo never arrives (a connection that stalls), the camera asks for a new one after 8 seconds and says it is not
  answering. Before, the picture froze and looked live.
- An update that Moonraker answers late (more than 12 seconds) is no longer asked again and shown as «Failed» while it is
  running. The dialog goes on to wait for it to finish.
- The G-code viewer does not scan every segment again at each move of the finger, so panning a big file is smoother.
- Settings → Updates → Android app: a Raspberry with no app published now says «There is no app on the Raspberry yet».
  Outside Italian it showed «not complete» with an error.

## 1.152.0

Home Assistant / MQTT and the local model's levels.

- When Klipper is down but Moonraker still answers, KlippEye now publishes the state «offline» to MQTT, once. Before,
  nothing was sent and the last retained state, often «printing», stayed on the broker, so an automation waiting for the
  end or the failure of a print never ran after a Klipper crash.
- The MQTT client id now ends with a short part of the machine's own id (`/etc/machine-id`). Two Raspberries with the
  default host name used the same id, the broker dropped the older connection each time, and both reconnected every few
  seconds. Topics and Home Assistant's entities keep their names. The id changes once, so an old session on the broker
  is dropped on the next connection.
- A `monitor.json` edited by hand with «Sure from» at or below «In doubt from» is no longer loaded as it is. Both go back to
  the defaults, as the settings page already refused such a pair. Two settings saved at the same moment also can no longer
  slip a wrong pair past the check.

## 1.151.0

Android app 1.9.0. Update it from Settings → Updates → Android app once KlippEye is updated. The printer's program is unchanged.

- The app's link with the dashboard answers only to the dashboard's own page. Before, any page the window ended up on after a
  redirect or a link could change the addresses, the notification server or the saved certificate, start downloads and
  start an app update. Now every call is refused unless the page has the same scheme, address and port the app connected to.
  A web page shown in a frame inside the dashboard (the «Web page» camera) is still not told apart: Android does not say
  which frame calls.
- A Raspberry whose HTTPS certificate the app knows is now looked for over https only. Before, the app also tried http, so
  someone on the network who blocked port 443 and answered on http was accepted, with the bridge. If you later switch HTTPS
  off on the Raspberry, open the app's «Addresses» window and save: it forgets the certificate and finds the Raspberry over http.
- The app's workflow gives the signing password only to the steps that need it, and its third-party actions are pinned to a
  commit. Before, every step of the build, including those that run other people's code, could read it.
- The signing password advice is now «a random password» (`openssl rand -base64 24`), not «a sentence». The key and the
  way the app is signed are the same, so phones keep updating. `android/README.md` says what moving the key into a GitHub
  secret would take; that is a choice for the owner.
- The old app's key `android/chiave/vzbot.p12` is removed from the repository, with its secret name in the workflow.

## 1.150.0

The tools that train the local model no longer depend on someone remembering which prints are for measuring. The
program on the printer is unchanged.

- The nine prints kept for measuring are now listed in `models/base/kept-out.txt`. `ml/datasets.py --klippeye` skips them
  and the answer given about the same print, and says how many. Before, nothing stopped the next retrain from learning
  from them, which would have made the numbers in `models/base/README.md` meaningless.
- A print that was recorded and also answered in «How did the print go?» was put in the list twice, under two groups,
  so one copy could land in training and the other in the measuring set. It now counts once, as `ml/evaluate.py` already did.
- `ml/download.py` kept collections whose licence was written «CC BY NC 4.0» or «CC BY SA 4.0» (with spaces), and ODbL,
  GPL or no licence at all. It now keeps only licences known to be open and prints what it left out.
- A download cut in the middle counted as «already here» and stayed partial. A collection is now finished only when its
  `klippeye-source.json` exists.
- The Colab notebook measured the model on the prints it had just trained on. `ml/evaluate.py --trained` warns that the
  numbers are too good and marks the report, and the notebook uses it.

## 1.149.0

The online AI chain no longer loses an answer.

- A service that answered with something that was not JSON (a web page from a gateway, say) ended the whole analysis. Nothing
  was recorded, even when the first look had already proposed a pause. Any failure of one question now counts as that service
  not answering: the next one is asked, and a pause whose second look fails stays standing.
- An answer that could not be read stopped the chain at the first service. The backup service is now asked as well. The
  history only says «answer not readable» when none of them gave a verdict.
- The AI's advice is read from its first word. A model that echoed the template (`CONTINUE|PAUSE|CANCEL`) was taken as a
  cancel, and «Continue, no need to pause» as a pause.
- Two alarms close together could start two analyses at once: double paid questions, two alerts and a verdict that went
  back in time. An alarm that comes while one analysis is running now waits for its verdict.
- Two devices saving AI keys at the same moment could lose most of them while both were told «saved». The keys are now
  saved one request at a time.

## 1.148.0

The AI monitor no longer stops without saying so.

- With a calibrated camera and no working local model (OpenCV could not load it), every check failed with an error and no
  alarm ever reached the online AI. The motion detection now asks the AI as it should.
- A camera address that is really a video stream (the address most camera pages show) froze the monitor for good and filled
  the Raspberry's memory. The photo is now read in pieces, with a size limit and a time limit, and a stream is refused. The
  «Try» button in Settings, Camera says so.
- When the camera sends no picture, or Moonraker does not answer, the dashboard now says it: the status reads «no picture
  from the camera» or «Moonraker does not answer», and the AI badge turns amber. Before, it kept the last status and
  looked like it was watching.
- A light switched on and left on gave a false alarm half a minute later. The monitor now waits until its background has
  taken the new light in before it treats a big change as real.
- The replay of a recording now leaves out the purge marks, as the live monitor does. Alarm counts from replays are no
  longer higher than what happens on the printer. Recordings made before this release have no purge file and replay as before.

## 1.147.0

Access and network: the password stays on, and port 80 is as closed as port 8085.

- A failed read of the access file (a tired SD card, a permission glitch) used to switch the password off and save that.
  It now keeps the password and refuses requests until the file can be read.
- With KlippEye on port 80, a page on another website could post a G-code file to the printer when no password was set.
  nginx now tells KlippEye the real method and address of each request, and KlippEye checks those.
- With a password on, the camera on port 80 was open to everyone. It now asks like the rest. Guests can still watch it.
- An unknown camera address on port 80 (`/webcam9/`) made KlippEye call itself over and over and froze the dashboard for
  seconds. It now answers at once with an error.
- File names with `#` or `?` now open, print and delete the right file. A delete could hit a different file before.
- Wrong passwords sent at the same moment were checked together. Each try is now counted before it is checked.
- Through the HTTPS entrance, a client could set its own address for the second request on a connection, and so guess
  passwords without the wait. Each connection now carries one request.
- With a password on, a slicer's connection test used to pass and every upload then failed. The test now fails too.
- «Log out all the other devices» could send the device that asked to the login page: its requests already on their way
  were refused. That device now keeps working for 15 seconds with its old cookie. The others are out at once.

If KlippEye is on port 80, run `klippeye web main` again so the new nginx file is written.

## 1.146.0

The config editor no longer writes over a newer file.

- The editor opened a copy of the file it had read earlier, and Save never checked the file again. After a calibration
  ended with SAVE_CONFIG, or after a change saved from another browser, Save wrote the old text back over it. Klipper's
  SAVE_CONFIG block at the end of `printer.cfg` was lost, and the earlier version kept for you was the old text too.
- The editor now reads the file from the Raspberry every time it opens. Before saving it reads it once more. If it
  changed since you opened it, it asks. «Save anyway» keeps the other text in the earlier versions and keeps Klipper's
  newer SAVE_CONFIG block in the file.
- A system log opened from System is now read-only. Save used to put a copy of it into the config folder.
- A macro value with a space, such as `MSG=hello world`, is now sent in double quotes. Klipper refused it as a malformed command.

## 1.145.0

Two dashboards open at the same time no longer undo each other's settings.

- All dashboard settings are saved as one document on the Raspberry, and a page sent its whole copy at every change. A page
  left open on the computer could then bring back an old printer name, or switch "Cancel by itself" on again after you had
  switched it off on the phone. The notifier acts on that switch, so a print could be cancelled by an old page.
- Before saving, the page now reads the Raspberry's copy and puts only its own changes on top. A list such as the
  materials is still saved as a whole, so two devices changing the materials in the same moment keep the later change.

## 1.144.0

A damaged file no longer stops KlippEye, and what you taught it is not lost.

- After a power cut, `false_alarms.npz` could be empty or half written. KlippEye then failed to start, and systemd tried
  again in a loop until someone deleted the file over SSH. A damaged file is now an empty memory. The embeddings and what
  each one is are kept in one file, written whole or not at all, so they can no longer fall out of step and wipe
  the alarms you marked. Old installs are read once and moved to the new file.
- A damaged `personal/cache.npz` gave an error at every training of the personal layer and was never rewritten. It is
  now made again.
- After a new base model, describing your false alarms again no longer stops the monitor's local looks. They used to wait
  seconds (a minute with 300 alarms).
- Marking an alarm «false» while the monitor was checking could store the live picture's description instead of the
  alarm's. That could later silence a real failure. The description now travels with the result.
- With more than 4,000 fine examples, every call copied and removed the same pictures again, minutes of writing to the SD
  card per answer. Once the limit is reached, no more fine pictures are copied.
- With more than 1,500 failed examples, training used only the oldest failed prints. It now takes them evenly from all
  of them.
- When a restart splits a print into two recordings, «failed at 2.5 h» labelled none of them. Every recording of that
  print is now labelled: the part before the moment as fine, the part with it as failed.
- Deleting a recording because the size limit was reached held the monitor for a moment on a slow SD card. The folder
  is now renamed at once and removed in the background.

## 1.143.0

Klipper always starts after KlippEye writes its macros file.

- Choosing a macro of your own (`M600`, your runout macro) as a filament change announcer left Klipper unable to start:
  Klipper merges two sections with the same name, and KlippEye's wrapper clashed with your macro. KlippEye now refuses
  such a name and says what to do instead: add a line such as `RESPOND MSG="Filament change"` to your macro and write
  the same words under «A line in the console». The settings page no longer lists your macros for this.
- If an announcer you chose earlier already stops Klipper from starting, open Settings, Printer functions, take it away
  and press Apply. This now works even while Klipper is down.
- When `printer.cfg` is a link into a folder you keep in git (or any other link), KlippEye used to replace the link with
  a plain file when it added its include, so your repository never got the line. It now writes through the link. The
  same holds for every file KlippEye saves.

## 1.142.0

The install and repair scripts no longer empty files, use the wrong folder, or restart Moonraker in the middle of a print.

- On a full SD card, `klippeye uninstall`, the undo and a channel change could leave `moonraker.conf` and
  `moonraker.asvc` at 0 bytes, say they had removed the entry, and restart Moonraker anyway. Now each file is written
  next to the old one and swapped in only when the write worked. If it did not, the old file stays whole and the script
  says so.
- The `klippeye` command now uses the same data folder as the services. On a Pi whose printer folder is not
  `~/printer_data` (for example `printer_1_data`), `klippeye password` and `klippeye status` used another folder, so a
  password set from the command protected nothing. Run the installer once more to get the new command.
- When Moonraker is printing but slow to answer on a busy Pi, the installer, the undo and the update channel switch no
  longer take it for «not printing» and restart Moonraker. A refused connection or an error answer from Moonraker
  still counts as «not printing».
- After a power cut, a Pi whose clock is still behind no longer takes the git lock left by the cut for a running
  update. The self-repair removes it and restores the half-written dashboard instead of saying «try again in a moment».
- When git's own copy is damaged, the self-repair says so and points to Recover. Before, it listed no files and
  reported «All program files are intact».

## 1.141.0

Prints from the job queue, automatic pauses that are always announced, and the local model alone stops a print only when it must.

- When Moonraker's job queue goes from one file to the next between two checks, the notifier took both for one print. The
  first one never got «Print completed», and the next one could get no automatic pause on its first real alarm, or one
  too early because it counted a verdict of the first file. Now a new file is a new print.
- If the automatic pause failed once (Moonraker busy) and worked on the retry within three minutes, the message that
  says so was held back as a repeat. It now always goes out.
- A channel that cannot be reached no longer holds back the others. Before, a notice waiting to retry on one channel
  kept the next notice from reaching ntfy for up to three hours. Now it steps aside and tries again later.
- The automatic pause and cancel act on the local model's verdict alone only when the online AI is switched off or no
  service can answer (no key, limits used up). In every other case they need a verdict from the online AI, and a local
  one does not count as a confirmation next to it. The notice still goes out so you can decide.

## 1.140.0

A scheduled print that comes hours late is now missed, not started.

- If the Pi was off at the scheduled time and comes back hours later, the print used to start at once, with the printer
  heating and moving by itself when nobody expected it, maybe with the old print still on the bed. Now a print whose
  first look comes more than 10 minutes after its time is marked as missed, and the card says it was too late to start.
  The same happens when the Pi's clock jumps forward at the first network sync.
- A print that waits for Klipper to start still begins when Klipper is ready within those 10 minutes.

## 1.139.0

The camera calibration no longer moves the printer during a print, and a CoreXZ gets the right Z arrows.

- «Find the nozzle» checks that the printer is idle, homed and ready before it sends any move. Before, a second browser
  or a page left open could start it during a print, and eight moves reached Klipper while the part was printing.
- A CoreXZ printer moves the toolhead in Z, not the bed. KlippEye used to guess the bed, so the calibration fitted the
  wrong model and the Z «up» arrow lowered the nozzle. Both the calibration and the dashboard now guess the toolhead.
- The Z arrows stay off until the dashboard has read Klipper's configuration. Before, they assumed the bed moves and
  could be inverted for a moment on a printer where the toolhead moves.

## 1.138.0

Nothing in the dashboard moves, stops or restarts the printer without telling you how it went.

- The emergency stop checks that it arrived. If neither request is answered ok within four seconds, a message tells you
  to cut the power if the printer still moves. Before, a dead connection looked like a stop that worked.
- Start print, Pause, Resume, Cancel and Exclude an object show Klipper's own words when Klipper refuses them. Before, a
  refused cancel still said «CANCEL_PRINT sent» and a refused start just closed the dialog.
- Quick taps on a jog button are all sent. Five taps on Z -1 used to send two moves. When Klipper refuses a jog, the
  dashboard sets absolute mode again, so the next move from a macro or the console does not go to the wrong place.
- «Save and restart» asks first when it cannot read whether a print is running, as it already did during a print. When
  Klipper refuses SAVE_CONFIG, the editor no longer says that Klipper restarts.
- Renaming a bed mesh profile that is not in use no longer changes the mesh in use: the one you had loaded is loaded again.
- A dialog opened while the printer was idle (measure the input shaper, calibrate the mesh, rename a profile) checks the
  print again when you confirm. If a print started in the meantime, nothing is sent.
- On the Macros card, a tap during a print or a pause asks first. Groups you set up for a print state still run at once.

## 1.137.0

- When the Raspberry runs nginx, the installer asks one question: should KlippEye be the Raspberry's main page
  (`http://IP`, port 80) or a second page at port 8085? On a first install Enter means the main page. When you run
  the installer again Enter keeps what you chose last time, and with no terminal (from a script) it keeps that choice. Before, every run put KlippEye back on port 80,
  even after `klippeye web restore`.
- New option `--web` for the main page without the question. `--no-web` now makes KlippEye a second page: if KlippEye
  had port 80, the page that was there gets it back.
- `klippeye uninstall` takes KlippEye off the Raspberry: services, commands, the update manager entry, port 80, the
  printer functions' `klippeye_macros.cfg` and its include in `printer.cfg`, and then, after you type `yes`, the
  program folder and the data folder. The copies of the files it changed move to `printer_data/klippeye-backup-<date>`.
  `--keep-data` keeps your settings and recordings. Klipper is not restarted: restart it when you can.
- During a print it restarts neither Moonraker nor Klipper and leaves the macros, and says what to do afterwards. A
  data folder that is a link is kept, and so is the program folder when the data is inside it and you keep the data.
  If port 80 cannot be given back, both folders stay so you can try again.
- `klippeye undo-install` still works as before (folders kept), but the help and the guide now show `uninstall`.

## 1.136.0

- The camera calibration no longer has the «detail of the toolhead» way, the one that printed nothing. It was not
  reliable: a screw head or a reflection could look like the tip from another place, and the result depended on
  which detail you picked. When Z moves the bed there is now one way: six markers on the bed, as six drops of
  filament («Make the 6 blobs») or the printed pyramids. The page no longer asks how to calibrate.
- A calibration made with a detail of the toolhead is no longer used, and a calibration started that way is dropped.
  If you made one, calibrate again with the markers: the camera is then treated as not calibrated until you do.
- The guide describes only the markers.
- On the calibration page you can drag the corners of the bed area (the dashed outline) on the live picture, so the
  outline can match the plate without counting millimetres. The − and + buttons are still there.
- After a new calibration the false alarms the monitor learned are refreshed, because they depend on how the camera sees the bed.

## 1.135.1

- The settings and the guide no longer say «the usual values». They say «recommended» or «default», which is what they
  mean, in all nine languages.
- The guide now says when the monitor starts to check: the nozzle at its temperature, 2% of the print done and 90
  seconds since it began. The heating, the mesh and a purge line in your start G-code come before, so they are not judged.
  If your start G-code is long, the guide says which two numbers to raise.
- The picture of an alarm in the guide showed an Italian sentence under English buttons. The sentence now follows the
  language of the picture. The real monitor already answered in the dashboard's language.
- The guide no longer has the section on building your own Android app: the published app is already built. The steps
  for those who fork the project are in `android/README.md`. The questions section is now called FAQ.
- `klippeye benchmark --models download` is gone: KlippEye uses one model, so there is nothing to compare it with.
  `klippeye benchmark` still times the model in use and says whether the Raspberry has room to spare.

## 1.135.0

- A new local model. It was trained on the same public pictures as before, plus the last picture of 43 failed public
  timelapses and 10 judged prints of the author's printer. On 9 prints of that printer it had never seen, it asked the
  online AI about fine prints 0 times in 2.5 hours, against about 10 times an hour for the previous model. It also
  catches fewer failures by itself (1 of 4 instead of 3 of 4); with motion detection it caught 2 of 4, like before.
  This is measured on one printer only, so treat it as a trial. If your monitor gets worse, say so: the previous model
  can come back in the next release.
- `ml/evaluate.py` adds a «+ motion» row: the questions the monitor would ask with the motion triggers recorded live,
  not only the local model's own. A print judged twice (a recording and a review) now counts once.
- `ml/train.py --checkpoint FILE` saves after every epoch and picks up from there after an interruption.
- `ml/datasets.py`: a timelapse listed in `failed.txt` now gives its last picture as a failed example.

## 1.134.3

- When the online AI says a print looks fine, the monitor now trusts that answer for 10 minutes instead of 6 hours.
  Before, a failure that the local model saw as "the same scene" could go unasked about for the rest of the print.
- «Learn from this printer's prints» now always weighs 25% in the local model's score. Before, its weight grew up to
  60% as you judged more failed prints, and in tests on real recordings the monitor then stopped asking about real
  failures. At 25% it still cuts most needless questions to the online AI.

## 1.134.2

- The full-screen camera, the full-screen console and a photo opened full screen now grow out of the button you tapped
  and shrink back into it when they close, like the dialogs. Before, they appeared and vanished at once.
- The guide (the «?» buttons) and the AI monitoring panel now pop in like the other dialogs and fade out when they
  close. The guided set-up rises in and slides away when you leave it.
- The invitation to turn on notifications and the strip that says the printer cannot be reached now slide in instead
  of appearing at once.
- The computer's console drawer arrives with the same spring as the rest.

## 1.134.1

- A card folded with the arrow at its top right now closes and opens with a motion, and the cards below slide up or
  down with it. Before, its content vanished at once and the page jumped.
- The side menu, its pages and their rows, and the sections that open inside a card now arrive with the same spring as
  the dialogs. Closing stays quick, as before.
- A WebRTC camera now shows a clean picture: no play button, no time and no progress bar over it. It plays by itself,
  without sound. This works when the camera's address starts with /webcam (the usual one); a camera with an address of
  its own still shows its own player.
- On a phone, full screen and the small window are in a menu with three dots next to the light button.

## 1.134.0

- On a phone, Home now changes with the print. While the printer heats for a print, the movement and spool cards step
  aside; while it prints, the spool steps aside. When the AI monitor suggests a pause or a cancel, the camera moves to
  the top and the other cards dim, except the print card with Pause and Cancel. The cards you hid in Settings →
  Appearance → Cards stay hidden, and the order stays yours. The computer's layout is unchanged.
- The cards slide to their new places when Home changes, instead of jumping.
- Dialogs grow out of the button you tapped and shrink back into it when they close.
- Dialogs, menus, cards and the tab marker now arrive with a spring that settles with a very small bounce. With
  *reduce motion* on in the device, nothing moves, as before.
- Changing page with the tab bar, the new page comes in from the side of the tab you tapped.
- The camera card has a small window button: the picture moves into a small window above the tab bar and stays there
  on every page. A tap on it brings it back to Home.
- When the AI monitor raises an alarm, its badge at the top hops three times.

## 1.133.1

- With KlippEye on port 80 (`klippeye web main`), the password and the guest limits now cover Moonraker's live
  connection and the file uploads too. Before, those two went past KlippEye: a guest, or anyone without the password,
  could send G-code through them. nginx now asks KlippEye first. With a password on, a slicer that uploads to port 80
  must use KlippEye's address from a device that is logged in, or upload to Moonraker directly, as on port 8085.
- A large G-code uploaded through port 8085 (by a slicer, for example) no longer passes through the Raspberry's memory
  whole: it goes on to Moonraker as it arrives, and the upload may take up to ten minutes instead of ten seconds.
- Settings, calibrations, the labels of the kept examples, the alarm history and the print reviews are written so that a
  power cut leaves the old file or the new one, never half of one. Before, several files skipped the step that forces the
  data to the card, and removing a print's label rewrote the kept examples' labels in place: a power cut at that moment
  could lose the labels of every kept example.
- While the local model has a doubt and the toolhead hides the part, a change outside the part now counts against the
  lowered threshold, as everywhere else. Before, it counted against the normal one and the alarm could come one check
  later.
- KlippEye starts a little faster: the check of the program files after a power cut runs one git command instead of one
  per file (about 0.7 s to 0.1 s here, more on a slow Raspberry).
- Code that nothing used is gone: a second copy of the empty-bed rule, an unused list of notifications the notifier kept
  for ever, an old confidence filter in the notifier that was always zero, and a few names in the dashboard and the tools.

## 1.133.0

- No text in the dashboard is smaller than 12 px any more. The labels of the tab bar were 11 px (10 px on the narrowest
  phones), and so were the axes of the temperature and input shaper charts, the bed mesh values, the step numbers on the
  movement pad and a few captions. The pad's numbers are still about 11 px on a 320 px phone, where the pad is smaller.
  The other text sizes now follow one scale of ten sizes instead of 23; most moved by 1 px.
- The heater tiles say «Nozzle» and «Bed» in the dashboard's language. They said HOTEND and BED, in English and in
  capitals, in every language.
- Corners follow fewer radii (19 before, 7 now). Small boxes such as the print's figures on a computer use 12 px.
- In the print card, «See the layers» and «More details» are light text buttons. On the phone they sit under Pause and
  Cancel print, so Pause and Cancel are the only full buttons in the card. On a computer they sit next to Pause.
  «More details» opens the same list as before, on the phone too.

## 1.132.5

- The text sent to the online AI no longer says the camera is above the bed in a corner (true for one printer only). It
  now says only that the camera is fixed and that the print head, its cables and the gantry may be in the picture.
- When the camera changes its exposure, black parts of the picture (black filament, shadows) no longer count as changed
  for the motion detection.

## 1.132.4

- A stop the online AI proposed and its second look did not confirm is no longer learned as «fine» for the next hours:
  the first look saw a problem there. Before, that scene was then ignored by the local model (and an alarm of the
  motion detection on it filtered) for up to 6 hours, even when a failure was growing in it.
- A question the local model wanted to ask while the toolhead hid the part is no longer lost: the monitor's rest now
  starts when the question goes, not when it is put off (during the rest nobody looked whether the part showed again, so
  the question expired and the failure was reported a few minutes later).
- The camera calibration: three lines that did nothing are gone.

## 1.132.3

- The camera calibration refuses a printer whose bed moves forward and back (a bed slinger) with the camera on the frame,
  instead of saving a calibration that is wrong whatever its rating (the nozzle tip stays in one place of the picture when
  Y moves: it is the bed that moves). Simulated: 3 such cameras out of 8 got a «good» calibration before. These printers
  are not supported yet; a camera on the bed (it moves with it) works as before.

## 1.132.2

- After the camera is calibrated (or calibrated again, or its calibration deleted), the local model looks at another
  part of the picture: the false alarms marked by the person are now described again on that view at once, and the
  personal layer taught again. Before, the false alarms marked earlier stopped being recognised until the next base
  model, and the personal layer kept the old view until a restart.
- The personal layer's cache of picture descriptions keeps only the examples there are: the ones that are gone no
  longer stay in it for ever.

## 1.132.1

- The personal layer is no longer taught again, all of its examples looked at anew, after every restart and every
  answer to «How did the print go?»: the part of the picture it learns on (the bed) was taken up to the height the last
  print ended at, so it changed from one time to the next. It is now the bed alone, always the same.

## 1.132.0

**A calmer start of the print for the local model.** In the first five minutes after the monitor starts checking a
print, the local model asks the online AI by itself only after three «sure» looks in a row (two later on), and doubtful
looks alone do not ask at all. In those minutes the bed is still almost empty, with a first small layer under the
toolhead, and the model took that for a failure: on 14 judged recordings it asked by itself 3 times when the print was
fine, at one look every 15 s, and these rules leave 1, catching the same failures as quickly. An alarm of the motion
detection with a doubt still goes to the online AI from the first minute.

- `ml/evaluate.py` adds a «monitor» row: it counts the times the local model would ask by itself with the monitor's own
  rule (one look every `--every-s` seconds, two «sure» or three «in doubt» in a row with the model's levels, the first
  `--warmup` seconds stricter), next to the table of single thresholds.
- A smoothed score (an average over time) and a level raised by each print's normal score were measured too, and left
  out: on the same recordings they caught fewer failures, later, without fewer false alarms.

## 1.131.0

**The local model looks at the bed, not at the whole picture.** With a calibrated camera it now judges the bed and the
space above it, instead of the whole picture: around the bed, the frame, the cables and the toolhead look like tangles
to it, and the highest of its views is its score. On 14 judged prints of a close fisheye camera this is the difference
between 1.5 false alarms an hour and a rating that is high all the time. Without a calibration it looks at the whole
picture as before; the closer looks at the part and at what changed stay.

- What each printer learns (the personal layer) is taught on the same view of its examples, again by itself when the
  view changes.
- `/api/local_model` says which part of the picture is the bed (`bed_view`), and `ml/evaluate.py --box` measures a model
  on that part only, as the monitor judges it.

## 1.130.0

**A new local model, for every printer, with far fewer false alarms on prints going well.** It was trained only on
public pictures: 20 collections, 344 real timelapses of prints going well (the failed ones looked at and left out) and
4,403 look-alikes of a failure drawn on fine pictures. On 14 judged prints it never saw, the bed area of a close fisheye
camera: 1.5 false alarms an hour on the prints that went well, against 38 with the previous model, and 3 of the 4 failed
prints caught. Its scores are calibrated, and it brings its own levels: in doubt from 75%, sure from 86%. They are used
while «In doubt from» and «Sure from» are left at 35% and 80%; the settings page says so, and «Few false alarms» and
«Notices more» move from them. The layer each printer learns is taught again by itself to the new model, from the examples kept on the Raspberry, at
the first start after the update (before, it waited for the next answer); the false alarms marked by hand are kept too.

**The tools that train it** (the Colab notebook does all of it):

- **Pictures of prints going well, from many printers.** The public collections are almost all failures. Now
  `ml/download.py --bambu` also takes pictures from the Bambu Timelapse Dataset (real prints, CC BY 4.0), leaving out
  the timelapses whose end looks like a failure. Another collection with a «Successful Print» class is added.
- **Look-alikes of a failure that are not failures.** A purge line, a purge blob, a single loose strand and a brim
  outline are drawn on part of the fine pictures, labelled fine (`--hard-cases`), so that a line of filament on the bed
  stops meaning «spaghetti».
- **The current model's mistakes count more.** The fine pictures it takes for failures weigh more in training
  (`--mine`).
- **Honest scores.** After training the scores are calibrated (temperature scaling, inside the model: nothing changes on
  the Raspberry): a 70% is right about 7 times in 10. The threshold now also keeps the false alarms on fine pictures at
  3 in 100 at most.
- **Only shareable licences.** Collections whose licence does not let the model be shared with everyone (ShareAlike,
  NonCommercial, private) are left out by themselves.
- **The base model learns only from public pictures.** The guides and the notebook now say so: each printer's own prints
  stay in its personal layer.

## 1.129.1

**`klippeye benchmark --models download` works on Debian Bookworm.** The networks it downloads were refused by OpenCV
4.6, the version on Raspberry Pi OS Bookworm ("ERROR during processing node ... Identity"). They are now exported
without the nodes that version cannot read, and they are checked with OpenCV 4.6 before being published. Future local
models get the same treatment. EfficientNet-Lite0 is no longer among them: OpenCV 4.6 cannot run it.

## 1.129.0

**More room for Klipper on the Raspberry.** The KlippEye service now runs at a lower priority than Klipper and
Moonraker, so a picture being judged never keeps the printer waiting. Services installed before change by themselves at
the next start. OpenCV (the camera checks and the local model) uses at most 2 cores at once and always leaves one free;
`KLIPPEYE_CV_THREADS` chooses another number.

**`klippeye benchmark` times the local model.** It shows how long the local model takes per picture on this Raspberry,
with 1 core, with the cores KlippEye lets it use, and with all of them, and what that costs at the monitor's pace.
`klippeye benchmark --models download` also times the networks that could replace it (MobileNetV4-Small,
EfficientNet-Lite0), published with KlippEye's releases only for timing. Best run during a print.

## 1.128.0

**Calibrating the camera without printing anything.** When Z moves the bed, the calibration needed six markers printed
on the bed (or six blobs), because the nozzle tip is always at the same height and a second height was missing. Now the
recommended way gives that height with **a detail of the toolhead**: a screw head, a corner of the cover, anything small
and sharp higher than the nozzle. At each of six places you tap the nozzle tip and that detail, and KlippEye works out
by itself how much higher the detail is. The page explains how to choose it. The markers and the blobs stay as the
other way.

**Finding the points by itself no longer takes reflections.** It searched the whole moving toolhead for something that
looked like the nozzle, and often chose a reflection or a piece of the background. Now it starts from a place already
tapped and moves a few mm at a time, following the tip (and the detail) in the picture and looking only next to where
they should be. The picture it looks for is updated on the way, as what is behind the nozzle changes. A point lost on
the way is left to tap by hand instead of being guessed. With a detail of the toolhead, tap the tip and the detail at
the first place, then **Find the other 10 points by themselves**.

**Monitor thresholds:** the two cards of the watched rectangle (used without a camera calibration) touched each
other with no space between them. They are now spaced like the others.

## 1.127.0

**The AI monitor watches the bed, not the whole travel.** Until now the watched area went from the toolhead's minimum
to its maximum travel, which on many printers goes beyond the plate: a purge bucket, a brush, the frame. Changes there
counted as possible failures. The bed is now worked out from Klipper's bed mesh (its area, a little wider), and the
calibration page has a **Bed area** with its four edges to adjust with − and +; the dashed outline on the live picture
follows. Without a mesh the travel is used as before.

**A camera that moved a little is corrected by itself.** Before, any move of more than a few pixels switched the
calibration off until it was done again. A small move (up to about 5% of the picture) is now checked again a minute
later and, when three looks in a row agree, corrected from what stays still in the picture: the frame and the bed's
edges, never the nozzle. The calibration itself is not changed; the page says by how much it was corrected, and **Do not
trust it** undoes it. A bigger move asks to calibrate again, as before.

**The same margin on every side of the parts.** The 6 mm around each part was made by pushing its corners away from
the centre: a long thin part got almost no margin along its long sides, and its edge (elephant foot, brim) could count
as a change. The margin is now the same all around.

## 1.126.0

**The dashboard no longer gets stuck after a while.** On a page left open, or coming back to it, it could stop
updating until the page was reloaded by hand, on every device.

* An answer whose connection fell asleep halfway (the start arrived, the rest never did) kept its read waiting for
  ever. The status, temperatures and the rest then stopped updating, also with the page in front of you. Reads now give
  up when nothing more arrives for a few seconds. A long download that keeps arriving, such as a G-code in the viewer,
  is never cut.
* A refresh that takes far too long is dropped, and the next one starts.
* A watchdog notices when no answer at all has arrived for 15 seconds. It shows «Reconnecting…» at the top and gets the
  connection back by itself. If nothing comes within a minute and the printer answers again, it reloads the page on the
  same tab.
* Away for more than 10 minutes, the page is reloaded as soon as you come back: quicker than bringing old data back to
  life.
* Never with unsaved changes in the configuration editor, never twice in a row, and never while the printer does not
  answer: then it says «The printer does not answer: trying again…» and tries again, further and further apart.

## 1.125.0

**The local model learns from its false alarms, live.**

* Mark an alarm as *False alarm* and the local model remembers that scene: a picture like it, rated not much higher, no
  longer counts as a doubt or as sure. No alarm, no pause, no online question for it. A worse picture of the same scene,
  or another scene, still counts.
* When the online AI finds nothing where the local model had a doubt, the scene is remembered for a few hours: no more
  questions every minute for the same thing, and no more spent credits.
* What it learned is kept apart from the recordings and the alarm list (deleting them forgets nothing), with a small copy
  of each picture you marked, so it is described again when a new local model arrives. *Real problem* on the same alarm
  forgets the scene; **Local model → Forget the false alarms it learned** forgets them all.
* The AI monitoring panel says when the local model recognises a scene it learned, and so does *Try the local model now*.

**The purge is hidden.** With a calibrated camera, KlippEye compares the bed when the print starts with the bed when the
real print starts. What appeared outside the parts (a purge line, also an adaptive one next to the print area, a blob) is
covered with the empty bed before the local model looks, and OpenCV ignores it, also if it is pulled off by hand. A change
of the light is not taken for a purge.

**What the personal layer learns from is kept apart.** A small copy of every picture that becomes an example (an answer
to «How did the print go?», a labelled recording) is kept with its label, also while learning is off: deleting
recordings, or the oldest answers going, no longer takes examples away. At most 4000 copies: every failed one, the oldest
fine ones go first.

**Several recordings deleted at once.** *Choose several to delete* under *Recorded prints* puts a tick on each print
(*Tick all*, *Untick all*), then *Delete (n)* asks once. The print being recorded cannot be chosen.

## 1.124.0

**OpenCV and the local model now help each other.**

* When OpenCV sees a change, the local model looks at once, closer at that spot, and keeps looking there for five
  minutes: a part that came off and lies still is no longer forgotten once it stops moving.
* With a calibrated camera the local model also looks closer at the printed part, not only at the whole picture, where
  a small defect was too small for it to see.
* When the local model has a doubt, OpenCV raises an alarm sooner for a minute: 60% of the usual change is enough, and
  one suspicious check fewer.

**The AI monitoring panel shows both scores.** The local model's tile was missing, and OpenCV's score alone looked broken:
it goes back to 0% once a change stops changing. Now each tile has the last score and the highest of the print, and
**Try the local model now** rates the camera's picture there and then, to see whether it recognises a defect.

**Monitor thresholds, simpler.** The page starts with *How watchful it is*: Few false alarms, Balanced or Notices more,
which moves OpenCV and the local model together. The single numbers are under *Fine adjustments*, grouped by what they
do; a number that does nothing with your setup is hidden (the local model's without a local model, the pause between AI
analyses without the online AI). *In doubt from* can no longer be set above *Sure from*. Some names and explanations were
corrected: *Changed area for a suspicious check* replaces *Movement at the edges*, which was wrong with a calibrated
camera.

**Backup services and second opinion, checked.**

* When the second opinion's answer cannot be read, the next service is asked, instead of letting the first verdict
  stand unconfirmed.
* A second opinion that sees nothing no longer lets a failure go when the local model is sure of it on the same new
  picture.
* The second look tells the AI the local model's opinion of the new picture, not of the first one.
* A print that ends during the 40 seconds of the second look is not «stopped»: the alarm says it ended first.

## 1.123.0

**The configuration editor keeps its height when Klipper is in error or starting.** On a computer, the Klipper panel
used to take a large part of the Config page and left the editor only a few lines. With a file open it is now a single
line with the state, the first line of Klipper's message and the restart and log buttons; «Whole message» shows the
rest. Close the file and the full panel comes back.

## 1.122.0

**«How did the print go?»: a big picture to choose from.** When you tell from when a problem can be seen, the picture is
now as wide as the card, with the slider and the ‹ › buttons right under it, and a label on the picture with its number,
time, progress and layer. A tap opens it over the whole screen, to zoom on a small defect.

The pictures of a print are kept three times as wide (960 pixels) until you answer; once answered, or when the next print
starts, they are made small again, so the space they take on the Raspberry does not grow.

**Fewer calls to the online AI.** With a calibrated camera KlippEye now knows when the print head is in front of the part.
A question is then put off until the head moves away (within 90 seconds), the second look of a stop waits for it too, and
an «empty bed» seen through the head never counts.

## 1.121.0

**Far fewer false «empty bed» alarms.** The AI used to judge «empty bed» without knowing what to look for, and from a
single picture a part that came off and a part the camera cannot see look the same. Now:

* the AI is told how many objects are printed, how big the biggest one is, how high the print is and, with a calibrated
  camera, where the part should be in the picture;
* «empty bed» counts only when the part is clearly visible in the earlier picture and gone in the new one: with a single
  picture it is never trusted;
* it needs the AI to be at least 85% sure (the other defects keep your threshold), the print to be at least 2 mm high and
  the part at least 2 cm across;
* when one of these is missing, «empty bed» does not count; if a pause or a cancel rested on it alone, the print goes on
  and the AI's panel says why. Spaghetti, layer shifts and warping are judged as before.

## 1.120.0

**New guides, written from scratch for whoever uses the printer.** The [user guide](https://github.com/BotuPotto/KlippEye/blob/main/docs/GUIDE.md) goes from installing to
everyday use, with what to do when something goes wrong and the questions people ask; the dashboard has its own reference,
[page by page](https://github.com/BotuPotto/KlippEye/blob/main/docs/FEATURES.md). Both are in Italian too ([GUIDA](https://github.com/BotuPotto/KlippEye/blob/main/docs/GUIDA.md), [FUNZIONI](https://github.com/BotuPotto/KlippEye/blob/main/docs/FUNZIONI.md)), with
pictures of the dashboard. The README, the contributing and security pages and the other READMEs were rewritten as well.

**GitHub releases again.** The releases stopped at 1.94.0 because a release number with three digits in the middle
(1.100.0 and later) was not recognised. They are tagged again, and this one gets its own release page.

* Numbers in English (and the other languages that use a point) are written with a point: «6.3 mm³/s», not «6,3».
* «KlippEye found 1 lights» is now «KlippEye found one light».
* The guided set-up says that the online AI is optional: without a key the local model judges alone.

## 1.119.0

**The AI monitor can do without the online AI.** Settings → AI monitor → The AI service → «Who judges the pictures»:
«Local model only» sends no picture to the internet. The local model judges alone: when it is sure for three looks in a
row it proposes a pause, and «Pause by itself» does it. Without a local model the page says that nothing can judge. The
keys of the online services stay saved for when you switch back; the analysis of the logs is not affected.

**The settings, page by page, in every language and look.** A new check (tests/ui/settings_audit.py) opens every page
of the settings in the ten languages, the eight looks, dark and light, and looks for what reads badly. What it found:

* the grey of the small texts was too pale in dark mode (and more in Liquid Glass): now readable on every box;
* the green of the badges in light mode was too pale on its own background;
* in light mode (Soft, HyperOS, Studio, Liquid Glass) the boxes were almost the colour of the panel: a thin edge now;
* «All right» on Printer functions sat inside the last line of the text: now under it;
* the «add» buttons (a light, a material, a backup service) all look the same, as on Camera;
* the six values of «Minimum AI confidence» stay on one row on a phone;
* the names of the cards on Appearance go on two lines before being cut (German, Polish...);
* the logos on Appearance: their names start at the same place;
* Appearance, Your printers and Materials have their «?» guide, as every other page.

## 1.118.0

**A full review of the code, part 4: every module read line by line.** Nothing new to learn; a few fixes and a lot of
tidying.

* **Notifications**: the error of Firebase and one line of the service's log were still in Italian; the code that reads
  the AI's verdict from its text is written once.
* **Self-repair** (after a power cut) now also checks the files of the local AI model, and no longer a folder that has not
  existed for a long time.
* **Diagnostic report**: the hiding of keys and passwords is simpler and also hides the keys of one more AI service.
* The old internal name of the KlippEye service ("brain") is gone from the code: it is called the backend everywhere. The
  command `klippeye` also reads `KLIPPEYE_BACKEND_URL` (the old `KLIPPEYE_BRAIN_URL` still works).
* `klippeye update` says what it really does: it installs the newest version of the branch, while the dashboard follows
  the update channel.
* Comments and documentation no longer name other printer interfaces.

## 1.117.0

**Android app 1.8.0: in your language.** Update it from Settings → Updates → Android app once KlippEye is updated.

* The app's own screens (the splash, the «Addresses» window, its messages, the names of the notification channels) follow
  the phone's language, in the same ten languages as the dashboard; they were in Italian only. The errors of the app's own
  update shown in the dashboard follow it too.
* Safer: the app's window no longer opens the phone's own files as pages, and it no longer carries two fixed home
  addresses that were left in its network settings.
* The back key uses Android's current method (ready for the «predictive back» gesture of the newest phones).
* Under the hood: the app's code is in English like the rest of the project, and its tests run on GitHub with every pull
  request. The addresses, the printers and the notification choices stored on the phone are kept.

## 1.116.0

**A full review of the code, part 1: the backend.** Nothing new to learn: the oldest parts of the backend were rewritten
in the style of the rest, with a few real fixes found on the way.

* **AI monitor**: an answer of the online AI that cannot be read (cut off, not in the expected shape) no longer counts
  as «pause the print»: it is written in the history and the print goes on. The picture sent to the AI is the very one
  the alarm was raised on (it was taken again a moment later), and the pictures waiting for the AI are kept in KlippEye's
  own data folder instead of the shared temporary folder.
* **Macros**: one list, made by the backend (new module `macro_catalog.py`): Klipper's configuration first, then the
  files of the configuration folder. A parameter's default is no longer given to another parameter of the same line;
  dated copies of the configuration and the `.git` folder are not read.
* **Printer and camera addresses passed on by the backend**: the connection to the printer is always closed when the
  page goes away, and the cookie and the internal key of KlippEye are not passed on.
* **Logs**: the routes share one check of the file name; the text given to the AI is built in one place.
* Tidier code: imports at the top, old section names and unused code removed, one module (`labelled_prints.py`) for
  reading the labelled prints (it was written three times), a tool that only gave false alarms deleted, an old copy of
  the app (6 MB) that nothing used removed from the repository.
* The Python code is now checked by a linter (`ruff`, settings in `pyproject.toml`) on every pull request.

## 1.115.0

**Clearer on the light page, and the movement wheel redrawn.**

* The **movement wheel** (Home → Movement) has real gaps between its four parts instead of black lines: the page shows
  through them, light or dark, in every look. The steps (+1, −10…) are written in those gaps, a little bigger, in the
  page's own text colour.
* Light page: the green, orange and red of the badges («Connected», «Up to date», the AI button of the logs…) are deeper,
  and the small grey notes darker, so they read on the white cards; the «Copy» buttons of the commands stay readable on
  their dark box; the options that cannot be changed («always there») are less faded.

## 1.114.0

**KlippEye's own local model is here.** The AI monitor now comes with a small model (`models/base/`, about 6 MB) that
runs on the Raspberry, without internet, and looks for a failing print: it judges the alarms of the motion detection,
so the online AI is asked only when a picture looks doubtful, and every 15 seconds it also looks by itself, so a failure
the motion detection misses is still caught.

* Trained on 38,247 photos from 19 public collections of 3D print failures (spaghetti, detachment, layer shifts, blobs…),
  each credited with its licence in `models/base/CREDITS.md`. On photos it never saw: about 95 failures out of 100
  caught, and 95 alarms out of 100 right.
* Public photos are not your camera and your light: «Learn from this printer's prints» (Settings → AI monitor) adapts
  it to your printer, from the prints you judge.
* A model you trained yourself (data folder → `model/`) is still used instead of this one.

## 1.113.0

**Tidier pages, your own materials, and the ZeroTier guide.**

* The **system logs** moved from Config to the **System** page (as on a computer): Config keeps only the configuration files.
* Control → Tune: **Machine limits** and **Firmware retraction** start folded, one tap opens them (the device remembers);
  folded, a dot says when one of their values differs from printer.cfg.
* **Settings → Materials**: the materials of the temperature window are the printer's own, to change, add or remove
  (and back to the usual ones); **Edit** in the window opens the page. With **Spoolman**, the spool in use comes first,
  with its filament's temperatures.
* **Settings → Addresses → From outside home with ZeroTier: the guide**: six steps with the commands to copy, from the
  free account to the address to write in KlippEye; they follow the guide of Pi My Life Up, credited with its link.

## 1.112.0

**Materials in the temperature window.** Tap the nozzle or the bed: the usual **materials**, PLA, PETG, ABS, ASA and
TPU, set the nozzle and the bed together with one tap; **Off** switches off the heater the window was opened for.

## 1.111.0

**The guided set-up, brought up to date** with what KlippEye learned since it was made.

* Welcome: besides the language, the **theme** (dark, light, as the device).
* AI monitor: **Google Gemini** suggested for the free key (its free plan allows many more checks a day), the **backup
  services** mentioned, and a new group **Learning from your prints**: «Ask how each print went» and «Learn from this
  printer's prints».
* A new optional step, **Home Assistant**, only for who uses it; the optional steps (addresses, Home Assistant, password)
  now come last. The summary at the end shows Home Assistant as done when it is connected.
* Translations: the new texts of the last releases in Portuguese (Brazil), like the rest; «Look» was translated as the verb in
  five languages.
* GUIDE / GUIDA: the new groups of the menu and its search, the theme, the new looks, the guided set-up.

## 1.110.0

**The settings menu, easier to find your way in.**

* Clearer groups: *The printer*; *Camera, monitor and notifications* (the notifications now sit with what watches the
  print); *Appearance and language*; *Network and system*.
* A **search** at the top of the menu: it finds any page, also the ones inside another (Monitor thresholds,
  Recordings, Camera calibration, Timelapse), by its name, by what it is set to, or by words a person would use
  («dark», «password», «spaghetti»…), with or without accents.
* The menu's help («What is where») describes the new groups.

## 1.109.0

**Four more looks and a few small animations.**

* Settings → Appearance → Look, after popular apps and sites (not only phones), each dark and light:
  * **Studio**: flat and sharp, thin lines, small corners (the tools of software teams);
  * **Soft**: big soft cards with shadows, gradient buttons (the dashboards of web services);
  * **Fluent**: smoky glass and square corners (Windows 11);
  * **Aurora**: a slowly moving glow of your colour behind glass cards.
* Animations, light on the phone (transform and opacity only; off with the system's «reduce motion»):
  * a soft light runs along the bar of a print going on;
  * the AI badge's dot breathes while the monitor watches;
  * the menu's lines come in one after the other;
  * a switch's knob lands with a small bounce.

## 1.108.0

**Dark, light or as the device.** Settings → Appearance → **Theme**: *Dark* (the usual), *Light*, or *As the device*,
which follows the phone's or computer's dark mode, also when it changes by itself in the evening. Kept on this device.

* The light page: white cards over a pale grey, dark text, deeper status colours and a deeper accent (white text on it);
  the top bar, the side menu, the windows and the browser's bar follow.
* Every look (One UI, Liquid Glass, Material 3 Expressive, HyperOS 4) has its light version.
* The code editor, the G-code viewer, the AI's code blocks and the camera stay dark.
* The bed mesh's lines and figures take the page's colour.

## 1.107.1

**Visual fixes.**

* Control → Console: the list of matching commands (Tab) no longer squeezes its lines into each other when a command's
  help takes two lines; the same rule now holds for every list that scrolls inside a window.
* Files: on a phone the names of the files wrap after `_`, `.` and `-` instead of in the middle of a word.

## 1.107.0

**The local model learns from each printer** (the fifth step of the new AI monitor), optional and off at first.

* Settings → AI monitor → Local model → **Learn from this printer's prints**: the answers to «How did the print go?»
  (the pictures before the moment of the failure as fine, those from a minute after it as failed) and the labelled
  recordings train a small personal layer on the base model's description of each picture — on the Raspberry, a few
  seconds after each answer (the first time, with many recordings, a minute or two). Its rating is blended with the base model's, more as the examples grow (from 5 failed and
  20 fine pictures).
* What it learned is shown (how many examples, how often it was right on those kept aside); **Learn now** trains it at once.
* **Export the examples** / **Import examples**: the small pictures and their labels in one zip, to carry what one printer
  learned to another; the imported ones can be removed. Nothing is ever sent elsewhere.
* A new base model: the descriptions are computed again from the pictures kept, by themselves.
* `POST /api/local_model/personal`, `GET /api/local_model/personal/export`, `POST /api/local_model/personal/import`;
  `GET /api/local_model` has `personal`.

## 1.106.0

**The local model in the monitor** (the fourth step of the new AI monitor): the motion detection, the local model and the
online AI work together.

* When a local model is installed (KlippEye's own in `models/base/`, or yours in the data folder's `model/`), it rates
  every alarm of the motion detection and also looks by itself every 15 seconds:
  * an alarm of the motion detection goes to the online AI only if the local model has at least a doubt (35%), with its
    rating in the AI's question; the others are kept from it (fewer calls, fewer false alarms);
  * two «sure» looks in a row (80%) ask the online AI even without any alarm of the motion detection — the failures the
    motion detection misses; three «in doubt» in a row ask it too;
  * optional: when no online AI can answer (no key, the limits used up), three sure looks propose a pause by the local
    model alone.
* Settings → AI monitor → **Local model**: which model is in use, its last look and what it did, its switches;
  its thresholds in Monitor thresholds → Local model. Without a model nothing changes.
* The recordings keep the local model's rating of each picture, to measure it afterwards.
* `GET /api/local_model` (and `POST {"reload": true}` after copying a model).

## 1.105.0

**The local model's tools** (the third step of the new AI monitor): what is needed to make, on a computer or on Google
Colab, the small model that will judge the pictures on the Raspberry itself, and to measure it on your own prints first.

* `ml/download.py` + `ml/sources.json`: downloads every listed public dataset of Roboflow Universe (about twenty) with
  a free key, and writes their licences in `ml/data/CREDITS.md`. `ml/KlippEye_local_model.ipynb`: the whole chain on
  Google Colab, cell by cell.
* `ml/datasets.py`: lists the training pictures from public datasets in YOLO format or class folders (the classes read
  by their names: failures, normal prints, quality defects left out) (a failure's box is also cut out),
  folders sorted by hand, and KlippEye's own data (labelled recordings, answers to «How did the print go?»), keeping the
  pictures of one print together when some are set aside for measuring.
* `ml/train.py`: MobileNetV3-Small from its ImageNet weights, a score (failed / fine) and the embedding for each printer's
  personal layer; exported to ONNX, checked against OpenCV, with the threshold that keeps 9 alarms out of 10 right.
* `ml/evaluate.py`: on the labelled prints, false alarms per hour and failures caught (and how late) for several thresholds.
* `backend/local_model.py`: runs the model with OpenCV's DNN module (nothing new to install on the Raspberry).
* Guides: `ml/LEGGIMI.md`, `ml/README.md`. Tests: `ml/tests/test_tools.py` (in `tests/run_all.sh`) and a new CI job that
  runs the whole chain on synthetic pictures.

## 1.104.0

**Backup AI services for the monitor, a second opinion, and how to get a free key.**

* Settings → AI monitor → The AI service → **Backup services** (up to three): when the monitor's service cannot answer
  (its limit of the day used up, down, a key refused), the same alarm is asked of the next one, in order. A service whose
  limit is used up is left alone until the time it gave; the others go on answering.
* **Second opinion from another service** (on when there is a backup): before a pause or a cancel, the second look is
  asked of a different service, so two different AIs must agree to stop a print.
* The alarm says which service answered (and whether it was a backup); when none could, the alarm lists what each said.
* Under Groq, Google Gemini, OpenRouter and Mistral: **How to get a free key**, step by step, with what their free plan
  means (limits, what may be used to train their models).

## 1.103.0

**«How did the print go?»** (the first step of the new AI monitor: OpenCV, a local model and the online AI working
together).

* When a print ends (finished, cancelled or stopped by an error), a card at the top of the home page asks how it went:
  **Went fine**, or **There was a problem**: then a choice of problems, each a tile with a small drawing, in two groups,
  *the print failed* (spaghetti, part detached, layer shift, blob on the nozzle, clog, warping) and *defects of quality*
  (stringing, under- and over-extrusion, elephant foot, ringing, drooping overhangs, supports, rough surface, something
  else), and, with a slider over the print's pictures, from when it can be seen.
  **Skip** passes this print; **Don't ask again** switches the question off (Settings → Recordings → «Ask how each print
  went» switches it back on).
* The answer judges the print's alarms not judged yet: a print that went fine makes them false alarms; a failed one with
  its moment makes the alarms from then on real problems. The recording of the same print, if any, gets the same label.
* Every print keeps a few small pictures of its own (one a minute at most, 48 at most, in `klippeye/reviews/`), also with
  the recordings off: with the answers, they are the examples the local model will learn from. A print shorter than two
  minutes is not asked about, nor one ended more than two days ago.
* Backend: `backend/print_review.py`, `GET /api/print/review`, `GET /api/print/review/<id>/<n>.jpg`,
  `POST /api/print/review/<id>`; the setting `print_review`.

## 1.102.0

**The AI monitor stops less often by mistake** (from the alarms judged on a real printer: 5 wrong stops out of 6, all at
95% confidence, so no minimum confidence could tell them apart).

* **A second look before a stop**: when the AI proposes to pause or cancel, KlippEye takes a new picture 40 seconds later
  and asks again. The stop holds only if the AI sees a problem that time too: a real failure stays (spaghetti grows, a
  part stays off the bed), a reflection, a shadow or the head passing over do not. The notifications and the automatic
  pause wait for the second look; if the AI service cannot answer it, the first verdict stands, so a real failure is
  never let go for that. The alarm keeps both answers.
* **«Empty bed» on a flat print**: below 2 mm of height (a first layer, a calibration print, a flat part) the camera can
  hardly see the print, and the AI took it for an empty bed. Below that height «empty bed» alone no longer stops the
  print; the other defects still do.
* **The start of the print**: with the slicer's progress (M73) the monitor waits for its 2%, not for 1% of the file:
  on short prints the start G-code (heating, mesh, purge) is more than that, and the monitor used to start while the
  head was still moving over the empty bed.
* **The AI service's daily limit**: when the service says its limit is used up (Groq's free plan: about 40 analyses a
  day), KlippEye leaves it alone until the time it gives, instead of asking at every alarm: one print had filled the
  alarm list with 17 «AI error 429», pushing the judged alarms out of it.
## 1.101.1

**Finishing touches to the visual pass.**

* Editor's ⋯ menu: every row has its icon (fold, unfold, go to the section). Comment and Uncomment first give up
  their icons, then their words, always both the same way.
* Connected devices: rows with the same padding as the other lists, the address to copy in a box of its own.
* Input shaper: the «in use» tag stays a whole pill under the name.
* Uncomment no longer squeezes its icon to a dot.

## 1.101.0

**A visual pass over the whole dashboard, from 320 px phones to the computer.**

* Editor: Earlier versions, the configuration reference, folding and the list of sections are now together in one ⋯
  menu, so Comment and Uncomment keep their room; on the narrowest phones (or a long language) they become icons.
  The file name stands centred beside ✕.
* Phones of 320 px: the name in the top bar stays whole, the big temperatures, the fan readings, the temperature table
  (the power column steps aside), the movement pad, the print card's figures, the bed-mesh profiles, the input shaper
  (its table uses the card's whole width with every word whole; only on 320 px it may scroll sideways), the files in two columns, the config search on its own line,
  the MCU versions and the tab bar's names all stay inside the screen.
* Adjustments: on a narrow card a setting's name goes above its buttons; every row's buttons stand in the same column.
* Long languages: Motors off and Calibrate each take their own line when they do not fit side by side; a long word of a
  field name is split at a syllable; a long settings page name goes on two lines.
* Computer: a card that is not shown leaves no extra gap in the side column.
* Notifications: each placeholder stays whole on its line. Home Assistant / MQTT: the topics as a tidy list.
* Extruder: a single macro button takes the whole width.
* Home Assistant / MQTT: switching it off right after a reconnection could leave some entities in Home Assistant
  (the removal ran while the entities were being published again); now the removal waits for that round.

## 1.100.1

**Code review, first pass.**

* The logs (System logs, their AI analysis) are read from their end: a klippy.log of hundreds of MB, on a printer that
  runs for weeks, is no longer loaded whole into the Raspberry's memory to keep its last lines.
* `/api/gcode` reads the command in one clear order ({script}, {gcode}, plain text, ?script=) and refuses an empty one.

## 1.100.0

**Home Assistant and MQTT.**

* Settings › Home Assistant / MQTT: the KlippEye service publishes the printer on an MQTT broker (the Mosquitto add-on of
  Home Assistant, or any other), with nothing to install on the Raspberry. With Home Assistant's discovery the printer
  appears there by itself: state, progress, time left and end time, file, layer, temperatures, the AI monitor and its
  alarm, Pause and Resume buttons, and the lights of Printer functions (switched as the dashboard switches them).
  Cancel print only when allowed. The entities are named in the language of the notifications.
* Plain topics for Node-RED, openHAB, ioBroker and the others: everything in one JSON, each value on its own topic,
  `pause` / `resume` / `cancel` on the command topic, `ON` / `OFF` for each light.
* «Test the connection» says whether the broker answers and the user and password are right; the password stays on the
  Raspberry and is never shown again. KlippEye leaves «offline» as its last will, and connects again by itself.

## 1.99.0

**Ukrainian.**

* The dashboard, the login page, the notifications and the AI monitor's texts are now also in Ukrainian (Settings →
  Language → Українська, or «Automatic» on a Ukrainian device).
* Tests: the history page's test no longer fails when it starts just before midnight (Rome time).

## 1.98.0

**Russian.**

* The dashboard, the login page, the notifications and the AI monitor's texts are now also in Russian (Settings →
  Language → Русский, or «Automatic» on a Russian device).
* Print history: a long state badge wraps in a narrow card instead of leaving it.

## 1.97.0

**Simplified Chinese.**

* The dashboard, the login page, the notifications and the AI monitor's texts are now also in Simplified Chinese
  (Settings → Language → 简体中文, or «Automatic» on a Chinese device).

## 1.96.0

**Polish.**

* The dashboard, the login page, the notifications and the AI monitor's texts are now also in Polish (Settings →
  Language → Polski, or «Automatic» on a Polish device).
* Bed mesh card: the «Probed / Interpolated» switch shrinks and wraps its words in a narrow card instead of leaving it.

## 1.95.0

**Portuguese (Brazil).**

* The dashboard, the login page, the notifications and the AI monitor's texts are now also in Brazilian Portuguese
  (Settings → Language → Português (Brasil), or «Automatic» on a Portuguese device).

## 1.94.0

**KlippEye at the Raspberry's own address, without a port.**

* KlippEye now opens at http://<raspberry>, the address with no port (port 80 of the Raspberry's web server, nginx),
  also from a slicer's printer page. The page that was there moves to the next free port (81, or the next one) and
  keeps working; a copy of its configuration is kept, and nginx checks everything before using it.
* New installations do it by themselves; on an existing one: Settings › Access › Address › «Open KlippEye at …», or
  `klippeye web main` on the Raspberry. «Give the address back to the previous page» (or `klippeye web restore`)
  undoes it. `install.sh --no-web` leaves the address as it is.
* With HTTPS on, nginx serves it at https://<raspberry>, also without a port.
* Through the address without a port, Moonraker's WebSocket and the uploads of files go straight to Moonraker; slicers
  that send to "OctoPrint" (OrcaSlicer, PrusaSlicer...) keep working, also at port 8085.
* Port 8085 keeps working, for the services on the Raspberry and the Android app before 1.7.0.
* **Android app 1.7.0**: it looks for KlippEye at the address without a port first (and only uses it when KlippEye answers
  there), then at port 8085. With HTTPS on, the dashboard gives the app the certificate's fingerprint: the app then opens
  the dashboard with https and accepts that certificate only, also for downloaded files and its own updates. The other
  printers without a written port are looked for the same way.

## 1.93.0

**HTTPS.**

* Settings › Access › HTTPS: an encrypted entrance next to the usual one, at https://<raspberry>:8443 (the port can be
  changed). Off until you switch it on; on and off at once, no restart.
* Its certificate is made on the Raspberry for its names and addresses (no authority signs it): the first time the
  browser warns that it does not know it. The page shows the certificate's fingerprint to compare with the browser's,
  and makes a new one after the Raspberry gets a new address.
* Behind it the service knows who is on the other side and that the connection was encrypted (the login cookie is then
  sent only encrypted); the camera comes through the service on the encrypted page. The Android app keeps using the
  usual address.

## 1.92.0

**One live connection to Moonraker.**

* The KlippEye service now keeps one live connection (WebSocket) to Moonraker: Moonraker sends it the changes of the
  printer's state as they happen (temperatures, fans, position, the print...). The questions of the dashboards (on
  every phone and computer that has one open) and of the AI monitor are answered from that copy, at once, without
  asking Moonraker and Klipper each time: less work for the Raspberry, quicker answers.
* When the connection is not there (Moonraker restarting, Klipper not ready yet) everything asks Moonraker directly, as
  before, and the connection comes back by itself. `KLIPPEYE_LIVE=0` in the service's environment switches it off.
* `/api/health` says whether it is live and how many questions it answered.

## 1.91.0

**AFC in the multi-material card.**

* Printers with AFC (Box Turtle, Night Owl and the other AFC units) now have the multi-material card too: the lane in
  the toolhead with its tool and material, each unit with its lanes (colour, tool, material, weight, state), AFC's
  message, and its commands: load a lane into the toolhead, eject a lane, unload the toolhead, clear an error (and
  resume the print after one). The commands wait while the unit is busy or printing.

## 1.90.0

**Input shaper: Klipper's own fitting, two recommendations, the measured damping.**

* KlippEye now runs Klipper's own input shaper fitting (ported from Klipper, identical results) on the file
  SHAPER_CALIBRATE leaves: when Klipper's messages about a measurement are gone from the console and klippy.log, the
  card still shows exactly what SHAPER_CALIBRATE found.
* «Recommended filters», as in Klipper's result: «for low vibrations» is the shaper Klipper recommends; «for
  performance» is the one allowing the highest acceleration among those leaving less than 5 % of the vibrations, when
  it allows more than Klipper's choice. When they are the same, a single «best shaper». The chart draws what both
  leave.
* The analysis now follows the usual input shaper chart: the shapers are fitted with the damping ratio measured on
  the curve, the printer's square corner velocity and the allowed smoothing (shown above the chart). A switch shows
  SHAPER_CALIBRATE's own result instead (its damping ratio, 0.1: the same as the console).
* The chart draws X+Y+Z, X, Y and Z, what the two recommended shapers leave, each shaper's response, the relax region
  (below 5 % of the highest vibration: noise, not a peak) and the warning region (5 to 12 %: small peaks); the peaks
  above it, the ones that show in prints, have their number in red. The scale is fixed on the highest value.
* The damping ratio is measured as it should be (half-power bandwidth at peak/√2); the peaks are found on a smoothed
  curve, and those above the warning band are marked in red; the bands are drawn as filled areas.
* The shapers' impulses now follow current Klipper (EI, 2HUMP_EI and 3HUMP_EI depend on the damping ratio), so
  smoothing and max acceleration match its figures.

## 1.89.1

**Input shaper: Klipper's own figures.**

* The card now shows what SHAPER_CALIBRATE said in the console for that measurement: each shaper's vibrations,
  smoothing and suggested max acceleration, and the shaper Klipper recommends (read from Moonraker, or from
  klippy.log after a Moonraker restart). When those messages are gone, the figures are worked out from the file the
  way Klipper does, and the card says so.
* The «low vibrations» recommendation is gone: the card shows Klipper's choice, already selected for «Save», and what
  the chosen shaper leaves.
* With a high peak the chart could spill over the rest of the card: its scale now always reaches above the highest
  value and the lines stay inside it.
* The shaper table fits narrow phones.

## 1.89.0

**Input shaper: a clearer chart, the shapers' figures, saving in printer.cfg.**

* The chart is now an axis frequency profile: the vibrations of all axes together and of X, Y and Z, what is left with
  the shaper recommended for performance and the one for low vibrations, the two bands (below the green line the
  vibrations do not matter, above the orange one they show in the prints), the peaks numbered, each shaper's response
  dotted. The title gives the resonance frequency (ω0) and the estimated damping ratio (ζ); the legend hides and shows
  each line.
* Under it: the recommended shapers (performance, low vibrations), the estimated damping ratio and a table with each
  shaper's frequency, vibrations, smoothing and highest acceleration, computed as Klipper does with the printer's
  square corner velocity and damping ratio.
* «Measure X» and «Measure Y» each have a menu with the measurement's settings (start and end frequency, sweep speed,
  acceleration per Hz, max smoothing): empty ones use Klipper's (shown in grey). They are kept on the device.
* «Try» is now «Save»: the chosen shaper and its frequency are written in [input_shaper] where Klipper reads it
  (Klipper's own block at the end of printer.cfg, printer.cfg itself or the included file that has the section; a new
  section otherwise), keeping a copy of the file first, and applied at once.
* The snowflake icon of the temperature card is now symmetric.

## 1.88.0

**French.**

* The dashboard, the login page, the notifications and the AI monitor's texts are now also in French (Settings →
  Language → Français, or «Automatic» on a French device).

## 1.87.0

**German.**

* The dashboard, the login page, the notifications and the AI monitor's texts are now also in German (Settings →
  Language → Deutsch, or «Automatic» on a German device).

## 1.86.0

**Spanish.**

* The dashboard, the login page, the notifications and the AI monitor's texts are now also in Spanish: Settings →
  Language (or «Automatic», which follows the device). The notifications' language is chosen in Notifications.
* `frontend/tools/i18n.py check` now also checks every other language file: the same texts as Italian, with the same
  {placeholders}.

## 1.85.1

**Accessibility checks.**

* A new automatic test visits every page, the pages of the menu and the print's confirmation, on a phone and on a
  computer, and checks that every button, link, switch and field has a name a screen reader can say, every picture an
  alternative text, and no id is used twice.
* The file previews and the print's picture are now marked as decoration (the file name is next to them); the image
  viewer names the picture with its file.

## 1.85.0

**Multi-material units (Happy Hare).**

* On printers with Happy Hare, a «Multi-material unit» card on the Home page (in the side column on the computer): the
  tool, gate and filament in use, what the unit is doing, and the gates with their colour, material, state and tools.
* Tap a gate to change to its tool or select it; «Load», «Unload», «Home the unit», «Recover». The commands wait
  while the unit is busy or a print runs (except «Recover»). Without a unit the card does not show.

## 1.84.0

**`klippeye benchmark`.**

* On the Raspberry, `klippeye benchmark [--seconds 30] [--json]` measures how much processor and memory KlippEye,
  Moonraker, Klipper and the camera use, the Raspberry's load, free memory, temperature and power or heat warnings,
  and how long the AI monitor takes to check one picture here; then it says in plain words whether there is room.
  It only reads.

## 1.83.0

**Checks before a print.**

* The «Confirm print» dialog reads the file and the printer and says what would spoil the print: taller than the
  printer's Z, sliced for another nozzle, layers too thick for the nozzle, temperatures over the printer's limits,
  Klipper not ready, settings still waiting for SAVE_CONFIG. Nothing is blocked; when all is well one line says so.

## 1.82.0

**A password for guests: look, don't touch.**

* With the password on, Settings → Access → «Guest password» sets a second password. Who logs in with it sees the
  printer, the camera, the files to print and the history; the top bar shows «Guest» instead of the power, save and
  emergency stop buttons.
* The KlippEye service refuses a guest's commands (anything but reading) and the configuration files, the logs and the
  settings (they hold keys); the page answers a guest's command itself and says why.
* Changing or removing the guest password logs the guests out; removing the main password removes it too.
* On the Raspberry: `klippeye password guest-set` / `klippeye password guest-remove`.

## 1.81.0

**Earlier versions of the config files.**

* Before the editor writes a file of the config folder over, the KlippEye service keeps the text it had (the last 30
  of each file, in its data folder).
* The clock button of the editor lists them, and for printer.cfg also Klipper's own backups (printer-….cfg, written by
  SAVE_CONFIG): choose one to see what putting it back changes (the lines that go and those that come back), then «Put
  back in the editor». Nothing is written until Save; Undo takes it back.

## 1.80.0

**Input shaper graphs.**

* A new «Input shaper» card (Control on the phone, Calibration on the computer) draws what Klipper's resonance
  measurement found: how much the axis shakes at each frequency, with its peak, and how much each shaper lets through,
  with the vibrations it leaves. The shaper printer.cfg sets is marked, and the one that leaves the fewest vibrations.
* «Measure X» / «Measure Y» run SHAPER_CALIBRATE (after homing, if needed, and a confirmation); «Try …» sets the shaper
  chosen in the list until Klipper restarts.
* The service reads the files Klipper leaves in /tmp (`GET /api/shaper/files`, `GET /api/shaper/data?name=`).

## 1.79.0

**Read a file again.**

* «Read the file again» in a file's menu: Moonraker reads its times, filament and pictures again, for a file it read
  wrong or before the slicer's settings changed.

## 1.78.0

**Hidden lines in the console.**

* Console options → «Hidden lines»: lines with a piece of text you choose are not shown (any case), or, between
  slashes, those matching a regular expression (`/^Homed/`). Klipper still gets and keeps them.
* Kept on this device; the menu says how many rules there are, and each one can be removed.

## 1.77.0

**The spool, before a print starts.**

* With Spoolman, the print's confirmation shows the spool in use (colour, name, material, what is left) and «Change»
  to pick another one before starting.
* It warns when the file needs more filament than is left on the spool, or was sliced for another material.

## 1.76.0

**Devices connected to the Raspberry.**

* A **Connected devices** card on the System page: the serial ports (the boards, with the address to write after
  `serial:` in printer.cfg), the USB devices, the cameras and, on a CAN network, the boards not set up yet (their
  `canbus_uuid`). A tap on an address copies it.
* Read when the page opens and with «Look again» (Moonraker 0.8 or newer).

## 1.75.0

**Temperature chart: the clock slides with the lines; a button to turn every heater off.**

* The times under the chart now sit on round minutes (every 1, 2 or 4 minutes, as many as fit) and slide to the left
  with the lines, each with a faint vertical line; before they stood still under a moving chart.
* A snowflake next to the minutes turns every heater off at once (Klipper's `TURN_OFF_HEATERS`). While a print runs it
  asks first.

## 1.74.0

**A production web server for the KlippEye service.**

* The service now runs on **waitress** (`python3-waitress`), a web server made to run for months: a fixed number of
  threads, requests that time out. Until now it used Flask's own server, meant for development.
* The installer adds `python3-waitress` with the other packages. An installation from before 1.74 keeps working on
  Flask's server: Settings → Software says so and gives the command
  (`sudo apt install -y python3-waitress && klippeye restart`); `klippeye diagnose` shows which server runs.

## 1.73.0

**Maintenance reminders.**

* Files → History has a **Maintenance** card: «Add» a reminder (what to do, every N printing hours, N metres of
  filament and/or N days, a note). It counts from Moonraker's own totals (every print ever) since the last time it was
  done: a bar, «Soon» from 90 %, «To do» when it is time.
* «Done» starts it again from now; a tap on the reminder changes or removes it.
* When one is due, a message says so once a day on each device.
* Kept in Moonraker's database: every phone and computer sees the same reminders. If Moonraker's totals are reset,
  a reminder counts what was printed since then.

## 1.72.1

**No other interface named.**

* The texts, the comments of the code, the scripts' messages, the app's first-start help, this changelog and the
  security notes no longer name other web interfaces: the update steps point to Moonraker's update manager or to the
  `klippeye` commands. The ready-made Raspberry images are still named where the installation needs them, and file
  names that exist on the printer (log files, configuration files) are kept as they are.

## 1.72.0

**The console's input field: history and completion.**

* ↑ / ↓ go through the commands sent before (the last 100, kept on this device); going past the newest brings back
  the line being typed.
* Tab completes a command's name from Klipper's commands and macros: one match is written out; several are listed
  above the field with what each one does, and a tap writes one. Escape closes the list.
* On a touch screen, with no Tab key, the matching commands are listed while the name is typed (from its second
  letter).
* The same on the console card, over the whole screen and in the computer's console bar.

## 1.71.0

**Windows opened by macros.**

* Klipper's macros can open a window with a title, some text and buttons (`RESPOND TYPE=command
  MSG="action:prompt_begin …"`, `prompt_text`, `prompt_button`, `prompt_button_group_start/_end`,
  `prompt_footer_button`, `prompt_show`, `prompt_end`): many macro packs ask this way
  (Happy Hare, RatOS, Klippain, filament changes). KlippEye now shows them.
* A button sends its command (`name|command|colour`; colours primary, secondary, info, warning, error); the window
  stays until the macro ends it. ✕ closes it and sends `action:prompt_end`.
* The window opens on every phone and computer, on any page, and again after a reload.
* The `// action:prompt_…` lines are no longer shown in the console.

## 1.70.2

**Visual review** (phone 360 and 390 px, tablet, computers 1024 to 1920 px; idle and printing; every page).

* Temperature chart: on a narrow chart every other clock time, so they no longer run into each other.
* Files: «File di stampa» on one line on a small phone.
* Computer, file panel: the buttons go on two lines instead of squeezing into each other («Dettagli» and «Programma»
  touched).
* Computer, print card: the six figures fit at 1280 px («6,3 mm³/s» was cut to «6,3 mm…»).
* Computer, camera: with more than one camera the name is no longer shown twice (the label and the camera menu).
* Tablet and phone, print card: a gap between «Vedi i layer» and Pausa / Annulla stampa.
* A new automatic check (tests/ui/visual_test.py) keeps these fixed, and looks at every page at six sizes, idle and
  printing, for anything off the screen or scrolling sideways.

## 1.70.1

**The AI monitor looks at the parts too.**

* Until now, with the whole bed watched (camera calibrated), the parts were a blind spot: their outline, from the bed up
  to the nozzle, was left out entirely, so a string or spaghetti that stayed in front of a part was never seen.
* Now only the layers being printed (the last 2 mm and the slice above, with its margin) are left out. What is already
  printed does not change any more, and the background is the picture of the last minute: a change that stays there
  counts. Its edges are left out (a bed that moves in Z shifts them), and it is measured against the part's own area,
  not the whole bed (halved), so a thin string is not lost in a big picture.
* While the toolhead hides the part a check says nothing about it (it no longer lowers an alarm that is building up).
* A switch, on by default: Settings → Camera calibration → «Watch the parts too, below the layer being printed».
* Very thin strings far from the camera may still not be seen: they are thinner than what the camera resolves.

## 1.70.0

**Scheduled prints.**

* «Schedule the print» in a file's menu (and «Schedule» on the computer's file panel): a day and a time, or a quick
  choice (in an hour, tonight at 23:00, tomorrow at 07:00). The KlippEye service starts the print at that time by
  itself: no browser or app needs to stay open.
* At its time the printer must be ready and free. If another print is on, or Klipper is off for more than ten minutes,
  the print is not started later on its own (the bed may not be clear): it is marked «Not started», with the reason.
* The «Scheduled prints» card on the Files page lists them: when, in how long, started or not and why; cancel one, or
  take a finished one off the list (they go by themselves after a day). On a computer the idle print card says which
  one starts next.
* Kept in schedule.json, in KlippEye's data folder.

## 1.69.2

**A calibration waiting for an answer stays on screen.**

* Bed screws adjust and every paper test (Klipper's manual probe: axis twist, PROBE_CALIBRATE, Z_ENDSTOP_CALIBRATE, a
  macro…): while Klipper waits for «Accept» or «Abort», its sheet opens by itself on every phone and computer, on any
  page, and again after a reload. Before, a reload closed it and it did not come back.
* While Klipper waits, a tap beside the sheet or the back button no longer closes it (the ✕ still aborts). An answer
  given on one device moves the others on; when it ends, it closes everywhere.
* A paper test started elsewhere (the console, a macro) gets its own sheet: «Nozzle height», with the steps, «Accept»
  and «Abort».

## 1.69.1

**Timelapse settings read from moonraker.conf.**

* The settings card (Files → Timelapse, and Settings → Camera → Timelapse) now shows what moonraker.conf says in its
  [timelapse] section, each time it opens; what the section does not say shows moonraker-timelapse's default. Before, it
  showed what the add-on kept in its own database, which could differ from the file (a change made from another
  interface, say).
* «Save» still writes the section and restarts Moonraker; nothing is sent to the add-on or to Klipper.
* The add-on itself, when Moonraker or Klipper starts, sends its settings to its macros with a long
  `_SET_TIMELAPSE_SETUP …` line: the console no longer shows it (Klipper still gets it).
* The repeated last frame defaults to 5, as in the add-on (it said 0). «Wait for the photo» is gone: the add-on has no
  such setting, and writing it in moonraker.conf would only give a warning.

## 1.69.0

**Console with formatted messages, the temperature chart with the clock, the light menus fixed.**

* Console: the HTML that Klipper and many macros write in their messages is drawn: `<a class="command">
  SAVE_CONFIG</a>` is a link that puts the command in the input field, bold, italics, line breaks and colours are shown.
  Only a short list of harmless tags gets through (no scripts, images or frames). The «!! » and «// » in front of
  Klipper's answers are no longer printed (the colour says it).
* Console: with «Autoscroll» off the text no longer slides by. The console keeps the last 200 lines: each new line pushed
  the oldest one out and the whole text moved up, as if it scrolled by itself. Now the line at the top of the view stays
  where it is.
* Temperature chart: time runs left to right again (now on the right), and the marks under it are clock times (14:05,
  14:07…) instead of «-2′, -4′».
* Lights: on a computer the panel of the lights (the arrow next to the light button) opened squeezed inside the camera's
  corner; it opens in the middle of the page again.
* Printer functions: the macro of a light (and of park, load…) is chosen from Klipper's macros with the arrow next to the
  field. Before, the browser's suggestion list showed only the name already written, and the app never showed it.
* README: the license line no longer names other interfaces.

## 1.68.1

**The guide follows the reviewed texts** (docs/GUIDE.md, docs/GUIDA.md). Nothing changes in the dashboard.

* The same words as the dashboard (in Italian: telecamera, Annulla stampa, Rimuovi, probe, inattiva, versione…; in both:
  the KlippEye service instead of «the backend») and no other web interface named: the commands to run on the Raspberry
  instead of another interface's update manager, «Import from the printer». The ready-made Raspberry images are still
  named where the installation needs them.
* Brought up to date: the settings menu as it is now, the cards dragged per kind of device, the timelapse with «Advanced»
  and «Save and restart Moonraker», more printers, the daily look for new versions.

## 1.68.0

**Texts reviewed** (roadmap phase 7): about 300 texts changed after a comparison with the Italian translations of the other
3D printing programs, and the choices made together on 9 November.

* Italian: **«Annulla stampa»** instead of «Cancella stampa» (in Italian «cancellare» means to delete); **«Elimina»** for
  files, **«Rimuovi»** for lists (no more «Cancella» / «Togli»); **«telecamera»** instead of «camera» (the print
  chamber stays «camera di stampa»); **«inattiva»** for an idle printer; **probe** and **endstop**, **target**,
  **homing**, **pressure advance** and the other Klipper names as they are; «piatto», «retrazione», «spurgo»,
  «predefinito», «versione», «pulsante», «chiave».
* Waiting messages without «I» («Lettura…», «In attesa…»), errors as «Impossibile…», the notifications with «tu»
  («Filamento esaurito: cambia la bobina!»), a space before the units and the decimal comma.
* The texts no longer name other programs: «Import from the printer» for the webcams Moonraker keeps, and when the
  KlippEye service does not answer the page gives the command to run on the Raspberry.
* What was still in English in Italian: the extruder's Retract / Extrude / Wipe / Load / Unload, the fans' names, the
  restart buttons, the emergency stop, the rollback of the updates, the monitor's figures.
* In the «Annulla stampa» dialog the buttons are «Annulla stampa» and «Indietro».
* In Italian the AI is «IA» in the texts; the badge at the top always says «AI».
* Fixed: SAVE_CONFIG restarts Klipper, not the firmware of the boards; two texts said the timelapse would use the
  snapshot «later»; a technical leftover in the macros' loading message; two missing accents.

## 1.67.0

**New versions looked for by itself; a larger camera on a computer; «Print again»; pictures over the whole screen.**

* **New versions**: once a day (never while printing) the dashboard asks Moonraker to look for new versions. When KlippEye,
  Klipper, Moonraker or the others have one, a number appears on the «System» tab and a message names them (once for
  each new set; the operating system's packages are left out). Nothing is installed by itself. Settings → Updates →
  «Look for new versions by itself» switches it off for that browser or phone.
* **Computer, Device page**: the camera is as large as its shape needs at the column's full width (it stretched to the
  column's height and the picture sat small between two grey bands), keeping the print card in view under it; the print
  card is compact (the six figures on one line, the buttons on one line, «More details» among them).
* **Computer**: the «AI monitoring» strip under the camera is gone (the AI badge at the top says the same and opens the
  same panel). When nothing prints, the card of the last print has **«Print again»** (it asks first, like a file).
* **A picture of the AI monitor** (an alarm, a recording) opens over the whole screen, black and edge to edge, as the
  camera's full screen; turned on an upright phone; a tap shows or hides the buttons.
* **Lights**: when on, the whole button lights up, its arrow too.
* **Bed mesh**: the pill with the profile's name shows the whole name (it was cut to «def»).
* **Temperature chart**: «now» is on the left and the lines flow to the right.
* **Timelapse settings**: more of them, the specific ones behind **«Advanced»** (parking: custom position, Z lift,
  speeds, retraction, wait; the photo: snapshot address, camera delay, wait for the photo, console messages; the
  video: frame rate limits, rotation, mirroring, pixel format, date in the name, ffmpeg options). Changes are no longer
  sent one by one: **«Save and restart Moonraker»** writes them in moonraker.conf, section [timelapse] (what differs
  from moonraker-timelapse's defaults, or is already there; the rest of the file untouched), then restarts Moonraker to
  read them. Refused while printing; «Undo changes» drops them. The camera choice is saved the same way.

## 1.66.0

**Computer: the history and the timelapse scroll, nothing under the console bar.**

* On a computer the **history** and the **timelapse** grew taller than the window: they went under the console bar (you
  could read them through it) and could not be scrolled. Their columns now keep to the window and scroll by themselves,
  like the other pages.
* The console bar blurs what is behind it.
* Timelapse settings: a line says where they are kept (moonraker-timelapse, which gives them to Klipper at every start;
  timelapse.cfg is its own file and stays as it is).

## 1.65.0

**Settings in full pages (phone) and one panel (computer); the cards' layout dragged, one per kind of device.**

* On a **phone** a page of the settings fills the screen (the side menu is the list of pages).
* On a **computer** the settings are one panel in the middle of the screen: the list on the left (the
  page open marked), the page on the right.
* **Settings → Appearance → Cards**: a small drawing of the page. A card is **dragged by its handle** (finger or mouse)
  to its new place, also into the other column; the arrows do the same, the switch shows or hides it.
* **One layout per kind of device**: phone, tablet and computer each keep their own (the one of this screen is chosen
  at first and marked «this one»). On a computer the Device page has a main and a side column (the print card always
  stays), the Calibration page a left and a right one; any card can go in either. The order of 1.50 becomes the
  phone's and the tablet's.

## 1.64.0

**Computer: every card scrolls, the console no longer hides the page.**

* The **3D bed mesh** took the mouse wheel for its zoom, so with the pointer on it the page could not be scrolled: the
  wheel now scrolls; **Ctrl (⌘) + wheel** or a trackpad's pinch zoom the view.
* The **whole console** (the arrow on the console bar) takes its place above the bar, and the page's columns get
  shorter, instead of floating over the cards and hiding them.

## 1.63.0

**Fixes: the printers' menu, the G-code viewer, the timelapse check, «Save and restart»** (requests of 4 November, evening).

* **Menus** (the printers' one in the top bar, and every other) are drawn over the whole page: a tap outside closes
  them (in the top bar it did not), and their glass blurs the page under them again (it looked almost transparent).
* **G-code viewer**: files in vase mode (or with a spiral lift) were cut into thousands of "layers", one per move. The
  layers are now the slicer's own (;LAYER_CHANGE of OrcaSlicer, PrusaSlicer, SuperSlicer; ;LAYER: of Cura); without
  them a layer needs the height to rise by more than 0.02 mm.
* **Timelapse → «Installed: check again»** restarts Moonraker first (it finds moonraker-timelapse only when it starts;
  a print going on does not stop), then asks again: found, the page opens on the timelapse; not found, it says to check
  the [timelapse] section.
* **«Save and restart»** in the editor restarts what the file belongs to: moonraker.conf → Moonraker, crowsnest.conf →
  crowsnest, KlipperScreen.conf, sonar.conf, the Telegram bot, Obico…; the other .cfg files → Klipper (FIRMWARE_RESTART,
  or SAVE_CONFIG when Klipper holds changes to save; asked first while a print runs). Files of nothing get no button.
* The side menu's **«Go to»** group is gone (history and timelapse are on the Files page).

## 1.62.0

**More printers in the Android app (app 1.6.0)** (requests of 4 November, second part).

* In the KlippEye app, choosing another printer (the menu on the name at the top, or the overview) opens it **inside
  the app**, and the app remembers it the next time it opens. If it does not answer, the app says so and goes back to
  the main printer (the one of the app's addresses).
* The **notifications arrive from every printer** opened in the app, not only from the one on the screen: each printer
  gives the app its ntfy topic, and the app listens to all of them (one connection per ntfy server).
* The dashboard of another printer does not change the app's addresses (they stay the main printer's).
* With an older app, another printer opens in the browser and the page says to update the app.

## 1.61.0

**More printers: the list, the switcher in the top bar, the overview** (requests of 4 November, first part).

* **Settings → Your printers**: the other printers with KlippEye on your network, by their address (192.168.1.50,
  voron.local…; the port 8085 is added by itself). «Try» asks the address first and shows the name the printer gives
  itself and its state; the order can be changed. The list is shared by every device of this printer.
* A tap on the **logo and name in the top bar** lists the printers: this one, then the others with their state
  (printing and how far, ready, not reachable, protected by a password…), the **overview** and «Manage the printers».
* The **overview** shows every printer at once: logo, name, state, progress, file and temperatures.
* Choosing another printer opens its KlippEye (in the browser, its address). Arriving there from a printer that is not
  in its list, the page offers to add it, so the lists fill in by themselves. Inside the Android app, the app will keep
  it inside with its next update (the second part).
* The state of the other printers comes through this printer's KlippEye service (`/api/printers/peek`, which asks the
  other one's `/api/printers/self`), and only addresses of the home network (private, ZeroTier / Tailscale) are asked.
* Settings: a save that did not get through (the page woke up and cancelled it, or the network dropped it) is tried
  again by itself instead of staying only on this device.

## 1.60.0

**Side menu: fewer, fuller pages, grouped by what they are about** (requests of 4 November).

* **The printer**: Printer functions, Macros, **Motion and Z-offset** (the Z-offset card's steps are now at the bottom
  of the Motion page).
* **Camera and AI monitor**: Camera (every camera, the timelapse), AI monitor.
* **Notifications and appearance**: Notifications, **Appearance** (now with the printer's name and logo, for every
  device, then the colour, the look, the hints and the cards of this device), Language.
* **Go to**: print history, timelapse.
* **System**: Addresses, Access, Updates.
* 13 lines instead of 15; the old pages (Name and logo, Z-offset) still open from the guided set-up and the help.

## 1.59.0

**Settings → Camera: every camera, one page each; the timelapse settings there too** (requests of 4 November).

* **Camera** lists every camera: the **main camera** (KlippEye's own, the one the AI monitor watches) on its page as
  before, and the **cameras of the printer** that Moonraker keeps, the same ones every interface of the printer shows.
* Each camera of the printer has **its own page**: name, on / off, kind (WebRTC, MJPEG,
  MJPEG adaptive, web page), the video and snapshot addresses, frames a second, mirror, flip and rotation. Every change
  is saved to Moonraker at once (the printer's other interfaces see it too). **Add a camera** makes a new one and opens its page; **Remove**
  deletes it. A camera written in moonraker.conf can only be read there, and says so.
* The camera card shows a camera's rotation too.
* **Camera → Timelapse**: the settings of moonraker-timelapse, with **which camera** takes the photos; without it, how
  to install it. The camera calibration of the AI monitor and «Reload the camera» stay on the Camera page.

## 1.58.0

**One long light button; notifications that are on stay out of the way; editable G-code** (requests of 4 November).

* The light button and its arrow are **one long button**, split 70 / 30: the light on the left, the arrow that opens
  every light on the right (on the camera card, the computer's camera and the full screen).
* **Notifications**: once ntfy is on, the page says so and offers the test; pairing a phone (the app, the QR code) and
  the other choices (new address, own server, turn off) are folded. In the app, a phone already set up when the page
  opens has its steps folded, with the test at hand. With Firebase on, turning ntfy on for other phones is folded too.
* **Editor**: selected text keeps its colours (on some phones it turned black on the dark editor and could not be
  read); the selection is a little stronger.
* **G-code files open editable up to 32 MB** (before: 256 KB, so almost every print opened read-only). A long file is
  copied out of the editor once typing pauses, not at every key; only a file over 32 MB opens read-only.

## 1.57.0

**Folding: the same chevron in the same place; Printer functions as a short list** (requests of 4 November).

* The chevron that folds a card is at the same place on every card: top right, on the title's line, also when the
  card's own buttons go to a second line (Temperatures, bed mesh on a phone).
* **Endstops and probe** is a foldable card like the others (its own fold, with a different arrow, is gone). It is open
  unless it had been left folded.
* Every fold-out section («More details» on the print card, the AI keys, your own ntfy server…) has a chevron at its
  right end that turns when it opens.
* **Settings → Printer functions**: every light, every button (park, wipe, load, unload) and the filament change
  notification is a row with its icon, its name and what it does now in a few words («Automatic · CLEAN_NOZZLE»,
  «Macro · LUCI_ON / LUCI_OFF · round button»); a tap opens its settings under it. A light's move and remove buttons
  are at the bottom of its settings.
* The printer's macros to choose for the filament notification are folded under a line that says which ones are chosen.

## 1.56.0

**Files: a menu button on every file; Timelapse always there** (requests of 4 November).

* Every file tile has a **⋯** button in the corner of its preview: it opens the same menu as the long press (details,
  queue, layers, editor, delete). The long press stays.
* The **Timelapse** part of the Files page (and its line in the side menu) is there also when Moonraker does not have
  moonraker-timelapse: it says what the add-on is and how to install it, step by step, with the commands and the
  configuration lines to copy; once it is installed the videos and settings appear as before.

## 1.55.3

**Narrow phones: nothing out of its card** (roadmap phase 8).

* A card's title bar with more buttons than a narrow phone can hold (the Spool card's *Change spool* and fold, the
  configuration files' *New* and reload…) puts them on a second line instead of pushing them out of the card.
* Timelapse: on the narrowest phones the preview is smaller and the delete button stays inside the row.
* A new test checks every page, with every optional card on, at 320 and 390 px.

## 1.55.2

**Code: leftovers removed** (roadmap phase 8, first pass). Nothing changes on screen.

* Seven definitions nobody uses any more: `escapeHtml` (the old editor's colours), `cameraUrl` (the cameras of 1.48),
  `SETTINGS_PAGES`, `AI_CONFIDENCES`, `LIGHT_MODES`, `AI_VERDICT_MAX_AGE_MS`, `SERVICES_REFRESH_MS`.

## 1.55.1

**Texts: the same words for the same things** (roadmap phase 7, text review).

* Italian: **layer** everywhere (as on the print card and in the slicers), no more "strato" in the recordings, the
  Z-offset steps and the AI monitor's alarms; **IA**, not "AI", in the logs analysis and the monitor's details; the
  dashboard's panels are **card** also in the help texts (no more "scheda", which stays for the browser's tab and the
  printer's boards).

## 1.55.0

**Texts: "the KlippEye service", not "the backend"** (roadmap phase 7, first part of the text review).

* The dashboard no longer talks about "the backend" (a developer's word): the program on the Raspberry is **the KlippEye
  service** everywhere (updates, restart, access, AI monitor, recordings, calibration, notifications, the app), in English
  and Italian; the AI monitor's own descriptions (written by the service) too.
* A leftover developer message of the logs card ("Check the backend: /api/logs/list") now says the logs cannot be read and
  to try again.

## 1.54.0

**The side menu, reorganised** (roadmap phase 6e, fifth and last part).

* A new group **Go to** with the pages that are not on the bottom bar: **Print history** and, when Moonraker has it,
  **Timelapse**: a tap closes the menu and opens the Files page on that part.
* **Phone and network** becomes **This device**: Appearance, Notifications, Language (moved from System: it is per
  device) and Addresses.

## 1.53.0

**Looks** (roadmap phase 6e, fourth part): the same page and palette, dressed after another phone.

* **Settings → Appearance → Look**: **One UI** (the usual glass on the logo's glow), **Liquid Glass** (clearer glass, a
  light edge on top, deeper blur, rounder corners), **Material 3 Expressive** (solid surfaces tinted by the chosen
  colour, no outlines, bolder titles, softer squares for secondary buttons), **HyperOS 4** (black page, flat grey cards).
  Each choice has a small preview; kept on this device; the colour of 1.52 goes with every look.
* Fix: on a phone the camera card's title bar (camera menu, light, full screen, fold) ran out of the card: the camera
  menu keeps only its icon there, and on the narrowest phones the buttons go under the title.

## 1.52.0

**Your colour, and a RatRig logo you can see** (roadmap phase 6e, third part).

* **Settings → Appearance → Colour**: the accent of buttons, switches and highlights — the logo's violet (default),
  blue, teal, green, amber, pink, or **your own** from the colour wheel. A colour too dark or too pale for the dark page
  is made lighter or deeper; the glow of the background follows it. Kept on this device.
* Every hard-coded violet of the stylesheet now follows the chosen colour (`--oui-accent-rgb`).
* The RatRig logo of `logos/` is green: the dark grey one could not be seen on the dark bar.

## 1.51.0

**Hints on or off** (roadmap phase 6e, second part).

* **Settings → Appearance → Show the hints**: the small texts that explain how to use a page (*Tap to change* under the
  heaters, *Tap X/Y/Z to move to a position*, *Long-press a file…*, the temperature chart's and the bed mesh's, the
  computer's console drawer) can be hidden on this device. The notes that say what something does stay.

## 1.50.0

**Cards that fold, and the order of the pages** (roadmap phase 6e, first part).

* Every main card (camera, heaters, temperatures, spool, movement, Z-offset, console, extruder, devices, the macro cards,
  tuning, bed mesh, the computer's fans) has a **chevron** in its title bar that folds it down to the title; it stays so on
  this device.
* **Settings → Appearance** (new): the order of the cards of **Home** and **Control** (arrows) and which of them show
  (a switch), kept on this device; how many cards are folded, with *Open them all*; *Usual order, everything shown*. The
  print card always stays on top.

## 1.49.0

**G-code viewer** (roadmap phase 6d, eighth and last part): a file seen layer by layer from above, in 2D.

* **See the layers** in a file's long-press menu, *Layers* on the computer's file panel, and **See the layers** on the
  print card.
* The file is read in pieces with a progress bar; every move is parsed (absolute / relative moves and extrusion, `G92`,
  arcs `G2` / `G3`), and the slicer's `;TYPE:` comments say what each line is.
* The layer is chosen with the slider, ‹ › or the arrow keys, with its number and height; its lines are coloured by kind
  (outer and inner wall, top / bottom, infill, bridge, support, skirt / brim), the layer under it in grey, the travels on
  request; a tap on a kind in the legend hides it. Pinch or the wheel zooms, a drag moves, a double click resets.
* While that file prints, **Follow the print** shows the layer at the nozzle, what is printed of it and what is still to
  print (faint), and the nozzle itself; moving the slider stops following.

## 1.48.0

**More cameras** (roadmap phase 6d, seventh part).

* Besides the camera of the settings (the one the AI monitor watches), the webcams set up on the printer
  (Moonraker keeps them) that the dashboard can show: with more than one, a **camera menu** on the camera card (and on
  the computer's camera panel) picks which one to watch, and the full screen follows it. Each webcam keeps its own way of
  being shown (WebRTC, MJPEG, MJPEG adaptive, web page) and its flips.
* The same camera twice, and the kinds the dashboard cannot show, are left out. The choice is kept on this device.

## 1.47.0

**Filament spools with Spoolman** (roadmap phase 6d, sixth part), through Moonraker's `[spoolman]`.

* A **Spool** card (Home on the phone, with the fans on the computer), only when Moonraker has the component: the spool in
  use drawn in its colour, with maker, name, material, diameter, place, and what is left (weight, length, a bar and the
  percent).
* **Change spool**: Spoolman's spools, the last used first, with a search; a tap makes one the active spool (Moonraker
  then counts each print's filament on it); **No spool** leaves none in use.
* Spoolman unreachable: the card says to check it is running and the address in `[spoolman]`.

## 1.46.0

**Timelapse** (roadmap phase 6d, fifth part), with moonraker-timelapse.

* The Files page gets a third part, **Timelapse**, when Moonraker has the component:
  * the **videos**, newest first, with their preview picture, date and size: a tap plays one full screen, *Download*,
    delete (asks first; the preview goes with it);
  * the **frames** of the last print not yet a video, with **Make the video**; the new video appears when ready;
  * the **settings**: on / off, a photo every layer or every few seconds (hyperlapse), park the head for the photo and
    where, make the video at the end of the print, frames a second or a video length to aim at, repeat the last frame,
    quality (CRF), preview picture, keep the frames. A setting fixed in `moonraker.conf` is shown locked.
* Without the `TIMELAPSE_TAKE_FRAME` macro (`[include timelapse.cfg]`) the page says that no photo is taken.

## 1.45.0

**Devices: power, outputs and filament sensors** (roadmap phase 6d, fourth part).

* A **Devices** card (Control page on the phone, under the fans on the computer's device page), shown only when there is
  something in it:
  * **Power**: Moonraker's `[power]` devices (smart plugs, relays, GPIO…) on / off; switching one off asks first (it may
    be the printer's own power); a device locked while printing says so, and Moonraker's refusal is shown.
  * **Outputs**: Klipper's `[output_pin]`s, a switch or, for a PWM pin, a slider (up to its `scale`).
  * **Filament sensors**: filament detected or not, and the switch that turns the sensor on or off
    (`SET_FILAMENT_SENSOR`).
* A name starting with `_` stays hidden.

## 1.44.0

**Print queue** (roadmap phase 6d, third part), with Moonraker's `[job_queue]`.

* **Add to the queue** in a file's long-press menu (and *Queue* on the computer's file panel), with how many copies; it
  says what happens: after the jobs already waiting, when the printer is free, or at once (*Add and print*) when the
  printer is free and the queue running.
* The **Print queue** card on the Files page while jobs wait: in order with thumbnail and estimated time, the total;
  move a job up / down or to the front, remove it; **Start the queue** / **Pause the queue**; **Empty** (asks first).
* Nothing of it shows without `[job_queue]` in `moonraker.conf`: the dashboard asks Moonraker which components it has
  (`/server/info`) instead of trying and getting a 404.

## 1.43.0

**Temperatures: every sensor and the chart** (roadmap phase 6d, second part).

* A **Temperatures** card (Home on the phone, under the camera and the print on the computer): every
  heater and sensor Klipper has — nozzles, bed, `heater_generic`, `temperature_fan`, `temperature_sensor` (a name starting
  with `_` stays hidden) — with its temperature, target and power.
* The **chart**: each one a line in its own colour, the target dashed in the same colour; 5 / 10 / 20 minutes. It starts
  from what Moonraker kept (`/server/temperature_store`) and goes on with a reading every 2 seconds while the card is on
  screen. The pointer (or a finger) on the chart shows the time and every value at that moment.
* A tap on a **name** hides or shows its lines; a tap on a **target** changes it (the nozzle and the bed with their usual
  dialog, the other heaters with `SET_HEATER_TEMPERATURE`, a temperature fan with `SET_TEMPERATURE_FAN_TARGET`, up to their
  `max_temp`). The hidden lines and the minutes are kept on this device.
* The bars of the history's 14 days are at most 24 px wide.

## 1.42.0

**Print history and statistics** (roadmap phase 6d, first part).

* The **Files** page has a switch at the top: *Print files* | *History* (kept on this device).
* **Statistics** (Moonraker's `[history]`): prints, print time, filament used, longest and average print, how many
  completed; **how the prints ended** (completed / cancelled / failed, one bar with the counts); the **last 14 days**, a bar
  a day for print time or filament (tap a bar for its day and value). *Reset* sets Moonraker's totals back to zero.
* **The list**: every print newest first with its thumbnail, how it ended (Klipper shutdown, error, cancelled…), date,
  print time and filament; search (also in the notes), filters *All / Completed / Cancelled / Failed*.
* **A print**: started, ended, print and total time, slicer estimate, filament used and in the file, slicer, layer and
  object height, whether the file is still there; a **note** (kept in Moonraker's database, every device sees it);
  **Print again**; **Remove** from the history.
* Without `[history]` in `moonraker.conf` the page says what to add.
* Fix: the sheets that set their own size in an earlier stylesheet (file details, lights, folders, bed screws) lost it
  to the defaults: a long one could run off the screen. The defaults now weigh nothing (`:where`).

## 1.41.0

**The text editor on CodeMirror 6** (roadmap phase 6c, third part).

* The editor of the configuration and G-code files is now **CodeMirror 6**, bundled in
  the dashboard (`frontend/vendor/codemirror-6.js`, MIT, built by `frontend/tools/codemirror/build.sh`): line numbers,
  colours for Klipper's files (sections, keys, pins, values, comments, G-code and Jinja2 in macros) and for G-code, the
  active line, matching brackets, multiple selections, smooth on long files and on phones.
* **Sections**: the arrow next to a `[section]` folds it; *Sections of the file* lists them (tap one to go there) and folds
  or unfolds them all.
* **Reference**: a button opens Klipper's Config Reference at the section under the caret (`[stepper_x]` → `[stepper]`),
  or Moonraker's configuration page for `moonraker.conf`.
* **Find and replace** (the magnifier or Ctrl+F): next / previous, select all, match case, regexp, whole word, replace,
  replace all — in the dashboard's language.
* Kept from the earlier editor: Undo / Redo (now CodeMirror's history), Comment / Uncomment and Ctrl+/ (`#`, `;` in
  G-code), Ctrl+S, *Save and restart*, the question before closing with unsaved changes.

## 1.40.0

**Print files: search, order and details** (roadmap phase 6c, second part).

* **Search** the print files by name (and folder); the count says how many match.
* **Order** (kept on this device): newest / oldest first, name A→Z / Z→A, shortest / longest print, most filament,
  largest, last printed. Sorting by print time, filament or last print reads every file's metadata (a few at a time).
* **Details** in the long-press menu (and on the computer's file panel): folder, size, last change, last
  printed, slicer and version, estimated time, layer / first layer / object height, layers, filament type and name, length,
  weight, nozzle, first layer nozzle / bed temperature, chamber; *Start print* from there.

## 1.39.0

**Configuration files: order, backups and hidden files** (roadmap phase 6c, first part).

* The ⇅ button next to the search box: **order** by name A→Z / Z→A, last change first / oldest first, largest first
  (folders always first); show the **backup files** (SAVE_CONFIG's `printer-…cfg`, `.bak`, `.bkp`, `.old`…) and the
  **hidden files** (`.name`), tagged in the list. Kept on this device.
* Under the list, a line says how many backups and hidden files are left out; a tap shows them.

## 1.38.0

**Notifications of your own, and the error with Klipper's message** (roadmap phase 6b, ninth part; notification service 1.7).

* **The error notification says why**: Klipper's own message — the reason of a shutdown (`Timer too close`, `Heater
  extruder not heating at expected rate`…), the error of a print, else the last `!!` line of the console. In English
  "Printer error: …", in Italian "Stampante in errore: …".
* **Your texts**: Settings → Notifications, *Change the text* under each notification; placeholders filled in when it
  goes out: `{file}`, `{progress}`, `{layer}`, `{total_layers}`, `{elapsed}`, `{remaining}`, `{message}`, `{printer}`…
  Empty: the usual text, in the language of the notifications.
* **The pause's delay**: at once, 4 (as before), 10, 30 or 60 seconds.
* **Your notifications**: print started, progress reached (%), little time left (minutes), layer reached, a line in the
  console (words of your macro: `M118`, `RESPOND`), temperature reached (bed or nozzle) — each with its text, *Important*
  (an alarm instead of a notice) and on / off. Progress, time and layer go out once a print.
* The notification service reads them from the shared settings, like the other choices: no restart needed.
* Tests: the notifier's integration test no longer loses its report when it fails in CI.

## 1.37.0

**Every light of the printer** (roadmap phase 6b, eighth part).

* **Found by themselves**: each pair of light macros (`LUCI_ON` / `LUCI_OFF`…, read on the output of the same name), each
  LED output (`[led]`, `[neopixel]`, `[dotstar]`, `[pca9533]`…) and the `[output_pin]`s whose name says light (not a
  beeper or a relay). Universal: no names are fixed.
* **The round button** on the camera (phone, computer, full screen) switches together the lights marked *Switched by the
  round button*: off when any is on, else all on; each light keeps its own reading and retries, as before.
* **The arrow** next to it opens **every light**: a switch each, the **brightness** (LEDs, PWM pins) and the **colour**
  (RGB LEDs, with the colour wheel; white uses the white channel when there is one), and the **scenes**: *Save as a scene*
  keeps how the lights are now under a name, a tap brings it back.
* **Settings → Printer functions** in three parts: **Lights** (the list: name, how it is switched — an output, two macros,
  G-code —, where the state is read, round button yes / no, order, remove, add, *Find the lights again*; the scenes),
  **Buttons** (park, wipe, load, unload) and **Filament**. A light chosen in an earlier release is kept as the only one of
  the list; one left on *Automatic* becomes the lights KlippEye finds.

## 1.36.1

* **The 3D height map's new colours**: blue low → yellow → red high, as a smooth gradient
  across the surface instead of one colour a square, the mesh lines faint on it, a box with a grid on the floor and the
  back walls, and the values on its edges (X and Y in mm, Z minimum and maximum). Seen from the front, above; drag to
  turn, pinch or wheel to zoom, ↻ to go back. The 2D grid and the scale use the same colours.

## 1.36.0

**The height map redone** (roadmap phase 6b, seventh part).

* **2D and 3D kept**, with the **probed** points or the **interpolated** mesh; **minimum, maximum, range** (in orange above
  0.3 mm) and **points**. The 2D grid shows the value of each point and, with a tap, where it is (X, Y in mm); the 3D view
  has a button to go back to the starting view and is bigger on a phone.
* **Fixed: the map was drawn front to back.** Klipper lists the front row (Y min) first; the 3D view took it for the back
  row, so the map was mirrored. Now the origin (0,0) is the front left point in 3D, and in 2D the back of the bed is at
  the top.
* **Profiles**: the ones Klipper keeps, with their range and the one in use; **load**, **rename** (load, save with the new
  name, remove the old: Klipper has no renaming), **remove** (after a question), **save as** (the mesh in use, under a
  name); **clear** the mesh in use.
* **Calibrate mesh** asks for the profile name and offers **adaptive** (`ADAPTIVE=1`). Calibrate, load and clear wait while
  a print runs; homing (⌂) only shows when the printer is not homed.

## 1.35.0

**The camera in full screen, turned to fit** (roadmap phase 6b, sixth part; Android app 1.5.0).

* A **full screen** button on the camera card (phone) and on the camera panel (computer): the picture over the whole
  screen, with the light button, a tap to show the buttons again (they fade after a few seconds), and ⤡ / Esc / the
  phone's back to leave.
* **Automatic rotation**: the KlippEye app 1.5.0 hides Android's bars and turns the screen to landscape (following the
  sensor between the two sides) while the camera is in full screen, and gives the screen back afterwards. A browser enters
  its own full screen and locks landscape where it can; where the screen stays upright (iPhone, browsers that cannot lock
  it) the picture itself is turned 90° to fill it, and the ↻ button switches that off.

## 1.34.0

**The console's options** (roadmap phase 6b, fifth part). In the title bar of the console (the Control page on the
phone, the panel of the console bar on a computer):

* **Clear**: empties the view (Klipper keeps its lines); then only what comes after is shown, the bar's preview too.
* **Options**, kept on this device: **Autoscroll** on / off (off: new lines arrive and the log stays where it is), **Newest
  on top** or at the bottom, **Show temperatures** (the temperature reports, hidden as before by default).
* **Full screen**: the console over the whole screen, with its tools and its own input field (Esc or the button leaves).

## 1.33.1

* **Fixed: "Waiting for the printer status" for ever.** After a print that ended later than the slicer had estimated
  (the file still loaded, 100 %), the estimate of the remaining time hit a mistake made in 1.30 and the printer status
  never loaded: the *Calibrate* menu and *Endstops and probe* stayed waiting. Now it loads, and a value nobody expected
  can no longer stop it.
* **Axis twist compensation without a Cartographer**: on printers whose probe is not a Cartographer KlippEye uses
  Klipper's own `AXIS_TWIST_COMPENSATION_CALIBRATE` (when `[axis_twist_compensation]` exists; axis Y only with its
  options in the config). At each point a sheet guides the **paper test**: − / + move the nozzle (TESTZ: 1, 0.1, 0.05,
  0.01 mm), *Accept* goes on to the next point, *Abort* stops; at the end the values are offered for SAVE_CONFIG. With a
  Cartographer its automatic calibration is used, as before.
* **Macro groups in any colour**: besides the ready colours, *Custom* opens a **colour wheel** (hue around, strength from
  the centre), a **brightness** bar and the **colour code** (#rrggbb) to type one exactly.

## 1.33.0

**Macro cards** (roadmap phase 6b, fourth part). The *Calibrations* card is replaced by macro cards set in the new
**Settings → Macros** (also from the gear of each card), kept in the shared settings:

* **All the macros**: one card with every macro of the printer, each can be hidden (search, show all / hide all);
* **Groups**: cards of your own with a name, a colour (it tints the buttons), the macros in the order you choose (↑ ↓ ✕,
  *Add or remove macros*) and the printer states the card shows in (idle, printing, paused); a macro Klipper no longer has
  is left out and flagged in the editor.
* The macros chosen in the old card become the group *Calibrations* (once); a new installation starts with all the macros.
* *Endstops and probe* is a card of its own.

## 1.32.0

**Tune card and leveling tools** (roadmap phase 6b, third part).

* **Tune** (Control page on the phone, Device page on a computer), usable during a print too: **speed** and **flow**
  factors (M220 / M221), **pressure advance** and smooth time (`SET_PRESSURE_ADVANCE`), **machine limits** (velocity,
  acceleration, square corner velocity, minimum cruise ratio, or accel_to_decel on an older Klipper:
  `SET_VELOCITY_LIMIT`) and **firmware retraction** (`SET_RETRACTION`, when `[firmware_retraction]` exists). − / + or a
  typed value; quick taps are sent once; each value shows the one of `printer.cfg` and a button back to it.
* **Calibrate** menu: **Z tilt adjust** and **Quad gantry level** when `printer.cfg` has `[z_tilt]` /
  `[quad_gantry_level]` (the end is read from Klipper, also when it takes longer than the proxy waits; errors in a
  toast), and **Bed screws adjust** (`[bed_screws]`) step by step: which screw, the paper test, *Adjusted* / *Accept* /
  *Abort*, until the bed is level.

## 1.31.0

**Motion: the Z arrows follow your printer, and bigger steps** (roadmap phase 6b, second part).

* **What Z moves**: on a printer whose bed moves in Z (most CoreXY) **↑** brings the bed up towards the nozzle (Z−); where
  the toolhead moves (Voron 2.4, Prusa, Ender) **↑** lifts the toolhead (Z+). *Automatic* reads it from Klipper's
  configuration (`quad_gantry_level`: the toolhead; `z_tilt` or a CoreXY: the bed); **Settings → Motion** chooses by hand.
  The Z column says which part it moves.
* **50 and 100 mm steps**: besides 1 and 10 mm, the X/Y pad (one more ring each) and the Z buttons (an ↑ and a ↓ each)
  can have 50 and 100 mm: at most four steps; with more than two the Z buttons get smaller.
* The pad no longer takes more width than it shows (its scale left room on the right): the Z column fits on a phone.

## 1.30.1

* **Computer: the console bar no longer covers the AI alarm.** On the Device page the column with the camera, the AI strip
  and the print card did not scroll: when the card grew (an AI alarm to answer, *More details*) its bottom went under the
  console bar and the answers could not be pressed. Now the camera takes the room left and the column scrolls.

## 1.30.0

**More in the print card, and «Exclude an object»** (roadmap phase 6b, first part).

* Under time, remaining and layer a second row with **when it ends** (clock time; "tomorrow" when it
  ends another day), the **speed** now and the **volumetric flow** now (the extruder's speed and the filament's diameter
  from `[extruder]`). **More details** (folded) has the remaining time by the file, the filament and the slicer, the
  slicer's whole estimate, the total time with pauses, the filament used of the total (m and g), the height now of the
  object's, the speed now / requested and the speed and flow factors (M220 / M221).
* **Exclude an object**: with Klipper's `[exclude_object]` and a slicer that labels the objects, the card (phone and
  desktop) offers **Exclude an object (N of M printing)**: a map of the bed with the objects (the one printing now in
  blue, the excluded ones grey) and their list; one is chosen on the map or in the list, then confirmed:
  `EXCLUDE_OBJECT NAME=…`. The phone's back first forgets the choice, then closes.

## 1.29.1

**Camera calibration: homing with the markers on the bed** (after the markers are printed many printers switch the motors
off, so the calibration homes again with six 10 mm pyramids on the bed).

* **The STL keeps the pyramids clear of where homing Z touches**: KlippEye reads from Klipper where Z is homed
  (`[safe_z_home] home_xy_position`, a Beacon / Cartographer home position, or where X and Y end their homing) and the
  probe's offsets; when the usual grid would put a pyramid under the toolhead or the probe there, it uses another
  symmetric grid (a slicer that centres the object keeps it in place). The page says where Z is homed.
* **«Home the printer» asks first** when homing could hit a marker: a pyramid under the toolhead or the probe at the
  homing point (take it off), a `[homing_override]` whose place cannot be known, or no `z_hop` with Z not homed (the
  nozzle may be low). *Checked: home* goes on. Blobs (0.6 mm) are no risk; a Z endstop at the top is never a risk.
* **The motors stay on during the calibration**: Klipper's idle timeout is made 1 hour long and put back at the end (save
  or start again), so the printer does not lose its homing halfway.
* Backend: `backend/homing_safety.py`; `/api/camera/calibration` has `homing`; `/home` answers 409 with `risks` unless
  `{"force": true}`.

## 1.29.0

**Camera calibration: the nozzle found by itself, the toolhead resized by dragging** (roadmap phase 6a, last part).

* **The nozzle found by itself**: tap the nozzle by hand at one point; then **Find the nozzle by itself at the other N
  points** goes to each, moves the toolhead to two places aside for a moment (what changed is where the toolhead is) and
  looks for the tip you tapped there (`backend/nozzle_finder.py`: template matching at several sizes inside that region).
  The points found are blue; **Use the N points found** keeps them and **Calculate** shows in red any that does not fit.
  One point at a time: **Go there and find the nozzle by itself** opens the magnified view on the proposal. The marker
  points (bed moving in Z) stay by hand.
* **Dots on the live picture**: each side of the toolhead, its **top (the height)** and the upper and lower edge of the
  gantry have a dot to drag; the size shows while dragging and the outline follows. Dots that would overlap are left out
  (their − and + stay); the gantry's sit on the side away from the toolhead.
* Backend: `/api/camera/calibration/find`, `/find-all` (`{"stop": true}`), `/accept`; the overlay has `handles`
  (`machine_masks.handles`: where each dot is and how far it moves per mm).

## 1.28.0

**How precise the monitor is, what weighs and where there is margin** (roadmap phase 6a, fourth part).

* **Precision of the AI** (Recordings): on the alarms you judged, how often the AI's response matched the real print: the pauses
  that were right, the problems it stopped, the false stops and the problems it missed by saying «continue». Alarms with no
  response of the AI (an error of the service) are counted apart. With fewer than 10 judged alarms it says the numbers are a
  first idea.
* **The minimum AI confidence, tried on your alarms**: a table shows what each value (50–95%) would have given — false stops
  and problems missed — with the one in use marked; when another value is better the page says so and, with enough alarms,
  offers to use it.
* **Measure and compare**: besides *Measure now*, the replay also runs without the G-code zone, without leaving out toolhead
  and gantry, less and more sensitive and with one more check in a row, and marks each one better, worse or the same as the
  settings in use: how much the G-code weighs against the real print, and whether the thresholds have margin. From the
  terminal: `klippeye replay --current --compare`.
* Backend: `GET /api/print/alerts/precision` (`backend/ai_precision.py`), `POST /api/recordings/measure {"compare": true}`.

## 1.27.0

**Any AI service, the model chosen from a list, one for the monitor and one for the logs** (roadmap phase 6a, third part).

* **More services**: Groq, Google Gemini, OpenAI, Anthropic (Claude), Mistral, OpenRouter, Meta Llama, Together, Fireworks and
  any other OpenAI-compatible server (a model on the home network: its address, a key only if it asks). One key per service,
  in one list (**Keys of the AI services**), each with a **Get a key** link to the page where the service gives it; only the
  last 4 characters are ever shown. Groq, Google Gemini and Mistral have a free plan: with Gemini the monitor has another free
  service when Groq answers 429.
* **The model from a list**: the models are read from the service with your key (kept 10 minutes) instead of typed; for the
  monitor the ones that see pictures come first, and a text-only model is flagged. *Another model* still takes a typed name;
  *Default* is a model KlippEye knows works.
* **Separate for the monitor and the logs**: Settings → AI monitor → *The AI service* chooses the monitor's service and model
  (also used by *Analyse the print*); the logs have their own, under the gear now next to **Error analysis and
  suggestions** in the System logs card, which opens the settings right there (also by itself when the key is missing).
  The free-text model of *Monitor thresholds* is replaced (a model chosen there before keeps working until one is chosen here).
* **Backend**: `backend/ai_services.py` (services, `ai.json` version 2 with `keys`, `logs`, `monitor`; the file of before
  is read as before), `GET /api/ai/models?provider=`, `/api/ai/config` takes `{key}`, `{logs}`, `{monitor}`, `{custom_base}`
  (the old `{api_key, provider}` still works). Anthropic gets no JSON mode or temperature (its OpenAI layer refuses them); a
  service that refuses the JSON mode is asked again without it.

## 1.26.2

* **Judging an older alarm no longer says "Not saved: no such alarm"**: the alert history keeps only its last 40 alarms, so
  the answer to an alarm that had already left it was refused. Now it is saved in the recording the alarm belongs to (the
  dashboard says which; without it the backend looks for it).

## 1.26.1

**Recordings: clearer answers, the alarm pictures kept, the AI's 429 explained.**

* **Correct result / Wrong result**: each alarm asks "AI response: «Pause». Does it match the real state of the print?", and
  each answer says the real state (*yes: the print really had a problem*, *no: the print was fine*; for a "continue": *yes: the
  print really was fine*, *no: the print had a problem the AI missed*). *Print OK / KO* was confusing for a "continue". An
  alarm the AI could not judge asks *There was a problem / No problem*.
* **The print first, the alarms one level down**: a recorded print shows its pictures and how it went; *Alarms of this print*
  (with how many are judged) opens the alarms. The *All the recordings* button is gone: the arrow of the menu (and the phone's
  back) goes alarms → print → list of recordings → AI monitor, instead of jumping to AI monitor.
* **Alarm pictures that stay**: the alert history keeps only its last 40 alarms with pictures, so older alarms of a recording
  lost theirs. Now the recording keeps its own copy (`alert-<id>.jpg`); alarms recorded before show the recorded frame of the
  alarm instead.
* **AI error 429** (the AI service refused: too many requests for its plan) is explained in words with the service's message;
  when the service asks to wait a few seconds (up to 30) the backend waits and asks once more, and it no longer resends at once
  with one picture (which got a second 429).

## 1.26.0

**Recordings you can judge at a glance** (roadmap phase 6a, second part).

* **The alarms are judged inside their print**: open a recorded print and its alarms are at the top, each with the picture the
  AI saw (tap to enlarge). The answers say what they mean: **Print OK** (a false alarm, the AI was wrong) and **Print KO** (a
  real problem, the AI was right). *See it among the pictures* jumps to the moment of the alarm in the print's pictures, which
  can be enlarged too. The phone's back goes from a print to the list.
* **The page in a clearer order**: the recorded prints first, then the measurement, then the settings. The alarms of prints that
  were not recorded are folded at the bottom.
* **Choose what to measure**: under *Prints to use* tick the recordings *Measure now* uses (a print with another camera or a
  test can be left out); the choice is remembered on the device. The backend accepts `{"ids": [...]}` and passes them to
  `replay.py --session`.

## 1.25.0

**The alarms of the AI monitor belong to one print, and you answer them** (roadmap phase 6a, first part).

* **The print card asks**: when the AI sees a problem, the card of the print in progress shows what it saw (with the picture)
  and three answers: **Real problem**, **False alarm**, **Ignore**. "False alarm" and "Ignore" put the AI badge back to green
  until the next alarm and the question goes; "Real problem" stays, reminding you to pause or cancel. "Real problem" and "False
  alarm" also label the alarm in the history and the recording, the data *Measure now* uses.
* **One print at a time**: the backend closes the alarm when a print starts and when it ends, so the badge and the verdict never
  carry over to the next print (before, the Config page and the badge stayed amber or red). The dashboard no longer keeps an old
  verdict in the browser.
* **The AI badge opens the panel**: the badge in the top bar is always there (grey with no print) and a tap opens the AI
  monitoring panel, with a button to its settings. The *Automatic AI monitoring* card left the Config page (and the desktop
  System page; the desktop strip opens the panel too).
* **Pictures to enlarge**: the AI monitor's pictures (the alarm in the print card and in the panel) open over the whole screen,
  fit or at their real size; the phone's back closes them.

## 1.24.0

**Sturdier app and menu** (roadmap phase 5f; Android app 1.4.0).

* **The app has no addresses of its own any more**: the first time it asks for the Raspberry's address, with an explanation
  (before, it tried the maintainer's). The external address (ZeroTier, VPN) is optional. Before showing *Retry / Addresses* it
  tries two rounds, local and external in turn, giving each 2.5 s.
* **Links outside the app**: websites, stores and `ntfy://` open in the right Android app instead of replacing the dashboard;
  the store buttons and *Open in the ntfy app* are back in the app's Notifications page. App data is no longer in Android's
  backups.
* **One "back" everywhere**: the arrow of the menu goes back to the page it came from (Camera → Camera calibration → back =
  Camera), and the phone's back button (app 1.4.0) closes the guide or the open dialog, goes to the previous page of the menu or
  the previous step of the guided set-up, and only then leaves.
* **Fewer accidents in the menu**: the swipe that closes it is longer (110 px), must be quick and sideways, and never starts on a
  slider, a field or a picture; a slider touched away from its knob while scrolling keeps its value (the number field is there
  for exact values), and a vertical drag on a slider scrolls the page.
* **System page**: CPU and memory are read again every 5 seconds while it is open.

## 1.23.0

**Installing on any Raspberry, and the camera's snapshot.**

* **The installer installs what is missing** with `apt` (asking the password once): `python3-flask`, `python3-requests`,
  `python3-numpy`, `python3-opencv` (the AI monitor; `--no-ai` leaves it out) and `git`. `--no-packages` only says what is
  missing. Without flask, requests or numpy it stops before touching anything, with the command to type.
* **numpy is really needed**, and the installer said it was optional: since the camera calibration (1.13.0) the backend did not
  start without it. Now the backend starts anyway (the calibration says what to install), and the installer installs it.
* **Debian 11 "Bullseye"** (Raspberry Pi OS before 2023 and the images built on it): with its Flask 1.1 the downloads (configuration files,
  the Android app, logos, recording pictures) failed; now they work there too.
* **Snapshot address** (Settings → Camera → Snapshot), the single photo the AI monitor, the
  camera calibration and the recordings take (later also the timelapse). Empty = automatic from the camera's address
  (`/webcam/?action=snapshot`, which every crowsnest streamer answers; `/webcam2/webrtc` → `/webcam2/?action=snapshot`; the
  adaptive method's own address). **Import from the printer** takes the webcam's snapshot address too. **Try: take a photo** shows the photo
  exactly as the Raspberry gets it, or why there is none. Before, the backend always asked `/webcam/snapshot`, which mjpg-streamer
  does not have.
* Guides: what is needed and what KlippEye installs by itself, the install lines (also for a Raspberry without git), the options.

## 1.22.0

**Guided and universal** (roadmap phase 5e): a new user sets KlippEye up from the dashboard, step by step, with a guide at hand
on every page.

* **Guided set-up**: the first time the dashboard is opened on a new installation it opens by itself: welcome (and the language
  of the device), name and logo, camera (with a live preview), addresses, printer functions, notifications, AI monitor (key and
  camera calibration), password, and a last step that says what is done, what is to do and what is optional, each leading
  back to its step. Every step can be skipped, the whole guide too; it is repeated from **Settings → Guided set-up**, where it
  restarts from the step it was left at. Installations set up with an earlier release are not asked again.
* **"?" everywhere**: every settings page has a **?** in its title bar that opens a short guide of that page, with a drawing
  where it helps (where to tap the nozzle in the camera calibration, what the addresses are for, what the AI monitor watches, the
  Z-offset gap, how the notifications travel). The groups that need a word more have their own small **?**, which opens the
  guide at their part.
* **The settings menu in four groups**: *The printer* (Name and logo, Printer functions, Z-offset), *Camera and AI monitor*,
  *Phone and network* (Notifications, Addresses), *System* (Access, Updates, Language), with *Guided set-up* on top.
  "Printer" is now "Name and logo" (it was easy to mistake for "Printer functions"). Camera leads to the camera calibration;
  the AI monitor's automatic actions lead to the notifications.
* **No one else's addresses**: a new installation no longer starts with the maintainer's IP addresses. Not set, the camera (and
  the Android app) use the address the dashboard was opened at, which is right in most homes; the addresses are only needed with
  ZeroTier, Tailscale or a VPN.
* Guides: a *Quick start* at the top (install, open, follow the guided set-up: about 15 minutes) and chapter 3 rewritten for the
  new menu. The end-to-end test checks a clean installation by a user other than `pi`.

## 1.21.0

**The KlippEye app receives the notifications by itself** (roadmap phase 5d, Android app 1.3.0). No ntfy app, no account, no
key: open the app, follow the guided procedure, done.

* **Settings → Notifications → This phone** (in the app): five guided steps (allow the notifications, make the private address,
  receive on this phone, let KlippEye stay awake, check that it arrives). The page confirms by itself when the test notification
  reaches the phone. The first time the app opens it asks whether to set them up. *Do not receive on this phone* turns them off
  on that phone only.
* The app listens to the private ntfy topic itself, also when closed and after the phone restarts (a small fixed notification
  "KlippEye in ascolto", which can be hidden), and catches up with the messages missed while offline. The dashboard keeps the app
  in step with the Raspberry (a new address, ntfy turned off) every time it is opened.
* **Firebase is only for the installation where its key is**: the app no longer has a Firebase topic built in (the one of the
  apps up to 1.2.0 was public in the repository, so anyone installing the published app could receive those notifications). The
  app takes the topic from its Raspberry, which gives it only when it has the Firebase key, and replaces the old public topic with
  a secret one the first time. The guides no longer explain Firebase; the maintainer's notes are in `android/README.md`.
* Phones without the KlippEye app (iPhone, or the ntfy app by choice) keep the QR-code procedure, under *Other phones*.
* Every pull request now compiles the Android app (before, only the merge did).

## 1.20.0

**Notifications without a Firebase of your own** (roadmap phase 5c). Until now push notifications needed your own Firebase
project and your own build of the app. Now they work with the free **ntfy** app, set up from the dashboard in a minute.

* **Settings → Notifications → Where they arrive**: *Turn on notifications with ntfy* makes a private random topic for this
  printer; install ntfy (Google Play, F-Droid, App Store), **scan the QR code** (or tap *Open in the ntfy app* on the phone, or
  type server and topic by hand), then **Send a test notification**: the page says, per channel, whether it went out and why not.
  *New address* makes another topic; *Turn ntfy off* keeps it for next time; an **ntfy server of your own** (with an optional
  token) can be used instead of ntfy.sh. Tapping a notification opens the dashboard.
* **Interchangeable channels**: the notification service sends through every channel set up (ntfy, Firebase, or both). A
  channel that fails is retried on its own, without sending again through the one that worked. Changes made in the dashboard
  are picked up without a restart. Firebase keeps working as before.
* **The notification service always runs** (new installations, and every run of `install.sh`): with no channel it sends
  nothing but still does the automatic pause / cancel of the AI monitor. `notifier.json` is no longer needed to start. When the
  service has not shown up, the page shows the command that installs it.
* `klippeye notify check` reports the channels and whether the ntfy server is reached; `klippeye notify test` tests every channel.
* The guide (chapter 6) explains the new way step by step.

## 1.19.0

**The AI monitor, in one place and without contradictions.** A review of everything the AI monitor does, after a real failure
was seen by the AI and still not reported.

* **One menu entry**: *Settings → AI monitor* is the only entry; *Camera calibration*, *Monitor thresholds* and *Recordings*
  are pages inside it (Back returns to it). The page says, top to bottom: monitor on, **how it looks at the print** (the whole bed
  outside the parts, or only the outer band of a rectangle when the camera is not calibrated), **what happens when it sees a
  problem**, and **the AI service** (key, earlier picture, model). The AI key can now be entered, changed and deleted here
  (it was only in the logs page, and deleting it did not work).
* **One confidence threshold**: there were two ("Minimum AI confidence" in the thresholds, used by the backend, and "Minimum AI
  confidence" in the AI monitor, used by the notification service). A value of 100% in the first one turned the AI's "pause"
  on a detached part into "continue". Now there is one, on the AI monitor page, from 30% to 95% (70% usual, a warning above
  85%); the old second one is ignored. A value of 100% saved before is replaced by 70%.
* **A downgraded verdict is no longer green**: when the AI proposed to pause or cancel and the threshold made it "continue", the
  alarm (Recordings) and the AI card say "Pause proposed, under the threshold" in orange, with the highest confidence.
* **The rectangle only when it is used**: the watched area and the outer band are shown in *Monitor thresholds* under
  "Without camera calibration", greyed out with an explanation while the camera is calibrated (the whole bed is watched).
  The switches of the masks and of the whole-bed watching moved to *Camera calibration*. "Ignore passing movements" (the old
  detection, which ignored masks and zone) is no longer offered.
* **The AI is waited for, not skipped**: an alarm that came while the AI was resting between two analyses was written as
  "skipped" and the monitor then rested its own pause on top, so a real failure could wait several minutes for its analysis.
  Now the monitor waits until the AI can look and checks again at once. Old "skipped" alarms are explained in plain words.
* **Checks in a row** says how much later each extra check makes the warning (at least the pause between two analyses).
* Recordings left open by a power cut are closed at the next start (they said "recording" for ever).

## 1.18.1

* **Measure now** no longer stops with an OpenCV error (`!buf.empty() in function 'imdecode_'`) when a recorded picture is
  empty or broken (it happens when the power goes while the picture is being written): such pictures are skipped and counted,
  and the result says how many.

## 1.18.0

**Printer functions (phase 5b of the roadmap).** The buttons that used the macros of one printer (PARK, WIPE, FILAMENT_LOAD,
FILAMENT_UNLOAD, luci_on / luci_off with the VAR_LUCI variable) now work on any printer, and say what they do.

* **Settings → Printer functions**, marked *To check* until confirmed: for park, wipe, load and unload the filament and the light,
  **Automatic** (the usual macro names found in Klipper), **Macro** (chosen from the printer's macros), **G-code** (written in the
  dashboard's editor), **Not used** (no button). The Control page shows only the buttons that do something.
* **Create a macro**: KlippEye proposes one (park, wipe, load, unload, light on / off), it opens in the editor and is saved into
  `klippeye_macros.cfg` (`backend/printer_macros.py`), included at the end of `printer.cfg` (with a backup); the page offers to
  restart Klipper (not while printing). Names that already exist in the configuration are refused.
* **The light switch reads the real output**: an `[output_pin]` value, a `[led]`/`[neopixel]` colour, or a *klipper-led_effect*
  effect running on it. The switch is right whoever changes the light (another interface, a screen on the printer, the console, a macro). The light
  can also be switched directly on its output (SET_PIN, SET_LED, STOP_LED_EFFECTS), without macros.
* **Filament change notification on any printer**: from Klipper's filament sensors, from macros announced by a small wrapper in
  `klippeye_macros.cfg` (rename_existing: it writes "KlippEye: filament change" and runs the original), or from a console line
  chosen in the dashboard. Only macros Klipper has can be announced (a wrong one would stop Klipper from starting).
* The dashboard's editor can edit a text that is not a file (a G-code or a macro being prepared).
* API: `/api/printer-macros` (GET; `/template`, `/macro`, `/wraps`).

## 1.17.0

**Any user, any folders (phase 5a of the roadmap: KlippEye for everyone).** The first step to make KlippEye work on any
Klipper printer, not only on the one it was born on.

* **No fixed home folder**: the macro files, Shake&Tune's files and the logs were looked for in `/home/pi/...`. Now the
  folders are asked to Moonraker (`/server/files/roots`, `backend/printer_paths.py`): any user, several printers
  (`printer_1_data`...), the old `~/klipper_config` layout. Without Moonraker, the usual places in the user's home.
* The installer finds the printer's data folder the same way (`KLIPPEYE_PRINTER_DATA=...` still chooses it by hand).
* **Axis travel and maximum temperatures from Klipper**: the "go to position" of the movement card was limited to
  X 350, Y 350, Z 300 and the temperature dialogs to 300 / 120 °C. Now they come from `[stepper_x/y/z]` position_min/max and
  from `[extruder]` / `[heater_bed]` max_temp; the starting position is the centre of the bed.
* The logs page no longer shows a fixed folder or an old `rm` command.
* New test `tests/test_no_fixed_paths.py` (part of `tests/run_all.sh`): it fails if a fixed `/home/<user>` comes back in the
  program, its scripts, the app or the guides.

## 1.16.0

**The whole bed watched, except where the parts are (phase 4c of the roadmap).** The first prints with 1.15 had no false
alarms, but a big failure went unseen: the monitor counted only the outer band of the watched area, and the masks could hide
a failure under the toolhead.

* **Expected zone** (`backend/print_zone.py`): with a usable camera calibration the monitor knows where the objects of the
  print are, from Klipper's `exclude_object` (slicers with "Label objects") or, otherwise, from the G-code of the print
  (read once in the background, line by line: its extrusions grouped on a 5 mm grid, one outline per object). It then
  watches the whole volume above the bed and counts what changes **outside** the objects (with a 6 mm margin, up to the
  height being printed): spaghetti next to the part, a part torn off. The part growing does not count. Without a calibration
  or without objects: the outer band, as before. New switch *False alarms → Watch the whole bed, except where the parts are*
  (on). During a print the calibration page draws the expected zone in green.
* **Masks no longer hide a failure**: a point covered by the toolhead in one of the last checks counts as "not seen", not as
  "unchanged", so the toolhead passing over a failure does not reset its persistence: each point must be seen changed in
  the last 3 checks (persist_checks) in which it was visible, looking back at most twice as far.
* **Fast moves**: the position of the toolhead is now read right before and right after the picture, and its way between
  them is covered by a chain of small boxes (one every 20 mm) instead of one big rectangle: on a fast printer the mask no
  longer covers a large part of the bed. The gantry still covers the band it sweeps.
* The toolhead and gantry sizes can go down to their minimum (0 below the nozzle tip) instead of being refused.
* Recordings keep the objects of the print; `klippeye replay` uses them (`--set expected_zone=off` to compare) and
  *Measure now* says so.

## 1.15.0

**The toolhead and the gantry left out of the AI monitor (phase 4b of the roadmap).** The recordings showed that most false
alarms come from the toolhead and the gantry moving in front of the camera.

* **Machine masks** (`backend/machine_masks.py`): with a good camera calibration, at every check the monitor knows where the
  toolhead and the gantry are (Klipper's live position just before and just after the picture, and the way
  between them) and leaves those parts of the picture out: out of the comparison, out of the background (each background picture
  keeps its own mask; the background is the median of the pictures that saw each point free) and out of the "the whole
  picture changed" check. Never half masks: without a calibration, or when the camera has moved, the monitor works as before.
  New switch *Monitor thresholds → False alarms → Leave out the toolhead and the gantry* (on).
* **Shape of the toolhead and of the gantry**, adjusted on the live picture (*Camera calibration*, after saving): left, right,
  front, back, above and below the nozzle for the toolhead; where the bar starts behind the nozzle, its depth and its lower
  and upper edges for the gantry (a bar across the whole X travel, drawn in ten pieces so that it follows the fisheye
  bending). Kept in `machine_shape.json`, also when the camera is calibrated again. `POST /api/camera/shape`.
* **Clearer calibration**: a small drawing and plain words at every point say what to tap (the lowest point of the nozzle,
  not the marker under it; the top tip of the marker); the steps of a point are explained above the list; the guide has a
  table of what to tap. The toolhead size is no longer asked at the start (the shape is adjusted after saving).
* **Replay with the masks**: `klippeye replay` leaves the toolhead and the gantry out on the recorded pictures that have the
  toolhead position, like the live monitor; `--set machine_masks=off` to compare. *Recordings → Measure now* says whether
  they were used. The recordings keep the position after the picture too (`live2`).

## 1.14.0

**Printed markers for the camera calibration.** The blobs of 1.13.0 were too small and left strings between them.

* **Print the markers (recommended)**: for printers where Z moves the bed, *Camera calibration* offers an STL with six
  small pyramids (16 mm wide, 10 mm tall) placed for your bed (`/api/camera/markers.stl`). You slice it with your own
  settings and print it; then you choose the G-code you printed and KlippEye reads from it where the pyramids are and how
  tall they came out (`backend/camera_markers.py`: the extrusions above the first millimetre, in six groups; skirt, brim
  and purge lines do not count). The tips of the pyramids are the points you tap with the bed lowered.
* **Quick blobs**, reworked: you choose the nozzle and bed temperatures; each blob is a 7 mm disc (a spiral, two layers);
  retraction and a Z hop between them, so no strings.
* The nozzle points of the calibration are taken just above the markers, and the printer never moves across the bed
  lower than the tallest marker.
* API: `POST /api/camera/calibration/markers {file}`, `GET /api/camera/gcode-files`, `GET /api/camera/markers.stl`;
  `POST /api/camera/calibration/marks` takes `{nozzle, bed}`.

## 1.13.0

**Camera calibration (phase 4a of the roadmap).** The first step of a monitor that knows where the toolhead is.

* **Settings → Camera calibration**: the printer goes to 12 points and you tap the nozzle tip (then again in a magnified
  view); KlippEye finds the camera (position, direction, focal length, lens bending: fisheye or ordinary,
  `backend/camera_model.py`) and says the average error in pixels and which points to redo. For printers where Z moves
  the bed (VzBot, Trident, V-Core) the nozzle alone stays at one height for the camera, so the printer first leaves six
  small blobs of filament on the bed and you tap them with the bed lowered.
* **Live check**: the toolhead outline, the nozzle and the bed are drawn over the live picture while you move the toolhead.
* **Has the camera moved?** The picture is compared with the one taken at calibration every ten minutes
  (`backend/camera_watch.py`, image features and RANSAC: the toolhead and the part do not count). If the camera moved, the
  page and the menu say so and the calibration is not used until it is done again (never half masks).
* The recordings now keep the real toolhead position (`motion_report.live_position`) with each picture, for the masks of
  the next release.
* API: `/api/camera/calibration` (options, home, goto, jog, marks, point, forget, fit, save, reset, delete),
  `/api/camera/overlay`, `/api/camera/check`.

## 1.12.0

**Measuring the AI monitor (phase 3 of the roadmap).** Until now nobody knew how many of the monitor's alarms are false:
this release records the prints and counts.

* **Recordings**: *Settings → Recordings → Record the prints* (off by default). During every print the backend keeps the
  pictures the monitor looked at (540x360, about 150 MB for four hours) with time, layer, toolhead position, progress, score
  and alarms, one folder per print in `~/printer_data/klippeye/recordings/`, plus the live alarms, the AI verdicts and the
  thresholds in use. A space limit (2 GB by default) deletes the oldest prints; with less than 1 GB free nothing is recorded.
* **Marking**: each alarm of the monitor can be marked *False alarm* or *Real problem*; each recorded print *It went fine*
  or *It failed from here* (on the picture where the problem starts), in a picture viewer that jumps from alarm to alarm.
* **Replay**: `klippeye replay` (and *Measure now* in the dashboard) runs the monitor again on the recordings and prints a
  table: alarms per hour, how many were false, which failures were caught and after how long. `--current` uses the
  thresholds in use now, `--set key=value` tries others. The AI is never called by the replay.
* **Monitor load**: the time of one check and the backend's CPU over the last minute, in the page, the recording and
  `klippeye diagnose`.
* The judging part of the monitor moved to `backend/monitor_core.py`, shared by the backend and the replay so that they
  always decide the same way (no change in behaviour: the tests that compare it with the original VzBot detector pass).
* `/api/recordings` (list, one recording, its pictures, label, delete, measure) and `/api/print/alerts/<id>/label`.

## 1.11.0

**The VzBot leftovers are gone.** Until release 1.0.x the project was called VzBot; releases 1.1.0 to 1.10.0 carried what
those installs needed to move to KlippEye. That move is done, so this release removes it:

* the folders `brain/` and `dashboard/`, `notifier/vzbot_notifier.py`, the `vzbot` and `vzbot-notifier` services and
  commands, and `scripts/passa-a-klippeye.sh` with the *Move to KlippEye* block of the dashboard (`/api/migrate/...`);
* the old names in the backend (`VZBOT_DATA`, `~/printer_data/vzbot`, `/app/VzBot.apk`, the `vzbot` update manager entry),
  in the dashboard (the `VzBotApp` bridge of the old Android app, the `vzbot_dashboard` settings namespace) and in the
  notifier (notifier 1.5);
* `scripts/install.sh` no longer looks for VzBot services, data or notification files; `--undo` now simply takes KlippEye
  off (services, commands, update manager entry).

* `scripts/install.sh` no longer asks for `flask-cors`: the backend has not needed it since 1.2.0 (found by the new
  end-to-end test).
* **End-to-end test published**: `tests/e2e/` installs and updates KlippEye on a simulated Raspberry with a real Moonraker
  and a local "GitHub" (install, update, rollback, recover, update channel, undo, power cuts, the Android app, the real
  dashboard in Chromium). It runs on GitHub too (*End-to-end* workflow); see [tests/e2e/README.md](tests/e2e/README.md).

An AI key or a calibration choice still in the home folder from before release 1.0 is copied once into the data folder.
The **VzBot** printer logo stays: it is the printer's brand. An install still on VzBot moves with release 1.10.0 first.

## 1.10.0

**Stable releases.**

* **Update channel**: *Settings → Updates → Update channel*. **Stable releases** (the default for new installs) installs only the
  releases tagged on GitHub once all their tests passed; **Every change** (`dev`, what every install used so far) installs
  each change as soon as it is on GitHub. The dashboard changes the `channel:` line of `[update_manager klippeye]` in
  `moonraker.conf` through Moonraker (with a backup copy in the data folder) and restarts Moonraker; refused while printing.
* `scripts/install.sh` writes `channel: stable` for a new entry; `--channel=dev` / `--channel=stable` changes an existing one.
* **Release workflow** (`.github/workflows/release.yml`, `ci/release.py`): when the tests pass on `main` it tags `vX.Y.Z`
  from `VERSION` and publishes a GitHub release with the CHANGELOG section. A release with a new Android app waits for the
  app to be built.
* The dashboard's "Release X available" reads the version of the release tag on the stable channel.

## 1.9.0

* **Diagnostic report**: `klippeye diagnose` (add `--save` to write it to a file) and *Settings → Updates → Diagnostics →
  Download a diagnostic report* collect release, git state, system, services, backend, Moonraker and its update manager,
  dashboard settings, the data folder (names and sizes only), self-repair and the last log lines, in one text to share when
  asking for help. Keys, password and tokens are never read or are hidden.
* **The dashboard opens faster**: the backend sends the page compressed (gzip, about a quarter of the size) with an ETag,
  so an unchanged page is not downloaded again.
* A leftover Italian message of the AI key form is translated.

## 1.8.1

* **English guide**: [docs/GUIDE.md](docs/GUIDE.md), written for anyone installing KlippEye on their own printer (install,
  first settings, updates, AI monitor, Android app and notifications, password, power cuts, troubleshooting, building your
  own app, moving from VzBot). [docs/GUIDA.md](docs/GUIDA.md) is now its Italian translation.
* The dashboard points to the guide of its own language; `logos/README.md` in English.

## 1.8.0

**Installer and terminal commands in English.**

* `scripts/install.sh` speaks English; its options are `--undo`, `--no-moonraker` and `--help` (the Italian
  `--annulla`, `--senza-moonraker` and `--aiuto` still work). `klippeye undo-install` uses `--undo`.
* The service templates in `systemd/` are in English (placeholders `@USER@`, `@CODE@`, `@DATA@`); services written by
  older releases are recognised and rewritten the next time the installer runs.
* The move from VzBot (`scripts/passa-a-klippeye.sh`, kept under its old name) and the old `vzbot` commands speak English.

## 1.7.0

**The backend speaks English** (and Italian where people read it).

* Messages for people (AI key, log analysis, the move from VzBot, the Android app offer, the page shown while the
  dashboard is being repaired) are in English and translated into the language of the dashboard that asked for them.
* The AI monitor's status line is in English and shown translated by the dashboard.
* The backend's log, comments and code descriptions are in English.

## 1.6.0

**The AI speaks your language.**

* The AI monitor's request is written in English and asks the AI to write what it sees (observation, notes, summary)
  in the language of the notifications (*Settings → Notifications*). The analyses started from the dashboard (print
  picture, logs) answer in the language of the dashboard on that device.
* The AI's advice is now `CONTINUE` / `PAUSE` / `CANCEL`; the dashboard shows it in its own language (`CONTINUA` /
  `PAUSA` / `CANCELLA` in Italian). Answers and alerts written the Italian way by older releases are still understood,
  also by the notification service (1.4).
* The prompts no longer name a specific printer: they work for any Klipper printer.
* The backend translates its own messages with the dashboard's dictionaries (`bt()`, checked by `frontend/tools/i18n.py check`).

## 1.5.0

**Notifications in your language.**

* The push notifications are in English or Italian: **Settings → Notifications → Language of the notifications**, one
  choice for every phone (the dashboard's own language stays per device). The list of notifications in that page shows
  the texts exactly as the phones will get them.
* Existing installs keep Italian notifications: the first time a dashboard of this release opens, it saves its own
  language as the notifications' language. Until then (or without any dashboard) the notifications are in English, or in
  the language written as `"language": "it"` in `notifier.json`. Texts written in `notifier.json` (`"messages"`) still win.
* The notification service (`klippeye-notifier`, 1.3) writes its log and its `--check` / `--test` answers in English.

## 1.4.0

**The dashboard speaks English and Italian.**

* Every text of the dashboard is now written in English and translated: Italian is the first translation
  (`frontend/src/i18n/it.json`). The page follows the language of the device (an Italian phone gets Italian, any other
  language gets English) and **Settings → Language** lets you choose on each device (*Automatic*, *English*, *Italiano*).
  The choice stays on that device only; changing it reloads the page.
* Dates, times and numbers follow the chosen language too.
* The names and explanations of the AI monitor thresholds come from the backend in English and are shown in the page's
  language; the backend's error messages for the thresholds are in English.
* For translators: texts are marked with `tx("English text")` in `frontend/src/app`; `python3 frontend/tools/i18n.py check`
  (also run by the tests) fails when a text has no translation. A new language is one more `src/i18n/<code>.json` file
  plus one line in `I18N_LANGUAGES` (`src/app/02-i18n.js`).
* Still in Italian, to be translated next: the push notifications, the AI analysis texts and the messages of the move from VzBot.

## 1.3.0

English names on the Raspberry (first step of the move to English; the dashboard text comes next):

* **`klippeye` commands in English**: `status`, `version`, `log [notifier]`, `restart [backend|notifier|all]`, `repair [log]`,
  `update [--force]`, `notify test|check`, `undo-install`, `help`. The Italian names (`stato`, `riavvia`, `aggiorna`, `ripara`,
  `notifiche prova`, `annulla`...) still work. `klippeye-notifiche` accepts `test | check | status | log | restart | uninstall` too.
* **Self-repair** is now `scripts/repair.sh` (`--quiet`, `--enable-at-start`); `scripts/ripara.sh` stays as a wrapper for the services
  installed by older releases. Its files are `repair.log`, `repair.json` and the opt-out `no-repair`.
* **Data folder, English names**: `monitor.json` (AI monitor thresholds, was `brain.json`), `alerts/history.jsonl` and pictures
  `*-now.jpg` / `*-before.jpg` (was `allarmi/storico.jsonl`, `-adesso`, `-prima`), damaged copies `*.damaged-<time>`.
  **Existing files are renamed automatically** at the first start, nothing is lost; old alert entries are read with the new keys
  (`outcome`, `observation`, `with_reference`, `filter`, `original_action`).
* `apk/versione.json` is now `apk/version.json`.
* `install.sh` removes both the old (`ripara.conf`) and the new (`repair.conf`) self-repair drop-in when it rewrites the service.

## Repository changes after 1.2.0

Almost only the repository; on the Raspberry the only change is a minimum space between the printer name and the round
buttons of the top bar (on 360-pixel phones they could touch).

* **License: GNU GPL v3.0** (`LICENSE`), the same as Klipper and Moonraker; third-party components in `THIRD_PARTY_NOTICES.md`.
* **Dashboard sources** are now in the repository (`frontend/src`, `frontend/build.py`): the published `frontend/klippeye_frontend.html`
  is rebuilt from them and the tests check it is identical.
* **Automatic tests** in `tests/` (backend, notifier, app build steps, dashboard in the browser) and a GitHub workflow that runs
  them on every pull request (`.github/workflows/tests.yml`). Run them locally with `bash tests/run_all.sh`.
* `SECURITY.md`, `CONTRIBUTING.md`, issue and pull-request templates; `README.md` in English.
* From now on code, commands, file names, commit messages and documentation are written in English; the existing Italian
  parts will be translated step by step (the dashboard will get English and Italian).

## 1.2.0

* **Password facoltativa** (*Impostazioni → Accesso*): spenta di serie, quindi tutto funziona come prima finché non la attivi. Con la password attiva ogni dispositivo
  (browser o app) la chiede una volta e la ricorda per 6 mesi; senza accesso il backend non apre niente: dashboard, camera, comandi, file, log e il ponte verso Moonraker.
  Dal menu: attivarla, cambiarla, toglierla, far uscire gli altri dispositivi, uscire da questo. Dal Raspberry: `klippeye password` (set), `klippeye password remove`
  (password dimenticata), `klippeye password status`, `klippeye password logout-all`. Non viene mai salvata la password, solo il suo «hash» con sale in
  `~/printer_data/klippeye/access.json` (permessi 600). Dopo 5 tentativi sbagliati dallo stesso indirizzo bisogna aspettare (da 2 secondi a 5 minuti).
* **Controlli di rete, sempre attivi** (anche senza password): il backend risponde solo se lo chiami con un indirizzo IP, il nome del Raspberry o un nome della rete
  di casa (`.local`, `.lan`…), e rifiuta i comandi che arrivano da pagine di altri siti. Niente più CORS «aperto a tutti». Per un nome tuo (es. un dominio):
  `klippeye access host-add NOME`; per tornare al comportamento di prima: `klippeye access network-checks off`.
* **I servizi del Raspberry** (notifiche, comando `klippeye`) si presentano al backend con un gettone interno (`internal.token`, permessi 600): le notifiche
  dell'IA funzionano anche con la password attiva.
* **Permessi dei segreti**: all'avvio il backend riporta a 600 `ai.json`, `service-account.json`, `notifier.json`, `access.json` e alla cartella dati 700
  se qualcuno li ha copiati a mano con permessi larghi (lo scrive nel log).
* La chiave dell'IA nella dashboard si vede solo nelle ultime 4 lettere (prima anche le prime 8).
* **App Android 1.2.0**: i download (log, file, immagini) mandano il cookie di accesso; il cookie resta salvato anche se Android chiude l'app.
* Nomi tecnici nuovi in inglese, in vista della distribuzione: file `access.json` e `internal.token`, pagina `/login`, comandi `klippeye password set|remove|status|logout-all`
  e `klippeye access host-add|host-remove|network-checks|status`. La pagina di accesso e i messaggi di rifiuto sono in inglese, o in italiano se il dispositivo è in italiano.
* `flask_cors` non serve più (resta facoltativo, solo per sviluppo con `KLIPPEYE_CORS`).

## 1.1.1

* **Monitor IA con meno falsi allarmi**: il confronto non usa più solo la foto precedente ma uno sfondo calcolato su più foto (la mediana di 7 foto, coperte per circa un minuto), perciò
  la testina e i passaggi veloci spariscono dallo sfondo; ignora i cambi di luce (se più del 30% dell'immagine cambia di colpo, quel controllo non conta) e normalizza la luminosità;
  un cambiamento conta solo se **resta** per alcuni controlli di fila; all'IA online va anche la foto di riferimento (prima) con un testo neutro; se l'IA non è abbastanza sicura
  (fiducia sotto il 70%) il problema non viene segnalato. Nuovo **storico degli allarmi** con le immagini in `~/printer_data/klippeye/allarmi/`
  (`/api/print/alerts/history`). Tutte le soglie si regolano da *Impostazioni → Monitor IA*; «Ignora i movimenti passeggeri» spento riporta il comportamento di prima.
* Corretto: dopo «spegni e riaccendi» il monitor poteva avere per qualche secondo due cicli di controllo insieme; ora il vecchio ciclo si ferma subito.
* App Android: invariata (1.1.0).

## 1.1.0

* **Riparazione automatica dopo un blackout**: se la corrente salta e un file del programma resta vuoto o a metà (dashboard bianca, servizio che non parte), a ogni avvio
  `scripts/ripara.sh` confronta i file con la copia buona che git ha sul Raspberry (niente internet) e rimette a posto solo quelli rovinati o spariti, toglie anche il blocco di git
  rimasto. Parte prima del servizio (`ExecStartPre`), all'avvio del backend e quando la pagina risulta vuota/troncata (che mostra intanto una pagina d'emergenza 503 che si ricarica
  da sola). Il servizio già installato riceve la riga da solo (integrazione `klippeye.service.d/ripara.conf`) se il sistema lo permette senza password; `install.sh` la rende definitiva.
  Non tocca dati e impostazioni; si spegne con un file vuoto `~/printer_data/klippeye/non-riparare`. Nuovo comando `klippeye ripara [log]`, registro `riparazioni.log`, campo `repair` in `/api/version`.
  Guida: parte G.
**Il progetto si chiama KlippEye** (prima VzBot), in tutto: cartelle, file, servizi, comandi, dashboard e app.

* **Passaggio con un tasto**: chi ha VzBot 1.0.x aggiorna come sempre, poi in *Impostazioni → Aggiornamenti* compare **Passa a KlippEye** (o da terminale:
  `bash ~/vzbot/scripts/passa-a-klippeye.sh`). In 6 passi, con ripristino automatico se qualcosa non va: copia i dati (`~/printer_data/vzbot` → `klippeye`, gli originali
  restano), sposta il programma da `~/vzbot` a `~/klippeye`, installa i servizi `klippeye` e `klippeye-notifier`, aggiorna la voce di Moonraker (`[update_manager klippeye]`
  e `moonraker.asvc`), toglie i servizi e i comandi vecchi (con copia di sicurezza) e controlla che il backend risponda.
* **Nuovi nomi** — cartelle: `backend/` (era `brain/`), `frontend/` (era `dashboard/`), `logos/`; file: `klippeye_backend.py`, `klippeye_frontend.html`, `klippeye_notifier.py`;
  servizi: `klippeye`, `klippeye-notifier`; comandi: `klippeye`, `klippeye-notifiche`; cartella dati `~/printer_data/klippeye`; variabili `KLIPPEYE_*`; segreto GitHub `KLIPPEYE_CHIAVE_PASSWORD`
  (il vecchio `VZBOT_CHIAVE_PASSWORD` vale ancora). In codice e nomi di file i nomi sono in minuscolo (`klippeye`), nei testi `KlippEye`.
  I file vecchi (`brain/vzbot_brain.py`, `notifier/vzbot_notifier.py`, `scripts/vzbot*`) restano come rimandi ai nuovi finché serve il passaggio: dopo si possono cancellare.
* **Stampante: nome e logo** (*Impostazioni → Stampante*): scegli il logo della barra in alto tra **KlippEye** (predefinito), **VzBot**, **Voron** e **RatRig** e, se vuoi, un nome tuo
  (per esempio `VzBot.287`). Cambiano anche il **titolo e l'icona della scheda del browser**. La scelta è nelle impostazioni condivise, uguale su ogni dispositivo.
  I loghi di Voron e RatRig vanno messi (file ufficiali) nella cartella `logos/` del repository: vedi `logos/README.md`.
* **App Android 1.1.0 con nome interno nuovo**: `com.klippeye.app` (era `com.vzbot.dashboard`), ponte `KlippEyeApp`. Si installa accanto alla vecchia, poi si disinstalla quella; la dashboard
  dentro la vecchia app propone *Installa la nuova app KlippEye*. Serve registrare l'app nuova in Firebase e aggiornare il segreto `GOOGLE_SERVICES_JSON` (guida, parte P5).
  L'argomento delle notifiche non cambia. La chiave di firma nuova è `android/chiave/klippeye.p12`.
* Le impostazioni condivise stanno ora in `klippeye` nel database di Moonraker (le vecchie, `vzbot_dashboard`, si leggono ancora la prima volta); le preferenze del browser (`vz_*`) diventano `ke_*` da sole.
* Nelle schermate «Brain» è diventato «backend».
* **Finestra dei parametri delle macro**: il testo dei pulsanti (per esempio «Esegui Axes shaper calibration») va a capo e si rimpicciolisce da solo, in base alla lunghezza e alla larghezza
  del pulsante (cioè dello schermo), invece di essere tagliato; un titolo lungo va a capo e non spinge più fuori la X di chiusura.
* **Console**: il tasto di invio ha l'icona dell'aeroplanino pieno, come quello di WhatsApp (telefono e PC).
* La calibrazione scelta (prima in `printer_data/config/vzbot_calibration_selected.json`, che nessuna macro usa) ora sta nella cartella dati come `calibration_selected.json`; il file vecchio, se c'è, si legge ancora e non si perde niente.

## 1.0.1

Nuovo logo e nuovi colori: **KlippEye**.

* **Logo KlippEye** (la «lente stampata»: strati viola che formano un occhio, con l'ugello sopra e la pupilla al centro) al posto di quello di VzBot:
  nella barra in alto, nel menu delle impostazioni, nell'icona della scheda del browser e nella schermata «aggiungi alla home».
* **Barra in alto**: la scritta *VzBot.287* diventa **KlippEye** (*Klipp* bianco, *Eye* viola). Il font della scritta (Outfit, 1 KB) è dentro la pagina: funziona anche senza internet.
* **Colori della dashboard**: l'accento non è più l'azzurro di One UI ma il **viola chiaro del logo** (`#b79cff`): tasto di homing, tasti di conferma, barre di avanzamento e
  cursori, interruttori e caselle spuntate, evidenziazione dei tasti della barra in basso, schede e file selezionati. I tasti pieni hanno il testo scuro (si leggeva male il bianco sul viola chiaro).
  Lo **sfondo** è il viola scuro del riquadro del logo che sfuma verso il nero. I file di codice (`.py`, `.sh`…) passano dal viola all'azzurro per restare distinguibili dai file di configurazione.
* Sui telefoni larghi 341-374 px (per esempio 360) il logo ora si vede anche nella barra in alto.
* **App Android 1.0.1**: icona con il logo sul riquadro viola scuro (come fondo dell'icona), icona delle notifiche e splash nuove, colore d'accento viola.
  GitHub costruisce l'app da solo perché `android/VERSION` è già alzato; poi, nell'app, **Aggiorna l'app**.
* Restano per ora i nomi «VzBot» (titolo della scheda, servizi, cartelle, nome dell'app): il cambio di nome completo a KlippEye è un lavoro a parte.

## 1.0.0

Prima release "a contenitore": programma e dati separati, aggiornamento dalla dashboard.

* **Aggiornamenti dalla dashboard** (Impostazioni → Aggiornamenti): release installata, controllo di GitHub, "Aggiorna VzBot",
  "Torna alla versione precedente", "Ripristina i file del programma" e riavvio del Brain e delle notifiche. Usa l'update manager
  di Moonraker, quindi funziona anche dalle altre interfacce della stampante.
* **Soglie del monitor IA** (Impostazioni → Soglie del monitor): sensibilità, area controllata (con anteprima sulla foto della
  camera), pause, attese e modello dell'IA si cambiano dalla dashboard, valgono subito e restano sul Raspberry. Il Brain descrive
  da sé le proprie impostazioni: una nuova soglia compare nel menu senza aggiornare la dashboard.
* **Disposizione nuova dei file**: programma in `~/vzbot` (un repository git), dati in `~/printer_data/vzbot`, servizi `vzbot` e
  `vzbot-notifier` avviati a ogni accensione, comandi `vzbot` e `vzbot-notifiche`.
* **`scripts/install.sh`**: si lancia una volta, sposta senza cancellare quello che c'era (chiave dell'IA, notifiche), collega
  Moonraker e, se il Brain nuovo non parte, rimette a posto il servizio di prima. `--annulla` torna a com'era.
* Il Brain ha una pagina `/api/version` (release, commit, da quanto è acceso) e `/api/brain/config` (le soglie).
* Il servizio delle notifiche si ricarica da solo quando un aggiornamento ne sostituisce il file.
* **App Android 1.0.0** (la numerazione dell'app riparte da qui: prima era «mk218», `android/VERSION`): il progetto Android sta nel repository (`android/`);
  GitHub costruisce e firma l'APK (`.github/workflows/app.yml`, passi in `ci/app_ci.py`) e lo salva in `apk/`; il Brain lo offre
  (`/api/app/version`, `/app/VzBot.apk`, solo se grandezza e impronta coincidono con `apk/versione.json`); la dashboard ha il blocco **App Android**
  in Impostazioni → Aggiornamenti, e dentro l'app c'è **Aggiorna l'app** (scarica, controlla l'impronta, apre l'installazione di Android).
  Il ponte dell'app (`VzBotApp/5`) ha `appInfo` e `updateApp`. La firma è la stessa a ogni versione (`android/chiave/vzbot.p12`, cifrata con un segreto di GitHub):
  chi ha l'app installata da Android Studio deve disinstallarla una volta, perché la firma è diversa.
