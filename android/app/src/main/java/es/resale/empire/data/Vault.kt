package es.resale.empire.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import es.resale.empire.domain.Obj
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

interface Store {
    fun read(slot:String):Obj?
    fun write(slot:String,value:Obj?)
    fun clear()
}

// One installation, one active account. Slot name is authenticated as well.
class Vault(context:Context,namespace:String="empire"):Store {
    init { require(namespace.matches(Regex("[a-zA-Z0-9_-]+"))) }
    private val dir=File(context.noBackupFilesDir,namespace).apply { mkdirs() }
    private val store by lazy { KeyStore.getInstance("AndroidKeyStore").apply { load(null) } }
    private val alias="$namespace.local.1"
    private fun secret()=store.getKey(alias,null) as? SecretKey ?:
        KeyGenerator.getInstance("AES","AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes("GCM").setEncryptionPaddings("NoPadding").setKeySize(256).build())
        }.generateKey()
    private fun cipher()=Cipher.getInstance("AES/GCM/NoPadding")
    @Synchronized override fun read(slot:String):Obj? {
        val file=AtomicFile(File(dir,slot))
        if(!file.baseFile.exists() && !File(dir,"$slot.bak").exists())return null
        val bytes=file.readFully()
        val cipher=cipher()
        cipher.init(Cipher.DECRYPT_MODE,secret(),GCMParameterSpec(128,bytes,0,12))
        cipher.updateAAD(slot.toByteArray())
        return Obj(String(cipher.doFinal(bytes,12,bytes.size-12),Charsets.UTF_8))
    }
    @Synchronized override fun write(slot:String,value:Obj?) {
        val file=AtomicFile(File(dir,slot))
        if(value==null){ file.delete(); check(read(slot)==null); return }
        val cipher=cipher()
        cipher.init(Cipher.ENCRYPT_MODE,secret())
        cipher.updateAAD(slot.toByteArray())
        val bytes=cipher.doFinal(value.toString().toByteArray())
        check(cipher.iv.size==12)
        val out=file.startWrite()
        try {
            out.write(cipher.iv)
            out.write(bytes)
            file.finishWrite(out)
            check(file.readFully().contentEquals(cipher.iv+bytes))
        }catch(e:Exception){ file.failWrite(out);throw e }
    }
    @Synchronized override fun clear(){
        store.deleteEntry(alias)
        dir.listFiles()?.forEach { check(it.delete()) }
    }
}
