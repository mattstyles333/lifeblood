package com.folio.launcher.power.a11y

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Context
import android.graphics.Path
import android.graphics.Rect
import android.os.Bundle
import android.view.accessibility.AccessibilityNodeInfo
import com.folio.launcher.phone.actions.ActionKind
import com.folio.launcher.phone.actions.ActionModule
import com.folio.launcher.phone.actions.ActionResult
import com.folio.launcher.phone.actions.HubControl
import com.folio.launcher.phone.actions.PhoneAction
import com.folio.launcher.phone.actions.hasArg
import com.folio.launcher.phone.actions.intArg
import com.folio.launcher.phone.actions.stringArg
import kotlin.coroutines.resume
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

internal const val NEED_MODULE_ACCESSIBILITY = "module_accessibility"
internal const val NEED_ACCESSIBILITY_TOGGLE = "accessibility"

private const val MAX_SCREEN_READ_BYTES = 15 * 1024
private const val DEFAULT_MAX_NODES = 200
private const val MAX_ALLOWED_NODES = 500
private const val MAX_VISITED_NODES = 2_000
private const val MAX_NODE_TEXT = 200

private fun accessibilityNeeds(context: Context): List<String> = when {
    !HubControl(context).accessibilityEnabled() -> listOf(NEED_MODULE_ACCESSIBILITY)
    !OpagentAccessibilityService.isBound() -> listOf(NEED_ACCESSIBILITY_TOGGLE)
    else -> emptyList()
}

private fun activeRoot(service: OpagentAccessibilityService): AccessibilityNodeInfo? =
    runCatching { service.rootInActiveWindow }.getOrNull()

private fun activePackage(service: OpagentAccessibilityService): String? =
    activeRoot(service)?.packageName?.toString()

internal object ScreenReadAction : PhoneAction {
    override val id = "screen_read"
    override val kind = ActionKind.Read
    override val module = ActionModule.Accessibility

    override fun needs(context: Context): List<String> = accessibilityNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        if (!args.hasArg("max_nodes")) return true
        val max = args.intArg("max_nodes") ?: return false
        return max in 1..MAX_ALLOWED_NODES
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.Default) {
        if (!HubControl(context).accessibilityEnabled()) return@withContext ActionResult.error("off:accessibility")
        val service = OpagentAccessibilityService.instance
            ?: return@withContext ActionResult.error("needs:$NEED_ACCESSIBILITY_TOGGLE")
        val root = activeRoot(service) ?: return@withContext ActionResult.error("failed:no_window")
        val pkg = root.packageName?.toString()
        A11yGuards.check(context, A11yOp.ScreenRead, pkg)?.let { return@withContext ActionResult.error(it) }

        val maxNodes = args.intArg("max_nodes") ?: DEFAULT_MAX_NODES
        val nodes = ArrayList<JsonObject>()
        var bytesUsed = 64 + (pkg?.toByteArray(Charsets.UTF_8)?.size ?: 0)
        var visited = 0
        var truncated = false
        val rect = Rect()
        val ctx = currentCoroutineContext()

        fun visit(node: AccessibilityNodeInfo?) {
            if (node == null || truncated) return
            ctx.ensureActive()
            if (++visited > MAX_VISITED_NODES || nodes.size >= maxNodes) {
                truncated = true
                return
            }
            node.getBoundsInScreen(rect)
            val text = node.text?.toString()?.take(MAX_NODE_TEXT)
            val desc = node.contentDescription?.toString()?.take(MAX_NODE_TEXT)
            val viewId = node.viewIdResourceName?.take(120)
            val cls = node.className?.toString()?.substringAfterLast('.')?.take(60)
            val clickable = node.isClickable
            val editable = node.isEditable
            if (text != null || desc != null || viewId != null || clickable || editable) {
                val entry = buildJsonObject {
                    if (text != null) put("text", text)
                    if (desc != null) put("desc", desc)
                    if (viewId != null) put("id", viewId)
                    if (cls != null) put("class", cls)
                    put(
                        "bounds",
                        buildJsonArray {
                            add(JsonPrimitive(rect.left))
                            add(JsonPrimitive(rect.top))
                            add(JsonPrimitive(rect.right))
                            add(JsonPrimitive(rect.bottom))
                        },
                    )
                    if (clickable) put("clickable", true)
                    if (editable) put("editable", true)
                }
                val entrySize = entry.toString().toByteArray(Charsets.UTF_8).size + 1
                if (bytesUsed + entrySize > MAX_SCREEN_READ_BYTES) {
                    truncated = true
                    return
                }
                bytesUsed += entrySize
                nodes += entry
            }
            for (i in 0 until node.childCount) {
                visit(node.getChild(i))
                if (truncated) return
            }
        }

        visit(root)

        // Re-check guard before returning the read content.
        A11yGuards.check(context, A11yOp.ScreenRead, activePackage(service) ?: pkg)
            ?.let { return@withContext ActionResult.error(it) }

        ActionResult.ok(buildJsonObject {
            if (pkg != null) put("package", pkg)
            if (truncated) put("truncated", true)
            put("nodes", JsonArray(nodes))
        })
    }
}

internal object TapAction : PhoneAction {
    override val id = "tap"
    override val kind = ActionKind.Act
    override val module = ActionModule.Accessibility

    override fun needs(context: Context): List<String> = accessibilityNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val hasText = args.stringArg("text")?.isNotEmpty() == true
        val hasId = args.stringArg("id")?.isNotEmpty() == true
        val x = args.intArg("x")
        val y = args.intArg("y")
        val hasPoint = x != null && y != null && x >= 0 && y >= 0
        return hasText || hasId || hasPoint
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.Default) {
        if (!HubControl(context).accessibilityEnabled()) return@withContext ActionResult.error("off:accessibility")
        val service = OpagentAccessibilityService.instance
            ?: return@withContext ActionResult.error("needs:$NEED_ACCESSIBILITY_TOGGLE")
        val root = activeRoot(service) ?: return@withContext ActionResult.error("failed:no_window")
        val activeWindowId = root.windowId
        A11yGuards.check(context, A11yOp.Tap, root.packageName?.toString())
            ?.let { return@withContext ActionResult.error(it) }

        val targetId = args.stringArg("id")?.takeIf { it.isNotEmpty() }
        val targetText = args.stringArg("text")?.takeIf { it.isNotEmpty() }
        val node = findNode(root, targetId, targetText)
        if (node != null) {
            val clickable = findClickable(node)
            if (clickable != null) {
                // Verify target node belongs to the active window and re-check guard right before acting.
                val freshRoot = activeRoot(service) ?: return@withContext ActionResult.error("refused:window")
                if (clickable.windowId != freshRoot.windowId) {
                    return@withContext ActionResult.error("refused:window")
                }
                A11yGuards.check(context, A11yOp.Tap, freshRoot.packageName?.toString())
                    ?.let { return@withContext ActionResult.error(it) }
                val clicked = runCatching { clickable.performAction(AccessibilityNodeInfo.ACTION_CLICK) }.getOrDefault(false)
                if (clicked) return@withContext ActionResult.ok(buildJsonObject { put("method", "node") })
            }
        }

        val x = args.intArg("x")
        val y = args.intArg("y")
        if (x != null && y != null && x >= 0 && y >= 0) {
            // Re-check active-window guard and gesture target window right before dispatching.
            val freshRoot = activeRoot(service) ?: return@withContext ActionResult.error("refused:window")
            A11yGuards.check(context, A11yOp.Tap, freshRoot.packageName?.toString())
                ?.let { return@withContext ActionResult.error(it) }
            A11yGuards.checkGesture(context, service, freshRoot.windowId, x to y)
                ?.let { return@withContext ActionResult.error(it) }
            val ok = withContext(Dispatchers.Main) { dispatchTap(service, x.toFloat(), y.toFloat()) }
            return@withContext if (ok) {
                ActionResult.ok(buildJsonObject { put("method", "gesture") })
            } else {
                ActionResult.error("failed:gesture")
            }
        }
        if (activeWindowId == -1) return@withContext ActionResult.error("refused:window")
        ActionResult.error("failed:not_found")
    }

    private suspend fun findNode(root: AccessibilityNodeInfo, id: String?, text: String?): AccessibilityNodeInfo? {
        if (id != null) {
            val byId = runCatching { root.findAccessibilityNodeInfosByViewId(id) }.getOrNull().orEmpty()
            if (byId.isNotEmpty()) return byId.first()
        }
        if (text != null) {
            val byText = runCatching { root.findAccessibilityNodeInfosByText(text) }.getOrNull().orEmpty()
            val exact = byText.firstOrNull {
                it.text?.toString().equals(text, ignoreCase = true) ||
                    it.contentDescription?.toString().equals(text, ignoreCase = true)
            }
            if (exact != null) return exact
            if (byText.isNotEmpty()) return byText.first()
            return findByContentDescription(root, text)
        }
        return null
    }

    private suspend fun findByContentDescription(root: AccessibilityNodeInfo, text: String): AccessibilityNodeInfo? {
        var visited = 0
        val ctx = currentCoroutineContext()
        fun walk(node: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
            if (node == null || ++visited > MAX_VISITED_NODES) return null
            ctx.ensureActive()
            if (node.contentDescription?.toString()?.contains(text, ignoreCase = true) == true) return node
            for (i in 0 until node.childCount) {
                walk(node.getChild(i))?.let { return it }
            }
            return null
        }
        return walk(root)
    }

    private fun findClickable(node: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        var current: AccessibilityNodeInfo? = node
        var depth = 0
        while (current != null && depth < 6) {
            if (current.isClickable) return current
            current = current.parent
            depth++
        }
        return null
    }

    private suspend fun dispatchTap(service: OpagentAccessibilityService, x: Float, y: Float): Boolean {
        val path = Path().apply { moveTo(x, y) }
        val stroke = GestureDescription.StrokeDescription(path, 0L, 60L)
        val gesture = GestureDescription.Builder().addStroke(stroke).build()
        return suspendCancellableCoroutine { cont ->
            val dispatched = runCatching {
                service.dispatchGesture(
                    gesture,
                    object : AccessibilityService.GestureResultCallback() {
                        override fun onCompleted(gestureDescription: GestureDescription?) {
                            if (cont.isActive) cont.resume(true)
                        }

                        override fun onCancelled(gestureDescription: GestureDescription?) {
                            if (cont.isActive) cont.resume(false)
                        }
                    },
                    null,
                )
            }.getOrDefault(false)
            if (!dispatched && cont.isActive) cont.resume(false)
        }
    }
}

internal object TypeAction : PhoneAction {
    override val id = "type"
    override val kind = ActionKind.Act
    override val module = ActionModule.Accessibility

    override fun needs(context: Context): List<String> = accessibilityNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean {
        val text = args.stringArg("text") ?: return false
        return text.length <= 2000
    }

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.Default) {
        if (!HubControl(context).accessibilityEnabled()) return@withContext ActionResult.error("off:accessibility")
        val service = OpagentAccessibilityService.instance
            ?: return@withContext ActionResult.error("needs:$NEED_ACCESSIBILITY_TOGGLE")
        val text = args.stringArg("text") ?: return@withContext ActionResult.error("bad_args")
        val root = activeRoot(service) ?: return@withContext ActionResult.error("failed:no_window")
        A11yGuards.check(context, A11yOp.Type, root.packageName?.toString())
            ?.let { return@withContext ActionResult.error(it) }

        val target = findFocusedEditable(root) ?: return@withContext ActionResult.error("failed:no_focus")
        // Re-check guard right before acting.
        val freshRoot = activeRoot(service) ?: return@withContext ActionResult.error("refused:window")
        if (target.windowId != freshRoot.windowId) return@withContext ActionResult.error("refused:window")
        A11yGuards.check(context, A11yOp.Type, freshRoot.packageName?.toString())
            ?.let { return@withContext ActionResult.error(it) }
        val bundle = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
        }
        val ok = runCatching { target.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, bundle) }.getOrDefault(false)
        if (ok) ActionResult.ok(buildJsonObject { put("typed", true) }) else ActionResult.error("failed:set_text")
    }

    private suspend fun findFocusedEditable(root: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        val focused = runCatching { root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) }.getOrNull()
        if (focused != null && focused.isEditable) return focused
        var visited = 0
        val ctx = currentCoroutineContext()
        fun walk(node: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
            if (node == null || ++visited > MAX_VISITED_NODES) return null
            ctx.ensureActive()
            if (node.isEditable && node.isFocused) return node
            for (i in 0 until node.childCount) walk(node.getChild(i))?.let { return it }
            return null
        }
        return walk(root)
    }
}

internal object ScrollAction : PhoneAction {
    override val id = "scroll"
    override val kind = ActionKind.Act
    override val module = ActionModule.Accessibility

    private val dirs = setOf("up", "down", "left", "right")

    override fun needs(context: Context): List<String> = accessibilityNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean = args.stringArg("dir") in dirs

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.Default) {
        if (!HubControl(context).accessibilityEnabled()) return@withContext ActionResult.error("off:accessibility")
        val service = OpagentAccessibilityService.instance
            ?: return@withContext ActionResult.error("needs:$NEED_ACCESSIBILITY_TOGGLE")
        val dir = args.stringArg("dir") ?: return@withContext ActionResult.error("bad_args")
        val root = activeRoot(service) ?: return@withContext ActionResult.error("failed:no_window")
        A11yGuards.check(context, A11yOp.Scroll, root.packageName?.toString())
            ?.let { return@withContext ActionResult.error(it) }

        val forward = dir == "down" || dir == "right"
        val nodeAction = if (forward) {
            AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
        } else {
            AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD
        }
        val scrollable = findScrollable(root)
        if (scrollable != null) {
            val freshRoot = activeRoot(service) ?: return@withContext ActionResult.error("refused:window")
            if (scrollable.windowId != freshRoot.windowId) {
                return@withContext ActionResult.error("refused:window")
            }
            // Re-check guard right before acting.
            A11yGuards.check(context, A11yOp.Scroll, freshRoot.packageName?.toString())
                ?.let { return@withContext ActionResult.error(it) }
            val ok = runCatching { scrollable.performAction(nodeAction) }.getOrDefault(false)
            if (ok) return@withContext ActionResult.ok(buildJsonObject { put("dir", dir) })
        }

        // Fallback: swipe gesture across the centre of the screen.
        val dm = context.resources.displayMetrics
        val cx = dm.widthPixels * 0.5f
        val cy = dm.heightPixels * 0.5f
        val dx = dm.widthPixels * 0.3f
        val dy = dm.heightPixels * 0.25f
        val (x1, y1, x2, y2) = when (dir) {
            "down" -> listOf(cx, cy + dy, cx, cy - dy)
            "up" -> listOf(cx, cy - dy, cx, cy + dy)
            "right" -> listOf(cx + dx, cy, cx - dx, cy)
            "left" -> listOf(cx - dx, cy, cx + dx, cy)
            else -> return@withContext ActionResult.error("bad_args")
        }
        val freshRoot = activeRoot(service) ?: return@withContext ActionResult.error("refused:window")
        A11yGuards.check(context, A11yOp.Scroll, freshRoot.packageName?.toString())
            ?.let { return@withContext ActionResult.error(it) }
        A11yGuards.checkGesture(
            context,
            service,
            freshRoot.windowId,
            x1.toInt() to y1.toInt(),
            x2.toInt() to y2.toInt(),
        )?.let { return@withContext ActionResult.error(it) }
        val ok = withContext(Dispatchers.Main) { dispatchSwipe(service, x1, y1, x2, y2) }
        if (ok) ActionResult.ok(buildJsonObject { put("dir", dir) }) else ActionResult.error("failed:scroll")
    }

    private suspend fun findScrollable(root: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        var visited = 0
        val ctx = currentCoroutineContext()
        fun walk(node: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
            if (node == null || ++visited > MAX_VISITED_NODES) return null
            ctx.ensureActive()
            if (node.isScrollable) return node
            for (i in 0 until node.childCount) {
                walk(node.getChild(i))?.let { return it }
            }
            return null
        }
        return walk(root)
    }

    private suspend fun dispatchSwipe(
        service: OpagentAccessibilityService,
        x1: Float,
        y1: Float,
        x2: Float,
        y2: Float,
    ): Boolean {
        val path = Path().apply {
            moveTo(x1, y1)
            lineTo(x2, y2)
        }
        val stroke = GestureDescription.StrokeDescription(path, 0L, 220L)
        val gesture = GestureDescription.Builder().addStroke(stroke).build()
        return suspendCancellableCoroutine { cont ->
            val dispatched = runCatching {
                service.dispatchGesture(
                    gesture,
                    object : AccessibilityService.GestureResultCallback() {
                        override fun onCompleted(gestureDescription: GestureDescription?) {
                            if (cont.isActive) cont.resume(true)
                        }

                        override fun onCancelled(gestureDescription: GestureDescription?) {
                            if (cont.isActive) cont.resume(false)
                        }
                    },
                    null,
                )
            }.getOrDefault(false)
            if (!dispatched && cont.isActive) cont.resume(false)
        }
    }
}

internal object GlobalAction : PhoneAction {
    override val id = "global"
    override val kind = ActionKind.Act
    override val module = ActionModule.Accessibility

    private val actions = mapOf(
        "back" to AccessibilityService.GLOBAL_ACTION_BACK,
        "home" to AccessibilityService.GLOBAL_ACTION_HOME,
        "recents" to AccessibilityService.GLOBAL_ACTION_RECENTS,
        "notifications" to AccessibilityService.GLOBAL_ACTION_NOTIFICATIONS,
        "quick_settings" to AccessibilityService.GLOBAL_ACTION_QUICK_SETTINGS,
        "lock" to AccessibilityService.GLOBAL_ACTION_LOCK_SCREEN,
    )

    override fun needs(context: Context): List<String> = accessibilityNeeds(context)

    override fun argsOk(context: Context, args: JsonObject): Boolean = args.stringArg("action") in actions

    override suspend fun run(context: Context, args: JsonObject): ActionResult = withContext(Dispatchers.Main) {
        if (!HubControl(context).accessibilityEnabled()) return@withContext ActionResult.error("off:accessibility")
        val service = OpagentAccessibilityService.instance
            ?: return@withContext ActionResult.error("needs:$NEED_ACCESSIBILITY_TOGGLE")
        val name = args.stringArg("action") ?: return@withContext ActionResult.error("bad_args")
        val code = actions[name] ?: return@withContext ActionResult.error("bad_args")
        // Re-check guard right before acting.
        A11yGuards.check(context, A11yOp.Global, activePackage(service))
            ?.let { return@withContext ActionResult.error(it) }
        val ok = runCatching { service.performGlobalAction(code) }.getOrDefault(false)
        if (ok) ActionResult.ok(buildJsonObject { put("action", name) }) else ActionResult.error("failed:global")
    }
}
