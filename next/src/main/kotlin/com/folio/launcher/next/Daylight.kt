package com.folio.launcher.next

import com.folio.launcher.FolioApp
import java.time.Instant
import java.time.LocalTime
import java.time.ZoneId
import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin

/*
 * Whether the sun is up, from what the phone already holds: today's sunrise and sunset of the hub's weather where the
 * phone is, else the sun worked out here over a saved place, else 07:00 to 19:00. Nothing is asked for, sent or logged.
 */

private const val PLAIN_RISE = 7
private const val PLAIN_SET = 19
/** The sun's centre at sunrise: below the horizon by its own radius and the air's bending. */
private const val HORIZON_DEG = -0.833

internal fun daylight(app: FolioApp, nowMs: Long = System.currentTimeMillis()): Boolean {
    val zone = ZoneId.systemDefault()
    fun time(ms: Long) = Instant.ofEpochMilli(ms).atZone(zone).toLocalTime()
    val now = time(nowMs)
    val store = app.placesOrNull?.store
    val places = store?.places?.value.orEmpty()
    val at = places.firstOrNull { it.id == store?.current?.value }

    val weather = app.weather.now()?.takeIf { it.place.equals("here", true) || it.place.equals(at?.name, true) }
    val rise = weather?.sunriseMs?.let(::time)
    val set = weather?.sunsetMs?.let(::time)
    // Far north in summer the sun sets after midnight. Equal times are a day or night with no end: worked out below.
    if (rise != null && set != null && rise != set) {
        return if (rise < set) now >= rise && now < set else now >= rise || now < set
    }

    val place = (listOfNotNull(at) + places).firstOrNull { it.lat != null && it.lon != null }
    if (place != null) return sunUp(place.lat!!, place.lon!!, nowMs)
    return now >= LocalTime.of(PLAIN_RISE, 0) && now < LocalTime.of(PLAIN_SET, 0)
}

/** The sun's height over [lat], [lon] in degrees, by the usual low-precision formulae: good to a minute or two. */
private fun sunUp(lat: Double, lon: Double, nowMs: Long): Boolean {
    val days = nowMs / 86_400_000.0 - 10_957.5 // since noon on 1 January 2000, UTC
    val anomaly = Math.toRadians(357.529 + 0.98560028 * days)
    val longitude = Math.toRadians(
        280.459 + 0.98564736 * days + 1.915 * sin(anomaly) + 0.020 * sin(2 * anomaly),
    )
    val tilt = Math.toRadians(23.439 - 0.00000036 * days)
    val ascension = atan2(cos(tilt) * sin(longitude), cos(longitude))
    val declination = asin(sin(tilt) * sin(longitude))
    val hourAngle = Math.toRadians((18.697374558 + 24.06570982441908 * days) * 15 + lon) - ascension
    val phi = Math.toRadians(lat)
    val height = asin(sin(phi) * sin(declination) + cos(phi) * cos(declination) * cos(hourAngle))
    return height > Math.toRadians(HORIZON_DEG)
}
