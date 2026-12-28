package com.folio.launcher.home

import androidx.compose.foundation.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.interaction.*
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.text.TextStyle
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.foundation.text.BasicText
import androidx.compose.ui.unit.sp
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.*
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import com.folio.launcher.gym.*
import com.folio.launcher.quiet.quiet
import com.folio.launcher.ui.*
import kotlinx.coroutines.delay

internal fun Double.kg() = toBigDecimal().stripTrailingZeros().toPlainString()

internal class SetDraft(val weight: MutableDoubleState, val count: MutableIntState) {
    var kg by weight
    var reps by count
}

@Composable
internal fun rememberSetDraft(lift: Lift, kind: String?, sets: List<GymSet>, edit: GymSet?): SetDraft {
    val seed = edit ?: lift.target ?: sets.lastOrNull() ?: lift.last?.sets?.lastOrNull()
    val weight = when (kind) { "barbell" -> 20.0; "dumbbell" -> 10.0; else -> 0.0 }
    val kg = rememberSaveable { mutableDoubleStateOf(seed?.weight_kg?.coerceIn(0.0, 500.0) ?: weight) }
    val reps = rememberSaveable { mutableIntStateOf(seed?.reps ?: 10) }
    return remember { SetDraft(kg, reps) }
}

@Composable
internal fun SetDraft.GymControls(lift: Lift) {
    Stepper(kg.kg(), "kg", "weight", LifeDisplayStyle, lift.increment_kg > 0) {
        kg = (kg.toBigDecimal() + lift.increment_kg.toBigDecimal() * it.toBigDecimal()).toDouble().coerceIn(0.0, 500.0)
    }
    Stepper("$reps", "reps", "reps", LifeStatStyle, true) { reps = (reps + it).coerceIn(0, 100) }
}

@Composable
private fun Stepper(value: String, unit: String, label: String, style: TextStyle, enabled: Boolean, change: (Int) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        RepeatKey("−", "Decrease $label", enabled) { change(-1) }
        Row(Modifier.weight(1f).semantics(mergeDescendants = true) {}, horizontalArrangement = Arrangement.Center) {
            BasicText(value, Modifier.weight(1f, fill = false).alignByBaseline(), style = style.copy(color = PrintInk),
                maxLines = 1, autoSize = TextAutoSize.StepBased(13.sp, style.fontSize))
            Text(" $unit", Modifier.alignByBaseline(), style = LifeMetaStyle, color = FrostMute)
        }
        RepeatKey("+", "Increase $label", enabled) { change(1) }
    }
}

@Composable
private fun RepeatKey(symbol: String, label: String, enabled: Boolean, step: () -> Unit) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val current by rememberUpdatedState(step)
    var repeating by remember { mutableStateOf(false) }
    LaunchedEffect(pressed) {
        if (pressed) {
            repeating = false
            delay(400)
            repeating = true
            while (true) { current(); delay(110) }
        }
    }
    Box(Modifier.size(56.dp, 64.dp).semantics { contentDescription = label }
        .clickable(source, androidx.compose.foundation.LocalIndication.current, enabled, role = Role.Button) {
            if (!repeating) step()
            repeating = false
        }, contentAlignment = Alignment.Center) {
        Box(Modifier.size(48.dp).background(FrostGlass, CircleShape).border(1.dp, FrostEdge, CircleShape),
            contentAlignment = Alignment.Center) {
            Text(symbol, style = LifeTitleStyle, color = if (enabled) PrintInk else FrostMute)
        }
    }
}

@Composable
internal fun GymRest(until: Long, duration: Int, visible: Boolean, skip: () -> Unit) {
    val feedback = LocalHapticFeedback.current
    val context = LocalContext.current
    var left by remember(until) { mutableLongStateOf(until - System.currentTimeMillis()) }
    LaunchedEffect(until, visible) {
        if (!visible) return@LaunchedEffect
        left = until - System.currentTimeMillis()
        val running = left > 0
        while (left > 0) {
            delay(minOf(1000L, left))
            left = until - System.currentTimeMillis()
        }
        if (running && !quiet(context)) feedback.performHapticFeedback(HapticFeedbackType.LongPress)
        skip()
    }
    val seconds = (left.coerceAtLeast(0) + 999) / 1000
    Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).frostPlate().clickable(role = Role.Button, onClick = skip)
        .drawBehind {
            val height = 3.dp.toPx()
            val fraction = (left / (duration * 1000f)).coerceIn(0f, 1f)
            drawRect(PassRun, Offset(0f, size.height - height), Size(size.width * fraction, height))
        }.lifeInset(), verticalAlignment = Alignment.CenterVertically) {
        Text("${seconds / 60}:${(seconds % 60).toString().padStart(2, '0')}",
            style = LifeStatStyle, color = PrintInk)
        Text("rest · tap to skip", Modifier.padding(start = 8.dp), style = LifeMetaStyle, color = FrostMute)
    }
}
