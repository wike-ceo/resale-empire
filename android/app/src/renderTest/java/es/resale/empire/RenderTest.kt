package es.resale.empire

import android.view.WindowManager
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import java.io.File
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
    @get:Rule val compose = createAndroidComposeRule<MainActivity>()

    private fun assertScreenProtection(expected: Boolean) {
        compose.runOnIdle {
            val flags = compose.activity.window.attributes.flags
            Assert.assertEquals(expected, flags and WindowManager.LayoutParams.FLAG_SECURE != 0)
        }
    }

    @Test fun demo() = tour("movil")

    @Test @Config(qualifiers = "w1024dp-h768dp-night-mdpi") fun tablet() = tour("tablet")

    private fun tour(size: String) {
        compose.waitUntil(20000) {
            compose.onAllNodesWithText("Comprobar demo aislada").fetchSemanticsNodes().isNotEmpty()
        }
        assertScreenProtection(true)
        compose.onNodeWithText("Comprobar demo aislada").performScrollTo().performClick()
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
            compose.onAllNodesWithText("Comprobar demo aislada").fetchSemanticsNodes().isNotEmpty()
        }
        assertScreenProtection(true)
        compose.onNodeWithText("Comprobar demo aislada").performScrollTo().performClick()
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
        compose.onNodeWithText("Conecta tu servidor").assertExists()
        assertScreenProtection(true)
    }

    @Test
    @Config(qualifiers = "w1024dp-h1024dp-mdpi")
    fun compareAndRestore() {
        compose.waitUntil(20000) {
            compose.onAllNodesWithText("Comprobar demo aislada").fetchSemanticsNodes().isNotEmpty()
        }
        assertScreenProtection(true)
        compose.onNodeWithText("Comprobar demo aislada").performScrollTo().performClick()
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
            File("build/commercial-renders")
                .also { it.mkdirs() }
                .resolve("$id.png")
                .outputStream()
                .use { bmp.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        }
    }
}
