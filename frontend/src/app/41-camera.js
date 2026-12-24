/* ============================================================================
   41 · CAMERA & CASE LIGHT
   The camera is shown the way the settings say (app/16-settings.js, "Camera" in the settings menu), like the service
   of a webcam kept by Moonraker: the WebRTC page served by the printer's nginx (the default), an MJPEG stream, MJPEG
   "adaptive" (one photo after the other) or any web page. Which of the two addresses of the Raspberry (home network
   or ZeroTier) is used depends on how the dashboard itself was reached. The light switch mirrors the real LED, which
   Klipper exposes: the output that drives it (and the klipper-led_effect effects drawn on it), as chosen in
   Settings → Printer functions (16a-printer-functions.js). Whoever switches the light (this page, another interface, a screen on the printer,
   a macro, the console), the switch shows what the output really does. Without an output to read (a light switched only
   by macros or G-code) the switch shows what was last asked.
   ========================================================================== */

/** Away at least this long (ms) and the camera page is loaded again on coming back. */
const CAMERA_RELOAD_AFTER_AWAY_MS = 8000;

/* ---------------------------------------------------------------------------
   Light state
   The switch must go where the finger sent it and stay there until Klipper has really followed. Two things
   used to spoil that: a reading that left BEFORE the tap and came back after it put the old state back, and
   Klipper needs a moment (the macro runs, the variable changes) during which readings still show the old state.
   So:
     · every tap starts a new "generation"; readings of an older generation are thrown away (and cancelled);
     · while a wish is pending, readings that disagree are ignored; the first one that agrees settles it;
     · commands go out one at a time and only when needed (on, off, on in a second sends one command);
     · if Klipper has not followed after LIGHT_CONFIRM_MS the switch goes back and says so.
   ------------------------------------------------------------------------- */
/** Reading rhythm while a wish waits to show up in Klipper (the normal rhythm is POLL_MS.light). */
const LIGHT_CONFIRM_POLL_MS = 250;
/** How long after Klipper has answered the command it may still take to show the new state, before we ask once more and give up. */
const LIGHT_CONFIRM_MS = 3500;
/** From the command's answer: with readings coming back but none agreeing, the switch goes back. 1.164.1: with no
 * reading back at all (a slow VPN, the camera using the upload) it keeps waiting: silence is not a «no». */
const LIGHT_GIVE_UP_MS = 12000;
const LIGHT_SEND_TIMEOUT_MS = 15000; // over the proxy's own 10 s, after which it says Klipper is still at it

/** Sends the light's "on" or "off" G-code; "" when Klipper took it (or is still at it), else what to tell the person.
    `changedMind()`: the person has asked for the other state meanwhile. */
async function sendLightCommand(turnOn, light, changedMind) {
  let timer = 0;
  try {
    const timeout = new Promise((_, reject) => (timer = setTimeout(() => reject(new Error("timeout")), LIGHT_SEND_TIMEOUT_MS)));
    const sent = await Promise.race([sendLongGcode(turnOn ? light.on : light.off), timeout]);
    // 1.201.22: still at it, and the other state asked for meanwhile: it counts as sent, Klipper runs the next one after it
    if (sent.ok && !sent.finished && !changedMind()) {
      const working = tx("The printer is still working on it. Look at the print card.");
      // 1.201.22: a light that is read goes back and follows its output when Klipper gets there; one that is not stays as asked
      if (light.confirmable) return working;
      toast.notice(working, 2600);
    }
    return sent.ok ? "" : failureText(sent.message);
  } catch (e) {
    return tx("Cannot switch the light");
  } finally {
    clearTimeout(timer);
  }
}

/**
 * 1.201.14: one request reads every light. An engine joins with { read(status, startedAt), query(), waiting() }.
 */
const lightReader = (() => {
  const members = new Set();
  let timer = 0;
  let loop = 0; // identifies the current reading loop, so that a cancelled one does not reschedule
  let reading = null; // AbortController of the reading in flight
  let stopListening = noop;
  const tick = async () => {
    const mine = loop;
    const parts = pageIsHidden() ? [] : [...new Set([...members].flatMap((member) => member.query()))]; // nobody is looking: no need to ask
    if (parts.length) {
      const startedAt = Date.now();
      const controller = new AbortController(); // fetchFresh also gives every reading a time limit
      reading = controller;
      try {
        const status = await moonraker.queryObjects(parts.join("&"), { signal: controller.signal });
        members.forEach((member) => member.read(status, startedAt));
      } catch (e) {
        /* cancelled or failed: the next one will do */
      } finally {
        if (reading === controller) reading = null;
      }
    }
    if (mine === loop && members.size) timer = setTimeout(tick, [...members].some((member) => member.waiting()) ? LIGHT_CONFIRM_POLL_MS : POLL_MS.light);
  };
  const restart = (delay) => {
    loop += 1;
    clearTimeout(timer);
    if (reading) reading.abort();
    if (members.size) timer = setTimeout(tick, delay);
  };
  return {
    restart,
    add(member) {
      if (!members.size) stopListening = onResume(() => restart(0)); // back from a sleep: ask at once
      members.add(member);
      restart(0);
      return () => {
        members.delete(member);
        if (members.size) return;
        stopListening();
        restart(0);
      };
    },
  };
})();

/**
 * The state machine behind the switch, kept out of React so that it reads top to bottom.
 * `publish({ on, waiting, failures })` is called whenever what the switch shows changes.
 */
function createLightEngine(publish, getLight) {
  let alive = false;
  let real = null; // what Klipper said last (null until the first answer)
  let wish = null; // what the person asked for and Klipper has not shown yet (null: nothing pending)
  let commanded = null; // what the last finished command asked for (null: none since the wish was settled)
  let sending = false; // a command is on its way
  let tappedAt = 0; // a reading that left before the last tap is out of date
  let confirmFrom = 0; // time after which a disagreeing reading means "Klipper did not follow"
  let failures = 0;
  let answeredAt = 0; // 1.164.1: when the last reading came back
  let giveUpTimer = 0;
  let leave = noop; // out of the shared reading (lightReader)
  let shown = null;

  const emit = () => {
    const next = { on: wish !== null ? wish : real === true, waiting: wish !== null, failures };
    if (shown && Object.keys(next).every((key) => next[key] === shown[key])) return;
    shown = next;
    publish(next);
  };

  const settle = () => {
    wish = null;
    commanded = null;
    confirmFrom = 0;
    clearTimeout(giveUpTimer);
    emit();
  };

  /** The switch goes back to what Klipper really has and says so. */
  const giveUp = (message) => {
    if (!alive || wish === null) return;
    settle();
    failures += 1;
    toast.notice(message, 2600);
    emit();
    lightReader.restart(0);
  };

  /** What one shared reading says of this light. */
  const read = (status, startedAt) => {
    const light = getLight();
    const state = light.object ? lightIsOn(status, light.object) : null;
    if (!alive || startedAt < tappedAt || state === null) return; // out of date: a tap came after it left
    real = state;
    answeredAt = Date.now();
    if (wish === null) return emit();
    if (state === wish && !sending) return settle(); // Klipper has followed
    if (!sending && confirmFrom && startedAt >= confirmFrom) giveUp(tx("The light did not respond")); // asked again after the grace time: still no
  };

  /** Sends what the person wants, one command at a time, and only if Klipper does not already have it. */
  const pump = async () => {
    if (sending) return;
    sending = true;
    try {
      while (alive && wish !== null) {
        const target = wish;
        if ((commanded !== null ? commanded : real) === target) break;
        const problem = await sendLightCommand(target, getLight(), () => wish !== target);
        if (problem) {
          sending = false;
          return giveUp(problem);
        }
        commanded = target;
        if (!getLight().confirmable) real = target; // nothing to read: what was asked is what the switch shows
      }
    } finally {
      sending = false;
    }
    if (!alive || wish === null) return;
    if (real === wish) return settle(); // a reading had already seen it
    const answered = Date.now();
    confirmFrom = answered + LIGHT_CONFIRM_MS;
    const waitForAReading = () => {
      giveUpTimer = setTimeout(() => (answeredAt > answered ? giveUp(tx("The light did not respond")) : waitForAReading()), LIGHT_GIVE_UP_MS);
    };
    clearTimeout(giveUpTimer);
    waitForAReading();
  };

  return {
    start() {
      alive = true;
      leave = lightReader.add({ read, query: () => (getLight().object ? lightQuery(getLight().object).split("&") : []), waiting: () => wish !== null });
    },
    stop() {
      alive = false;
      leave();
      clearTimeout(giveUpTimer);
    },
    /** What the switch shows now (the wish while one is pending). */
    current: () => (wish !== null ? wish : real === true),
    /** On or off (1.37: the round button sets every light it switches to the same state). */
    set(target) {
      if (wish === null && real === target) return;
      wish = target;
      tappedAt = Date.now();
      confirmFrom = 0;
      clearTimeout(giveUpTimer);
      emit();
      lightReader.restart(LIGHT_CONFIRM_POLL_MS);
      pump();
    },
    toggle() {
      this.set(!(wish !== null ? wish : real === true));
    },
    /** Ask Klipper now (after a brightness or colour sent around the switch). */
    refresh: () => lightReader.restart(150),
  };
}

/** 1.201.14: the engines are shared: the camera and its full screen showed two, and each asked on its own. */
const lightBank = (() => {
  const listeners = new Set();
  let engines = new Map();
  let views = {};
  let built = null; // the key of the lights the engines were made for
  let users = 0;
  const publish = (next) => {
    views = next;
    listeners.forEach((fn) => fn());
  };
  const stop = () => {
    engines.forEach((engine) => engine.stop());
    engines = new Map();
    built = null;
    views = {};
  };
  const bank = {
    lights: [], // as the settings say now
    subscribe: (fn) => (listeners.add(fn), () => listeners.delete(fn)),
    snapshot: () => views,
    get: (id) => engines.get(id),
    use(key) {
      if (key !== built) {
        stop();
        built = key;
        engines = new Map(
          bank.lights.map((light) => {
            const engine = createLightEngine(
              (view) => publish({ ...views, [light.id]: view }),
              () => bank.lights.find((one) => one.id === light.id) || light,
            );
            engine.start();
            return [light.id, engine];
          }),
        );
      }
      users += 1;
      return () => {
        users -= 1;
        if (!users) stop();
      };
    },
  };
  return bank;
})();

/**
 * The lights (1.37): one engine each, and the round button over the ones it switches (`main`, or all when none is):
 * on when any of them is on; a tap switches them all off when any is on, else all on.
 * -> { lights, views: { id: { on, waiting, failures } }, available, on, waiting, failures, toggle, set(id, on), sendLevel(light, level, color) }
 */
function useCaseLight() {
  const functions = usePrinterFunctions();
  const lights = functions.lights;
  lightBank.lights = lights;
  const views = useSyncExternalStore(lightBank.subscribe, lightBank.snapshot);
  const capabilities = usePrinterCapabilities();
  const key = lights.map((light) => [light.id, light.mode, light.object ? light.object.object : "", light.on, light.off].join("|")).join(";");
  useEffect(() => lightBank.use(key), [key]);

  const chosen = lights.filter((light) => light.main);
  const group = chosen.length ? chosen : lights;
  const viewOf = (light) => views[light.id] || { on: false, waiting: false, failures: 0 };
  const toggle = () => {
    const now = group.some((light) => {
      const engine = lightBank.get(light.id);
      return engine ? engine.current() : viewOf(light).on;
    });
    group.forEach((light) => lightBank.get(light.id) && lightBank.get(light.id).set(!now));
  };
  return {
    lights,
    views,
    available: lights.length > 0,
    on: group.some((light) => viewOf(light).on),
    waiting: group.some((light) => viewOf(light).waiting),
    failures: group.reduce((sum, light) => sum + viewOf(light).failures, 0),
    toggle,
    set: (id, on) => lightBank.get(id) && lightBank.get(id).set(on),
    /** Brightness 0-100 and colour of a light switched on its output; true when Klipper took it. */
    async sendLevel(light, level, color) {
      const ok = await runGcode(lightLevelCommand(light, level, color, capabilities.commands));
      const engine = lightBank.get(light.id);
      if (engine) engine.refresh();
      return ok;
    },
  };
}

/* ---------------------------------------------------------------------------
   The lights panel (1.37): every light with its switch, its brightness and its
   colour where the output has them, and the scenes (saved combinations).
   ------------------------------------------------------------------------- */
const LIGHT_DETAILS_POLL_MS = 1200;
const LIGHT_LEVEL_SEND_MS = 300;
/** Settings → Printer functions, opened from the panel (99-main.js sets it). */
const lightSettingsLink = { open: noop };

/** Brightness and colour of the lights switched on their outputs, read while the panel is open. */
function useLightDetails(lights) {
  const [details, setDetails] = useState({});
  const direct = lights.filter((light) => light.object);
  const query = [...new Set(direct.flatMap((light) => [light.object.object, ...light.object.effects]))].map(encodeURIComponent).join("&");
  useEffect(() => {
    if (!query) return undefined;
    let cancelled = false;
    const read = async () => {
      const status = await moonraker.queryObjects(query).catch(() => null);
      if (cancelled || !status) return;
      setDetails(Object.fromEntries(direct.map((light) => [light.id, lightDetails(status, light)]).filter(([, value]) => value)));
    };
    const stop = startPolling(read, LIGHT_DETAILS_POLL_MS);
    return () => {
      cancelled = true;
      stop();
    };
  }, [query]);
  return details;
}

/** One light: name, switch, brightness bar, colour. */
function LightRow({ light, view, detail, controller }) {
  // what was asked last, shown until Klipper reports it (a reading may still carry the old value for a moment)
  const [asked, setAsked] = useState(null); // { level, color, at }
  const [wheel, setWheel] = useState(false);
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => {
    if (asked && detail && detail.level === asked.level && (!light.color || detail.color === asked.color || asked.level === 0)) setAsked(null);
    else if (asked && Date.now() - asked.at > 6000) setAsked(null);
  }, [detail]);
  const shownLevel = asked ? asked.level : detail ? detail.level : view.on ? 100 : 0;
  const color = (asked && asked.color) || (detail && detail.color) || "#ffffff";
  const sendSoon = (next, nextColor) => {
    setAsked({ level: next, color: nextColor, at: Date.now() });
    clearTimeout(timer.current);
    timer.current = setTimeout(() => controller.sendLevel(light, next, nextColor), LIGHT_LEVEL_SEND_MS);
  };
  return h(
    "div",
    { className: "light-row", "data-light": light.id },
    h(
      "div",
      { className: "light-row__head" },
      light.color && h("button", { type: "button", className: cx("light-row__swatch", wheel && "is-open"), style: { background: view.on ? color : "transparent" }, "aria-label": tx("Colour of {name}", { name: light.name }), onClick: () => setWheel(!wheel) }),
      h("span", { className: "light-row__name" }, light.name),
      h(
        "button",
        { type: "button", role: "switch", "aria-checked": view.on, "aria-label": light.name, className: cx("light-row__switch", view.on && "is-on"), onClick: () => controller.set(light.id, !view.on) },
        h("span", { className: "oui-switch" }, h("span", { className: "oui-switch__knob" })),
      ),
    ),
    light.dim &&
      h("input", {
        type: "range",
        className: "light-row__level",
        min: 0,
        max: 100,
        step: 1,
        value: shownLevel,
        "aria-label": tx("Brightness of {name}", { name: light.name }),
        style: { "--level-color": light.color ? color : "var(--oui-accent)" },
        onChange: (event) => sendSoon(Number(event.target.value), color),
      }),
    light.color && h(Collapse, { open: wheel }, h(ColorWheel, { value: color, brightness: false, onChange: (next) => sendSoon(shownLevel > 0 ? shownLevel : 100, next) })),
  );
}

function LightsPanel({ controller, onClose }) {
  const { settings, update } = useSettings();
  const details = useLightDetails(controller.lights);
  const scenes = settings.functions.lights.scenes;
  const [naming, setNaming] = useState(false);
  const [sceneName, setSceneName] = useState("");
  const viewOf = (light) => controller.views[light.id] || { on: false, waiting: false, failures: 0 };

  const applyScene = (scene) => {
    for (const light of controller.lights) {
      const want = scene.set[light.id];
      if (!want) continue;
      if (!want.on) controller.set(light.id, false);
      else if (light.dim || light.color) controller.sendLevel(light, want.level || 100, want.color || "#ffffff");
      else controller.set(light.id, true);
    }
    toast.action(tx("Scene «{name}»", { name: scene.name }));
  };
  const saveScene = async () => {
    const name = sceneName.trim().slice(0, LIGHT_NAME_MAX);
    if (!name) return;
    // read the outputs now: the panel's own reading may be a moment old
    const direct = controller.lights.filter((light) => light.object);
    const query = [...new Set(direct.flatMap((light) => [light.object.object, ...light.object.effects]))].map(encodeURIComponent).join("&");
    const status = query ? await moonraker.queryObjects(query).catch(() => null) : null;
    const fresh = status ? Object.fromEntries(direct.map((light) => [light.id, lightDetails(status, light)])) : {};
    const set = Object.fromEntries(
      controller.lights.map((light) => {
        const detail = fresh[light.id] || details[light.id];
        return [light.id, { on: detail ? detail.on : viewOf(light).on, level: detail ? detail.level : 100, color: detail ? detail.color : "" }];
      }),
    );
    update((draft) => {
      const list = draft.functions.lights.scenes.filter((scene) => scene.name.toLowerCase() !== name.toLowerCase());
      draft.functions.lights.scenes = [...list, { id: "s" + Date.now().toString(36), name, set }].slice(-LIGHT_SCENES_MAX);
    });
    setNaming(false);
    setSceneName("");
    toast.action(tx("Scene «{name}» saved", { name }));
  };

  return h(
    Layer,
    { className: "sheet-overlay sheet-overlay--lights", label: tx("Lights"), onClose: onClose },
    h(
      "div",
      { className: "sheet-card sheet-card--column lights-panel" },
      h("div", { className: "sheet-header sheet-header--bar" }, h("div", { className: "dialog-title" }, tx("Lights")), h("button", { className: "dialog-close", onClick: onClose, "aria-label": tx("Close") }, "✕")),
      h(
        "div",
        { className: "lights-panel__body" },
        h(
          "div",
          { className: "lights-scenes", role: "group", "aria-label": tx("Scenes") },
          scenes.map((scene) => h("button", { key: scene.id, type: "button", className: "oui-chip lights-scene", "data-scene": scene.id, onClick: () => applyScene(scene) }, scene.name)),
          naming
            ? h(
                "span",
                { className: "lights-scene-new" },
                h("input", {
                  className: "oui-field lights-scene-new__input",
                  value: sceneName,
                  autoFocus: true,
                  maxLength: LIGHT_NAME_MAX,
                  placeholder: tx("Name of the scene"),
                  "aria-label": tx("Name of the scene"),
                  onChange: (event) => setSceneName(event.target.value),
                  onKeyDown: (event) => (event.key === "Enter" ? saveScene() : event.key === "Escape" && setNaming(false)),
                }),
                h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--primary", disabled: !sceneName.trim(), onClick: saveScene }, tx("Save")),
              )
            : h("button", { type: "button", className: "oui-chip lights-scene lights-scene--add", onClick: () => setNaming(true) }, h(Icons.Plus, { size: 14 }), tx("Save as a scene")),
        ),
        h(
          "div",
          { className: "lights-list" },
          controller.lights.map((light) => h(LightRow, { key: light.id, light, view: viewOf(light), detail: details[light.id], controller })),
        ),
      ),
      h(
        "div",
        { className: "sheet-footer" },
        h(
          "button",
          {
            type: "button",
            className: "oui-btn",
            onClick: () => {
              onClose();
              lightSettingsLink.open("functions");
            },
          },
          h(Icons.Gear, { size: 16 }),
          tx("Light settings"),
        ),
        h("button", { type: "button", className: "oui-btn oui-btn--primary", onClick: onClose }, tx("Done")),
      ),
    ),
  );
}

/* ---------------------------------------------------------------------------
   Button + card
   ------------------------------------------------------------------------- */
/**
 * The round bulb button (css/41-camera.css): amber when on. It is a switch for screen readers; while a command
 * waits for Klipper it carries aria-busy / .is-waiting (no visible change: the button simply shows what was asked).
 */
/**
 * The light button and the arrow that opens every light (`controller`: useCaseLight()). 1.58: one long button, split
 * 70 / 30: the light on the left, the arrow on the right.
 */
function LightButton(controller) {
  const { on, waiting, failures, toggle } = controller;
  const [panel, setPanel] = useState(false);
  return h(
    "span",
    { className: cx("light-group", controller.lights && "is-split", on && "is-on") }, // 1.67: the whole button lights up, arrow too
    h(LightMainButton, { on, waiting, failures, toggle }),
    controller.lights && h("button", { type: "button", className: "light-more", "aria-label": tx("All the lights"), title: tx("All the lights"), "aria-haspopup": "dialog", onClick: () => setPanel(true) }, h(Icons.Chevron, { size: 14 })),
    // 1.69: on the page's body: inside the camera's corner of buttons the panel was squeezed to their width on a computer
    createPortal(h(Presence, null, panel && h(LightsPanel, { controller, onClose: () => setPanel(false) })), document.body),
  );
}

function LightMainButton({ on, waiting, failures, toggle }) {
  return h(
    "button",
    {
      type: "button",
      role: "switch",
      "aria-checked": on,
      "aria-busy": waiting,
      "aria-label": tx("Light"),
      "data-shake": failures ? (failures % 2 ? "odd" : "even") : undefined, // flips on every failure, so the shake plays again
      className: cx("light-btn", "oui-shake", on && "is-on", waiting && "is-waiting"),
      onClick: () => toggle(),
    },
    h(Icons.Bulb),
  );
}

/**
 * The camera is a WebRTC page; its stream stops when the phone sleeps and the page does not start it again.
 * This counts the times the dashboard came back after a long absence: used as the iframe's `key`, each one
 * loads the camera page afresh.
 */
function useCameraReloads() {
  const [reloads, setReloads] = useState(0);
  useEffect(() => {
    const reload = () => setReloads((count) => count + 1);
    cameraReloadListeners.add(reload);
    const stopListening = onResume((info) => wasAwayLong(info, CAMERA_RELOAD_AFTER_AWAY_MS) && reload());
    return () => {
      cameraReloadListeners.delete(reload);
      stopListening();
    };
  }, []);
  return reloads;
}

const cameraReloadListeners = new Set();
/** Every camera view loads its page afresh: the camera service was restarted and the old stream is gone. */
function requestCameraReload() {
  cameraReloadListeners.forEach((reload) => reload());
}

/* ---------------------------------------------------------------------------
   The picture
   `className` is the class of the box the picture fills (css/41-camera.css or css/70-desktop.css).
   ------------------------------------------------------------------------- */
const CAMERA_RETRY_MS = 3000;
/** A photo that has neither arrived nor failed after this long is given up: a half-open connection fires nothing (1.153.0). */
const CAMERA_STALL_MS = 8000;
const withCacheBuster = (url) => url + (url.indexOf("?") >= 0 ? "&" : "?") + "_=" + Date.now();
/** Mirror, flip and (1.59, a webcam of Moonraker) rotation of the picture. */
const flipStyle = (camera) => {
  const turn = Number(camera.rotation) || 0;
  const parts = [turn ? "rotate(" + turn + "deg)" : "", camera.flipH ? "scaleX(-1)" : "", camera.flipV ? "scaleY(-1)" : ""].filter(Boolean);
  return parts.length ? { transform: parts.join(" ") } : undefined;
};

/** Says that the picture is not coming; the camera is tried again by itself. */
const CameraNote = ({ text }) => h("div", { className: "camera-note", role: "status" }, text || tx("Camera not reachable…"));

/**
 * 1.198.15: a stream left open in a page nobody looks at is a stream the Pi keeps feeding. While the page is in the
 * background the last picture stays (`still`: a data address, "" when it cannot be taken) and the stream is closed; it
 * opens again when the page is back (`still` is null then). `ref` goes on the element that plays; `grab` takes its picture.
 */
function useCameraStill(grab) {
  const ref = useRef(null);
  const [still, setStill] = useState(null);
  useEffect(() => {
    const look = () => {
      let picture = "";
      if (document.hidden) {
        try {
          picture = grab(ref.current) || "";
        } catch (error) {} // a picture from another address cannot be read: the box stays black
      }
      setStill(document.hidden ? picture : null);
    };
    document.addEventListener("visibilitychange", look);
    return () => document.removeEventListener("visibilitychange", look);
  }, []);
  return [ref, still];
}

/** The current picture of an <img> or <video> as a JPEG address. */
function pictureOf(element) {
  if (!element) return "";
  const canvas = document.createElement("canvas");
  canvas.width = element.naturalWidth || element.videoWidth || 0;
  canvas.height = element.naturalHeight || element.videoHeight || 0;
  if (!canvas.width) return "";
  canvas.getContext("2d").drawImage(element, 0, 0);
  return canvas.toDataURL("image/jpeg", 0.8);
}

/** What stands in the camera's place while the page is hidden: its last picture, or a black box. */
const cameraStill = (className, still, style) => (still ? h("img", { key: "still", className: cx(className, "camera-img"), src: still, alt: tx("Camera"), style }) : h("div", { key: "still", className: cx(className, "camera-img") }));

/** MJPEG: the browser keeps the stream open. A stream that breaks is asked for again after a moment. */
function CameraStream({ className, url, style }) {
  const [attempt, setAttempt] = useState(0);
  const [ref, still] = useCameraStill(pictureOf);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!failed) return undefined;
    const timer = setTimeout(() => {
      setFailed(false);
      setAttempt((count) => count + 1);
    }, CAMERA_RETRY_MS);
    return () => clearTimeout(timer);
  }, [failed]);
  return h(
    React.Fragment,
    null,
    still !== null ? cameraStill(className, still, style) : h("img", { key: attempt, ref, className: cx(className, "camera-img"), src: url, alt: tx("Camera"), style, onLoad: () => setFailed(false), onError: () => setFailed(true) }),
    failed && still === null && h(CameraNote),
  );
}

/**
 * MJPEG "adaptive": one photo, then the next, `fps` times a second at most. Two pictures lie on top of each other: the
 * next one loads behind and comes to the front only when it is complete, so the picture never flickers or tears.
 * Nothing is asked while the page is in the background.
 */
function CameraSnapshots({ className, url, fps, style }) {
  const [front, setFront] = useState(0);
  const [failed, setFailed] = useState(false);
  const images = [useRef(null), useRef(null)];
  useEffect(() => {
    let stopped = false;
    let timer = 0;
    let stall = 0;
    let shown = 0;
    const next = (startedAt, wait) => {
      if (stopped) return;
      timer = setTimeout(load, Math.max(0, wait !== undefined ? wait : 1000 / fps - (Date.now() - startedAt)));
    };
    function load() {
      if (stopped) return;
      if (pageIsHidden()) return next(Date.now(), 1000);
      const startedAt = Date.now();
      const back = 1 - shown;
      const image = images[back].current;
      if (!image) return;
      clearTimeout(stall);
      stall = setTimeout(() => {
        if (stopped) return;
        image.onload = null;
        image.onerror = null;
        image.removeAttribute("src"); // the photo that never came is given up, and the picture says so
        setFailed(true);
        next(startedAt, CAMERA_RETRY_MS);
      }, Math.max(CAMERA_STALL_MS, 3000 / fps));
      image.onload = () => {
        clearTimeout(stall);
        if (stopped) return;
        shown = back;
        setFront(back);
        setFailed(false);
        next(startedAt);
      };
      image.onerror = () => {
        clearTimeout(stall);
        if (stopped) return;
        setFailed(true);
        next(startedAt, CAMERA_RETRY_MS);
      };
      image.src = withCacheBuster(url);
    }
    load();
    return () => {
      stopped = true;
      clearTimeout(timer);
      clearTimeout(stall);
      images.forEach((ref) => {
        if (ref.current) {
          ref.current.onload = null;
          ref.current.onerror = null;
        }
      });
    };
  }, [url, fps]);
  return h(
    React.Fragment,
    null,
    h("div", { className: cx(className, "camera-snaps") }, [0, 1].map((index) => h("img", { key: index, ref: images[index], className: cx("camera-snaps__img", front === index && "is-front"), alt: index === front ? tx("Camera") : "", style }))),
    failed && h(CameraNote),
  );
}

/** The camera being watched (the settings' one, or another picked in 41a-cameras.js). `reloads` (useCameraReloads) loads everything afresh. */
function CameraMedia({ className, reloads }) {
  const { settings } = useSettings();
  const camera = useCurrentCamera().current;
  const url = cameraAddress(settings, camera.address);
  const style = flipStyle(camera);
  if (camera.method === "mjpeg") return h(CameraStream, { key: "mjpeg" + reloads + url, className, url, style });
  if (camera.method === "adaptive") return h(CameraSnapshots, { key: "adaptive" + reloads + url, className, url, fps: camera.fps, style });
  // 1.134.1: a WebRTC page of the printer comes from the dashboard's own address, so that its player can be made a clean picture
  // (only when the chosen address is this page's own machine: Settings → Addresses can send the camera elsewhere)
  const own = camera.method === "webrtc" && /^\/webcam\d*\//.test(camera.address || "") && sameHost(url);
  return h(CameraWebRtc, { key: camera.method + reloads + url, className, src: own ? window.location.origin + camera.address : url, style, title: camera.name, own });
}

/** The camera's own page (WebRTC) in a frame; hidden, it is taken away and its last picture stays (only a page of this address can be read). */
function CameraWebRtc({ className, src, style, title, own }) {
  const [ref, still] = useCameraStill((frame) => pictureOf(frame && frame.contentDocument && frame.contentDocument.querySelector("video")));
  // 1.201.21: a page of this address is asked for before the frame, which would show the error's raw text otherwise.
  // null: not known yet. Asked again only while it does not answer. A page of another address cannot be read.
  const [up, setUp] = useState(own ? null : true);
  useEffect(() => {
    if (!own) return undefined;
    let stopped = false;
    let timer = 0;
    const ask = () => {
      // a hidden page asks nothing, as the picture's own reads do
      if (document.hidden) return void (timer = setTimeout(ask, CAMERA_RETRY_MS));
      fetchFresh(src, { timeout: CAMERA_STALL_MS })
        .then(
          (response) => {
            if (response.body) response.body.cancel(); // only the status matters: unread, the read stays in flight
            return response.ok;
          },
          () => false,
        )
        .then((ok) => {
          if (stopped) return;
          setUp(ok);
          if (!ok) timer = setTimeout(ask, CAMERA_RETRY_MS);
        });
    };
    ask();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);
  if (still !== null) return cameraStill(className, still, style);
  if (!up) return h(React.Fragment, null, cameraStill(className, "", style), up === false && h(CameraNote));
  return h("iframe", { ref, className, src, style, allow: "autoplay; fullscreen", loading: "eager", title, onLoad: own ? (event) => cleanCameraPage(event.currentTarget) : undefined });
}

const sameHost = (url) => {
  try {
    return new URL(url).hostname === window.location.hostname;
  } catch (error) {
    return false;
  }
};

/**
 * 1.134.1: the camera's WebRTC page shows its picture in a video player (play button, time, progress bar). The page has
 * the dashboard's address, so its player loses the controls and plays muted by itself, like a picture. A page from
 * another address cannot be reached and stays as it is.
 */
function cleanCameraPage(frame) {
  try {
    const page = frame.contentDocument;
    if (!page || !page.body) return;
    const style = page.createElement("style");
    style.textContent = "html,body{margin:0;background:#000;overflow:hidden}video::-webkit-media-controls{display:none!important}";
    page.head.appendChild(style);
    const quiet = () =>
      page.querySelectorAll("video").forEach((video) => {
        video.controls = false;
        video.muted = true; // a muted video may play without a tap
        if (video.paused) video.play().catch(noop);
      });
    quiet();
    new MutationObserver(quiet).observe(page.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["controls"] });
  } catch (error) {} // a help only
}

/* ---------------------------------------------------------------------------
   Full screen (1.35, roadmap 6b part 6)
   The picture over the whole screen, turned to fit it: the app (1.5.0) hides
   Android's bars and turns the screen to landscape; a browser enters its own
   full screen and locks landscape where it can. When the screen stays upright
   anyway (iPhone, a browser that cannot lock), the picture itself is turned 90°
   ("automatic"); the turn button switches that off and on.
   ------------------------------------------------------------------------- */
const CAMERA_CONTROLS_HIDE_MS = 3500;

/** The size of the window, kept up to date. */
function useViewportSize() {
  const read = () => ({ w: window.innerWidth, h: window.innerHeight });
  const [size, setSize] = useState(read);
  useEffect(() => {
    const update = () => setSize(read());
    window.addEventListener("resize", update);
    window.addEventListener("orientationchange", update);
    return () => {
      window.removeEventListener("resize", update);
      window.removeEventListener("orientationchange", update);
    };
  }, []);
  return size;
}

/** Enters the full screen of the app or of the browser (and landscape where it can); `onLeft` when the browser leaves it by itself. */
function useScreenTakeover(box, onLeft) {
  useEffect(() => {
    const bridge = nativeBridge();
    if (bridge && bridge.setFullscreen) {
      try {
        bridge.setFullscreen(true, true, ...appSecretArgs11());
      } catch (e) {}
      return () => {
        try {
          bridge.setFullscreen(false, false, ...appSecretArgs11());
        } catch (e) {}
      };
    }
    let entered = false;
    const element = box.current;
    if (element && element.requestFullscreen && !IN_APP_WEBVIEW) {
      element
        .requestFullscreen({ navigationUI: "hide" })
        .then(() => {
          entered = true;
          if (screen.orientation && screen.orientation.lock) return screen.orientation.lock("landscape").catch(noop);
        })
        .catch(noop);
    }
    const onChange = () => entered && !document.fullscreenElement && onLeft(); // Esc or the phone's back in the browser's full screen
    document.addEventListener("fullscreenchange", onChange);
    return () => {
      document.removeEventListener("fullscreenchange", onChange);
      try {
        if (screen.orientation && screen.orientation.unlock) screen.orientation.unlock();
      } catch (e) {}
      if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen().catch(noop);
    };
  }, []);
}

function CameraFullscreen({ onClose }) {
  useBodyScrollLock(true);
  useBackHandler(onClose, true);
  const box = useRef(null);
  const light = useCaseLight();
  const reloads = useCameraReloads();
  const viewport = useViewportSize();
  const [turn, setTurn] = useState(true); // turn the picture when the screen stays upright
  const [controls, setControls] = useState(true);
  const hideTimer = useRef(null);
  useScreenTakeover(box, onClose);

  const showControls = () => {
    setControls(true);
    clearTimeout(hideTimer.current);
    hideTimer.current = setTimeout(() => setControls(false), CAMERA_CONTROLS_HIDE_MS);
  };
  useEffect(() => {
    showControls();
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      clearTimeout(hideTimer.current);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  const rotated = turn && viewport.h > viewport.w;
  const stage = rotated ? { width: viewport.h + "px", height: viewport.w + "px" } : undefined;
  const control = (label, icon, onClick, extra) =>
    h("button", { type: "button", className: cx("camera-full__btn", extra), "aria-label": label, title: label, onClick: (event) => (event.stopPropagation(), showControls(), onClick()) }, icon);

  return h(
    "div",
    { ref: box, className: "camera-full", role: "dialog", "aria-label": tx("Camera"), "data-rotated": rotated ? "true" : "false", onClick: showControls, onPointerMove: (event) => event.pointerType === "mouse" && showControls() },
    h(
      "div",
      { className: cx("camera-full__stage", rotated && "is-rotated"), style: stage },
      h(CameraMedia, { className: "camera-full__video", reloads }),
      // over the picture: a tap on the camera page (an iframe) would not reach this page
      h("div", { className: "camera-full__tap", "aria-hidden": "true" }),
      h(
        "div",
        { className: cx("camera-full__controls", controls && "is-shown") },
        light.available && h("div", { className: "camera-full__light", onClick: (event) => event.stopPropagation() }, h(LightButton, light)),
        viewport.h > viewport.w && control(turn ? tx("Do not turn the picture") : tx("Turn the picture"), h(Icons.RotateCw, { size: 20 }), () => setTurn(!turn), turn && "is-on"),
        control(tx("Leave full screen"), h(Icons.Shrink, { size: 20 }), onClose),
      ),
    ),
  );
}

/** The button that opens the full screen. */
const CameraFullscreenButton = ({ onOpen, className }) =>
  h("button", { type: "button", className: cx("icon-btn camera-full-open", className), "aria-label": tx("Full screen"), title: tx("Full screen"), onClick: onOpen }, h(Icons.Expand, { size: 18 }));

/* 1.134: on a phone the camera can go into a small window that stays above every page; a tap brings it back.
   `from` is where the picture was a moment ago, so that the next one to show it can come from there. */
const cameraMiniStore = (() => {
  const listeners = new Set();
  let on = false;
  return {
    subscribe: (fn) => (listeners.add(fn), () => listeners.delete(fn)),
    snapshot: () => on,
    from: null,
    set(next, from) {
      on = next;
      cameraMiniStore.from = from || null;
      listeners.forEach((fn) => fn());
    },
  };
})();

/** Moves `el` from the box `from` to where it is (both on screen); `middle`: an extra keyframe for the way. */
function flyFrom(el, from, middle) {
  if (!el || !from || !el.animate) return;
  const box = el.getBoundingClientRect();
  if (!box.width || !box.height) return;
  const dx = from.left - box.left;
  const dy = from.top - box.top;
  const sx = from.width / box.width;
  const sy = from.height / box.height;
  el.style.transformOrigin = "0 0";
  const frames = [{ transform: "translate(" + dx + "px, " + dy + "px) scale(" + sx + ", " + sy + ")" }].concat(middle ? [middle(dx, dy, sx, sy)] : [], [{ transform: "none" }]);
  el.animate(frames, middle ? { duration: springTiming().duration, easing: "cubic-bezier(0.5, 0, 0.2, 1)" } : springTiming());
}

/** The small window; `onOpen` goes back to Home, where the camera card takes the picture again. */
function CameraMini({ onOpen }) {
  const on = useSyncExternalStore(cameraMiniStore.subscribe, cameraMiniStore.snapshot);
  const reloads = useCameraReloads();
  const ref = useRef(null);
  useLayoutEffect(() => {
    // the genie: on its way to the corner the picture first narrows and leans, then lands
    if (on) flyFrom(ref.current, cameraMiniStore.from, (dx, dy, sx, sy) => ({ transform: "translate(" + dx * 0.45 + "px, " + dy * 0.3 + "px) scale(" + sx * 0.75 + ", " + sy * 0.45 + ") skewX(-6deg)", offset: 0.45 }));
  }, [on]);
  if (!on) return null;
  const open = () => {
    cameraMiniStore.set(false, ref.current.getBoundingClientRect());
    onOpen();
  };
  return h("button", { ref, type: "button", className: "camera-mini", "aria-label": tx("Camera: tap to open it again"), onClick: open }, h(CameraMedia, { reloads }));
}

/** 1.134.1: «⋮» next to the light: full screen and the small window. */
function CameraMoreMenu({ onFull, onMini }) {
  const menu = useDropdown();
  const list = useCameraList();
  const item = (className, icon, title, onClick) =>
    h("button", { type: "button", className: "oui-menu__item " + className, role: "menuitem", onClick: () => (menu.close(), onClick()) }, h("span", { className: "oui-menu__icon" }, icon), h("span", { className: "oui-menu__text" }, h("span", { className: "oui-menu__title" }, title)));
  return h(
    React.Fragment,
    null,
    h("button", { type: "button", ref: menu.anchorRef, className: "icon-btn camera-more", "aria-label": tx("More"), title: tx("More"), "aria-haspopup": "menu", "aria-expanded": menu.open, onClick: menu.toggle }, h(Icons.Dots, { size: 18 })),
    h(DropdownMenu, { menu }, item("camera-full-open", h(Icons.Expand, { size: 18 }), tx("Full screen"), onFull), item("camera-mini-open", h(Icons.PictureInPicture, { size: 18 }), tx("Small window"), onMini), list.length > 1 && h(CameraGridItem, { close: menu.close })),
  );
}

function CameraCard() {
  const light = useCaseLight();
  const reloads = useCameraReloads();
  const [full, setFull] = useState(false);
  const grid = useCameraGrid().on;
  const frame = useRef(null);
  useLayoutEffect(() => {
    // back from the small window: the picture grows from there
    flyFrom(frame.current, cameraMiniStore.from);
    cameraMiniStore.from = null;
  }, []);
  const toMini = () => cameraMiniStore.set(true, frame.current && frame.current.getBoundingClientRect());
  // the full screen next to the card, not in it (a card that moves would carry a fixed layer with it)
  return h(
    React.Fragment,
    null,
    h(
      Card,
      { cardId: "camera" },
      h(
        CardHeader,
        { title: tx("Camera") },
        h(
          "div",
          { className: "camera-head-actions" },
          h(CameraPicker),
          light.available && h(LightButton, light),
          h(CameraMoreMenu, { onFull: () => setFull(true), onMini: toMini }),
        ),
      ),
      grid
        ? !full && h(CameraGrid, { reloads })
        : h(
            "div",
            { className: "camera-frame", ref: frame },
            !full && h(CameraMedia, { className: "camera-frame__video", reloads }),
          ),
    ),
    h(Presence, null, full && h(CameraFullscreen, { onClose: () => setFull(false) })),
  );
}
