package com.klippeye.app

import android.app.Notification
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Network
import android.os.Build
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import org.json.JSONObject
import java.io.BufferedReader
import java.io.IOException
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.concurrent.ConcurrentHashMap

/**
 * Listens to the Raspberry's ntfy topics (https://docs.ntfy.sh/subscribe/api/: GET <server>/<topics>/json, one JSON line per
 * event) and shows the notifications. It stays in the foreground (Android requires it for a connection that is always open),
 * with a discreet ongoing notification; it reconnects by itself when the network is back, and with `since` it gets the
 * messages missed meanwhile.
 */
class NtfyListenerService : Service() {
    // One thread per connection (server and token; usually one: ntfy.sh). Each start of the service (settings changed) opens a new
    // "generation": the threads of the one before close their connection and end, the new ones listen to the current topics.
    @Volatile private var generation = 0
    private val threads = ConcurrentHashMap<String, Thread>()
    private val connections = ConcurrentHashMap<String, HttpURLConnection>()
    private val seen = LinkedHashSet<String>() // the ids of the last messages: guarded by itself
    @Volatile private var listening: Map<String, PushSettings.Group> = emptyMap() // what the threads were started for

    // App 1.10.4: at the longest back-off, with no network at all, a listener sleeps until Android says one is back
    private val networkBack = Object()
    private var networkCount = 0 // guarded by networkBack: a callback between a failed connection and the wait is not lost
    @Volatile private var callbackRegistered = false
    private val networkCallback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) = synchronized(networkBack) { networkCount++; networkBack.notifyAll() }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        try {
            (getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager).registerDefaultNetworkCallback(networkCallback)
            callbackRegistered = true
        } catch (e: Exception) {
            // without it the listener keeps trying every MAX_WAIT_MS
            Log.w(TAG, "No network callback", e)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        Notifications.createChannels(this)
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0
        ServiceCompat.startForeground(this, ONGOING_NOTIFICATION_ID, ongoingNotification(), type)
        val groups = PushSettings.groups(this)
        if (groups.isEmpty()) {
            stopSelf()
            return START_NOT_STICKY
        }
        // app 1.10.1: the same topics and their threads alive (an app start, a permission answer): nothing to reopen
        if (groups == listening && threads.isNotEmpty()) return START_STICKY
        listening = groups
        val mine = ++generation
        closeAll()
        for (address in groups.keys) {
            threads[address] = Thread({ listen(address, mine) }, "ntfy-listener").apply {
                isDaemon = true
                start()
            }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        generation++
        closeAll()
        try {
            (getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager).unregisterNetworkCallback(networkCallback)
        } catch (e: Exception) {
            // it was never registered
        }
        PushSettings.clearConnected()
        super.onDestroy()
    }

    private fun closeAll() {
        connections.values.forEach {
            try {
                it.disconnect()
            } catch (e: Exception) {
                // already closed
            }
        }
        threads.values.forEach { it.interrupt() }
        threads.clear()
        PushSettings.clearConnected()
    }

    private fun ongoingNotification(): Notification =
        NotificationCompat.Builder(this, Notifications.CHANNEL_LISTENING)
            .setSmallIcon(R.drawable.ic_stat_klippeye)
            .setContentTitle(getString(R.string.listening_title))
            .setContentText(getString(R.string.listening_text))
            .setPriority(NotificationCompat.PRIORITY_MIN)
            .setOngoing(true)
            .setShowWhen(false)
            .setContentIntent(Notifications.openAppIntent(this, 1))
            .build()

    private fun listen(address: String, mine: Int) {
        var wait = FIRST_WAIT_MS
        while (generation == mine) {
            val group = PushSettings.groups(this)[address] ?: break
            val networkBefore = synchronized(networkBack) { networkCount }
            try {
                connect(group, mine)
                wait = FIRST_WAIT_MS // it was connected: next time it tries again soon
            } catch (e: InterruptedException) {
                break
            } catch (e: Exception) {
                Log.w(TAG, "Connection to ntfy lost: ${e.message}")
            }
            if (generation != mine) break // the new threads say their own state
            PushSettings.noteConnected(topicKeys(group), false)
            try {
                val noNetwork = (getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager).activeNetwork == null
                if (waitsForNetwork(wait, MAX_WAIT_MS, noNetwork, callbackRegistered)) {
                    synchronized(networkBack) { if (networkCount == networkBefore) networkBack.wait(NETWORK_WAIT_MS) }
                    wait = FIRST_WAIT_MS
                } else {
                    Thread.sleep(wait)
                    wait = minOf(wait * 2, MAX_WAIT_MS)
                }
            } catch (e: InterruptedException) {
                break
            }
        }
        threads.remove(address, Thread.currentThread())
        if (generation == mine && threads.isEmpty()) stopSelf()
    }

    private fun connect(group: PushSettings.Group, mine: Int) {
        PushSettings.shownBefore(this, group).forEach { firstTime(it) }
        val since = PushSettings.since(this, group)
        val address = group.address + "/json" + (if (since.isNotEmpty()) "?since=" + URLEncoder.encode(since, "UTF-8") else "")
        val connection = URL(address).openConnection() as HttpURLConnection
        connections[group.address] = connection
        connection.connectTimeout = CONNECT_TIMEOUT_MS
        connection.readTimeout = READ_TIMEOUT_MS
        connection.setRequestProperty("User-Agent", "KlippEyeApp")
        if (group.token.isNotEmpty()) connection.setRequestProperty("Authorization", "Bearer ${group.token}")
        try {
            if (connection.responseCode !in 200..299) throw IOException("ntfy answered ${connection.responseCode}")
            BufferedReader(InputStreamReader(connection.inputStream, Charsets.UTF_8)).use { reader ->
                while (generation == mine) {
                    val line = reader.readLine() ?: break
                    handle(group, line, since.isEmpty())
                }
            }
        } finally {
            connections.remove(group.address, connection)
            connection.disconnect()
        }
    }

    /** True the first time an id is seen (starting again from the time of the last message may bring it back once). */
    private fun firstTime(id: String): Boolean = synchronized(seen) {
        if (!seen.add(id)) return false
        if (seen.size > SEEN_MAX) seen.remove(seen.first())
        true
    }

    private fun topicKeys(group: PushSettings.Group) = group.topics.map { PushSettings.topicKey(group.server, it) }

    private fun handle(group: PushSettings.Group, line: String, noPosition: Boolean) {
        val event = try {
            JSONObject(line)
        } catch (e: Exception) {
            return
        }
        when (event.optString("event")) {
            "open", "keepalive" -> {
                if (noPosition && event.optString("event") == "open") PushSettings.noteListening(this, group, event.optLong("time"))
                PushSettings.noteConnected(topicKeys(group), true)
            }
            "message" -> {
                val id = event.optString("id", "")
                if (id.isNotEmpty() && !firstTime(id)) return
                val title = event.optString("title", "").ifEmpty { "KlippEye" }
                val text = event.optString("message", "")
                Notifications.show(this, Notifications.kindFromPriority(event.optInt("priority", 3)), title, text, id)
                val topic = event.optString("topic", "") // ntfy names it in every message
                PushSettings.noteReceived(this, "$title: $text", if (topic.isEmpty()) "" else PushSettings.topicKey(group.server, topic), id, event.optLong("time"))
            }
        }
    }

    private companion object {
        const val TAG = "KlippEyeNtfy"
        const val ONGOING_NOTIFICATION_ID = 7001
        const val FIRST_WAIT_MS = 5_000L
        const val MAX_WAIT_MS = 60_000L
        const val NETWORK_WAIT_MS = 10 * 60_000L
        const val CONNECT_TIMEOUT_MS = 15_000
        const val READ_TIMEOUT_MS = 100_000 // ntfy sends a "keepalive" every 45 seconds: nothing for 100 s means the line is dead
        const val SEEN_MAX = 200
    }
}

/** The longest back-off is reached and Android has no network at all (and told us it would say when one is back): wait for it. */
fun waitsForNetwork(wait: Long, longest: Long, noNetwork: Boolean, callbackRegistered: Boolean): Boolean =
    wait >= longest && noNetwork && callbackRegistered

/** When the phone starts and after an update of the app, listening starts again by itself (when it was chosen). */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val action = intent?.action ?: return
        if (action == Intent.ACTION_BOOT_COMPLETED || action == Intent.ACTION_MY_PACKAGE_REPLACED) PushSettings.apply(context)
    }
}
