package com.rthavti.rambo.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import java.util.Locale

val Bg = Color(0xFF05080D)
val PanelBg = Color(0xFF0B141E)
val Line = Color(0xFF17324A)
val Ink = Color(0xFFD8E7F2)
val Dim = Color(0xFF7D93A6)
val Cyan = Color(0xFF3FD4FF)
val Up = Color(0xFF43E0A8)
val Down = Color(0xFFFF6F61)
val Warn = Color(0xFFF2C14E)
val Idle = Color(0xFF2A4258)

fun statusColor(s: String?): Color = when (s) {
    "ok", "ON_TRACK" -> Up
    "degraded", "AT_RISK" -> Warn
    "failed", "BROKEN" -> Down
    else -> Idle
}

fun biasColor(b: String?): Color = when (b) { "UP" -> Up; "DOWN" -> Down; else -> Warn }

fun Double?.fmt(d: Int = 2): String = if (this == null) "—" else String.format(Locale.US, "%,.${d}f", this)
fun Double?.pct(): String = if (this == null) "—" else String.format(Locale.US, "%+.2f%%", this)

@Composable
fun RamboTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = Cyan, onPrimary = Bg, background = Bg, onBackground = Ink,
            surface = PanelBg, onSurface = Ink, surfaceVariant = PanelBg, onSurfaceVariant = Dim,
            secondary = Up, error = Down, outline = Line
        ),
        typography = Typography(
            headlineSmall = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.Bold, lineHeight = 28.sp),
            titleMedium = TextStyle(fontSize = 18.sp, fontWeight = FontWeight.SemiBold),
            bodyMedium = TextStyle(fontSize = 15.sp, lineHeight = 21.sp),
            labelSmall = TextStyle(fontSize = 12.sp)
        ),
        content = content
    )
}
