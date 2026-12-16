package es.resale.empire

import android.app.Application
import android.content.Context
import androidx.datastore.preferences.core.*
import androidx.datastore.preferences.preferencesDataStore
import es.resale.empire.data.*
import coil.*
import okhttp3.OkHttpClient

val Context.preferences by preferencesDataStore("interface")
object Options {
    val theme=stringPreferencesKey("theme")
    val advanced=booleanPreferencesKey("advanced")
    val compact=booleanPreferencesKey("compact")
    val guideDismissed=booleanPreferencesKey("guide_dismissed")
    val captureBook=stringPreferencesKey("capture_book")
    val privacy=booleanPreferencesKey("privacy")
    val lock=intPreferencesKey("lock")
    val background=booleanPreferencesKey("background")
    val hide=booleanPreferencesKey("hide")
    val photos=booleanPreferencesKey("photos")
    val quiet=intPreferencesKey("quiet")
    val wake=intPreferencesKey("wake")
}

class EmpireApp:Application(),ImageLoaderFactory {
    val repo by lazy { Repository(Vault(this)) }
    override fun newImageLoader()=ImageLoader.Builder(this)
        .okHttpClient(OkHttpClient.Builder().followRedirects(false).followSslRedirects(false).build())
        .diskCache(null).build()
}
