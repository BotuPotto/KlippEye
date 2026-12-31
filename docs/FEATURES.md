# The dashboard, page by page

This is the reference for what you see in the dashboard: every card, what its buttons do and the settings behind it. To
install KlippEye and set it up, start from the [user guide](GUIDE.md). *In italiano: [FUNZIONI.md](FUNZIONI.md).*

On a phone the pages are at the bottom of the screen: **Home**, **Control**, **Files**, **Config**,
**System**. Swipe sideways on a page to go to the next or the previous one. On a computer the same cards are arranged on
wider pages, with tabs at the top: **Device**, **Calibration**,
**Files**, **Config**, **System**. Below, each card says where to find it on both.

You can move, hide and fold the cards: see [Cards](#cards-and-the-order-of-the-pages).

<p align="center"><img src="images/desktop-en.jpg" alt="The dashboard on a computer during a print (demo data)" width="900"></p>

**Contents**

- [The top bar](#the-top-bar)
- [Printing](#printing): the print card, before a print, excluding an object, pausing at a layer, the G-code viewer, how did the print go
- [Camera](#camera)
- [Temperatures, fans and devices](#temperatures-fans-and-devices)
- [Moving and calibrating](#moving-and-calibrating): moves, Z-offset, leveling, bed mesh, input shaper, endstops
- [Extruder, tune and spools](#extruder-tune-and-spools)
- [Macros and console](#macros-and-console)
- [Files](#files): print files, queue, scheduled prints, history, maintenance, timelapse
- [Configuration files and the editor](#configuration-files-and-the-editor)
- [System](#system)
- [Settings](#settings)

## The top bar

- **The printer's name** (with the arrow): with more than one printer, a tap lists them and switches between them.
- **AI**: the state of the AI monitor. Grey with no print, green when all is well, amber or red with an alarm. A tap opens
  the AI monitoring panel, with the last picture and the last verdict. When the Raspberry watches it shows the local
  model's and OpenCV's scores (the last and the highest of the print); when the online AI watches, its last answer, how
  many times it looked and which service it is.
- **The state of the printer**: printing, paused, ready, error.
- **⏻ (power)**: restart Klipper (normal or firmware restart), restart, start or stop the services Moonraker manages
  (klipper, moonraker, crowsnest…), restart or shut down the Raspberry. It asks first while a print runs, and always before
  shutting down the Raspberry.
- **Save** (the disk): sends `SAVE_CONFIG`, which writes the pending changes (a new Z-offset, a bed mesh…) into
  `printer.cfg` and restarts Klipper. It asks first.
- **The red button**: emergency stop. Klipper stops at once and must be restarted.

When Klipper is not ready (starting, shut down, disconnected), a panel tells you what is happening and offers the right
button, with Klipper's own message when there was an error.

## Printing

### The print card

*Phone: Home. Computer: Device, under the camera.*

The file name with its thumbnail and the progress. Two large figures give the clock time when the print ends and the time
left. Below them: the time printed, the layer, the speed and the volumetric flow right now. **More details** shows the
estimates one by one (from the file, the
filament and the slicer), the total time with the pauses, the filament used, the height, and the speed and flow factors. The time left at the top is the
average of those three estimates, and the slicer's counts less as the print goes on. Notifications and Home Assistant
give the same figure.

**Pause**, **Resume** and **Cancel print** are here. Cancel print is held for about a second: a red fill grows over the
button, and the print is cancelled when it is full. A shorter press only shows a hint to hold it. From the keyboard or a
screen reader, Cancel opens a confirmation instead.

### Before a print starts

When you start a print, the confirmation window checks what could spoil it: Klipper not ready, an object taller than the
printer, a file sliced for another nozzle, temperatures above the printer's limits, layers too thick for the nozzle,
changes still waiting for `SAVE_CONFIG`. Nothing is blocked: you decide. When everything is fine, one line says so.

### Excluding an object

If the slicer labels the objects (PrusaSlicer, OrcaSlicer, SuperSlicer: *Label objects*; Cura with a plugin) and
`printer.cfg` has `[exclude_object]`, the print card offers **Exclude an object**. A map of the bed shows the objects (the
one being printed in blue): choose one and **Exclude it**. The others go on; the excluded one can't be put back in that
print.

### Pausing at a layer

To put in a nut or a magnet, or to change the colour, press **Pause at a layer** on the print card (on a phone, under **Pause**). Choose **At the next
layer**, or type a layer number and press **Pause at this layer**. The print stops when that layer begins, before it is
printed. The button then says what is set, and **Take the pause away** removes it. The pause is done by Klipper, so it
works with every page closed. What was asked in one print does not stop the next one.

Two things are needed:

- two macros, `SET_PAUSE_NEXT_LAYER` and `SET_PAUSE_AT_LAYER`. Many printers already have them. If yours does not,
  [Printer functions](#printer-functions) creates them;
- a slicer that tells Klipper the layers: `SET_PRINT_STATS_INFO TOTAL_LAYER=…` in its start G-code and
  `SET_PRINT_STATS_INFO CURRENT_LAYER=…` in its layer change G-code. The window warns you when the file printing has told no
  layer so far.

### The G-code viewer

**See the layers** (in a file's menu, on the print card, *Layers* on the computer's file panel) draws the file from above,
one layer at a time. The slider, ‹ › or the arrow keys pick the layer. The lines are coloured by type (outer and inner walls,
top and bottom, infill, bridges, support, skirt and brim); tap a type in the legend to hide it. The layer below is grey, the
travel moves show on request. Pinch or the mouse wheel zooms, dragging moves.

**3D** (next to the layer number) shows the layers up to the chosen one at an angle: the chosen layer in the accent colour,
the ones under it dimmed. Drag with one finger or the mouse to turn it, pinch or use the wheel to zoom; a double tap
puts it back. *Layer below* off leaves the chosen layer alone.

While that file is printing, **Follow the print** shows the current layer, what is already printed and where the nozzle is.

### How did the print go?

At the end of a print a card at the top of Home asks how it went: *Went fine*, or *There was a problem* (which kind, and
from which picture it could be seen: the picture is shown big, with the slider and ‹ › under it, and a tap enlarges it
over the whole screen). A problem with no picture chosen teaches the monitor nothing. It's optional: *Skip*, or *Don't ask again*. Your answers help the
AI monitor learn and measure itself ([guide, chapter 5](GUIDE.md#teaching-it-about-your-printer)).

### Windows opened by macros

Some macros ask you something in a window, with buttons (filament changes, Happy Hare, RatOS, Klippain and other macro
packs use Klipper's *prompt* actions). The window opens on every phone and computer, comes back if you reload the page, and
closes when the macro is done with it.

## Camera

*Phone: Home. Computer: Device, the big panel.*

- **The camera menu**: with more than one camera, choose which one to watch. The choice stays on this device.
- **All cameras**: with two or more cameras the camera menu has **All cameras**, a grid of every camera (one column on a
  phone, two on a computer), each at most 5 pictures a second; a tap on a tile makes it the only camera again. Kept on
  this device.
- **The light button** switches the lights marked *Switched by the round button*; the arrow next to it opens all the
  lights, with brightness, colour and scenes (see [Lights](#lights)).
- **⋮** (on a phone): full screen and the small window.
- **⛶ Full screen**. In the Android app the bars disappear and the screen turns to landscape. In a browser that can't turn
  the screen (an iPhone, for example) the picture itself is turned to fill a phone held sideways; ↻ switches that off. A tap
  shows the buttons; ⤡, Esc or the back button leave.
- **Small window** (phone, in the ⋮ menu): the picture moves into a small window above the tab bar and
  stays there on every page, so you can watch the print while you use the others. A tap on the window brings it back to
  Home.

The camera settings are in [Settings → Camera](#camera-1).

### The AI strip

*Phone: Home, under the camera. Computer: Device, under the camera panel.*

A strip that says what the AI monitor is doing: watching, paused, cannot see the print, off, or waiting for a print. While
it watches, a small bar shows the last score of who is watching: the local model, with its «in doubt» and «sure» marks, or
the online AI, with the time of its look and the confidence from which it is a problem. The last alarm of the online AI
appears next to it. A tap opens the AI monitoring panel. There is no separate AI card on the System page.

<p align="center"><img src="images/ai-strip-en.jpg" alt="The camera and the AI strip during a print" width="300"></p>

## Temperatures, fans and devices

### Heaters and temperatures

*Phone: Home. Computer: Device.*

The heaters card shows the nozzle and the bed: tap one to set its temperature. While a print runs the card is folded to one
line with the temperatures; a tap opens it, and it folds again at the next print. The **Temperatures** card lists every
heater and sensor Klipper has (also `heater_generic`, `temperature_fan`, `temperature_sensor`; names starting with `_`
stay hidden) with temperature, target and power, and a chart of the last 5, 10 or 20 minutes. The target is dashed in
the same colour. A finger or the pointer on the chart reads the values at that moment. Tap a name to hide or show its
lines, tap a target to change it.

The temperature window has **Calibrate PID** for a nozzle or bed that Klipper tunes with PID (not for `watermark` or MPC
heaters, and not for a guest). The target starts at the first material's temperature. For the nozzle, set the part fan the
way you print first: the test runs with the fan as it is. **Start** asks, then sends `PID_CALIBRATE`; the window shows the
live temperature and **Stop** (after a question) makes an emergency stop: Klipper shuts down and needs a firmware restart, because it takes no
other command while it measures. Closing the window does not stop the test; **Calibrate PID** brings it back. When
Klipper reports the result the window shows Kp, Ki and Kd, and **Save to config** asks the usual question and sends
`SAVE_CONFIG`. It is not offered during a print, and a print that starts while the window waits for **Start** closes it.

### Fans

*Phone: Home, in the heaters card. Computer: Device.* The part fan and the other fans Klipper controls, with their
speed. You can change the part fan and any `[fan_generic]`, except a drivers fan and a fan that cools the hotend (hotend, heatbreak, heatsink, cold end or extruder in its name). The other fans are read only.
A lock prevents changing the speed by mistake while
scrolling.

### Devices

*Phone: Control. Computer: Device, under the fans.* Shown only when there is something in it:

- Moonraker's `[power]` devices (smart plugs, relays): switching off asks first, because it may be the printer's own power;
- Klipper's `[output_pin]`s: a switch, or a slider for a PWM pin;
- the filament sensors, with their state and a switch to turn them on or off.

## Moving and calibrating

### Moving the printer

*Phone: Home. Computer: Device.*

The X/Y pad and the Z buttons move by 1 or 10 mm (50 and 100 mm can be added in *Settings → Motion*). **Home** homes all
the axes. Which way the Z arrows go depends on what Z moves: with a bed that moves, ↑ brings the bed up
towards the nozzle; with a toolhead that moves, ↑ lifts the toolhead. *Settings → Motion* reads it from Klipper or lets you
choose.

During a print the moves are replaced by the **Z-offset** (moving the toolhead during a print would ruin it).

### Z-offset

Lowers or raises the nozzle while printing (baby stepping), in steps of 0.01 to 0.1 mm. The new value counts until Klipper
restarts. To keep it, **Save offset** at the end of the print writes it into `printer.cfg` (with `SAVE_CONFIG`, which
restarts Klipper, so it is never offered during a print).

### Leveling

*The Calibrate button of the Movement card.* It offers what your printer has:

- **Z tilt adjust** (`[z_tilt]`) and **Quad gantry level** (`[quad_gantry_level]`);
- **Bed screws adjust** (`[bed_screws]`, for printers without a probe): the nozzle stops above each screw and a window tells
  you what to do with a sheet of paper. Answer *Adjusted* if you turned the screw, *Accept* if it was right already. Klipper
  goes round again until a whole round is accepted;
- **Axis twist compensation**: with a Cartographer probe its automatic calibration, otherwise Klipper's own, with the same
  paper test at a few points. Then `SAVE_CONFIG`.

### Bed mesh

*Phone: Control. Computer: Calibration.*

The height map of the bed, in 2D (seen from above, the back of the bed at the top, the value of each point; tap a point
to see where it is) or 3D (drag to turn, pinch or wheel to zoom, ↻ to go back). It shows the probed points or the
interpolated mesh Klipper uses, with minimum, maximum and range.

**Calibrate mesh** asks for a profile name (and *Adaptive*: only where the objects of the next print are). **Save as…**
keeps the mesh in use as a profile, **Clear** stops using it. Under Profiles: load, rename or remove the profiles in
`printer.cfg`. These changes are written by `SAVE_CONFIG` (the save button at the top).

<p align="center"><img src="images/bedmesh-en.jpg" alt="The bed mesh card in 3D" width="560"></p>

### Input shaper

*Phone: Control. Computer: Calibration.* With an accelerometer, **Measure X** and **Measure Y** run Klipper's resonance
test (`SHAPER_CALIBRATE`). The result is
drawn as a chart of the vibrations at each frequency, with what is left after the shaper Klipper recommends and the bands
that matter for your prints. A table compares the shapers (frequency, vibrations left, smoothing, highest acceleration).
**Save** writes the chosen shaper into the configuration and applies it at once, with its damping ratio in the same
`[input_shaper]` section (0.1 for Klipper's own result, the measured one otherwise). It then asks to restart Klipper,
which until then keeps the old values and writes them back at its next `SAVE_CONFIG`. If a print has started in the
meantime, it says to restart after the print. With Shake&Tune installed, a switch at
the top picks the tool that measures (kept on this device). Shake&Tune has its own settings (`FREQ_START`, `FREQ_END`,
`HZ_PER_SEC`, `ACCEL_PER_HZ`, `SCV`, `MAX_SMOOTHING`, `Z_HEIGHT`; empty means its default), shows its newest graph for the
axis and its recommendations as choices. Its numbers are read from the console and kept in `tune_results.json`. Measuring and
saving are refused during a print or pause and while a measurement runs, and a guest can only look.
With Wobblescope installed (its page found), the switch has a third tool. You pick the chips (all ticked by default) and the
mode (sweep or pulse), and can override `freq_start`, `freq_end`, `hz_per_sec` and `accel_per_hz`. The card follows the
session while it runs, has an emergency stop behind a confirmation, and offers «Analyse in Wobblescope» when the session is
closed (the analysis itself runs in Wobblescope's page). Its saved results are listed, drawn with the same chart (one line
per chip and axis) and saved like those of the other tools, damping included. A guest can only look. If the plugin does not
answer, or answers 401 or 403, the card says so in one plain line.


### Probe

*Phone: Control. Computer: Calibration.* For scanning probes: Cartographer and Beacon with their plugins (KlippEye does not
install them), and Klipper's own eddy current probes. A printer with more than one gets the card for the first of these. It
has a row for the scan and, for Cartographer and the eddy probe, one for the touch. Cartographer and Beacon can keep several
models. A menu on the row then uses another one at once. After a restart Klipper loads only one by itself (`default`, or
Beacon's `default_model_name`), so any other has to be chosen again. The last precision test shows the range in mm, a
verdict (up to 0.010 mm good, up to 0.025 acceptable, above that poor), how many measurements and when.

**Calibrate** opens the steps. Each asks before it sends anything, homes what it needs first and shows Klipper's words if it
refuses.

- Cartographer: the scan (with the paper test, or with touch once the touch is calibrated), the touch, and saving them in
  `printer.cfg`, which restarts Klipper. The touch wants the nozzle below the limit of `[cartographer touch]` (150 °C unless
  set). Its search for the threshold takes minutes and has its own window, with a column for each threshold tried. Only the
  emergency stop ends it early. The window comes back after a reload.
- Beacon: the scan, with contact or with the paper test, then saving it. Contact wants the nozzle below
  `contact_max_hotend_temperature` of `[beacon]` (180 °C unless set).
- Eddy probe: the coil current, the scan (with the paper test, or with touch once there is a threshold) and the touch.
  There is no separate save: when a step is done its button becomes **Save and restart**, and the others wait. The touch
  is there only if your Klipper has it, needs the scan saved, and needs `position_min` of `[stepper_z]` below 0 (on a
  delta, `minimum_z_position` of `[printer]`). If the probe is also the Z endstop, the printer cannot home Z before the
  first scan: put the toolhead in place by hand for the coil current. The first scan needs a few commands typed by hand,
  from Klipper's guide on eddy probes.

Cartographer and Beacon let you name the model. **Verify** measures the precision at the middle of the bed. The card is
locked during a print and while Klipper is busy. A guest can only look.

### Motor drivers

*Phone: Control. Computer: Calibration.* Sets up TMC Autotune (klipper_tmc_autotune, which KlippEye does not install). The
card shows on printers with a TMC driver where the plugin is on the Raspberry or the config already has an
`[autotune_tmc]` section. Drivers set the same way share a row: X with Y, the Z motors, each extruder. A row without a
motor shows the driver's chip; one with a motor shows the model, the mode it runs in, the run current and, on a TMC2240,
the temperature.

A tap chooses the motor from the plugin's list (search by model, or your own `[motor_constants]`), how it should work
(Auto, Quiet, Performance) and the voltage at the driver, from 10 to 60 V. For a group you can set only the first motor. A
motor that would stop Klipper at that voltage cannot be chosen. The choice stays in the card until **Review and save**, which
lists what changes: CoolStep off where the phase correction works, the sensitivity of sensorless homing that stays, a
homing speed that is too low, your own `driver_*` lines that no longer count, and the lines written and their file. **Save
and restart** writes the config where Klipper reads it (the earlier version is kept in Config) and restarts Klipper. The
card is locked during a print and while Klipper is busy. A guest can only look. When the phase correction then reports a
problem on a tuned motor, the card says it must be calibrated again, with **Calibrate**.

### Phase correction

*Phone: Control. Computer: Calibration.* Only on printers with the klipper-phase-correction plugin. It shows whether the
correction is on and for how many motors. **Turn on** and **Turn off** ask first and are locked during a print. A motor that
is off shows the plugin's reason next to it. Without a saved calibration the card says so and has no switch. It reads the
plugin when it opens and after Klipper restarts, then follows it live. **Calibrate** and **Verify** open
a dialog: motor, number of points (2 to 15), lowest motor speed, highest test speed (never above what the toolhead limit
allows), toolhead speed limit, Z height, acceleration, accelerometer, model, «Verify afterwards», repeats and the fine
sweep. Left empty, the speed fields show the plugin's own default speeds, and a line under them lists the speeds the run will
measure. Only the settings you changed are sent. The dialog shows the estimated time, asks before it starts and homes first when the
printer is not homed. A run, also one started from the console or the plugin's panel, shows point, speed and time left
within about a second and locks the buttons while Klipper is busy. It can be stopped after the current point.
Reports show, for each motor, the newest verification (change in motor vibration with its range, in all vibration, the weakest speed),
a chart of off and on per speed (log axis, the range as a band) and the plugin's picture in the photo viewer. A report made
with other tables than the loaded ones says «older tables»; a calibration newer than every verification says «estimate, not
verified». Reports are read when the card opens and when a run ends. The panel button opens the plugin's own page, which
KlippEye serves at `/server/phase-correction/` on its own address.

### Endstops and probe

*Phone: Control. Computer: Calibration.* The state of each endstop and of the Z probe. They are read only when you press
**Refresh**, and not during a print.

## Extruder, tune and spools

### Extruder

*Phone: Control. Computer: Device.* Extrude and retract by hand, with the length and the speed you choose. The nozzle must
be hot.

### Tune

*Phone: Control. Computer: Device.* Changes things also during a print: the speed and flow factors, pressure
advance and its smooth time, the machine limits (velocity, acceleration, square corner velocity, minimum cruise
ratio) and the firmware retraction (when `[firmware_retraction]` exists). Under each value you see the one in
`printer.cfg`; the round arrow goes back to it. Nothing is written to `printer.cfg`: a restart of Klipper brings its
values back.

### Spools (Spoolman)

*Phone: Home. Computer: Device.* If Moonraker has `[spoolman]`, the **Spool** card shows the spool in use with its
colour, maker, material and what is left.
**Change spool** lists the spools (the last used first, with a search): tap one and Moonraker counts each print's filament on
it. **No spool** leaves none selected.

### Multi-material units

With Happy Hare (MMU) or AFC (Box Turtle, Night Owl…), a card shows the gates or lanes with their colour, material and state,
what is loaded and what the unit is doing, and the everyday commands: change tool, select a gate, load, unload, home,
recover.

## Macros and console

### Macros

*Phone: Control. Computer: Calibration.*

Your macros as buttons. **Settings → Macros** (or the gear of the card) chooses how:

- **All the macros** in one card; switch off the ones you never use. Macros whose name starts with `_` are never shown;
- **Groups**: cards of your own, each with a name, a colour, the macros you pick in your order, and when it shows (idle,
  printing, paused). For example the filament macros also while paused, the calibrations only when idle.

A macro with parameters has a ⚙ next to its name: it opens a form with the values to send. The choice is the same on every
device.

### Console

*Phone: Control. Computer: the bar at the bottom (its arrow opens the whole log).*

Type G-code or macro names; a tap on an earlier command puts it back in the field. In the title: clear (empties the
view), the options (*Autoscroll*, *Newest on top*, *Show temperatures*, kept on this device) and full screen.

## Files

### Print files

The G-code files on the printer, one folder at a time: its folders first, then its files. **Parent folder** goes back up,
and the **New** menu has **New folder** and **Upload files**. Search looks in every folder (also by the folder's name); the order is newest,
oldest, name, print time, filament, size or last printed. A long press on a file opens its menu:

- **Details**: folder, size, dates, slicer, estimated time, layer heights, object height, filament (type, length, weight),
  nozzle, first-layer temperatures, with *Start print*;
- **See the layers** (the [G-code viewer](#the-g-code-viewer)), **Add to the queue**, **Schedule the print**, **Open in
  the editor**, **Rename**, **Move to…**, **Delete**.

A tap opens a folder; its ⋯ button has **Rename**, **Move to…** and **Delete** (the folder and everything in it, asked
first). A file or folder that waits in the print queue or in the scheduled prints is not renamed or moved until you take it
out of there, and neither is the file being printed. It can be deleted: the question then names it, because the queue stops
when it gets to a missing file and a scheduled print does not start. A new file name keeps the file's ending (`.gcode`,
`.g`, …).

On a computer the panel next to the list has the same buttons. Files reach the printer from your slicer, as usual, or from
here: **New**, **Upload files**, or files dragged from your computer onto the page.

**Select** (on a phone, the round button with a tick) works on several files at once. A tap on a file then selects it and never starts a print, and the bar says how
many are selected: **All** (every file that matches, also those behind *Show more*), **Move to…**, **Delete** and
**Done**. Delete asks once. The files go one after the other; those that cannot go, such as the one being printed, stay
selected, with their names and the reason. The selection ends with **Done**, with the back button, or when you change
folder or search. Folders are not selected.

#### Uploading

Files go into the folder on screen, and while you drag, the card names it. Each file has its own row with a bar, the percent,
the time left and the speed; two go up at a time and the rest wait in their rows. A file that fails stays with the reason
and a **Retry** button that sends only that file. When it has arrived the row shows its type and size, with a small preview
for pictures, and the rows go away a few seconds after the last one. The configuration files use the same rows.

<p align="center"><img src="images/files-en.jpg" alt="The Files page on a computer" width="640"></p>

### Print queue

If `moonraker.conf` has `[job_queue]`, a file's menu offers **Add to the queue**, with the number of copies. While jobs wait, the **Print queue** card at the top of Files shows them in order with their times:
move them, remove them, **Start the queue**, **Pause the queue**, **Empty**.

Moonraker does not start the next job by itself unless `moonraker.conf` says so:

```
[job_queue]
automatic_transition: True
```

Without that line each job waits for you. Adding a file starts nothing, and the card has **Print the next one**, which
starts one job when the printer is free. Restart Moonraker after changing the file.

### Scheduled prints

**Schedule the print** (in a file's menu) starts a print by itself on the day and at the time you choose. The Raspberry
keeps the list, so nothing needs to stay open. If at that time the printer is busy, Klipper is not ready, or KlippEye
only comes back more than 10 minutes late (the Pi was off), the print is not started later on its own (the bed might
not be clear): the card says it was missed and why.

### History

At the top of Files, a switch goes from *Print files* to **History**. The statistics: number of prints, print time,
filament used, longest and average print, how they ended, and a chart of the last 14 days. Below, the list of prints
with search and filters. Tap a print for its details, a note (every device sees it), **Print again** or **Remove**.
*Reset* sets Moonraker's totals back to zero. Without `[history]` in `moonraker.conf`, the page tells you to add it.

### Maintenance

Under History, reminders such as "grease the rails every 200 printing hours" or "change the nozzle every 2 km of
filament". Each counts printing hours, metres of filament or days since the last time you did it. When one is due, a message
says so once a day; **Done** starts it again.

With Shake&Tune installed, a **Belts** line shows the last belt result (how alike the belts are, mechanical health, date,
graph) and **Measure the belts** (`COMPARE_BELTS_RESPONSES`, behind a question, not during a print or another
measurement). **Add a reminder** adds "Check the belts" every 200 printing hours; a new belt result marks it done. With
Wobblescope alone the line links to its page.

### Timelapse

With moonraker-timelapse installed, Files has a **Timelapse** part:

- the videos (tap one to watch it full screen, *Download*, delete);
- the frames of the last print that are not a video yet, with **Make the video**;
- the settings (also in *Settings → Camera → Timelapse*): on or off, which camera, a frame every layer or at intervals,
  parking the toolhead for the frame and where, making the video at the end, frames per second or video length, quality,
  and under **Advanced** all the others.

**Save and restart Moonraker** writes the changes in the `[timelapse]` section of `moonraker.conf` (only those that differ
from the defaults; the rest of the file stays as it is) and restarts Moonraker. It can't be done during a print. If
`printer.cfg` lacks `[include timelapse.cfg]`, the page says so. Without moonraker-timelapse, the page explains how to
install it.

## Configuration files and the editor

### Configuration files

*Phone and computer: Config.* Folders first, then files. The ⇅ button chooses the order (name, last change, size) and
whether to show the backups (the `printer-YYYYMMDD_HHMMSS.cfg` written by `SAVE_CONFIG`, `.bak`, `.bkp`…) and the
hidden files. A line under the list says how many are left out; tap it to show them.

When Klipper reports warnings about the configuration (a deprecated or renamed option, say), a card above the list shows
each one with the file and line of its section. **Open** opens the editor there, and the Config tab carries the number of
warnings. They are read when the dashboard opens and after Klipper restarts.

**New** creates an empty file or folder, or uploads files from this device (several at once). A file's menu opens it in the
editor, downloads, renames, moves or deletes it. For the files Klipper and Moonraker read at startup (`printer.cfg`,
`moonraker.conf`), KlippEye warns you before a move, a new name or a deletion that would stop the printer from starting.

### The editor

Configuration and G-code files open in the dashboard's editor (CodeMirror 6): line numbers, colours for sections, keys,
pins, values, comments, G-code and the Jinja2 of macros.

- The arrow next to a `[section]` folds it. The ⋯ menu can fold or unfold every section, and **Go to the section** lists
  them all (tap one to jump there).
- **What this section does (the reference)** (in the ⋯ menu) opens the reference for the section the cursor is in: Klipper's Config
  Reference for `.cfg` files, Moonraker's configuration page for `moonraker.conf`.
- **Search and replace** (the magnifier or Ctrl+F), **Undo / Redo** (Ctrl+Z / Ctrl+Y), **Comment / Uncomment** (Ctrl+/),
  **Save** (Ctrl+S) and **Save and restart**.
- **Earlier versions** (in the ⋯ menu): before the editor writes a configuration file, KlippEye keeps the text it had (the
  last 30). For `printer.cfg` it also lists Klipper's own backups. The list shows what differs from the text in the editor
  and puts an earlier version back in the editor. Nothing is written until you press Save.

## System

*Phone and computer: System.*

- **Moonraker announcements**: what Moonraker publishes (a Klipper change that needs a step from you, a security note), each with
  **Read** (its page, in a new tab) and **Dismiss**. An important one puts a dot on the System tab. Guests can read them,
  not dismiss them. Without announcements, or with a Moonraker that has none, the card is not there.
- **Plugin pages**: buttons that open the pages of the plugins installed on the printer, in a new tab: the phase
  correction panel and Wobblescope. KlippEye finds their addresses in the web server's sites, so nothing has to be typed.
  The card is at the end of the page, and it is not there when no plugin page is found.
- **The Raspberry**: processor load and memory.
- **MCU and firmware**: the versions of the boards.
- **Updates of the printer's programs**: Klipper, Moonraker and the others Moonraker manages, with a confirmation, the
  progress and the way back. KlippEye's own update is in *Settings → Updates*.
- **System logs**: the logs of Klipper, Moonraker and crowsnest. Read one in the editor, download it, or have the AI analyse it
  (**Error analysis and suggestions**, with its own AI service and model: the gear next to it).
- **Connected devices**: serial ports (the address to write under `[mcu]` in `printer.cfg`), USB devices,
  cameras and the boards waiting on a CAN network (their `canbus_uuid`). Tap an address to copy it.

## Settings

**☰** at the top left. The search box at the top finds any page, also those inside another. Each page has a **?** with a
short explanation.

### Your printers

The other printers with KlippEye on your network. Write the address of another one (the port 8085 is added by itself):
*Try* checks that it answers, *Add* puts it in the list. Then a tap on the name in the top bar switches from one to the
other, and the **Overview** shows them all together. The list is the same on every device of this printer.

### Printer functions

Every printer parks, wipes the nozzle, loads filament or switches its light with its own macros, or can't. This page says
what each button of the dashboard does. KlippEye fills it in by itself the first time, looking for the usual names
(`PARK`, `CLEAN_NOZZLE`, `LOAD_FILAMENT`, `M701`, `UNLOAD_FILAMENT`, `M702`, a pair like `LIGHTS_ON` / `LIGHTS_OFF`). Check
it once and press **All right**. For each function:

- **Automatic**: what KlippEye found (or that it found nothing, and the button is hidden);
- **Macro**: one of your macros;
- **G-code**: a few lines you write in the editor;
- **Not used**: the button is hidden;
- **Create a macro for this**: KlippEye proposes one (park at the back, heat and load, heat and unload, wipe on a brush
  whose position you set). It opens in the editor, and when you save it goes into `klippeye_macros.cfg`, KlippEye's own file
  next to `printer.cfg`. The first time, `printer.cfg` gets `[include klippeye_macros.cfg]` at the end, with a backup.
  Klipper reads the new macro after a restart: the page offers **Restart Klipper now** (not during a print).

The row **Pause at a layer** says whether your printer has the two macros of [Pausing at a layer](#pausing-at-a-layer).
**Create the macros** proposes them in the same way. The text also takes the place of `SET_PRINT_STATS_INFO`, Klipper's
command for the layers. If you already have a macro with that name, KlippEye does not replace it.
Once KlippEye has created the macros, **Open in the editor** in the same row shows their text, to change it.

<p align="center"><img src="images/functions-en.jpg" alt="Settings, Printer functions" width="300"></p>

#### Lights

KlippEye finds the lights by itself: pairs of light macros, LED outputs (`[led]`, `[neopixel]`, `[dotstar]`…) and pins
whose name says *light*. Under **Lights** you can rename one, change how it is switched (an output, two macros, G-code) and
where its state is read, remove it or add more. *Find the lights again* goes back to what KlippEye finds.

The button always shows the real state of the light, also when it was switched from somewhere else (a screen on the printer,
the console, a macro). The lights marked *Switched by the round button* go on and off together from the camera. The arrow
next to it opens every light, with brightness, colour, and scenes: *Save as a scene* keeps how the lights are now under
a name, and one tap brings it back.

#### Filament change

The phone gets *Filament run out* when:

- a filament sensor says the filament is gone during a print;
- a line of the console you choose appears (*Printer paused due to filament runout!* is always recognised). For a
  macro of yours (`M600`, your runout macro…), add a line such as `{action_respond_info("Filament change")}` to it and
  write the same words here. KlippEye cannot wrap a macro of yours: Klipper would not start.

### Macros

How the macro cards show: see [Macros](#macros).

### Motion and Z-offset

What Z moves (the bed or the toolhead), the steps of the moves (50 and 100 mm can be added) and those of the Z-offset card.

With Shake&Tune installed, *Speeds with the least vibration* lists the speed ranges of its last vibrations profile, best
first, with the symmetry and the graph. They are advice for the slicer: nothing is written to the printer. **Make a new
profile** (`CREATE_VIBRATIONS_PROFILE`, with the settings you fill in; empty ones use Shake&Tune's own) asks first, homes the
printer and moves it for several minutes. It is off during a print and while another measurement runs.

### Materials

The materials offered in the temperature window. They are yours to change, add and remove. A tap on one sends, in this
order, the nozzle's and the bed's temperature, the chamber's and the material's own G-code.

- **Chamber**: a temperature up to 120°, shown when the printer has a chamber heater, which is a `heater_generic` with
  *chamber* or *enclosure* in its name. 0 switches the heater off, so a PLA left at 0 turns a warm chamber off. A
  `temperature_fan` does not count: put its command in the G-code.
- **G-code**: the button on each material opens the editor, for a fan speed, pressure advance or anything else, up to
  2000 characters. It runs after the temperatures, also during a print.

In the window each material shows its chamber temperature, when over 0, and *G-code* if it has one. With Spoolman, the
spool in use is offered first, with the temperatures of its filament; it sets nozzle and bed only.

### Camera

The way the camera is shown (WebRTC, MJPEG, adaptive MJPEG, or any web page) and its address. **Import from the printer**
takes the cameras Moonraker knows (a half turn becomes mirror and flip; a camera turned by 90° or 270° is not imported). The snapshot (single photo) is what the AI monitor uses: *Try: take a photo* shows it
as the Raspberry gets it. Each camera of the printer has its own page, with its flips. **Timelapse** is here too.

### AI monitor

The page runs from top to bottom through these groups:

- **On or off.**
- **Who watches the print**: the online AI, with how often it looks and how long the service's free plan lasts at that
  pace, or the Raspberry, which asks the online AI when in doubt if you let it.
- **The AI service**: the service, the model, the keys and the backup services. The keys show Groq, Gemini, OpenAI,
  Anthropic, Mistral and OpenRouter first, with the services you already use; **More services** has the rest.
- **When it sees a problem**: only a notification, an automatic pause, or an automatic pause and cancel. Below it the
  minimum confidence, which defects count and, when the Raspberry watches, the checks in a row.
- **How the Raspberry looks at the print**: what OpenCV watches now, and the pages *Camera calibration*, *Monitor
  thresholds* and *Local model*.
- **Measure the AI monitor**, with the page *Recordings*.

With no online AI in use (switched off, or without a key) and no local model, nobody can judge the print: the page says so.

The [guide](GUIDE.md#5-the-ai-monitor) explains how to set it up.

**Monitor thresholds** starts with *How watchful it is* (Few false alarms, Balanced, Notices more), which moves OpenCV and
the local model together. Under *Fine adjustments* are the single numbers, grouped by what they do: what counts as a
change, the background and the light, the local model, pauses, when checking starts, and the rectangle watched without a
calibration. A number that does nothing with your setup is not shown.

**Local model** says which model is in use and how it rated the last picture. It has the model's switches, *Try the local
model now* on the camera's picture, the false alarms it learned and how to forget them, and learning from your prints.

### Notifications

Where they arrive (this phone with the app, other phones with ntfy, and Telegram, Discord, e-mail, Pushover or Gotify behind
*More services*), which ones, in which language, their texts and your own
extra notifications. Telegram, Discord, Pushover and e-mail get a picture from the camera with each one
([what leaves the Raspberry](GUIDE.md#what-leaves-the-raspberry)). Two more are about the phase correction plugin: one when a calibration or verification ends (with
the motor vibration change), one when it switches a motor's correction off or reports a fault. One more notification has
no switch here: when the AI monitor cannot see the print for 3 minutes you
get one message, and one when it sees again. See the [guide, chapter 6](GUIDE.md#6-notifications-on-your-phone).

### Appearance

- **Logo and name** of the printer, in the top bar and in the browser tab.
- **Theme**: Dark, Light, or *As the device*, which follows the phone or computer, also when it changes by itself in the
  evening. The code editor and the camera stay dark.
- **Colour** of buttons, switches and highlights: the logo's violet, blue, teal, green, amber, pink, or any colour from
  the wheel (one too dark or too pale is adjusted so that it reads well).
- **Look**: other styles for the same pages: Classic (the usual), Crystal, Tint, Carbon, Line, Cloud, Smoke, Aurora,
  Night (dark glass tinted by your colour), Block (thick outlines and hard shadows), Visor (thin lines on a dark grid),
  Phosphor (a glowing terminal screen), Paper (paper and ink), Dusk (a violet sky turning pink), Layer (a printed part, with
  its layer lines), Blueprint (a technical drawing), Circuit (a circuit board, with chips and gold pads), Alloy (the metal
  front of an instrument), Steady (greys only, so that any colour means trouble) or Darkroom (red on black for the night,
  black on white by day). Darkroom shows the camera in red too; full screen it keeps its colours. On every look the marker of what is chosen, a page or
  one button among several, stretches as it moves to the next one, and a page's cards rise from below one after the other.
- **Show the hints**: hides the small texts that explain how to use a page (*Tap to change* and the like).

Colour, look, theme and hints belong to the device you are on.

#### Cards and the order of the pages

The main cards have a chevron at the top right that folds them to their title (it stays so on this device). In
*Appearance → Cards* a small drawing of each page lets you drag a card by its handle (or move it with the arrows), also
into the other column, and show or hide it with its switch. The phone and the computer each keep their own layout, saved
on the Raspberry: every address and every turn of the phone shows the same order. The print
card stays in its place. *Usual order, everything shown* asks first, then goes back to the start.

On a phone, Home also follows the printer and shows only what helps at that moment.

- Nothing printing: the **Next prints** card (the next job of the queue and the three newest files, each with **Print**,
  which asks first).
- Heating for a print: the movement and the spool cards step aside.
- Printing: the spool steps aside, the movement card becomes the Z-offset, and a **Speed and flow** card appears.
- A print has just ended (finished, cancelled or stopped by an error): for 30 minutes a **Finished** card shows the file and
  the print time, with **How did it go?**, **Print again** and **Cool down** (each asks first) and **Done**. A new print or
  a raised heater target ends it too. Cancelled and failed prints have **Print again** and **Done** only.
- Paused: a **Filament** card with **Load**, **Unload** and **Park**, only if your printer has those functions (see
  [Printer functions](#printer-functions)). Each one asks first.
- The AI monitor suggests a pause or a cancel: the camera goes to the top and the other cards dim, except the print card.

A card you hide here stays hidden in every moment, and the order is always yours. The cards slide to their new places
instead of jumping. On a computer the cards that a print sets aside go to the end of the side column, under **Set aside for
now**.

<p align="center"><img src="images/home-idle-en.jpg" alt="Home with nothing printing" width="260"></p>

### Menus and lists

Every menu and choice list works the same way: it opens upward when there is no room below, the arrow keys, Home, End and
Enter work, Escape closes it and gives the focus back to the button. A list with more than 10 choices has a search field.

### Language

English, Italian, Spanish, German, French, Portuguese (Brazil), Polish, Russian, Ukrainian, Simplified Chinese, Dutch,
Czech, Japanese or Turkish, chosen on
each device. *Automatic* follows the device's language.

### Addresses

Only for using KlippEye away from home with a VPN: the Raspberry's address on your home network and on the VPN. With the
ZeroTier guide (*From outside home with ZeroTier: the guide*), six steps with the commands to copy. See the [guide,
chapter 8](GUIDE.md#8-using-it-away-from-home).

### Access

The optional password and the guest password. The button shows a spinner while it saves and a check for 2 seconds after;
a wrong password shakes the field that is wrong, on this page and on the sign-in page. See the [guide, chapter
10](GUIDE.md#10-password-security-and-privacy).

### Home Assistant / MQTT

The printer in Home Assistant or another smart-home system. See the [guide, chapter 11](GUIDE.md#11-home-assistant-and-mqtt).

### Updates

The installed release and the new ones, the update channel, going back to the previous release, restoring the program
files, restarting the services, the Android app, the diagnostic report, and the automatic check for new versions. See the
[guide, chapter 9](GUIDE.md#9-updates).

### Guided set-up

Runs the [guided set-up](GUIDE.md#3-first-start) again.
