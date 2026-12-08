package com.motionsalt.slipassistant.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.google.android.gms.code.scanner.GmsBarcodeScanning
import com.motionsalt.slipassistant.BuildConfig
import com.motionsalt.slipassistant.R
import com.motionsalt.slipassistant.chat.*
import com.motionsalt.slipassistant.core.SessionClock
import com.motionsalt.slipassistant.net.ConnState

const val NOTEBOOK_URL = "https://colab.research.google.com/github/vjumbo264/slip-assistant/blob/main/colab/SlipAssistant.ipynb"

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SimpleScaffold(title: String, onBack: (() -> Unit)?, actions: @Composable RowScope.() -> Unit = {}, content: @Composable (PaddingValues) -> Unit) {
    Scaffold(topBar = {
        TopAppBar(title = { Text(title) }, navigationIcon = { if (onBack != null) IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back") } }, actions = actions)
    }, content = content)
}

@Composable
fun OnboardingScreen(onDone: () -> Unit) {
    val pages = listOf(
        "What it does" to "Talk to an AI in plain words about your SportyBet booking codes. Ask it to check a code, remove games that already started, trim the odds, or build a new code. It does the steps by itself and shows you the result.",
        "How to connect" to "Tap Start AI. A page opens in Google Colab. Press the play button once, wait a few minutes, then tap Continue to App. The app connects by itself.",
        "What to expect" to "Colab sessions end after a few hours, so tap Disconnect when you are done. The AI only knows Premier League results. For other games it says it has no rating. No pick is certain, and high odds mean a low chance that everything wins.",
    )
    var i by remember { mutableIntStateOf(0) }
    Column(Modifier.fillMaxSize().systemBarsPadding().padding(24.dp), verticalArrangement = Arrangement.SpaceBetween) {
        Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text("${i + 1} of ${pages.size}", style = MaterialTheme.typography.labelLarge)
            Text(pages[i].first, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold, modifier = Modifier.testTag("onboarding_title"))
            Text(pages[i].second, style = MaterialTheme.typography.bodyLarge)
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            TextButton(onClick = onDone) { Text("Skip") }
            Button(onClick = { if (i < pages.lastIndex) i++ else onDone() }, modifier = Modifier.testTag("onboarding_next")) { Text(if (i < pages.lastIndex) "Next" else "Get started") }
        }
    }
}

@Composable
fun StartScreen(vm: AppViewModel, hasHistory: Boolean, linkError: String?) {
    val ctx = LocalContext.current
    var pasted by remember { mutableStateOf("") }
    SimpleScaffold("Slip Assistant", null, actions = {
        IconButton(onClick = { vm.go(Screen.HOWTO) }) { Icon(Icons.Rounded.HelpOutline, "How to use") }
        IconButton(onClick = { vm.go(Screen.SETTINGS) }) { Icon(Icons.Rounded.Settings, "Settings") }
        IconButton(onClick = { vm.go(Screen.ABOUT) }) { Icon(Icons.Rounded.Info, "About") }
    }) { pad ->
        Column(Modifier.padding(pad).padding(20.dp).fillMaxSize().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Button(onClick = { runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(NOTEBOOK_URL)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } },
                modifier = Modifier.fillMaxWidth().height(72.dp).testTag("start_ai"), shape = RoundedCornerShape(16.dp)) {
                Text("Start AI", fontSize = 24.sp, fontWeight = FontWeight.Bold)
            }
            Text("1. Colab opens in your browser or the Colab app.\n2. Tap the play button and wait a few minutes.\n3. Tap Continue to App.", style = MaterialTheme.typography.bodyLarge)
            if (hasHistory) OutlinedButton(onClick = { vm.openChat() }, modifier = Modifier.fillMaxWidth()) { Text("View my previous chat") }
            HorizontalDivider()
            Text("Button did not work?", style = MaterialTheme.typography.titleSmall)
            OutlinedTextField(pasted, { pasted = it; vm.clearLinkError() }, label = { Text("Paste the link from Colab") }, modifier = Modifier.fillMaxWidth().testTag("paste_field"), minLines = 2)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { vm.handleLink(pasted) }, enabled = pasted.isNotBlank()) { Text("Connect") }
                OutlinedButton(onClick = {
                    GmsBarcodeScanning.getClient(ctx).startScan().addOnSuccessListener { vm.handleLink(it.rawValue) }
                }) { Icon(Icons.Rounded.QrCodeScanner, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("Scan QR") }
            }
            if (linkError != null) Text(linkError, color = MaterialTheme.colorScheme.error, modifier = Modifier.testTag("link_error"))
        }
    }
}

@Composable
fun SetupScreen(vm: AppViewModel, setup: SetupView, conn: ConnState, banner: String?) {
    SimpleScaffold("Getting ready", null) { pad ->
        Column(Modifier.padding(pad).padding(20.dp).fillMaxSize().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            val status = when (conn) { is ConnState.Connecting -> "Connecting..."; is ConnState.Reconnecting -> "Reconnecting..."; is ConnState.Ended -> conn.reason; else -> setup.message ?: "Working..." }
            Text(status, style = MaterialTheme.typography.titleMedium)
            LinearProgressIndicator(progress = { setup.progress.toFloat() }, modifier = Modifier.fillMaxWidth())
            setup.steps.forEach { s ->
                val mark = when (s.state) { "done" -> "Done"; "running" -> "Working"; "error" -> "Problem"; else -> "Waiting" }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) { Text(s.label, Modifier.weight(1f)); Text(mark, color = MaterialTheme.colorScheme.primary) }
            }
            if (setup.message != null) Text(setup.message, style = MaterialTheme.typography.bodySmall)
            if (banner != null) Text(banner, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            OutlinedButton(onClick = { vm.disconnect() }) { Text("Cancel and disconnect") }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatScreen(vm: AppViewModel, chat: ChatState, conn: ConnState, nowMs: Long, banner: String?) {
    var text by remember { mutableStateOf("") }
    var menu by remember { mutableStateOf(false) }
    val listState = rememberLazyListState()
    LaunchedEffect(chat.items.size, chat.items.lastOrNull()?.text?.length, chat.items.lastOrNull()?.blocks?.size) { if (chat.items.isNotEmpty()) listState.animateScrollToItem(chat.items.lastIndex) }
    val started = chat.setup.sessionStartedMs
    val timer = if (started != null && conn is ConnState.Connected) SessionClock.format(SessionClock.elapsed(started, nowMs)) else null
    val connected = conn is ConnState.Connected && !chat.sessionEnded
    Scaffold(topBar = {
        TopAppBar(title = { Column { Text("Slip Assistant"); if (timer != null) Text("Session: $timer", style = MaterialTheme.typography.labelSmall, modifier = Modifier.testTag("session_timer")) } },
            actions = {
                IconButton(onClick = { menu = true }) { Icon(Icons.Rounded.MoreVert, "Menu") }
                DropdownMenu(menu, { menu = false }) {
                    DropdownMenuItem(text = { Text("New chat") }, onClick = { menu = false; vm.newChat() })
                    DropdownMenuItem(text = { Text("How to use") }, onClick = { menu = false; vm.go(Screen.HOWTO) })
                    if (connected) DropdownMenuItem(text = { Text("Disconnect") }, onClick = { menu = false; vm.disconnect() }, modifier = Modifier.testTag("menu_disconnect"))
                }
            })
    }, bottomBar = {
        Column(Modifier.imePadding().navigationBarsPadding().padding(8.dp)) {
            if (!connected) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(if (conn is ConnState.Reconnecting) "Reconnecting..." else "Session ended", Modifier.weight(1f).testTag("session_ended"), fontWeight = FontWeight.SemiBold)
                    if (conn !is ConnState.Reconnecting) Button(onClick = { vm.reconnectFromStart() }, modifier = Modifier.testTag("reconnect")) { Text("Reconnect") }
                }
            } else Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(text, { text = it }, Modifier.weight(1f).testTag("chat_input"), placeholder = { Text("Type here, for example: check my code ABC123") }, maxLines = 4)
                if (chat.busy) FilledIconButton(onClick = { vm.cancel() }, modifier = Modifier.testTag("cancel")) { Icon(Icons.Rounded.Stop, "Stop") }
                else FilledIconButton(onClick = { vm.send(text); text = "" }, enabled = text.isNotBlank(), modifier = Modifier.testTag("send")) { Icon(Icons.AutoMirrored.Rounded.Send, "Send") }
            }
        }
    }) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            if (banner != null) Card(Modifier.fillMaxWidth().padding(8.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) { Text(banner, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall); TextButton(onClick = { vm.dismissBanner() }) { Text("OK") } }
            }
            LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = listState, contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (chat.items.isEmpty()) item { Text("Send me a booking code or tell me what you want. Example: \"Check my code ABC123\".", color = MaterialTheme.colorScheme.onSurfaceVariant) }
                items(chat.items, key = { it.id }) { item -> MessageView(item, vm::send, vm::retry) }
            }
        }
    }
}

@Composable
fun MessageView(item: ChatItem, onSend: (String) -> Unit, onRetry: () -> Unit) {
    if (item.role == Role.USER) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            Surface(color = MaterialTheme.colorScheme.primaryContainer, shape = RoundedCornerShape(16.dp), modifier = Modifier.widthIn(max = 300.dp)) { Text(item.text, Modifier.padding(12.dp), color = MaterialTheme.colorScheme.onPrimaryContainer) }
        }
        return
    }
    Column(Modifier.fillMaxWidth().testTag("assistant_message"), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item.chips.forEach { c ->
            val mark = when (c.state) { ChipState.RUNNING -> "..."; ChipState.OK -> "done"; ChipState.FAILED -> "failed" }
            AssistChip(onClick = {}, label = { Text("${c.label} ($mark)") }, modifier = Modifier.testTag("chip"))
        }
        if (item.text.isNotBlank()) Text(item.text, style = MaterialTheme.typography.bodyLarge)
        item.blocks.forEach { BlockView(it, onSend) }
        if (!item.done && item.text.isBlank() && item.blocks.isEmpty() && item.chips.isEmpty()) Text("Thinking...", color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (item.error != null) Row(verticalAlignment = Alignment.CenterVertically) {
            Text(item.error, color = MaterialTheme.colorScheme.error, modifier = Modifier.weight(1f, fill = false).testTag("error_text"))
            TextButton(onClick = onRetry, modifier = Modifier.testTag("retry")) { Text("Try again") }
        }
    }
}

@Composable
fun HowToScreen(onBack: () -> Unit) = SimpleScaffold("How to use", onBack) { pad ->
    Column(Modifier.padding(pad).padding(20.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Things you can type", style = MaterialTheme.typography.titleMedium)
        listOf("Check my code ABC123", "Remove the games that already started and give me a new code", "Trim this to about 10 odds", "What are the weak picks in this slip?", "Make this slip safer", "Split this into 2 slips", "Add code XYZ789 to this slip", "What Premier League games are coming up?")
            .forEach { Text("- $it") }
        HorizontalDivider()
        Text("Good to know", style = MaterialTheme.typography.titleMedium)
        Text("The AI only has ratings for English Premier League results. For other games it says it has no rating, but it can still check, edit and rebuild the slip.\nNo pick is certain. The chance that every pick wins is much lower than the chance of one pick.\nColab sessions end after a few hours. Tap Disconnect when you are done.")
    }
}

@Composable
fun AboutScreen(onBack: () -> Unit) = SimpleScaffold("About", onBack) { pad ->
    Column(Modifier.padding(pad).padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.app_name), style = MaterialTheme.typography.headlineSmall)
        Text("Version ${BuildConfig.VERSION_NAME} (build ${BuildConfig.VERSION_CODE})", modifier = Modifier.testTag("about_version"))
        Text("The app never logs in to SportyBet and never places bets. Your chat stays on this phone.")
    }
}

@Composable
private fun stringResource(id: Int): String = androidx.compose.ui.res.stringResource(id)

@Composable
fun SettingsScreen(vm: AppViewModel, current: String, onBack: () -> Unit) = SimpleScaffold("Settings", onBack) { pad ->
    Column(Modifier.padding(pad).padding(20.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text("Theme", style = MaterialTheme.typography.titleMedium)
        listOf("dark" to "Dark", "light" to "Light", "system" to "Same as phone").forEach { (k, label) ->
            Row(verticalAlignment = Alignment.CenterVertically) { RadioButton(selected = current == k, onClick = { vm.setTheme(k) }); Text(label) }
        }
    }
}
