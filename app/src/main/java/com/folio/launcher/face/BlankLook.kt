package com.folio.launcher.face

import android.graphics.Bitmap
import android.graphics.Color
import android.os.Handler
import android.os.HandlerThread
import android.view.PixelCopy
import android.view.SurfaceView
import kotlin.math.abs

/** How far apart two pixels may be, per channel of 255, and still be one colour. */
private const val TOLERANCE = 8

/** Its own thread: a copy that hangs must not hold up [FaceWatch]'s deadlines or the main thread. */
private val looking by lazy { Handler(HandlerThread("face-look").apply { start() }.looper) }

/**
 * Whether the last frame on [view], Blood's own surface and not the scene under it, is one flat colour. [reply] gets
 * true only when that is certain, on another thread; a copy that fails or can't be made is null. Every pixel is read,
 * at full size: scaling down would step over thin ink. The picture is dropped here, never kept, logged or sent.
 *
 * A home that drew has something over a ground that is see-through or another colour, far more than [TOLERANCE] apart
 * in every theme: the sheet's handle over the dock, with an empty dock too, and the clock's opaque words or, where the
 * clock is off, the page marks. A frame with nothing in it, clear or one fill, is flat.
 */
internal fun lookBlank(view: SurfaceView, reply: (Boolean?) -> Unit) {
    looking.post {
        var picture: Bitmap? = null
        try {
            val copy = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
            picture = copy
            // Two corners that a copy writes over. One that says it worked and wrote nothing isn't flat.
            copy.setPixel(0, 0, Color.MAGENTA)
            copy.setPixel(copy.width - 1, copy.height - 1, Color.GREEN)
            PixelCopy.request(view, copy, { result ->
                reply(if (result == PixelCopy.SUCCESS) runCatching { flat(copy) }.getOrNull() else null)
                copy.recycle()
            }, looking)
        } catch (_: Throwable) {
            // No surface, or no memory for its picture: nothing is known.
            picture?.recycle()
            reply(null)
        }
    }
}

private fun flat(picture: Bitmap): Boolean {
    val row = IntArray(picture.width)
    var first: Int? = null
    for (y in 0 until picture.height) {
        picture.getPixels(row, 0, picture.width, 0, y, picture.width, 1)
        val one = first ?: row[0].also { first = it }
        for (pixel in row) {
            if (pixel != one && !near(pixel, one)) return false
        }
    }
    return true
}

private fun near(a: Int, b: Int): Boolean =
    abs(Color.alpha(a) - Color.alpha(b)) <= TOLERANCE && abs(Color.red(a) - Color.red(b)) <= TOLERANCE &&
        abs(Color.green(a) - Color.green(b)) <= TOLERANCE && abs(Color.blue(a) - Color.blue(b)) <= TOLERANCE
