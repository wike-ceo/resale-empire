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

internal data class TradeDraft(
    val kind: String,
    val id: String = "",
    val title: String = "",
    val amount: Long? = null,
    val prediction: Long? = null,
    val cost: Long? = null,
)

internal fun LazyListScope.finance(d: Desk, page: Page, units: List<Obj>) {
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
                Button({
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
    var n by remember { mutableIntStateOf(1) }
    var ledger by remember(d.data.updated, n, d.online) { mutableStateOf(d.sample.obj("ledger")) }
    LaunchedEffect(d.online, d.data.updated, n) {
        if (d.online)
            try {
                ledger =
                    d.vm.read(d.data.session!!.id) {
                        post("statement", json("size" to 100, "page" to n))
                    }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                d.vm.notice(failureReason(e))
            }
    }
    Panel("Diario financiero") {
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
        var term by d.state.journalQuery
        Field("Buscar en esta página", term) { term = it }
        val rows =
            (if (ledger.has("rows")) ledger.rows("rows") else d.board.rows("journal")).filter {
                (it.str("title", "") + " " + it.str("item", "") + " " + actions[it.str("kind")])
                    .contains(term, true)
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
                OutlinedButton({ n++ }, enabled = n * 100L < (ledger.num("count") ?: 0)) {
                    Text("Siguiente")
                }
            }
    }
}

@Composable
internal fun inventoryPage(d: Desk): List<Obj> {
    val n = if (d.online) d.state.stockPage else 1
    var units by
        remember(n, d.data.updated, d.online) {
            mutableStateOf(if (n == 1) d.board.rows("inventory") else emptyList())
        }
    LaunchedEffect(n, d.online, d.data.updated) {
        if (n > 1 && d.online)
            try {
                units =
                    d.vm.read(d.data.session!!.id) {
                        get("dashboard", mapOf("stock_page" to n.toString())).rows("inventory")
                    }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                d.vm.notice(failureReason(e))
            }
    }
    return units
}

private fun days(value: Number?) =
    when (value?.toLong()) {
        null -> "Sin fecha"
        1L -> "1 día"
        else -> "${value.toLong()} días"
    }

private fun LazyListScope.inventory(d: Desk, units: List<Obj>) {
    var term by d.state.stockQuery
    var mode by d.state.stockMode
    var n by d.state::stockPage
    val filtered =
        units.filter {
            it.str("title").contains(term, true) &&
                (mode == "Todas" || (mode == "Abiertas") == it.isNull("sold"))
        }
    item {
        Panel("Cartera · " + filtered.size) {
            Field("Buscar en inventario", term) { term = it }
            Choices(listOf("Todas", "Abiertas", "Vendidas"), mode) { mode = it }
            Expand("Tiempo en inventario", d.advanced) {
                Chart("Días en inventario", filtered.map { it.str("title") to it.num("days") }) {
                    days(it)
                }
            }
            if (d.online)
                Strip {
                    OutlinedButton({ n-- }, enabled = n > 1) { Text("Anterior") }
                    Text("Página $n")
                    OutlinedButton({ n++ }, enabled = units.size >= 24) { Text("Siguiente") }
                }
        }
    }
    if (filtered.isEmpty()) item { Empty() }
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
