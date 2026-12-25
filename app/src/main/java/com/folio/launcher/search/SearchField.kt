package com.folio.launcher.search

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.PrintMute

private val LineBreaks = Regex("[\\r\\n\\u2028\\u2029]+")

/** Words as the field holds them: it wraps, but never keeps a line break. */
internal fun oneLine(text: String): String = text.replace(LineBreaks, " ")

/** The typed words, as large as they fit: one line, then two, then three that scroll. */
private val OneLineStyle = wordsStyle(44)
private val TwoLineStyle = wordsStyle(34)
private val ThreeLineStyle = wordsStyle(26)
private val SmallHintStyle = wordsStyle(18)

private fun wordsStyle(size: Int) = TextStyle(
    color = PrintInk,
    fontFamily = FontFamily.Serif,
    fontWeight = FontWeight.Light,
    fontSize = size.sp,
    lineHeight = (size * 1.16f).sp,
)

private fun TextMeasurer.lines(text: String, style: TextStyle, width: Int, upTo: Int): Int =
    measure(text, style, maxLines = upTo, constraints = Constraints(maxWidth = width)).lineCount

/** What will be sent, with no box around it, and the mic at its right end when Hex is there. */
@Composable
internal fun SearchField(
    query: String,
    hint: String,
    accent: Color,
    focus: FocusRequester,
    voice: VoiceSearch,
    /** A session has started from these words: nothing more can be typed or spoken into them. */
    readOnly: Boolean,
    onQueryChange: (String) -> Unit,
    /** Enter, with the words as they are now: perhaps newer than the last frame's [query]. */
    onEnter: (String) -> Unit,
    onClose: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var held by remember { mutableStateOf(TextFieldValue(query, TextRange(query.length))) }
    // Words from the mic replace the field's, with the cursor after them.
    val value = if (held.text == query) held else TextFieldValue(query, TextRange(query.length))

    // The keyboard can type and press Enter between two frames, so neither waits for [query].
    val latest = remember { arrayOf(query) }
    latest[0] = query

    fun take(next: TextFieldValue) {
        val clean = oneLine(next.text)
        if (clean != next.text) {
            // A keyboard that types its Enter instead of pressing Search: one break, at the cursor.
            val at = next.selection.start - 1
            val enter = next.text.length == latest[0].length + 1 && next.selection.collapsed &&
                next.text.getOrNull(at) == '\n' && next.text.removeRange(at, at + 1) == latest[0]
            if (enter) return onEnter(latest[0])
        }
        held = if (clean == next.text) next else TextFieldValue(clean, TextRange(clean.length))
        if (clean != latest[0]) {
            latest[0] = clean
            onQueryChange(clean)
        }
    }

    Column(modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
            BoxWithConstraints(Modifier.weight(1f)) {
                val measurer = rememberTextMeasurer()
                // A little less than the field has, for the cursor after the last letter.
                val cursorRoom = with(LocalDensity.current) { 3.dp.roundToPx() }
                val width = (constraints.maxWidth - cursorRoom).coerceAtLeast(1)
                val style = remember(query, width, measurer) {
                    when {
                        measurer.lines(query, OneLineStyle, width, 2) <= 1 -> OneLineStyle
                        measurer.lines(query, TwoLineStyle, width, 3) <= 2 -> TwoLineStyle
                        else -> ThreeLineStyle
                    }
                }
                BasicTextField(
                    value = value,
                    onValueChange = ::take,
                    modifier = Modifier
                        .fillMaxWidth()
                        .focusRequester(focus)
                        .onPreviewKeyEvent { event ->
                            // A real Enter key would write a line break in a field that wraps.
                            val enter = event.key == Key.Enter || event.key == Key.NumPadEnter
                            if (enter && event.type == KeyEventType.KeyDown && event.nativeKeyEvent.repeatCount == 0) {
                                onEnter(latest[0])
                            }
                            enter
                        }
                        .semantics {
                            customActions = listOf(
                                CustomAccessibilityAction("Close search") {
                                    onClose()
                                    true
                                },
                            )
                        },
                    readOnly = readOnly,
                    singleLine = false,
                    maxLines = 3,
                    cursorBrush = SolidColor(accent),
                    textStyle = style,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                    keyboardActions = KeyboardActions(onSearch = { onEnter(latest[0]) }),
                    decorationBox = { inner ->
                        Box(contentAlignment = Alignment.CenterStart) {
                            if (query.isEmpty()) {
                                val hintStyle = remember(hint, width, measurer) {
                                    listOf(TwoLineStyle, ThreeLineStyle)
                                        .firstOrNull { measurer.lines(hint, it, width, 2) <= 1 } ?: SmallHintStyle
                                }
                                Text(
                                    hint,
                                    style = hintStyle,
                                    color = PrintMute,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                            inner()
                        }
                    },
                )
            }
            if (voice.available) {
                MicButton(
                    listening = voice.listening,
                    enabled = !readOnly && !voice.writing,
                    accent = accent,
                    onClick = voice::toggle,
                )
            }
        }
        val message = if (voice.writing) "Writing…" else voice.message
        if (message.isNotEmpty()) {
            Text(
                message,
                color = PrintMute,
                fontSize = 14.sp,
                modifier = Modifier
                    .padding(top = 4.dp)
                    .semantics { liveRegion = LiveRegionMode.Polite },
            )
        }
    }
}

@Composable
private fun MicButton(listening: Boolean, enabled: Boolean, accent: Color, onClick: () -> Unit) {
    val ink = when {
        listening -> accent
        enabled -> PrintInk
        else -> PrintMute.copy(alpha = 0.5f)
    }
    Box(
        Modifier
            .padding(start = 8.dp)
            .size(48.dp)
            .clip(CircleShape)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .semantics { contentDescription = if (listening) "Stop" else "Speak" },
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.size(26.dp)) {
            val w = size.width
            val line = Stroke(width = w * 0.08f, cap = StrokeCap.Round)
            drawRoundRect(
                color = ink,
                topLeft = Offset(w * 0.36f, w * 0.06f),
                size = Size(w * 0.28f, w * 0.52f),
                cornerRadius = CornerRadius(w * 0.14f),
            )
            drawArc(
                color = ink,
                startAngle = 0f,
                sweepAngle = 180f,
                useCenter = false,
                topLeft = Offset(w * 0.2f, w * 0.16f),
                size = Size(w * 0.6f, w * 0.6f),
                style = line,
            )
            drawLine(ink, Offset(w * 0.5f, w * 0.76f), Offset(w * 0.5f, w * 0.94f), line.width, StrokeCap.Round)
        }
    }
}
