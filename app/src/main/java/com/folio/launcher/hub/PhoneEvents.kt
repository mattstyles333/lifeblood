package com.folio.launcher.hub

import com.folio.launcher.handover.Handover
import android.Manifest
import android.app.PendingIntent
import android.bluetooth.BluetoothClass
import android.bluetooth.BluetoothDevice
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.database.ContentObserver
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.Uri
import android.net.wifi.WifiInfo
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.CallLog
import android.provider.Telephony
import androidx.core.content.ContextCompat
import com.folio.launcher.FolioApp
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.Needs
import com.folio.launcher.phone.actions.PhoneContacts
import com.google.android.gms.location.ActivityRecognition
import com.google.android.gms.location.ActivityTransition
import com.google.android.gms.location.ActivityTransitionRequest
import com.google.android.gms.location.ActivityTransitionResult
import com.google.android.gms.location.DetectedActivity
import java.util.concurrent.ConcurrentHashMap
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Bluetooth device classes to the contract's `car|audio|watch|other` kinds. */
internal fun bluetoothKind(bluetoothClass: BluetoothClass?): String {
    if (bluetoothClass == null) return "other"
    val deviceClass = bluetoothClass.deviceClass
    return when {
        bluetoothClass.majorDeviceClass == BluetoothClass.Device.Major.WEARABLE ||
            deviceClass == BluetoothClass.Device.WEARABLE_WRIST_WATCH -> "watch"
        deviceClass == BluetoothClass.Device.AUDIO_VIDEO_CAR_AUDIO -> "car"
        bluetoothClass.majorDeviceClass == BluetoothClass.Device.Major.AUDIO_VIDEO -> "audio"
        else -> "other"
    }
}

/**
 * Contract v2.3 phone events: queued through HubSync's hub_events.json queue. Every event needs
 * Settings › Hub control on and its permission; power has no permission. Owner data: names and
 * types are never logged, `call_missed` never carries the number and `sms` never reads the text.
 */
internal object PhoneEvents {
    private const val DEBOUNCE_MS = 30_000L
    private val lastEmit = ConcurrentHashMap<String, Long>()

    fun allowed(context: Context, vararg permissions: String?): Boolean {
        val app = context.applicationContext as? FolioApp ?: return false
        if (app.safeMode || !Handover.mayWork()) return false
        if (!HubControl(app).enabled()) return false
        for (permission in permissions) {
            if (permission != null && !Needs.granted(app, permission)) return false
        }
        return true
    }

    fun emit(
        app: FolioApp,
        type: String,
        data: kotlinx.serialization.json.JsonObject,
        vararg permissions: String?,
    ) {
        if (!allowed(app, *permissions)) return
        app.hubOrNull?.phoneEvent(type, data)
    }

    /** At most one event per key in its window (30 s default; power and activity use 60 s). */
    @Synchronized
    fun debounced(key: String, windowMs: Long = DEBOUNCE_MS): Boolean {
        val now = SystemClock.elapsedRealtime()
        val last = lastEmit[key]
        if (last != null && now - last < windowMs) return false
        lastEmit[key] = now
        return true
    }
}

/**
 * Runtime listeners for the long-lived process (started in normal mode from FolioApp):
 * charger power broadcasts, the call-log ContentObserver for missed calls, the Wi-Fi NetworkCallback
 * and the Activity Recognition Transition registration. ACL Bluetooth and SMS arrive through
 * manifest receivers. Everything is a no-op while the master switch is off or a grant is missing.
 */
internal class PhoneEventMonitors(private val app: FolioApp) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val callLock = Mutex()
    @Volatile
    private var lastCallId = -1L
    @Volatile
    private var lastEmittedSsid: String? = null
    @Volatile
    private var currentWifiNetwork: Network? = null
    private var callObserver: ContentObserver? = null
    private var registered = false

    private val powerReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            val charging = when (intent?.action) {
                Intent.ACTION_POWER_CONNECTED -> true
                Intent.ACTION_POWER_DISCONNECTED -> false
                else -> return
            }
            if (!PhoneEvents.allowed(app, null)) return
            if (!PhoneEvents.debounced("power:$charging", 60_000L)) return
            PhoneEvents.emit(app, "power", buildJsonObject { put("charging", charging) }, null)
        }
    }

    private val wifiCallback = object : ConnectivityManager.NetworkCallback(
        ConnectivityManager.NetworkCallback.FLAG_INCLUDE_LOCATION_INFO,
    ) {
        override fun onAvailable(network: Network) {
            currentWifiNetwork = network
            val manager = app.getSystemService(ConnectivityManager::class.java) ?: return
            val caps = runCatching { manager.getNetworkCapabilities(network) }.getOrNull() ?: return
            publishWifiCapabilities(caps)
        }

        override fun onCapabilitiesChanged(network: Network, capabilities: NetworkCapabilities) {
            if (currentWifiNetwork == null) currentWifiNetwork = network
            if (currentWifiNetwork != network) return
            publishWifiCapabilities(capabilities)
        }

        override fun onLost(network: Network) {
            if (currentWifiNetwork != network) return
            currentWifiNetwork = null
            emitWifiSsid(null)
        }
    }

    fun start() {
        if (registered) return
        registered = true
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_POWER_CONNECTED)
            addAction(Intent.ACTION_POWER_DISCONNECTED)
        }
        runCatching {
            if (Build.VERSION.SDK_INT >= 33) {
                app.registerReceiver(powerReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
            } else {
                @Suppress("UnspecifiedRegisterReceiverFlag")
                app.registerReceiver(powerReceiver, filter)
            }
        }
        startCallLogObserver()
        val request = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .build()
        runCatching {
            app.getSystemService(ConnectivityManager::class.java)?.registerNetworkCallback(request, wifiCallback)
        }
        syncActivityTransitions(app)
    }

    private fun startCallLogObserver() {
        runCatching {
            if (Needs.granted(app, Manifest.permission.READ_CALL_LOG)) lastCallId = maxCallId()
        }
        val observer = object : ContentObserver(Handler(Looper.getMainLooper())) {
            override fun onChange(selfChange: Boolean, uri: Uri?) {
                scope.launch { checkMissedCalls() }
            }
        }
        runCatching {
            app.contentResolver.registerContentObserver(CallLog.Calls.CONTENT_URI, true, observer)
            callObserver = observer
        }
    }

    private suspend fun checkMissedCalls() = callLock.withLock {
        if (!Needs.granted(app, Manifest.permission.READ_CALL_LOG)) return@withLock
        if (lastCallId < 0 || !PhoneEvents.allowed(app, Manifest.permission.READ_CALL_LOG)) {
            // While everything is off, keep the baseline current so switching on never replays old calls.
            lastCallId = maxCallId()
            return@withLock
        }
        data class Missed(val id: Long, val number: String, val cached: String?)

        val rows = ArrayList<Missed>()
        val projection = arrayOf(
            CallLog.Calls._ID,
            CallLog.Calls.NUMBER,
            CallLog.Calls.CACHED_NAME,
        )
        val selection = "${CallLog.Calls._ID} > ? AND ${CallLog.Calls.TYPE} = ?"
        val args = arrayOf(lastCallId.toString(), CallLog.Calls.MISSED_TYPE.toString())
        runCatching {
            app.contentResolver.query(
                CallLog.Calls.CONTENT_URI,
                projection,
                selection,
                args,
                "${CallLog.Calls._ID} ASC",
            )?.use { cursor ->
                val idIdx = cursor.getColumnIndexOrThrow(CallLog.Calls._ID)
                val numberIdx = cursor.getColumnIndexOrThrow(CallLog.Calls.NUMBER)
                val nameIdx = cursor.getColumnIndexOrThrow(CallLog.Calls.CACHED_NAME)
                while (cursor.moveToNext()) {
                    rows += Missed(
                        id = cursor.getLong(idIdx),
                        number = cursor.getString(numberIdx)?.trim().orEmpty(),
                        cached = cursor.getString(nameIdx)?.trim().takeUnless { it.isNullOrEmpty() },
                    )
                }
            }
        }
        for (row in rows) {
            if (row.id > lastCallId) lastCallId = row.id
            val who = row.cached ?: PhoneContacts.nameForNumber(app, row.number)?.takeIf { it.isNotBlank() }
            PhoneEvents.emit(app, "call_missed", buildJsonObject {
                if (who != null) put("who", who) else put("who", JsonNull)
            }, Manifest.permission.READ_CALL_LOG)
        }
    }

    private fun maxCallId(): Long {
        val projection = arrayOf(CallLog.Calls._ID)
        return runCatching {
            app.contentResolver.query(
                CallLog.Calls.CONTENT_URI,
                projection,
                null,
                null,
                "${CallLog.Calls._ID} DESC",
            )?.use { cursor -> if (cursor.moveToFirst()) cursor.getLong(0) else -1L }
        }.getOrNull() ?: -1L
    }

    private fun wifiAllowed(): Boolean = PhoneEvents.allowed(
        app,
        Manifest.permission.ACCESS_FINE_LOCATION,
        Manifest.permission.ACCESS_BACKGROUND_LOCATION,
    )

    private fun publishWifiCapabilities(capabilities: NetworkCapabilities) {
        if (!wifiAllowed()) return
        val info = capabilities.transportInfo as? WifiInfo ?: return
        val ssid = runCatching { info.ssid?.trim('"') }.getOrNull()
            ?.takeIf { it.isNotBlank() && !it.equals("<unknown ssid>", ignoreCase = true) }
            ?: return
        if (ssid == lastEmittedSsid) return
        if (!PhoneEvents.debounced("wifi:$ssid")) return
        lastEmittedSsid = ssid
        PhoneEvents.emit(app, "wifi", buildJsonObject { put("ssid", ssid) },
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_BACKGROUND_LOCATION,
        )
    }

    /** Null is emitted only from onLost of the current network, and only after an SSID was sent. */
    private fun emitWifiSsid(ssid: String?) {
        if (!wifiAllowed()) return
        val previous = lastEmittedSsid ?: return
        if (ssid == previous) return
        if (!PhoneEvents.debounced("wifi:$previous")) return
        lastEmittedSsid = ssid
        PhoneEvents.emit(app, "wifi", buildJsonObject {
            if (ssid != null) put("ssid", ssid) else put("ssid", JsonNull)
        }, Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_BACKGROUND_LOCATION)
    }

    companion object {
        const val ACTION_ACTIVITY_TRANSITION = "com.folio.launcher.hub.ACTIVITY_TRANSITION"
        private const val TRANSITION_REQUEST = 4201

        private val ACTIVITY_TYPES = listOf(
            DetectedActivity.STILL to "still",
            DetectedActivity.WALKING to "walking",
            DetectedActivity.RUNNING to "running",
            DetectedActivity.ON_BICYCLE to "cycling",
            DetectedActivity.IN_VEHICLE to "vehicle",
        )

        fun activityType(type: Int): String? =
            ACTIVITY_TYPES.firstOrNull { it.first == type }?.second

        private fun transitionRequest(): ActivityTransitionRequest {
            val transitions = ArrayList<ActivityTransition>()
            for ((type, _) in ACTIVITY_TYPES) {
                for (transition in listOf(
                    ActivityTransition.ACTIVITY_TRANSITION_ENTER,
                    ActivityTransition.ACTIVITY_TRANSITION_EXIT,
                )) {
                    transitions += ActivityTransition.Builder()
                        .setActivityType(type)
                        .setActivityTransition(transition)
                        .build()
                }
            }
            return ActivityTransitionRequest(transitions)
        }

        private fun transitionPendingIntent(app: Context): PendingIntent {
            val intent = Intent(app, ActivityTransitionReceiver::class.java)
                .setAction(ACTION_ACTIVITY_TRANSITION)
            return PendingIntent.getBroadcast(
                app,
                TRANSITION_REQUEST,
                intent,
                PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        }

        /** Register only while the master switch is on; turning it off unregisters the updates. */
        fun syncActivityTransitions(context: Context) {
            val app = context.applicationContext
            if (app is FolioApp && app.safeMode) return
            if (!Handover.mayWork() || !HubControl(app).enabled()) {
                unregisterActivityTransitions(app)
                return
            }
            registerActivityTransitions(app)
        }

        /** Registers for the five activity transitions with a FLAG_MUTABLE PendingIntent. */
        fun registerActivityTransitions(context: Context) {
            val app = context.applicationContext
            if (app is FolioApp && app.safeMode) return
            if (!Handover.mayWork() || !HubControl(app).enabled()) return
            if (ContextCompat.checkSelfPermission(app, Manifest.permission.ACTIVITY_RECOGNITION) !=
                PackageManager.PERMISSION_GRANTED
            ) {
                return
            }
            runCatching {
                ActivityRecognition.getClient(app).requestActivityTransitionUpdates(
                    transitionRequest(),
                    transitionPendingIntent(app),
                )
            }
        }

        private fun unregisterActivityTransitions(context: Context) {
            val app = context.applicationContext
            if (ContextCompat.checkSelfPermission(app, Manifest.permission.ACTIVITY_RECOGNITION) !=
                PackageManager.PERMISSION_GRANTED
            ) {
                return
            }
            runCatching {
                ActivityRecognition.getClient(app).removeActivityTransitionUpdates(
                    transitionPendingIntent(app),
                )
            }
        }
    }
}

/** ACL Bluetooth connect/disconnect: a manifest-allowed broadcast, gated by BLUETOOTH_CONNECT. */
class BtReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.applicationContext as? FolioApp ?: return
        if (app.safeMode) return
        val state = when (intent.action) {
            BluetoothDevice.ACTION_ACL_CONNECTED -> "connected"
            BluetoothDevice.ACTION_ACL_DISCONNECTED -> "disconnected"
            else -> return
        }
        if (!PhoneEvents.allowed(app, Manifest.permission.BLUETOOTH_CONNECT)) return
        if (ContextCompat.checkSelfPermission(app, Manifest.permission.BLUETOOTH_CONNECT) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        val device = runCatching {
            if (Build.VERSION.SDK_INT >= 33) {
                intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE, BluetoothDevice::class.java)
            } else {
                @Suppress("DEPRECATION")
                intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE) as? BluetoothDevice
            }
        }.getOrNull() ?: return
        val address = runCatching { device.address }.getOrNull()
        val name = runCatching { device.name }.getOrNull()?.takeIf { it.isNotBlank() }
        val id = address?.takeIf { it.isNotBlank() } ?: name ?: return
        if (!PhoneEvents.debounced("bt:$id")) return
        val label = name ?: address?.takeIf { it.isNotBlank() } ?: return
        val kind = bluetoothKind(runCatching { device.bluetoothClass }.getOrNull())
        PhoneEvents.emit(app, "bt", buildJsonObject {
            put("device", label)
            put("kind", kind)
            put("state", state)
        }, Manifest.permission.BLUETOOTH_CONNECT)
    }
}

/** SMS received: carries the sender's contact name or null, never the number or message text. */
class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val app = context.applicationContext as? FolioApp ?: return
        if (app.safeMode) return
        if (!PhoneEvents.allowed(app, Manifest.permission.RECEIVE_SMS)) return
        val pending = goAsync()
        val appContext = app.applicationContext
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            try {
                val messages = runCatching { Telephony.Sms.Intents.getMessagesFromIntent(intent) }
                    .getOrNull()
                    .orEmpty()
                val address = messages.firstOrNull()?.originatingAddress?.trim()?.takeIf { it.isNotEmpty() }
                    ?: return@launch
                val name = PhoneContacts.nameForNumber(appContext, address)?.takeIf { it.isNotBlank() }
                PhoneEvents.emit(app, "sms", buildJsonObject {
                    if (name != null) put("who", name) else put("who", JsonNull)
                }, Manifest.permission.RECEIVE_SMS)
            } finally {
                pending.finish()
            }
        }
    }
}

/** Activity Recognition transitions: carries only the five types and enter|exit. */
class ActivityTransitionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.applicationContext as? FolioApp ?: return
        if (app.safeMode) return
        if (intent.action != PhoneEventMonitors.ACTION_ACTIVITY_TRANSITION) return
        if (!PhoneEvents.allowed(app, Manifest.permission.ACTIVITY_RECOGNITION)) return
        val result = runCatching { ActivityTransitionResult.extractResult(intent) }.getOrNull() ?: return
        for (event in result.transitionEvents) {
            val type = PhoneEventMonitors.activityType(event.activityType) ?: continue
            val transition = when (event.transitionType) {
                ActivityTransition.ACTIVITY_TRANSITION_ENTER -> "enter"
                ActivityTransition.ACTIVITY_TRANSITION_EXIT -> "exit"
                else -> continue
            }
            if (!PhoneEvents.debounced("activity:$type:$transition", 60_000L)) continue
            PhoneEvents.emit(app, "activity", buildJsonObject {
                put("type", type)
                put("transition", transition)
            }, Manifest.permission.ACTIVITY_RECOGNITION)
        }
    }
}
