/* ============================================================================
   20b · UPLOADS (1.160.0, rule R3)
   One way to put files on the Raspberry, for the print files and the config files:
     · sendFormWithProgress   one POST with the real upload progress (XMLHttpRequest: fetch has none)
     · useUploads             the queue: one row and one bar per file, one or two at a time, a failed file stays with its
                              reason and a "Retry" that sends that file again (the File is kept in memory), the rows clear
                              themselves a few seconds after everything arrived
     · UploadRows             the rows
     · useFileDrop, UploadAnswer   what a drag from the computer shows before the drop
   ========================================================================== */

const UPLOAD_PARALLEL = 2;
const UPLOAD_CLEAR_MS = 4000;

/** Moonraker's own words when it can be read, else "HTTP 507". */
function uploadReason(xhr) {
  try {
    const json = JSON.parse(xhr.responseText);
    const error = json && json.error;
    const text = typeof error === "string" ? error : error && error.message;
    if (text) return text;
  } catch (e) {}
  return "HTTP " + xhr.status;
}

/** POSTs `form` to `url`; `onProgress(sent, total)` follows the bytes leaving this device. Rejects with an Error that says why. */
function sendFormWithProgress(url, form, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);
    xhr.upload.onprogress = (event) => event.lengthComputable && onProgress(event.loaded, event.total);
    xhr.onload = () => (xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new Error(uploadReason(xhr))));
    xhr.onerror = () => reject(new Error(tx("the connection was lost")));
    xhr.ontimeout = xhr.onerror;
    xhr.send(form);
  });
}

/** "PNG", "GCODE"; "file" when the name has no extension. */
function uploadKindLabel(name) {
  const dot = name.lastIndexOf(".");
  return dot > 0 && dot < name.length - 1 ? name.slice(dot + 1).toUpperCase() : tx("file");
}

/** "12 s", "1m 05s", "1h 02m" */
function formatTimeLeft(seconds) {
  const total = Math.max(1, Math.ceil(seconds));
  if (total < 60) return total + " s";
  if (total < 3600) return Math.floor(total / 60) + "m " + String(total % 60).padStart(2, "0") + "s";
  return Math.floor(total / 3600) + "h " + String(Math.floor((total % 3600) / 60)).padStart(2, "0") + "m";
}

/**
 * `send(file, onProgress, target)` puts one file up (`target` is what add() was given: the folder it goes to) (a promise that rejects with the reason); `onSettled()` runs after each file.
 * Returns { rows, add(files), retry(id), dismiss(id) }.
 */
function useUploads({ send, onSettled }) {
  const [rows, setRows] = useState([]);
  const rowsRef = useRef([]);
  const files = useRef(new Map()); // id -> { file, target }, kept for "Retry" (the File stays in memory)
  const counter = useRef(0);
  const sendRef = useRef(send);
  const settledRef = useRef(onSettled);
  sendRef.current = send;
  settledRef.current = onSettled;

  const commit = (next) => {
    rowsRef.current = next;
    setRows(next);
  };
  const patch = (id, change) => commit(rowsRef.current.map((row) => (row.id === id ? { ...row, ...change } : row)));
  const release = (row) => row.thumb && URL.revokeObjectURL(row.thumb);

  const pump = () => {
    let running = rowsRef.current.filter((row) => row.state === "sending").length;
    for (const row of rowsRef.current) {
      if (running >= UPLOAD_PARALLEL) break;
      if (row.state !== "queued") continue;
      running++;
      patch(row.id, { state: "sending", loaded: 0, startedAt: Date.now(), error: "" });
      const started = Date.now();
      Promise.resolve()
        .then(() => sendRef.current(files.current.get(row.id).file, (loaded, total) => patch(row.id, { loaded, total, startedAt: started }), files.current.get(row.id).target))
        .then(
          () => patch(row.id, { state: "done", loaded: row.size, total: row.size }),
          (error) => patch(row.id, { state: "failed", error: (error && error.message) || tx("error") }),
        )
        .then(() => {
          if (settledRef.current) settledRef.current();
          pump();
        });
    }
  };

  const add = (list, target) => {
    const fresh = list.map((file) => ({
      id: ++counter.current,
      name: file.name,
      size: file.size,
      state: "queued",
      loaded: 0,
      total: file.size,
      startedAt: 0,
      error: "",
      thumb: file.type && file.type.indexOf("image/") === 0 && file.size < 20 * 1024 * 1024 ? URL.createObjectURL(file) : "",
    }));
    list.forEach((file, index) => files.current.set(fresh[index].id, { file, target }));
    commit([...rowsRef.current, ...fresh]);
    pump();
  };
  const retry = (id) => {
    patch(id, { state: "queued", loaded: 0, error: "" });
    pump();
  };
  const dismiss = (id) => {
    rowsRef.current.filter((row) => row.id === id).forEach(release);
    files.current.delete(id);
    commit(rowsRef.current.filter((row) => row.id !== id));
  };

  // a few seconds after everything arrived the rows go; a failed row stays until it is sent or dismissed
  const allDone = rows.length > 0 && rows.every((row) => row.state === "done");
  useEffect(() => {
    if (!allDone) return undefined;
    const timer = setTimeout(() => {
      rowsRef.current.forEach(release);
      files.current.clear();
      commit([]);
    }, UPLOAD_CLEAR_MS);
    return () => clearTimeout(timer);
  }, [allDone]);
  useEffect(() => () => rowsRef.current.forEach(release), []);

  return { rows, add, retry, dismiss };
}

/** One row per file: what it is, its own bar, and below it the figures, the reason or what arrived. */
function UploadRows({ uploads }) {
  const rows = useRowExit(uploads.rows, (row) => row.id, "", true);
  if (!rows.length) return null;
  const now = Date.now();
  return h(
    "div",
    { className: "upl-list", "aria-live": "polite" },
    rows.map((entry) => {
      const row = entry.item;
      const percent = row.total > 0 ? Math.min(100, Math.floor((row.loaded / row.total) * 100)) : 0;
      const seconds = (now - row.startedAt) / 1000;
      const speed = row.state === "sending" && seconds > 0.3 && row.loaded > 0 ? row.loaded / seconds : 0;
      let detail;
      if (row.state === "queued") detail = tx("Waiting");
      else if (row.state === "sending")
        detail = [percent + "%", speed ? tx("{time} left", { time: formatTimeLeft((row.total - row.loaded) / speed) }) : tx("starting..."), speed ? formatBytes(Math.round(speed)) + tx("/s") : ""].filter(Boolean).join(" · ");
      else if (row.state === "done") detail = uploadKindLabel(row.name) + " · " + formatBytes(row.size);
      else detail = row.error;
      return h(
        "div",
        { key: row.id, className: cx("upl-row", "is-" + row.state, entry.leaving && "is-leaving"), ref: entry.leaving ? rowExitRef : undefined, "data-upload": row.name, "data-state": row.state },
        row.thumb && row.state === "done" ? h("img", { className: "upl-row__thumb", src: row.thumb, alt: "" }) : h(FileGlyph, { kind: fileKind(row.name) }),
        h(
          "div",
          { className: "upl-row__text" },
          h("span", { className: "upl-row__name" }, row.name),
          row.state !== "done" && h("div", { className: "oui-progress upl-row__bar", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": percent }, h("div", { className: cx("oui-progress__bar", row.state === "failed" && "oui-progress__bar--danger"), style: { width: percent + "%" } })),
          h("span", { className: "upl-row__detail", "data-detail": "" }, detail),
        ),
        row.state === "failed" && h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--danger-soft", "data-upload-retry": "", onClick: () => uploads.retry(row.id) }, tx("Retry")),
        (row.state === "failed" || row.state === "queued") && h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--icon oui-btn--quiet", "aria-label": tx("Remove from the list"), title: tx("Remove from the list"), onClick: () => uploads.dismiss(row.id) }, h(Icons.Close, { size: 16 })),
      );
    }),
  );
}

/** Ticks while something is sending, so that time left and speed move between two progress events. */
function useUploadClock(uploads) {
  const [, tick] = useState(0);
  const busy = uploads.rows.some((row) => row.state === "sending");
  useEffect(() => {
    if (!busy) return undefined;
    const timer = setInterval(() => tick((n) => n + 1), 500);
    return () => clearInterval(timer);
  }, [busy]);
}

const dragCarriesFiles = (event) => Array.from(event.dataTransfer.types || []).includes("Files");

/**
 * Files dragged in from the computer: `over` is null, or what is being carried ({ count, name, size }; a browser tells the
 * name and size only after the drop, so they are there when it says them) from the moment they enter, before the drop.
 */
function useFileDrop(onFiles) {
  const [over, setOver] = useState(null);
  const describe = (event) => {
    const items = Array.from(event.dataTransfer.items || []).filter((item) => item.kind === "file");
    const first = items.length === 1 && items[0].getAsFile ? items[0].getAsFile() : null;
    return { count: items.length || 1, name: first ? first.name : "", size: first ? first.size : 0 };
  };
  return {
    over,
    props: {
      onDragOver: (event) => {
        if (!dragCarriesFiles(event)) return;
        event.preventDefault();
        if (!over) setOver(describe(event));
      },
      onDragLeave: (event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOver(null);
      },
      onDrop: (event) => {
        if (!dragCarriesFiles(event)) return;
        event.preventDefault();
        setOver(null);
        onFiles(Array.from(event.dataTransfer.files));
      },
    },
  };
}

/** Over a card that takes files: an accent border, a soft glow and the words, before the drop. `where` says into which folder. */
function UploadAnswer({ over, where }) {
  if (!over) return null;
  const what = over.name ? over.name + (over.size ? " · " + formatBytes(over.size) : "") : over.count > 1 ? tx("{count} files", { count: over.count }) : "";
  return h(
    "div",
    { className: "upl-answer", "data-upload-answer": "" },
    h(Icons.Upload, { size: 28 }),
    h("span", { className: "upl-answer__title" }, tx("Release to upload")),
    what && h("span", { className: "upl-answer__what" }, what),
    h("span", { className: "upl-answer__where" }, where),
  );
}
