package es.resale.empire.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.*
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import es.resale.empire.domain.*

/** Product drawings are exclusively for the bundled synthetic IDs. */
@Composable
internal fun ProductArt(d: Desk, id: String, title: String, url: String, modifier: Modifier) {
    if (!d.demo) {
        if (d.state.photos && safePhoto(url))
            AsyncImage(url, title, modifier.clip(RoundedCornerShape(14.dp)))
        return
    }
    val dark = Color(0xFF162E40)
    val metal = Color(0xFF577386)
    val accent = Color(0xFF13C59E)
    val white = Color(0xFFF9FFFF)
    val gold = Color(0xFFFFB653)
    Canvas(
        modifier.clip(RoundedCornerShape(14.dp)).semantics {
            contentDescription = "Ilustración de ejemplo. $title"
        }
    ) {
        drawRect(
            when (id) {
                "demo-3",
                "demo-5",
                "demo-11" -> Color(0xFFFFEBD3)
                "demo-2",
                "demo-7",
                "demo-10" -> Color(0xFFE1E7FF)
                else -> Color(0xFFD8F3EC)
            }
        )
        val factor = size.minDimension / 100f
        translate((size.width - size.minDimension) / 2, (size.height - size.minDimension) / 2) {
            scale(factor, factor, Offset.Zero) {
                fun at(x: Int, y: Int) = Offset(x.toFloat(), y.toFloat())
                fun box(x: Int, y: Int, w: Int, h: Int, c: Color, r: Float = 3f) =
                    drawRoundRect(c, at(x, y), Size(w.toFloat(), h.toFloat()), CornerRadius(r))
                fun disc(x: Int, y: Int, r: Int, c: Color) = drawCircle(c, r.toFloat(), at(x, y))
                fun line(x: Int, y: Int, a: Int, b: Int, c: Color, w: Float = 3f) =
                    drawLine(c, at(x, y), at(a, b), w, StrokeCap.Round)
                drawOval(dark.copy(.10f), at(16, 74), Size(68f, 8f))
                when (id) {
                    "demo-0" ->
                        rotate(-12f, at(50, 50)) {
                            box(16, 65, 58, 8, gold)
                            box(8, 29, 84, 41, dark, 6f)
                            box(5, 25, 4, 50, metal)
                            for (x in listOf(31, 69)) {
                                disc(x, 49, 17, metal)
                                disc(x, 49, 15, dark)
                                repeat(8) {
                                    rotate(45f * it, at(x, 49)) {
                                        line(x, 44, x + 4, 37, metal, 4f)
                                    }
                                }
                                disc(x, 49, 5, accent)
                            }
                        }
                    "demo-1" -> {
                        box(22, 16, 56, 65, dark)
                        box(28, 36, 44, 37, metal)
                        box(20, 15, 60, 22, accent)
                        disc(50, 26, 8, white)
                        line(50, 26, 54, 22, dark)
                        box(42, 36, 16, 8, dark)
                        box(48, 44, 3, 14, gold)
                        disc(63, 62, 7, white)
                        disc(63, 62, 4, metal)
                        box(35, 55, 26, 16, white)
                    }
                    "demo-2" ->
                        rotate(-10f, at(50, 50)) {
                            box(6, 29, 88, 42, dark, 10f)
                            box(27, 34, 46, 32, metal)
                            box(30, 37, 40, 26, Color(0xFF5671DD))
                            line(32, 59, 46, 45, accent, 7f)
                            line(48, 59, 65, 42, gold, 7f)
                            disc(17, 42, 6, accent)
                            line(14, 58, 20, 58, white)
                            line(17, 55, 17, 61, white)
                            disc(83, 57, 6, metal)
                            disc(81, 43, 3, gold)
                            disc(86, 39, 3, accent)
                        }
                    "demo-3" -> {
                        box(24, 41, 17, 35, dark)
                        box(17, 68, 34, 12, gold)
                        box(18, 21, 48, 28, gold, 7f)
                        box(59, 22, 13, 26, dark)
                        box(72, 28, 10, 14, metal)
                        line(82, 35, 94, 35, dark, 4f)
                        repeat(3) { line(26 + it * 6, 27, 26 + it * 6, 34, dark) }
                        box(40, 47, 8, 9, metal)
                    }
                    "demo-4" ->
                        rotate(12f, at(50, 50)) {
                            box(29, 12, 42, 76, dark, 9f)
                            box(32, 15, 36, 70, accent, 7f)
                            disc(41, 25, 6, dark)
                            disc(41, 38, 6, dark)
                            disc(53, 26, 3, white)
                        }
                    "demo-5" ->
                        rotate(38f, at(50, 50)) {
                            box(46, 8, 8, 48, dark)
                            box(43, 5, 14, 15, metal)
                            disc(50, 54, 16, gold)
                            disc(50, 72, 20, gold)
                            disc(50, 59, 9, dark)
                            line(40, 77, 60, 77, dark)
                            repeat(3) { line(47 + it * 3, 12, 47 + it * 3, 76, white, 1f) }
                        }
                    "demo-6" -> {
                        for (x in listOf(23, 77)) drawCircle(
                            dark,
                            17f,
                            at(x, 62),
                            style = Stroke(4f),
                        )
                        line(23, 62, 39, 40, accent)
                        line(23, 62, 48, 62, accent)
                        line(39, 40, 65, 40, accent)
                        line(48, 62, 65, 40, accent)
                        line(36, 31, 48, 62, metal)
                        line(30, 31, 42, 31, dark)
                        line(60, 28, 77, 62, metal)
                        line(60, 28, 73, 28, dark)
                        disc(48, 62, 5, dark)
                    }
                    "demo-7",
                    "demo-10" -> {
                        if (id == "demo-10") {
                            box(12, 31, 76, 44, dark)
                            box(30, 23, 30, 14, dark)
                            box(67, 36, 13, 6, white)
                        }
                        val x = if (id == "demo-7") 50 else 44
                        disc(x, 52, 29, metal)
                        disc(x, 52, 25, dark)
                        disc(x, 52, 18, Color(0xFF4457A5))
                        disc(x, 52, 12, dark)
                        disc(x - 6, 45, 5, accent)
                        disc(x + 8, 59, 3, white)
                    }
                    "demo-8" -> {
                        box(19, 15, 62, 70, dark)
                        box(27, 23, 25, 26, metal)
                        box(31, 27, 17, 18, accent)
                        repeat(3) { box(58 + it * 6, 22, 3, 34, white) }
                        repeat(3) { box(26, 59 + it * 8, 44, 4, metal) }
                    }
                    "demo-9" -> {
                        box(34, 13, 32, 70, dark)
                        box(29, 10, 9, 75, white)
                        box(62, 10, 9, 75, white)
                        box(44, 17, 3, 48, accent)
                        line(27, 85, 73, 85, metal)
                    }
                    "demo-11" -> {
                        box(7, 28, 86, 44, dark)
                        repeat(12) { box(9 + it * 7, 43, 6, 26, white, 1f) }
                        repeat(11) {
                            if (it % 7 !in listOf(2, 6)) box(14 + it * 7, 42, 4, 15, dark, 1f)
                        }
                        box(11, 33, 18, 4, accent)
                    }
                    "demo-12" -> {
                        box(17, 23, 66, 47, dark)
                        box(21, 27, 58, 39, accent)
                        box(8, 69, 84, 7, metal)
                        box(39, 69, 22, 3, white)
                    }
                }
            }
        }
    }
}
