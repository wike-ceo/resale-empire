package es.resale.empire.data

import es.resale.empire.domain.*
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.sync.*
import org.json.JSONArray
import java.util.UUID

data class Recovery(val address:String,val limited:Boolean,val book:String)
data class Snapshot(val session:Session?=null,val board:Obj=Obj(),val updated:Long=0,
    val notices:List<Obj> = emptyList(),val cursor:Long=0,val pending:Obj?=null,
    val expired:Recovery?=null)

private fun identity(page:Obj,limited:Boolean):String {
    val book=page.str("book","")
    if(!book.matches(Regex("[a-f0-9]{32}")) || page.opt("more") !is Boolean ||
        page.integer("version")!=1L || page.integer("high_water")<0)throw ContractError()
    if(page.str("scope")!=if(limited)"feed" else "owner")throw Failure(403)
    return book
}

class Repository(private val disk:Store, private val gateway:(Session)->Gateway=::Remote) {
    internal var onEvents:suspend (Session,List<Obj>)->Unit={_,_->}
    @Volatile internal var streaming=false
    internal var onHealth:suspend (Session,Boolean)->Unit={_,_->}
    internal var onIssue:suspend (Session,String)->Unit={_,_->}
    internal var onRead:(Session,Long)->Unit={_,_->}
    internal var onSignOut:suspend (Session?)->Unit={}
    internal var onClear:()->Unit={}
    private val mutex=Mutex()
    private val mutable=MutableStateFlow(Snapshot())
    val state=mutable.asStateFlow()
    val current get()=state.value
    fun api(id:String):Gateway=gateway(requireNotNull(current.session).also { check(it.id==id) })
    suspend fun restore()=mutex.withLock {
        if(current.session!=null)return@withLock
        val s=disk.read("session")?:return@withLock
        val pending=disk.read("pending")
        val address=s.getString("address")
        if(s.flag("expired")){
            mutable.value=Snapshot(expired=Recovery(address,s.flag("feed"),s.getString("book")),pending=pending)
            return@withLock
        }
        val account=Session(s.getString("id"),address,s.getString("token"),s.flag("feed"),s.opt("book") as? String)
        if(account.book==null && gateway(account) is Remote)throw ContractError()
        val cache=disk.read("snapshot")
        val feed=disk.read("feed")
        mutable.value=Snapshot(account,cache?.obj("board")?:Obj(),cache?.optLong("time")?:0,
            feed?.rows("items").orEmpty(),feed?.optLong("cursor")?:0,pending)
    }
    suspend fun logout()=mutex.withLock {
        check(current.pending==null)
        onSignOut(current.session)
        disk.clear()
        onClear()
        mutable.value=Snapshot()
    }
    // Explicit recovery only, after a warning about reconciling the journal.
    suspend fun eraseAfterReview()=mutex.withLock { onSignOut(current.session);disk.clear();onClear();mutable.value=Snapshot() }

    suspend fun expire(id:String)=mutex.withLock {
        val s=current.session?.takeIf { it.id==id }?:return@withLock
        onSignOut(s)
        val book=s.book.orEmpty()
        disk.write("session",json("address" to s.address,"book" to book,"feed" to s.feedOnly,"expired" to true))
        onClear()
        mutable.value=Snapshot(expired=Recovery(s.address,s.feedOnly,book),pending=current.pending)
        disk.write("snapshot",null)
        disk.write("feed",null)
    }
    suspend fun clearCache()=mutex.withLock {
        disk.write("snapshot",null)
        saveFeed(emptyList(),current.cursor)
        onClear()
        mutable.value=current.copy(board=Obj(),updated=0)
    }
    private fun saveFeed(items:List<Obj>,cursor:Long){
        // Keep the most recent prefix within both limits, without advancing twice.
        var budget=512*1024
        val retained=items.take(100).takeWhile {
            budget-=it.toString().toByteArray().size+1
            budget>=0
        }
        disk.write("feed",json("cursor" to cursor,"items" to JSONArray(retained)))
        mutable.value=current.copy(notices=retained,cursor=cursor)
    }
    private fun saveBoard(board:Obj){
        val time=System.currentTimeMillis()
        val content=json("board" to board,"time" to time)
        // Keep a useful summary when the full dashboard exceeds the local budget.
        if(content.toString().toByteArray().size>1500000){
            content.put("board",json("capital" to board.obj("capital"),"health" to board.obj("health")))
        }
        disk.write("snapshot",content)
        mutable.value=current.copy(board=board,updated=time)
    }
    suspend fun login(address:String,token:String,limited:Boolean)=mutex.withLock {
        check(current.session==null)
        val url=origin(address).toString()
        val previous=current.expired
        if(previous!=null && (url!=previous.address || limited!=previous.limited))throw Failure(412)
        val uuid=UUID.randomUUID().toString()
        val seed=gateway(Session(uuid,url,token.trim(),limited)).get("notifications",
            mapOf("before" to Long.MAX_VALUE.toString()))
        val book=identity(seed,limited)
        if(previous!=null && book!=previous.book)throw Failure(412)
        val s=Session(uuid,url,token.trim(),limited,book)
        val items=seed.getJSONArray("items").objects()
        val cursor=items.firstOrNull()?.integer("id")?:0L
        if(cursor>seed.integer("high_water") || seed.integer("cursor")!=(items.lastOrNull()?.integer("id")?:0L)
            || (items.isEmpty() && seed.flag("more")))throw ContractError()
        events(json("version" to 1,"items" to JSONArray(items.reversed()),"cursor" to cursor),0)
        val board=if(limited)Obj() else dashboard(gateway(s).get("dashboard"))
        if(previous==null)disk.clear()
        // Session written last. Without it, partial local data is never displayed.
        saveBoard(board)
        saveFeed(items,cursor)
        disk.write("session",s.encode())
        mutable.value=current.copy(session=s,expired=null)
    }
    suspend fun refresh(id:String)=mutex.withLock {
        val api=api(id)
        val board=if(current.session!!.feedOnly)Obj() else dashboard(api.get("dashboard"))
        if((board.obj("capital").num("revision")?:0)<(current.board.obj("capital").num("revision")?:0))
            throw Failure(412)
        saveBoard(board)
    }
    // Deliver first. Replays use the same OS notification ID after an interrupted checkpoint.
    suspend fun sync(id:String,deliver:(Obj)->Unit={}):Boolean=mutex.withLock {
        val api=api(id)
        val session=current.session!!
        repeat(4){
            val page=api.get("notifications",mapOf("after" to current.cursor.toString()))
            val rows=events(page,current.cursor)
            if(session.book!=null && (identity(page,session.feedOnly)!=session.book ||
                    page.integer("high_water")<page.integer("cursor")))throw Failure(412)
            if(rows.isNotEmpty()){
                rows.forEach(deliver)
                onEvents(session,rows)
                saveFeed(mergeAlerts(rows,current.notices),rows.last().integer("id"))
            }
            if(!page.flag("more")){
                onHealth(session,page.flag("monitor_issue"))
                return@withLock false
            }
        }
        true
    }
    suspend fun clearPresentation()=mutex.withLock {onClear()}
    suspend fun readStatus(id:String,event:Long,seen:Boolean)=mutex.withLock{
        val s=current.session?.takeIf{it.id==id}?:return@withLock
        if(seen)onRead(s,event)
        if(current.notices.any{it.num("id")==event}){
            saveFeed(current.notices.map{if(it.num("id")==event)it.copyJson().put("seen",if(seen)1 else 0) else it},current.cursor)
        }
    }
    suspend fun submit(id:String,request:Obj)=mutex.withLock {
        val api=api(id)
        check(current.session?.feedOnly==false)
        val body=current.pending?.also { check(it.getString("request_id")==request.getString("request_id")) }
            ?:request.copyJson()
        val book=current.session!!.book
        if(book!=null){
            require(key(body.str("request_id","")) && body.integer("revision")>=0 && body.optJSONObject("action")!=null)
        }
        disk.write("pending",body)
        mutable.value=current.copy(pending=body)
        try {
            val result=api.post("movements",body)
            if(result.integer("revision")<0 || result.integer("available")<0)throw ContractError()
            if(book!=null && (result.opt("book")!=book || result.opt("request_id")!=body.opt("request_id") ||
                    result.integer("revision")<=body.integer("revision")))throw ContractError()
        }catch(e:Failure){
            if(e.code in setOf(409,422,413,415))forget()
            throw e
        }
        forget()
    }
    // Checking a receipt never causes a new journal entry.
    suspend fun reconcile(id:String):Boolean=mutex.withLock {
        val api=api(id)
        val body=requireNotNull(current.pending)
        val book=requireNotNull(current.session?.book)
        val result=api.post("movements/check",body)
        if(result.opt("book")!=book || result.opt("request_id")!=body.getString("request_id") ||
            result.opt("committed") !is Boolean)throw ContractError()
        if(result.flag("committed"))forget()
        result.flag("committed")
    }
    private fun forget(){
        disk.write("pending",null)
        mutable.value=current.copy(pending=null)
    }
}
