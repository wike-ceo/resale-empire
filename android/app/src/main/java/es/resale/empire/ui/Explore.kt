package es.resale.empire.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import es.resale.empire.data.*
import es.resale.empire.domain.*
import es.resale.empire.domain.Page.*
import java.util.UUID
import kotlin.math.roundToInt
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import org.json.JSONArray

internal class Explorer {
    val journalKind = mutableStateOf("")
    val journalQuery = mutableStateOf("")
    var stockPage by mutableIntStateOf(1)
    val openUnits = mutableStateMapOf<String, Boolean>()
    val stockQuery = mutableStateOf("")
    val stockMode = mutableStateOf("Todas")
    val inboxKind = mutableStateOf("")
    val inboxQuery = mutableStateOf("")
    val unreadOnly = mutableStateOf(false)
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
    val valid =
        points.mapNotNull { (k, v) -> v?.takeIf { it.toDouble().isFinite() }?.let { k to it } }
    if (valid.isEmpty()) {
        Hint("$title · sin muestra suficiente")
        return
    }
    Text(title, style = MaterialTheme.typography.titleMedium)
    var index by remember(valid) { mutableIntStateOf(valid.lastIndex) }
    val current = valid[index]
    val value = current.first + " · " + format(current.second)
    Text(value, color = ink.primary, style = MaterialTheme.typography.titleMedium)
    if (valid.size == 1) return
    val high = valid.maxOf { it.second.toDouble() }.coerceAtLeast(0.0)
    val low = valid.minOf { it.second.toDouble() }.coerceAtMost(0.0)
    if (high == low) {
        Hint("Sin variación en la muestra")
        return
    }
    val c = ink
    Canvas(
        full.height(96.dp).semantics {
            contentDescription = "$title. Escala de " + format(low) + " a " + format(high)
        }
    ) {
        val width = size.width / valid.size
        val scale = size.height / (high - low)
        val base = (high * scale).toFloat()
        drawLine(c.outline, Offset(0f, base), Offset(size.width, base), 1.dp.toPx())
        valid.forEachIndexed { i, (_, n) ->
            val height = (n.toDouble() * scale).toFloat()
            val color = if (height < 0) c.error else c.primary
            val bar = (width * .72f).coerceAtMost(42.dp.toPx())
            drawRoundRect(
                color.copy(alpha = if (i == index) 1f else .42f),
                Offset(width * (i + .5f) - bar / 2, base - height.coerceAtLeast(0f)),
                Size(bar, kotlin.math.abs(height)),
                CornerRadius(3.dp.toPx()),
            )
        }
    }
    Row(full, horizontalArrangement = Arrangement.SpaceBetween) {
        Text(valid.first().first, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
        Text(
            valid.last().first,
            Modifier.weight(1f),
            textAlign = androidx.compose.ui.text.style.TextAlign.End,
            style = MaterialTheme.typography.bodySmall,
        )
    }
    Slider(
        index.toFloat(),
        { index = it.roundToInt().coerceIn(valid.indices) },
        modifier =
            full.semantics {
                contentDescription = title
                stateDescription = value
            },
        valueRange = 0f..valid.lastIndex.toFloat(),
        steps = valid.size - 2,
    )
}

@Composable
private fun Balance(d: Desk) {
    val c = d.board.obj("capital")
    val rows = d.board.rows("journal")
    val mint = Color(0xFF76F4CC)
    Surface(
        full,
        shape = RoundedCornerShape(24.dp),
        color = Color(0xFF0D3536),
        contentColor = Color.White,
    ) {
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(if (d.observing) "Presupuesto de prueba" else "Capital disponible", style = MaterialTheme.typography.bodyMedium)
            Text(c.money("available"), style = MaterialTheme.typography.headlineLarge)
            val profit = c.num("profit")
            Text(
                "Beneficio realizado  " + euro(profit),
                color = if ((profit ?: 0) < 0) Color(0xFFFFBFAE) else mint,
                style = MaterialTheme.typography.titleMedium,
            )
            val cash = rows.reversed().mapNotNull { it.num("available") }
            if (cash.size > 1) {
                Spacer(Modifier.height(6.dp))
                val label =
                    "Saldo · " +
                        euro(cash.first()) +
                        " → " +
                        euro(cash.last()) +
                        " · " +
                        cash.size +
                        " movimientos"
                val min = cash.min()
                val max = cash.max()
                Canvas(full.height(44.dp).semantics { contentDescription = label }) {
                    fun point(i: Int) =
                        Offset(
                            size.width * i / cash.lastIndex,
                            if (max == min) size.height / 2
                            else size.height * (1f - (cash[i] - min).toFloat() / (max - min)),
                        )
                    for (i in 1..cash.lastIndex) drawLine(
                        mint,
                        point(i - 1),
                        point(i),
                        2.dp.toPx(),
                        StrokeCap.Round,
                    )
                    drawCircle(mint, 4.dp.toPx(), point(cash.lastIndex))
                }
                Text(label, style = MaterialTheme.typography.bodySmall)
            } else Text("Falta historial para mostrar la evolución.")
        }
    }
}

@Composable
private fun HomeSummary(d: Desk) {
    val b = d.board
    val c = b.obj("capital")
    val p = b.obj("performance")
    Panel("Balance comercial") {
        PairLine("Dinero utilizable", b.obj("limits").money("spendable"))
        PairLine("Invertido en productos", c.money("invested"))
        PairLine("Pendientes de vender", c.str("open"))
        PairLine("Ganancia posible del inventario", p.money("potential"))
        Hint("La ganancia posible es una estimación. Solo cuenta como realizada al vender.")
        if (!b.obj("health").isNull("error")) Hint("Revisa la conexión y las fuentes en Sistema.")
        Expand("Desglose del capital", d.advanced) {
            PairLine("Inicial", c.money("initial"))

            PairLine("Inventario estimado", p.money("market_value"))

            PairLine("Rentabilidad", pct(p.opt("roi")))
            Hint("La rentabilidad relaciona el beneficio con el coste de la inversión.")
        }
        Strip {
            listOf(MONEY, STOCK, HISTORY, LAB).forEach {
                TextButton({ d.go(it) }) { Text(it.label) }
            }
        }
    }
}

@Composable
private fun Highlights(d: Desk) {
    val b = d.board
    val picks =
        b.obj("summary")
            .rows("best")
            .mapNotNull { best -> b.rows("rows").find { it.idKey == best.str("id") } }
            .ifEmpty { b.rows("rows") }
            .filter { it.valuesOfOffer.flag("opportunity") && !it.valuesOfOffer.isNull("margin") }
            .take(3)

    Column(verticalArrangement = gap) {
        Row(full, verticalAlignment = Alignment.CenterVertically) {
            Text("Para revisar", Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
            TextButton({ d.go(OFFERS) }) { Text("Ver todas") }
        }
        if (picks.isEmpty())
            Hint("No hay oportunidades destacadas con un margen estimado en esta muestra.")
        picks.forEach { row ->
            val v = row.valuesOfOffer
            Surface(
                onClick = {
                    d.state.detail = row
                    d.state.compare = false
                    d.go(OFFERS)
                },
                modifier = full,
                shape = RoundedCornerShape(18.dp),
                color = ink.surface,
            ) {
                Row(
                    Modifier.padding(14.dp),
                    horizontalArrangement = gap,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    ProductArt(
                        d,
                        row.idKey,
                        row.product.str("title"),
                        row.product.str("image_url"),
                        Modifier.size(64.dp),
                    )
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(row.product.str("title"), style = MaterialTheme.typography.titleMedium)
                        Text(
                            "Compra " +
                                row.product.money("price") +
                                "  ·  Confianza " +
                                v.str("confidence"),
                            style = MaterialTheme.typography.bodySmall,
                            color = ink.onSurfaceVariant,
                        )
                        Text(
                            "Beneficio est. " + v.money("margin"),
                            style = MaterialTheme.typography.titleMedium,
                            color = if ((v.num("margin") ?: 0) < 0) ink.error else ink.primary,
                        )
                    }
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, "Analizar oportunidad")
                }
            }
        }
    }
}

internal fun LazyListScope.home(d: Desk, wide: Boolean) {
    val b = d.board
    if (wide)
        item {
            Row(full, horizontalArrangement = gap) {
                Column(Modifier.weight(1f), verticalArrangement = gap) {
                    Balance(d)
                    if (d.demo && !d.ui.guideDismissed) DemoGuide(d, true)
                    HomeSummary(d)
                }
                Column(Modifier.weight(1f)) { Highlights(d) }
            }
        }
    else {
        item { Balance(d) }
        if (d.demo && !d.ui.guideDismissed) item { DemoGuide(d, true) }
        item { Highlights(d) }
        item { HomeSummary(d) }
    }
    item {
        Panel("Actividad") {
            PairLine("Oportunidades", b.obj("summary").str("opportunities"))
            PairLine("En cartera", b.obj("capital").str("open"))
            PairLine("Avisos sin leer", b.obj("summary").str("unread"))
            b.rows("alerts").take(2).forEach { PairLine(it.str("title"), it.money("price")) }
            TextButton({ d.go(INBOX) }) { Text("Consultar avisos") }
            Expand("Últimos movimientos", d.advanced) {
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

    // A synchronized dashboard already contains the first score-ordered page.
    if (d.online && q == Search() && d.board.has("total"))
        return Results(q, stars, d.board.rows("rows"), d.board.num("total"), "", false)
    var remote by remember(q, d.online, d.data.updated) { mutableStateOf<Obj?>(null) }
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
                            Column(Modifier.width(270.dp)) { Metrics(row, d.board, d.advanced) }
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
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Field("Buscar producto o modelo", q.text) {
                        s.search = q.copy(text = it, page = 1)
                    }
                    Strip {
                        TabPill("En presupuesto", q.fields["affordable"] == "true") {
                            s.search =
                                q.copy(
                                    page = 1,
                                    fields =
                                        q.fields +
                                            ("affordable" to
                                                (q.fields["affordable"] != "true").toString()),
                                )
                        }
                        TabPill("Más beneficio", q.order == "margin") {
                            s.search =
                                q.copy(
                                    page = 1,
                                    order = if (q.order == "margin") "score" else "margin",
                                )
                        }
                        TabPill("Recientes", q.order == "new") {
                            s.search =
                                q.copy(page = 1, order = if (q.order == "new") "score" else "new")
                        }
                    }
                    var show by remember { mutableStateOf(false) }
                    Strip {
                        TextButton({ show = !show }) {
                            Text("Filtros y orden · " + orders[q.order])
                        }
                        TextButton({ d.vm.compact(!d.ui.compact) }) {
                            Text(if (d.ui.compact) "Vista normal" else "Compacta")
                        }
                    }
                    if (show) {
                        Hint(
                            "Precio mínimo configurado · " + d.board.obj("limits").money("minimum")
                        )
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
private fun Metrics(row: Obj, b: Obj, advanced: Boolean) {
    val v = row.valuesOfOffer
    Panel(row.product.str("title")) {
        PairLine("Inversión", v.money("cost"))
        PairLine("Beneficio estimado", v.money("margin"))
        PairLine("Rentabilidad", pct(v.opt("roi")))
        PairLine("Confianza", v.str("confidence"))
        PairLine("Plazo medio (días)", v.str("days_mean").replace('.', ','))
        PairLine(
            "Venta estimada · 30 días",
            pct(v.obj("forecast").obj("horizons").obj("30").opt("probability"), true),
        )
        PairLine("Riesgos", v.tags("risk").joinToString().ifBlank { "Sin indicios registrados" })
        Expand("Costes y evidencia", advanced) {
            PairLine("Saldo disponible", b.obj("capital").money("available"))
            PairLine("Peso en caja", pct(v.obj("exposure").opt("cash_fraction"), true))
            PairLine("Costes previstos", b.obj("limits").money("fees"))
            PairLine("Deducciones", v.money("deductions"))

            PairLine("Ventas · 30 días", v.obj("demand").obj("sales").str("30"))
            PairLine("Rotación", pct(v.obj("demand").opt("turnover"), true))
            PairLine("Venta · 30 días", v.obj("forecast").obj("horizons").obj("30").band())
        }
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
    val compact = d.ui.compact && !detail
    Surface(full, shape = RoundedCornerShape(20.dp), color = ink.surface) {
        Column(
            Modifier.padding(if (compact) 12.dp else 16.dp),
            verticalArrangement = Arrangement.spacedBy(if (compact) 5.dp else 10.dp),
        ) {
            Row(full, horizontalArrangement = gap, verticalAlignment = Alignment.CenterVertically) {
                if (!compact && (d.demo || !detail))
                    ProductArt(
                        d,
                        id,
                        i.str("title"),
                        photos.firstOrNull().orEmpty(),
                        Modifier.size(if (detail) 88.dp else 64.dp),
                    )
                Column(Modifier.weight(1f)) {
                    Text(
                        i.str("title"),
                        style = MaterialTheme.typography.titleLarge,
                        modifier = Modifier.semantics { heading() },
                    )
                    Text(
                        i.str("platform") + " · " + i.str("category"),
                        style = MaterialTheme.typography.bodySmall,
                        color = ink.onSurfaceVariant,
                    )
                }
            }
            if (!d.demo && photos.isNotEmpty()) {
                if (detail) photos.take(12).forEach { Photo(d, it, i.str("title")) }
                else if (!s.photos && !compact) Photo(d, photos.first(), i.str("title"))
            }
            BoxWithConstraints(full) {
                val largeText =
                    androidx.compose.ui.platform.LocalDensity.current.fontScale > 1.16f ||
                        maxWidth < 310.dp
                if (largeText) {
                    Column(verticalArrangement = gap) {
                        PairLine("Compra", i.money("price"))
                        PairLine("Beneficio estimado", v.money("margin"))
                        PairLine("Rentabilidad", pct(v.opt("roi")))
                    }
                } else {
                    Row(full, horizontalArrangement = gap) {
                        Figure("Compra", i.money("price"), Modifier.weight(1f))
                        Figure(
                            "Beneficio est.",
                            v.money("margin"),
                            Modifier.weight(1.2f),
                            (v.num("margin") ?: 0) > 0,
                        )
                        Figure("Rentabilidad", pct(v.opt("roi")), Modifier.weight(1.1f))
                    }
                }
            }
            Text(
                "Confianza " + v.str("confidence") + (if (detail) " · " + i.str("state") else ""),
                style = MaterialTheme.typography.bodyMedium,
                color = ink.onSurfaceVariant,
            )
            val brief = v.obj("brief")
            if (!d.advanced || detail) {
                if (!brief.isNull("verdict")) Text(brief.str("verdict"), style = MaterialTheme.typography.titleMedium)
                if (!detail) {
                    PairLine("Reventa estimada", v.money("estimate"))
                    Hint(if (v.isNull("days_mean")) "Plazo de venta desconocido" else "Ventas similares en " + v.str("days_mean").replace('.', ',') + " días de media")
                }
                if (!brief.isNull("expenses")) PairLine("Gastos previstos", brief.money("expenses"))
                val gaps = brief.tags("gaps").ifEmpty { v.tags("risk") + v.tags("missing") }
                gaps.take(if (detail) 2 else 1).forEach { Hint(it) }
                if (!compact || detail) Hint(brief.str("check", "Confirma estado, modelo y gastos de envío."))
            }
            if (detail || (d.advanced && !compact)) {
                PairLine("Reventa estimada", v.money("estimate"))
                val forecast = v.obj("forecast")
                PairLine(
                    "Venta en 30 días",
                    pct(forecast.obj("horizons").obj("30").opt("probability"), true),
                )
                PairLine("Plazo medio (días)", v.str("days_mean").replace('.', ','))
                if (detail) {
                    val price = i.num("price")
                    val typical = v.num("typical")
                    val evidence = v.num("comparable_count") ?: 0
                    val margin = v.num("margin")
                    Hint(
                        when {
                            margin == null || evidence <= 0 ->
                                "Hay poca evidencia para valorar esta oferta. Revisa el anuncio y los gastos."
                            margin <= 0 ->
                                "Con los costes previstos, la reventa estimada no dejaría beneficio."
                            price != null && typical != null && price < typical ->
                                "El anuncio está por debajo del precio de referencia (${v.money("typical")}). Hay $evidence comparables. Comprueba el estado antes de contar con ese margen."
                            else ->
                                "La estimación deja margen tras los costes previstos. Revisa los comparables y los gastos antes de decidir."
                        }
                    )
                    v.obj("explanation").tags("invalidation_factors").take(2).forEach { Hint(it) }
                }
            }
            if (v.str("price_status") != "confirmado")
                Text("Precio sin confirmar · " + v.str("price_status"), color = ink.error)
            if (!v.flag("in_range") || !v.flag("affordable"))
                Text("Fuera de límites o presupuesto", color = ink.error)
            if (!v.isNull("duplicate")) Text("Posible duplicado")
            v.tags("risk").forEach { Text(it, color = ink.error) }
            Strip {
                if (!detail)
                    Button({ s.detail = r }, contentPadding = PaddingValues(horizontal = 15.dp)) {
                        Text("Detalle")
                    }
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
                Expand(initially = d.advanced) {
                    if (!v.isNull("score"))
                        LinearProgressIndicator(
                            progress = { v.optInt("score").coerceIn(0, 100) / 100f },
                            modifier =
                                full.semantics { contentDescription = "Puntuación comercial" },
                        )
                    PairLine("Ventas en 30 días", v.obj("demand").obj("sales").str("30"))
                    PairLine(
                        "Probabilidad a 30 días",
                        v.obj("forecast").obj("horizons").obj("30").band(),
                    )
                    PairLine("Plazo medio (días)", v.str("days_mean").replace('.', ','))
                    Text(dateLabel(i.str("created")) + " · " + i.str("origin"))
                    Text(i.str("description"))
                    Text(
                        listOf("brand", "model", "variant", "condition", "location")
                            .mapNotNull { i.str(it, "").ifBlank { null } }
                            .joinToString(" · ")
                    )
                    PairLine("Puntuación", v.str("score") + " / 100")
                    Hint("La puntuación sirve para ordenar ofertas. La confianza resume la calidad de las pruebas. Un intervalo amplio indica más incertidumbre sobre la venta.")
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
                    Metrics(r, d.board, true)
                    val targets = v.optJSONArray("targets")
                    listOf("Conservadora · rápida", "Equilibrada", "Optimista · mayor margen")
                        .forEachIndexed { n, label ->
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
                    Hint(v.str("priority_reason", "Sin explicación de prioridad."))
                    Evidence(d, id)
                }
                val uri = LocalUriHandler.current
                if (!d.demo && safeLink(i.str("url")))
                    OutlinedButton({
                        runCatching { uri.openUri(i.str("url")) }
                            .onFailure { d.vm.notice("No se pudo abrir el anuncio.") }
                    }) {
                        Text("Abrir anuncio original")
                    }
                if (!d.demo && !v.isNull("prediction") && !v.flag("owned"))
                    Expand("Revisar oportunidad") {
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
                if (!d.observing && !v.flag("owned"))
                    OutlinedButton({
                        s.trade =
                            TradeDraft(
                                "buy",
                                id,
                                i.str("title"),
                                i.num("price"),
                                v.num("prediction"),
                            )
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
