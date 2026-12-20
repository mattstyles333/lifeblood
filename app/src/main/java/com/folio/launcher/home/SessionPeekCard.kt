package com.folio.launcher.home

import android.view.HapticFeedbackConstants
import android.view.View
import android.view.WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
import android.view.WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupProperties
import com.folio.launcher.data.BoardSession
import com.folio.launcher.data.MotionSpeed
import com.folio.launcher.data.PeekData
import com.folio.launcher.data.PeekTotalsText
import com.folio.launcher.data.SessionState
import com.folio.launcher.ui.*
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

internal class RowPeek(private val view: View) {
    class Hold(val row: BoardSession) {
        var reading by mutableStateOf(true)
        var data by mutableStateOf<PeekData?>(null)
    }

    var active by mutableStateOf<Hold?>(null)
        private set
    var armed by mutableStateOf(false)
        private set

    fun start(row: BoardSession) {
        armed = false
        active = Hold(row)
        view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
    }

    fun arm(value: Boolean) {
        if (value && !armed) view.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
        armed = value
    }

    fun close() {
        active = null
    }
}

@Composable
internal fun SessionPeekCard(
    preview: RowPeek,
    peekOnce: suspend (String, String) -> PeekData?,
    speed: MotionSpeed,
    still: Boolean,
) {
    val active = preview.active
    // Keep the outgoing drawing, never the read, through the fade.
    var outgoing by remember { mutableStateOf<RowPeek.Hold?>(null) }
    val alpha = remember { Animatable(0f) }
    LaunchedEffect(active) {
        if (active != null) {
            active.data = peekOnce(active.row.openId, active.row.rootId)
            active.reading = false
        }
    }
    LaunchedEffect(active, still) {
        if (active != null) {
            outgoing = active
            if (still) alpha.snapTo(1f) else alpha.animateTo(1f, tween((150 * speed.scale).toInt()))
        } else {
            if (!still && outgoing != null) alpha.animateTo(0f, tween(100))
            outgoing = null
        }
    }
    val hold = active ?: outgoing?.takeUnless { still } ?: return
    // The list's parent is inset below the clock. Draw across the window without taking focus.
    Popup(
        alignment = Alignment.Center,
        properties = PopupProperties(flags = FLAG_NOT_FOCUSABLE or FLAG_NOT_TOUCHABLE),
    ) {
        Box(
            Modifier.fillMaxSize().clearAndSetSemantics {}
                .graphicsLayer { this.alpha = if (still) 1f else alpha.value }
                .background(VoidBlack.copy(alpha = 0.5f)).padding(horizontal = 16.dp),
            contentAlignment = Alignment.Center,
        ) {
            Box(Modifier.fillMaxHeight(0.7f), contentAlignment = Alignment.Center) {
                Column(
                    Modifier.fillMaxWidth().graphicsLayer {
                        if (!still && active != null) {
                            scaleX = 0.96f + 0.04f * alpha.value
                            scaleY = scaleX
                        }
                    }.background(DocketPaper, RoundedCornerShape(FrostCorner)).padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    PeekBody(hold)
                    Text(
                        if (preview.armed) "Release to open" else "Release to close · slide up to open",
                        style = LifeMetaStyle, color = if (preview.armed) PrintInk else FrostMute,
                    )
                }
            }
        }
    }
}

@Composable
private fun ColumnScope.PeekBody(hold: RowPeek.Hold) {
    val row = hold.row
    val data = hold.data
    Text(row.title, style = DocketTitleStyle, color = PrintInk, maxLines = 2, overflow = TextOverflow.Ellipsis)
    Text(remember(row) { previewMeta(row) }, style = LifeMetaStyle, color = FrostMute, maxLines = 2)
    if (row.state == SessionState.Working) {
        row.todoTotal?.takeIf { it > 0 }?.let { total ->
            val done = (row.todoDone ?: 0).coerceIn(0, total)
            Text("$done of $total", style = LifeMetaStyle, color = FrostMute)
            Box(Modifier.fillMaxWidth().height(1.6.dp).background(FrostMute.copy(alpha = 0.25f))) {
                Spacer(Modifier.fillMaxHeight().fillMaxWidth(done.toFloat() / total).background(PassRun))
            }
        }
        row.nowLine?.let {
            Text(it, style = LifeMetaStyle, fontFamily = FontFamily.Monospace, color = PrintInk, maxLines = 1)
        }
    }
    if (row.state == SessionState.NeedsYou) {
        data?.asks.orEmpty().flatMap { ask ->
            ask.fields.map { it.title.ifBlank { ask.title } }.ifEmpty { listOf(ask.title) }
        }.take(2).forEach {
            Text(it, style = DocketReadStyle, color = PrintInk, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
    val said = data?.takeUnless { it.saidFailed }?.said ?: row.saidLine
    if (!said.isNullOrBlank()) {
        Text(
            said,
            Modifier.weight(1f, fill = false).drawWithContent {
                drawContent()
                drawRect(Brush.verticalGradient(
                    listOf(Color.Transparent, DocketPaper),
                    startY = (size.height - 14.dp.toPx()).coerceAtLeast(0f),
                    endY = size.height,
                ))
            },
            style = DocketReadStyle, color = PrintInk, maxLines = 12,
        )
    }
    if (hold.reading || data == null || data.saidFailed || data.asksFailed) {
        Text(if (hold.reading) "Reading…" else "Couldn't read · showing what's saved",
            style = LifeMetaStyle, color = FrostMute)
    }
}

private fun previewMeta(row: BoardSession): String {
    val now = System.currentTimeMillis()
    fun minutes(start: Long?) = "${(now - (start ?: row.sinceMs)).coerceAtLeast(0) / 60_000}m"
    val state = when (row.state) {
        SessionState.NeedsYou -> "Needs you ${minutes(row.waitingSinceMs)}"
        SessionState.Working -> "Running ${minutes(row.startedMs)}"
        SessionState.Failed -> "Failed ${passAgo(now - (row.finishedMs ?: row.sinceMs))}"
        SessionState.Done -> {
            val end = Instant.ofEpochMilli(row.finishedMs ?: row.sinceMs).atZone(ZoneId.systemDefault())
            "Finished ${end.format(DateTimeFormatter.ofPattern("HH:mm"))}"
        }
    }
    val tokens = PeekTotalsText.tokens(row.tokensTotal)?.let { "$it tokens" }
    return listOfNotNull(row.project, state, tokens).joinToString(" · ")
}
