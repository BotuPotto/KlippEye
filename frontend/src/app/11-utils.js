/* ============================================================================
   11 · UTILITIES
   Small, dependency-free helpers.
   ========================================================================== */

const noop = () => {};

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
/** A number typed by hand, with a point or a comma; NaN for an empty box or anything else. */
const parseDecimal = (text) => {
  const clean = String(text).trim().replace(",", ".");
  return clean === "" ? NaN : Number(clean);
};

/** True when the main pointer is a finger: a text field that takes the focus there opens the keyboard. */
const touchScreen = () => typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Sign-prefixed number: 5 -> "+5", -5 -> "-5". */
const signed = (n) => (n > 0 ? "+" : "") + n;

/** localStorage that never throws (private mode, blocked storage, ...). */
const storage = {
  get(key) {
    try {
      return localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  },
  set(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (e) {}
  },
  remove(key) {
    try {
      localStorage.removeItem(key);
    } catch (e) {}
  },
  getJson(key) {
    try {
      return JSON.parse(localStorage.getItem(key));
    } catch (e) {
      return null;
    }
  },
};

/** Scroll the page back to the top (used when switching tab). */
function scrollPageToTop() {
  try {
    window.scrollTo({ top: 0, left: 0, behavior: "auto" });
    document.documentElement.scrollTop = 0;
    document.body.scrollTop = 0;
    const main = document.querySelector("main");
    if (main) main.scrollTop = 0;
  } catch (e) {}
}

/** Clock time as shown in the console, e.g. "10:53:21". */
/** 1.120: the decimal separator of the dashboard's language ("," in Italian, "." in English...), for numbers shown as text. */
const DECIMAL_SEPARATOR = (() => {
  try {
    return (1.5).toLocaleString(LOCALE).replace(/\d/g, "") || ".";
  } catch (error) {
    return ".";
  }
})();
const decimalText = (value) => String(value).replace(".", DECIMAL_SEPARATOR);
const numberFormatters = new Map(); // one for each number of digits: making one costs more than using it, and lists ask at every redraw
const fixedFormatter = (digits) => numberFormatters.get(digits) || numberFormatters.set(digits, new Intl.NumberFormat(LOCALE, { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: false })).get(digits);
/** A number shown as text, in the dashboard's language ("12,5" in Italian). No digits: the number as it is. Values in inputs and G-code keep ".". */
const formatNumber = (value, digits) =>
  value === null || value === undefined ? "–" : // 1.201.6: not read yet, not 0
  digits === undefined ? decimalText(value) : fixedFormatter(digits).format(Number(value));
const localTimeString = () => new Date().toLocaleTimeString(LOCALE);

/** Formats a Unix timestamp (seconds) as HH:MM:SS for the console. */
const consoleTimeFormatter = new Intl.DateTimeFormat(LOCALE, { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
function formatUnixTime(unixSeconds) {
  try {
    return consoleTimeFormatter.format(new Date((unixSeconds || 0) * 1000));
  } catch (e) {
    return "";
  }
}
