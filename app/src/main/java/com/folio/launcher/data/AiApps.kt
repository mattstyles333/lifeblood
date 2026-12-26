package com.folio.launcher.data

import android.content.Context
import android.content.Intent
import android.net.Uri

enum class AiKind(
    val label: String,
    val packages: List<String>,
) {
    Grok("Grok", listOf("ai.x.grok")),
    ChatGpt("ChatGPT", listOf("com.openai.chatgpt")),
    Gemini(
        "Gemini",
        // bard is the real app's package. The other stays: Settings saved it as the default when it came first.
        listOf("com.google.android.apps.bard", "com.google.android.apps.gemini"),
    ),
    Claude("Claude", listOf("com.anthropic.claude")),
    OpenCode("OpenCode", listOf("ai.opencode.mobilecode", "ai.opencode.mobilecode.debug")),
}

/** What [AiApps.open] did. [Bare]: the app opened, but the words didn't go with it. */
enum class AiOpened { No, Bare, Asked }

object AiApps {
    fun installed(apps: List<LaunchableApp>): List<AiKind> =
        installedFrom(apps.map { it.packageName }.toSet())

    fun installedFrom(packages: Set<String>): List<AiKind> =
        AiKind.entries.filter { kind -> kind.packages.any { it in packages } }

    fun resolve(preferred: String, installed: List<AiKind>): AiKind? {
        if (installed.isEmpty()) return null
        return installed.firstOrNull { preferred in it.packages } ?: installed.first()
    }

    fun matchedPackage(kind: AiKind, packages: Set<String>): String? =
        kind.packages.firstOrNull { it in packages }

    fun cyclePackage(current: String, installed: List<AiKind>): String {
        if (installed.isEmpty()) return ""
        val idx = installed.indexOfFirst { current in it.packages }.let { if (it < 0) 0 else it }
        val next = installed[(idx + 1).mod(installed.size)]
        return next.packages.first()
    }

    fun suggestions(aiLabel: String, quote: String): List<Pair<String, String>> {
        val chips = ArrayList<Pair<String, String>>(4)
        chips += "Open $aiLabel" to ""
        val q = quote.trim()
        if (q.isNotEmpty()) {
            val label = if (q.length <= 36) q else q.take(34).trimEnd() + "…"
            chips += label to "What do you make of this: “$q”"
        }
        chips += "What's the weather" to "What's the weather, briefly."
        chips += "A toast" to "One short toast. Nothing else."
        return chips
    }

    fun open(host: Context, kind: AiKind, prompt: String, pkg: String): AiOpened {
        val flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED
        val text = prompt.trim()
        if (text.isNotEmpty()) {
            val encoded = Uri.encode(text)
            // Every intent names pkg: a link the app doesn't claim would open the browser instead.
            for (uri in viewUris(kind, encoded)) {
                if (start(host, viewIntent(uri, pkg, flags))) return AiOpened.Asked
            }
            val send = Intent(Intent.ACTION_SEND).apply {
                type = "text/plain"
                `package` = pkg
                putExtra(Intent.EXTRA_TEXT, text)
                addFlags(flags)
            }
            if (start(host, send)) return AiOpened.Asked
        }
        val launch = host.packageManager.getLaunchIntentForPackage(pkg)?.addFlags(flags)
        if (launch == null || !start(host, launch)) return AiOpened.No
        return if (text.isEmpty()) AiOpened.Asked else AiOpened.Bare
    }

    /**
     * Links tried before ACTION_SEND. [open] stops at the first one that resolves, so a link an app
     * claims but ignores would lose the question: only links expected to prefill it belong here.
     */
    internal fun viewUris(kind: AiKind, encoded: String): List<String> = when (kind) {
        AiKind.Grok -> listOf(
            "https://grok.com/?q=$encoded",
        )
        AiKind.ChatGpt -> listOf(
            "https://chatgpt.com/?q=$encoded",
        )
        // Gemini takes shared text; it has no link that carries a question.
        AiKind.Gemini -> emptyList()
        AiKind.Claude -> listOf(
            "claude://claude.ai/new?q=$encoded",
            "https://claude.ai/new?q=$encoded",
        )
        // OpenCode Mobile documents no prompt deep link, so it gets none: a typed prompt is
        // shared to its package (ACTION_SEND) or dropped when its launch intent opens it.
        AiKind.OpenCode -> emptyList()
    }

    private fun viewIntent(uri: String, packageName: String, flags: Int): Intent {
        return Intent(Intent.ACTION_VIEW, Uri.parse(uri)).apply {
            addFlags(flags)
            `package` = packageName
        }
    }

    private fun start(host: Context, intent: Intent): Boolean {
        if (intent.resolveActivity(host.packageManager) == null) return false
        return runCatching { host.startActivity(intent); true }.getOrDefault(false)
    }
}
