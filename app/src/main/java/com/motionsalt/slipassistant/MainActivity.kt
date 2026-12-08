package com.motionsalt.slipassistant

import android.Manifest
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import com.motionsalt.slipassistant.chat.AppViewModel
import com.motionsalt.slipassistant.chat.Screen
import com.motionsalt.slipassistant.ui.*

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()
    private val askNotifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (Build.VERSION.SDK_INT >= 33) askNotifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        handle(intent)
        setContent {
            val theme by vm.theme.collectAsState()
            val screen by vm.screen.collectAsState()
            val chat by vm.chat.collectAsState()
            val conn by vm.conn.collectAsState()
            val now by vm.now.collectAsState()
            val banner by vm.banner.collectAsState()
            val linkError by vm.linkError.collectAsState()
            SlipTheme(theme) {
                when (screen) {
                    Screen.ONBOARDING -> OnboardingScreen(vm::finishOnboarding)
                    Screen.START -> StartScreen(vm, chat.items.isNotEmpty(), linkError)
                    Screen.SETUP -> SetupScreen(vm, chat.setup, conn, banner)
                    Screen.CHAT -> ChatScreen(vm, chat, conn, now, banner)
                    Screen.HOWTO -> HowToScreen(vm::back)
                    Screen.ABOUT -> AboutScreen(vm::back)
                    Screen.SETTINGS -> SettingsScreen(vm, theme, vm::back)
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); handle(intent) }

    private fun handle(i: Intent?) {
        val data = i?.dataString ?: return
        if (data.startsWith("slipassistant://")) { vm.handleLink(data); i.data = null }
    }
}
