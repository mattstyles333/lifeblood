package com.folio.launcher.face

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import com.folio.launcher.FolioApp
import com.folio.launcher.MainActivity
import com.folio.launcher.next.BloodActivity

/**
 * The "Classic home" shortcut on Opagent's icon: the way back that needs nothing drawn by Blood. It saves the choice and
 * opens Classic home without loading Blood. Where Blood is already loaded the process ends, and Android brings this
 * back in a new one, which does the rest.
 */
class ClassicHomeActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        (application as FolioApp).face?.chooseClassic(loaded = BloodActivity.drawsHere)
        startActivity(
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
                .setClass(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
        finish()
    }
}
