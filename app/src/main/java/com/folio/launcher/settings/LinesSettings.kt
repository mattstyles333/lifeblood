package com.folio.launcher.settings

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.launcher.FolioApp
import com.folio.launcher.hub.ConfigApi
import com.folio.launcher.hub.ConfigResult
import com.folio.launcher.hub.HubConfig
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.VoidBlack
import kotlin.math.roundToInt
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

internal val lineSources = listOf(
    Triple("routine", "Routine", "Today’s plan"),
    Triple("sleep", "Sleep", "Last night’s sleep"),
    Triple("weather", "Weather", "Forecast and rain warnings"),
    Triple("quote", "Quote of the day", "A daily quote"),
    Triple("calendar", "Calendar", "Upcoming events"),
    Triple("messages", "WhatsApp waiting", "Messages waiting for a reply"),
    Triple("battery", "Battery", "Low charge warnings"),
    Triple("gym", "Gym", "Training reminders"),
    Triple("late", "Late night", "Bedtime reminders"),
    Triple("custom", "My lines", "Lines set by your agents"),
)

@Composable
internal fun ColumnScope.LinesSettings(accent: Color, back: () -> Unit) {
    val app = LocalContext.current.applicationContext as FolioApp
    val scope = rememberCoroutineScope()
    val saved by app.hubConfig.state.collectAsState()
    val base = saved
    var pending by remember { mutableStateOf<HubConfig?>(null) }
    var message by remember { mutableStateOf<String?>(null) }
    val enabled = pending == null && base != null
    val shown = pending ?: base
    val lines = shown?.lines ?: HubConfig.Lines()
    val notes = shown?.notes ?: HubConfig.Notes()

    fun save(patch: JSONObject, next: HubConfig.Lines = lines, filing: Boolean? = null) {
        if (base == null || pending != null) return
        pending = base.copy(lines = next, notes = notes.copy(autoFile = filing ?: notes.autoFile))
        message = null
        scope.launch {
            val section = if (filing == null) "lines" else "notes"
            message = when (ConfigApi.save(app, base, section, patch)) {
                ConfigResult.Saved -> null
                ConfigResult.Stale -> "Changed elsewhere — try again"
                ConfigResult.Failed -> "Needs the hub"
            }
            pending = null
        }
    }

    Text("Home lines", color = PrintInk, fontFamily = FontFamily.Serif, fontWeight = FontWeight.Light, fontSize = 28.sp)
    Text(when {
        base == null -> "Needs the hub"
        pending != null -> "Saving…"
        else -> message ?: "Shared across your devices"
    }, color = PrintInk, fontSize = 12.sp)
    Spacer(Modifier.height(16.dp))
    Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
        for ((key, title, subtitle) in lineSources) {
            SwitchRow(title, subtitle, lines.enabled(key), accent, enabled, "lines_$key", { checked ->
                save(JSONObject().put("sources", JSONObject().put(key, checked)),
                    lines.copy(sources = lines.sources + (key to checked)))
            })
        }
        SectionLabel("Gym days")
        Row(Modifier.horizontalScroll(rememberScrollState())) {
            listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun").forEachIndexed { index, label ->
                val day = index + 1
                val selected = day in lines.gymDays
                FilterChip(selected, onClick = {
                    val days = if (selected) lines.gymDays.filterNot { it == day } else (lines.gymDays + day).sorted()
                    save(JSONObject().put("gym_days", JSONArray(days)), lines.copy(gymDays = days))
                }, enabled = enabled, label = { Text(label) }, colors = FilterChipDefaults.filterChipColors(
                    labelColor = PrintInk, selectedContainerColor = accent, selectedLabelColor = VoidBlack,
                ))
            }
        }
        var drag by remember(base, pending) { mutableStateOf<Int?>(null) }
        SectionLabel("Rain warning from ${drag ?: lines.rainPct}%")
        Slider(value = (drag ?: lines.rainPct).toFloat(), onValueChange = { drag = (it / 10).roundToInt() * 10 },
            valueRange = 30f..90f, steps = 5, enabled = enabled,
            modifier = Modifier.semantics { contentDescription = "Rain warning from" },
            colors = SliderDefaults.colors(thumbColor = accent, activeTrackColor = accent),
            onValueChangeFinished = {
                val rain = drag
                drag = null
                if (rain != null && rain != lines.rainPct) save(JSONObject().put("rain_pct", rain), lines.copy(rainPct = rain))
            })
        SwitchRow("File my notes automatically", "Let the hub file new notes", notes.autoFile,
            accent, enabled, "notes_auto_file", { checked ->
                save(JSONObject().put("auto_file", checked), filing = checked)
            })
    }
    SettingsBack(accent, back)
}
