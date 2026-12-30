/* ============================================================================
   50b · CONFIG FILES — card
   The "Configuration files" card: search, folder navigation and the list of
   folders and files. Tapping a row opens it; its ⋯ button, a long press or a
   right click open the row's menu. Data: 50, operations and dialogs: 50a.
   ========================================================================== */

function ConfigFileRow({ item, manager }) {
  const { dnd } = manager;
  const press = useLongPress(() => manager.openMenu(item));
  const isFolder = item.type === "folder";
  const dropKey = "folder:" + item.path;
  return h(
    "div",
    {
      className: cx("cfg-row", dnd.dragging && dnd.dragging.path === item.path && "is-dragging", isFolder && dnd.isOver(dropKey) && "is-drop-target"),
      ...press,
      ...dnd.rowDrag(item),
      ...(isFolder ? dnd.dropTarget(item.path, dropKey) : null),
    },
    h(
      "button",
      { className: "cfg-row__main", onClick: () => manager.openItem(item) },
      h(FileGlyph, { kind: configFileKind(item) }),
      h(
        "span",
        { className: "cfg-row__text" },
        h("span", { className: "cfg-row__name" }, manager.root ? breakableName(item.name) : item.name), // G-code folders wrap like the file names
        h(
          "span",
          { className: "cfg-row__meta" },
          !manager.root && isBackupName(item.name) && h("span", { className: "cfg-row__tag", "data-tag": "backup" }, tx("backup")),
          isHiddenName(item.name) && h("span", { className: "cfg-row__tag", "data-tag": "hidden" }, tx("hidden")),
          !isFolder && formatBytes(item.size) && h("span", null, formatBytes(item.size)),
          formatFileDate(item.modified) && h("span", null, formatFileDate(item.modified)),
          isFolder && h("span", null, tx("folder")),
        ),
      ),
    ),
    h("button", { className: "cfg-row__more", title: tx("Actions"), "aria-label": tx("Actions for ") + item.name, onClick: () => manager.openMenu(item) }, h(Icons.Dots, { size: 20 })),
  );
}

/** Order and what is shown (backups, hidden files): a menu next to the search box (1.39). */
function ConfigViewButton({ view }) {
  const menu = useDropdown();
  const option = (checked, title, subtitle, onClick, key) =>
    h(
      "button",
      { key, type: "button", className: "oui-menu__item console-option", role: "menuitemradio", "aria-checked": checked, "data-view-option": key, onClick },
      h("span", { className: "oui-menu__icon" }, checked ? h(Icons.Check, { size: 18 }) : null),
      h("span", { className: "oui-menu__text" }, h("span", { className: "oui-menu__title" }, title), subtitle && h("span", { className: "oui-menu__sub" }, subtitle)),
    );
  return h(
    React.Fragment,
    null,
    h("button", { type: "button", ref: menu.anchorRef, className: cx("oui-chip cfg-view-btn", menu.open && "is-selected"), "aria-label": tx("Order and what to show"), title: tx("Order and what to show"), "aria-haspopup": "menu", "aria-expanded": menu.open, onClick: menu.toggle }, h(Icons.Sort, { size: 16 })),
    h(
      DropdownMenu,
      { menu },
      h(MenuLabel, null, tx("Order")),
      CONFIG_SORTS.map((sort) => option(view.sort === sort.id, sort.label, null, () => configViewStore.set({ sort: sort.id }), sort.id)),
      h(MenuLabel, null, tx("Show")),
      option(view.backups, tx("Backup files"), tx("printer-….cfg written by SAVE_CONFIG, .bak…"), () => configViewStore.set({ backups: !view.backups }), "backups"),
      option(view.hidden, tx("Hidden files"), tx("Names starting with a dot"), () => configViewStore.set({ hidden: !view.hidden }), "hidden"),
    ),
  );
}

/** `onEditFile(path, content)` opens the editor; `onViewImage(path)` the viewer. */
function ConfigFilesCard({ onEditFile, onViewImage }) {
  const folder = useConfigFolder();

  const open = async (item) => {
    if (item.type === "folder") return folder.openFolder(item.path);
    if (isImagePath(item.path)) return onViewImage(item.path);
    try {
      configFileCache.delete(item.path); // 1.146.0: the editor always opens what the Raspberry has now (Klipper writes printer.cfg itself)
      onEditFile(item.path, await configFilesApi.read(item.path));
    } catch (error) {
      toast.action(tx("Error loading ") + item.path + ": " + (error.message || ""));
    }
  };
  const manager = useConfigFileManager(folder, open);
  const { dnd } = manager;
  useUploadClock(manager.uploads);

  let body;
  if (folder.error)
    body = h("div", { className: "oui-tile oui-tile--danger" }, h("div", { className: "oui-notice mb-2" }, folder.error), h("button", { onClick: folder.reload, className: "oui-btn oui-btn--sm" }, tx("Retry")));
  else if (folder.loading) body = h("div", { className: "oui-notice" }, tx("Loading /config..."));
  else if (folder.items.length === 0) body = h("div", { className: "oui-notice" }, folder.query.trim() ? tx("No results") : folder.currentPath ? tx("Empty folder") : tx("No files in /config"));
  else body = h("div", { className: "oui-list" }, folder.items.map((item) => h(ConfigFileRow, { key: item.path, item, manager })));

  return h(
    Card,
    { className: cx("cfg-card upl-host", dnd.dragging && "is-row-drag"), ...dnd.dropZone },
    h(
      CardHeader,
      { title: tx("Configuration files") },
      h(
        "div",
        { className: "cfg-head-actions" },
        h(ConfigNewMenuButton, { manager }),
        h("button", { onClick: folder.reload, title: tx("Refresh"), "aria-label": tx("Refresh"), className: "oui-btn oui-btn--sm oui-btn--icon" }, h(Icons.Refresh, { size: 18 })),
      ),
    ),
    h(
      "div",
      { className: "cfg-toolbar" },
      h("input", { type: "text", value: folder.query, onChange: (e) => folder.setQuery(e.target.value), placeholder: tx("Search..."), className: "oui-field cfg-toolbar__search" }),
      h(ConfigViewButton, { view: folder.view }),
      h("button", { onClick: folder.goRoot, title: tx("Main folder"), className: cx("oui-chip", dnd.isOver("chip:root") && "is-drop-target"), "aria-label": tx("Main folder"), ...dnd.dropTarget("", "chip:root") }, h(Icons.Folder, { size: 18 })),
      h("button", { onClick: folder.goUp, title: tx("Parent folder"), className: cx("oui-chip", dnd.isOver("chip:up") && "is-drop-target"), "aria-label": tx("Parent folder"), ...dnd.dropTarget(parentPath(folder.currentPath), "chip:up") }, h(Icons.ArrowUp, { size: 18 })),
    ),
    folder.currentPath && h("div", { className: "cfg-path oui-mono" }, "/" + folder.currentPath),
    h(UploadRows, { uploads: manager.uploads }),
    body,
    !folder.loading &&
      (folder.left.backups > 0 || folder.left.hidden > 0) &&
      h(
        "button",
        { type: "button", className: "cfg-left", "data-left": "1", onClick: () => configViewStore.set({ backups: folder.view.backups || folder.left.backups > 0, hidden: folder.view.hidden || folder.left.hidden > 0 }) },
        [folder.left.backups && (folder.left.backups === 1 ? tx("1 backup file") : tx("{count} backup files", { count: folder.left.backups })), folder.left.hidden && tx("{count} hidden", { count: folder.left.hidden })].filter(Boolean).join(" · ") + " — " + tx("show"),
      ),
    h(UploadAnswer, { over: dnd.filesOver, where: tx("Into {folder}", { folder: showPath(folder.currentPath) }) }),
    h("input", manager.fileInput),
    h(ConfigManagerDialogs, { manager }),
  );
}
