package com.folio.launcher.data

import android.graphics.Bitmap
import android.graphics.Color

/** One colour that stands for a piece of artwork. Call off the main thread. */
internal object ArtworkColour {
    private const val SIDE = 32
    private const val HUES = 24

    /**
     * 0xRRGGBB of the hue that holds most of the artwork's strong colour, made vivid; 0 when too little of it has any
     * colour (black, white, grey or brown-grey covers), so the look keeps its own.
     */
    fun of(art: Bitmap): Int {
        val readable = if (art.config == Bitmap.Config.HARDWARE) art.copy(Bitmap.Config.ARGB_8888, false) else art
        val small = Bitmap.createScaledBitmap(readable, SIDE, SIDE, true)
        val pixels = IntArray(SIDE * SIDE)
        small.getPixels(pixels, 0, SIDE, 0, 0, SIDE, SIDE)
        val weight = FloatArray(HUES)
        val red = FloatArray(HUES)
        val green = FloatArray(HUES)
        val blue = FloatArray(HUES)
        val hsv = FloatArray(3)
        for (p in pixels) {
            Color.colorToHSV(p, hsv)
            if (hsv[1] < 0.35f || hsv[2] < 0.25f) continue
            val bin = (hsv[0] / 360f * HUES).toInt().coerceIn(0, HUES - 1)
            val w = hsv[1] * hsv[1] * hsv[2]
            weight[bin] += w
            red[bin] += w * Color.red(p)
            green[bin] += w * Color.green(p)
            blue[bin] += w * Color.blue(p)
        }
        // Neighbouring bins count together: a colour on a bin's edge is still one colour.
        fun around(i: Int) = weight[(i + HUES - 1) % HUES] + weight[i] + weight[(i + 1) % HUES]
        val best = (0 until HUES).maxByOrNull(::around) ?: return 0
        if (around(best) < pixels.size * 0.02f || weight[best] <= 0f) return 0
        Color.RGBToHSV(
            (red[best] / weight[best]).toInt(), (green[best] / weight[best]).toInt(),
            (blue[best] / weight[best]).toInt(), hsv,
        )
        hsv[1] = hsv[1].coerceAtLeast(0.7f)
        hsv[2] = 0.92f
        return Color.HSVToColor(hsv) and 0xffffff
    }
}
