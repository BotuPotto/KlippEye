/* ============================================================================
   49 · FILE ACTIONS
   Long press (finger or mouse) or right click on a G-code file opens a menu:
     · open it in the text editor (51), to read and change it; only a huge file
       (over 32 MB) opens read-only, just its first lines;
     · rename it or move it to another folder (1.210.0);
     · delete it, from the Raspberry's disk too (after a confirmation).
   A folder's menu renames, moves and deletes it, with the dialogs of the configuration files (50a).
   ========================================================================== */

const FILE_PRESS_MS = 500;
const FILE_PRESS_SLOP_PX = 10; // a finger that moves further than this is scrolling, not pressing
const FILE_MENU_GUARD_MS = 450; // after the menu appears, clicks are ignored: lifting the finger must not pick a row
// 1.58: G-code files open editable up to 32 MB (CodeMirror draws only what is on screen; before, 256 KB): almost every
// print. Beyond it only the start is shown, read-only, so a phone is never asked to hold a huge file.
const GCODE_EDIT_MAX_BYTES = 32 * 1024 * 1024;
const GCODE_PREVIEW_BYTES = 512 * 1024;

/* ---------------------------------------------------------------------------
   Long press: spread the returned handlers on any element.
   ------------------------------------------------------------------------- */
function useLongPress(onLongPress) {
  const timer = useRef(null);
  const origin = useRef(null);
  const swallowClick = useRef(false);
  const lastFire = useRef(0);
  const callback = useRef(onLongPress);
  callback.current = onLongPress;

  useEffect(() => () => clearTimeout(timer.current), []);

  const cancel = () => {
    clearTimeout(timer.current);
    timer.current = null;
  };
  const fire = () => {
    cancel();
    swallowClick.current = true; // lifting the finger must not also press the button under it
    lastFire.current = Date.now();
    try {
      if (navigator.vibrate) navigator.vibrate(12);
    } catch (e) {}
    callback.current();
  };

  return {
    onPointerDown: (event) => {
      if (event.pointerType === "mouse" && event.button !== 0) return;
      swallowClick.current = false;
      origin.current = { x: event.clientX, y: event.clientY };
      cancel();
      timer.current = setTimeout(fire, FILE_PRESS_MS);
    },
    onPointerMove: (event) => {
      if (timer.current && origin.current && Math.hypot(event.clientX - origin.current.x, event.clientY - origin.current.y) > FILE_PRESS_SLOP_PX) cancel();
    },
    onPointerUp: cancel,
    onPointerCancel: cancel,
    onPointerLeave: cancel,
    // Right click, the keyboard's menu key, and the long press itself on Android: no native menu, ours instead.
    onContextMenu: (event) => {
      event.preventDefault();
      if (Date.now() - lastFire.current > 800) fire(); // Android sends this event right after our own timer fired
    },
    onClickCapture: (event) => {
      if (!swallowClick.current) return;
      swallowClick.current = false;
      event.preventDefault();
      event.stopPropagation();
    },
  };
}

/* ---------------------------------------------------------------------------
   Rename, move and folders (1.210.0)
   ------------------------------------------------------------------------- */

/** What a refusal of Moonraker says about a G-code file, in the page's words. */
const gcodeRefusal = (message) => (/currently in use|is loaded/i.test(message) ? tx("the file is in use, stop the print first") : message);

const queuedNames = (queue) => ((queue && queue.queued_jobs) || []).map((job) => job.filename);
const scheduledNames = (schedule) => ((schedule && schedule.entries) || []).filter((entry) => entry.status === "waiting").map((entry) => entry.filename);
/** Those of `names` that are one of `paths`, or inside one of them; each once. */
const namesUnder = (paths, names) => [...new Set(names)].filter((name) => paths.some((path) => name === path || name.startsWith(path + "/")));
/** "a.gcode, b.gcode, c.gcode +2" */
const fewNames = (names) => names.slice(0, 3).join(", ") + (names.length > 3 ? " +" + (names.length - 3) : "");

/** `.gcode` of "part.GCODE": Moonraker lists a print file by its ending only. */
const fileEnding = (name) => (name.match(/\.[^.]*$/) || [""])[0].toLowerCase();

/**
 * Renames or moves each of `items` to `dest(item)`; what cannot go stays, with its reason. The queue and the schedule would
 * look for the old name, and Moonraker's move replaces a file that is there already: both are read first.
 */
async function moveGcodes(items, dest) {
  const done = [];
  const failed = [];
  let waiting = null;
  for (const item of items) {
    try {
      if (!waiting) waiting = await Promise.all([jobQueueApi.status(), scheduleApi.list()]);
      const [queue, schedule] = waiting;
      const [held] = namesUnder([item.path], [...queuedNames(queue), ...scheduledNames(schedule)]); // the file, also when `item` is its folder
      if (held) throw new Error(tx("«{name}» is in the queue or among the scheduled prints: take it out of there first", { name: baseName(held) }));
      await moveIfFree(item.path, dest(item), GCODES_ROOT);
      done.push(item);
    } catch (error) {
      failed.push({ item, message: gcodeRefusal(error.message || tx("error")) });
    }
  }
  return { done, failed };
}

/** 1.211.0: how a run over several files ended: how many went; of those that stayed, three names and the first reason. */
function reportRun(done, failed, went, stayed) {
  if (!failed.length) return toast.notice(went);
  const names = fewNames(failed.map(({ item }) => item.name));
  toast.action((done.length ? went + ". " : "") + stayed({ names, reason: failed[0].message }), 8000);
}

/**
 * The manager of the configuration files' dialogs (ConfigManagerDialogs), for the G-code files and folders. `list` is the
 * file list; `version` goes up after every change, so that the folder on screen is read again.
 */
function useGcodeManager(list) {
  const [menuItem, setMenuItem] = useState(null); // the folder whose menu is open
  const [nameDialog, setNameDialog] = useState(null); // { mode: "folder" | "rename", item, value }
  const [taken, setTaken] = useState(new Set()); // the names beside what is being named
  const [moveItems, setMoveItems] = useState(null);
  const fromSelection = useRef(false); // what the sheet moves was selected: its messages count and name the files
  const [deleteItem, setDeleteItem] = useState(null);
  const [deleteFiles, setDeleteFiles] = useState(null); // the files selected, while the delete is asked (1.211.0)
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const working = useRef(false);
  const currentPath = useSyncExternalStore(gcodeViewStore.subscribe, () => gcodeViewStore.snapshot().folder);

  /** One change at a time; `task` says whether it worked, and the list and the folder are read again either way. */
  const perform = async (task) => {
    if (working.current) return false;
    working.current = true;
    setBusy(true);
    const done = await task();
    working.current = false;
    setBusy(false);
    list.reload();
    setVersion((n) => n + 1);
    return done;
  };
  const attempt = (change, doneMessage, failedMessage) =>
    perform(async () => {
      try {
        await change();
        toast.notice(doneMessage);
        return true;
      } catch (error) {
        toast.action(failedMessage + ": " + gcodeRefusal(error.message || tx("error")));
        return false;
      }
    });
  /** What is already in `folder` is left alone (a search selects across folders). Empty result while another change runs. */
  const moveInto = async (items, folder) => {
    let result = { done: [], failed: [] };
    await perform(async () => {
      result = await moveGcodes(items.filter((item) => parentPath(item.path) !== folder), (item) => joinPath(folder, item.name));
      result.done.forEach((item) => list.forget(item.path));
    });
    return result;
  };
  /** 1.211.0: one after the other; what Moonraker refuses stays, with its reason. */
  const removeFiles = async () => {
    const items = deleteFiles;
    setDeleteFiles(null);
    await perform(async () => {
      const done = [];
      const failed = [];
      for (const item of items) {
        try {
          markRowExit("file:" + item.path);
          await gcodeFilesApi.remove(item.path);
          list.forget(item.path);
          done.push(item);
        } catch (error) {
          failed.push({ item, message: gcodeRefusal(error.message || tx("error")) });
        }
      }
      reportRun(done, failed, tx("Files deleted: {count}", { count: done.length }), (values) => tx("Not deleted: {names} ({reason})", values));
    });
  };

  const askName = (mode, item = null) => {
    setMenuItem(null);
    setNameDialog({ mode, item, value: item ? item.name : "" });
    setTaken(new Set());
    configFilesApi.listDirectory(item ? parentPath(item.path) : currentPath, GCODES_ROOT).then((entries) => setTaken(takenNames(entries)), noop); // cannot tell: checked again at OK
  };
  const item = nameDialog && nameDialog.item;
  const problemOf = (name, names) =>
    nameProblem(name, names) || (item && item.type === "file" && fileEnding(name) !== fileEnding(item.name) ? tx("Keep the ending «{ending}», or the file would not be listed any more", { ending: fileEnding(item.name) }) : "");
  const submitName = async () => {
    const { name, canSubmit } = checkName(nameDialog, taken, problemOf);
    if (!canSubmit) return;
    let done;
    if (nameDialog.mode === "folder") done = await attempt(() => configFilesApi.createFolder(joinPath(currentPath, name), GCODES_ROOT), tx("Folder created: ") + name, tx("Could not create it"));
    else
      done = await perform(async () => {
        const { failed } = await moveGcodes([item], () => joinPath(parentPath(item.path), name));
        if (failed.length) toast.action(tx("Could not rename it") + ": " + failed[0].message);
        else toast.notice(tx("Renamed: ") + name);
        return !failed.length;
      });
    if (done) setNameDialog(null);
  };

  return {
    root: GCODES_ROOT,
    version,
    busy,
    moveInto,
    askMoveFiles: (items) => {
      fromSelection.current = true;
      setMoveItems(items);
    },
    deleteFiles,
    askDeleteFiles: setDeleteFiles,
    cancelDeleteFiles: () => setDeleteFiles(null),
    removeFiles,
    newFolder: () => askName("folder"),
    // a folder's row and its menu (ConfigFileRow, ConfigActionSheet); nothing is dragged here
    dnd: { rowDrag: () => null, dropTarget: () => null, isOver: () => false },
    menuItem,
    openMenu: setMenuItem,
    closeMenu: () => setMenuItem(null),
    openItem: (folder) => gcodeViewStore.set({ folder: folder.path }),
    askRename: (target) => askName("rename", target),
    askMove: (target) => {
      setMenuItem(null);
      fromSelection.current = false;
      setMoveItems([target]);
    },
    askDelete: (target) => {
      setMenuItem(null);
      setDeleteItem(target);
    },
    // dialogs
    nameDialog,
    setNameValue: (value) => setNameDialog((dialog) => ({ ...dialog, value })),
    closeName: () => setNameDialog(null),
    submitName,
    names: taken,
    nameProblem: problemOf,
    currentPath,
    moveItems,
    closeMove: () => setMoveItems(null),
    confirmMove: async (folder) => {
      const { done, failed } = await moveInto(moveItems, folder);
      if (!done.length && !failed.length) return; // another change is still running
      if (fromSelection.current) reportRun(done, failed, tx("Files moved to {folder}: {count}", { folder: showPath(folder), count: done.length }), (values) => tx("Not moved: {names} ({reason})", values));
      else if (failed.length) toast.action(tx("Could not move it") + ": " + failed[0].message);
      else toast.notice(tx("Moved to ") + showPath(folder));
      // the sheet keeps what stayed: a second try concerns only that
      setMoveItems((now) => (now && failed.length ? failed.map(({ item }) => item) : null));
    },
    deleteItem,
    cancelDelete: () => {
      if (!working.current) setDeleteItem(null);
    },
    confirmDelete: async () => {
      await attempt(() => configFilesApi.removeFolder(deleteItem.path, GCODES_ROOT), tx("Deleted: ") + deleteItem.name, tx("Could not delete it"));
      setDeleteItem(null);
    },
  };
}

/* ---------------------------------------------------------------------------
   State: which file's menu is open, which one waits for the delete confirmation
   ------------------------------------------------------------------------- */

/** `list` is the file list (useFileList); `openEditor(path, content, options)` shows the text editor. */
function useFileActions(list, openEditor) {
  const [target, setTarget] = useState(null); // { file, fileName, meta, thumbnail } while its menu is open
  const [pendingDelete, setPendingDelete] = useState(null);
  const [details, setDetails] = useState(null); // the item whose details are open (1.40)
  const [queueItem, setQueueItem] = useState(null); // the item being added to the print queue (1.44)
  const [scheduleItem, setScheduleItem] = useState(null); // the item whose print is being scheduled (1.70)
  const deleting = useRef(false);
  const manager = useGcodeManager(list);

  const closeMenu = () => setTarget(null);
  /** The file of a menu or of the detail panel as the dialogs of rename and move take it. */
  const asEntry = (item) => ({ type: "file", name: item.fileName, path: item.file.path });

  /** Opens `item` ({ file, fileName }) in the editor; the menu and the wide screen's detail panel both start here. */
  const openItemInEditor = async (item) => {
    const { file, fileName } = item;
    const size = file.size || 0;
    const tooLong = size > GCODE_EDIT_MAX_BYTES;
    setTarget(null);
    toast.notice(tx("Opening ") + fileName + "...", 1500);
    try {
      const { text, truncated } = await gcodeFilesApi.read(file.path, tooLong ? GCODE_PREVIEW_BYTES : 0);
      const readOnly = tooLong || truncated;
      const note = readOnly ? tx("Read-only • first ") + text.split("\n").length.toLocaleString(LOCALE) + tx(" lines of a file of ") + (formatBytes(size) || "?") : "";
      openEditor(file.path, text, { root: GCODES_ROOT, readOnly, note });
    } catch (error) {
      toast.action(tx("Error opening ") + fileName + ": " + (error.message || ""));
    }
  };

  const openInEditor = () => openItemInEditor(target);

  const askDeleteItem = (item) => {
    setPendingDelete(item);
    setTarget(null);
  };
  const askDelete = () => askDeleteItem(target);
  const cancelDelete = () => {
    if (!deleting.current) setPendingDelete(null);
  };
  const confirmDelete = async () => {
    if (deleting.current || !pendingDelete) return;
    deleting.current = true;
    const { file, fileName } = pendingDelete;
    try {
      markRowExit("file:" + file.path);
      await gcodeFilesApi.remove(file.path);
      list.forget(file.path);
      toast.notice(tx("Deleted: ") + fileName);
    } catch (error) {
      toast.action(tx("Delete failed: ") + gcodeRefusal(error.message || tx("error")));
    }
    deleting.current = false;
    setPendingDelete(null);
    list.reload();
  };

  const openDetailsItem = (item) => {
    setTarget(null);
    setDetails(item);
  };
  /** 1.79: Moonraker reads the file again (times, filament, thumbnails), for a file it read wrong or before a slicer change. */
  const rescan = async (item) => {
    setTarget(null);
    try {
      const response = await fetchFresh("/server/files/metascan?filename=" + encodeURIComponent(item.file.path), { method: "POST", timeout: 60000 });
      if (!response.ok) throw new Error(await responseError(response));
      toast.notice(tx("Read again: {name}", { name: item.fileName }));
      list.reload();
    } catch (error) {
      toast.action(tx("Cannot read it again: {reason}", { reason: error.message || error }));
    }
  };
  return {
    manager,
    renameItem: (item) => {
      setTarget(null);
      manager.askRename(asEntry(item));
    },
    moveItem: (item) => {
      setTarget(null);
      manager.askMove(asEntry(item));
    },
    rescan,
    target,
    pendingDelete,
    details,
    openMenu: setTarget,
    closeMenu,
    openInEditor,
    openItemInEditor,
    askDelete,
    askDeleteItem,
    cancelDelete,
    confirmDelete,
    openDetails: () => openDetailsItem(target),
    openDetailsItem,
    closeDetails: () => setDetails(null),
    queueItem,
    openQueueItem: (item) => {
      setTarget(null);
      setQueueItem(item);
    },
    closeQueue: () => setQueueItem(null),
    scheduleItem,
    openScheduleItem: (item) => {
      setTarget(null);
      setScheduleItem(item);
    },
    closeSchedule: () => setScheduleItem(null),
  };
}

/* ---------------------------------------------------------------------------
   UI
   ------------------------------------------------------------------------- */
function FileActionRow({ icon, title, subtitle, danger, disabled, onClick }) {
  return h(
    "button",
    { className: cx("file-action", danger && "file-action--danger"), disabled, onClick },
    h("span", { className: "file-action__icon" }, icon),
    h("span", { className: "file-action__text" }, h("span", { className: "file-action__title" }, title), h("span", { className: "file-action__sub" }, subtitle)),
  );
}

/** For a menu opened by a long press: the click that follows the finger lifting is not a choice. Use as onClickCapture. */
function useEarlyClickGuard() {
  const openedAt = useRef(Date.now());
  return (event) => {
    if (Date.now() - openedAt.current < FILE_MENU_GUARD_MS) {
      event.preventDefault();
      event.stopPropagation();
    }
  };
}

function FileActionSheet({ item, controller }) {
  const ignoreEarlyClick = useEarlyClickGuard();
  const { file, fileName, thumbnail } = item;
  const queue = useJobQueue();
  const tooLong = (file.size || 0) > GCODE_EDIT_MAX_BYTES;
  const details = [formatBytes(file.size), formatFileDate(file.modified)].filter(Boolean).join(" • ");
  return h(
    Layer,
    { className: "sheet-overlay sheet-overlay--actions", onClickCapture: ignoreEarlyClick, label: fileName, onClose: () => controller.closeMenu() },
    h(
      "div",
      { className: "sheet-card sheet-card--column" },
      h(
        "div",
        { className: "file-sheet__head" },
        h("div", { className: "file-sheet__thumb oui-well" }, thumbnail ? h("img", { src: thumbnail, className: "file-thumb", alt: "", draggable: false }) : h(PrintPlaceholder)),
        h("div", { className: "file-sheet__info" }, h("div", { className: "file-sheet__name" }, breakableName(fileName)), details && h("div", { className: "oui-caption oui-num" }, details)),
      ),
      h(
        "div",
        { className: "oui-list file-sheet__actions" },
        h(FileActionRow, { icon: h(Icons.Info), title: tx("Details"), subtitle: tx("Slicer, times, filament, temperatures, last print"), onClick: controller.openDetails }),
        queue.available && h(FileActionRow, { icon: h(Icons.Queue), title: tx("Add to the queue"), subtitle: tx("Prints after the jobs already waiting; as many copies as you like"), onClick: () => controller.openQueueItem(item) }),
        h(FileActionRow, { icon: h(Icons.Refresh), title: tx("Read the file again"), subtitle: tx("Times, filament and pictures, read again by Moonraker"), onClick: () => controller.rescan(item) }),
        h(FileActionRow, { icon: h(Icons.Clock, { size: 20 }), title: tx("Schedule the print"), subtitle: tx("It starts by itself at the day and time you choose"), onClick: () => controller.openScheduleItem(item) }),
        h(FileActionRow, { icon: h(Icons.Layers), title: tx("See the layers"), subtitle: tx("The G-code drawn layer by layer"), onClick: () => (controller.closeMenu(), gcodeViewerStore.open(file.path)) }),
        h(FileActionRow, { icon: h(Icons.Code), title: tx("Open in the editor"), subtitle: tooLong ? tx("Huge file: read-only, first lines") : tx("Read and edit the G-code"), onClick: controller.openInEditor }),
        h(FileActionRow, { icon: h(Icons.Pencil), title: tx("Rename"), subtitle: tx("Change the name of the file"), onClick: () => controller.renameItem(item) }),
        h(FileActionRow, { icon: h(Icons.Move), title: tx("Move to…"), subtitle: tx("Choose another folder"), onClick: () => controller.moveItem(item) }),
        h(FileActionRow, { icon: h(Icons.Trash), title: tx("Delete from the Raspberry"), subtitle: tx("Deletes the file for good"), danger: true, onClick: controller.askDelete }),
      ),
      h("div", { className: "sheet-footer" }, h("button", { className: "oui-btn", onClick: controller.closeMenu }, tx("Cancel"))),
    ),
  );
}

/* ---------------------------------------------------------------------------
   Details (1.40): what is known of a file, read from Moonraker's metadata
   ------------------------------------------------------------------------- */
const metaNumber = (value) => (typeof value === "number" && isFinite(value) && value > 0 ? value : null);
/**
 * 1.201.21: Moonraker's filament_type / filament_name: a name, or a JSON list in a text ('["PLA","PETG","PLA"]', one per
 * extruder). The different names, in their order.
 */
function metaNames(value) {
  let list = null;
  try {
    list = JSON.parse(value);
  } catch (error) {}
  if (!Array.isArray(list)) list = String(value || "").split(/[;,]/);
  return [...new Set(list.map((name) => String(name).trim()).filter(Boolean))];
}
const metaText = (value) => metaNames(value).join(", ");
const mm = (value, digits = 2) => (metaNumber(value) !== null ? formatNumber(Number(value.toFixed(digits))) + " mm" : null);
const celsius = (value) => (metaNumber(value) !== null ? Math.round(value) + " °C" : null);

/** The rows of the details: [label, value] (only what the file says). */
function fileDetailRows(file, meta) {
  const folder = file.path.includes("/") ? file.path.split("/").slice(0, -1).join("/") : "";
  const length = metaNumber(meta.filament_total);
  const weight = metaNumber(filamentGrams(meta));
  const printed = metaNumber(meta.print_start_time);
  return [
    [tx("Folder"), folder ? "/" + folder : null],
    [tx("Size"), formatBytes(file.size) || null],
    [tx("Last change"), formatFileDate(file.modified) || null],
    [tx("Last printed"), printed ? formatFileDate(printed) : tx("Never")],
    [tx("Slicer"), [meta.slicer, meta.slicer_version].filter(Boolean).join(" ") || null],
    [tx("Estimated time"), metaNumber(meta.estimated_time) !== null ? formatDuration(meta.estimated_time) : null],
    [tx("Layer height"), mm(meta.layer_height, 3)],
    [tx("First layer height"), mm(meta.first_layer_height, 3)],
    [tx("Object height"), mm(meta.object_height, 1)],
    [tx("Layers"), metaNumber(meta.layer_count) !== null ? String(meta.layer_count) : null],
    [tx("Filament"), [metaText(meta.filament_type), metaText(meta.filament_name)].filter(Boolean).join(" · ") || null],
    [tx("Filament length"), length !== null ? formatNumber(length / 1000, 2) + " m" : null],
    [tx("Filament weight"), weight !== null ? formatNumber(Math.round(weight * 10) / 10) + " g" : null],
    [tx("Nozzle"), mm(meta.nozzle_diameter, 2)],
    [tx("First layer: nozzle"), celsius(meta.first_layer_extr_temp)],
    [tx("First layer: bed"), celsius(meta.first_layer_bed_temp)],
    [tx("Chamber"), celsius(meta.chamber_temp)],
  ].filter(([, value]) => value);
}

function FileDetailsSheet({ item, controller, onPrint }) {
  const { file, fileName } = item;
  const [meta, setMeta] = useState(item.meta && Object.keys(item.meta).length ? item.meta : null);
  useEffect(() => {
    let cancelled = false;
    fetchFresh("/server/files/metadata?filename=" + encodeURIComponent(file.path))
      .then((response) => (response.ok ? response.json() : null))
      .then((json) => !cancelled && json && json.result && setMeta(json.result))
      .catch(noop);
    return () => {
      cancelled = true;
    };
  }, [file.path]);
  const thumbnail = item.thumbnail || (meta ? thumbnailUrl(file.path, meta) : null);
  const rows = fileDetailRows(file, meta || {});
  return h(
    Layer,
    { className: "sheet-overlay sheet-overlay--details", label: tx("Details"), onClose: () => controller.closeDetails() },
    h(
      "div",
      { className: "sheet-card sheet-card--column file-details" },
      h("div", { className: "sheet-header sheet-header--bar" }, h("div", { className: "dialog-title" }, breakableName(fileName)), h("button", { className: "dialog-close", onClick: controller.closeDetails, "aria-label": tx("Close") }, "✕")),
      h(
        "div",
        { className: "file-details__body" },
        h("div", { className: "file-details__thumb oui-well" }, thumbnail ? h("img", { src: thumbnail, className: "file-thumb", alt: "", draggable: false }) : h(PrintPlaceholder)),
        !meta && h("div", { className: "oui-caption" }, tx("Loading...")),
        h(
          "dl",
          { className: "file-details__list" },
          rows.map(([label, value]) => h(React.Fragment, { key: label }, h("dt", null, label), h("dd", { "data-detail": label }, value))),
        ),
      ),
      h(
        "div",
        { className: "sheet-footer" },
        h("button", { className: "oui-btn", onClick: controller.closeDetails }, tx("Close")),
        onPrint &&
          h(
            "button",
            {
              className: "oui-btn oui-btn--primary",
              onClick: () => {
                controller.closeDetails();
                onPrint({ path: file.path, fileName, thumbnail });
              },
            },
            h(Icons.Play, { size: 16 }),
            tx("Start print"),
          ),
      ),
    ),
  );
}

/**
 * 1.213.0: under the question of a delete, what of `paths` the queue or the scheduled prints wait for. Moonraker deletes it all
 * the same, and its queue then stops at the missing file (job_queue.py, _pop_job). Read once, as the question opens; what
 * cannot be read is left out, the delete stays possible.
 */
function DeleteWarnings({ paths }) {
  const [held, setHeld] = useState({ queued: [], scheduled: [] });
  useEffect(() => {
    let open = true;
    const queued = moonrakerComponents().then((components) => (components.has("job_queue") ? jobQueueApi.status() : null)); // no 404 without [job_queue]
    Promise.all([queued.catch(noop), scheduleApi.list().catch(noop)]).then(
      ([queue, schedule]) => open && setHeld({ queued: namesUnder(paths, queuedNames(queue)), scheduled: namesUnder(paths, scheduledNames(schedule)) }),
    );
    return () => (open = false);
  }, []);
  const warning = (text) => h("div", { className: "oui-tile oui-tile--warn cfg-warning", role: "alert" }, text);
  const names = (list) => ({ names: fewNames(list.map(baseName)) });
  return h(
    React.Fragment,
    null,
    held.queued.length > 0 && warning(tx("In the print queue: {names}. After deleting, the queue stops when it gets there.", names(held.queued))),
    held.scheduled.length > 0 && warning(tx("Among the scheduled prints: {names}. After deleting, the print will not start.", names(held.scheduled))),
  );
}
const deleteQuestion = (text, paths) => h(React.Fragment, null, text, h(DeleteWarnings, { paths }));

/** 1.211.0: one question for all the files selected. */
function DeleteFilesDialog({ manager }) {
  const files = manager.deleteFiles || [];
  const one = files.length === 1;
  return h(ConfirmDialog, {
    open: files.length > 0,
    tone: "danger",
    icon: h(Icons.Trash),
    title: one ? tx("Delete the file?") : tx("Delete the files?"),
    subtitle: filesText(files.length),
    message: deleteQuestion(
      one ? tx("The file will be deleted from the Raspberry for good. This cannot be undone.") : tx("They will be deleted from the Raspberry for good. This cannot be undone."),
      files.map((file) => file.path),
    ),
    confirmLabel: tx("Delete"),
    onConfirm: manager.removeFiles,
    onCancel: manager.cancelDeleteFiles,
  });
}

/** The menu and the delete confirmation, driven by useFileActions. */
function FileActionDialogs({ controller, onPrint }) {
  const { target, pendingDelete, details } = controller;
  return h(
    React.Fragment,
    null,
    h(Presence, null, target && h(FileActionSheet, { item: target, controller })),
    h(Presence, null, details && h(FileDetailsSheet, { item: details, controller, onPrint })),
    h(Presence, null, controller.queueItem && h(QueueAddDialog, { item: controller.queueItem, onClose: controller.closeQueue })),
    h(Presence, null, controller.scheduleItem && h(ScheduleDialog, { item: controller.scheduleItem, onClose: controller.closeSchedule })),
    h(ConfigManagerDialogs, { manager: controller.manager }),
    h(DeleteFilesDialog, { manager: controller.manager }),
    h(ConfirmDialog, {
      open: Boolean(pendingDelete),
      tone: "danger",
      icon: h(Icons.Trash),
      title: tx("Delete the file?"),
      subtitle: pendingDelete ? breakableName(pendingDelete.fileName) : "",
      message: pendingDelete && deleteQuestion(tx("The file will be deleted from the Raspberry for good. This cannot be undone."), [pendingDelete.file.path]),
      confirmLabel: tx("Delete"),
      onConfirm: controller.confirmDelete,
      onCancel: controller.cancelDelete,
    }),
  );
}
