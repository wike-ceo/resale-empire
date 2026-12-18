package es.resale.empire

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import es.resale.empire.data.Repository
import es.resale.empire.data.Store
import es.resale.empire.domain.Obj
import es.resale.empire.security.WindowPolicy
import es.resale.empire.ui.*

/** A fresh opaque window with no access to the private repository, even on recreation. */
class DemoActivity : ComponentActivity() {
    private val policy by lazy { WindowPolicy(window, demo = true) }
    private val model by viewModels<SessionViewModel> {
        val app = application
        viewModelFactory {
            initializer {
                val isolated = Repository(object : Store {
                    override fun read(slot: String): Obj? = null
                    override fun write(slot: String,value: Obj?) = error("Solo demostración")
                    override fun clear() = error("Solo demostración")
                }) { error("Sin servidor") }
                SessionViewModel(isolated,app.preferences,readDemo={
                    app.assets.open("demo.json").bufferedReader().use { Obj(it.readText()) }
                },demoOnly=true)
            }
        }
    }

    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        policy.apply()
        enableEdgeToEdge()
        setContent {
            val ui by model.ui.collectAsStateWithLifecycle()
            when(ui.screen) {
                Screen.DEMO -> SessionApp(model, {}, exitDemo = ::finish)
                Screen.BOOT -> Text("Preparando ejemplos…")
                else -> Text("No se pudieron abrir los ejemplos. Vuelve a conexión.")
            }
        }
    }
    override fun onResume() { super.onResume(); policy.resume() }
    override fun onWindowFocusChanged(hasFocus:Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if(hasFocus) policy.apply()
    }
}
