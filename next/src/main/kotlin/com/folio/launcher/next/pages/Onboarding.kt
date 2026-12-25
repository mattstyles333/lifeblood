package com.folio.launcher.next.pages

import com.folio.launcher.FolioApp
import com.folio.launcher.HomeViewModel
import com.folio.launcher.data.PrefsStore
import com.folio.launcher.data.RingerController
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable

@Serializable
internal data class OnboardingSlice(val offer: Boolean)

/** Whether to offer to become the home app, from what Opagent already remembers of its first run. */
internal object Onboarding {
    fun slices(model: HomeViewModel): Flow<OnboardingSlice> {
        val app = model.getApplication<FolioApp>()
        // The state only says when to look again: before its first build it reads "not the home app".
        val changed = model.state.map { it.isDefaultHome }.distinctUntilChanged()
        return combine(PrefsStore(app).data, changed) { prefs, _ ->
            // Each is a first-run step the owner has been past: Not now, the permissions step, the photo step.
            // `wallpaperSet` is not: a fresh install sets it by itself with the first print.
            val finished = prefs.skippedRole || prefs.accessOffered || prefs.skippedWallpaper
            val home = RingerController.isDefaultHome(app)
            // Once it has been the home app the step is done, so choosing another home later brings no offer.
            if (home && !finished) withContext(Dispatchers.Main) { model.skipRole() }
            OnboardingSlice(offer = !home && !finished)
        }.catch { emit(OnboardingSlice(offer = false)) }
    }
}
