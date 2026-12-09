/* ============================================================================
   55 · AI PRINT MONITOR
   The backend watches the webcam while a print runs (OpenCV) and, when
   something looks wrong, asks an AI to judge it. This file polls both and
   feeds three places (1.25):
     · the round "AI" badge in the header (grey / green / amber / red): a tap opens
       the AI monitoring panel (it was a card of the Config page);
     · the question in the print card: was the alarm right, false, or to ignore?
       ("false" and "ignore" put the badge back to green until the next alarm);
     · the panel itself.
   The backend closes the alarm at the start and at the end of every print, so the
   badge and the verdict always belong to the print that is running.
   ========================================================================== */

const AI_MONITOR_POLL_MS = 4000;

/** The action ("CONTINUE" | "PAUSE" | "CANCEL") a verdict recommends, or "". */
function recommendedAction(verdict) {
  if (!verdict) return "";
  return aiAction(verdict.analysis && verdict.analysis.action ? verdict.analysis.action : verdict.action);
}

/* ---------------------------------------------------------------------------
   What the detector's status text means
   ------------------------------------------------------------------------- */
const includesAny = (text, words) => words.some((word) => text.includes(word));

/** Header badge for the current detector status; undefined = leave it as it is. `answer`: the person's answer to the alarm. */
function headerBadgeFor(stats, action, answer) {
  const status = stats.status;
  const lower = (status || "").toLowerCase();
  const idle = includesAny(lower, ["idle", "complete", "cancelled", "error"]) || status === "" || (lower === "" && stats.frames_checked === 0);
  if (idle) return AI_BADGES.idle;
  if (BLIND_STATUSES.includes(status)) return { ...AI_BADGES.pause, title: detectorStatusText(status) }; // 1.148.0: the monitor cannot see
  if (answer === "false" || answer === "ignore") return AI_BADGES.monitoring; // a false alarm, or one to ignore: green until the next one
  const printingNow = includesAny(lower, ["scanning", "triggered"]) || (stats.frames_checked > 0 && !lower.includes("idle"));
  const recommended = aiAction(action);
  if (!recommended) return printingNow ? AI_BADGES.monitoring : undefined;
  if (recommended === "CANCEL") return AI_BADGES.critical;
  if (recommended === "PAUSE") return AI_BADGES.pause;
  return AI_BADGES.ok;
}

/** The backend's status when it cannot look at the print (1.148.0): the camera or Moonraker does not answer. */
const BLIND_STATUSES = ["no picture from the camera", "Moonraker does not answer"];

const AI_BADGES = {
  idle: { rgb: "var(--oui-ink-rgb)", hex: "var(--oui-text-3)", glow: 0, title: tx("AI monitor: waiting for a print"), idle: true },
  monitoring: { rgb: "var(--oui-ok-rgb)", hex: "var(--oui-ok)", glow: 0.35, title: tx("Monitoring OK") },
  ok: { rgb: "var(--oui-ok-rgb)", hex: "var(--oui-ok)", glow: 0.35, title: tx("Print OK") },
  critical: { rgb: "var(--oui-danger-rgb)", hex: "var(--oui-danger)", glow: 0.45, title: tx("Critical defect - CANCEL") },
  pause: { rgb: "var(--oui-warn-rgb)", hex: "var(--oui-warn)", glow: 0.4, title: tx("Defect - PAUSE suggested") },
};

/**
 * The detector's status line, written by the backend in English (1.7.0), in the page's language. Technical words
 * (idle, scanning, TRIGGERED, cooldown) stay as they are; an Italian line of an older backend passes unchanged.
 */
const DETECTOR_STATUS_TEXTS = [
  [/^idle - waiting for a print$/, () => tx("idle - waiting for a print")],
  [/^heating\/mesh - waiting for the real print(.*)$/, (m) => tx("heating/mesh - waiting for the real print") + m[1]],
  [/^preparing the comparison \((\d+)\/(\d+) pictures\)$/, (m) => tx("preparing the comparison ({count}/{total} pictures)", { count: m[1], total: m[2] })],
  [/^light change or camera moved \((\d+)% of the picture\): ignored$/, (m) => tx("light change or camera moved ({percent}% of the picture): ignored", { percent: m[1] })],
  [/^scanning$/, () => tx("scanning")],
  [/^stopped$/, () => tx("stopped")],
  [/^cooldown (\d+)s$/, (m) => tx("cooldown {seconds}s", { seconds: m[1] })],
  [/^idle \(state=(.*)\)$/, (m) => tx("idle (state={state})", { state: m[1] })], // Klipper's own state word stays
  [/^TRIGGERED score=([\d.]+)%$/, (m) => tx("triggered, score {score}%", { score: decimalText(Number(m[1])) })],
  [/^local model: PAUSE proposed \((\d+)%\)(, no online AI)?$/, (m) => tx("local model: pause proposed ({percent}%)", { percent: m[1] }) + (m[2] ? ", " + tx("no online AI") : "")],
  [/^AI: the service's limit is used up, back at (.+)$/, (m) => tx("AI: the service's limit is used up, back at {time}", { time: m[1] })],
  [/^AI: the answer could not be read$/, () => tx("AI: the answer could not be read")],
  [/^AI: a problem is being checked again$/, () => tx("AI: a problem is being checked again")],
  [/^AI: (\S+) - (.*)$/, (m) => tx("AI: {action} - {summary}", { action: m[1], summary: m[2] })], // the service's own words stay
  [/^scanning \(large lasting change\)$/, () => tx("scanning") + " (" + tx("large lasting change") + ")"],
  [/^scanning \(whole bed, and the parts below the layer being printed\)$/, () => tx("watching the bed and the parts")],
  [/^scanning \(whole bed, outside the parts\)$/, () => tx("watching the bed")],
  [/^the toolhead hides the part: the AI is asked when it moves$/, () => tx("the head hides the part")],
  [/^cv2 not installed$/, () => tx("OpenCV not installed")],
  [/^no picture from the camera$/, () => tx("no picture from the camera")],
  [/^Moonraker does not answer$/, () => tx("Moonraker does not answer")],
];
function detectorStatusText(status) {
  for (const [pattern, text] of DETECTOR_STATUS_TEXTS) {
    const match = pattern.exec(status);
    if (match) return text(match);
  }
  return status;
}

/** Card header pill + dot for the detector status. */
function describeDetector(json) {
  const stats = json.stats || {};
  const status = stats.status || "";
  const printing = status.includes("scanning") || status.includes("TRIGGERED");
  const idle = status.includes("idle") || status.includes("state=");
  const realStarted = json.real_print_started !== undefined ? json.real_print_started : stats.real_print_started;

  let pill = { text: tx("Waiting for a print"), tone: "waiting" };
  if (realStarted === false && /heating|riscaldamento/i.test(status)) pill = { text: tx("Heating/mesh - waiting for the real print"), tone: "warming" };
  else if (printing) pill = { text: tx("Monitoring on • printing"), tone: "active" };
  else if (BLIND_STATUSES.includes(status)) pill = { text: detectorStatusText(status), tone: "warming" };

  const local = stats.local || {};
  return {
    kind: stripKind(json.enabled, status),
    state: BLIND_STATUSES.includes(status) ? detectorStatusText(status) : detectorStatusText(status || "idle"), // a blind monitor says it whole
    score: decimalText(stats.last_score || 0) + "%",
    peak: Number(stats.peak_score) || 0, // 1.124: the highest of this print (the last one goes back to 0 once a change stays)
    boost: stats.boost === true,
    // 1.124: the local model, next to OpenCV: null = not in use (no model, or switched off)
    local: json.local_available && json.local_enabled !== false ? { score: Number.isFinite(local.score) ? local.score : null, peak: Number(local.peak) || 0, best: local.best || "", known: local.known || null } : null,
    purge: Number(stats.purge) || 0, // 1.125: the share of the bed the purge marks take (hidden from the local model)
    localMissing: json.local_available === false,
    checks: stats.frames_checked || 0,
    dot: printing ? "active" : idle ? "idle" : "warming",
    pill,
    realStarted,
    realReason: json.real_print_reason || stats.real_print_reason || stats.status,
    progress: json.progress !== undefined ? json.progress : stats.progress,
  };
}

/** 1.163.0: what the monitor is doing, for the strip on Home: off, blind, paused, waiting for a print or watching one. */
function stripKind(enabled, status) {
  if (enabled === false) return "off";
  if (BLIND_STATUSES.includes(status)) return "blind";
  if (status.includes("state=paused")) return "paused";
  if (/idle|heating\/mesh|stopped|cv2 not installed/.test(status) || status === "") return "waiting";
  return "watching";
}

/* ---------------------------------------------------------------------------
   Polling
   ------------------------------------------------------------------------- */
const IDLE_DETECTOR = { kind: "waiting", state: "idle", score: "0%", peak: 0, local: null, checks: 0, dot: "idle", pill: { text: tx("Waiting for a print"), tone: "waiting" }, realStarted: undefined, realReason: "" };

function verdictOf(response) {
  return { verdict: response.analysis, model: response.model, progress: response.progress, timestamp: response.timestamp, alertId: response.alert_id || "", image: response.image || "", answer: response.answer || "" };
}

/** Is this verdict an alarm (the AI proposes to pause or cancel the print)? */
const isAlarm = (latest) => Boolean(latest && latest.verdict && ["PAUSE", "CANCEL"].includes(recommendedAction(latest.verdict)));

/** { detector, latest, badge, answer(answer) }: always running, whatever page is open. */
function useAiMonitor() {
  const [detector, setDetector] = useState(IDLE_DETECTOR);
  const [latest, setLatest] = useState(null);
  const [badge, setBadge] = useState(AI_BADGES.idle);
  const latestRef = useRef(latest);
  const statsRef = useRef({});

  const show = (next) => {
    latestRef.current = next;
    setLatest(next);
    const nextBadge = headerBadgeFor(statsRef.current, recommendedAction(next && next.verdict), next && next.answer);
    if (nextBadge !== undefined) setBadge(nextBadge);
  };

  useEffect(() => {
    let cancelled = false;
    let firstPollDone = false;
    try {
      storage.remove(STORAGE_KEYS.lastAiAnalysis); // the copy kept by releases before 1.25: the backend is the only one now
      storage.remove(STORAGE_KEYS.lastAiAnalysisTime);
    } catch (e) {}

    const poll = async () => {
      try {
        const status = await fetchJson("/api/print/detector/status");
        if (cancelled || !status.ok) return;
        statsRef.current = status.stats || {};
        setDetector(describeDetector(status));
        const fresh = await fetchJson("/api/print/last_analysis");
        if (cancelled || !fresh.ok) return;
        if (!fresh.has_analysis) {
          // the backend closed the alarm (a print started or ended): nothing to show any more
          if (latestRef.current) show(null);
          else {
            const nextBadge = headerBadgeFor(statsRef.current, "", "");
            if (nextBadge !== undefined) setBadge(nextBadge);
          }
          return;
        }
        // `initial` marks the verdict found when the page opens: it is shown, but never scrolled to
        const next = { ...verdictOf(fresh), initial: !firstPollDone };
        const before = latestRef.current;
        if (!before || JSON.stringify(next.verdict) !== JSON.stringify(before.verdict) || next.answer !== before.answer || next.alertId !== before.alertId) show(next);
        else {
          const nextBadge = headerBadgeFor(statsRef.current, recommendedAction(before.verdict), before.answer);
          if (nextBadge !== undefined) setBadge(nextBadge);
        }
      } catch (e) {
      } finally {
        firstPollDone = true;
      }
    };

    const stopPolling = startPolling(poll, AI_MONITOR_POLL_MS);
    return () => {
      cancelled = true;
      stopPolling();
    };
  }, []);

  /** The person's answer to the alarm: "right" | "false" | "ignore". Shown at once, then confirmed by the backend. */
  const answer = async (value) => {
    const current = latestRef.current;
    if (!current) return false;
    show({ ...current, answer: value, initial: true });
    try {
      const response = await fetch("/api/print/last_analysis/answer", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ answer: value }) });
      if (response.ok) return true;
    } catch (e) {}
    show({ ...current, initial: true }); // not saved: the question comes back
    toast.notice(tx("The answer did not reach the Raspberry: try again"), 3000);
    return false;
  };

  return { detector, latest, badge, answer };
}

/* ---------------------------------------------------------------------------
   Header badge: always there; a tap opens the AI monitoring panel
   ------------------------------------------------------------------------- */
const aiPanelListeners = new Set();
let aiPanelOpen = false;
function openAiPanel() {
  aiPanelOpen = true;
  aiPanelListeners.forEach((listener) => listener(true));
}
function closeAiPanel() {
  aiPanelOpen = false;
  aiPanelListeners.forEach((listener) => listener(false));
}

function AiHeaderBadge({ badge }) {
  const shown = badge || AI_BADGES.idle;
  const tone = { "--ai-hex": shown.hex, "--ai-rgb": shown.rgb, "--ai-glow": shown.glow };
  return h(
    "button",
    { type: "button", className: cx("ai-header-badge", shown.idle && "ai-header-badge--idle", (shown === AI_BADGES.pause || shown === AI_BADGES.critical) && "ai-header-badge--alarm"), title: shown.title + " • " + tx("tap for the details"), "aria-label": tx("AI monitoring") + ": " + shown.title, style: tone, "data-ai-badge": shown.idle ? "idle" : "on", onClick: openAiPanel },
    h("span", { className: "ai-header-badge__dot" }),
    h("span", { className: "ai-header-badge__label" }, "AI"),
  );
}

/* ---------------------------------------------------------------------------
   Card
   ------------------------------------------------------------------------- */
const DETECTOR_PILLS = { waiting: "oui-badge", warming: "oui-badge oui-badge--warn", active: "oui-badge oui-badge--ok" };

function MonitorTile({ label, children, foot, name }) {
  return h(
    "div",
    { className: "oui-tile monitor-tile", "data-tile": name },
    h("div", { className: "oui-caption" }, label),
    h("div", { className: "ai-metric", title: typeof children === "string" ? children : undefined }, children),
    foot && h("div", { className: "monitor-tile__foot" }, foot),
  );
}

const LOCAL_VIEW_NAMES = { whole: tx("whole picture"), bed: tx("the bed"), part: tx("on the part"), change: tx("where it changed") };

/** 1.124: the local model's score of the camera's picture now: to see whether it recognises a defect put in front of it. */
function LocalTry() {
  const [state, setState] = useState({ phase: "idle" });
  const run = async () => {
    setState({ phase: "busy" });
    const reply = await backendPost("/api/local_model", { test: true });
    setState(reply.ok ? { phase: "ok", data: reply.data } : { phase: "error", message: reply.message });
  };
  let result = null;
  if (state.phase === "ok") {
    const { score, views, doubt, sure } = state.data;
    const verdict = score >= sure ? tx("sure there is a failure") : score >= doubt ? tx("in doubt") : tx("it sees no failure");
    const parts = Object.entries(views || {}).map(([name, value]) => (LOCAL_VIEW_NAMES[name] || name) + " " + decimalText(value) + "%");
    result = h(
      "p",
      { className: cx("oui-caption monitor-try__result", score >= sure ? "is-sure" : score >= doubt && "is-doubt"), "data-local-try": score },
      h("strong", null, decimalText(score) + "%"),
      " · " + verdict + (parts.length > 1 ? " (" + parts.join(", ") + ")" : ""),
      state.data.known && h("span", { "data-try-known": "" }, " · " + (state.data.known.source === "person" ? tx("a scene you marked as a false alarm: not counted") : tx("a scene the online AI found fine: not counted"))),
    );
  } else if (state.phase === "error") result = h("p", { className: "oui-caption monitor-try__result is-error", role: "alert" }, state.message || tx("the KlippEye service does not answer"));
  return h(
    "div",
    { className: "monitor-try" },
    h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-local-test": "", disabled: state.phase === "busy", onClick: run }, h(Icons.Camera, { size: 16 }), state.phase === "busy" ? tx("Looking…") : tx("Try the local model now")),
    result,
  );
}

/** Banner for a verdict that recommends stopping or pausing. */
function VerdictAlert({ latest }) {
  const action = aiAction(latest.verdict.action);
  const proposed = aiAction(latest.verdict.original_action);
  if (action === "CONTINUE" && proposed && proposed !== "CONTINUE") {
    // the AI wanted to stop the print, the minimum confidence made it "continue": said, not hidden behind a green verdict
    return h(
      "div",
      { className: "ai-alert ai-alert--warn", "data-under": "1" },
      h("div", { className: "flex items-center justify-between gap-2" }, h("span", { className: "ai-alert__title" }, tx("{action} proposed, under the threshold", { action: aiActionLabel(proposed) })), h("span", { className: "oui-caption" }, latest.timestamp || "")),
      h("div", { className: "ai-alert__text" }, latest.verdict.summary || ""),
    );
  }
  if (!action || action === "CONTINUE") return h("div", { className: "ai-alert hidden" });
  return h(
    "div",
    { className: cx("ai-alert", action === "CANCEL" ? "ai-alert--danger" : "ai-alert--warn") },
    h("div", { className: "flex items-center justify-between gap-2" }, h("span", { className: "ai-alert__title" }, tx("Suggested action: ") + aiActionLabel(action)), h("span", { className: "oui-caption" }, latest.timestamp || "")),
    h("div", { className: "ai-alert__text" }, latest.verdict.summary || ""),
  );
}

function AiMonitorCard({ monitor, bare }) {
  const { detector, latest } = monitor;
  const resultRef = useRef(null);
  const shownVerdict = useRef(latest && JSON.stringify(latest.verdict));

  // A new verdict that arrives while the card is open is scrolled into view
  // (the one found at page load is not: the page stays where it is).
  useEffect(() => {
    const serialized = latest && JSON.stringify(latest.verdict);
    if (serialized && serialized !== shownVerdict.current && !latest.initial && resultRef.current) resultRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
    shownVerdict.current = serialized;
  }, [latest]);

  const verdictText = latest ? latest.verdict.analysis || JSON.stringify(latest.verdict) : "";
  return h(
    bare ? "div" : Card,
    bare ? { className: "ai-panel__card" } : null,
    !bare &&
      h(
        "div",
        { className: "ai-card-head" },
        h(SectionTitle, null, tx("Automatic AI monitoring")),
      ),
    h(
      "div",
      { className: cx(DETECTOR_PILLS[detector.pill.tone], "ai-status") },
      detector.dot !== "idle" && h("span", { className: cx("oui-dot", detector.dot === "active" && "ai-dot--pulse") }),
      detector.pill.text,
    ),
    h(
      "div",
      { className: "monitor-grid" },
      h(MonitorTile, { label: tx("Status"), name: "status" }, detector.state),
      h(MonitorTile, { label: tx("Checks"), name: "checks" }, detector.checks),
      h(
        MonitorTile,
        { label: tx("Local model"), name: "local", foot: detector.local && detector.local.peak ? tx("highest: {score}%", { score: decimalText(detector.local.peak) }) : detector.local ? tx("rates every picture") : null },
        detector.local ? (detector.local.score === null ? "—" : decimalText(detector.local.score) + "%") : detector.localMissing ? tx("none") : tx("off"),
      ),
      h(
        MonitorTile,
        { label: tx("Changes (OpenCV)"), name: "opencv", foot: detector.peak ? tx("highest: {score}%", { score: decimalText(detector.peak) }) : tx("counts what appears and stays") },
        detector.score,
      ),
    ),
    detector.boost && h("p", { className: "oui-caption", "data-boost": "" }, tx("The local model has a doubt: OpenCV raises an alarm sooner for a minute.")),
    detector.local &&
      detector.local.known &&
      h(
        "p",
        { className: "oui-caption", "data-known": detector.local.known.source },
        detector.local.known.source === "person"
          ? tx("The local model recognises a scene you marked as a false alarm: it does not count it.")
          : tx("The local model recognises a scene the online AI found fine: it does not count it."),
      ),
    detector.purge > 0 && h("p", { className: "oui-caption", "data-purge": "" }, tx("Purge recognised on the bed: the local model and OpenCV ignore it.")),
    detector.local && h(LocalTry),
    latest ? h(VerdictAlert, { latest }) : h("div", { className: "ai-alert hidden" }),
    latest && alarmPhoto(latest) && h(ZoomablePhoto, { src: alarmPhoto(latest), title: tx("What the AI monitor saw") + (latest.timestamp ? " • " + latest.timestamp : ""), className: "ai-panel__photo" }),
    isAlarm(latest) && latest.answer && h("p", { className: "oui-caption", "data-ai-answered": latest.answer }, AI_ANSWER_TEXT[latest.answer]),
    !latest && h("p", { className: "oui-caption ai-panel__empty" }, tx("No alarm in this print.")),
    h("div", { ref: resultRef, className: cx("ai-result", !latest && "hidden") }, latest && h(PrintAnalysis, { text: verdictText, progress: latest.progress, detector })),
  );
}

/* ---------------------------------------------------------------------------
   The alarm, with the person's answer (1.25)
   ------------------------------------------------------------------------- */
const AI_ANSWERS = [
  { id: "right", label: tx("Real problem"), detail: tx("The AI was right") },
  { id: "false", label: tx("False alarm"), detail: tx("The print is fine") },
  { id: "ignore", label: tx("Ignore"), detail: tx("Not a failure, but nothing to stop for") },
];
const AI_ANSWER_TEXT = {
  right: tx("You said it is a real problem: pause or cancel the print if needed."),
  false: tx("Marked as a false alarm: it helps measure the monitor. The badge is green until the next alarm."),
  ignore: tx("Ignored: the badge is green until the next alarm."),
};

const alarmPhoto = (latest) => (latest && latest.image ? "/api/print/alerts/image/" + latest.image : "");

/** In the print card: what the AI saw, and three buttons. Gone once answered "false" or "ignore". */
function AiAlarmQuestion({ monitor }) {
  const latest = monitor && monitor.latest;
  const [busy, setBusy] = useState(false);
  if (!isAlarm(latest) || latest.answer === "false" || latest.answer === "ignore") return null;
  const action = recommendedAction(latest.verdict);
  const answered = latest.answer === "right";
  const send = async (value) => {
    setBusy(true);
    await monitor.answer(value);
    setBusy(false);
  };
  return h(
    "div",
    { className: cx("ai-question", action === "CANCEL" ? "ai-question--danger" : "ai-question--warn"), role: "alert", "data-ai-question": answered ? "answered" : "open" },
    h(
      "div",
      { className: "ai-question__head" },
      alarmPhoto(latest) && h(ZoomablePhoto, { src: alarmPhoto(latest), title: tx("What the AI monitor saw") + (latest.timestamp ? " • " + latest.timestamp : ""), className: "ai-question__photo" }),
      h(
        "div",
        { className: "ai-question__text" },
        h("div", { className: "ai-question__title" }, tx("The AI monitor saw a problem") + " • " + aiActionLabel(action)),
        h("div", { className: "ai-question__summary" }, latest.verdict.summary || ""),
      ),
    ),
    answered
      ? h("p", { className: "ai-question__done" }, AI_ANSWER_TEXT.right)
      : h(
          React.Fragment,
          null,
          h("div", { className: "ai-question__ask" }, tx("Is it a real problem?")),
          h(
            "div",
            { className: "ai-question__buttons" },
            AI_ANSWERS.map((one) => h("button", { key: one.id, type: "button", className: cx("oui-btn oui-btn--sm", one.id === "right" && "oui-btn--danger-soft"), disabled: busy, title: one.detail, "data-ai-answer": one.id, onClick: () => send(one.id) }, one.label)),
          ),
        ),
  );
}

/** The AI monitoring panel, opened by the badge in the header (it was a card of the Config page before 1.25). */
function AiPanelLayer({ monitor, onSettings }) {
  const [open, setOpen] = useState(aiPanelOpen);
  useEffect(() => {
    aiPanelListeners.add(setOpen);
    return () => aiPanelListeners.delete(setOpen);
  }, []);
  useBackHandler(() => {
    closeAiPanel();
    return true;
  }, open);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => event.key === "Escape" && !document.querySelector(".photo-viewer") && closeAiPanel();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  return h(
    Presence,
    null,
    open &&
      h(
        "div",
        { className: "help-overlay ai-panel-overlay", onClick: (event) => event.target === event.currentTarget && closeAiPanel() },
        h(
          "div",
          { className: "help-sheet ai-panel", role: "dialog", "aria-modal": "true", "aria-label": tx("AI monitoring"), "data-ai-panel": "1" },
          h(
            "div",
            { className: "help-sheet__head" },
            h("div", { className: "help-sheet__title" }, tx("AI monitoring")),
            h("button", { type: "button", className: "header-btn drawer__btn", "aria-label": tx("AI monitor settings"), title: tx("AI monitor settings"), "data-ai-settings": "1", onClick: () => (closeAiPanel(), onSettings()) }, h(Icons.Sliders)),
            h("button", { type: "button", className: "header-btn drawer__btn", "aria-label": tx("Close"), onClick: closeAiPanel }, h(Icons.Close)),
          ),
          h("div", { className: "help-sheet__body" }, h(AiMonitorCard, { monitor, bare: true })),
        ),
      ),
  );
}

/* ---------------------------------------------------------------------------
   The strip under the camera on Home (1.163.0): the monitor's state, the local model's last score against its
   doubt / sure levels, the last verdict of the online AI. A tap opens the AI monitor panel.
   ------------------------------------------------------------------------- */
const AI_STRIP_TEXTS = () => ({
  off: { label: tx("AI monitor off"), detail: tx("Switched off in the settings"), tone: "idle" },
  blind: { label: tx("Cannot see the print"), detail: "", tone: "warn" },
  paused: { label: tx("Paused"), detail: tx("The monitor rests until the print goes on"), tone: "idle" },
  waiting: { label: tx("Waiting for a print"), detail: "", tone: "idle" },
  watching: { label: tx("Watching"), detail: "", tone: "ok" },
});
const DEFAULT_LOCAL_LEVELS = { doubt: 35, sure: 80 };

function AiStrip({ monitor }) {
  const { detector, latest } = monitor;
  const text = AI_STRIP_TEXTS()[detector.kind] || AI_STRIP_TEXTS().waiting;
  const local = detector.local;
  const levels = useBackendJson("/api/local_model", Boolean(local), 60000);
  const doubt = (levels.data && levels.data.levels && Number(levels.data.levels.doubt)) || DEFAULT_LOCAL_LEVELS.doubt;
  const sure = (levels.data && levels.data.levels && Number(levels.data.levels.sure)) || DEFAULT_LOCAL_LEVELS.sure;
  const score = local && local.score !== null ? clamp(local.score, 0, 100) : null;
  const level = score === null ? "" : score >= sure ? "danger" : score >= doubt ? "warn" : "ok";
  const showScore = Boolean(local) && (detector.kind === "watching" || detector.kind === "paused");
  const action = latest && latest.verdict ? recommendedAction(latest.verdict) : "";
  const detail = detector.kind === "blind" ? detectorStatusText(detector.realReason || "") : text.detail;
  return h(
    "button",
    { type: "button", className: "oui-tile home-ai home-ai--" + text.tone, "data-ai-strip": detector.kind, "aria-label": tx("AI monitoring") + ": " + text.label, onClick: openAiPanel },
    h(
      "span",
      { className: "home-ai__top" },
      h("span", { className: cx("oui-dot home-ai__dot", detector.kind === "watching" && "ai-dot--pulse") }),
      h("span", { className: "home-ai__state" }, text.label),
      action && h("span", { className: cx("oui-badge", "oui-badge--" + (ACTION_TONES[action] || "ok")), "data-ai-strip-verdict": action }, tx("Online AI") + ": " + aiActionLabel(action)),
      h(Icons.Chevron, { size: 16 }),
    ),
    detail && h("span", { className: "oui-caption home-ai__detail" }, detail),
    showScore &&
      h(
        "span",
        { className: "home-ai__score", "data-ai-strip-score": score === null ? "" : Math.round(score) },
        h("span", { className: "oui-caption home-ai__caption" }, tx("Local model") + " " + (score === null ? "—" : decimalText(score) + "%")),
        h(
          "span",
          { className: "home-ai__bar", role: "img", "aria-label": tx("Local model") + " " + (score === null ? "—" : decimalText(score) + "%") },
          score !== null && h("span", { className: "home-ai__fill home-ai__fill--" + level, style: { width: score + "%" } }),
          h("i", { className: "home-ai__mark", "data-mark": "doubt", style: { left: doubt + "%" } }),
          h("i", { className: "home-ai__mark", "data-mark": "sure", style: { left: sure + "%" } }),
        ),
      ),
  );
}
