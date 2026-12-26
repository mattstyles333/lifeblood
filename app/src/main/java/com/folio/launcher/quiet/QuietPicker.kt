package com.folio.launcher.quiet

import android.app.TimePickerDialog
import android.content.Context
import android.content.DialogInterface

/** Android's clock dialog for one end of the sleep window. [context] is an activity's. */
internal fun pickQuietTime(context: Context, until: Boolean, changed: () -> Unit) {
    val store = QuietStore(context)
    val shown = (if (until) store.until else store.from) ?: store.from.plusHours(8)
    val dialog = TimePickerDialog(context, { _, hour, minute ->
        val time = java.time.LocalTime.of(hour, minute)
        if (until) store.until = time else store.from = time
        changed()
    }, shown.hour, shown.minute, true)
    if (until) {
        dialog.setButton(DialogInterface.BUTTON_NEUTRAL, "Wake time") { _, _ ->
            store.until = null
            changed()
        }
    }
    dialog.show()
}
