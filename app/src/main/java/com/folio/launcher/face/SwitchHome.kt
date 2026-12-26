package com.folio.launcher.face

import android.content.Context
import com.folio.launcher.FolioApp
import com.folio.launcher.handover.Handover
import com.folio.launcher.handover.HandoverRole
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

/** Every preferences file written with `apply()`, which a kill can outrun, or can fail to save. */
private val APPLIED = listOf(
    "folio_hub_control", "routine", "folio_places", "notebook", "next_look", "next_settings", "folio_update",
    "folio_dnd", "folio_notices", "gym", "next_gym", "folio_push", "folio_weather", "folio_telemetry",
    "folio_migrations", "folio_home_front", "folio_scroll_limit", "quiet",
)

/** How long a switch of home waits for earlier presses to reach the disk. */
private const val SAVE_LIMIT_MS = 5_000L

/**
 * The owner's press on the other home: what earlier presses still have on the way to disk first, so that no switch
 * turned off comes back on, then the choice and a restart. False: something couldn't be saved in time, the home is
 * unchanged and nothing restarts.
 */
internal suspend fun FolioApp.switchHome(to: Face): Boolean {
    // Lifeblood's hand-over screens are drawn by the Blood home only: no leaving it while they are needed.
    if (to != Face.BLOOD && Handover.role == HandoverRole.TAKER && !Handover.mayWork()) {
        Handover.say()
        return false
    }
    val ledger = face ?: return false
    val saved = try {
        withTimeoutOrNull(SAVE_LIMIT_MS) {
            // A commit that changes nothing still waits for the writes queued before it, and tries a failed one again.
            val applied = withContext(Dispatchers.IO) {
                APPLIED.map { getSharedPreferences(it, Context.MODE_PRIVATE).edit().commit() }.all { it }
            }
            // Writes to the store go in order, so this one lands after every earlier press.
            prefsStore.update { it }
            applied && hub.disconnectStored()
        } == true
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        false
    }
    // choose() commits, so off the main thread; it ends the process itself once the choice is saved.
    return saved && withContext(Dispatchers.IO) { ledger.choose(to) }
}
