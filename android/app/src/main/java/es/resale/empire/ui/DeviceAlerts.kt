package es.resale.empire.ui

import android.Manifest
import android.content.Intent
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.*
import androidx.datastore.preferences.core.*
import androidx.lifecycle.compose.LifecycleResumeEffect
import es.resale.empire.*
import es.resale.empire.alerts.*
import es.resale.empire.data.Snapshot
import kotlinx.coroutines.launch

@Composable
internal fun OptionSwitch(label: String, value: Boolean, change: (Boolean) -> Unit) {
    Row(full, verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Switch(value, change, modifier = Modifier.semantics { contentDescription = label })
    }
}

@Composable
internal fun DeviceAlerts(vm: SessionViewModel, ui: SessionUi, data: Snapshot) {
    val session = data.session ?: return
    val ctx = LocalContext.current
    val app = ctx.applicationContext as EmpireApp
    val coroutine = rememberCoroutineScope()
    val prefs by app.preferences.data.collectAsState(initial = emptyPreferences())
    val alerts = app.alerts
    var granted by remember { mutableStateOf(alerts.allowed()) }
    LifecycleResumeEffect(Unit) {
        granted = alerts.allowed()
        onPauseOrDispose {}
    }
    fun update(block: (MutablePreferences) -> Unit) {
        coroutine.launch { app.preferences.edit { block(it) } }
    }
    fun enable(value: Boolean) {
        update { it[AlertPrefs.enabled] = value }
        if (!value) alerts.clear()
    }
    val permission =
        rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
            granted = it && alerts.allowed()
            enable(granted)
            if (!granted) vm.notice("Permiso denegado. Puedes activarlo en Ajustes de Android.")
        }
    Panel("Avisos en este dispositivo") {
        Hint(
            if (granted) "Android permite las notificaciones."
            else "Android bloquea las notificaciones."
        )
        OptionSwitch("Notificar nuevos avisos", prefs[AlertPrefs.enabled] == true && granted) {
            value ->
            alerts.channels()
            if (value && Build.VERSION.SDK_INT >= 33 && !granted)
                permission.launch(Manifest.permission.POST_NOTIFICATIONS)
            else if (value && !granted)
                vm.notice("Activa las notificaciones en los ajustes de Android.")
            else enable(value)
        }
        OutlinedButton(
            {
                vm.notice(
                    if (alerts.test(session)) "Prueba local enviada a Android."
                    else "Comprueba el permiso y el canal de prueba."
                )
            },
            enabled = granted,
        ) {
            Text("Probar notificación local")
        }
        TextButton({
            alerts.channels()
            runCatching {
                    ctx.startActivity(
                        Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_APP_PACKAGE, ctx.packageName)
                    )
                }
                .onFailure { vm.notice("Abre Ajustes → Aplicaciones → RESALE EMPIRE.") }
        }) {
            Text("Canales y permisos de Android")
        }
        Expand("Privacidad, horarios y tipos") {
            OptionSwitch("Ocultar detalles del aviso", prefs[Options.hide] != false) { v ->
                update { it[Options.hide] = v }
                alerts.clear()
            }
            Hint(
                "La pantalla bloqueada siempre oculta los avisos. Con bloqueo de la app o privacidad activada se omiten los detalles."
            )
            val start = prefs[Options.quiet] ?: 0
            val end = prefs[Options.wake] ?: 0
            Hint(
                "Silencio local de $start h a $end h. Horas iguales desactivan el silencio. Los avisos se reciben sin sonido."
            )
            val times = (0..23).map { "$it h" }
            Text("Desde")
            Choices(times, times[start]) { v -> update { it[Options.quiet] = times.indexOf(v) } }
            Text("Hasta")
            Choices(times, times[end]) { v -> update { it[Options.wake] = times.indexOf(v) } }
            AlertPrefs.kinds.forEach { (kind, name) ->
                OptionSwitch(name, kind !in prefs[AlertPrefs.muted].orEmpty()) { active ->
                    update {
                        val before = it[AlertPrefs.muted].orEmpty()
                        it[AlertPrefs.muted] = if (active) before - kind else before + kind
                    }
                }
            }
            Hint(
                "Solo en este teléfono, para productos, precios y favoritos. Si falta un dato filtrado, el aviso sigue en el historial."
            )
            val platforms = listOf("Todas", "ebay", "wallapop")
            Choices(platforms, prefs[AlertPrefs.platform].orEmpty().ifBlank { "Todas" }) { v ->
                update { it[AlertPrefs.platform] = if (v == "Todas") "" else v }
            }
            OptionSwitch("Solo confianza alta", prefs[AlertPrefs.highConfidence] == true) { v ->
                update { it[AlertPrefs.highConfidence] = v }
            }
            OptionSwitch("Solo sin riesgos indicados", prefs[AlertPrefs.avoidRisk] == true) { v ->
                update { it[AlertPrefs.avoidRisk] = v }
            }
            var categories by
                remember(prefs[AlertPrefs.categories]) {
                    mutableStateOf(prefs[AlertPrefs.categories].orEmpty())
                }
            Field("Categorías locales separadas por comas", categories) { categories = it }
            TextButton({
                update { it[AlertPrefs.categories] = categories }
                vm.notice("Filtro local guardado.")
            }) {
                Text("Guardar categorías")
            }
        }
    }
}
