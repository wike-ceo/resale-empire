package es.resale.empire

import es.resale.empire.data.*
import es.resale.empire.domain.*
import es.resale.empire.sync.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import org.json.JSONArray
import org.junit.Assert.*
import org.junit.Test

class BackgroundTest {
    @Test
    fun registrationIsOwnerOnlyAndRefreshes() = runBlocking {
        val commands = mutableListOf<Obj>()
        val remote =
            object : Gateway {
                override fun signals() = emptyFlow<Long>()

                override suspend fun exchange(
                    path: String,
                    method: String,
                    body: Obj?,
                    query: Map<String, String>,
                ): String {
                    assertEquals("device", path)
                    assertEquals("PUT", method)
                    commands.add(body!!)
                    return json("enabled" to true, "registered" to body.has("token")).toString()
                }
            }
        var generation = 1
        val tokens =
            object : TokenProvider {
                override val available = true

                override suspend fun current() = generation.toString().repeat(48)

                override suspend fun remove() {}
            }
        fun session(reader: Boolean) =
            Session("local", "https://lab.invalid/", "x".repeat(34), reader, "a".repeat(32))
        val install = "b".repeat(32)
        assertTrue(runCatching { register(session(true), remote, install, tokens, true) }.isFailure)
        assertTrue(register(session(false), remote, install, tokens, true))
        generation++
        assertTrue(register(session(false), remote, install, tokens, true))
        assertFalse(register(session(false), remote, install, tokens, false))
        assertEquals(3, commands.size)
        assertNotEquals(commands[0].str("token"), commands[1].str("token"))
        assertFalse(commands.last().has("token"))
        assertEquals(1, commands.map { it.str("session") }.distinct().size)
    }

    @Test
    fun oneCursorAcrossConsumersAndRestart() = runBlocking {
        val disk = MemoryStore()
        val fake = LabGateway()
        var high = 0
        val api =
            object : Gateway by fake {
                override suspend fun exchange(
                    path: String,
                    method: String,
                    body: Obj?,
                    query: Map<String, String>,
                ): String {
                    val after =
                        query["after"]?.toLong() ?: return fake.exchange(path, method, body, query)
                    val page = fake.seed.copyJson().put("high_water", high).put("cursor", high)
                    val rows = JSONArray()
                    for (id in after + 1..high.toLong()) rows.put(
                        json("id" to id, "stamp" to 10, "item" to "same", "body" to Obj())
                    )
                    return page.put("items", rows).toString()
                }
            }
        val received = mutableListOf<Long>()
        fun repo() =
            Repository(disk) { api }
                .apply { onEvents = { _, rows -> received += rows.map { it.integer("id") } } }
        val r = repo()
        r.login("https://lab.invalid", "x".repeat(34), false)
        val session = r.current.session!!.id
        high = 2
        coroutineScope { repeat(3) { launch { r.sync(session) } } }
        val restored = repo()
        restored.restore()
        restored.sync(session)
        high++
        restored.sync(session)
        assertEquals(listOf(1L, 2L, 3L), received)
        assertEquals(3L, restored.current.cursor)
        restored.readStatus(session, 3, true)
        assertEquals(1L, restored.current.notices.first().num("seen"))
        var revoked = false
        restored.onSignOut = { revoked = it?.id == session }
        restored.logout()
        assertTrue(revoked)
        assertNull(disk.read("feed"))
    }
}
