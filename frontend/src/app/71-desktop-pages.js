/* ============================================================================
   71 · DESKTOP PAGES
   The five pages of the wide layout, built from the same cards as the phone's:
     Device        camera and print progress on the left; heaters, fans,
                   movement (or Z-offset while printing) and extruder on the right
     Calibration   mesh next to the calibration macros and endstops
     Files         the file tiles next to the selected file's details
     Config        the file manager next to the editor, which opens inside the page
     System        host, firmware and updates | logs | AI monitor
   Every column scrolls on its own, so the top bar and the console bar stay put.
   ========================================================================== */

/* ---------------------------------------------------------------------------
   Device
   ------------------------------------------------------------------------- */

/**
 * The camera fills the space the other cards leave, but never more than its own shape needs (1.67: it used to stretch
 * to the column's height, so the picture sat small between two wide grey bands); the case light button sits on top of it.
 */
function CameraPanel() {
  const light = useCaseLight();
  const reloads = useCameraReloads();
  const [full, setFull] = useState(false);
  const cameras = useCurrentCamera();
  const grid = useCameraGrid().on;
  const camera = cameras.current;
  const ratio = camera.ratio || 16 / 9;
  const shape = camera.rotation === 90 || camera.rotation === 270 ? 1 / ratio : ratio;
  return h(
    "div",
    { className: "desk-camera", style: { "--desk-cam-ratio": shape.toFixed(4) } },
    grid ? !full && h(CameraGrid, { className: "desk-camera__grid", reloads }) : !full && h(CameraMedia, { className: "desk-camera__video", reloads }),
    cameras.list.length < 2 && h("span", { className: "desk-camera__tag" }, h("span", { className: "oui-dot desk-camera__live" }), tx("Camera")),
    h(CameraPicker, { className: "desk-camera__picker" }),
    h("div", { className: "desk-camera__light" }, light.available && h(LightButton, light), h(CameraFullscreenButton, { onOpen: () => setFull(true), className: "desk-camera__full" })),
    h(Presence, null, full && h(CameraFullscreen, { onClose: () => setFull(false) })),
  );
}

/** The preview of a file: its thumbnail, or a placeholder when it has none (or the image does not load). */
function PrintThumb({ src, className }) {
  const [broken, setBroken] = useState(false);
  useEffect(() => setBroken(false), [src]);
  const shown = !!src && !broken;
  return h(
    "div",
    { className: cx("desk-thumb", className) },
    shown ? h("img", { src, alt: "", draggable: false, onError: () => setBroken(true) }) : h(PrintPlaceholder),
  );
}

/**
 * The same figures and buttons as the phone's progress card, laid out in a row under the camera. 1.67: compact, so the
 * camera above it can be large: the figures on one line (1.163.0: four, the two big ones above them), the buttons on one line, «More details» among them.
 */
function DesktopPrintCard({ status, controls, monitor }) {
  const [more, setMore] = useState(false);
  return h(
    Card,
    { className: "desk-print" },
    h(PrintThumb, { src: status.thumbnail, className: "desk-print__thumb" }),
    h(
      "div",
      { className: "desk-print__body" },
      h(
        "div",
        { className: "desk-print__top" },
        h("div", { className: "print-file desk-print__file" }, breakableName(status.filename)),
        h(PrintBigFigures, { status, className: "desk-print__big" }),
      ),
      h(
        "div",
        { className: "desk-print__bar" },
        h("div", { className: cx("oui-progress", status.state === "printing" && "oui-progress--live"), ...progressAria(status.pct, tx("Progress")) }, h("div", { className: "oui-progress__bar", style: progressStyle(status.pct) })),
        h("span", { className: "oui-badge oui-badge--info print-pct" }, status.pct + "%"),
        // here and not among the buttons: a row more there puts «Cancel print» under the console bar at 1280x720
        h(LayerPauseButton, { status, className: "oui-btn oui-btn--quiet oui-btn--sm desk-print__layer" }),
      ),
      h(
        "div",
        { className: "desk-print__stats" },
        h(PrintStat, { label: tx("Time"), value: status.time }),
        h(PrintStat, { label: tx("Layer"), value: status.layer }),
        h(PrintLiveStats, { status, className: "desk-print__live" }),
      ),
      h(AiAlarmQuestion, { monitor }),
      h(
        "div",
        null, // 1.202.0: one item of the column with the details, so that they take no gap while folded
        h(
          "div",
          { className: "desk-print__actions" },
          h(ExcludeObjectButton, { status }),
          h("span", { className: "desk-print__gap" }),
          h(GcodeViewButton, { status }),
          h(MoreDetailsButton, { more, setMore }),
          // 1.201.16: the two go to the next row together: «Cancel print» was left alone there at 1100 px
          h(
            "span",
            { className: "desk-print__run" },
            h("button", { onClick: controls.togglePause, disabled: Boolean(controls.pausing), className: "oui-btn oui-btn--sm desk-print__pause" }, controls.pausing || (status.state === "paused" ? tx("Resume") : tx("Pause"))),
            h(HoldButton, { holdMs: HOLD_CANCEL_MS, onHold: controls.cancelPrint, onPress: controls.askCancel, hint: tx("Hold to cancel the print"), disabled: Boolean(controls.cancelling), className: "oui-btn oui-btn--sm oui-btn--danger-soft desk-print__cancel" }, controls.cancelling || tx("Cancel print")),
          ),
        ),
        h(Collapse, { open: more }, h(PrintDetails, { status })),
      ),
    ),
  );
}

const LAST_PRINT_OUTCOME = { complete: tx("completed"), cancelled: tx("cancelled"), error: tx("stopped by an error") };

/** Shown when nothing prints: the last job Klipper remembers (1.67: with «Print again»), and the way to the file list. */
function IdlePrintCard({ status, onOpenFiles, onPrint }) {
  const outcome = LAST_PRINT_OUTCOME[status.state];
  const last = outcome && status.filename && status.filename !== "-";
  const again = last && status.filePath && onPrint;
  const next = useNextScheduled(); // 1.70
  return h(
    Card,
    { className: "desk-print desk-print--idle" },
    last && h(PrintThumb, { src: status.thumbnail, className: "desk-print__thumb desk-print__thumb--small" }),
    h(
      "div",
      { className: "desk-print__body desk-print__body--idle" },
      h("div", { className: "oui-label" }, tx("Nothing printing")),
      last
        ? h(
            React.Fragment,
            null,
            h("div", { className: "print-file desk-print__file" }, tx("Last print: "), breakableName(status.filename)),
            h("div", { className: "oui-caption" }, tx("Print ") + outcome + tx(" · duration ") + status.time),
          )
        : h("div", { className: "oui-caption" }, tx("Choose a file from the list to start it")),
      next && h("div", { className: "desk-print__next", "data-next-scheduled": next.id }, h(Icons.Clock, { size: 14 }), tx("Scheduled: {name}, {when}", { name: scheduleFileName(next), when: formatScheduleTime(next.at) })),
    ),
    h(
      "div",
      { className: "desk-print__ctas" },
      again &&
        h(
          "button",
          { type: "button", className: "oui-btn oui-btn--primary desk-print__again", "data-print-again": status.filePath, onClick: () => onPrint({ path: status.filePath, fileName: status.filename, thumbnail: status.thumbnail }) },
          h(Icons.Play, { size: 16 }),
          tx("Print again"),
        ),
      h("button", { onClick: onOpenFiles, className: cx("oui-btn desk-print__cta", !again && "oui-btn--primary") }, h(Icons.Folder, { size: 18 }), tx("Choose a file to print")),
    ),
  );
}

/** The phone's heaters-and-fans card in two: on a wide screen the fans (tall) must not push the movement controls out of view. */
function DesktopHeatersCard({ hotend, bed, onEditTemperature, printing }) {
  const foldState = useHeatersFold(printing);
  const { heaterBed } = usePrinterCapabilities();
  return h(
    Card,
    { cardId: "heaters", foldState },
    h(CardHeader, { title: tx("Heaters"), summary: heatersSummary(hotend, heaterBed && bed) }),
    h(
      "div",
      { className: "grid grid-cols-2 heater-tiles heater-tiles--last" },
      h(HeaterTile, { kind: "hotend", heater: hotend, onEdit: () => onEditTemperature("hotend", hotend.target) }),
      heaterBed && h(HeaterTile, { kind: "bed", heater: bed, onEdit: () => onEditTemperature("bed", bed.target) }),
    ),
  );
}

function DesktopFansCard() {
  return h(Card, { cardId: "fans" }, h(CardHeader, { title: tx("Fans") }), h(FanList));
}

/**
 * 1.67: how tall the camera may be so that the print card under it stays in view: the column's height less the card's
 * (without its parts that open on request: «More details», an AI alarm's question, which scroll instead). Written as
 * --desk-cam-room on the column (css/70-desktop.css), kept up to date when either changes size.
 */
function useCameraRoom(columnRef) {
  useLayoutEffect(() => {
    const column = columnRef.current;
    if (!column || typeof ResizeObserver !== "function") return undefined;
    const measure = () => {
      const card = column.querySelector(".desk-print");
      let used = 0;
      if (card) {
        const extra = [...card.querySelectorAll(".print-details, [data-ai-question]")].reduce((sum, part) => sum + part.offsetHeight + 10, 0);
        used = card.offsetHeight - extra + 16;
      }
      const strip = column.querySelector(".home-ai");
      if (strip) used += strip.offsetHeight + 16; // 1.163.0
      column.style.setProperty("--desk-cam-room", Math.max(240, column.clientHeight - used) + "px");
    };
    const observer = new ResizeObserver(measure);
    observer.observe(column);
    const watched = new Set();
    const watch = () => {
      for (const card of column.querySelectorAll(".desk-print, .home-ai")) if (!watched.has(card)) (watched.add(card), observer.observe(card));
      measure();
    };
    const mutations = new MutationObserver(watch); // the card changes (idle ↔ printing) or moves
    mutations.observe(column, { childList: true, subtree: true });
    watch();
    return () => {
      observer.disconnect();
      mutations.disconnect();
    };
  }, []);
}

/**
 * Left: camera, progress. Right: heaters, what moves the machine, fans, extruder, tune (1.32); 1.66: in the
 * order (and with the cards) of the computer's layout, Settings → Appearance → Cards. While a job prints the
 * Z-offset card takes the movement card's place and the extruder is out of the way (a pause leaves both in view).
 * On a narrow wide-screen the four slots stack in that order; on an extra-wide one they form two columns (css/70).
 */
function DesktopDevicePage({ printStatus, printControls, status, capabilities, motion, bedTools, zOffset, lockReason, aiMonitor, onEditTemperature, onGcode, onNavigate, onPrint }) {
  const placement = zOffsetPlacement(printStatus, status.zOffset);
  useLayout(); // 1.66: the computer's own layout (Settings → Appearance → Cards)
  const done = useLastJob(printStatus, status);
  const review = usePrintReview(printStatus.printing);
  const ready = useHomeReady(printStatus.loaded && !done.pending);
  const moment = homeMoment(printStatus, status, aiMonitor.badge, done.lastJob, done.now);
  // the Speed and flow card is the moment's own while printing, unless the reader hid it: then Tune keeps its Print rows
  const speedShown = moment === "print" && ["main", "side"].some((column) => layoutStore.shown("home", column).includes("speed"));
  const main = {
    done: moment === "done" && h(DoneCard, { job: done.lastJob, state: printStatus.state, review: review.review, thumbnail: printStatus.thumbnail, onPrint, onGcode, onDismiss: done.dismiss }),
    camera: h(CameraPanel),
    ai: h(AiStrip, { monitor: aiMonitor }), // 1.163.0: under the camera again, as a strip of its own
    print: printStatus.printing
      ? h(DesktopPrintCard, { status: printStatus, controls: printControls, monitor: aiMonitor })
      : h(React.Fragment, null, h(PrintReviewCard, { waiting: review }), h(IdlePrintCard, { status: printStatus, onOpenFiles: () => onNavigate("files"), onPrint })), // 1.103
    temps: h(TemperatureCard, { onEditTemperature }),
  };
  const side = {
    heaters: h(DesktopHeatersCard, { hotend: status.hotend, bed: status.bed, onEditTemperature, printing: printStatus.printing }),
    motion: h(
      React.Fragment,
      null,
      placement && h(ZOffsetCard, { zOffset, printing: placement === "instead" }),
      placement !== "instead" && h(MovementCard, { position: status.position, homedAxes: status.homedAxes, motion, bedTools, lockReason }),
    ),
    fans: h(DesktopFansCard),
    spool: h(SpoolCard),
    mmu: h(MmuCard, { onGcode }),
    devices: h(DevicesCard),
    extruder: printStatus.state !== "printing" && h(ExtruderCard, { hotend: status.hotend, onGcode, onEditTemperature }), // out of the way while a job prints
    tune: h(TuneCard, { capabilities, onGcode, without: speedShown ? "print" : null }), // 1.198.17: the moment's own Speed and flow card has those two rows
    next: h(NextPrintsCard, { onPrint }),
    filament: h(FilamentPauseCard, { onGcode }),
    speed: h(SpeedFlowCard, { capabilities, onGcode }),
  };
  const cards = ready ? { ...main, ...side } : {}; // any card can go in either column (Settings → Appearance → Cards)
  const mainRef = useRef(null);
  useCameraRoom(mainRef);
  // 1.163.0: the moment sets some cards aside (the phone drops them): here they go to the end of the side column
  const keep = HOME_MOMENTS[moment];
  const fits = (id) => homeCardFits(id, moment, printStatus.loaded);
  const kept = (id) => !keep || keep.includes(HOME_KEEP_ALIAS[id] || id) || id === "print";
  const mainIds = layoutStore.shown("home", "main").filter(fits);
  const sideIds = layoutStore.shown("home", "side").filter(fits);
  const aside = mainIds.filter((id) => !kept(id)).concat(sideIds.filter((id) => !kept(id))).filter((id) => cards[id]);
  const mainKept = mainIds.filter(kept);
  const sideKept = sideIds.filter(kept);
  const slot = (id) => cards[id] && h("div", { key: id, className: "desk-slot desk-slot--" + id }, cards[id]);
  // extra wide: the side column in two (css/70), the first half and the second
  const half = Math.ceil(sideKept.length / 2);
  return h(
    "div",
    { className: "desk-device" },
    h("section", { className: "desk-device__main", ref: mainRef }, mainKept.map((id) => cards[id] && h(React.Fragment, { key: id }, cards[id]))),
    h(
      "aside",
      { className: "desk-side" },
      h("div", { className: "desk-side__group" }, sideKept.slice(0, half).map(slot)),
      h(
        "div",
        { className: "desk-side__group" },
        sideKept.slice(half).map(slot),
        aside.length > 0 && h("div", { className: "desk-aside", "data-desk-aside": aside.join(",") }, h("div", { className: "oui-label desk-aside__title" }, tx("Set aside for now")), aside.map(slot)),
      ),
    ),
  );
}

/* ---------------------------------------------------------------------------
   Calibration
   ------------------------------------------------------------------------- */
function DesktopCalibrationPage({ capabilities, lockReason, homedAxes, phaseLive, busy, printState, onGcode, onMacroSettings, onRestartKlipper, hotend, z, entries, onSaveConfig, onEmergencyStop }) {
  useLayout(); // 1.66: the computer's own layout
  const cards = {
    bedmesh: capabilities.bedMesh && h(BedMeshCard, { onGcode, lockReason, homedAxes }),
    macros: h(MacroCards, { printState, onGcode, onSettings: onMacroSettings }),
    endstops: h(EndstopsCard, { capabilities, lockReason }),
    shaper: h(ShaperCard, { capabilities, lockReason, homedAxes, onGcode, onRestartKlipper, busy }),
    probe: h(ProbeCard, { capabilities, lockReason, homedAxes, hotend, z, busy, entries, onSaveConfig, onEmergencyStop }),
    drivers: h(MotorDriversCard, { capabilities, lockReason, phaseLive, busy, onRestartKlipper, onSaveConfig }),
    phase: h(PhaseCorrectionCard, { capabilities, lockReason, homedAxes, phaseLive, busy }),
  };
  return h("div", { className: "desk-split" }, h("div", { className: "desk-col" }, arrangeCards("control", cards, "left")), h("div", { className: "desk-col" }, arrangeCards("control", cards, "right")));
}

/* ---------------------------------------------------------------------------
   File
   ------------------------------------------------------------------------- */
function FileFact({ label, value }) {
  return h("div", { className: "oui-tile desk-fact" }, h("div", { className: "oui-caption" }, label), h("div", { className: "desk-fact__value" }, value));
}

/** The file selected in the list: preview, figures from its metadata, and what can be done with it. */
function FileDetail({ file, list, fileActions, onPrint }) {
  const fileName = file.path.split("/").pop();
  const known = list.meta[file.path];
  const haveMeta = !!known && Object.keys(known).length > 0;
  const [fetched, setFetched] = useState(null); // files beyond the newest ones have no metadata in the list yet

  useEffect(() => {
    setFetched(null);
    if (haveMeta) return undefined;
    let cancelled = false;
    fetchFileMetadata(file.path).then((meta) => !cancelled && setFetched(meta));
    return () => {
      cancelled = true;
    };
  }, [file.path, file.modified, haveMeta]);

  const meta = (haveMeta ? known : fetched) || {};
  const thumbnail = list.thumbs[file.path] || (fetched ? thumbnailUrl(file.path, fetched) : null);
  const item = { file, fileName, meta, thumbnail };
  const queue = useJobQueue();
  const chips = [metaText(meta.filament_type), mm(meta.layer_height, 3), meta.object_height ? "h " + Math.round(meta.object_height) + " mm" : ""].filter(Boolean);

  return h(
    Card,
    { className: "desk-detail" },
    h(PrintThumb, { src: thumbnail, className: "desk-detail__preview" }),
    // beside the name, as icons: as two more buttons below they added two rows in German and pushed the panel out of a short window
    h(
      "div",
      { className: "desk-detail__title" },
      h("div", { className: "desk-detail__name" }, fileName),
      h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--icon", title: tx("Rename"), "aria-label": tx("Rename"), onClick: () => fileActions.renameItem(item) }, h(Icons.Pencil, { size: 16 })),
      h("button", { type: "button", className: "oui-btn oui-btn--sm oui-btn--icon", title: tx("Move to…"), "aria-label": tx("Move to…"), onClick: () => fileActions.moveItem(item) }, h(Icons.Move, { size: 16 })),
    ),
    chips.length > 0 && h("div", { className: "desk-detail__chips" }, chips.map((chip) => h("span", { key: chip, className: "oui-badge oui-badge--info" }, chip))),
    h(
      "div",
      { className: "desk-detail__facts" },
      h(FileFact, { label: tx("Estimated time"), value: meta.estimated_time > 0 ? formatDuration(meta.estimated_time) : "--" }),
      h(FileFact, { label: tx("Filament"), value: formatFilamentWeight(meta) }),
      h(FileFact, { label: tx("Size"), value: formatBytes(file.size) || "--" }),
      h(FileFact, { label: tx("Modified"), value: formatFileDate(file.modified) || "--" }),
    ),
    h("button", { className: "oui-btn oui-btn--primary oui-btn--block desk-detail__print", onClick: () => onPrint({ path: file.path, fileName, thumbnail }) }, h(Icons.Play, { size: 18 }), tx("Start print")),
    h(
      "div",
      { className: "desk-detail__actions" },
      h("button", { className: "oui-btn oui-btn--sm", title: tx("Save a copy on this device"), onClick: () => downloadFile("/server/files/" + GCODES_ROOT + "/" + encodeRemotePath(file.path), fileName) }, h(Icons.Download, { size: 16 }), tx("Download")),
      h("button", { className: "oui-btn oui-btn--sm", onClick: () => fileActions.openDetailsItem(item) }, h(Icons.Info, { size: 16 }), tx("Details")),
      queue.available && h("button", { className: "oui-btn oui-btn--sm desk-detail__queue", onClick: () => fileActions.openQueueItem(item) }, h(Icons.Queue, { size: 16 }), tx("Queue")),
      h("button", { className: "oui-btn oui-btn--sm desk-detail__schedule", onClick: () => fileActions.openScheduleItem(item) }, h(Icons.Clock, { size: 16 }), tx("Schedule")),
      h("button", { className: "oui-btn oui-btn--sm desk-detail__layers", onClick: () => gcodeViewerStore.open(file.path) }, h(Icons.Layers, { size: 16 }), tx("Layers")),
      h("button", { className: "oui-btn oui-btn--sm", onClick: () => fileActions.openItemInEditor(item) }, h(Icons.Code, { size: 16 }), tx("Editor")),
      h("button", { className: "oui-btn oui-btn--sm oui-btn--danger-soft", onClick: () => fileActions.askDeleteItem(item) }, h(Icons.Trash, { size: 16 }), tx("Delete")),
    ),
  );
}

function DesktopFilesPage({ list, onPrint, fileActions, printing }) {
  const [selectedPath, setSelectedPath] = useState(null);
  const view = useGcodeView();
  const shown = orderedFiles(list, view);
  // the first file shown until the reader picks one (and again if the picked file is gone, deleted for instance)
  const current = shown.find((file) => file.path === selectedPath) || shown[0] || null;
  // a rename from the panel keeps the panel on that file (the move's event: 50-config-files.js)
  const currentPath = useRef(null);
  currentPath.current = current && current.path;
  useEffect(() => {
    const follow = ({ detail: { from, to, root } }) => {
      if (root === GCODES_ROOT && to && currentPath.current === from) setSelectedPath(to);
    };
    window.addEventListener(CONFIG_MOVED_EVENT, follow);
    return () => window.removeEventListener(CONFIG_MOVED_EVENT, follow);
  }, []);
  return h(
    "div",
    { className: "desk-split desk-split--files" },
    h(
      "div",
      { className: "desk-col desk-col--files" },
      h(ScheduleCard), // 1.208.4: in the column that scrolls: above it, a long queue left the files no height
      h(QueueCard, { printing }),
      h(FilesCard, { list, manager: fileActions.manager, onPrint, onMenu: fileActions.openMenu, selectedPath: current && current.path, onSelect: setSelectedPath }),
    ),
    h("div", { className: "desk-col" }, current ? h(FileDetail, { key: current.path, file: current, list, fileActions, onPrint }) : null),
  );
}

/* ---------------------------------------------------------------------------
   Config
   ------------------------------------------------------------------------- */

/** `editor` is the TextEditor element (inline); `editing` says whether a file is open in it. */
function DesktopConfigPage({ onEditFile, onViewImage, editor, editing }) {
  return h(
    "div",
    { className: "desk-split desk-split--config" },
    h("div", { className: "desk-col" }, h(ConfigWarnings, { onEditFile }), h(ConfigFilesCard, { onEditFile, onViewImage })),
    h(
      "div",
      { className: "desk-editor" },
      editing
        ? editor
        : h(
            "div",
            { className: "desk-empty" },
            h(Icons.Code, { size: 30 }),
            h("div", { className: "oui-label" }, tx("Choose a configuration file")),
            h("div", { className: "oui-caption" }, tx("It opens here, ready to edit. Pictures open full screen.")),
          ),
    ),
  );
}

/* ---------------------------------------------------------------------------
   System
   ------------------------------------------------------------------------- */
function DesktopSystemPage({ controller, aiMonitor, onEditFile }) {
  const { data, reload, checkForUpdates, checking } = useSystemData();
  return h(
    "div",
    { className: "desk-system" },
    h(
      "div",
      { className: "desk-col" },
      data
        ? h(
            React.Fragment,
            null,
            h(Announcements),
            h(HostWarnings),
            h(HostCard, { data, onRefresh: reload }),
            h(McuCard, { data }),
            h(PeripheralsCard),
            h(UpdatesCard, { data, controller, onCheck: checkForUpdates, checking, onRetry: reload }),
            h(PluginPagesCard),
          )
        : h(LoadingCard, { label: tx("System"), text: tx("Loading...") }),
    ),
    h("div", { className: "desk-col" }, h(LogsCard, { onEditFile })),
  );
}
