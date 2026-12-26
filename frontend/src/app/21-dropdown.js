/* ============================================================================
   21 · DROPDOWN MENU
   A small glass menu that opens under its trigger button, or above it when
   the screen has no room below (the floating tab bar is covered only in a very
   low window). A tap outside, Escape or scrolling the page closes it.
     const menu = useDropdown();
     h("button", { ref: menu.anchorRef, onClick: menu.toggle }, "Open")
     h(DropdownMenu, { menu }, h(MenuItem, { ... }))
   ========================================================================== */

const MENU_GAP_PX = 8; // between trigger and menu
const MENU_EDGE_PX = 12; // minimum distance from the left and right screen edges
const MENU_TOP_CLEARANCE_PX = 76; // the fixed top bar
const MENU_BOTTOM_CLEARANCE_PX = 100; // the floating tab bar and its margin
const MENU_MIN_WIDTH_PX = 280;
const MENU_MIN_ROOM_PX = 240; // with less than this above and below, a menu that needs more goes over the trigger
const MENU_SEARCH_FROM = 11; // more choices than 10: a search field at the top
const MENU_ITEMS = ".oui-menu__item:not(:disabled):not([hidden])";
const MENU_SCROLL_GUARD_MS = 250; // a browser that scrolls the trigger into view reports it just after the tap opened the menu

function useDropdown() {
  const [open, setOpen] = useState(false);
  const anchorRef = useRef(null);
  return { open, anchorRef, toggle: () => setOpen((value) => !value), close: () => setOpen(false) };
}

/**
 * Where the menu goes: left or right aligned with the trigger, below it or above it, whichever fits. When neither has room (a phone
 * with its keyboard open or on its side) or the trigger is out of sight: at the top of the window, over the trigger.
 */
function placeMenu(anchor, menu) {
  const trigger = anchor.getBoundingClientRect();
  const view = window.visualViewport; // what a phone's keyboard leaves of the window
  const viewEnd = view.offsetTop + view.height;
  const width = Math.min(Math.max(trigger.width, MENU_MIN_WIDTH_PX), window.innerWidth - 2 * MENU_EDGE_PX);
  const alignRight = trigger.left + trigger.width / 2 > window.innerWidth / 2;
  const left = clamp(alignRight ? trigger.right - width : trigger.left, MENU_EDGE_PX, window.innerWidth - width - MENU_EDGE_PX);

  const roomBelow = viewEnd - trigger.bottom - MENU_GAP_PX - MENU_BOTTOM_CLEARANCE_PX;
  const roomAbove = trigger.top - view.offsetTop - MENU_GAP_PX - MENU_TOP_CLEARANCE_PX;
  const below = menu.scrollHeight <= roomBelow || roomBelow >= roomAbove;
  const room = below ? roomBelow : roomAbove;
  const outOfSight = trigger.top > viewEnd || trigger.bottom < view.offsetTop;
  if (outOfSight || room < Math.min(menu.scrollHeight, MENU_MIN_ROOM_PX))
    return { left, width, top: view.offsetTop + MENU_EDGE_PX, bottom: "auto", maxHeight: view.height - 2 * MENU_EDGE_PX, transformOrigin: "top" };
  return {
    left,
    width,
    // above: anchored by its bottom edge, so a search that shortens the list does not leave it hanging off the trigger
    top: below ? trigger.bottom + MENU_GAP_PX : "auto",
    bottom: below ? "auto" : window.innerHeight - trigger.top + MENU_GAP_PX,
    maxHeight: room,
    transformOrigin: (alignRight ? "right " : "left ") + (below ? "top" : "bottom"),
  };
}

function DropdownMenu({ menu, children }) {
  const { open, anchorRef, close } = menu;
  const menuRef = useRef(null);
  const searchRef = useRef(null);
  const [position, setPosition] = useState(null);
  const [searching, setSearching] = useState(false);
  const [query, setQuery] = useState("");
  const [empty, setEmpty] = useState(false);

  useLayoutEffect(() => {
    if (!open || !menuRef.current) return;
    setSearching(menuRef.current.querySelectorAll(".oui-menu__item").length >= MENU_SEARCH_FROM);
  }, [open]);

  const place = () => setPosition(open && anchorRef.current && menuRef.current ? placeMenu(anchorRef.current, menuRef.current) : null);
  useLayoutEffect(place, [open, searching]);

  // the search hides the choices that do not match (a hidden item is skipped by the arrows)
  useEffect(() => {
    if (!open || !menuRef.current) return;
    const wanted = query.trim().toLowerCase();
    let shown = 0;
    menuRef.current.querySelectorAll(".oui-menu__item").forEach((item) => {
      const match = !wanted || item.textContent.toLowerCase().includes(wanted);
      item.hidden = !match;
      if (match) shown += 1;
    });
    menuRef.current.querySelectorAll(".oui-menu__label").forEach((label) => (label.hidden = !!wanted));
    setEmpty(shown === 0);
  }, [open, query, searching]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      return;
    }
    const openedAt = Date.now();
    const closeOnEscape = (event) => {
      if (event.key !== "Escape") return;
      close();
      if (anchorRef.current) anchorRef.current.focus({ preventScroll: true });
    };
    // 1.206.1: a phone's keyboard makes the window lower and can scroll the page. The menu is placed again: it used to close, and
    // nothing could be chosen from a list with a search. A finger that scrolls the page closes it from the scrim
    const onPageScroll = (event) => {
      if (!event.target.contains(anchorRef.current)) return; // the menu's own list, or a box elsewhere (the console following its last line)
      if (touchScreen()) place();
      else if (Date.now() - openedAt > MENU_SCROLL_GUARD_MS) close();
    };
    document.addEventListener("keydown", closeOnEscape);
    window.addEventListener("scroll", onPageScroll, true);
    window.visualViewport.addEventListener("resize", place);
    return () => {
      document.removeEventListener("keydown", closeOnEscape);
      window.removeEventListener("scroll", onPageScroll, true);
      window.visualViewport.removeEventListener("resize", place);
    };
  }, [open]);

  // the keys work from the first one: focus goes to the search field, or to the menu itself (on a touch screen too: the field would open the keyboard)
  const placed = !!position;
  useEffect(() => {
    if (!open || !placed) return;
    const target = (!touchScreen() && searchRef.current) || menuRef.current;
    if (target) target.focus({ preventScroll: true });
  }, [open, placed]);

  const onKeyDown = (event) => {
    const items = Array.from(menuRef.current.querySelectorAll(MENU_ITEMS));
    const at = items.indexOf(document.activeElement);
    const inSearch = event.target === searchRef.current;
    const go = (index) => {
      event.preventDefault();
      if (index < 0 && searchRef.current) searchRef.current.focus();
      else if (items.length) items[(index + items.length) % items.length].focus();
    };
    if (event.key === "ArrowDown") go(at + 1);
    else if (event.key === "ArrowUp") go(at < 0 ? items.length - 1 : at - 1);
    else if (event.key === "Home" && !inSearch) go(0);
    else if (event.key === "End" && !inSearch) go(items.length - 1);
    else if (event.key === "Enter" && inSearch && items[0]) {
      event.preventDefault();
      items[0].click();
    } else if (event.key === "Tab") {
      close();
      if (anchorRef.current) anchorRef.current.focus({ preventScroll: true });
    }
  };

  // 1.63: on the page's body: inside the top bar (backdrop-filter) the scrim covered only the bar, so a tap outside did
  // not close the menu, and the menu's own blur saw nothing behind it (it looked almost transparent)
  return createPortal(
    h(
      Presence,
      null,
      open &&
        h(
          React.Fragment,
          null,
          h("div", { className: "oui-menu-scrim", onClick: close, onTouchMove: close, onContextMenu: (event) => event.preventDefault() }),
          h(
            "div",
            { ref: menuRef, className: "oui-menu", role: "menu", tabIndex: -1, onKeyDown, "data-flip": position && position.top === "auto" ? "up" : "down", style: position || { visibility: "hidden" } },
            searching && h("input", { ref: searchRef, type: "search", className: "oui-field oui-menu__search", placeholder: tx("Search"), "aria-label": tx("Search"), autoComplete: "off", value: query, onChange: (event) => setQuery(event.target.value) }),
            children,
            searching && empty && h("div", { className: "oui-menu__empty", role: "status" }, tx("Nothing found")),
          ),
        ),
    ),
    document.body,
  );
}

/** A choice field that opens the menu: shows the chosen option (else `placeholder`), flips, searches past 10 options. options: [{ id, label }]. */
function DropdownSelect({ value, options, onChange, label, placeholder, className, note, ...rest }) {
  const menu = useDropdown();
  const chosen = options.find((option) => option.id === value);
  return h(
    React.Fragment,
    null,
    h(
      "button",
      { type: "button", ref: menu.anchorRef, className: cx("oui-field oui-select", menu.open && "is-open", className), "aria-haspopup": "menu", "aria-expanded": menu.open, "aria-label": label, onClick: menu.toggle, ...rest },
      h("span", { className: "oui-select__value" }, chosen ? chosen.label : placeholder || ""),
      h("span", { className: cx("menu-chevron", menu.open && "is-open"), "aria-hidden": "true" }, h(Icons.Chevron, { size: 18 })),
    ),
    h(
      DropdownMenu,
      { menu },
      note && h(MenuLabel, null, note),
      options.map((option) =>
        h(
          "button",
          { key: option.id, type: "button", className: "oui-menu__item oui-menu__item--option", role: "menuitemradio", "aria-checked": option.id === value, "data-value": option.id, onClick: () => (menu.close(), option.id !== value && onChange(option.id)) },
          h("span", { className: "oui-menu__check" }, option.id === value && h(Icons.Check, { size: 16 })),
          h("span", { className: "oui-menu__title" }, option.label),
        ),
      ),
    ),
  );
}

/** One choice of a menu: round icon, title, a line of explanation. `disabled` greys it out (say why in `subtitle`). */
function MenuItem({ icon, title, subtitle, disabled, onClick }) {
  return h(
    "button",
    { className: "oui-menu__item", role: "menuitem", disabled, onClick },
    h("span", { className: "oui-menu__icon" }, icon),
    h("span", { className: "oui-menu__text" }, h("span", { className: "oui-menu__title" }, title), subtitle && h("span", { className: "oui-menu__sub" }, subtitle)),
  );
}

/** Small caption that groups the items under it. */
const MenuLabel = ({ children }) => h("div", { className: "oui-menu__label" }, children);
