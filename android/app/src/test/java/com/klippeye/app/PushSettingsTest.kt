package com.klippeye.app

import org.junit.Assert.assertEquals
import org.junit.Test

/** App 1.10.5: one connection per server and token, a position per topic, and the printers taken out of the list. */
class PushSettingsTest {
    private val main = "https://ntfy.sh"
    private val other = "https://ntfy.example.org"
    private fun topic(name: String, token: String = "", server: String = main) = PushSettings.Topic(server, name, token)

    @Test
    fun aRemovedPrinterIsForgottenWithItsTopics() {
        val others = mapOf("192.168.1.50" to topic("b"), "voron.local:9000" to topic("c"))
        // as the dashboard writes it: any case, the service's own port
        val gone = PushSettings.forgotten(others.keys.toList(), listOf("Voron.local:9000", "192.168.1.50:8085", "8.8.8.8", ""))
        assertEquals(setOf("192.168.1.50", "voron.local:9000"), gone.toSet())
        assertEquals(emptyList<String>(), PushSettings.forgotten(others.keys.toList(), listOf("voron.local", "192.168.1.51")))
        val left = others - PushSettings.forgotten(others.keys.toList(), listOf("192.168.1.50")).toSet()
        assertEquals(listOf("c"), PushSettings.groupsOf(listOf(topic("a")) + left.values).values.single().topics - "a")
    }

    @Test
    fun eachTokenReadsItsOwnTopics() {
        val groups = PushSettings.groupsOf(listOf(topic("b", "tk1"), topic("a", "tk1"), topic("c", "tk2"), topic("d"), topic("e", "tk1", other)))
        assertEquals(
            mapOf(
                "$main/a,b" to PushSettings.Group(main, listOf("a", "b"), "tk1"),
                "$main/c" to PushSettings.Group(main, listOf("c"), "tk2"),
                "$main/d" to PushSettings.Group(main, listOf("d"), ""),
                "$other/e" to PushSettings.Group(other, listOf("e"), "tk1"),
            ),
            groups,
        )
        assertEquals("$main/a,b", groups.getValue("$main/a,b").address)
    }

    private fun since(group: PushSettings.Group, stored: Map<String, Any>) =
        PushSettings.sinceOf(group, { stored[it] as String? }, { stored[it] as Long? ?: 0L })

    @Test
    fun aTopicStartsAgainFromItsOwnLastMessage() {
        val a = PushSettings.topicKey(main, "a")
        val b = PushSettings.topicKey(main, "b")
        val stored = mapOf<String, Any>(
            PushSettings.lastIdKey(a) to "a1", PushSettings.lastAtKey(a) to 5_000L,
            PushSettings.lastIdKey(b) to "b7", PushSettings.lastAtKey(b) to 9_000L,
        )
        // alone: its own id, never another topic's (ntfy would send everything it kept again)
        assertEquals("a1", since(PushSettings.Group(main, listOf("a"), ""), stored))
        assertEquals("b7", since(PushSettings.Group(main, listOf("b"), "tk"), stored))
        // together: the latest time, also when the set of topics has just changed (a printer added or removed)
        assertEquals("9", since(PushSettings.Group(main, listOf("a", "b"), ""), stored))
        assertEquals("5", since(PushSettings.Group(main, listOf("a", "new"), ""), stored))
        // nothing received yet: the time it was first listened to, then nothing at all
        assertEquals("3", since(PushSettings.Group(main, listOf("new"), ""), mapOf(PushSettings.lastAtKey(PushSettings.topicKey(main, "new")) to 3_000L)))
        assertEquals("", since(PushSettings.Group(main, listOf("new"), ""), stored))
        // the positions of app 1.10.4 (kept per server) are not read: no old notifications after the update
        assertEquals("", since(PushSettings.Group(main, listOf("a"), ""), mapOf("ultimo_id_$main" to "x", "ultima_alle_$main" to 7_000L, "ultimo_id" to "y")))
    }

    @Test
    fun theLastMessageOfEachTopicCountsAsShown() {
        val stored = mapOf(PushSettings.lastIdKey(PushSettings.topicKey(main, "a")) to "a1", PushSettings.lastIdKey(PushSettings.topicKey(main, "c")) to "c3")
        assertEquals(listOf("a1", "c3"), PushSettings.shownBefore(PushSettings.Group(main, listOf("a", "b", "c"), "")) { stored[it] })
    }

    @Test
    fun connectedIsPerTopic() {
        val a = PushSettings.topicKey(main, "a")
        val b = PushSettings.topicKey(main, "b")
        PushSettings.clearConnected()
        PushSettings.noteConnected(listOf(a), true)
        PushSettings.noteConnected(listOf(b), true)
        PushSettings.noteConnected(listOf(b), false) // its token refused: the other printer stays connected
        assertEquals(true, PushSettings.isConnected(a))
        assertEquals(false, PushSettings.isConnected(b))
        PushSettings.clearConnected()
        assertEquals(false, PushSettings.isConnected(a))
    }

    @Test
    fun waitsForTheNetworkOnlyWhenThereIsNone() {
        val max = 60_000L
        assertEquals(true, waitsForNetwork(max, max, noNetwork = true, callbackRegistered = true))
        assertEquals("a network is there: the server is the problem, retry every minute", false, waitsForNetwork(max, max, noNetwork = false, callbackRegistered = true))
        assertEquals("not at the longest back-off yet", false, waitsForNetwork(5_000L, max, noNetwork = true, callbackRegistered = true))
        assertEquals("no callback registered: it would never be woken", false, waitsForNetwork(max, max, noNetwork = true, callbackRegistered = false))
    }
}
