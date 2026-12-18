package es.resale.empire

import android.Manifest
import android.app.Notification
import android.app.NotificationManager
import android.content.Intent
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.datastore.preferences.core.edit
import androidx.lifecycle.viewModelScope
import androidx.work.WorkManager
import es.resale.empire.alerts.*
import es.resale.empire.data.*
import es.resale.empire.domain.*
import es.resale.empire.sync.*
import es.resale.empire.ui.*
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.*
import org.json.JSONArray
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
@LooperMode(LooperMode.Mode.PAUSED)
class NativeAlertsRenderTest {
    @get:Rule val compose = createAndroidComposeRule<MainActivity>()
    private val app
        get() = compose.activity.application as EmpireApp

    private val manager
        get() = app.getSystemService(NotificationManager::class.java)

    private val session =
        Session("sample", "https://lab.invalid", "x".repeat(34), false, "a".repeat(32))

    @After
    fun cleanup() {
        app.alerts.clear()
        runBlocking { app.preferences.edit { it.clear() } }
    }

    @Test
    fun permissionAndLocalTest() {
        shadowOf(app).denyPermissions(Manifest.permission.POST_NOTIFICATIONS)
        assertFalse(app.alerts.test(session))
        assertTrue(manager.activeNotifications.isEmpty())
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        assertTrue(app.alerts.test(session))
        assertEquals(8, manager.notificationChannels.size)
        val n = manager.activeNotifications.single().notification
        assertEquals("test", n.channelId)
        assertEquals(Notification.VISIBILITY_SECRET, n.visibility)
        assertTrue(n.extras.getString(Notification.EXTRA_TITLE)!!.contains("Prueba local"))
        assertTrue(n.contentIntent.isImmutable)
        assertEquals(
            AlertRoute(session.alertScope(), 0),
            shadowOf(n.contentIntent).savedIntent.alertRoute(),
        )
        assertNull(Intent("resale.unsafe.1").alertRoute())
    }

    @Test
    fun duplicatePrivateAndRead() {
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        val row =
            json(
                "kind" to "price",
                "id" to 9,
                "label" to "Precio",
                "body" to json("product" to "Artículo reservado", "price" to 7800),
            )
        runBlocking {
            app.preferences.edit {
                it[AlertPrefs.enabled] = true
                it[Options.hide] = true
            }
            repeat(2) { app.alerts.deliver(session, listOf(row)) }
            val n = manager.activeNotifications.single().notification
            assertEquals("following", n.channelId)
            assertFalse(n.extras.getString(Notification.EXTRA_TEXT)!!.contains("78"))
            app.preferences.edit {
                it[Options.hide] = false
                it[Options.privacy] = false
            }
            app.alerts.deliver(session, listOf(row.copyJson().put("id", 10)))
            assertEquals(2, manager.activeNotifications.size)
            assertTrue(
                manager.activeNotifications.any {
                    it.notification.extras.getString(Notification.EXTRA_TEXT)!!.contains("78,00")
                }
            )
            app.alerts.cancel(session, 9)
            app.alerts.deliver(session, listOf(row.put("seen", 1)))
            assertEquals(1, manager.activeNotifications.size)
        }
    }

    @Test
    fun notificationOpensOnlyRetainedProduct() {
        val gateway = LabGateway()
        val sample = app.assets.open("demo.json").bufferedReader().use { Obj(it.readText()) }
        val row = sample.obj("board").rows("rows").first()
        gateway.board.put("rows", JSONArray().put(row))
        gateway.seed
            .put(
                "items",
                JSONArray()
                    .put(
                        json(
                            "id" to 3,
                            "item" to row.idKey,
                            "kind" to "price",
                            "stamp" to 1,
                            "body" to Obj(),
                        )
                    ),
            )
            .put("cursor", 3)
            .put("high_water", 3)
        val repo = Repository(MemoryStore()) { gateway }
        runBlocking {
            repo.login(session.address, session.token, false)
            app.preferences.edit { it[Options.privacy] = false }
        }
        lateinit var vm: SessionViewModel
        compose.runOnIdle {
            vm = SessionViewModel(repo, app.preferences, { error("Private session") })
            compose.activity.setContent { SessionApp(vm, {}) }
        }
        try {
            compose.waitUntil(10000) {
                compose.onAllNodesWithText("Capital disponible").fetchSemanticsNodes().isNotEmpty()
            }
            compose.runOnIdle { vm.openAlert(AlertRoute("c".repeat(32), 3)) }
            compose.onNodeWithText("Capital disponible").assertExists()
            val active = repo.current.session!!
            shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
            runBlocking {
                app.preferences.edit { it[AlertPrefs.enabled] = true }
                app.alerts.deliver(active, repo.current.notices)
            }
            val tap =
                shadowOf(manager.activeNotifications.single().notification.contentIntent)
                    .savedIntent
            compose.runOnIdle { vm.openAlert(tap.alertRoute()) }
            compose.waitUntil(10000) {
                compose.onAllNodesWithText("Volver al listado").fetchSemanticsNodes().isNotEmpty()
            }
            compose.onNodeWithText(row.product.str("title")).assertExists()
            assertEquals(0, gateway.moves)
        } finally {
            vm.viewModelScope.cancel()
        }
    }

    @Test
    fun recoveryBatchIsQuietAndOpensHistory() {
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        val hour = java.time.LocalTime.now().hour
        runBlocking {
            app.preferences.edit {
                it[AlertPrefs.enabled] = true
                it[Options.quiet] = hour
                it[Options.wake] = (hour + 2) % 24
            }
            app.alerts.deliver(
                session,
                (1..10).map { json("id" to it, "body" to Obj(), "kind" to "price") },
            )
        }
        val n = manager.activeNotifications.single().notification
        assertEquals("quiet", n.channelId)
        assertEquals(0L, shadowOf(n.contentIntent).savedIntent.alertRoute()!!.event)
    }

    @Test
    fun isolatedTestHasNoRealRoute() {
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        assertTrue(app.alerts.demoTest())
        val intent =
            shadowOf(manager.activeNotifications.single().notification.contentIntent).savedIntent
        assertNull(intent.alertRoute())
        assertEquals(DemoActivity::class.java.name, intent.component!!.className)
    }

    @Test
    fun diagnosticFollowsSnapshot() {
        val snapshot = mutableStateOf(Snapshot(session = session))
        lateinit var vm: SessionViewModel
        compose.runOnIdle {
            vm =
                SessionViewModel(
                    Repository(MemoryStore()),
                    app.preferences,
                    { error("Private session") },
                )
            compose.activity.setContent {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    DeviceAlerts(vm, SessionUi(), snapshot.value)
                }
            }
        }
        try {
            compose.onNodeWithText("Diagnóstico de conexión").performScrollTo().performClick()
            compose.onNodeWithText("Caché de avisos").assertExists()
            compose.onNodeWithText("0").assertExists()
            compose.runOnIdle {
                snapshot.value = snapshot.value.copy(notices = listOf(Obj(), Obj(), Obj()))
            }
            compose.onNodeWithText("3").assertExists()
            compose.onNodeWithText("Sin configurar").assertExists()
        } finally {
            vm.viewModelScope.cancel()
        }
    }

    @Test
    fun singlePeriodicJob() {
        val wm = WorkManager.getInstance(app)
        fun active() =
            wm.getWorkInfosForUniqueWork(AlertsWork.PERIODIC).get(5, TimeUnit.SECONDS).filterNot {
                it.state.isFinished
            }
        AlertsWork.periodic(app, true, 30)
        AlertsWork.periodic(app, true, 60)
        val job = active().single()
        assertEquals(androidx.work.NetworkType.CONNECTED, job.constraints.requiredNetworkType)
        assertEquals(3600000L, job.periodicityInfo!!.repeatIntervalMillis)
        AlertsWork.periodic(app, false, 60)
        assertTrue(active().isEmpty())
    }
}
