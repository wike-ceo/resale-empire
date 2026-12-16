package es.resale.empire

import es.resale.empire.data.*
import es.resale.empire.domain.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import okhttp3.mockwebserver.*
import org.json.JSONArray
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class ContractsTest {
    @Test fun money(){
        assertEquals(1023L,cents("10,23"))
        listOf("-1","1.001","1e6","1000001","NaN").forEach { assertNull(cents(it)) }
        val h=Hypothesis(100,20,30,40,50,200)
        assertEquals(-40L,h.profit)
        assertNull(Hypothesis(0,0,0,0,0,1).roi)
    }
    @Test fun changes(){
        val cap=json("available" to 3500,"revision" to 5)
        val a=preview(cap,json("kind" to "adjust","available" to 2700,"initial" to 4900))
        assertEquals(2700L,a.after)
        assertEquals(5L,a.body.num("revision"))
        assertEquals(3500L,cap.num("available"))
        assertEquals(3900L,preview(cap,json("kind" to "sell","amount" to 400)).after)
        assertTrue(runCatching { preview(cap,json("kind" to "buy","amount" to 4000)) }.isFailure)
    }
    @Test fun filters(){
        assertEquals(1300L,Search(fields=mapOf("minimum" to "13")).filters().num("minimum"))
        assertTrue(runCatching { Search(fields=mapOf("roi" to "NaN")).filters() }.isFailure)
        assertTrue(runCatching { Search(fields=mapOf("maximum" to "1","minimum" to "2")).filters() }.isFailure)
    }
    @Test fun urls(){
        listOf("https://a@b","http://127.0.0.1","https://host/c","https://a?q=1","file:///tmp").forEach {
            assertTrue(runCatching { origin(it,false) }.isFailure)
        }
        assertTrue(safeLink("https://www.ebay.es/itm/123456789"))
        assertFalse(safeLink("https://www.ebay.es.evil.org/itm/123456789"))
        assertFalse(safePhoto("https://i.ebayimg.com/../tracking.jpg"))
    }
    @Test fun quiet(){
        assertTrue(silent(0,22,6))
        assertFalse(silent(6,22,6))
        assertFalse(silent(22,0,0))
        assertEquals(60000L,retryMillis(100))
    }
    @Test fun limited()=runBlocking {
        val api=Remote(Session("id","https://localhost","a".repeat(32),true))
        assertTrue(runCatching { api.get("dashboard") }.isFailure)
        assertTrue(runCatching { api.post("notifications",Obj()) }.isFailure)
    }
    @Test fun http()=runBlocking {
        MockWebServer().use { server->
            server.start()
            val api=Remote(Session("id","http://127.0.0.1:"+server.port,"x".repeat(32),false))
            for(code in listOf(401,403,409,422,503,302)){
                server.enqueue(MockResponse().setResponseCode(code).setHeader("Location","/redirect"))
                assertEquals(code,(runCatching { api.get("dashboard") }.exceptionOrNull() as Failure).code)
                assertEquals("Bearer "+"x".repeat(32),server.takeRequest().getHeader("Authorization"))
            }
            server.enqueue(MockResponse().setBody("data: 23\n\n"))
            assertEquals(23L,api.signals().first())
        }
    }
    @Test fun partial(){
        assertTrue(runCatching { dashboard(Obj()) }.isFailure)
        assertTrue(runCatching { events(json("version" to 1,"cursor" to 23,"items" to JSONArray()),0) }.isFailure)
        assertTrue(runCatching { events(page(2),2) }.isFailure)
    }
    @Test fun bounded(){
        val many=(1..10000).map { json("id" to it) }
        val saved=mergeAlerts(many,many)
        assertEquals(100,saved.size)
        assertEquals(10000L,saved.first().num("id"))
    }
    private fun page(id:Long)=json("version" to 1,"cursor" to id,"items" to JSONArray().put(
        json("id" to id,"body" to Obj(),"stamp" to 123)))
    private val fakeDisk=object:Store{
        val files=mutableMapOf<String,Obj?>()
        override fun read(slot:String)=files[slot]
        override fun write(slot:String,value:Obj?){files[slot]=value}
        override fun clear(){ files.clear() }
    }
    private val session=Session("abc","https://localhost","x".repeat(32),false)
    private fun repo(block:(Obj?)->Obj):Repository {
        fakeDisk.write("session",session.encode())
        return Repository(fakeDisk){object:Gateway{
            override fun signals()=emptyFlow<Long>()
            override suspend fun exchange(path:String,method:String,body:Obj?,query:Map<String,String>)=block(body).toString()
        }}
    }
    @Test fun lostReceipt()=runBlocking {
        val r=repo { throw IOException() }
        r.restore()
        val movement=json("request_id" to "one")
        assertTrue(runCatching { r.submit("abc",movement) }.isFailure)
        val recovered=repo { assertEquals("one",it!!.getString("request_id"));json("revision" to 2,"available" to 30) }
        recovered.restore()
        assertTrue(runCatching { recovered.submit("abc",json("request_id" to "two")) }.isFailure)
        recovered.submit("abc",recovered.current.pending!!)
        assertNull(recovered.current.pending)
    }
    @Test fun interruptedDelivery()=runBlocking {
        val r=repo { page(21) }
        r.restore()
        assertTrue(runCatching { r.sync("abc"){throw IOException()} }.isFailure)
        assertEquals(0L,r.current.cursor)
        r.sync("abc")
        val recovered=repo { page(22) }
        recovered.restore()
        assertEquals(21L,recovered.current.cursor)
        recovered.sync("abc")
        assertEquals(2,recovered.current.notices.size)
        recovered.clearCache()
        assertEquals(22L,recovered.current.cursor)
        recovered.logout()
        assertNull(fakeDisk.read("session"))
    }
}
