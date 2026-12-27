package com.folio.launcher.next

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.provider.ContactsContract
import android.provider.ContactsContract.CommonDataKinds.Event
import java.time.LocalDate
import java.time.temporal.ChronoUnit
import kotlin.math.roundToInt

/**
 * The time of year as the scene reads it (`blood/scene/year.blood`): how far into spring, autumn and winter, 0..255 each
 * from the lowest byte up, then the day. Summer is what is left and changes nothing, so a summer's day is 0. Northern
 * seasons, from the date alone.
 */
internal object Season {
    private const val NEW_YEAR = 1
    private const val CHRISTMAS = 2
    private const val HALLOWEEN = 3
    private const val EASTER = 4
    private const val BONFIRE = 5
    private const val BIRTHDAY = 6

    /** Days a season takes to give way to the next, half of them on each side of the 1st. */
    private const val BLEND = 14f

    fun word(date: LocalDate, seasons: Boolean, specialDays: Boolean, birthday: Boolean): Int {
        var word = 0
        if (seasons) {
            word = weight(date, 3) or (weight(date, 9) shl 8) or (weight(date, 12) shl 16)
        }
        val day = (if (specialDays) holiday(date) else 0).takeIf { it != 0 } ?: if (birthday) BIRTHDAY else 0
        return word or (day shl 24)
    }

    /** How much of the season that starts on the 1st of [month] and lasts three months, 0..255. */
    private fun weight(date: LocalDate, month: Int): Int {
        val most = (-1..1).maxOf {
            val start = LocalDate.of(date.year + it, month, 1)
            val since = ChronoUnit.DAYS.between(start, date) + 0.5f
            val left = ChronoUnit.DAYS.between(date, start.plusMonths(3)) - 0.5f
            minOf(since / BLEND + 0.5f, left / BLEND + 0.5f).coerceIn(0f, 1f)
        }
        return (most * 255).roundToInt()
    }

    private fun holiday(date: LocalDate): Int {
        val month = date.monthValue
        val day = date.dayOfMonth
        return when {
            month == 12 && day == 31 || month == 1 && day == 1 -> NEW_YEAR
            month == 12 && day in 24..26 -> CHRISTMAS
            month == 10 && day == 31 -> HALLOWEEN
            month == 11 && day == 5 -> BONFIRE
            // Good Friday to Easter Monday.
            ChronoUnit.DAYS.between(easter(date.year), date) in -2..1 -> EASTER
            else -> 0
        }
    }

    /** Easter Sunday, by the Gregorian computus. */
    private fun easter(year: Int): LocalDate {
        val a = year % 19
        val b = year / 100
        val c = year % 100
        val h = (19 * a + b - b / 4 - (b - (b + 8) / 25 + 1) / 3 + 15) % 30
        val l = (32 + 2 * (b % 4) + 2 * (c / 4) - h - c % 4) % 7
        val n = h + l - 7 * ((a + 11 * h + 22 * l) / 451) + 114
        return LocalDate.of(year, n / 31, n % 31 + 1)
    }

    /**
     * Whether a contact's birthday is [date]; false without contacts access, which is never asked for here. Only rows are
     * counted: no name is read. 29 February is marked on the 28th in a year without one. Not on the main thread.
     */
    fun birthday(context: Context, date: LocalDate): Boolean = runCatching {
        if (context.checkSelfPermission(Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
            return false
        }
        val days = mutableListOf("%02d-%02d".format(java.util.Locale.ROOT, date.monthValue, date.dayOfMonth))
        if (date.monthValue == 2 && date.dayOfMonth == 28 && !date.isLeapYear) days += "02-29"
        context.contentResolver.query(
            ContactsContract.Data.CONTENT_URI,
            arrayOf(ContactsContract.Data._ID),
            "${ContactsContract.Data.MIMETYPE} = ? AND ${Event.TYPE} = ${Event.TYPE_BIRTHDAY} AND (" +
                days.joinToString(" OR ") { "${Event.START_DATE} LIKE ?" } + ")",
            (listOf(Event.CONTENT_ITEM_TYPE) + days.map { "%-$it" }).toTypedArray(),
            null,
        )?.use { it.count > 0 } ?: false
    }.getOrDefault(false)
}
