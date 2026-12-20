package com.folio.launcher.hub

import com.folio.launcher.FolioApp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject

internal enum class ConfigResult { Saved, Stale, Failed }

internal object ConfigApi {
    private val client by lazy { HubClient().http }

    suspend fun save(app: FolioApp, base: HubConfig, section: String, patch: JSONObject): ConfigResult =
        withContext(Dispatchers.IO) {
            val result = try {
                app.hub.editConfig {
                    if (app.hubConfig.state.value !== base) return@editConfig ConfigResult.Stale
                    val prefs = app.prefsStore.data.first()
                    val address = prefs.hubAddress
                    check(HubProtocol.parseAddress(address) == address && prefs.hubToken.isNotBlank())
                    check(prefs.hubDeviceId.isNotBlank() && (section == "lines" || section == "notes"))
                    val body = JSONObject()
                        .put("device", JSONObject().put("id", prefs.hubDeviceId).put("kind", "phone"))
                        .put("config_version", base.version).put("section", section).put("patch", patch)
                    val request = Request.Builder().url("$address/v1/config")
                        .header("Authorization", "Bearer ${prefs.hubToken}")
                        .post(body.toString().toRequestBody("application/json".toMediaType())).build()
                    client.newCall(request).execute().use { response ->
                        when (response.code) {
                            409 -> ConfigResult.Stale
                            200 -> {
                                val reply = Json.parseToJsonElement(response.body.string()).jsonObject
                                val config = reply.getValue("config").jsonObject
                                val version = reply.getValue("config_version").jsonPrimitive.content
                                check(reply["ok"].toString() == "true" && config.getValue("version").jsonPrimitive.content == version)
                                app.hubConfig.replace(config)
                                check(app.hubConfig.state.value?.version == version)
                                ConfigResult.Saved
                            }
                            else -> ConfigResult.Failed
                        }
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                ConfigResult.Failed
            }
            if (result == ConfigResult.Stale) app.hub.syncNow()
            result
        }
}
