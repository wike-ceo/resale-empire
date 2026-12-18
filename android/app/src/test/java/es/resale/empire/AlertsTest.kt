package es.resale.empire

import androidx.datastore.preferences.core.*
import es.resale.empire.alerts.*
import es.resale.empire.domain.*
import org.json.JSONArray
import org.junit.Assert.*
import org.junit.Test

class AlertsTest {
    private val row =
        json(
            "kind" to "price",
            "label" to "Precio",
            "body" to
                json(
                    "product" to "Ejemplo",
                    "price" to 1234,
                    "margin" to 500,
                    "platform" to "ebay",
                    "risk" to JSONArray(),
                ),
        )

    @Test
    fun privateByDefault() {
        assertFalse(accepts(emptyPreferences(), row))
        assertFalse(summaryText(row, true).toString().contains("Ejemplo"))
        assertTrue(summaryText(row, false).second.contains("12,34"))
        assertEquals("following", channel(row, false))
        assertEquals("quiet", channel(row, true))
        assertEquals("priority", channel(row.put("critical", true), false))
    }

    @Test
    fun localRules() {
        val p = mutablePreferencesOf(AlertPrefs.enabled to true)
        assertTrue(accepts(p, row))
        p[AlertPrefs.platform] = "wallapop"
        assertFalse(accepts(p, row))
        p[AlertPrefs.platform] = "ebay"
        p[AlertPrefs.highConfidence] = true
        assertFalse(accepts(p, row))
        row.obj("body").put("confidence", "alta")
        assertTrue(accepts(p, row))
        p[AlertPrefs.muted] = setOf("price")
        assertFalse(accepts(p, row))
        p[AlertPrefs.muted] = emptySet()
        assertFalse(accepts(p, row.put("seen", 1)))
    }
}
