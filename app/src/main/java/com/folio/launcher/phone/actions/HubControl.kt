package com.folio.launcher.phone.actions

import android.content.Context
import com.folio.launcher.handover.Handover
import android.provider.Telephony
import android.telecom.TelecomManager
import androidx.core.content.edit
import org.json.JSONArray
import org.json.JSONObject

/** One recent hub action: time, action id and result code only — never args or content. */
internal data class RecentAction(val atMs: Long, val id: String, val result: String)

/**
 * Phone-local Hub control state (contract v2.3 invariant 3): the master switch, the protected and
 * messaging app lists, and the last 50 action results (time, id and result code only). Never in
 * `Prefs`, `settings_set` or the settings a device tool can change; the hub cannot turn it on.
 */
internal class HubControl(context: Context) {
    private val app: Context = context.applicationContext
    private val prefs = app.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun enabled(): Boolean = prefs.getBoolean(KEY_ENABLED, false)

    fun setEnabled(on: Boolean) {
        prefs.edit { putBoolean(KEY_ENABLED, on) }
    }

    /** Phone-local switch for the Accessibility module (off by default, kept across updates). */
    fun accessibilityEnabled(): Boolean = prefs.getBoolean(KEY_ACCESSIBILITY_ENABLED, false)

    fun setAccessibilityEnabled(on: Boolean) {
        prefs.edit { putBoolean(KEY_ACCESSIBILITY_ENABLED, on) }
    }

    /** Phone-local switch for the Shizuku module (off by default, kept across updates). */
    fun shizukuEnabled(): Boolean = prefs.getBoolean(KEY_SHIZUKU_ENABLED, false)

    fun setShizukuEnabled(on: Boolean) {
        prefs.edit { putBoolean(KEY_SHIZUKU_ENABLED, on) }
    }

    fun protectedApps(): Set<String> = synchronized(HubControl::class.java) {
        val stored = prefs.getStringSet(KEY_PROTECTED, null)
        if (stored != null && prefs.getInt(KEY_PROTECTED_VERSION, 1) >= PROTECTED_VERSION) return stored
        val next = if (stored == null) DEFAULT_PROTECTED.keys.toSet() else repairProtected(stored)
        // One edit, so the list and its version are never saved apart and the repair runs once.
        prefs.edit {
            putStringSet(KEY_PROTECTED, next)
            putInt(KEY_PROTECTED_VERSION, PROTECTED_VERSION)
        }
        next
    }

    /**
     * A list saved by 2.24.2 or earlier: each wrong default still in it becomes the real app, and the
     * defaults added since come in. A wrong entry the owner removed is not put back.
     */
    private fun repairProtected(stored: Set<String>): Set<String> {
        val out = HashSet(stored)
        for ((wrong, right) in RENAMED_PROTECTED) {
            if (out.remove(wrong)) out.add(right)
        }
        out.addAll(ADDED_PROTECTED)
        return out
    }

    fun setProtectedApps(packages: Set<String>) {
        val saved = Handover.ifWorking {
            prefs.edit {
                putStringSet(KEY_PROTECTED, packages)
                putBoolean(KEY_LISTS_EDITED, true)
            }
        }
        if (!saved) Handover.say()
    }

    fun messagingApps(): Set<String> = synchronized(HubControl::class.java) {
        val stored = prefs.getStringSet(KEY_MESSAGING, null)
        if (stored != null) return stored
        val defaults = defaultMessaging()
        prefs.edit { putStringSet(KEY_MESSAGING, defaults) }
        defaults
    }

    fun setMessagingApps(packages: Set<String>) {
        val saved = Handover.ifWorking {
            prefs.edit {
                putStringSet(KEY_MESSAGING, packages)
                putBoolean(KEY_LISTS_EDITED, true)
            }
        }
        if (!saved) Handover.say()
    }

    fun recent(): List<RecentAction> = synchronized(HubControl::class.java) { readRecent().toList() }

    fun recordRecent(id: String, result: String) = synchronized(HubControl::class.java) {
        val list = readRecent()
        list.add(0, RecentAction(System.currentTimeMillis(), id.take(40), result.take(120)))
        while (list.size > MAX_RECENT) list.removeAt(list.size - 1)
        val array = JSONArray()
        for (entry in list) {
            array.put(
                JSONObject()
                    .put("at", entry.atMs)
                    .put("id", entry.id)
                    .put("result", entry.result),
            )
        }
        prefs.edit().putString(KEY_RECENT, array.toString()).apply()
    }

    private fun readRecent(): MutableList<RecentAction> {
        val raw = prefs.getString(KEY_RECENT, null) ?: return ArrayList()
        return runCatching {
            val array = JSONArray(raw)
            val list = ArrayList<RecentAction>()
            for (i in 0 until array.length()) {
                val row = array.getJSONObject(i)
                list += RecentAction(row.optLong("at"), row.optString("id"), row.optString("result"))
            }
            list
        }.getOrDefault(ArrayList())
    }

    /** A readable name: the installed app's label, else a known default name, else the package. */
    fun label(packageName: String): String {
        val mapped = DEFAULT_PROTECTED[packageName] ?: DEFAULT_MESSAGING[packageName]
        if (mapped != null) return mapped
        return runCatching {
            val pm = app.packageManager
            val info = pm.getApplicationInfo(packageName, 0)
            pm.getApplicationLabel(info).toString().takeIf { it.isNotBlank() }
        }.getOrNull() ?: packageName
    }

    private fun defaultMessaging(): Set<String> {
        val out = LinkedHashMap(DEFAULT_MESSAGING)
        runCatching { Telephony.Sms.getDefaultSmsPackage(app) }.getOrNull()?.takeIf { it.isNotBlank() }?.let { pkg ->
            out.putIfAbsent(pkg, label(pkg))
        }
        runCatching { app.getSystemService(TelecomManager::class.java)?.defaultDialerPackage }
            .getOrNull()?.takeIf { it.isNotBlank() }?.let { pkg ->
                out.putIfAbsent(pkg, label(pkg))
            }
        return out.keys.toSet()
    }

    companion object {
        private const val FILE = "folio_hub_control"
        private const val KEY_ENABLED = "enabled"
        private const val KEY_ACCESSIBILITY_ENABLED = "accessibility_enabled"
        private const val KEY_SHIZUKU_ENABLED = "shizuku_enabled"
        /** The owner changed a protected or messaging list: the defaults are written without it. */
        const val KEY_LISTS_EDITED = "lists_edited"
        private const val KEY_PROTECTED = "protected_apps"
        private const val KEY_PROTECTED_VERSION = "protected_apps_version"
        private const val PROTECTED_VERSION = 2
        private const val KEY_MESSAGING = "messaging_apps"
        private const val KEY_RECENT = "recent_actions"
        private const val MAX_RECENT = 50

        /**
         * Wallets, PayPal, UK banks, money apps, password managers and authenticators (contract
         * invariant 2). Each name is checked against its Google Play page. Editable on the phone.
         * A change here reaches saved lists only through [repairProtected] and [PROTECTED_VERSION].
         */
        internal val DEFAULT_PROTECTED: Map<String, String> = linkedMapOf(
            "com.google.android.apps.walletnfcrel" to "Google Wallet",
            "com.samsung.android.spay" to "Samsung Wallet",
            "com.paypal.android.p2pmobile" to "PayPal",
            "co.uk.getmondo" to "Monzo",
            "com.starlingbank.android" to "Starling",
            "com.revolut.revolut" to "Revolut",
            "uk.co.hsbc.hsbcukmobilebanking" to "HSBC",
            "com.barclays.android.barclaysmobilebanking" to "Barclays",
            "com.grppl.android.shell.CMBlloydsTSB73" to "Lloyds",
            "com.grppl.android.shell.halifax" to "Halifax",
            "com.rbs.mobile.android.natwest" to "NatWest",
            "uk.co.santander.santanderUK" to "Santander",
            "co.uk.Nationwide.Mobile" to "Nationwide",
            "com.firstdirect.bankingonthego" to "First Direct",
            "com.chase.intl" to "Chase UK",
            "com.grppl.android.shell.BOS" to "Bank of Scotland",
            "com.rbs.mobile.android.rbs" to "Royal Bank of Scotland",
            "uk.co.tsb.newmobilebank" to "TSB",
            "com.transferwise.android" to "Wise",
            "com.x8bit.bitwarden" to "Bitwarden",
            "com.onepassword.android" to "1Password",
            "com.google.android.apps.authenticator2" to "Google Authenticator",
            "com.azure.authenticator" to "Microsoft Authenticator",
        )

        /** Defaults up to 2.24.2 that are no app at all, or another country's, and the app meant. */
        private val RENAMED_PROTECTED: Map<String, String> = mapOf(
            "com.paypal.android.p2pl.payment" to "com.paypal.android.p2pmobile",
            "com.monzo.android" to "co.uk.getmondo",
            "com.grppl.android.shell.CMBlloydsTSBCom" to "com.grppl.android.shell.CMBlloydsTSB73",
            "com.santander.app" to "uk.co.santander.santanderUK",
            "com.nationwide.mobile" to "co.uk.Nationwide.Mobile",
            "com.chase.sig.android" to "com.chase.intl",
        )

        /** Defaults that 2.24.2 and earlier did not have. */
        private val ADDED_PROTECTED: Set<String> = setOf(
            "com.grppl.android.shell.BOS",
            "com.rbs.mobile.android.rbs",
            "uk.co.tsb.newmobilebank",
            "com.transferwise.android",
            "com.x8bit.bitwarden",
            "com.onepassword.android",
            "com.google.android.apps.authenticator2",
            "com.azure.authenticator",
        )

        /** Messaging apps from the contract guards; the default SMS and dialer roles are added. */
        internal val DEFAULT_MESSAGING: Map<String, String> = linkedMapOf(
            "com.whatsapp" to "WhatsApp",
            "org.telegram.messenger" to "Telegram",
            "org.thoughtcrime.securesms" to "Signal",
            "com.facebook.orca" to "Messenger",
            "com.google.android.gm" to "Gmail",
            "com.Slack" to "Slack",
            "com.microsoft.teams" to "Teams",
        )
    }
}
