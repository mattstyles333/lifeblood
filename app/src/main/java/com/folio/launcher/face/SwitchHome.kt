package com.folio.launcher.face

import android.content.Context
import com.folio.launcher.FolioApp
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** The preferences Settings' switches save with `apply()`, which a kill can outrun. */
private val APPLIED = listOf("folio_hub_control", "routine", "folio_places", "notebook", "next_look")

/**
 * The owner's press on the other home: what earlier presses still have on the way to disk first, so that no switch
 * turned off comes back on, then the choice and a restart. False: the choice wasn't saved and nothing restarts.
 */
internal suspend fun FolioApp.switchHome(to: Face): Boolean {
    val ledger = face ?: return false
    try {
        // A commit that changes nothing still waits for the writes queued before it.
        withContext(Dispatchers.IO) {
            for (name in APPLIED) getSharedPreferences(name, Context.MODE_PRIVATE).edit().commit()
        }
        // Writes to the store go in order, so this one lands after every earlier press.
        prefsStore.update { it }
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        return false
    }
    return ledger.choose(to)
}
