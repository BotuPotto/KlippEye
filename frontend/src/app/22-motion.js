/* ============================================================================
   22 · MOTION
   Two small helpers that give the interface its movement; the curves, times and
   keyframes are in css/00-tokens.css and css/22-motion.css.

   · Presence  keeps a layer (dialog, sheet, menu, full-screen editor) on screen
               for one exit animation after the code that shows it has let go.
   · Collapse  opens and closes a section with a height transition.

   Both render nothing extra while closed, so a page at rest has the same DOM as
   before. With "reduce motion" on, the times in the stylesheet drop to 1 ms.
   ========================================================================== */

/** How long a layer needs to leave. Keep in step with --oui-dur-exit (css/00-tokens.css). */
const LAYER_EXIT_MS = 150;
/** How long a section needs to fold: the spring's length (1.199.0: it was 350 ms, so the content went before the fold ended). */
const collapseMs = () => parseFloat(motionToken("--oui-dur-spring", "550")) || 550;

/**
 * Use:  h(Presence, null, open && h(Dialog, ...))
 * While `children` is falsy the last thing that was shown stays for LAYER_EXIT_MS, inside a wrapper without a
 * box of its own that is marked data-presence="leaving"; css/22-motion.css plays the exit and ignores the taps.
 */
function Presence({ children, exitMs = LAYER_EXIT_MS }) {
  const present = Boolean(children);
  const last = useRef(children);
  const [alive, setAlive] = useState(present);
  if (present) last.current = children;

  useEffect(() => {
    if (present) {
      setAlive(true);
      return undefined;
    }
    const timer = setTimeout(() => setAlive(false), exitMs);
    return () => clearTimeout(timer);
  }, [present]);

  if (!present && !alive) return null;
  return h("div", { className: "oui-presence", "data-presence": present ? "present" : "leaving" }, last.current);
}

/**
 * Use:  h(Collapse, { open }, content)
 * The wrapper is always there (that is what lets the height move); the content is mounted while open and for
 * the time it takes to fold. A section that starts open does not animate.
 */
function Collapse({ open, children }) {
  const [alive, setAlive] = useState(open);
  const last = useRef(children);
  if (open) last.current = children;

  useEffect(() => {
    if (open) {
      setAlive(true);
      return undefined;
    }
    const timer = setTimeout(() => setAlive(false), collapseMs());
    return () => clearTimeout(timer);
  }, [open]);

  return h("div", { className: cx("oui-collapse", open && "is-open") }, h("div", { className: "oui-collapse__inner" }, (open || alive) && last.current));
}

/* ---------------------------------------------------------------------------
   1.134: things come from where they were touched, and move instead of jumping
   ------------------------------------------------------------------------- */

/** The spring of css/00-tokens.css (curve and length), for the motions made here in code. */
function springTiming() {
  const css = getComputedStyle(document.documentElement);
  return { easing: css.getPropertyValue("--oui-spring").trim() || "ease-out", duration: parseFloat(css.getPropertyValue("--oui-dur-spring")) || 550 };
}

/** A colour token for a canvas, which cannot use var(): read from `el` (a dark island gives its own, as the page does). */
function tokenColor(name, el) {
  return getComputedStyle(el || document.documentElement).getPropertyValue(name).trim();
}

/** A duration or curve of css/00-tokens.css by name, for the motions made here in code (reduced motion makes it 1 ms). */
function motionToken(name, fallback) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

/* ---------------------------------------------------------------------------
   1.161.0: small motions. A button that changes state morphs, a row that goes flies out, the gap closes.
   ------------------------------------------------------------------------- */

/**
 * A button that changes state (Copy → Copied): its width runs from the old size to the new one with the spring and
 * the icon pops in, instead of the label being swapped. Only the width of this one button is animated (as Collapse
 * animates a height); the label keeps one line while it does.
 * `busy` shows the spinner in place of the icon (and sets aria-busy) while a request runs.
 * Use:  h(MorphButton, { busy, done, icon, doneIcon, label, doneLabel, className, onClick })
 */
function MorphButton({ busy, done, icon, doneIcon, label, doneLabel, className, ...props }) {
  const ref = useRef(null);
  const was = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    const width = el.getBoundingClientRect().width;
    const before = was.current;
    was.current = width;
    if (before === null) return; // the first look is not a change
    el.setAttribute("data-morphed", "1"); // from now on the icon and label come in with a small motion (css/22-motion.css)
    if (Math.abs(width - before) > 1 && el.animate) {
      const timing = springTiming();
      el.animate([{ width: before + "px" }, { width: width + "px" }], timing);
    }
  }, [done, busy]);
  const shown = busy ? h("span", { className: "ke-spin oui-morph__spin" }, h(Icons.Refresh, { size: 14 })) : done ? doneIcon : icon;
  return h("button", { type: "button", ref, className: cx("oui-morph", className), "aria-busy": busy || undefined, ...props }, h("span", { key: done ? "done" : "idle", className: "oui-morph__swap" }, h("span", { className: "oui-morph__icon" }, shown), done ? doneLabel : label));
}

/**
 * A button that needs a hold (Cancel print): the fill grows over `holdMs` while a pointer is down, then onHold() runs once.
 * A pointer released, moved away or taken over by a scroll (pointercancel) earlier does nothing but show `hint` for 3 s.
 * A click with detail 0 (keyboard, screen reader) runs onPress() instead, so it never acts at once. The timer is cleared
 * when the button goes, so a page change in the middle of a hold never fires it.
 * Use:  h(HoldButton, { holdMs, onHold, onPress, hint, className, children })
 */
const HOLD_HINT_MS = 3000;
const HOLD_SLOP_PX = 10;
function HoldButton({ holdMs, onHold, onPress, hint, className, disabled, children }) {
  const [holding, setHolding] = useState(false);
  const [showHint, setShowHint] = useState(false);
  const hold = useRef(0);
  const hintTimer = useRef(0);
  const from = useRef({ x: 0, y: 0 });
  useEffect(() => () => { clearTimeout(hold.current); clearTimeout(hintTimer.current); }, []);
  const start = (e) => {
    if (e.button || !e.isPrimary || hold.current) return; // a second finger must not start (and lose) a second timer
    clearTimeout(hintTimer.current);
    from.current = { x: e.clientX, y: e.clientY };
    setShowHint(false);
    setHolding(true);
    hold.current = setTimeout(() => {
      hold.current = 0;
      setHolding(false);
      if (navigator.vibrate) navigator.vibrate(20);
      onHold();
    }, holdMs);
  };
  const stop = () => {
    if (!hold.current) return; // not held, or already done
    clearTimeout(hold.current);
    hold.current = 0;
    setHolding(false);
    setShowHint(true);
    hintTimer.current = setTimeout(() => setShowHint(false), HOLD_HINT_MS);
  };
  return h(
    "button",
    {
      type: "button",
      disabled,
      className: cx("oui-hold", holding && "is-holding", className),
      style: { "--oui-hold-ms": holdMs + "ms" },
      "aria-label": children, // the name stays while the label says «Hold…»
      onPointerDown: start,
      onPointerUp: stop,
      onPointerLeave: stop,
      // a touch is captured by the button: no pointerleave and (touch-action none) no pointercancel, so a finger that slides away is caught here
      onPointerMove: (e) => hold.current && Math.hypot(e.clientX - from.current.x, e.clientY - from.current.y) > HOLD_SLOP_PX && stop(),
      onPointerCancel: stop,
      onContextMenu: (e) => e.preventDefault(),
      onClick: (e) => { if (e.detail === 0) onPress(); },
    },
    h("span", { className: "oui-hold__fill", "aria-hidden": "true" }),
    h("span", { className: "oui-hold__label" }, holding ? tx("Hold…") : children),
    showHint && h("span", { className: "oui-hold__hint", role: "status" }, hint),
  );
}

/** How long a removed row needs to fly out and for the gap to close (--oui-dur-bar, 450 ms; 1 ms with reduced motion). */
function rowExitMs() {
  return parseFloat(motionToken("--oui-dur-bar", "450")) || 450;
}
/** Keys of the rows whose removal was asked for by the person: only those fly out (a filter or a reload just changes the list). */
const rowExitMarks = new Set();
function markRowExit(key) {
  rowExitMarks.add(key);
  setTimeout(() => rowExitMarks.delete(key), 30000);
}

/**
 * The rows of a list, with the ones that just went kept for one exit. A row goes through the exit only when
 * markRowExit(prefix + key) was called before it left the list (or `always`). Each row of the result is
 * { key, item, leaving }; a leaving row gets `ref: rowExitRef` and `is-leaving`, and rowExitRef plays the flight.
 */
function useRowExit(items, keyOf, prefix = "", always = false) {
  const before = useRef([]);
  const going = useRef(new Map());
  const [, redraw] = useState(0);
  const now = items.map((item) => ({ key: keyOf(item), item, leaving: false }));
  const keys = new Set(now.map((row) => row.key));
  before.current.forEach((row, at) => {
    if (keys.has(row.key) || going.current.has(row.key)) return;
    if (!always && !rowExitMarks.delete(prefix + row.key)) return;
    going.current.set(row.key, { item: row.item, at });
    setTimeout(() => {
      going.current.delete(row.key);
      redraw((n) => n + 1);
    }, rowExitMs() + 30);
  });
  keys.forEach((key) => going.current.delete(key)); // it came back
  before.current = now;
  const rows = now.slice();
  [...going.current.entries()].sort((a, b) => a[1].at - b[1].at).forEach(([key, row]) => rows.splice(Math.min(row.at, rows.length), 0, { key, item: row.item, leaving: true }));
  return rows;
}

/** A row leaves: it slides out and fades, and its height, padding and the gap above close. Returns the motion. */
function flyOut(el) {
  if (!el.animate) return null;
  const style = getComputedStyle(el);
  const parent = getComputedStyle(el.parentElement);
  const tile = parent.display === "grid" && parent.gridTemplateColumns.trim().includes(" "); // a tile of a grid (the files) only shrinks and fades: its cell cannot close
  const gap = parseFloat(parent.rowGap) || 0;
  const box = el.getBoundingClientRect();
  if (tile) return el.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(0.6)" }], { duration: rowExitMs(), easing: motionToken("--oui-ease-in", "ease-in"), fill: "forwards" });
  el.style.boxSizing = "border-box";
  el.style.overflow = "hidden";
  const shut = { height: "0px", minHeight: "0px", opacity: 0, transform: "translateX(48px)", paddingTop: "0px", paddingBottom: "0px", marginTop: "0px", marginBottom: -gap + "px", borderTopWidth: "0px", borderBottomWidth: "0px" };
  const open = { height: box.height + "px", minHeight: box.height + "px", opacity: 1, transform: "none", paddingTop: style.paddingTop, paddingBottom: style.paddingBottom, marginTop: style.marginTop, marginBottom: style.marginBottom, borderTopWidth: style.borderTopWidth, borderBottomWidth: style.borderBottomWidth };
  return el.animate([open, shut], { duration: rowExitMs(), easing: motionToken("--oui-ease-in", "ease-in"), fill: "forwards" });
}
/** The ref of a row that useRowExit keeps for its exit. */
const rowExitRef = (el) => void (el && flyOut(el));

/* A dialog grows out of the point that was tapped: its transform-origin goes there as it is added (css/22-motion.css,
   oui-pop). The box is read with the animation switched off for a moment, or the half-grown size would be read. */
let lastTap = null;
const GROW_FROM_TAP = ".modal-card, .confirm-card, .sheet-card, .help-sheet, .camera-full, .console-full, .photo-viewer";
document.addEventListener("pointerdown", (event) => (lastTap = { x: event.clientX, y: event.clientY, at: Date.now() }), true);
if (typeof MutationObserver === "function") {
  new MutationObserver((records) => {
    if (!lastTap || Date.now() - lastTap.at > 1000) return;
    for (const record of records)
      for (const node of record.addedNodes) {
        if (node.nodeType !== 1) continue;
        const cards = node.matches(GROW_FROM_TAP) ? [node] : node.querySelectorAll(GROW_FROM_TAP);
        for (const card of cards) {
          card.style.animation = "none";
          const box = card.getBoundingClientRect();
          card.style.transformOrigin = lastTap.x - box.left + "px " + (lastTap.y - box.top) + "px";
          card.style.animation = "";
        }
      }
  }).observe(document.body, { childList: true, subtree: true });
}

/* 1.199.0: a tapped switch's knob stretches on its way and lands round. `scale` is a property of its own, so the
   transition of the knob's transform (the move, css/22-motion.css) goes on underneath. */
document.addEventListener("click", (event) => {
  const control = event.target.closest && event.target.closest("button, label");
  const knob = control && control.querySelector(".oui-switch__knob");
  if (knob && knob.animate) knob.animate([{ scale: "1" }, { scale: "1.3 0.88", offset: 0.35 }, { scale: "1" }], { duration: parseFloat(motionToken("--oui-dur-slow", "350")) || 350, easing: motionToken("--oui-ease", "ease-out") });
});

/* ---------------------------------------------------------------------------
   1.202.0: every pill moves like the tab bar's. When the chosen one of a group changes, the pill starts on the old one and
   stretches over: the edge on the side it goes to runs ahead, the other follows. The pill is the ::before of the chosen one
   (css/22-motion.css), so at rest nothing is measured; here the class that marks the choice is watched, whatever drew it.
   ------------------------------------------------------------------------- */
/** What has a pill, and the class of the chosen one. The same list draws the pill in css/22-motion.css: change both. */
const PILLS = {
  ".oui-segmented > button": "is-selected",
  ".oui-chip": "is-selected",
  ".set-entry": "is-active",
  ".accent-swatch": "is-on",
  ".look-choice": "is-on",
  ".cal-target": "is-current",
  ".mmu-gate": "is-chosen",
  ".exclude-list__row": "is-chosen",
  ".file-card": "is-selected",
  ".history-row": "is-selected",
};
const PILL_KINDS = Object.keys(PILLS);
function slidePill(from, to) {
  const a = from.getBoundingClientRect();
  const b = to.getBoundingClientRect();
  const across = Math.abs(b.left - a.left) > 1;
  const down = Math.abs(b.top - a.top) > 1;
  if (!a.width || !b.width || (!across && !down)) return;
  const edges = { left: a.left - b.left, right: b.right - a.right, top: a.top - b.top, bottom: b.bottom - a.bottom };
  for (const edge of Object.keys(edges)) to.style.setProperty("--from-" + edge, edges[edge] + "px");
  from.setAttribute("data-slide", "gone"); // the old pill left: it does not fade out behind the new one
  to.setAttribute("data-slide", across && down ? "free" : across ? (b.left > a.left ? "fwd" : "back") : b.top > a.top ? "down" : "up");
}
if (typeof MutationObserver === "function") {
  new MutationObserver((records) => {
    const seen = new Set();
    const off = [];
    const on = [];
    for (const { target, oldValue } of records) {
      const kind = !seen.has(target) && PILL_KINDS.find((selector) => target.matches(selector));
      if (!kind) continue;
      seen.add(target); // the first record of an element has its class from before the change
      const was = (" " + oldValue + " ").includes(" " + PILLS[kind] + " ");
      if (was !== target.classList.contains(PILLS[kind])) (was ? off : on).push({ el: target, kind });
    }
    for (const { el, kind } of on) {
      // its own group first (the same parent), then a list made of groups (the settings menu, the gates)
      for (let a = el.parentElement, up = 1; a && up < 4; a = a.parentElement, up++) {
        const from = off.find((one) => one.kind === kind && a.contains(one.el));
        if (from) {
          slidePill(from.el, el);
          break;
        }
      }
    }
  }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ["class"], attributeOldValue: true });
}

/* ---------------------------------------------------------------------------
   1.202.0: every list moves like the queue, every button like «Copy». A tap in a list remembers the row and where its rows
   are; when the page changes, the row flies out if it is the one that left, the others slide to their new places, a single
   new one rises in. A reload or a filter still just changes the list. A button whose words change after its tap runs to its
   new width while they fade in.
   ------------------------------------------------------------------------- */
const ROW_LISTS = ".oui-list, .fn-folds, .fn-fold__body, .set-group, .drawer__body, .queue-list, .schedule-list, .timelapse-list, .maintenance-list, .material-list";
const TAP_LASTS_MS = 30000; // a question and the printer's answer may come in between
const placesOf = (list) => new Map([...list.children].map((el) => [el, el.offsetTop]));
let tapped = null; // { at, lists: list → { row, places }, button, words, width }
document.addEventListener(
  "click",
  (event) => {
    const at = event.target.closest ? event.target : event.target.parentElement;
    if (!at) return;
    const layer = at.closest('[role="dialog"], [role="alertdialog"]');
    const button = at.closest(".oui-btn:not(.oui-morph, .oui-hold)");
    let lists = new Map(); // a row can hold a list of its own: any of them may change (a question may be drawn inside the row it is about)
    for (let list = at.closest(ROW_LISTS); list && !(layer && list.contains(layer)); list = list.parentElement.closest(ROW_LISTS)) lists.set(list, { row: [...list.children].find((el) => el.contains(at)), places: placesOf(list) });
    if (!lists.size && layer && tapped) lists = tapped.lists; // the answer to a question is still about the row tapped before it
    tapped = { at: Date.now(), lists, button, words: button && button.textContent, width: button && button.offsetWidth };
  },
  true,
);
function moveList(records) {
  const nodes = (kind, target) => records.filter((one) => one.target === target).flatMap((one) => [...one[kind]]).filter((el) => el.nodeType === 1 && !el.matches(".oui-presence")); // a layer has its own motion
  for (const target of new Set(records.filter((one) => one.type === "childList" && one.target.matches && one.target.matches(ROW_LISTS)).map((one) => one.target))) {
    const { row, places } = tapped.lists.get(target) || {};
    const added = nodes("addedNodes", target).filter((el) => el.isConnected && !el.classList.contains("is-leaving")); // not the copies made below
    const gone = nodes("removedNodes", target).filter((el) => !el.isConnected);
    if (row && gone.includes(row) && !added.length && target.children.length && !row.classList.contains("is-leaving")) {
      // React has taken the row away: a copy of it, out of reach, plays the exit in its place (useRowExit has kept its own)
      const next = records.find((one) => one.target === target && [...one.removedNodes].includes(row)).nextSibling;
      const copy = row.cloneNode(true);
      copy.querySelectorAll(".oui-presence").forEach((layer) => layer.remove());
      for (const el of [copy, ...copy.querySelectorAll("[id]")]) el.removeAttribute("id");
      for (const name of copy.getAttributeNames()) if (name.startsWith("data-")) copy.removeAttribute(name);
      copy.inert = true;
      copy.setAttribute("aria-hidden", "true");
      copy.classList.add("is-leaving");
      target.insertBefore(copy, next && next.parentNode === target ? next : null);
      const motion = flyOut(copy);
      if (motion) motion.onfinish = motion.oncancel = () => copy.remove();
      else copy.remove();
    } else if (places && added.some((el) => places.has(el))) {
      const timing = springTiming();
      for (const el of target.children) {
        const shift = places.has(el) ? places.get(el) - el.offsetTop : 0;
        if (Math.abs(shift) > 1 && el.animate) el.animate([{ transform: "translateY(" + shift + "px)" }, { transform: "none" }], timing);
      }
      tapped.lists.set(target, { row, places: placesOf(target) });
    } else if (added.length === 1 && !gone.length && target.children.length > 1 && added[0].animate) {
      added[0].animate([{ opacity: 0, transform: "translateY(14px)" }, { opacity: 1, transform: "none" }], springTiming());
    }
  }
}
function morphTapped() {
  const { button, words, run } = tapped;
  if (!button || !button.isConnected || !button.animate || button.textContent === words) return;
  const from = run && run.playState === "running" ? button.offsetWidth : tapped.width; // an answer that comes at once: from where it has got to
  if (run) run.cancel();
  const width = button.offsetWidth;
  button.animate([{ color: "transparent", offset: 0 }], { duration: parseFloat(motionToken("--oui-dur-fast", "150")) || 150 });
  const keep = { overflow: "hidden", whiteSpace: "nowrap" }; // one line while it runs
  if (Math.abs(width - from) > 1) tapped.run = button.animate([{ width: from + "px", ...keep }, { width: width + "px", ...keep }], springTiming());
  Object.assign(tapped, { words: button.textContent, width });
}
if (typeof MutationObserver === "function") {
  new MutationObserver((records) => {
    if (!tapped || Date.now() - tapped.at > TAP_LASTS_MS) return;
    moveList(records);
    morphTapped();
  }).observe(document.body, { childList: true, characterData: true, subtree: true });
}

/**
 * The cards of a page slide to their new places when `moment` changes (the ones that arrive rise by themselves:
 * css/22-motion.css). A card is known by the data-slot of its wrapper; places are taken after every
 * render with offsetTop, which neither scrolling nor a running animation changes.
 */
function useCardMorph(listRef, moment) {
  const places = useRef(new Map());
  const keyOf = (el) => el.getAttribute("data-slot");
  useLayoutEffect(() => {
    const list = listRef.current;
    if (!list || !places.current.size) return;
    const timing = springTiming();
    for (const el of list.children) {
      const was = places.current.get(keyOf(el));
      const shift = was === undefined ? 0 : was - el.offsetTop;
      if (Math.abs(shift) > 1 && el.animate) el.animate([{ transform: "translateY(" + shift + "px)" }, { transform: "none" }], timing);
    }
  }, [moment]);
  useLayoutEffect(() => {
    const list = listRef.current;
    if (list) places.current = new Map([...list.children].map((el) => [keyOf(el), el.offsetTop]));
  });
}
