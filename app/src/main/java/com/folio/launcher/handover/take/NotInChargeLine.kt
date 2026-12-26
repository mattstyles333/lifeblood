package com.folio.launcher.handover.take

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.wrapContentHeight
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.folio.launcher.BuildConfig
import com.folio.launcher.FolioApp
import com.folio.launcher.face.Face
import com.folio.launcher.face.switchHome
import com.folio.launcher.handover.Handover
import com.folio.launcher.handover.HandoverRole
import com.folio.launcher.handover.HandoverState
import com.folio.launcher.ui.PrintInk
import com.folio.launcher.ui.VoidBlack
import kotlinx.coroutines.launch

private val NOT_IN_CHARGE =
    setOf(HandoverState.NEW, HandoverState.COPYING, HandoverState.COPIED, HandoverState.RETURNING)

/**
 * The classic home's one word on a Lifeblood that hasn't taken over: the hand-over screens are drawn by the new home
 * only, so this is the way to them. Nothing is drawn otherwise.
 */
@Composable
internal fun NotInChargeLine(modifier: Modifier = Modifier) {
    if (BuildConfig.TRIAL || Handover.role != HandoverRole.TAKER) return
    remember { Handover.record() }
    val record by Handover.records.collectAsState()
    val state = record?.state
    if (state == null || state !in NOT_IN_CHARGE) return
    val app = LocalContext.current.applicationContext as FolioApp
    val face = app.face ?: return
    val why = remember(face) { face.noBlood() }
    val scope = rememberCoroutineScope()
    var switching by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    Column(
        modifier
            .statusBarsPadding()
            .padding(horizontal = 16.dp, vertical = 8.dp)
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(VoidBlack.copy(alpha = 0.94f))
            .padding(horizontal = 16.dp, vertical = 10.dp),
    ) {
        val words = if (state == HandoverState.RETURNING) "Going back to Opagent" else "Lifeblood isn't in charge yet"
        Text(words, color = PrintInk, fontSize = 15.sp)
        val note = why ?: if (failed) "Couldn't save; home unchanged. Try again." else null
        if (note != null) Text(note, color = PrintInk.copy(alpha = 0.7f), fontSize = 13.sp)
        if (why == null) {
            Text(
                "Switch to the new home",
                color = PrintInk,
                fontSize = 15.sp,
                modifier = Modifier
                    .padding(top = 6.dp)
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(Color.White.copy(alpha = 0.10f))
                    .clickable(role = Role.Button) {
                        if (switching) return@clickable
                        switching = true
                        scope.launch {
                            try {
                                failed = !app.switchHome(Face.BLOOD)
                            } finally {
                                switching = false
                            }
                        }
                    }
                    .heightIn(min = 48.dp)
                    .wrapContentHeight()
                    .padding(horizontal = 12.dp),
            )
        }
    }
}
