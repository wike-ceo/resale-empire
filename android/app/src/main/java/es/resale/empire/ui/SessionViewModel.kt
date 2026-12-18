package es.resale.empire.ui

import android.os.SystemClock
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.*
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import es.resale.empire.Options
import es.resale.empire.data.*
import es.resale.empire.domain.*
import es.resale.empire.sync.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*

enum class Screen { BOOT, LOCK, SETUP, ACTIVE, DEMO, RECOVERY }
data class SessionUi(val screen:Screen=Screen.BOOT,val link:Link=Link.PAUSED,
    val busy:Boolean=false,val message:String="",val network:String="",
    val hidden:Boolean=true,val lockMinutes:Int=-1,val advanced:Boolean=false,val compact:Boolean=false,val guideDismissed:Boolean=false,val captures:Boolean=false,val demoCount:Int=0,val theme:String="Sistema")

class SessionViewModel(
    private val repo:Repository,
    private val preferences:DataStore<Preferences>,
    private val readDemo:()->Obj,
    private val io:CoroutineDispatcher=Dispatchers.IO,
    private val demoOnly:Boolean=false,
    private val clock:()->Long=SystemClock::elapsedRealtime
):ViewModel(){
    private val mutable=MutableStateFlow(SessionUi())
    val ui=mutable.asStateFlow()
    internal var explorer=Explorer(); private set
    var demoData=Obj(); private set
    fun advanced(value:Boolean)=perform { preferences.edit { it[Options.advanced]=value } }
    fun compact(value:Boolean)=perform { preferences.edit { it[Options.compact]=value } }
    fun guideDismissed(value:Boolean)=perform { preferences.edit { it[Options.guideDismissed]=value } }
    fun theme(value:String)=perform {
        preferences.edit { it[Options.theme]=value }
        mutable.update { it.copy(theme=value) }
    }
    val alertRoute=MutableStateFlow<es.resale.empire.alerts.AlertRoute?>(null)
    fun openAlert(route:es.resale.empire.alerts.AlertRoute?){alertRoute.value=route}
    val snapshot=repo.state
    private var foreground=false
    private var leftAt:Long?=null
    private var stream:Job?=null
    private var action:Job?=null
    private var restored=false

    init { boot() }

    private fun boot(){
        viewModelScope.launch {
            try {
                val prefs=preferences.data.first()
                val lock=prefs[Options.lock]?:-1
                mutable.value=SessionUi(theme=prefs[Options.theme]?:"Sistema",hidden=prefs[Options.privacy]?:true,lockMinutes=lock)
                viewModelScope.launch {
                    preferences.data.catch { notice("No se pudieron leer las preferencias.") }.collect { p->
                        mutable.update { it.copy(advanced=p[Options.advanced]?:false,
                            compact=p[Options.compact]?:false,guideDismissed=p[Options.guideDismissed]?:false,
                            theme=p[Options.theme]?:"Sistema") }
                    }
                }
                if(demoOnly)loadDemo() else if(lock>=0)lock() else restore()
            }catch(e:CancellationException){throw e}
            catch(_:Exception){ recovery() }
        }
    }
    private suspend fun restore(){
        if(!restored)withContext(io){repo.restore()}
        restored=true
        restoreCaptureChoice()
        route()
    }
    private fun route(message:String=""){
        explorer=Explorer()
        val next=if(repo.current.session==null)Screen.SETUP else Screen.ACTIVE
        mutable.update { it.copy(screen=next,message=message,network="",link=Link.PAUSED) }
        if(next==Screen.ACTIVE)reconnect()
    }
    private fun recovery(){
        stream?.cancel()
        mutable.update { it.copy(screen=Screen.RECOVERY, busy=false,
            message="No se pudo abrir el almacenamiento protegido. Comprueba el desbloqueo y el espacio del dispositivo.") }
    }
    fun start(){
        foreground=true
        val since=leftAt
        leftAt=null
        val minutes=ui.value.lockMinutes
        if(since!=null && minutes>=0 && clock()-since>=minutes*60000L)lock()
        else reconnect()
    }
    fun stop(){
        foreground=false
        leftAt=clock()
        stream?.cancel()
        mutable.update { it.copy(link=Link.PAUSED,network="") }
        if(ui.value.lockMinutes==0)lock()
    }
    private fun lock(){
        explorer=Explorer()
        stream?.cancel()
        mutable.update { it.copy(screen=Screen.LOCK,link=Link.PAUSED,network="",message="") }
    }
    fun unlocked(){
        if(ui.value.screen!=Screen.LOCK)return
        viewModelScope.launch {
            try { restore() }
            catch(e:CancellationException){throw e}
            catch(_:Exception){recovery()}
        }
    }
    fun notice(message:String){mutable.update { it.copy(message=message) }}
    fun reconnect(){
        if(!foreground || ui.value.screen!=Screen.ACTIVE)return
        val id=repo.current.session?.id?:return
        stream?.cancel()
        stream=viewModelScope.launch {
            try {
                withContext(io){
                    ForegroundSync(repo).follow(id){link,text->
                        if(isActive && repo.current.session?.id==id)
                            mutable.update { it.copy(link=link,network=text) }
                    }
                }
            }catch(e:CancellationException){throw e}
            catch(e:Exception){
                ensureActive()
                if(repo.current.session?.id!=id)return@launch
                if(e is Failure && e.code==401)expire(id)
                else mutable.update { it.copy(link=Link.STOPPED,network=failureReason(e)) }
            }
        }
    }
    private suspend fun expire(id:String){
        try {
            withContext(io){repo.expire(id)}
            if(ui.value.screen!=Screen.LOCK)route("Sesión caducada. Introduce una credencial nueva del mismo servidor.")
        }catch(e:CancellationException){throw e}
        catch(_:Exception){recovery()}
    }
    private fun perform(block:suspend ()->Unit){
        if(action?.isActive==true || ui.value.screen in setOf(Screen.LOCK,Screen.BOOT))return
        action=viewModelScope.launch {
            mutable.update { it.copy(busy=true,message="") }
            try { block() }
            catch(e:CancellationException){throw e}
            catch(e:Exception){
                val id=repo.current.session?.id
                if(e is Failure && e.code==401 && id!=null)expire(id) else notice(failureReason(e))
            }finally{
                mutable.update { it.copy(busy=false) }
                if(!foreground && ui.value.lockMinutes>=0)lock()
            }
        }
    }
    internal suspend fun <T> read(id:String,block:suspend Gateway.()->T):T {
        require(repo.current.session?.feedOnly==false)
        try { return withContext(io){ repo.api(id).block() } }
        catch(e:Failure){
            if(e.code==401 && repo.current.session?.id==id)expire(id)
            throw e
        }
    }
    internal fun change(id:String,path:String,body:Obj?,method:String,query:Map<String,String>)=perform {
        check(path in setOf("favorites","decisions","settings","stock-stage","read","start","stop","scan"))
        check(ui.value.screen==Screen.ACTIVE && ui.value.link==Link.CURRENT && !ui.value.hidden)
        check(repo.current.session?.feedOnly==false && repo.current.pending==null)
        check(System.currentTimeMillis()-repo.current.updated in 0L..120000L)
        withContext(io){repo.api(id).exchange(path,method,body,query)}
        if(path=="read" && body!=null)withContext(io){repo.readStatus(id,body.integer("event"),body.flag("read"))}
        notice("Cambio aceptado. Actualizando…")
        reconnect()
    }
    fun probe(address:String)=perform {
        withContext(io){Remote.probe(address)}
        notice("Servidor accesible. Falta validar la credencial y la versión.")
    }
    private fun captureScope(): String? {
        val session=repo.current.session?.takeUnless{it.feedOnly}?:return null
        val scope=session.address+"|"+(session.book?:return null)
        return java.security.MessageDigest.getInstance("SHA-256").digest(scope.toByteArray())
            .joinToString("") { "%02x".format(it) }
    }
    private suspend fun restoreCaptureChoice(){
        val book=captureScope()
        val allowed=!book.isNullOrBlank() && preferences.data.first()[Options.captureBook]==book
        mutable.update{it.copy(captures=allowed)}
    }
    fun captures(allow:Boolean)=perform {
        check(ui.value.screen==Screen.ACTIVE && repo.current.session?.feedOnly==false)
        val book=requireNotNull(captureScope())
        require(book.isNotBlank())
        if(!allow)mutable.update{it.copy(captures=false)}
        preferences.edit{if(allow)it[Options.captureBook]=book else it.remove(Options.captureBook)}
        restoreCaptureChoice()
    }
    fun login(address:String,token:String,limited:Boolean)=perform {
        withContext(io){repo.login(address,token,limited)}
        restoreCaptureChoice()
        if(ui.value.screen!=Screen.LOCK)route()
    }
    fun demo()=perform { loadDemo() }
    private suspend fun loadDemo(){
        check(repo.current.session==null && repo.current.expired==null)
        val count=withContext(io){
            val sample=readDemo()
            val rows=dashboard(sample.obj("board")).rows("rows")
            require(rows.isNotEmpty() && rows.all { it.obj("item").str("origin")=="sintético" })
            demoData=sample
            rows.size
        }
        mutable.update { it.copy(screen=Screen.DEMO,demoCount=count) }
    }
    fun leaveDemo(){ if(ui.value.screen==Screen.DEMO){demoData=Obj();route()} }
    fun logout(erase:Boolean=false)=perform {
        stream?.cancelAndJoin()
        openAlert(null)
        preferences.edit{ it.remove(Options.captureBook) }
        withContext(io){ if(erase)repo.eraseAfterReview() else repo.logout() }
        restored=true
        mutable.update { it.copy(hidden=true,captures=false) }
        route("Sesión local eliminada.")
        preferences.edit { it[Options.privacy]=true }
    }
    fun clearCache()=perform {
        explorer=Explorer()
        stream?.cancelAndJoin()
        withContext(io){repo.clearCache()}
        mutable.update{it.copy(link=Link.PAUSED,network="",message="Caché vaciada. Actualiza para volver a sincronizar.")}
    }
    internal fun commitMovement(id:String,request:Obj,retry:Boolean=false)=perform {
        check(ui.value.screen==Screen.ACTIVE && ui.value.link==Link.CURRENT && !ui.value.hidden)
        val current=repo.current
        check(current.session?.id==id && current.session.feedOnly==false)
        check(System.currentTimeMillis()-current.updated in 0L..120000L)
        if(retry)check(current.pending===request)
        else {
            check(current.pending==null)
            check(current.board.obj("capital").integer("revision")==request.integer("revision"))
        }
        try {
            withContext(io){repo.submit(id,request)}
            explorer.trade=null
            notice("Movimiento confirmado. Actualizando el libro.")
        } finally { reconnect() }
    }
    fun reconcile()=perform {
        val id=requireNotNull(repo.current.session).id
        if(withContext(io){repo.reconcile(id)}){
            explorer.trade=null
            notice("El servidor confirmó el asiento. Actualizando la copia local.")
            reconnect()
        }else notice("Sin acuse confirmado. Comprueba el diario antes de tomar otra decisión.")
    }
    fun setPrivacy(hidden:Boolean)=perform {
        preferences.edit { it[Options.privacy]=hidden }
        if(hidden)repo.clearPresentation()
        mutable.update { it.copy(hidden=hidden) }
    }
    fun setLock(minutes:Int)=perform {
        require(minutes in setOf(-1,0,1,5))
        preferences.edit { it[Options.lock]=minutes }
        if(minutes>=0)repo.clearPresentation()
        mutable.update { it.copy(lockMinutes=minutes) }
    }
}
