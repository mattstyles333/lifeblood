package com.folio.launcher.next.pages

import android.app.Activity
import android.content.Context
import androidx.core.content.edit
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ExerciseSessionRecord
import com.folio.launcher.FolioApp
import com.folio.launcher.gym.GymBlock
import com.folio.launcher.gym.GymLog
import com.folio.launcher.gym.GymSet
import com.folio.launcher.gym.Lift
import com.folio.launcher.gym.Workout
import com.folio.launcher.health.write
import com.folio.launcher.home.kg
import java.time.Instant
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.onCompletion
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable

@Serializable
internal data class SetRowSlice(val index: Int, val kg: Double, val reps: Int, val label: String)

@Serializable
internal data class LiftRow(
    val id: String, val name: String,
    val planned: Int, val done: Int,
    val detail: String,
    /** "Set 2 of 4 · last 60 × 8, 8 · 3 Jan" */
    val meta: String,
    /** 0: the weight stepper is off. */
    val increment: Double,
    /** What the next set starts from, and its number. */
    val next: Int, val kg: Double, val reps: Int,
    val sets: List<SetRowSlice>,
)

@Serializable
internal data class ExerciseRow(val id: String, val name: String, val detail: String)

@Serializable
internal data class UndoRow(val token: String, val exercise: String, val label: String, val until: Long)

@Serializable
internal data class GymSlice(
    val why: String = "",
    /** The open workout's id, "" when none. The command `gym_finish` sends it back. */
    val workout: String = "",
    val heading: String = "",
    val name: String = "",
    val status: String = "",
    /** Wall-clock ms; the minutes shown are counted from it. */
    val started: Long = 0,
    val sets: Int = 0,
    val lifts: List<LiftRow> = emptyList(),
    val catalogue: List<ExerciseRow> = emptyList(),
    val more: Boolean = false,
    /** Wall-clock ms the rest ends, 0 when not resting; [restSeconds] is its whole length. */
    val restUntil: Long = 0,
    val restSeconds: Int = 0,
    val undo: List<UndoRow> = emptyList(),
)

/** The workout page's own state. Main thread only. Nothing of a workout is logged. */
internal object Gym {
    const val HEALTH_REQUEST = 4
    private const val CATALOGUE = 200
    private val scope = MainScope()

    /** A rest ran out. Home buzzes it if it is in front; Blood draws no frame for a page that isn't on screen. */
    private val over = MutableSharedFlow<Unit>(extraBufferCapacity = 1)
    val restOver: SharedFlow<Unit> = over

    /** [restore] is what a press of Undo asked to have written, so a later press can see that it was. */
    private data class Undo(val token: String, val set: GymSet, val until: Long, val restore: GymSet? = null)
    private data class Held(
        val workout: String = "",
        val added: List<String> = emptyList(),
        val restUntil: Long = 0,
        val restSeconds: Int = 0,
        val undo: List<Undo> = emptyList(),
    )

    private val held = MutableStateFlow(Held())
    /** A finished workout and when Finish was pressed, waiting for the write grant. */
    private var finished: Pair<Workout, Long>? = null
    private var tokens = 0
    private var restored = false

    /**
     * Android may end the process mid-workout. Opagent's page gets its rest and added exercises back, so these are kept
     * too: ids and times only. An Undo offered for three seconds is not, there as here.
     */
    private fun restore(app: FolioApp) {
        if (restored) return
        restored = true
        val prefs = app.getSharedPreferences("next_gym", Context.MODE_PRIVATE)
        val until = prefs.getLong("restUntil", 0)
        val resting = until > System.currentTimeMillis()
        held.value = Held(
            workout = prefs.getString("workout", null).orEmpty(),
            added = prefs.getString("added", null).orEmpty().split('\n').filter { it.isNotEmpty() },
            restUntil = if (resting) until else 0,
            restSeconds = if (resting) prefs.getInt("restSeconds", 0) else 0,
        )
        if (resting) ring(until)
        scope.launch {
            held.collect {
                prefs.edit {
                    putString("workout", it.workout)
                    putString("added", it.added.joinToString("\n"))
                    putLong("restUntil", it.restUntil)
                    putInt("restSeconds", it.restSeconds)
                }
            }
        }
    }

    /** Buzzes when the rest that ends at [until] runs out, and puts it away. */
    private fun ring(until: Long) {
        scope.launch {
            delay(until - System.currentTimeMillis())
            // A skipped or replaced rest has another end, and says nothing.
            // The wait stands still while the phone sleeps; a buzz long after the rest says nothing true.
            val late = System.currentTimeMillis() - until
            if (held.value.restUntil == until && late < 2000) over.tryEmit(Unit)
            held.update { if (it.restUntil == until) it.copy(restUntil = 0, restSeconds = 0) else it }
        }
    }

    fun slices(app: FolioApp): Flow<GymSlice> {
        if (trial) return flow { emit(GymSlice(why = TRIAL_WHY)) }
        restore(app)
        val store = app.gym
        return combine(
            store.state, store.waiting, store.failed, held, Shown.active("gym"),
        ) { block, waiting, failed, now, active ->
            Awake.want("gym", active && block?.open_workout != null)
            if (block == null) {
                GymSlice(why = "No workout yet. Your plan arrives from the hub with the next sync.")
            } else {
                val status = when {
                    failed -> "Not saved · check storage, then try again"
                    waiting -> "Saved on the phone · sends when there's signal"
                    else -> ""
                }
                slice(block, now).copy(status = status)
            }
        }.distinctUntilChanged().onCompletion { Awake.want("gym", false) }
    }

    private fun date(raw: String) =
        runCatching { LocalDate.parse(raw).format(DateTimeFormatter.ofPattern("d MMM", Locale.UK)) }.getOrDefault("")

    private fun detail(lift: Lift): String {
        val target = lift.target
        return when {
            target != null -> "${target.weight_kg.kg()} × ${target.reps}"
            lift.rep_range.isNotEmpty() -> "${lift.sets} × ${lift.rep_range.joinToString("–")}"
            else -> ""
        }
    }

    private fun slice(block: GymBlock, now: Held): GymSlice {
        val open = block.open_workout
        val plan = block.next
        val catalogue = block.exercises.take(CATALOGUE).map { entry ->
            ExerciseRow(entry.id, entry.name, detail(plan.exercises.find { it.exercise_id == entry.id } ?: entry.lift()))
        }
        val mine = now.takeIf { it.workout == open?.id } ?: Held()
        val lifts = lifts(block, mine.added).map { lift -> lift(block, open, lift) }
        val last = plan.exercises.mapNotNull { it.last?.date }.maxOrNull()
        return GymSlice(
            workout = open?.id.orEmpty(),
            heading = if (open != null) plan.name
            else if (last == null) "First ${plan.name}" else "Next workout · last ${plan.name} ${date(last)}",
            name = plan.name,
            started = open?.let { runCatching { Instant.parse(it.started_at).toEpochMilli() }.getOrNull() } ?: 0,
            sets = open?.sets?.size ?: 0,
            lifts = lifts,
            catalogue = if (open == null) emptyList() else catalogue,
            more = block.exercises.size > CATALOGUE,
            restUntil = mine.restUntil,
            restSeconds = mine.restSeconds,
            undo = mine.undo.map {
                UndoRow(it.token, it.set.exercise_id, "Set ${it.set.set_index} deleted", it.until)
            },
        )
    }

    private fun lifts(block: GymBlock, added: List<String>): List<Lift> {
        val open = block.open_workout ?: return block.next.exercises
        return (block.next.exercises + (added + open.sets.map { it.exercise_id }).distinct().map { id ->
            block.exercises.find { it.id == id }?.lift() ?: Lift(id, id)
        }).distinctBy { it.exercise_id }
    }

    private fun lift(block: GymBlock, open: Workout?, lift: Lift): LiftRow {
        val sets = open?.sets.orEmpty().filter { it.exercise_id == lift.exercise_id }.sortedBy { it.set_index }
        val number = GymLog.nextIndex(sets)
        val seed = lift.target ?: sets.lastOrNull() ?: lift.last?.sets?.lastOrNull()
        val kind = block.exercises.find { it.id == lift.exercise_id }?.kind
        val start = when (kind) {
            "barbell" -> 20.0
            "dumbbell" -> 10.0
            else -> 0.0
        }
        val last = lift.last?.takeIf { it.sets.isNotEmpty() }?.let { history ->
            var previous: Double? = null
            val line = history.sets.joinToString { set ->
                val prefix = if (previous == set.weight_kg) "" else "${set.weight_kg.kg()} × "
                previous = set.weight_kg
                prefix + set.reps
            }
            " · last $line · ${date(history.date)}"
        }
        return LiftRow(
            id = lift.exercise_id,
            name = lift.name,
            planned = lift.sets,
            done = sets.size,
            detail = detail(lift),
            meta = "Set $number" + (if (lift.sets > 0) " of ${lift.sets}" else "") + last.orEmpty(),
            increment = lift.increment_kg,
            next = number,
            kg = seed?.weight_kg?.coerceIn(0.0, 500.0) ?: start,
            reps = seed?.reps ?: 10,
            sets = sets.map { SetRowSlice(it.set_index, it.weight_kg, it.reps, "${it.weight_kg.kg()} kg × ${it.reps}") },
        )
    }

    private fun mine(workout: String) = held.value.takeIf { it.workout == workout } ?: Held(workout)

    fun start(app: FolioApp) = app.gym.start()

    fun add(app: FolioApp, exercise: String) {
        val block = app.gym.state.value ?: return
        val open = block.open_workout ?: return
        if (block.exercises.none { it.id == exercise }) return
        val now = mine(open.id)
        held.value = now.copy(added = (now.added + exercise).distinct())
    }

    /** A new set. [index] is the number the press saw: a second press finds it taken and does nothing. */
    fun log(app: FolioApp, exercise: String, index: Int, kg: Double, reps: Int) {
        val block = app.gym.state.value ?: return
        val open = block.open_workout ?: return
        val lift = lifts(block, mine(open.id).added).find { it.exercise_id == exercise } ?: return
        if (index != GymLog.nextIndex(open.sets.filter { it.exercise_id == exercise })) return
        if (kg !in 0.0..500.0 || reps !in 0..100) return
        app.gym.change(open, GymSet(kg, reps, exercise, index)) {
            if (lift.rest_s > 0) {
                val until = System.currentTimeMillis() + lift.rest_s * 1000L
                held.value = mine(open.id).copy(restUntil = until, restSeconds = lift.rest_s)
                ring(until)
            }
        }
    }

    fun save(app: FolioApp, exercise: String, index: Int, kg: Double, reps: Int) {
        val open = app.gym.state.value?.open_workout ?: return
        val set = open.sets.find { it.exercise_id == exercise && it.set_index == index } ?: return
        if (kg !in 0.0..500.0 || reps !in 0..100 || (set.weight_kg == kg && set.reps == reps)) return
        app.gym.change(open, set.copy(weight_kg = kg, reps = reps)) {}
    }

    fun delete(app: FolioApp, exercise: String, index: Int) {
        val open = app.gym.state.value?.open_workout ?: return
        val set = open.sets.find { it.exercise_id == exercise && it.set_index == index } ?: return
        app.gym.change(open, set, delete = true) {
            val token = "u${++tokens}"
            val now = mine(open.id)
            held.value = now.copy(undo = now.undo + Undo(token, set, System.currentTimeMillis() + 3000))
            scope.launch {
                delay(3000)
                drop(token)
            }
        }
    }

    private fun drop(token: String) = held.update { it.copy(undo = it.undo.filterNot { u -> u.token == token }) }

    fun undo(app: FolioApp, token: String) {
        val open = app.gym.state.value?.open_workout ?: return
        val now = held.value.takeIf { it.workout == open.id } ?: return
        val entry = now.undo.find { it.token == token } ?: return
        val asked = entry.restore
        if (asked != null && asked in open.sets) return drop(token)
        val deleted = entry.set
        val existing = open.sets.filter { it.exercise_id == deleted.exercise_id }
        fun free(set: GymSet) = existing.none { it.set_index == set.set_index }
        val restore = asked?.takeIf(::free)
            ?: if (free(deleted)) deleted else deleted.copy(set_index = GymLog.nextIndex(existing))
        held.value = now.copy(undo = now.undo.map { if (it.token == token) it.copy(restore = restore) else it })
        // The row stays until the set is saved, so a failed write can be tried again.
        app.gym.change(open, restore) { drop(token) }
    }

    fun skipRest() = held.update { it.copy(restUntil = 0, restSeconds = 0) }

    fun finish(activity: Activity, app: FolioApp, workout: String) {
        val open = app.gym.state.value?.open_workout?.takeIf { it.id == workout } ?: return
        app.gym.change(open) { toHealth(activity, open) }
    }

    /** `health/GymHealth.kt`'s rule: ask for the write grant once, then save the session if it is there. */
    private fun toHealth(activity: Activity, workout: Workout) {
        if (HealthConnectClient.getSdkStatus(activity) != HealthConnectClient.SDK_AVAILABLE) return
        val prefs = activity.getSharedPreferences("gym", Context.MODE_PRIVATE)
        finished = workout to System.currentTimeMillis()
        if (prefs.getBoolean("asked", false)) {
            save(activity)
        } else {
            HealthDesk.request(
                activity, setOf(HealthPermission.getWritePermission(ExerciseSessionRecord::class)), HEALTH_REQUEST,
            )
            prefs.edit { putBoolean("asked", true) }
        }
    }

    /** Also the answer to the permission dialog; the write checks the grant itself. */
    fun save(activity: Activity) {
        val (workout, end) = finished ?: return
        finished = null
        val start = runCatching { Instant.parse(workout.started_at).toEpochMilli() }.getOrNull() ?: return
        write(activity.applicationContext, workout.id, start, end)
    }
}
