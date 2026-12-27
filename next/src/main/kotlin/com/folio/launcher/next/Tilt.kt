package com.folio.launcher.next

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * The phone's lean to the right, for the ball on the pet's page: read only while the page asks, and told only when it
 * has changed by more than a hand's tremble. [say] has it as 0..200, 100 is level.
 */
internal class Tilt(context: Context, private val say: (Int) -> Unit) : SensorEventListener {
    private val sensors = context.getSystemService(SensorManager::class.java)
    private var on = false
    private var told = LEVEL

    fun listen(wanted: Boolean) {
        if (wanted == on) return
        val sensor = sensors?.getDefaultSensor(Sensor.TYPE_ACCELEROMETER) ?: return
        on = wanted
        told = LEVEL
        if (wanted) sensors.registerListener(this, sensor, SensorManager.SENSOR_DELAY_UI) else sensors.unregisterListener(this)
    }

    override fun onSensorChanged(event: SensorEvent) {
        val lean = (LEVEL - event.values[0] / SensorManager.GRAVITY_EARTH * LEVEL).roundToInt().coerceIn(0, 2 * LEVEL)
        if (abs(lean - told) < TREMBLE) return
        told = lean
        say(lean)
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit

    private companion object {
        const val LEVEL = 100
        const val TREMBLE = 3
    }
}
