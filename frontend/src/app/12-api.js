/* ============================================================================
   12 · API LAYER
   Every HTTP call to Moonraker (the Klipper API) and to the KlippEye "backend"
   backend goes through this file, so endpoints live in exactly one place.
   ========================================================================== */

const JSON_HEADERS = { "Content-Type": "application/json" };

/* ---------------------------------------------------------------------------
   G-code sending with duplicate suppression
   Two identical scripts sent less than 500 ms apart (a double tap, a touch +
   click pair, ...) are collapsed into one.
   ------------------------------------------------------------------------- */
const GCODE_DUPLICATE_WINDOW_MS = 500;
/** A jog: "G91", the move, "G90" in one script. */
const RELATIVE_MOVE = /^G91\b[\s\S]*\bG90$/;
/** A Z-offset step is relative too: two of them are two steps. */
const RELATIVE_OFFSET = /^SET_GCODE_OFFSET\b.*\bZ_ADJUST=/;
const gcodeGuard = {
  lastScript: "",
  lastTime: 0,
  /** Returns true when `script` repeats the previous one inside the window. */
  isDuplicate(script) {
    // 1.138.0: five taps on a jog button are five moves; Z-offset steps too, and (1.201.22) the manual probe's TESTZ
    if (RELATIVE_MOVE.test(script) || RELATIVE_OFFSET.test(script) || /^TESTZ\b/.test(script)) return false;
    const squash = (s) => s.replace(/\s+/g, " ").trim();
    const now = Date.now();
    const duplicate = squash(script) === squash(this.lastScript) && now - this.lastTime < GCODE_DUPLICATE_WINDOW_MS;
    if (!duplicate) {
      this.lastScript = script;
      this.lastTime = now;
    }
    return duplicate;
  },
};
/** Stand-in for a Response when a duplicate is dropped (callers keep working). */
const blockedDuplicateResponse = () => ({
  ok: true,
  duplicate: true, // 1.201.22: nothing was sent, so nothing is said to be done (the first one may be refused)
  json: () => Promise.resolve({ result: "blocked duplicate" }),
  text: () => Promise.resolve("blocked"),
});

function postGcodeTo(endpoint, script) {
  const trimmed = (script || "").trim();
  if (trimmed && gcodeGuard.isDuplicate(trimmed)) return Promise.resolve(blockedDuplicateResponse());
  const post = (body) => fetch(endpoint, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ script: body }) });
  if (!RELATIVE_MOVE.test(trimmed)) return post(script);
  // 1.138.0: Klipper stops a script at a refused move, so its closing G90 never runs and every later absolute move would go wrong
  const absolute = () => post("G90").catch(noop);
  return post(script).then(
    (response) => (response.ok ? response : (absolute(), response)),
    (error) => (absolute(), Promise.reject(error)),
  );
}

/** Sends G-code through Moonraker. Rejects on network failure. */
const sendGcode = (script) => postGcodeTo("/printer/gcode/script", script);
/** Same, but ignores failures: only for what must say nothing (closing a macro's window). Everything else is runGcode. */
const fireGcode = (script) => {
  try {
    sendGcode(script).catch(noop);
  } catch (e) {}
};

/**
 * The words of a refused request: Moonraker's { error: { message } } or a plain { error: "text" }; "" when there are none.
 * They are in the traceback: since December 2026 Moonraker's message is only the status' own name («Bad Request», 1.204.1),
 * and already with Tornado 6.5.3 one with a line break was «Unknown» (1.201.2).
 * The backend does the same for what passes through it (moonraker_error); this is for answers straight from Moonraker (port 80).
 */
function moonrakerError(json) {
  const error = json && json.error;
  if (!error || typeof error !== "object") return error ? String(error) : "";
  const trace = String(error.traceback || "");
  if (trace.includes("ServerError: ")) return trace.split("ServerError: ").pop().split("\n\n")[0].trim();
  return error.message || "";
}

/** Klipper's own words for a failed request: see moonrakerError; else the raw text. */
async function errorMessageOf(response) {
  const text = await response.text().catch(() => "");
  try {
    return moonrakerError(JSON.parse(text)) || text || "HTTP " + response.status;
  } catch (e) {
    return text || "HTTP " + response.status;
  }
}

/**
 * Sends a script that may run for minutes (probing, calibration) and says what became of it.
 * The backend's proxy drops a request after 10 s with a 502 while Klipper carries on, so that timeout
 * is "still running", not a failure. Resolves
 *   { ok: true, finished: true }    Klipper answered: the script is done;
 *   { ok: true, finished: false }   the proxy timed out: it is still running;
 *   { ok: false, message }          Klipper refused it or could not be reached.
 */
async function sendLongGcode(script) {
  try {
    const response = await sendGcode(script);
    if (response.ok) return { ok: true, finished: true, duplicate: response.duplicate };
    const message = await errorMessageOf(response);
    if (response.status === 502 && /time/i.test(message)) return { ok: true, finished: false };
    return { ok: false, message };
  } catch (error) {
    return { ok: false, message: error.message || tx("printer not reachable") };
  }
}

/** True when Klipper or the proxy gave up waiting for a slow answer (the backend's «in time», or the library's own words). */
const isTimeoutText = (text) => /timed? ?out|in time/i.test(text);

/** Says why a command did not go through: Klipper's own words, or plain ones for a printer that cannot be reached. */
function tellFailure(message) {
  if (isTimeoutText(message)) toast.notice(tx("The printer is still working on it. Look at the print card."), 5000);
  else toast.notice(failureText(message), 5000);
}
function failureText(message) {
  const unreachable = /HTTPConnectionPool|Max retries|ConnectionError|Connection refused|not reachable|Failed to fetch|NetworkError/i.test(message);
  return tx("Failed: ") + (unreachable ? tx("printer not reachable") : message);
}

/** A command still running after this long: what it is doing is said now. A refusal is normally there well before. */
const GCODE_SAID_MS = 700;
/**
 * 1.201.8: sends `script` once. `done` (a message, or a function that shows one) is shown when Klipper answers, or after
 * GCODE_SAID_MS while it is still working; never for a command refused at once. A proxy timeout is not a refusal.
 */
async function sendSaying(script, done) {
  let said = false;
  const say = () => {
    if (said || !done) return;
    said = true;
    if (typeof done === "function") done();
    else toast.action(done);
  };
  const timer = setTimeout(say, GCODE_SAID_MS);
  const sent = await sendLongGcode(script);
  clearTimeout(timer);
  if (sent.ok && !sent.duplicate) say();
  return sent;
}
/** sendSaying, with a refusal shown in Klipper's words (also after `done`). Resolves true or false. */
async function runGcode(script, done = "") {
  const sent = await sendSaying(script, done);
  if (!sent.ok) tellFailure(sent.message);
  return sent.ok;
}

/**
 * Runs `request()` (resolves a Response) and, when Klipper refuses it or it does not arrive, shows Klipper's own words in a
 * toast. Resolves true when it went through. For the actions that move or stop the printer (1.138.0).
 * 1.155.1: Pause, Resume and Cancel are answered only when the macro is over. When the wait runs out the action is not
 * lost: the toast says the printer is still working (never «Failed»), and no raw library text (HTTPConnectionPool…) is shown.
 */
async function sendOrTell(request) {
  let message;
  try {
    const response = await request();
    if (response.ok) return true;
    message = await errorMessageOf(response);
  } catch (error) {
    message = error.message || tx("printer not reachable");
  }
  tellFailure(message);
  return false;
}

/* ---------------------------------------------------------------------------
   Generic helpers
   ------------------------------------------------------------------------- */
/** A read nobody has answered after this long is given up: a healthy answer takes milliseconds. */
const READ_TIMEOUT_MS = 6000;
/** The reads still waiting for an answer, so that coming back from a sleep can cancel them all (app/15-live.js). */
const readsInFlight = new Set();

/** Cancels every read still waiting: after a sleep their connections are dead and they would never end. */
function abortReadsInFlight() {
  for (const controller of [...readsInFlight]) controller.abort();
  readsInFlight.clear();
}

/**
 * fetch that never goes to the cache. A GET is cancelled after `timeout` ms (default READ_TIMEOUT_MS, 0 = never) and by
 * abortReadsInFlight(); other methods (commands, uploads, the AI analysis) are left alone unless `timeout` is given.
 * Without this a request on a dead connection waits for ever, and a browser keeps only six connections to one address:
 * six such requests and no other request of the page goes out any more.
 */
function fetchFresh(url, options = {}) {
  const { timeout = (options.method || "GET").toUpperCase() === "GET" ? READ_TIMEOUT_MS : 0, signal, ...init } = options;
  if (!timeout) return fetch(url, { cache: "no-store", signal, ...init });
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (signal) signal.aborted ? abort() : signal.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(abort, timeout);
  readsInFlight.add(controller);
  let finished = false;
  const done = () => {
    if (finished) return;
    finished = true;
    readsInFlight.delete(controller);
    if (signal) signal.removeEventListener("abort", abort);
  };
  return fetch(url, { cache: "no-store", ...init, signal: controller.signal }).then(
    (response) => {
      clearTimeout(timer);
      return watchBody(response, abort, timeout, done);
    },
    (error) => {
      clearTimeout(timer);
      done();
      throw error;
    },
  );
}

/**
 * 1.126: the answer's body under the same time limit, counted between two pieces of it: a connection that falls asleep
 * in the middle of an answer (headers come, the rest never does) used to keep the reader (and the poller waiting on it)
 * stuck for ever, on a page left open in front of the person. A long download that keeps arriving is never cut; a
 * body nobody starts reading is given up after the same time, so its connection goes back to the browser.
 * The reads still in flight stay cancellable by abortReadsInFlight() until the body has ended.
 */
function watchBody(response, abort, limit, done) {
  if (!response.body || typeof response.body.getReader !== "function" || typeof ReadableStream === "undefined") {
    done();
    liveAnswered();
    return response;
  }
  const reader = response.body.getReader();
  let timer = setTimeout(abort, limit);
  const stop = () => {
    clearTimeout(timer);
    done();
  };
  const stream = new ReadableStream({
    async pull(sink) {
      try {
        const piece = await reader.read();
        clearTimeout(timer);
        if (piece.done) {
          stop();
          liveAnswered();
          sink.close();
          return;
        }
        timer = setTimeout(abort, limit);
        sink.enqueue(piece.value);
      } catch (error) {
        stop();
        sink.error(error);
      }
    },
    cancel(reason) {
      stop();
      return reader.cancel(reason);
    },
  });
  return new Response(stream, { status: response.status, statusText: response.statusText, headers: response.headers });
}

async function fetchJson(url, options) {
  const response = await fetchFresh(url, options);
  return response.json();
}

/**
 * The components Moonraker has loaded (job_queue, power, spoolman, timelapse…), from /server/info: asked once a page
 * load (again after a failure, at most every 30 s), so a missing one is known without a 404 in the console. A Set.
 */
const MOONRAKER_INFO_RETRY_MS = 30000;
let moonrakerInfoAsk = null;
let moonrakerInfoFailedAt = 0;
/** Klipper came back: the config may have changed and Moonraker may have restarted with other components (1.153.0). */
function forgetMoonrakerComponents() {
  moonrakerInfoAsk = null;
  moonrakerInfoFailedAt = 0;
}
function moonrakerComponents() {
  if (!moonrakerInfoAsk && Date.now() - moonrakerInfoFailedAt > MOONRAKER_INFO_RETRY_MS) {
    moonrakerInfoAsk = fetchJson("/server/info")
      .then((json) => {
        const result = (json && json.result) || {};
        noteServerInfo(result); // 1.198.0: Moonraker's own warnings come in the same answer
        return new Set(result.components || []);
      })
      .catch(() => {
        moonrakerInfoFailedAt = Date.now();
        moonrakerInfoAsk = null;
        return new Set();
      });
  }
  return moonrakerInfoAsk || Promise.resolve(new Set());
}

/** POST with no body (Moonraker action endpoints). */
const postAction = (url) => fetch(url, { method: "POST" });

/* ---------------------------------------------------------------------------
   Moonraker — Klipper API
   ------------------------------------------------------------------------- */
const moonraker = {
  /** GET /printer/objects/query?<names>; resolves to `result.status`. */
  async queryObjects(query, options) {
    const json = await fetchJson("/printer/objects/query?" + query, options);
    return (json.result && json.result.status) || {};
  },
  emergencyStop: () => postAction("/printer/emergency_stop"),
  firmwareRestart: () => postAction("/printer/firmware_restart"),
  klipperRestart: () => postAction("/printer/restart"),
  /** The raw answer of /printer/info: { result: { state, state_message } }; 503 while Klipper is not connected to Moonraker. */
  printerInfo: (options) => fetchFresh("/printer/info", options),
  /** The Raspberry itself (`result.system_info`: available_services, service_state, ...). */
  async systemInfo(options) {
    const json = await fetchJson("/machine/system_info", options);
    return (json.result && json.result.system_info) || {};
  },
  /** `action`: "restart", "start" or "stop"; `service`: a systemd service Moonraker may manage (klipper, moonraker, crowsnest...). */
  serviceAction: (action, service) => postAction("/machine/services/" + action + "?service=" + encodeURIComponent(service)),
  rebootHost: () => postAction("/machine/reboot"),
  shutdownHost: () => postAction("/machine/shutdown"),
  /** Klipper's `configfile` object ({ settings, save_config_pending, ... }); `fields` narrows it, e.g. "save_config_pending". */
  async configfile(fields, options) {
    const status = await moonraker.queryObjects("configfile" + (fields ? "=" + fields : ""), options);
    return status.configfile || {};
  },
  /** The names of Klipper's objects ("neopixel LUCI", "gcode_macro PARK", "filament_switch_sensor runout"...). */
  async objectsList(options) {
    const json = await fetchJson("/printer/objects/list", options);
    return (json.result && json.result.objects) || [];
  },
  /** Every registered G-code command as { NAME: help text }. */
  async gcodeCommands(options) {
    const json = await fetchJson("/printer/gcode/help", options);
    return json.result || {};
  },
  /** Webhooks state, e.g. { state: "ready" | "shutdown" | "error", state_message }. */
  async webhooks(options) {
    const status = await moonraker.queryObjects("webhooks", options);
    return status.webhooks || {};
  },
};

/* ---------------------------------------------------------------------------
   backend — KlippEye backend
   ------------------------------------------------------------------------- */
/** 1.198.15: the last /api/printer snapshot, shared. The temperature chart and the paper-test watch read it instead of
 * asking Moonraker again; `sensors` are the chart's extra heaters and sensors the next read must carry. */
const printerSnapshot = (() => {
  const listeners = new Set();
  return {
    sensors: [],
    drivers: [], // 1.204.0: the motor drivers card's, only while it is on the page
    publish: (snapshot) => listeners.forEach((fn) => fn(snapshot)),
    subscribe: (fn) => (listeners.add(fn), () => listeners.delete(fn)),
  };
})();

const backendApi = {
  /** Aggregated printer snapshot { heater_bed, extruder, raw: {...} }. */
  printer() {
    const capabilities = capabilitiesStore.get();
    // 1.185.0: what the tuning cards follow; 1.198.15: the paper test and the screws round, and the chart's sensors
    const names = ["idle_timeout", "manual_probe"].concat(capabilities.phaseCorrection ? ["phase_correction"] : [], capabilities.bedScrewLayout && capabilities.bedScrewLayout.length ? ["bed_screws"] : [], printerSnapshot.sensors.map(encodeURIComponent), printerSnapshot.drivers.map(encodeURIComponent));
    return fetchJson("/api/printer?with=" + names.join(","));
  },
};
