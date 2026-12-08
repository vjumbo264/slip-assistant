package com.motionsalt.slipassistant.core

import kotlinx.serialization.json.*

val AppJson = Json { ignoreUnknownKeys = true; isLenient = true; encodeDefaults = true; explicitNulls = false }

const val PROTOCOL_VERSION = 1

data class Step(val id: String, val label: String, val state: String)

sealed interface Event {
    data class Status(val steps: List<Step>, val progress: Double, val ready: Boolean, val model: String?, val gpu: String?, val sessionStartedMs: Long?, val message: String?) : Event
    data class Delta(val id: String, val text: String) : Event
    data class End(val id: String) : Event
    data class ToolStart(val id: String, val name: String, val label: String) : Event
    data class ToolEnd(val id: String, val name: String, val ok: Boolean) : Event
    data class ToolRequest(val requestId: String, val name: String, val args: JsonObject, val timeoutS: Int) : Event
    data class UiBlock(val id: String, val block: Block, val raw: JsonObject) : Event
    data class SlipState(val slip: JsonObject?) : Event
    data class Error(val code: String, val message: String) : Event
    data object Pong : Event
    data class Unknown(val type: String) : Event
}

internal fun JsonObject.str(k: String): String? = (this[k] as? JsonPrimitive)?.contentOrNull
internal fun JsonObject.dbl(k: String): Double? = (this[k] as? JsonPrimitive)?.doubleOrNull
internal fun JsonObject.lng(k: String): Long? = (this[k] as? JsonPrimitive)?.longOrNull
internal fun JsonObject.int(k: String): Int? = (this[k] as? JsonPrimitive)?.intOrNull
internal fun JsonObject.bool(k: String): Boolean? = (this[k] as? JsonPrimitive)?.booleanOrNull
internal fun JsonObject.arr(k: String): JsonArray? = this[k] as? JsonArray
internal fun JsonObject.obj(k: String): JsonObject? = this[k] as? JsonObject

/** Returns null for anything that is not a JSON object with a type. Unknown types become Event.Unknown. Never throws. */
fun parseEvent(text: String): Event? {
    val o = try { AppJson.parseToJsonElement(text) as? JsonObject } catch (e: Exception) { null } ?: return null
    val type = o.str("type") ?: return null
    return try {
        when (type) {
            "status" -> Event.Status(
                steps = o.arr("steps")?.mapNotNull { (it as? JsonObject)?.let { s -> Step(s.str("id") ?: return@let null, s.str("label") ?: "", s.str("state") ?: "pending") } } ?: emptyList(),
                progress = (o.dbl("progress") ?: 0.0).coerceIn(0.0, 1.0), ready = o.bool("ready") ?: false, model = o.str("model"), gpu = o.str("gpu"),
                sessionStartedMs = o.lng("session_started_ms"), message = o.str("message"))
            "message.delta" -> Event.Delta(o.str("id") ?: return null, o.str("text") ?: return null)
            "message.end" -> Event.End(o.str("id") ?: "")
            "tool.start" -> Event.ToolStart(o.str("id") ?: return null, o.str("name") ?: return null, o.str("label") ?: "Working")
            "tool.end" -> Event.ToolEnd(o.str("id") ?: return null, o.str("name") ?: "", o.bool("ok") ?: true)
            "tool.request" -> Event.ToolRequest(o.str("request_id") ?: return null, o.str("name") ?: return null, o.obj("args") ?: JsonObject(emptyMap()), (o.int("timeout_s") ?: 30).coerceIn(1, 120))
            "ui.block" -> { val raw = o.obj("block") ?: return null; Event.UiBlock(o.str("id") ?: "", parseBlock(raw), raw) }
            "slip.state" -> Event.SlipState(o.obj("slip"))
            "error" -> Event.Error(o.str("code") ?: "error", o.str("message") ?: "Something went wrong.")
            "pong" -> Event.Pong
            else -> Event.Unknown(type)
        }
    } catch (e: Exception) { null }
}

// ---- outgoing ----------------------------------------------------------
private fun msg(type: String, build: JsonObjectBuilder.() -> Unit = {}): String =
    buildJsonObject { put("v", PROTOCOL_VERSION); put("type", type); build() }.toString()

data class HistoryTurn(val role: String, val text: String)

fun chatSend(id: String, text: String, history: List<HistoryTurn>, workingSlip: JsonObject?, action: String? = null): String = msg("chat.send") {
    put("id", id); put("text", text)
    put("history", buildJsonArray { history.takeLast(20).forEach { add(buildJsonObject { put("role", it.role); put("text", it.text.take(4000)) }) } })
    if (workingSlip != null) put("working_slip", workingSlip)
    if (action != null) put("action", buildJsonObject { put("name", action) })
}
fun toolResultOk(requestId: String, result: JsonElement): String = msg("tool.result") { put("request_id", requestId); put("ok", true); put("result", result) }
fun toolResultError(requestId: String, code: String, message: String): String = msg("tool.result") {
    put("request_id", requestId); put("ok", false); put("error", buildJsonObject { put("code", code); put("message", message) })
}
fun pingMessage() = msg("ping")
fun chatNewMessage() = msg("chat.new")
fun chatCancelMessage(id: String) = msg("chat.cancel") { put("id", id) }
fun disconnectMessage() = msg("session.disconnect")
