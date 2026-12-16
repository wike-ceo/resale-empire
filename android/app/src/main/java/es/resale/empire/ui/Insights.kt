package es.resale.empire.ui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import es.resale.empire.data.*
import es.resale.empire.domain.*
import es.resale.empire.domain.Page.*
import es.resale.empire.security.WindowPolicy
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONArray

private fun Obj.opportunityCount() =
    if (num("opportunities") == 1L) "1 oportunidad" else str("opportunities") + " oportunidades"

internal fun LazyListScope.insights(d: Desk, page: Page) {
    val b = d.board
    val a = b.obj("analytics")
    when (page) {
        MARKETS -> {
            item {
                Panel("Cobertura comercial") {
                    Text(a.str("coverage"))
                    Text(dateLabel(a.str("as_of")))
                    Expand("Márgenes y tendencias", d.advanced) {
                        Chart(
                            "Margen medio estimado",
                            a.rows("markets").map { it.str("category") to it.num("avg_net_margin") },
                        )
                        if (a.rows("trends").isEmpty())
                            Text("Sin historial suficiente para determinar tendencias.")
                        a.rows("trends").forEach {
                            PairLine(it.str("name"), pct(it.opt("price_change")))
                        }
                    }
                }
            }
            items(a.rows("markets")) { m ->
                Panel(m.str("category")) {
                    Text(m.str("origin") + " · " + m.opportunityCount())
                    PairLine("Comparables", m.str("comparables"))
                    PairLine("Demanda observada", m.str("observed_demand"))
                    Expand(initially = d.advanced) {
                        PairLine("Competencia activa", m.str("active_competition"))
                        PairLine("Capital medio", m.money("avg_capital_required"))
                        PairLine("Cobertura de calidad", pct(m.opt("data_quality_coverage"), true))
                    }
                    PairLine("Riesgo", pct(m.opt("risk_ratio"), true))
                    Button({
                        d.state.search = Search(fields = mapOf("category" to m.str("category")))
                        d.state.detail = null
                        d.go(OFFERS)
                    }) {
                        Text("Explorar categoría")
                    }
                }
            }
            items(b.rows("discovery")) { r ->
                Panel(r.obj("search").str("query")) {
                    Text(r.str("origin") + " · " + r.str("coverage"))
                    PairLine("Ventas", r.str("sales"))
                    PairLine("Liquidez", r.str("liquidity"))
                    PairLine("Margen estimado", r.money("margin"))
                }
            }
        }
        DEMAND -> {
            item {
                Panel("Actividad por categoría") {
                    a.rows("markets").take(3).forEach { m ->
                        PairLine(m.str("category"), m.opportunityCount())
                    }
                    Expand("Cómo interpretar los datos") {
                        Hint("Rentabilidad · beneficio en relación con el coste de la inversión.")
                        Hint(
                            "Rotación · rapidez con la que se venden los productos. La liquidez indica la facilidad para convertirlos en dinero."
                        )
                        Hint(
                            "Probabilidad de venta · estimación para el plazo indicado. La confianza depende de la evidencia disponible."
                        )
                        Hint(
                            "Incertidumbre · un intervalo amplio indica que el resultado es menos preciso."
                        )
                        Hint(
                            "Capital inmovilizado · dinero invertido en productos que aún no se han vendido."
                        )
                    }
                    Expand("Distribución recomendada", d.advanced) {
                        Text(a.str("coverage") + " · Estimaciones, sin garantía de venta")
                        Plans(a.obj("portfolios"))
                    }
                    OutlinedButton({ d.go(LAB) }) { Text("Probar otro presupuesto") }
                }
            }
            if (a.rows("outlook").isEmpty()) item { Empty() }
            items(a.rows("outlook")) { o ->
                Panel(o.str("name")) {
                    Text(o.str("category") + " · " + o.str("origin"))
                    PairLine("Ventas observadas", o.str("sales"))
                    PairLine("Rotación", pct(o.opt("turnover"), true))

                    if (!o.obj("horizons").isNull("30"))
                        PairLine(
                            "Venta estimada en 30 días",
                            pct(o.obj("horizons").obj("30").opt("probability"), true),
                        )
                    Expand(initially = d.advanced) {
                        PairLine("Saturación", o.str("saturation").replace('.', ','))
                        val ask = o.optJSONArray("ask")
                        PairLine(
                            "Precios anunciados",
                            if (ask == null) "Sin datos"
                            else
                                (0 until ask.length()).joinToString(" · ") {
                                    euro(ask.opt(it) as? Number)
                                },
                        )
                        val h = o.obj("horizons")
                        val days =
                            listOf("1", "3", "7", "14", "30", "60", "90").filter { h.has(it) }
                        Chart(
                            "Venta estimada por horizonte",
                            days.map { "$it días" to (h.obj(it).opt("probability") as? Number) },
                        ) {
                            pct(it, true)
                        }
                        days
                            .filter { !h.isNull(it) }
                            .forEach { PairLine("$it días", h.obj(it).band()) }
                    }
                    d.board
                        .rows("rows")
                        .find { it.idKey == o.str("id") }
                        ?.let { row ->
                            Text(
                                row.valuesOfOffer
                                    .obj("forecast")
                                    .str("reason", "Intervalos según evidencia disponible")
                            )
                            OutlinedButton({
                                d.state.detail = row
                                d.go(OFFERS)
                            }) {
                                Text("Ver ficha")
                            }
                        }
                }
            }
        }
        LEARNING -> {
            val p = b.obj("performance")
            val groups = p.rows("groups")
            item {
                Panel("Resultados realizados") {
                    PairLine("Cierres", p.str("closed"))
                    PairLine("Beneficio", p.money("profit"))
                    PairLine("Rentabilidad", pct(p.opt("roi")))
                    Expand("Resultados por grupo y precisión", d.advanced) {
                        PairLine("Error absoluto medio", p.money("mae"))
                        PairLine("Modelo activo", b.obj("models").str("active"))
                        Text(
                            p.str(
                                "selection_warning",
                                "Las ventas cerradas pueden no representar toda la cartera.",
                            )
                        )
                        Chart(
                            "Beneficio por categoría",
                            groups
                                .filter { it.str("dimension") == "categoría" }
                                .map { it.str("key") to it.num("profit") },
                        )
                        Chart(
                            "Rentabilidad por grupo",
                            groups.map { it.str("key") to (it.opt("roi") as? Number) },
                        ) {
                            pct(it)
                        }
                    }
                }
            }
            items(groups) { g ->
                Panel(g.str("dimension") + " · " + g.str("key")) {
                    Text(g.str("origin") + " · " + g.str("closed") + " cierres")
                    PairLine("Beneficio", g.money("profit"))
                    PairLine("Plazo medio (días)", g.str("days"))
                    PairLine("Rentabilidad", pct(g.opt("roi")))
                }
            }
        }
        LAB -> item { Simulator(d) }
        INBOX -> item { Inbox(d) }
        SYSTEM -> {
            item { Monitor(d) }
            items(b.rows("watches")) { w ->
                val q = w.obj("query")
                Panel(q.str("query", q.str("category"))) {
                    Text(q.str("category") + " · " + q.str("platform").replace("all", "Todas"))
                    PairLine("Resultados", w.str("matches"))
                    PairLine("Última consulta", dateLabel(w.obj("last").str("stamp")))
                }
            }
        }
        SETTINGS -> item { Preferences(d) }
        else -> Unit
    }
}

@Composable
private fun Plans(plans: Obj) {
    if (plans.length() == 0) Empty()
    plans.keys().forEach { origin ->
        val p = plans.obj(origin)
        Text(origin, style = MaterialTheme.typography.titleMedium)
        PairLine("Presupuesto", p.money("available"))
        PairLine("Inversión sugerida", p.money("cost"))
        PairLine("Saldo restante", p.money("remaining"))
        PairLine("Riesgo ponderado", p.money("risk_amount"))
        PairLine("Sin evidencia", p.str("unsupported"))
        val picks = p.rows("picks").ifEmpty { p.rows("composition") }
        if (picks.isEmpty()) Text("Sin selección compatible con las restricciones y la evidencia.")
        picks.forEach { x ->
            HorizontalDivider()
            Text(x.str("title") + " · " + x.str("category"))
            PairLine("Inversión", x.money("cost"))
            PairLine("Beneficio esperado", x.money("expected"))
            PairLine("Venta a 30 días", x.obj("probability").band())
            PairLine("Plazo estimado", x.str("days"))
        }
    }
}

@Composable
private fun Simulator(d: Desk) {
    val seed = d.state.simulation
    val cfg = d.board.obj("settings")
    val inputs =
        remember(seed) {
            mutableStateListOf(
                inputMoney(seed?.product?.num("price")),
                inputMoney(cfg.num("shipping") ?: 0),
                inputMoney(cfg.num("repair") ?: 0),
                inputMoney(cfg.num("selling") ?: 0),
                inputMoney((cfg.num("other") ?: 0) + (cfg.num("protection") ?: 0)),
                inputMoney(seed?.valuesOfOffer?.num("estimate")),
            )
        }
    Column(verticalArrangement = gap) {
        Panel("Simulación local · sin movimientos") {
            if (seed != null) Text(seed.product.str("title"))
            Field("Compra €", inputs[0]) { inputs[0] = it }
            Field("Reventa €", inputs[5]) { inputs[5] = it }
            Expand("Gastos incluidos", d.advanced) {
                listOf("Envío", "Reparación", "Comisiones", "Otros y protección").forEachIndexed {
                    i,
                    label ->
                    Field("$label €", inputs[i + 1]) { inputs[i + 1] = it }
                }
            }
            seed?.valuesOfOffer?.optJSONArray("targets")?.let { targets ->
                Strip {
                    listOf("Rápida", "Equilibrada", "Mayor margen").forEachIndexed { i, l ->
                        if (!targets.isNull(i))
                            OutlinedButton({ inputs[5] = inputMoney(targets.optLong(i)) }) {
                                Text(l)
                            }
                    }
                }
            }
            val values = inputs.mapNotNull(::cents)
            if (values.size == 6) {
                val h = Hypothesis(values[0], values[1], values[2], values[3], values[4], values[5])
                PairLine("Inversión total", euro(h.cost))
                PairLine("Equilibrio", euro(h.cost))
                PairLine("Beneficio neto estimado", euro(h.profit))
                PairLine("Rentabilidad", pct(h.roi))
            } else Text("Introduce importes en euros con un máximo de dos decimales.")
        }
        Panel("Escenarios de capital") {
            var amount by remember { mutableStateOf("") }
            var results by remember { mutableStateOf(d.sample.rows("plans")) }
            val scope = rememberCoroutineScope()
            var loading by remember { mutableStateOf(false) }
            if (!d.demo) {
                Field("Presupuesto hipotético €", amount) { amount = it }
                Button(
                    {
                        scope.launch {
                            loading = true
                            try {
                                results =
                                    d.vm.read(d.data.session!!.id) {
                                        JSONArray(
                                                exchange(
                                                    "capital",
                                                    "POST",
                                                    json("amount" to cents(amount)),
                                                )
                                            )
                                            .objects()
                                    }
                            } catch (e: CancellationException) {
                                throw e
                            } catch (e: Exception) {
                                d.vm.notice(failureReason(e))
                            } finally {
                                loading = false
                            }
                        }
                    },
                    enabled = d.online && !loading && cents(amount) != null,
                ) {
                    Text("Evaluar con el servidor")
                }
                if (loading) LinearProgressIndicator(full)
            }
            if (results.isNotEmpty()) {
                var index by remember(results) { mutableIntStateOf(0) }
                val labels = results.map { it.money("cash") }
                Choices(labels, labels[index]) { index = labels.indexOf(it) }
                Plans(results[index].obj("portfolios"))
            }
        }
    }
}

@Composable
private fun Inbox(d: Desk) {
    var term by d.state.inboxQuery
    var unread by d.state.unreadOnly
    var kind by d.state.inboxKind
    var before by remember(term, unread, kind) { mutableStateOf<Long?>(null) }
    var msg by
        remember(before, term, unread, kind, d.data.updated, d.online) {
            mutableStateOf<Obj?>(null)
        }
    LaunchedEffect(before, term, unread, kind, d.data.updated, d.online) {
        if (d.online)
            try {
                kotlinx.coroutines.delay(300)
                msg =
                    d.vm.read(d.data.session!!.id) {
                        post(
                            "inbox",
                            json(
                                "before" to before,
                                "text" to term,
                                "unread" to unread,
                                "kind" to kind,
                            ),
                        )
                    }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                d.vm.notice(failureReason(e))
            }
    }
    val rows =
        if (d.demo) d.sample.obj("feed").rows("items") else msg?.rows("items") ?: d.data.notices
    fun seen(row: Obj) = if (d.demo) d.state.seen[row.num("id")] ?: false else row.num("seen") == 1L
    val filtered =
        if (msg != null) rows
        else
            rows.filter {
                (kind.isEmpty() || it.str("kind") == kind) &&
                    (!unread || !seen(it)) &&
                    (it.obj("body").str("product") + it.obj("body").str("reason")).contains(
                        term,
                        true,
                    )
            }
    Column(verticalArrangement = gap) {
        val kinds =
            mapOf("" to "Todos") +
                es.resale.empire.alerts.AlertPrefs.kinds.filterKeys { it != "system" }
        Hint(
            if (d.demo) "Ejemplos locales"
            else if (d.online && msg != null) "Sincronizado · " + stamp(d.data.updated)
            else "Historial local · " + stamp(d.data.updated)
        )
        TextButton({ d.go(SETTINGS) }) { Text("Preferencias de notificación") }
        Choices(kinds.values.toList(), kinds.getValue(kind)) { label ->
            kind = kinds.entries.first { it.value == label }.key
        }
        Field("Buscar aviso", term) { term = it }
        FilterChip(
            unread,
            { unread = !unread },
            { Text("Solo sin leer") },
            enabled = d.demo || d.online,
        )
        if (filtered.isEmpty()) Empty()
        filtered.forEach { r ->
            val b = r.obj("body")
            Panel(r.str("label") + " · " + b.str("product")) {
                Text(stamp(((r.opt("stamp") as? Number)?.toDouble()?.times(1000))?.toLong() ?: 0))
                PairLine("Precio", b.money("price"))
                if (!b.isNull("previous_price")) PairLine("Anterior", b.money("previous_price"))
                Text(b.str("reason", "Sin descripción adicional"))
                if (d.demo || msg != null)
                    TextButton(
                        {
                            if (d.demo) d.state.seen[r.integer("id")] = !seen(r)
                            else d.send("read", json("event" to r.num("id"), "read" to !seen(r)))
                        },
                        enabled = d.demo || d.canWrite,
                    ) {
                        Text(if (seen(r)) "Marcar sin leer" else "Marcar leído")
                    }
                d.board
                    .rows("rows")
                    .find { it.idKey == r.str("item") }
                    ?.let { row ->
                        OutlinedButton({
                            d.state.detail = row
                            d.go(OFFERS)
                        }) {
                            Text("Ver producto")
                        }
                    }
            }
        }
        Strip {
            if (before != null) TextButton({ before = null }) { Text("Más recientes") }
            if (msg?.flag("more") == true)
                TextButton({ before = rows.lastOrNull()?.num("id") }) { Text("Anteriores") }
        }
    }
}

@Composable
private fun Monitor(d: Desk) {
    val b = d.board
    val service = b.obj("service")
    val running = b.obj("health").flag("running")
    Panel("Monitor de fuentes") {
        Text(if (d.demo) "Muestra sintética" else if (running) "Iniciado" else "Pausado")
        PairLine("Fallos", service.str("failures"))
        PairLine("Último éxito", dateLabel(service.str("last_success")))
        if (service.flag("worker_stale")) Text("Sin señal reciente del monitor")
        Text(b.obj("analytics").str("coverage"))
        val sources = b.rows("connectors")
        if (sources.isEmpty()) Text("Sin estado de conectores disponible.")
        sources.forEach { source ->
            HorizontalDivider()
            PairLine(
                source.str("name"),
                when {
                    !source.isNull("error") && source.str("error", "").isNotBlank() ->
                        "Error de consulta"
                    source.flag("cooling") -> "En espera"
                    source.flag("inactive") -> "Inactivo"
                    else -> "Consultado"
                },
            )
            PairLine("Última consulta", dateLabel(source.str("stamp")))
            PairLine("Elementos", source.str("items"))
            if (source.flag("partial")) Text("Cobertura parcial")
        }
        if (!d.demo) {
            var action by remember(running) { mutableStateOf("") }
            Strip {
                Button({ action = if (running) "stop" else "start" }, enabled = d.canWrite) {
                    Text(if (running) "Pausar" else "Iniciar")
                }
                OutlinedButton({ action = "scan" }, enabled = d.canWrite) {
                    Text("Consultar ahora")
                }
            }
            if (action != "")
                AlertDialog(
                    { action = "" },
                    properties = WindowPolicy.dialog(d.demo),
                    title = { Text("¿Cambiar el monitor?") },
                    text = {
                        Text(
                            "Puede realizar consultas a las fuentes configuradas según los límites del servidor."
                        )
                    },
                    confirmButton = {
                        Button(
                            {
                                d.send(action, null, "POST")
                                action = ""
                            },
                            enabled = d.canWrite,
                        ) {
                            Text("Confirmar")
                        }
                    },
                    dismissButton = { TextButton({ action = "" }) { Text("Cancelar") } },
                )
        }
    }
}

@Composable
private fun Preferences(d: Desk) {
    val base = d.state.demoSettings ?: d.board.obj("settings")
    val digest = d.board.str("settings_digest", "")
    val fields =
        mapOf(
            "minimum" to "Mínimo",
            "maximum" to "Máximo",
            "budget" to "Presupuesto",
            "reserve" to "Reserva",
            "min_profit" to "Beneficio mínimo",
            "shipping" to "Envío",
            "selling" to "Costes de venta",
            "repair" to "Reparación",
        )
    val alerts =
        mapOf(
            "notifications" to "Envío externo del servidor",
            "alert_new" to "Novedades",
            "alert_price" to "Cambios de precio",
            "alert_favorite" to "Favoritos",
            "alert_inventory" to "Inventario",
            "alert_market" to "Mercados",
        )
    val edits = remember(digest, base.toString()) { mutableStateMapOf<String, String>() }
    val toggles = remember(digest, base.toString()) { mutableStateMapOf<String, Boolean>() }
    var category by remember { mutableStateOf("") }
    var limit by remember(category) { mutableStateOf("") }
    var roi by remember(digest) { mutableStateOf(inputMoney(base.num("min_roi_bps"))) }
    var change by remember(digest) { mutableStateOf(base.str("price_change_pct", "1")) }
    var categories by
        remember(digest) { mutableStateOf(base.tags("categories").joinToString(", ")) }
    Panel("Preferencias comerciales") {
        if (d.demo) Text("Ensayo temporal. Los ejemplos no se recalculan.")
        Field("Precio mínimo €", edits["minimum"] ?: inputMoney(base.num("minimum"))) {
            edits["minimum"] = it
        }
        Expand("Presupuesto, límites y gastos", d.advanced) {
            fields
                .filterKeys { it != "minimum" }
                .forEach { (k, l) ->
                    Field("$l €", edits[k] ?: inputMoney(base.num(k))) { edits[k] = it }
                }
            val limits = base.obj("category_limits")
            limits.keys().forEach { PairLine(it, limits.obj(it).money("budget")) }
            Field("Categoría para límite específico", category) { category = it }
            if (category.isNotBlank()) Field("Presupuesto de categoría €", limit) { limit = it }
        }
        Expand("Preferencias de avisos", d.advanced) {
            Hint(
                "Estos criterios afectan al servidor y a todas las búsquedas. Los filtros del teléfono solo cambian los avisos locales."
            )
            Field("Rentabilidad mínima %", roi) { roi = it }
            Field("Cambio de precio mínimo %", change) { change = it }
            Field("Categorías separadas por comas", categories) { categories = it }
            alerts.forEach { (k, l) ->
                if (base.opt(k) is Boolean)
                    Row(full, verticalAlignment = Alignment.CenterVertically) {
                        Text(l, Modifier.weight(1f))
                        Switch(toggles[k] ?: base.flag(k), { toggles[k] = it })
                    }
            }
        }
        val valid =
            (cents(roi) ?: -1) in 0L..1000000L &&
                (change.toIntOrNull() ?: 0) in 1..100 &&
                edits.values.all { cents(it) != null } &&
                (category.isBlank() || cents(limit) != null)
        if (!valid) Text("Revisa los importes.")
        Button(
            {
                val cfg = base.copyJson()
                cfg.put("min_roi_bps", cents(roi)).put("price_change_pct", change.toInt())
                if (categories != base.tags("categories").joinToString(", "))
                    cfg.put(
                        "categories",
                        JSONArray(
                            categories.split(',').map { it.trim() }.filter { it.isNotBlank() }
                        ),
                    )
                edits.forEach { (k, v) -> cfg.put(k, cents(v)) }
                toggles.forEach { (k, v) -> cfg.put(k, v) }
                if (category.isNotBlank()) {
                    val key = category.trim()
                    val categoryLimits = cfg.obj("category_limits")
                    categoryLimits.put(key, categoryLimits.obj(key).put("budget", cents(limit)))
                    cfg.put("category_limits", categoryLimits)
                }
                if (d.demo) d.state.demoSettings = cfg
                else d.send("settings", cfg, query = mapOf("expected" to digest))
            },
            enabled = valid && (d.demo || (d.canWrite && digest.length == 64)),
        ) {
            Text(if (d.demo) "Probar ajustes" else "Guardar preferencias")
        }
    }
}
