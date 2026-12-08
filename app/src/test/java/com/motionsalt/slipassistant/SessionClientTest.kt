package com.motionsalt.slipassistant

import com.motionsalt.slipassistant.core.Event
import com.motionsalt.slipassistant.net.ConnState
import com.motionsalt.slipassistant.net.SessionClient
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.first
import okhttp3.mockwebserver.*
import okio.ByteString
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test

class SessionClientTest {
    private lateinit var server: MockWebServer
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    @Before fun up() { server = MockWebServer(); server.start() }
    @After fun down() { scope.cancel(); runCatching { server.shutdown() } }
    private fun base() = server.url("/").toString().replaceFirst("http://", "https://").trimEnd('/')

    @Test fun connectsReceivesEventsSendsAuthAndCloses() = runBlocking {
        val received = CompletableDeferred<String>()
        server.enqueue(MockResponse().withWebSocketUpgrade(object : okhttp3.WebSocketListener() {
            override fun onOpen(webSocket: okhttp3.WebSocket, response: okhttp3.Response) {
                webSocket.send("""{"v":1,"type":"status","steps":[],"progress":0.5,"ready":false}""")
                webSocket.send("garbage")
                webSocket.send("""{"v":1,"type":"message.delta","id":"m","text":"hi"}""")
            }
            override fun onMessage(webSocket: okhttp3.WebSocket, text: String) { received.complete(text) }
        }))
        val client = SessionClient(scope = scope, http = okhttp3.OkHttpClient())
        // MockWebServer is plain http: connect through http base so the upgrade works
        val seen = java.util.concurrent.CopyOnWriteArrayList<Event>()
        val collector = scope.launch(start = CoroutineStart.UNDISPATCHED) { client.events.collect { seen.add(it) } }
        client.connect(server.url("/").toString().trimEnd('/'), "tok")
        withTimeout(5000) { while (seen.none { it is Event.Delta }) delay(20) }
        assertEquals(0.5, (seen.first { it is Event.Status } as Event.Status).progress, 0.0)
        assertEquals("hi", (seen.first { it is Event.Delta } as Event.Delta).text)
        assertEquals(2, seen.size) // the garbage frame was ignored
        collector.cancel()
        assertEquals(ConnState.Connected, client.state.value)
        assertTrue(client.send("""{"v":1,"type":"ping"}"""))
        assertEquals("""{"v":1,"type":"ping"}""", withTimeout(5000) { received.await() })
        assertEquals("Bearer tok", server.takeRequest().getHeader("Authorization"))
        client.close(); assertEquals(ConnState.Idle, client.state.value)
    }

    @Test fun dropThenDeadTunnelEndsSession() = runBlocking {
        server.enqueue(MockResponse().withWebSocketUpgrade(object : okhttp3.WebSocketListener() {
            override fun onOpen(webSocket: okhttp3.WebSocket, response: okhttp3.Response) { webSocket.close(1001, "going away") }
        }))
        server.enqueue(MockResponse().setResponseCode(404)); server.enqueue(MockResponse().setResponseCode(404)); server.enqueue(MockResponse().setResponseCode(404))
        val client = SessionClient(scope = scope, http = okhttp3.OkHttpClient(), backoffMs = { 10 }, maxAttempts = 3)
        client.connect(server.url("/").toString().trimEnd('/'), "tok")
        val ended = withTimeout(15000) { var s: ConnState; do { delay(50); s = client.state.value } while (s !is ConnState.Ended); s }
        assertTrue((ended as ConnState.Ended).reason.isNotBlank())
    }

    @Test fun sendWhenNotConnectedReturnsFalse() { assertFalse(SessionClient(scope = scope).send("x")) }
}
