package com.folio.launcher.safemode

import android.content.Intent
import android.content.pm.ActivityInfo
import android.content.res.Resources
import android.graphics.Color
import android.os.Bundle
import android.os.PowerManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.addCallback
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.core.view.WindowCompat
import com.folio.launcher.FolioApp
import com.folio.launcher.phone.ScreenSource
import com.folio.launcher.ui.FolioTheme
import com.folio.launcher.update.AfterUpdateReceiver
import com.folio.launcher.update.HomeInFront

/**
 * [SafeModeHome] in an activity of its own, which [StartFactory] puts in `MainActivity`'s place. It takes that
 * component's manifest entry (theme, task, intents) and shares no class with the Blood home, the ViewModel or `next/`.
 */
class BareActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        val dark = SystemBarStyle.dark(Color.TRANSPARENT)
        enableEdgeToEdge(dark, dark)
        // Nothing saved by the home that failed is read back.
        super.onCreate(null)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowCompat.getInsetsController(window, window.decorView).apply {
            isAppearanceLightStatusBars = false
            isAppearanceLightNavigationBars = false
        }
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        // A Blood home's splash must not stay with the bare one.
        splashScreen.setSplashScreenTheme(Resources.ID_NULL)
        // Home stays Home.
        onBackPressedDispatcher.addCallback {}
        val app = application as FolioApp
        // Outside safe mode this stands in for a home that could not be built: it must not count as a healthy start.
        if (app.safeMode) app.armStart()
        AfterUpdateReceiver.homeCreated(this, savedInstanceState != null)
        setContent { FolioTheme { SafeModeHome() } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        AfterUpdateReceiver.homeStartedAgain(this, intent)
    }

    override fun onStart() {
        super.onStart()
        HomeInFront.homeStarted = true
        HomeInFront.set(this, false)
        ScreenSource.attach(this, "safe_mode")
    }

    override fun onStop() {
        ScreenSource.detach(this)
        // As MainActivity: only a stop while the display sleeps lets an update installed asleep bring Home back.
        if (runCatching { getSystemService(PowerManager::class.java)?.isInteractive }.getOrNull() != false) {
            HomeInFront.homeStarted = false
        } else {
            HomeInFront.set(this, true)
        }
        super.onStop()
    }

    override fun onDestroy() {
        AfterUpdateReceiver.homeDestroyed(this)
        super.onDestroy()
    }

    override fun onResume() {
        super.onResume()
        runCatching { (application as FolioApp).updates.onResume() }
    }
}
