package com.folio.launcher.next

import android.content.res.AssetManager
import android.graphics.BitmapFactory
import androidx.core.graphics.scale
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * The pictures of the looks' Homes, decoded only while Settings asks for them. `blood/app/tools/look_stills.sh` makes
 * the files.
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
            val id = NAMES.indexOf(name) + 1
            if (id == 0) return@mapNotNull null
            runCatching { assets.open("looks/$name.webp").use(BitmapFactory::decodeStream) }.getOrNull()
                ?.let { id to it.scale(WIDTH, HEIGHT) }
        }
        return IconBook.write(found.map { it.first }, found.map { it.second })
    }

    private companion object {
        /** In the order of the ids: `still_of` in settings.blood. */
        val NAMES = listOf("signal", "land", "glass", "strand", "cast", "world", "auto", "voyage")

        /** Seven of these fit in what the icons leave of the host's 16 MiB. */
        const val WIDTH = 250
        const val HEIGHT = 542
    }
}
