/* ============================================================================
   34 · PAGE-WIDE BEHAVIOURS
   Things that belong to the page rather than to a single card:
     · pull-to-refresh (drag down from the top to reload),
     · links to other sites open in a new tab,
     · inputs inside modals scroll into view when the keyboard opens.
   ========================================================================== */

/* ---------------------------------------------------------------------------
   Pull to refresh
   Touch drag from the very top of the page (any scroll container at its top);
   a mouse drag starting in the top 70 px works too, for desktop testing.
   ------------------------------------------------------------------------- */
const PULL = {
  THRESHOLD: 78, // px of (damped) pull needed to trigger the reload
  MAX: 130, // px, hard limit of the damped pull
  DAMPING: 0.55, // finger distance → indicator distance
  START_SLOP: 8, // px of finger movement before a pull starts
  BAR_HEIGHT: 68,
  MOUSE_ZONE: 70, // mouse drag must start in the top 70 px
  RELOAD_DELAY_MS: 320,
};

const PULL_HINT = tx("Pull down to refresh");

/* ---------------------------------------------------------------------------
   Swipe between the phone's pages (1.191.0)
   One finger, sideways: the page follows at a third of the finger, the tab bar's pill follows it fully, and
   letting go past a quarter of the width (or a quick flick) changes page. Touch only, on the window like
   pull-to-refresh, so a mouse never changes page.
   ------------------------------------------------------------------------- */
// controls the settings menu's own swipe (app/59-settings.js) and this one both leave alone
const SWIPE_IGNORE = "input, textarea, select, .set-num, .cal-frame, .cal-loupe, .set-snapshot, .rec-viewer, [data-no-swipe]";
const TAB_SWIPE_IGNORE = SWIPE_IGNORE + ", .oui-hold"; // the hold button of Cancel print: a page change must never start on it
const TAB_SWIPE_LAYERS = ".modal, .confirm-overlay, .sheet-overlay, .screen, .drawer-overlay, .help-overlay, .setup-overlay, .camera-full, .console-full, .photo-viewer";
const TAB_SWIPE = { EDGE: 24, DECIDE: 10, RATIO: 1.5, PAGE: 0.35, BAND: 0.15, FRACTION: 0.25, FLICK_PX: 60, FLICK_MS: 300 };

function scrollsSideways(element) {
  for (let el = element; el && el !== document.body; el = el.parentElement) {
    if (el.scrollWidth > el.clientWidth && /auto|scroll/.test(getComputedStyle(el).overflowX)) return true;
  }
  return false;
}

function useTabSwipe({ enabled, tab, tabs, onSelect }) {
  const latest = useRef(null);
  latest.current = { tab, tabs, onSelect };
  useEffect(() => {
    if (!enabled) return undefined;
    let g = null; // { x, y, t, mode: "" | "swipe" | "scroll", main, nav, dx }
    let backTimer = 0;
    const setVars = (main, nav, dx, at) => {
      if (dx === null) {
        main.style.removeProperty("--swipe-dx");
        nav && nav.style.removeProperty("--swipe-at");
      } else {
        main.style.setProperty("--swipe-dx", dx + "px");
        nav && nav.style.setProperty("--swipe-at", String(at));
      }
    };
    const onEnd = (e) => {
      const swipe = g && g.mode === "swipe" ? g : null;
      g = null;
      if (!swipe) return;
      const { tab: current, tabs: ids, onSelect: select } = latest.current;
      const next = ids[ids.indexOf(current) + (swipe.dx < 0 ? 1 : -1)];
      const far = Math.abs(swipe.dx) > window.innerWidth * TAB_SWIPE.FRACTION;
      const flick = Math.abs(swipe.dx) > TAB_SWIPE.FLICK_PX && Date.now() - swipe.t < TAB_SWIPE.FLICK_MS;
      if (next && (far || flick) && e.type === "touchend") {
        // 1.196: the new page comes in from the side the finger left, like a real slide: drawn now, put on the other
        // side with no transition, then it springs to its place (a cancelled touch never changes page)
        flushSync(() => select(next));
        const side = Math.max(Math.abs(swipe.dx) * TAB_SWIPE.PAGE, window.innerWidth * TAB_SWIPE.BAND);
        swipe.main.style.setProperty("--swipe-dx", (swipe.dx < 0 ? side : -side) + "px");
        void swipe.main.offsetWidth;
      }
      document.body.classList.replace("is-tab-swiping", "is-tab-swipe-back");
      swipe.main.style.setProperty("--swipe-dx", "0px"); // the page springs home, the pill to its tab
      swipe.nav && swipe.nav.style.removeProperty("--swipe-at");
      backTimer = setTimeout(() => {
        document.body.classList.remove("is-tab-swipe-back");
        setVars(swipe.main, swipe.nav, null);
      }, 600); // shortcut: a fixed wait for --oui-dur-spring, the same on every device
    };
    const onStart = (e) => {
      if (g && g.mode === "swipe") onEnd({ type: "touchcancel" }); // a second finger: spring back instead of leaving the page shifted
      g = null;
      if (e.touches.length !== 1 || !e.target.closest) return;
      const point = e.touches[0];
      const main = document.querySelector(".app-main");
      if (!main || point.clientX < TAB_SWIPE.EDGE || point.clientX > window.innerWidth - TAB_SWIPE.EDGE) return;
      if (e.target.closest(TAB_SWIPE_IGNORE) || scrollsSideways(e.target) || document.querySelector(TAB_SWIPE_LAYERS)) return;
      clearTimeout(backTimer);
      document.body.classList.remove("is-tab-swipe-back");
      setVars(main, null, null);
      g = { x: point.clientX, y: point.clientY, t: Date.now(), mode: "", main, nav: document.querySelector(".bottom-nav"), dx: 0 };
    };
    const onMove = (e) => {
      if (!g || g.mode === "scroll") return;
      const point = e.touches[0];
      const dx = point.clientX - g.x;
      const dy = point.clientY - g.y;
      if (g.mode === "") {
        if (Math.hypot(dx, dy) < TAB_SWIPE.DECIDE) return;
        g.mode = Math.abs(dx) > TAB_SWIPE.RATIO * Math.abs(dy) ? "swipe" : "scroll";
        if (g.mode === "swipe") document.body.classList.add("is-tab-swiping");
      }
      if (g.mode !== "swipe") return;
      e.preventDefault();
      const { tab: current, tabs: ids } = latest.current;
      const index = ids.indexOf(current);
      const edge = (dx > 0 && index === 0) || (dx < 0 && index === ids.length - 1);
      g.dx = dx;
      setVars(g.main, g.nav, dx * (edge ? TAB_SWIPE.BAND : TAB_SWIPE.PAGE), edge ? index : index - dx / window.innerWidth);
    };
    window.addEventListener("touchstart", onStart, { passive: true, capture: true });
    window.addEventListener("touchmove", onMove, { passive: false, capture: true });
    window.addEventListener("touchend", onEnd, { passive: true, capture: true });
    window.addEventListener("touchcancel", onEnd, { passive: true, capture: true });
    return () => {
      window.removeEventListener("touchstart", onStart, true);
      window.removeEventListener("touchmove", onMove, true);
      window.removeEventListener("touchend", onEnd, true);
      window.removeEventListener("touchcancel", onEnd, true);
      clearTimeout(backTimer);
      const main = document.querySelector(".app-main"); // a drag cut off by a layout change leaves nothing behind
      if (main) main.style.removeProperty("--swipe-dx");
      const nav = document.querySelector(".bottom-nav");
      if (nav) nav.style.removeProperty("--swipe-at");
      document.body.classList.remove("is-tab-swiping", "is-tab-swipe-back");
    };
  }, [enabled]);
}

/* ---------------------------------------------------------------------------
   A key held down counts once on a button (1.201.17), as a finger does: Enter repeats, Space already presses only
   when it is let go. One rule for every button, so that holding Enter cannot queue moves or extrusions.
   ------------------------------------------------------------------------- */
function useNoKeyRepeat() {
  useEffect(() => {
    const onKeyDown = (e) => e.repeat && e.key === "Enter" && e.target.closest && e.target.closest("button") && e.preventDefault();
    document.addEventListener("keydown", onKeyDown, true);
    return () => document.removeEventListener("keydown", onKeyDown, true);
  }, []);
}

/** Scrollable ancestors of `target`, plus the document and the window. */
function scrollableAncestors(target) {
  const found = [];
  for (let el = target; el && el !== document.body && el !== document.documentElement; el = el.parentElement) {
    const overflowY = window.getComputedStyle(el).overflowY;
    if ((overflowY === "auto" || overflowY === "scroll" || el.scrollHeight > el.clientHeight) && el.scrollTop !== undefined) found.push(el);
  }
  found.push(document.documentElement, window);
  return found;
}

function allAtTop(scrollers) {
  return scrollers.every((scroller) => {
    const top = scroller === window || scroller === document.documentElement ? window.scrollY || document.documentElement.scrollTop || 0 : scroller.scrollTop;
    return top <= 2;
  });
}

function PullToRefresh() {
  const barRef = useRef(null);

  useEffect(() => {
    const bar = barRef.current;
    const text = bar.querySelector(".pull-refresh__text");
    let startY = 0;
    let startX = 0;
    let pulling = false;
    let lastPull = 0;
    let scrollers = [];
    let mouseDown = false;

    const reset = () => {
      pulling = false;
      startY = 0;
      lastPull = 0;
      scrollers = [];
    };

    const showPull = (pull) => {
      bar.style.transform = `translateY(${pull - PULL.BAR_HEIGHT}px)`;
      const ready = pull >= PULL.THRESHOLD;
      bar.classList.toggle("is-ready", ready);
      text.textContent = ready ? tx("Release to refresh") : PULL_HINT;
    };

    const onTouchStart = (e) => {
      if (e.touches.length !== 1) return;
      const target = e.target;
      if (target.closest && target.closest("input, textarea, button, [contenteditable]")) return;
      if (document.querySelector(TAB_SWIPE_LAYERS)) return; // a drag inside a dialog or sheet is not a refresh
      scrollers = scrollableAncestors(target);
      if (!allAtTop(scrollers)) return;
      startY = e.touches[0].clientY;
      startX = e.touches[0].clientX;
      lastPull = 0;
    };

    const onTouchMove = (e) => {
      if (startY === 0) return;
      const sideways = document.body.classList.contains("is-tab-swiping") || Math.abs(e.touches[0].clientX - startX) > Math.abs(e.touches[0].clientY - startY);
      if (!allAtTop(scrollers) || sideways) {
        // the page scrolled during the drag, or the finger went sideways (a page swipe): cancel the pull
        if (pulling) {
          pulling = false;
          bar.style.transform = "translateY(-100%)";
          bar.classList.remove("is-dragging", "is-ready");
          document.body.classList.remove("is-pulling");
        }
        return;
      }
      const diff = e.touches[0].clientY - startY;
      if (diff <= 0 || diff <= PULL.START_SLOP) return;
      pulling = true;
      document.body.classList.add("is-pulling");
      bar.classList.add("is-dragging");
      lastPull = Math.min(diff * PULL.DAMPING, PULL.MAX);
      showPull(lastPull);
      if (lastPull > 10) bar.style.transition = "none";
      if (lastPull > 20) e.preventDefault(); // stop the native bounce
    };

    const finish = () => {
      if (!pulling && lastPull < PULL.THRESHOLD) {
        reset();
        return;
      }
      bar.classList.remove("is-dragging");
      bar.style.transition = "transform var(--oui-dur-base) var(--oui-ease)";
      if (lastPull >= PULL.THRESHOLD && !pageHolds.size) {
        bar.style.transform = "translateY(0)";
        bar.classList.add("is-ready");
        text.textContent = tx("Refreshing...");
        setTimeout(reloadPage, PULL.RELOAD_DELAY_MS);
      } else {
        if (lastPull >= PULL.THRESHOLD) reloadPage(); // held by unsaved changes: says so, does not reload
        bar.style.transform = "translateY(-100%)";
        setTimeout(() => {
          bar.classList.remove("is-ready");
          document.body.classList.remove("is-pulling");
        }, 260);
      }
      reset();
    };

    const onMouseDown = (e) => {
      if (e.clientY > PULL.MOUSE_ZONE || (window.scrollY || 0) > 2 || document.querySelector(TAB_SWIPE_LAYERS)) return;
      mouseDown = true;
      startY = e.clientY;
      scrollers = [window, document.documentElement];
    };
    const onMouseMove = (e) => {
      if (!mouseDown) return;
      const diff = e.clientY - startY;
      if (diff <= PULL.START_SLOP) return;
      pulling = true;
      lastPull = Math.min(diff * PULL.DAMPING, PULL.MAX);
      showPull(lastPull);
    };
    const onMouseUp = () => {
      if (!mouseDown) return;
      mouseDown = false;
      finish();
    };

    window.addEventListener("touchstart", onTouchStart, { passive: true });
    window.addEventListener("touchmove", onTouchMove, { passive: false });
    window.addEventListener("touchend", finish, { passive: true });
    window.addEventListener("touchcancel", finish, { passive: true });
    window.addEventListener("mousedown", onMouseDown);
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("touchstart", onTouchStart);
      window.removeEventListener("touchmove", onTouchMove);
      window.removeEventListener("touchend", finish);
      window.removeEventListener("touchcancel", finish);
      window.removeEventListener("mousedown", onMouseDown);
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, []);

  return h(
    "div",
    { className: "pull-refresh", ref: barRef },
    h("span", { className: "pull-refresh__arrow" }, "↓"),
    h("span", { className: "pull-refresh__spinner" }),
    h("span", { className: "pull-refresh__text" }, PULL_HINT),
  );
}

/* ---------------------------------------------------------------------------
   External links open in a new tab
   ------------------------------------------------------------------------- */
function openExternalLinkInNewTab(anchor) {
  const href = anchor.getAttribute("href");
  if (!href) return;
  try {
    const url = new URL(href, document.baseURI);
    if ((url.protocol === "http:" || url.protocol === "https:") && url.host !== location.host) {
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
    }
  } catch (e) {}
}

function useExternalLinksInNewTab() {
  useEffect(() => {
    document.querySelectorAll("a[href]").forEach(openExternalLinkInNewTab);
    const onClick = (e) => {
      const anchor = e.target && e.target.closest && e.target.closest("a[href]");
      if (anchor) openExternalLinkInNewTab(anchor);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);
}

/* ---------------------------------------------------------------------------
   Keep focused inputs visible
   Inputs inside a modal scroll to the middle of the screen once the on-screen
   keyboard has opened; the console input does the same, slightly sooner.
   ------------------------------------------------------------------------- */
const MODAL_INPUT_SCROLL_DELAY_MS = 350;
const CONSOLE_INPUT_SCROLL_DELAY_MS = 300;

function scrollIntoViewSoon(element, delay) {
  setTimeout(() => {
    try {
      element.scrollIntoView({ block: "center", behavior: "smooth" });
    } catch (e) {}
  }, delay);
}

function useModalInputScroll() {
  useEffect(() => {
    const onFocusIn = (e) => {
      const target = e.target;
      if (target.matches && target.matches(".modal input")) scrollIntoViewSoon(target, MODAL_INPUT_SCROLL_DELAY_MS);
    };
    document.addEventListener("focusin", onFocusIn);
    return () => document.removeEventListener("focusin", onFocusIn);
  }, []);
}
