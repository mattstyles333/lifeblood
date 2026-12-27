package com.folio.launcher.next

import android.content.res.AssetManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.core.graphics.scale
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.math.sqrt

/**
 * The pictures Settings asks for, decoded only while it does: the looks' Homes (`blood/app/tools/look_stills.sh` makes
 * those) and, as `extra_<key>`, one for each section of Extras in `assets/extras/<key>.webp`, where there is one.
 */
internal class Stills(
    private val assets: AssetManager,
    private val scope: CoroutineScope,
    /** Voyage is seen from the pilot's seat. */
    private val seated: () -> Boolean,
    private val post: (Int, ByteArray) -> Unit,
) {
    private var job: Job? = null

    /** [names] are wire names with a space between; an empty one lets every picture go. The last asked for wins. */
    fun want(names: String) {
        job?.cancel()
        job = scope.launch { post(Bridge.STILLS, withContext(Dispatchers.Default) { batch(names) }) }
    }

    private fun batch(names: String): ByteArray {
        val wanted = names.split(' ')
        // The host keeps them beside the icons in 16 MiB, and the interface says what is left (`room=`): the looks are
        // decoded as large as all of them fit, up to the size of the files.
        val room = wanted.firstNotNullOfOrNull { it.substringAfter("room=", "").toLongOrNull() }
        val looks = wanted.count { !it.startsWith("room=") && !it.startsWith("extra_") && !it.startsWith("view_") }
        val seat = seated()
        val width = if (room == null || looks == 0) {
            SMALL_WIDTH
        } else {
            sqrt(room.toDouble() / looks * WIDTH / (4 * HEIGHT)).toInt().coerceIn(SMALL_WIDTH, FILE_WIDTH)
        }
        val height = width * HEIGHT / WIDTH
        val found = wanted.mapNotNull { name ->
            val extra = name.removePrefix("extra_").takeIf { it != name }
            val view = VIEWS.indexOf(name)
            val id = when {
                view >= 0 -> FIRST_VIEW + view
                extra == null -> look(name)
                else -> EXTRAS.indexOf(extra).let { if (it < 0) 0 else FIRST_EXTRA + it }
            }
            if (id == 0) return@mapNotNull null
            // Voyage's picture is of the view in use.
            val path = when {
                view >= 0 -> "looks/${if (view == 0) "voyage" else "voyage-seat"}.webp"
                extra != null -> "extras/$extra.webp"
                name == "voyage" && seat -> "looks/voyage-seat.webp"
                // "Day and night" shows Cast's picture.
                name == "auto" -> "looks/cast.webp"
                else -> "looks/$name.webp"
            }
            runCatching { assets.open(path).use(BitmapFactory::decodeStream) }.getOrNull()?.let {
                id to when {
                    view >= 0 -> it.scale(SMALL_WIDTH, SMALL_WIDTH * HEIGHT / WIDTH)
                    extra == null -> it.scale(width, height)
                    else -> cut(it, EXTRA_WIDTH, EXTRA_HEIGHT)
                }
            }
        }
        return IconBook.write(found.map { it.first }, found.map { it.second })
    }

    /** A look's still has the id its row gives it; "Day and night" is 7. */
    private fun look(name: String): Int = if (name == "auto") AUTO else Theme.entries.firstOrNull { it.wire == name }?.still ?: 0

    /** The middle of [picture] in the shape wanted, at that size. */
    private fun cut(picture: Bitmap, width: Int, height: Int): Bitmap {
        val w = minOf(picture.width, picture.height * width / height).coerceAtLeast(1)
        val h = minOf(picture.height, picture.width * height / width).coerceAtLeast(1)
        return Bitmap.createBitmap(picture, (picture.width - w) / 2, (picture.height - h) / 2, w, h).scale(width, height)
    }

    private companion object {
        /** "Day and night"; the looks' ids are in `blood/kit/themes.blood`. */
        const val AUTO = 7

        /** Where the ids of Extras' pictures begin, under the new looks' 17. */
        const val FIRST_EXTRA = 9

        /** `settings_extras.VIEW_STILLS`, numbered from `settings_extras.FIRST_VIEW`: past the looks'. */
        val VIEWS = listOf("view_ship", "view_seat")
        const val FIRST_VIEW = 40

        /** `settings_extras.KEYS`, numbered from `settings_extras.FIRST_STILL`. */
        val EXTRAS = listOf("bedside", "mech", "away", "feel", "seasons", "lock", "voyage", "ambience")

        /** 2.75 to 1, the page's width by 120 pt; eight are about 5 MB. `icons.blood` refuses a side over `SIDE`. */
        const val EXTRA_WIDTH = 660
        const val EXTRA_HEIGHT = 240

        /** The files' width, the shape of a look's picture, and the least it is decoded to. */
        const val FILE_WIDTH = 360
        const val WIDTH = 250
        const val HEIGHT = 542
        const val SMALL_WIDTH = 180
    }
}
