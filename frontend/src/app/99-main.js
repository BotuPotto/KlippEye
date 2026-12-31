/* ============================================================================
   99 · APPLICATION
   Wires state and behaviour together and lays out the five tabs.
   ========================================================================== */

function startPrint(job) {
  sendOrTell(() => fetch("/printer/print/start", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ filename: job.path }) }));
}

/**
 * 1.134: the moment of the print, which picks the cards of Home (HOME_MOMENTS): an alarm of the AI monitor, a pause,
 * the heating before the first layer, printing, or anything else.
 */
function homeMoment(printStatus, status, badge, lastJob, now) {
  if (printStatus.printing && (badge === AI_BADGES.pause || badge === AI_BADGES.critical)) return "alarm";
  if (printStatus.state === "paused") return "pause";
  if (printStatus.state !== "printing") return doneMoment(lastJob, status, now) ? "done" : "idle";
  const cold = (heater) => heater.target > 0 && heater.cur < heater.target - 3;
  return printStatus.pct < 1 && (cold(status.hotend) || cold(status.bed)) ? "heat" : "print";
}
/** The cards of Home in each moment (in the order of Settings → Appearance → Cards); null: all of them. */
const HOME_MOMENTS = {
  idle: null,
  pause: null,
  heat: ["print", "camera", "ai", "heaters", "temps", "mmu"],
  print: ["print", "camera", "ai", "heaters", "temps", "movement", "mmu", "speed"],
  alarm: ["print", "camera", "ai", "heaters", "temps", "movement", "mmu"],
  done: ["done", "camera", "heaters", "temps", "next", "movement"], // 1.167.0
};
/** 1.163.0: cards that exist for one moment only: the next prints when idle, filament and park in a pause, speed and flow while printing. */
const HOME_ONLY = { next: ["idle", "done"], filament: ["pause"], speed: ["print"], done: ["done"] };
/** Before Klipper has answered the moment is unknown: a moment-only card waits, so it does not read files for a print that is already running. */
const homeCardFits = (id, moment, loaded = true) => !HOME_ONLY[id] || (loaded && HOME_ONLY[id].includes(moment));
/** The same ids on the computer's page, where «motion» is the movement card and «fans» belong to the heaters. */
const HOME_KEEP_ALIAS = { motion: "movement", fans: "heaters" };

/** 1.201.6: how long Home waits for the printer's first answers before it draws its cards anyway. */
const HOME_WAIT_MS = 800;
/** Home draws no card until the print's state (and the ended job) is known, so that it opens already arranged; once drawn, they stay. */
function useHomeReady(known) {
  const [late, setLate] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLate(true), HOME_WAIT_MS);
    return () => clearTimeout(timer);
  }, []);
  const ready = useRef(false);
  ready.current = ready.current || known || late;
  return ready.current;
}

/** The Z-offset card takes the Movement card's place while a job prints, and sits above it once the job is over while an offset is left to save. */
function HomePage({ printStatus, printControls, status, capabilities, motion, bedTools, zOffset, lockReason, onEditTemperature, onGcode, onPrint, aiMonitor }) {
  const done = useLastJob(printStatus, status);
  const review = usePrintReview(printStatus.printing); // 1.103: «how did it go?» when a print ends
  const ready = useHomeReady(printStatus.loaded && !done.pending);
  const placement = zOffsetPlacement(printStatus, status.zOffset);
  const zOffsetCard = placement && h("div", null, h(ZOffsetCard, { zOffset, printing: placement === "instead" }));
  useLayout(); // 1.50: the order and the hidden cards of Settings → Appearance
  const moment = homeMoment(printStatus, status, aiMonitor.badge, done.lastJob, done.now);
  const cameraMini = useSyncExternalStore(cameraMiniStore.subscribe, cameraMiniStore.snapshot);
  const listRef = useRef(null);
  useCardMorph(listRef, moment + cameraMini);
  const cards = {
    print: printStatus.printing && h(PrintProgressCard, { status: printStatus, controls: printControls, monitor: aiMonitor }),
    camera: !cameraMini && h(CameraCard),
    ai: h(AiStrip, { monitor: aiMonitor }),
    heaters: h(HeatersFansCard, { hotend: status.hotend, bed: status.bed, onEditTemperature, printing: printStatus.printing }),
    done: moment === "done" && h(DoneCard, { job: done.lastJob, state: printStatus.state, review: review.review, thumbnail: printStatus.thumbnail, onPrint, onGcode, onDismiss: done.dismiss }),
    next: h(NextPrintsCard, { onPrint }),
    filament: h(FilamentPauseCard, { onGcode }),
    speed: h(SpeedFlowCard, { capabilities, onGcode }),
    temps: h(TemperatureCard, { onEditTemperature }),
    spool: h(SpoolCard),
    mmu: h(MmuCard),
    movement: h(React.Fragment, null, zOffsetCard, placement !== "instead" && h(MovementCard, { position: status.position, homedAxes: status.homedAxes, motion, bedTools, lockReason })),
  };
  const keep = HOME_MOMENTS[moment];
  const ids = (ready ? ["print"].concat(layoutStore.shown("home")) : []).filter((id) => cards[id] && homeCardFits(id, moment, printStatus.loaded) && (!keep || keep.includes(id)));
  if (moment === "alarm") ids.sort((a, b) => (b === "camera") - (a === "camera")); // the camera on top, to see what the monitor saw
  return h(
    "div",
    { className: "grid grid-cols-1", ref: listRef },
    ready && h(PrintReviewCard, { waiting: review }),
    ids.map((id) => h("div", { key: id, "data-slot": id, className: cx(moment === "alarm" && id !== "camera" && id !== "print" && id !== "ai" && "home-dim") }, cards[id])),
  );
}

function ControlPage({ entries, status, capabilities, lockReason, printState, onGcode, onEditTemperature, onMacroSettings, onRestartKlipper, onSaveConfig, onEmergencyStop }) {
  useLayout();
  return h(
    "div",
    { className: "grid grid-cols-1" },
    arrangeCards("control", {
      console: h(ConsoleCard, { entries }),
      extruder: h(ExtruderCard, { hotend: status.hotend, onGcode, onEditTemperature }),
      devices: h(DevicesCard),
      macros: h(MacroCards, { printState, onGcode, onSettings: onMacroSettings }),
      tune: h(TuneCard, { capabilities, onGcode }),
      endstops: h(EndstopsCard, { capabilities, lockReason }),
      bedmesh: capabilities.bedMesh && h(BedMeshCard, { onGcode, lockReason, homedAxes: status.homedAxes }),
      shaper: h(ShaperCard, { capabilities, lockReason, homedAxes: status.homedAxes, onGcode, onRestartKlipper, busy: status.busy }),
      probe: h(ProbeCard, { capabilities, lockReason, homedAxes: status.homedAxes, hotend: status.hotend.cur, z: status.position && status.position.z, busy: status.busy, entries, onSaveConfig, onEmergencyStop }),
      drivers: h(MotorDriversCard, { capabilities, lockReason, phaseLive: status.phaseLive, busy: status.busy, onRestartKlipper, onSaveConfig }),
      phase: h(PhaseCorrectionCard, { capabilities, lockReason, homedAxes: status.homedAxes, phaseLive: status.phaseLive, busy: status.busy }),
    }),
  );
}

/** 1.25: the AI monitoring card left this page: the badge in the top bar opens it as a panel. 1.113: the logs went to
 *  the System page (as on a computer). */
function ConfigPage({ onEditFile, onViewImage }) {
  return h("div", { className: "grid grid-cols-1" }, h(ConfigWarnings, { onEditFile }), h(ConfigFilesCard, { onEditFile, onViewImage }));
}

const TAB_TITLES = { home: "Home", controllo: tx("Control"), files: tx("Files"), config: tx("Config"), sistema: tx("System") };

function App() {
  const [tab, setTab] = useState(() => {
    const saved = storage.get(STORAGE_KEYS.currentTab);
    return TAB_IDS.includes(saved) ? saved : "home";
  });
  const [printJob, setPrintJob] = useState(null);
  const [editorSession, setEditorSession] = useState(null); // { path, content, token } while a file is open
  const [imagePath, setImagePath] = useState(null);

  const status = usePrinterStatus();
  const klipper = useKlipperState();
  const consoleFeed = useConsoleFeed(klipper.evaluateConsoleStore, klipper.watchClosely);
  const capabilities = usePrinterCapabilities();
  const printStatus = usePrintStatus(capabilities);
  const printControls = usePrintControls(printStatus.state);
  useConfigWarningsWatch(!klipper.view);
  useAnnouncementsWatch();
  useHostWarningsWatch();
  const saveConfig = useSaveConfig(klipper.expectRestart);
  const power = usePowerMenu({ klipper, printing: printStatus.printing, known: printStatus.loaded });
  const settingsMenu = useSettingsMenu();
  useSettingsSync();
  useAppNotifySync();
  usePrinterIdentity();
  const temperature = useTemperatureDialog();
  const pid = usePidCalibration({ printing: printStatus.printing, onSaveConfig: saveConfig.open, onEmergencyStop: klipper.emergencyStop });
  const motion = useMotion(consoleFeed.echo, capabilities);
  const lockReason = printLockReason(printStatus);
  const zOffset = useZOffset({ status, capabilities, onSaveConfig: saveConfig.confirm });
  const bedTools = useBedTools({ capabilities, homedAxes: status.homedAxes, lockReason, onSaveConfig: saveConfig.confirm });
  const desktop = useIsDesktop();
  const filesSection = useFilesSection();
  const gcodeFolder = useSyncExternalStore(gcodeViewStore.subscribe, shownGcodeFolder);
  const files = useFileList(tab === "files" && filesSection === "files", desktop ? FILES_METADATA_LIMIT_WIDE : FILES_METADATA_LIMIT, POLL_MS.files, gcodeFolder);
  const aiMonitor = useAiMonitor();
  const updates = useUpdateDialog();
  useUpdateWatch(printStatus.printing); // 1.67: new versions, looked for by itself
  useMaintenanceWatch(); // 1.73: a maintenance reminder that is due, said once a day

  useExternalLinksInNewTab();
  useNoKeyRepeat();
  useModalInputScroll();
  useEffect(scrollPageToTop, [tab]);
  useEffect(() => {
    document.documentElement.classList.toggle("is-wide", desktop);
  }, [desktop]);

  // On a wide screen the Config page edits inside the page, so leaving it (or opening another file) could drop unsaved changes.
  const inlineEditor = desktop && tab === "config";
  const [editorDirty, setEditorDirty] = useState(false);
  const [discardPrompt, setDiscardPrompt] = useState(null); // { proceed } while the "unsaved changes" question is open
  const unlessUnsaved = (proceed) => (inlineEditor && editorDirty ? setDiscardPrompt({ proceed }) : proceed());

  const selectTab = (id) =>
    unlessUnsaved(() => {
      if (inlineEditor && id !== tab) setEditorSession(null); // the wide editor belongs to the Config page: it does not follow to the others
      storage.set(STORAGE_KEYS.currentTab, id);
      setTab(id);
    });
  useTabSwipe({ enabled: !desktop, tab, tabs: TAB_IDS, onSelect: selectTab });
  const runFromConsole = (script, done) => sendFromConsole(script, consoleFeed.echo, done);
  const openMacroSettings = () => settingsMenu.openPage("macros");
  lightSettingsLink.open = settingsMenu.openPage;
  const restartService = (name) => {
    settingsMenu.close();
    power.service("restart", name);
  };
  useEffect(() => {
    const follow = ({ detail: { from, to, root } }) =>
      setEditorSession((session) => {
        if (!session || session.onSave || (session.root || CONFIG_ROOT) !== root) return session;
        if (session.path !== from && !session.path.startsWith(from + "/")) return session;
        return to === null ? { ...session, gone: true } : { ...session, path: to + session.path.slice(from.length) };
      });
    window.addEventListener(CONFIG_MOVED_EVENT, follow);
    return () => window.removeEventListener(CONFIG_MOVED_EVENT, follow);
  }, []);
  const openEditor = (path, content, options) => setEditorSession({ path, content, token: Date.now(), ...options });
  const openEditorAskingFirst = (path, content, options) => unlessUnsaved(() => openEditor(path, content, options));
  const fileActions = useFileActions(files, openEditor);

  const pages = {
    home: desktop
      ? h(DesktopDevicePage, { printStatus, printControls, status, capabilities, motion, bedTools, zOffset, lockReason, aiMonitor, onEditTemperature: temperature.edit, onGcode: runFromConsole, onNavigate: selectTab, onPrint: setPrintJob })
      : h(HomePage, { printStatus, printControls, status, capabilities, motion, bedTools, zOffset, lockReason, onEditTemperature: temperature.edit, onGcode: runFromConsole, onPrint: setPrintJob, aiMonitor }),
    controllo: desktop
      ? h(DesktopCalibrationPage, { capabilities, lockReason, homedAxes: status.homedAxes, phaseLive: status.phaseLive, busy: status.busy, printState: printStatus.state, onGcode: runFromConsole, onMacroSettings: openMacroSettings, onRestartKlipper: klipper.restartKlipper, hotend: status.hotend.cur, z: status.position && status.position.z, entries: consoleFeed.entries, onSaveConfig: saveConfig.confirm, onEmergencyStop: klipper.emergencyStop })
      : h(ControlPage, { entries: consoleFeed.entries, status, capabilities, lockReason, printState: printStatus.state, onGcode: runFromConsole, onEditTemperature: temperature.edit, onMacroSettings: openMacroSettings, onRestartKlipper: klipper.restartKlipper, onSaveConfig: saveConfig.confirm, onEmergencyStop: klipper.emergencyStop }),
    files: h(FilesPage, {
      desktop,
      belts: { lockReason, homedAxes: status.homedAxes, busy: status.busy },
      files: { onPrint: setPrintJob, printing: printStatus.printing || !printStatus.loaded, content: desktop ? h(DesktopFilesPage, { list: files, onPrint: setPrintJob, fileActions, printing: printStatus.printing || !printStatus.loaded }) : h(FilesCard, { list: files, manager: fileActions.manager, onPrint: setPrintJob, onMenu: fileActions.openMenu, onQueue: fileActions.openQueueItem, printing: printStatus.printing }) },
    }),
    config: desktop
      ? h(DesktopConfigPage, {
          onEditFile: openEditorAskingFirst,
          onViewImage: setImagePath,
          editing: Boolean(editorSession),
          editor: h(TextEditor, { session: editorSession, onClose: () => setEditorSession(null), inline: true, onDirtyChange: setEditorDirty }),
        })
      : h(ConfigPage, { aiMonitor, onEditFile: openEditor, onViewImage: setImagePath }),
    sistema: desktop ? h(DesktopSystemPage, { controller: updates, aiMonitor, onEditFile: openEditor }) : h(SystemPage, { controller: updates, onEditFile: openEditor }),
  };

  return h(
    "div",
    { className: desktop ? "desk-app" : "min-h-screen" },
    h(AppHeader, {
      onPrinters: () => settingsMenu.openPage("printers"),
      onSettings: settingsMenu.show,
      onPower: power.toggle,
      onSaveConfig: saveConfig.open,
      onEmergencyStop: klipper.emergencyStop,
      saveBusy: saveConfig.busy,
      aiBadge: aiMonitor.badge,
      wide: desktop ? { tabs: DESKTOP_TABS, active: tab, onSelect: selectTab, state: printerStatePill(printStatus, klipper.view, status.silent) } : undefined,
    }),
    desktop
      ? h(
          "main",
          { className: "desk-main" },
          h(KlipperStateBanner, { state: klipper, compact: tab === "config" && Boolean(editorSession) }),
          h("h1", { className: "sr-only" }, TAB_TITLES[tab]),
          h("div", { className: "desk-page" }, pages[tab]),
          h(ConsoleDock, { entries: consoleFeed.entries }),
        )
      : h(
          "main",
          { className: "app-main" },
          h(KlipperStateBanner, { state: klipper }),
          h(PageTitle, null, TAB_TITLES[tab]),
          pages[tab],
        ),
    h(PowerMenuDialogs, { menu: power, klipper }),
    h(SettingsMenuLayer, { menu: settingsMenu, updates, printing: printStatus.printing, lockReason, homedAxes: status.homedAxes, busy: status.busy, actions: { restartService } }),
    h(NotifyInvite, { onOpen: () => settingsMenu.openPage("notifications") }),
    h(PrinterArrivalInvite),
    h(PrintersOverviewLayer),
    h(SetupGuideLayer, { menu: settingsMenu, printing: printStatus.printing }),
    h(AiPanelLayer, { monitor: aiMonitor, onSettings: () => settingsMenu.openPage("ai") }),
    h(PhotoViewerLayer),
    h(GcodeViewerLayer),
    h(HelpLayer),
    h(Presence, null, temperature.dialog.open && h(TemperatureDialog, { maxTemp: capabilities.maxTemp, dialog: temperature.dialog, onChange: temperature.setValue, onClose: temperature.close, onConfirm: temperature.confirm, onMaterial: temperature.material, onOff: temperature.off, onPid: () => { pid.begin(temperature.dialog.kind, (temperature.dialog.kind === "hotend" ? status.hotend : status.bed).target); temperature.close(); }, pidLock: lockReason, onEditMaterials: () => { temperature.close(); settingsMenu.openPage("materials"); } })),
    h(PidDialogs, { pid, heater: pid.kind === "hotend" ? status.hotend : status.bed }),
    h(Presence, null, motion.positionDialog.open && h(PositionDialog, { dialog: motion.positionDialog, onChange: motion.setPositionValue, onClose: motion.closePositionDialog, onConfirm: motion.goToPosition })),
    h(Presence, null, updates.dialog.open && h(UpdateDialog, { controller: updates })),
    !desktop && h(BottomNav, { active: tab, onSelect: selectTab }),
    !desktop && h(CameraMini, { onOpen: () => selectTab("home") }),
    h(
      Presence,
      null,
      printJob &&
        h(PrintConfirmDialog, {
          job: printJob,
          onCancel: () => setPrintJob(null),
          onConfirm: () => {
            startPrint(printJob);
            setPrintJob(null);
          },
        }),
    ),
    h(FileActionDialogs, { controller: fileActions, onPrint: setPrintJob }),
    h(BedToolsDialogs, { controller: bedTools }),
    h(MacroPromptDialog, { entries: consoleFeed.entries }), // 1.71: windows opened by macros
    h(ZOffsetDialogs, { controller: zOffset }),
    h(SaveConfigDialog, { open: saveConfig.dialogOpen, printing: printStatus.printing, onConfirm: saveConfig.confirm, onCancel: saveConfig.close }),
    h(CancelPrintDialog, { open: printControls.confirmingCancel, onConfirm: printControls.cancelPrint, onCancel: printControls.dismissCancel }),
    desktop &&
      h(ConfirmDialog, {
        open: Boolean(discardPrompt),
        tone: "danger",
        icon: h(Icons.CancelCircle),
        title: tx("Unsaved changes"),
        subtitle: editorSession ? editorSession.path : "",
        message: tx("This file has unsaved changes. Continue without saving?"),
        confirmLabel: tx("Continue"),
        onConfirm: () => {
          const { proceed } = discardPrompt;
          setDiscardPrompt(null);
          setEditorDirty(false);
          proceed();
        },
        onCancel: () => setDiscardPrompt(null),
      }),
    h(Presence, null, !inlineEditor && editorSession && h(TextEditor, { session: editorSession, onClose: () => setEditorSession(null) })),
    h(Presence, null, imagePath && h(ImageViewer, { path: imagePath, onClose: () => setImagePath(null) })),
    h(ToastHost),
    !desktop && h(PullToRefresh),
  );
}

createRoot(document.getElementById("root")).render(h(React.StrictMode, null, h(App)));
