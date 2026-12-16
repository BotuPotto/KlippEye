/* ============================================================================
   62b · MOONRAKER ANNOUNCEMENTS (1.166.0)
   Moonraker publishes announcements (a Klipper change that needs a step from you, a security note). Nothing showed
   them. The list is read once when the dashboard opens and again when Moonraker says it changed
   (`notify_announcement_update`, see app/46-console.js): never polled. The System page lists them, each with a «Read»
   link and «Dismiss»; a high-priority one also puts a dot on the System tab. A guest reads, never dismisses.
   An older Moonraker with no announcements answers 404: no card.
   ========================================================================== */
let announcementList = [];
const announcementListeners = new Set();

async function loadAnnouncements() {
  try {
    const response = await fetchFresh("/server/announcements/list", { timeout: 4000 });
    if (!response.ok && response.status !== 404) return; // a restart (5xx) or a login (401): the last list stays
    const entries = response.ok ? ((await response.json()).result || {}).entries : [];
    announcementList = Array.isArray(entries) ? entries.filter((entry) => entry && entry.entry_id && entry.title && !entry.dismissed) : [];
    announcementListeners.forEach((listener) => listener());
  } catch (e) {} // Moonraker not reachable: the last list stays
}

const useAnnouncements = () => useSyncExternalStore((listener) => (announcementListeners.add(listener), () => announcementListeners.delete(listener)), () => announcementList);

/** Mounted once by the application. */
function useAnnouncementsWatch() {
  useEffect(() => {
    loadAnnouncements();
  }, []);
}

function AnnouncementRow({ entry, leaving, guest, onDismiss }) {
  return h(
    "div",
    { className: cx("oui-row", leaving && "is-leaving"), "data-announcement": entry.entry_id, ref: leaving ? rowExitRef : undefined },
    h("span", { className: "oui-row__icon" }, entry.priority === "high" ? h(Icons.Warning, { size: 20 }) : h(Icons.Info, { size: 20 })),
    h("span", { className: "oui-row__text" }, h("span", { className: "oui-row__name" }, entry.title), entry.date && h("span", { className: "oui-row__meta" }, new Date(entry.date * 1000).toLocaleDateString(LOCALE, { day: "numeric", month: "short", year: "numeric" }))),
    /^https?:\/\//i.test(entry.url) && h("a", { className: "oui-btn oui-btn--sm", href: entry.url, target: "_blank", rel: "noopener noreferrer" }, tx("Read")),
    !guest && h("button", { type: "button", className: "oui-btn oui-btn--sm", "data-announcement-dismiss": "1", onClick: () => onDismiss(entry) }, tx("Dismiss")),
  );
}

/** On the System page; absent when Moonraker has nothing to say. */
function Announcements() {
  const entries = useAnnouncements();
  const guest = useAccessRole() === "guest";
  const rows = useRowExit(entries, (entry) => entry.entry_id, "announcement:");
  const dismiss = async (entry) => {
    markRowExit("announcement:" + entry.entry_id);
    try {
      const response = await fetch("/server/announcements/dismiss?entry_id=" + encodeURIComponent(entry.entry_id), { method: "POST" });
      if (!response.ok) throw new Error(await responseError(response));
    } catch (error) {
      toast.action(tx("Could not dismiss: ") + (error.message || error));
    }
    loadAnnouncements();
  };
  if (!rows.length) return null;
  return h(
    Card,
    { "data-announcements-card": "1" },
    h(CardHeader, { title: tx("Moonraker announcements") }),
    h("div", { className: "oui-list" }, rows.map((row) => h(AnnouncementRow, { key: row.key, entry: row.item, leaving: row.leaving, guest, onDismiss: dismiss }))),
  );
}

/** A dot on the «System» tab while a high-priority announcement waits, or a Moonraker or Raspberry warning (1.198.0). */
function AnnouncementTabDot({ className }) {
  const urgent = useAnnouncements().some((entry) => entry.priority === "high");
  const warning = hostWarningRows(useHostWarnings()).some((row) => row.now); // 1.198.0
  if (!urgent && !warning) return null;
  const label = urgent ? tx("Important announcement") : tx("Warnings on the System page");
  return h("span", { className: cx("oui-dot announcement-dot", className), "data-announcement-dot": "1", title: label, "aria-label": label });
}
