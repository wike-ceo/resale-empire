package es.resale.empire.sync

import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import kotlinx.coroutines.tasks.await

internal object Push : TokenProvider {
    override val available = true

    override suspend fun current(): String = FirebaseMessaging.getInstance().token.await()

    override suspend fun remove() {
        FirebaseMessaging.getInstance().deleteToken().await()
    }
}

// No account, URL, event body or financial command is accepted from a push.
class WakeService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        AlertsWork.wake(this, true)
    }

    override fun onDeletedMessages() {
        AlertsWork.wake(this, false)
    }

    override fun onMessageReceived(message: RemoteMessage) {
        if (message.data["sync"] == "1") AlertsWork.wake(this, false)
    }
}
