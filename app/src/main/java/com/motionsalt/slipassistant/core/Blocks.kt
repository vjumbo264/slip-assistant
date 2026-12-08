package com.motionsalt.slipassistant.core

import kotlinx.serialization.json.*

data class Choice(val label: String, val send: String)
data class PickRow(val home: String, val away: String, val league: String, val kickoffWat: String?, val market: String, val pick: String, val odds: Double, val status: String, val probability: Double?)
data class MatchRow(val home: String, val away: String, val league: String, val kickoffWat: String?, val pHome: Double?, val pDraw: Double?, val pAway: Double?, val topPick: String?)
data class BriefPick(val home: String, val away: String, val pick: String, val odds: Double)

sealed interface Block {
    data class Text(val markdown: String) : Block
    data class Choices(val options: List<Choice>) : Block
    data class SlipCard(val title: String, val code: String?, val selections: List<PickRow>, val totalOdds: Double, val allWinChance: Double?, val ratedCount: Int, val unratedCount: Int, val note: String?) : Block
    data class CodeCard(val code: String, val shareUrl: String?, val expires: String?, val totalOdds: Double?, val pickCount: Int?) : Block
    data class MatchesList(val title: String, val matches: List<MatchRow>) : Block
    data class Compare(val beforeCount: Int, val beforeOdds: Double, val afterCount: Int, val afterOdds: Double, val removed: List<BriefPick>, val kept: List<BriefPick>) : Block
    data class Warning(val text: String) : Block
    data class Steps(val items: List<String>) : Block
    data class Confirm(val question: String, val yesLabel: String, val noLabel: String, val yesSend: String, val noSend: String) : Block
    /** Unknown or malformed block: shown as safe plain text. */
    data class Unknown(val type: String, val fallback: String) : Block
}

private fun pick(o: JsonObject) = PickRow(o.str("home") ?: "", o.str("away") ?: "", o.str("league") ?: "", o.str("kickoffWat"), o.str("market") ?: "", o.str("pick") ?: "", o.dbl("odds") ?: 0.0, o.str("status") ?: "unknown", o.dbl("probability"))
private fun brief(o: JsonObject) = BriefPick(o.str("home") ?: "", o.str("away") ?: "", o.str("pick") ?: "", o.dbl("odds") ?: 0.0)

fun parseBlock(o: JsonObject): Block {
    val type = o.str("type") ?: return Block.Unknown("", "")
    fun bad() = Block.Unknown(type, o.str("markdown") ?: o.str("text") ?: "")
    return try {
        when (type) {
            "text" -> Block.Text(o.str("markdown") ?: return bad())
            "choices" -> {
                val opts = o.arr("options")?.mapNotNull { (it as? JsonObject)?.let { c -> Choice(c.str("label") ?: return@let null, c.str("send") ?: c.str("label")!!) } }
                if (opts.isNullOrEmpty()) bad() else Block.Choices(opts.take(6))
            }
            "slip_card" -> Block.SlipCard(o.str("title") ?: "Your slip", o.str("code"), o.arr("selections")?.mapNotNull { (it as? JsonObject)?.let(::pick) } ?: return bad(),
                o.dbl("totalOdds") ?: return bad(), o.dbl("allWinChance"), o.int("ratedCount") ?: 0, o.int("unratedCount") ?: 0, o.str("note"))
            "code_card" -> Block.CodeCard(o.str("code") ?: return bad(), o.str("shareUrl"), o.str("expires"), o.dbl("totalOdds"), o.int("pickCount"))
            "matches_list" -> Block.MatchesList(o.str("title") ?: "Matches", o.arr("matches")?.mapNotNull { (it as? JsonObject)?.let { m ->
                MatchRow(m.str("home") ?: return@let null, m.str("away") ?: return@let null, m.str("league") ?: "", m.str("kickoffWat"), m.dbl("pHome"), m.dbl("pDraw"), m.dbl("pAway"), m.str("topPick")) } } ?: return bad())
            "compare" -> {
                val b = o.obj("before"); val a = o.obj("after")
                if (b == null || a == null) bad() else Block.Compare(b.int("count") ?: 0, b.dbl("totalOdds") ?: 0.0, a.int("count") ?: 0, a.dbl("totalOdds") ?: 0.0,
                    o.arr("removed")?.mapNotNull { (it as? JsonObject)?.let(::brief) } ?: emptyList(), o.arr("kept")?.mapNotNull { (it as? JsonObject)?.let(::brief) } ?: emptyList())
            }
            "warning" -> Block.Warning(o.str("text") ?: return bad())
            "steps" -> Block.Steps(o.arr("items")?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull } ?: return bad())
            "confirm" -> Block.Confirm(o.str("question") ?: return bad(), o.str("yesLabel") ?: "Yes", o.str("noLabel") ?: "No", o.str("yesSend") ?: "Yes", o.str("noSend") ?: "No")
            else -> Block.Unknown(type, o.str("markdown") ?: o.str("text") ?: "")
        }
    } catch (e: Exception) { Block.Unknown(type, "") }
}
