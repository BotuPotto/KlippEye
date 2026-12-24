package com.klippeye.app

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.PowerManager
import android.util.Log
import androidx.core.content.ContextCompat
import org.json.JSONObject

/**
 * How the notifications reach THIS phone (app 1.3.0).
 *
 * The dashboard, opened in the app, reads from the Raspberry how the notifications are set up (/api/notifications/app) and
 * passes it here with the bridge call KlippEyeApp.notifySetup(). Then:
 *   · Firebase  when the Raspberry has the Firebase key (only the installation of whoever maintains the project) the app
 *               subscribes to the topic the Raspberry gives it. No topic is written inside the app any more;
 *   · ntfy      otherwise the app listens to the private ntfy topic by itself ([NtfyListenerService], a foreground service
 *               with a small ongoing notification), without the ntfy app.
 * Notifications reach this phone only when the person chose so (the guided set-up in the dashboard).
 *
 * App 1.6.0 (more printers, see [Printers]): each printer opened in the app gives its ntfy topic; the app listens to all of
 * them (one connection per server and token, the topics separated by commas), so the notifications come from every printer,
 * not only the one on the screen. The main printer stays in the usual keys, the others in "altre" (JSON per printer).
 */
object PushSettings {
    // What the dashboard sends: {"ricevi": true|false (optional), "ntfy": {"server","topic","token"} | null, "firebaseTopic": "..." | ""},
    // or {"forget": ["host", "host:port"]} for the printers taken out of its list (app 1.10.5).
    // "ricevi" ("receive") is a name of the bridge, shared with every dashboard version: it stays.
    private const val FIELD_RECEIVE = "ricevi"

    // The stored names, kept from the first versions so that an update keeps the choice of this phone
    private const val PREFERENCES = "klippeye_notifiche"
    private const val KEY_RECEIVE = "ricevi"
    private const val KEY_SERVER = "server"
    private const val KEY_TOPIC = "argomento"
    private const val KEY_TOKEN = "token"
    private const val KEY_FIREBASE = "firebase"
    private const val KEY_OTHERS = "altre"
    private const val KEY_LAST_AT = "ultima_alle"
    private const val KEY_LAST_TITLE = "ultima_titolo"
    // From app 1.10.5 one per topic ([lastIdKey])
    private const val KEY_LAST_ID = "ultimo_id"

    const val MODE_FIREBASE = "firebase"
    const val MODE_NTFY = "ntfy"

    data class Settings(
        val receive: Boolean, // the person chose to receive the notifications on this phone
        val chosen: Boolean, // ...and made the choice (false: not decided yet)
        val server: String,
        val topic: String,
        val token: String,
        val firebaseTopic: String,
    ) {
        /**
         * How they arrive now: "firebase", "ntfy" or "" (none). Firebase wins (no ongoing notification). Firebase applies even
         * before the choice (whoever used it with app 1.2.0 keeps receiving without doing anything) until the person says
         * "not on this phone"; ntfy only after the choice (it starts a service with an ongoing notification).
         */
        fun mode(firebaseReady: Boolean): String = when {
            firebaseTopic.isNotEmpty() && firebaseReady && (receive || !chosen) -> MODE_FIREBASE
            receive && topic.isNotEmpty() && server.isNotEmpty() -> MODE_NTFY
            else -> ""
        }
    }

    /** One ntfy topic to listen to. */
    data class Topic(val server: String, val topic: String, val token: String)

    private val TOPIC_FORMAT = Regex("^[-_A-Za-z0-9]{1,64}$")
    private val SERVER_FORMAT = Regex("^https?://[A-Za-z0-9.\\-]+(:\\d{1,5})?(/[A-Za-z0-9._~\\-/]*)?$")

    private fun preferences(context: Context) = context.applicationContext.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

    fun read(context: Context): Settings {
        val p = preferences(context)
        return Settings(
            p.getBoolean(KEY_RECEIVE, false), p.contains(KEY_RECEIVE), p.getString(KEY_SERVER, "") ?: "", p.getString(KEY_TOPIC, "") ?: "",
            p.getString(KEY_TOKEN, "") ?: "", p.getString(KEY_FIREBASE, "") ?: "",
        )
    }

    /** The "ntfy" part of what the dashboard sent, when it is valid: (server, topic, token). */
    private fun ntfyOf(data: JSONObject): Topic? {
        val ntfy = data.optJSONObject("ntfy") ?: return null
        return ntfyOf(ntfy.optString("server", "").trimEnd('/'), ntfy.optString("topic", ""), ntfy.optString("token", ""))
    }

    /**
     * A topic to listen to, when it is valid. App 1.10.0: plain http only to a private network (the token goes in clear text),
     * any other server needs https.
     */
    fun ntfyOf(server: String, topic: String, token: String): Topic? {
        if (!SERVER_FORMAT.matches(server) || !TOPIC_FORMAT.matches(topic)) return null
        if (server.startsWith("http://", ignoreCase = true)) {
            val host = Addresses.clean(runCatching { java.net.URI(server).host }.getOrNull()) ?: return null
            if (!Addresses.isPrivate(host)) return null
        }
        return Topic(server, topic, token)
    }

    /**
     * Stores what the dashboard of `printer` sends ("" = the main printer); values that are not valid are dropped. Then starts
     * or stops listening and the Firebase subscription.
     */
    fun update(context: Context, json: String?, printer: String = "") {
        val data = try {
            JSONObject(json ?: "{}")
        } catch (e: Exception) {
            return
        }
        val editor = preferences(context).edit()
        if (data.has(FIELD_RECEIVE)) editor.putBoolean(KEY_RECEIVE, data.optBoolean(FIELD_RECEIVE, false))
        val others = others(context)
        data.optJSONArray("forget")?.let { list ->
            val gone = forgotten(others.keys().asSequence().toList(), List(list.length()) { list.optString(it) })
            for (key in gone) others.remove(key)
            if (gone.isNotEmpty()) editor.putString(KEY_OTHERS, others.toString())
        }
        if (printer.isNotEmpty()) {
            // another printer: its ntfy topic next to the main printer's (Firebase stays the main printer's)
            if (data.has("ntfy")) {
                val ntfy = ntfyOf(data)
                if (ntfy != null) {
                    others.put(printer, JSONObject().put(KEY_SERVER, ntfy.server).put(KEY_TOPIC, ntfy.topic).put(KEY_TOKEN, ntfy.token))
                } else {
                    others.remove(printer)
                }
                editor.putString(KEY_OTHERS, others.toString())
            }
        } else {
            if (data.has("ntfy")) {
                val ntfy = ntfyOf(data)
                editor.putString(KEY_SERVER, ntfy?.server ?: "")
                editor.putString(KEY_TOPIC, ntfy?.topic ?: "")
                editor.putString(KEY_TOKEN, ntfy?.token ?: "")
            }
            if (data.has("firebaseTopic")) {
                val topic = data.optString("firebaseTopic", "")
                editor.putString(KEY_FIREBASE, if (TOPIC_FORMAT.matches(topic)) topic else "")
            }
        }
        editor.apply()
        apply(context)
    }

    /** App 1.10.5: which of the printers `stored` here are in the dashboard's list of those taken out. */
    fun forgotten(stored: List<String>, forget: List<String>): List<String> {
        val gone = forget.mapNotNull { Printers.clean(it) }.toSet()
        return stored.filter { it in gone }
    }

    private fun others(context: Context): JSONObject = try {
        JSONObject(preferences(context).getString(KEY_OTHERS, "{}") ?: "{}")
    } catch (e: Exception) {
        JSONObject()
    }

    /** Every ntfy topic to listen to: the main printer's and those of the other printers opened in the app. */
    fun topics(context: Context): List<Topic> {
        val list = ArrayList<Topic>()
        val main = read(context)
        ntfyOf(main.server, main.topic, main.token)?.let { list.add(it) }
        val others = others(context)
        for (key in others.keys()) {
            val one = others.optJSONObject(key) ?: continue
            val topic = ntfyOf(one.optString(KEY_SERVER, ""), one.optString(KEY_TOPIC, ""), one.optString(KEY_TOKEN, "")) ?: continue
            if (list.none { it.server == topic.server && it.topic == topic.topic }) list.add(topic)
        }
        return list
    }

    /** One connection: the topics of a server that are read with the same token ("" = none). */
    data class Group(val server: String, val topics: List<String>, val token: String) {
        /** What it opens (without /json and since): also its name among the connections. */
        val address: String get() = server + "/" + topics.joinToString(",")
    }

    /** App 1.10.5: one connection per server and token, "topicA,topicB" (ntfy listens to them together), by address. */
    fun groupsOf(topics: List<Topic>): Map<String, Group> =
        topics.groupBy { Pair(it.server, it.token) }
            .map { (key, list) -> Group(key.first, list.map { it.topic }.sorted(), key.second) }
            .associateBy { it.address }

    fun groups(context: Context): Map<String, Group> = groupsOf(topics(context))

    /** How this phone receives: Firebase as before; ntfy when the person chose to receive and there is at least one topic. */
    fun mode(context: Context): String {
        val settings = read(context)
        if (settings.mode(Notifications.firebaseReady(context)) == MODE_FIREBASE) return MODE_FIREBASE
        return if (settings.receive && topics(context).isNotEmpty()) MODE_NTFY else ""
    }

    /** Makes the phone match the settings: the ntfy service on or off, the right Firebase subscription. */
    fun apply(context: Context) {
        val settings = read(context)
        val mode = mode(context)
        Notifications.subscribeFirebase(context, if (mode == MODE_FIREBASE) settings.firebaseTopic else "")
        val service = Intent(context, NtfyListenerService::class.java)
        if (mode == MODE_NTFY) {
            try {
                ContextCompat.startForegroundService(context, service)
            } catch (e: Exception) {
                // Android 12+ refuses to start a foreground service from the background in some cases: it starts with the app
                Log.w(TAG, "Cannot start listening", e)
            }
        } else {
            context.stopService(service)
            clearConnected()
        }
    }

    // ---- what the dashboard's guided set-up shows ----

    // The topics whose connection is up now. In memory: the service and the page's bridge are one process, and nothing old is
    // shown after it died.
    private val connected: MutableSet<String> = java.util.concurrent.ConcurrentHashMap.newKeySet<String>()

    fun noteConnected(topics: List<String>, up: Boolean) {
        if (up) connected.addAll(topics) else connected.removeAll(topics.toSet())
    }

    fun clearConnected() = connected.clear()

    fun isConnected(topic: String): Boolean = topic in connected

    /** `time` is ntfy's, in seconds: `since` is compared with its clock, not the phone's. "Last notification at" is the phone's. */
    fun noteReceived(context: Context, title: String, topic: String = "", ntfyId: String? = null, time: Long = 0L) {
        val editor = preferences(context).edit().putLong(KEY_LAST_AT, System.currentTimeMillis()).putString(KEY_LAST_TITLE, title)
        if (topic.isNotEmpty()) {
            if (time > 0) editor.putLong(lastAtKey(topic), time * 1000)
            if (!ntfyId.isNullOrEmpty()) editor.putString(lastIdKey(topic), ntfyId)
        }
        editor.apply()
    }

    /** A connection with no position yet starts counting from now, so a break before the first message loses none. */
    fun noteListening(context: Context, group: Group, time: Long) {
        if (time <= 0) return
        val editor = preferences(context).edit()
        group.topics.forEach { editor.putLong(lastAtKey(topicKey(group.server, it)), time * 1000) }
        editor.apply()
    }

    /**
     * App 1.10.5: the position is kept per topic, so it survives a change of the connections (a printer added or removed,
     * another token). Per server, two connections to one server started again from each other's last message.
     */
    fun topicKey(server: String, topic: String): String = "$server/$topic"

    fun lastIdKey(topic: String): String = "${KEY_LAST_ID}_$topic"

    fun lastAtKey(topic: String): String = "${KEY_LAST_AT}_$topic"

    /**
     * ntfy's `since` for a connection: with one topic the id of its last message (an id of another topic makes ntfy send
     * everything it kept again); otherwise the time of the latest one; "" when there is none. Pure: `id` and `at` read a
     * preference.
     */
    fun sinceOf(group: Group, id: (String) -> String?, at: (String) -> Long): String {
        val topics = group.topics.map { topicKey(group.server, it) }
        if (topics.size == 1) {
            val last = id(lastIdKey(topics[0]))
            if (!last.isNullOrEmpty()) return last
        }
        // shortcut: a topic that was behind (its token refused for a while, then grouped with a connected one) is not fetched
        // back; the earliest time would show the others' old messages again. A position per connection if it ever matters.
        val latest = topics.maxOfOrNull { at(lastAtKey(it)) } ?: 0L
        return if (latest > 0) (latest / 1000).toString() else ""
    }

    /** The last message shown of each topic: ntfy sends it again (`since` includes its second) to a restarted service. */
    fun shownBefore(group: Group, id: (String) -> String?): List<String> =
        group.topics.mapNotNull { id(lastIdKey(topicKey(group.server, it))) }

    fun shownBefore(context: Context, group: Group): List<String> = shownBefore(group) { preferences(context).getString(it, null) }

    fun since(context: Context, group: Group): String {
        val p = preferences(context)
        return sinceOf(group, { p.getString(it, null) }, { p.getLong(it, 0L) })
    }

    fun batteryUnrestricted(context: Context): Boolean {
        val power = context.getSystemService(Context.POWER_SERVICE) as? PowerManager ?: return true
        return power.isIgnoringBatteryOptimizations(context.packageName)
    }

    /** The state for the dashboard (KlippEyeApp.notifyState()). */
    fun state(context: Context, printer: String = ""): String {
        val settings = read(context)
        val p = preferences(context)
        val other = if (printer.isEmpty()) null else others(context).optJSONObject(printer)
        val server = if (printer.isEmpty()) settings.server else other?.optString(KEY_SERVER, "") ?: ""
        val topic = if (printer.isEmpty()) settings.topic else other?.optString(KEY_TOPIC, "") ?: ""
        return JSONObject()
            .put("permission", Notifications.permissionGranted(context))
            .put("askPermission", Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU)
            .put("battery", batteryUnrestricted(context))
            .put("receive", settings.receive)
            .put("chosen", settings.chosen)
            .put("mode", mode(context))
            .put("firebaseBuilt", Notifications.firebaseReady(context))
            .put("ntfyTopic", topic)
            .put("connected", isConnected(topicKey(server, topic))) // this page's printer
            .put("lastMessageAt", p.getLong(KEY_LAST_AT, 0L))
            .put("lastTitle", p.getString(KEY_LAST_TITLE, "") ?: "")
            .toString()
    }

    private const val TAG = "KlippEyePush"
}
