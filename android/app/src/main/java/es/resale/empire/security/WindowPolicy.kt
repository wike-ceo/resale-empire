package es.resale.empire.security

import android.view.Window
import android.view.WindowManager.LayoutParams.FLAG_SECURE
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import es.resale.empire.ui.Screen

/** Only the isolated demo window starts unprotected. All private routes fail closed. */
internal class WindowPolicy(private val window: Window, private val demo: Boolean = false) {
    private var allow = false
    private var foreground = false

    init { apply() }

    fun resume() { foreground = true; apply() }
    fun pause() { foreground = false; apply() }
    fun update(allowed: Boolean) { allow = allowed; apply() }
    fun apply() {
        val secure = !demo && (!foreground || !allow)
        if (secure == (window.attributes.flags and FLAG_SECURE != 0)) return
        if (secure) window.addFlags(FLAG_SECURE) else window.clearFlags(FLAG_SECURE)
    }

    companion object {
        fun commercial(screen: Screen, allowed: Boolean, hidden: Boolean, sensitive: Boolean) =
            screen == Screen.ACTIVE && allowed && !hidden && !sensitive

        fun dialog(demo: Boolean = false) = DialogProperties(
            securePolicy = if (demo) SecureFlagPolicy.SecureOff else SecureFlagPolicy.SecureOn
        )
    }
}
