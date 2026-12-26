package com.folio.launcher.notify

import android.content.ContentValues
import android.content.Context
import android.provider.MediaStore
import com.folio.launcher.BuildConfig
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Adds Opagent's 11 sound files to the phone's own notification sounds (Notifications/Lifeblood/)
 * so other apps can pick them. Idempotent: an entry that already exists is skipped.
 */
object PhoneSounds {
    private val RELATIVE_PATH = "Notifications/${BuildConfig.APP_NAME}/"

    data class Result(val added: Int, val existing: Int, val failed: Int) {
        val line: String
            get() = when {
                added == 0 && failed == 0 -> "Already on the phone"
                failed == 0 -> "Added $added ${if (added == 1) "sound" else "sounds"}"
                added == 0 -> "$failed failed"
                else -> "Added $added · $failed failed"
            }
    }

    /** Runs on IO and never throws to the UI. */
    suspend fun addAll(context: Context): Result = withContext(Dispatchers.IO) {
        try {
            addAllBlocking(context.applicationContext)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Result(added = 0, existing = 0, failed = SoundRole.entries.size)
        }
    }

    private fun addAllBlocking(context: Context): Result {
        var added = 0
        var existing = 0
        var failed = 0
        for (role in SoundRole.entries) {
            val displayName = "${BuildConfig.APP_NAME} ${role.label}.ogg"
            val ok = runCatching { addOne(context, role, displayName) }.getOrNull()
            when (ok) {
                true -> added++
                false -> existing++
                null -> failed++
            }
        }
        return Result(added = added, existing = existing, failed = failed)
    }

    /** true added, false already present, null failed. */
    private fun addOne(context: Context, role: SoundRole, displayName: String): Boolean? {
        val resolver = context.contentResolver
        val collection = MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
        val exists = runCatching {
            resolver.query(
                collection,
                arrayOf(MediaStore.MediaColumns._ID),
                "${MediaStore.MediaColumns.RELATIVE_PATH} = ? AND ${MediaStore.MediaColumns.DISPLAY_NAME} = ?",
                arrayOf(RELATIVE_PATH, displayName),
                null,
            )?.use { it.moveToFirst() } == true
        }.getOrNull()
        if (exists == true) return false
        if (exists == null) return null
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, displayName)
            put(MediaStore.MediaColumns.TITLE, "${BuildConfig.APP_NAME} ${role.label}")
            put(MediaStore.MediaColumns.RELATIVE_PATH, RELATIVE_PATH)
            put(MediaStore.MediaColumns.MIME_TYPE, "audio/ogg")
            put(MediaStore.Audio.Media.IS_NOTIFICATION, 1)
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val uri = runCatching { resolver.insert(collection, values) }.getOrNull() ?: return null
        return try {
            val wrote = context.resources.openRawResource(role.raw).use { input ->
                resolver.openOutputStream(uri)?.use { out -> input.copyTo(out) } != null
            }
            if (!wrote) error("no output stream")
            val done = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
            resolver.update(uri, done, null, null)
            true
        } catch (e: Exception) {
            runCatching { resolver.delete(uri, null, null) }
            null
        }
    }
}
