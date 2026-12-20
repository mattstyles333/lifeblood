package com.folio.launcher.home

internal fun stableOrder(previous: List<String>, current: List<String>, newAtTop: Boolean): List<String> {
    val remaining = current.toMutableSet()
    val kept = previous.filter { remaining.remove(it) }
    return if (newAtTop) remaining.toList() + kept else kept + remaining
}
