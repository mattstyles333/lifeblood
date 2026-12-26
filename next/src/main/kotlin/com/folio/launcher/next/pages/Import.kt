package com.folio.launcher.next.pages

import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

// Bringing everything over from Opagent, and going back: what `blood/app/handover.blood` draws and asks for. Screens only.
// The engine sets `Import.source`; until it does, nothing shows.

/**
 * [stage]: "none" (no screen), "welcome", "blocked", "copying", "done", "failed", "access", "returning", "returned".
 * [why]: with "blocked": "missing", "old" (2.24.4 or older), "wrong", "recording", "approval_waiting", "action_running",
 * "silent_on", "safe_mode", "busy", "handed", "disabled", "has_data", "unreadable". With "failed": "space", "files",
 * "timeout", "opagent" or "". With "copying", once everything has arrived, what it still waits for: "disabled",
 * "safe_mode", "old", "wrong", "space", "busy" or "".
 * [share]: with "copying", the bytes copied of all bytes, 0 to 1. [stoppable]: false from the last step on.
 * [since], in every stage: the day Lifeblood took over, in words ("26 December"), "" when it never did. Settings shows
 * "Go back to Opagent" only with it. [notes], [changes], [events]: still unsent. [refused]: why going back isn't
 * possible now: "gone", "not_handed", "disabled", "other" or "". [asking]: a press is waiting on an answer; its buttons
 * give way to a line saying so.
 */
@Serializable
internal data class ImportSlice(
    val stage: String = "none",
    val why: String = "",
    val share: Float = 0f,
    val stoppable: Boolean = false,
    val parts: List<ImportPart> = emptyList(),
    val access: List<ImportAccess> = emptyList(),
    val since: String = "",
    val notes: Int = 0,
    val changes: Int = 0,
    val events: Int = 0,
    val refused: String = "",
    val asking: Boolean = false,
)

/** [id]: "settings", "pictures", "notes" or "gym" (gym and routine). [state]: "waiting", "copying" or "done". */
@Serializable
internal data class ImportPart(val id: String, val state: String)

/**
 * One thing Android can allow, listed in the order to ask. [id]: "home", "notifications", "notification_access", "dnd",
 * "usage", "alarms", "location", "location_always", "phone", "sms", "contacts", "calendar", "photos", "microphone",
 * "health", "battery", "accessibility", "shizuku", "hub_control". [was]: on in Opagent.
 */
@Serializable
internal data class ImportAccess(val id: String, val granted: Boolean, val was: Boolean)

/** One press each. */
internal enum class ImportAct(val wire: String) {
    Bring("bring"),
    Fresh("fresh"),
    Stop("stop"),
    Retry("retry"),
    /** From "blocked" or "failed" to "welcome". */
    Back("back"),
    /** From "done" to "access". */
    Continue("continue"),
    /** Leaves "access". */
    Finish("finish"),
    /** Held 800 ms in Settings. */
    Return("return"),
    ChooseHome("choose_home"),
    OpenOpagent("open_opagent"),
    /** The download of 2.24.5. */
    GetOpagent("get_opagent"),
    /** Lifeblood's own App info page. */
    AppInfo("app_info"),
    AndroidSettings("android_settings"),
    /** Opagent's App info page, to uninstall one signed by someone else. */
    OpagentInfo("opagent_info"),
}

internal interface ImportSource {
    val slices: Flow<ImportSlice>

    fun act(act: ImportAct)

    /** Opens the system page or dialog for one [ImportAccess.id]. */
    fun allow(id: String)
}

internal object Import {
    /** Set before the home is shown. */
    var source: ImportSource = object : ImportSource {
        override val slices = flowOf(ImportSlice())
        override fun act(act: ImportAct) = Unit
        override fun allow(id: String) = Unit
    }

    /** True if the command was one of these. */
    fun run(command: JsonObject): Boolean {
        fun text(name: String) = (command[name] as? JsonPrimitive)?.contentOrNull.orEmpty()
        when (text("do")) {
            "import" -> ImportAct.entries.firstOrNull { it.wire == text("act") }?.let(source::act)
            "import_allow" -> text("id").takeIf { it.isNotEmpty() }?.let(source::allow)
            else -> return false
        }
        return true
    }
}
