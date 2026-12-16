package es.resale.empire

import android.net.ConnectivityManager
import android.net.Network
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.DisposableEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import es.resale.empire.domain.Obj
import es.resale.empire.security.DeviceGate
import es.resale.empire.sync.Link
import es.resale.empire.ui.*

class MainActivity:ComponentActivity(){
    private val model by viewModels<SessionViewModel> {
        val app=application as EmpireApp
        viewModelFactory {
            initializer {
                SessionViewModel(app.repo,app.preferences,readDemo={
                    app.assets.open("demo.json").bufferedReader().use { Obj(it.readText()) }
                })
            }
        }
    }
    private val gate=DeviceGate(this){model.notice(it)}
    private val network=object:ConnectivityManager.NetworkCallback(){
        override fun onAvailable(network:Network){
            runOnUiThread { if(model.ui.value.link==Link.STALE)model.reconnect() }
        }
    }
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        enableEdgeToEdge()
        // The launcher never accepts a URL, token or financial command from an intent.
        setContent {
            val screen = model.ui.collectAsStateWithLifecycle().value.screen
            if (screen == Screen.DEMO || screen == Screen.BOOT || screen == Screen.RECOVERY) {
                DisposableEffect(window) {
                    window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
                    onDispose { window.addFlags(WindowManager.LayoutParams.FLAG_SECURE) }
                }
            }
            SessionApp(model,gate::authenticate)
        }
    }
    override fun onStart(){
        super.onStart()
        model.start()
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(network)
    }
    override fun onStop(){
        model.stop()
        getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(network)
        super.onStop()
    }
    override fun onDestroy(){
        gate.close()
        super.onDestroy()
    }
}
