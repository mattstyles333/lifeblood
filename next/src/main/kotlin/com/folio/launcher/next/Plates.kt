package com.folio.launcher.next

import android.content.res.AssetManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * The drawer's plates in one theme: `assets/arcs/<theme>.webp`, cut into the tiles `<theme>.txt` lists
 * (`blood/app/tools/drawer_plates.py` makes both). A theme without them sends none, and keeps the drawn arcs.
 */
internal class Plates(private val assets: AssetManager, private val scope: CoroutineScope, private val post: (Int, ByteArray) -> Unit) {
    private var job: Job? = null

    /** [theme] is a wire name; an empty one lets the tiles go at once, to make room. The last asked for wins. */
    fun want(theme: String) {
        job?.cancel()
        // The old look's tiles go before the new ones are even decoded.
        post(Bridge.PLATES, IconBook.write(emptyList(), emptyList()))
        if (theme.isEmpty()) return
        job = scope.launch { post(Bridge.PLATES, withContext(Dispatchers.Default) { batch(theme) }) }
    }

    private fun batch(theme: String): ByteArray {
        val tiles = runCatching {
            val atlas = assets.open("arcs/$theme.webp").use(BitmapFactory::decodeStream)!!
            val lines = assets.open("arcs/$theme.txt").use { it.bufferedReader().readLines() }
            lines.map { line ->
                // Plate, then the box in the atlas, then where it lies in the picture.
                val (plate, ax, ay, w, h, tx, ty) = Tile(line.split(' ').map(String::toInt))
                // Where it lies travels in the id: `plates.blood` reads it back.
                val id = 1 + (plate shl 20 or (ty shl 10) or tx)
                id to Bitmap.createBitmap(atlas, ax, ay, w, h)
            }
        }.getOrDefault(emptyList())
        return IconBook.write(tiles.map { it.first }, tiles.map { it.second })
    }

    private class Tile(private val of: List<Int>) {
        operator fun component1() = of[0]
        operator fun component2() = of[1]
        operator fun component3() = of[2]
        operator fun component4() = of[3]
        operator fun component5() = of[4]
        operator fun component6() = of[5]
        operator fun component7() = of[6]
    }
}
