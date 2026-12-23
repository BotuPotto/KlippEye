/* ============================================================================
   59 · SETTINGS MENU
   The side menu behind the menu button of the top bar: it slides in from the left and lists the
   groups of settings, each one a page of its own inside the menu.
     Stampante        the name and the logo of the top bar and of the browser tab: KlippEye, VzBot, Voron, RatRig (see 18-printer-brand.js)
     Camera           how the picture is shown and flipped
     Indirizzi        the addresses of the Raspberry at home and through ZeroTier, and which one the camera uses
     Z-offset         the step sizes of the Z-offset card
     Notifiche        which notifications the phone gets (done by the service on the Raspberry, see notifier/)
     Monitor IA       automatic pause / cancel, and how sure the AI must be before anything happens
     Soglie monitor   the limits the backend's camera watcher uses (kept by the backend, see 59a-detector-settings.js)
     Calibra camera   where the printer appears in the camera picture, for the monitor (see 59f-camera-calibration.js)
     Registrazioni    the recorded prints, the alarms to mark and the measurement of the monitor (see 59e-recordings.js)
     Aggiornamenti    release installed, update / rollback / restart of KlippEye (see 59b-software-settings.js)
   What is stored and how is app/16-settings.js. Every change counts at once and is saved a moment later.
   ========================================================================== */

const SETTINGS_TYPING_MS = 800; // a typed value is taken when the typing stops (and when the field is left or the menu closed)
// a swipe to the left closes the menu: at least this long, mostly sideways, quick, and never started on a control
// (1.24: it was too easy to close it while moving a slider or scrolling)
const SWIPE_CLOSE_PX = 110;
const SWIPE_CLOSE_MAX_MS = 600;
/** The notification service writes its sign of life this often; one not seen for longer than this is not running. */
const NOTIFIER_ALIVE_S = 360;

const ON_OFF = (value) => (value ? tx("yes") : tx("no"));

/* ---------------------------------------------------------------------------
   State of the menu
   ------------------------------------------------------------------------- */
function useSettingsMenu() {
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState(null); // null: the list of groups
  const [question, setQuestion] = useState(null); // "reset" | "autoCancel" while a confirmation is open
  // the pages that led here (1.24): "back" returns to the page it came from (Camera -> Camera calibration -> back = Camera),
  // not to the parent or to the start
  const history = useRef([]);
  // 1.199.0: the way the last move went ("fwd" | "back"; null when the menu opened), so a page comes in from that side
  const [way, setWay] = useState(null);

  const goTo = (next) => {
    if (next !== page) history.current.push(page);
    setWay("fwd");
    setPage(next);
  };
  const back = () => {
    setWay("back");
    setPage(history.current.length ? history.current.pop() : PAGE_PARENT[page] || (page && page.startsWith("webcam:") ? "camera" : null));
  };
  const close = () => {
    history.current = [];
    setOpen(false);
  };

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (event.key !== "Escape" || document.querySelector(".help-overlay")) return;
      goBack(); // 1.26.1: the same "back" as the phone's (a page may have a level of its own, e.g. one recording)
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, page, question]);

  // the phone's back button (KlippEye app): the confirmation, then the page before, then the menu itself
  useBackHandler(() => {
    if (question) setQuestion(null);
    else if (page) back();
    else close();
    return true;
  }, open);

  return {
    open,
    page,
    question,
    way,
    show: () => {
      history.current = [];
      setWay(null);
      setPage(null);
      setOpen(true);
      settingsStore.pull(); // another device may have changed something
    },
    close,
    /** The guided set-up (59k) takes the place of the menu. */
    startSetup: () => {
      close();
      openSetupGuide();
    },
    /** Opens the menu straight on one page (the invitation to set up the notifications of this phone). */
    openPage: (id) => {
      history.current = [];
      setWay(null);
      setPage(id);
      setOpen(true);
    },
    goTo,
    back,
    ask: setQuestion,
  };
}

/* ---- AI monitor ---- */
const CONFIRMATION_OPTIONS = AI_CONFIRMATIONS.map((value) => ({ id: value, label: value === 1 ? tx("1 check") : tx("{count} in a row", { count: value }) }));

/* ---------------------------------------------------------------------------
   The menu
   ------------------------------------------------------------------------- */
const SYNC_TEXT = {
  loading: tx("Checking the Raspberry…"),
  saving: tx("Saving on the Raspberry…"),
  shared: tx("Saved on the Raspberry: they apply to every device"),
  local: tx("Only on this device"),
};

function SyncLine({ sync }) {
  return h(
    "div",
    { className: cx("set-status", sync.state === "shared" && "set-status--ok", sync.state === "local" && "set-status--warn") },
    h("span", { className: "set-status__dot" }),
    h("span", null, SYNC_TEXT[sync.state], sync.state === "local" && h("span", { className: "set-status__detail" }, " " + tx("The Raspberry did not accept the save") + (sync.detail ? " (" + sync.detail + ")" : "") + tx(": the settings stay in this browser and the automatic notifications do not see them."))),
  );
}

function settingsSummary(page, settings, backendState) {
  const { camera, network, zOffset, notifications } = settings;
  switch (page) {
    case "detector":
      return detectorSummary(backendState.version);
    case "recordings":
      return recordingsSummary(backendState.recordings);
    case "camcal":
      return cameraCalibrationSummary(backendState.camcal);
    case "access":
      return accessSummary(backendState.access);
    case "homeauto": {
      const mqtt = backendState.mqtt; // not read yet: the line says nothing
      return !mqtt ? "" : !mqtt.enabled ? tx("Off") : mqtt.running && mqtt.running.connected ? tx("Connected") : tx("Disconnected");
    }
    case "software":
      return softwareSummary(backendState.version, backendState.update, appUpdateWaiting(backendState.app, readInstalledApp()));
    case "printer":
      return printerBrand(settings.printer.brand).label + (settings.printer.name ? " • " + settings.printer.name : "");
    case "camera":
      return CAMERA_METHODS.find((method) => method.id === camera.method).label + (camera.flipH || camera.flipV ? tx(" • flipped") : "");
    case "network":
      return network.localIp || network.externalIp ? [network.localIp, network.externalIp].filter(Boolean).join(" • ") : tx("Automatic (the address of this page)");
    case "zoffset":
      return zOffset.steps.map((value) => formatNumber(value)).join(" · ") + " mm";
    case "printers":
      return printersSummary(settings);
    case "motion":
      return motionSummary(settings.motion) + " • Z-offset " + zOffset.steps.map((value) => formatNumber(value)).join(" · ");
    case "macros":
      return macroSettingsSummary(settings.macros);
    case "materials":
      return materialsSummary(settings.materials);
    case "language":
      return languageSummary();
    case "functions":
      return printerFunctionsSummary(settings);
    case "appearance":
      return [printerBrand(settings.printer.brand).label + (settings.printer.name ? " " + settings.printer.name : ""), appearanceSummary()].filter(Boolean).join(" • ");
    case "notifications":
      return tx("{count} of {total} on", { count: shownNotificationKinds().filter((kind) => notifications[kind.id]).length, total: shownNotificationKinds().length });
    default:
      return aiMonitorSummary(settings, backendState);
  }
}

/**
 * The menu, in groups (1.22): what a page is about decides where it is, the most used first. (1.54's "Go to" group, with
 * links to the history and the timelapse, is gone in 1.63: they are on the Files page.)
 */
const SETTINGS_GROUPS = [
  { id: "printer", title: tx("The printer") },
  { id: "watch", title: tx("Camera, monitor and notifications") }, // 1.110: what watches the print and what tells you
  { id: "yours", title: tx("Appearance and language") },
  { id: "system", title: tx("Network and system") },
];
/**
 * 1.60: fewer, fuller pages. "Name and logo" is part of Appearance (with the colours, the look and the cards), the
 * Z-offset steps part of Motion; the addresses are with the system pages. Their old pages still open (PAGES_INSIDE).
 */
const SETTINGS_ENTRIES = [
  { id: "printers", group: "printer", title: tx("Your printers"), icon: Icons.Cube },
  { id: "functions", group: "printer", title: tx("Printer functions"), icon: Icons.Bulb },
  { id: "macros", group: "printer", title: tx("Macros"), icon: Icons.Play },
  { id: "motion", group: "printer", title: tx("Motion and Z-offset"), icon: Icons.Move },
  { id: "materials", group: "printer", title: tx("Materials"), icon: Icons.Spool }, // 1.113
  { id: "camera", group: "watch", title: tx("Camera"), icon: Icons.Camera },
  { id: "ai", group: "watch", title: tx("AI monitor"), icon: Icons.Sparkle },
  { id: "notifications", group: "watch", title: tx("Notifications"), icon: Icons.Bell },
  { id: "appearance", group: "yours", title: tx("Appearance"), icon: Icons.Sliders },
  { id: "language", group: "yours", title: tx("Language"), icon: Icons.Language },
  { id: "network", group: "system", title: tx("Addresses"), icon: Icons.Network },
  { id: "access", group: "system", title: tx("Access"), icon: Icons.Lock },
  { id: "homeauto", group: "system", title: "Home Assistant / MQTT", icon: Icons.House }, // 1.100
  { id: "software", group: "system", title: tx("Updates"), icon: Icons.Download },
];
/** Pages that are now a part of another one: still opened by a link (the guided set-up, the help). */
const PAGES_INSIDE = [
  { id: "printer", title: tx("Name and logo"), parent: "appearance" },
  { id: "zoffset", title: "Z-offset", parent: "motion" },
];
/** The pages inside "AI monitor" (1.19: one entry for everything the monitor does, see 59h-ai-monitor-settings.js). */
const AI_SUBPAGES = [
  { id: "camcal", title: tx("Camera calibration"), icon: Icons.Probe },
  { id: "detector", title: tx("Monitor thresholds"), icon: Icons.Sliders },
  { id: "recordings", title: tx("Recordings"), icon: Icons.Image },
];
/** 1.59: the pages inside "Camera" (and one page for each webcam of Moonraker, "webcam:<uid>"). */
const CAMERA_SUBPAGES = [
  { id: "camera-main", title: tx("Main camera"), icon: Icons.Camera },
  { id: "camera-timelapse", title: tx("Timelapse"), icon: Icons.Play },
];
const PAGE_PARENT = Object.fromEntries([...AI_SUBPAGES.map((entry) => [entry.id, "ai"]), ...CAMERA_SUBPAGES.map((entry) => [entry.id, "camera"]), ...PAGES_INSIDE.map((entry) => [entry.id, entry.parent])]);
const PAGE_TITLES = Object.fromEntries([...SETTINGS_ENTRIES, ...AI_SUBPAGES, ...CAMERA_SUBPAGES, ...PAGES_INSIDE].map((entry) => [entry.id, entry.title]));

/**
 * 1.110: what each page is about, for the menu's search (besides its name and what it is set to now): words a person
 * would look for. The pages inside another one are found too.
 */
const SETTINGS_WORDS = () => ({
  printers: tx("printers, other printer, switch printer, address"),
  functions: tx("lights, LED, filament sensor, fans, chamber, heaters, power, buzzer"),
  macros: tx("macros, buttons, G-code, groups, start, end"),
  motion: tx("jog, move, steps, speed, home, Z offset, baby step, probe"),
  materials: tx("filament, PLA, PETG, temperature, nozzle, bed, spool, Spoolman"),
  camera: tx("webcam, stream, picture, timelapse, rotate, flip"),
  ai: tx("AI, spaghetti, failure, detection, key, Gemini, Groq, local model, pause by itself"),
  notifications: tx("notifications, ntfy, phone, alerts, end of print") + ", Telegram, Discord, e-mail, email, Pushover, Gotify",
  appearance: tx("theme, dark, light, colour, look, cards, order, logo, name"),
  language: tx("language, translation, units"),
  network: tx("address, IP, remote, outside, local"),
  access: tx("password, login, security, HTTPS, users"),
  homeauto: tx("Home Assistant, MQTT, smart home, automation"),
  software: tx("update, version, Klipper, Moonraker, app, Android, restart"),
  camcal: tx("calibration, bed corners, camera position"),
  detector: tx("thresholds, sensitivity, false alarms, motion"),
  recordings: tx("recordings, history, alarms, labels, measure"),
  "camera-timelapse": tx("timelapse, video, frames, render"),
});

/** The pages the search can find: the menu's lines, then the pages inside them (with their parent's name). */
function searchPages(query, settings, backendState) {
  const words = SETTINGS_WORDS();
  const norm = (text) => String(text || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const parts = norm(query).split(/\s+/).filter(Boolean);
  if (!parts.length) return [];
  const all = [
    ...SETTINGS_ENTRIES.map((entry) => ({ ...entry, meta: settingsSummary(entry.id, settings, backendState) })),
    ...AI_SUBPAGES.map((entry) => ({ ...entry, parent: "ai" })),
    ...CAMERA_SUBPAGES.map((entry) => ({ ...entry, parent: "camera" })),
  ];
  return all.filter((entry) => {
    const text = norm([entry.title, entry.meta, words[entry.id], entry.parent && PAGE_TITLES[entry.parent]].join(" "));
    return parts.every((part) => text.includes(part));
  });
}

/** One row of the menu: icon, name, what it is set to now, and a badge when something waits. */
/** The menu's line a page belongs to (a page inside another one: its parent's; a camera of Moonraker: Camera). */
function pageRoot(page) {
  let current = page;
  if (current && current.startsWith("webcam:")) current = "camera";
  for (let guard = 0; current && PAGE_PARENT[current] && guard < 4; guard++) current = PAGE_PARENT[current];
  return current;
}

function SettingsEntry({ entry, settings, backendState, menu }) {
  const active = pageRoot(menu.page) === entry.id; // 1.65: on a computer the list stays beside the page, this line marked
  return h(
    "button",
    { type: "button", className: cx("set-entry", active && "is-active"), "aria-current": active ? "page" : undefined, "data-page": entry.id, onClick: () => menu.goTo(entry.id) },
    h("span", { className: "oui-row__icon oui-row__icon--accent" }, h(entry.icon)),
    h(
      "span",
      { className: "oui-row__text" },
      h("span", { className: "oui-row__name" }, entry.title),
      entry.id === "functions" && !settings.functions.reviewed
        ? h("span", null, h("span", { className: "set-entry__badge set-entry__badge--inline" }, tx("To check"))) // under the name: the long title keeps its room on a narrow phone
        : h("span", { className: "oui-row__meta set-entry__meta" }, settingsSummary(entry.id, settings, backendState)),
    ),
    entry.id === "software" && ((backendState.update.phase === "ok" && Number(backendState.update.raw.commits_behind_count) > 0) || appUpdateWaiting(backendState.app, readInstalledApp())) && h("span", { className: "set-entry__badge" }, tx("New")),
    h("span", { className: "set-entry__go", "aria-hidden": "true" }, h(Icons.Forward)),
  );
}

/** 1.110: a line of the search's results: the page and, for a page inside another, where it is. */
function SettingsFound({ entry, menu }) {
  return h(
    "button",
    { type: "button", className: "set-entry", "data-page": entry.id, "data-found": entry.id, onClick: () => menu.goTo(entry.id) },
    h("span", { className: "oui-row__icon oui-row__icon--accent" }, h(entry.icon || Icons.Sliders)),
    h("span", { className: "oui-row__text" }, h("span", { className: "oui-row__name" }, entry.title), h("span", { className: "oui-row__meta set-entry__meta" }, entry.parent ? tx("in {page}", { page: PAGE_TITLES[entry.parent] }) : entry.meta)),
    h("span", { className: "set-entry__go", "aria-hidden": "true" }, h(Icons.Forward)),
  );
}

function SettingsHome({ menu }) {
  const { settings, sync } = useSettings();
  const [query, setQuery] = useState("");
  const [components, setComponents] = useState(null);
  useEffect(() => {
    let cancelled = false;
    moonrakerComponents().then((found) => !cancelled && setComponents(found));
    return () => {
      cancelled = true;
    };
  }, []);
  const shown = (entry) => !entry.component || (components && components.has(entry.component));
  const mqtt = useSyncExternalStore(mqttStore.subscribe, mqttStore.snapshot);
  useEffect(() => void mqttStore.refresh(), []); // the broker may have dropped since that page was open
  const backendState = { mqtt, version: useBackendVersion(true), update: useProgramUpdate(true), app: useAppRelease(true), access: useAccessStatus(true)[0], recordings: useBackendJson("/api/recordings", true, BACKEND_POLL_MS), camcal: useBackendJson("/api/camera/calibration", true, BACKEND_POLL_MS) };
  return h(
    React.Fragment,
    null,
    h(
      "button",
      { type: "button", className: "set-entry set-entry--guide", "data-page": "setup", onClick: menu.startSetup },
      h("span", { className: "oui-row__icon oui-row__icon--accent" }, h(Icons.Sparkle)),
      h("span", { className: "oui-row__text" }, h("span", { className: "oui-row__name" }, tx("Guided set-up")), h("span", { className: "oui-row__meta set-entry__meta" }, settings.setup.done ? tx("Everything KlippEye needs, step by step: repeat it whenever you want") : tx("Not done yet: everything KlippEye needs, step by step"))),
      !settings.setup.done && h("span", { className: "set-entry__badge" }, tx("Start")),
      h("span", { className: "set-entry__go", "aria-hidden": "true" }, h(Icons.Forward)),
    ),
    h(
      "label",
      { className: "set-search" },
      h(Icons.Search, { size: 18 }),
      h("input", { type: "search", className: "set-search__input", placeholder: tx("Search the settings"), "aria-label": tx("Search the settings"), value: query, onChange: (event) => setQuery(event.target.value), "data-settings-search": "1" }),
    ),
    query.trim() &&
      (() => {
        const found = searchPages(query, settings, backendState);
        return h(
          "section",
          { className: "set-group set-group--menu", "data-group": "found" },
          h("div", { className: "set-group__label" }, found.length ? tx("Found") : tx("Nothing found: try another word")),
          found.length > 0 && h("div", { className: "oui-list" }, found.map((entry) => h(SettingsFound, { key: entry.id, entry, menu }))),
        );
      })(),
    !query.trim() &&
    SETTINGS_GROUPS.map((group) =>
      h(
        "section",
        { key: group.id, className: "set-group set-group--menu", "data-group": group.id },
        h("div", { className: "set-group__label" }, group.title),
        h(
          "div",
          { className: "oui-list" },
          SETTINGS_ENTRIES.filter((entry) => entry.group === group.id && shown(entry)).map((entry) => h(SettingsEntry, { key: entry.id, entry, settings, backendState, menu })),
        ),
      ),
    ),
    h(SyncLine, { sync }),
    h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--block set-reset", onClick: () => menu.ask("reset") }, h(Icons.RotateCcw, { size: 18 }), tx("Restore the initial values")),
  );
}

function SettingsDrawer({ menu, updates, printing, lockReason, homedAxes, busy, actions }) {
  const { settings } = useSettings();
  const { page } = menu;
  const wide = useIsDesktop();
  const touch = useRef(null);
  const panelRef = useRef(null);
  const onTouchStart = (event) => {
    const point = event.touches[0];
    const onControl = event.target && event.target.closest && event.target.closest(SWIPE_IGNORE);
    touch.current = event.touches.length === 1 && !onControl ? { x: point.clientX, y: point.clientY, t: Date.now(), sideways: null } : null;
  };
  // 1.195: the panel follows a finger dragging it to the left, and springs back if the drag does not close it
  const onTouchMove = (event) => {
    const start = touch.current;
    const panel = panelRef.current;
    if (!start || !panel) return;
    const dx = event.touches[0].clientX - start.x;
    const dy = event.touches[0].clientY - start.y;
    if (start.sideways === null && Math.abs(dx) + Math.abs(dy) > 8) start.sideways = Math.abs(dx) > Math.abs(dy) * 2;
    if (!start.sideways) return;
    panel.style.transition = "none";
    panel.style.transform = "translateX(" + Math.min(0, dx) + "px)";
  };
  const settle = () => {
    const panel = panelRef.current;
    if (!panel || !panel.style.transform) return;
    panel.style.transition = "transform var(--oui-dur-spring) var(--oui-spring)";
    panel.style.transform = "";
  };
  const onTouchEnd = (event) => {
    const start = touch.current;
    touch.current = null;
    if (!start) return;
    const point = event.changedTouches[0];
    const dx = point.clientX - start.x;
    if (dx < -SWIPE_CLOSE_PX && Math.abs(dx) > Math.abs(point.clientY - start.y) * 2 && Date.now() - start.t < SWIPE_CLOSE_MAX_MS) menu.close();
    else settle();
  };
  const onTouchCancel = () => {
    touch.current = null;
    settle();
  };
  let body;
  if (page === "printer") body = h(PrinterPage);
  else if (page === "camera") body = h(CamerasPage, { menu });
  else if (page === "printers") body = h(PrintersPage);
  else if (page === "camera-main") body = h(CameraPage);
  else if (page === "camera-timelapse") body = h(CameraTimelapsePage);
  else if (page && page.startsWith(WEBCAM_PAGE_PREFIX)) body = h(WebcamPage, { key: page, uid: page.slice(WEBCAM_PAGE_PREFIX.length), menu });
  else if (page === "network") body = h(NetworkPage);
  else if (page === "zoffset") body = h(ZOffsetPage);
  else if (page === "motion") body = h(React.Fragment, null, h(MotionPage, { lockReason, homedAxes, busy }), h("h3", { className: "fn-section", "data-section": "zoffset" }, h(Icons.Layers, { size: 18 }), "Z-offset"), h(ZOffsetPage));
  else if (page === "macros") body = h(MacrosPage);
  else if (page === "materials") body = h(MaterialsPage);
  else if (page === "notifications") body = h(NotificationsPage, { active: true });
  else if (page === "ai") body = h(AiPage, { active: true, menu });
  else if (page === "detector") body = h(DetectorPage, { active: true });
  else if (page === "recordings") body = h(RecordingsPage, { active: true });
  else if (page === "camcal") body = h(CameraCalibrationPage, { active: true });
  else if (page === "access") body = h(AccessPage, { active: true });
  else if (page === "homeauto") body = h(HomeAutomationPage);
  else if (page === "language") body = h(LanguagePage);
  else if (page === "appearance") body = h(React.Fragment, null, h("h3", { className: "fn-section", "data-section": "printer" }, h(Icons.Cube, { size: 18 }), tx("The printer, on every device")), h(PrinterPage), h("h3", { className: "fn-section", "data-section": "device" }, h(Icons.Sliders, { size: 18 }), tx("On this device")), h(AppearancePage));
  else if (page === "functions") body = h(PrinterFunctionsPage, { printing });
  else if (page === "software") body = h(SoftwarePage, { active: true, menu, updates, printing, actions });
  else body = h(SettingsHome, { menu });
  const title = page ? PAGE_TITLES[page] || webcamPageTitle(page) : tx("Settings");
  // 1.65: a computer gets one panel in the middle of the screen: the list on the left, the page
  // on the right
  if (wide) {
    const inside = page && pageRoot(page) !== page; // a page inside another one: the arrow goes back to it
    return h(
      Layer,
      { className: "drawer-overlay drawer-overlay--panel", label: tx("Settings"), back: false, onClose: () => menu.close() },
      h(
        "aside",
        { className: "drawer drawer--panel" },
        h(
          "nav",
          { className: "drawer__side", "aria-label": tx("Settings") },
          h("div", { className: "drawer__head" }, h(PrinterLogo, { id: settings.printer.brand, className: "drawer__logo" }), h("div", { className: "drawer__brand" }, tx("Settings")), h(HelpButton, { page: "home", className: "drawer__help" })),
          h("div", { className: "drawer__list" }, h(SettingsHome, { menu })),
        ),
        h(
          "section",
          { className: "drawer__main" },
          h(
            "div",
            { className: "drawer__head" },
            inside && h("button", { type: "button", className: "header-btn drawer__btn", "aria-label": tx("Back"), onClick: () => goBack() }, h(Icons.Back)),
            h("div", { className: "drawer__title" }, page ? title : ""),
            page && h(HelpButton, { page, className: "drawer__help" }),
            h("button", { type: "button", className: "header-btn drawer__btn", "aria-label": tx("Close"), onClick: menu.close }, h(Icons.Close)),
          ),
          page
            ? h("div", { className: "drawer__body", key: page, "data-way": menu.way || undefined }, body)
            : h("div", { className: "drawer__body drawer__placeholder", key: "none" }, h(Icons.Sliders, { size: 28 }), h("p", null, tx("Choose a page on the left."))),
        ),
      ),
    );
  }
  return h(
    Layer,
    { className: "drawer-overlay", label: tx("Settings"), back: false, onClose: () => menu.close() },
    h(
      "aside",
      // 1.65: on a phone a page fills the screen (the list is the side panel)
      { className: cx("drawer", page && "drawer--full"), ref: panelRef, onTouchStart, onTouchMove, onTouchEnd, onTouchCancel },
      h(
        "div",
        { className: "drawer__head" },
        page
          ? h("button", { type: "button", className: "header-btn drawer__btn", "aria-label": tx("Back"), onClick: () => goBack() }, h(Icons.Back))
          : h(PrinterLogo, { id: settings.printer.brand, className: "drawer__logo" }),
        h("div", { className: "drawer__title" }, title),
        h(HelpButton, { page: page || "home", className: "drawer__help" }),
        h("button", { type: "button", className: "header-btn drawer__btn", "aria-label": tx("Close"), onClick: menu.close }, h(Icons.Close)),
      ),
      h("div", { className: "drawer__body", key: page || "home", "data-way": menu.way || undefined }, body),
    ),
  );
}

/** The menu and its two questions (kept outside the menu: a layer inside it would be cut by its blur). */
function SettingsMenuLayer({ menu, updates, printing, lockReason, homedAxes, busy, actions }) {
  const { update, reset } = useSettings();
  return h(
    React.Fragment,
    null,
    h(Presence, null, menu.open && h(SettingsDrawer, { menu, updates, printing, lockReason, homedAxes, busy, actions })),
    h(ConfirmDialog, {
      open: menu.question === "reset",
      tone: "danger",
      icon: h(Icons.RotateCcw),
      title: tx("Restore the settings?"),
      subtitle: tx("Camera, addresses, Z-offset steps, notifications, AI monitor"),
      message: tx("All settings go back to the initial values, on every device. Confirm?"),
      confirmLabel: tx("Restore"),
      onConfirm: () => {
        menu.ask(null);
        reset();
      },
      onCancel: () => menu.ask(null),
    }),
    h(ConfirmDialog, {
      open: menu.question === "autoCancel",
      tone: "danger",
      icon: h(Icons.Warning),
      title: tx("Cancel prints by itself?"),
      subtitle: tx("Automatic action of the AI monitor"),
      message: tx("If the AI suggests CANCEL, the Raspberry stops the print right away. The AI can be wrong and a cancelled print cannot be recovered. Turn it on?"),
      confirmLabel: tx("Turn on"),
      onConfirm: () => {
        menu.ask(null);
        update((draft) => (draft.ai.autoCancel = true));
      },
      onCancel: () => menu.ask(null),
    }),
  );
}
