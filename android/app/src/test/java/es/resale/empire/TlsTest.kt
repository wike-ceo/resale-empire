package es.resale.empire

import es.resale.empire.data.Remote
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.security.KeyStore
import java.util.UUID
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLException

class TlsTest {
    @Test fun refusesUntrustedLoopbackCertificate() {
        val dir=Files.createTempDirectory("empire-tls").toFile()
        try {
            val file=File(dir,"temporary.p12")
            val password=UUID.randomUUID().toString()
            val tool=File(System.getProperty("java.home"),"bin/keytool")
            val process=ProcessBuilder(tool.absolutePath,"-genkeypair","-noprompt","-alias","lab",
                "-keystore",file.absolutePath,"-storetype","PKCS12","-storepass:env","TEMP_PASS",
                "-keyalg","EC","-validity","1","-dname","CN=localhost","-ext","SAN=IP:127.0.0.1")
                .apply { environment()["TEMP_PASS"]=password }.start()
            assertEquals(0,process.waitFor())
            val keys=KeyStore.getInstance("PKCS12")
            file.inputStream().use { keys.load(it,password.toCharArray()) }
            val managers=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm())
            managers.init(keys,password.toCharArray())
            val serverTls=SSLContext.getInstance("TLS")
            serverTls.init(managers.keyManagers,null,null)
            MockWebServer().use { server->
                server.useHttps(serverTls.socketFactory,false)
                server.enqueue(MockResponse().setBody("""{"ok":true}"""))
                server.start()
                val error=runCatching {
                    runBlocking { Remote.probe("https://127.0.0.1:"+server.port) }
                }.exceptionOrNull()
                assertTrue(error is SSLException)
                assertEquals(0,server.requestCount)
            }
        }finally{ dir.deleteRecursively() }
    }
}
