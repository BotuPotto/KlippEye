/* ============================================================================
   14 · ANDROID APP
   The dashboard also runs inside the KlippEye Android app, which is a WebView. A
   plain WebView does not open a file chooser for a file input and does not
   download anything, so the app does both itself and says so by adding
   "KlippEyeApp/<n>" to its user agent (window.KlippEyeApp: saveUrl, setAddresses /
   getAddresses, appInfo / updateApp, notifySetup / notifyState, setFullscreen, ...).
   Every call but appInfo takes window.__klippeyeSecret as its last argument (the three that change where the app goes
   since app 1.10.0, the others since level 11, so an older app can still reach «update the app»).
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
/** The last argument of the other calls (app level 11 and up; an older app has no such argument and would refuse the call).
 * shortcut: the level < 11 path is only so the owner's app 1.10.3 can update itself; remove it once the phone runs 1.10.4. */
const appSecretArgs11 = () => (APP_VERSION >= 11 ? appSecretArgs() : []);

/**
 * Saves a file of the Raspberry as `name`. `url` is an address on this server ("/server/files/config/printer.cfg").
 * A browser downloads it through a link; the app saves it into Download by itself (and tells the user where).
 * Another WebView can do neither, so it is told to open the browser.
 */
function downloadFile(url, name) {
  const bridge = nativeBridge();
  if (bridge && typeof bridge.saveUrl === "function") {
    bridge.saveUrl(url, name, ...appSecretArgs11());
    return;
  }
  if (!APP_CAN_PICK_FILES) {
    toast.action(tx("Downloads do not work here: open the dashboard in the KlippEye app or in the browser"));
    return;
  }
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
}
