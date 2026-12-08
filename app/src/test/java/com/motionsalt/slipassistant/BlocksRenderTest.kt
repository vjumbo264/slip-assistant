package com.motionsalt.slipassistant

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import com.motionsalt.slipassistant.core.*
import com.motionsalt.slipassistant.ui.*
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class BlocksRenderTest {
    @get:Rule val rule = createComposeRule()
    private fun fx(name: String) = parseBlock(Json.parseToJsonElement(javaClass.classLoader!!.getResourceAsStream("fixtures/valid/block_$name.json")!!.readBytes().decodeToString()).jsonObject)
    private val sent = mutableListOf<String>()
    private fun show(b: Block) { sent.clear(); rule.setContent { SlipTheme("dark") { BlockView(b, { sent.add(it) }) } } }

    @Test fun text_rendersBold() { show(fx("text")); rule.onNodeWithTag("block_text").assertExists(); rule.onNodeWithText("I loaded your code. Two games are still open.", substring = true).assertExists() }

    @Test fun choices_tapSendsMessage() {
        show(fx("choices")); rule.onNodeWithText("Make it safer").performClick(); assertEquals(listOf("Make this slip safer"), sent)
    }

    @Test fun slipCard_showsTotalsChanceStatusAndNotRated() {
        show(fx("slip_card"))
        rule.onNodeWithTag("block_slip_card").assertExists()
        rule.onNodeWithText("Total odds: 6.29").assertExists()
        rule.onNodeWithText("Chance all rated picks win: 23%").assertExists()
        rule.onAllNodesWithText("Ended").assertCountEquals(1); rule.onAllNodesWithText("Not started").assertCountEquals(2)
        rule.onNodeWithText("Our chance: not rated").assertExists(); rule.onNodeWithText("Our chance: 42%").assertExists()
        rule.onNodeWithText("2 rated, 1 not rated").assertExists()
        rule.onAllNodesWithText("07/12 15:00 WAT", substring = true).assertCountEquals(0)
    }

    @Test fun slipCard_noChanceAvailable() {
        val b = fx("slip_card") as Block.SlipCard
        show(b.copy(allWinChance = null, selections = emptyList(), ratedCount = 0, unratedCount = 0))
        rule.onNodeWithText("Chance all rated picks win: not available").assertExists()
    }

    @Test fun codeCard_hasLargeCodeAndActions() {
        show(fx("code_card"))
        rule.onNodeWithTag("code_text").assertTextEquals("XYZ789")
        rule.onNodeWithTag("copy_code").assertHasClickAction(); rule.onNodeWithTag("open_sportybet").assertHasClickAction()
        rule.onNodeWithTag("copy_code").performClick()
        val clip = (androidx.test.core.app.ApplicationProvider.getApplicationContext<android.content.Context>().getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager)
        assertEquals("XYZ789", clip.primaryClip?.getItemAt(0)?.text.toString())
    }

    @Test fun matchesList_showsProbabilitiesAndNoRating() {
        show(fx("matches_list"))
        rule.onNodeWithText("Home 42%   Draw 28%   Away 30%   (top pick: Home)").assertExists(); rule.onNodeWithText("No rating from us").assertExists()
    }

    @Test fun compare_showsBeforeAfterRemovedKept() {
        show(fx("compare"))
        rule.onNodeWithText("Before: 3 picks, total odds 6.29").assertExists(); rule.onNodeWithText("After: 2 picks, total odds 3.40").assertExists()
        rule.onNodeWithText("Removed").assertExists(); rule.onNodeWithText("Kept").assertExists(); rule.onNodeWithText("- Arsenal v Chelsea: Arsenal win (1.85)").assertExists()
    }

    @Test fun warning_renders() { show(fx("warning")); rule.onNodeWithTag("block_warning").assertExists(); rule.onNodeWithText("Higher odds mean a lower chance that every pick wins.").assertExists() }
    @Test fun steps_render() { show(fx("steps")); rule.onNodeWithText("2. Removed 1 game that already ended").assertExists() }

    @Test fun confirm_buttonsSendChoices() {
        show(fx("confirm")); rule.onNodeWithText("Build it").performClick(); rule.onNodeWithText("Not now").performClick()
        assertEquals(listOf("Yes, build the new code", "No, leave it"), sent)
    }

    @Test fun unknownBlock_showsSafeText() { show(fx("unknown_future")); rule.onNodeWithTag("block_unknown").assertExists() }

    @Test fun malformedBlock_showsFallbackText() {
        show(parseBlock(buildJsonObject { put("type", "slip_card"); put("text", "Plain fallback text") }))
        rule.onNodeWithText("Plain fallback text").assertExists()
    }
    @Test fun malformedBlock_withoutText_showsGenericNote() {
        show(parseBlock(buildJsonObject { put("type", "code_card") }))
        rule.onNodeWithTag("block_unknown").assertExists()
    }

    @Test fun helpers() {
        assertEquals("not rated", pct(null)); assertEquals("3.5%", pct(0.035)); assertEquals("42%", pct(0.42)); assertEquals("no price", oddsText(0.0)); assertEquals("time unknown", kickoffText(null))
        assertEquals("06/12 15:00 WAT", kickoffText("2026-12-06T15:00:00.000+01:00"))
    }
}
