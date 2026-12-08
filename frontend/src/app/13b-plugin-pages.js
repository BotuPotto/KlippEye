/* ============================================================================
   13b · PLUGINS' PAGES (1.176.0)
   The phase correction panel and Wobblescope's page are served by the web server; their address depends on the install
   (port 80 with KlippEye's site, the port the previous page moved to, :7140). The backend reads it from nginx's sites
   (/api/plugin_pages); the System page shows a button for each page found. Read when the page opens, never polled.
   ========================================================================== */

let pluginPagesLoad = { at: 0, promise: null }; // the card and its buttons mount one after the other: one request

function pluginPageUrl(page, where = location) {
  const port = Number(page.port);
  const standard = where.protocol === "https:" ? 443 : 80;
  const protocol = port === 7140 ? "http:" : where.protocol; // 1.184.1: Wobblescope's own server speaks plain http, also when the dashboard is on https
  if (port === 80 && where.protocol === "https:") return where.origin + page.path; // 1.187.2: KlippEye's own site, on the https address the dashboard is on (never https://host:80)
  return protocol + "//" + where.hostname + (port && port !== standard ? ":" + port : "") + page.path;
}
window.pluginPageUrl = pluginPageUrl; // the browser tests call it with a made-up location

function loadPluginPages() {
  if (!pluginPagesLoad.promise || Date.now() - pluginPagesLoad.at > 3000)
    pluginPagesLoad = {
      at: Date.now(),
      promise: fetchFresh("/api/plugin_pages", { timeout: 4000 })
        .then((response) => (response.ok ? response.json() : {}))
        .then((body) => Object.fromEntries((body.pages || []).map((page) => [page.id, pluginPageUrl(page)])))
        .catch(() => ({})),
    };
  return pluginPagesLoad.promise;
}

/** {phase_correction: url|null, wobblescope: url|null} */
function usePluginPages() {
  const [urls, setUrls] = useState({});
  useEffect(() => {
    let live = true;
    loadPluginPages().then((found) => live && setUrls(found));
    return () => {
      live = false;
    };
  }, []);
  return { phase_correction: urls.phase_correction || null, wobblescope: urls.wobblescope || null };
}

function PluginPageButton({ id, label, className = "oui-btn oui-btn--sm" }) {
  const url = usePluginPages()[id];
  return url ? h("a", { className, href: url, target: "_blank", rel: "noopener", "data-plugin-page": id }, label) : null;
}
