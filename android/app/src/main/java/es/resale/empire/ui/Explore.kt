package es.resale.empire.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import es.resale.empire.data.*
import es.resale.empire.domain.*
import es.resale.empire.domain.Page.*
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import org.json.JSONArray

internal class Explorer {
    var search by mutableStateOf(Search())
    var selected by mutableStateOf(listOf<Obj>())
    var detail by mutableStateOf<Obj?>(null)
    var starPage by mutableIntStateOf(1)
    var compare by mutableStateOf(false)
    val seen = mutableStateMapOf<Long, Boolean>()
    var demoSettings by mutableStateOf<Obj?>(null)
    val stars = mutableStateMapOf<String, Boolean>()
    var photos by mutableStateOf(false)
    var trade by mutableStateOf<TradeDraft?>(null)
    var simulation by mutableStateOf<Obj?>(null)
}

internal val Obj.product
    get() = obj("item")
internal val Obj.idKey
    get() = product.str("external_id", "")
internal val Obj.valuesOfOffer
    get() = obj("value")

internal fun Obj.money(k: String) = euro(num(k))

internal fun Obj.band(): String =
    if (isNull("probability")) "Sin datos suficientes"
    else
        pct(opt("probability"), true) +
            " · IC 95 % " +
            pct(opt("low"), true) +
            " – " +
            pct(opt("high"), true)

@Composable
internal fun Field(label: String, value: String, edit: (String) -> Unit) {
    OutlinedTextField(
        value,
        { edit(it.take(100)) },
        full,
        label = { Text(label) },
        singleLine = true,
    )
}

@Composable
internal fun Chart(
    title: String,
    points: List<Pair<String, Number?>>,
    format: (Number) -> String = { euro(it) },
) {
    val valid = points.mapNotNull { (k, v) -> v?.let { k to it } }.takeLast(60)
    if (valid.isEmpty()) {
        Text("$title · sin muestra suficiente")
        return
    }
    var index by remember(valid) { mutableIntStateOf(valid.lastIndex) }
    val scale = valid.maxOf { kotlin.math.abs(it.second.toDouble()) }.coerceAtLeast(1.0)
    val negative = valid.any { it.second.toDouble() < 0 }
    val c = ink
    val current = valid[index]
    Text(title, style = MaterialTheme.typography.titleSmall)
    Text(current.first + " · " + format(current.second), color = c.primary)
    Canvas(
        full.height(90.dp).semantics { contentDescription = title + ", " + valid.size + " valores" }
    ) {
        val w = size.width / valid.size
        val base = if (negative) size.height / 2 else size.height
        valid.forEachIndexed { i, (_, n) ->
            val h = (n.toDouble() / scale * base).toFloat()
            val color = if (h < 0) c.error else c.primary
            drawRect(
                color.copy(alpha = if (i == index) 1f else .52f),
                androidx.compose.ui.geometry.Offset(w * i + w * .1f, base - h.coerceAtLeast(0f)),
                androidx.compose.ui.geometry.Size(w * .8f, kotlin.math.abs(h)),
            )
        }
    }
    if (valid.size > 1)
        Slider(
            index.toFloat(),
            { index = it.toInt().coerceIn(valid.indices) },
            valueRange = 0f..valid.lastIndex.toFloat(),
            steps = valid.size - 2,
        )
}

internal fun LazyListScope.home(d: Desk) {
    val b = d.board
    val c = b.obj("capital")
    val p = b.obj("performance")
    item {
        Surface(full, shape = MaterialTheme.shapes.extraLarge, color = ink.primaryContainer) {
            Column(
                Modifier.background(
                        Brush.linearGradient(listOf(ink.primaryContainer, ink.secondaryContainer))
                    )
                    .padding(22.dp),
                verticalArrangement = gap,
            ) {
                Text("Capital disponible", style = MaterialTheme.typography.titleMedium)
                Text(
                    c.money("available"),
                    style = MaterialTheme.typography.headlineLarge,
                    fontWeight = FontWeight.Bold,
                )
                PairLine("Utilizable", b.obj("limits").money("spendable"))
            }
        }
    }
    item {
        Panel("Balance comercial") {
            PairLine("Inicial", c.money("initial"))
            PairLine("Invertido", c.money("invested"))
            PairLine("Inventario estimado", p.money("market_value"))
            PairLine("Realizado", c.money("profit"))
            PairLine("Potencial estimado", p.money("potential"))
            PairLine("Rentabilidad", pct(p.opt("roi")))
            Strip {
                listOf(MONEY, STOCK, LAB).forEach {
                    Button({ d.go(it) }, contentPadding = PaddingValues(horizontal = 12.dp)) {
                        Text(it.label)
                    }
                }
            }
        }
    }
    item {
        Panel("Actividad") {
            PairLine("Oportunidades", b.obj("summary").str("opportunities"))
            PairLine("En cartera", c.str("open"))
            PairLine("Avisos sin leer", b.obj("summary").str("unread"))
            b.rows("alerts").take(3).forEach { Text(it.str("title") + " · " + it.money("price")) }
            TextButton({ d.go(INBOX) }) { Text("Consultar avisos") }
        }
    }
    item {
        Panel("Últimos movimientos") {
            val rows = b.rows("journal")
            Chart(
                "Saldo tras cada movimiento",
                rows.reversed().map { dateLabel(it.str("stamp")) to it.num("available") },
            )
            rows.take(3).forEach {
                PairLine(actions[it.str("kind")] ?: "Movimiento", it.money("delta"))
            }
        }
    }
    items(b.rows("rows").filter { it.valuesOfOffer.flag("opportunity") }.take(3)) { row ->
        Panel(row.product.str("title")) {
            PairLine("Margen estimado", row.valuesOfOffer.money("margin"))
            OutlinedButton({
                d.state.detail = row
                d.go(OFFERS)
            }) {
                Text("Analizar oportunidad")
            }
        }
    }
}

internal fun localOffers(
    rows: List<Obj>,
    q: Search,
    stars: Set<String>,
    now: java.time.Instant = java.time.Instant.now(),
): List<Obj> {
    val f = q.filters()
    val filtered =
        rows.filter { r ->
            val i = r.product
            val v = r.valuesOfOffer
            val demand = v.num("comparable_count")
            val created = runCatching { java.time.Instant.parse(i.str("created")) }.getOrNull()
            fun passes(k: String, n: Number?) =
                f.isNull(k) || (n != null && n.toDouble() >= f.getDouble(k))
            listOf("title", "brand", "model", "category").any {
                i.str(it, "").contains(q.text.trim(), true)
            } &&
                i.str("category").contains(f.str("category", ""), true) &&
                i.str("platform").contains(f.str("platform", ""), true) &&
                v.str("confidence").contains(f.str("confidence", ""), true) &&
                passes("minimum", i.num("price")) &&
                (i.num("price") ?: Long.MAX_VALUE) <= f.optLong("maximum", Long.MAX_VALUE) &&
                (f.isNull("days") || v.optDouble("days_mean") <= f.getDouble("days")) &&
                (f.isNull("probability") ||
                    v.obj("forecast").obj("horizons").obj("30").optDouble("probability") * 100 >=
                        f.getDouble("probability")) &&
                (!f.flag("suspect") || v.str("price_status") != "confirmado") &&
                (!f.flag("verified") || v.str("classification") == "verificable") &&
                passes("margin", v.num("margin")) &&
                passes("roi", v.opt("roi") as? Number) &&
                passes("sales", demand) &&
                (!f.flag("favorite") || r.idKey in stars) &&
                (!f.flag("affordable") || v.flag("affordable")) &&
                (!f.flag("unreviewed") || (v.isNull("decision") && !v.flag("owned"))) &&
                (f.isNull("age") ||
                    (created != null &&
                        created.plusSeconds(f.getLong("age") * 3600).isAfter(now))) &&
                (q.mode == "all" || v.flag(q.mode))
        }
    return filtered.sortedByDescending { r ->
        val v = r.valuesOfOffer
        when (q.order) {
            "new" ->
                runCatching {
                        java.time.Instant.parse(r.product.str("created")).epochSecond.toDouble()
                    }
                    .getOrNull()
            "sales" -> v.num("comparable_count")?.toDouble()
            "risk" -> -v.tags("risk").size.toDouble()
            "daily" -> (v.opt("daily") as? Number)?.toDouble()
            "probability" ->
                (v.obj("forecast").obj("horizons").obj("30").opt("probability") as? Number)
                    ?.toDouble()
            "liquidity" -> v.obj("components").num("turnover")?.toDouble()
            "confidence" ->
                listOf("baja", "simulada", "alta").indexOf(v.str("confidence")).toDouble()
            "cost",
            "days" ->
                (v.opt(if (q.order == "days") "days_mean" else "cost") as? Number)
                    ?.toDouble()
                    ?.unaryMinus()
            else -> (v.opt(q.order) as? Number)?.toDouble()
        }
    }
}

internal class Results(
    val q: Search,
    val stars: Set<String>,
    val rows: List<Obj>,
    val total: Long?,
    val error: String,
    val loading: Boolean,
)

@Composable
internal fun catalogState(d: Desk, page: Page): Results {
    val s = d.state
    val stars = d.board.rows("favorites").map { it.str("item") }.toMutableSet()
    s.stars.forEach { (k, v) -> if (v) stars.add(k) else stars.remove(k) }
    val q =
        if (page == STARS) Search(fields = mapOf("favorite" to "true"), page = s.starPage)
        else s.search

    var remote by remember(q, d.online) { mutableStateOf<Obj?>(null) }
    var error by remember(q, d.online, d.data.updated) { mutableStateOf("") }
    val valid = runCatching { q.filters() }.isSuccess
    LaunchedEffect(q, d.online, d.data.updated, s.detail, s.compare) {
        if (valid && d.online && s.detail == null && !s.compare) {
            delay(300)
            try {
                val fresh = d.vm.read(d.data.session!!.id) { catalog(q) }
                if (kotlinx.coroutines.currentCoroutineContext().isActive) remote = fresh
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                error = failureReason(e)
            }
        }
    }
    val local = d.board.rows("rows")
    val rows =
        when {
            !valid -> emptyList()
            d.online -> remote?.rows("rows").orEmpty()
            else ->
                localOffers(
                    local,
                    q,
                    stars,
                    if (d.demo)
                        runCatching {
                                java.time.Instant.parse(d.board.obj("analytics").str("as_of"))
                            }
                            .getOrDefault(java.time.Instant.now())
                    else java.time.Instant.now(),
                )
        }
    return Results(
        q,
        stars,
        rows,
        remote?.num("total"),
        if (!valid) "Revisa los importes y los límites." else error,
        valid && d.online && remote == null && error.isBlank(),
    )
}

internal fun LazyListScope.offers(d: Desk, page: Page, result: Results, columns: Int) {
    val s = d.state
    val q = result.q
    val stars = result.stars
    fun navigate(n: Int) {
        if (page == STARS) s.starPage = n else s.search = q.copy(page = n)
    }
    val detail = s.detail
    if (detail != null || s.compare) {
        fun close() {
            s.detail = null
            s.compare = false
        }
        item {
            BackHandler { close() }
            Column(verticalArrangement = gap) {
                OutlinedButton({ close() }) { Text("Volver al listado") }
                if (detail != null) Offer(d, detail, true, detail.idKey in stars)
                else {
                    Text("Comparativa · estimaciones al seleccionar. Desliza para ver más.")
                    TextButton({
                        s.selected = emptyList()
                        close()
                    }) {
                        Text("Vaciar comparación")
                    }
                    Row(
                        Modifier.horizontalScroll(rememberScrollState()),
                        horizontalArrangement = gap,
                    ) {
                        s.selected.forEach { row ->
                            Column(Modifier.width(270.dp)) { Metrics(row, d.board) }
                        }
                    }
                }
            }
        }
        return
    }
    item {
        Column(verticalArrangement = gap) {
            if (page == OFFERS)
                Panel("Explorar · mínimo configurado " + d.board.obj("limits").money("minimum")) {
                    Field("Buscar producto o modelo", q.text) {
                        s.search = q.copy(text = it, page = 1)
                    }
                    var show by remember { mutableStateOf(false) }
                    TextButton({ show = !show }) { Text("Filtros y orden · " + orders[q.order]) }
                    if (show) {
                        val options = orders.filterKeys { d.online || it != "drop" }
                        Choices(options.values.toList(), orders[q.order].orEmpty()) { label ->
                            s.search =
                                q.copy(
                                    order = options.entries.first { it.value == label }.key,
                                    page = 1,
                                )
                        }
                        val modes = listOf("Todas", "En rango", "Oportunidades")
                        val keys = listOf("all", "in_range", "opportunity")
                        Choices(modes, modes[keys.indexOf(q.mode)]) {
                            s.search = q.copy(mode = keys[modes.indexOf(it)], page = 1)
                        }
                        fun set(k: String, v: String) {
                            s.search = q.copy(fields = q.fields + (k to v), page = 1)
                        }
                        mapOf(
                                "category" to "Categoría",
                                "minimum" to "Desde €",
                                "maximum" to "Hasta €",
                                "margin" to "Beneficio mínimo €",
                                "roi" to "Rentabilidad mínima %",
                                "sales" to "Comparables mínimos",
                                "age" to "Antigüedad máxima (horas)",
                                "days" to "Plazo máximo (días)",
                                "probability" to "Venta a 30 días desde (%)",
                            )
                            .forEach { (k, label) ->
                                Field(label, q.fields[k].orEmpty()) { set(k, it) }
                            }
                        listOf(
                                "platform" to listOf("wallapop", "ebay", "demo"),
                                "confidence" to listOf("alta", "baja", "simulada"),
                            )
                            .forEach { (k, opts) ->
                                Choices(
                                    listOf("Todas") + opts,
                                    q.fields[k]?.ifBlank { "Todas" } ?: "Todas",
                                ) {
                                    set(k, if (it == "Todas") "" else it)
                                }
                            }
                        Strip {
                            mapOf(
                                    "affordable" to "Con presupuesto",
                                    "unreviewed" to "Sin revisar",
                                    "suspect" to "Precio dudoso",
                                    "verified" to "Verificables",
                                )
                                .forEach { (k, l) ->
                                    val active = q.fields[k] == "true"
                                    FilterChip(
                                        active,
                                        { set(k, (!active).toString()) },
                                        { Text(l) },
                                    )
                                }
                        }
                        TextButton({ s.search = Search() }) { Text("Restablecer") }
                    }
                }
            if (s.selected.isNotEmpty())
                Button({ s.compare = true }, enabled = s.selected.size >= 2) {
                    Text("Comparar · " + s.selected.size + " de 4")
                }
            if (result.error.isNotBlank()) Text(result.error, color = ink.error)
            when {
                result.loading ->
                    repeat(2) {
                        Surface(full.height(104.dp), shape = MaterialTheme.shapes.large) {}
                    }
                result.rows.isEmpty() -> Empty()
                else ->
                    Text(
                        if (d.online) "Resultados · " + result.total
                        else "En esta copia · " + result.rows.size
                    )
            }
        }
    }
    items(result.rows.chunked(columns)) { chunk ->
        Row(full, horizontalArrangement = gap) {
            chunk.forEach { row ->
                key(row.idKey) {
                    Box(Modifier.weight(1f)) { Offer(d, row, false, row.idKey in stars) }
                }
            }
            if (chunk.size < columns) Spacer(Modifier.weight(1f))
        }
    }
    if (d.online)
        item {
            Strip {
                OutlinedButton({ navigate(q.page - 1) }, enabled = q.page > 1) { Text("Anterior") }
                Text("Página " + q.page)
                OutlinedButton(
                    { navigate(q.page + 1) },
                    enabled = q.page * 24L < (result.total ?: 0),
                ) {
                    Text("Siguiente")
                }
            }
        }
}

@Composable
private fun Metrics(row: Obj, b: Obj) {
    val v = row.valuesOfOffer
    Panel(row.product.str("title")) {
        PairLine("Inversión", v.money("cost"))
        PairLine("Saldo disponible", b.obj("capital").money("available"))
        PairLine("Peso en caja", pct(v.obj("exposure").opt("cash_fraction"), true))
        PairLine("Costes previstos", b.obj("limits").money("fees"))
        PairLine("Deducciones", v.money("deductions"))
        PairLine("Beneficio estimado", v.money("margin"))
        PairLine("Rentabilidad", pct(v.opt("roi")))
        PairLine("Ventas · 30 días", v.obj("demand").obj("sales").str("30"))
        PairLine("Rotación", pct(v.obj("demand").opt("turnover"), true))
        PairLine("Venta · 30 días", v.obj("forecast").obj("horizons").obj("30").band())
        PairLine("Riesgos", v.tags("risk").joinToString().ifBlank { "Sin indicios registrados" })
        PairLine("Confianza", v.str("confidence"))
    }
}

@Composable
internal fun Photo(d: Desk, url: String, title: String) {
    if (d.demo || !safePhoto(url)) return
    if (!d.state.photos)
        TextButton({ d.state.photos = true }) { Text("Permitir fotos externas durante la sesión") }
    else {
        var large by remember { mutableStateOf(false) }
        AsyncImage(
            url,
            title,
            full.height(if (large) 420.dp else 160.dp).clickable { large = !large },
        )
    }
}

@Composable
private fun Offer(d: Desk, r: Obj, detail: Boolean, star: Boolean) {
    val i = r.product
    val v = r.valuesOfOffer
    val s = d.state
    val id = r.idKey
    val photos = (listOf(i.str("image_url", "")) + i.tags("photos")).filter(::safePhoto).distinct()
    Panel(i.str("title")) {
        Text(
            i.str("platform") + " · " + i.str("category") + " · " + i.str("state"),
            color = ink.primary,
        )
        photos.take(if (detail) 12 else 1).forEach { Photo(d, it, i.str("title")) }
        Text(
            i.money("price") + " → " + v.money("estimate") + " · reventa estimada",
            style = MaterialTheme.typography.titleMedium,
        )
        PairLine("Margen estimado", v.money("margin") + " · " + pct(v.opt("roi")))
        PairLine("Confianza", v.str("confidence") + " · " + v.str("score") + "/100")
        if (v.str("price_status") != "confirmado")
            Text("Precio sin confirmar · " + v.str("price_status"), color = ink.error)
        if (!v.flag("in_range") || !v.flag("affordable"))
            Text("Fuera de límites o presupuesto", color = ink.error)
        if (!v.isNull("duplicate")) Text("Posible duplicado")
        v.tags("risk").forEach { Text(it, color = ink.error) }
        Strip {
            if (!detail) Button({ s.detail = r }) { Text("Detalle") }
            val chosen = s.selected.any { it.idKey == id }
            FilterChip(
                chosen,
                {
                    s.selected =
                        if (s.selected.any { it.idKey == id })
                            s.selected.filterNot { it.idKey == id }
                        else (s.selected + r).take(4)
                },
                { Text("Comparar") },
                enabled = chosen || s.selected.size < 4,
            )
            OutlinedButton(
                {
                    if (d.demo) s.stars[id] = !star
                    else d.send("favorites", json("item" to id, "enabled" to !star))
                },
                enabled = d.demo || d.canWrite,
            ) {
                Text(if (star) "Dejar de seguir" else "Seguir")
            }
        }
        if (detail) {
            Expand(initially=d.advanced){
        if (!v.isNull("score"))
            LinearProgressIndicator(
                progress = { v.optInt("score").coerceIn(0, 100) / 100f },
                modifier = full.semantics { contentDescription = "Puntuación comercial" },
            )
        PairLine("Ventas en 30 días", v.obj("demand").obj("sales").str("30"))
        PairLine("Probabilidad a 30 días", v.obj("forecast").obj("horizons").obj("30").band())
        PairLine("Plazo medio (días)", v.str("days_mean").replace('.', ','))
        Text(dateLabel(i.str("created")) + " · " + i.str("origin"))
            }
            Text(i.str("description"))
            Text(
                listOf("brand", "model", "variant", "condition", "location")
                    .mapNotNull { i.str(it, "").ifBlank { null } }
                    .joinToString(" · ")
            )
            Text(v.str("priority_reason"))
            val components = v.obj("components")
            Chart(
                "Factores de la puntuación",
                listOf(
                        "Margen" to "margin",
                        "Rotación" to "turnover",
                        "Seguridad" to "safety",
                        "Capital" to "capital",
                        "Calidad" to "quality",
                    )
                    .map { it.first to components.num(it.second) },
            ) {
                it.toString()
            }
            PairLine("Oferta competidora", v.str("supply"))
            PairLine("Liquidez", components.str("turnover"))
            PairLine("Evidencia", v.str("classification"))
            v.tags("invalidation").forEach { Text("Revisar · $it") }
            v.tags("missing").forEach { Text("Sin confirmar · $it") }
            Metrics(r, d.board)
            val targets = v.optJSONArray("targets")
            listOf("Rápida", "Equilibrada", "Mayor margen").forEachIndexed { n, label ->
                PairLine(label, euro(targets?.opt(n) as? Number))
            }
            mapOf(
                    "shipping" to "Envío",
                    "selling" to "Venta",
                    "repair" to "Reparación",
                    "protection" to "Protección",
                    "other" to "Otros",
                )
                .forEach { (k, l) -> PairLine(l, d.board.obj("settings").money(k)) }
            Evidence(d, id)
            val uri = LocalUriHandler.current
            if (!d.demo && safeLink(i.str("url")))
                OutlinedButton({
                    runCatching { uri.openUri(i.str("url")) }
                        .onFailure { d.vm.notice("No se pudo abrir el anuncio.") }
                }) {
                    Text("Abrir anuncio original")
                }
            if (!d.demo && !v.isNull("prediction") && !v.flag("owned")) {
                var reason by remember { mutableStateOf("") }
                val discard = v.str("decision") != "discard"
                Field("Motivo de revisión", reason) { reason = it }
                OutlinedButton(
                    {
                        d.send(
                            "decisions",
                            json(
                                "request" to UUID.randomUUID().toString(),
                                "prediction" to v.num("prediction"),
                                "previous" to v.num("previous_review"),
                                "reason" to reason,
                                "kind" to if (discard) "discard" else "reopen",
                            ),
                            "POST",
                        )
                    },
                    enabled = d.canWrite && reason.trim().length >= 3,
                ) {
                    Text(if (discard) "Descartar" else "Reabrir")
                }
            }
            if (!v.flag("owned"))
                OutlinedButton({
                    s.trade =
                        TradeDraft("buy", id, i.str("title"), i.num("price"), v.num("prediction"))
                    d.go(HISTORY)
                }) {
                    Text("Registrar compra")
                }
            Button({
                s.simulation = r
                d.go(LAB)
            }) {
                Text("Simular rentabilidad")
            }
        }
    }
}

@Composable
private fun Evidence(d: Desk, id: String) {
    var history by remember(id) { mutableStateOf(d.sample.obj("history").rows(id)) }
    var sales by remember(id) { mutableStateOf(d.sample.obj("sales").rows(id)) }
    LaunchedEffect(id, d.online) {
        if (d.online && key(id))
            try {
                d.vm
                    .read(d.data.session!!.id) {
                        JSONArray(exchange("history/$id")).objects() to
                            JSONArray(exchange("sales/$id")).objects()
                    }
                    .let {
                        history = it.first
                        sales = it.second
                    }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                d.vm.notice(failureReason(e))
            }
    }
    Chart(
        "Historial de precios",
        history.reversed().map { dateLabel(it.str("observed")) to it.num("price") },
    )
    Text("Ventas comparables · " + sales.size)
    sales.take(10).forEach {
        PairLine(dateLabel(it.str("sold_at")), it.money("amount") + " · " + it.str("origin"))
    }
}
