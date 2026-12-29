/* ============================================================================
   59h · SETTINGS → AI MONITOR (1.19)
   Everything the AI print monitor does, from one entry of the menu. The page answers, top to bottom:
     1. is it on?
     2. who watches the print (1.207.0)?  the online AI, a photo every so often, or the Raspberry, which may ask the
        online AI when in doubt;
     3. which AI service answers, with which model and key (59l-ai-services.js);
     4. what happens when it sees a problem?  a notification (from the factory), an automatic pause, an automatic pause
        and cancel; ONE confidence threshold, the defects, checks in a row;
     5. how the Raspberry looks at the print, with three pages of their own: Camera calibration, Monitor thresholds (the
        fine numbers), Local model;
     6. the recordings, to measure whoever watches.
   The values live where they are used: the backend's thresholds (monitor.json, useBackendConfig) and the dashboard's shared
   settings (automatic actions, defects, checks in a row: read by the notification service).
   ========================================================================== */

const WATCH_PACES = [30, 60, 120, 300]; // seconds between two looks of the online AI
const CONFIDENCE_CHOICES = [0, 50, 60, 70, 80, 90, 95]; // 0: the value measured for the service in use
const CONFIDENCE_WARN_ABOVE = 85;

/** What KlippEye does when the AI sees a problem: one choice, two of the shared settings. */
const AI_ACTIONS = [
  { id: "tell", label: tx("Only a notification"), detail: tx("KlippEye tells you and the print goes on: you decide.") },
  { id: "pause", label: tx("Automatic pause"), detail: tx("The print stops where it is and waits for you.") },
  { id: "cancel", label: tx("Automatic pause and cancel"), detail: tx("When the AI is almost certain of the failure the print is cancelled, and it cannot be recovered.") },
];
const aiActionChosen = (ai) => (ai.autoCancel ? "cancel" : ai.autoPause ? "pause" : "tell");

/** The AI key: { phase, configured }, read from the backend; reload() after a change. */
function useAiKey(active) {
  const [state, setState] = useState({ phase: "loading" });
  const load = async () => {
    try {
      const response = await fetchFresh("/api/ai/config", { timeout: BACKEND_READ_TIMEOUT_MS });
      const data = await response.json();
      setState({ phase: "ok", configured: Boolean(data.logs?.usable || data.monitor?.usable) });
    } catch (error) {
      setState({ phase: "down" });
    }
  };
  useEffect(() => {
    if (active) load();
  }, [active]);
  return { ...state, reload: load };
}

/** What OpenCV watches now (from the calibration and its three switches), and whether the toolhead is left out. */
function lookingText(calibration, values) {
  const saved = calibration && calibration.phase === "ok" ? calibration.data : null;
  if (!saved || !saved.saved) return { ok: false, text: tx("OpenCV watches only the outer band of a rectangle of the picture, not the middle, where the part is. Do the «Camera calibration» and it watches the whole bed.") };
  if (saved.method && saved.method !== "markers") return { ok: false, text: tx("Made with a method KlippEye no longer has: calibrate again with the markers.") };
  if (!saved.usable) return { ok: false, text: tx("The camera has moved since its calibration: until it is calibrated again OpenCV watches only the outer band of a rectangle of the picture.") };
  const zone = values.expected_zone !== false;
  const masks = values.machine_masks !== false;
  const where = !zone
    ? tx("OpenCV watches only the outer band of a rectangle of the picture: watching the whole bed is switched off.")
    : values.inside_parts !== false
      ? tx("OpenCV watches the whole bed and what is already printed of the parts.")
      : tx("OpenCV watches the whole bed, not the parts.");
  return { ok: zone, text: where + " " + (masks ? tx("The toolhead and the gantry are left out.") : tx("The toolhead and the gantry are not left out: that is switched off.")) };
}

/** The control of one of the backend's settings, by its key; null while they are not read. */
const configControl = (config, data) => (key) => {
  const spec = config.phase === "ok" && data && data.spec.find((item) => item.key === key);
  return spec && config.values[key] !== undefined ? h(BackendSettingControl, { key, spec, config }) : null;
};

/** Whether a picture can go to an online AI: one of the services chosen has its key (null while it is not known). */
const onlineAnswers = (aiServices) => (aiServices.data ? [aiServices.data.monitor, ...aiServices.data.monitor_backups].some((one) => one && one.usable) : null);

/** Who can judge a print with these settings: "online", "local" or "nobody"; null while it is not known. */
function judgeNow(values, aiServices, localModel) {
  if (!values) return null;
  const online = values.ai_watch || values.ai_online !== false ? onlineAnswers(aiServices) : false;
  if (online !== false) return online && "online";
  if (localModel.phase !== "ok") return null;
  return localModel.data.available && values.local_enabled !== false ? "local" : "nobody";
}

function SubpageRow({ entry, meta, menu }) {
  return h(
    "button",
    { type: "button", className: "set-entry", "data-page": entry.id, onClick: () => menu.goTo(entry.id) },
    h("span", { className: "oui-row__icon oui-row__icon--accent" }, h(entry.icon)),
    h("span", { className: "oui-row__text" }, h("span", { className: "oui-row__name" }, entry.title), meta ? h("span", { className: "oui-row__meta set-entry__meta" }, meta) : null),
    h("span", { className: "set-entry__go", "aria-hidden": "true" }, h(Icons.Forward)),
  );
}

function AiPage({ active, menu }) {
  const { settings, update } = useSettings();
  const ai = settings.ai;
  const status = useNotifierStatus(active);
  const config = useBackendConfig(active);
  const calibration = useBackendJson("/api/camera/calibration", active, BACKEND_POLL_MS);
  const recordings = useBackendJson("/api/recordings", active, BACKEND_POLL_MS);
  const aiServices = useAiServices(active);
  const localModel = useBackendJson("/api/local_model", active, BACKEND_POLL_MS);
  const data = useMemo(() => (config.data ? localizeBackendSchema(config.data) : null), [config.data]);
  const values = config.phase === "ok" ? config.values : null;
  const control = configControl(config, data);
  const last = lastActionText(status);
  const looking = lookingText(calibration, config.values || {});
  const watching = Boolean(values && values.ai_watch); // the online AI watches
  const online = !values || watching || values.ai_online !== false; // 1.119: false = no picture goes to an online AI
  const judge = judgeNow(values, aiServices, localModel);
  const offline = judge === "local" || judge === "nobody"; // no online AI can be asked
  const act = (id) => {
    if (id === "cancel") return ai.autoCancel || menu.ask("autoCancel");
    update((draft) => Object.assign(draft.ai, { autoPause: id === "pause", autoCancel: false }));
  };
  return h(
    React.Fragment,
    null,
    config.phase !== "ok" && h(BackendNotice, { phase: config.phase }),
    values && h("div", { className: "oui-list" }, control("enabled")),
    values && h(SettingsGroup, { title: tx("Who watches the print"), help: ["ai", "what"] }, h(WatcherChoice, { config, data, aiServices, judge })),
    online && h(SettingsGroup, { title: tx("The AI service"), help: ["ai", "service"] }, h(AiServicesPanel, { use: "monitor", ai: aiServices })),
    h(
      SettingsGroup,
      { title: tx("When it sees a problem"), help: ["ai", "actions"] },
      h(ChoiceRows, { label: tx("When it sees a problem"), options: AI_ACTIONS, value: aiActionChosen(ai), onChange: act }),
      h(
        "p",
        { className: "set-group__note", "data-second-look": judge || "online" },
        !offline && tx("Before a pause or a cancel the AI looks again, at a new picture: if it no longer sees the problem, the print goes on.") + " ",
        judge === "local" && tx("The local model judges alone: three sure looks in a row are a problem, and it never goes further than a pause.") + " ",
        tx("The Raspberry does it all by itself, also with the phone off."),
      ),
      h(ServiceLine, { status }), // 1.162.0: next to the choice it is about (the service does it), not at the top of the page
      last && h("p", { className: "set-group__note" }, last),
      h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm set-inline-btn", "data-go": "notifications", onClick: () => menu.goTo("notifications") }, h(Icons.Bell, { size: 16 }), tx("Choose the notifications")),
      judge === "local" && h("p", { className: "set-group__note", "data-confidence": "local" }, tx("With the local model alone, its own threshold decides: «Sure from», in Monitor thresholds → Fine adjustments.")),
      values && !offline && h(ConfidenceChoice, { config, measured: aiServices.data && aiServices.data.monitor.alarm_from }),
      h("div", { className: "set-field__label fn-subtitle" }, tx("Defects to consider")),
      h(
        "div",
        { className: "oui-list" },
        AI_DEFECTS.map((defect) => h(SwitchRow, { key: defect.id, title: defect.title, detail: defect.detail, checked: ai.defects[defect.id], onChange: (value) => update((draft) => (draft.ai.defects[defect.id] = value)) })),
      ),
      h("p", { className: "set-group__note" }, tx("Of a defect that is off you get no notification and nothing is done: you only see it on the dashboard. The local model does not tell the defects apart: what it finds counts as «Spaghetti».")),
      // the online AI that watches tells at the first look and acts after the second: nothing to choose
      !watching && h("div", { className: "set-field__label fn-subtitle" }, tx("Checks in a row")),
      !watching && h(ChipChoice, { label: tx("Checks in a row"), options: CONFIRMATION_OPTIONS, value: ai.confirmations, onChange: (id) => update((draft) => (draft.ai.confirmations = id)) }),
      !watching &&
        h(
          "p",
          { className: "set-group__note" },
          tx("How many times in a row the monitor must find the problem before you are told or something is done.") +
            (values ? " " + tx("At least {seconds} s pass between two: each extra check makes the warning that much later.", { seconds: offline ? values.cooldown : values.ai_cooldown }) : ""),
        ),
    ),
    h(
      SettingsGroup,
      { title: tx("How the Raspberry looks at the print"), help: ["ai", "thresholds"] },
      watching && h("p", { className: "set-group__note", "data-watch-rest": "1" }, tx("The online AI watches: this is used only while no service can answer.")),
      h("div", { className: cx("set-status", looking.ok ? "set-status--ok" : "set-status--warn"), "data-looking": looking.ok ? "zone" : "band" }, h("span", { className: "set-status__dot" }), looking.text),
      h(
        "div",
        { className: "oui-list" },
        h(SubpageRow, { entry: AI_SUBPAGES[0], meta: cameraCalibrationSummary(calibration), menu }),
        h(SubpageRow, { entry: AI_SUBPAGES[1], meta: values ? tx("How watchful: {level}", { level: watchLevelName(values, modelLevelsOf(localModel)) }) : tx("How watchful it is, fine adjustments"), menu }),
        h(SubpageRow, { entry: AI_SUBPAGES[2], meta: localModelSummary(localModel, values), menu }),
      ),
    ),
    h(SettingsGroup, { title: tx("Measure the AI monitor"), help: ["recordings", "what"] }, h("div", { className: "oui-list" }, h(SubpageRow, { entry: AI_SUBPAGES[3], meta: recordingsSummary(recordings), menu }))),
  );
}

/**
 * Who watches the print (1.207.0, the backend's `ai_watch`). The online AI: how often it looks, and how long the free
 * plan of the service lasts at that pace. The Raspberry: whether it asks the online AI when in doubt (`ai_online`).
 */
function WatcherChoice({ config, data, aiServices, judge }) {
  const values = config.values;
  const spec = (key) => data.spec.find((item) => item.key === key);
  const paces = [...new Set([...WATCH_PACES, values.ai_every])].sort((a, b) => a - b);
  return h(
    React.Fragment,
    null,
    h(ChoiceRows, {
      label: tx("Who watches the print"),
      options: [
        { id: "online", label: tx("The online AI"), detail: spec("ai_watch").help },
        { id: "raspberry", label: tx("The Raspberry"), detail: tx("Every few seconds OpenCV compares the picture with the ones before and the local model rates it. It works without internet too.") },
      ],
      value: values.ai_watch ? "online" : "raspberry",
      onChange: (id) => config.set({ ai_watch: id === "online" }),
    }),
    values.ai_watch
      ? h(
          "div",
          { className: "set-form", "data-watch-every": values.ai_every },
          h("div", { className: "set-field__label fn-subtitle" }, spec("ai_every").label),
          h(ChipChoice, { label: spec("ai_every").label, options: paces.map((seconds) => ({ id: seconds, label: seconds < 60 ? seconds + " s" : decimalText(seconds / 60) + " min" })), value: values.ai_every, onChange: (value) => config.set({ ai_every: value }) }),
          h("p", { className: "set-group__note" }, spec("ai_every").help),
          h(FreePlanLine, { ai: aiServices.data, every: values.ai_every }),
        )
      : h("div", { className: "oui-list" }, h(BackendSettingControl, { spec: spec("ai_online"), config })),
    judge === "nobody" && h("p", { className: "set-group__note set-group__note--warn", "data-judge": "nobody" }, tx("The monitor cannot judge anything: no online AI is in use (switched off, or without a key) and no local model either. It needs one of the two.")),
  );
}

/** How long the free plan of the service in use lasts at this pace; nothing when its limit is not known. */
function FreePlanLine({ ai, every }) {
  const service = ai && ai.services.find((one) => one.id === ai.monitor.provider);
  const looks = service && (!ai.monitor.model || ai.monitor.model === service.defaults.monitor) ? service.free_looks : 0;
  if (!looks) return null;
  const hours = (looks * every) / 3600;
  const words = { service: service.name, count: looks.toLocaleString(LOCALE), hours: decimalText(Math.round(hours * 10) / 10) };
  return h(
    "p",
    { className: cx("set-group__note", hours < 24 && "set-group__note--warn"), "data-free-hours": Math.round(hours) },
    hours < 24
      ? tx("The free plan of {service} allows about {count} looks a day: {hours} hours of printing at this pace. Then the backup services are asked, or the Raspberry watches.", words)
      : tx("The free plan of {service} allows about {count} looks a day: enough for printing day and night at this pace.", words),
  );
}

/** The only confidence threshold (the backend's `ai_min_confidence`). `measured`: what 0, the automatic one, is for the service in use. */
function ConfidenceChoice({ config, measured }) {
  const confidence = config.values.ai_min_confidence;
  const choices = [...new Set([...CONFIDENCE_CHOICES, confidence])].sort((a, b) => a - b);
  const high = measured && confidence > Math.max(CONFIDENCE_WARN_ABOVE, measured);
  return h(
    "div",
    { className: "fn-confidence", "data-confidence": confidence },
    h("div", { className: "set-field__label" }, tx("Minimum AI confidence")),
    h(ChipChoice, { label: tx("Minimum AI confidence"), options: choices.map((value) => ({ id: value, label: value ? value + "%" : tx("Automatic") })), value: confidence, onChange: (value) => config.set({ ai_min_confidence: value }) }),
    measured &&
      h(
        "p",
        { className: cx("set-group__note", high && "fn-warn") },
        !confidence
          ? tx("The AI says how likely a failure is. It is a problem from {percent}% on, the value measured for this kind of service.", { percent: measured })
          : high
            ? tx("High: the AI is rarely this sure, so a failed print may go unnoticed. The value measured for this kind of service is {percent}%.", { percent: measured })
            : tx("The AI says how likely a failure is: from this value on it is a problem. The value measured for this kind of service is {percent}%.", { percent: measured }),
      ),
  );
}

/** One line for the row «Local model». */
function localModelSummary(localModel, values) {
  if (localModel.phase !== "ok") return "";
  const { available, source, last } = localModel.data;
  if (!available) return tx("Not installed");
  if (values && values.local_enabled === false) return tx("off");
  return (source === "own" ? tx("your model") : tx("KlippEye's model")) + (last && Number.isFinite(last.score) ? " • " + tx("last look: {score}%", { score: Math.round(last.score) }) : "");
}

/** Settings → AI monitor → Local model (1.106; a page of its own since 1.208.0): which one is in use and its last look, its
 *  switches, what it learned. Its thresholds are in Monitor thresholds. */
function LocalModelPage({ active, menu }) {
  const config = useBackendConfig(active);
  const localModel = useBackendJson("/api/local_model", active, BACKEND_POLL_MS);
  const data = useMemo(() => (config.data ? localizeBackendSchema(config.data) : null), [config.data]);
  if (config.phase !== "ok" || localModel.phase !== "ok") return h(BackendNotice, { phase: config.phase === "down" || localModel.phase === "down" ? "down" : "loading" });
  const { data: info, reload } = localModel;
  const { values } = config;
  const control = configControl(config, data);
  const asks = !values.ai_watch && values.ai_online !== false; // the Raspberry watches and may ask the online AI
  const last = info.last || {};
  const status = info.available
    ? tx("In use: {source} • version {version}", { source: info.source === "own" ? tx("your model") : tx("KlippEye's model"), version: info.version || "?" }) +
      (Number.isFinite(last.score) ? " • " + tx("last look: {score}%", { score: Math.round(last.score) }) : "")
    : tx("No local model installed yet: OpenCV and the online AI work without it.");
  return h(
    React.Fragment,
    null,
    h("div", { className: cx("set-status", info.available ? "set-status--ok" : "set-status--warn"), "data-local-model": info.available ? info.source : "none" }, h("span", { className: "set-status__dot" }), status),
    h("p", { className: "set-group__note" }, tx("A small image model that runs on the Raspberry, without internet: it rates how likely each picture shows a failed print.")),
    info.available &&
      h(
        SettingsGroup,
        {},
        h("div", { className: "oui-list" }, control("local_enabled"), asks && control("local_filter")),
        asks && last.checks > 0 && h("p", { className: "oui-caption" }, tx("Looks: {checks} • alarms it kept from the online AI: {filtered} • times it asked the online AI: {asked}", { checks: last.checks, filtered: last.filtered || 0, asked: last.asked || 0 })),
        values.local_enabled !== false && h(LocalTry),
        h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm set-inline-btn", "data-go": "detector", onClick: () => menu.goTo("detector") }, h(Icons.Sliders, { size: 16 }), tx("Its thresholds: Monitor thresholds → Fine adjustments")),
      ),
    info.available && h(FalseAlarmsPart, { learned: info.false_alarms, reload }),
    info.available && info.personal && h(PersonalLayerPart, { personal: info.personal, reload, control, on: values.personal_learning === true }),
  );
}

/**
 * 1.125: what the local model learned live from false alarms: the ones the person marked (kept, also across updates of
 * the model) and the online AI's «fine» (for some hours); «Forget» empties it.
 */
function FalseAlarmsPart({ learned, reload }) {
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  const person = (learned && learned.person) || 0;
  const online = (learned && learned.online) || 0;
  const forget = async () => {
    setBusy(true);
    const reply = await backendPost("/api/local_model", { forget_false_alarms: true });
    setBusy(false);
    setAsk(false);
    if (!reply.ok) toast.notice(reply.message || tx("the KlippEye service does not answer"), 5000);
    reload();
  };
  return h(
    SettingsGroup,
    { title: tx("False alarms it learned") },
    h(
      "p",
      { className: "set-group__note", "data-false-alarms": person + online },
      person || online
        ? tx("{person} marked by you, {online} judged fine by the online AI (for ten minutes). A picture like one of these, rated not much higher, is not an alarm.", { person, online })
        : tx("None yet. When you mark an alarm as «False alarm», or the online AI finds nothing where the local model had a doubt, it remembers that scene and stops raising alarms for it."),
    ),
    h("p", { className: "set-group__note" }, tx("They are kept apart: deleting recordings or alarms does not forget them. Marking that alarm «Real problem» afterwards forgets the scene.")),
    (person || online) > 0 &&
      (ask
        ? h(
            "div",
            { className: "set-confirm", role: "alertdialog", "aria-label": tx("Forget the false alarms it learned?") },
            h("span", null, tx("The local model forgets every false alarm it learned. Confirm?")),
            h(
              "div",
              { className: "set-confirm__buttons" },
              h("button", { type: "button", className: "oui-btn", onClick: () => setAsk(false) }, tx("No")),
              h("button", { type: "button", className: "oui-btn oui-btn--danger", disabled: busy, "data-forget-false": "", onClick: forget }, tx("Yes, forget")),
            ),
          )
        : h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm set-inline-btn", onClick: () => setAsk(true) }, h(Icons.RotateCcw, { size: 16 }), tx("Forget the false alarms it learned"))),
  );
}

/**
 * The personal layer (1.107, optional): what the local model learned from this printer's answers and labelled
 * recordings; its switch, how far it is, train now, and the examples carried to / from another printer.
 */
function PersonalLayerPart({ personal, reload, control, on }) {
  const [busy, setBusy] = useState("");
  const fileInput = useRef(null);
  const have = personal.have || { failed: 0, fine: 0 };
  const needed = personal.needed || { failed: 5, fine: 20 };
  const measured = personal.measured || {};
  const imported = personal.imported || [];
  let status;
  if (personal.training || busy === "train") status = tx("Learning from the examples…");
  else if (personal.trained)
    status =
      tx("Learned from {count} examples ({failed} failed, {fine} fine)", { count: personal.examples || 0, failed: personal.failed || 0, fine: personal.fine || 0 }) +
      " • " + (Number.isFinite(measured.right) ? tx("right {percent}% of the times", { percent: Math.round(measured.right * 100) }) : tx("not measured"));
  else
    status = tx("Not enough examples yet: {failed} of {needFailed} failed and {fine} of {needFine} fine pictures", {
      failed: have.failed,
      needFailed: needed.failed,
      fine: have.fine,
      needFine: needed.fine,
    });
  const run = async (what, job) => {
    setBusy(what);
    try {
      await job();
    } finally {
      setBusy("");
      reload();
    }
  };
  const train = () =>
    run("train", async () => {
      const reply = await backendPost("/api/local_model/personal", { train: true });
      if (!reply.ok) toast.notice(tx("Learning failed: {reason}", { reason: reply.message }), 5000);
      else if (reply.data && reply.data.personal && !reply.data.personal.trained) toast.action(tx("Not enough examples yet: answer «How did the print go?» after a few more prints"));
      else toast.action(tx("The local model learned from this printer's examples"));
    });
  const forget = () =>
    run("forget", async () => {
      const reply = await backendPost("/api/local_model/personal", { forget_imported: true });
      if (!reply.ok) toast.notice(reply.message, 5000);
    });
  const upload = (event) => {
    const file = event.target.files && event.target.files[0];
    event.target.value = "";
    if (!file) return;
    run("import", async () => {
      const form = new FormData();
      form.append("file", file, file.name);
      try {
        const response = await fetch("/api/local_model/personal/import", { method: "POST", body: form });
        const data = await response.json().catch(() => null);
        if (response.ok && data && data.ok) toast.action(data.imported === 1 ? tx("1 example imported") : tx("{count} examples imported", { count: data.imported }));
        else toast.notice(tx("Import failed: {reason}", { reason: (data && data.error) || "HTTP " + response.status }), 5000);
      } catch (error) {
        toast.notice(tx("the KlippEye service does not answer"), 5000);
      }
    });
  };
  return h(
    SettingsGroup,
    { title: tx("Learning from this printer") },
    h("div", { className: "oui-list" }, control("personal_learning")),
    on && h("div", { className: cx("set-status", personal.trained ? "set-status--ok" : "set-status--warn"), "data-personal": personal.trained ? "trained" : "waiting" }, h("span", { className: "set-status__dot" }), status),
    on && personal.error && personal.trained && h("p", { className: "oui-caption" }, personal.error),
    on &&
      h(
        "div",
        { className: "oui-btn-row set-personal-actions" },
        h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm", "data-personal-train": "", disabled: Boolean(busy) || personal.training, onClick: train }, h(Icons.Refresh, { size: 16 }), tx("Learn now")),
        h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm", "data-personal-export": "", disabled: Boolean(busy) || !(have.failed + have.fine), onClick: () => downloadFile("/api/local_model/personal/export", "klippeye-examples.zip") }, h(Icons.Download, { size: 16 }), tx("Export the examples")),
        h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm", "data-personal-import": "", disabled: Boolean(busy), onClick: () => fileInput.current && fileInput.current.click() }, h(Icons.Upload, { size: 16 }), tx("Import examples")),
        h("input", { ref: fileInput, type: "file", accept: ".zip,application/zip", hidden: true, onChange: upload }),
      ),
    on &&
      imported.length > 0 &&
      h(
        "p",
        { className: "oui-caption", "data-personal-imported": imported.length },
        tx("Examples from other printers: {list}", { list: imported.map((entry) => (entry.printer || entry.origin) + " (" + entry.pictures + ")").join(", ") }) + " ",
        h("button", { type: "button", className: "oui-btn oui-btn--quiet oui-btn--sm", "data-personal-forget": "", disabled: Boolean(busy), onClick: forget }, h(Icons.Trash, { size: 16 }), tx("Remove them")),
      ),
    on && h("p", { className: "set-group__note" }, tx("«Export the examples» saves them in a file, to import on another printer of yours.")),
  );
}

/** One line for the menu list; `config` is the backend's answer (/api/backend/config). */
function aiMonitorSummary(settings, config) {
  if (config.phase === "ok" && config.data.values.enabled === false) return tx("off");
  const { label } = AI_ACTIONS.find((one) => one.id === aiActionChosen(settings.ai));
  return tx("On a problem: {action}", { action: label[0].toLowerCase() + label.slice(1) });
}
