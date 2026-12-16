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
import androidx.work.WorkManager
import es.resale.empire.*
import es.resale.empire.alerts.*
import es.resale.empire.data.Snapshot
import es.resale.empire.domain.*
import es.resale.empire.sync.*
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
        if (!value) {
            alerts.clear()
            coroutine.launch {
                AlertsWork.configure(app, false, prefs[AlertsWork.period] ?: 30, false)
            }
        }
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
    BackgroundOptions(vm, ui, data, prefs, granted)
}

@Composable
private fun BackgroundOptions(
    vm: SessionViewModel,
    ui: SessionUi,
    data: Snapshot,
    prefs: Preferences,
    granted: Boolean,
) {
    val ctx = LocalContext.current
    val app = ctx.applicationContext as EmpireApp
    val scope = rememberCoroutineScope()
    val s = data.session ?: return
    val on = prefs[Options.background] == true
    val push = prefs[AlertsWork.push] == true
    val period = prefs[AlertsWork.period] ?: 30
    val allowed = granted && prefs[AlertPrefs.enabled] == true
    fun save(enabled: Boolean, minutes: Int, usePush: Boolean) {
        scope.launch { AlertsWork.configure(app, enabled, minutes, usePush) }
    }
    Panel("Sincronización diferida") {
        if (allowed) OptionSwitch("Buscar avisos en segundo plano", on) { save(it, period, false) }
        else Hint("Activa las notificaciones para recibir avisos con la aplicación cerrada.")
        if (on && allowed) {
            val labels = AlertsWork.intervals.map { "$it min" }
            Choices(labels, "$period min") { v ->
                save(true, AlertsWork.intervals[labels.indexOf(v)], push)
            }
            Hint(
                "Android decide el momento de entrega según red y batería. El servidor debe seguir monitorizando."
            )
            if (Push.available && !s.feedOnly && s.address.startsWith("https://")) {
                OptionSwitch("Activar Firebase Cloud Messaging", push) { save(true, period, it) }
                Hint(
                    "Opcional. Registra el dispositivo para recibir señales de actualización sin datos comerciales."
                )
            }
        }
        Expand("Diagnóstico de conexión") {
            PairLine(
                "Servidor",
                when (ui.link) {
                    Link.CURRENT -> "Conectado"
                    Link.CONNECTING -> "Conectando"
                    Link.PAUSED -> "En pausa"
                    else -> "Sin sincronizar"
                },
            )
            PairLine("Canal SSE", if (app.repo.streaming) "Activo" else "Inactivo")
            PairLine("Última consulta de avisos", stamp(prefs[AlertsWork.last] ?: 0))
            PairLine("Último resumen", stamp(data.updated))
            PairLine("Caché de avisos", data.notices.size.toString())
            PairLine(
                "FCM",
                when {
                    !Push.available -> "Sin configurar"
                    s.feedOnly -> "Solo administración"
                    !push -> "Desactivado"
                    else -> "Activado"
                },
            )
            PairLine(
                "Último registro",
                prefs[AlertsWork.registered]?.let(::stamp) ?: "Sin registro confirmado",
            )
            if (on) {
                val jobs by
                    remember {
                            WorkManager.getInstance(ctx)
                                .getWorkInfosForUniqueWorkFlow(AlertsWork.PERIODIC)
                        }
                        .collectAsState(initial = emptyList())
                val next = jobs.firstOrNull { !it.state.isFinished }?.nextScheduleTimeMillis
                PairLine(
                    "Próxima consulta aproximada",
                    next?.takeIf { it > 0 && it < Long.MAX_VALUE }?.let(::stamp)
                        ?: "Pendiente de Android",
                )
            }
            listOfNotNull(prefs[AlertsWork.error], prefs[AlertsWork.pushError]).forEach { Text(it) }
            OutlinedButton({ vm.probe(s.address) }, enabled = !ui.busy) {
                Text("Comprobar servidor")
            }
            OutlinedButton(vm::reconnect, enabled = !ui.busy) { Text("Sincronizar ahora") }
        }
        Expand("Ayuda para Xiaomi y HyperOS") {
            Hint(
                "Revisa permisos y canales de esta app. Si faltan avisos, comprueba el inicio automático, los datos en segundo plano y el perfil de batería de RESALE EMPIRE. El ahorro de energía y la suspensión pueden retrasar las consultas."
            )
            TextButton({
                runCatching {
                        ctx.startActivity(
                            Intent(
                                Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                android.net.Uri.parse("package:" + ctx.packageName),
                            )
                        )
                    }
                    .onFailure { vm.notice("Abre los ajustes de la aplicación.") }
            }) {
                Text("Ajustes de esta aplicación")
            }
        }
    }
}

@Composable
internal fun DemoTest(vm: SessionViewModel) {
    val app = LocalContext.current.applicationContext as EmpireApp
    fun send() {
        vm.notice(
            if (app.alerts.demoTest()) "Prueba de demostración enviada a Android."
            else "Android bloquea el canal de prueba."
        )
    }
    val permission =
        rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
            if (it) send() else vm.notice("Android no permite las notificaciones.")
        }
    OutlinedButton({
        if (Build.VERSION.SDK_INT >= 33 && !app.alerts.allowed())
            permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        else send()
    }) {
        Text("Probar aviso de demostración")
    }
}

@Composable
internal fun ReadOnlyAlerts(vm: SessionViewModel, data: Snapshot) {
    val session = data.session ?: return
    val route by vm.alertRoute.collectAsState()
    val target = route?.takeIf { it.scope == session.alertScope() }?.event
    val selected = data.notices.find { it.num("id") == target }
    var term by remember(target) { mutableStateOf("") }
    var page by remember(term, target) { mutableIntStateOf(0) }
    val filtered =
        data.notices.filter {
            listOf(it.str("label"), it.obj("body").str("product"), it.obj("body").str("reason"))
                .any { text -> text.contains(term, true) }
        }
    Expand("Historial local de avisos", target != null) {
        Field("Buscar en la copia", term) { term = it }
        val rows =
            if (selected == null || term.isNotBlank()) filtered
            else listOf(selected) + filtered.filterNot { it === selected }
        rows.drop(page * 8).take(8).forEach {
            val summary = summaryText(it, false)
            Text(summary.first, style = MaterialTheme.typography.titleMedium)
            Hint(stamp((it.num("stamp") ?: 0) * 1000) + " · " + summary.second)
        }
        Strip {
            TextButton({ page-- }, enabled = page > 0) { Text("Recientes") }
            TextButton({ page++ }, enabled = rows.size > (page + 1) * 8) { Text("Anteriores") }
        }
    }
}
