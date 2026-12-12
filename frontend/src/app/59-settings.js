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

  const goTo = (next) => {
    if (next !== page) history.current.push(page);
    setPage(next);
  };
  const back = () => setPage(history.current.length ? history.current.pop() : PAGE_PARENT[page] || (page && page.startsWith("webcam:") ? "camera" : null));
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
    show: () => {
      history.current = [];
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
      setPage(id);
      setOpen(true);
    },
    goTo,
    back,
    ask: setQuestion,
  };
}

/* ---------------------------------------------------------------------------
   Controls
   ------------------------------------------------------------------------- */

/** A line with a switch: the whole row is the button. */
function SwitchRow({ title, detail, checked, onChange, danger, disabled }) {
  return h(
    "button",
    {
      type: "button",
      role: "switch",
      "aria-checked": checked,
      disabled,
      className: cx("set-switch", checked && "is-on", danger && "set-switch--danger"),
      onClick: () => onChange(!checked),
    },
    h("span", { className: "set-switch__text" }, h("span", { className: "set-switch__title" }, title), detail && h("span", { className: "set-switch__detail" }, detail)),
    h("span", { className: "oui-switch" }, h("span", { className: "oui-switch__knob" })),
  );
}

/** One choice among several, as rows with a tick. */
function ChoiceRows({ options, value, onChange, label }) {
  return h(
    "div",
    { className: "oui-list", role: "radiogroup", "aria-label": label },
    options.map((option) =>
      h(
        "button",
        { key: option.id, type: "button", role: "radio", "aria-checked": option.id === value, className: cx("set-choice", option.id === value && "is-selected"), onClick: () => onChange(option.id) },
        h("span", { className: "set-switch__text" }, h("span", { className: "set-switch__title" }, option.label), option.detail && h("span", { className: "set-switch__detail" }, option.detail)),
        h("span", { className: "set-choice__tick", "aria-hidden": "true" }, option.id === value && h(Icons.Check, { size: 18 })),
      ),
    ),
  );
}

/** A few short choices side by side. */
function ChipChoice({ options, value, onChange, label }) {
  return h(
    "div",
    { className: "set-chips", role: "group", "aria-label": label },
    options.map((option) => h("button", { key: option.id, type: "button", className: cx("oui-chip", option.id === value && "is-selected"), "aria-pressed": option.id === value, onClick: () => onChange(option.id) }, option.label)),
  );
}

/**
 * A text field that takes what is typed once it is a valid value and the typing has stopped (not at every key: the
 * camera would reload at each step of "192.168.1.17"). `validate(text)` returns the cleaned value or null.
 * A value that is wrong when the field is left goes back to the last good one.
 */
function TextSetting({ label, value, validate, onCommit, hint, error, placeholder, inputMode, id }) {
  const [draft, setDraft] = useState(value);
  const [focused, setFocused] = useState(false);
  const pending = useRef(null); // the value waiting for the typing to stop
  const timer = useRef(0);
  const commitRef = useRef(null);
  commitRef.current = (text) => {
    const clean = validate(text);
    if (clean !== null && clean !== value) onCommit(clean);
  };

  useEffect(() => {
    if (!focused) setDraft(value);
  }, [value, focused]);
  useEffect(
    () => () => {
      if (pending.current !== null) commitRef.current(pending.current); // the menu closed while typing
    },
    [],
  );

  const flush = () => {
    clearTimeout(timer.current);
    if (pending.current !== null) {
      const text = pending.current;
      pending.current = null;
      commitRef.current(text);
    }
  };
  const change = (text) => {
    setDraft(text);
    pending.current = text;
    clearTimeout(timer.current);
    timer.current = setTimeout(flush, SETTINGS_TYPING_MS);
  };
  const invalid = validate(draft) === null;
  return h(
    "label",
    { className: cx("set-field", "set-field--float", (focused || draft !== "") && "is-floated") },
    h("span", { className: "set-field__label" }, label),
    h("input", {
      id,
      className: cx("oui-field", "set-field__input", invalid && "is-invalid"),
      value: draft,
      placeholder,
      inputMode: inputMode || "text",
      autoCapitalize: "off",
      autoCorrect: "off",
      spellCheck: false,
      "aria-invalid": invalid,
      onChange: (event) => change(event.target.value),
      onFocus: () => setFocused(true),
      onBlur: () => {
        flush();
        setFocused(false);
      },
      onKeyDown: (event) => event.key === "Enter" && event.currentTarget.blur(),
    }),
    invalid && error ? h("span", { className: "set-field__error", role: "alert" }, error) : hint && h("span", { className: "set-field__hint" }, hint),
  );
}

/** A group of a settings page; `help` ([page, section]) puts a small "?" next to its title that opens the guide there (59j). */
const SettingsGroup = ({ title, children, note, help }) =>
  h(
    "section",
    { className: "set-group" },
    title && h("div", { className: cx("set-group__label", help && "set-group__label--help") }, h("span", null, title), help && h(HelpButton, { page: help[0], section: help[1], className: "help-btn--small" })),
    children,
    note && h("p", { className: "set-group__note" }, note),
  );

/* ---------------------------------------------------------------------------
   Pages
   ------------------------------------------------------------------------- */

/** What the service on the Raspberry says about itself, as one line. */
function ServiceLine({ status, installCommand }) {
  const now = Date.now() / 1000;
  if (status === undefined) return h("div", { className: "set-status" }, h("span", { className: "set-status__dot" }), tx("Checking the service on the Raspberry…"));
  if (status === null) {
    return h(
      "div",
      { className: "set-status set-status--warn" },
      h("span", { className: "set-status__dot" }),
      h(
        "span",
        { "data-service": "missing" },
        tx("The notification service has not shown up yet. Run once on the Raspberry"),
        " ",
        h("code", null, (installCommand || "bash ~/klippeye/scripts/install.sh") + (backendInstance ? " --instance " + backendInstance : "")),
        " ",
        tx("(it installs it), then check with"),
        " ",
        h("code", null, "klippeye " + (backendInstance ? "--instance " + backendInstance + " " : "") + "status"),
        ". ",
        tx("Without it these choices have no effect."),
      ),
    );
  }
  const age = Math.max(0, now - (Number(status.seen) || 0));
  const alive = age < NOTIFIER_ALIVE_S;
  const when = age < 90 ? tx("just now") : age < 5400 ? tx("{count} min ago", { count: Math.round(age / 60) }) : tx("{count} h ago", { count: Math.round(age / 3600) });
  return h(
    "div",
    { className: cx("set-status", alive ? "set-status--ok" : "set-status--warn") },
    h("span", { className: "set-status__dot" }),
    alive
      ? tx("Service running • version {version} • seen {when}", { version: status.version || "?", when })
      : backendInstance
        ? tx("The service does not answer (last seen {when}): restart it from Settings → Updates, or check with  klippeye --instance {name} status", { when, name: backendInstance })
        : tx("The service does not answer (last seen {when}): restart it from Settings → Updates, or check with  klippeye status", { when }),
  );
}

const ACTION_TEXT = { pause: tx("Last automatic action: print paused"), cancel: tx("Last automatic action: print cancelled") };
/** "Ultima azione automatica: stampa messa in pausa (14:03)" from the service's report, or "". */
function lastActionText(status) {
  const last = status && status.lastAction;
  if (!isPlainObject(last) || !ACTION_TEXT[last.kind]) return "";
  const when = last.at ? new Date(Number(last.at) * 1000).toLocaleString(LOCALE, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
  return ACTION_TEXT[last.kind] + (last.ok === false ? tx(" (failed)") : "") + (when ? " • " + when : "");
}

/* ---- Printer ---- */
/** How the top bar and the tab will look: the logo (when there is one) and the name. */
function PrinterPreview({ printer }) {
  return h(
    "div",
    { className: "set-brand-preview", "aria-label": tx("Preview of the top bar") },
    h(PrinterLogo, { id: printer.brand, className: "app-header__logo" }),
    isKlippEyeWordmark(printer) ? h("span", { className: "app-header__name" }, "Klipp", h("span", { className: "app-header__eye" }, "Eye")) : h("span", { className: "app-header__name" }, printerName(printer)),
  );
}

/** 1.67: a webcam's shape ("16:9", "4:3") as a number (width / height), or 16 / 9. */
function cameraRatio(text) {
  const match = /^\s*(\d+(?:\.\d+)?)\s*[:/x]\s*(\d+(?:\.\d+)?)\s*$/.exec(String(text || ""));
  const ratio = match ? Number(match[1]) / Number(match[2]) : 0;
  return ratio > 0.3 && ratio < 4 ? ratio : 16 / 9;
}

function PrinterPage() {
  const { settings, update } = useSettings();
  const logos = usePrinterLogos();
  const printer = settings.printer;
  const brand = printerBrand(printer.brand);
  useEffect(() => {
    loadLogoFiles(true); // a logo file added to the repository since the page opened
  }, []);
  return h(
    React.Fragment,
    null,
    h(SettingsGroup, { title: tx("Preview"), note: tx("This is how the top bar and the browser tab look (title: {title}).", { title: printerName(printer) }) }, h(PrinterPreview, { printer })),
    h(
      SettingsGroup,
      { title: "Logo" },
      h(
        "div",
        { className: "oui-list", role: "radiogroup", "aria-label": "Logo" },
        PRINTER_BRANDS.map((item) =>
          h(
            "button",
            { key: item.id, type: "button", role: "radio", "data-brand": item.id, "aria-checked": item.id === printer.brand, className: cx("set-choice", item.id === printer.brand && "is-selected"), onClick: () => update((draft) => (draft.printer.brand = item.id)) },
            h("span", { className: "set-brand__logo" }, logos[item.id] ? h("img", { src: logos[item.id], alt: "" }) : h("span", { className: "set-brand__none", "aria-hidden": "true" }, "—")),
            h("span", { className: "set-switch__text" }, h("span", { className: "set-switch__title" }, item.label), h("span", { className: "set-switch__detail" }, logos[item.id] ? item.detail : tx("Logo not uploaded yet: only the name is shown (see logos/README.md)"))),
            h("span", { className: "set-choice__tick", "aria-hidden": "true" }, item.id === printer.brand && h(Icons.Check, { size: 18 })),
          ),
        ),
      ),
    ),
    h(
      SettingsGroup,
      { title: tx("Name") },
      h(TextSetting, {
        key: printer.brand,
        label: tx("Printer name"),
        value: printer.name,
        validate: cleanPrinterName,
        placeholder: brand.label,
        error: tx("At most {max} characters: letters, digits, space and . _ - '", { max: PRINTER_NAME_MAX }),
        hint: tx("Shown in the top bar and in the browser tab. Leave it empty to use «{brand}» (example: {brand}.287).", { brand: brand.label }),
        onCommit: (value) => update((draft) => (draft.printer.name = value)),
      }),
    ),
  );
}

/* ---- Camera ---- */
const WEBCAM_SERVICE_METHODS = { mjpegstreamer: "mjpeg", "uv4l-mjpeg": "mjpeg", ipstream: "mjpeg", "mjpegstreamer-adaptive": "adaptive", "webrtc-camerastreamer": "webrtc", iframe: "iframe" };

/** The webcams configured on the printer (Moonraker keeps them), as [{ name, service, method, address, flipH, flipV, fps }]; `method` is "" when this dashboard cannot show that kind. */
async function loadPrinterWebcams() {
  const json = await fetchJson("/server/webcams/list", { timeout: SETTINGS_DB_TIMEOUT_MS });
  const list = json && json.result && Array.isArray(json.result.webcams) ? json.result.webcams : [];
  return list
    .filter((cam) => isPlainObject(cam) && cam.enabled !== false)
    .map((cam) => {
      const method = WEBCAM_SERVICE_METHODS[String(cam.service || "").toLowerCase()] || "";
      const address = cleanCameraAddress(method === "adaptive" ? cam.snapshot_url || cam.stream_url : cam.stream_url);
      return { name: String(cam.name || tx("Camera")), service: String(cam.service || ""), method: address ? method : "", address, snapshot: cleanCameraAddress(cam.snapshot_url) || "", flipH: cam.flip_horizontal === true, flipV: cam.flip_vertical === true, rotation: [90, 180, 270].includes(Number(cam.rotation)) ? Number(cam.rotation) : 0, fps: Number(cam.target_fps) || 0, ratio: cameraRatio(cam.aspect_ratio) };
    });
}

function PrinterWebcamImport({ onPick }) {
  const [state, setState] = useState({ phase: "idle", cams: [], message: "" });
  const load = async () => {
    setState({ phase: "loading", cams: [], message: "" });
    try {
      const cams = await loadPrinterWebcams();
      setState(cams.length ? { phase: "list", cams, message: "" } : { phase: "none", cams: [], message: tx("The printer has no cameras set up.") });
    } catch (error) {
      setState({ phase: "none", cams: [], message: tx("Cannot read the printer's cameras.") });
    }
  };
  return h(
    SettingsGroup,
    { title: tx("From the printer"), note: tx("Takes method and address from the cameras already set up on the printer (Moonraker keeps them).") },
    state.phase === "list"
      ? h(
          "div",
          { className: "oui-list" },
          state.cams.map((cam, index) =>
            h(
              "button",
              { key: index, type: "button", className: "set-choice", disabled: !cam.method, onClick: () => onPick(cam) },
              h("span", { className: "set-switch__text" }, h("span", { className: "set-switch__title" }, cam.name), h("span", { className: "set-switch__detail" }, cam.method ? cam.service + " • " + cam.address : cam.service + tx(" • not supported here"))),
            ),
          ),
        )
      : h("button", { type: "button", className: "oui-btn oui-btn--block", disabled: state.phase === "loading", onClick: load }, h(Icons.Download, { size: 18 }), state.phase === "loading" ? tx("Reading…") : tx("Import from the printer")),
    state.message && h("p", { className: "set-group__note set-group__note--warn", role: "status" }, state.message),
  );
}

/**
 * The camera's single photo (1.23): the AI monitor, the camera calibration and the recordings take it (later the timelapse
 * too). Automatic from the camera's address, or chosen by hand; "Try" shows the photo exactly as the Raspberry gets it.
 */
function SnapshotSetting({ camera, update }) {
  const automatic = defaultSnapshot(camera);
  const [trial, setTrial] = useState(null); // null | { phase: "loading" | "ok" | "error", src, text }
  const tryIt = async () => {
    const address = snapshotAddress(camera);
    setTrial({ phase: "loading" });
    try {
      const response = await fetchFresh("/api/camera/snapshot?url=" + encodeURIComponent(address), { timeout: 12000 });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        return setTrial({ phase: "error", text: data.error || "HTTP " + response.status });
      }
      const blob = await response.blob();
      setTrial({ phase: "ok", src: URL.createObjectURL(blob), text: response.headers.get("X-Snapshot-Url") || address });
    } catch (error) {
      setTrial({ phase: "error", text: tx("the KlippEye service does not answer") });
    }
  };
  useEffect(() => () => trial && trial.src && URL.revokeObjectURL(trial.src), [trial]);
  return h(
    SettingsGroup,
    { title: tx("Snapshot (single photo)"), help: ["camera", "snapshot"], note: tx("The photo the AI monitor and the camera calibration take. Empty: automatic, from the address above.") },
    h(TextSetting, {
      key: camera.method + "|" + (camera.urls[camera.method] || ""),
      label: tx("Snapshot address"),
      value: camera.snapshot,
      validate: (text) => (typeof text === "string" && text.trim() === "" ? "" : cleanCameraAddress(text)),
      error: tx("Write a path that starts with / (like /webcam/?action=snapshot) or a full address http://…"),
      placeholder: automatic,
      inputMode: "url",
      onCommit: (value) => update((draft) => (draft.camera.snapshot = value)),
    }),
    h("p", { className: "set-group__note", "data-snapshot-now": snapshotAddress(camera) }, camera.snapshot ? tx("In use: {address} (chosen)", { address: camera.snapshot }) : tx("In use: {address} (automatic)", { address: automatic })),
    h(
      "div",
      { className: "oui-btn-row" },
      h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-snapshot-try": "1", disabled: trial && trial.phase === "loading", onClick: tryIt }, h(Icons.Camera, { size: 16 }), trial && trial.phase === "loading" ? tx("Taking the photo…") : tx("Try: take a photo")),
      camera.snapshot && h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--quiet", onClick: () => update((draft) => (draft.camera.snapshot = "")) }, h(Icons.RotateCcw, { size: 16 }), tx("Back to automatic")),
    ),
    trial && trial.phase === "ok" && h("img", { className: "set-snapshot", src: trial.src, alt: tx("The photo taken by the Raspberry"), "data-snapshot-ok": "1" }),
    trial && trial.phase === "ok" && h("div", { className: "set-status set-status--ok" }, h("span", { className: "set-status__dot" }), tx("The Raspberry gets the photo: the AI monitor will see this.")),
    trial && trial.phase === "error" && h("p", { className: "set-field__error", role: "alert", "data-snapshot-error": "1" }, tx("No photo: {error}", { error: trial.text })),
  );
}

/** The main camera (1.59: a page of Settings → Camera, which lists every camera; see 59p-cameras-settings.js). */
function CameraPage() {
  const { settings, update } = useSettings();
  const camera = settings.camera;
  const method = CAMERA_METHODS.find((item) => item.id === camera.method);
  const address = camera.urls[camera.method];
  const isDefault = address === SETTINGS_DEFAULTS.camera.urls[camera.method];
  const pick = (cam) =>
    update((draft) => {
      draft.camera.method = cam.method;
      draft.camera.urls[cam.method] = cam.address;
      draft.camera.snapshot = cam.snapshot; // the webcam's own snapshot address ("" = automatic)
      draft.camera.flipH = cam.flipH;
      draft.camera.flipV = cam.flipV;
      if (cam.method === "adaptive" && cam.fps) draft.camera.fps = cam.fps;
    });
  return h(
    React.Fragment,
    null,
    h(SettingsGroup, { title: tx("Method"), help: ["camera", "method"] }, h(ChoiceRows, { label: tx("Method"), options: CAMERA_METHODS, value: camera.method, onChange: (id) => update((draft) => (draft.camera.method = id)) })),
    h(
      SettingsGroup,
      { title: tx("Address") },
      h(TextSetting, {
        key: camera.method,
        label: method.field,
        value: address,
        validate: cleanCameraAddress,
        error: tx("Write a path that starts with / (like /webcam/webrtc) or a full address http://…"),
        hint: tx("A path on the printer (/webcam/…) or a full address http://…"),
        inputMode: "url",
        onCommit: (value) => update((draft) => (draft.camera.urls[camera.method] = value)),
      }),
      !isDefault && h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm set-inline-btn", onClick: () => update((draft) => (draft.camera.urls[camera.method] = SETTINGS_DEFAULTS.camera.urls[camera.method])) }, h(Icons.RotateCcw, { size: 16 }), tx("Restore the default address")),
    ),
    camera.method === "adaptive" &&
      h(
        SettingsGroup,
        { title: tx("Frames per second"), note: tx("More frames per second = smoother, but more traffic. On a slow network 2–5 are enough.") },
        h(
          "div",
          { className: "set-stepper" },
          h("button", { type: "button", className: "oui-btn", "aria-label": tx("Fewer frames"), disabled: camera.fps <= CAMERA_FPS_MIN, onClick: () => update((draft) => (draft.camera.fps -= 1)) }, "−"),
          h("div", { className: "set-stepper__value" }, camera.fps, h("span", null, " foto/s")),
          h("button", { type: "button", className: "oui-btn", "aria-label": tx("More frames"), disabled: camera.fps >= CAMERA_FPS_MAX, onClick: () => update((draft) => (draft.camera.fps += 1)) }, "+"),
        ),
      ),
    h(
      SettingsGroup,
      { title: tx("Image") },
      h(
        "div",
        { className: "oui-list" },
        h(SwitchRow, { title: tx("Mirror (horizontal)"), detail: tx("Left and right swapped"), checked: camera.flipH, onChange: (value) => update((draft) => (draft.camera.flipH = value)) }),
        h(SwitchRow, { title: tx("Flip (vertical)"), detail: tx("Top and bottom swapped"), checked: camera.flipV, onChange: (value) => update((draft) => (draft.camera.flipV = value)) }),
      ),
    ),
    h(SnapshotSetting, { camera, update }),
    h(PrinterWebcamImport, { onPick: pick }),
  );
}

/* ---- Addresses ---- */
const cleanHostOrEmpty = (value) => (typeof value === "string" && value.trim() === "" ? "" : cleanHost(value));

const APP_ADDRESSES_NOTES = {
  browser: tx("The Android app connects to these same addresses: every change applies from its next start."),
  old: tx("This version of the app has the addresses built in: update it (Settings → Updates → Android app) to take them from here."),
  refused: tx("The app did not accept these addresses: they must be private network addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x, ZeroTier). The last accepted pair will be used."),
  ok: tx("The Android app will use these addresses at its next start."),
  waiting: tx("The Android app uses the addresses saved on the Raspberry: it gets them as soon as they are known."),
};

/** What the Android app does with the addresses above (app/16-settings.js tells it about them). */
function AppAddressesNote({ state }) {
  const note = APP_ADDRESSES_NOTES[state] || APP_ADDRESSES_NOTES.browser;
  if (state === "ok") return h("div", { className: "set-status set-status--ok" }, h("span", { className: "set-status__dot" }), note);
  return h("p", { className: cx("set-group__note", (state === "old" || state === "refused") && "set-group__note--warn") }, note);
}

function NetworkPage() {
  const { settings, update } = useSettings();
  const { localIp, externalIp, route } = settings.network;
  const using = pickCameraHost(settings);
  const routes = [
    { id: "auto", label: tx("Automatic"), detail: tx("The one of the network you opened the dashboard from") },
    { id: "local", label: tx("Always local"), detail: localIp || tx("not set: this address") },
    { id: "external", label: tx("Always external"), detail: externalIp || tx("not set: this address") },
  ];
  return h(
    React.Fragment,
    null,
    h(
      SettingsGroup,
      { title: tx("Addresses of the Raspberry"), help: ["network", "what"], note: tx("Only the address, without http:// and without port (unless the camera is on a port other than 80). Empty: the address you opened the dashboard at.") },
      h(TextSetting, {
        label: tx("Local IP (home network)"),
        value: localIp,
        validate: cleanHostOrEmpty,
        error: tx("Not a valid address (example: 192.168.1.17)"),
        placeholder: tx("example: 192.168.1.17"),
        inputMode: "decimal",
        onCommit: (value) => update((draft) => (draft.network.localIp = value)),
      }),
      h(TextSetting, {
        label: tx("External IP (ZeroTier, VPN)"),
        value: externalIp,
        validate: cleanHostOrEmpty,
        error: tx("Not a valid address (example: 172.25.10.20)"),
        placeholder: tx("only with ZeroTier, Tailscale or a VPN"),
        inputMode: "decimal",
        onCommit: (value) => update((draft) => (draft.network.externalIp = value)),
      }),
    ),
    h(SettingsGroup, { title: tx("For the camera use") }, h(ChoiceRows, { label: tx("Camera address"), options: routes, value: route, onChange: (id) => update((draft) => (draft.network.route = id)) })),
    h("div", { className: "set-status set-status--ok" }, h("span", { className: "set-status__dot" }), using.side === "same" ? tx("The camera now uses the address of this page: {host}", { host: using.host }) : using.side === "local" ? tx("The camera now uses the local address {host}", { host: using.host }) : tx("The camera now uses the external address {host}", { host: using.host })),
    h(AppAddressesNote, { state: appAddressesState(settings) }),
    h(ZeroTierGuide),
  );
}

/**
 * 1.113: how to reach the printer from outside home with ZeroTier, step by step (free for up to 10 devices). The
 * steps follow the guide of Pi My Life Up, credited with its link.
 */
const ZEROTIER_SOURCE = "https://pimylifeup.com/raspberry-pi-zerotier/";
const ZEROTIER_INSTALL = [
  "sudo apt update",
  "curl https://raw.githubusercontent.com/zerotier/ZeroTierOne/master/doc/contact%40zerotier.com.gpg | gpg --dearmor | sudo tee /usr/share/keyrings/zerotierone-archive-keyring.gpg >/dev/null",
  "RELEASE=$(lsb_release -cs)",
  'echo "deb [signed-by=/usr/share/keyrings/zerotierone-archive-keyring.gpg] http://download.zerotier.com/debian/$RELEASE $RELEASE main" | sudo tee /etc/apt/sources.list.d/zerotier.list',
  "sudo apt update",
  "sudo apt install -y zerotier-one",
].join("\n");

function ZeroTierGuide() {
  const step = (n, title, ...body) =>
    h("li", { className: "zt-step", "data-zt-step": n }, h("div", { className: "zt-step__title" }, title), ...body);
  const p = (text) => h("p", { className: "zt-step__text" }, text);
  return h(
    "details",
    { className: "zt-guide", "data-zerotier-guide": "" },
    h("summary", { className: "zt-guide__summary" }, h(Icons.Network, { size: 18 }), h("span", null, tx("From outside home with ZeroTier: the guide"))),
    h(
      "div",
      { className: "zt-guide__body" },
      p(tx("ZeroTier joins the Raspberry, your phone and your computer in a private network of their own, wherever they are: the dashboard opens from outside home as it does at home. Free for up to 10 devices.")),
      h(
        "ol",
        { className: "zt-steps" },
        step(1, tx("Create the network"), p(tx("On my.zerotier.com make a free account, confirm the e-mail, then tap «Create A Network». Copy its «Network ID» (16 letters and digits): it is needed below."))),
        step(
          2,
          tx("Install ZeroTier on the Raspberry"),
          p(tx("Open a terminal on the Raspberry (SSH) and run these commands one after the other:")),
          h(CodeBlock, { code: ZEROTIER_INSTALL, lang: "bash" }),
        ),
        step(
          3,
          tx("Join the network"),
          p(tx("Put your Network ID in place of NETWORK_ID; the answer is «200 join OK».")),
          h(CodeBlock, { code: "sudo zerotier-cli join NETWORK_ID", lang: "bash" }),
        ),
        step(
          4,
          tx("Let the Raspberry in"),
          p(tx("On my.zerotier.com open the network: under «Members» tick «Auth» on the Raspberry's line and give it a name. After a few seconds «Managed IPs» shows its address (for example 172.25.10.20). To check it from the Raspberry:")),
          h(CodeBlock, { code: "sudo zerotier-cli listnetworks", lang: "bash" }),
        ),
        step(5, tx("Add the phone and the computer"), p(tx("Install the «ZeroTier One» app (Android, iPhone, Windows, macOS), join the same Network ID, then tick «Auth» on their lines too, as in step 4."))),
        step(6, tx("Tell KlippEye"), p(tx("Write the Raspberry's ZeroTier address in «External IP (ZeroTier, VPN)» above. With «Camera address: Automatic» the camera picks the right one by itself, at home and outside."))),
      ),
      h(
        "p",
        { className: "oui-caption zt-guide__credit" },
        tx("Steps based on the guide «Running ZeroTier on the Raspberry Pi» by Pi My Life Up:") + " ",
        h("a", { href: ZEROTIER_SOURCE, target: "_blank", rel: "noopener noreferrer" }, "pimylifeup.com"),
      ),
    ),
  );
}

/* ---- Z-offset ---- */
const parseStepText = (text) => {
  const number = Number(String(text).trim().replace(",", "."));
  return text.trim() !== "" && Number.isFinite(number) && number >= Z_STEP_MIN && number <= Z_STEP_MAX ? Math.round(number * 1000) / 1000 : null;
};

/** One line for the menu: what Z moves and the steps. */
function motionSummary(motion) {
  const z = motion.zMoves === "bed" ? tx("Z moves the bed") : motion.zMoves === "toolhead" ? tx("Z moves the toolhead") : tx("Z: automatic");
  return z + " • XY " + MOTION_BASE_STEPS.concat(motion.xyExtra).join("·") + " • Z " + MOTION_BASE_STEPS.concat(motion.zExtra).join("·") + " mm";
}

/** 1.184.0: Shake&Tune's vibrations profile: the speed ranges with the least vibration, for the slicer (nothing is written to the printer). */
const VIBRATIONS_FIELDS = [
  { key: "MAX_SPEED", label: () => tx("Highest speed"), unit: "mm/s" },
  { key: "SPEED_INCREMENT", label: () => tx("Speed step"), unit: "mm/s" },
  { key: "SIZE", label: () => tx("Size of the figure"), unit: "mm" },
  { key: "Z_HEIGHT", label: () => tx("Measuring height (Z)"), unit: "mm" },
  { key: "ACCEL", label: () => tx("Acceleration"), unit: "mm/s²" },
];

function SpeedsToAvoid({ lockReason, homedAxes, busy }) {
  const guest = useAccessRole() === "guest";
  const caps = usePrinterCapabilities();
  const tune = Boolean(caps.shaper && caps.shaper.shaketune);
  const [state, setState] = useState(null); // null: not read; { failed } or { results, pngs, folder }
  const [params, setParams] = useState({});
  const [asking, setAsking] = useState(false);
  const [wait, setWaitState] = useState(() => {
    const kept = storage.getJson(SHAPER_WAIT_KEY); // the lock of the input shaper card: a profile shakes the printer too
    return kept && Date.now() - kept.since < shaperWaitMs(kept) ? kept : null;
  });
  const setWait = (next) => (storage.set(SHAPER_WAIT_KEY, JSON.stringify(next)), setWaitState(next));
  const load = async () => {
    try {
      const response = await fetchFresh("/api/tune/results?kind=vibrations");
      if (!response.ok) throw new Error(await responseError(response));
      setState(await response.json());
    } catch (problem) {
      setState((was) => was || { failed: true });
    }
  };
  useEffect(() => {
    if (tune) load();
  }, [tune]);
  useBusyEnded(busy, load, Boolean(wait)); // 1.185.0
  const result = state && state.results ? state.results.filter((one) => one.kind === "vibrations").pop() : null;
  const time = result ? result.time : 0;
  useEffect(() => {
    if (!wait) return undefined;
    const timer = window.setTimeout(() => setWait(null), Math.max(0, shaperWaitMs(wait) - (Date.now() - wait.since)));
    return () => window.clearTimeout(timer);
  }, [Boolean(wait)]);
  useEffect(() => {
    if (wait && wait.vibrationsKnown !== undefined && time !== wait.vibrationsKnown) setWait(null); // a newer profile arrived
  }, [time]);
  if (!tune) return null;
  const values = VIBRATIONS_FIELDS.map((field) => [field.key, shaperParamValue(params, field.key, {})]);
  const invalid = values.some(([, value]) => value === false);
  const homed = ["x", "y", "z"].every((name) => (homedAxes || "").includes(name));
  const reason = lockReason || (!state ? tx("Waiting for the printer status") : null); // the lock needs the result known at the tap
  const make = async () => {
    setAsking(false);
    if (reason || invalid || (await refusedBusy())) return;
    fireGcode((homed ? "" : "G28\n") + "CREATE_VIBRATIONS_PROFILE" + values.filter(([, value]) => typeof value === "number").map(([key, value]) => " " + key + "=" + value).join(""));
    setWait({ since: Date.now(), vibrationsKnown: time });
    toast.notice(tx("Making the profile: the printer moves for several minutes, then the result appears here."), 8000);
  };
  const number = (value) => value.toLocaleString(LOCALE, { maximumFractionDigits: 1 });
  const ranges = result ? result.good_speeds.map(([from, to]) => number(from) + "–" + number(to) + " mm/s") : [];
  const graph = result && state.folder !== null && state.folder !== undefined ? ((state.pngs || {}).vibrations || [])[0] : null;
  const graphUrl = graph ? phaseFileUrl("config", [state.folder, "vibrations"].filter((part) => part && part !== ".").join("/"), graph) : null;
  return h(
    SettingsGroup,
    { title: tx("Speeds with the least vibration"), note: tx("Advice for the slicer: nothing is written to the printer. Empty fields use Shake&Tune's own values.") },
    state && state.failed && h("div", { className: "oui-caption" }, tx("Shake&Tune's vibrations profile could not be read.")),
    ranges.length > 0 && h("div", { className: "oui-list", "data-speeds": "1" }, ranges.map((text, index) => h("div", { key: index, className: "oui-list__row" }, text))),
    result && result.symmetry !== null && result.symmetry !== undefined && h("div", { className: "oui-caption", "data-speeds-symmetry": "1" }, tx("Symmetry: {percent} %", { percent: number(result.symmetry) })),
    graphUrl && h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-speeds-graph": "1", onClick: () => openPhoto(graphUrl, tx("Shake&Tune vibrations graph")) }, tx("Open the picture")),
    !guest &&
      h(
        React.Fragment,
        null,
        h(
          "div",
          { className: "set-grid" },
          VIBRATIONS_FIELDS.map((field) =>
            h(
              "label",
              { key: field.key, className: "set-field" },
              h("span", { className: "set-field__label" }, field.label() + " (" + field.unit + ")"),
              h("input", {
                className: cx("oui-field", "oui-field--num", "set-field__input", shaperParamValue(params, field.key, {}) === false && "is-invalid"),
                "data-speeds-field": field.key,
                value: params[field.key] || "",
                inputMode: "decimal",
                placeholder: "—",
                autoCapitalize: "off",
                autoCorrect: "off",
                spellCheck: false,
                onChange: (event) => setParams({ ...params, [field.key]: event.target.value }),
              }),
            ),
          ),
        ),
        h("div", { className: "oui-btn-row" }, h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-speeds-make": "1", disabled: Boolean(reason) || invalid, onClick: askFree(() => setAsking(true)) }, tx("Make a new profile"))),
        reason && h("div", { className: "oui-caption" }, reason),
      ),
    createPortal(
      h(ConfirmDialog, {
        open: asking,
        icon: h(Icons.Refresh),
        title: tx("Make a vibrations profile?"),
        subtitle: tx("Resonance measurement"),
        message: (homed ? "" : tx("The printer first homes its axes. ")) + tx("The toolhead moves over its whole speed range and the printer shakes loudly for several minutes: keep the bed clear."),
        confirmLabel: tx("Make"),
        onConfirm: make,
        onCancel: () => setAsking(false),
      }),
      document.body,
    ),
  );
}

/** 1.31: the Motion card: which way the Z arrows go, and the steps of the pad and of the Z buttons. */
function MotionPage({ lockReason, homedAxes, busy }) {
  const { settings, update } = useSettings();
  const capabilities = usePrinterCapabilities();
  const motion = settings.motion;
  const guess = capabilities.zMoves;
  const guessText = guess === "toolhead" ? tx("the toolhead") : guess === "bed" ? tx("the bed") : tx("not known yet");
  const steps = (key, title, note) =>
    h(
      SettingsGroup,
      { title, note },
      h(
        "div",
        { className: "oui-list" },
        MOTION_BASE_STEPS.map((step) => h(SwitchRow, { key: step, title: "± " + step + " mm", detail: tx("always there"), checked: true, disabled: true, onChange: noop })),
        MOTION_EXTRA_STEPS.map((step) =>
          h(SwitchRow, {
            key: step,
            title: "± " + step + " mm",
            checked: motion[key].includes(step),
            onChange: (on) => update((draft) => (draft.motion[key] = cleanExtraSteps(on ? draft.motion[key].concat(step) : draft.motion[key].filter((s) => s !== step)))),
          }),
        ),
      ),
    );
  return h(
    React.Fragment,
    null,
    h(
      SettingsGroup,
      { title: tx("What Z moves"), help: ["motion", "z"], note: tx("The Z arrows show where the part that moves goes. Bed: ↑ brings the bed up, towards the nozzle (Z−). Toolhead: ↑ lifts the toolhead (Z+).") },
      h(ChoiceRows, {
        label: tx("What Z moves"),
        value: motion.zMoves,
        onChange: (id) => update((draft) => (draft.motion.zMoves = id)),
        options: [
          { id: "auto", label: tx("Automatic"), detail: tx("From Klipper's configuration: {part}.", { part: guessText }) },
          { id: "bed", label: tx("The bed"), detail: tx("VzBot, Voron Trident, RatRig V-Core, most CoreXY") },
          { id: "toolhead", label: tx("The toolhead"), detail: tx("Voron 2.4, Prusa, Ender and other i3-style printers") },
        ],
      }),
    ),
    steps("xyExtra", tx("Steps of the X / Y pad"), tx("One ring of the pad for each step, the smallest inside: at most four.")),
    steps("zExtra", tx("Steps of the Z buttons"), tx("An ↑ and a ↓ button for each step.")),
    h(SpeedsToAvoid, { lockReason, homedAxes, busy }),
  );
}

function ZOffsetPage() {
  const { settings, update } = useSettings();
  const steps = settings.zOffset.steps;
  const pad = (list) => Array.from({ length: Z_STEP_SLOTS }, (unused, index) => (index < list.length ? String(list[index]) : ""));
  const [slots, setSlots] = useState(() => pad(steps));
  const parsed = slots.filter((text) => text.trim() !== "").map(parseStepText);
  const problem = parsed.length === 0 ? tx("Write at least one value.") : parsed.includes(null) ? tx("Every value goes from 0.001 to 1 mm.") : new Set(parsed).size !== parsed.length ? tx("Two values are the same.") : "";
  const timer = useRef(0);

  // another device changed the steps: take them (our own change, sorted, must not shuffle the fields while typing)
  const ours = problem ? null : cleanZSteps(parsed).join("|");
  const theirs = steps.join("|");
  useEffect(() => {
    if (ours !== theirs) setSlots(pad(steps));
  }, [theirs]);

  const edit = (index, text) => {
    const next = slots.slice();
    next[index] = text;
    setSlots(next);
    const values = next.filter((item) => item.trim() !== "").map(parseStepText);
    clearTimeout(timer.current);
    if (values.length && !values.includes(null) && new Set(values).size === values.length) timer.current = setTimeout(() => update((draft) => (draft.zOffset.steps = values)), SETTINGS_TYPING_MS);
  };
  useEffect(() => () => clearTimeout(timer.current), []);
  const isDefault = steps.join("|") === SETTINGS_DEFAULTS.zOffset.steps.join("|");
  return h(
    React.Fragment,
    null,
    h(
      SettingsGroup,
      { title: tx("Steps of the Z-offset card"), help: ["zoffset", "what"], note: tx("How many millimetres the nozzle moves at each tap of Raise / Lower. Leave a field empty to have fewer than four.") },
      h(
        "div",
        { className: "set-grid" },
        slots.map((text, index) =>
          h(
            "label",
            { key: index, className: "set-field" },
            h("span", { className: "set-field__label" }, tx("Step ") + (index + 1)),
            h("input", {
              className: cx("oui-field", "oui-field--num", "set-field__input", text.trim() !== "" && parseStepText(text) === null && "is-invalid"),
              value: text,
              inputMode: "decimal",
              placeholder: "—",
              autoCapitalize: "off",
              autoCorrect: "off",
              spellCheck: false,
              onChange: (event) => edit(index, event.target.value),
              onBlur: () => {
                clearTimeout(timer.current);
                if (!problem) {
                  update((draft) => (draft.zOffset.steps = parsed));
                  setSlots(pad(cleanZSteps(parsed)));
                } else setSlots(pad(steps));
              },
              onKeyDown: (event) => event.key === "Enter" && event.currentTarget.blur(),
            }),
          ),
        ),
      ),
      problem && h("p", { className: "set-field__error", role: "alert" }, problem),
    ),
    h(
      SettingsGroup,
      { title: tx("How they look in the card") },
      h("div", { className: "set-preview" }, steps.map((value) => h("span", { key: value, className: "oui-chip" }, value))),
      !isDefault && h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm set-inline-btn", onClick: () => update((draft) => (draft.zOffset.steps = SETTINGS_DEFAULTS.zOffset.steps.slice())) }, h(Icons.RotateCcw, { size: 16 }), tx("Restore 0.01 · 0.025 · 0.05 · 0.1")),
    ),
  );
}

/* ---- Language ---- */
/** Kept on this device only (each person may want their own); choosing reloads the page in that language. */
function LanguagePage() {
  const choice = savedLanguageChoice();
  const deviceName = I18N_LANGUAGES.find((language) => language.code === deviceLanguage()).name;
  const options = [{ id: "auto", label: tx("Automatic"), detail: tx("The language of this device: {language}", { language: deviceName }) }].concat(I18N_LANGUAGES.map((language) => ({ id: language.code, label: language.name })));
  return h(
    SettingsGroup,
    { title: tx("Language"), note: tx("Only on this device. The page reloads in the chosen language.") },
    h(ChoiceRows, { label: tx("Language"), options, value: choice, onChange: (id) => id !== choice && setLanguageChoice(id) }),
  );
}

/** "Italiano", or "Automatic (English)". */
function languageSummary() {
  const current = I18N_LANGUAGES.find((language) => language.code === LANG).name;
  return savedLanguageChoice() === "auto" ? tx("Automatic ({language})", { language: current }) : current;
}

/* ---- Notifications ---- */
function NotificationsPage({ active }) {
  const { settings, update } = useSettings();
  const status = useNotifierStatus(active);
  const channels = useNotifyChannels(active);
  usePrinterCapabilities(); // 1.180.0: shownNotificationKinds() reads it
  return h(
    React.Fragment,
    null,
    h(ServiceLine, { status, installCommand: channels.data && channels.data.install_command }),
    IN_APP_WEBVIEW && h(SettingsGroup, { title: tx("This phone"), help: ["notifications", "app"] }, h(PhoneNotifications, { store: channels })),
    h(SettingsGroup, { title: IN_APP_WEBVIEW ? tx("Other phones (ntfy app, iPhone)") : tx("Where they arrive"), help: ["notifications", IN_APP_WEBVIEW ? "ntfy" : "how"] }, h(NotificationChannels, { store: channels })),
    h(
      SettingsGroup,
      { title: tx("Which notifications to receive"), help: ["notifications", "which"], note: tx("They apply to every phone with the app. Under each one, its text: change it if you like.") },
      h("div", { className: "oui-list" }, shownNotificationKinds().map((kind) => h(NotifyKindRow, { key: kind.id, kind, settings, update }))),
    ),
    h(NotifyRules, { settings, update }),
    h(
      SettingsGroup,
      { title: tx("Language of the notifications"), note: tx("The same for every phone, whatever language the dashboard shows.") },
      h(ChoiceRows, { label: tx("Language of the notifications"), options: I18N_LANGUAGES.map((language) => ({ id: language.code, label: language.name })), value: settings.language, onChange: (id) => update((draft) => (draft.language = id)) }),
    ),
  );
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
    case "software":
      return softwareSummary(backendState.version, backendState.update, appUpdateWaiting(backendState.app, readInstalledApp()));
    case "printer":
      return printerBrand(settings.printer.brand).label + (settings.printer.name ? " • " + settings.printer.name : "");
    case "camera":
      return CAMERA_METHODS.find((method) => method.id === camera.method).label + (camera.flipH || camera.flipV ? tx(" • flipped") : "");
    case "network":
      return network.localIp || network.externalIp ? [network.localIp, network.externalIp].filter(Boolean).join(" • ") : tx("Automatic (the address of this page)");
    case "zoffset":
      return zOffset.steps.join(" · ") + " mm";
    case "printers":
      return printersSummary(settings);
    case "motion":
      return motionSummary(settings.motion) + " • Z-offset " + zOffset.steps.join(" · ");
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
  { id: "camera-timelapse", title: "Timelapse", icon: Icons.Play },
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
  const backendState = { version: useBackendVersion(true), update: useProgramUpdate(true), app: useAppRelease(true), access: useAccessStatus(true)[0], recordings: useBackendJson("/api/recordings", true, BACKEND_POLL_MS), camcal: useBackendJson("/api/camera/calibration", true, BACKEND_POLL_MS) };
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
  useBodyScrollLock(true);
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
      "div",
      { className: "drawer-overlay drawer-overlay--panel", onClick: (event) => event.target === event.currentTarget && menu.close() },
      h(
        "aside",
        { className: "drawer drawer--panel", role: "dialog", "aria-modal": "true", "aria-label": tx("Settings") },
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
            ? h("div", { className: "drawer__body", key: page }, body)
            : h("div", { className: "drawer__body drawer__placeholder", key: "none" }, h(Icons.Sliders, { size: 28 }), h("p", null, tx("Choose a page on the left."))),
        ),
      ),
    );
  }
  return h(
    "div",
    { className: "drawer-overlay", onClick: (event) => event.target === event.currentTarget && menu.close() },
    h(
      "aside",
      // 1.65: on a phone a page fills the screen (the list is the side panel)
      { className: cx("drawer", page && "drawer--full"), ref: panelRef, role: "dialog", "aria-modal": "true", "aria-label": tx("Settings"), onTouchStart, onTouchMove, onTouchEnd, onTouchCancel },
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
      h("div", { className: "drawer__body", key: page || "home" }, body),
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
