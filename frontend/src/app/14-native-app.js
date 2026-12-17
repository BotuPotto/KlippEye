/* ============================================================================
   14 · ANDROID APP
   The dashboard also runs inside the KlippEye Android app, which is a WebView. A
   plain WebView does not open a file chooser for a file input and does not
   download anything, so the app does both itself and says so by adding
   "KlippEyeApp/<n>" to its user agent (window.KlippEyeApp: saveUrl, setAddresses /
   getAddresses, appInfo / updateApp, notifySetup / notifyState, setFullscreen, ...).
   The calls that change where the app goes (setCertificate, setAddresses, switchPrinter) take
   window.__klippeyeSecret as their last argument.
   A WebView without that marker still shows "; wv)" in its user agent.
   ========================================================================== */

const APP_VERSION = Number((/KlippEyeApp\/(\d+)/.exec(navigator.userAgent) || [])[1]) || 0;
/** The object the app puts in the page (null in a browser). */
const nativeBridge = () => window.KlippEyeApp || null;
/** The KlippEye app (it adds "KlippEyeApp/<n>" to its user agent); any other WebView only shows "; wv)". */
const IN_APP = APP_VERSION > 0;
const IN_APP_WEBVIEW = /; wv\)/.test(navigator.userAgent) || IN_APP;
/** File chooser and saving files: the app and browsers do it, another WebView does not. */
const APP_CAN_PICK_FILES = !IN_APP_WEBVIEW || IN_APP;
/** Links to other sites, stores and ntfy:// open outside the app. */
const APP_OPENS_LINKS = !IN_APP_WEBVIEW || IN_APP;
/** The last argument of setCertificate, setAddresses and switchPrinter: the app's secret. */
const appSecretArgs = () => [String(window.__klippeyeSecret || "")];

/**
 * Saves a file of the Raspberry as `name`. `url` is an address on this server ("/server/files/config/printer.cfg").
 * A browser downloads it through a link; the app saves it into Download by itself (and tells the user where).
 * Another WebView can do neither, so it is told to open the browser.
 */
function downloadFile(url, name) {
  const bridge = nativeBridge();
  if (bridge && typeof bridge.saveUrl === "function") {
    bridge.saveUrl(url, name);
    return;
  }
  if (!APP_CAN_PICK_FILES) {
    toast.action(tx("Downloads do not work in this version of the app: update it or open the dashboard in the browser"));
    return;
  }
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
}
