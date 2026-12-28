package com.folio.launcher.next

import android.graphics.Bitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.core.graphics.scale
import com.folio.launcher.data.AppArt
import com.folio.launcher.data.LaunchableApp
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.sqrt
import java.util.stream.Collectors

/** One icon of a batch. Two are equal when they are the same art under the same id. */
internal data class Icon(val id: Int, val art: AppArt)

/** Gives each drawn icon a number of its own, so an app that changes its icon gets a new one. One thread. */
internal class IconBook {
    private val known = HashMap<String, Icon>()
    private var last = 0

    fun number(apps: List<LaunchableApp>): List<Icon> {
        val icons = apps.take(MOST).map { app ->
            known[app.key]?.takeIf { it.art === app.art } ?: Icon(++last, app.art).also { known[app.key] = it }
        }
        known.keys.retainAll(apps.mapTo(HashSet()) { it.key })
        return icons
    }

    companion object {
        /** The host has 1024 places for pictures, and the interface wants some for itself. */
        const val MOST = 1000

        private const val SIDE = 144

        /**
         * The host keeps 16 MiB of pictures in all. This is what the icons may take of it: 151 at full size, and with more
         * apps than that every icon is drawn a little smaller.
         */
        const val BUDGET = 12 * 1024 * 1024

        /** u32 count, then for each: u32 id, u16 width, u16 height and its RGBA rows, alpha not multiplied in. */
        fun batch(icons: List<Icon>): ByteArray {
            val side = minOf(SIDE, sqrt(BUDGET / 4.0 / icons.size.coerceAtLeast(1)).toInt())
            // A new interface needs them all, and they may have been let go: drawn again side by side.
            val drawn = icons.parallelStream().map { fit(it.art.image().asAndroidBitmap(), side) }.collect(Collectors.toList())
            val out = write(icons.map { it.id }, drawn)
            // The renderer has its own copy from here on.
            icons.forEach { it.art.release() }
            return out
        }

        /** The batch [batch] describes, of pictures that are already the size they are to be. */
        fun write(ids: List<Int>, pictures: List<Bitmap>): ByteArray {
            val out = ByteBuffer.allocate(4 + pictures.sumOf { 8 + it.width * it.height * 4 }).order(ByteOrder.LITTLE_ENDIAN)
            out.putInt(pictures.size)
            // One scratch for the whole batch, as large as its largest picture, and gone when the call returns.
            val row = IntArray(pictures.maxOfOrNull { it.width * it.height } ?: 0)
            pictures.forEachIndexed { at, picture ->
                val count = picture.width * picture.height
                picture.getPixels(row, 0, picture.width, 0, 0, picture.width, picture.height)
                out.putInt(ids[at]).putShort(picture.width.toShort()).putShort(picture.height.toShort())
                // 0xAARRGGBB to the bytes R, G, B, A.
                for (i in 0 until count) {
                    val c = row[i]
                    row[i] = (c and 0xFF00FF00.toInt()) or ((c shr 16) and 0xFF) or ((c and 0xFF) shl 16)
                }
                // One copy of the whole picture, not a bounds-checked put for each of its pixels.
                out.asIntBuffer().put(row, 0, count)
                out.position(out.position() + count * 4)
            }
            return out.array()
        }

        private fun fit(image: Bitmap, side: Int): Bitmap {
            val longest = maxOf(image.width, image.height)
            if (longest <= side) return image
            return image.scale(
                (image.width * side / longest).coerceAtLeast(1),
                (image.height * side / longest).coerceAtLeast(1),
            )
        }
    }
}
