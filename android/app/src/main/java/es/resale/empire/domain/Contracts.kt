package es.resale.empire.domain

import org.json.JSONArray
import org.json.JSONObject
import java.math.BigDecimal
import java.text.NumberFormat
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.UUID

typealias Obj = JSONObject
fun json(vararg entries: Pair<String, Any?>): Obj = Obj().apply {
    entries.forEach { (key, value) -> if (value != null) put(key, value) }
}
fun Obj.str(name: String, missing: String = "Sin datos"): String =
    if (isNull(name)) missing else opt(name)?.toString().orEmpty().ifBlank { missing }
fun Obj.num(name: String) = (opt(name) as? Number)?.toLong()
fun Obj.integer(name:String):Long = when(val n=opt(name)){
    is Int -> n.toLong()
    is Long -> n
    else -> throw ContractError()
}
fun Obj.obj(name: String) = optJSONObject(name) ?: Obj()
fun Obj.flag(name: String) = optBoolean(name, false)
fun Obj.rows(name: String) = optJSONArray(name)?.objects().orEmpty()
fun Obj.tags(name: String) = optJSONArray(name)?.let { a ->
    (0 until a.length()).mapNotNull { a.opt(it) as? String }
}.orEmpty()
fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
fun Obj.copyJson() = Obj(toString())
val spanish = Locale.forLanguageTag("es-ES")
private val stampFormat = DateTimeFormatter.ofPattern("dd MMM yy · HH:mm", spanish)
    .withZone(ZoneId.systemDefault())
fun stamp(time: Long) = if (time <= 0) "Sin sincronizar" else stampFormat.format(Instant.ofEpochMilli(time))
fun dateLabel(value: String) = runCatching { stampFormat.format(Instant.parse(value)) }.getOrDefault("Sin fecha")
fun euro(cents: Number?, hidden: Boolean = false): String = when {
    cents == null -> "Sin datos"
    hidden -> "•••• €"
    else -> NumberFormat.getCurrencyInstance(spanish).format(cents.toDouble()/100)
}
fun pct(value: Any?, ratio: Boolean = false): String =
    if (value is Number) NumberFormat.getNumberInstance(spanish).apply { maximumFractionDigits = 2 }
        .format(value.toDouble() * if (ratio) 100 else 1) + " %" else "Sin datos"
fun cents(text: String): Long? {
    if (!text.matches(Regex("""[0-9]{1,7}([.,][0-9]{1,2})?"""))) return null
    return BigDecimal(text.replace(',', '.')).movePointRight(2).longValueExact().takeIf { it <= 100000000L }
}
fun inputMoney(value: Long?) = value?.let { BigDecimal.valueOf(it,2).toPlainString().replace('.',',') }.orEmpty()
fun key(value:String) = value.matches(Regex("[A-Za-z0-9_-]{1,80}"))
fun safeLink(url: String) = url.matches(Regex("""https://(?:(?:(?:www|es)\.)?wallapop\.com/item/[a-zA-Z0-9_-]{1,300}|(?:www\.)?ebay\.(?:es|com)/itm/[0-9]{6,20})"""))
fun safePhoto(url: String) = !url.contains("..") &&
    url.matches(Regex("""https://(?:i\.ebayimg\.com|cdn\.wallapop\.com)/[a-zA-Z0-9_/$.-]{1,450}\.(?:jpg|jpeg|png|webp)""", RegexOption.IGNORE_CASE))

enum class Page(val label: String) {
    HOME("Inicio"), OFFERS("Oportunidades"), STOCK("Inventario"), MONEY("Capital"), MORE("Más"),
    MARKETS("Mercados"), DEMAND("Inteligencia comercial"), HISTORY("Operaciones"), STARS("Favoritos"),
    INBOX("Notificaciones"), LEARNING("Rendimiento"), LAB("Simulador"), SYSTEM("Sistema"), SETTINGS("Configuración")
}
val orders = linkedMapOf("score" to "Prioridad","new" to "Recientes","margin" to "Beneficio","roi" to "ROI",
    "cost" to "Menor coste","risk" to "Menor riesgo","sales" to "Demanda","probability" to "Venta en 30 días",
    "confidence" to "Confianza","days" to "Plazo corto","drop" to "Rebaja","daily" to "Beneficio diario","liquidity" to "Liquidez")
val actions = linkedMapOf("buy" to "Compra","sell" to "Venta","repair" to "Reparación","expense" to "Gasto",
    "maintenance" to "Mantenimiento","return" to "Devolución","adjust" to "Ajustar capital",
    "initial" to "Capital inicial","available" to "Saldo disponible","incident" to "Nota de incidencia")

data class Search(val text: String="", val fields:Map<String,String> = emptyMap(), val order:String="score",
    val page:Int=1,val mode:String="all") {
    fun filters():Obj {
        val result=json("term" to text.trim())
        fields.filterValues { it.isNotBlank() }.forEach { (k,s) ->
            result.put(k,when(k){
                "minimum","maximum","margin" -> requireNotNull(cents(s))
                "roi" -> s.replace(',','.').toDouble().also { require(it.isFinite()) }
                "sales","probability","age","days" -> s.toInt().also {require(it>=0 && (k!="probability" || it<=100))}
                "unreviewed","verified","favorite","suspect","affordable" -> s.toBooleanStrict()
                else -> s.trim()
            })
        }
        require((result.num("minimum")?:0) <= (result.num("maximum")?:100000000))
        return result
    }
}

data class Preview(val body: Obj, val before: Long, val after: Long)
fun preview(capital:Obj, action:Obj):Preview {
    val before=capital.getLong("available")
    val kind=action.getString("kind")
    val amount=action.optLong("amount",0)
    require(amount in 0..100000000 && (kind in setOf("adjust","incident") || amount>0))
    val after=when(kind) {
        "adjust" -> action.getLong("available").also { require(action.getLong("initial") in 0..100000000) }
        "sell" -> before+amount
        "buy","expense","repair","maintenance","return" -> before-amount
        "incident" -> before
        else -> error("Movimiento desconocido")
    }
    require(after>=0)
    return Preview(json("request_id" to UUID.randomUUID().toString(),"revision" to capital.getLong("revision"),
        "action" to action.copyJson()),before,after)
}

data class Hypothesis(val buy:Long,val shipping:Long,val repair:Long,val commission:Long,val other:Long,val resale:Long){
    val cost get() = buy+shipping+repair+commission+other
    val profit get() = resale-cost
    val roi get() = if(cost>0) 100.0*profit/cost else null
}

class ContractError:Exception()
fun dashboard(obj:Obj):Obj {
    if(obj.integer("mobile_version")!=1L || obj.obj("capital").integer("revision")<0 ||
        obj.obj("capital").integer("available")<0 || obj.obj("health").integer("revision")<0 ||
        obj.optJSONArray("rows")==null || obj.optJSONObject("settings")==null ||
        obj.rows("rows").any{ !key(it.obj("item").str("external_id","")) || it.optJSONObject("value")==null })
        throw ContractError()
    return obj
}
fun events(page:Obj, after:Long):List<Obj> {
    if(page.integer("version")!=1L || page.optJSONArray("items")==null) throw ContractError()
    val result=page.rows("items")
    if(result.size>100 || after<0)throw ContractError()
    var last=after
    result.forEach {
        val id=it.integer("id")
        if(id<=last || it.optJSONObject("body")==null || it.num("stamp")==null) throw ContractError()
        last=id
    }
    if(page.integer("cursor")!=last || (result.isEmpty() && page.flag("more"))) throw ContractError()
    return result
}
fun mergeAlerts(newest:List<Obj>, old:List<Obj>)=(newest+old).distinctBy{it.num("id")}
    .sortedByDescending{it.num("id")}.take(100)
fun silent(hour:Int,start:Int,end:Int) = if(start<=end) hour in start until end else hour>=start||hour<end
fun retryMillis(attempt:Int)=minOf(60_000L,1000L shl attempt.coerceIn(0,6))
