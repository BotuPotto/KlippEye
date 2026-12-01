/* ============================================================================
   45b · HOME CARDS OF THE MOMENT (1.163.0)
   Cards that Home shows only while they are useful (99-main.js, HOME_ONLY):
     · next      nothing prints: the next job of the queue and the newest files, one tap to print them again;
     · filament  the print is paused: load, unload and park, when the printer has those functions;
     · speed     a job prints: the speed and flow factors.
   ========================================================================== */

/** 1.163.0: Home reads the newest files once a minute, not every 8 s (the traffic budget of an idle Home). */
const HOME_FILES_POLL_MS = 60000;

/** Next in the queue, then the newest files. A print always goes through the confirmation window (`onPrint`). */
function NextPrintsCard({ onPrint }) {
  const queue = useJobQueue();
  const list = useFileList(true, 3, HOME_FILES_POLL_MS);
  const [starting, setStarting] = useState(false);
  const next = queue.available ? queue.jobs[0] : null;
  const recent = list.files.slice(0, 3);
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
          h("button", { type: "button", className: "oui-btn oui-btn--primary oui-btn--sm", "data-home-queue-start": "", onClick: () => setStarting(true) }, h(Icons.Play, { size: 16 }), tx("Start the queue")),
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
              h("button", { type: "button", className: "oui-btn oui-btn--sm", "aria-label": tx("Print again") + ": " + job.fileName, onClick: () => onPrint(job) }, h(Icons.Play, { size: 16 }), txc("verb", "Print")),
            );
          }),
        ),
      ),
    h(ConfirmDialog, {
      open: starting && Boolean(next),
      icon: h(Icons.Play),
      title: tx("Start the queue"),
      subtitle: next ? baseName(next.filename) : "",
      message: tx("The next job of the queue prints now."),
      confirmLabel: tx("Start the queue"),
      onConfirm: () => {
        setStarting(false);
        queueAction(() => jobQueueApi.start(), tx("Queue started"));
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
        onGcode(functions[one.id].command);
        toast.action(one.label);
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
