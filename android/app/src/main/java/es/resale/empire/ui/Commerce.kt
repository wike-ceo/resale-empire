package es.resale.empire.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.*
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.*
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringArrayResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import es.resale.empire.R
import es.resale.empire.alerts.alertScope
import es.resale.empire.data.Snapshot
import es.resale.empire.data.lookup
import es.resale.empire.domain.*
import es.resale.empire.domain.Page.*
import es.resale.empire.security.WindowPolicy
import es.resale.empire.sync.Link
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay

internal val day =
    lightColorScheme(
        primary = Color(0xFF00684F),
        primaryContainer = Color(0xFFB4F5DC),
        onPrimaryContainer = Color(0xFF06382D),
        secondaryContainer = Color(0xFFD8EEE9),
        onSecondaryContainer = Color(0xFF06382D),
        surfaceContainer = Color.White,
        secondary = Color(0xFF226E67),
        outline = Color(0xFF637876),
        outlineVariant = Color(0xFFDCE6E4),
        onSurfaceVariant = Color(0xFF48605E),
        background = Color(0xFFF3F7F6),
        surface = Color.White,
        onSurface = Color(0xFF10232A),
    )
internal val ink
    @Composable get() = MaterialTheme.colorScheme
internal val gap = Arrangement.spacedBy(12.dp)
internal val full = Modifier.fillMaxWidth()
private val tabs = listOf(HOME, OFFERS, HISTORY, DEMAND, MORE)
private val icons =
    listOf(
        Icons.Default.Home,
        Icons.Default.Search,
        Icons.AutoMirrored.Filled.List,
        Icons.Default.Star,
        Icons.Default.MoreVert,
    )
internal val groups =
    mapOf(
        HOME to listOf(HOME),
        OFFERS to listOf(OFFERS, STARS),
        HISTORY to listOf(HISTORY, MONEY, STOCK),
        DEMAND to listOf(DEMAND, MARKETS, LEARNING, LAB),
        MORE to listOf(INBOX, SYSTEM, SETTINGS),
    )

internal class Desk(
    val vm: SessionViewModel,
    val ui: SessionUi,
    val data: Snapshot,
    val online: Boolean,
    val state: Explorer,
    val go: (Page) -> Unit,
) {
    val demo = ui.screen == Screen.DEMO
    val advanced
        get() = ui.advanced

    val sample = if (demo) vm.demoData else Obj()
    val board = if (demo) sample.obj("board") else data.board

    val observing = !demo && board.obj("health").flag("observation")

    fun send(
        path: String,
        body: Obj? = null,
        method: String = "PUT",
        query: Map<String, String> = emptyMap(),
    ) {
        if (canWrite) vm.change(requireNotNull(data.session).id, path, body, method, query)
    }

    val canWrite = online && !ui.busy && !demo && data.pending == null
}

@Composable
internal fun Panel(title: String, content: @Composable ColumnScope.() -> Unit) {
    Surface(full, shape = RoundedCornerShape(20.dp), color = ink.surface) {
        Column(Modifier.padding(18.dp), verticalArrangement = gap) {
            Text(
                title,
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold,
                modifier = Modifier.semantics { heading() },
            )
            content()
        }
    }
}

@Composable
internal fun PairLine(name: String, value: String) {
    Row(full, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(name, Modifier.weight(1f), color = ink.onSurfaceVariant)
        Text(value, Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
    }
}

@Composable
internal fun Empty() = Text(stringResource(R.string.empty), color = ink.onSurfaceVariant)

@Composable
internal fun Strip(content: @Composable RowScope.() -> Unit) {
    Row(
        full.horizontalScroll(rememberScrollState()),
        horizontalArrangement = gap,
        verticalAlignment = Alignment.CenterVertically,
        content = content,
    )
}

@Composable
internal fun Choices(labels: List<String>, selected: String, choose: (String) -> Unit) {
    Strip { labels.forEach { TabPill(it, it == selected) { choose(it) } } }
}

@Composable
internal fun Commerce(
    vm: SessionViewModel,
    ui: SessionUi,
    data: Snapshot,
    auth: Authenticate,
    policy: WindowPolicy?,
    exitDemo: () -> Unit,
) {
    val demo = ui.screen == Screen.DEMO
    var path by rememberSaveable { mutableStateOf(listOf(HOME.name)) }
    val page = Page.valueOf(path.last())
    val tab = groups.entries.first { page in it.value }.key
    var now by remember(data.updated) { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(15000)
            now = System.currentTimeMillis()
        }
    }
    val online = !demo && ui.link == Link.CURRENT && now - data.updated in 0L..120000L
    val state = vm.explorer
    val sensitive =
        page == SETTINGS || data.pending != null || (page == HISTORY && state.trade != null)
    SideEffect {
        policy?.update(WindowPolicy.commercial(ui.screen, ui.captures, ui.hidden, sensitive))
    }
    val desk =
        Desk(vm, ui, data, online, state) {
            if (it != page) {
                if (it == STARS || (it == OFFERS && page == STARS)) {
                    state.detail = null
                    state.compare = false
                }
                path = path.takeLast(15) + it.name
            }
        }
    fun select(t: Page) {
        val first = groups.getValue(t).first()
        if (t == tab && page == first) {
            state.detail = null
            state.compare = false
        }
        path = listOf(first.name)
    }
    fun back() {
        if (page in listOf(OFFERS, STARS) && (state.detail != null || state.compare)) {
            state.detail = null
            state.compare = false
        } else if (path.size > 1) path = path.dropLast(1)
        else if (page != HOME) path = listOf(HOME.name) else if (demo) exitDemo()
    }
    BackHandler(demo || page != HOME || path.size > 1) { back() }
    val lists = Page.entries.associateWith { rememberLazyListState() }
    LaunchedEffect(page, state.trade) {
        if (page == HISTORY && state.trade != null) lists.getValue(HISTORY).scrollToItem(0)
    }
    LaunchedEffect(state.detail, state.compare, state.search.page, state.starPage) {
        if (page == OFFERS || page == STARS) lists.getValue(page).scrollToItem(0)
    }
    val route by vm.alertRoute.collectAsState()
    LaunchedEffect(route, ui.hidden, data.session?.id) {
        val target = route ?: return@LaunchedEffect
        val session = data.session ?: return@LaunchedEffect
        if (demo || target.scope != session.alertScope()) {
            vm.openAlert(null)
            return@LaunchedEffect
        }
        val event = data.notices.find { it.num("id") == target.event }
        val destination =
            when {
                target.event < 0 -> SYSTEM
                event?.str("kind") in setOf("aging", "depreciation") -> STOCK
                event?.str("kind") == "market" -> MARKETS
                else -> INBOX
            }
        path = listOf(destination.name)
        if (ui.hidden) return@LaunchedEffect
        state.inboxQuery.value = ""
        state.inboxKind.value = ""
        state.unreadOnly.value = false
        lists.getValue(destination).scrollToItem(0)
        val item = event?.str("item", "").orEmpty()
        if (destination == STOCK) {
            state.stockPage = 1
            state.stockMode.value = "Todas"
            state.stockQuery.value = item
            state.openUnits[item] = true
        }
        if (destination == INBOX && es.resale.empire.domain.key(item)) {
            var row = data.board.rows("rows").find { it.idKey == item }
            if (row == null && online)
                try {
                    row = vm.read(session.id) { lookup(listOf(item)).firstOrNull() }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    vm.notice("Consulta el aviso. La ficha no está disponible.")
                }
            if (row != null && path.last() == INBOX.name) {
                state.compare = false
                state.detail = row
                path = listOf(INBOX.name, OFFERS.name)
            }
        }
        vm.openAlert(null)
    }
    val labels = stringArrayResource(R.array.destinations)
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val rail = maxWidth >= 720.dp
        val columns = if (maxWidth >= 880.dp) 2 else 1
        val results =
            if ((demo || !ui.hidden) && page in listOf(OFFERS, STARS)) catalogState(desk, page)
            else null
        val units = if (page == STOCK && (demo || !ui.hidden)) inventoryPage(desk) else StockBatch()
        val compact = maxWidth < 500.dp
        val short = stringArrayResource(R.array.compact_destinations)
        Row {
            if (rail)
                NavigationRail(
                    Modifier.fillMaxHeight().width(108.dp).verticalScroll(rememberScrollState()),
                    windowInsets = WindowInsets(0),
                ) {
                    tabs.forEachIndexed { i, t ->
                        NavigationRailItem(
                            tab == t,
                            { select(t) },
                            { Icon(icons[i], labels[i]) },
                            label = {
                                Text(
                                    if (compact) short[i] else labels[i],
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    style = MaterialTheme.typography.labelSmall,
                                )
                            },
                        )
                    }
                }
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                Row(
                    full.padding(horizontal = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if (page == HOME && path.size == 1)
                        Image(
                            painterResource(R.drawable.mark),
                            null,
                            Modifier.padding(end = 8.dp).size(28.dp),
                        )
                    else
                        IconButton({ back() }) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.back))
                        }
                    Column(Modifier.weight(1f)) {
                        Text(
                            stringResource(if (demo) R.string.demo_banner else R.string.brand),
                            color = ink.primary,
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = FontWeight.Bold,
                        )
                        Text(
                            if (demo) "Datos ficticios · sin servidor"
                            else if (online) "Sincronizado · " + stamp(data.updated)
                            else "Copia local · " + stamp(data.updated),
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    if (demo) TextButton(exitDemo) { Text("Volver a conexión") }
                    else {
                        IconButton(vm::reconnect, enabled = !ui.busy) {
                            Icon(Icons.Default.Refresh, stringResource(R.string.refresh))
                        }
                        TextButton({ vm.setPrivacy(!ui.hidden) }) {
                            Text(if (ui.hidden) "Mostrar" else "Ocultar")
                        }
                    }
                }
                if (ui.busy) LinearProgressIndicator(full)
                if (!demo && data.board.length() == 0)
                    Text("Sin copia comercial. Actualiza para recuperar el panel.")
                if (!demo && data.pending != null)
                    TextButton(vm::reconcile, enabled = !ui.busy) {
                        Text("Movimiento pendiente · Comprobar acuse")
                    }
                if (ui.message.isNotBlank())
                    TextButton({ vm.notice("") }) {
                        Text(ui.message, Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                    }
                key(page) {
                    LazyColumn(
                        Modifier.weight(1f).widthIn(max = 920.dp).fillMaxWidth(),
                        state = lists.getValue(page),
                        contentPadding = PaddingValues(16.dp),
                        verticalArrangement = gap,
                    ) {
                        item {
                            Text(
                                page.label,
                                style = MaterialTheme.typography.headlineMedium,
                                modifier = Modifier.semantics { heading() }.padding(bottom = 6.dp),
                                fontWeight = FontWeight.Bold,
                            )
                            val pages = groups.getValue(tab)
                            if (pages.size > 1)
                                Strip {
                                    pages.forEach { p ->
                                        TabPill(
                                            if (p == DEMAND) "Cartera" else p.label,
                                            page == p,
                                        ) {
                                            desk.go(p)
                                        }
                                    }
                                }
                            if (desk.observing) Text("Observación · saldo de prueba · sin compras ni ventas")
                            if (!demo && !online)
                                Text(
                                    ui.network.ifBlank {
                                        "Información posiblemente desactualizada. Solo consulta."
                                    }
                                )
                        }
                        if (page == SETTINGS) {
                            item { Privacy(demo, ui.captures, ui.busy, vm::captures) }
                            item { Presentation(desk) }
                            if (demo)
                                item {
                                    Panel("Aprender con ejemplos") {
                                        DemoGuide(desk, false)
                                        DemoTest(vm)
                                    }
                                }
                            if (!demo)
                                item {
                                    Panel("Sesión y seguridad") { Connected(vm, ui, data, auth) }
                                }
                        }
                        if (!demo && data.board.length() == 0) {
                            item { Empty() }
                        } else if (!demo && ui.hidden) {
                            item {
                                Panel("Privacidad activada") {
                                    Text("Pulsa Mostrar para consultar tus datos comerciales.")
                                }
                            }
                        } else {
                            when (page) {
                                HOME -> home(desk, columns == 2)
                                OFFERS,
                                STARS -> offers(desk, page, requireNotNull(results), columns)
                                MONEY,
                                HISTORY,
                                STOCK -> finance(desk, page, units)
                                else -> insights(desk, page)
                            }
                        }
                    }
                }
                if (!rail)
                    NavigationBar(windowInsets = WindowInsets(0)) {
                        tabs.forEachIndexed { i, t ->
                            NavigationBarItem(
                                tab == t,
                                { select(t) },
                                { Icon(icons[i], labels[i]) },
                                label = {
                                    Text(
                                        if (compact) short[i] else labels[i],
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                        style = MaterialTheme.typography.labelSmall,
                                    )
                                },
                            )
                        }
                    }
            }
        }
    }
}

@Composable
internal fun Privacy(demo: Boolean, allowed: Boolean, busy: Boolean, change: (Boolean) -> Unit) {
    Panel("Privacidad") {
        if (demo)
            Text(
                "Capturas y grabaciones permitidas en toda la demostración. Solo se muestran ejemplos."
            )
        else {
            Row(full, verticalAlignment = Alignment.CenterVertically) {
                Text("Permitir capturas y grabaciones de pantalla", Modifier.weight(1f))
                Switch(
                    allowed,
                    change,
                    enabled = !busy,
                    modifier =
                        Modifier.semantics {
                            contentDescription = "Permitir capturas y grabaciones de pantalla"
                        },
                )
            }
            Text(
                "Permite capturar o grabar las pantallas comerciales. Las credenciales y pantallas especialmente sensibles permanecerán protegidas."
            )
            Text(
                "Esta sección, el acceso, las operaciones pendientes y los formularios financieros permanecen protegidos."
            )
        }
    }
}
