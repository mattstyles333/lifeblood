package com.folio.launcher.power.shizuku

import android.content.Context
import com.folio.launcher.data.OwnApps
import com.folio.launcher.phone.actions.ActionKind
import com.folio.launcher.phone.actions.ActionModule
import com.folio.launcher.phone.actions.ActionResult
import com.folio.launcher.phone.actions.ApprovalContent
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.PhoneAction
import com.folio.launcher.phone.actions.boolArg
import com.folio.launcher.phone.actions.stringArg
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

internal const val NEED_MODULE_SHIZUKU = "module_shizuku"
internal const val NEED_SHIZUKU = "shizuku"
internal const val NEED_SHIZUKU_PERMISSION = "shizuku_permission"

private const val MAX_SHELL_CMD_LEN = 400

private fun shizukuNeeds(context: Context): List<String> = when {
    !HubControl(context).shizukuEnabled() -> listOf(NEED_MODULE_SHIZUKU)
    else -> when (ShizukuState.status()) {
        ShizukuStatus.Ready -> emptyList()
        ShizukuStatus.Denied -> listOf(NEED_SHIZUKU_PERMISSION)
        ShizukuStatus.Absent -> listOf(NEED_SHIZUKU)
    }
}

private fun checkShizukuReady(context: Context): ActionResult? {
    if (!HubControl(context).shizukuEnabled()) return ActionResult.error("off:shizuku")
    return when (ShizukuState.status()) {
        ShizukuStatus.Ready -> null
        ShizukuStatus.Denied -> ActionResult.error("needs:$NEED_SHIZUKU_PERMISSION")
        ShizukuStatus.Absent -> ActionResult.error("needs:$NEED_SHIZUKU")
    }
}

/**
 * Runs an arbitrary shell command as the Shizuku user (shell/root). Kind **send**: only runs
 * after the owner taps Send on an approval notification showing the exact command.
 *
 * Only printable ASCII (0x20–0x7E) up to 400 chars is allowed so no newline, tab, bidi or
 * zero-width characters can hide part of the command in the approval notification.
 */
internal object ShellAction : PhoneAction {
    override val id = "shell"
    override val kind = ActionKind.Send
    override val module = ActionModule.Shizuku
    override val timeoutMs: Long = 20_000L

    override fun needs(context: Context): List<String> = shizukuNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val cmd = args.stringArg("cmd") ?: return false
        if (cmd.isBlank() || cmd.length > MAX_SHELL_CMD_LEN) return false
        return cmd.all { ch -> ch in '\u0020'..'\u007E' }
    }

    override fun approval(context: Context, args: JsonObject): ApprovalContent? {
        val cmd = args.stringArg("cmd")?.takeIf { it.isNotBlank() } ?: return null
        return ApprovalContent("Shell (Shizuku)", cmd)
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        checkShizukuReady(context)?.let { return it }
        val cmd = args.stringArg("cmd") ?: return ActionResult.error("bad_args")
        if (!argsOk(context, args)) return ActionResult.error("bad_args")
        val output = ShizukuShell.exec(cmd, totalBudgetMs = timeoutMs)
            ?: return ActionResult.error("failed:shizuku_exec")
        return ShizukuShell.toActionResult(output)
    }
}

/** Fixed wrapper: validates package name, refuses own and protected apps, runs `am force-stop`. */
internal object ForceStopAction : PhoneAction {
    override val id = "force_stop"
    override val kind = ActionKind.Act
    override val module = ActionModule.Shizuku

    private val validPackage = Regex("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z][A-Za-z0-9_]*)+")

    override fun needs(context: Context): List<String> = shizukuNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val pkg = args.stringArg("package") ?: return false
        return pkg.length <= 200 && validPackage.matches(pkg)
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        checkShizukuReady(context)?.let { return it }
        val pkg = args.stringArg("package") ?: return ActionResult.error("bad_args")
        if (!validPackage.matches(pkg)) return ActionResult.error("bad_args")
        if (OwnApps.has(pkg)) return ActionResult.error("refused:own_app")
        if (pkg in HubControl(context).protectedApps()) return ActionResult.error("refused:protected_app")
        val output = ShizukuShell.exec("am force-stop $pkg", totalBudgetMs = timeoutMs)
            ?: return ActionResult.error("failed:shizuku_exec")
        if (output.timedOut) return ActionResult.error("timeout")
        return if (output.exit == 0) {
            ActionResult.ok(buildJsonObject { put("package", pkg) })
        } else {
            ActionResult.error("failed:force_stop")
        }
    }
}

/** Fixed wrapper: runs `svc wifi enable|disable`. */
internal object WifiSetAction : PhoneAction {
    override val id = "wifi_set"
    override val kind = ActionKind.Act
    override val module = ActionModule.Shizuku

    override fun needs(context: Context): List<String> = shizukuNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean = args.boolArg("on") != null

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        checkShizukuReady(context)?.let { return it }
        val on = args.boolArg("on") ?: return ActionResult.error("bad_args")
        val cmd = if (on) "svc wifi enable" else "svc wifi disable"
        val output = ShizukuShell.exec(cmd, totalBudgetMs = timeoutMs)
            ?: return ActionResult.error("failed:shizuku_exec")
        if (output.timedOut) return ActionResult.error("timeout")
        return if (output.exit == 0) {
            ActionResult.ok(buildJsonObject { put("on", on) })
        } else {
            ActionResult.error("failed:wifi_set")
        }
    }
}

/** Fixed wrapper: runs `svc bluetooth enable|disable`. */
internal object BtSetAction : PhoneAction {
    override val id = "bt_set"
    override val kind = ActionKind.Act
    override val module = ActionModule.Shizuku

    override fun needs(context: Context): List<String> = shizukuNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean = args.boolArg("on") != null

    override suspend fun run(context: Context, args: JsonObject): ActionResult {
        checkShizukuReady(context)?.let { return it }
        val on = args.boolArg("on") ?: return ActionResult.error("bad_args")
        val cmd = if (on) "svc bluetooth enable" else "svc bluetooth disable"
        val output = ShizukuShell.exec(cmd, totalBudgetMs = timeoutMs)
            ?: return ActionResult.error("failed:shizuku_exec")
        if (output.timedOut) return ActionResult.error("timeout")
        return if (output.exit == 0) {
            ActionResult.ok(buildJsonObject { put("on", on) })
        } else {
            ActionResult.error("failed:bt_set")
        }
    }
}
