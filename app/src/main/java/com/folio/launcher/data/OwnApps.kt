package com.folio.launcher.data

/**
 * The owner's own apps: Opagent, its trial and Lifeblood. An agent working through one of them neither acts on nor
 * reads another.
 */
object OwnApps {
    val ids: Set<String> = setOf("com.folio.launcher", "com.folio.launcher.next", "com.lifeblood.launcher")

    fun has(pkg: String?): Boolean = pkg in ids
}
