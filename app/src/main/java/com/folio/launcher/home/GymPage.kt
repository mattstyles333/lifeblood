package com.folio.launcher.home

import com.folio.launcher.handover.Handover
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.*
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.*
import androidx.lifecycle.compose.LifecycleResumeEffect
import com.folio.launcher.FolioApp
import com.folio.launcher.gym.*
import com.folio.launcher.health.rememberGymFinish
import com.folio.launcher.ui.*
import java.time.*
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private fun GymSet.label() = "${weight_kg.kg()} kg × $reps"
private fun date(raw: String) = LocalDate.parse(raw).format(DateTimeFormatter.ofPattern("d MMM", Locale.UK))

@Composable
internal fun GymPage(visible: Boolean) {
    val store = (LocalContext.current.applicationContext as FolioApp).gym
    val state by store.state.collectAsState()
    val waiting by store.waiting.collectAsState()
    val failed by store.failed.collectAsState()
    val finish = rememberGymFinish()
    val active = visible && LocalWindowInfo.current.isWindowFocused
    val view = LocalView.current
    if (active && state?.open_workout != null) LifecycleResumeEffect(view) {
        val previous = view.keepScreenOn
        view.keepScreenOn = true
        onPauseOrDispose { view.keepScreenOn = previous }
    }
    LifePage {
        val block = state
        if (block == null) LifeLead(title = "No workout yet", meta = "Your plan arrives from the hub with the next sync.")
        else key(block.open_workout?.id) {
            val open = block.open_workout
            val plan = block.next
            var confirm by remember { mutableStateOf(false) }
            var minutes by remember { mutableLongStateOf(0) }
            LaunchedEffect(active, open?.started_at) {
                if (open != null && active) while (true) {
                    val elapsed = Duration.between(Instant.parse(open.started_at), Instant.now()).toMillis().coerceAtLeast(0)
                    minutes = elapsed / 60000
                    delay(60000 - elapsed % 60000)
                }
            }
            val status = when {
                failed && !Handover.mayWork() -> Handover.refusal()
                failed -> "Not saved · check storage, then try again"
                waiting -> "Saved on the phone · sends when there's signal"
                else -> null
            }
            if (open == null) {
                val last = plan.exercises.mapNotNull { it.last?.date }.maxOrNull()
                LifeHeader(if (last == null) "First ${plan.name}" else "Next workout · last ${plan.name} ${date(last)}")
                if (status != null) Meta(status)
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
                    Gap()
                    LifeLead(plan.name, meta = "${plan.exercises.size} exercises")
                    Gap()
                    LifePlate { plan.exercises.forEach { Preview(it) } }
                    Gap()
                }
                Slab("Start workout", store::start)
            } else {
                LifeHeader("${plan.name} · $minutes min") { QuietButton("Finish", { confirm = true }) }
                if (status != null) Meta(status)
                Session(store, block, open, active)
                if (confirm) LifeDialog(
                    title = "Finish ${plan.name}?",
                    body = "${open.sets.size} sets · $minutes min",
                    confirm = { Slab("Finish", { confirm = false; store.change(open) { finish(open) } }) },
                    dismiss = "Keep going", onDismiss = { confirm = false },
                )
            }
        }
    }
}

@Composable
private fun ColumnScope.Session(store: GymStore, block: GymBlock, open: Workout, active: Boolean) {
    val planned = block.next.exercises
    var added by rememberSaveable { mutableStateOf(emptyList<String>()) }
    val lifts = (planned + (added + open.sets.map { it.exercise_id }).distinct().map { id ->
        block.exercises.find { it.id == id }?.lift() ?: Lift(id, id)
    }).distinctBy { it.exercise_id }
    var selected by rememberSaveable { mutableStateOf(lifts.first().exercise_id) }
    val lift = lifts.find { it.exercise_id == selected } ?: lifts.first()
    val sets = open.sets.filter { it.exercise_id == lift.exercise_id }.sortedBy { it.set_index }
    var editIndex by rememberSaveable { mutableIntStateOf(0) }
    val edit = sets.find { it.set_index == editIndex }
    var until by rememberSaveable { mutableLongStateOf(0) }
    var seconds by rememberSaveable { mutableIntStateOf(0) }
    val undo = remember { mutableStateListOf<Pair<Long, GymSet>>() }
    var picker by remember { mutableStateOf(false) }
    val scroll = rememberScrollState()
    LaunchedEffect(selected, editIndex) { scroll.scrollTo(0) }
    fun select(id: String) { selected = id; editIndex = 0; picker = false }
    val number = edit?.set_index ?: GymLog.nextIndex(sets)
    val draft = key(lift.exercise_id, edit?.set_index, number) {
        rememberSetDraft(lift, block.exercises.find { it.id == lift.exercise_id }?.kind, sets, edit)
    }
    Column(Modifier.weight(1f).verticalScroll(scroll)) {
        Gap()
        val progress = "Set $number" + if (lift.sets > 0) " of ${lift.sets}" else ""
        val last = lift.last?.takeIf { it.sets.isNotEmpty() }?.let { history ->
            var previous: Double? = null
            val line = history.sets.joinToString { set ->
                val prefix = if (previous == set.weight_kg) "" else "${set.weight_kg.kg()} × "
                previous = set.weight_kg
                prefix + set.reps
            }
            " · last $line · ${date(history.date)}"
        }
        LifeLead(title = lift.name, meta = progress + last.orEmpty())
        Gap()
        draft.GymControls(lift)
        if (sets.isNotEmpty()) {
            Gap()
            LifePlate {
                sets.forEach { set ->
                    key(set.exercise_id, set.set_index) {
                        SetRow(set, set == edit, { editIndex = set.set_index; until = 0 }) {
                            store.change(open, set, delete = true) {
                                editIndex = 0
                                undo.add(System.nanoTime() to set)
                            }
                        }
                    }
                }
            }
        }
        val others = lifts.filter { it != lift }
        Gap()
        if (others.isNotEmpty()) {
            LifeLabel("Up next")
            LifePlate {
                others.forEach { other ->
                    Preview(other, open.sets.count { it.exercise_id == other.exercise_id }) { select(other.exercise_id) }
                }
            }
        }
        QuietButton("Add exercise", { picker = true })
    }
    undo.forEach { entry ->
        key(entry.first) {
            val deleted = entry.second
            LaunchedEffect(entry) { delay(3000); undo.remove(entry) }
            LifePlate {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Set ${deleted.set_index} deleted", Modifier.weight(1f), style = LifeRowStyle, color = PrintInk)
                    QuietButton("Undo", {
                        val existing = open.sets.filter { it.exercise_id == deleted.exercise_id }
                        val restore = if (existing.none { it.set_index == deleted.set_index }) deleted
                            else deleted.copy(set_index = GymLog.nextIndex(existing))
                        store.change(open, restore) { undo.remove(entry) }
                    })
                }
            }
        }
    }
    if (until > 0 && edit == null) GymRest(until, seconds, active) { until = 0 }
    else Slab(if (edit == null) "Log set" else "Save set", {
        val set = edit?.copy(weight_kg = draft.kg, reps = draft.reps)
            ?: GymSet(draft.kg, draft.reps, lift.exercise_id, number)
        store.change(open, set) {
            editIndex = 0
            if (edit == null && lift.rest_s > 0) {
                seconds = lift.rest_s
                until = System.currentTimeMillis() + seconds * 1000L
            }
        }
    })
    if (picker) LifeDialog("Add exercise", dismiss = "Cancel", onDismiss = { picker = false }) {
        block.exercises.forEach { entry ->
            Preview(planned.find { it.exercise_id == entry.id } ?: entry.lift()) {
                added = (added + entry.id).distinct()
                select(entry.id)
            }
        }
    }
}

@Composable
private fun SetRow(set: GymSet, editing: Boolean, edit: () -> Unit, delete: () -> Unit) {
    val state = rememberSwipeToDismissBoxState()
    val scope = rememberCoroutineScope()
    SwipeToDismissBox(state, backgroundContent = {
        if (state.dismissDirection == SwipeToDismissBoxValue.EndToStart) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.CenterEnd) { Meta("Delete") }
        }
    }, enableDismissFromStartToEnd = false,
        onDismiss = { delete(); scope.launch { state.reset() } }) {
        Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).clickable(onClick = edit)
            .drawBehind {
                if (editing) {
                    val x = if (layoutDirection == LayoutDirection.Ltr) -6.dp.toPx() else size.width + 6.dp.toPx()
                    drawLine(PrintInk, Offset(x, 0f), Offset(x, size.height), 2.dp.toPx())
                }
            }.semantics {
                selected = editing
                customActions = listOf(CustomAccessibilityAction("Delete set") { delete(); true })
            }, verticalAlignment = Alignment.CenterVertically) {
            Text("${set.set_index}", Modifier.width(24.dp), style = LifeTimeStyle, color = FrostMute)
            Text(set.label(), style = LifeRowStyle, color = PrintInk)
        }
    }
}

@Composable
private fun Preview(lift: Lift, count: Int? = null, click: (() -> Unit)? = null) {
    Row(Modifier.fillMaxWidth().then(if (click == null) Modifier else Modifier.clickable(role = Role.Button, onClick = click))
        .heightIn(min = 56.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(lift.name, Modifier.weight(1f).padding(end = 8.dp), style = LifeRowStyle, color = PrintInk,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
        val detail = when {
            count != null -> if (lift.sets > 0) "$count/${lift.sets}" else "$count"
            lift.target != null -> "${lift.target.weight_kg.kg()} × ${lift.target.reps}"
            lift.rep_range.isNotEmpty() -> "${lift.sets} × ${lift.rep_range.joinToString("–")}"
            else -> null
        }
        if (detail != null) Text(detail, style = LifeTimeStyle, color = PrintInk)
        if (count != null && lift.sets > 0 && count >= lift.sets) {
            Spacer(Modifier.width(8.dp))
            CheckDisc(done = true)
        }
    }
}

@Composable
private fun Meta(text: String) = Text(text, Modifier.lifeInset(), style = LifeMetaStyle, color = FrostMute)

@Composable
private fun Gap() = Spacer(Modifier.height(24.dp))
