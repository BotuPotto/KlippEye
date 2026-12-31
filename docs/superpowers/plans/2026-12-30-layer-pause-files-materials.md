# Pause at a layer, G-code folders, fuller materials: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pause a print when a chosen layer begins; rename, move, group in folders and select several G-code files; give a
material a chamber temperature and a G-code of its own.

**Architecture:** Four tasks, each one branch, one release, one PR. The pause is done by Klipper (macros), not by a program
that watches: it lands on the layer change and works with every page closed. The file work reuses the configuration files'
API, name dialog and move sheet, given a root. Materials grow two fields in the settings already shared by every device.

**Tech Stack:** Python 3.11, Flask (backend); React 18 without JSX (`h()`), ES2020; Klipper macros (Jinja2); Playwright
tests against `tests/ui/mock_server.py`; plain `check(name, cond, details)` tests; `tests/e2e/simprinter.py` (real Klipper).

**Spec:** the owner's request of 30 Dec 2026: «write the plan and implement it all» for the three points above, and bring the
documentation up to date. Each task's «Why» carries its part of it. There is no other spec document.

| # | Task | Status |
|---|---|---|
| 1 | Pause at a layer | done (1.209.0, branch claude/serene-hopper-9vc8d8) |
| 2 | G-code folders, rename, move | done (1.210.0, branch claude/serene-hopper-9vc8d8) |
| 3 | Several G-code files at once | done (1.211.0, branch claude/serene-hopper-9vc8d8) |
| 4 | Materials: chamber and G-code | done (1.212.0, branch claude/serene-hopper-9vc8d8) |

## Global Constraints

- `CLAUDE.md` sections 3 and 4 bind every task, and `frontend/DESIGN.md` for the dashboard. Never name another printer
  interface, in code, comments, commits, documents or this plan.
- One release per task: `VERSION` goes up by a minor, a section on top of `CHANGELOG.md`, `python3 frontend/build.py`, the
  built page committed. New checks are named `"<release>: …"`, the following ones `"... …"`.
- Every new text goes through `tx()` / `bt()` in all 13 languages; `python3 frontend/tools/i18n.py check` passes.
- Documents of the task, English and Italian together: `docs/FEATURES.md` + `docs/FUNZIONI.md`; `docs/GUIDE.md` +
  `docs/GUIDA.md` and `docs/API.md` where they speak of the same thing; the page's help in `59j-help.js` if it has one.
  `python3 tests/test_docs.py` passes. A page shown in a picture of the guides that changed: the picture is taken again.
- Tokens only (`--oui-*`, `oui-*`), text of 12 px or more, 320 px phones and computers from 1100 px, every layer a `Layer`
  in `Presence`. ES2020 only.
- No new dependency, no new polling: the page at rest stays under the limit of `tests/ui/traffic_test.py`.
- No code for older releases or older data: KlippEye is not distributed yet.
- Nothing sends a command to a printer without a tap of the person.
- The task's commit sets its row above to `done (<version>, branch claude/serene-hopper-9vc8d8)` and brings
  `docs/superpowers/STATUS.md` up to date.

## Review Focus

1. A pause set in a print that is then cancelled must not stop the next print at that layer (task 1).
2. A file whose slicer does not tell Klipper its layers: the pause would never come, and the person must read it before
   setting it (task 1).
3. Renaming or moving a file, or its folder, while it waits in the queue or in the scheduled prints: those would then look
   for a file that is gone. It is refused with the reason (task 2).
4. Renaming `part.gcode` to `part`: Moonraker would stop listing it and the file would seem lost (task 2).
5. Deleting ten files, one of which is printing: the other nine go, and the person reads which stayed and why (task 3).

---

### Task 1: Pause at a layer

**Why:** to put in a nut or a magnet or to change the colour, the print must stop when a layer begins. Klipper has no such
command. Many printers already have two macros for it, `SET_PAUSE_NEXT_LAYER` and `SET_PAUSE_AT_LAYER`, which keep what was
asked in variables of a macro around `SET_PRINT_STATS_INFO`, the command with which slicers say the layer. KlippEye uses
them where they are and otherwise proposes its own, with the same names, parameters and variables: one path in the page.

**Files:**
- Modify: `backend/printer_macros.py` (`TEMPLATES`, `set_macro`), the docstring of the template route in `backend/klippeye_backend.py`
- Modify: `frontend/src/app/45-print-progress.js` (status, button, dialog), `71-desktop-pages.js` (the same button in
  `desk-print__actions`), `59g-printer-functions.js` (a row to create the macros), css of the print card if needed
- Modify: `tests/ui/mock_server.py` (the two commands, the object `gcode_macro SET_PRINT_STATS_INFO`, `print_stats.info`)
- Test: `tests/backend/test_macro_catalog.py` (templates), `tests/backend/test_services.py` (saving), `tests/ui/print_info_test.py`,
  `tests/ui/functions_test.py`

**Interfaces:**
- Produces: `printer_macros.template("layer_pause")` → `("SET_PAUSE_AT_LAYER", text)`; `text` has three sections:
  `SET_PAUSE_AT_LAYER` (`ENABLE=[0|1] LAYER=<n> MACRO=<name>`), `SET_PAUSE_NEXT_LAYER` (`ENABLE=[0|1] MACRO=<name>`), and
  `SET_PRINT_STATS_INFO` with `rename_existing: SET_PRINT_STATS_INFO_BASE` and the variables
  `pause_next_layer: {'enable': False, 'call': 'PAUSE'}`, `pause_at_layer: {'enable': False, 'layer': 0, 'call': 'PAUSE'}`
  and `layer: 0` (the last layer seen). `ENABLE` defaults to 1, `MACRO` to `PAUSE`.
- `usePrintStatus()` gains `layerPause: null | { next: boolean, at: number | null }` (null: the object is not there) and
  `layerNow: number | null`, `layerTotal: number | null`, `tellsLayers: boolean` (`print_stats.info` has a total or a current layer).

**Decisions:**
- The macro around `SET_PRINT_STATS_INFO` first runs `SET_PRINT_STATS_INFO_BASE {rawparams}`, then compares
  `CURRENT_LAYER` (when given) and pauses for «next layer», or when the layer is **equal to or past** the one asked. What
  fired is switched off before the pause macro is called.
- New print: when the layer given (`CURRENT_LAYER`, else 0 when only `TOTAL_LAYER` is given) is lower than `layer`, both
  requests are switched off and nothing pauses. What is left (cancelled before the first layer, no `TOTAL_LAYER`) is written
  as a `shortcut:` comment in `printer_macros.py`, not in the text the person reads.
- `set_macro` refuses a name Klipper already knows. A section with `rename_existing` may take a command of Klipper itself,
  never one of the person's own `[gcode_macro]` (`_own_macros()`): those keep today's refusal.
- The button is on the print card, next to «Exclude an object», on the phone and on the computer: «Pause at a layer», or what
  is set («Pause at layer 12», «Pause at the next layer»). It opens a `Layer` with: now at layer N of M; «At the next layer»; a
  number and «Pause at this layer»; when one is set, «Take the pause away». A layer is accepted from now + 1 to the total
  (no upper limit when the total is not known). It says that the print stops when that layer begins, before it is printed.
- Commands, through `sendGcode` and `sendOrTell`: `SET_PAUSE_NEXT_LAYER ENABLE=1`, `SET_PAUSE_AT_LAYER ENABLE=1 LAYER=<n>`;
  taking away sends `ENABLE=0` for what is set. Setting one takes the other away, in the same script.
- Without the two commands in `capabilities.commands` the dialog says that two macros are needed and has a button that opens
  Settings → Printer functions. With them but `tellsLayers` false: a warning that this file has not told Klipper any layer so
  far and that without it the pause does not come; setting it stays possible (the start G-code may still be running).
- `gcode_macro SET_PRINT_STATS_INFO` joins `PRINT_STATUS_QUERY` (Klipper answers `{}` for an object it does not have). The
  variables come as Klipper gives them; anything else than the shape above counts as nothing set.
- Printer functions: a row «Pause at a layer» among the buttons. When the commands are there: «Your printer has the macros».
  Otherwise «Create the macros», through `createMacro("layer_pause", …)`, with the restart the page already offers.

- [ ] **Step 1: Write the failing backend tests.** In `test_macro_catalog.py`, render the template with Klipper's Jinja
  delimiters, as the file already does, and a tiny runner that applies `SET_GCODE_VARIABLE`:
  - at layer 5 with 12 asked: layers 6 to 11 call nothing, 12 calls `PAUSE` once, 13 nothing;
  - 12 asked, slicer jumps from 11 to 13: `PAUSE` at 13;
  - next layer: `PAUSE` at the first `CURRENT_LAYER`, once; a line with only `TOTAL_LAYER` does not call it;
  - 12 asked at layer 5, then `TOTAL_LAYER=40`, then layers 1 to 40: no `PAUSE` (Review Focus 1);
  - `MACRO=M600` is called in place of `PAUSE`; every call still runs `SET_PRINT_STATS_INFO_BASE` with its parameters.
  In `test_services.py`: with `SET_PRINT_STATS_INFO` known to Klipper, saving the template works; with a
  `[gcode_macro SET_PRINT_STATS_INFO]` in the person's files it raises `MacroError`; saving it a second time after the restart
  (all four names known) works; a plain section named like a command of Klipper is still refused.
- [ ] **Step 2: Run them.** `python3 tests/backend/test_macro_catalog.py`; `python3 tests/backend/test_services.py`. Expected: the new checks fail.
- [ ] **Step 3: Write the template and the rule in `set_macro`.** Run both again. Expected: all pass.
- [ ] **Step 4: Write the failing UI tests.** In `print_info_test.py`, on the phone and at 1280 px:
  - the button opens the dialog; 12 and «Pause at this layer» send exactly `SET_PAUSE_NEXT_LAYER ENABLE=0` and
    `SET_PAUSE_AT_LAYER ENABLE=1 LAYER=12`, and the card then says «Pause at layer 12»;
  - taking it away sends `ENABLE=0`; a layer already printed, 0, a decimal and a layer over the total keep the button off;
  - a file that tells no layers shows the warning (Review Focus 2); a printer without the commands shows the way to the settings
    and sends nothing.
  In `functions_test.py`: the row creates the macros on a printer without them and says they are there on one with them.
- [ ] **Step 5: Run them.** `cd tests/ui && python3 print_info_test.py ../../frontend/klippeye_frontend.html /tmp/ui-out 9910`. Expected: the new checks fail.
- [ ] **Step 6: Write the page.** Build, run both again. Expected: all pass.
- [ ] **Step 7: Try it on the real Klipper.** `python3 tests/e2e/simprinter.py start` (already set up). Save the template from
  the page, restart Klipper, print a short file with `SET_PRINT_STATS_INFO TOTAL_LAYER` / `CURRENT_LAYER` lines and ask for a layer:
  `print_stats.state` is `paused` and `print_stats.info.current_layer` is that layer. Cancel, print again: no pause. Stop the simulator. Put the output in the report.
- [ ] **Step 8: Documents, release, commit** (Global Constraints). FEATURES/FUNZIONI: «Pausing at a layer» after «Excluding an
  object», and a line in «Printer functions»; both say the slicer must send its layers and in which slicer setting that is, only if checked.

### Task 2: G-code folders, rename, move

**Why:** the print files are one flat list; a file can only be deleted. The configuration files already have folders, rename and move.

**Files:**
- Modify: `frontend/src/app/50-config-files.js` (`configFilesApi` with a root), `50a-config-file-manager.js` (the name dialog and the
  move sheet with a root), `47-files.js` (folder in the view, folder rows, path, upload into the folder), `49-file-actions.js` (menu rows,
  rename, move, the refusal), `71-desktop-pages.js` (detail panel), `99-main.js` (`useFileList` call, the listener of `CONFIG_MOVED_EVENT`)
- Modify: `tests/ui/mock_server.py` (move, new folder, delete folder in `gcodes`)
- Test: `tests/ui/files_search_test.py` (folders), a new `tests/ui/files_manage_test.py` (rename, move), `tests/ui/configfiles_test.py` still passes

**Interfaces:**
- Produces: `configFilesApi.listDirectory(folder, root = CONFIG_ROOT)`, `.createFolder(path, root)`, `.move(from, to, root)`,
  `.removeFolder(path, root)`; `configPath(path, root = CONFIG_ROOT)`; the detail of `CONFIG_MOVED_EVENT` gains `root`.
- `ConfigNameDialog({ manager })` and `ConfigMoveSheet({ manager })` read `manager.root` (default `CONFIG_ROOT`) and
  `manager.nameProblem` (default `nameProblem`). `ConfigMoveSheet` takes `manager.moveItems` (a list) in place of `moveItem`: task 3 moves several.
- `gcodeViewStore` snapshot gains `folder: string` ("" is the root; not kept on the device).
- `useGcodeManager(list)` in `49-file-actions.js`: the `manager` of those two dialogs for the root `gcodes`, with
  `moveInto(items, folder): Promise<{ done: string[], failed: { item, message }[] }>`, which task 3 uses.
- `pathsWaiting(paths, queueJobs, scheduleEntries): string | null`: the first path (or path under a folder of `paths`) in the queue or in the schedule.

**Decisions:**
- The card shows one folder at a time: its folders first, by name, then its files in the chosen order. Under the root a row with
  «Parent folder» and the path, with the look and the classes of the configuration card (`50b-config-files-card.js`). A search looks in every
  folder, as today, and shows no folder rows.
- `orderedFiles(list, view)` does the filter by folder, so the computer's page and the card agree. Folders come from the paths of the list and
  from one read of the folder's directory when it is opened and after a change (an empty folder has no paths). No polling is added.
  Hidden folders (`.thumbs`, names starting with a dot) are left out.
- The newest files whose details are read are those of the folder shown; Home keeps the newest of all.
- «New folder» sits next to «Upload»; uploads go to the folder shown, and the drop text names it.
- A file's menu and the computer's panel gain «Rename» and «Move to…». A folder row opens on a tap and its ⋯ has Rename, Move to… and Delete
  (with everything inside, asked first, with the configuration files' words).
- A new file name keeps the ending it had (`.gcode`, `.g`, …, compared without case); otherwise the dialog says so and OK stays off (Review Focus 4).
- Before a rename or a move, `pathsWaiting` with the present queue and schedule: a hit refuses with ««{name}» is in the queue or among the scheduled
  prints: take it out of there first» (Review Focus 3). A name taken in the target folder is refused as for the configuration files. The file being
  printed is refused by Moonraker: its message becomes the sentence the delete already uses.
- The G-code editor open on a file that is moved follows it, as for the configuration files, and an event of one root never touches a file of the other.
- Left out: copies of a file, dragging a tile onto a folder. The menu does the moving.

- [ ] **Step 1: The mock.** Give `gcodes` the move, new folder and delete folder answers `config` has, with the same status codes and a
  `MOVE:` / `MKDIR:` / `RMDIR:` line in `gcode_log` that starts with `gcodes/`, and 403 for the file being printed.
- [ ] **Step 2: Write the failing tests** (phone and 1280 px): the root shows «Test» and not `Nested_part.gcode`; opening it shows the file and
  the path; the search «nested» from the root finds it; new folder «Boxes» appears though empty; an upload in it lands in `gcodes/Boxes`; renaming
  `Bracket.gcode` to `Clip.gcode` sends one move and the list shows it; the name `Clip` is refused with the reason; moving it into `Boxes` sends
  `gcodes/Bracket.gcode` → `gcodes/Boxes/Bracket.gcode`; the same with the file in the queue, and with its folder, sends nothing and says why; the file
  being printed shows the sentence; deleting a folder asks first; a config file open in the editor with the same path is untouched by a G-code move.
- [ ] **Step 3: Run them.** Expected: the new checks fail.
- [ ] **Step 4: Give the API and the two dialogs their root.** `configfiles_test.py` passes unchanged.
- [ ] **Step 5: Write the folders, the manager and the menu rows.** Build. Expected: the new tests pass, and every test that names `file-card` or
  `files-grid` still does (`grep -rl 'files-grid\|file-card' tests/ui`), with `traffic_test.py`.
- [ ] **Step 6: Try it on the real Moonraker** with the simulator: new folder, rename, move, delete a folder, the file being printed. Output in the report.
- [ ] **Step 7: Documents, release, commit** (Global Constraints). FEATURES/FUNZIONI «Print files» and «Uploading»; GUIDE/GUIDA where uploads are explained; the picture of the Files page.

### Task 3: Several G-code files at once

**Why:** clearing out old prints one by one takes four taps a file.

**Files:**
- Modify: `frontend/src/app/47-files.js`, `49-file-actions.js`, `css/47-files.css`
- Test: `tests/ui/files_manage_test.py`

**Interfaces:**
- Consumes: `useGcodeManager(list).moveInto(items, folder)`, `ConfigMoveSheet` with `manager.moveItems`, `pathsWaiting` (task 2).

**Decisions:**
- «Select» in the card's row of tools turns selection on. A tap on a tile then selects it (`role="checkbox"`, `aria-checked`); its print and ⋯ buttons and the
  long press are off. Folders open as usual and are not selected. A bar in the card says how many, with «All» (the files that match, those behind «Show more»
  included), «Move to…», «Delete» and «Done».
- The selection is a set of paths: it ends with «Done», with the back button, and when the folder or the search changes; a file that leaves the list leaves the selection.
- Delete asks once, with the number of files. The files go one after the other, not all at once. The end says how many went; for those that stayed, their
  names (three at most, then a number) and the reason of the first (Review Focus 5). Files that stayed are still selected.
- Left out: selecting folders, adding several to the queue, downloading several.

- [ ] **Step 1: Write the failing tests** (phone with `touch=True` and 1280 px): select two, delete: one question, two DELETE, the third file stays;
  with the printing file among three: two go, the message names the third and says it is in use, it is still selected; move two into «Test»: two moves; one of them
  queued: that one stays with its reason and the other goes; «All» with a search selects only the matches; changing folder ends the selection; with selection on a tap
  on a tile never starts a print; the bar fits at 320 px in every language.
- [ ] **Step 2: Run them.** Expected: the new checks fail.
- [ ] **Step 3: Write it.** Build. Expected: they pass, `a11y_test.py` and `back_test.py` too.
- [ ] **Step 4: Documents, release, commit** (Global Constraints). FEATURES/FUNZIONI «Print files».

### Task 4: Materials: chamber and G-code

**Why:** a tap on ABS sets nozzle and bed; the heated chamber, a fan or pressure advance are still set by hand.

**Files:**
- Modify: `frontend/src/app/16-settings.js` (`MATERIAL_PRESETS`, `cleanMaterials`), `13-capabilities.js` (`chamberHeater`), `59s-materials.js`, `43-heaters.js`,
  `59j-help.js`, `css/65-settings.css`
- Test: `tests/ui/temp_presets_test.py`, `tests/ui/settings_sync_test.py`

**Interfaces:**
- Produces: a material is `{ name, hotend, bed, chamber, gcode }`; `chamber` 0 to `MATERIAL_CHAMBER_MAX` (120), default 0; `gcode` a trimmed string of at most
  `MATERIAL_GCODE_MAX` (2000) characters, default "". `MATERIAL_PRESETS` carry both defaults, so «Back to the defaults» still compares equal.
- Capabilities gain `chamberHeater: string | null`: the first `heater_generic` whose name has «chamber» or «enclosure» (any case), in Klipper's own case; null while unknown.

**Decisions:**
- A tap on a material sends one script: nozzle, bed (if there is one), the chamber (only if `chamberHeater` and the material has the field: `tempTargetGcode(chamberHeater, chamber)`,
  0 switches it off as a bed at 0 does), then the material's G-code as written. The spool in use from Spoolman has neither field: it sends neither.
- A `temperature_fan` is not a chamber heater: a target of 0 would stop a fan that cools. Its command can go in the G-code.
- The page shows the chamber's field only with a `chamberHeater`. The G-code has a button on each row that opens the dashboard's editor, as in Printer functions
  (`useFunctionEditor`), and looks different when there is one. Saving a row's name or temperatures keeps the other fields.
- The chip in the temperature window shows the chamber's temperature when it is over 0 and there is a heater, and the word «G-code» when the material has one.
- Left out: a chamber temperature for the spool in use, a G-code at cool-down.

- [ ] **Step 1: Write the failing tests**: with `heater_generic chamber` in the mock, chamber 55 and G-code `SET_FAN_SPEED FAN=Aux_Fan SPEED=0.5` on ABS: the tap sends the
  four lines in that order in one script; without that heater three lines and no field on the page; PLA with 0 sends `SET_HEATER_TEMPERATURE HEATER=chamber TARGET=0`; the spool in
  use sends nozzle and bed only; editing the bed keeps the G-code; 500 becomes 120; a list saved without the two fields loads with the defaults; the defaults button is not
  shown on an untouched list; the page and the chips fit at 320 px in every language.
- [ ] **Step 2: Run them.** Expected: the new checks fail.
- [ ] **Step 3: Write it.** Build. Expected: they pass, with `settings_test.py`, `setup_test.py`, `tidy_test.py`, `peripherals_test.py` and `python3 tests/ui/settings_audit.py`.
- [ ] **Step 4: Try it on the real Klipper** with the simulator: a `[heater_generic chamber]` added to its `printer.cfg`, a tap on ABS, the three targets read back. Output in the report. Put the `printer.cfg` back.
- [ ] **Step 5: Documents, release, commit** (Global Constraints). FEATURES/FUNZIONI «Materials» and the temperature window; the page's help; STATUS: no plan is running.
