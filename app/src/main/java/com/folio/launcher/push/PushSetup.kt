package com.folio.launcher.push

import android.content.Context
import com.folio.launcher.hub.HubScheduler
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Public FCM client config the hub sends at runtime in `/v1/sync`. Never built into the APK,
 * repo or CI: the hub owns the values and the service account stays hub-side.
 */
internal data class PushConfig(
    val projectId: String,
    val appId: String,
    val apiKey: String,
    val senderId: String,
)

/** Instant wake as Settings › Hub says it in plain words. */
enum class PushState(val text: String) {
    Unknown("Instant wake: waiting for first sync"),
    Off("Instant wake: off — hub has no push set up"),
    On("Instant wake: on"),
}

/**
 * Runtime Firebase setup for push wake (contract v2.3): keeps the hub-provided public client
 * values in the phone's own `folio_push` prefs, initialises the default [FirebaseApp] from them
 * (deleting and re-initialising when they change), fetches the FCM token and remembers the token
 * the hub last accepted. No token or config is ever logged. `restore()` runs in
 * `FolioApp.onCreate` before the safe-mode return so a push-started process has Firebase ready;
 * it touches only this small SharedPreferences file, never DataStore or the ViewModel.
 */
internal class PushSetup(context: Context) {
    private val app: Context = context.applicationContext
    private val prefs = app.getSharedPreferences("folio_push", Context.MODE_PRIVATE)
    private var fetchInFlight = false

    /** Bumped whenever the hub config changes or is cleared, so an old token reply is ignored. */
    private var configGeneration = 0L

    private val _state = MutableStateFlow(readState())
    val state: StateFlow<PushState> = _state.asStateFlow()

    /** App start: initialise Firebase from the saved hub values and pick up the token. */
    @Synchronized
    fun restore() {
        val config = storedConfig() ?: return
        _state.value = PushState.On
        initFirebase(config)
    }

    /**
     * One successful `/v1/sync`: `push` is the hub's public client config, or null when the hub
     * has push switched off (or not set up). `fresh` is a connect to a different hub.
     */
    @Synchronized
    fun applyFromSync(push: PushConfig?, fresh: Boolean) {
        if (push == null) {
            configGeneration++
            removeFirebase()
            val owed = prefs.getBoolean(KEY_EMPTY_OWED, false)
            prefs.edit().clear().putString(KEY_STATE, PushState.Off.name).putBoolean(KEY_EMPTY_OWED, owed).apply()
            _state.value = PushState.Off
            return
        }
        val old = storedConfig()
        val changed = old != push
        if (changed || fresh) {
            configGeneration++
            if (old != null && old != push) removeFirebase()
            prefs.edit()
                .putString(KEY_PROJECT, push.projectId)
                .putString(KEY_APP_ID, push.appId)
                .putString(KEY_API_KEY, push.apiKey)
                .putString(KEY_SENDER, push.senderId)
                .putString(KEY_STATE, PushState.On.name)
                .remove(KEY_TOKEN)
                .remove(KEY_SENT_TOKEN)
                .apply()
            fetchInFlight = false
            initFirebase(push)
        } else {
            if (prefs.getString(KEY_STATE, null) != PushState.On.name) {
                prefs.edit().putString(KEY_STATE, PushState.On.name).apply()
            }
            val existing = runCatching { FirebaseApp.getInstance() }.getOrNull()
            if (existing == null) {
                initFirebase(push)
            } else if (storedToken().isEmpty()) {
                fetchToken()
            }
        }
        _state.value = PushState.On
    }

    /** The token to put in `device.push_token`, only when it changed since the hub last accepted it. */
    @Synchronized
    fun tokenToSend(): String? {
        val token = if (storedConfig() == null) "" else storedToken()
        // After an import with no token of its own: an empty one, so the hub stops waking Opagent.
        if (token.isEmpty()) return "".takeIf { prefs.getBoolean(KEY_EMPTY_OWED, false) }
        if (token == sentToken()) return null
        return token
    }

    /** The import is done: until a token of its own is accepted, the hub is told there is none. */
    @Synchronized
    fun oweEmptyToken() {
        prefs.edit().putBoolean(KEY_EMPTY_OWED, true).commit()
    }

    /** Send the token again: after a return the hub holds the other app's. */
    @Synchronized
    fun forgetSent() {
        prefs.edit().remove(KEY_SENT_TOKEN).apply()
    }

    /** The hub answered 200 to a request carrying this token. */
    @Synchronized
    fun markAccepted(token: String) {
        prefs.edit().remove(KEY_EMPTY_OWED).apply()
        if (token.isEmpty() || storedConfig() == null) return
        prefs.edit().putString(KEY_SENT_TOKEN, token).apply()
    }

    /** FCM refreshed the token: store it and ask for a sync to send it. */
    @Synchronized
    fun onNewToken(token: String) {
        if (token.isBlank() || storedConfig() == null) return
        prefs.edit()
            .putString(KEY_TOKEN, token)
            .remove(KEY_SENT_TOKEN)
            .apply()
        requestSync()
    }

    /** Hub Disconnect: forget the hub's push config, token and Firebase default app. */
    @Synchronized
    fun clear() {
        configGeneration++
        val gone = prefs.edit().clear().commit()
        removeFirebase()
        _state.value = PushState.Unknown
        check(gone)
    }

    private fun initFirebase(config: PushConfig) {
        val options = FirebaseOptions.Builder()
            .setApplicationId(config.appId)
            .setApiKey(config.apiKey)
            .setGcmSenderId(config.senderId)
            .setProjectId(config.projectId)
            .build()
        val existing = runCatching { FirebaseApp.getInstance() }.getOrNull()
        if (existing != null) {
            if (sameOptions(existing.options, options)) {
                fetchToken()
                return
            }
            runCatching { existing.delete() }
        }
        val initialized = runCatching { FirebaseApp.initializeApp(app, options) }.getOrNull()
        if (initialized != null) fetchToken()
    }

    private fun removeFirebase() {
        fetchInFlight = false
        val existing = runCatching { FirebaseApp.getInstance() }.getOrNull() ?: return
        runCatching { existing.delete() }
    }

    private fun sameOptions(current: FirebaseOptions, wanted: FirebaseOptions): Boolean =
        current.applicationId == wanted.applicationId &&
            current.apiKey == wanted.apiKey &&
            current.projectId == wanted.projectId &&
            current.gcmSenderId == wanted.gcmSenderId

    @Suppress("DEPRECATION")
    private fun fetchToken() {
        if (fetchInFlight) return
        fetchInFlight = true
        val generation = configGeneration
        val started = runCatching {
            FirebaseMessaging.getInstance().token.addOnCompleteListener { task ->
                val stale = synchronized(this) { configGeneration != generation }
                if (task.isSuccessful && !stale) {
                    task.result?.takeIf { it.isNotBlank() }?.let { storeToken(it, generation) }
                }
                synchronized(this) { fetchInFlight = false }
            }
        }.isSuccess
        if (!started) fetchInFlight = false
    }

    @Synchronized
    private fun storeToken(token: String, generation: Long) {
        if (configGeneration != generation || storedConfig() == null) return
        prefs.edit().putString(KEY_TOKEN, token).apply()
        if (sentToken() != token) requestSync()
    }

    private fun requestSync() {
        runCatching { HubScheduler.enqueueWake(app, "push") }
    }

    private fun storedConfig(): PushConfig? {
        val project = prefs.getString(KEY_PROJECT, null)?.takeIf { it.isNotBlank() } ?: return null
        val appId = prefs.getString(KEY_APP_ID, null)?.takeIf { it.isNotBlank() } ?: return null
        val apiKey = prefs.getString(KEY_API_KEY, null)?.takeIf { it.isNotBlank() } ?: return null
        val sender = prefs.getString(KEY_SENDER, null)?.takeIf { it.isNotBlank() } ?: return null
        return PushConfig(project, appId, apiKey, sender)
    }

    private fun storedToken(): String = prefs.getString(KEY_TOKEN, null).orEmpty()

    private fun sentToken(): String = prefs.getString(KEY_SENT_TOKEN, null).orEmpty()

    private fun readState(): PushState {
        if (storedConfig() != null) return PushState.On
        return if (prefs.getString(KEY_STATE, null) == PushState.Off.name) PushState.Off else PushState.Unknown
    }

    private companion object {
        const val KEY_PROJECT = "project_id"
        const val KEY_APP_ID = "app_id"
        const val KEY_API_KEY = "api_key"
        const val KEY_SENDER = "sender_id"
        const val KEY_TOKEN = "token"
        const val KEY_SENT_TOKEN = "sent_token"
        const val KEY_STATE = "hub_state"
        const val KEY_EMPTY_OWED = "empty_owed"
    }
}
