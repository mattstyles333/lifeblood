package com.folio.launcher.home

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import com.folio.launcher.health.HealthDayStats
import com.folio.launcher.health.SleepNight
import com.folio.launcher.ui.*
import java.time.*
import kotlin.math.roundToInt

private val shades = listOf(PrintInk, PrintInk.copy(alpha = .75f), PrintInk.copy(alpha = .5f), PrintInk.copy(alpha = .25f))
private val plain = PrintInk.copy(alpha = .6f)
private val earlier = PrintInk.copy(alpha = .45f)

private fun SleepNight.fractions(): FloatArray {
    val parts = intArrayOf(deepMin ?: 0, remMin ?: 0, lightMin ?: 0, awakeMin ?: 0)
    val total = parts.sum()
    return if (total == 0) floatArrayOf() else FloatArray(4) { parts[it].toFloat() / total }
}

@Composable
internal fun StageBar(night: SleepNight) {
    val parts = remember(night) { night.fractions() }
    if (parts.isEmpty()) return
    val summary = listOfNotNull(night.deepMin?.let { "Deep $it min" }, night.remMin?.let { "REM $it min" },
        night.lightMin?.let { "Light $it min" }, night.awakeMin?.let { "Awake $it min" }).joinToString()
    Canvas(Modifier.fillMaxWidth().height(6.dp).clip(CircleShape).semantics { contentDescription = summary }) {
        var x = 0f
        for (i in parts.indices) {
            val width = size.width * parts[i]
            drawRect(shades[i], Offset(x, 0f), Size(width, size.height))
            x += width
        }
    }
}

@Composable
internal fun Trend(label: String, values: List<Long?>, bars: Boolean) {
    val known = values.filterNotNull()
    if (known.isEmpty()) return
    val low = known.min()
    val high = known.max()
    val last = values.indexOfLast { it != null }
    val summary = "$label, last ${values.size} days, $low to $high" +
        (values.last()?.let { ", today $it" } ?: "")
    Canvas(Modifier.fillMaxWidth().height(28.dp).semantics { contentDescription = summary }) {
        val step = size.width / values.size
        val radius = 2.dp.toPx()
        var previous = Offset.Unspecified
        for (i in values.indices) {
            val value = values[i]
            if (value == null) {
                previous = Offset.Unspecified
                continue
            }
            val x = step * (i + .5f)
            if (bars) {
                val height = size.height * value / high.coerceAtLeast(1)
                drawRect(if (i == values.lastIndex) PrintInk else earlier,
                    Offset(x - step * .35f, size.height - height), Size(step * .7f, height))
            } else {
                val fraction = if (high == low) .5f else (value - low).toFloat() / (high - low)
                val point = Offset(x.coerceIn(radius, size.width.coerceAtLeast(2 * radius) - radius),
                    radius + (1 - fraction) * (size.height - 2 * radius))
                if (previous != Offset.Unspecified) drawLine(PrintInk, previous, point, 1.5.dp.toPx())
                if (i == last || (previous == Offset.Unspecified && values.getOrNull(i + 1) == null)) {
                    drawCircle(PrintInk, radius, point)
                }
                previous = point
            }
        }
    }
}

@Composable
internal fun SleepHistory(days: List<HealthDayStats>, bedBy: String?, zone: ZoneId) {
    val minutes = days.mapNotNull { it.sleep?.asleepMin }
    if (minutes.isEmpty()) return
    val dates = remember(days) { days.map { LocalDate.parse(it.date) } }
    val bed = remember(bedBy) { bedBy?.let { runCatching { LocalTime.parse(it) }.getOrNull() } }
    val marks = remember(days, bed, zone) {
        days.mapIndexed { i, day ->
            if (bed == null || day.sleep == null) null else {
                val evening = if (bed.hour < 12) dates[i] else dates[i].minusDays(1)
                day.sleep.start <= evening.atTime(bed).atZone(zone).plusMinutes(15).toInstant().toEpochMilli()
            }
        }
    }
    val average = minutes.average().roundToInt().healthDuration()
    val summary = "Avg $average asleep" + if (bed == null) "" else
        " · in bed by $bed on ${marks.count { it == true }} of ${marks.count { it != null }} nights"
    Spacer(Modifier.height(24.dp))
    LifeLabel("Sleep")
    LifePlate {
        val measurer = rememberTextMeasurer()
        val labels = remember(dates, measurer) {
            dates.mapIndexed { i, date ->
                val label = when {
                    days.size == 7 -> date.dayOfWeek.name.take(1)
                    i % 7 == 3 -> date.dayOfMonth.toString()
                    else -> return@mapIndexed null
                }
                measurer.measure(label, style = LifeMetaStyle.copy(color = FrostMute))
            }
        }
        val labelHeight = labels.maxOfOrNull { it?.size?.height ?: 0 } ?: 0
        val stages = remember(days) { days.map { it.sleep?.fractions() } }
        val maximum = minutes.max().coerceAtLeast(420)
        val density = LocalDensity.current
        val stroke = remember(density) { Stroke(with(density) { 1.5.dp.toPx() }) }
        val extra = with(density) { labelHeight.toDp() }
        Canvas(Modifier.fillMaxWidth().height(120.dp + extra + if (bed == null) 0.dp else 20.dp)
            .semantics { contentDescription = "Sleep, last ${days.size} days, $summary, goal 7h" }) {
            val step = size.width / days.size
            val base = 108.dp.toPx()
            val scale = 100.dp.toPx() / maximum
            for (i in days.indices) {
                val x = step * (i + .5f)
                val left = x - step * .32f
                val width = step * .64f
                val height = (days[i].sleep?.asleepMin ?: 0) * scale
                val parts = stages[i]
                if (parts != null && parts.isEmpty()) {
                    drawRect(plain, Offset(left, base - height), Size(width, height))
                } else if (parts != null) {
                    var bottom = base
                    for (j in parts.indices) {
                        val h = parts[j] * height
                        bottom -= h
                        drawRect(shades[j], Offset(left, bottom), Size(width, h))
                    }
                }
                labels[i]?.let { drawText(it, topLeft = Offset(x - it.size.width / 2f, base + 4.dp.toPx())) }
                if (bed != null) {
                    val center = Offset(x, base + 20.dp.toPx() + labelHeight)
                    val radius = minOf(5.dp.toPx(), step * .35f)
                    when (marks[i]) {
                        true -> drawCircle(PrintInk, radius, center)
                        false -> drawCircle(PrintInk, radius, center, style = stroke)
                        null -> drawCircle(FrostMute, 2.5.dp.toPx(), center)
                    }
                }
            }
            val goal = base - 420 * scale
            drawLine(FrostMute, Offset(0f, goal), Offset(size.width, goal), 1.dp.toPx())
        }
    }
    Text(summary, Modifier.lifeInset().padding(top = 8.dp), style = LifeMetaStyle, color = FrostMute)
}
