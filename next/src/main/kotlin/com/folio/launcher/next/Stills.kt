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

/**
 * The pictures Settings asks for, decoded only while it does: the looks' Homes (`blood/app/tools/look_stills.sh` makes
 * those) and, as `extra_<key>`, one for each section of Extras in `assets/extras/<key>.webp`, where there is one.
 */
internal class Stills(private val assets: AssetManager, private val scope: CoroutineScope, private val post: (Int, ByteArray) -> Unit) {
    private var job: Job? = null

    /** [names] are wire names with a space between; an empty one lets every picture go. The last asked for wins. */
    fun want(names: String) {
        job?.cancel()
        job = scope.launch { post(Bridge.STILLS, withContext(Dispatchers.Default) { batch(names) }) }
    }

    private fun batch(names: String): ByteArray {
        val found = names.split(' ').mapNotNull { name ->
            val extra = name.removePrefix("extra_").takeIf { it != name }
            val id = if (extra == null) NAMES.indexOf(name) + 1 else EXTRAS.indexOf(extra).let { if (it < 0) 0 else FIRST_EXTRA + it }
            if (id == 0) return@mapNotNull null
            val path = if (extra == null) "looks/$name.webp" else "extras/$extra.webp"
            runCatching { assets.open(path).use(BitmapFactory::decodeStream) }.getOrNull()
                ?.let { id to if (extra == null) it.scale(WIDTH, HEIGHT) else cut(it, EXTRA_WIDTH, EXTRA_HEIGHT) }
        }
        return IconBook.write(found.map { it.first }, found.map { it.second })
    }

    /** The middle of [picture] in the shape wanted, at that size. */
    private fun cut(picture: Bitmap, width: Int, height: Int): Bitmap {
        val w = minOf(picture.width, picture.height * width / height).coerceAtLeast(1)
        val h = minOf(picture.height, picture.width * height / width).coerceAtLeast(1)
        return Bitmap.createBitmap(picture, (picture.width - w) / 2, (picture.height - h) / 2, w, h).scale(width, height)
    }

    private companion object {
        /** In the order of the ids: `still_of` in settings.blood. */
        val NAMES = listOf("signal", "land", "glass", "strand", "cast", "world", "auto", "voyage")

        /** `settings_extras.KEYS`, numbered from `settings_extras.FIRST_STILL`. */
        val EXTRAS = listOf("bedside", "mech", "away", "feel", "seasons", "lock", "voyage", "ambience")
        const val FIRST_EXTRA = 64

        /** 2.75 to 1, the page's width by 120 pt; eight are about 5 MB. `icons.blood` refuses a side over `SIDE`. */
        const val EXTRA_WIDTH = 660
        const val EXTRA_HEIGHT = 240

        /** Eight of these fit in what the icons leave of the host's 16 MiB. */
        const val WIDTH = 250
        const val HEIGHT = 542
    }
}
