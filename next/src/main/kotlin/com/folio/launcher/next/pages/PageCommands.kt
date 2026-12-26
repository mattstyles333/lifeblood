package com.folio.launcher.next.pages

import android.app.Activity
import android.app.Application
import android.os.Bundle
import android.os.SystemClock
import android.view.View
import android.view.ViewTreeObserver
import android.widget.Toast
import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.AiOpened
import com.folio.launcher.data.AskStart
import com.folio.launcher.notify.LineActions
import java.time.LocalDate
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * The commands of Ask, Notebook, Feed, Day, Health and Gym. Main thread only, each one press. Also ends a recording the
 * moment Notebook stops being on screen and in front.
 */
internal class PageCommands(
    private val activity: Activity,
    private val view: View,
    private val model: HomeViewModel,
    scope: CoroutineScope,
    private val links: LineActions,
    private val openPage: (String) -> Unit,
    private val askToken: (String) -> Long,
    private val opened: () -> Unit,
) {
    private val app = activity.application as FolioApp
    private var resumed = activity.hasWindowFocus()
    private var askedAi = 0L
    /** The presses of this opening of Ask. */
    private val opening = HashSet<Long>()

    init {
        scope.launch {
            model.state.map { it.askOutcome }.distinctUntilChanged().collect {
                Doubts.take(it)
                AskDesk.take(it)
            }
        }
        Shown.page.value = "home"
        Awake.on(view)
        activity.registerActivityLifecycleCallbacks(object : Application.ActivityLifecycleCallbacks {
            override fun onActivityResumed(activity: Activity) {
                resumed = true
            }

            override fun onActivityPaused(activity: Activity) {
                resumed = false
                stopRecording()
            }

            override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) = Unit
            override fun onActivityStarted(activity: Activity) = Unit
            override fun onActivityStopped(activity: Activity) = Unit
            override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) = Unit
            override fun onActivityDestroyed(activity: Activity) = Unit
        })
        val focus = ViewTreeObserver.OnWindowFocusChangeListener { if (!it) stopRecording() }
        if (view.isAttachedToWindow) view.viewTreeObserver.addOnWindowFocusChangeListener(focus)
        view.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) {
                v.viewTreeObserver.addOnWindowFocusChangeListener(focus)
            }

            override fun onViewDetachedFromWindow(v: View) {
                v.viewTreeObserver.removeOnWindowFocusChangeListener(focus)
                stopRecording()
            }
        })
    }

    private fun stopRecording() {
        if (trial) return
        Notebook.stop()
    }

    fun show(page: String) {
        val before = Shown.page.value
        if (page.isEmpty() || page == before) return
        if (before == "notebook") {
            stopRecording()
            if (!trial) Notebook.undoDelete()
        }
        // An answer is left where it is: a send may finish while Ask is closed.
        if (page == "ask") opening.clear()
        Shown.page.value = page
    }

    /** False for a command that is not a page's. */
    fun run(command: JsonObject): Boolean {
        val name = command.text("do")
        when (name) {
            "page" -> show(command.text("name"))
            "ask_ai" -> {
                val now = SystemClock.elapsedRealtime()
                if (Shown.page.value == "ask" && now - askedAi > 1000) {
                    askedAi = now
                    // Ask keeps the words until the app has opened.
                    val sent = model.openAi(activity, command.text("text"))
                    if (sent == AiOpened.Asked) opened() else {
                        // Nothing to hold a second press back from: the words are still there to send.
                        askedAi = 0L
                        if (sent == AiOpened.Bare) wordsKept(activity) else notOpened(activity)
                    }
                }
            }
            "ask_start" -> {
                val token = command.text("token")
                val ticket = command.text("ticket").toLongOrNull()
                val done = model.state.value.askOutcome
                val started = done != null && done.start is AskStart.Started && done.token in opening
                if (token.isEmpty()) return true
                var taken = false
                if (Shown.page.value == "ask" && !started && ticket != null) {
                    val number = askToken(token)
                    AskDesk.sent(number)
                    val before = Doubts.sending(number, command.text("text"), search = false)
                    taken = model.askOpenCode(command.text("text"), command.text("project"), ticket, number)
                    if (taken) opening.add(number) else Doubts.undo(number, before)
                }
                // Every press gets an answer, or Ask would stay on "Starting".
                if (!taken) AskDesk.refuse(token, started)
            }
            "doubt_clear" -> Doubts.clear()
            "health_connect" -> HealthDesk.connect(activity)
            "health_range" -> command.int("days")?.let(HealthDesk::range)
            "health_refresh" -> HealthDesk.refresh()
            // Everything below lives on the hub, which the trial leaves to Opagent.
            else -> return !trial && hub(name, command)
        }
        return true
    }

    private fun hub(name: String, c: JsonObject): Boolean {
        val id = c.text("id")
        when (name) {
            "note_write" -> Notebook.write(c.text("token"), c.text("text"))
            "note_search" -> Notebook.search(c.text("text"))
            "note_older" -> Notebook.older()
            "note_newer" -> Notebook.newer()
            "note_link" -> Notebook.link(activity, c.text("url"))
            "note_reload" -> Notebook.reload()
            "note_retry" -> Notebook.retry(id)
            "note_open" -> {
                // The reader has no record button, so nothing records behind it.
                stopRecording()
                Notebook.open(id)
            }
            "note_close" -> Notebook.close()
            "note_delete" -> Notebook.delete(id)
            "note_undo_delete" -> Notebook.undoDelete()
            "record" -> Notebook.record(
                activity, c.value("tap")?.booleanOrNull == true,
                ready = Shown.page.value == "notebook" && resumed && view.hasWindowFocus(),
            )
            "record_stop" -> stopRecording()
            "record_discard" -> Notebook.discard()
            "record_undo" -> Notebook.undoDiscard()
            "record_retry" -> Notebook.saveAgain()
            "feed_seen" -> if (Shown.page.value == "feed") app.feed.markSeen(id)
            "feed_done" -> app.feed.dismiss(id)
            "feed_retry" -> app.feed.refresh()
            "feed_open" -> app.feed.state.value.items.firstOrNull { it.id == id }?.action?.let {
                if (it.startsWith("open_page:")) openPage(it.removePrefix("open_page:"))
                else if (it.startsWith("open_url:")) links.openLink(it)
            }
            "tick" -> {
                val done = c.value("done")?.booleanOrNull ?: return true
                val date = runCatching { LocalDate.parse(c.text("date")) }.getOrNull() ?: return true
                app.routine.tick(id, done, expected = date)
            }
            "gym_start" -> Gym.start(app)
            "gym_add" -> Gym.add(app, c.text("exercise"))
            "gym_log", "gym_save", "gym_delete" -> {
                val exercise = c.text("exercise")
                val index = c.int("index") ?: return true
                if (name == "gym_delete") {
                    Gym.delete(app, exercise, index)
                } else {
                    val kg = c.value("kg")?.doubleOrNull ?: return true
                    val reps = c.int("reps") ?: return true
                    if (name == "gym_log") Gym.log(app, exercise, index, kg, reps)
                    else Gym.save(app, exercise, index, kg, reps)
                }
            }
            "gym_undo" -> Gym.undo(app, c.text("token"))
            "gym_rest_skip" -> Gym.skipRest()
            "gym_finish" -> Gym.finish(activity, app, c.text("workout"))
            else -> return false
        }
        return true
    }

    /** A permission dialog closed. [any] is whether anything was granted. */
    fun answered(request: Int, any: Boolean) {
        when (request) {
            Notebook.MIC_REQUEST -> if (!trial) Notebook.answered(activity, any)
            HealthDesk.REQUEST -> HealthDesk.answered(activity)
            Gym.HEALTH_REQUEST -> Gym.save(activity)
        }
    }

    private fun JsonObject.value(name: String) = this[name] as? JsonPrimitive
    private fun JsonObject.text(name: String) = value(name)?.contentOrNull.orEmpty()
    private fun JsonObject.int(name: String) = value(name)?.intOrNull
}

private fun wordsKept(activity: Activity) {
    Toast.makeText(activity, "Opened without your words. They're still here.", Toast.LENGTH_LONG).show()
}

/** Ask stays open with the words; this says why nothing happened. */
internal fun notOpened(activity: Activity) {
    Toast.makeText(activity, "Couldn't open it. Your words are still here.", Toast.LENGTH_LONG).show()
}
