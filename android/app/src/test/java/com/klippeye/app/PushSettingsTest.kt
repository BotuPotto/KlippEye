package com.klippeye.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

/** App 1.10.1: ntfy's last id is kept per server, and the id shared up to 1.10.0 is the main server's, once. */
class PushSettingsTest {
    private val main = "https://ntfy.sh"
    private val other = "https://ntfy.example.org"

    @Test
    fun lastIdKeyIsPerServer() {
        assertNotEquals(PushSettings.lastIdKey(main), PushSettings.lastIdKey(other))
        assertNotEquals("ultimo_id", PushSettings.lastIdKey(main))
    }

    @Test
    fun oldIdGoesToTheMainServerOnly() {
        val stored = mapOf("ultimo_id" to "old1")
        // the main server takes the old id and moves it to its own key
        assertEquals(Pair("old1", true), PushSettings.lastIdOf(main, main) { stored[it] })
        // another server never sends the old id (ntfy would replay everything it kept)
        assertEquals(Pair("", false), PushSettings.lastIdOf(other, main) { stored[it] })
    }

    @Test
    fun ownIdWins() {
        val stored = mapOf("ultimo_id" to "old1", PushSettings.lastIdKey(main) to "a2", PushSettings.lastIdKey(other) to "b7")
        assertEquals(Pair("a2", false), PushSettings.lastIdOf(main, main) { stored[it] })
        assertEquals(Pair("b7", false), PushSettings.lastIdOf(other, main) { stored[it] })
        assertEquals(Pair("", false), PushSettings.lastIdOf(main, main) { null })
    }

    @Test
    fun receivedIdGoesUnderItsServer() {
        val stored = HashMap<String, String>()
        PushSettings.idToStore(other, "b9")?.let { (key, id) -> stored[key] = id }
        assertEquals(mapOf(PushSettings.lastIdKey(other) to "b9"), stored)
        // the main server does not start again from the other server's id
        assertEquals(Pair("", false), PushSettings.lastIdOf(main, main) { stored[it] })
        assertEquals(null, PushSettings.idToStore(other, ""))
        assertEquals(null, PushSettings.idToStore("", "b9"))
    }

    /** App 1.10.4: the time of the last message is per server too (a server that was away is not asked from another's time). */
    @Test
    fun lastAtKeyIsPerServer() {
        assertNotEquals(PushSettings.lastAtKey(main), PushSettings.lastAtKey(other))
        val stored = HashMap<String, Long>()
        stored[PushSettings.lastAtKey(main)] = 1L
        stored[PushSettings.lastAtKey(other)] = 2L
        assertEquals(mapOf(PushSettings.lastAtKey(main) to 1L, PushSettings.lastAtKey(other) to 2L), stored)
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
