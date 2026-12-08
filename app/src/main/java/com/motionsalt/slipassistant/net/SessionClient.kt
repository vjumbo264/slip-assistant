package com.motionsalt.slipassistant.net

import com.motionsalt.slipassistant.core.Event
import com.motionsalt.slipassistant.core.parseEvent
import com.motionsalt.slipassistant.core.pingMessage
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import okhttp3.*
import java.util.concurrent.TimeUnit

sealed interface ConnState {
    data object Idle : ConnState
    data object Connecting : ConnState
    data object Connected : ConnState
    data class Reconnecting(val attempt: Int) : ConnState
    data class Ended(val reason: String) : ConnState
}

/** WebSocket to the Colab backend through the tunnel. Detects drops, retries with backoff, then reports Ended. */
class SessionClient(
    private val http: OkHttpClient = OkHttpClient.Builder().readTimeout(0, TimeUnit.MILLISECONDS).connectTimeout(15, TimeUnit.SECONDS).build(),
    private val scope: CoroutineScope,
    private val backoffMs: (Int) -> Long = { minOf(2000L shl (it - 1), 15000L) },
    private val maxAttempts: Int = 6,
    private val pingEveryMs: Long = 25_000,
    private val pongWaitMs: Long = 20_000,
) {
    private val _state = MutableStateFlow<ConnState>(ConnState.Idle)
    val state: StateFlow<ConnState> = _state
    private val _events = MutableSharedFlow<Event>(extraBufferCapacity = 256)
    val events: SharedFlow<Event> = _events

    private var socket: WebSocket? = null
    private var job: Job? = null
    private var gotPong = CompletableDeferred<Unit>()
    @Volatile private var closedByUser = false

    fun connect(baseUrl: String, token: String) {
        close(silent = true)
        closedByUser = false
        _state.value = ConnState.Connecting
        job = scope.launch { loop(baseUrl, token) }
    }

    private suspend fun loop(baseUrl: String, token: String) {
        var attempt = 0
        while (scope.isActive && !closedByUser) {
            val ok = runOnce(baseUrl, token)
            if (closedByUser) return
            if (ok) attempt = 0
            attempt++
            if (attempt > maxAttempts || !tunnelAlive(baseUrl)) {
                _state.value = ConnState.Ended("The AI session ended or the connection was lost.")
                return
            }
            _state.value = ConnState.Reconnecting(attempt)
            delay(backoffMs(attempt))
        }
    }

    /** Returns true if the socket opened at least once. Suspends until the socket closes. */
    private suspend fun runOnce(baseUrl: String, token: String): Boolean {
        val closed = CompletableDeferred<Unit>()
        var opened = false
        val wsUrl = baseUrl.replaceFirst("https://", "wss://").replaceFirst("http://", "ws://").trimEnd('/') + "/ws"
        val req = Request.Builder().url(wsUrl).header("Authorization", "Bearer $token").build()
        val ws = http.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) { opened = true; _state.value = ConnState.Connected }
            override fun onMessage(webSocket: WebSocket, text: String) {
                val ev = parseEvent(text) ?: return
                if (ev is Event.Pong) gotPong.complete(Unit)
                _events.tryEmit(ev)
            }
            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) { webSocket.close(code, reason); closed.complete(Unit) }
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) { closed.complete(Unit) }
            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) { closed.complete(Unit) }
        })
        socket = ws
        val pinger = scope.launch {
            while (isActive) {
                delay(pingEveryMs)
                gotPong = CompletableDeferred()
                ws.send(pingMessage())
                if (withTimeoutOrNull(pongWaitMs) { gotPong.await() } == null) { ws.cancel(); closed.complete(Unit) }
            }
        }
        try { closed.await() } finally { pinger.cancel(); socket = null }
        return opened
    }

    private suspend fun tunnelAlive(baseUrl: String): Boolean = withContext(Dispatchers.IO) {
        repeat(2) {
            try {
                http.newCall(Request.Builder().url(baseUrl.trimEnd('/') + "/health").build()).execute().use { if (it.code == 200) return@withContext true }
            } catch (e: Exception) { /* try again */ }
            delay(1500)
        }
        false
    }

    fun send(text: String): Boolean = socket?.send(text) ?: false

    fun close(silent: Boolean = false) {
        closedByUser = true
        socket?.close(1000, "bye"); socket = null
        job?.cancel(); job = null
        if (!silent) _state.value = ConnState.Idle
    }
}
