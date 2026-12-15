package com.klippeye.app

import android.webkit.JavascriptInterface
import org.json.JSONObject

/**
 * The bridge for the dashboard (`window.KlippEyeApp`). It runs on a WebView thread, so the work moves to the main thread.
 * The names of its calls and of what they answer are shared with every dashboard version: they never change.
 * Every call is refused ("refused", "{}" or nothing) unless the window's page has the dashboard's own origin (app 1.9.0).
 * Android gives the bridge to every frame and does not say which one calls, so from app 1.10.0 the three calls that change
 * where the app goes (setAddresses, setCertificate, switchPrinter) also need the secret written into the dashboard's page
 * (see [MainActivity.loadDashboard]), which a cross-origin frame cannot read. Their old shapes, without it, answer "refused".
 */
class DashboardBridge(private val activity: MainActivity) {
    @JavascriptInterface
    fun saveUrl(url: String?, fileName: String?) {
        if (!activity.fromDashboard()) return
        activity.runOnUiThread { activity.downloadFile(url, fileName) }
    }

    /**
     * The dashboard passes the addresses of its Settings menu: the app uses them at its next start. Answers "ok" or why
     * they are refused (only private networks). The addresses are the main printer's: another printer's dashboard does
     * not change them (app 1.6.0).
     */
    @Suppress("UNUSED_PARAMETER") // the shape of dashboards older than 1.197.3, without the secret: refused
    @JavascriptInterface
    fun setAddresses(local: String?, external: String?): String = "refused"

    @JavascriptInterface
    fun setAddresses(local: String?, external: String?, secret: String?): String {
        if (!activity.fromDashboard() || !activity.rightSecret(secret)) return "refused"
        if (activity.otherPrinter.isNotEmpty()) return "ok"
        return activity.checkText(Addresses.save(activity.applicationContext, local, external))
    }

    /**
     * App 1.7.0: the SHA-256 fingerprint of the HTTPS certificate of this page's Raspberry (KlippEye 1.93), "" when HTTPS is
     * off. The app remembers it and from its next start uses https accepting only that certificate.
     */
    @Suppress("UNUSED_PARAMETER") // the shape of dashboards older than 1.197.3, without the secret: refused
    @JavascriptInterface
    fun setCertificate(fingerprint: String?): String = "refused"

    @JavascriptInterface
    fun setCertificate(fingerprint: String?, secret: String?): String {
        if (!activity.fromDashboard() || !activity.rightSecret(secret)) return "refused"
        val host = activity.hostOf(activity.currentUrl) ?: return "no page"
        if (!Addresses.isPrivate(host)) return "private networks only"
        return if (Certificates.save(activity.applicationContext, host, fingerprint)) "ok" else "invalid fingerprint"
    }

    /** The addresses the app uses now, as {"local":"...","external":"..."}: the dashboard compares them with its own. */
    @JavascriptInterface
    fun getAddresses(): String = if (activity.fromDashboard()) Addresses.toJson(Addresses.read(activity.applicationContext)) else "{}"

    /** The installed app's version, and whether Android lets it install updates: {"version":"1.0.0","code":10000,"canInstall":true}. */
    @JavascriptInterface
    fun appInfo(): String {
        if (!activity.fromDashboard()) return "{}"
        val (name, code) = AppInstaller.installed(activity.applicationContext)
        return AppUpdate.infoJson(name, code, AppInstaller.canInstall(activity.applicationContext))
    }

    /**
     * The dashboard asks to update the app with the backend's APK: `path` is always /app/KlippEye.apk; `version`, `sha256`
     * and `size` are the ones the backend announced (the downloaded file is checked against them). The progress goes back
     * to the page through window.klippeyeAppUpdate (see [MainActivity.reportUpdate]).
     */
    @JavascriptInterface
    fun updateApp(path: String?, version: String?, sha256: String?, size: String?) {
        if (!activity.fromDashboard()) return
        activity.runOnUiThread { activity.updateApp(path, version, sha256, size?.toLongOrNull() ?: 0L) }
    }

    // ---- the notifications of this phone (app 6, see PushSettings.kt) ----

    /** How the Raspberry has set up the notifications, and the person's choice: see [PushSettings.update]. Answers the state. */
    @JavascriptInterface
    fun notifySetup(json: String?): String {
        if (!activity.fromDashboard()) return "{}"
        val printer = activity.otherPrinter // the page's printer: its notifications are added to those of the others
        PushSettings.update(activity.applicationContext, json, printer)
        return PushSettings.state(activity.applicationContext, printer)
    }

    /** {permission, battery, receive, chosen, mode, connected, lastMessageAt, ...}: see [PushSettings.state]. */
    @JavascriptInterface
    fun notifyState(): String = if (activity.fromDashboard()) PushSettings.state(activity.applicationContext, activity.otherPrinter) else "{}"

    /**
     * More printers (app 1.6.0): the dashboard asks to open another printer, {"host": "192.168.1.50[:port]", "name": "..."}.
     * Answers "ok" or "refused" (not an address of a private network).
     */
    // The shape of dashboards older than 1.197.3, without the secret: only the way back to the main printer, which is
    // the app's own stored address and never the page's choice.
    @JavascriptInterface
    fun switchPrinter(json: String?): String {
        if (!activity.fromDashboard()) return "refused"
        val printer = try {
            Printers.clean(JSONObject(json ?: "{}").optString("host", ""))
        } catch (e: Exception) {
            null
        }
        if (printer == null || !Printers.isMain(activity, printer)) return "refused"
        activity.runOnUiThread { activity.detectAndLoad() }
        return "ok"
    }

    @JavascriptInterface
    fun switchPrinter(json: String?, secret: String?): String {
        if (!activity.fromDashboard() || !activity.rightSecret(secret)) return "refused"
        val printer = try {
            Printers.clean(JSONObject(json ?: "{}").optString("host", ""))
        } catch (e: Exception) {
            null
        } ?: return "refused"
        activity.runOnUiThread { if (Printers.isMain(activity, printer)) activity.detectAndLoad() else activity.openOtherPrinter(printer) }
        return "ok"
    }

    /** Shows Android's window for the notification permission; when Android no longer shows it, opens the app's settings. */
    @JavascriptInterface
    fun askNotificationPermission() {
        if (!activity.fromDashboard()) return
        activity.runOnUiThread { activity.askNotificationPermissionNow() }
    }

    /** Asks Android not to put KlippEye to sleep (without it the connection to ntfy breaks while the phone is still). */
    @JavascriptInterface
    fun askBatteryExemption() {
        if (!activity.fromDashboard()) return
        activity.runOnUiThread { activity.askBatteryExemptionNow() }
    }

    /**
     * The camera in full screen (dashboard 1.35, app 1.5.0): `on` hides Android's bars (they come back for a moment with
     * a swipe from the edge); `landscape` turns the screen sideways, following the sensor between the two ways.
     * With `on` false everything goes back as it was.
     */
    @JavascriptInterface
    fun setFullscreen(on: Boolean, landscape: Boolean) {
        if (!activity.fromDashboard()) return
        activity.runOnUiThread { activity.fullscreen(on, landscape) }
    }

    /** KlippEye's notification settings in Android (to switch them on again or hide the ongoing notification). */
    @JavascriptInterface
    fun openNotificationSettings() {
        if (!activity.fromDashboard()) return
        activity.runOnUiThread { activity.openNotificationSettingsNow() }
    }
}
