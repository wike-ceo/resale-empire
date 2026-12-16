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
        compose.onNodeWithText("Volver a conexión").performScrollTo().performClick()
        compose.onNodeWithText("Conecta tu servidor").assertExists()
    }
}
