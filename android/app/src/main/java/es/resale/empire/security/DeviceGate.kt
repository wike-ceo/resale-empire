package es.resale.empire.security

import android.app.Activity
import android.app.KeyguardManager
import android.hardware.biometrics.BiometricManager
import android.hardware.biometrics.BiometricPrompt
import android.os.Build
import android.os.CancellationSignal
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts

/** OS-owned authentication. No biometric templates or device passcodes reach the app. */
class DeviceGate(private val activity:ComponentActivity,private val error:(String)->Unit) {
    private var success:(()->Unit)?=null
    private var signal:CancellationSignal?=null
    private val result=activity.registerForActivityResult(ActivityResultContracts.StartActivityForResult()){
        if(it.resultCode==Activity.RESULT_OK)complete() else refused()
    }
    private fun complete(){
        val action=success
        success=null
        action?.invoke()
    }
    private fun refused(){
        success=null
        error("No se ha podido validar tu identidad.")
    }
    @Suppress("DEPRECATION")
    fun authenticate(verified:()->Unit){
        val manager=activity.getSystemService(KeyguardManager::class.java)
        if(!manager.isDeviceSecure){
            error("Configura antes el bloqueo seguro del teléfono.")
            return
        }
        signal?.cancel()
        success=verified
        val cancel=CancellationSignal()
        signal=cancel
        val title="Desbloquear RESALE EMPIRE"
        val prompt=BiometricPrompt.Builder(activity).setTitle(title)
        fun credential(){
            val intent=manager.createConfirmDeviceCredentialIntent(title,"Confirma tu identidad")
            if(intent!=null)result.launch(intent) else refused()
        }
        if(Build.VERSION.SDK_INT>=30) {
            prompt.setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG or
                BiometricManager.Authenticators.DEVICE_CREDENTIAL)
        }else prompt.setNegativeButton("Usar bloqueo del teléfono",activity.mainExecutor){_,_->credential()}
        prompt.build().authenticate(cancel,activity.mainExecutor,object:BiometricPrompt.AuthenticationCallback(){
            override fun onAuthenticationSucceeded(result:BiometricPrompt.AuthenticationResult){
                if(!cancel.isCanceled)complete()
            }
            override fun onAuthenticationError(code:Int,message:CharSequence){
                if(cancel.isCanceled)return
                if(Build.VERSION.SDK_INT<30 && code!=BiometricPrompt.BIOMETRIC_ERROR_USER_CANCELED &&
                    code!=BiometricPrompt.BIOMETRIC_ERROR_CANCELED)credential() else refused()
            }
        })
    }
    fun close(){ signal?.cancel();success=null }
}
