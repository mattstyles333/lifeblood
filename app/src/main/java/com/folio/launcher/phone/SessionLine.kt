package com.folio.launcher.phone

import com.folio.launcher.data.BoardSession
import java.time.Instant
import java.time.ZoneId

internal fun sessionLine(waiting: List<BoardSession>, place: String?, nowMs: Long, zone: ZoneId): Tidbit? {
    if (waiting.isEmpty() || place == "gym" || Instant.ofEpochMilli(nowMs).atZone(zone).hour !in 7..20) return null
    val oldest = waiting.minBy { it.waitingSinceMs ?: Long.MAX_VALUE }
    val elapsed = nowMs - (oldest.waitingSinceMs ?: return null)
    if (elapsed <= 10 * 60_000L) return null

    val minutes = elapsed / 60_000L
    val wait = if (minutes < 60) "${minutes}m" else "${minutes / 60}h"
    val title = oldest.title.take(48).trimEnd { it.isHighSurrogate() || it.isWhitespace() }
    return Tidbit(
        id = "session-${oldest.rootId}",
        kind = TidbitKind.Session,
        text = "$title needs you · $wait",
        action = "open_session:${oldest.rootId}",
        priority = 90,
        expiresAtMs = nowMs + 30 * 60_000L,
        receivedAtMs = nowMs,
    )
}
