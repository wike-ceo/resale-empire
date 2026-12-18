package es.resale.empire

import es.resale.empire.data.*
import es.resale.empire.domain.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import org.json.JSONArray
import org.junit.Assert.*
import org.junit.Test
import org.junit.Assume.assumeTrue
import java.io.File
import java.io.IOException

internal class MemoryStore:Store {
    private val slots=mutableMapOf<String,String>()
    override fun read(slot:String)=slots[slot]?.let { Obj(it) }
    override fun write(slot:String,value:Obj?){
        if(value==null)slots.remove(slot) else slots[slot]=value.toString()
    }
    override fun clear()=slots.clear()
}

internal class LabGateway:Gateway {
    val book="a".repeat(32)
    val seed=json("version" to 1,"cursor" to 0,"items" to JSONArray(),"book" to book,
        "scope" to "owner","more" to false,"high_water" to 0)
    val board=json("mobile_version" to 1,"capital" to json("revision" to 0,"available" to 1000),
        "health" to json("revision" to 0),"settings" to Obj(),"rows" to JSONArray())
    var receipt=Obj()
    var page:Int=0
    var moves=0
    var pages=0
    var revoked=false
    var failed=false
    override fun signals()=flowOf(0L)
    override suspend fun exchange(path:String,method:String,body:Obj?,query:Map<String,String>):String{
        if(revoked)throw Failure(401)
        if(failed)throw IOException()
        return when(path){
            "dashboard" -> board
            "notifications" -> if("after" in query && page<pages){
                page++
                json("version" to 1,"cursor" to page,"items" to JSONArray().put(
                    json("id" to page,"stamp" to 1,"body" to Obj())),"book" to book,
                    "scope" to "owner","more" to (page<pages),"high_water" to pages)
            }else seed
            "movements" -> { moves++;receipt }
            "movements/check" -> receipt
            else -> error("unexpected")
        }.toString()
    }
}

class SessionTest {
    private val disk=MemoryStore()
    private val fake=LabGateway()
    private fun repository()=Repository(disk){fake}
    private val url="https://lab.invalid"
    private val credential="a".repeat(40)
    private suspend fun connect()=repository().apply { login(url,credential,false) }

    @Test fun versionRequired()=runBlocking {
        fake.board.remove("mobile_version")
        assertTrue(runCatching{connect()}.exceptionOrNull() is ContractError)
        assertNull(disk.read("session"))
        fake.board.put("mobile_version",1.3)
        assertTrue(runCatching{connect()}.isFailure)
    }
    @Test fun permissions()=runBlocking {
        assertTrue(runCatching{repository().login(url,credential,true)}.exceptionOrNull() is Failure)
        fake.seed.put("scope","feed")
        val r=repository()
        r.login(url,credential,true)
        assertEquals(0,r.current.board.length())
        assertTrue(runCatching{r.submit(r.current.session!!.id,Obj())}.isFailure)
        assertEquals(0,fake.moves)
    }
    @Test fun restoreAndChange()=runBlocking {
        val old=connect().current.session!!.id
        val r=repository()
        r.restore()
        assertTrue(r.current.updated>0)
        assertEquals(1000L,r.current.board.obj("capital").integer("available"))
        r.expire(old)
        assertFalse(disk.read("session").toString().contains(credential))
        assertNull(disk.read("snapshot"))
        assertTrue(runCatching { r.login("https://another.invalid",credential,false) }.isFailure)
        r.login(url,credential,false)
        assertTrue(runCatching{r.refresh(old)}.isFailure)
        r.logout()
        assertNull(disk.read("session"))
    }
    @Test fun disconnectedAndPaged()=runBlocking {
        val r=connect()
        val id=r.current.session!!.id
        fake.pages=6
        assertTrue(r.sync(id))
        fake.failed=true
        assertTrue(runCatching{r.sync(id)}.isFailure)
        val recovered=repository().apply { restore() }
        assertEquals(4L,recovered.current.cursor)
        fake.failed=false
        assertFalse(recovered.sync(id))
        assertEquals(6,recovered.current.notices.size)
        assertTrue(runCatching{recovered.sync(id)}.isFailure)
    }
    @Test fun falseAckNeverConfirms()=runBlocking {
        val r=connect()
        val id=r.current.session!!.id
        val body=preview(fake.board.obj("capital"),json("kind" to "buy","item" to "test","amount" to 1)).body
        fake.receipt=json("available" to 999,"revision" to 1,"request_id" to "wrong","book" to fake.book)
        assertTrue(runCatching{r.submit(id,body)}.exceptionOrNull() is ContractError)
        assertTrue(runCatching{r.logout()}.isFailure)
        r.expire(id)
        val recovered=repository().apply {restore();login(url,credential,false)}
        assertNotNull(recovered.current.pending)
        val newId=recovered.current.session!!.id
        fake.receipt=json("committed" to false,"request_id" to body.getString("request_id"),"book" to fake.book)
        assertFalse(recovered.reconcile(newId))
        assertNotNull(recovered.current.pending)
        fake.receipt.put("committed",true)
        assertTrue(recovered.reconcile(newId))
        assertEquals(1,fake.moves)
        assertNull(recovered.current.pending)
    }

    @Test fun fastApiLoopback()=runBlocking {
        val path=System.getenv("RESALE_TEST_LAB")
        assumeTrue(path!=null)
        val config=Obj(File(path!!).readText())
        val address="http://127.0.0.1:"+config.getInt("port")
        Remote.probe(address)
        val r=Repository(disk)
        assertEquals(401,(runCatching{r.login(address,credential,false)}.exceptionOrNull() as Failure).code)
        r.login(address,config.getString("reader"),true)
        val reader=r.current.session!!.id
        val admin=Repository(MemoryStore())
        admin.login(address,config.getString("owner"),false)
        val id=admin.current.session!!.id
        assertNotNull(withTimeout(5000){admin.api(id).signals().first()})
        admin.api(id).exchange("scan","POST")
        r.sync(reader)
        assertTrue(r.current.notices.isNotEmpty())
        val cap=admin.current.board.obj("capital")
        val adjustment=preview(cap,json("kind" to "adjust","initial" to 10000,"available" to 20000))
        admin.submit(id,adjustment.body)
        admin.submit(id,adjustment.body)
        admin.refresh(id)
        assertEquals(1L,admin.current.board.obj("capital").integer("revision"))
        assertEquals(20000L,admin.current.board.obj("capital").integer("available"))
        assertTrue(admin.api(id).post("movements/check",adjustment.body).flag("committed"))
        commercialRoundTrip(admin,id)
    }

    /** Runs only inside the disposable FastAPI lab, after its seed adjustment. */
    private suspend fun commercialRoundTrip(admin:Repository,id:String) {
        val api=admin.api(id)
        val offer=api.catalog(Search()).rows("rows").first()
        val key=offer.obj("item").getString("external_id")
        api.exchange("favorites","PUT",json("item" to key,"enabled" to true))
        val stars=api.catalog(Search(fields=mapOf("favorite" to "true")))
        assertTrue(stars.rows("rows").any{it.obj("item").str("external_id")==key})
        assertTrue(JSONArray(api.exchange("history/$key")).length()>0)
        JSONArray(api.exchange("sales/$key")).objects()
        val event=api.post("inbox",json()).rows("items").first().integer("id")
        api.exchange("read","PUT",json("event" to event,"read" to true))
        assertEquals(1L,api.post("inbox",json()).rows("items").first().integer("seen"))
        val before=admin.current.board
        val cfg=before.obj("settings").copyJson().put("minimum",1000)
        api.exchange("settings","PUT",cfg,mapOf("expected" to before.str("settings_digest")))
        val plans=JSONArray(api.exchange("capital","POST",json("amount" to 20000))).objects()
        assertTrue(plans.any{it.num("cash")==20000L})
        suspend fun record(kind:String,amount:Long) {
            val cap=admin.current.board.obj("capital")
            val a=json("kind" to kind,"item" to key,"amount" to amount)
            if(kind=="buy")a.put("prediction",offer.obj("value").num("prediction"))
            val p=preview(cap,a)
            admin.submit(id,p.body)
            admin.refresh(id)
            assertEquals(p.after,admin.current.board.obj("capital").integer("available"))
            assertNull(admin.current.pending)
        }
        record("buy",5000)
        val stock=admin.current.board.rows("inventory").first()
        val page=api.post("stock-page",json("mode" to "open","term" to key))
        assertEquals(key,page.rows("inventory").single().str("item"))
        assertFalse(page.flag("more"))
        assertEquals(1L,api.post("statement",json("term" to key,"kind" to "buy")).integer("count"))
        api.exchange("stock-stage","PUT",json("item" to key,"stage" to "publicado",
            "previous" to stock.integer("step_id"),"revision" to admin.current.board.obj("capital").integer("revision")))
        record("expense",100)
        record("sell",6500)
        assertEquals(key,api.post("stock-page",json("mode" to "sold")).rows("inventory").single().str("item"))
        record("return",6500)
        assertEquals(14900L,admin.current.board.obj("capital").integer("available"))
        assertEquals(5L,api.post("statement",json()).integer("count"))
    }
}
