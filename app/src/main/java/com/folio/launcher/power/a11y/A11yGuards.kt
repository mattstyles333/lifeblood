package com.folio.launcher.power.a11y

import android.content.Context
import android.provider.Telephony
import android.telecom.TelecomManager
import com.folio.launcher.notify.Approvals
import com.folio.launcher.phone.actions.HubControl

internal enum class A11yOp {
    ScreenRead,
    Tap,
    Type,
    Scroll,
    Global,
}

/**
 * Policy guards for the Accessibility module (contract v2.3).
 *
 * Pure decision in [evaluate]; [check] reads live state (active package, editable lists, default
 * SMS/dialer holders, open approval notifications) right before each action runs.
 */
internal object A11yGuards {
    const val SYSTEM_UI_PACKAGE = "com.android.systemui"

    fun evaluate(
        op: A11yOp,
        activePackage: String?,
        ownPackage: String,
        protectedApps: Set<String>,
        messagingApps: Set<String>,
        approvalShowing: Boolean,
    ): String? {
        val pkg = activePackage ?: return null
        if (pkg in protectedApps) return "refused:protected_app"
        if (op == A11yOp.ScreenRead) return null
        if (pkg == ownPackage) return "refused:own_app"
        if (pkg in messagingApps) return "refused:messaging_app"
        if (pkg == SYSTEM_UI_PACKAGE) {
            if (op == A11yOp.Type) return "refused:systemui"
            if (op == A11yOp.Tap && approvalShowing) return "refused:approval_open"
        }
        return null
    }

    fun check(context: Context, op: A11yOp, activePackage: String?): String? {
        val control = HubControl(context)
        val messaging = HashSet(control.messagingApps())
        // Always include the current default SMS and dialer holders (RoleManager.getRoleHolders is
        // privileged; Telephony.Sms / TelecomManager return them to ordinary apps).
        runCatching { Telephony.Sms.getDefaultSmsPackage(context) }
            .getOrNull()?.takeIf { it.isNotBlank() }?.let { messaging += it }
        runCatching { context.getSystemService(TelecomManager::class.java)?.defaultDialerPackage }
            .getOrNull()?.takeIf { it.isNotBlank() }?.let { messaging += it }
        val approvalShowing = if (op == A11yOp.Tap && activePackage == SYSTEM_UI_PACKAGE) {
            Approvals.anyShowing(context)
        } else {
            false
        }
        return evaluate(
            op = op,
            activePackage = activePackage,
            ownPackage = context.packageName,
            protectedApps = control.protectedApps(),
            messagingApps = messaging,
            approvalShowing = approvalShowing,
        )
    }
}
