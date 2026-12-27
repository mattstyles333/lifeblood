package com.folio.launcher.next

import android.content.Context
import android.media.AudioAttributes
import android.os.Build
import android.os.PowerManager
import android.os.VibrationAttributes
import android.os.VibrationEffect
import android.os.VibrationEffect.Composition.PRIMITIVE_CLICK as CLICK
import android.os.VibrationEffect.Composition.PRIMITIVE_LOW_TICK as LOW
import android.os.VibrationEffect.Composition.PRIMITIVE_QUICK_FALL as FALL
import android.os.VibrationEffect.Composition.PRIMITIVE_QUICK_RISE as RISE
import android.os.VibrationEffect.Composition.PRIMITIVE_THUD as THUD
import android.os.VibrationEffect.Composition.PRIMITIVE_TICK as TICK
import android.os.Vibrator
import android.os.VibratorManager
import android.provider.Settings
import com.folio.launcher.data.FolioBuzz

/** The few things the phone is felt to do. */
internal enum class Moment { STEP, PRESS, PAGE, SHEET, SHUT, HOLD, YES, NO, ASK, DONE, PET, LOOK, ATTENTION, LEFT, CLEAR }

/** These tell the owner something, rather than answer a finger. */
private val MESSAGES = setOf(Moment.ASK, Moment.ATTENTION, Moment.LEFT, Moment.CLEAR)

/** One primitive: [scale] of the full strength, [after] milliseconds behind the one before. */
private class Hit(val id: Int, val scale: Float, val after: Int = 0)

/**
 * A look's material: [light] for a step, [body] for a press, and the [tail] that follows a body (a ring, a knock's
 * second part, the swell letting go). [level] is how hard it is struck, [gap] the time between two strokes.
 */
private class Material(val light: Int, val body: Int, val tail: Hit?, val level: Float, val gap: Int)

private val MATERIALS = mapOf(
    // Soft and elastic: a swell that lets go.
    "strand" to Material(LOW, RISE, Hit(FALL, 0.55f), 0.8f, 90),
    // A clear glass click with a small ring after.
    "cast" to Material(TICK, CLICK, Hit(TICK, 0.3f, 55), 0.9f, 90),
    // A ratchet: one fine dry click and the pawl dropping right behind it.
    "clockwork" to Material(TICK, TICK, Hit(TICK, 0.7f, 18), 0.85f, 55),
    // A contact seating: a click and the snap right after it.
    "inside" to Material(TICK, CLICK, Hit(TICK, 0.55f, 12), 0.8f, 70),
    // Dry sand under a finger: a soft grain and another after it.
    "desert" to Material(TICK, LOW, Hit(TICK, 0.3f, 22), 0.7f, 90),
    // A bench instrument's relay: a small dry click and the contact settling after it.
    // Old iron and warm wax: a soft, short knock with almost nothing after it.
    "candles" to Material(TICK, LOW, Hit(TICK, 0.25f, 18), 0.6f, 70),
    // A cabin's window blind: a small dry click and the soft stop after it.
    "city" to Material(TICK, CLICK, Hit(LOW, 0.3f, 40), 0.7f, 90),
    // Wax and thick honey: a soft press that gives, and a slow low follow.
    "hive" to Material(LOW, LOW, Hit(LOW, 0.3f, 34), 0.6f, 90),
    "nixie" to Material(TICK, CLICK, Hit(LOW, 0.5f, 28), 0.85f, 70),
    // Ice: hard and short, a glassy tick that rings once, right away.
    "ice" to Material(TICK, CLICK, Hit(TICK, 0.45f, 9), 0.85f, 60),
    // Iron onto a magnet: a small click and the second contact all but on top of it.
    "filings" to Material(TICK, CLICK, Hit(TICK, 0.6f, 6), 0.85f, 55),
    // A drop taken and let go: a light tick and the soft swing after it.
    "web" to Material(TICK, LOW, Hit(LOW, 0.3f, 40), 0.6f, 80),
    // Wet sand under a thumb, and the water drawing back over it.
    "shore" to Material(LOW, LOW, Hit(FALL, 0.35f, 55), 0.65f, 110),
    // Damp moss and wet leaf: a soft give with nothing hard in it.
    "jungle" to Material(LOW, LOW, Hit(LOW, 0.35f, 30), 0.65f, 100),
    // A finger on wet glass: a small damp touch, soon gone.
    "window" to Material(TICK, LOW, Hit(LOW, 0.3f, 18), 0.6f, 60),
    // Under water: nothing clicks; a low give, and it swells away.
    "deep" to Material(LOW, LOW, Hit(FALL, 0.45f, 45), 0.7f, 120),
    // Wood: a dead knock in two parts.
    "world" to Material(LOW, CLICK, Hit(LOW, 0.8f, 18), 1f, 80),
    // Very light and sharp.
    "glass" to Material(TICK, TICK, null, 0.7f, 70),
    // A dry tick.
    "signal" to Material(TICK, CLICK, null, 0.7f, 80),
    // Soft and low.
    "land" to Material(LOW, LOW, Hit(LOW, 0.6f, 30), 1f, 100),
    // A heavy, slow relay.
    "voyage" to Material(LOW, THUD, Hit(CLICK, 0.6f, 90), 0.85f, 160),
)

private fun Material.hits(moment: Moment): List<Hit> {
    fun body(scale: Float, after: Int = 0) =
        listOfNotNull(Hit(body, scale, after), tail?.let { Hit(it.id, it.scale * scale, it.after) })
    fun light(scale: Float, after: Int = 0) = listOf(Hit(light, scale, after))
    return when (moment) {
        Moment.STEP -> light(0.45f)
        Moment.PRESS -> body(0.55f)
        Moment.PAGE -> light(0.55f)
        Moment.SHEET -> body(0.65f)
        Moment.SHUT -> light(0.7f)
        Moment.HOLD -> body(0.9f)
        Moment.YES -> light(0.6f) + body(1f, gap * 2 / 3)
        Moment.NO -> body(0.75f) + body(0.75f, gap)
        Moment.ASK -> body(0.85f) + body(0.65f, gap * 3 / 2)
        Moment.DONE -> light(0.55f) + body(0.6f, gap)
        Moment.PET -> light(0.55f) + light(0.4f, gap)
        Moment.LOOK -> body(0.8f) + light(0.5f, gap)
        Moment.ATTENTION -> body(0.8f) + body(0.8f, gap / 2)
        Moment.LEFT -> light(0.7f) + light(0.55f, 30) + light(0.4f, 30)
        Moment.CLEAR -> body(0.5f) + body(0.8f, gap * 2)
    }
}

/**
 * Each look's feel. Every effect is built once, so a press looks one up and allocates nothing. A touch is silent with
 * the feel off, touch feedback off or in battery saver. A message is never gated here: it goes as touch usage, as
 * [FolioBuzz]'s own do, and with the feel off it is the caller's buzz of before. Main thread, but [FolioBuzz] may call
 * from another.
 */
internal class Feel private constructor(private val app: Context) {
    private val vibrator: Vibrator? =
        app.getSystemService(VibratorManager::class.java)?.defaultVibrator?.takeIf { it.hasVibrator() }
    private val power = app.getSystemService(PowerManager::class.java)
    private val extras = ExtrasStore(app)
    private val touch =
        if (Build.VERSION.SDK_INT >= 33) VibrationAttributes.createForUsage(VibrationAttributes.USAGE_TOUCH) else null
    /** The same usage, as Android 12 takes it. */
    private val older =
        AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_SONIFICATION).build()

    /** The look on screen, by its wire name. */
    @Volatile var look = "signal"

    private val soft = build(SOFT)
    private val full = build(FULL)

    private fun build(strength: Float): Map<String, Array<VibrationEffect?>> =
        MATERIALS.mapValues { (_, material) ->
            Array(Moment.entries.size) { effect(material, Moment.entries[it], strength) }
        }

    /** Composed where the phone has every primitive of it, else the nearest of Android's own, else nothing. */
    private fun effect(material: Material, moment: Moment, strength: Float): VibrationEffect? {
        val motor = vibrator ?: return null
        val hits = material.hits(moment)
        if (motor.areAllPrimitivesSupported(*hits.map { it.id }.distinct().toIntArray())) {
            val made = VibrationEffect.startComposition()
            hits.forEach {
                made.addPrimitive(it.id, (it.scale * material.level * strength).coerceIn(FAINTEST, 1f), it.after)
            }
            return made.compose()
        }
        val plain = when (moment) {
            Moment.STEP, Moment.PAGE, Moment.SHUT, Moment.PET, Moment.LEFT -> VibrationEffect.EFFECT_TICK
            Moment.PRESS, Moment.SHEET, Moment.LOOK, Moment.DONE ->
                if (strength < FULL) VibrationEffect.EFFECT_TICK else VibrationEffect.EFFECT_CLICK
            Moment.HOLD ->
                if (strength < FULL) VibrationEffect.EFFECT_CLICK else VibrationEffect.EFFECT_HEAVY_CLICK
            Moment.NO ->
                if (strength < FULL) VibrationEffect.EFFECT_TICK else VibrationEffect.EFFECT_DOUBLE_CLICK
            Moment.YES, Moment.ASK, Moment.ATTENTION, Moment.CLEAR ->
                if (strength < FULL) VibrationEffect.EFFECT_CLICK else VibrationEffect.EFFECT_DOUBLE_CLICK
        }
        if (motor.areAllEffectsSupported(plain) == Vibrator.VIBRATION_EFFECT_SUPPORT_NO) return null
        return VibrationEffect.createPredefined(plain)
    }

    /** False when the caller is to do as before: an unfinished feature, or a [message] that isn't felt the look's way. */
    fun play(moment: Moment, message: Boolean = moment in MESSAGES): Boolean {
        if ("feel" !in Extras.READY) return false
        val choice = extras.state.value.feel
        if (message) {
            if (choice == "off") return false
        } else if (choice == "off" || power.isPowerSaveMode || !touchFeedback()) {
            return true
        }
        val set = if (choice == "full") full else soft
        val effect = (set[look] ?: set.getValue("signal"))[moment.ordinal] ?: return !message
        runCatching {
            if (Build.VERSION.SDK_INT >= 33 && touch != null) {
                vibrator?.vibrate(effect, touch)
            } else {
                @Suppress("DEPRECATION")
                vibrator?.vibrate(effect, older)
            }
        }
        return true
    }

    @Suppress("DEPRECATION")
    private fun touchFeedback() =
        Settings.System.getInt(app.contentResolver, Settings.System.HAPTIC_FEEDBACK_ENABLED, 1) != 0

    /** The interface's `buzz` kinds. False for one that isn't ours to play. */
    fun buzz(kind: String): Boolean = play(
        when (kind) {
            "tick" -> Moment.STEP
            "press" -> Moment.PRESS
            "page" -> Moment.PAGE
            "sheet" -> Moment.SHEET
            "shut" -> Moment.SHUT
            "hold" -> Moment.HOLD
            "confirm" -> Moment.YES
            "no", "swipe_no", "reject" -> Moment.NO
            "look" -> Moment.LOOK
            "play" -> Moment.ATTENTION
            else -> return false
        },
    )

    companion object {
        private const val SOFT = 0.6f
        private const val FULL = 1f
        /** Below this the S23's motor is not felt. */
        private const val FAINTEST = 0.15f

        private var one: Feel? = null

        /** The process's one, which the services' own buzzes go through from then on. Main thread. */
        fun of(context: Context): Feel = one ?: Feel(context.applicationContext).also { feel ->
            one = feel
            FolioBuzz.voice = { cue ->
                feel.play(
                    when (cue) {
                        FolioBuzz.Cue.PLAY -> Moment.ATTENTION
                        FolioBuzz.Cue.ASK -> Moment.ASK
                        FolioBuzz.Cue.TEAR -> Moment.LEFT
                        FolioBuzz.Cue.CLEAR -> Moment.CLEAR
                        FolioBuzz.Cue.HOLD -> Moment.HOLD
                    },
                )
            }
        }
    }
}
