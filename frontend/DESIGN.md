# KlippEye dashboard: design and engineering notes

What a change to the dashboard (`frontend/src/`) has to follow. The first part is the design system, the second how the
sources are laid out and the few behaviours that are easy to break. `frontend/README.md` covers the build and the
translations; `docs/FEATURES.md` covers what each page does. Rules for every change (13 languages, `/humanizer`, tests)
are in `CLAUDE.md` sections 3 and 4.

## Design system (the dashboard; follow it for every new piece)

The look is **Samsung One UI 9, dark**, with the KlippEye logo's colours. Everything comes from the tokens in
`frontend/src/css/00-tokens.css` and a few components; the light page (1.108, `05-light.css`, `<html data-mode=
"light">`) redefines the same tokens. The accent colour can be changed in Settings → Appearance (`accentTokens()`
keeps it readable).

- **Meaning of colour** (the same on every page):
  | Meaning | Look |
  |---|---|
  | selection / active state | soft accent (`--oui-accent-soft`, text `--oui-accent-text`) |
  | main action | filled accent pill (`oui-btn--primary`, dark text `--oui-on-accent`) |
  | neutral action | glass pill (`oui-btn`) |
  | danger | red (`oui-btn--danger`, `--oui-danger-soft`, `oui-tile--danger`) |
  | status | `--oui-ok` / `--oui-warn` / `--oui-danger`; heat `--oui-heat`, cool `--oui-cool` |
- **Surfaces**: translucent «glass» (white at low alpha) over a dark backdrop with pools of the logo's dark violet;
  thin outlines (`--oui-stroke`); radii (1.133): cards 28 px, tiles 22 px, fields 16 px, small boxes 12 px, rows 8 px,
  bars and chart marks 3 px, buttons are pills; no other value (the previews of the other looks in Appearance excepted).
  **Concentric corners (1.158.0, rule R1)**: a rounded box inside a rounded box has radius = outer radius − border − gap.
  A surface with a small gap writes `--oui-r-in` once (`calc(var(--oui-r-tile) - var(--oui-bw) - var(--oui-pad))`, see the
  comment in `00-tokens.css`) and the rounded boxes right inside it use `var(--oui-r-in, <own radius>)`; when the gap is wide
  (the result would be under half the outer radius) the surface writes nothing and the child keeps its own radius. Done for
  `.oui-menu` / `.oui-menu__item` and `.file-card` / its preview; `tests/ui/radii_test.py` measures every nested corner on
  the pages, layers and settings pages (phone 390, desktop 1280) and fails for a new one that is off by more than 1 px.
  Floating bars (top bar, the floating tab bar) carry the only soft shadow; layers (dialogs, sheets, menus) use blur +
  dim and **no** shadow. Wells (`oui-well`: console, camera, code, previews) are inset and dark on both themes.
- **Colours**: accent `#b79cff` (light violet of the logo), backdrop violet `#7a5cff`. **Never write a colour by hand**:
  use `--oui-*` variables (only the editor's syntax colours are exceptions). Text contrast ≥ 4.5:1 (`--oui-text-3`
  was raised for this).
- **Type**: system font; the wordmark only in Outfit («Klipp» text colour, «Eye» accent); monospace only for console,
  logs, code and technical values; numbers `tabular-nums`; no ALL-CAPS labels (the titles of the looks Visor, Phosphor and
  Dusk excepted); text never under 12 px
  (`a11y_test.py` checks every page and menu page). Sizes (1.133): 12, 13, 14, 15, 17, 20, 24, 28, 34, 48 px only;
  form fields stay 16 px (iOS zooms on a smaller one). No `text-transform: uppercase` (1.158.0), except those
  titles in `css/90-looks.css`.
- **Dropdowns (1.159.0, rule R2)**: one component, `useDropdown` + `DropdownMenu` + `MenuItem` in `app/21-dropdown.js`, and
  `DropdownSelect` (a choice field that opens it: `options` [{id, label}], `value`, `onChange`) for a pick from a list. It flips upward
  when there is no room, arrows / Home / End / Enter work, Escape and Tab give the focus back to the trigger, more than 10 items
  adds a search field (`MENU_SEARCH_FROM`), 150 ms (`--oui-dur-fast`). A window that changes size never closes it (1.206.1: a phone's
  keyboard does that): it is placed again, over the trigger when neither side has room, and on a touch screen the search waits
  for a tap. A new menu uses it; never a second one. Native `<select>`
  stay only where tests and many call sites rely on them (AI services and models, other settings); they have not been moved.
  The top bar's printer switch (`.app-header__switch`) has no outline (1.163.3, the owner's choice). Test: `tests/ui/dropdown_test.py`.
- **Components** (use them, do not invent classes): `Card` (with `cardId` it can fold to its header), `CardHeader`,
  `SectionTitle`, `PageTitle`, `Layer`, `ConfirmDialog`, `Presence`, `Collapse`, `HelpButton`, `Icons.*` (stroke SVG icons; none
  shrinks beside a text: `svg { flex-shrink: 0 }` in `10-base.css`) in `src/app/20-ui-primitives.js` / `22-motion.js`; CSS components in `15-surfaces.css`, `16-controls.css`:
  `oui-card(--flush, __head)`, `oui-tile(--warn/--danger/--ok)`, `oui-list(__row)`, `oui-well`,
  `oui-btn(--primary/--danger/--danger-soft/--accent-soft/--quiet/--sm/--block/--icon)`, `oui-btn-row`,
  `oui-chip(.is-selected)`, `oui-segmented`, `oui-field(--num)`, `oui-badge(--ok/--warn/--danger/--info)`, `oui-dot`,
  `oui-progress(__bar)` (the fill is full width and `progressStyle(percent)` sets its `scaleX`, never a width), `oui-check`, `oui-switch`. Settings pages use `SettingsGroup` (title, note, help).
  **Uploads** (1.160.0, R3, `app/20b-uploads.js`, `css/49b-uploads.css`): `useUploads({ send, onSettled })` (one row per file, two at a time,
  the File kept for «Retry», rows clear 4 s after all succeed), `UploadRows`, `useFileDrop` + `UploadAnswer` (the answer before the drop;
  a browser gives the name and size only after the drop, so a real drag shows the count), `sendFormWithProgress` (XMLHttpRequest:
  fetch has no upload progress). Used by the print files card (`FilesCard`, root `gcodes`) and the config card. Every new upload goes
  through them; `configFilesApi.uploadTracked` is the call.
  **Small motions** (1.161.0, R4, `app/22-motion.js`, end of `css/22-motion.css`, test `tests/ui/micro_motion_test.py`): `MorphButton`
  (`done`, `icon`/`doneIcon`, `label`/`doneLabel`) for a button that changes state (the Copy buttons): its width is animated with the
  spring by the web animations API (the one width animation, like `Collapse` animates a height), the icon pops in; use it for any
  Copy → Copied or Save → Saved button. `TextSetting` has a floating label (`set-field--float`, `is-floated` when focused or filled;
  still a real `<label>`, the input stays 16 px, the placeholder shows once the label has moved); other `set-field` labels stay above
  their field. A box drawn around an input (a unit, a lens) is a `<label>` too, so that a tap anywhere in it writes (1.208.2). A field that saves when it is left uses
  `useCommitOnLeave` (1.201.13, `app/59t-settings-widgets.js`): blur alone misses Escape and the phone's back. The guided set-up's steps are dots joined by `setup__line` (fill 450 ms, then the next dot grows: `transition-delay`
  = `--oui-dur-bar`). A removed row: `useRowExit(items, keyOf, prefix, always)` keeps a row that left the list for one exit and
  `rowExitRef` plays it (slide, fade, height and gap close; a tile of a multi-column grid only shrinks and fades), but only for a
  removal the person asked for: call `markRowExit(prefix + key)` before the API call (queue, history, files); upload rows always
  exit. A reload or a filter just changes the list. The photo viewer's picture follows a drag (pointer events, turned back when the
  stage is turned 90 degrees) and springs home; it does not close on a drag. Not done: the alert history has no delete to animate,
  and the calibration page has no stepper (its steps are stacked sections), so only the set-up has the step line.
- **Laws (1.162.0, R5, test `tests/ui/laws_test.py`)**: a row wider than its box scrolls and lets the next button peek (`.oui-segmented`
  scrolls by itself; no other list of the dashboard scrolls sideways: chips wrap); every layer dims and blurs what is behind (the guide,
  `.help-overlay`, was the one that did not; full-screen views are opaque); a warning about one thing sits next to that thing (the
  notification service line is above the automatic-action switches; page-wide states stay on top: connection, Klipper state, service not
  answering); forms open with what is known (heater window: current target, else the last one set on this device `ke_last_temp_*`, else the
  first material; macro form: last values `ke_macro_last_*`, else the macro's defaults; calibration marker temperatures: first material);
  steps in a sequence are joined by a line (timelapse install, phone notifications, `.cal-flow` of the calibration); long lists show the
  common few and the rest behind «More» (AI keys: `AI_COMMON_SERVICES` + services with a key or in use). Left alone, and why: the
  schedule dialog (already starts in an hour with quick choices), materials (new one starts at 200/60), the macro picker (has search),
  fine adjustments of the monitor (already folded), page-wide status lines in settings.
- **Keyboard and screen readers** (1.201.17, `tests/ui/a11y_test.py`): what reacts to a click reacts to Enter and Space
  with the same hold time and lock as the finger, and a held Enter presses a button once (`useNoKeyRepeat`, one listener for the page); a field drawn
  inside a box shows its focus on the box; a progress bar takes `progressAria(percent, name)`; an `aria-label` holds the
  words the button shows; card titles are `h2`. High contrast is one block, `95-forced-colors.css`.
- **Inline styles** only for values that come from data (a bar's width, a level's colour); everything else is a class.
  The compiled Tailwind in `vendor/` keeps only classes in use: a new class with no rule does nothing, so write it in
  `src/css/` (the browser tests fail on a class with no rule).
- **Motion** (1.134, chosen by the owner after demos: «Mac» feel, the current look): things that arrive or move use
  the spring `--oui-spring` (`linear()` of a spring, response 0.55 s, damping 0.8: a barely visible bounce) over
  `--oui-dur-spring` 550 ms; `--oui-ease` (no bounce) stays for small changes and is the spring's fallback;
  `--oui-ease-in` for exits; linear only for fades; durations 100–550 ms (`--oui-dur-press` 100, `-fast` 150, `-base`
  250, `-slow` 350, `-exit` 150, `-bar` 450, `-spring` 550). Dialogs grow out of the tapped point (`oui-pop` from
  scale 0.6; a MutationObserver in `app/22-motion.js` sets their transform-origin) and shrink back into it; every new
  dialog/sheet is wrapped in `Presence` (or is a `ConfirmDialog`). Every layer is a `Layer` (1.198.16, `app/20-ui-primitives.js`): it sets
  `role="dialog"` and the name, closes on the backdrop, locks the scroll, answers back and Escape, moves the focus in, keeps
  Tab inside and gives the focus back; never write an overlay with its own backdrop click. Not yet a `Layer`: the
  full-screen views (camera, console, timelapse, G-code and photo viewers, guided set-up) and the macro prompt, which must
  not close on the backdrop; they have their role but no focus trap. Stacking order: the `--oui-z-*` tokens
  (`00-tokens.css`: page, layer, screen, over-screen, top, menu); never a z-index number of 100 or more (`tests/test_layers.py`). Tab change (1.194.0, every look): the marker stretches
  (placed by `left`/`right`, the edge on the side it goes to moves faster: `data-dir` from `useMoveDirection`,
  `app/33-bottom-nav.js`), the new page's cards rise from below one after another (45 ms apart), progress bars grow in.
  Home's cards slide to new places
  (`useCardMorph`, keyed by `data-slot`). 1.134.1: the side menu, its pages and rows, and `Collapse` use the spring
  too; a folded card animates its height (`Card` + `foldCard` in `app/20-ui-primitives.js`: the height at the
  chevron's tap → the new one, content kept by `is-folding` while it folds, folding at half the spring's time).
  1.134.2: the full-screen camera, console and photo grow from the tap like dialogs (`GROW_FROM_TAP` in
  `app/22-motion.js`); the guide / AI panel (`.help-overlay`, `.help-sheet`) and the guided set-up enter and leave like
  the other layers; the notification invite and the connection strip slide in. Every layer added since must get an
  enter rule and a `[data-presence="leaving"]` rule in `css/22-motion.css` (`motion_test.py` checks a few of them).
  Only opacity and transforms are animated, plus `Collapse` and `<details>` heights, a card's fold, a button's width and the markers' edges (and, left
  on purpose, the history's day bars when the chart's measure changes, the camera's watched box and a floating label's width).
  1.199.0: loops use `--oui-loop-spin` (every spinner, `oui-spin`) and `--oui-loop-pulse` (live dots; an alarm dot at half);
  a pressed control shrinks by `--oui-press-large` (tiles, cards, rows), `--oui-press` (buttons, chips) or
  `--oui-press-small` (round icon buttons), never a number of its own. A folding section or card fades its content out
  before it closes and in once it has opened. A tapped switch's knob stretches (`scale`, app/22-motion.js) while its
  transform moves with the spring. A settings page comes in from the side of the move (`data-way` on `.drawer__body`,
  back = from the left); the menu's lines cascade only when the menu opens. A menu closes back into its button; the
  action toast leaves through `Presence`. 1.192.0: a pressed control's
  transform uses `var(--oui-press-dur) var(--oui-press-ease)` (the spring at rest, `--oui-dur-press` with `--oui-ease` on
  `:active`), so it goes down fast and springs back; a new pressable control uses the same pair. Menu items fade in
  half a stagger apart.
  1.195.0: the phone's settings menu (`.drawer`) floats 10 px from the edges with every corner rounded (opaque, the owner's
  choice), slides in with the spring, follows a finger dragging it left and springs back (`SettingsDrawer`, `back_test.py`);
  `.drawer--full` (a page open) is full screen and square. 1.196.0: a swipe that changes page draws the new page at once
  (`flushSync`), puts it on the side the finger left and springs it in (`useTabSwipe`, `tab_swipe_test.py`).
  1.202.0, **the same kind of thing moves in the same way** (`tests/ui/same_motion_test.py`; the code watches the page, so a
  component does nothing for it): the chosen one of several (segment, chip, swatch, look, settings row, gate…) has a pill, its
  `::before`, which stretches over from the old one with the tab bar's times. A new kind goes in `PILLS` (`app/22-motion.js`) and
  in the lists of `css/22-motion.css`, and sets `--pill` (ground), `--pill-ring` (shadow) and `--pill-out` (over the border)
  instead of a background of its own. A list whose rows are added, moved or deleted goes in `ROW_LISTS`: the tap remembers its
  rows, then the deleted one flies out, the others slide, a single new one rises in; `useRowExit` stays where the answer
  comes late (queue, history, files, uploads). What folds is a `Collapse`, never `open && h(…)`; in a column with a gap,
  `--gap` on it is that gap. A `.oui-btn` whose words change after its tap runs to its new width. A new pressable row,
  tab or round button goes in the lists at the end of `css/22-motion.css`.
  `prefers-reduced-motion` makes every duration 1 ms. Nothing animates at rest (`tests/ui/motion_test.py`).
  Rejected by the owner: a view of all pages at once, full redesigns (three demos, 17 Nov), Dock magnification.
  These motions came with the
  look «Night» (1.193.0, from the owner's video of 11 Dec) and went to every look in 1.194.0.
- **Looks** (Settings → Appearance, `LOOKS` in `app/19-layout.js`, `css/90-looks.css`): since 1.194.0 they have names of
  our own (the owner's ask): Classic (`oneui`, the default), Crystal (`glass`), Tint (`material`), Carbon (`hyperos`), Line
  (`studio`), Cloud (`soft`), Smoke (`fluent`), Aurora, Night, and since 1.201.0 Block, Visor, Phosphor, Paper and Dusk
  (chosen by the owner from mockups of the Home after a survey of UI styles). 1.203.0: Layer, Blueprint, Circuit, Alloy, Steady,
  Darkroom, each a material or a place of this trade. Steady and Darkroom set the accent themselves (`!important`, over the
  inline one of `applyAccent()`); in Steady the person's colour stays in `--oui-backdrop-rgb`. A look with corners of its own
  sets `--oui-look-r` and joins the lists at the end of `90-looks.css`; every look needs its light page, its preview in
  `65-settings.css` and its id in `LOOK_IDS` of `theme_mode_test.py`, which measures the contrasts. Phosphor sets `--oui-font` to the mono font,
  Paper titles use a system serif: the page ships no other font. The ids stay (stored in the settings); never name a
  product in a look's label or text. Rejected by the owner after trying it (1.200.0, removed in 1.200.1): Relief, a soft
  UI look of raised cards and sunken fields on one matt colour.
- **Home follows the moment** (1.134; the computer too since 1.163.0): `homeMoment` (alarm / pause / heat / print / idle) and
  `HOME_MOMENTS` in `app/99-main.js` filter the cards; the order and hidden cards stay the person's (Settings →
  Appearance → Cards; since 1.188.0 kept on the Raspberry in the dashboard setting `layout`, per phone / computer, no
  tablet); an alarm puts the camera first and dims the rest except the print card. 1.163.0: cards that exist
  for one moment only (`HOME_ONLY` in `app/99-main.js`, the cards in `app/45b-home-cards.js`): `next` (idle), `filament`
  (pause), `speed` (print); the AI
  strip under the camera (`AiStrip`, card `ai`); heaters folded while printing. On the computer `DesktopDevicePage`
  follows the moment and puts the cards set aside at the end of the side column. The «finished» moment (`done`, 1.167.0:
  `DoneCard`, dismissed with the
  one key `ke_done_dismissed`) follows a print for 30 minutes. The camera can go into
  a small window above the tab bar (`CameraMini`, `cameraMiniStore` in `app/41-camera.js`); on a phone full screen and
  the small window are in the «⋮» menu next to the light (`CameraMoreMenu`, 1.134.1).
- **A WebRTC camera is a clean picture** (1.134.1): a `/webcam…` WebRTC page is loaded from the dashboard's own origin
  (`CameraMedia`) so `cleanCameraPage` can take away its player's controls and play it muted; the backend's `/webcam`
  proxy passes POST (the page's signalling) and `/webcam2…`, and a guest may POST there (`access.guest_may`). A camera
  with an absolute address stays as it is (another origin).
- **Layouts**: phone below **1100 px** (pages + floating tab bar; never scroll sideways; fits 320–360 px wide: five tabs,
  brand, AI badge and three round buttons); desktop from 1100 px (`useIsDesktop()`, `is-wide`, `desk-*` classes in
  `70-desktop.css`): the same cards arranged in columns, fixed-height pages with columns scrolling on their own, files
  and config with a detail panel / in-page editor, a console bar at the bottom. The page itself never scrolls: a card
  goes in a column (`desk-col`, `desk-side`), else what goes past the window is lost under the console (1.208.4). A
  change to the phone layout must not change the desktop one and vice versa.
  The card layout editor (Settings → Appearance → Cards, `LayoutEditor`) shows the computer's two columns one under the
  other below 600 px (1.195.1), so the names fit on a phone; a drag picks the column nearest the pointer's height.
- **Texts in the page**: short, plain, the user's words (`/humanizer`); explanations go in a setting's note or the help
  button, not on buttons. Every text in `tx()` with its 13 translations.
- **Where these rules come from**: R1 to R5 above are the owner's rules of 1 Dec, from five videos he sent
  (`docs/superpowers/plans/2026-12-01-look-and-notes.md` has the full text); the rest is from 1.133 and 1.134.


## How the sources are laid out

`src/app/` and `src/css/` mostly share their numbering: the fans are `42-fans.js` and `42-fans.css`. A module that grows next to
another takes the same number with a letter (`44a-bed-tools.js`); the file-name order loads it right after the main one,
and its CSS has the same name. Rough ranges of `src/app/`:

| Number | Area |
|---|---|
| 00-12 | bindings, embedded assets, translations, configuration, utilities, API calls |
| 13-19 | what the printer can do (`13-capabilities`), the Android app (`14-native-app`), live data (`15-live`), settings store (`16-settings`), the backend (`17-backend`), printer name and logo (`18-printer-brand`), layout choice (`19-layout`) |
| 20-22 | base components, file icons, uploads, the dropdown, motion (`Presence`, `Collapse`) |
| 30-34 | Klipper state panel, header, power menu, printers, SAVE_CONFIG, tab bar, page behaviours |
| 40-49 | Home, Control and Files pages: camera, fans, heaters, movement, print progress, console, files, extruder, tune, queue, schedule |
| 50-58 | Config and System pages: config files and editor, image viewer, AI views, logs, AI monitor, system, calibration, shaper, bed mesh |
| 59 | settings menu: `59-settings` is the side panel, `59t` holds the rows and groups every page uses, each other `59x` file is one page of it |
| 62 | Moonraker announcements (`62b-announcements`) and host warnings (`62c-host-warnings`) |
| 70-71 | desktop layout: `70-desktop-shell`, `71-desktop-pages` |
| 99 | `99-main.js`: the root component and the start |

CSS files that belong to no single module: `00-tokens` (every design value), `02-wordmark-font`, `05-light`, `10-base`,
`15-surfaces` and `16-controls` (the
`oui-*` components), `17-utilities` (the few layout utilities the compiled Tailwind lacks), `20-layout`, `25-pull-refresh`, `30-dialogs`,
`60-system`, `61-screens` (full-screen editor and viewer), `62-sheets`, `65-settings`, `70-desktop`, `90-looks`.
A new `.css` file must sort after the ones it overrides.

## Behaviours that are easy to break

- **Live data and standby** (`12-api.js`, `15-live.js`). A phone in standby loses its connections to the printer without
  an error, and a browser keeps at most six per address: six reads stuck on dead connections freeze the whole page.
  So every GET has a time limit (`READ_TIMEOUT_MS`, 6 s; commands, uploads and the AI analysis have none). On a return
  (page visible again, `pageshow`, `online`, or the clock jumping more than `LIVE_FROZEN_GAP_MS`) the reads still in
  flight are aborted, dead connections are probed, and every poller runs at once. Never use `setInterval` for data:
  `startPolling(poll, ms)` runs one read at a time, not while the page is hidden, and at once on return. Use
  `polledStore(initial, ms, read)` for data several cards show (one read, however many cards); the temperature chart and
  the paper-test watch read `printerSnapshot` (the `/api/printer` read), never their own. A hidden page closes its camera stream; the last picture stays only for a camera on the dashboard's own address (another port shows a dark box). Use
  `onResume(callback)` for anything else that must start again. A camera page that was away for
  `CAMERA_RELOAD_AFTER_AWAY_MS` is reloaded, and the console WebSocket that crossed a standby is reopened.
  Tests: `tests/ui/live_test.py` (with `blackhole_proxy.py`, which kills open connections as a phone does).
- **Traffic to the printer.** The Raspberry also runs Klipper and the camera, so a new card must not poll (see
  `traffic_test.py`). Today's rhythm lives in `POLL_MS` (`10-config.js`): temperatures 1 s, fans 1.2 s (the list of fans
  every 30 s), print progress 2 s, files 8 s, the light 1.5 s. The console reads every 3 s while its WebSocket delivers
  the lines (`CONSOLE_SAFETY_POLL_MS`), every 0.5 s when it does not. Endstops and the probe are read only when the
  person presses Refresh, never by themselves and never while printing, because asking the MCU slows the move queue.
- **The light button** (`createLightEngine` in `41-camera.js`). The old button flickered (on, off, on) because a read
  that left before the tap and came back after it put the old state back. Now every tap opens a new generation: older
  reads are aborted, reads that disagree with the wanted state are ignored until one agrees, reads never overlap, and
  commands go out one at a time and only when needed. If Klipper has not followed after `LIGHT_CONFIRM_MS` the switch
  goes back and shakes with a notice; `LIGHT_GIVE_UP_MS` is the hard limit. `tests/ui/lights_test.py` checks the sequence
  of states shown against a slow printer (`[off, on]` and nothing else).
- **Klipper state panel** (`30-klipper-state.js`). It reads `/printer/info` every 4 s when Klipper is ready, every 2 s
  when it is not; a shutdown line in the console or the emergency stop reads at once. After a restart the panel ignores
  answers that still describe the state before it, until it has seen Klipper go down. When Klipper comes back `ready`
  the page reloads; `SAVE_CONFIG` shows the same ring but does not reload. Moonraker or the Raspberry not answering is
  not a Klipper fault: no panel, unless we asked for that restart. Test: `tests/ui/klipper_state_test.py`.
- **Settings** (`16-settings.js`). One JSON document in Moonraker's database (namespace `klippeye`, key `settings`),
  which the backend passes through; the notifier reads the same document. A copy stays in `localStorage` so the page
  starts at once and works when the Raspberry does not store it. Each document carries `_t` (last change, ms): the
  newer one wins. Everything read from either place goes through `sanitizeSettings`: a wrong value becomes the default,
  and switches that start an automatic action stay off when in doubt.
- **File icons** (`20a-file-icons.js`). One place decides how a file looks, and only the last extension counts
  (`moonraker.log.1` is a log, `.moonraker.conf.bkp` is a `.bkp`), never the name. A new type is one line in
  `FILE_KIND_BY_EXTENSION`. Test: `tests/ui/icons_test.py`.
- **Printer name and logo** (`18-printer-brand.js`). A brand's logo comes from the repository's `logos/` folder (listed
  by `/api/logos`), else from `src/logos/` embedded by the build, else there is none and the bar shows the name only.
  No third-party logo is drawn in code.
