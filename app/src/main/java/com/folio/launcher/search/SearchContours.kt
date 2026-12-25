package com.folio.launcher.search

import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp
import com.folio.launcher.ui.PrintInk
import kotlin.math.ceil
import kotlin.math.exp
import kotlin.math.sin

/**
 * Still contour lines behind the Maps page, as strong as that tab is close ([strength], 0 to 1, read
 * in draw). The land is made up: nothing here knows where the phone is.
 */
internal fun Modifier.mapContours(strength: () -> Float): Modifier = drawWithCache {
    // Only drawn, and so only worked out, once the Maps tab is near.
    val step = 10.dp.toPx()
    val area = size
    val lines by lazy(LazyThreadSafetyMode.NONE) { contours(area, step) }
    val stroke = Stroke(width = 1.dp.toPx())
    // Fades out towards the typed words, top left.
    val brush = Brush.linearGradient(
        0f to PrintInk.copy(alpha = 0.03f),
        0.6f to PrintInk.copy(alpha = 0.22f),
        start = Offset.Zero,
        end = Offset(size.width, size.height * 0.6f),
    )
    onDrawBehind {
        val alpha = strength().coerceIn(0f, 1f)
        if (alpha > 0f) drawPath(lines, brush, alpha = alpha, style = stroke)
    }
}

/** Hills as x, y (parts of the width and height), reach and height. */
private val Hills = listOf(
    floatArrayOf(0.95f, 0.34f, 0.34f, 1.0f),
    floatArrayOf(0.66f, 0.50f, 0.26f, 0.8f),
    floatArrayOf(0.74f, 0.02f, 0.36f, 0.9f),
    floatArrayOf(0.08f, 0.62f, 0.30f, 0.6f),
)

private const val LEVELS = 9

private fun land(x: Float, y: Float, tall: Float): Float {
    var h = 0.05f * sin(x * 9f + y * 5f) + 0.04f * sin(y * 13f - x * 4f)
    for ((hx, hy, reach, height) in Hills) {
        val dx = x - hx
        val dy = (y - hy) * tall
        h += height * exp(-(dx * dx + dy * dy) / (reach * reach))
    }
    return h
}

/** Marching squares over [land]: each cell gives each level at most two short lines. */
private fun contours(size: Size, step: Float): Path {
    val path = Path()
    if (size.width <= 0f || size.height <= 0f) return path
    val cols = ceil(size.width / step).toInt()
    val rows = ceil(size.height / step).toInt()
    val tall = size.height / size.width
    val grid = Array(rows + 1) { r ->
        FloatArray(cols + 1) { c -> land(c * step / size.width, r * step / size.height, tall) }
    }
    val cuts = FloatArray(8)
    var n = 0
    fun edge(at: Float, a: Float, b: Float, x0: Float, y0: Float, x1: Float, y1: Float) {
        if ((a < at) == (b < at)) return
        val t = (at - a) / (b - a)
        cuts[n++] = (x0 + (x1 - x0) * t) * step
        cuts[n++] = (y0 + (y1 - y0) * t) * step
    }
    for (level in 1..LEVELS) {
        val at = level * 0.11f
        for (r in 0 until rows) for (c in 0 until cols) {
            n = 0
            val x = c.toFloat()
            val y = r.toFloat()
            val tl = grid[r][c]
            val tr = grid[r][c + 1]
            val br = grid[r + 1][c + 1]
            val bl = grid[r + 1][c]
            edge(at, tl, tr, x, y, x + 1, y)
            edge(at, tr, br, x + 1, y, x + 1, y + 1)
            edge(at, br, bl, x + 1, y + 1, x, y + 1)
            edge(at, bl, tl, x, y + 1, x, y)
            for (i in 0 until n step 4) {
                path.moveTo(cuts[i], cuts[i + 1])
                path.lineTo(cuts[i + 2], cuts[i + 3])
            }
        }
    }
    return path
}
