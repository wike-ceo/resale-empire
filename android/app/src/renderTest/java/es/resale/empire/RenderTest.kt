package es.resale.empire

import android.view.WindowManager
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.datastore.preferences.core.edit
import es.resale.empire.security.WindowPolicy
import es.resale.empire.ui.*
import java.io.File
import kotlinx.coroutines.runBlocking
import org.junit.*
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "w390dp-h844dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class RenderTest {
    @get:Rule val compose = createAndroidComposeRule<DemoActivity>()

    private fun assertScreenProtection(expected: Boolean) {
        compose.runOnIdle {
            val flags = compose.activity.window.attributes.flags
            Assert.assertEquals(expected, flags and WindowManager.LayoutParams.FLAG_SECURE != 0)
        }
    }

    // The local DataStore can survive activity recreation and subsequent Robolectric scenarios.
    @After
    fun resetDemoChoices() {
        val app = androidx.test.core.app.ApplicationProvider.getApplicationContext<EmpireApp>()
        runBlocking {
            app.preferences.edit {
                it.remove(Options.advanced)
                it.remove(Options.theme)
                it.remove(Options.guideDismissed)
                it.remove(Options.compact)
            }
        }
    }

    @Test fun demo() = tour("movil-claro")

    @Test @Config(qualifiers = "w1024dp-h768dp-night-mdpi") fun tablet() = tour("tablet-oscuro")

    @Test @Config(qualifiers = "w390dp-h844dp-night-mdpi") fun darkPhone() = tour("movil-oscuro")

    @Test @Config(qualifiers = "w1024dp-h768dp-mdpi") fun lightTablet() = tour("tablet-claro")

    private fun ready() {
        compose.waitUntil(20000) {
            compose.onAllNodesWithText("Demostración local").fetchSemanticsNodes().isNotEmpty()
        }
    }

    @Test
    fun modesAndGuide() {
        ready()
        compose.onNodeWithText("Guía rápida de la demostración").performScrollTo().performClick()
        compose.onNodeWithText("Abrir ejemplo").performScrollTo().assertIsDisplayed()
        capture("guia")
        compose.onNodeWithText("Omitir guía").performScrollTo().performClick()
        compose.waitUntil(10000) {
            compose.onAllNodesWithText("Omitir guía").fetchSemanticsNodes().isEmpty()
        }
        fun openTab(name: String) {
            compose.onNodeWithContentDescription(name, useUnmergedTree = true).performClick()
            compose.waitForIdle()
        }
        fun settings() {
            openTab("Más")
            compose
                .onNode(hasText("Configuración") and hasClickAction())
                .performScrollTo()
                .performClick()
        }
        openTab("Oportunidades")
        compose.onAllNodesWithText("Reventa estimada")[0].assertExists()
        compose.onNodeWithText("Venta en 30 días").assertDoesNotExist()
        capture("modo-sencillo")
        settings()
        compose.onNodeWithText("Sencillo").assertIsSelected()
        compose.onNodeWithText("Avanzado").performScrollTo().performClick()
        compose.waitUntil(10000) {
            compose
                .onAllNodes(hasText("Avanzado") and isSelected())
                .fetchSemanticsNodes()
                .isNotEmpty()
        }
        compose.onNodeWithText("Oscuro").performScrollTo().performClick()
        compose.waitUntil(10000) {
            compose
                .onAllNodes(hasText("Oscuro") and isSelected())
                .fetchSemanticsNodes()
                .isNotEmpty()
        }
        capture("preferencias-avanzado")
        compose
            .onNodeWithText("Guía rápida de la demostración")
            .performScrollTo()
            .assertIsDisplayed()
        openTab("Oportunidades")
        compose.onAllNodesWithText("Reventa estimada")[0].assertExists()
        compose.onAllNodesWithText("Venta en 30 días")[0].assertExists()
        capture("modo-avanzado")
        compose.onAllNodesWithText("Detalle")[0].performScrollTo().performClick()
        compose.onNodeWithText("Ocultar análisis").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Evidencia").performScrollTo().assertIsDisplayed()
        capture("analisis-desplegado")
        compose.activityRule.scenario.recreate()
        ready()
        compose.onNodeWithText("Volver al listado").assertExists()
        assertScreenProtection(false)
    }

    // Isolated UI fixture. No credentials, real session or device screenshot.
    @Test
    fun privacyWithLargeType() {
        ready()
        compose.runOnIdle {
            compose.activity.setContent {
                CompositionLocalProvider(LocalDensity provides Density(1f, 1.3f)) {
                    MaterialTheme(colorScheme = day, typography = empireType) {
                        var enabled by remember { mutableStateOf(false) }
                        Surface(Modifier.fillMaxSize(), color = day.background) {
                            Column(
                                Modifier.padding(16.dp),
                                verticalArrangement = Arrangement.spacedBy(16.dp),
                            ) {
                                Text(
                                    "Configuración",
                                    style = MaterialTheme.typography.headlineMedium,
                                )
                                Text("Ejemplo de sesión comercial · datos ficticios")
                                Privacy(false, enabled, false) { enabled = it }
                            }
                        }
                    }
                }
            }
        }
        val toggle =
            compose.onNodeWithContentDescription("Permitir capturas y grabaciones de pantalla")
        toggle.assertIsOff().assertIsDisplayed()
        capture("ejemplo-privacidad-130")
        toggle.performClick().assertIsOn()
        toggle.performClick().assertIsOff()
    }

    @Test
    fun compactFilterAndSale() {
        ready()
        compose.onNodeWithContentDescription("Oportunidades", useUnmergedTree = true).performClick()
        compose.onNodeWithText("En presupuesto").performClick().assertIsSelected()
        compose.onNodeWithText("Compacta").performClick()
        compose.waitUntil(10000) {
            compose.onAllNodesWithText("Vista normal").fetchSemanticsNodes().isNotEmpty()
        }
        capture("compacta")
        compose.onNodeWithContentDescription("Operaciones", useUnmergedTree = true).performClick()
        compose.onNodeWithText("Inventario").performScrollTo().performClick()
        compose.onNodeWithText("Abiertas").performClick()
        compose.onAllNodesWithText("Detalle y operaciones")[0].performScrollTo().performClick()
        compose.onNode(hasScrollToIndexAction()).performScrollToIndex(2)
        capture("ficha-inventario")
        val sale = compose.onNode(hasText("Venta") and hasClickAction()).performScrollTo()
        sale.assertIsDisplayed().performClick()
        capture("venta-demo")
        compose.onNodeWithText("Importe de la venta €").performTextInput("420")
        compose.onNodeWithText("Revisar movimiento").performScrollTo().performClick()
        compose.onNodeWithText("Costes registrados").assertExists()
        compose.onNodeWithText("Ingreso por venta").assertExists()
        compose.onNodeWithText("Terminar ensayo").performClick()
        compose.onNodeWithText("Comprar").assertExists()
        assertScreenProtection(false)
    }

    @Test
    fun windowTransitions() {
        ready()
        compose.runOnIdle {
            val window = requireNotNull(android.app.Dialog(compose.activity).window)
            fun protected() =
                window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE != 0
            val policy = WindowPolicy(window)
            Assert.assertTrue(protected())
            policy.resume()
            Assert.assertTrue(protected())
            policy.update(true)
            Assert.assertFalse(protected())
            policy.pause()
            Assert.assertTrue(protected())
            policy.resume()
            Assert.assertFalse(protected())
            policy.update(false)
            Assert.assertTrue(protected())
            Assert.assertEquals(
                androidx.compose.ui.window.SecureFlagPolicy.SecureOff,
                WindowPolicy.dialog(true).securePolicy,
            )
            Assert.assertEquals(
                androidx.compose.ui.window.SecureFlagPolicy.SecureOn,
                WindowPolicy.dialog().securePolicy,
            )
        }
    }

    private fun tour(size: String) {
        compose.waitUntil(20000) {
            compose.onAllNodesWithText("Demostración local").fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithText("Capital disponible").assertExists()
        capture("$size-inicio")
        for ((section, id) in
            listOf(
                "Oportunidades" to "ofertas",
                "Operaciones" to "operaciones",
                "Inteligencia" to "analisis",
                "Más" to "avisos",
            )) {
            compose.onNodeWithContentDescription(section, useUnmergedTree = true).performClick()
            compose.waitForIdle()
            capture("$size-$id")
            val destinations =
                when (id) {
                    "ofertas" -> listOf("Favoritos")
                    "operaciones" -> listOf("Capital", "Inventario")
                    "analisis" -> listOf("Mercados", "Rendimiento", "Simulador")
                    else -> listOf("Sistema", "Configuración")
                }
            for (dest in destinations) {
                compose
                    .onAllNodes(hasText(dest) and hasClickAction())[0]
                    .performScrollTo()
                    .performClick()
                compose.waitForIdle()
                compose.onAllNodesWithText(dest).assertCountEquals(2)
                capture("$size-$dest")
            }
        }
    }

    @Test
    fun actions() {
        compose.waitUntil(20000) {
            compose.onAllNodesWithText("Demostración local").fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithContentDescription("Oportunidades", useUnmergedTree = true).performClick()
        compose.waitForIdle()
        compose.onNodeWithText("Buscar producto o modelo").performTextInput("no-existe-este-título")
        compose.onNodeWithText("Sin datos para esta selección", substring = true).assertExists()
        compose.onNodeWithText("Buscar producto o modelo").performTextClearance()
        compose.onAllNodesWithText("Detalle")[0].performScrollTo().performClick()
        compose.onNodeWithText("Volver al listado").assertExists()
        capture("movil-detalle")
        compose.onNodeWithText("Registrar compra").performScrollTo().performClick()
        compose.onNodeWithText("Revisar movimiento").performScrollTo().performClick()
        compose.onNodeWithText("Simulación aislada").assertExists()
        compose.onNodeWithText("Terminar ensayo").performClick()
        compose.onNodeWithText("Comprar").assertExists()
        compose.onNodeWithText("Volver a conexión").performClick()
        Assert.assertTrue(compose.activity.isFinishing)
    }

    @Test
    @Config(qualifiers = "w1024dp-h1024dp-mdpi")
    fun compareAndRestore() {
        compose.waitUntil(20000) {
            compose.onAllNodesWithText("Demostración local").fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithContentDescription("Oportunidades", useUnmergedTree = true).performClick()
        compose.onAllNodesWithText("Comparar")[0].performScrollTo().performClick()
        compose.onAllNodesWithText("Comparar")[1].performScrollTo().performClick()
        compose.onNodeWithText("Comparar · 2 de 4").performScrollTo().performClick()
        compose.onNodeWithText("Vaciar comparación").assertExists()
        capture("tablet-comparador")
        compose.activityRule.scenario.recreate()
        compose.waitForIdle()
        compose.onNodeWithText("Vaciar comparación").assertExists()
        compose.onNodeWithText("Vaciar comparación").performClick()
        compose.onNodeWithText("Buscar producto o modelo").assertExists()
    }

    private fun capture(id: String) {
        assertScreenProtection(false)
        compose.runOnIdle {
            val view = compose.activity.window.decorView
            val bmp =
                android.graphics.Bitmap.createBitmap(
                    view.width,
                    view.height,
                    android.graphics.Bitmap.Config.ARGB_8888,
                )
            view.draw(android.graphics.Canvas(bmp))
            if ("-claro-" in id || "-oscuro-" in id) {
                val luminance = android.graphics.Color.red(bmp.getPixel(view.width - 2, 2))
                Assert.assertEquals(id, "-claro-" in id, luminance > 128)
            }
            File("build/refined-renders")
                .also { it.mkdirs() }
                .resolve("$id.png")
                .outputStream()
                .use { bmp.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        }
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class AccessRenderTest {
    @get:Rule val compose = createAndroidComposeRule<MainActivity>()

    @Test
    fun loginRemainsSecureWhileLaunchingDemo() {
        compose.waitUntil(20000) {
            compose.onAllNodesWithText("Conecta tu servidor").fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithText("Explorar demostración").performScrollTo().performClick()
        compose.runOnIdle {
            val a = compose.activity
            Assert.assertNotEquals(
                0,
                a.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE,
            )
            Assert.assertEquals(
                DemoActivity::class.java.name,
                org.robolectric.Shadows.shadowOf(a).nextStartedActivity.component?.className,
            )
        }
    }
}
