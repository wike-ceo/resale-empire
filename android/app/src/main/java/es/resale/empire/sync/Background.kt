package es.resale.empire.sync

import android.content.Context
import androidx.datastore.preferences.core.*
import androidx.work.*
import es.resale.empire.*
import es.resale.empire.alerts.*
import es.resale.empire.data.*
import es.resale.empire.domain.*
import java.io.IOException
import java.util.UUID
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

internal interface TokenProvider {
    val available: Boolean

    suspend fun current(): String

    suspend fun remove()
}

internal suspend fun register(
    session: Session,
    gateway: Gateway,
    installation: String,
    provider: TokenProvider,
    enabled: Boolean,
): Boolean {
    check(!session.feedOnly && session.book != null && session.address.startsWith("https://"))
    val body = json("installation" to installation, "session" to session.alertScope())
    if (enabled) {
        check(provider.available)
        body.put(
            "token",
            provider.current().also { require(it.matches(Regex("[A-Za-z0-9:_-]{32,4096}"))) },
        )
    }
    val response = Obj(gateway.exchange("device", "PUT", body))
    return response.flag("enabled") && response.flag("registered")
}

internal object AlertsWork {
    const val PERIODIC = "resale.feed"
    private const val NOW = "resale.wake"
    private const val RENEW = "resale.renew"
    val period = intPreferencesKey("intervalMinutes")
    val push = booleanPreferencesKey("fcmOptIn")
    val installation = stringPreferencesKey("installation")
    val registered = longPreferencesKey("registrationTime")
    val last = longPreferencesKey("lastFeed")
    val error = stringPreferencesKey("syncIssue")
    val pushError = stringPreferencesKey("pushIssue")
    val intervals = listOf(15, 30, 60, 180, 360)
    private val network =
        Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
    val registrationLock = Mutex()

    fun periodic(ctx: Context, enabled: Boolean, minutes: Int) {
        require(minutes in intervals)
        val wm = WorkManager.getInstance(ctx)
        if (!enabled) {
            wm.cancelUniqueWork(PERIODIC)
            return
        }
        val request =
            PeriodicWorkRequestBuilder<FeedWorker>(minutes.toLong(), TimeUnit.MINUTES)
                .setConstraints(network)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 1, TimeUnit.MINUTES)
                .setInitialDelay(minutes.toLong(), TimeUnit.MINUTES)
                .build()
        wm.enqueueUniquePeriodicWork(PERIODIC, ExistingPeriodicWorkPolicy.UPDATE, request)
    }

    fun wake(ctx: Context, renew: Boolean) {
        val work =
            OneTimeWorkRequestBuilder<FeedWorker>()
                .setInputData(workDataOf("renew" to renew))
                .setConstraints(network)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build()
        WorkManager.getInstance(ctx)
            .enqueueUniqueWork(
                if (renew) RENEW else NOW,
                if (renew) ExistingWorkPolicy.REPLACE else ExistingWorkPolicy.KEEP,
                work,
            )
    }

    suspend fun configure(app: EmpireApp, active: Boolean, minutes: Int, usePush: Boolean) {
        val hadPush = app.preferences.data.first()[push] == true
        val on = active && app.alerts.allowed() && app.repo.current.session != null
        val p =
            app.preferences.edit {
                it[Options.background] = on
                it[period] = minutes
                it[push] =
                    on && usePush && Push.available && app.repo.current.session?.feedOnly == false
                if (it[installation] == null)
                    it[installation] = UUID.randomUUID().toString().replace("-", "")
            }
        periodic(app, on, minutes)
        if (p[push] == true) wake(app, true)
        else if (hadPush || p[registered] != null || p[pushError] != null)
            disconnect(app, app.repo.current.session, hadPush)
    }

    suspend fun disconnect(app: EmpireApp, session: Session?, hadPush: Boolean = false) =
        registrationLock.withLock {
            val p = app.preferences.data.first()
            if (
                Push.available &&
                    (hadPush || p[push] == true || p[registered] != null || p[pushError] != null)
            ) {
                if (session != null && !session.feedOnly)
                    withTimeoutOrNull(3500) {
                        try {
                            register(
                                session,
                                app.repo.api(session.id),
                                p[installation].orEmpty(),
                                Push,
                                false,
                            )
                        } catch (e: CancellationException) {
                            throw e
                        } catch (_: Exception) {}
                    }
                withTimeoutOrNull(3000) {
                    try {
                        Push.remove()
                    } catch (e: CancellationException) {
                        throw e
                    } catch (_: Exception) {}
                }
            }
            app.preferences.edit {
                it.remove(registered)
                it.remove(pushError)
                it[push] = false
            }
            Unit
        }

    suspend fun signOut(app: EmpireApp, session: Session?) {
        val wm = WorkManager.getInstance(app)
        listOf(PERIODIC, NOW, RENEW).forEach { wm.cancelUniqueWork(it) }
        app.preferences.edit {
            it[Options.background] = false
            it[AlertPrefs.enabled] = false
            it[Options.hide] = true
            it.remove(AlertPrefs.categories)
            it.remove(AlertPrefs.platform)
            it.remove(AlertPrefs.muted)
            it.remove(AlertPrefs.highConfidence)
            it.remove(AlertPrefs.avoidRisk)
            it.remove(last)
            it.remove(error)
        }
        disconnect(app, session)
    }

    suspend fun renew(app: EmpireApp, session: Session, force: Boolean) =
        registrationLock.withLock {
            val p = app.preferences.data.first()
            if (
                !Push.available ||
                    session.feedOnly ||
                    p[push] != true ||
                    p[Options.background] != true ||
                    app.repo.current.session?.id != session.id
            )
                return@withLock
            if (!force && System.currentTimeMillis() - (p[registered] ?: 0) in 0L..3600000L)
                return@withLock
            try {
                val ok =
                    withTimeoutOrNull(20000) {
                        register(
                            session,
                            app.repo.api(session.id),
                            requireNotNull(p[installation]),
                            Push,
                            true,
                        )
                    } ?: throw IOException()
                app.preferences.edit {
                    if (ok) {
                        it[registered] = System.currentTimeMillis()
                        it.remove(pushError)
                    } else {
                        it.remove(registered)
                        it[pushError] = "El servidor no ha aceptado el registro FCM."
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                app.preferences.edit {
                    it.remove(registered)
                    it[pushError] = "Registro FCM pendiente. Comprueba proyecto y conexión."
                }
                throw e
            }
        }
}

class FeedWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result =
        withContext(Dispatchers.IO) {
            val app = applicationContext as EmpireApp
            val repo = app.repo
            try {
                val p = app.preferences.data.first()
                if (p[Options.background] != true || p[AlertPrefs.enabled] != true)
                    return@withContext Result.success()
                if (inputData.keyValueMap.containsKey("renew") && p[AlertsWork.push] != true)
                    return@withContext Result.success()
                repo.restore()
                val session = repo.current.session ?: return@withContext Result.success()
                if (!app.alerts.allowed()) {
                    AlertsWork.configure(app, false, p[AlertsWork.period] ?: 30, false)
                    return@withContext Result.success()
                }
                // A push carries no business data. Read at most four pages per job.
                val more = if (repo.streaming) false else repo.sync(session.id)
                try {
                    AlertsWork.renew(app, session, inputData.getBoolean("renew", false))
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    if (runAttemptCount < 3 && (retryable(e) || e !is Failure && e !is IOException))
                        return@withContext Result.retry()
                }
                if (more && runAttemptCount < 4) Result.retry() else Result.success()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                repo.current.session?.let { app.alerts.issue(it, failureReason(e)) }
                if (e is Failure && e.code in setOf(401, 403, 412)) {
                    AlertsWork.configure(
                        app,
                        false,
                        app.preferences.data.first()[AlertsWork.period] ?: 30,
                        false,
                    )
                }
                if (retryable(e) && runAttemptCount < 4) Result.retry() else Result.failure()
            }
        }
}
