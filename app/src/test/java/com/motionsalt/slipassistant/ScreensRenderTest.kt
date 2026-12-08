package com.motionsalt.slipassistant

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import com.motionsalt.slipassistant.chat.*
import com.motionsalt.slipassistant.ui.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class ScreensRenderTest {
    @get:Rule val rule = createComposeRule()

    @Test fun onboarding_walksThreeScreensWithSessionAndHonestyNotes() {
        var done = false
        rule.setContent { SlipTheme("dark") { OnboardingScreen(onDone = { done = true }) } }
        rule.onNodeWithTag("onboarding_title").assertTextEquals("What it does")
        rule.onNodeWithTag("onboarding_next").performClick()
        rule.onNodeWithTag("onboarding_title").assertTextEquals("How to connect")
        rule.onNodeWithTag("onboarding_next").performClick()
        rule.onNodeWithTag("onboarding_title").assertTextEquals("What to expect")
        rule.onNodeWithText("Colab sessions end", substring = true).assertExists()
        rule.onNodeWithText("No pick is certain", substring = true).assertExists()
        rule.onNodeWithTag("onboarding_next").performClick()
        assertTrue(done)
    }

    @Test fun onboarding_skipFinishesImmediately() {
        var done = false
        rule.setContent { SlipTheme("dark") { OnboardingScreen(onDone = { done = true }) } }
        rule.onNodeWithText("Skip").performClick()
        assertTrue(done)
    }

    @Test fun howTo_showsExamplesAndGoodToKnow() {
        rule.setContent { SlipTheme("dark") { HowToScreen(onBack = {}) } }
        rule.onNodeWithText("- Check my code ABC123").assertExists()
        rule.onNodeWithText("- Make this slip safer").assertExists()
        rule.onNodeWithText("Premier League results", substring = true).assertExists()
        rule.onNodeWithText("Disconnect", substring = true).assertExists()
    }

    @Test fun about_showsVersionNameAndCode() {
        rule.setContent { SlipTheme("dark") { AboutScreen(onBack = {}) } }
        rule.onNodeWithTag("about_version").assertTextContains(BuildConfig.VERSION_NAME, substring = true)
        rule.onNodeWithTag("about_version").assertTextContains(BuildConfig.VERSION_CODE.toString(), substring = true)
    }

    @Test fun messageView_showsChipsAndRetryAction() {
        var retried = false
        val item = ChatItem(
            id = "a1",
            role = Role.ASSISTANT,
            text = "Could not finish.",
            chips = listOf(Chip("t1", "Loading your code", ChipState.OK)),
            done = true,
            error = "Connection dropped",
        )
        rule.setContent { SlipTheme("dark") { MessageView(item = item, onSend = {}, onRetry = { retried = true }) } }
        rule.onNodeWithText("Loading your code (done)").assertExists()
        rule.onNodeWithTag("error_text").assertTextEquals("Connection dropped")
        rule.onNodeWithTag("retry").performClick()
        assertTrue(retried)
    }
}
