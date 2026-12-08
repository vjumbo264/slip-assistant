package com.motionsalt.slipassistant.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val Dark = darkColorScheme(primary = Color(0xFF5FD3A0), onPrimary = Color(0xFF003824), primaryContainer = Color(0xFF00522F), onPrimaryContainer = Color(0xFFB6F2D3),
    background = Color(0xFF0F1512), surface = Color(0xFF0F1512), surfaceVariant = Color(0xFF1C2622), onSurfaceVariant = Color(0xFFBFC9C3), secondaryContainer = Color(0xFF26352E), error = Color(0xFFFFB4AB))
private val Light = lightColorScheme(primary = Color(0xFF1B8A5A), onPrimary = Color.White, primaryContainer = Color(0xFFB6F2D3), onPrimaryContainer = Color(0xFF002114),
    background = Color(0xFFF6FBF7), surface = Color(0xFFF6FBF7), surfaceVariant = Color(0xFFDDE5DF), secondaryContainer = Color(0xFFD3E8DB))

@Composable
fun SlipTheme(mode: String, content: @Composable () -> Unit) {
    val dark = when (mode) { "light" -> false; "system" -> isSystemInDarkTheme(); else -> true }
    MaterialTheme(colorScheme = if (dark) Dark else Light, content = content)
}
