package es.resale.empire

import android.net.ConnectivityManager
import android.net.Network
import android.os.Bundle
import es.resale.empire.security.WindowPolicy
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import android.content.Intent
import es.resale.empire.alerts.alertRoute

import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import es.resale.empire.domain.Obj
import es.resale.empire.security.DeviceGate
import es.resale.empire.sync.Link
import es.resale.empire.ui.*

class MainActivity:ComponentActivity(){
    private val policy by lazy { WindowPolicy(window) }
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
        policy.apply()
        enableEdgeToEdge()
        // Only a reference to a locally retained event can affect navigation.
        if(savedInstanceState==null)model.openAlert(intent.alertRoute())
        setContent {
            SessionApp(model,gate::authenticate,policy=policy,openDemo={
                startActivity(Intent(this,DemoActivity::class.java))
            })
        }
    }
    override fun onNewIntent(intent:Intent){
        super.onNewIntent(intent)
        model.openAlert(intent.alertRoute())
    }
    override fun onResume(){
        super.onResume()
        if(model.ui.value.screen!=Screen.ACTIVE)policy.update(false)
        policy.resume()
    }
    override fun onPause(){policy.pause();super.onPause()}
    override fun onWindowFocusChanged(hasFocus:Boolean){
        super.onWindowFocusChanged(hasFocus)
        if(hasFocus) policy.apply()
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
