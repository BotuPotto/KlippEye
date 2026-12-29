/* ============================================================================
   17 · BACKEND
   What the dashboard asks the backend (the KlippEye program on the Raspberry that serves this very page) about itself, as
   opposed to Moonraker:
     · who it is           /api/version        release, interface level, commit, since when it runs
     · its monitor limits  /api/backend/config   the thresholds of the AI monitor, with labels and bounds (the backend
                                               describes its own settings: a new one shows up in the menu by itself)
     · coming back         after an update or a restart the backend is away for a few seconds: waitForBackend()
   ========================================================================== */

/** Written by build.py from the VERSION file of the release; stays as it is when the page is built by hand. */
const DASHBOARD_RELEASE = "__KLIPPEYE_RELEASE__";
const dashboardRelease = () => (DASHBOARD_RELEASE.startsWith("__") ? "development" : DASHBOARD_RELEASE);

/** The interface level this page needs from the backend (the backend says its own in /api/version). */
const BACKEND_API_LEVEL = 2;
const BACKEND_READ_TIMEOUT_MS = 5000;
const BACKEND_WRITE_TIMEOUT_MS = 12000;
const BACKEND_POLL_MS = 15000;
const BACKEND_SAVE_DELAY_MS = 600; // changes closer than this are sent as one
const BACKEND_WAIT_POLL_MS = 1500;
const BACKEND_WAIT_LIMIT_MS = 150000;
const BACKEND_NO_RESTART_MS = 25000; // a backend that stayed up this long after the work was done was not restarted

/** The backend sees a web page of release `a` and itself of release `b`: worth a hint to reload when they differ. */
const releasesDiffer = (backendRelease) => Boolean(backendRelease) && dashboardRelease() !== "development" && backendRelease !== "development" && backendRelease !== dashboardRelease();

/** 1.175.0: NAME when this backend is another printer's KlippEye on the same Raspberry (service klippeye-NAME, from
 * install.sh --instance), else "". Set by readBackendVersion: the hints then show  klippeye --instance NAME ... */
let backendInstance = "";

/**
 * Asks who the backend is. { state: "ok", info } | { state: "down" } (no answer, or an error).
 */
async function readBackendVersion(options) {
  try {
    const response = await fetchFresh("/api/version", { timeout: BACKEND_READ_TIMEOUT_MS, ...options });
    if (!response.ok) return { state: "down" };
    const info = await response.json();
    if (!isPlainObject(info) || !info.release) return { state: "down" };
    backendInstance = (/^klippeye-([a-z0-9-]+)$/.exec(String(info.service || "")) || [])[1] || "";
    return { state: "ok", info };
  } catch (error) {
    return { state: "down" };
  }
}

/** { state, info } of readBackendVersion, read every few seconds while `active`. `reload()` asks at once. */
function useBackendVersion(active = true) {
  const [version, setVersion] = useState({ state: "loading" });
  const reloadRef = useRef(noop);
  useEffect(() => {
    if (!active) return undefined;
    let cancelled = false;
    const read = async () => {
      const answer = await readBackendVersion();
      if (!cancelled) setVersion(answer);
    };
    reloadRef.current = read;
    const stop = startPolling(read, BACKEND_POLL_MS);
    return () => {
      cancelled = true;
      stop();
    };
  }, [active]);
  return { ...version, reload: () => reloadRef.current() };
}

/**
 * Waits until the backend answers again after it was restarted (by an update, a restart or a rollback). `before` is what
 * readBackendVersion() said just before: a backend that started at another moment, or with another release, is the new one.
 * `settled()` (optional) tells whether the work that should have restarted the backend is done (it resolves true): if the backend
 * has stayed up, untouched, for BACKEND_NO_RESTART_MS and the work is done, the restart did not happen by itself.
 * Resolves { ok: true, info, restarted } or { ok: false } after BACKEND_WAIT_LIMIT_MS. `onTick(seconds)` reports the time spent waiting.
 */
async function waitForBackend(before, onTick = noop, settled = null) {
  const started = Date.now();
  const knownStart = before && before.state === "ok" ? before.info.started : null;
  const knownRelease = before && before.state === "ok" ? before.info.release : null;
  let upSince = 0;
  while (Date.now() - started < BACKEND_WAIT_LIMIT_MS) {
    await sleep(BACKEND_WAIT_POLL_MS);
    onTick(Math.round((Date.now() - started) / 1000));
    const now = await readBackendVersion();
    if (now.state !== "ok") {
      upSince = 0;
      continue;
    }
    if (knownStart === null || now.info.started !== knownStart || now.info.release !== knownRelease) return { ok: true, info: now.info, restarted: true };
    upSince = upSince || Date.now();
    if (settled && Date.now() - upSince > BACKEND_NO_RESTART_MS && (await settled()) === true) return { ok: true, info: now.info, restarted: false };
  }
  return { ok: false };
}

/* ---------------------------------------------------------------------------
   The thresholds of the AI monitor
   ------------------------------------------------------------------------- */

/** One read of /api/backend/config: { state: "ok", data } | { state: "down" }. */
async function readBackendConfig() {
  try {
    const response = await fetchFresh("/api/backend/config", { timeout: BACKEND_READ_TIMEOUT_MS });
    if (!response.ok) return { state: "down" };
    const data = await response.json();
    if (!isPlainObject(data) || !Array.isArray(data.spec) || !isPlainObject(data.values)) return { state: "down" };
    return { state: "ok", data };
  } catch (error) {
    return { state: "down" };
  }
}

/** POST to the backend; resolves { ok, data (the backend's answer, parsed), message }. A network failure is { ok: false, data: null }. */
async function backendPost(url, body) {
  try {
    const response = await fetch(url, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body), signal: AbortSignal.timeout ? AbortSignal.timeout(BACKEND_WRITE_TIMEOUT_MS) : undefined });
    let data = null;
    try {
      data = await response.json();
    } catch (error) {}
    return { ok: response.ok && !(data && data.ok === false), data, message: (data && data.error) || (response.ok ? "" : "HTTP " + response.status) };
  } catch (error) {
    return { ok: false, data: null, message: tx("the KlippEye service does not answer") };
  }
}

// 1.208.7: a page opened right after a change made on another one read the old value before the change was saved, and showed
// it until its next read. Now every page that shows the thresholds reads again when a change is saved.
const backendConfigReaders = new Set();
let backendConfigSaves = 0;
async function saveBackendConfig(url, body) {
  const reply = await backendPost(url, body);
  if (reply.ok) {
    backendConfigSaves += 1;
    backendConfigReaders.forEach((read) => read());
  }
  return reply;
}

/** "35" -> "35 %": a value with the unit of its setting. */
const withUnit = (spec, value) => decimalText(value) + (spec.unit ? (/^[%°]/.test(spec.unit) ? "" : " ") + spec.unit : "");

/**
 * The thresholds as the backend has them, ready for a menu:
 *   { phase: "loading" | "ok" | "down", data (groups, spec, defaults, running...), values (what the backend has,
 *     plus the changes still on their way), errors { key: why the backend refused it }, problem (a text, or ""), set(changes), reset(keys) }
 * A change shows at once, goes to the backend a moment later (several together as one) and is read back from its answer.
 */
function useBackendConfig(active) {
  const [phase, setPhase] = useState("loading");
  const [data, setData] = useState(null);
  const [edits, setEdits] = useState({}); // changes made here and not yet confirmed by the backend
  const [errors, setErrors] = useState({});
  const [problem, setProblem] = useState("");
  const waiting = useRef({}); // changes not sent yet
  const sending = useRef(false);
  const timer = useRef(0);
  const alive = useRef(true);
  const flushRef = useRef(noop);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      clearTimeout(timer.current);
      if (Object.keys(waiting.current).length) flushRef.current(); // the menu closed with a change on its way: it still goes
    };
  }, []);

  const take = (reply) => {
    if (!alive.current || !reply.data || !isPlainObject(reply.data.values)) return;
    setData((previous) => ({ ...(previous || {}), ...reply.data }));
  };

  const load = async () => {
    if (sending.current || Object.keys(waiting.current).length) return; // our own change is on its way: its answer is newer
    const saves = backendConfigSaves;
    const answer = await readBackendConfig();
    if (!alive.current || saves !== backendConfigSaves) return; // saved in the meantime: a newer read is on its way
    if (answer.state === "ok") {
      setPhase("ok");
      setData(answer.data);
      setProblem("");
    } else setPhase((previous) => (previous === "ok" ? previous : "down")); // a short silence of a working backend is not worth a warning
  };

  useEffect(() => {
    if (!active) return undefined;
    const stop = startPolling(load, BACKEND_POLL_MS);
    backendConfigReaders.add(load);
    return () => {
      stop();
      backendConfigReaders.delete(load);
    };
  }, [active]);

  const flush = async () => {
    if (sending.current) return; // the answer to the one in flight sends what has gathered since
    const changes = waiting.current;
    if (!Object.keys(changes).length) return;
    waiting.current = {};
    sending.current = true;
    const reply = await saveBackendConfig("/api/backend/config", { values: changes });
    sending.current = false;
    if (alive.current) {
      take(reply);
      if (reply.ok) {
        setErrors((previous) => Object.fromEntries(Object.entries(previous).filter(([key]) => !(key in changes))));
        setProblem(reply.data && reply.data.save_error ? tx("The KlippEye service accepted the thresholds but cannot write them to disk (") + reply.data.save_error + tx("): after a restart the previous ones come back.") : "");
      } else if (reply.data && isPlainObject(reply.data.errors)) {
        setErrors((previous) => ({ ...previous, ...reply.data.errors }));
        setProblem("");
      } else setProblem(tx("The change was not saved: ") + (reply.message || tx("the KlippEye service does not answer")) + ".");
      setEdits((previous) => Object.fromEntries(Object.entries(previous).filter(([key]) => key in waiting.current)));
    }
    if (Object.keys(waiting.current).length) flush();
  };
  flushRef.current = flush;

  const set = (changes) => {
    waiting.current = { ...waiting.current, ...changes };
    setEdits((previous) => ({ ...previous, ...changes }));
    setErrors((previous) => Object.fromEntries(Object.entries(previous).filter(([key]) => !(key in changes))));
    clearTimeout(timer.current);
    timer.current = setTimeout(flush, BACKEND_SAVE_DELAY_MS);
  };

  const reset = async (keys) => {
    clearTimeout(timer.current);
    waiting.current = {};
    setEdits({});
    setErrors({});
    const reply = await saveBackendConfig("/api/backend/config/reset", keys ? { keys } : {});
    if (!alive.current) return;
    take(reply);
    setProblem(reply.ok ? "" : tx("The reset did not work: ") + (reply.message || tx("the KlippEye service does not answer")) + ".");
  };

  const values = { ...(data ? data.values : {}), ...edits };
  return { phase, data, values, errors, problem, set, reset };
}
