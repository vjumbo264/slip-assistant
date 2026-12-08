package com.motionsalt.slipassistant.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.OpenInNew
import androidx.compose.material.icons.rounded.Warning
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.motionsalt.slipassistant.core.*
import java.util.Locale

fun pct(p: Double?): String = if (p == null) "not rated" else if (p < 0.1) String.format(Locale.US, "%.1f%%", p * 100) else String.format(Locale.US, "%d%%", Math.round(p * 100))
fun oddsText(o: Double): String = if (o <= 0) "no price" else String.format(Locale.US, "%.2f", o)
fun kickoffText(wat: String?): String = if (wat == null || wat.length < 16) "time unknown" else wat.substring(8, 10) + "/" + wat.substring(5, 7) + " " + wat.substring(11, 16) + " WAT"
fun statusLabel(s: String) = when (s) { "not_started" -> "Not started"; "live" -> "Live"; "ended" -> "Ended"; "suspended" -> "Suspended"; else -> "Unknown" }

/** Markdown-lite: **bold** and line breaks. Everything else is shown as plain text. */
fun markdownLite(src: String): AnnotatedString = buildAnnotatedString {
    var bold = false
    src.split("**").forEachIndexed { i, part ->
        if (i > 0) bold = !bold
        if (bold) withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append(part) } else append(part)
    }
}

/** Sends a normal chat message so the AI stays in control. */
typealias SendAction = (String) -> Unit

@Composable
fun BlockView(block: Block, onSend: SendAction, modifier: Modifier = Modifier) {
    when (block) {
        is Block.Text -> Text(markdownLite(block.markdown), modifier.testTag("block_text"), style = MaterialTheme.typography.bodyLarge)
        is Block.Choices -> ChoicesView(block, onSend, modifier)
        is Block.SlipCard -> SlipCardView(block, modifier)
        is Block.CodeCard -> CodeCardView(block, modifier)
        is Block.MatchesList -> MatchesView(block, modifier)
        is Block.Compare -> CompareView(block, modifier)
        is Block.Warning -> WarningView(block, modifier)
        is Block.Steps -> StepsView(block, modifier)
        is Block.Confirm -> ConfirmView(block, onSend, modifier)
        is Block.Unknown -> Text(block.fallback.ifBlank { "(This part cannot be shown in this version of the app.)" }, modifier.testTag("block_unknown"), style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
private fun CardBox(tag: String, modifier: Modifier, content: @Composable ColumnScope.() -> Unit) {
    Card(modifier.fillMaxWidth().testTag(tag), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp), content = content)
    }
}

@Composable
fun ChoicesView(b: Block.Choices, onSend: SendAction, modifier: Modifier = Modifier) {
    Row(modifier.testTag("block_choices").horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        b.options.forEach { o -> AssistChip(onClick = { onSend(o.send) }, label = { Text(o.label) }) }
    }
}

@Composable
fun SlipCardView(b: Block.SlipCard, modifier: Modifier = Modifier) = CardBox("block_slip_card", modifier) {
    Text(b.title + (b.code?.let { "  ($it)" } ?: ""), style = MaterialTheme.typography.titleMedium)
    b.selections.forEachIndexed { i, s ->
        Column(Modifier.fillMaxWidth()) {
            Text("${i + 1}. ${s.home} v ${s.away}", fontWeight = FontWeight.SemiBold)
            Text("${s.league}  ${kickoffText(s.kickoffWat)}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("${s.market}: ${s.pick}  @ ${oddsText(s.odds)}", Modifier.weight(1f))
                AssistChip(onClick = {}, label = { Text(statusLabel(s.status), fontSize = 11.sp) })
            }
            Text("Our chance: ${pct(s.probability)}", style = MaterialTheme.typography.bodySmall)
        }
        if (i < b.selections.size - 1) HorizontalDivider()
    }
    HorizontalDivider()
    Text("Total odds: ${oddsText(b.totalOdds)}", fontWeight = FontWeight.Bold)
    Text(if (b.allWinChance != null) "Chance all rated picks win: ${pct(b.allWinChance)}" else "Chance all rated picks win: not available", fontWeight = FontWeight.Bold)
    Text("${b.ratedCount} rated, ${b.unratedCount} not rated", style = MaterialTheme.typography.bodySmall)
    b.note?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
}

fun copyToClipboard(ctx: Context, text: String) {
    (ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("Booking code", text))
}
fun sportyIntent(code: String, shareUrl: String?): Intent {
    val uri = shareUrl?.takeIf { it.startsWith("https://") } ?: "https://www.sportybet.com/ng/"
    return Intent(Intent.ACTION_VIEW, Uri.parse(uri)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
}

@Composable
fun CodeCardView(b: Block.CodeCard, modifier: Modifier = Modifier) = CardBox("block_code_card", modifier) {
    val ctx = LocalContext.current
    Text("Your new booking code", style = MaterialTheme.typography.titleSmall)
    Text(b.code, fontSize = 34.sp, fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Bold, modifier = Modifier.testTag("code_text"))
    val meta = listOfNotNull(b.pickCount?.let { "$it picks" }, b.totalOdds?.let { "total odds ${oddsText(it)}" }, b.expires?.let { "expires $it" }).joinToString("  ")
    if (meta.isNotEmpty()) Text(meta, style = MaterialTheme.typography.bodySmall)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(onClick = { copyToClipboard(ctx, b.code) }, modifier = Modifier.testTag("copy_code")) { Icon(Icons.Rounded.ContentCopy, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("Copy") }
        OutlinedButton(onClick = { runCatching { ctx.startActivity(sportyIntent(b.code, b.shareUrl)) } }, modifier = Modifier.testTag("open_sportybet")) { Icon(Icons.Rounded.OpenInNew, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("Open in SportyBet") }
    }
}

@Composable
fun MatchesView(b: Block.MatchesList, modifier: Modifier = Modifier) = CardBox("block_matches", modifier) {
    Text(b.title, style = MaterialTheme.typography.titleMedium)
    if (b.matches.isEmpty()) Text("No games to show.")
    b.matches.forEach { m ->
        Text("${m.home} v ${m.away}", fontWeight = FontWeight.SemiBold)
        Text("${m.league}  ${kickoffText(m.kickoffWat)}", style = MaterialTheme.typography.bodySmall)
        Text(if (m.pHome != null) "Home ${pct(m.pHome)}   Draw ${pct(m.pDraw)}   Away ${pct(m.pAway)}" + (m.topPick?.let { "   (top pick: $it)" } ?: "") else "No rating from us", style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun CompareView(b: Block.Compare, modifier: Modifier = Modifier) = CardBox("block_compare", modifier) {
    Text("Before and after", style = MaterialTheme.typography.titleMedium)
    Text("Before: ${b.beforeCount} picks, total odds ${oddsText(b.beforeOdds)}")
    Text("After: ${b.afterCount} picks, total odds ${oddsText(b.afterOdds)}", fontWeight = FontWeight.Bold)
    if (b.removed.isNotEmpty()) { Text("Removed", fontWeight = FontWeight.SemiBold); b.removed.forEach { Text("- ${it.home} v ${it.away}: ${it.pick} (${oddsText(it.odds)})", style = MaterialTheme.typography.bodySmall) } }
    if (b.kept.isNotEmpty()) { Text("Kept", fontWeight = FontWeight.SemiBold); b.kept.forEach { Text("- ${it.home} v ${it.away}: ${it.pick} (${oddsText(it.odds)})", style = MaterialTheme.typography.bodySmall) } }
}

@Composable
fun WarningView(b: Block.Warning, modifier: Modifier = Modifier) {
    Card(modifier.fillMaxWidth().testTag("block_warning"), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
        Row(Modifier.padding(12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.Top) {
            Icon(Icons.Rounded.Warning, null, Modifier.size(20.dp)); Text(b.text)
        }
    }
}

@Composable
fun StepsView(b: Block.Steps, modifier: Modifier = Modifier) = CardBox("block_steps", modifier) {
    Text("What I did", style = MaterialTheme.typography.titleSmall)
    b.items.forEachIndexed { i, s -> Text("${i + 1}. $s") }
}

@Composable
fun ConfirmView(b: Block.Confirm, onSend: SendAction, modifier: Modifier = Modifier) = CardBox("block_confirm", modifier) {
    Text(b.question, fontWeight = FontWeight.SemiBold)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(onClick = { onSend(b.yesSend) }) { Text(b.yesLabel) }
        OutlinedButton(onClick = { onSend(b.noSend) }) { Text(b.noLabel) }
    }
}
