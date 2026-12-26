package com.folio.launcher.safemode

import android.app.Activity
import android.app.AppComponentFactory
import android.app.Application
import android.content.Intent
import com.folio.launcher.FolioApp
import com.folio.launcher.telemetry.Telemetry

/** By name: asking for its class would already load it and everything it is made of. The manifest keeps it from R8. */
private const val HOME = "com.folio.launcher.MainActivity"

/**
 * The net under the home. The bare home must not be drawn by the activity that may be crashing: a `MainActivity` that
 * throws while being built (3.1.0 asked for a system service in a field) never reaches its own safe mode. So the choice
 * is made before it exists: in safe mode, or when building it throws, the component named `MainActivity` is a
 * [BareActivity]. A crash later, in `onCreate` or after, is the start ledger's: two of them and this start is bare.
 *
 * It replaces androidx.core's `CoreComponentFactory`, which only unwraps support-library classes; there are none.
 */
class StartFactory : AppComponentFactory() {
    private var app: Application? = null

    override fun instantiateApplication(cl: ClassLoader, className: String): Application =
        super.instantiateApplication(cl, className).also { app = it }

    override fun instantiateActivity(cl: ClassLoader, className: String, intent: Intent?): Activity {
        if (className != HOME) return super.instantiateActivity(cl, className, intent)
        val folio = app as? FolioApp
        if (folio?.safeMode == true) return BareActivity()
        return try {
            super.instantiateActivity(cl, className, intent)
        } catch (failure: Throwable) {
            // Nothing here may stand between the owner and the bare home.
            runCatching { folio?.homeFailed() }
            runCatching {
                Telemetry.error("home.construct_failed", failure)
                Telemetry.flushAsync()
            }
            BareActivity()
        }
    }
}
