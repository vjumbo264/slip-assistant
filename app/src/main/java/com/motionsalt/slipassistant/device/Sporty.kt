package com.motionsalt.slipassistant.device

import com.motionsalt.slipassistant.core.AppJson
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.time.Instant
import java.time.ZoneOffset
import java.util.concurrent.TimeUnit

/** Failure categories the AI can explain. Codes match the protocol's tool.result error codes. */
class DeviceException(val code: String, message: String) : Exception(message)

/**
 * Anonymous public booking-code requests, exactly what the SportyBet website does for a visitor.
 * Request shape credited to sacsbrainz/betconverter (Unlicense); normalisation re-implemented from observed behaviour (see docs/DECISIONS.md).
 * No login, no credentials, no betting. If SportyBet blocks a request we stop and say so: no workarounds.
 */
class SportyClient(
    private val http: OkHttpClient = OkHttpClient.Builder().connectTimeout(10, TimeUnit.SECONDS).readTimeout(15, TimeUnit.SECONDS).callTimeout(25, TimeUnit.SECONDS).followRedirects(false).build(),
    private val base: String = "https://www.sportybet.com/api/ng/",
    private val now: () -> Long = System::currentTimeMillis,
    private val sleep: suspend (Long) -> Unit = { delay(it) },
    private val userAgent: String = "SlipAssistant/1.0 (Android)",
) {
    private var blockedUntil = 0L

    private suspend fun request(path: String, payload: JsonObject?): JsonObject {
        if (now() < blockedUntil) throw DeviceException("blocked", "SportyBet refused an earlier request, so I am not trying again for a while.")
        var attempt = 0
        while (true) {
            try {
                return withContext(Dispatchers.IO) { once(path, payload) }
            } catch (e: IOException) {
                if (++attempt > 2) throw DeviceException("unreachable", "Could not reach SportyBet.")
                sleep(600L shl (attempt - 1))
            }
        }
    }

    private fun once(path: String, payload: JsonObject?): JsonObject {
        val rb = Request.Builder().url(base + path).header("Accept", "application/json").header("User-Agent", userAgent)
        if (payload != null) rb.post(payload.toString().toRequestBody("application/json".toMediaType())) else rb.get()
        http.newCall(rb.build()).execute().use { res ->
            val challenged = res.header("x-amzn-waf-action") == "challenge" || res.header("cf-mitigated") == "challenge"
            if (res.code in listOf(202, 401, 403, 429, 451) || challenged) {
                blockedUntil = now() + 10 * 60_000
                throw DeviceException("blocked", "SportyBet refused this request.")
            }
            if (res.code >= 500) throw IOException("server ${res.code}")
            if (!res.isSuccessful) throw DeviceException("unreachable", "SportyBet returned an error (${res.code}).")
            val body = res.body?.string() ?: throw DeviceException("unreachable", "Empty answer from SportyBet.")
            val json = try { AppJson.parseToJsonElement(body) as? JsonObject } catch (e: Exception) { null }
                ?: throw DeviceException("unreachable", "SportyBet sent something unexpected.")
            val biz = (json["bizCode"] as? JsonPrimitive)?.intOrNull
            if (biz != 10000) {
                val msg = (json["message"] as? JsonPrimitive)?.contentOrNull ?: ""
                if (path.startsWith("orders/share/")) {
                    if (Regex("expir", RegexOption.IGNORE_CASE).containsMatchIn(msg)) throw DeviceException("expired_code", "This booking code has expired.")
                    if (biz == 19000) throw DeviceException("invalid_code", "SportyBet does not recognise this code.")
                }
                throw DeviceException(if (payload != null) "unreachable" else "invalid_code", "SportyBet did not accept the request.")
            }
            return json["data"] as? JsonObject ?: JsonObject(emptyMap())
        }
    }

    suspend fun load(rawCode: String): JsonObject {
        val code = rawCode.trim().uppercase()
        if (!Regex("^[A-Z0-9]{4,12}$").matches(code)) throw DeviceException("invalid_code", "That does not look like a booking code.")
        val data = request("orders/share/$code", null)
        val outcomes = data["outcomes"] as? JsonArray ?: throw DeviceException("unreachable", "SportyBet sent something unexpected.")
        val deadline = (data["deadline"] as? JsonPrimitive)?.longOrNull?.takeIf { it in 1..9_999_999_999_999 }
        if (deadline != null && deadline <= now()) throw DeviceException("expired_code", "This booking code has expired.")
        val picks = normalizeEvents(outcomes, null, now())
        if (picks.isEmpty()) throw DeviceException("empty_slip", "The code has no readable picks.")
        return slipJson(code, "active", picks, deadline)
    }

    /** keys: one pick per event, rebuild keys only. Returns {code, shareUrl, expires, rejected:[...]} */
    suspend fun build(keys: List<JsonObject>): JsonObject {
        if (keys.isEmpty()) throw DeviceException("empty_slip", "There are no picks to build a code from.")
        if (keys.map { (it["eventId"] as? JsonPrimitive)?.content }.toSet().size != keys.size) throw DeviceException("invalid_code", "Only one pick per game can go in a code.")
        val body = buildJsonObject {
            put("selections", buildJsonArray {
                keys.forEach { k ->
                    add(buildJsonObject {
                        for (f in listOf("eventId", "marketId", "outcomeId")) put(f, (k[f] as? JsonPrimitive)?.content ?: "")
                        val sp = (k["specifier"] as? JsonPrimitive)?.contentOrNull
                        if (sp.isNullOrEmpty()) put("specifier", JsonNull) else put("specifier", sp)
                    })
                }
            })
        }
        val data = request("orders/share", body)
        val rejected = (data["unavailableOutcomes"] as? JsonArray) ?: JsonArray(emptyList())
        val shareCode = (data["shareCode"] as? JsonPrimitive)?.contentOrNull
        if (shareCode.isNullOrBlank()) throw DeviceException("unreachable", if (rejected.isEmpty()) "SportyBet did not return a code." else "None of these picks could be put in a code.")
        val share = (data["shareURL"] as? JsonPrimitive)?.contentOrNull
        val deadline = (data["deadline"] as? JsonPrimitive)?.longOrNull?.takeIf { it in 1..9_999_999_999_999 }
        return buildJsonObject {
            put("code", shareCode)
            if (share != null && Regex("^https://(www\\.)?sportybet\\.com/", RegexOption.IGNORE_CASE).containsMatchIn(share)) put("shareUrl", share) else put("shareUrl", JsonNull)
            if (deadline != null) put("expires", Instant.ofEpochMilli(deadline).atOffset(ZoneOffset.ofHours(1)).toLocalDate().toString()) else put("expires", JsonNull)
            put("rejected", rejected)
        }
    }

    /** Upcoming games with 1X2 odds (public feed). Not verified live from a Nigerian connection, see docs/FINDINGS.md. */
    suspend fun listGames(league: String?, date: String?): JsonObject {
        val data = request("factsCenter/pcUpcomingEvents?sportId=sr:sport:1&marketId=1&pageSize=50&pageNum=1&option=2", null)
        val tournaments = data["tournaments"] as? JsonArray ?: throw DeviceException("unreachable", "SportyBet sent something unexpected.")
        val n = now()
        val all = tournaments.flatMap { t -> normalizeEvents((t as? JsonObject)?.get("events") as? JsonArray ?: JsonArray(emptyList()), t as? JsonObject, n) }
        val wanted = all.filter { s ->
            s.bool("available") == true && s.str("marketId") == "1" && (s.lng("kickoffMs") ?: 0) > n &&
                (league.isNullOrBlank() || s.str("league").orEmpty().contains(league, ignoreCase = true)) &&
                (date.isNullOrBlank() || s.lng("kickoffMs")?.let { Instant.ofEpochMilli(it + 3_600_000).toString().startsWith(date) } == true)
        }
        val byEvent = LinkedHashMap<String, MutableList<JsonObject>>()
        wanted.forEach { byEvent.getOrPut(it.str("eventId") ?: "") { mutableListOf() }.add(it) }
        return buildJsonObject {
            put("games", buildJsonArray {
                byEvent.entries.take(30).forEach { (id, sels) ->
                    add(buildJsonObject {
                        put("eventId", id); put("homeTeam", sels[0].str("homeTeam") ?: ""); put("awayTeam", sels[0].str("awayTeam") ?: "")
                        put("league", sels[0].str("league") ?: ""); put("kickoffWat", sels[0]["kickoffWat"] ?: JsonNull); put("selections", JsonArray(sels))
                    })
                }
            })
        }
    }
}

internal fun JsonObject.str(k: String): String? = (this[k] as? JsonPrimitive)?.contentOrNull
internal fun JsonObject.lng(k: String): Long? = (this[k] as? JsonPrimitive)?.longOrNull
internal fun JsonObject.bool(k: String): Boolean? = (this[k] as? JsonPrimitive)?.booleanOrNull

private fun txt(v: JsonElement?): String = (v as? JsonPrimitive)?.takeIf { !it.isString || true }?.contentOrNull ?: ""
private fun rec(v: JsonElement?): JsonObject = v as? JsonObject ?: JsonObject(emptyMap())
private fun lst(v: JsonElement?): JsonArray = v as? JsonArray ?: JsonArray(emptyList())

fun watIso(ms: Long): String = Instant.ofEpochMilli(ms).atOffset(ZoneOffset.ofHours(1)).toLocalDateTime().toString().let { if (it.length == 16) "$it:00" else it } + ".000+01:00"
fun utcIso(ms: Long): String = Instant.ofEpochMilli(ms).toString().let { if (it.length == 20) it.dropLast(1) + ".000Z" else it }

fun normalizeEvents(events: JsonArray, tournament: JsonObject?, nowMs: Long = System.currentTimeMillis()): List<JsonObject> {
    val out = ArrayList<JsonObject>()
    for (raw in events) {
        val e = rec(raw); val sport = rec(e["sport"]); val cat = rec(sport["category"]); val t = rec(cat["tournament"]).takeIf { it.isNotEmpty() } ?: rec(tournament)
        val ms = (e["estimateStartTime"] as? JsonPrimitive)?.longOrNull?.takeIf { it in 1..9_999_999_999_999 }
        val matchStatus = txt(e["matchStatus"]).ifEmpty { null }
        val ls = matchStatus?.lowercase() ?: ""
        val status = when {
            Regex("finished|ended|full time|cancelled|abandoned|closed").containsMatchIn(ls) -> "ended"
            Regex("half|live|in progress").containsMatchIn(ls) -> "live"
            Regex("not start|prematch").containsMatchIn(ls) || (e["status"] as? JsonPrimitive)?.intOrNull == 0 -> "not_started"
            else -> "unknown"
        }
        for (mRaw in lst(e["markets"])) {
            val m = rec(mRaw)
            for (oRaw in lst(m["outcomes"])) {
                val o = rec(oRaw)
                val eventId = txt(e["eventId"]); val marketId = txt(m["id"]); val outcomeId = txt(o["id"])
                if (eventId.isEmpty() || marketId.isEmpty() || outcomeId.isEmpty()) continue
                val odds = (o["odds"] as? JsonPrimitive)?.doubleOrNull ?: 0.0
                val price = if (odds > 1) odds else 0.0
                val home = txt(e["homeTeamName"]); val away = txt(e["awayTeamName"]); val pick = txt(o["desc"])
                val active = (o["isActive"] as? JsonPrimitive).let { it?.booleanOrNull == true || it?.intOrNull == 1 }
                val banned = (e["banned"] as? JsonPrimitive).let { it?.booleanOrNull == true || it?.intOrNull == 1 }
                val available = price > 0 && (m["status"] as? JsonPrimitive)?.intOrNull == 0 && active && !banned
                out.add(buildJsonObject {
                    put("eventId", eventId); put("marketId", marketId); put("specifier", txt(m["specifier"])); put("outcomeId", outcomeId)
                    txt(sport["id"]).takeIf { it.isNotEmpty() }?.let { put("sportId", it) }
                    put("gameId", txt(e["gameId"]).ifEmpty { null }?.let { JsonPrimitive(it) } ?: JsonNull)
                    put("homeTeam", home); put("awayTeam", away); put("league", txt(t["name"]))
                    put("leagueId", txt(t["id"]).ifEmpty { null }?.let { JsonPrimitive(it) } ?: JsonNull)
                    put("country", txt(cat["name"]))
                    if (ms != null) { put("kickoffMs", ms); put("kickoffUtc", utcIso(ms)); put("kickoffWat", watIso(ms)) } else { put("kickoffMs", JsonNull); put("kickoffUtc", JsonNull); put("kickoffWat", JsonNull) }
                    put("marketName", txt(m["desc"]).ifEmpty { txt(m["name"]) }); put("pick", pick)
                    put("label", if (marketId == "1" && pick == "Home") "$home win" else if (marketId == "1" && pick == "Away") "$away win" else pick)
                    put("odds", price); put("eventStatus", status); put("matchStatus", matchStatus?.let { JsonPrimitive(it) } ?: JsonNull); put("available", available)
                })
            }
        }
    }
    return out
}

fun slipJson(code: String?, status: String, picks: List<JsonObject>, deadline: Long?): JsonObject {
    var p = 1.0; picks.forEach { p *= (it["odds"] as JsonPrimitive).double }
    val total = if (picks.isEmpty()) 0.0 else Math.round(p * 100.0) / 100.0
    return buildJsonObject {
        if (code != null) put("code", code) else put("code", JsonNull)
        put("bookmaker", "SportyBet"); put("status", status)
        if (deadline != null) { put("deadlineMs", deadline); put("deadlineUtc", utcIso(deadline)) } else { put("deadlineMs", JsonNull); put("deadlineUtc", JsonNull) }
        put("selections", JsonArray(picks)); put("totalOdds", total)
    }
}
