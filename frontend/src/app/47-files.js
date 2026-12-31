/* ============================================================================
   47 · FILES
   The G-code library, newest first, with thumbnails, estimated time and
   filament weight, and a confirmation before a print starts. A long press on a
   file opens its menu (open in the editor, rename, move, delete): see 49-file-actions.js.
   The card shows one folder at a time (1.210.0); a search looks in all of them.
   ========================================================================== */

const GCODES_ROOT = "gcodes";
const FILES_METADATA_LIMIT = 8; // metadata (and thumbnails) are fetched for the newest N files...
const FILES_METADATA_LIMIT_WIDE = 24; // ...a wide screen shows far more tiles at once
const FILES_SHOWN_STEP = 60; // 1.201.14: files (and videos) drawn at first, and added by "Show more": a thousand froze a phone

/* ---------------------------------------------------------------------------
   Moonraker file API (the "gcodes" root). The backend forwards every
   method of /server/*, DELETE included, straight to Moonraker.
   ------------------------------------------------------------------------- */
const encodeRemotePath = (path) => path.split("/").map(encodeURIComponent).join("/");

/** 1.107.1: a file's name that wraps after its separators (_ . -) rather than in the middle of a word. */
function breakableName(name) {
  const parts = String(name || "").match(/[^_.\-]*[_.\-]?/g).filter(Boolean); // no lookbehind: Safari before 16.4 cannot read it
  return parts.flatMap((part, index) => (index ? [h("wbr", { key: "w" + index }), part] : [part]));
}

function ShowMore({ left, onClick }) {
  return left > 0 ? h("button", { type: "button", className: "oui-btn oui-btn--block history-more", onClick }, tx("Show more ({count} left)", { count: left })) : null;
}

/** The words of a refused request (moonrakerError), else the status. */
async function responseError(response) {
  try {
    const message = moonrakerError(await response.json());
    if (message) return message;
  } catch (e) {}
  return "HTTP " + response.status;
}

const gcodeFilesApi = {
  /** Deletes the file from the Raspberry's disk. Moonraker refuses the file that is printing. */
  async remove(path) {
    const response = await fetchFresh("/server/files/" + GCODES_ROOT + "/" + encodeRemotePath(path), { method: "DELETE" });
    if (!response.ok) throw new Error(await responseError(response));
  },

  /** The file's text, or with `maxBytes` just its start (cut at a line end): { text, truncated }. */
  async read(path, maxBytes) {
    const response = await fetchFresh("/server/files/" + GCODES_ROOT + "/" + encodeRemotePath(path));
    if (!response.ok) throw new Error(await responseError(response));
    if (!maxBytes || !response.body || !response.body.getReader) return { text: await response.text(), truncated: false };
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let text = "";
    let received = 0;
    let truncated = false;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      received += value.length;
      text += decoder.decode(value, { stream: true });
      if (received >= maxBytes) {
        truncated = true;
        reader.cancel().catch(noop); // stop the download: the rest of a long file is not needed
        break;
      }
    }
    if (truncated) text = text.slice(0, Math.max(0, text.lastIndexOf("\n")));
    return { text, truncated };
  },
};

/** Grams of a file (1.201.5): the slicer's total, else the sum of its tools, else the length of a 1.75 mm filament at
 * 1.24 g/cm³ (about 3 g a metre); 0 when the file says nothing. */
function filamentGrams(meta) {
  const total = meta.filament_weight_total || (meta.filament_weights || []).reduce((sum, grams) => sum + (grams || 0), 0);
  return total > 0 ? total : (meta.filament_total || 0) * Math.PI * (1.75 / 2) ** 2 * 0.00124;
}

function formatFilamentWeight(meta) {
  const grams = filamentGrams(meta);
  if (grams <= 0) return "--";
  return grams >= 1000 ? formatNumber(grams / 1000, 2) + " kg" : Math.round(grams) + " g";
}

/**
 * G-code file list, refreshed every 8 s (or `pollMs`) while `active`. Metadata is fetched for
 * the newest `metadataLimit` files only (of `folder`, when one is given: "" is the root), and only once per file version.
 */
function useFileList(active, metadataLimit = FILES_METADATA_LIMIT, pollMs = POLL_MS.files, folder = null) {
  const [state, setState] = useState({ files: [], loading: true, error: null });
  // 1.40: sorting by print time, filament or last print needs every file's metadata (read a few at a time, once each)
  const [allMeta, setAllMeta] = useState(false);
  const limit = allMeta ? Infinity : metadataLimit;
  const [meta, setMeta] = useState({}); // path -> metadata
  const [thumbs, setThumbs] = useState({}); // path -> thumbnail URL
  const fetchedVersion = useRef({}); // path -> modified time already fetched
  const refreshRef = useRef(null);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;

    const keep = (path, modified, result) => {
      fetchedVersion.current[path] = modified;
      return [path, result, result.thumbnails && result.thumbnails.length > 0 ? thumbnailUrl(path, result) : null];
    };
    const show = (found) => {
      setMeta((previous) => ({ ...previous, ...Object.fromEntries(found.map(([path, result]) => [path, result])) }));
      const pictured = found.filter(([, , thumbnail]) => thumbnail);
      if (pictured.length) setThumbs((previous) => ({ ...previous, ...Object.fromEntries(pictured.map(([path, , thumbnail]) => [path, thumbnail])) }));
    };
    /** 1.201.14: every file's metadata: one request for each folder that holds an unread file (hundreds of files took a minute one by one). */
    const readFolders = async (files) => {
      const unread = new Map(files.filter((file) => fetchedVersion.current[file.path] !== file.modified).map((file) => [file.path, file.modified]));
      const folders = new Set([...unread.keys()].map((path) => path.slice(0, path.lastIndexOf("/") + 1)));
      for (const folder of folders) {
        if (cancelled) break;
        try {
          const path = [GCODES_ROOT, folder.slice(0, -1)].filter(Boolean).join("/");
          const result = (await fetchJson("/server/files/directory?path=" + encodeURIComponent(path) + "&extended=true")).result || {};
          if (cancelled) break;
          // a file Moonraker has not read yet has only these four: asked again at the next look
          const read = (result.files || []).filter((entry) => Object.keys(entry).some((key) => !["filename", "modified", "size", "permissions"].includes(key)));
          show(read.filter((entry) => unread.has(folder + entry.filename)).map((entry) => keep(folder + entry.filename, unread.get(folder + entry.filename), entry)));
        } catch (e) {}
      }
    };

    const refresh = async () => {
      try {
        const json = await fetchJson("/server/files/list?root=gcodes");
        const files = json.result || [];
        files.sort((a, b) => (b.modified || 0) - (a.modified || 0));
        if (cancelled) return;
        setState({ files, loading: false, error: null });
        if (limit === Infinity) await readFolders(files);
        else
          for (const file of (folder === null ? files : files.filter((one) => parentPath(one.path) === folder)).slice(0, limit)) {
            if (cancelled) break;
            if (fetchedVersion.current[file.path] === file.modified) continue;
            try {
              const response = await fetchFresh("/server/files/metadata?filename=" + encodeURIComponent(file.path));
              if (!response.ok) continue; // Moonraker has not read the file yet (404): asked again at the next look
              const result = (await response.json()).result || {};
              if (cancelled) break;
              show([keep(file.path, file.modified, result)]);
            } catch (e) {}
          }
      } catch (e) {
        if (!cancelled) setState((previous) => ({ ...previous, loading: false, error: e.message || tx("Error") }));
      }
    };

    refreshRef.current = refresh;
    const stopPolling = startPolling(refresh, pollMs);
    return () => {
      cancelled = true;
      stopPolling();
    };
  }, [active, limit, pollMs, folder]);

  return {
    ...state,
    /** true: read the metadata of every file, not only of the newest ones. */
    needAllMeta: setAllMeta,
    meta,
    thumbs,
    /** Reads the list again now. */
    reload: () => refreshRef.current && refreshRef.current(),
    /** Drops a file from the list at once (after it was deleted), without waiting for the next read. */
    forget: (path) => setState((previous) => ({ ...previous, files: previous.files.filter((file) => file.path !== path) })),
  };
}

/* ---------------------------------------------------------------------------
   Order and search (1.40): the order is kept on this device; the search and the folder shown are not
   ------------------------------------------------------------------------- */
const GCODE_VIEW_KEY = "ke_gcode_view";
const GCODE_SORTS = [
  { id: "newest", label: tx("Newest first") },
  { id: "oldest", label: tx("Oldest first") },
  { id: "name", label: tx("Name A→Z") },
  { id: "name-desc", label: tx("Name Z→A") },
  { id: "time", label: tx("Shortest print first"), meta: true },
  { id: "time-desc", label: tx("Longest print first"), meta: true },
  { id: "filament", label: tx("Most filament first"), meta: true },
  { id: "size", label: tx("Largest first") },
  { id: "printed", label: tx("Last printed first"), meta: true },
];
const gcodeViewStore = (() => {
  const saved = storage.getJson(GCODE_VIEW_KEY) || {};
  let view = { sort: GCODE_SORTS.some((sort) => sort.id === saved.sort) ? saved.sort : "newest", query: "", folder: "" };
  const listeners = new Set();
  return {
    snapshot: () => view,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    set(change) {
      view = { ...view, ...change };
      storage.set(GCODE_VIEW_KEY, JSON.stringify({ sort: view.sort }));
      listeners.forEach((listener) => listener());
    },
  };
})();
const useGcodeView = () => useSyncExternalStore(gcodeViewStore.subscribe, gcodeViewStore.snapshot);
/** The folder whose files are on screen, null while a search shows those of every folder. */
const shownGcodeFolder = () => (gcodeViewStore.snapshot().query.trim() ? null : gcodeViewStore.snapshot().folder);

/**
 * The folders inside the one shown, by name, hidden ones left out: those the files' paths name, and those of one read of the
 * folder when it is opened or `version` says something changed (an empty folder has no paths). No polling.
 */
function useGcodeFolders(list, folder, version) {
  const [read, setRead] = useState({ folder: null, folders: [] });
  const said = useRef(false); // a folder that cannot be read is said once, until a read works again
  useEffect(() => {
    let current = true;
    configFilesApi.listDirectory(folder, GCODES_ROOT).then(
      (entries) => {
        said.current = false;
        if (current) setRead({ folder, folders: entries.folders });
      },
      () => {
        if (!current) return; // another folder is on screen: its own read says what is wrong with it
        if (!said.current) toast.notice(tx("Cannot read the folder"));
        said.current = true;
      },
    );
    return () => {
      current = false;
    };
  }, [folder, version]);
  const prefix = folder ? folder + "/" : "";
  const found = new Map();
  for (const file of list.files) {
    const rest = file.path.startsWith(prefix) ? file.path.slice(prefix.length) : "";
    if (rest.includes("/")) found.set(rest.split("/")[0], 0);
  }
  if (read.folder === folder) read.folders.forEach((dir) => found.set(dir.name, dir.modified));
  const folders = [...found].filter(([name]) => !isHiddenName(name)).map(([name, modified]) => ({ type: "folder", name, path: joinPath(folder, name), modified }));
  return sortConfigItems(folders, "name");
}

/**
 * The files as the view says: those of the folder shown, or those of every folder that match the search (by name and
 * folder), in the chosen order; files with no figure for it go last.
 */
function orderedFiles(list, view) {
  const needle = view.query.trim().toLowerCase();
  const files = list.files.filter((file) => (needle ? file.path.toLowerCase().includes(needle) : parentPath(file.path) === view.folder));
  const meta = (file) => list.meta[file.path] || {};
  const name = (file) => file.path.split("/").pop();
  const byName = (a, b) => name(a).localeCompare(name(b), undefined, { numeric: true, sensitivity: "base" });
  const figure = (pick, descending) => (a, b) => {
    const [x, y] = [pick(a), pick(b)];
    if (!(x > 0) && !(y > 0)) return byName(a, b);
    if (!(x > 0)) return 1;
    if (!(y > 0)) return -1;
    return (descending ? y - x : x - y) || byName(a, b);
  };
  const weight = (file) => filamentGrams(meta(file));
  const compare = {
    newest: (a, b) => (b.modified || 0) - (a.modified || 0),
    oldest: (a, b) => (a.modified || 0) - (b.modified || 0),
    name: byName,
    "name-desc": (a, b) => byName(b, a),
    time: figure((file) => meta(file).estimated_time, false),
    "time-desc": figure((file) => meta(file).estimated_time, true),
    filament: figure(weight, true),
    size: figure((file) => file.size, true),
    printed: figure((file) => meta(file).print_start_time, true),
  }[view.sort];
  return files.sort(compare || ((a, b) => (b.modified || 0) - (a.modified || 0)));
}

/** The order menu of the files card. */
function GcodeSortButton({ view }) {
  const menu = useDropdown();
  const current = GCODE_SORTS.find((sort) => sort.id === view.sort) || GCODE_SORTS[0];
  return h(
    React.Fragment,
    null,
    h(
      "button",
      { type: "button", ref: menu.anchorRef, className: "files-sort__btn", "aria-haspopup": "menu", "aria-expanded": menu.open, "aria-label": current.label + ", " + tx("Order"), onClick: menu.toggle },
      h("span", { className: "files-sort__icon" }, h(Icons.Sort)),
      h("span", { className: "files-sort__label" }, current.label),
      h("span", { className: cx("menu-chevron", menu.open && "is-open") }, h(Icons.Chevron, { size: 14 })),
    ),
    h(
      DropdownMenu,
      { menu },
      h(MenuLabel, null, tx("Order")),
      GCODE_SORTS.map((sort) =>
        h(
          "button",
          { key: sort.id, type: "button", className: "oui-menu__item console-option", role: "menuitemradio", "aria-checked": view.sort === sort.id, "data-sort": sort.id, onClick: () => (gcodeViewStore.set({ sort: sort.id }), menu.close()) },
          h("span", { className: "oui-menu__icon" }, view.sort === sort.id ? h(Icons.Check, { size: 18 }) : null),
          h("span", { className: "oui-menu__text" }, h("span", { className: "oui-menu__title" }, sort.label)),
        ),
      ),
    ),
  );
}

/**
 * `onMenu({ file, fileName, meta, thumbnail })` runs on a long press (or right click) anywhere on the tile, and on its ⋯ button (1.56).
 * On a wide screen a tap also selects the tile (`onSelect`) and the detail panel shows it.
 * With `onPick` (1.211.0) the tile is a check box: its buttons and the long press are off, so a tap never prints.
 */
function FileCard({ file, meta, thumbnail, onPrint, onMenu, onQueue, printing, queueAvailable, selected, onSelect, leaving, picked, onPick }) {
  const fileName = file.path.split("/").pop();
  const press = useLongPress(() => onMenu({ file, fileName, meta, thumbnail }));
  return h(
    "div",
    {
      className: cx("file-card", selected && !onPick && "is-selected", picked && "is-picked", onPick && "is-picking", leaving && "is-leaving"),
      ref: leaving ? rowExitRef : undefined,
      title: fileName,
      ...(onPick
        ? {
            role: "checkbox",
            "aria-checked": picked,
            tabIndex: 0,
            onClick: onPick,
            onKeyDown: (event) => {
              if (event.key !== " " && event.key !== "Enter") return;
              event.preventDefault(); // Space must not scroll the page
              if (!event.repeat) onPick();
            },
          }
        : { onClick: onSelect, ...press }),
    },
    h("div", { className: "file-card__preview" }, thumbnail ? h("img", { src: thumbnail, className: "file-thumb", alt: "", draggable: false }) : h(PrintPlaceholder)),
    onPick && h("span", { className: "file-card__check", "aria-hidden": true }, picked && h(Icons.Check, { size: 18 })),
    !onPick && h(
      "button",
      {
        type: "button",
        className: "file-card__more",
        title: tx("Actions"),
        "aria-label": tx("Actions for ") + fileName,
        // its own button: no long press timer, and the tile under it is not selected
        onPointerDown: (event) => event.stopPropagation(),
        onClick: (event) => {
          event.stopPropagation();
          onMenu({ file, fileName, meta, thumbnail });
        },
      },
      h(Icons.Dots, { size: 18 }),
    ),
    h(
      "div",
      { className: "file-card__body" },
      h("div", { className: "file-card__name", title: fileName }, breakableName(fileName)),
      h(
        "div",
        { className: "file-card__meta" },
        h("span", { className: "file-card__fact" }, h(Icons.Clock), (meta.estimated_time > 0 ? formatDuration(meta.estimated_time) : "--")),
        h("span", { className: "file-card__fact" }, h(Icons.Spool), formatFilamentWeight(meta)),
      ),
    ),
    // 1.198.17: while a print runs the button adds to the queue (when there is one), else it is off and says why
    !onPick && h(
      "button",
      {
        onClick: () => (printing ? onQueue({ file, fileName, meta, thumbnail }) : onPrint({ path: file.path, fileName, thumbnail })),
        "aria-label": printing && queueAvailable ? tx("Add to the queue") : tx("Start print"),
        disabled: printing && !queueAvailable,
        title: printing && !queueAvailable ? tx("A print is running") : undefined,
        className: "oui-btn oui-btn--accent-soft oui-btn--sm oui-btn--block",
      },
      h("span", { className: "file-card__print-long" }, printing ? (queueAvailable ? tx("Add to the queue") : tx("A print is running")) : tx("Start print")),
      h("span", { className: "file-card__print-short" }, printing ? (queueAvailable ? tx("Queue") : tx("A print is running")) : txc("verb", "Print")),
    ),
  );
}

function FilesCard({ list, manager, onPrint, onMenu, onQueue, printing, selectedPath, onSelect }) {
  const view = useGcodeView();
  const queue = useJobQueue();
  const sort = GCODE_SORTS.find((one) => one.id === view.sort);
  const needsMeta = Boolean(sort && sort.meta);
  useEffect(() => {
    if (list.needAllMeta) list.needAllMeta(needsMeta);
  }, [needsMeta]);
  const files = orderedFiles(list, view);
  const [shown, setShown] = useState(FILES_SHOWN_STEP);
  useEffect(() => setShown(FILES_SHOWN_STEP), [view.sort, view.query, view.folder]);
  const searching = Boolean(view.query.trim());
  const found = useGcodeFolders(list, view.folder, manager.version);
  const folders = searching || list.loading || list.error ? [] : found;
  const inFolder = view.folder ? list.files.filter((file) => file.path.startsWith(view.folder + "/")).length : list.files.length;
  const fileRows = useRowExit(files.slice(0, shown), (file) => file.path, "file:");
  // 1.211.0: the paths selected, null while selection is off. Only what matches the view counts (`chosen`), never a hidden file
  const [selection, setSelection] = useState(null);
  const chosen = selection ? files.filter((file) => selection.has(file.path)) : [];
  const entries = chosen.map((file) => ({ type: "file", name: baseName(file.path), path: file.path }));
  useEffect(() => setSelection(null), [view.folder, view.query]);
  useEffect(() => {
    const listed = new Set(list.files.map((file) => file.path));
    setSelection((now) => now && new Set([...now].filter((path) => listed.has(path)))); // a file that left does not come back selected
  }, [list.files]);
  useBackHandler(() => {
    if (!manager.busy) setSelection(null);
    return true;
  }, Boolean(selection));
  // the keyboard is never left on a button that went or is off: to the bar on entry and after a run, back to Select at the end
  const bar = useRef(null);
  const selectButton = useRef(null);
  const was = useRef({ on: false, ran: false });
  useEffect(() => {
    const on = Boolean(selection);
    const state = was.current;
    if (on && manager.busy) state.ran = true;
    if (manager.busy || manager.moveItems || manager.deleteFiles) return; // a run, or a question that holds the focus
    const at = document.activeElement;
    const lost = !at || at === document.body || at.disabled || Boolean(at.closest('[data-presence="leaving"]'));
    let target = null;
    if (on && (!state.on || (state.ran && lost))) target = bar.current && bar.current.querySelector("button");
    else if (!on && state.on && lost) target = selectButton.current.disabled ? selectButton.current.parentElement.querySelector("button:not([disabled])") : selectButton.current;
    was.current = { on, ran: false };
    if (target) target.focus({ preventScroll: true });
  }, [Boolean(selection), manager.busy, Boolean(manager.moveItems), Boolean(manager.deleteFiles)]);
  const pick = (path) => {
    if (manager.busy) return;
    setSelection((now) => {
      const next = new Set(now);
      if (!next.delete(path)) next.add(path);
      return next;
    });
  };
  // 1.160.0: files from this device or dragged from the computer go to the print files, one row and one bar each
  const uploads = useUploads({
    send: (file, onProgress, folder) => configFilesApi.uploadTracked(file, folder, onProgress, GCODES_ROOT),
    onSettled: () => list.reload(),
  });
  useUploadClock(uploads);
  const drop = useFileDrop((dropped) => uploads.add(dropped.filter((file) => file.name), view.folder));
  const picker = useRef(null);
  const counted = !selection ? "" : manager.busy ? tx("Working...") : tx("{count} selected", { count: chosen.length });
  const notice = (className, text) => h("div", { className: cx("oui-caption", className) }, text);
  let body;
  if (list.loading) body = notice("files-notice", tx("Loading..."));
  else if (list.error) body = notice("files-notice", list.error);
  else if (searching && files.length === 0) body = notice("files-notice", tx("No file matches «{text}»", { text: view.query.trim() }));
  else if (files.length === 0 && folders.length === 0) body = notice("files-notice", view.folder ? tx("Empty folder") : tx("No files"));
  else
    body = fileRows.map((row) =>
      h(FileCard, {
        key: row.key,
        file: row.item,
        leaving: row.leaving,
        meta: list.meta[row.key] || {},
        thumbnail: list.thumbs[row.key] || null,
        onPrint,
        onMenu,
        onQueue,
        printing,
        queueAvailable: queue.available === true,
        selected: selectedPath === row.key,
        onSelect: onSelect ? () => onSelect(row.key) : undefined,
        picked: Boolean(selection) && selection.has(row.key),
        onPick: selection ? () => pick(row.key) : undefined,
      }),
    );

  return h(
    Card,
    { className: "files-card upl-host", ...drop.props },
    h(
      CardHeader,
      { title: tx("Print files") },
      h(
        "div",
        { className: "cfg-head-actions" },
        h(
          "button",
          { type: "button", className: cx("oui-btn oui-btn--sm", manager.busy && "is-busy"), "data-files-folder": "", disabled: manager.busy, onClick: manager.newFolder },
          h(Icons.FolderPlus, { size: 16 }),
          tx("New folder"),
        ),
        h(
          "button",
          { type: "button", className: "oui-btn oui-btn--sm oui-btn--accent-soft", "data-files-upload": "", disabled: !APP_CAN_PICK_FILES, title: APP_CAN_PICK_FILES ? undefined : tx("Not available here: open the dashboard in the KlippEye app or use the browser"), onClick: () => picker.current && picker.current.click() },
          h(Icons.Upload, { size: 16 }),
          tx("Upload"),
        ),
        h(
          "button",
          { type: "button", className: "oui-btn oui-btn--sm", "data-files-select": "", ref: selectButton, disabled: Boolean(selection) || files.length === 0, onClick: () => setSelection(new Set()) },
          h(Icons.Check, { size: 16 }),
          tx("Select"),
        ),
      ),
      h("input", {
        ref: picker,
        type: "file",
        multiple: true,
        hidden: true,
        onChange: (event) => {
          const chosen = Array.from(event.target.files || []);
          event.target.value = ""; // choosing the same file again must trigger a change
          uploads.add(chosen, view.folder);
        },
      }),
    ),
    // there before the selection: a live region that appears with its text is not read out
    h("span", { className: "sr-only", role: "status", "data-files-status": "" }, counted),
    h(UploadRows, { uploads }),
    h(
      "label",
      { className: "files-search" },
      h(Icons.Search, { size: 16 }),
      h("input", {
        type: "search",
        className: "oui-field files-search__input",
        value: view.query,
        placeholder: tx("Search files..."),
        "aria-label": tx("Search files..."),
        onChange: (event) => gcodeViewStore.set({ query: event.target.value }),
      }),
    ),
    h(
      "div",
      { className: "files-sort" },
      h(GcodeSortButton, { view }),
      h("span", { className: "oui-badge" }, list.loading ? "..." : searching ? files.length + " / " + filesText(list.files.length) : filesText(inFolder)),
    ),
    !list.loading && !list.error && list.files.length > 0 && h("div", { className: "oui-caption files-hint ui-hint" }, tx("Tap ⋯ or long-press a file for its details, the layers, the editor or to delete it")),
    view.folder &&
      !searching &&
      h(
        "div",
        { className: "files-path" },
        h("button", { type: "button", className: "oui-chip", onClick: () => gcodeViewStore.set({ folder: parentPath(view.folder) }) }, h(Icons.ArrowUp, { size: 16 }), tx("Parent folder")),
        h("span", { className: "cfg-path oui-mono" }, showPath(view.folder)),
      ),
    selection &&
      h(
        "div",
        { className: "files-select", ref: bar },
        h("span", { className: "files-select__count", "aria-hidden": true }, counted),
        h("button", { type: "button", className: "oui-btn oui-btn--sm", disabled: manager.busy, onClick: () => setSelection(new Set(files.map((file) => file.path))) }, tx("All")),
        h("button", { type: "button", className: "oui-btn oui-btn--sm", disabled: manager.busy || !chosen.length, onClick: () => manager.askMoveFiles(entries) }, tx("Move to…")),
        h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--danger-soft", disabled: manager.busy || !chosen.length, onClick: () => manager.askDeleteFiles(entries) }, tx("Delete")),
        h("button", { type: "button", className: "oui-btn oui-btn--sm", disabled: manager.busy, onClick: () => setSelection(null) }, tx("Done")),
      ),
    folders.length > 0 && h("div", { className: "oui-list files-folders" }, folders.map((item) => h(ConfigFileRow, { key: item.path, item, manager }))),
    h("div", { className: "grid grid-cols-2 files-grid" }, body),
    h(ShowMore, { left: files.length - shown, onClick: () => setShown(shown + FILES_SHOWN_STEP) }),
    h(UploadAnswer, { over: drop.over, where: tx("Into {folder}", { folder: showPath(joinPath(GCODES_ROOT, view.folder)) }) }),
  );
}

/* ---------------------------------------------------------------------------
   Print confirmation
   ------------------------------------------------------------------------- */
function PrintConfirmDialog({ job, onConfirm, onCancel }) {
  if (!job) return null;
  return h(
    Layer,
    { className: "confirm-overlay", label: tx("Confirm print"), onClose: () => onCancel() },
    h(
      "div",
      { className: "confirm-card", onClick: (e) => e.stopPropagation() },
      h("div", { className: "dialog-title mb-4" }, tx("Confirm print")),
      h(
        "div",
        { className: "print-preview oui-well" },
        job.thumbnail ? h("img", { src: job.thumbnail, className: "file-thumb file-thumb--large", alt: "" }) : h(PrintPlaceholder),
      ),
      h(
        "div",
        { className: "dialog-text" },
        tx("Start printing "),
        h("b", null, breakableName(job.fileName || job.path)),
        "?",
      ),
      h(PrintChecks, { path: job.path }), // 1.83: what would spoil the print
      h(PrintSpoolRow, { path: job.path }), // 1.77: the spool, with Spoolman
      h(
        "div",
        { className: "oui-btn-row" },
        h("button", { onClick: onCancel, className: "oui-btn" }, tx("Cancel")),
        h("button", { onClick: onConfirm, className: "oui-btn oui-btn--primary" }, txc("verb", "Print")),
      ),
    ),
  );
}
