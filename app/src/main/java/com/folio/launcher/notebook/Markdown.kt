package com.folio.launcher.notebook

import android.content.Intent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.*
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import androidx.core.net.toUri
import com.folio.launcher.home.CheckDisc
import com.folio.launcher.ui.*

private enum class Mark { Plain, Bold, Italic, Code, Url }
private data class Span(val text: String, val mark: Mark)
private data class Block(val prefix: String, val spans: List<Span>) {
    val heading get() = prefix == "## "
    val list get() = prefix.isNotEmpty() && !heading
}

private val prefix = Regex("""^(?:## |- \[[ x]\] |- |[0-9]+\. )""")
// No recursive constructs or backtracking across delimiters. Unsupported marks stay literal.
private val inline = Regex("""https?://[^\s<>]+|`[^`]+`|\*\*[^*]+\*\*|(?<!\*)\*[^*]+\*(?!\*)""")

private fun block(line: String): Block {
    val start = prefix.find(line)?.value.orEmpty()
    val spans = buildList {
        var pos = start.length
        for (match in inline.findAll(line, pos)) {
            if (pos < match.range.first) add(Span(line.substring(pos, match.range.first), Mark.Plain))
            val token = match.value
            val span = when {
                token.startsWith("**") -> Span(token.substring(2, token.length - 2), Mark.Bold)
                token.startsWith('*') -> Span(token.substring(1, token.lastIndex), Mark.Italic)
                token.startsWith('`') -> Span(token.substring(1, token.lastIndex), Mark.Code)
                else -> Span(token.trimEnd('.', ',', ';', '!', '?', ')'), Mark.Url)
            }
            add(span)
            pos = if (span.mark == Mark.Url) match.range.first + span.text.length else match.range.last + 1
        }
        if (pos < line.length) add(Span(line.substring(pos), Mark.Plain))
    }
    return Block(start, spans)
}

internal fun preview(text: String) = block(text.lineSequence().first()).spans.joinToString("") { it.text }

@Composable
internal fun Markdown(text: String, modifier: Modifier = Modifier) {
    val blocks = remember(text) { text.lineSequence().filterNot { it.isBlank() }.map(::block).toList() }
    val context = LocalContext.current
    LazyColumn(modifier) {
        itemsIndexed(blocks) { index, current ->
            val previous = blocks.getOrNull(index - 1)
            val gap = when {
                current.heading -> 24
                previous == null -> 0
                previous.heading -> 8
                previous.list && current.list -> 4
                else -> 12
            }
            Row(Modifier.padding(top = gap.dp)) {
                when (current.prefix) {
                    "", "## " -> Unit
                    "- " -> Text("•", Modifier.width(20.dp), style = DocketReadStyle, color = PrintInk)
                    "- [ ] ", "- [x] " -> {
                        val done = current.prefix == "- [x] "
                        Box(Modifier.padding(top = 3.dp, end = 6.dp).semantics {
                            contentDescription = if (done) "Done" else "Not done"
                        }) { CheckDisc(done, diameter = 18.dp) }
                    }
                    else -> Text(current.prefix.trimEnd(), Modifier.widthIn(min = 24.dp),
                        style = DocketReadStyle, color = PrintInk)
                }
                val body = remember(current, context) {
                    buildAnnotatedString {
                        for ((value, mark) in current.spans) when (mark) {
                            Mark.Plain -> append(value)
                            Mark.Bold -> withStyle(SpanStyle(fontWeight = FontWeight.SemiBold)) { append(value) }
                            Mark.Italic -> withStyle(SpanStyle(fontStyle = FontStyle.Italic)) { append(value) }
                            Mark.Code -> withStyle(LifeTimeStyle.toSpanStyle()) { append(value) }
                            Mark.Url -> {
                                val style = SpanStyle(color = PrintInk, textDecoration = TextDecoration.Underline)
                                val link = LinkAnnotation.Url(value, TextLinkStyles(style)) {
                                    runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, value.toUri())) }
                                }
                                withLink(link) { append(value) }
                            }
                        }
                    }
                }
                Text(body, Modifier.weight(1f).semantics { if (current.heading) heading() },
                    style = if (current.heading) LifeTitleStyle else DocketReadStyle, color = PrintInk)
            }
        }
    }
}
