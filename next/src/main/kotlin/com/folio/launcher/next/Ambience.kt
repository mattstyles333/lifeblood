package com.folio.launcher.next

import com.folio.launcher.hub.Sky
import com.folio.launcher.hub.Weather
import com.folio.launcher.places.PlaceState

/**
 * What the scene is told of the weather and the music, as `OpagentAmbience`'s fields in order: rain, snow, cloud, fog,
 * sun, wind (0..1), playing, the artwork's 0xRRGGBB, and whether the owner wants no weather. Weather unknown, or of
 * another place, is all zeros.
 */
internal fun ambienceOf(
    weather: Weather?, place: PlaceState, nowMs: Long, playing: Boolean, colour: Int, extras: Extras,
): FloatArray {
    val values = FloatArray(9)
    val at = (place as? PlaceState.At)?.name
    val here = weather?.takeIf { it.place.equals("here", true) || it.place.equals(at, true) }
    if (!extras.weatherInScene) {
        values[8] = 1f
    } else if (here != null) {
        val rise = here.sunriseMs
        val set = here.sunsetMs
        when (here.sky) {
            Sky.Rain -> values[0] = 1f
            Sky.Storm -> {
                values[0] = 1f
                values[5] = 0.7f
            }
            Sky.Snow -> values[1] = 1f
            Sky.Cloudy -> values[2] = 1f
            Sky.Fog -> values[3] = 1f
            Sky.Clear -> if (rise != null && set != null && nowMs in rise until set) values[4] = 1f
            Sky.Unknown -> {}
        }
    }
    if (playing && extras.musicInScene) {
        values[6] = 1f
        values[7] = colour.toFloat() // 24 bits, so exact
    }
    return values
}
