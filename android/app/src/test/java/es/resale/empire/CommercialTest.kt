package es.resale.empire

import es.resale.empire.domain.*
import es.resale.empire.ui.*
import java.io.File
import org.junit.Assert.*
import org.junit.Test

class CommercialTest {
    private val sample = Obj(File("src/main/assets/demo.json").readText())
    private val rows = dashboard(sample.obj("board")).rows("rows")

    @Test
    fun destinations() {
        val pages = groups.values.flatten()
        assertEquals(5, groups.size)
        assertEquals(13, pages.size)
        assertEquals(Page.entries.toSet() - Page.MORE, pages.toSet())
    }

    @Test
    fun demoScope() {
        assertEquals(13, rows.size)
        assertEquals(13, sample.obj("feed").rows("items").size)
        assertEquals(62, sample.obj("ledger").rows("rows").size)
        assertTrue(rows.all { it.product.str("origin") == "sintético" })
        assertEquals(1000L, sample.obj("board").obj("limits").num("minimum"))
    }

    @Test
    fun filterAndCompare() {
        val q = Search(fields = mapOf("minimum" to "10,00", "platform" to "demo"), order = "cost")
        val ordered = localOffers(rows, q, emptySet())
        assertTrue(ordered.size >= 4)
        assertTrue(
            ordered.zipWithNext().all { (a, b) ->
                a.valuesOfOffer.integer("cost") <= b.valuesOfOffer.integer("cost")
            }
        )
        val ids = ordered.take(4).map { it.idKey }.toSet()
        assertEquals(
            ids,
            localOffers(rows, Search(fields = mapOf("favorite" to "true")), ids)
                .map { it.idKey }
                .toSet(),
        )
        assertTrue(localOffers(rows, Search("no-existe-este-título"), ids).isEmpty())
        assertEquals(1, localOffers(rows, Search(rows.first().product.str("title")), ids).size)
    }

    @Test
    fun missingEvidence() {
        assertEquals("Sin datos suficientes", Obj().band())
        assertEquals("Sin datos", Obj().money("unknown"))
        assertTrue(json("probability" to 0.5, "low" to 0.4, "high" to 0.6).band().contains("50 %"))
    }

    @Test
    fun simulatedTradeDoesNotChangeLedger() {
        val before = sample.toString()
        val p =
            preview(
                sample.obj("board").obj("capital"),
                json("kind" to "buy", "amount" to 1000, "item" to "demo-0"),
            )
        assertEquals(1000, p.before - p.after)
        assertEquals(before, sample.toString())
    }
}
