package com.rthavti.rambo.ui

import android.graphics.Paint
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.unit.sp
import com.rthavti.rambo.data.Entry
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.min
import kotlin.math.sin

private val ORBIT = listOf(
    "global" to "Global", "domestic" to "Domestic", "news" to "News", "tracker" to "Tracker", "closer" to "Closer",
    "quant" to "Quant", "critic" to "Critic", "evaluator" to "Evaluator", "notifier" to "Notifier"
)
private val COLLECTORS = setOf("global", "domestic", "news", "tracker", "closer")

private fun sequence(e: Entry?): List<Pair<String, String>> {
    if (e == null) return listOf("rambo" to "global", "rambo" to "news", "rambo" to "quant")
    val s = mutableListOf<Pair<String, String>>()
    e.agents.map { it.id }.filter { it in COLLECTORS }.forEach { s.add("web" to it) }
    val known = ORBIT.map { it.first }.toSet() + setOf("web", "ledger", "phone")
    e.messages.forEach { m ->
        val f = if (m.from in known) m.from else "rambo"
        val t = if (m.to in known) m.to else "rambo"
        if (f != t) s.add(f to t)
    }
    s.add("notifier" to "ledger"); s.add("ledger" to "phone")
    return s
}

/** Arc-reactor style view of Rambo and its agents, replaying the latest run's mp-a2a/1 message log. */
@Composable
fun AgentNetwork(entry: Entry?, modifier: Modifier = Modifier) {
    val seq = remember(entry) { sequence(entry) }
    val status = remember(entry) { entry?.agents?.associate { it.id to it.status } ?: emptyMap() }
    val inf = rememberInfiniteTransition(label = "net")
    val t by inf.animateFloat(0f, seq.size.toFloat(), infiniteRepeatable(tween(seq.size * 900, easing = LinearEasing)), label = "t")
    val rot by inf.animateFloat(0f, 360f, infiniteRepeatable(tween(14000, easing = LinearEasing)), label = "rot")
    val pulse by inf.animateFloat(0.85f, 1.15f, infiniteRepeatable(tween(1600), androidx.compose.animation.core.RepeatMode.Reverse), label = "pulse")

    Canvas(modifier) {
        val c = Offset(size.width / 2, size.height / 2)
        val r = min(size.width, size.height) * 0.36f
        val nodeR = min(size.width, size.height) * 0.055f
        val pos = HashMap<String, Offset>()
        pos["rambo"] = c
        ORBIT.forEachIndexed { i, (id, _) ->
            val a = Math.toRadians(-150.0 + i * 40.0)
            pos[id] = Offset(c.x + (r * cos(a)).toFloat(), c.y + (r * 0.92f * sin(a)).toFloat())
        }
        pos["web"] = Offset(size.width * 0.1f, size.height * 0.08f)
        pos["phone"] = Offset(size.width * 0.9f, size.height * 0.08f)
        pos["ledger"] = Offset(size.width * 0.9f, size.height * 0.92f)

        listOf(1.25f, 1.0f, 0.55f).forEachIndexed { i, k ->
            drawCircle(Color(0xFF102638), radius = r * k, center = c, style = Stroke(1.5f,
                pathEffect = if (i == 0) PathEffect.dashPathEffect(floatArrayOf(4f, 14f)) else null))
        }
        pos.forEach { (id, p) -> if (id != "rambo") drawLine(Color(0xFF14324A), c, p, 2f) }

        // packet in flight
        if (seq.isNotEmpty()) {
            val k = floor(t).toInt().coerceIn(0, seq.size - 1)
            val frac = t - floor(t)
            val (f, to) = seq[k]
            val a = pos[f] ?: c
            val b = pos[to] ?: c
            val pts = if (f == "rambo" || to == "rambo") listOf(a, b) else listOf(a, c, b)
            val u = frac * (pts.size - 1)
            val i = min(pts.size - 2, floor(u).toInt())
            val rr = u - i
            val p = Offset(pts[i].x + (pts[i + 1].x - pts[i].x) * rr, pts[i].y + (pts[i + 1].y - pts[i].y) * rr)
            drawCircle(Cyan.copy(alpha = 0.18f), radius = nodeR * 0.7f, center = p)
            drawCircle(Cyan, radius = nodeR * 0.28f, center = p)
        }

        val paint = Paint().apply {
            isAntiAlias = true; textAlign = Paint.Align.CENTER; textSize = 11.sp.toPx(); color = Color(0xFFA9C0D2).toArgb()
        }
        // core
        drawCircle(Brush.radialGradient(listOf(Color(0xFFBFF3FF), Cyan, Color(0xFF0A3A52)), center = c, radius = nodeR * 1.9f * pulse), radius = nodeR * 1.9f, center = c)
        drawCircle(Bg.copy(alpha = 0.55f), radius = nodeR * 1.1f, center = c)
        rotate(rot, c) {
            drawCircle(Cyan.copy(alpha = 0.4f), radius = nodeR * 2.5f, center = c,
                style = Stroke(3f, pathEffect = PathEffect.dashPathEffect(floatArrayOf(36f, 14f))))
        }
        drawIntoCanvas { cv ->
            val core = Paint(paint).apply { color = Color(0xFFE9FBFF).toArgb(); isFakeBoldText = true; textSize = 13.sp.toPx() }
            cv.nativeCanvas.drawText("RAMBO", c.x, c.y + core.textSize / 3, core)
        }
        val labels = ORBIT.toMap() + mapOf("web" to "Web sources", "phone" to "Your phone", "ledger" to "GitHub ledger")
        pos.forEach { (id, p) ->
            if (id == "rambo") return@forEach
            val col = when (id) { "web", "phone", "ledger" -> if (entry != null) Up else Idle; else -> statusColor(status[id]) }
            drawCircle(Color(0xFF08131D), radius = nodeR, center = p)
            drawCircle(col, radius = nodeR, center = p, style = Stroke(4f))
            drawCircle(col, radius = nodeR * 0.25f, center = p)
            drawIntoCanvas { it.nativeCanvas.drawText(labels[id] ?: id, p.x, p.y + nodeR + paint.textSize * 1.1f, paint) }
        }
    }
}
