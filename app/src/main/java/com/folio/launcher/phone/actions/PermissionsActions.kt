package com.folio.launcher.phone.actions

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.content.ContentValues
import android.content.Context
import android.net.wifi.SupplicantState
import android.net.wifi.WifiManager
import android.os.Build
import android.provider.CalendarContract
import android.provider.CallLog
import android.provider.Settings
import android.provider.Telephony
import android.telephony.PhoneNumberUtils
import com.folio.launcher.hub.HubProtocol
import com.folio.launcher.hub.bluetoothKind
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

internal object ContactsFindAction : PhoneAction {
    override val id = "contacts_find"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        listOfNotNull(Needs.missing(context, Manifest.permission.READ_CONTACTS))

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val q = args.stringArg("q") ?: return false
        if (q.isBlank() || q.length > 100) return false
        if (args.hasArg("limit")) {
            val limit = args.intArg("limit") ?: return false
            if (limit !in 1..50) return false
        }
        return true
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val q = args.stringArg("q") ?: return@withContext ActionResult.error("bad_args")
        val limit = (args.intArg("limit") ?: 10).coerceIn(1, 50)
        val contacts = PhoneContacts.find(context, q, limit)
        ActionResult.ok(buildJsonObject {
            put("count", contacts.size)
            put("contacts", buildJsonArray {
                contacts.forEach { contact ->
                    add(buildJsonObject {
                        put("name", contact.name)
                        put("numbers", buildJsonArray {
                            contact.numbers.forEach { add(JsonPrimitive(it)) }
                        })
                        put("emails", buildJsonArray {
                            contact.emails.forEach { add(JsonPrimitive(it)) }
                        })
                    })
                }
            })
        })
    }
}

internal object CallsRecentAction : PhoneAction {
    override val id = "calls_recent"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = buildList {
        Needs.missing(context, Manifest.permission.READ_CALL_LOG)?.let(::add)
        Needs.missing(context, Manifest.permission.READ_CONTACTS)?.let(::add)
    }

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        if (args.hasArg("limit")) {
            val limit = args.intArg("limit") ?: return false
            if (limit !in 1..100) return false
        }
        return true
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val limit = (args.intArg("limit") ?: 20).coerceIn(1, 100)
        val rows = ArrayList<JsonObject>()
        val projection = arrayOf(
            CallLog.Calls.NUMBER,
            CallLog.Calls.CACHED_NAME,
            CallLog.Calls.TYPE,
            CallLog.Calls.DATE,
            CallLog.Calls.DURATION,
        )
        runCatching {
            context.contentResolver.query(
                CallLog.Calls.CONTENT_URI,
                projection,
                null,
                null,
                "${CallLog.Calls.DATE} DESC",
            )?.use { cursor ->
                val numberIdx = cursor.getColumnIndexOrThrow(CallLog.Calls.NUMBER)
                val nameIdx = cursor.getColumnIndexOrThrow(CallLog.Calls.CACHED_NAME)
                val typeIdx = cursor.getColumnIndexOrThrow(CallLog.Calls.TYPE)
                val dateIdx = cursor.getColumnIndexOrThrow(CallLog.Calls.DATE)
                val durationIdx = cursor.getColumnIndexOrThrow(CallLog.Calls.DURATION)
                while (rows.size < limit && cursor.moveToNext()) {
                    val number = cursor.getString(numberIdx)?.trim().orEmpty()
                    val cached = cursor.getString(nameIdx)?.trim().takeUnless { it.isNullOrEmpty() }
                    val who = cached ?: PhoneContacts.nameForNumber(context, number) ?: number.ifEmpty { "unknown" }
                    val date = cursor.getLong(dateIdx)
                    rows += buildJsonObject {
                        put("who", who)
                        put("type", callType(cursor.getInt(typeIdx)))
                        put("at", HubProtocol.iso(date))
                        put("duration", cursor.getLong(durationIdx).coerceAtLeast(0L))
                    }
                }
            }
        }
        ActionResult.ok(buildJsonObject {
            put("count", rows.size)
            put("calls", buildJsonArray { rows.forEach { add(it) } })
        })
    }

    private fun callType(type: Int): String = when (type) {
        CallLog.Calls.INCOMING_TYPE -> "incoming"
        CallLog.Calls.OUTGOING_TYPE -> "outgoing"
        CallLog.Calls.MISSED_TYPE -> "missed"
        CallLog.Calls.VOICEMAIL_TYPE -> "voicemail"
        CallLog.Calls.REJECTED_TYPE -> "rejected"
        CallLog.Calls.BLOCKED_TYPE -> "blocked"
        CallLog.Calls.ANSWERED_EXTERNALLY_TYPE -> "answered_externally"
        else -> "other"
    }
}

internal object SmsRecentAction : PhoneAction {
    override val id = "sms_recent"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = buildList {
        Needs.missing(context, Manifest.permission.READ_SMS)?.let(::add)
        Needs.missing(context, Manifest.permission.READ_CONTACTS)?.let(::add)
    }

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        if (args.hasArg("limit")) {
            val limit = args.intArg("limit") ?: return false
            if (limit !in 1..100) return false
        }
        if (args.hasArg("from")) {
            val from = args.stringArg("from") ?: return false
            if (from.isBlank() || from.length > 100) return false
        }
        return true
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val limit = (args.intArg("limit") ?: 20).coerceIn(1, 100)
        val from = args.stringArg("from")?.trim()?.takeIf { it.isNotEmpty() }
        val fromNumber = from?.let { value ->
            when (val resolved = PhoneContacts.resolve(context, value)) {
                is RecipientResolution.Ok -> resolved.recipient.number
                is RecipientResolution.Err -> value
            }
        }
        val rows = ArrayList<JsonObject>()
        val projection = arrayOf(
            Telephony.Sms.ADDRESS,
            Telephony.Sms.BODY,
            Telephony.Sms.DATE,
            Telephony.Sms.TYPE,
        )
        runCatching {
            context.contentResolver.query(
                Telephony.Sms.CONTENT_URI,
                projection,
                null,
                null,
                "${Telephony.Sms.DATE} DESC",
            )?.use { cursor ->
                val addressIdx = cursor.getColumnIndexOrThrow(Telephony.Sms.ADDRESS)
                val bodyIdx = cursor.getColumnIndexOrThrow(Telephony.Sms.BODY)
                val dateIdx = cursor.getColumnIndexOrThrow(Telephony.Sms.DATE)
                val typeIdx = cursor.getColumnIndexOrThrow(Telephony.Sms.TYPE)
                var scanned = 0
                while (rows.size < limit && cursor.moveToNext() && scanned < MAX_SCAN) {
                    scanned++
                    val address = cursor.getString(addressIdx)?.trim().orEmpty()
                    if (fromNumber != null && !sameNumber(fromNumber, address)) continue
                    val who = PhoneContacts.nameForNumber(context, address) ?: address.ifEmpty { "unknown" }
                    val date = cursor.getLong(dateIdx)
                    val incoming = cursor.getInt(typeIdx) == Telephony.Sms.MESSAGE_TYPE_INBOX
                    rows += buildJsonObject {
                        put("who", who)
                        put("body", cursor.getString(bodyIdx).orEmpty())
                        put("at", HubProtocol.iso(date))
                        put("incoming", incoming)
                    }
                }
            }
        }
        ActionResult.ok(buildJsonObject {
            put("count", rows.size)
            put("messages", buildJsonArray { rows.forEach { add(it) } })
        })
    }

    private fun sameNumber(a: String, b: String): Boolean {
        if (a == b) return true
        return runCatching { PhoneNumberUtils.compare(a, b) }.getOrDefault(false)
    }

    private const val MAX_SCAN = 1000
}

internal object BtDevicesAction : PhoneAction {
    override val id = "bt_devices"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        listOfNotNull(Needs.missing(context, Manifest.permission.BLUETOOTH_CONNECT))

    @SuppressLint("MissingPermission")
    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val manager = context.getSystemService(BluetoothManager::class.java)
            ?: return@withContext ActionResult.error("failed:bluetooth")
        val adapter = manager.adapter ?: return@withContext ActionResult.error("failed:bluetooth")
        val bonded = runCatching { adapter.bondedDevices }.getOrDefault(emptySet())
        val connected = LinkedHashMap<String, android.bluetooth.BluetoothDevice>()
        for (profile in listOf(BluetoothProfile.GATT, BluetoothProfile.A2DP, BluetoothProfile.HEADSET)) {
            runCatching { manager.getConnectedDevices(profile) }.getOrNull().orEmpty().forEach { device ->
                val address = runCatching { device.address }.getOrNull() ?: return@forEach
                connected.putIfAbsent(address, device)
            }
        }
        val all = LinkedHashMap<String, android.bluetooth.BluetoothDevice>()
        for (device in bonded) {
            val address = runCatching { device.address }.getOrNull() ?: continue
            all[address] = device
        }
        for ((address, device) in connected) all.putIfAbsent(address, device)
        val bondedAddresses = bonded.mapNotNull { runCatching { it.address }.getOrNull() }.toSet()
        ActionResult.ok(buildJsonObject {
            put("count", all.size)
            put("devices", buildJsonArray {
                for ((address, device) in all) {
                    val name = runCatching { device.name }.getOrNull()?.takeIf { it.isNotBlank() }
                        ?: runCatching { device.address }.getOrNull()
                        ?: "Bluetooth"
                    val kind = bluetoothKind(runCatching { device.bluetoothClass }.getOrNull())
                    add(buildJsonObject {
                        put("name", name)
                        put("kind", kind)
                        put("bonded", address in bondedAddresses)
                        put("connected", address in connected)
                    })
                }
            })
        })
    }
}

internal object WifiInfoAction : PhoneAction {
    override val id = "wifi_info"
    override val kind = ActionKind.Read
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> {
        val permission = if (Build.VERSION.SDK_INT >= 33) {
            Manifest.permission.NEARBY_WIFI_DEVICES
        } else {
            Manifest.permission.ACCESS_FINE_LOCATION
        }
        return listOfNotNull(Needs.missing(context, permission))
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val wifi = context.applicationContext.getSystemService(WifiManager::class.java)
            ?: return@withContext ActionResult.error("failed:wifi")
        val info = runCatching { wifi.connectionInfo }.getOrNull()
            ?: return@withContext ActionResult.error("failed:wifi")
        val connected = info.networkId != -1 && info.supplicantState == SupplicantState.COMPLETED
        val ssid = if (connected) {
            info.ssid?.trim('"')?.takeIf { it.isNotBlank() && !it.equals("<unknown ssid>", ignoreCase = true) }
        } else {
            null
        }
        val signal = if (connected && info.rssi != -127) info.rssi else null
        ActionResult.ok(buildJsonObject {
            if (ssid != null) put("ssid", ssid) else put("ssid", JsonNull)
            if (signal != null) put("signal", signal) else put("signal", JsonNull)
            put("connected", connected)
        })
    }
}

internal object BrightnessSetAction : PhoneAction {
    override val id = "brightness_set"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> =
        if (Needs.hasWriteSettings(context)) emptyList() else listOf(Needs.WRITE_SETTINGS)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val pct = args.intArg("pct") ?: return false
        return pct in 0..100
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val pct = args.intArg("pct") ?: return@withContext ActionResult.error("bad_args")
        val value = ((pct * 255 + 50) / 100).coerceIn(0, 255)
        val ok = runCatching {
            Settings.System.putInt(
                context.contentResolver,
                Settings.System.SCREEN_BRIGHTNESS_MODE,
                Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL,
            )
            Settings.System.putInt(
                context.contentResolver,
                Settings.System.SCREEN_BRIGHTNESS,
                value,
            )
        }.getOrDefault(false)
        if (!ok) return@withContext ActionResult.error("failed:brightness")
        ActionResult.ok(buildJsonObject {
            put("pct", pct)
            put("value", value)
        })
    }
}

internal object CalendarAddAction : PhoneAction {
    override val id = "calendar_add"
    override val kind = ActionKind.Act
    override val module = ActionModule.Core

    override fun needs(context: Context): List<String> = buildList {
        Needs.missing(context, Manifest.permission.WRITE_CALENDAR)?.let(::add)
        Needs.missing(context, Manifest.permission.READ_CALENDAR)?.let(::add)
    }

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val title = args.stringArg("title") ?: return false
        if (title.isBlank() || title.length > 200) return false
        val startMs = parseTime(args.stringArg("start") ?: return false) ?: return false
        val endMs = parseTime(args.stringArg("end") ?: return false) ?: return false
        if (endMs <= startMs) return false
        if (args.hasArg("location")) {
            val location = args.stringArg("location") ?: return false
            if (location.length > 200) return false
        }
        return true
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.IO) {
        val title = args.stringArg("title") ?: return@withContext ActionResult.error("bad_args")
        val startMs = parseTime(args.stringArg("start") ?: return@withContext ActionResult.error("bad_args"))
            ?: return@withContext ActionResult.error("bad_args")
        val endMs = parseTime(args.stringArg("end") ?: return@withContext ActionResult.error("bad_args"))
            ?: return@withContext ActionResult.error("bad_args")
        val location = args.stringArg("location")?.takeIf { it.isNotBlank() }
        val calendar = primaryWritableCalendar(context)
            ?: return@withContext ActionResult.error("failed:no_calendar")
        val values = ContentValues().apply {
            put(CalendarContract.Events.CALENDAR_ID, calendar.first)
            put(CalendarContract.Events.TITLE, title)
            put(CalendarContract.Events.DTSTART, startMs)
            put(CalendarContract.Events.DTEND, endMs)
            put(CalendarContract.Events.EVENT_TIMEZONE, ZoneId.systemDefault().id)
            put(CalendarContract.Events.HAS_ALARM, 0)
            if (location != null) put(CalendarContract.Events.EVENT_LOCATION, location)
        }
        val uri = runCatching {
            context.contentResolver.insert(CalendarContract.Events.CONTENT_URI, values)
        }.getOrNull() ?: return@withContext ActionResult.error("failed:calendar")
        ActionResult.ok(buildJsonObject {
            put("id", uri.lastPathSegment.orEmpty())
            put("calendar", calendar.second)
            put("title", title)
            put("start", HubProtocol.iso(startMs))
            put("end", HubProtocol.iso(endMs))
            if (location != null) put("location", location)
        })
    }

    private fun parseTime(raw: String): Long? {
        if (raw.isBlank() || raw.length > 64) return null
        return runCatching { OffsetDateTime.parse(raw).toInstant().toEpochMilli() }.getOrNull()
            ?: runCatching { Instant.parse(raw).toEpochMilli() }.getOrNull()
    }

    @SuppressLint("Range")
    private fun primaryWritableCalendar(context: Context): Pair<Long, String>? {
        val projection = arrayOf(
            CalendarContract.Calendars._ID,
            CalendarContract.Calendars.CALENDAR_DISPLAY_NAME,
            CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL,
            CalendarContract.Calendars.IS_PRIMARY,
        )
        val selection = "${CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL} >= ? AND " +
            "${CalendarContract.Calendars.VISIBLE} = ?"
        val args = arrayOf(
            CalendarContract.Calendars.CAL_ACCESS_CONTRIBUTOR.toString(),
            "1",
        )
        val order = "${CalendarContract.Calendars.IS_PRIMARY} DESC, ${CalendarContract.Calendars._ID} ASC"
        return runCatching {
            context.contentResolver.query(
                CalendarContract.Calendars.CONTENT_URI,
                projection,
                selection,
                args,
                order,
            )?.use { cursor ->
                if (!cursor.moveToFirst()) return@use null
                val id = cursor.getLong(cursor.getColumnIndexOrThrow(CalendarContract.Calendars._ID))
                val name = cursor.getString(cursor.getColumnIndexOrThrow(CalendarContract.Calendars.CALENDAR_DISPLAY_NAME))
                    ?.takeIf { it.isNotBlank() } ?: "Calendar"
                id to name
            }
        }.getOrNull()
    }
}
