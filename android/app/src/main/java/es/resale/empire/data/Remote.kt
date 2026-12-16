package es.resale.empire.data

import es.resale.empire.domain.*
import es.resale.empire.BuildConfig
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.*
import okhttp3.*
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import java.io.IOException
import java.net.URI
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLException
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

class Failure(val code:Int):IOException()
fun failureReason(e:Throwable) = when(e){
    is SSLException -> "No se pudo validar el certificado HTTPS."
    is Failure -> when(e.code){
        401 -> "Credencial no válida o revocada."
        403 -> "Acceso denegado."
        412 -> "El libro del servidor ha cambiado. Revisa la sesión."
        409 -> "Los datos han cambiado. Actualiza antes de continuar."
        422,413,415 -> "El servidor rechazó los datos. Revisa los campos y sus límites."
        429 -> "Servicio ocupado. Vuelve a intentarlo en unos instantes."
        else -> "Error del servidor (HTTP ${e.code})."
    }
    is IOException -> "Sin conexión. Comprueba la red y el servidor."
    is IllegalArgumentException -> "Revisa la dirección, credencial e importes."
    else -> "Respuesta incompatible o incompleta. Comprueba la versión."
}

fun origin(text:String, debug:Boolean=BuildConfig.DEBUG):HttpUrl {
    val raw=text.trim()
    val uri=runCatching { URI(raw) }.getOrNull()
    require(uri?.host!=null && uri.rawUserInfo==null && uri.rawQuery==null && uri.rawFragment==null &&
        uri.rawPath in listOf("","/"))
    val url=requireNotNull(raw.toHttpUrlOrNull())
    require(url.isHttps || (debug && uri!!.host=="127.0.0.1" && url.host=="127.0.0.1"))
    return url
}

class Session(val id:String,val address:String,val token:String,val feedOnly:Boolean,val book:String?=null){
    fun encode()=json("id" to id,"address" to address,"token" to token,"feed" to feedOnly,"book" to book)
    init {
        require(key(id) && token.matches(Regex("[A-Za-z0-9_-]{32,128}")))
        require(book==null || book.matches(Regex("[a-f0-9]{32}")))
        origin(address)
    }
}

interface Gateway {
    suspend fun exchange(path:String, method:String="GET", body:Obj?=null, query:Map<String,String> = emptyMap()):String
    fun signals():Flow<Long>
}
suspend fun Gateway.get(path:String,query:Map<String,String> = emptyMap())=Obj(exchange(path,query=query))
suspend fun Gateway.post(path:String,body:Obj)=Obj(exchange(path,"POST",body))

class Remote(private val session:Session):Gateway {
    companion object {
        private val client=OkHttpClient.Builder().connectTimeout(8,TimeUnit.SECONDS)
            .readTimeout(25,TimeUnit.SECONDS).followRedirects(false).followSslRedirects(false)
            .retryOnConnectionFailure(false).build()
        private val streaming=client.newBuilder().readTimeout(35,TimeUnit.SECONDS).build()
        suspend fun probe(address:String) {
            val url=origin(address).newBuilder().addPathSegment("health").build()
            val response=client.newCall(Request.Builder().url(url).build()).read(4096)
            if(Obj(response).opt("ok")!=true)throw ContractError()
        }
    }
    private fun request(path:String,method:String,body:Obj?,query:Map<String,String>):Request{
        require(path.matches(Regex("[a-z-]+(/[a-zA-Z0-9_-]+)?")))
        if(session.feedOnly) require(method=="GET" && path in setOf("notifications","events"))
        if(method!="GET")check(session.book!=null)
        val url=origin(session.address).newBuilder().addPathSegments("api/$path")
        query.forEach { (k,v)->url.addQueryParameter(k,v) }
        val payload=if(method=="GET") null else (body?.toString()?:"").toByteArray().also {
            require(it.size<=65536)
        }.toRequestBody("application/json".toMediaType())
        return Request.Builder().url(url.build()).header("Authorization","Bearer "+session.token)
            .apply { session.book?.let { header("X-Resale-Book",it) } }
            .method(method,payload).build()
    }

    override suspend fun exchange(path:String, method:String, body:Obj?,query:Map<String,String>):String =
        client.newCall(request(path,method,body,query)).read(8*1024*1024)

    override fun signals():Flow<Long> = callbackFlow {
        val call=streaming.newCall(request("events","GET",null,emptyMap()))
        val reader=launch(Dispatchers.IO){
            try {
                call.execute().use { r ->
                    if(!r.isSuccessful)throw Failure(r.code)
                    if(r.body?.contentType()?.subtype!="event-stream" && session.book!=null)throw ContractError()
                    val stream=r.body?.source()?:throw ContractError()
                    while(isActive && !stream.exhausted()){
                        val line=stream.readUtf8LineStrict(1024)
                        if(line.startsWith("data:")){
                            val revision=line.substringAfter(':').trim().toLongOrNull()?:throw ContractError()
                            if(revision<0)throw ContractError()
                            trySend(revision)
                        }
                    }
                }
                close()
            }catch(e:Exception){close(e)}
        }
        awaitClose { call.cancel();reader.cancel() }
    }.conflate()
}

private suspend fun Call.read(limit:Long):String =
        suspendCancellableCoroutine { continuation ->
            val call=this
            call.timeout().timeout(30,TimeUnit.SECONDS)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object:Callback{
                override fun onFailure(call:Call,e:IOException){continuation.resumeWithException(e)}
                override fun onResponse(call:Call,response:Response){
                    val result=runCatching {
                        response.use {
                            if(!it.isSuccessful)throw Failure(it.code)
                            val source=it.body?.source()?:throw ContractError()
                            if(source.request(limit+1))throw ContractError()
                            source.readUtf8()
                        }
                    }
                    continuation.resumeWith(result)
                }
            })
        }

suspend fun Gateway.catalog(q:Search):Obj {
    val result=get("dashboard",mapOf("filters" to q.filters().toString(),"order" to q.order,
        "mode" to q.mode,"page" to q.page.toString(),"rows_only" to "true"))
    if(result.optJSONArray("rows")==null || result.num("total")==null)throw ContractError()
    return result
}
suspend fun Gateway.lookup(keys:List<String>):List<Obj>{
    require(keys.size in 1..4 && keys.all(::key))
    val rows=get("dashboard",mapOf("filters" to json("ids" to JSONArray(keys)).toString(),"rows_only" to "true")).rows("rows")
    return keys.mapNotNull { id->rows.find { it.obj("item").str("external_id")==id } }
}
