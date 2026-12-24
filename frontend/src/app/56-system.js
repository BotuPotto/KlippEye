/* ============================================================================
   56 · SYSTEM PAGE
   Raspberry Pi load and memory, the MCU firmware versions and Moonraker's
   software updates (with confirmation, live progress and rollback).

   The update dialog belongs to the App, not to the page: an update keeps
   running (and the page reloads when it ends) even if the user switches tab.

   KlippEye's own update (the component "klippeye", see app/59b-software-settings.js) is special: Moonraker restarts the backend
   that serves this page, so the answer to the request is cut off and the page cannot ask anything for a few seconds.
   That is expected, not a failure: the dialog waits for the backend to come back (app/17-backend.js), checks what became of
   the update and only then reloads the page.
   ========================================================================== */

const UPDATE_POLL_MS = 1500;
const UPDATE_POLL_LIMIT_MS = 60000;
const UPDATE_RELOAD_DELAY_MS = 3000;
const ROLLBACK_RELOAD_DELAY_MS = 2000;
const BACKEND_RELOAD_DELAY_MS = 1500;
const UPDATE_REFRESH_DELAY_MS = 1500;
const WS_CONNECT_TIMEOUT_MS = 4000;
const WS_CALL_TIMEOUT_MS = 12000;
const WS_RETRY_AFTER_MS = 60000;
/** The system page asks Moonraker for more than the live pollers do (update status can be slow). */
const SYSTEM_READ_TIMEOUT_MS = 15000;
const SYSTEM_STATS_POLL_MS = 5000;

/* ---------------------------------------------------------------------------
   Moonraker access
   ------------------------------------------------------------------------- */

const packagesText = (count) => (count === 1 ? tx("1 package") : tx("{count} packages", { count }));

/** Moonraker's `result` (or the whole body) as { data }; a request that fails says why: { error, status }. */
async function readResult(url, options) {
  let status = 0;
  try {
    const response = await fetchFresh(url, { timeout: SYSTEM_READ_TIMEOUT_MS, ...options });
    status = response.status;
    if (!response.ok && status < 502) return { error: await responseError(response), status };
    if (response.ok) {
      const json = await response.json();
      return { data: json.result !== undefined ? json.result : json };
    }
  } catch (error) {}
  return { error: tx("Moonraker does not answer: try again shortly."), status };
}

/** `data` alone; null when the request fails. */
const fetchResult = async (url, options) => (await readResult(url, options)).data || null;

async function loadMcuStatus() {
  try {
    const list = await fetchResult("/printer/objects/list");
    const objects = (list && list.objects) || list || [];
    const names = objects.filter((name) => name.startsWith("mcu"));
    if (names.length === 0) return null;
    const body = { objects: Object.fromEntries(names.map((name) => [name, null])) };
    const query = await fetchResult("/printer/objects/query", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) });
    return (query && query.status) || (query && query.result && query.result.status) || query;
  } catch (error) {
    return null;
  }
}

async function loadSystemInfo() {
  const [system, proc, printer, updates] = await Promise.all([
    readResult("/machine/system_info"),
    fetchResult("/machine/proc_stats"),
    fetchResult("/printer/info"),
    readResult("/machine/update/status"),
  ]);
  const mcus = await loadMcuStatus();
  const info = system.data && system.data.system_info ? system.data.system_info : system.data;
  return { system: info, proc, printer, updates: updates.data, mcus, failed: { system, updates } };
}

/**
 * JSON-RPC over Moonraker's websocket, used for the update commands (their
 * progress arrives as notifications). Connects on first use.
 */
const updateSocket = {
  socket: null,
  nextId: 1,
  onProgress: noop, // (message) => void
  onRefreshed: noop, // () => void

  failedAt: 0, // when the websocket last failed to open: the backend that serves this page has none, so it is not asked again at once

  connect() {
    return new Promise((resolve, reject) => {
      if (this.socket && this.socket.readyState === 1) return resolve(this.socket);
      if (this.failedAt && Date.now() - this.failedAt < WS_RETRY_AFTER_MS) return reject(new Error("WS unavailable"));
      const protocol = location.protocol === "https:" ? "wss:" : "ws:";
      const socket = new WebSocket(protocol + "//" + location.host + "/websocket");
      let opened = false;
      socket.onopen = () => {
        opened = true;
        this.socket = socket;
        resolve(socket);
      };
      socket.onerror = (event) => {
        if (!opened) {
          this.failedAt = Date.now();
          reject(event);
        }
      };
      socket.onclose = () => {
        this.socket = null;
      };
      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.method === "notify_update_response") this.onProgress(data.params.message || JSON.stringify(data.params).substring(0, 150));
          if (data.method === "notify_update_refreshed") this.onRefreshed();
        } catch (error) {}
      };
      setTimeout(() => {
        if (opened) return;
        this.failedAt = Date.now();
        try {
          socket.close();
        } catch (error) {}
        reject(new Error("WS timeout"));
      }, WS_CONNECT_TIMEOUT_MS);
    });
  },

  async call(method, params = {}) {
    const socket = await this.connect();
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const onMessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.id !== id) return;
          socket.removeEventListener("message", onMessage);
          if (data.error) reject(new Error(data.error.message));
          else resolve(data.result);
        } catch (error) {}
      };
      socket.addEventListener("message", onMessage);
      socket.send(JSON.stringify({ jsonrpc: "2.0", method, params, id }));
      setTimeout(() => {
        socket.removeEventListener("message", onMessage);
        reject(new Error("WS call timeout"));
      }, WS_CALL_TIMEOUT_MS);
    });
  },
};

/** POST (JSON body unless `body` is null) and return the parsed reply; throws Moonraker's message on HTTP errors. */
async function postOrThrow(url, body) {
  const options = { method: "POST" };
  if (body !== null) Object.assign(options, { headers: JSON_HEADERS, body: JSON.stringify(body) });
  const response = await fetch(url, options);
  const text = await response.text();
  let json;
  try {
    json = JSON.parse(text);
  } catch (error) {
    json = { result: text };
  }
  if (!response.ok) throw new Error(moonrakerError(json) || text || "HTTP " + response.status);
  return json;
}

/** The connection dropped (fetch fails with a TypeError): what happens when the backend restarts under the request. */
const isCutConnection = (error) => error instanceof TypeError || /failed to fetch|networkerror|load failed|network request failed/i.test(String((error && error.message) || ""));

/** Errors that mean "try again later" rather than "this endpoint doesn't exist". */
// 1.201.2: Moonraker's own words: any error with «print» in it (the folder printer_data) is not a running print
const BUSY_WORDS = /Klippy is printing|currently updating|server is busy/i;
const isBusyError = (error) => BUSY_WORDS.test(error.message);

/** Upgrades `name` (everything when omitted): websocket first, then plain HTTP. */
async function startUpgrade(name) {
  try {
    return await updateSocket.call("machine.update.upgrade", name ? { name } : {});
  } catch (error) {
    // 1.153.0: Moonraker answers the call only when it has finished: no answer in time is an update still running, not a refusal
    if (error.message === "WS call timeout") return { timedOut: true };
  }
  const attempts = [{ url: "/machine/update/upgrade", body: name ? { name } : {} }];
  if (!name) attempts.push({ url: "/machine/update/full", body: null });
  let lastError = null;
  for (const attempt of attempts) {
    try {
      return await postOrThrow(attempt.url, attempt.body);
    } catch (error) {
      if (isBusyError(error) || isCutConnection(error)) throw error; // a cut connection is not tried again: the update may be under way
      lastError = error;
    }
  }
  throw lastError || new Error(tx("All the methods failed"));
}

async function rollbackComponent(name) {
  try {
    await updateSocket.call("machine.update.rollback", { name });
  } catch (error) {
    await postOrThrow("/machine/update/rollback", { name });
  }
}

/** Puts the files of a component back as they should be: a soft recovery first, a new copy from the repository when that is not enough. */
async function recoverComponent(name, hard) {
  return postOrThrow("/machine/update/recover", { name, hard: Boolean(hard) });
}

/** What Moonraker says of the KlippEye repository now (null when it cannot be read). */
async function readProgramEntry() {
  const status = await fetchResult("/machine/update/status");
  return status ? programEntry(status.version_info) : null;
}

async function refreshUpdateStatus() {
  try {
    await updateSocket.call("machine.update.refresh", {});
  } catch (error) {
    try {
      await postOrThrow("/machine/update/refresh", {});
    } catch (innerError) {}
  }
}

/* ---------------------------------------------------------------------------
   Interpreting the data
   ------------------------------------------------------------------------- */
const shortHash = (hash) => (hash ? hash.substring(0, 7) : "-");

/** One entry of Moonraker's update status, ready to display. */
function describeComponent(key, info) {
  const isSystem = info.configured_type === "system" || key === "system";
  const current = isSystem ? (info.package_count != null ? tx("{count} pkg", { count: info.package_count }) : tx("system")) : info.version || shortHash(info.current_hash);
  const remote = isSystem ? "" : info.remote_version || shortHash(info.remote_hash);
  const behind = info.commits_behind ? info.commits_behind.length : 0;
  const hasUpdate = isSystem ? info.package_count > 0 : (current !== remote && remote && remote !== "-" && remote !== "system") || behind > 0 || (info.package_count && info.package_count > 0);
  let badge = { tone: "ok", text: tx("Up to date") };
  if (info.corrupt) badge = { tone: "error", text: tx("Corrupt") };
  else if (!isSystem && info.is_valid === false) badge = { tone: "error", text: tx("Invalid") };
  else if (hasUpdate) badge = { tone: "update", text: isSystem ? (info.package_count === 1 ? tx("1 update") : tx("{count} updates", { count: info.package_count })) : txc("noun", "Update") };
  return {
    key,
    raw: info,
    isSystem,
    name: key === PROGRAM_COMPONENT ? tx("KlippEye (service, dashboard, notifications)") : info.name || key,
    current,
    remote,
    behind,
    hasUpdate: !!hasUpdate,
    badge,
    packageSummary: isSystem && info.package_list ? info.package_list.slice(0, 2).join(", ") : "",
    packageList: info.package_list ? info.package_list.slice(0, 5).join(", ") : "",
    packageCount: info.package_count || 0,
    canRollback: !!info.rollback_version && !isSystem,
    rollbackVersion: info.rollback_version || "",
    // 1.198.0: why Moonraker refuses to update it (warnings) or would rather not (anomalies), in Moonraker's words
    notes: [].concat(info.warnings || [], info.anomalies || []).filter((note) => typeof note === "string" && note.trim()),
  };
}

function describeUpdates(updates) {
  const components = Object.entries((updates && updates.version_info) || {})
    .filter(([, info]) => info && typeof info === "object")
    .map(([key, info]) => describeComponent(key, info));
  return { components, availableCount: components.filter((component) => component.hasUpdate).length, busy: !!(updates && updates.busy) };
}

/**
 * Components named by "Update all". Decided on versions and pending
 * commits/packages only, so it can differ from the per-row "Update" badge.
 */
function fullUpdateTargets(updates) {
  return Object.entries((updates && updates.version_info) || {})
    .filter(([, info]) => {
      const current = (info && info.version) || "";
      const remote = (info && info.remote_version) || "";
      return (current !== remote && remote) || (info && info.commits_behind && info.commits_behind.length > 0) || (info && info.package_count > 0);
    })
    .map(([key]) => key);
}

const usageTone = (percent, warn, danger) => (percent > danger ? "danger" : percent > warn ? "warn" : "ok");

function describeHost(system, proc) {
  const cpu = (system && system.cpu_info) || {};
  const cpuUsage = proc && proc.system_cpu_usage;
  const cpuPercent = (typeof cpuUsage === "object" ? cpuUsage && cpuUsage.cpu : cpuUsage) || 0;
  const memory = (proc && proc.system_memory) || {};
  const memoryPercent = memory.total ? ((memory.used || 0) / memory.total) * 100 : 0;
  return {
    model: cpu.model || "PI",
    distribution: ((system && system.distribution) || {}).name || "",
    cpuPercent,
    cpuTemp: proc && proc.cpu_temp,
    cpuTone: usageTone(cpuPercent, 60, 85),
    memoryPercent,
    memoryTone: usageTone(memoryPercent, 70, 85),
    memoryText: memory.total ? formatNumber((memory.used || 0) / 1024, 0) + " / " + formatNumber(memory.total / 1024, 0) + " MiB" : "-",
  };
}

/* ---------------------------------------------------------------------------
   Update dialog: confirmation → progress → done
   ------------------------------------------------------------------------- */
const CLOSED_DIALOG = { open: false, mode: null, title: "", sub: "", info: null, log: null, progress: null, cancel: null, confirm: null };

const InfoBox = ({ className, children }) => h("div", { className: cx("oui-tile update-info", className) }, children);
const InfoValue = ({ wrap, children }) => h("div", { className: cx("update-info-value", wrap && "update-info-value--wrap") }, children);
const UpdateWorking = ({ text }) => h("div", { className: "update-working" }, h("div", { className: "dialog-spinner" }), h("div", { className: "update-working-text" }, text));
const ResultBox = ({ tone, title, text }) =>
  h("div", { className: cx("oui-tile update-result", tone === "ok" ? "oui-tile--ok update-result--ok" : "oui-tile--danger update-result--error") }, h("div", { className: "update-result-title" }, title), text && h("div", { className: "update-result-text" }, text));

/** The confirmation of KlippEye's own update: releases, what is coming, and what will happen to the backend. */
function ProgramUpdateInfo({ component }) {
  const version = useBackendVersion(true);
  const remote = useRemoteRelease(component.raw);
  const raw = component.raw || {};
  const behind = raw.commits_behind_count != null ? Number(raw.commits_behind_count) : component.behind;
  const current = version.state === "ok" ? version.info.release : "?";
  return h(
    InfoBox,
    { className: "update-info--program" },
    h(
      "div",
      { className: "update-info--versions" },
      h("div", null, h("div", { className: "update-info-label" }, tx("Installed")), h("div", { className: "update-version" }, current)),
      h("div", { className: "update-info-right" }, h("div", { className: "update-info-label" }, txc("release", "New")), h("div", { className: "update-version update-version--new" }, remote || (behind === 1 ? tx("1 change") : tx("{count} changes", { count: behind })))),
    ),
    h(CommitList, { commits: raw.commits_behind }),
    h("p", { className: "update-note" }, tx("Moonraker downloads the new files and restarts the KlippEye service: the page does not answer for a few seconds, then reloads by itself. Settings, AI key and notifications are not touched.")),
  );
}

/** What to ask the user before running an update / full update / rollback / recovery. */
function confirmationFor(kind, subject) {
  if (kind === "recover") {
    return {
      mode: "confirm-recover",
      confirmText: tx("Restore"),
      view: {
        title: tx("Restore the KlippEye files?"),
        sub: tx("Back to the official installed release"),
        info: h(
          InfoBox,
          null,
          h("p", { className: "update-note" }, tx("The program files on the Raspberry were changed by hand, so Moonraker does not update them. Restoring brings them back as they are on GitHub; then the KlippEye service restarts.")),
          h("p", { className: "update-note" }, tx("Settings, AI key and notifications live in another folder and are not touched.")),
        ),
      },
    };
  }
  if (kind === "update" && subject.key === PROGRAM_COMPONENT) {
    return { mode: "confirm-update", confirmText: tx("Update"), view: { title: tx("Update KlippEye?"), sub: tx("service, dashboard and notifications"), info: h(ProgramUpdateInfo, { component: subject }) } };
  }
  if (kind === "rollback" && subject.key === PROGRAM_COMPONENT) {
    return {
      mode: "confirm-rollback",
      confirmText: tx("Go back"),
      view: {
        title: tx("Go back to the previous release?"),
        sub: tx("Release ") + subject.rollbackVersion,
        info: h(InfoBox, null, h("p", { className: "update-note" }, tx("KlippEye goes back to how it was before the last update and the KlippEye service restarts. Settings do not change. To update again just press Update."))),
      },
    };
  }
  if (kind === "update-all") {
    return {
      mode: "confirm-full",
      confirmText: tx("Update all"),
      view: { title: tx("Update everything?"), sub: subject.length === 1 ? tx("1 component") : tx("{count} components", { count: subject.length }), info: h(InfoBox, null, h(InfoValue, null, subject.join(", "))) },
    };
  }
  if (kind === "rollback") {
    return {
      mode: "confirm-rollback",
      confirmText: tx("Go back"),
      view: {
        title: tx("Go back to the previous version of {name}?", { name: subject.key }),
        sub: tx("Restore ") + subject.rollbackVersion.substring(0, 7),
        info: h(InfoBox, null, h(InfoValue, null, tx("Rollback to: ") + subject.rollbackVersion)),
      },
    };
  }
  if (subject.isSystem) {
    return {
      mode: "confirm-update",
      confirmText: tx("Update system"),
      view: {
        title: tx("Update the system?"),
        sub: subject.packageCount ? packagesText(subject.packageCount) : tx("OS update"),
        info: h(
          InfoBox,
          { className: "update-info--packages" },
          h("div", { className: "update-info-label" }, tx("Packages")),
          h(InfoValue, { wrap: true }, subject.packageList || tx("system")),
          h("div", { className: "update-info-count" }, packagesText(subject.packageCount)),
        ),
      },
    };
  }
  return {
    mode: "confirm-update",
    confirmText: tx("Update"),
    view: {
      title: tx("Update {name}?", { name: subject.key }),
      sub: subject.current + " -> " + subject.remote + " " + (subject.behind ? "• " + tx("{count} behind", { count: subject.behind }) : ""),
      info: h(
        InfoBox,
        { className: "update-info--versions" },
        h("div", null, h("div", { className: "update-info-label" }, tx("Current")), h("div", { className: "update-version" }, subject.current)),
        h("div", { className: "update-info-right" }, h("div", { className: "update-info-label" }, txc("release", "New")), h("div", { className: "update-version update-version--new" }, subject.remote)),
      ),
    },
  };
}

/** Moonraker's refusals in plain Italian (the original text stays in the log). */
function friendlyUpdateError(message) {
  const text = String(message || "");
  if (BUSY_WORDS.test(text)) return tx("A print (or another update) is running: try again when it has finished. ({error})", { error: text });
  if (/not valid|repo not valid|dirty/i.test(text)) return tx("The program files on the Raspberry are not in order (changed by hand?). Settings → Updates has the button «Restore the program files». ({error})", { error: text });
  return text;
}

/** State machine of the update dialog; call once, in the App. */
function useUpdateDialog() {
  const [dialog, setDialog] = useState(CLOSED_DIALOG);
  const target = useRef({ name: null, full: false, ownProgram: false });
  const pollTimer = useRef(null); // the function that stops the update's watch (startPolling), or null
  const stopWatching = () => {
    if (pollTimer.current) pollTimer.current();
    pollTimer.current = null;
  };

  const patch = (changes) => setDialog((previous) => ({ ...previous, ...changes }));
  const log = (message) => setDialog((previous) => ({ ...previous, log: [...(previous.log || []), "[" + localTimeString() + "] " + message] }));
  const progress = (percent, text) => patch({ progress: percent, ...(text ? { sub: text } : {}) });
  const close = () => {
    stopWatching();
    setDialog(CLOSED_DIALOG);
  };

  useEffect(() => {
    updateSocket.onProgress = log;
    return () => {
      updateSocket.onProgress = noop;
      stopWatching();
    };
  }, []);

  // The bar starts empty. (The original asked for 10 % / 20 % as a unit-less number, which the browser
  // ignores, so it never showed that initial fill: the first real value is the one set by progress().)
  const startProgress = (title, sub, working) =>
    setDialog({ ...CLOSED_DIALOG, open: true, mode: "progress", title, sub, info: h(UpdateWorking, { text: working }), log: [], progress: 0 });
  const showDone = (info) => patch({ mode: "progress-done", info, cancel: null, confirm: { text: tx("Reload") } });
  const backendLost = () =>
    showFailure(
      backendInstance
        ? tx("The KlippEye service did not come back within two and a half minutes. On the Raspberry:  klippeye --instance {name} restart  (and  klippeye --instance {name} log  to see why).", { name: backendInstance })
        : tx("The KlippEye service did not come back within two and a half minutes. On the Raspberry:  klippeye restart  (and  klippeye log  to see why)."),
    );
  function showFailure(message) {
    patch({ cancel: { text: tx("Close") }, confirm: null, info: h(ResultBox, { tone: "error", title: tx("Failed"), text: message }) });
  }

  /** Polls Moonraker until the update stops being busy, then reloads the page. */
  const watchUpdate = () => {
    let percent = 35;
    const startedAt = Date.now();
    let first = true; // startPolling reads at once: the update has not been seen busy yet, so the first run waits
    pollTimer.current = startPolling(async () => {
      if (first) return void (first = false);
      const status = await fetchResult("/machine/update/status");
      // the limit counts after a read: a phone that slept through the update (no polling while hidden) still sees it finished
      if ((!status || status.busy) && Date.now() - startedAt > UPDATE_POLL_LIMIT_MS) {
        stopWatching();
        patch({ cancel: { text: tx("Close") } }); // still running: let the user leave the dialog
        return;
      }
      if (!status) return;
      if (status.busy) {
        percent = Math.min(90, percent + 2);
        return progress(percent, tx("Busy..."));
      }
      stopWatching();
      progress(100, tx("Completed!"));
      log(tx("Completed!"));
      showDone(h(ResultBox, { tone: "ok", title: tx("Update completed"), text: tx("Restarting the services...") }));
      setTimeout(reloadPage, UPDATE_RELOAD_DELAY_MS);
    }, UPDATE_POLL_MS);
  };

  /**
   * The backend is about to restart (or has): wait for it to come back, check with `verify()` what became of the work, and
   * reload the page. If Moonraker did the work but did not restart the backend, restart it here: the new files must run.
   */
  const finishAfterBackendRestart = async (before, doneTitle, verify) => {
    progress(40, tx("The KlippEye service is restarting..."));
    patch({ info: h(UpdateWorking, { text: tx("The KlippEye service is restarting: the page reconnects by itself...") }) });
    let result = await waitForBackend(before, (seconds) => progress(Math.min(92, 40 + seconds), tx("Waiting for the KlippEye service... ") + seconds + " s"), verify);
    if (result.ok && result.restarted === false) {
      log(tx("The KlippEye service did not restart by itself: restarting it."));
      const again = await readBackendVersion();
      try {
        // 1.175.0: a second printer's KlippEye runs as klippeye-NAME (install.sh --instance)
        await moonraker.serviceAction("restart", (again.state === "ok" && again.info.service) || PROGRAM_COMPONENT);
      } catch (error) {} // the connection is cut as the backend goes down: expected
      result = await waitForBackend(again, (seconds) => progress(Math.min(95, 60 + seconds), tx("Waiting for the KlippEye service... ") + seconds + " s"));
    }
    if (!result.ok) {
      progress(100, tx("The KlippEye service did not come back"));
      log(tx("The KlippEye service no longer answers."));
      return backendLost();
    }
    log(tx("The KlippEye service is back (release {release}).", { release: result.info.release }));
    const outcome = await verify();
    if (outcome !== true) {
      progress(100, tx("Not completed"));
      log(tx("Result: {outcome}", { outcome }));
      return showFailure(outcome);
    }
    progress(100, tx("Completed!"));
    log(tx("Completed!"));
    showDone(h(ResultBox, { tone: "ok", title: doneTitle, text: pageHolds.size ? heldWords() : tx("Release {release}: reloading the page...", { release: result.info.release }) }));
    return setTimeout(reloadPage, BACKEND_RELOAD_DELAY_MS);
  };

  const runUpdate = async (name, full, ownProgram) => {
    startProgress(full ? tx("Full update") : name === PROGRAM_COMPONENT ? tx("Updating KlippEye") : tx("Updating {name}", { name }), tx("Starting..."), tx("Preparing..."));
    log(tx("Starting upgrade ") + (name || "FULL"));
    const before = ownProgram ? await readBackendVersion() : null;
    const verify = async () => {
      const entry = await readProgramEntry();
      if (!entry) return true; // Moonraker did not answer: the backend is back, which is what could be checked
      return Number(entry.commits_behind_count) > 0 ? tx("The KlippEye service is back but the update does not look completed: on the Raspberry,  klippeye log  tells why.") : true;
    };
    try {
      progress(20, tx("Connecting..."));
      const result = await startUpgrade(name);
      progress(30, tx("Started - running..."));
      log(tx("Started: ") + JSON.stringify(result).substring(0, 200));
      if (ownProgram) return finishAfterBackendRestart(before, tx("Update completed"), verify);
      return watchUpdate();
    } catch (error) {
      if (ownProgram && isCutConnection(error)) return finishAfterBackendRestart(before, tx("Update completed"), verify);
      progress(100, tx("Error"));
      log(tx("ERROR: ") + error.message);
      return showFailure(friendlyUpdateError(error.message));
    }
  };

  const runRollback = async (name) => {
    const ownProgram = name === PROGRAM_COMPONENT;
    startProgress(ownProgram ? tx("Previous release of KlippEye") : tx("Previous version of {name}", { name }), tx("Restoring..."), tx("Going back…"));
    log(tx("Back to the previous version: {name}", { name }));
    const before = ownProgram ? await readBackendVersion() : null;
    try {
      await rollbackComponent(name);
      log(tx("Done") + " ✓");
      if (ownProgram) return finishAfterBackendRestart(before, tx("Previous release restored"), async () => true);
      progress(100, tx("Finished"));
      showDone(null);
      return setTimeout(reloadPage, ROLLBACK_RELOAD_DELAY_MS);
    } catch (error) {
      if (ownProgram && isCutConnection(error)) return finishAfterBackendRestart(before, tx("Previous release restored"), async () => true);
      log(tx("Failure: ") + error.message);
      return showFailure(friendlyUpdateError(error.message));
    }
  };

  const runRecover = async (name) => {
    startProgress(tx("Restoring the KlippEye files"), tx("Restoring..."), tx("Restoring..."));
    log(tx("Restoring ") + name);
    const before = await readBackendVersion();
    const verify = async () => {
      const entry = await readProgramEntry();
      return !entry || (entry.is_valid !== false && !entry.is_dirty && !entry.corrupt) ? true : tx("The KlippEye service is back but Moonraker still marks the program as not in order: try «Restore the program files» again, or on the Raspberry run  klippeye update --force .");
    };
    const attempt = async (hard) => {
      try {
        await recoverComponent(name, hard);
        return null;
      } catch (error) {
        return error;
      }
    };
    let error = await attempt(false);
    if (error && !isCutConnection(error)) {
      log(tx("The simple restore was not enough ({error}): downloading the program again from GitHub.", { error: error.message }));
      error = await attempt(true);
    }
    if (error && !isCutConnection(error)) {
      log(tx("Failure: ") + error.message);
      return showFailure(friendlyUpdateError(error.message));
    }
    return finishAfterBackendRestart(before, tx("Files restored"), verify);
  };

  const ask = (kind, subject, name, full) => {
    const confirmation = confirmationFor(kind, subject);
    target.current = { name, full, ownProgram: full ? Array.isArray(subject) && subject.includes(PROGRAM_COMPONENT) : name === PROGRAM_COMPONENT };
    setDialog({ ...CLOSED_DIALOG, open: true, mode: confirmation.mode, ...confirmation.view, cancel: { text: tx("Cancel") }, confirm: { text: confirmation.confirmText } });
  };

  return {
    dialog,
    close,
    askUpdate: (component) => ask("update", component, component.key, false),
    askUpdateAll: (names) => ask("update-all", names, null, true),
    askRollback: (component) => ask("rollback", component, component.key, false),
    askRecover: (component) => ask("recover", component, component.key, false),
    confirm() {
      const { name, full, ownProgram } = target.current;
      if (dialog.mode === "confirm-update") runUpdate(name, full, ownProgram);
      else if (dialog.mode === "confirm-rollback") runRollback(name);
      else if (dialog.mode === "confirm-recover") runRecover(name);
      else if (dialog.mode === "confirm-full") runUpdate(null, true, ownProgram);
      else if (dialog.mode === "progress-done") {
        close();
        reloadPage();
      }
    },
    /** Tapping the backdrop closes the confirmation steps only (never a running update). */
    dismissOnBackdrop() {
      if (dialog.mode && dialog.mode.startsWith("confirm")) close();
    },
  };
}

function UpdateDialog({ controller }) {
  const { dialog } = controller;
  const logRef = useRef(null);
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [dialog.log]);
  if (!dialog.open) return null;
  return h(
    Layer,
    { className: "sheet-overlay", label: dialog.title, onClose: () => controller.dismissOnBackdrop() },
    h(
      "div",
      { className: "sheet-card sheet-card--column" },
      h(
        "div",
        { className: "sheet-header" },
        h("div", { className: "dialog-title" }, dialog.title),
        h("div", { className: "dialog-sub" }, dialog.sub),
        dialog.progress !== null && h("div", { className: cx("oui-progress dialog-progress", dialog.mode === "progress" && "oui-progress--live"), ...progressAria(dialog.progress, dialog.title) }, h("div", { className: "oui-progress__bar", style: progressStyle(dialog.progress) })),
      ),
      h(
        "div",
        { className: "sheet-body" },
        h("div", null, dialog.info),
        dialog.log &&
          h(
            "div",
            { className: "dialog-log-section" },
            h("div", { className: "oui-label mb-2" }, tx("Live log")),
            h("div", { className: "dialog-log oui-well", ref: logRef }, dialog.log.map((line, index) => h("div", { key: index, className: "dialog-log-line" }, line))),
          ),
      ),
      h(
        "div",
        { className: "sheet-footer" },
        dialog.cancel && h("button", { className: "oui-btn", onClick: controller.close }, dialog.cancel.text),
        dialog.confirm && h("button", { className: "oui-btn oui-btn--primary", onClick: controller.confirm }, dialog.confirm.text),
      ),
    ),
  );
}

/* ---------------------------------------------------------------------------
   Cards
   ------------------------------------------------------------------------- */
function SystemCard({ label, sublabel, actions, children }) {
  return h(
    Card,
    null,
    h(
      "div",
      { className: "sys-card-header" },
      h("div", { className: "min-w-0" }, h(SectionTitle, null, label), sublabel ? h("div", { className: "oui-caption sys-sublabel" }, sublabel) : null),
      actions,
    ),
    children,
  );
}
const LoadingCard = ({ label, text }) => h(Card, null, h(SectionTitle, null, label), h("div", { className: "oui-caption mt-2" }, text));

/** 1.201.14: a card that could not be read says why; `onRetry` is left out when asking again cannot help. */
const FailedCard = ({ label, text, onRetry }) =>
  h(Card, null, h(SectionTitle, null, label), h("div", { className: "oui-tile oui-tile--danger history-error", role: "alert" }, h("div", { className: "oui-notice" }, text), onRetry && h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-retry": "", onClick: onRetry }, tx("Retry"))));

function StatBox({ label, value, percent, tone, footnote }) {
  return h(
    "div",
    { className: "oui-tile stat-box" },
    h("div", { className: "oui-label" }, label),
    h("div", { className: "stat-box-value" }, value),
    h("div", { className: "oui-progress stat-bar", ...progressAria(percent, label) }, h("div", { className: cx("oui-progress__bar", tone !== "ok" && "oui-progress__bar--" + tone), style: progressStyle(percent) })),
    footnote && h("div", { className: "oui-caption stat-box-footnote" }, footnote),
  );
}

function HostCard({ data, onRefresh }) {
  if (!data.system) return h(FailedCard, { label: "Host", text: data.failed.system.error || tx("Moonraker does not answer: try again shortly."), onRetry: onRefresh });
  const host = describeHost(data.system, data.proc);
  return h(
    SystemCard,
    {
      label: "Host • " + host.model,
      sublabel: host.distribution,
      actions: h("button", { onClick: onRefresh, className: "oui-btn oui-btn--sm" }, h(Icons.Refresh, { size: 16 }), tx("Refresh data")),
    },
    h(
      "div",
      { className: "stat-grid" },
      h(StatBox, { label: "CPU" + (host.cpuTemp != null ? " • " + formatNumber(host.cpuTemp, 1) + "°C" : ""), value: formatNumber(host.cpuPercent, 1) + "%", percent: host.cpuPercent, tone: host.cpuTone }),
      h(StatBox, { label: tx("Memory"), value: formatNumber(host.memoryPercent, 0) + "%", percent: host.memoryPercent, tone: host.memoryTone, footnote: host.memoryText }),
    ),
  );
}

function McuCard({ data }) {
  const printer = data.printer || {};
  const mcus = data.mcus || {};
  // 1.201.14: Klipper names the board it lost in the words of its shutdown
  const fault = printer.state === "shutdown" || printer.state === "error" ? printer.state_message || "" : "";
  const lost = (name) => fault.includes("Lost communication with MCU '" + name.replace(/^mcu /, "") + "'");
  const names = Object.keys(mcus); // none: the list could not be read, and nothing is made up
  return h(
    SystemCard,
    { label: tx("MCU and firmware"), sublabel: printer.software_version ? "Klipper " + printer.software_version : "" },
    !names.length && h("div", { className: "oui-caption" }, tx("not known yet")),
    names.length > 0 && h(
      "div",
      { className: "oui-list" },
      names.map((name) => {
        const info = mcus[name] || {};
        return h(
          "div",
          { key: name, className: "mcu-row" },
          h("div", { className: "min-w-0" }, h("div", { className: "oui-label" }, name), h("div", { className: "mcu-row__version" }, info.mcu_version || "-")),
          info.mcu_version && !lost(name)
            ? h("span", { className: "oui-badge oui-badge--ok" }, h("span", { className: "oui-dot" }), tx("Connected"))
            : h("span", { className: "oui-badge oui-badge--danger" }, h("span", { className: "oui-dot" }), tx("Disconnected")),
        );
      }),
    ),
  );
}

const UPDATE_BADGE_CLASS = { ok: "oui-badge--ok", update: "oui-badge--warn", error: "oui-badge--danger" };

function UpdateRow({ component, onUpdate, onRollback, checking }) {
  const { badge } = component;
  const versions = component.key === PROGRAM_COMPONENT
    ? component.behind
      ? (component.behind === 1 ? tx("1 change coming") : tx("{count} changes coming", { count: component.behind }))
      : null
    : component.current +
    (component.remote ? " -> " + component.remote : "") +
    " " +
    (component.behind ? " • " + tx("{count} behind", { count: component.behind }) : "") +
    " " +
    (component.packageSummary ? " • " + component.packageSummary : "");
  return h(
    "div",
    { className: cx("update-row", component.hasUpdate && "has-update") },
    h(
      "div",
      { className: "update-row-main" },
      h("div", { className: "update-row-title" }, h("span", { className: "update-row-name" }, component.name), h("span", { className: cx("oui-badge", UPDATE_BADGE_CLASS[badge.tone]) }, badge.text)),
      // 1.201.16: the program's «up to date» is what its badge says already
      (component.key !== PROGRAM_COMPONENT || component.behind > 0) && h("div", { className: "update-row-versions" }, versions),
      component.notes.map((note) => h("div", { key: note, className: "update-row-note", "data-update-note": "1" }, note)),
    ),
    (component.hasUpdate || component.canRollback) &&
      h(
        "div",
        { className: "update-row-actions" },
        component.hasUpdate && h("button", { className: "oui-btn oui-btn--sm oui-btn--primary", disabled: checking, onClick: () => onUpdate(component) }, tx("Update")),
        component.canRollback && h("button", { className: "oui-btn oui-btn--sm", disabled: checking, onClick: () => onRollback(component) }, tx("Go back")),
      ),
  );
}

// 1.196: while a check runs the button spins and the actions wait, so an update never starts on what is being re-read
function UpdatesCard({ data, controller, onCheck, checking, onRetry }) {
  if (!data.updates) {
    // 1.201.14: without [update_manager] in moonraker.conf there is no such address, and asking again finds none either
    const missing = data.failed.updates.status === 404;
    return h(FailedCard, {
      label: tx("Updates"),
      text: missing ? tx("Moonraker's update manager is not set up: add [update_manager] to moonraker.conf and restart Moonraker.") : data.failed.updates.error || tx("Moonraker does not answer: try again shortly."),
      onRetry: missing ? null : onRetry,
    });
  }
  const { components, availableCount, busy } = describeUpdates(data.updates);
  return h(
    SystemCard,
    {
      label: tx("Updates"),
      sublabel: (availableCount ? tx("{count} available", { count: availableCount }) : tx("All up to date")) + (busy ? " • " + tx("busy") : ""),
      actions: h(
        "div",
        { className: "sys-actions" },
        h(MorphButton, { className: "oui-btn oui-btn--sm", busy: checking, disabled: checking, icon: h(Icons.Refresh, { size: 14 }), label: checking ? tx("Checking…") : tx("Check"), onClick: onCheck, "data-update-check": "" }),
        availableCount > 0 && h("button", { className: "oui-btn oui-btn--sm oui-btn--primary", disabled: checking, onClick: () => controller.askUpdateAll(fullUpdateTargets(data.updates)) }, tx("Update all")),
      ),
    },
    components.length ? h("div", { className: "oui-list" }, components.map((component) => h(UpdateRow, { key: component.key, component, checking, onUpdate: controller.askUpdate, onRollback: controller.askRollback }))) : h("div", { className: "oui-caption" }, tx("No components")),
  );
}

/** The page's data: fetched on every visit, plus on request and when Moonraker reports a refresh. */
function useSystemData() {
  const [data, setData] = useState(null);
  const reload = async () => {
    const info = await loadSystemInfo();
    setData(info);
    readUpdateNotice().catch(noop); // 1.67: the number on the «System» tab follows what this page shows
  };

  useEffect(() => {
    reload();
    updateSocket.onRefreshed = reload;
    return () => {
      updateSocket.onRefreshed = noop;
    };
  }, []);

  useEffect(() => onKlipperReady(reload), []); // 1.201.14: a board gives no version while Klipper starts

  // CPU and memory change all the time: read again every 5 seconds while the page is open (only those, 1.24)
  useEffect(() => {
    const stop = startPolling(async () => {
      const proc = await fetchResult("/machine/proc_stats");
      if (proc) setData((current) => (current ? { ...current, proc } : current));
      if (proc) noteThrottled(proc.throttled_state); // 1.198.0
    }, SYSTEM_STATS_POLL_MS);
    return stop;
  }, []);

  const [checking, setChecking] = useState(false);
  const checkForUpdates = async () => {
    setChecking(true);
    try {
      await refreshUpdateStatus();
      await new Promise((done) => setTimeout(done, UPDATE_REFRESH_DELAY_MS));
      await reload();
    } finally {
      setChecking(false);
    }
  };

  return { data, reload, checkForUpdates, checking };
}

/** 1.176.0: the pages of the plugins found on the web server (13b-plugin-pages.js); no card when there is none. */
function PluginPagesCard() {
  const pages = usePluginPages();
  if (!pages.phase_correction && !pages.wobblescope) return null;
  return h(
    SystemCard,
    { label: tx("Plugin pages"), sublabel: tx("Open in a new tab") },
    h(
      "div",
      { className: "oui-btn-row" },
      h(PluginPageButton, { id: "phase_correction", label: tx("Phase correction panel") }),
      h(PluginPageButton, { id: "wobblescope", label: tx("Wobblescope") }),
    ),
  );
}

function SystemPage({ controller, onEditFile }) {
  const { data, reload, checkForUpdates, checking } = useSystemData();

  return data
    ? h(
        "div",
        { className: "sys-grid" },
        h(Announcements),
        h(HostWarnings),
        h(HostCard, { data, onRefresh: reload }),
        h(McuCard, { data }),
        h(PeripheralsCard),
        h(UpdatesCard, { data, controller, onCheck: checkForUpdates, checking, onRetry: reload }),
        h(LogsCard, { onEditFile }), // 1.113: the logs are system things (they were on the Config page)
        h(PluginPagesCard),
      )
    : h(LoadingCard, { label: tx("System"), text: tx("Loading...") });
}
