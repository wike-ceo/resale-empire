package es.resale.empire.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.*
import es.resale.empire.domain.*

internal val empireType =
    Typography(
        headlineLarge =
            TextStyle(
                fontSize = 36.sp,
                lineHeight = 43.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = (-1).sp,
                fontFeatureSettings = "tnum",
            ),
        headlineMedium =
            TextStyle(
                fontSize = 27.sp,
                lineHeight = 34.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = (-0.6).sp,
            ),
        titleLarge =
            TextStyle(fontSize = 18.sp, lineHeight = 24.sp, fontWeight = FontWeight.SemiBold),
        bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 23.sp, fontFeatureSettings = "tnum"),
        bodyMedium = TextStyle(fontSize = 15.sp, lineHeight = 21.sp),
        bodySmall = TextStyle(fontSize = 13.sp, lineHeight = 18.sp),
    )

@Composable
internal fun TabPill(text: String, selected: Boolean, onClick: () -> Unit) {
    val feedback = LocalHapticFeedback.current
    Box(
        Modifier.heightIn(min = 48.dp).selectable(selected, role = Role.Tab) {
            if (!selected) feedback.performHapticFeedback(HapticFeedbackType.TextHandleMove)
            onClick()
        },
        contentAlignment = Alignment.Center,
    ) {
        Surface(
            shape = RoundedCornerShape(24.dp),
            color = if (selected) ink.primary else ink.surface,
            contentColor = if (selected) ink.onPrimary else ink.onSurfaceVariant,
        ) {
            Text(
                text,
                Modifier.padding(horizontal = 14.dp, vertical = 9.dp),
                style = MaterialTheme.typography.labelLarge,
            )
        }
    }
}

@Composable
internal fun Hint(text: String) {
    Text(text, style = MaterialTheme.typography.bodyMedium, color = ink.onSurfaceVariant)
}

@Composable
internal fun Figure(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
    accent: Boolean = false,
) {
    Column(
        modifier.semantics(mergeDescendants = true) {},
        verticalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        Text(label, style = MaterialTheme.typography.bodySmall, color = ink.onSurfaceVariant)
        Text(
            value,
            style = MaterialTheme.typography.titleLarge,
            color = if (accent) ink.primary else ink.onSurface,
        )
    }
}

@Composable
internal fun Expand(
    title: String = "Ver análisis completo",
    initially: Boolean = false,
    body: @Composable ColumnScope.() -> Unit,
) {
    var expanded by remember(initially, title) { mutableStateOf(initially) }
    Column(full) {
        TextButton(
            { expanded = !expanded },
            full.heightIn(min = 48.dp).semantics {
                stateDescription = if (expanded) "Desplegado" else "Plegado"
            },
            contentPadding = PaddingValues(0.dp),
        ) {
            Text(
                if (expanded && title == "Ver análisis completo") "Ocultar análisis" else title,
                Modifier.weight(1f),
            )
            Icon(
                if (expanded) Icons.Default.KeyboardArrowUp else Icons.Default.KeyboardArrowDown,
                null,
            )
        }
        AnimatedVisibility(expanded) {
            Column(full.padding(vertical = 4.dp), verticalArrangement = gap, content = body)
        }
    }
}

@Composable
internal fun Presentation(d: Desk) {
    Panel("Presentación") {
        Choices(listOf("Sencillo", "Avanzado"), if (d.advanced) "Avanzado" else "Sencillo") {
            d.vm.advanced(it == "Avanzado")
        }
        Hint(
            if (d.advanced) "Análisis y evidencia desplegados. Los cálculos y permisos no cambian."
            else "Primero lo esencial. Amplía cada análisis cuando lo necesites."
        )
        HorizontalDivider()
        Text("Apariencia", style = MaterialTheme.typography.titleMedium)
        Choices(listOf("Sistema", "Claro", "Oscuro"), d.ui.theme, d.vm::theme)
        Row(full, verticalAlignment = Alignment.CenterVertically) {
            Text("Tarjetas compactas", Modifier.weight(1f))
            Switch(
                d.ui.compact,
                d.vm::compact,
                modifier = Modifier.semantics { contentDescription = "Tarjetas compactas" },
            )
        }
    }
}

@Composable
internal fun DemoGuide(d: Desk, home: Boolean) {
    if (!d.demo) return
    val row = d.board.rows("rows").firstOrNull() ?: return
    Column(full, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Expand("Guía rápida de la demostración") {
            Text(row.product.str("title"), style = MaterialTheme.typography.titleMedium)
            Hint(
                "El precio de compra es ${row.product.money("price")}. El beneficio de ${row.valuesOfOffer.money("margin")} es una estimación después de gastos. Depende de la reventa."
            )
            Hint(
                "Abre Detalle y revisa la confianza y los riesgos. Si falta historial, la probabilidad de venta aparecerá sin datos."
            )
            Hint(
                "Marca Comparar en dos productos para contrastar cuánto cuestan y cuánto podrían dejarte."
            )
            Hint(
                "En Operaciones, consulta Capital y abre una ficha del Inventario para ensayar una venta. Los ejemplos no cambian tu cuenta."
            )
            Button({
                d.state.compare = false
                d.state.detail = row
                d.go(Page.OFFERS)
            }) {
                Text("Abrir ejemplo")
            }
        }
        if (home) TextButton({ d.vm.guideDismissed(true) }) { Text("Omitir guía") }
    }
}
