/* ============================================================================
   59j · HELP (1.22, phase 5e)
   The small "?" buttons: in the title bar of every settings page (the guide of that page) and next to the groups that need
   a word more (the guide opened at that part). The guide is a sheet over the menu: short paragraphs, the steps to follow and,
   where a picture says it better, a small drawing. Everything in English here, translated by the dictionaries.
   ========================================================================== */

/* ---------------------------------------------------------------------------
   Drawings (inline SVG, they follow the theme: currentColor and the accent)
   ------------------------------------------------------------------------- */
const FIG_ACCENT = "var(--oui-accent)";
const FIG_OK = "var(--oui-ok)";
const FIG_WARN = "var(--oui-warn)";

const figText = (x, y, text, extra) => h("text", { x, y, fontSize: 11, fill: "currentColor", textAnchor: "middle", ...(extra || {}) }, text);

/** Z-offset: the nozzle, the bed and the gap the steps change. */
function FigZOffset() {
  return h(
    "svg",
    { viewBox: "0 0 260 130", className: "help-fig", role: "img", "aria-label": tx("The nozzle above the bed: the Z-offset is the gap between them") },
    h("rect", { x: 30, y: 98, width: 200, height: 10, rx: 2, fill: "currentColor", opacity: 0.35 }),
    figText(130, 124, tx("bed")),
    h("path", { d: "M110 20h40v34l-12 18h-16l-12-18z", fill: "currentColor", opacity: 0.55 }),
    figText(130, 14, tx("nozzle")),
    h("path", { d: "M122 72h16l-8 8z", fill: FIG_ACCENT }),
    h("path", { d: "M170 80v18M166 84l4-4 4 4M166 94l4 4 4-4", stroke: FIG_ACCENT, strokeWidth: 2, fill: "none" }),
    figText(206, 93, tx("Raise / Lower"), { fill: FIG_ACCENT }),
    figText(206, 78, tx("gap"), { fill: FIG_ACCENT }),
  );
}

/** Addresses: the phone at home reaches the local address, away from home the ZeroTier / VPN one. */
function FigAddresses() {
  const box = (x, label, sub, color) =>
    h("g", null, h("rect", { x, y: 46, width: 64, height: 40, rx: 8, fill: "none", stroke: color, strokeWidth: 2 }), figText(x + 32, 64, label), figText(x + 32, 78, sub, { fontSize: 9, opacity: 0.75 }));
  return h(
    "svg",
    { viewBox: "0 0 300 130", className: "help-fig", role: "img", "aria-label": tx("At home the local address, away from home the external one") },
    box(118, "Raspberry", "KlippEye", FIG_ACCENT),
    box(10, tx("phone"), tx("at home"), FIG_OK),
    box(226, tx("phone"), tx("away"), FIG_WARN),
    h("path", { d: "M74 66h44", stroke: FIG_OK, strokeWidth: 2 }),
    h("path", { d: "M182 66h44", stroke: FIG_WARN, strokeWidth: 2, strokeDasharray: "4 3" }),
    figText(96, 38, tx("local IP"), { fill: FIG_OK, fontSize: 10 }),
    figText(204, 38, tx("external IP"), { fill: FIG_WARN, fontSize: 10 }),
    figText(204, 106, "ZeroTier / VPN", { fill: FIG_WARN, fontSize: 10 }),
  );
}

/** Camera calibration: where to tap (the very tip of the nozzle, not the toolhead). */
function FigCalibrationTap() {
  return h(
    "svg",
    { viewBox: "0 0 260 140", className: "help-fig", role: "img", "aria-label": tx("Tap the very tip of the nozzle") },
    h("rect", { x: 70, y: 10, width: 120, height: 56, rx: 6, fill: "currentColor", opacity: 0.25 }),
    figText(130, 42, tx("toolhead: no")),
    h("path", { d: "M114 66h32v18l-10 14h-12l-10-14z", fill: "currentColor", opacity: 0.55 }),
    h("circle", { cx: 130, cy: 100, r: 7, fill: "none", stroke: FIG_OK, strokeWidth: 2.5 }),
    h("circle", { cx: 130, cy: 100, r: 2, fill: FIG_OK }),
    h("path", { d: "M180 116l-42-14", stroke: FIG_OK, strokeWidth: 1.6 }),
    figText(200, 128, tx("the tip: yes"), { fill: FIG_OK }),
    h("rect", { x: 20, y: 110, width: 90, height: 8, rx: 2, fill: "currentColor", opacity: 0.35 }),
    figText(64, 132, tx("bed"), { fontSize: 10 }),
  );
}

/** What the AI monitor watches: the bed around the parts, without the toolhead and the gantry. */
function FigWatched() {
  return h(
    "svg",
    { viewBox: "0 0 260 150", className: "help-fig", role: "img", "aria-label": tx("Watched: the bed around the parts. Left out: toolhead and gantry") },
    h("path", { d: "M30 120L70 40h120l40 80z", fill: FIG_OK, opacity: 0.18, stroke: FIG_OK, strokeWidth: 1.5 }),
    h("rect", { x: 104, y: 78, width: 50, height: 26, rx: 3, fill: FIG_ACCENT, opacity: 0.35, stroke: FIG_ACCENT }),
    figText(129, 95, tx("part"), { fontSize: 10 }),
    h("rect", { x: 46, y: 18, width: 168, height: 12, rx: 3, fill: "currentColor", opacity: 0.25 }),
    h("rect", { x: 148, y: 30, width: 30, height: 30, rx: 4, fill: "currentColor", opacity: 0.4 }),
    figText(130, 13, tx("gantry and toolhead: left out"), { fontSize: 10 }),
    figText(130, 140, tx("watched: the bed around the parts"), { fill: FIG_OK, fontSize: 10 }),
  );
}

/** Notifications: the Raspberry sends, ntfy carries, the phone receives (the KlippEye app or the ntfy app). */
function FigNotifications() {
  const node = (x, label, color) => h("g", null, h("rect", { x, y: 40, width: 72, height: 36, rx: 8, fill: "none", stroke: color, strokeWidth: 2 }), figText(x + 36, 62, label));
  return h(
    "svg",
    { viewBox: "0 0 300 110", className: "help-fig", role: "img", "aria-label": tx("The Raspberry sends, ntfy carries, the phone receives") },
    node(6, "Raspberry", FIG_ACCENT),
    node(114, "ntfy", "currentColor"),
    node(222, tx("phone"), FIG_OK),
    h("path", { d: "M78 58h36M186 58h36", stroke: "currentColor", strokeWidth: 2 }),
    h("path", { d: "M108 54l6 4-6 4M216 54l6 4-6 4", stroke: "currentColor", strokeWidth: 2, fill: "none" }),
    figText(150, 96, tx("a private address that only your phones know"), { fontSize: 10, opacity: 0.8 }),
  );
}

const HELP_FIGURES = { zoffset: FigZOffset, addresses: FigAddresses, tap: FigCalibrationTap, watched: FigWatched, notifications: FigNotifications };

/* ---------------------------------------------------------------------------
   The guides, one per page. A section: { id, title, text: [paragraphs], steps: [...], figure }.
   ------------------------------------------------------------------------- */
const HELP = {
  home: {
    title: tx("How the settings work"),
    sections: [
      { id: "where", title: tx("Saved on the Raspberry"), text: [tx("The settings are saved on the Raspberry: every phone and computer that opens the dashboard sees the same ones (only the language is chosen on each device). The line under the list says whether the last change has reached the Raspberry.")] },
      { id: "groups", title: tx("What is where"), text: [tx("The printer: your printers, its functions, the macros, motion and Z-offset. Camera, monitor and notifications: the picture, the failure detection and what you are told. Appearance and language: theme, colours, looks, the order of the cards. Network and system: addresses, password, Home Assistant, updates. The search at the top finds any page.")] },
      { id: "guide", title: tx("The guided set-up"), text: [tx("«Guided set-up», at the top of the menu, goes through everything KlippEye needs, one step at a time. It can be repeated whenever you want; every step can be skipped.")] },
      { id: "help", title: tx("The «?» buttons"), text: [tx("Every page has a «?» in its title bar: it opens the guide of that page. Some groups have their own small «?» for the part that needs a word more.")] },
    ],
  },
  printer: {
    title: tx("Name and logo"),
    sections: [
      { id: "logo", title: "Logo", text: [tx("The logo in the top bar. Choose the brand of your printer, or KlippEye. A brand whose logo file is not in the repository yet shows only the name.")] },
      { id: "name", title: tx("Name"), text: [tx("A name of your own (example: Voron.287): shown in the top bar and in the browser tab, useful with more than one printer. Empty: the name of the brand.")] },
    ],
  },
  functions: {
    title: tx("Printer functions"),
    sections: [
      { id: "what", title: tx("What it is"), text: [tx("Some buttons of the dashboard run something of your printer: park the toolhead, wipe the nozzle, load and unload the filament, switch the light. Every printer does them with its own macros, or cannot: here you say what each button does.")] },
      {
        id: "modes",
        title: tx("The four choices"),
        steps: [
          tx("Automatic: KlippEye looks for the usual macro names in Klipper (PARK, CLEAN_NOZZLE, LOAD_FILAMENT, M701…) and says what it found."),
          tx("Macro: one of your macros, by name."),
          tx("G-code: a few lines written in the editor that opens over the page."),
          tx("Not used: the button is hidden."),
        ],
      },
      { id: "create", title: tx("Create a macro for this"), text: [tx("KlippEye proposes a macro, you check it in the editor and it is saved in klippeye_macros.cfg next to printer.cfg. Klipper reads it after a restart: the page offers to restart it (never during a print).")] },
      { id: "layerpause", title: tx("Pause at a layer"), text: [tx("The print card has a button that pauses the print when a layer you choose begins, to put in a nut or a magnet or to change the colour. Klipper needs two macros for it: the page says whether your printer has them and creates them if not."), tx("The slicer has to tell Klipper the layers: SET_PRINT_STATS_INFO TOTAL_LAYER in its start G-code and SET_PRINT_STATS_INFO CURRENT_LAYER in its layer change G-code.")] },
      { id: "light", title: tx("The light"), text: [tx("The light button always shows the real state of the light, read from its Klipper output (and from the led_effect effects), whoever switched it: another program, a screen on the printer, a macro.")] },
      {
        id: "lights",
        title: tx("More lights"),
        text: [
          tx("KlippEye finds the lights by itself: each pair of light macros (LIGHT_ON / LIGHT_OFF…), each LED output ([led], [neopixel], [dotstar]…) and the pins whose name says light. Rename them, change how they are switched (an output, two macros, G-code), remove them or add more: from the first change the list is yours."),
          tx("The round button on the camera switches together the lights marked «Switched by the round button». The arrow next to it opens every light: a switch each, the brightness (LEDs, PWM pins) and the colour (RGB LEDs), and the scenes: save how the lights are now with a name and call it back with a tap."),
        ],
      },
      { id: "filament", title: tx("Filament change notification"), text: [tx("The phone is told «Filament run out» by a filament sensor or by a line of the console. To use a macro of yours (M600, your runout macro), add a line such as {action_respond_info(\"Filament change\")} to it and write the same words as the console line.")] },
      { id: "check", title: tx("«All right»"), text: [tx("The entry is marked «To check» until you look at it once and press «All right».")] },
    ],
  },
  macros: {
    title: tx("Macros"),
    sections: [
      {
        id: "mode",
        title: tx("How the macros are shown"),
        text: [
          tx("«All the macros» puts every macro of the printer in one card, as Klipper has them; switch off the ones you never use."),
          tx("«Groups» makes cards of your own: a name, a colour, the macros you choose in the order you want, and when the card shows (idle, printing, paused: for example the filament macros also while paused, the calibrations only when idle)."),
          tx("A macro with parameters has a ⚙ next to its name: it opens a form with the values to send."),
        ],
      },
    ],
  },
  motion: {
    title: tx("Motion"),
    sections: [
      { id: "z", title: tx("What Z moves"), text: [tx("On printers whose bed moves in Z (most CoreXY, such as the Voron Trident or RatRig) ↑ brings the bed up towards the nozzle, which is Z−. Where the toolhead moves (Voron 2.4, Prusa, Ender) ↑ lifts the toolhead, Z+. «Automatic» reads it from Klipper's configuration; choose by hand if the arrows go the wrong way.")] },
      { id: "steps", title: tx("The steps"), text: [tx("The pad has a ring for each step and the Z column a button for each: 1 and 10 mm are always there, 50 and 100 mm can be added (big moves: watch the printer).")] },
    ],
  },
  zoffset: {
    title: "Z-offset",
    sections: [
      { id: "what", title: tx("The steps of the Z-offset card"), figure: "zoffset", text: [tx("The Z-offset card raises or lowers the nozzle during the first layer. These are the sizes of each tap, in millimetres: small for fine tuning (0.01), bigger to correct quickly (0.1). Up to four; a field left empty is not shown.")] },
    ],
  },
  camera: {
    title: tx("Camera"),
    sections: [
      { id: "import", title: tx("The quickest way"), text: [tx("If the camera is already set up on the printer, press «Import from the printer» at the bottom and pick it: method and address are taken from there.")] },
      {
        id: "method",
        title: tx("Which method"),
        steps: [
          tx("WebRTC: smooth and light, with camera-streamer (crowsnest «webrtc»). The best when it works."),
          tx("MJPEG: the classic stream (ustreamer, mjpg-streamer). Works everywhere."),
          tx("MJPEG adaptive: one photo at a time, as many per second as you choose. For slow networks."),
          tx("Web page: any page that shows the camera."),
        ],
      },
      { id: "address", title: tx("The address"), text: [tx("Usually a path on the Raspberry, like /webcam/webrtc or /webcam/?action=stream: the right address of the Raspberry is added by itself (see Addresses). A full address http://… is used as it is.")] },
      {
        id: "snapshot",
        title: tx("The snapshot"),
        text: [
          tx("A single photo of the camera, taken by the Raspberry itself: the AI monitor and the camera calibration use it. Leave it empty: KlippEye works it out from the address above (/webcam/?action=snapshot for crowsnest)."),
          tx("Write it only if «Try» gives no photo, or to use another camera: the address of its single photo, in the settings of that camera."),
        ],
      },
      { id: "image", title: tx("Upside down or mirrored?"), text: [tx("Use the two switches of «Image»: they turn the picture of the dashboard, not the camera.")] },
      { id: "ai", title: tx("For the AI monitor"), text: [tx("To watch the whole bed the AI monitor needs the camera calibrated: Settings → AI monitor → Camera calibration.")] },
    ],
  },
  network: {
    title: tx("Addresses"),
    sections: [
      { id: "what", title: tx("Do I need them?"), figure: "addresses", text: [tx("Only if you open the dashboard from outside your home through ZeroTier, Tailscale or another VPN. Empty, the camera uses the address you opened the dashboard at, which is right in most homes.")] },
      {
        id: "how",
        title: tx("How to fill them in"),
        steps: [tx("Local IP: the address of the Raspberry on your home network (the one you open in the browser, without http:// and without :8085)."), tx("External IP: the address of the Raspberry in ZeroTier / the VPN."), tx("«For the camera use»: Automatic picks the one of the network you are on.")],
      },
      { id: "app", title: tx("The Android app"), text: [tx("The KlippEye app uses the same addresses to find the Raspberry: at home the local one, away the external one.")] },
    ],
  },
  notifications: {
    title: tx("Notifications"),
    sections: [
      {
        id: "own",
        title: tx("Texts and notifications of your own"),
        text: [
          tx("Every notification can have a text of yours: tap «Change the text» under it. Words in braces are filled in when it goes out: {file} the file's name, {progress} the percent, {layer} and {total_layers}, {elapsed} and {remaining} the times, {message} Klipper's reason for an error, {printer} the printer's name."),
          tx("«Your notifications» adds more: when a print starts, at a percent, when a few minutes are left, at a layer, when the console shows some words (your macro can write them with {action_respond_info(\"…\")}), when the bed or the nozzle reaches its temperature. «Important» makes one arrive as an alarm."),
        ],
      },
      { id: "how", title: tx("How they arrive"), figure: "notifications", text: [tx("The Raspberry sends the notifications through ntfy, a free service, to a private address that only your phones know. No account, no key.")] },
      { id: "app", title: tx("On Android: the KlippEye app"), text: [tx("Open this page in the KlippEye app and follow «This phone»: five steps, and the app receives the notifications by itself, also when closed. A small fixed notification «KlippEye is listening» keeps the connection open: hold it to hide it.")] },
      { id: "ntfy", title: tx("iPhone and other phones: the ntfy app"), text: [tx("Install the free ntfy app, scan the QR code with the camera and send a test notification. Several phones can scan the same code.")] },
      { id: "which", title: tx("Which notifications"), text: [tx("Choose which events to be told about and in which language: the same for every phone.")] },
      { id: "privacy", title: tx("Keep the address private"), text: [tx("Whoever knows the address can read the notifications. «New address» makes another one: the phones with the ntfy app must scan the new code; the KlippEye app takes it by itself.")] },
    ],
  },
  ai: {
    title: tx("AI monitor"),
    sections: [
      { id: "what", title: tx("What it does"), figure: "watched", text: [tx("During a print KlippEye watches the camera and tells you when the print is failing. You choose who watches. The online AI judges a photo every minute, or as often as you want. The Raspberry looks every few seconds: OpenCV notices what changes on the bed, a small local model rates the picture and, when in doubt, they ask the online AI (if you let them)."), tx("When the online AI watches and no service can answer (no internet, the limit of the day used up), the Raspberry takes over until one can.")] },
      {
        id: "start",
        title: tx("To start"),
        steps: [tx("A free AI key: Groq and Google Gemini give one. In «The AI service» open «Keys of the AI services», tap «Get a key» next to the service and paste the key there."), tx("Calibrate the camera (Camera calibration): then the whole bed is watched, not only a band around the picture."), tx("Leave the other values as they are: they are the defaults.")],
      },
      {
        id: "service",
        title: tx("Service and model"),
        steps: [
          tx("At each look the service gets one photo of the camera and a question. To send no photo at all, choose «The Raspberry» and switch «Ask the online AI when in doubt» off: only the local model judges then, so it must be installed."),
          tx("«Service for the monitor»: the AI service that looks at the pictures. Every service needs its own key; the keys are one list, also used by the logs."),
          tx("«Model for the monitor»: the list is read from the service with your key. The monitor needs a model that sees pictures: they are listed first. «Default» is a model KlippEye knows works."),
          tx("A free plan has limits per minute and per day (the «AI error 429» of the alarms). Under «How often the online AI looks» you read how long the plan of your service lasts; looking less often, another model or a backup service helps."),
          tx("A model on a computer of yours (Ollama, LM Studio) works too: choose «Other (OpenAI-compatible)», set its address and choose a model that sees pictures."),
          tx("The logs have their own service and model: the gear of the System logs card."),
        ],
      },
      {
        id: "alarm",
        title: tx("During a print"),
        text: [
          tx("The «AI» badge in the top bar is grey with no print, green while all is well, amber or red with an alarm; a tap opens the AI monitoring panel. When the AI sees a problem, the print card asks whether it is real: «False alarm» and «Ignore» put the badge back to green, and every answer helps measure the monitor. The alarms of a print are closed when the next one starts."),
        ],
      },
      {
        id: "thresholds",
        title: tx("OpenCV and the local model"),
        steps: [
          tx("OpenCV compares each picture with a background made of the last minute: it notices what appears and stays (a string, a part that moves). Once a change stops changing it becomes background, so its score goes back to 0%: «highest» keeps the top of the print."),
          tx("The local model rates each picture by itself, every few seconds: how likely it shows a failed print. With a calibrated camera it looks at the bed and, closer, at the part; without one, at the whole picture. It also looks closer where OpenCV saw a change, also minutes later."),
          tx("They help each other: a change seen by OpenCV makes the local model look at once; a doubt of the local model makes OpenCV raise an alarm sooner for a minute."),
          tx("«How watchful it is» moves both together. «Try the local model now», with a defect in front of the camera, shows whether it recognises it."),
        ],
      },
      { id: "confidence", title: tx("Minimum AI confidence"), text: [tx("The AI says how likely a failure is, from 0 to 100%, and from this value on it is a problem. «Automatic» uses the value measured for each kind of service: 90% for Gemini Decision, 70% for the others. A higher value gives fewer false alarms and may let a failed print go unnoticed.")] },
      { id: "actions", title: tx("Automatic actions"), text: [tx("At first you are only told, and you decide. Before an automatic pause or cancel the AI looks again at a new picture, and KlippEye acts only if it still sees the problem. When no online AI can be asked, three sure looks of the local model in a row are enough for a pause, never for a cancel. A cancelled print cannot be recovered: choose it when the monitor has proved right on your printer.")] },
    ],
  },
  camcal: {
    title: tx("Camera calibration"),
    sections: [
      { id: "why", title: tx("Why"), text: [tx("KlippEye learns where the bed, the nozzle and the gantry are in the picture. Then OpenCV watches the whole bed and leaves out the moving toolhead and gantry, and the local model looks at the bed and, closer, at the part.")] },
      { id: "tap", title: tx("Where to tap"), figure: "tap", text: [tx("The printer moves the nozzle to a few points; at each one tap the very tip of the nozzle on the picture, where it would touch the bed. Not the toolhead, not the green marker. Tap near it first, then tap it again in the magnified view to be precise.")] },
      { id: "before", title: tx("Before starting"), steps: [tx("The bed empty and clean, the light on."), tx("The printer homed (the page does it if needed)."), tx("The camera still: if it moves later, calibrate again.")] },
      { id: "homing", title: tx("Homing with the markers on the bed"), text: [tx("After printing the markers the motors are often switched off, so the page homes again. KlippEye reads where Klipper homes Z and keeps the pyramids of the STL away from there; if a marker could still be under the toolhead or the probe (an older print, a homing macro of yours, no z_hop), «Home the printer» asks first. During the calibration the motors stay on.")] },
      {
        id: "auto",
        title: tx("Finding the nozzle by itself"),
        steps: [
          tx("Tap the nozzle by hand at the first point (with the magnified view): KlippEye keeps that small picture of the tip."),
          tx("«Find the nozzle by itself»: the printer goes to each other nozzle point, moves the toolhead aside for a moment and looks for the tip where the toolhead was. Keep your hands out."),
          tx("«Use the points found», then «Calculate»: a point found in the wrong place does not fit the others and turns red; tap it again by hand. The marker points (printers whose bed moves in Z) are always tapped by hand."),
        ],
      },
      { id: "shape", title: tx("Toolhead and gantry"), text: [tx("After the calibration the live picture shows what is left out: purple the toolhead, orange the gantry. If they do not cover them, drag the dots on the picture (each side of the toolhead, its top, the upper and lower edge of the gantry) or use − and + under «Toolhead» and «Gantry», then move the toolhead to check."), tx("You can also drag the corners of the dashed bed outline on the picture, so it matches the plate without counting millimetres.")] },
    ],
  },
  detector: {
    title: tx("Monitor thresholds"),
    sections: [
      { id: "what", title: tx("The fine numbers"), text: [tx("How sensitive the Raspberry is when it watches, how many checks in a row are needed before asking the AI, the pause between two analyses, when the monitor starts during a print. The recommended values work for most printers: change one at a time and watch the result in Recordings.")] },
      { id: "fallback", title: tx("Without camera calibration"), text: [tx("Only then OpenCV uses the rectangle and its outer band: it does not watch the middle, where the part is. The local model looks at the whole picture. With the calibration both look at the bed.")] },
    ],
  },
  recordings: {
    title: tx("Recordings"),
    sections: [
      { id: "what", title: tx("What they are"), text: [tx("Every print can be recorded (a picture every few seconds and what the monitor thought). Judge its alarms: «Measure now» replays the prints with the current thresholds and shows how many false alarms and missed failures they would give.")] },
      {
        id: "judge",
        title: tx("Judging the alarms"),
        steps: [
          tx("Open a print, then «Alarms of this print»: each alarm with the picture the AI saw (tap it to enlarge) and its verdict (continue, pause, cancel)."),
          tx("At every alarm the AI looked at a picture and answered continue, pause or cancel. You judge whether its response matches the real state of the print."),
          tx("«Correct result»: the response matches the print (continue and the print was fine, or pause/cancel and there really was a problem). «Wrong result»: it does not (continue while something was going wrong, or pause/cancel for a print that was fine)."),
          tx("An alarm the AI could not judge (an error of the AI service) asks how the print was: «There was a problem» or «No problem»."),
          tx("«See it among the pictures» goes back to the print at the moment of the alarm. «How did the print go?» marks the whole print."),
        ],
      },
      {
        id: "precision",
        title: tx("Precision of the AI"),
        steps: [
          tx("It counts only the alarms you judged: how often the AI's response (continue, pause, cancel) matched the real state of the print."),
          tx("«False stops»: the AI asked to pause but the print was fine. «Problems missed»: it said continue while something was going wrong, which is the worse of the two."),
          tx("The table shows what each minimum AI confidence would have given on the same alarms: if another value misses fewer problems, or gives fewer false stops with none missed, the page says so and offers to use it."),
          tx("With fewer than 10 judged alarms the numbers are only a first idea."),
        ],
      },
      { id: "measure", title: tx("Measuring"), text: [tx("Choose under «Prints to use» which recordings count (a print with a different camera or a test can be left out), then «Measure now». The more alarms are judged, the more the numbers mean.")] },
    ],
  },
  access: {
    title: tx("Access"),
    sections: [
      { id: "password", title: tx("The password"), text: [tx("Optional. With the password on, a device must enter it once (it is remembered for 6 months) before it can change anything. This device stays logged in.")] },
      { id: "forgot", title: tx("Forgot it?"), text: [tx("On the Raspberry: klippeye password remove.")] },
      { id: "outside", title: tx("From outside your home"), text: [tx("Never open port 8085 to the internet: use a VPN such as ZeroTier, Tailscale or WireGuard.")] },
    ],
  },
  homeauto: {
    title: "Home Assistant / MQTT",
    sections: [
      { id: "broker", title: tx("The broker"), text: [tx("KlippEye publishes the printer on an MQTT broker: in Home Assistant, the Mosquitto broker add-on (Settings → Add-ons) with a user of its own. The printer then appears by itself in Settings → Devices & services → MQTT.")] },
      { id: "ha", title: "Home Assistant", text: [tx("The printer appears in Home Assistant by itself, with its sensors, buttons and lights."), tx("Commands from Home Assistant or another system (pause, resume, lights) work only when «Commands from home automation» is switched on.")] },
      { id: "cancel", title: tx("Allow cancelling the print"), text: [tx("A cancelled print cannot be recovered: turn it on only if nobody can press it by mistake.")] },
      { id: "others", title: tx("Other systems (Node-RED, openHAB, ioBroker…)"), text: [tx("The same values are on plain topics, retained: read them, or publish a command.")] },
    ],
  },
  software: {
    title: tx("Updates"),
    sections: [
      { id: "how", title: tx("Updating"), text: [tx("«Check» asks GitHub for a new release; «Update KlippEye» installs it and restarts the services (not during a print). If something goes wrong you can go back to the previous release.")] },
      { id: "channel", title: tx("Update channel"), text: [tx("«Stable releases»: only the tested releases (recommended). «Every change»: every change as soon as it is on GitHub, for those who test.")] },
      { id: "app", title: tx("Android app"), text: [tx("«Download the app» on the phone installs it the first time; later «Update the app» updates it (Android always asks to confirm).")] },
    ],
  },
  // 1.119: the page of its own (before, only "Name and logo", now a part of it, had a guide)
  appearance: {
    title: tx("Appearance"),
    sections: [
      { id: "logo", title: "Logo", text: [tx("The logo in the top bar. Choose the brand of your printer, or KlippEye. A brand whose logo file is not in the repository yet shows only the name.")] },
      { id: "name", title: tx("Name"), text: [tx("A name of your own (example: Voron.287): shown in the top bar and in the browser tab, useful with more than one printer. Empty: the name of the brand.")] },
      { id: "theme", title: tx("Theme"), text: [tx("«As the device» follows the dark or light mode of the phone or computer, also when it changes by itself in the evening.")] },
      { id: "colour", title: tx("Colour"), text: [tx("The colour of buttons, switches and highlights on this device. A colour that is too dark or too pale is made lighter or deeper, so that it reads on the page.")] },
      { id: "look", title: tx("Look"), text: [tx("Another style for the same pages and colours. On this device.")] },
      { id: "cards", title: tx("Cards"), text: [tx("Drag a card by its handle (or use the arrows) to move it, also into the other column; the switch shows or hides it. Each kind of device keeps its own layout.")] },
    ],
  },
  printers: {
    title: tx("Your printers"),
    sections: [
      { id: "add", title: tx("Adding a printer"), text: [tx("Every printer has its own KlippEye. Write the address of another one (the port 8085 is added by itself): «Try» checks that it answers, «Add» puts it in the list. The name is optional: without it, the one the printer gives itself.")] },
      { id: "switch", title: tx("Going from one to the other"), text: [tx("A tap on the name in the top bar lists the printers: a tap on another one opens it, and the overview shows them all together. The list is the same on every device of this printer.")] },
    ],
  },
  materials: {
    title: tx("Materials"),
    sections: [
      { id: "what", title: tx("What they are for"), text: [tx("The materials offered in the temperature window: a tap sets the nozzle and the bed together. They are a starting point: the temperatures on the label of the spool come first.")] },
      { id: "more", title: tx("Chamber and G-code"), text: [tx("With a chamber heater, each material has a chamber temperature too: 0 switches the heater off. A material can also have a few lines of G-code, such as a fan speed or pressure advance. They run after the temperatures, also during a print. The spool in use sets nozzle and bed only.")] },
      { id: "spoolman", title: "Spoolman", text: [tx("With Spoolman, the spool in use is offered first, with the temperatures of its filament.")] },
    ],
  },
  language: {
    title: tx("Language"),
    sections: [{ id: "what", title: tx("Language"), text: [tx("The language of this device only. «Automatic» follows the language of the phone or computer. The language of the notifications is chosen in Notifications.")] }],
  },
};
// the local model's page (1.208.0) has the part about it of the AI monitor's guide
HELP.localmodel = { title: tx("Local model"), sections: HELP.ai.sections.filter((section) => section.id === "thresholds") };

/* ---------------------------------------------------------------------------
   Opening and showing
   ------------------------------------------------------------------------- */
const helpListeners = new Set();
let helpOpen = null; // { page, section } or null

function openHelp(page, section) {
  if (!HELP[page]) return;
  helpOpen = { page, section: section || "" };
  helpListeners.forEach((listener) => listener(helpOpen));
}

function closeHelp() {
  helpOpen = null;
  helpListeners.forEach((listener) => listener(null));
}

function useHelpState() {
  const [state, setState] = useState(helpOpen);
  useEffect(() => {
    helpListeners.add(setState);
    return () => helpListeners.delete(setState);
  }, []);
  return state;
}

/** The small round "?" that opens the guide of `page` (at `section`). */
function HelpButton({ page, section, className }) {
  if (!HELP[page]) return null;
  return h(
    "button",
    { type: "button", className: cx("help-btn", className), "aria-label": tx("Help"), title: tx("Help"), "data-help": page + (section ? "#" + section : ""), onClick: (event) => (event.stopPropagation(), openHelp(page, section)) },
    "?",
  );
}

function HelpSection({ section, highlight }) {
  const ref = useRef(null);
  useEffect(() => {
    if (highlight && ref.current && ref.current.scrollIntoView) ref.current.scrollIntoView({ block: "start" });
  }, [highlight]);
  const Figure = section.figure ? HELP_FIGURES[section.figure] : null;
  return h(
    "section",
    { ref, className: cx("help-section", highlight && "is-highlight"), "data-help-section": section.id },
    h("h3", null, section.title),
    Figure && h(Figure),
    (section.text || []).map((paragraph, index) => h("p", { key: index }, paragraph)),
    section.steps && h("ol", { className: "help-steps" }, section.steps.map((step, index) => h("li", { key: index }, step))),
  );
}

/** The guide over everything (also over the settings menu). */
function HelpLayer() {
  const state = useHelpState();
  useEffect(() => {
    if (!state) return undefined;
    const onKey = (event) => event.key === "Escape" && (event.stopPropagation(), closeHelp());
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [state]);
  const guide = state && HELP[state.page];
  return h(
    Presence,
    null,
    guide &&
      h(
        Layer,
        { className: "help-overlay", label: guide.title, onClose: () => closeHelp() },
        h(
          "div",
          { className: "help-sheet", "data-help-open": state.page },
          h("div", { className: "help-sheet__head" }, h("span", { className: "help-sheet__mark", "aria-hidden": "true" }, "?"), h("h2", { className: "help-sheet__title" }, guide.title), h("button", { type: "button", className: "header-btn drawer__btn", "aria-label": tx("Close"), onClick: closeHelp }, h(Icons.Close))),
          h("div", { className: "help-sheet__body", tabIndex: 0 }, guide.sections.map((section) => h(HelpSection, { key: section.id, section, highlight: state.section === section.id }))),
        ),
      ),
  );
}
