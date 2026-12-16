package es.resale.empire

import android.app.Application
import android.content.Context
import androidx.datastore.preferences.core.*
import androidx.datastore.preferences.preferencesDataStore
import coil.*
import coil.memory.MemoryCache
import es.resale.empire.data.*
import okhttp3.OkHttpClient

val Context.preferences by preferencesDataStore("interface")

object Options {
    val theme = stringPreferencesKey("theme")
    val advanced = booleanPreferencesKey("advanced")
    val compact = booleanPreferencesKey("compact")
    val guideDismissed = booleanPreferencesKey("guide_dismissed")
    val captureBook = stringPreferencesKey("capture_book")
    val privacy = booleanPreferencesKey("privacy")
    val lock = intPreferencesKey("lock")
    val background = booleanPreferencesKey("background")
    val hide = booleanPreferencesKey("hide")
    val photos = booleanPreferencesKey("photos")
    val quiet = intPreferencesKey("quiet")
    val wake = intPreferencesKey("wake")
}

class EmpireApp : Application(), ImageLoaderFactory, androidx.work.Configuration.Provider {
    override val workManagerConfiguration by lazy { androidx.work.Configuration.Builder().build() }
    private val photos by lazy { MemoryCache.Builder(this).maxSizeBytes(16 * 1024 * 1024).build() }
    val alerts by lazy { es.resale.empire.alerts.NativeAlerts(this) }
    val repo by lazy {
        Repository(Vault(this)).also {
            it.onEvents = alerts::deliver
            it.onClear = {
                alerts.clear()
                photos.clear()
            }
            it.onHealth = alerts::health
            it.onIssue = alerts::issue
            it.onRead = alerts::cancel
            it.onSignOut = { session -> es.resale.empire.sync.AlertsWork.signOut(this, session) }
        }
    }

    override fun newImageLoader() =
        ImageLoader.Builder(this)
            .okHttpClient(
                OkHttpClient.Builder().followRedirects(false).followSslRedirects(false).build()
            )
            .memoryCache(photos)
            .diskCache(null)
            .build()
}
