package com.motionsalt.slipassistant.chat

import com.motionsalt.slipassistant.core.Block
import com.motionsalt.slipassistant.core.Event
import kotlinx.serialization.json.JsonObject

enum class Role { USER, ASSISTANT }
enum class ChipState { RUNNING, OK, FAILED }
data class Chip(val id: String, val label: String, val state: ChipState)
data class ChatItem(
    val id: String, val role: Role, val text: String = "", val blocks: List<Block> = emptyList(), val rawBlocks: List<JsonObject> = emptyList(),
    val chips: List<Chip> = emptyList(), val done: Boolean = true, val error: String? = null,
)
data class SetupView(val steps: List<com.motionsalt.slipassistant.core.Step> = emptyList(), val progress: Double = 0.0, val ready: Boolean = false,
                     val message: String? = null, val model: String? = null, val sessionStartedMs: Long? = null)
data class ChatState(
    val items: List<ChatItem> = emptyList(), val activeId: String? = null,
    val setup: SetupView = SetupView(), val workingSlip: JsonObject? = null, val sessionEnded: Boolean = false,
) { val busy: Boolean get() = activeId != null }

fun assistantId(sendId: String) = "a-$sendId"

fun ChatState.withUser(id: String, text: String): ChatState =
    copy(items = items + ChatItem(id, Role.USER, text) + ChatItem(assistantId(id), Role.ASSISTANT, done = false), activeId = assistantId(id))

private fun ChatState.updateActive(create: Boolean = true, f: (ChatItem) -> ChatItem): ChatState {
    val id = activeId
    if (id != null && items.any { it.id == id }) return copy(items = items.map { if (it.id == id) f(it) else it })
    if (!create) return this
    val newId = "a-auto-${items.size}"
    return copy(items = items + f(ChatItem(newId, Role.ASSISTANT, done = false)), activeId = newId)
}

/** Pure reducer. Tolerates out-of-order events: unknown ids create or are ignored, never crash. */
fun ChatState.reduce(e: Event): ChatState = when (e) {
    is Event.Status -> copy(setup = SetupView(e.steps, e.progress, e.ready, e.message, e.model, e.sessionStartedMs))
    is Event.Delta -> {
        val target = assistantId(e.id)
        if (items.any { it.id == target }) copy(items = items.map { if (it.id == target) it.copy(text = it.text + e.text) else it }, activeId = activeId ?: target)
        else updateActive { it.copy(text = it.text + e.text) }
    }
    is Event.End -> {
        val target = assistantId(e.id)
        val hit = items.any { it.id == target }
        val closeId = if (hit) target else activeId
        copy(items = items.map { if (it.id == closeId) it.copy(done = true, chips = it.chips.map { c -> if (c.state == ChipState.RUNNING) c.copy(state = ChipState.FAILED) else c }) else it },
            activeId = if (closeId == activeId) null else activeId)
    }
    is Event.ToolStart -> updateActive { it.copy(chips = it.chips + Chip(e.id, e.label, ChipState.RUNNING)) }
    is Event.ToolEnd -> updateActive(create = false) { it.copy(chips = it.chips.map { c -> if (c.id == e.id) c.copy(state = if (e.ok) ChipState.OK else ChipState.FAILED) else c }) }
    is Event.UiBlock -> updateActive { it.copy(blocks = it.blocks + e.block, rawBlocks = it.rawBlocks + e.raw) }
    is Event.SlipState -> copy(workingSlip = e.slip)
    is Event.Error -> when (e.code) {
        "session_ended" -> copy(sessionEnded = true)
        else -> updateActive(create = activeId == null) { it.copy(error = e.message) }
    }
    is Event.ToolRequest, Event.Pong, is Event.Unknown -> this
}

fun ChatState.cancelled(): ChatState = copy(items = items.map { if (it.id == activeId) it.copy(done = true) else it }, activeId = null)
