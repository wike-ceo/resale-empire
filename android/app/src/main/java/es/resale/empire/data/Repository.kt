package es.resale.empire.data

import es.resale.empire.domain.*
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.sync.*
import org.json.JSONArray
import java.util.UUID

data class Snapshot(val session:Session?=null,val board:Obj=Obj(),val updated:Long=0,
    val notices:List<Obj> = emptyList(),val cursor:Long=0,val pending:Obj?=null)

class Repository(private val disk:Store, private val gateway:(Session)->Gateway=::Remote) {
    private val mutex=Mutex()
    private val mutable=MutableStateFlow(Snapshot())
    val state=mutable.asStateFlow()
    val current get()=state.value
    fun api(id:String):Gateway=gateway(requireNotNull(current.session).also { check(it.id==id) })
    suspend fun restore()=mutex.withLock {
        if(current.session!=null)return@withLock
        val s=disk.read("session")?:return@withLock
        val account=Session(s.getString("id"),s.getString("address"),s.getString("token"),s.flag("feed"))
        val cache=disk.read("snapshot")
        val feed=disk.read("feed")
        mutable.value=Snapshot(account,cache?.obj("board")?:Obj(),cache?.optLong("time")?:0,
            feed?.rows("items").orEmpty(),feed?.optLong("cursor")?:0,disk.read("pending"))
    }
    suspend fun logout()=mutex.withLock { mutable.value=Snapshot();disk.clear() }
    suspend fun clearCache()=mutex.withLock {
        disk.write("snapshot",null)
        saveFeed(emptyList(),current.cursor)
        mutable.value=current.copy(board=Obj(),updated=0)
    }
    private fun saveFeed(items:List<Obj>,cursor:Long){
        disk.write("feed",json("cursor" to cursor,"items" to JSONArray(items)))
        mutable.value=current.copy(notices=items,cursor=cursor)
    }
    private fun saveBoard(board:Obj){
        val time=System.currentTimeMillis()
        val content=json("board" to board,"time" to time)
        disk.write("snapshot",content.takeIf { it.toString().length<=1500000 })
        mutable.value=current.copy(board=board,updated=time)
    }
    suspend fun login(address:String,token:String,limited:Boolean)=mutex.withLock {
        check(current.session==null)
        val s=Session(UUID.randomUUID().toString(),origin(address).toString(),token.trim(),limited)
        val api=gateway(s)
        val board=if(limited)Obj() else dashboard(api.get("dashboard"))
        val seed=api.get("notifications",mapOf("before" to Long.MAX_VALUE.toString()))
        val items=seed.getJSONArray("items").objects()
        val cursor=items.firstOrNull()?.getLong("id")?:0L
        events(json("version" to seed.getInt("version"),"items" to JSONArray(items.reversed()),"cursor" to cursor),0)
        disk.clear()
        saveBoard(board)
        saveFeed(items,cursor)
        disk.write("session",s.encode())
        mutable.value=current.copy(session=s)
    }
    suspend fun refresh(id:String)=mutex.withLock {
        val api=api(id)
        saveBoard(if(current.session!!.feedOnly)Obj() else dashboard(api.get("dashboard")))
    }
    // Deliver first. Replays use the same OS notification ID after an interrupted checkpoint.
    suspend fun sync(id:String,deliver:(Obj)->Unit={}):Boolean=mutex.withLock {
        val api=api(id)
        repeat(4){
            val page=api.get("notifications",mapOf("after" to current.cursor.toString()))
            val rows=events(page,current.cursor)
            if(rows.isNotEmpty()){
                rows.forEach(deliver)
                saveFeed(mergeAlerts(rows,current.notices),rows.last().getLong("id"))
            }
            if(!page.flag("more"))return@withLock false
        }
        true
    }
    suspend fun submit(id:String,request:Obj)=mutex.withLock {
        val api=api(id)
        check(current.session?.feedOnly==false)
        val body=current.pending?.also { check(it.getString("request_id")==request.getString("request_id")) }
            ?:request.copyJson()
        disk.write("pending",body)
        mutable.value=current.copy(pending=body)
        try {
            val result=api.post("movements",body)
            if(result.num("revision")==null || result.num("available")==null)throw ContractError()
        }catch(e:Failure){
            if(e.code in setOf(409,422,413,415))forget()
            throw e
        }
        forget()
    }
    private fun forget(){
        disk.write("pending",null)
        mutable.value=current.copy(pending=null)
    }
}
