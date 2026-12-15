/* ============================================================================
   14 · ANDROID APP
   The dashboard also runs inside the KlippEye Android app, which is a WebView. A
   plain WebView does not open a file chooser for a file input and does not
   download anything, so the app does both itself and says so by adding
   "KlippEyeApp/<n>" to its user agent, n being what it can do for the page:
     2  the file chooser ("Carica file" in the config card)
     3  saving files into the phone's Download folder (window.KlippEyeApp.saveUrl)
     4  using the addresses of the settings menu (window.KlippEyeApp.setAddresses / getAddresses, see app/16-settings.js)
     5  updating itself with the APK the backend offers (window.KlippEyeApp.appInfo / updateApp, see app/59c-app-update.js)
   10 the secret: setCertificate, setAddresses and switchPrinter take window.__klippeyeSecret as their last argument
   A WebView without that marker still shows "; wv)" in its user agent.
   ========================================================================== */

const APP_VERSION = Number((/KlippEyeApp\/(\d+)/.exec(navigator.userAgent) || [])[1]) || 0;
/** The object the app puts in the page (null in a browser). */
const nativeBridge = () => window.KlippEyeApp || null;
const IN_APP_WEBVIEW = /; wv\)/.test(navigator.userAgent) || APP_VERSION > 0;
const APP_CAN_PICK_FILES = !IN_APP_WEBVIEW || APP_VERSION >= 2;
const APP_CAN_SAVE_FILES = !IN_APP_WEBVIEW || APP_VERSION >= 3;
const APP_KNOWS_ADDRESSES = APP_VERSION >= 4;
const APP_CAN_UPDATE = APP_VERSION >= 5;
const APP_CHECKS_SECRET = APP_VERSION >= 10; // app 1.10.0: setCertificate, setAddresses and switchPrinter need the secret it writes into the page
/** The last argument of those three calls: the app's secret, or nothing for an older app. */
const appSecretArgs = () => (APP_CHECKS_SECRET ? [String(window.__klippeyeSecret || "")] : []);
const APP_CAN_NOTIFY = APP_VERSION >= 6;
const APP_CAN_FULLSCREEN = APP_VERSION >= 8; // hides Android's bars and turns the screen for the camera (app 1.5.0)
const APP_OPENS_LINKS = APP_VERSION >= 7; // links to other sites, stores and ntfy:// open outside the app (app 1.4.0) // receives the notifications by itself (app 1.3.0: notifySetup / notifyState, 59i)

/**
 * Saves a file of the Raspberry as `name`. `url` is an address on this server ("/server/files/config/printer.cfg").
 * A browser downloads it through a link; the app saves it into Download by itself (and tells the user where).
 * A WebView of an older app can do neither, so it is told to update.
 */
function downloadFile(url, name) {
  const bridge = nativeBridge();
  if (bridge && typeof bridge.saveUrl === "function") {
    bridge.saveUrl(url, name);
    return;
  }
  if (!APP_CAN_SAVE_FILES) {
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
