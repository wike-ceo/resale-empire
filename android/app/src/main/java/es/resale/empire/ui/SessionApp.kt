package es.resale.empire.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.*
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import es.resale.empire.security.WindowPolicy
import es.resale.empire.R
import es.resale.empire.data.Snapshot
import es.resale.empire.domain.*
import es.resale.empire.sync.Link
import kotlinx.coroutines.delay

private val night=darkColorScheme(primaryContainer=Color(0xFF094E43),onPrimaryContainer=Color(0xFFDFFDF2),secondaryContainer=Color(0xFF173B3D),onSecondaryContainer=Color(0xFFDAFFF1),surfaceContainer=Color(0xFF131C27),
    primary=Color(0xFF51E2B2),onPrimary=Color(0xFF05231B),background=Color(0xFF0B1017),
    surface=Color(0xFF131C27),onSurface=Color(0xFFF0F5FC),onBackground=Color(0xFFF0F5FC),
    onSurfaceVariant=Color(0xFFBDCADB),secondary=Color(0xFF8FD9CC),outlineVariant=Color(0xFF31444A),error=Color(0xFFFFAAA7))
private val colors @Composable get()=MaterialTheme.colorScheme
private val wide=Modifier.fillMaxWidth().heightIn(min=50.dp)
typealias Authenticate=(() -> Unit)->Unit

@Composable internal fun SessionApp(vm:SessionViewModel,authenticate:Authenticate,policy:WindowPolicy?=null,openDemo:()->Unit={},exitDemo:()->Unit={}){
    val ui by vm.ui.collectAsStateWithLifecycle()
    val data by vm.snapshot.collectAsStateWithLifecycle()
    val dark=ui.theme=="Oscuro" || (ui.theme=="Sistema" && isSystemInDarkTheme())
    MaterialTheme(colorScheme=if(dark)night else day,typography=empireType){
        Surface(Modifier.fillMaxSize(),color=colors.background){
            Box(Modifier.safeDrawingPadding().imePadding(),contentAlignment=Alignment.TopCenter){
                key(ui.screen,data.session?.id){
                    if(ui.screen==Screen.DEMO || (ui.screen==Screen.ACTIVE && data.session?.feedOnly==false)){
                        Commerce(vm,ui,data,authenticate,policy,exitDemo)
                    }else {
                        SideEffect { policy?.update(false) }
                        Column(Modifier.widthIn(max=530.dp).fillMaxWidth().verticalScroll(rememberScrollState())
                        .padding(22.dp,28.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
                        Row(verticalAlignment=Alignment.CenterVertically){
                            Image(painterResource(R.drawable.mark),null,Modifier.size(38.dp))
                            Spacer(Modifier.width(10.dp))
                            Text("RESALE EMPIRE",fontSize=18.sp,fontWeight=FontWeight.Bold,letterSpacing=1.5.sp)
                        }
                        if(ui.busy || ui.screen==Screen.BOOT)LinearProgressIndicator(Modifier.fillMaxWidth())
                        if(ui.message.isNotBlank())Info(ui.message)
                        when(ui.screen){
                            Screen.BOOT->Text("Recuperando sesión…")
                            Screen.LOCK->{
                                Title("Acceso protegido")
                                Button({authenticate(vm::unlocked)},wide){Text("Desbloquear")}
                            }
                            Screen.SETUP->Setup(vm,ui,data,openDemo)
                            Screen.ACTIVE->if(data.session!=null)Connected(vm,ui,data,authenticate)
                            Screen.RECOVERY->{
                                Title("Recuperación local")
                                Text("Prueba a cerrar y abrir la aplicación antes de borrar los datos.")
                                Exit(vm,ui.busy,true)
                            }
                            Screen.DEMO->Unit
                        }
                        }
                    }
                }
            }
        }
    }
}
@Composable private fun Title(text:String){
    Text(text,fontSize=27.sp,lineHeight=34.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.semantics { heading() })
}
@Composable private fun Info(text:String){
    Text(text,Modifier.fillMaxWidth().semantics { liveRegion=LiveRegionMode.Polite }
        .background(colors.surface,RoundedCornerShape(14.dp)).padding(16.dp),
        color=colors.onSurfaceVariant)
}
@Composable private fun Toggle(text:String,on:Boolean,enabled:Boolean,change:(Boolean)->Unit){
    Row(wide.toggleable(on,enabled,role=Role.Switch,onValueChange=change),verticalAlignment=Alignment.CenterVertically){
        Text(text,Modifier.weight(1f))
        Switch(checked=on,onCheckedChange=null,enabled=enabled)
    }
}
@Composable private fun Setup(vm:SessionViewModel,ui:SessionUi,data:Snapshot,openDemo:()->Unit){
    val fixed=data.expired
    var address by remember(fixed){ mutableStateOf(fixed?.address.orEmpty()) }
    var token by remember { mutableStateOf("") }
    var limited by remember(fixed){ mutableStateOf(fixed?.limited?:false) }
    val editable=!ui.busy && fixed==null
    Title(if(fixed==null)"Conecta tu servidor" else "Renueva tu acceso")
    Text("Usa la dirección HTTPS de tu servidor privado. Verifica el dominio antes de enviar la credencial.",
        color=colors.onSurfaceVariant)
    OutlinedTextField(address,{address=it.take(300);token="";vm.notice("")},wide,enabled=editable,
        label={Text("Dirección del servidor")},placeholder={Text("https://mi-servidor")},
        singleLine=true,keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Uri))
    OutlinedButton({vm.probe(address)},wide,enabled=!ui.busy && address.isNotBlank()){Text("Comprobar conexión")}
    Toggle("Solo lectura de avisos",limited,editable){ limited=it;token="" }
    OutlinedTextField(token,{token=it.take(130)},wide,enabled=!ui.busy,
        label={Text(if(limited)"Credencial de lectura" else "Credencial de administración")},
        singleLine=true,visualTransformation=PasswordVisualTransformation(),
        keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password))
    Button({vm.login(address,token,limited);token=""},wide,
        enabled=!ui.busy && address.isNotBlank() && token.isNotBlank()){Text("Validar e iniciar sesión")}
    if(fixed==null)OutlinedButton({token="";openDemo()},wide,enabled=!ui.busy){Text("Explorar demostración")}
    else Exit(vm,ui.busy,data.pending!=null)
}
@Composable internal fun Connected(vm:SessionViewModel,ui:SessionUi,data:Snapshot,authenticate:Authenticate){
    val session=data.session?:return
    var now by remember(data.updated){mutableLongStateOf(System.currentTimeMillis())}
    LaunchedEffect(data.updated){
        while(true){delay(30_000);now=System.currentTimeMillis()}
    }
    val stale=ui.link!=Link.CURRENT || now-data.updated !in 0L..120000L
    Title(when(ui.link){
        Link.CURRENT->"Conectado"
        Link.CONNECTING->"Sincronizando…"
        Link.STALE->"Sin conexión"
        Link.PAUSED->"Sincronización pausada"
        Link.STOPPED->"Revisa la conexión"
    })
    Text(session.address,color=colors.primary)
    Text(if(session.feedOnly)"Solo lectura de avisos" else "Administración · API móvil v1")
    if(ui.network.isNotEmpty())Info(ui.network)
    if(data.pending!=null){
        Info("Movimiento sin confirmar. No lo registres de nuevo. La consulta solo lee el diario.")
        Button(vm::reconcile,wide,enabled=!ui.busy){ Text("Comprobar acuse") }
    }
    Surface(shape=RoundedCornerShape(18.dp),color=colors.surface){
        Column(Modifier.fillMaxWidth().padding(18.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
            Text(if(stale)"Copia local · puede estar desactualizada" else "Última sincronización",
                color=if(stale)Color(0xFFF3BE6C) else colors.primary)
            Text(stamp(data.updated))
            Text("Avisos guardados · "+data.notices.size)
            if(!session.feedOnly && data.updated>0){
                val cap=data.board.obj("capital")
                Text("Saldo disponible · "+euro(cap.num("available"),ui.hidden))
                if(data.board.obj("health").has("running"))
                    Text(if(data.board.obj("health").flag("running"))"Monitor iniciado" else "Monitor pausado")
            }
            if(session.feedOnly && !ui.hidden) ReadOnlyAlerts(vm,data)
            else if(!ui.hidden)data.notices.take(3).forEach {
                Text(it.str("label")+" · "+it.obj("body").str("product","Sin producto"),maxLines=3)
            }
        }
    }
    Button(vm::reconnect,wide,enabled=!ui.busy && ui.link!=Link.CONNECTING){Text("Actualizar ahora")}
    DeviceAlerts(vm,ui,data)
    Toggle("Ocultar datos privados",ui.hidden,!ui.busy,vm::setPrivacy)
    Text("Bloqueo al salir",fontWeight=FontWeight.Bold)
    Text("Usa biometría o el bloqueo seguro del dispositivo.",color=colors.onSurfaceVariant)
    listOf(-1 to "Desactivado",0 to "Inmediato",1 to "Tras 1 minuto",5 to "Tras 5 minutos").forEach { (minutes,label)->
        val active=minutes==ui.lockMinutes
        Row(wide.selectable(active,!ui.busy,Role.RadioButton){
            if(!active)authenticate {vm.setLock(minutes)}
        },verticalAlignment=Alignment.CenterVertically){
            RadioButton(active,onClick=null)
            Spacer(Modifier.width(12.dp))
            Text(label)
        }
    }
    OutlinedButton(vm::clearCache,wide,enabled=!ui.busy){Text("Vaciar caché local")}
    Exit(vm,ui.busy,data.pending!=null)
}
@Composable private fun Exit(vm:SessionViewModel,busy:Boolean,review:Boolean){
    var ask by remember { mutableStateOf(false) }
    TextButton({ask=true},wide,enabled=!busy){
        Text(if(review)"Revisar antes de borrar la sesión" else "Cerrar sesión o cambiar de servidor",color=colors.error)
    }
    if(ask)AlertDialog(properties=WindowPolicy.dialog(),onDismissRequest={ask=false},
        title={Text(if(review)"¿Has revisado el diario?" else "¿Cerrar la sesión?")},
        text={Text(if(review)"Podría haber un movimiento sin acuse. Compruébalo primero en el panel. Borrar la referencia local no revierte un asiento ni confirma su resultado."
            else "Se eliminarán la credencial y los datos locales. Podrás introducir otro servidor. Para revocar el acceso, cambia la credencial en el servidor.")},
        confirmButton={TextButton({ask=false;vm.logout(review)}){Text(if(review)"He revisado el diario. Borrar" else "Cerrar sesión")}},
        dismissButton={TextButton({ask=false}){Text("Cancelar")}})
}
