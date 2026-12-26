package com.folio.launcher.next.pages

import android.view.View
import com.folio.launcher.BuildConfig
import com.folio.launcher.HomeViewModel
import kotlin.math.abs
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map

/** What a hub page says in the trial app, whose hub stores stay empty. */
internal const val TRIAL_WHY = "This page needs your hub and comes with Lifeblood 3.0."

/** True in the app that must never act on the hub: nothing of the hub pages is read or written there. */
internal val trial: Boolean get() = BuildConfig.TRIAL

/** Which page the interface shows, as its command `page` last said: a wire name, or "ask" for the Ask overlay. */
internal object Shown {
    val page = MutableStateFlow("home")

    /** Counts Search opening and closing, which sends its slice again with the time it is then. */
    val searches = MutableStateFlow(0)

    /** [name] is the page on screen: the only time a page reads or refreshes anything. */
    fun active(name: String): Flow<Boolean> = page.map { it == name }.distinctUntilChanged()

    /** [values] only while [name] or the page beside it is on screen. */
    @OptIn(ExperimentalCoroutinesApi::class)
    fun <T> near(model: HomeViewModel, name: String, values: () -> Flow<T>): Flow<T> =
        combine(page, model.state.map { s -> s.pageLayout.pages.map { it.wire } }.distinctUntilChanged()) { shown, pages ->
            // As the pager lays them out: Settings follows an order that leaves it out, and the pet's page is last.
            val order = if ("settings" in pages) pages else pages + "settings"
            val at = order.indexOf(name)
            val here = if (shown == "pet") order.size else order.indexOf(shown)
            shown == name || (at >= 0 && here >= 0 && abs(at - here) <= 1)
        }.distinctUntilChanged().flatMapLatest { if (it) values() else emptyFlow() }
}

/** Keeps the screen on while anything asks for it. */
internal object Awake {
    private val reasons = HashSet<String>()
    private var view: View? = null

    @Synchronized fun on(view: View) {
        this.view = view
        apply()
    }

    @Synchronized fun want(reason: String, on: Boolean) {
        if (if (on) reasons.add(reason) else reasons.remove(reason)) apply()
    }

    private fun apply() {
        val target = view ?: return
        val keep = reasons.isNotEmpty()
        target.post { target.keepScreenOn = keep }
    }
}
