package com.folio.launcher.search

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.layout.onPlaced
import androidx.compose.ui.layout.positionInParent
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.util.lerp
import com.folio.launcher.data.AiKind
import com.folio.launcher.data.SearchTarget
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.PrintMute
import kotlin.math.abs
import kotlin.math.floor

/** Where the typed words go: [target], or this phone's apps when it is null. */
@Immutable
internal data class SearchTab(val target: SearchTarget?) {
    val name: String
        get() = when (target) {
            null -> "Apps"
            SearchTarget.Web -> "Google"
            SearchTarget.Maps -> "Maps"
            is SearchTarget.Ai -> target.kind.label
        }

    /** The empty field's words. */
    val hint: String
        get() = when (target) {
            null -> "Search apps"
            SearchTarget.Web, SearchTarget.Maps -> "Search $name"
            is SearchTarget.Ai -> "Ask $name"
        }

    val openCode: Boolean get() = (target as? SearchTarget.Ai)?.kind == AiKind.OpenCode
}

internal fun searchTabs(targets: List<SearchTarget>): List<SearchTab> =
    listOf(SearchTab(null)) + targets.map(::SearchTab)

/**
 * The tabs to show now that [available] changed under an open Search. Off Apps nothing already
 * there moves or goes, so the page on screen is never swapped for another place's: OpenCode, always
 * last, may only join the end.
 */
internal fun List<SearchTab>.follow(available: List<SearchTab>, onApps: Boolean): List<SearchTab> = when {
    onApps -> available
    any { it.openCode } -> this
    else -> this + available.filter { it.openCode }
}

/**
 * The row above the keyboard. [position] is the pager's, in tabs, and is read in draw only: the mark
 * and the ink follow the finger without recomposing. Tabs share the width, and scroll once their
 * names need more.
 */
@Composable
internal fun SearchTabRow(
    tabs: List<SearchTab>,
    selected: Int,
    position: () -> Float,
    accent: Color,
    still: Boolean,
    onSelect: (Int) -> Unit,
    modifier: Modifier = Modifier,
) {
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val share = maxWidth / tabs.size.coerceAtLeast(1)
        val scroll = rememberScrollState()
        // Each tab's centre in the row, as last placed.
        val centres = remember { mutableStateMapOf<Int, Float>() }
        LaunchedEffect(selected, scroll.maxValue) {
            val centre = centres[selected] ?: return@LaunchedEffect
            val to = (centre - scroll.viewportSize / 2f).toInt().coerceIn(0, scroll.maxValue)
            if (still) scroll.scrollTo(to) else scroll.animateScrollTo(to)
        }
        Row(
            Modifier
                .horizontalScroll(scroll)
                .selectableGroup()
                .drawBehind {
                    val at = position().coerceIn(0f, tabs.lastIndex.toFloat())
                    val from = floor(at).toInt()
                    val a = centres[from] ?: return@drawBehind
                    val b = centres[from + 1] ?: a
                    val mark = Size(40.dp.toPx(), 3.dp.toPx())
                    drawRoundRect(
                        color = accent,
                        topLeft = Offset(lerp(a, b, at - from) - mark.width / 2f, size.height - mark.height),
                        size = mark,
                        cornerRadius = CornerRadius(mark.height / 2f),
                    )
                },
        ) {
            tabs.forEachIndexed { i, tab ->
                val ink = { lerp(PrintInk, PrintMute, abs(position() - i).coerceIn(0f, 1f)) }
                Column(
                    Modifier
                        .onPlaced { centres[i] = it.positionInParent().x + it.size.width / 2f }
                        .widthIn(min = share.coerceAtLeast(48.dp))
                        .heightIn(min = 60.dp)
                        .selectable(selected = i == selected, role = Role.Tab) { onSelect(i) }
                        .padding(start = 6.dp, end = 6.dp, top = 8.dp, bottom = 10.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Canvas(Modifier.size(22.dp)) { tabGlyph(tab.target, ink()) }
                    Spacer(Modifier.height(4.dp))
                    BasicText(
                        text = tab.name,
                        style = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.Medium),
                        maxLines = 1,
                        softWrap = false,
                        color = { ink() },
                    )
                }
            }
        }
    }
}

/** One drawn set: the same line for every place, so no brand's icon outshouts the others. */
private fun DrawScope.tabGlyph(target: SearchTarget?, ink: Color) {
    val w = size.width
    val line = Stroke(width = w * 0.085f, cap = StrokeCap.Round, join = StrokeJoin.Round)
    when (target) {
        null -> for (x in 0..1) for (y in 0..1) {
            drawRoundRect(
                color = ink,
                topLeft = Offset(w * (0.12f + 0.44f * x), w * (0.12f + 0.44f * y)),
                size = Size(w * 0.32f, w * 0.32f),
                cornerRadius = CornerRadius(w * 0.08f),
                style = line,
            )
        }
        SearchTarget.Web -> {
            drawArc(
                color = ink,
                startAngle = 0f,
                sweepAngle = 315f,
                useCenter = false,
                topLeft = Offset(w * 0.14f, w * 0.14f),
                size = Size(w * 0.72f, w * 0.72f),
                style = line,
            )
            drawLine(ink, Offset(w * 0.54f, w * 0.5f), Offset(w * 0.86f, w * 0.5f), line.width, StrokeCap.Round)
        }
        SearchTarget.Maps -> {
            drawPath(
                Path().apply {
                    moveTo(w * 0.5f, w * 0.94f)
                    cubicTo(w * 0.32f, w * 0.70f, w * 0.18f, w * 0.56f, w * 0.18f, w * 0.38f)
                    cubicTo(w * 0.18f, w * 0.20f, w * 0.32f, w * 0.07f, w * 0.5f, w * 0.07f)
                    cubicTo(w * 0.68f, w * 0.07f, w * 0.82f, w * 0.20f, w * 0.82f, w * 0.38f)
                    cubicTo(w * 0.82f, w * 0.56f, w * 0.68f, w * 0.70f, w * 0.5f, w * 0.94f)
                    close()
                },
                ink,
                style = line,
            )
            drawCircle(ink, w * 0.11f, Offset(w * 0.5f, w * 0.38f))
        }
        is SearchTarget.Ai -> if (target.kind == AiKind.OpenCode) {
            drawPath(
                Path().apply {
                    moveTo(w * 0.32f, w * 0.24f)
                    lineTo(w * 0.06f, w * 0.5f)
                    lineTo(w * 0.32f, w * 0.76f)
                    moveTo(w * 0.68f, w * 0.24f)
                    lineTo(w * 0.94f, w * 0.5f)
                    lineTo(w * 0.68f, w * 0.76f)
                },
                ink,
                style = line,
            )
        } else {
            drawPath(
                Path().apply {
                    val c = w * 0.5f
                    moveTo(c, w * 0.05f)
                    quadraticTo(w * 0.56f, w * 0.44f, w * 0.95f, c)
                    quadraticTo(w * 0.56f, w * 0.56f, c, w * 0.95f)
                    quadraticTo(w * 0.44f, w * 0.56f, w * 0.05f, c)
                    quadraticTo(w * 0.44f, w * 0.44f, c, w * 0.05f)
                    close()
                },
                ink,
                style = line,
            )
        }
    }
}
