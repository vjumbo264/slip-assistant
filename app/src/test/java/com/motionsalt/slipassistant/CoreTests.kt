package com.motionsalt.slipassistant

import com.motionsalt.slipassistant.chat.*
import com.motionsalt.slipassistant.core.*
import org.junit.Assert.*
import org.junit.Test

class DeepLinkTest {
    private val tok = "abcDEF123_-abcDEF123"
    private fun ok(raw: String) = (parseConnectLink(raw) as LinkResult.Ok).target
    private fun bad(raw: String?) = (parseConnectLink(raw) as LinkResult.Bad).reason

    @Test fun validLink() {
        val t = ok("slipassistant://connect?u=https%3A%2F%2Fcalm-fox-12.trycloudflare.com&t=$tok")
        assertEquals("https://calm-fox-12.trycloudflare.com", t.baseUrl); assertEquals(tok, t.token)
    }
    @Test fun pastedInsideOtherText() = assertEquals(tok, ok("Here: slipassistant://connect?u=https%3A%2F%2Fa-b.trycloudflare.com&t=$tok thanks").token)
    @Test fun rejectsEmptyAndForeign() { bad(null); bad("  "); bad("https://example.com"); bad("slipassistant://other?u=x") }
    @Test fun rejectsMissingParts() { bad("slipassistant://connect?t=$tok"); bad("slipassistant://connect?u=https%3A%2F%2Fa.trycloudflare.com") }
    @Test fun rejectsBadToken() { bad("slipassistant://connect?u=https%3A%2F%2Fa.trycloudflare.com&t=short"); bad("slipassistant://connect?u=https%3A%2F%2Fa.trycloudflare.com&t=${"x".repeat(200)}") }
    @Test fun rejectsInsecureAndUntrustedHosts() {
        bad("slipassistant://connect?u=http%3A%2F%2Fa.trycloudflare.com&t=$tok")
        bad("slipassistant://connect?u=https%3A%2F%2Fevil.example.com&t=$tok")
        bad("slipassistant://connect?u=https%3A%2F%2Ftrycloudflare.com.evil.com&t=$tok")
        bad("slipassistant://connect?u=https%3A%2F%2Fa.trycloudflare.com%3A8080&t=$tok")
    }
}

class SessionClockTest {
    @Test fun thresholds() {
        assertEquals(0, SessionClock.warningLevel(7 * HOUR_MS + 59 * 60_000))
        assertEquals(1, SessionClock.warningLevel(8 * HOUR_MS)); assertEquals(1, SessionClock.warningLevel(9 * HOUR_MS))
        assertEquals(2, SessionClock.warningLevel(10 * HOUR_MS)); assertEquals(2, SessionClock.warningLevel(13 * HOUR_MS))
    }
    @Test fun formatAndElapsed() {
        assertEquals("5 min", SessionClock.format(5 * 60_000)); assertEquals("2 h 5 min", SessionClock.format(125 * 60_000L))
        assertEquals(0, SessionClock.elapsed(1000, 500)); assertEquals(500, SessionClock.elapsed(500, 1000))
    }
    @Test fun textsMentionSessionLimits() {
        assertNull(SessionClock.warningText(0)); assertNotNull(SessionClock.warningText(1)); assertNotNull(SessionClock.warningText(2))
        assertTrue(SessionClock.CONNECT_NOTICE.contains("12 hours") && SessionClock.CONNECT_NOTICE.contains("Disconnect") && SessionClock.CONNECT_NOTICE.contains("30 minutes"))
    }
}

class ChatReducerTest {
    private fun run(vararg lines: String, from: ChatState = ChatState()): ChatState = lines.fold(from) { s, l -> parseEvent(l)?.let { s.reduce(it) } ?: s }
    private val started = ChatState().withUser("m1", "check ABC123")

    @Test fun normalStream() {
        val s = run("""{"v":1,"type":"tool.start","id":"t1","name":"load_code","label":"Loading your code"}""", """{"v":1,"type":"tool.end","id":"t1","name":"load_code","ok":true}""",
            """{"v":1,"type":"message.delta","id":"m1","text":"Hello "}""", """{"v":1,"type":"message.delta","id":"m1","text":"there."}""",
            """{"v":1,"type":"ui.block","id":"b","block":{"type":"warning","text":"Careful"}}""", """{"v":1,"type":"message.end","id":"m1"}""", from = started)
        val a = s.items.last()
        assertEquals("Hello there.", a.text); assertTrue(a.done); assertFalse(s.busy)
        assertEquals(listOf(ChipState.OK), a.chips.map { it.state }); assertEquals("Loading your code", a.chips[0].label)
        assertTrue(a.blocks.single() is Block.Warning)
    }
    @Test fun malformedEventsAreIgnored() {
        val s = run("not json", "[]", """{"type":42}""", """{"v":1,"type":"message.delta"}""", """{"v":1,"type":"tool.request","name":"load_code"}""", "", from = started)
        assertEquals(started, s)
    }
    @Test fun unknownTypesAndFieldsTolerated() {
        val s = run("""{"v":1,"type":"future.event","x":1}""", """{"v":1,"type":"message.delta","id":"m1","text":"hi","extra":true}""", from = started)
        assertEquals("hi", s.items.last().text)
    }
    @Test fun outOfOrder_deltaWithoutSendCreatesMessage_endWithoutStartIgnored() {
        val s = run("""{"v":1,"type":"message.end","id":"zzz"}""", """{"v":1,"type":"message.delta","id":"q1","text":"late"}""")
        assertEquals(1, s.items.size); assertEquals("late", s.items[0].text)
    }
    @Test fun toolEndBeforeStartDoesNothing() {
        val s = run("""{"v":1,"type":"tool.end","id":"nope","name":"x","ok":true}""", from = started)
        assertTrue(s.items.last().chips.isEmpty())
    }
    @Test fun endClosesRunningChipsAsFailed() {
        val s = run("""{"v":1,"type":"tool.start","id":"t1","name":"load_code","label":"Loading your code"}""", """{"v":1,"type":"message.end","id":"m1"}""", from = started)
        assertEquals(ChipState.FAILED, s.items.last().chips[0].state)
    }
    @Test fun errorAttachesToActiveMessageAndSessionEndedFlags() {
        var s = run("""{"v":1,"type":"error","code":"model_failed","message":"The AI had a problem."}""", from = started)
        assertEquals("The AI had a problem.", s.items.last().error)
        s = run("""{"v":1,"type":"error","code":"session_ended","message":"x"}""", from = s)
        assertTrue(s.sessionEnded)
    }
    @Test fun statusAndSlipState() {
        val s = run("""{"v":1,"type":"status","steps":[{"id":"gpu","label":"Checking","state":"done"}],"progress":0.4,"ready":false,"session_started_ms":5}""",
            """{"v":1,"type":"slip.state","slip":{"code":"A"}}""")
        assertEquals(0.4, s.setup.progress, 0.0); assertEquals(5L, s.setup.sessionStartedMs); assertNotNull(s.workingSlip)
        assertNull(run("""{"v":1,"type":"slip.state","slip":null}""", from = s).workingSlip)
    }
    @Test fun cancelStopsBusy() { assertFalse(started.cancelled().busy) }
    @Test fun progressIsClamped() = assertEquals(1.0, (parseEvent("""{"type":"status","progress":7,"ready":true,"steps":[]}""") as Event.Status).progress, 0.0)
}
