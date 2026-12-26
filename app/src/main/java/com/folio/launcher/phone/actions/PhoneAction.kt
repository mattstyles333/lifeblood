package com.folio.launcher.phone.actions

import android.Manifest
import android.app.NotificationManager
import android.app.role.RoleManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationManagerCompat
import com.folio.launcher.data.RingerController
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull

internal enum class ActionKind(val wire: String) {
    Read("read"),
    Act("act"),
    Send("send"),
}

internal enum class ActionModule(val wire: String) {
    Core("core"),
    Accessibility("accessibility"),
    Shizuku("shizuku"),
}

/** A run's result: a JSON data object, or an error code (never free text). */
internal data class ActionResult(
    val data: JsonObject? = null,
    val error: String? = null,
) {
    val isError: Boolean get() = error != null

    companion object {
        fun ok(data: JsonObject = JsonObject(emptyMap())) = ActionResult(data = data)
        fun error(code: String) = ActionResult(error = code)
    }
}

/** What an approval notification shows for a send action: recipient and exact text or command. */
internal data class ApprovalContent(val recipient: String, val text: String)

/** A send action's args after its one pre-approval lookup, with the content the owner sees. */
internal sealed interface ApprovalPrep {
    data class Ready(val args: JsonObject, val content: ApprovalContent) : ApprovalPrep
    data class Refused(val code: String) : ApprovalPrep
}

/**
 * One hub action the phone can run (contract v2.3). One registration line per action in
 * [PhoneActions]; p16 adds permissions and actions, p17 adds the accessibility and Shizuku modules.
 */
internal interface PhoneAction {
    val id: String
    val kind: ActionKind
    val module: ActionModule

    /** Extra time allowed for this action; 10 s for every action except Shizuku's 20 s shell. */
    val timeoutMs: Long get() = 10_000L

    /** Missing grants or roles now (e.g. READ_CALENDAR, notification_listener, home_role). */
    fun needs(context: Context): List<String>

    /** False when the args are bad; checked before running or posting an approval. */
    fun argsOk(context: Context, args: JsonObject): Boolean = true

    /** The exact `bad_args...` code for bad args; overridden when a finer code is needed. */
    fun argError(context: Context, args: JsonObject): String? =
        if (argsOk(context, args)) null else "bad_args"

    /** For send actions: what the owner's approval notification shows. */
    fun approval(context: Context, args: JsonObject): ApprovalContent? = null

    /**
     * For send actions: validates args and resolves any contact name once, before the approval
     * posts; the rewritten args (a number in `to`) and content come from that same lookup.
     */
    fun prepareApproval(context: Context, args: JsonObject): ApprovalPrep {
        val error = argError(context, args)
        if (error != null) return ApprovalPrep.Refused(error)
        return ApprovalPrep.Ready(args, approval(context, args) ?: ApprovalContent(id, ""))
    }

    /** True when these args would sound, buzz, light or unmute: refused `refused:quiet` while [quiet]. */
    fun loud(context: Context, args: JsonObject): Boolean = false

    suspend fun run(context: Context, args: JsonObject): ActionResult
}

/** Grant and role names in the contract's capability `needs` list and `needs:<grant>` codes. */
internal object Needs {
    const val HOME_ROLE = "home_role"
    const val NOTIFICATION_LISTENER = "notification_listener"
    const val DND_ACCESS = "dnd_access"
    const val USAGE_ACCESS = "usage_access"
    const val WRITE_SETTINGS = "write_settings"
    const val READ_CALENDAR = "READ_CALENDAR"
    const val ACCESS_FINE_LOCATION = "ACCESS_FINE_LOCATION"
    const val ACCESS_COARSE_LOCATION = "ACCESS_COARSE_LOCATION"
    const val POST_NOTIFICATIONS = "POST_NOTIFICATIONS"

    fun nameOf(permission: String): String = permission.substringAfterLast('.')

    fun granted(context: Context, permission: String): Boolean = try {
        context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
    } catch (_: Exception) {
        false
    }

    fun missing(context: Context, permission: String): String? =
        nameOf(permission).takeIf { !granted(context, permission) }

    fun hasNotificationListener(context: Context): Boolean = runCatching {
        context.packageName in NotificationManagerCompat.getEnabledListenerPackages(context)
    }.getOrDefault(false)

    fun hasDndAccess(context: Context): Boolean = runCatching {
        context.getSystemService(NotificationManager::class.java)?.isNotificationPolicyAccessGranted == true
    }.getOrDefault(false)

    fun hasUsageAccess(context: Context): Boolean = runCatching {
        RingerController.hasUsageAccess(context)
    }.getOrDefault(false)

    fun hasHomeRole(context: Context): Boolean = runCatching {
        context.getSystemService(RoleManager::class.java)?.isRoleHeld(RoleManager.ROLE_HOME) == true
    }.getOrDefault(false)

    fun hasWriteSettings(context: Context): Boolean = runCatching {
        android.provider.Settings.System.canWrite(context)
    }.getOrDefault(false)

    fun postNotificationsMissing(context: Context): String? =
        if (Build.VERSION.SDK_INT >= 33) missing(context, Manifest.permission.POST_NOTIFICATIONS) else null
}

internal fun JsonObject.stringArg(key: String): String? =
    (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content

internal fun JsonObject.intArg(key: String): Int? =
    (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull

internal fun JsonObject.boolArg(key: String): Boolean? =
    (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

internal fun JsonObject.hasArg(key: String): Boolean = containsKey(key) && this[key] !is kotlinx.serialization.json.JsonNull

internal fun jsonObject(vararg pairs: Pair<String, JsonElement>): JsonObject =
    JsonObject(linkedMapOf(*pairs))
