package es.resale.empire.sync

import es.resale.empire.data.*
import es.resale.empire.domain.retryMillis
import kotlinx.coroutines.*
import java.io.IOException
import javax.net.ssl.SSLException

enum class Link { PAUSED, CONNECTING, CURRENT, STALE, STOPPED }

internal fun retryable(error:Exception)=when(error){
    is SSLException -> false
    is Failure -> error.code in listOf(408,429) || error.code in 500..599
    is IOException -> true
    else -> false
}

/** One foreground collector. A revision is an invalidation, never a durable cursor. */
class ForegroundSync(private val repo:Repository){
    suspend fun follow(id:String,status:(Link,String)->Unit){
        var failures=0
        while(currentCoroutineContext().isActive){
            try {
                status(Link.CONNECTING,"")
                var seen=false
                repo.api(id).signals().collect {
                    repo.streaming=true
                    // Drain retained pages even on a repeated revision after a restart.
                    while(repo.sync(id))delay(250)
                    repo.refresh(id)
                    seen=true
                    failures=0
                    status(Link.CURRENT,"")
                }
                if(!seen)throw IOException()
                // Normal server-side stream rotation.
                delay(1000)
            }catch(e:CancellationException){throw e}
            catch(e:Exception){
                repo.streaming=false
                if(failures>=2 || !retryable(e))repo.current.session?.takeIf{it.id==id}?.let{repo.onIssue(it,failureReason(e))}
                if(!retryable(e))throw e
                val wait=retryMillis(failures++)
                status(Link.STALE,failureReason(e)+" Nuevo intento en "+wait/1000+" s.")
                delay(wait)
            }finally{repo.streaming=false}
        }
    }
}
