package com.folio.launcher.search

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.launcher.data.AskProject
import com.folio.launcher.data.LaunchableApp
import com.folio.launcher.data.SearchHint
import com.folio.launcher.data.SearchRoute
import com.folio.launcher.home.SearchGlyph
import com.folio.launcher.home.menuAnchor
import com.folio.launcher.home.rememberMenuAnchor
import com.folio.launcher.ui.AppIcon
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.PrintMute
import com.folio.launcher.ui.VoidBlack

/** The page's side margin; the typed words above share it. */
internal val SearchMargin = 20.dp

/** The top row's icon; smaller icons sit in the same column, so every name starts at one edge. */
private val IconColumn = 64.dp

private class LastQuery(var value: String)

/**
 * The Apps page. The large row is what Enter opens. What Jev finds later ([hint]) goes under
 * everything already here, so no row moves for it.
 */
@Composable
internal fun AppsPage(
    found: SearchFound,
    hint: SearchHint,
    list: LazyListState,
    webIcon: ImageBitmap?,
    musicIcon: ImageBitmap?,
    /** Where a tap on an answer takes the words. */
    answerNext: String,
    saturation: Float,
    failure: String,
    onLaunch: (LaunchableApp) -> Unit,
    onMenu: (LaunchableApp, Rect) -> Unit,
    onGoogle: () -> Unit,
    onAnswer: () -> Unit,
    onMusic: (String) -> Unit,
) {
    // New words start at the top row, in the same frame, wherever the last list was scrolled to.
    val last = remember { LastQuery(found.query) }
    SideEffect {
        if (last.value != found.query) {
            last.value = found.query
            list.requestScrollToItem(0)
        }
    }
    val live = hint.takeIf { found.query.isNotEmpty() && it.query == found.query }
    val jevApp = live?.app?.takeUnless(found::lists)
    val jevAnswer = live?.takeIf { found.answer == null && it.route == SearchRoute.Answer }
    val music = live?.route as? SearchRoute.Music
    Box(Modifier.fillMaxSize()) {
        LazyColumn(
            state = list,
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(top = 8.dp, bottom = 12.dp),
        ) {
            found.answer?.let { answer ->
                item(key = "answer") { AnswerLine(answer, false, answerNext, onAnswer) }
            }
            if (found.google) {
                item(key = "google") {
                    PlaceRow(webIcon, "Search Google", found.query, top = true, saturation, onGoogle)
                }
            }
            found.top?.let { app ->
                item(key = app.key) { FoundRow(app, top = true, saturation, onLaunch, onMenu) }
            }
            items(found.rest, key = { it.key }) { app -> FoundRow(app, top = false, saturation, onLaunch, onMenu) }
            if (jevApp != null) {
                item(key = jevApp.key) { FoundRow(jevApp, top = false, saturation, onLaunch, onMenu) }
            }
            if (jevAnswer != null) {
                item(key = "jev-answer") {
                    AnswerLine(jevAnswer.answer, jevAnswer.answering, answerNext, onAnswer)
                }
            }
            if (music != null) {
                item(key = "jev-music") {
                    PlaceRow(musicIcon, "Play on Spotify", music.term, top = false, saturation) { onMusic(music.term) }
                }
            }
        }
        // Over the list's foot, not in it: a failure moves no row.
        if (failure.isNotEmpty()) {
            Box(
                Modifier
                    .align(Alignment.BottomStart)
                    .fillMaxWidth()
                    .background(VoidBlack)
                    .padding(horizontal = SearchMargin, vertical = 8.dp),
            ) { StatusLine(failure) }
        }
    }
}

@Composable
private fun FoundRow(
    app: LaunchableApp,
    top: Boolean,
    saturation: Float,
    onLaunch: (LaunchableApp) -> Unit,
    onMenu: (LaunchableApp, Rect) -> Unit,
) {
    val anchor = rememberMenuAnchor()
    RowFrame(
        top = top,
        title = app.label,
        detail = null,
        modifier = Modifier
            .menuAnchor(anchor)
            .combinedClickable(
                onLongClickLabel = "Shortcuts",
                // The menu buzzes as it opens; a hold that drifted opens none, so no buzz.
                hapticFeedbackEnabled = false,
                onClick = { onLaunch(app) },
                onLongClick = { if (!anchor.dragged) onMenu(app, anchor.bounds()) },
            ),
    ) { size ->
        AppIcon(
            bitmap = app.icon,
            contentDescription = null,
            saturation = saturation,
            paused = app.paused,
            modifier = size.clip(CircleShape),
        )
    }
}

/** A row that takes the words somewhere else: Google, or Spotify. */
@Composable
private fun PlaceRow(
    icon: ImageBitmap?,
    title: String,
    detail: String,
    top: Boolean,
    saturation: Float,
    onClick: () -> Unit,
) {
    RowFrame(top, title, detail, Modifier.clickable(role = Role.Button, onClick = onClick)) { size ->
        if (icon != null) {
            AppIcon(icon, contentDescription = null, saturation = saturation, modifier = size.clip(CircleShape))
        } else {
            Box(
                size
                    .clip(CircleShape)
                    .background(Color.White.copy(alpha = 0.12f)),
                contentAlignment = Alignment.Center,
            ) {
                SearchGlyph(color = PrintInk, modifier = Modifier.size(if (top) 26.dp else 16.dp))
            }
        }
    }
}

@Composable
private fun RowFrame(
    top: Boolean,
    title: String,
    detail: String?,
    modifier: Modifier,
    icon: @Composable (Modifier) -> Unit,
) {
    Row(
        modifier
            .fillMaxWidth()
            .padding(horizontal = SearchMargin, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.width(IconColumn), contentAlignment = Alignment.Center) {
            icon(Modifier.size(if (top) IconColumn else 40.dp))
        }
        Spacer(Modifier.width(16.dp))
        Column(Modifier.weight(1f)) {
            Text(
                title,
                color = PrintInk,
                fontSize = if (top) 26.sp else 18.sp,
                lineHeight = if (top) 32.sp else 24.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            if (detail != null) {
                Text(detail, color = PrintMute, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

/** An answer, set like the quote on the print. */
@Composable
private fun AnswerLine(answer: String, answering: Boolean, next: String, onClick: () -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .clickable(enabled = !answering, role = Role.Button, onClick = onClick)
            .padding(horizontal = SearchMargin, vertical = 12.dp),
    ) {
        // A sum or a time is a few letters and reads large; a sentence reads as one.
        val short = answer.length <= 24
        Text(
            text = if (answering) "…" else answer,
            color = if (answering) PrintMute else PrintInk,
            fontFamily = FontFamily.Serif,
            fontWeight = FontWeight.Light,
            fontSize = if (short) 26.sp else 18.sp,
            lineHeight = if (short) 32.sp else 26.sp,
        )
        if (!answering) Text(next, color = PrintMute, fontSize = 14.sp, modifier = Modifier.padding(top = 4.dp))
    }
}

/** A page with one filled button at its foot; [content] sits above it and scrolls if it must. */
@Composable
internal fun SendPage(
    button: String?,
    enabled: Boolean,
    status: String,
    onSend: () -> Unit,
    content: @Composable ColumnScope.() -> Unit = {},
) {
    Column(
        Modifier
            .fillMaxSize()
            .padding(horizontal = SearchMargin, vertical = 12.dp),
        verticalArrangement = Arrangement.Bottom,
    ) {
        Column(
            Modifier
                .weight(1f, fill = false)
                .fillMaxWidth()
                .verticalScroll(rememberScrollState()),
            content = content,
        )
        if (status.isNotEmpty()) Box(Modifier.padding(vertical = 8.dp)) { StatusLine(status) }
        if (button != null) {
            Box(
                Modifier
                    .padding(top = 4.dp)
                    .fillMaxWidth()
                    .heightIn(min = 56.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(PrintInk.copy(alpha = if (enabled) 1f else 0.4f))
                    .clickable(enabled = enabled, role = Role.Button, onClick = onSend)
                    .padding(horizontal = 18.dp, vertical = 14.dp),
                contentAlignment = Alignment.CenterStart,
            ) {
                Text(
                    button,
                    color = VoidBlack,
                    fontSize = 18.sp,
                    fontWeight = FontWeight.Medium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

/** The projects a new OpenCode session can start in. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun ProjectPick(projects: List<AskProject>, picked: String?, enabled: Boolean, onPick: (String) -> Unit) {
    if (projects.isEmpty()) {
        StatusLine("Open OpenCode to start a session.")
        return
    }
    Text("Start in", color = PrintMute, fontSize = 14.sp)
    FlowRow(Modifier.selectableGroup(), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
        projects.forEach { project ->
            val on = project.directory == picked
            val ink = if (on) PrintInk else PrintMute
            Row(
                Modifier
                    .heightIn(min = 48.dp)
                    .selectable(selected = on, enabled = enabled, role = Role.RadioButton) { onPick(project.directory) },
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Canvas(Modifier.size(12.dp)) {
                    val line = 1.5.dp.toPx()
                    drawCircle(ink, radius = (size.minDimension - line) / 2f, style = Stroke(line))
                    if (on) drawCircle(ink, radius = size.minDimension * 0.24f)
                }
                Spacer(Modifier.width(8.dp))
                Text(project.label, color = ink, fontSize = 18.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

@Composable
private fun StatusLine(text: String) {
    Text(
        text,
        color = PrintInk,
        fontSize = 14.sp,
        modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
    )
}
