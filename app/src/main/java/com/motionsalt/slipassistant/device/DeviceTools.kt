package com.motionsalt.slipassistant.device

import com.motionsalt.slipassistant.core.*
import kotlinx.serialization.json.*

data class DeviceReply(val ok: Boolean, val result: JsonElement? = null, val code: String = "", val message: String = "") {
    fun toWire(requestId: String): String = if (ok) toolResultOk(requestId, result ?: JsonNull) else toolResultError(requestId, code, message)
}

/** Runs the tool.request calls the backend relays. One request per action; results cached briefly so repeated asks do not hit SportyBet again. */
class DeviceTools(private val sporty: SportyClient, private val now: () -> Long = System::currentTimeMillis, private val ttlMs: Long = 3 * 60_000) {
    private class Hit(val at: Long, val value: JsonElement)
    private val cache = HashMap<String, Hit>()

    private fun cached(key: String): JsonElement? = cache[key]?.takeIf { now() - it.at < ttlMs }?.value
    private fun keep(key: String, v: JsonElement): JsonElement { if (cache.size > 32) cache.clear(); cache[key] = Hit(now(), v); return v }

    suspend fun handle(name: String, args: JsonObject): DeviceReply = try {
        when (name) {
            "load_code" -> {
                val code = (args["code"] as? JsonPrimitive)?.contentOrNull?.trim()?.uppercase() ?: throw DeviceException("invalid_code", "No code was given.")
                DeviceReply(true, cached("load:$code") ?: keep("load:$code", sporty.load(code)))
            }
            "build_code" -> {
                val keys = (args["selections"] as? JsonArray)?.mapNotNull { it as? JsonObject } ?: emptyList()
                val key = "build:" + keys.joinToString("|") { k -> listOf("eventId", "marketId", "specifier", "outcomeId").joinToString(":") { (k[it] as? JsonPrimitive)?.contentOrNull ?: "" } }
                DeviceReply(true, cached(key) ?: keep(key, sporty.build(keys)))
            }
            "list_games" -> {
                val league = (args["league"] as? JsonPrimitive)?.contentOrNull; val date = (args["date"] as? JsonPrimitive)?.contentOrNull
                val key = "games:$league:$date"
                DeviceReply(true, cached(key) ?: keep(key, sporty.listGames(league, date)))
            }
            else -> DeviceReply(false, code = "not_available", message = "This tool is not available on the phone.")
        }
    } catch (e: DeviceException) {
        DeviceReply(false, code = e.code, message = e.message ?: "")
    } catch (e: Exception) {
        DeviceReply(false, code = "internal", message = "The phone could not complete this step.")
    }
}
