/* ============================================================================
   53b · CONFIGURATION WARNINGS (1.165.0)
   Klipper lists in `configfile.warnings` the options it no longer likes (deprecated, renamed, wrong). Nothing showed
   them. They are read once when the dashboard opens and again when Klipper comes back after a restart (never polled);
   the Config page lists them above the files, each with the file that holds its section and a button that opens the
   editor there, and the Config tab carries their number. An older Moonraker with no `warnings` shows nothing.
   ========================================================================== */
let configWarningList = [];
const configWarningListeners = new Set();

async function loadConfigWarnings() {
  try {
    const found = (await moonraker.configfile("warnings", { timeout: 4000 })).warnings;
    configWarningList = Array.isArray(found) ? found.filter((warning) => warning && warning.message) : [];
    configWarningListeners.forEach((listener) => listener());
  } catch (e) {} // Klipper not ready: the last list stays
}

const useConfigWarnings = () => useSyncExternalStore((listener) => (configWarningListeners.add(listener), () => configWarningListeners.delete(listener)), () => configWarningList);

/** Mounted once by the application: reads at the start and whenever Klipper is ready again. */
function useConfigWarningsWatch(klipperReady) {
  useEffect(() => {
    if (klipperReady) loadConfigWarnings();
  }, [klipperReady]);
}

/** { path, line } of `[section]` in printer.cfg or the files it includes (up to 40 files), or null. */
async function findWarningSection(section) {
  const wanted = "[" + section.toLowerCase().replace(/\s+/g, "") + "]";
  const seen = new Set();
  const queue = ["printer.cfg"];
  while (queue.length && seen.size < 40) {
    const path = queue.shift();
    if (seen.has(path)) continue;
    seen.add(path);
    let text;
    try {
      text = await readConfigFresh(path);
    } catch (e) {
      continue;
    }
    const lines = text.split("\n");
    const line = lines.findIndex((row) => row.replace(/\s+/g, "").toLowerCase() === wanted);
    if (line >= 0) return { path, line: line + 1 };
    for (const row of lines) {
      const include = /^\s*\[\s*include\s+([^\]]+?)\s*\]/i.exec(row);
      if (include) queue.push(...(await includedConfigFiles(parentPath(path), include[1])));
    }
  }
  return null;
}

function ConfigWarningRow({ warning, onEditFile }) {
  const [place, setPlace] = useState(undefined); // undefined: looking; null: not found
  useEffect(() => {
    let alive = true;
    (warning.section ? findWarningSection(String(warning.section)) : Promise.resolve(null)).then((found) => alive && setPlace(found), () => alive && setPlace(null));
    return () => {
      alive = false;
    };
  }, [warning.section]);
  const open = async () => {
    try {
      onEditFile(place.path, await readConfigFresh(place.path), { line: place.line }); // fresh: Klipper writes printer.cfg itself
    } catch (error) {
      toast.action(tx("Error loading ") + place.path + ": " + (error.message || ""));
    }
  };
  return h(
    "div",
    { className: "oui-row", "data-config-warning": warning.section || "" },
    h("span", { className: "oui-row__icon cfg-warn__icon" }, h(Icons.Warning, { size: 20 })),
    h("span", { className: "oui-row__text" }, h("span", { className: "oui-row__name" }, warning.message), place && h("span", { className: "oui-row__meta oui-mono" }, place.path + ":" + place.line)),
    place && h("button", { type: "button", className: "oui-btn oui-btn--sm", onClick: open }, txc("verb", "Open")),
  );
}

/** Above the files list of the Config page; absent when Klipper has no warnings. */
function ConfigWarnings({ onEditFile }) {
  const warnings = useConfigWarnings();
  if (!warnings.length) return null;
  return h(
    Card,
    { className: "cfg-warn" },
    h(CardHeader, { title: tx("Klipper's configuration warnings") }),
    h("div", { className: "oui-list" }, warnings.map((warning, index) => h(ConfigWarningRow, { key: index + warning.message, warning, onEditFile }))),
  );
}

/** The number on the «Config» tab (same look as the one on «System»). */
function ConfigTabBadge({ className }) {
  const count = useConfigWarnings().length;
  if (!count) return null;
  const label = tx("Configuration warnings: {count}", { count });
  return h("span", { className: cx("update-badge", className), "data-config-badge": count, title: label, "aria-label": label }, count);
}
