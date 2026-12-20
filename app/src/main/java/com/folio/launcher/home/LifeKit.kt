package com.folio.launcher.home

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.window.Dialog
import com.folio.launcher.ui.*

/** LifePage: a weighted spacer pins the foot until the page needs to scroll. */
@Composable
internal fun LifePage(content: @Composable ColumnScope.() -> Unit) {
    BoxWithConstraints(
        Modifier.fillMaxSize().safeDrawingPadding().padding(16.dp, 24.dp, 16.dp, 16.dp),
    ) {
        val viewport = maxHeight
        Column(Modifier.verticalScroll(rememberScrollState())) {
            Column(Modifier.fillMaxWidth().heightIn(min = viewport), content = content)
        }
    }
}

/** Life inset: words off the glass meet the words on it. */
internal fun Modifier.lifeInset() = padding(horizontal = 12.dp)

/** LifeHeader: a single caption with room for a quiet action at the far edge. */
@Composable
internal fun LifeHeader(caption: String, trailing: (@Composable () -> Unit)? = null) {
    Row(Modifier.fillMaxWidth().height(48.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(caption, Modifier.weight(1f).lifeInset(), style = LifeMetaStyle, color = FrostMute,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
        trailing?.invoke()
    }
}

/** LifeLead: the big fact and its two lines; a title alone when the fact is missing. */
@Composable
internal fun LifeLead(display: String? = null, title: String? = null, meta: String? = null) {
    Column(Modifier.lifeInset(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        if (display != null) Text(display, style = LifeDisplayStyle, color = PrintInk,
            maxLines = 2, overflow = TextOverflow.Ellipsis)
        if (title != null) Text(title, style = LifeTitleStyle, color = PrintInk)
        if (meta != null) Text(meta, style = LifeMetaStyle, color = FrostMute)
    }
}

/** LifeLabel: a sentence-case label with the gap above its plate. */
@Composable
internal fun LifeLabel(text: String) {
    Text(text, Modifier.lifeInset().padding(bottom = 8.dp).semantics { heading() },
        style = LifeMetaStyle, color = FrostMute)
}

/** LifePlate: one sheet of glass for a group of rows. */
@Composable
internal fun LifePlate(content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxWidth().frostPlate().padding(horizontal = 12.dp, vertical = 4.dp),
        content = content)
}

/** CheckRow: the time, task and disc together make one checkbox. */
@Composable
internal fun CheckRow(
    time: String, label: String, done: Boolean, next: Boolean, enabled: Boolean,
    onToggle: (Boolean) -> Unit,
) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 56.dp)
            .semantics(mergeDescendants = true) { if (next) stateDescription = "Next" }
            .drawBehind {
                if (next) {
                    // Centre the stroke 4.5 dp from the plate edge, outside the row.
                    val inset = 7.5.dp.toPx()
                    val x = if (layoutDirection == LayoutDirection.Ltr) -inset else size.width + inset
                    val half = 10.5.dp.toPx() // round caps supply the remaining 3 dp
                    drawLine(PrintInk, Offset(x, center.y - half), Offset(x, center.y + half),
                        3.dp.toPx(), StrokeCap.Round)
                }
            }
            .toggleable(done, enabled = enabled, role = Role.Checkbox, onValueChange = onToggle),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(time, Modifier.width(56.dp), style = LifeTimeStyle, color = if (next) PrintInk else FrostMute)
        Text(label, Modifier.weight(1f), style = LifeRowStyle, color = if (done) FrostMute else PrintInk,
            fontWeight = if (next) FontWeight.Medium else FontWeight.Normal)
        CheckDisc(done, next)
    }
}

/** CheckDisc: a stronger ring for next, a tick cut out of ink for done. */
@Composable
internal fun CheckDisc(done: Boolean, next: Boolean = false, diameter: androidx.compose.ui.unit.Dp = 28.dp) {
    Canvas(Modifier.size(diameter)) {
        if (done) {
            drawCircle(PrintInk)
            val tick = Path().apply {
                val unit = size.width / 28
                moveTo(7 * unit, 14 * unit)
                lineTo(12 * unit, 19 * unit)
                lineTo(21 * unit, 9 * unit)
            }
            drawPath(tick, VoidBlack, style = Stroke(2.dp.toPx()))
        } else {
            val width = (if (next) 2.dp else 1.5.dp).toPx()
            drawCircle(if (next) PrintInk else FrostMute, radius = (size.width - width) / 2,
                style = Stroke(width))
        }
    }
}

/** Stat: a reading over its quiet label. */
@Composable
internal fun Stat(value: String, label: String, modifier: Modifier = Modifier) {
    Column(modifier.semantics(mergeDescendants = true) {}) {
        Text(value, style = LifeStatStyle, color = PrintInk)
        Text(label, style = LifeMetaStyle, color = FrostMute)
    }
}

/** QuietButton: its own padding supplies the inset; omit the start on an already inset line. */
@Composable
internal fun QuietButton(text: String, onClick: () -> Unit, enabled: Boolean = true, insetStart: Boolean = false) {
    Box(
        Modifier.heightIn(min = 48.dp).clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .padding(start = if (insetStart) 0.dp else 12.dp, end = 12.dp),
        contentAlignment = Alignment.CenterStart,
    ) {
        Text(text, style = DocketButtonStyle, color = if (enabled) PrintInk else FrostMute)
    }
}

/** Slab: the page's one filled action. */
@Composable
internal fun Slab(text: String, onClick: () -> Unit, enabled: Boolean = true) {
    Box(
        Modifier.fillMaxWidth().height(56.dp).clip(RoundedCornerShape(FrostCorner))
            .background(if (enabled) PrintInk else PrintInk.copy(alpha = 0.3f))
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, style = DocketButtonStyle, color = if (enabled) VoidBlack else FrostMute)
    }
}

/** LineField: the cursor and the stronger rule show where the next word goes. */
@Composable
internal fun LineField(
    value: String, onValueChange: (String) -> Unit, placeholder: String, style: TextStyle,
    maxLines: Int, enabled: Boolean = true,
    modifier: Modifier = Modifier, restingLineAlpha: Float = 0.24f,
) {
    var focused by remember { mutableStateOf(false) }
    BasicTextField(
        value = value,
        onValueChange = onValueChange,
        enabled = enabled,
        singleLine = maxLines == 1,
        maxLines = maxLines,
        textStyle = style.copy(color = PrintInk),
        cursorBrush = SolidColor(PrintInk),
        modifier = modifier.fillMaxWidth().heightIn(min = 48.dp)
            .semantics { if (value.isEmpty()) contentDescription = placeholder }
            .onFocusChanged { focused = it.isFocused }
            .drawBehind {
                val width = 1.dp.toPx()
                val y = size.height - width / 2
                drawLine(PrintInk.copy(alpha = if (focused) 0.6f else restingLineAlpha),
                    Offset(0f, y), Offset(size.width, y), width)
            },
    ) { field ->
        Box(Modifier.padding(vertical = 12.dp)) {
            if (value.isEmpty()) Text(placeholder, Modifier.clearAndSetSemantics {},
                style = style, color = FrostMute)
            field()
        }
    }
}

/** LifeDialog: paper, optional rows, then the confirm slab and a quiet way back. */
@Composable
internal fun LifeDialog(
    title: String,
    body: String? = null,
    confirm: (@Composable () -> Unit)? = null,
    dismiss: String,
    onDismiss: () -> Unit,
    content: (@Composable ColumnScope.() -> Unit)? = null,
) {
    Dialog(onDismissRequest = onDismiss) {
        Column(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(FrostCorner)).background(DocketPaper)
                .verticalScroll(rememberScrollState()).padding(24.dp),
        ) {
            Text(title, Modifier.semantics { heading() }, style = LifeTitleStyle, color = PrintInk)
            if (body != null) Text(body, Modifier.padding(top = 4.dp), style = LifeMetaStyle, color = FrostMute)
            content?.invoke(this)
            Spacer(Modifier.height(24.dp))
            confirm?.invoke()
            Box(Modifier.align(Alignment.End)) { QuietButton(dismiss, onDismiss) }
        }
    }
}
