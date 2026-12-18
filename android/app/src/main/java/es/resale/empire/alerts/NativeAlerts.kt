package es.resale.empire.alerts

import android.Manifest
import android.annotation.SuppressLint
import android.app.*
import android.content.*
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.datastore.preferences.core.*
import es.resale.empire.*
import es.resale.empire.data.*
import es.resale.empire.domain.*
import es.resale.empire.sync.AlertsWork
import java.time.LocalTime
import kotlinx.coroutines.flow.first

object AlertPrefs {
    val enabled = booleanPreferencesKey("nativeAlerts")
    val muted = stringSetPreferencesKey("mutedKinds")
    val platform = stringPreferencesKey("mobilePlatform")
    val highConfidence = booleanPreferencesKey("mobileConfidence")
    val avoidRisk = booleanPreferencesKey("mobileRisk")
    val categories = stringPreferencesKey("mobileCategories")
    val kinds =
        linkedMapOf(
            "opportunity" to "Oportunidades",
            "price" to "Precios",
            "favorite" to "Favoritos",
            "market" to "Mercados",
            "aging" to "Inmovilización",
            "depreciation" to "Depreciación",
            "system" to "Incidencias",
        )
}

internal fun accepts(p: Preferences, event: Obj): Boolean {
    if (p[AlertPrefs.enabled] != true || event.num("seen") == 1L) return false
    val kind = event.str("kind", "")
    if (kind in p[AlertPrefs.muted].orEmpty()) return false
    if (kind !in setOf("opportunity", "price", "favorite")) return true
    val b = event.obj("body")
    val platform = p[AlertPrefs.platform].orEmpty()
    val categories =
        p[AlertPrefs.categories]
            .orEmpty()
            .lowercase()
            .split(',')
            .map { it.trim() }
            .filter { it.isNotBlank() }
    if (platform.isNotBlank() && platform != b.str("platform")) return false
    if (categories.isNotEmpty() && b.str("category", "").lowercase() !in categories) return false
    if (p[AlertPrefs.highConfidence] == true && b.str("confidence") != "alta") return false
    return p[AlertPrefs.avoidRisk] != true || b.optJSONArray("risk")?.length() == 0
}

internal fun channel(event: Obj, quiet: Boolean): String =
    when {
        quiet -> "quiet"
        event.str("kind") == "system" -> "system"
        event.str("kind") in setOf("aging", "depreciation") -> "inventory"
        event.obj("body").tags("risk").isNotEmpty() -> "risk"
        event.flag("critical") -> "priority"
        event.str("kind") in setOf("price", "favorite") -> "following"
        else -> "deals"
    }

internal fun summaryText(event: Obj, privateMode: Boolean): Pair<String, String> {
    if (privateMode)
        return "RESALE EMPIRE" to "Nuevo aviso privado. Abre la aplicación para consultarlo."
    val body = event.obj("body")
    val title =
        listOf(event.str("label", "Aviso"), body.str("product", ""))
            .filter { it.isNotBlank() }
            .joinToString(" · ")
    val text =
        buildList {
                if (!body.isNull("platform")) add(body.str("platform"))
                if (body.num("price") != null) add("Precio " + euro(body.num("price")))
                if (body.num("estimate") != null) add("Reventa est. " + euro(body.num("estimate")))
                if (body.num("margin") != null) add("Beneficio est. " + euro(body.num("margin")))
                if (body.opt("roi") is Number) add("Rentabilidad est. " + pct(body.opt("roi")))
                body.num("age_minutes")?.let { add("Anuncio de $it min al detectar el aviso") }
                body.tags("risk").firstOrNull()?.let { add("Riesgo · " + it.take(80)) }
                if (!body.isNull("reason")) add(body.str("reason"))
            }
            .joinToString(" · ")
    return title.take(140) to text.take(500)
}

fun Session.alertScope() =
    java.security.MessageDigest.getInstance("SHA-256")
        .digest(id.toByteArray())
        .take(16)
        .joinToString("") { "%02x".format(it) }

data class AlertRoute(val scope: String, val event: Long)

fun Intent.alertRoute(): AlertRoute? {
    val fields = action?.split('.') ?: return null
    if (fields.size != 3 || fields[0] != "resale" || !fields[1].matches(Regex("[a-f0-9]{32}")))
        return null
    return fields[2].toLongOrNull()?.takeIf { it >= -1 }?.let { AlertRoute(fields[1], it) }
}

class NativeAlerts(private val context: Context) {
    private val manager
        get() = context.getSystemService(NotificationManager::class.java)

    fun allowed() =
        (Build.VERSION.SDK_INT < 33 ||
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
                PackageManager.PERMISSION_GRANTED) && manager.areNotificationsEnabled()

    fun channels() {
        val names =
            mapOf(
                "deals" to "Oportunidades y mercados",
                "priority" to "Alta prioridad",
                "following" to "Precios y favoritos",
                "inventory" to "Inventario",
                "risk" to "Riesgos",
                "system" to "Conexión y monitor",
                "quiet" to "Horario de silencio",
                "test" to "Prueba local",
            )
        manager.createNotificationChannels(
            names.map { (id, name) ->
                NotificationChannel(
                        id,
                        name,
                        when (id) {
                            "priority" -> NotificationManager.IMPORTANCE_HIGH
                            "quiet" -> NotificationManager.IMPORTANCE_LOW
                            else -> NotificationManager.IMPORTANCE_DEFAULT
                        },
                    )
                    .apply {
                        lockscreenVisibility = Notification.VISIBILITY_SECRET
                        if (id == "quiet") {
                            setSound(null, null)
                            enableVibration(false)
                        }
                    }
            }
        )
    }

    fun clear() {
        manager.cancelAll()
    }

    fun cancel(session: Session, id: Long) {
        manager.cancel(session.alertScope() + ":" + id, 1)
    }

    @SuppressLint("MissingPermission")
    private fun post(
        session: Session?,
        id: Long,
        channel: String,
        text: Pair<String, String>,
        quiet: Boolean = false,
        inbox: Boolean = false,
    ): Boolean {
        if (
            !allowed() ||
                manager.getNotificationChannel(channel)?.importance ==
                    NotificationManager.IMPORTANCE_NONE
        )
            return false
        val scope = session?.alertScope() ?: "demo"
        val intent =
            Intent(
                    context,
                    if (session == null) DemoActivity::class.java else MainActivity::class.java,
                )
                .setAction("resale.$scope.${if(inbox)0 else id}")
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val tap =
            PendingIntent.getActivity(
                context,
                0,
                intent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        val n =
            NotificationCompat.Builder(context, channel)
                .setSmallIcon(R.drawable.alert)
                .setContentTitle(text.first)
                .setContentText(text.second)
                .setStyle(NotificationCompat.BigTextStyle().bigText(text.second))
                .setContentIntent(tap)
                .setVisibility(NotificationCompat.VISIBILITY_SECRET)
                .setLocalOnly(true)
                .setAutoCancel(true)
                .setOnlyAlertOnce(true)
                .setSilent(quiet)
                .setTimeoutAfter(24 * 60 * 60 * 1000L)
                .build()
        return try {
            manager.notify("$scope:$id", 1, n)
            true
        } catch (_: SecurityException) {
            false
        }
    }

    fun demoTest(): Boolean {
        channels()
        return post(
            null,
            0,
            "test",
            "Demostración · RESALE EMPIRE" to
                "Prueba local con datos ficticios. Sin actividad real.",
        )
    }

    fun test(session: Session): Boolean {
        channels()
        return post(
            session,
            0,
            "test",
            "Prueba local · RESALE EMPIRE" to
                "Aviso de prueba. No corresponde a una oportunidad real.",
        )
    }

    suspend fun health(session: Session, monitorIssue: Boolean) {
        context.preferences.edit {
            it[AlertsWork.last] = System.currentTimeMillis()
            if (!monitorIssue) it.remove(AlertsWork.error)
        }
        if (monitorIssue) issue(session, "El monitor ha comunicado una incidencia. Revisa Sistema.")
        else cancel(session, -1)
    }

    suspend fun issue(session: Session, message: String) {
        val prefs = context.preferences.data.first()
        if (prefs[AlertsWork.error] == message) return
        context.preferences.edit { it[AlertsWork.error] = message }
        if (
            !allowed() ||
                prefs[AlertPrefs.enabled] != true ||
                "system" in prefs[AlertPrefs.muted].orEmpty()
        )
            return
        channels()
        val quiet =
            silent(LocalTime.now().hour, prefs[Options.quiet] ?: 0, prefs[Options.wake] ?: 0)
        post(
            session,
            -1,
            if (quiet) "quiet" else "system",
            "RESALE EMPIRE" to "Revisa la conexión y el estado del monitor.",
            quiet,
        )
    }

    suspend fun deliver(session: Session, events: List<Obj>) {
        val prefs = context.preferences.data.first()
        if (!allowed() || prefs[AlertPrefs.enabled] != true) return
        channels()
        val quiet =
            silent(LocalTime.now().hour, prefs[Options.quiet] ?: 0, prefs[Options.wake] ?: 0)
        val hidden =
            prefs[Options.hide] != false ||
                prefs[Options.privacy] != false ||
                (prefs[Options.lock] ?: -1) >= 0
        val eligible = events.filter { accepts(prefs, it) }
        // Bound bursts on recovery. The full page is retained in history.
        if (eligible.size > 4) {
            val leading = eligible.maxBy { it.num("priority") ?: 0 }
            val summary =
                if (hidden) summaryText(leading, true)
                else
                    "${eligible.size} avisos nuevos" to
                        summaryText(leading, false).toList().joinToString(" · ")
            post(
                session,
                eligible.last().integer("id"),
                channel(leading, quiet),
                summary,
                quiet,
                inbox = true,
            )
        } else
            eligible.forEach {
                post(session, it.integer("id"), channel(it, quiet), summaryText(it, hidden), quiet)
            }
    }
}
