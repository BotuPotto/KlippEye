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

/** Map section -> { path, line } for the sections found in printer.cfg or the files it includes (up to 40 files, each read once). */
async function findWarningSections(sections) {
  const wanted = new Map(sections.map((name) => [name.toLowerCase().replace(/\s+/g, ""), name]));
  const found = new Map();
  const seen = new Set();
  const queue = ["printer.cfg"];
  while (queue.length && found.size < wanted.size && seen.size < 40) {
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
    lines.forEach((row, index) => {
      const head = /^\s*\[([^\]]*)\]/.exec(row); // what follows the bracket (a comment) is left out
      const name = head && wanted.get(head[1].replace(/\s+/g, "").toLowerCase());
      if (name && !found.has(name)) found.set(name, { path, line: index + 1 });
    });
    for (const row of lines) {
      const include = /^\s*\[\s*include\s+([^\]]+?)\s*\]/i.exec(row);
      if (include) queue.push(...(await includedConfigFiles(parentPath(path), include[1])));
    }
  }
  return found;
}

function ConfigWarningRow({ warning, place, onEditFile }) {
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
  const [places, setPlaces] = useState(new Map());
  const sections = [...new Set(warnings.map((warning) => warning.section).filter(Boolean).map(String))].sort();
  useEffect(() => {
    let alive = true;
    findWarningSections(sections).then((found) => alive && setPlaces(found), () => {}); // one walk for all the warnings, again only when the list is read anew
    return () => {
      alive = false;
    };
  }, [warnings]);
  if (!warnings.length) return null;
  return h(
    Card,
    { className: "cfg-warn" },
    h(CardHeader, { title: tx("Klipper's configuration warnings") }),
    h("div", { className: "oui-list" }, warnings.map((warning) => h(ConfigWarningRow, { key: [warning.section, warning.option, warning.message].join("|"), warning, place: places.get(String(warning.section)), onEditFile }))),
  );
}

/** The number on the «Config» tab (same look as the one on «System»). */
function ConfigTabBadge({ className }) {
  const count = useConfigWarnings().length;
  if (!count) return null;
  const label = tx("Configuration warnings: {count}", { count });
  return h("span", { className: cx("update-badge", className), "data-config-badge": count, title: label, "aria-label": label }, count);
}
