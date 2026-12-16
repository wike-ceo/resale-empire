package es.resale.empire

import android.view.WindowManager
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import es.resale.empire.data.*
import es.resale.empire.domain.*
import org.junit.*
import org.junit.Assert.*
import java.io.File
import java.security.KeyStore
import java.util.UUID

class VaultDeviceTest {
    @Test fun encryptedReopenTamperingAndLogout(){
        val context=InstrumentationRegistry.getInstrumentation().targetContext
        val namespace="test"+UUID.randomUUID()
        val store=Vault(context,namespace)
        val marker="prueba-"+UUID.randomUUID()
        val folder=File(context.noBackupFilesDir,namespace)
        try {
            store.write("session",json("token" to marker))
            assertEquals(marker,Vault(context,namespace).read("session")!!.str("token"))
            val file=File(folder,"session")
            val bytes=file.readBytes()
            assertFalse(String(bytes).contains(marker))
            File(folder,"feed").writeBytes(bytes)
            assertTrue(runCatching { store.read("feed") }.isFailure)
            bytes[bytes.lastIndex]=(bytes.last().toInt() xor 1).toByte()
            file.writeBytes(bytes)
            assertTrue(runCatching { store.read("session") }.isFailure)
        }finally{ store.clear() }
        assertNull(store.read("session"))
        val keys=KeyStore.getInstance("AndroidKeyStore").apply {load(null)}
        assertFalse(keys.containsAlias("$namespace.local.1"))
    }
}

class SetupDeviceTest {
    @get:Rule val compose=createAndroidComposeRule<MainActivity>()
    @Test fun setupAndDemo(){
        compose.activityRule.scenario.onActivity {
            assertTrue((it.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE)!=0)
        }
        compose.waitUntil(60_000){
            compose.onAllNodesWithText("Conecta tu servidor").fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithText("Validar e iniciar sesión").assertIsNotEnabled()
        compose.onNodeWithText("Comprobar demo aislada").performScrollTo().performClick()
        compose.waitUntil(60_000){
            compose.onAllNodesWithText("Demostración local").fetchSemanticsNodes().isNotEmpty()
        }
        compose.runOnIdle {
            val active=androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry.getInstance()
                .getActivitiesInStage(androidx.test.runner.lifecycle.Stage.RESUMED).single()
            assertTrue(active is DemoActivity)
            assertEquals(0,active.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE)
        }
        compose.onNodeWithText("Capital disponible").assertExists()
        compose.onNodeWithText("Volver a conexión").performClick()
        compose.onNodeWithText("Conecta tu servidor").assertExists()
        compose.activityRule.scenario.onActivity { assertTrue((it.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE)!=0) }
    }
}

/** Invoked twice by tests.android_lab --device, across a process stop and a network cut. */
class PrivateOriginTest {
    @Test fun processBoundary() {
        val stage=InstrumentationRegistry.getArguments().getString("labStage")
        org.junit.Assume.assumeTrue(stage=="seed" || stage=="restore")
        val context=InstrumentationRegistry.getInstrumentation().targetContext
        val vault=Vault(context,"lab7a")
        val repo=Repository(vault)
        kotlinx.coroutines.runBlocking {
            if(stage=="seed"){
                val file=File(context.noBackupFilesDir,"ephemeral.lab")
                val config=Obj(file.readText())
                check(file.delete())
                vault.clear()
                val address="http://127.0.0.1:"+config.getInt("port")
                Remote.probe(address)
                repo.login(address,config.getString("owner"),false)
                val id=repo.current.session!!.id
                repo.api(id).exchange("scan","POST")
                repo.sync(id)
                repo.refresh(id)
                check(repo.current.notices.isNotEmpty())
                check(repo.current.cursor>0)
                check(repo.current.board.rows("rows").isNotEmpty())
            }else{
                try {
                    repo.restore()
                    val s=requireNotNull(repo.current.session)
                    val old=repo.current.cursor
                    check(old>0 && repo.current.updated>0 && repo.current.notices.isNotEmpty())
                    check(repo.current.board.rows("rows").isNotEmpty())
                    check(runCatching { repo.sync(s.id) }.exceptionOrNull() is java.io.IOException)
                    check(repo.current.cursor==old)
                    repo.logout()
                    check(vault.read("session")==null && vault.read("feed")==null)
                }finally{vault.clear()}
            }
        }
    }
}
