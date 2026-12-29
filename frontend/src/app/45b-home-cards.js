/* ============================================================================
   45b · HOME CARDS OF THE MOMENT (1.163.0)
   Cards that Home shows only while they are useful (99-main.js, HOME_ONLY):
     · next      nothing prints: the next job of the queue and the newest files, one tap to print them again;
     · filament  the print is paused: load, unload and park, when the printer has those functions;
     · speed     a job prints: the speed and flow factors.
   ========================================================================== */

/** 1.163.0: Home reads the newest files once a minute, not every 8 s (the traffic budget of an idle Home). */
const HOME_FILES_POLL_MS = 60000;

/** 1.201.6: the card with its title and three empty rows, as tall as with three files. */
function NextPrintsLoading() {
  return h(
    Card,
    { cardId: "next" },
    h(CardHeader, { title: tx("Next prints") }),
    h(
      "div",
      { className: "home-next", "data-home-next-loading": "", "aria-busy": "true" },
      h("div", { className: "oui-caption" }, tx("Loading...")),
      h(
        "div",
        { className: "home-recent" },
        [0, 1, 2].map((i) => h("div", { key: i, className: "home-recent__row", "aria-hidden": "true" }, h("span", { className: "home-recent__thumb home-ghost" }), h("span", { className: "home-ghost home-ghost--name" }))),
      ),
    ),
  );
}

/** Next in the queue, then the newest files. A print always goes through the confirmation window (`onPrint`). */
function NextPrintsCard({ onPrint }) {
  const queue = useJobQueue();
  const list = useFileList(true, 3, HOME_FILES_POLL_MS);
  const [starting, setStarting] = useState(false);
  const next = queue.available ? queue.jobs[0] : null;
  const startLabel = queue.automatic === false ? tx("Print the next one") : tx("Start the queue");
  const recent = list.files.slice(0, 3);
  if (list.loading || (queue.available === null && !queue.error)) return h(NextPrintsLoading); // 1.201.6: its place, while the two are read
  if (!next && !recent.length) return null;
  return h(
    Card,
    { cardId: "next" },
    h(CardHeader, { title: tx("Next prints") }),
    next &&
      h(
        "div",
        { className: "home-next", "data-home-queue": next.filename },
        h("div", { className: "oui-caption" }, tx("Next in the queue") + (queue.jobs.length > 1 ? " · " + queue.jobs.length : "")),
        h(
          "div",
          { className: "home-next__row" },
          h("span", { className: "home-next__name" }, baseName(next.filename)),
          h("button", { type: "button", className: "oui-btn oui-btn--primary oui-btn--sm", "data-home-queue-start": "", "aria-label": startLabel, onClick: () => setStarting(true) }, h(Icons.Play, { size: 16 }), h("span", { className: "home-next__btn-label" }, startLabel)),
        ),
      ),
    recent.length > 0 &&
      h(
        "div",
        { className: "home-next" },
        h("div", { className: "oui-caption" }, tx("Recent files")),
        h(
          "div",
          { className: "home-recent" },
          recent.map((file) => {
            const job = { path: file.path, fileName: baseName(file.path), thumbnail: list.thumbs[file.path] || null };
            return h(
              "div",
              { key: file.path, className: "home-recent__row", "data-home-recent": file.path },
              h(PrintThumb, { src: job.thumbnail, className: "home-recent__thumb" }),
              h("span", { className: "home-next__name" }, job.fileName),
              h("button", { type: "button", className: "oui-btn oui-btn--sm", "aria-label": txc("verb", "Print") + ": " + job.fileName, onClick: () => onPrint(job) }, h(Icons.Play, { size: 16 }), h("span", { className: "home-next__btn-label" }, txc("verb", "Print"))),
            );
          }),
        ),
      ),
    h(ConfirmDialog, {
      open: starting && Boolean(next),
      icon: h(Icons.Play),
      title: startLabel,
      subtitle: next ? breakableName(baseName(next.filename)) : "",
      message: tx("The next job of the queue prints now."),
      confirmLabel: startLabel,
      onConfirm: () => {
        setStarting(false);
        queueAction(() => jobQueueApi.start(), queue.automatic === false ? "" : tx("Queue started"));
      },
      onCancel: () => setStarting(false),
    }),
  );
}

const FILAMENT_PAUSE_FUNCTIONS = [
  { id: "load", label: tx("Load filament") },
  { id: "unload", label: tx("Unload filament") },
  { id: "park", label: tx("Park") },
];

/** In a pause: the printer's own load, unload and park functions (Settings → Printer functions), each after a confirmation. */
function FilamentPauseCard({ onGcode }) {
  const functions = usePrinterFunctions();
  const [asked, setAsked] = useState(null);
  const buttons = FILAMENT_PAUSE_FUNCTIONS.filter((one) => functions[one.id].command);
  if (!buttons.length) return null;
  return h(
    Card,
    { cardId: "filament" },
    h(CardHeader, { title: tx("Filament and park") }),
    h(
      "div",
      { className: "oui-btn-row" },
      buttons.map((one) => h("button", { key: one.id, type: "button", className: "oui-btn", "data-home-function": one.id, onClick: () => setAsked(one) }, one.label)),
    ),
    h(ConfirmDialog, {
      open: Boolean(asked),
      icon: h(Icons.Warning),
      title: asked ? asked.label : "",
      subtitle: tx("The print stays paused"),
      message: tx("The printer runs this now. Be sure the head and the filament are clear."),
      confirmLabel: asked ? asked.label : "",
      onConfirm: () => {
        const one = asked;
        setAsked(null);
        onGcode(functions[one.id].command, one.label);
      },
      onCancel: () => setAsked(null),
    }),
  );
}

/** While a job prints: the speed and flow factors, the same rows as the Tune card. */
function SpeedFlowCard({ capabilities, onGcode }) {
  const { values, refresh } = useTuneStatus();
  const rows = tuneRows(capabilities)[0].rows.filter((row) => values && values[row.id] !== null && values[row.id] !== undefined);
  const send = (script) => {
    onGcode(script);
    setTimeout(refresh, 400);
  };
  return h(
    Card,
    { cardId: "speed", className: "tune-card" },
    h(CardHeader, { title: tx("Speed and flow") }),
    !values ? h("div", { className: "oui-notice" }, tx("Waiting for Klipper…")) : rows.map((row) => h(TuneRow, { key: row.id, row, value: values[row.id], onSend: send })),
  );
}

/* ---------------------------------------------------------------------------
   1.167.0: the «finished» moment. It lasts 30 minutes after the job's end_time (Moonraker's history), until a new print,
   until a heater target is raised by hand, or until a tap on «Done» (kept per job in localStorage).
   ------------------------------------------------------------------------- */
const DONE_STATES = ["complete", "cancelled", "error"];
const DONE_MOMENT_MS = 30 * 60 * 1000;
const DONE_DISMISSED_KEY = "ke_done_dismissed"; // the id of the last print dismissed: one key, not one per print
let lastJobRead = null; // { key, job }: the history is read once per job end, not on every visit to Home

function doneMoment(lastJob, status, now) {
  if (!lastJob || now - lastJob.end > DONE_MOMENT_MS) return false;
  return !(status.hotend.target > lastJob.targets[0] || status.bed.target > lastJob.targets[1]);
}

/** The job that has just ended (null while one prints, when none ended lately or after «Done»), read from the history once. */
function useLastJob(printStatus, status) {
  const key = DONE_STATES.includes(printStatus.state) && !printStatus.printing ? [printStatus.state, printStatus.filePath, printStatus.time].join("|") : "";
  const [job, setJob] = useState(lastJobRead && lastJobRead.key === key ? lastJobRead.job : null);
  const [now, setNow] = useState(Date.now());
  const [, redraw] = useState(0);
  const [failed, setFailed] = useState(""); // the key whose history could not be read: Home stops waiting, the next visit asks again
  const targets = useRef([0, 0]);
  targets.current = [status.hotend.target || 0, status.bed.target || 0];
  useEffect(() => {
    if (!key) {
      lastJobRead = null;
      return setJob(null);
    }
    if (lastJobRead && lastJobRead.key === key) return setJob(lastJobRead.job);
    let cancelled = false;
    let retry = null;
    const read = (again) =>
      fetchFresh("/server/history/list?limit=1&order=desc")
        .then((response) => (response.ok ? response.json() : null))
        .then((json) => {
          const last = json && json.result && json.result.jobs && json.result.jobs[0];
          // shortcut: the window counts from Moonraker's end_time on this device's clock; a phone clock off by minutes moves the window
          const found = last && last.end_time && (!printStatus.filePath || last.filename === printStatus.filePath);
          if (!found && again && !cancelled) {
            retry = setTimeout(() => read(false), 4000); // the history may not hold the job yet: one more look, no polling
            return;
          }
          const job = found ? { id: last.job_id, file: last.filename, end: last.end_time * 1000, duration: last.print_duration || 0, exists: last.exists !== false, targets: targets.current } : null;
          lastJobRead = { key, job };
          if (!cancelled) setJob(job);
        })
        .catch(() => !cancelled && setFailed(key)); // no [history] in Moonraker: no card
    read(true);
    return () => {
      cancelled = true;
      clearTimeout(retry);
    };
  }, [key]);
  const dismissed = job && storage.get(DONE_DISMISSED_KEY) === String(job.id);
  useEffect(() => {
    if (!job || dismissed) return undefined;
    const tick = () => {
      setNow(Date.now());
      if (Date.now() - job.end > DONE_MOMENT_MS) clearInterval(timer); // the window is over: nothing more to watch
    };
    const timer = setInterval(tick, 30000);
    tick();
    return () => clearInterval(timer);
  }, [job, dismissed]);
  const pending = Boolean(key) && failed !== key && !(lastJobRead && lastJobRead.key === key); // 1.201.6: Home waits for it
  return { pending, lastJob: dismissed ? null : job, now, dismiss: () => (storage.set(DONE_DISMISSED_KEY, String(job.id)), redraw((n) => n + 1)) };
}

const DONE_TITLES = { complete: () => tx("Finished"), cancelled: () => tx("Cancelled"), error: () => tx("Stopped by an error") };

/** After a print: the file and how long it took, then «How did it go?», print it again and cool down (each print or heater action asks first). */
function DoneCard({ job, state, review, thumbnail, onPrint, onGcode, onDismiss }) {
  const [cooling, setCooling] = useState(false);
  if (!job) return null;
  const finished = state === "complete";
  const toReview = () => document.querySelector("[data-print-review]:not([data-print-review=done])")?.scrollIntoView({ behavior: "smooth", block: "center" });
  return h(
    Card,
    { cardId: "done", "data-home-done": state },
    h(CardHeader, { title: DONE_TITLES[state] ? DONE_TITLES[state]() : tx("Finished") }),
    h(
      "div",
      { className: "home-next home-done__what" },
      h("span", { className: "home-next__name", "data-done-file": "" }, baseName(job.file)),
      h("div", { className: "oui-caption" }, finished ? tx("Printed in") + " " + formatDuration(job.duration) : tx("Stopped after {time}", { time: formatDuration(job.duration) })),
    ),
    finished && review && h("button", { type: "button", className: "oui-btn oui-btn--primary oui-btn--block mb-4", "data-done-review": "", onClick: toReview }, tx("How did it go?")),
    h(
      "div",
      { className: "oui-btn-row home-done__row" },
      job.exists && h("button", { type: "button", className: "oui-btn", "data-done-again": "", onClick: () => onPrint({ path: job.file, fileName: baseName(job.file), thumbnail }) }, tx("Print again")),
      finished && h("button", { type: "button", className: "oui-btn", "data-done-cool": "", onClick: () => setCooling(true) }, tx("Cool down")),
      h("button", { type: "button", className: "oui-btn oui-btn--quiet", "data-done-dismiss": "", onClick: onDismiss }, tx("Done")),
    ),
    h(ConfirmDialog, {
      open: cooling,
      icon: h(Icons.Warning),
      title: tx("Cool down"),
      message: tx("Every heater is switched off now."),
      confirmLabel: tx("Cool down"),
      onConfirm: () => {
        setCooling(false);
        onGcode("TURN_OFF_HEATERS", tx("Cool down"));
      },
      onCancel: () => setCooling(false),
    }),
  );
}
