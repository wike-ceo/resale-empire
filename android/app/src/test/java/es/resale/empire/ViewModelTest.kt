package es.resale.empire

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.*
import androidx.lifecycle.viewModelScope
import es.resale.empire.data.*
import es.resale.empire.domain.*
import es.resale.empire.sync.*
import es.resale.empire.ui.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.test.*
import org.junit.*
import org.junit.Assert.*
import java.io.IOException
import javax.net.ssl.SSLException

@OptIn(ExperimentalCoroutinesApi::class)
class ViewModelTest {
    private val dispatcher=StandardTestDispatcher()
    private val prefs=object:DataStore<Preferences>{
        override val data=MutableStateFlow(emptyPreferences())
        override suspend fun updateData(transform:suspend (Preferences)->Preferences):Preferences{
            data.value=transform(data.value)
            return data.value
        }
    }
    private val disk=MemoryStore()
    private val fake=LabGateway()
    private var time=0L
    private var demo=false
    private val repo=Repository(disk){ fake }
    private lateinit var model:SessionViewModel
    private fun create(){
        model=SessionViewModel(repo,prefs,{
            demo=true
            json("board" to fake.board.copyJson().put("rows",org.json.JSONArray().put(
                json("item" to json("origin" to "sintético","external_id" to "demo"),"value" to Obj()))))
        },dispatcher){time}
    }
    private fun login(){model.login("https://lab.invalid","x".repeat(34),false)}
    @Before fun init(){Dispatchers.setMain(dispatcher)}
    @After fun reset(){
        if(::model.isInitialized) model.viewModelScope.cancel()
        Dispatchers.resetMain()
    }

    @Test fun demoIsIsolated()=runTest(dispatcher){
        create();runCurrent()
        model.demo();runCurrent()
        assertTrue(demo)
        assertEquals(Screen.DEMO,model.ui.value.screen)
        assertNull(disk.read("session"))
        model.leaveDemo()
        assertEquals(Screen.SETUP,model.ui.value.screen)
    }

    @Test fun lockAndPrivacy()=runTest(dispatcher){
        prefs.edit { it[Options.lock]=1 }
        create();runCurrent()
        assertEquals(Screen.LOCK,model.ui.value.screen)
        login();runCurrent()
        assertNull(repo.current.session)
        model.start()
        model.unlocked();runCurrent()
        login();runCurrent()
        assertEquals(Screen.ACTIVE,model.ui.value.screen)
        assertTrue(model.ui.value.hidden)
        model.setPrivacy(false);runCurrent()
        assertEquals(false,prefs.data.value[Options.privacy])
        model.stop();time=59999;model.start()
        assertEquals(Screen.ACTIVE,model.ui.value.screen)
        model.stop();time+=60000;model.start()
        assertEquals(Screen.LOCK,model.ui.value.screen)
    }

    @Test fun retryAndStop()=runTest(dispatcher){
        create();runCurrent();model.start()
        login();runCurrent()
        assertEquals(Link.CURRENT,model.ui.value.link)
        fake.failed=true
        advanceTimeBy(1001)
        assertEquals(Link.STALE,model.ui.value.link)
        assertNotNull(repo.current.board.obj("capital").num("available"))
        fake.failed=false
        advanceTimeBy(1001)
        assertEquals(Link.CURRENT,model.ui.value.link)
        model.stop()
        fake.failed=true
        advanceTimeBy(20000)
        assertEquals(Link.PAUSED,model.ui.value.link)
    }
    @Test fun revokedDuringForeground()=runTest(dispatcher){
        create();runCurrent();model.start()
        login();runCurrent()
        fake.revoked=true
        advanceTimeBy(1001)
        assertEquals(Screen.SETUP,model.ui.value.screen)
        assertNull(repo.current.session)
        assertEquals(0,repo.current.notices.size)
        assertNull(disk.read("snapshot"))
        assertTrue(disk.read("session")!!.isNull("token"))
        fake.revoked=false
        login();runCurrent()
        assertEquals(Link.CURRENT,model.ui.value.link)
        model.stop();runCurrent()
        assertEquals(Link.PAUSED,model.ui.value.link)
    }
    @Test fun clearCachePreservesConnectionAndPrivacyDefaults()=runTest(dispatcher){
        create();runCurrent();model.start()
        login();runCurrent()
        model.setPrivacy(false);runCurrent()
        model.clearCache();runCurrent()
        assertEquals(Link.PAUSED,model.ui.value.link)
        assertEquals(0L,repo.current.updated)
        assertNull(disk.read("snapshot"))
        model.reconnect();runCurrent()
        assertEquals(Link.CURRENT,model.ui.value.link)
        model.logout();runCurrent()
        assertTrue(model.ui.value.hidden)
        assertEquals(Screen.SETUP,model.ui.value.screen)
    }
    @Test fun retryPolicy(){
        listOf(Failure(401),Failure(412),Failure(403),ContractError(),SSLException("tls"))
            .forEach { assertFalse(retryable(it)) }
        listOf(Failure(429),Failure(503),IOException()).forEach { assertTrue(retryable(it)) }
    }
    @Test fun corruptStorage()=runTest(dispatcher){
        disk.write("session",json("corrupt" to true))
        create();runCurrent()
        assertEquals(Screen.RECOVERY,model.ui.value.screen)
        model.logout(true);runCurrent()
        assertNull(disk.read("session"))
        assertEquals(Screen.SETUP,model.ui.value.screen)
    }

    @Test fun captureConsentIsPrivateAndPersistent()=runTest(dispatcher){
        create();runCurrent();login();runCurrent()
        assertFalse(model.ui.value.captures)
        model.captures(true);runCurrent()
        assertTrue(model.ui.value.captures)
        model.viewModelScope.cancel()
        create();runCurrent()
        assertTrue(model.ui.value.captures)
        model.logout();runCurrent();login();runCurrent()
        assertFalse(model.ui.value.captures)
    }
    @Test fun privateScreensFailClosed(){
        val policy=es.resale.empire.security.WindowPolicy
        Screen.entries.forEach{ assertEquals(it==Screen.ACTIVE,policy.commercial(it,true,false,false)) }
        assertFalse(policy.commercial(Screen.ACTIVE,false,false,false))
        assertFalse(policy.commercial(Screen.ACTIVE,true,true,false))
        assertFalse(policy.commercial(Screen.ACTIVE,true,false,true))
    }

    @Test fun presentationPersistsWithoutChangingAccess()=runTest(dispatcher){
        create();runCurrent()
        assertFalse(model.ui.value.advanced)
        model.advanced(true);runCurrent()
        model.compact(true);runCurrent()
        model.viewModelScope.cancel()
        create();runCurrent()
        assertTrue(model.ui.value.advanced && model.ui.value.compact)
        assertFalse(model.ui.value.captures)
        assertNull(repo.current.session)
    }
}
