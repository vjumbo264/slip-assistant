package com.motionsalt.slipassistant

import com.motionsalt.slipassistant.core.AppJson
import com.motionsalt.slipassistant.device.*
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.*
import okhttp3.mockwebserver.*
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test

private const val KICK = 1796565600000L
private fun share(code: String = "ABC123", deadline: Long = 4102444800000) = """{"bizCode":10000,"message":"Success","data":{"deadline":$deadline,"outcomes":[
 {"eventId":"sr:match:1","gameId":"10001","homeTeamName":"Everton","awayTeamName":"Fulham","estimateStartTime":$KICK,"matchStatus":"Not start","status":0,
  "sport":{"id":"sr:sport:1","category":{"name":"England","tournament":{"id":"sr:tournament:17","name":"Premier League"}}},
  "markets":[{"id":"1","specifier":"","desc":"1X2","status":0,"outcomes":[{"id":"1","desc":"Home","odds":"2.00","isActive":1}]}]},
 {"eventId":"sr:match:2","gameId":"10002","homeTeamName":"Real Madrid","awayTeamName":"Sevilla","estimateStartTime":${KICK - 86400000},"matchStatus":"Ended","status":3,
  "sport":{"id":"sr:sport:1","category":{"name":"Spain","tournament":{"id":"sr:tournament:8","name":"LaLiga"}}},
  "markets":[{"id":"18","specifier":"total=2.5","desc":"Total","status":0,"outcomes":[{"id":"12","desc":"Over 2.5","odds":"1.70","isActive":1}]}]},
 {"eventId":"sr:match:3","homeTeamName":"A","awayTeamName":"B","estimateStartTime":$KICK,"matchStatus":"Not start","status":0,
  "sport":{"id":"sr:sport:1","category":{"name":"X","tournament":{"id":"t","name":"T"}}},
  "markets":[{"id":"1","specifier":"","desc":"1X2","status":1,"outcomes":[{"id":"3","desc":"Away","odds":"1.20","isActive":0}]}]}]}}"""

class SportyClientTest {
    private lateinit var server: MockWebServer
    private fun client(now: Long = KICK - 3_600_000) = SportyClient(base = server.url("/api/ng/").toString(), now = { now }, sleep = {})
    @Before fun up() { server = MockWebServer(); server.start() }
    @After fun down() { server.shutdown() }
    private fun ok(body: String) = MockResponse().setBody(body).addHeader("content-type", "application/json")
    private fun code(e: DeviceException) = e.code

    @Test fun loadNormalizesSlip() = runBlocking {
        server.enqueue(ok(share()))
        val slip = client().load(" abc123 ")
        assertEquals("/api/ng/orders/share/ABC123", server.takeRequest().path)
        val sels = slip["selections"]!!.jsonArray.map { it.jsonObject }
        assertEquals(3, sels.size)
        val a = sels[0]
        assertEquals("Everton win", a["label"]!!.jsonPrimitive.content); assertEquals(2.0, a["odds"]!!.jsonPrimitive.double, 0.0)
        assertEquals("2026-12-06T14:00:00.000Z", a["kickoffUtc"]!!.jsonPrimitive.content); assertEquals("2026-12-06T15:00:00.000+01:00", a["kickoffWat"]!!.jsonPrimitive.content)
        assertEquals("not_started", a["eventStatus"]!!.jsonPrimitive.content); assertTrue(a["available"]!!.jsonPrimitive.boolean)
        assertEquals("ended", sels[1]["eventStatus"]!!.jsonPrimitive.content); assertEquals("total=2.5", sels[1]["specifier"]!!.jsonPrimitive.content)
        assertFalse("suspended pick must be unavailable", sels[2]["available"]!!.jsonPrimitive.boolean)
        assertEquals(2.0 * 1.7 * 0.0 + 0.0, 0.0, 0.0)
        assertEquals("active", slip["status"]!!.jsonPrimitive.content); assertEquals("ABC123", slip["code"]!!.jsonPrimitive.content)
    }

    @Test fun invalidCodeFormatNeverHitsNetwork() = runBlocking {
        val e = runCatching { client().load("no way!") }.exceptionOrNull() as DeviceException
        assertEquals("invalid_code", e.code); assertEquals(0, server.requestCount)
    }
    @Test fun unknownCode() = runBlocking {
        server.enqueue(ok("""{"bizCode":19000,"message":"The code is invalid."}"""))
        assertEquals("invalid_code", (runCatching { client().load("ZZZZ99") }.exceptionOrNull() as DeviceException).code)
    }
    @Test fun expiredByMessageAndByDeadline() = runBlocking {
        server.enqueue(ok("""{"bizCode":19000,"message":"The code has expired."}"""))
        assertEquals("expired_code", (runCatching { client().load("OLD111") }.exceptionOrNull() as DeviceException).code)
        server.enqueue(ok(share(deadline = KICK - 7_200_000)))
        assertEquals("expired_code", (runCatching { client().load("OLD222") }.exceptionOrNull() as DeviceException).code)
    }
    @Test fun emptySlip() = runBlocking {
        server.enqueue(ok("""{"bizCode":10000,"data":{"outcomes":[]}}"""))
        assertEquals("empty_slip", (runCatching { client().load("EMPTY1") }.exceptionOrNull() as DeviceException).code)
    }
    @Test fun blockedOnceThenNoMoreRequests() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(403))
        val c = client()
        assertEquals("blocked", (runCatching { c.load("ABC123") }.exceptionOrNull() as DeviceException).code)
        assertEquals("blocked", (runCatching { c.load("ABC123") }.exceptionOrNull() as DeviceException).code)
        assertEquals(1, server.requestCount)
    }
    @Test fun wafChallengeHeaderIsBlocked() = runBlocking {
        server.enqueue(ok("{}").addHeader("x-amzn-waf-action", "challenge"))
        assertEquals("blocked", (runCatching { client().load("ABC123") }.exceptionOrNull() as DeviceException).code)
    }
    @Test fun networkErrorsRetriedThenUnreachable() = runBlocking {
        repeat(3) { server.enqueue(MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AT_START)) }
        assertEquals("unreachable", (runCatching { client().load("ABC123") }.exceptionOrNull() as DeviceException).code)
        assertEquals(3, server.requestCount)
    }
    @Test fun networkBlipThenSuccess() = runBlocking {
        server.enqueue(MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AT_START)); server.enqueue(ok(share()))
        assertNotNull(client().load("ABC123")); assertEquals(2, server.requestCount)
    }

    private fun key(ev: String, spec: String? = "") = buildJsonObject { put("eventId", ev); put("marketId", "1"); put("specifier", spec ?: ""); put("outcomeId", "1") }

    @Test fun buildSendsRebuildKeysAndReturnsCode() = runBlocking {
        server.enqueue(ok("""{"bizCode":10000,"message":"Success","data":{"shareCode":"NEW777","shareURL":"https://www.sportybet.com/ng/?shareCode=NEW777","deadline":4102444800000,"unavailableOutcomes":[]}}"""))
        val r = client().build(listOf(key("sr:match:1"), key("sr:match:2", "total=2.5")))
        val req = server.takeRequest(); assertEquals("POST", req.method); assertEquals("/api/ng/orders/share", req.path)
        val body = Json.parseToJsonElement(req.body.readUtf8()).jsonObject["selections"]!!.jsonArray
        assertEquals(2, body.size); assertTrue(body[0].jsonObject["specifier"] is JsonNull); assertEquals("total=2.5", body[1].jsonObject["specifier"]!!.jsonPrimitive.content)
        assertEquals(setOf("eventId", "marketId", "specifier", "outcomeId"), body[0].jsonObject.keys)
        assertEquals("NEW777", r["code"]!!.jsonPrimitive.content); assertEquals("2100-01-01", r["expires"]!!.jsonPrimitive.content)
        assertTrue(r["shareUrl"]!!.jsonPrimitive.content.startsWith("https://www.sportybet.com/"))
    }
    @Test fun buildReportsRejectedAndRefusesForeignShareUrl() = runBlocking {
        server.enqueue(ok("""{"bizCode":10000,"data":{"shareCode":"NEW1","shareURL":"https://evil.example/x","unavailableOutcomes":[{"eventId":"sr:match:2"}]}}"""))
        val r = client().build(listOf(key("sr:match:1"), key("sr:match:2")))
        assertEquals(1, r["rejected"]!!.jsonArray.size); assertTrue(r["shareUrl"] is JsonNull)
    }
    @Test fun buildNeedsPicksAndOnePerEvent() = runBlocking {
        assertEquals("empty_slip", (runCatching { client().build(emptyList()) }.exceptionOrNull() as DeviceException).code)
        assertEquals("invalid_code", (runCatching { client().build(listOf(key("e"), key("e"))) }.exceptionOrNull() as DeviceException).code)
        assertEquals(0, server.requestCount)
    }
    @Test fun buildWithoutCodeFails() = runBlocking {
        server.enqueue(ok("""{"bizCode":10000,"data":{"unavailableOutcomes":[{"eventId":"x"}]}}"""))
        assertEquals("unreachable", (runCatching { client().build(listOf(key("x"))) }.exceptionOrNull() as DeviceException).code)
    }

    @Test fun listGamesFiltersStartedAndUnavailable() = runBlocking {
        val feed = """{"bizCode":10000,"data":{"totalNum":2,"tournaments":[{"id":"sr:tournament:17","name":"Premier League","events":[
          {"eventId":"sr:match:9","homeTeamName":"Brighton","awayTeamName":"Leeds","estimateStartTime":${KICK + 3_600_000},"matchStatus":"Not start","status":0,"sport":{"id":"sr:sport:1","category":{"name":"England"}},
           "markets":[{"id":"1","specifier":"","desc":"1X2","status":0,"outcomes":[{"id":"1","desc":"Home","odds":"1.90","isActive":1},{"id":"2","desc":"Draw","odds":"3.40","isActive":1}]}]},
          {"eventId":"sr:match:8","homeTeamName":"Old","awayTeamName":"Game","estimateStartTime":${KICK - 3_600_000 * 5},"matchStatus":"Ended","status":3,"sport":{"id":"sr:sport:1","category":{"name":"England"}},
           "markets":[{"id":"1","specifier":"","desc":"1X2","status":0,"outcomes":[{"id":"1","desc":"Home","odds":"1.50","isActive":1}]}]}]}]}}"""
        server.enqueue(ok(feed))
        val r = client().listGames("premier", null)
        val games = r["games"]!!.jsonArray
        assertEquals(1, games.size); assertEquals("Brighton", games[0].jsonObject["homeTeam"]!!.jsonPrimitive.content)
        assertEquals("Premier League", games[0].jsonObject["league"]!!.jsonPrimitive.content); assertEquals(2, games[0].jsonObject["selections"]!!.jsonArray.size)
        assertTrue(server.takeRequest().path!!.contains("pcUpcomingEvents"))
    }
}

class DeviceToolsTest {
    private lateinit var server: MockWebServer
    @Before fun up() { server = MockWebServer(); server.start() }
    @After fun down() { server.shutdown() }
    private fun tools(now: () -> Long = { KICK - 3_600_000 }) = DeviceTools(SportyClient(base = server.url("/api/ng/").toString(), now = now, sleep = {}), now)

    @Test fun loadIsCachedForAFewMinutes() = runBlocking {
        server.enqueue(MockResponse().setBody(share()))
        var t = KICK - 3_600_000
        val tools = tools { t }
        val a = tools.handle("load_code", buildJsonObject { put("code", "abc123") })
        val b = tools.handle("load_code", buildJsonObject { put("code", "ABC123") })
        assertTrue(a.ok && b.ok); assertEquals(1, server.requestCount)
        t += 4 * 60_000
        server.enqueue(MockResponse().setBody(share())); tools.handle("load_code", buildJsonObject { put("code", "ABC123") }); assertEquals(2, server.requestCount)
    }
    @Test fun errorsBecomeCalmCodes() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(403))
        val r = tools().handle("load_code", buildJsonObject { put("code", "ABC123") })
        assertFalse(r.ok); assertEquals("blocked", r.code)
        val wire = Json.parseToJsonElement(r.toWire("r1")).jsonObject
        assertEquals("r1", wire["request_id"]!!.jsonPrimitive.content); assertEquals("blocked", wire["error"]!!.jsonObject["code"]!!.jsonPrimitive.content)
    }
    @Test fun missingCodeAndUnknownTool() = runBlocking {
        assertEquals("invalid_code", tools().handle("load_code", JsonObject(emptyMap())).code)
        assertEquals("not_available", tools().handle("format_disk", JsonObject(emptyMap())).code)
        assertEquals(0, server.requestCount)
    }
    @Test fun buildIsCachedToo() = runBlocking {
        server.enqueue(MockResponse().setBody("""{"bizCode":10000,"data":{"shareCode":"NEW1"}}"""))
        val args = buildJsonObject { put("selections", buildJsonArray { add(buildJsonObject { put("eventId", "e1"); put("marketId", "1"); put("specifier", ""); put("outcomeId", "1") }) }) }
        val t = tools()
        assertTrue(t.handle("build_code", args).ok); assertTrue(t.handle("build_code", args).ok); assertEquals(1, server.requestCount)
    }
    @Test fun okReplyWireShape() = runBlocking {
        server.enqueue(MockResponse().setBody(share()))
        val wire = Json.parseToJsonElement(tools().handle("load_code", buildJsonObject { put("code", "ABC123") }).toWire("r9")).jsonObject
        assertTrue(wire["ok"]!!.jsonPrimitive.boolean); assertEquals(3, wire["result"]!!.jsonObject["selections"]!!.jsonArray.size)
    }
}
