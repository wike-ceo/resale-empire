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
import kotlinx.coroutines.delay

internal data class TradeDraft(
    val kind: String,
    val id: String = "",
    val title: String = "",
    val amount: Long? = null,
    val prediction: Long? = null,
    val cost: Long? = null,
)

internal fun LazyListScope.finance(d: Desk, page: Page, units: StockBatch) {
    if (page == STOCK) {
        inventory(d, units)
        return
    }
    if (page == MONEY)
        item {
            Panel("Tu dinero") {
                val c = d.board.obj("capital")
                val l = d.board.obj("limits")
                Figure("Disponible", c.money("available"), accent = true)
                PairLine("Invertido", c.money("invested"))
                PairLine("Beneficio conseguido", c.money("profit"))
                PairLine(
                    "Beneficio potencial estimado",
                    d.board.obj("performance").money("potential"),
                )
                Hint(
                    "El capital invertido sigue en productos pendientes de vender. Recuperarlo depende de cada venta."
                )
                Expand("Distribución y límites", d.advanced) {
                    PairLine("Inicial", c.money("initial"))
                    PairLine("Recuperado", c.money("recovered"))
                    PairLine("Reserva", d.board.obj("settings").money("reserve"))
                    PairLine("Utilizable", l.money("spendable"))
                    PairLine("Máximo por compra", l.money("maximum"))
                    Chart(
                        "Distribución",
                        listOf("Disponible" to c.num("available"), "Invertido" to c.num("invested")),
                    )
                }
                if (!d.observing) Button({
                    d.state.trade = TradeDraft("adjust")
                    d.go(HISTORY)
                }) {
                    Text("Ajustar capital")
                }
                TextButton({ d.go(SETTINGS) }) { Text("Presupuesto y límites") }
            }
        }
    if (page == HISTORY) item { Trade(d) }
    item { Journal(d, page) }
}

@Composable
private fun Trade(d: Desk) {
    val c = d.board.obj("capital")
    val draft = d.state.trade
    val pending = d.data.pending
    if (d.observing) {
        Panel("Solo observación") {
            Hint("Puedes simular una reventa sin pagar ni cambiar el saldo.")
            Button({ d.go(LAB) }) { Text("Simular rentabilidad") }
        }
        return
    }
    Panel(if (d.demo) "Ensayo sin asiento" else "Registrar movimiento") {
        if (pending != null) {
            val a = pending.obj("action")
            Text("No repitas la operación. Verifica antes el acuse y el diario.")
            PairLine(actions[a.str("kind")] ?: "Pendiente", a.money("amount"))
            Text(a.str("item", "Ajuste") + " · " + pending.str("request_id"))
            var ask by remember(pending) { mutableStateOf(false) }
            OutlinedButton({ ask = true }, enabled = d.online && !d.ui.busy) {
                Text("Revisar reintento")
            }
            if (ask)
                AlertDialog(
                    { ask = false },
                    properties = WindowPolicy.dialog(d.demo),
                    title = { Text("¿Reenviar la misma solicitud?") },
                    text = {
                        Text(
                            "Si aún no se registró, podrá ejecutarse con su revisión original. Se conserva el identificador."
                        )
                    },
                    confirmButton = {
                        Button(
                            {
                                ask = false
                                d.vm.commitMovement(d.data.session!!.id, pending, true)
                            },
                            enabled = d.online && !d.ui.busy,
                        ) {
                            Text("Reenviar")
                        }
                    },
                    dismissButton = { TextButton({ ask = false }) { Text("Cancelar") } },
                )
            return@Panel
        }
        if (draft == null) {
            Text(
                "Inicia una compra desde el detalle de una oportunidad. Para ventas, comisiones y gastos elige una unidad."
            )
            Strip {
                Button({ d.go(OFFERS) }) { Text("Comprar") }
                OutlinedButton({ d.go(STOCK) }) { Text("Ver inventario") }
            }
            return@Panel
        }
        val kind = draft.kind
        val label = actions.getValue(kind)
        Text(label + " · " + draft.title)
        var amount by remember(draft) { mutableStateOf(inputMoney(draft.amount)) }
        var initial by remember(draft) { mutableStateOf(inputMoney(c.num("initial"))) }
        var cash by remember(draft) { mutableStateOf(inputMoney(c.num("available"))) }
        var strategy by remember(draft) { mutableStateOf("rápida") }
        var note by remember(draft) { mutableStateOf("") }
        var review by remember(draft, c.num("revision")) { mutableStateOf<Preview?>(null) }
        when (kind) {
            "adjust" -> {
                Field("Capital inicial €", initial) { initial = it }
                Field("Saldo disponible €", cash) { cash = it }
                Text("El ajuste sustituye los saldos y no genera beneficios.")
            }
            "incident" -> Field("Nota de incidencia", note) { note = it }
            "return" -> Text("Devolución íntegra de venta · " + euro(draft.amount))
            else -> {
                Field(
                    when (kind) {
                        "buy" -> "Precio de compra €"
                        "sell" -> "Importe de la venta €"
                        else -> "Importe €"
                    },
                    amount,
                ) {
                    amount = it
                }
                if (kind == "buy")
                    Choices(listOf("rápida", "equilibrada", "margen"), strategy) { strategy = it }
                if (kind == "buy")
                    Expand("Gastos adicionales previstos", d.advanced) {
                        val settings = d.board.obj("settings")
                        listOf(
                                "shipping" to "Envío",
                                "repair" to "Reparación",
                                "selling" to "Venta",
                                "protection" to "Protección",
                                "other" to "Otros",
                            )
                            .forEach { (key, name) -> PairLine(name, settings.money(key)) }
                        Hint(
                            "Estas estimaciones quedan fuera de la compra. Registra cada gasto real en Inventario antes de cerrar la venta."
                        )
                    }
                if (kind == "sell")
                    Hint("Comprueba que ya has registrado gastos y comisiones en Inventario.")
                if (kind == "expense")
                    Text("Registra comisiones y gastos por separado antes de cerrar la venta.")
            }
        }
        val preview =
            runCatching {
                    val a = json("kind" to kind)
                    when (kind) {
                        "adjust" -> {
                            a.put("initial", requireNotNull(cents(initial)))
                            a.put("available", requireNotNull(cents(cash)))
                        }
                        "incident" -> {
                            require(note.trim().length >= 3)
                            a.put("note", note.trim())
                            a.put("item", draft.id)
                        }
                        else -> {
                            a.put("item", draft.id)
                            a.put("amount", requireNotNull(cents(amount)))
                            if (kind == "buy") {
                                a.put("strategy", strategy)
                                a.put("prediction", draft.prediction)
                            }
                        }
                    }
                    preview(c, a).also { require(it.after in 0..100000000) }
                }
                .getOrNull()
        if (preview == null) Text("Revisa los importes, la nota y el saldo disponible.")
        if (!d.demo && !d.online) Text("Vuelve a sincronizar para registrar el movimiento.")
        Button({ review = preview }, enabled = preview != null && (d.demo || d.canWrite)) {
            Text("Revisar movimiento")
        }
        TextButton({ d.state.trade = null }) { Text("Descartar borrador") }
        review?.let { p ->
            val action = p.body.obj("action")
            AlertDialog(
                { review = null },
                properties = WindowPolicy.dialog(d.demo),
                title = { Text(if (d.demo) "Simulación aislada" else "¿Confirmar $label?") },
                text = {
                    Column(
                        Modifier.verticalScroll(rememberScrollState()),
                        verticalArrangement = gap,
                    ) {
                        Text(label + " · " + draft.title)
                        if (kind == "adjust") PairLine("Nuevo inicial", action.money("initial"))
                        if (kind == "incident") Text(action.str("note"))
                        if (kind == "sell") {
                            PairLine("Costes registrados", euro(draft.cost))
                            PairLine("Ingreso por venta", action.money("amount"))
                            Hint("El servidor determinará el beneficio al cerrar la venta.")
                        }
                        PairLine("Saldo anterior", euro(p.before))
                        PairLine("Variación", euro(p.after - p.before))
                        PairLine("Saldo previsto", euro(p.after))
                        Text(
                            if (d.demo) "No se guardará."
                            else "Se registrará en tu libro. No se envían órdenes a plataformas."
                        )
                    }
                },
                confirmButton = {
                    Button(
                        {
                            review = null
                            if (d.demo) d.state.trade = null
                            else d.vm.commitMovement(d.data.session!!.id, p.body)
                        },
                        enabled = d.demo || d.canWrite,
                    ) {
                        Text(if (d.demo) "Terminar ensayo" else "Confirmar asiento")
                    }
                },
                dismissButton = { TextButton({ review = null }) { Text("Cancelar") } },
            )
        }
    }
}

@Composable
private fun Journal(d: Desk, page: Page) {
    var term by d.state.journalQuery
    var kind by d.state.journalKind
    var n by remember(term, kind, d.online) { mutableIntStateOf(1) }
    var through by remember(term, kind, d.online, d.data.updated) { mutableStateOf<Long?>(null) }
    var ledger by
        remember(d.data.updated, n, d.online, term, kind) {
            mutableStateOf(if (d.demo) d.sample.obj("ledger") else Obj())
        }
    var error by remember(d.data.updated, n, d.online, term, kind) { mutableStateOf("") }
    LaunchedEffect(d.online, d.data.updated, n, term, kind) {
        if (d.online)
            try {
                delay(300)
                val snapshot =
                    d.vm.read(d.data.session!!.id) {
                        post(
                            "statement",
                            json(
                                "size" to 50,
                                "page" to n,
                                "term" to term.trim(),
                                "kind" to kind,
                                "through" to through,
                            ),
                        )
                    }
                if (!snapshot.has("rows") || !snapshot.has("count")) throw ContractError()
                through = snapshot.num("through")?.takeIf { it > 0 }
                ledger = snapshot
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                error = failureReason(e)
            }
    }
    Panel("Diario financiero") {
        Field(if (d.online) "Buscar en todo el diario" else "Buscar en la copia local", term) {
            term = it
        }
        val kinds = mapOf("" to "Todos") + actions
        Choices(kinds.values.toList(), kinds.getValue(kind)) { name ->
            kind = kinds.entries.first { it.value == name }.key
        }
        if (error.isNotBlank()) {
            Hint(error)
            return@Panel
        }
        if (d.online && !ledger.has("rows")) {
            LinearProgressIndicator(full)
            return@Panel
        }
        if (d.online) Hint("Movimientos encontrados · " + ledger.str("count"))
        if (!d.online && !d.demo) Hint("Solo se consulta el historial guardado.")
        if (d.demo && (term.isNotBlank() || kind.isNotBlank()))
            Hint("Totales de la muestra completa")
        if (ledger.has("series")) {
            PairLine("Ingresos", ledger.money("income"))
            PairLine("Gastos", ledger.money("spending"))
            var days by remember { mutableIntStateOf(30) }
            Expand("Evolución por días", d.advanced) {
                Choices(listOf("7", "30", "90"), days.toString()) { days = it.toInt() }
                val series = ledger.rows("series").takeLast(days)
                val charts =
                    if (page == MONEY)
                        mapOf("cash" to "Saldo", "profit" to "Beneficio", "equity" to "Patrimonio")
                    else mapOf("locked" to "Capital inmovilizado")
                charts.forEach { (k, l) ->
                    Chart("$l · últimos $days días", series.map { it.str("day") to it.num(k) })
                }
            }
        } else Text("Resumen de la última sincronización")
        val entries = if (ledger.has("rows")) ledger.rows("rows") else d.board.rows("journal")
        val rows =
            if (d.online) entries
            else
                entries.filter {
                    (kind.isEmpty() || it.str("kind") == kind) &&
                        (it.str("title", "") + " " + it.str("item", "")).contains(term.trim(), true)
                }
        if (rows.isEmpty()) Empty()
        var all by remember(term, n, d.advanced) { mutableStateOf(d.advanced) }
        (if (all) rows else rows.take(5)).forEach {
            HorizontalDivider()
            Text(
                (actions[it.str("kind")] ?: "Movimiento") +
                    " · " +
                    it.str("title", it.str("item", "Caja"))
            )
            PairLine(dateLabel(it.str("stamp")), it.money("delta"))
            PairLine("Saldo", it.money("available"))
        }
        if (rows.size > 5)
            TextButton({ all = !all }) {
                Text(
                    if (all) "Mostrar menos" else "Ver los ${rows.size} movimientos de esta página"
                )
            }
        if (d.online)
            Strip {
                OutlinedButton({ n-- }, enabled = n > 1) { Text("Anterior") }
                OutlinedButton({ n++ }, enabled = n * 50L < (ledger.num("count") ?: 0)) {
                    Text("Siguiente")
                }
            }
    }
}

internal data class StockBatch(
    val rows: List<Obj> = emptyList(),
    val more: Boolean = false,
    val loading: Boolean = false,
    val error: String = "",
)

@Composable
internal fun inventoryPage(d: Desk): StockBatch {
    val n = d.state.stockPage
    val term = d.state.stockQuery.value.trim()
    val mode = d.state.stockMode.value
    val cached = d.board.rows("inventory")
    if (!d.online)
        return StockBatch(
            cached.filter {
                (it.str("title", "") + " " + it.str("item", "")).contains(term, true) &&
                    (mode == "Todas" || (mode == "Abiertas") == it.isNull("sold"))
            }
        )
    if (n == 1 && term.isBlank() && mode == "Todas" && d.board.has("inventory_more"))
        return StockBatch(cached, d.board.flag("inventory_more"))
    var result by
        remember(n, term, mode, d.data.updated) { mutableStateOf(StockBatch(loading = true)) }
    LaunchedEffect(n, term, mode, d.data.updated) {
        try {
            delay(300)
            val state =
                when (mode) {
                    "Abiertas" -> "open"
                    "Vendidas" -> "sold"
                    else -> "all"
                }
            val response =
                d.vm.read(d.data.session!!.id) {
                    post("stock-page", json("term" to term, "mode" to state, "page" to n))
                }
            val rows = response.rows("inventory")
            if (
                !response.has("inventory") ||
                    rows.size > 24 ||
                    rows.map { it.str("item") }.distinct().size != rows.size
            )
                throw ContractError()
            result = StockBatch(rows, response.flag("more"))
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            result = StockBatch(error = failureReason(e))
        }
    }
    return result
}

private fun days(value: Number?) =
    when (value?.toLong()) {
        null -> "Sin fecha"
        1L -> "1 día"
        else -> "${value.toLong()} días"
    }

private fun LazyListScope.inventory(d: Desk, units: StockBatch) {
    var term by d.state.stockQuery
    var mode by d.state.stockMode
    var n by d.state::stockPage
    val filtered = units.rows
    item {
        Panel("Cartera · " + filtered.size) {
            Field("Buscar en inventario", term) {
                n = 1
                term = it
            }
            Hint(if (d.online) "Búsqueda en todo el inventario" else "Búsqueda en la copia local")
            Choices(listOf("Todas", "Abiertas", "Vendidas"), mode) {
                n = 1
                mode = it
            }
            Expand("Tiempo en inventario", d.advanced) {
                Chart("Días en inventario", filtered.map { it.str("title") to it.num("days") }) {
                    days(it)
                }
            }
            if (d.online)
                Strip {
                    OutlinedButton({ n-- }, enabled = n > 1) { Text("Anterior") }
                    Text("Página $n")
                    OutlinedButton({ n++ }, enabled = units.more) { Text("Siguiente") }
                }
        }
    }
    if (units.loading) item { LinearProgressIndicator(full) }
    else if (units.error.isNotBlank()) item { Hint(units.error) }
    else if (filtered.isEmpty()) item { Empty() }
    items(filtered, key = { it.str("item") }) { u -> UnitCard(d, u) }
}

@Composable
private fun UnitCard(d: Desk, u: Obj) {
    val id = u.str("item")
    val sold = !u.isNull("sold")
    val open = d.state.openUnits[id] == true
    Panel(u.str("title")) {
        Photo(d, u.str("photo"), u.str("title"))
        Text(u.str("stage") + " · " + days(u.num("days")))
        PairLine("Coste acumulado", u.money("cost"))
        PairLine(
            if (sold) "Venta" else "Valor estimado",
            u.money(if (sold) "proceeds" else "reference"),
        )
        if (!sold) {
            PairLine("Potencial estimado", u.money("potential"))
            if (
                (u.num("days") ?: 0) >=
                    (d.board.obj("settings").num("locked_days") ?: Long.MAX_VALUE)
            )
                Text("Revisar capital inmovilizado", color = ink.error)
        }
        TextButton({ d.state.openUnits[id] = !open }) {
            Text(if (open) "Cerrar ficha" else "Detalle y operaciones")
        }
        if (open) {
            PairLine("Adquisición", u.money("acquisition"))
            PairLine("Equilibrio", u.money("break_even"))
            PairLine("Riesgo de depreciación", u.str("depreciation_risk"))
            Text(u.str("note", "Sin notas"))
            u.rows("steps").forEach { PairLine(dateLabel(it.str("stamp")), it.str("stage")) }
            u.rows("events").forEach {
                PairLine(actions[it.str("kind")] ?: "Movimiento", it.money("amount"))
                if (!it.isNull("note")) Text(it.str("note"))
            }
            val kinds =
                if (sold) listOf("return", "incident")
                else listOf("sell", "expense", "repair", "maintenance", "incident")
            Strip {
                kinds.forEach { k ->
                    OutlinedButton({
                        d.state.trade =
                            TradeDraft(
                                k,
                                id,
                                u.str("title"),
                                if (k == "return") u.num("proceeds") else null,
                                cost = u.num("cost"),
                            )
                        d.go(HISTORY)
                    }) {
                        Text(actions.getValue(k))
                    }
                }
            }
            if (!d.demo) {
                val stages =
                    if (sold) listOf("vendido", "liquidado")
                    else
                        listOf(
                            "en inventario",
                            "en tránsito",
                            "recibido",
                            "en revisión",
                            "publicado",
                            "reservado",
                            "en reparación",
                            "preparado",
                            "disponible",
                        )
                var next by remember(u.num("step_id")) { mutableStateOf(u.str("stage")) }
                Choices(stages, next) { next = it }
                Button(
                    {
                        d.send(
                            "stock-stage",
                            json(
                                "item" to id,
                                "stage" to next,
                                "previous" to u.num("step_id"),
                                "revision" to d.board.obj("capital").num("revision"),
                            ),
                        )
                    },
                    enabled = d.canWrite && next != u.str("stage"),
                ) {
                    Text("Guardar estado")
                }
            }
        }
    }
}
