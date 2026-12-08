package com.motionsalt.slipassistant.chat

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.motionsalt.slipassistant.SlipApp
import com.motionsalt.slipassistant.core.*
import com.motionsalt.slipassistant.data.MessageEntity
import com.motionsalt.slipassistant.device.DeviceTools
import com.motionsalt.slipassistant.device.SportyClient
import com.motionsalt.slipassistant.net.ConnState
import com.motionsalt.slipassistant.net.SessionClient
import com.motionsalt.slipassistant.service.SessionBus
import com.motionsalt.slipassistant.service.SessionService
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import kotlinx.serialization.json.*
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.UUID

enum class Screen { ONBOARDING, START, SETUP, CHAT, HOWTO, ABOUT, SETTINGS }

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val slip = app as SlipApp
    private val prefs = slip.prefs
    private val dao = slip.db.dao()
    private val client = SessionClient(scope = viewModelScope)
    private val tools = DeviceTools(SportyClient())
    private val http = OkHttpClient()
    private var target: ConnectTarget? = null

    private val _chat = MutableStateFlow(ChatState(workingSlip = prefs.workingSlip?.let { runCatching { AppJson.parseToJsonElement(it) as? JsonObject }.getOrNull() }))
    val chat: StateFlow<ChatState> = _chat
    val conn: StateFlow<ConnState> = client.state
    private val _screen = MutableStateFlow(if (prefs.onboarded) Screen.START else Screen.ONBOARDING)
    val screen: StateFlow<Screen> = _screen
    private val _overlayBack = MutableStateFlow<Screen?>(null)
    private val _now = MutableStateFlow(System.currentTimeMillis())
    val now: StateFlow<Long> = _now
    private val _banner = MutableStateFlow<String?>(null)
    val banner: StateFlow<String?> = _banner
    private val _linkError = MutableStateFlow<String?>(null)
    val linkError: StateFlow<String?> = _linkError
    private val _theme = MutableStateFlow(prefs.theme)
    val theme: StateFlow<String> = _theme
    private var warned = 0
    private var serviceOn = false

    init {
        viewModelScope.launch {
            val saved = dao.all().map { e ->
                val raws = runCatching { (AppJson.parseToJsonElement(e.blocksJson) as JsonArray).map { it as JsonObject } }.getOrDefault(emptyList())
                ChatItem(e.id, if (e.role == "user") Role.USER else Role.ASSISTANT, e.text, raws.map(::parseBlock), raws)
            }
            _chat.update { it.copy(items = saved + it.items) }
        }
        viewModelScope.launch { client.events.collect(::onEvent) }
        viewModelScope.launch {
            client.state.collect { st ->
                if (st is ConnState.Ended) { _chat.update { it.copy(sessionEnded = true, activeId = null) }; stopService() }
            }
        }
        viewModelScope.launch { while (true) { delay(30_000); _now.value = System.currentTimeMillis(); checkWarnings() } }
        SessionBus.onDisconnect = { disconnect() }
    }

    // ---- navigation ----
    fun go(s: Screen) { if (s in listOf(Screen.HOWTO, Screen.ABOUT, Screen.SETTINGS)) _overlayBack.value = _screen.value; _screen.value = s }
    fun back() { _screen.value = _overlayBack.value ?: Screen.START; _overlayBack.value = null }
    fun finishOnboarding() { prefs.onboarded = true; _screen.value = Screen.START }
    fun setTheme(t: String) { prefs.theme = t; _theme.value = t }
    fun openChat() { _screen.value = Screen.CHAT }

    // ---- connecting ----
    fun handleLink(raw: String?) {
        when (val r = parseConnectLink(raw)) {
            is LinkResult.Ok -> { _linkError.value = null; connect(r.target) }
            is LinkResult.Bad -> _linkError.value = r.reason
        }
    }
    fun clearLinkError() { _linkError.value = null }

    private fun connect(t: ConnectTarget) {
        target = t; prefs.lastUrl = t.baseUrl; prefs.lastToken = t.token
        warned = 0; _banner.value = SessionClock.CONNECT_NOTICE
        _chat.update { it.copy(sessionEnded = false, setup = SetupView()) }
        client.connect(t.baseUrl, t.token)
        _screen.value = Screen.SETUP
    }

    private fun onEvent(e: Event) {
        when (e) {
            is Event.ToolRequest -> viewModelScope.launch {
                val reply = withTimeoutOrNull(e.timeoutS * 1000L) { tools.handle(e.name, e.args) }
                    ?: com.motionsalt.slipassistant.device.DeviceReply(false, code = "unreachable", message = "Timed out.")
                client.send(reply.toWire(e.requestId))
            }
            is Event.Status -> {
                _chat.update { it.reduce(e) }
                if (e.ready && _screen.value == Screen.SETUP) { _screen.value = Screen.CHAT; startService(e.sessionStartedMs) }
            }
            else -> {
                _chat.update { it.reduce(e) }
                if (e is Event.SlipState) prefs.workingSlip = e.slip?.toString()
                if (e is Event.End) persist()
                if (e is Event.Error && e.code == "session_ended") stopService()
            }
        }
    }

    private fun startService(startedMs: Long?) { if (!serviceOn) { serviceOn = true; SessionService.start(getApplication(), startedMs ?: System.currentTimeMillis()) } }
    private fun stopService() { if (serviceOn) { serviceOn = false; SessionService.stop(getApplication()) } }

    private fun checkWarnings() {
        val started = _chat.value.setup.sessionStartedMs ?: return
        if (client.state.value !is ConnState.Connected) return
        val level = SessionClock.warningLevel(SessionClock.elapsed(started, _now.value))
        if (level > warned) { warned = level; _banner.value = SessionClock.warningText(level) }
    }
    fun dismissBanner() { _banner.value = null }

    // ---- chat ----
    fun send(text: String) {
        val t = text.trim()
        if (t.isEmpty() || _chat.value.busy) return
        val id = UUID.randomUUID().toString().take(12)
        val history = _chat.value.items.filter { it.done && (it.text.isNotBlank()) }.map { HistoryTurn(if (it.role == Role.USER) "user" else "assistant", it.text) }
        _chat.update { it.withUser(id, t) }
        if (!client.send(chatSend(id, t, history, _chat.value.workingSlip))) {
            _chat.update { it.reduce(Event.Error("send_failed", "Could not send. Check the connection and try again.")).reduce(Event.End(id)) }
        }
        persist()
    }
    fun cancel() { val id = _chat.value.activeId?.removePrefix("a-") ?: return; client.send(chatCancelMessage(id)); _chat.update { it.cancelled() } }
    fun retry() {
        val last = _chat.value.items.lastOrNull { it.role == Role.USER } ?: return
        _chat.update { s -> s.copy(items = s.items.dropLastWhile { it.role == Role.ASSISTANT && it.error != null }.dropLast(1)) }
        send(last.text)
    }
    fun newChat() {
        client.send(chatNewMessage())
        _chat.update { it.copy(items = emptyList(), activeId = null, workingSlip = null) }
        prefs.workingSlip = null
        viewModelScope.launch { dao.clear() }
    }

    private fun persist() {
        val items = _chat.value.items
        val rows = items.mapIndexedNotNull { i, it ->
            if (!it.done && it.role == Role.ASSISTANT) null
            else MessageEntity(it.id, i.toLong(), if (it.role == Role.USER) "user" else "assistant", it.text, JsonArray(it.rawBlocks).toString())
        }
        viewModelScope.launch { dao.upsert(rows) }
    }

    // ---- ending ----
    fun disconnect() {
        client.send(disconnectMessage())
        target?.let { t -> viewModelScope.launch(Dispatchers.IO) {
            runCatching { http.newCall(Request.Builder().url(t.baseUrl + "/disconnect").header("Authorization", "Bearer ${t.token}").post("".toRequestBody()).build()).execute().close() }
        } }
        client.close()
        prefs.clearSession(); target = null
        stopService()
        _chat.update { it.copy(sessionEnded = true, activeId = null, setup = SetupView()) }
        _screen.value = Screen.START
    }
    /** After a drop: back to the start screen, history kept. */
    fun reconnectFromStart() { client.close(); _screen.value = Screen.START }

    override fun onCleared() { SessionBus.onDisconnect = null; client.close(silent = true); super.onCleared() }
}
