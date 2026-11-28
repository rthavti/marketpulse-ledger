@file:OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)

package com.rthavti.rambo.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.rthavti.rambo.MainViewModel
import com.rthavti.rambo.R
import com.rthavti.rambo.data.Entry
import com.rthavti.rambo.data.Idx
import com.rthavti.rambo.data.Prefs
import kotlin.math.max
import kotlin.math.min

@Composable
fun Panel(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Box(
        modifier
            .fillMaxWidth()
            .background(PanelBg, RoundedCornerShape(14.dp))
            .border(1.dp, Line, RoundedCornerShape(14.dp))
            .padding(14.dp)
    ) { Column(verticalArrangement = Arrangement.spacedBy(8.dp)) { content() } }
}

@Composable
fun SectionTitle(t: String) = Text(t, color = Cyan, fontSize = 18.sp, fontWeight = FontWeight.Bold)

@Composable
fun Meta(t: String, color: Color = Dim) = Text(t, color = color, fontSize = 13.sp, lineHeight = 18.sp)

@Composable
fun StateBanner(vm: MainViewModel) {
    val ui = vm.ui
    when {
        ui.loading && ui.rows.isEmpty() -> Row(verticalAlignment = Alignment.CenterVertically) {
            CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp); Spacer(Modifier.width(8.dp)); Meta("Syncing with the ledger…")
        }
        ui.error != null -> Meta(ui.error, Down)
        !ui.online -> Meta("Offline: showing the last synced data.", Warn)
    }
}

/* ---------------- Home ---------------- */

@Composable
fun HomeScreen(vm: MainViewModel) {
    val ui = vm.ui
    val f = ui.forecast
    val now = ui.latest
    LazyColumn(Modifier.fillMaxSize(), contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Rambo", color = Cyan, fontSize = 28.sp, fontWeight = FontWeight.Bold)
                    Meta("MarketPulse · Nifty 50 · Bank Nifty · Sensex")
                }
                TextButton(onClick = { vm.refresh() }) { Text(if (ui.loading) "Syncing…" else "Refresh") }
            }
            StateBanner(vm)
        }
        if (f == null) {
            item { Panel { Text("No entries yet. The first forecast lands at 08:35 IST on the next trading day.") } }
            return@LazyColumn
        }
        item {
            val n = f.indices["NIFTY"]
            val headline = if (now?.type == "EOD" && now.indices["NIFTY"]?.actualClose != null)
                "Nifty closed ${now.indices["NIFTY"]?.actualClose.fmt()} vs call ${n?.predClose.fmt()}" + (now.eval?.grade?.let { " · grade $it" } ?: "")
            else "Nifty seen ${when (n?.bias) { "UP" -> "up"; "DOWN" -> "down"; else -> "flat" }} ${n?.predPct?.let { String.format(java.util.Locale.US, "%.2f%%", kotlin.math.abs(it)) } ?: ""} to ${n?.predClose.fmt()}"
            Text(headline, style = MaterialTheme.typography.headlineSmall)
            Spacer(Modifier.height(4.dp))
            Text(now?.summary ?: "", color = Dim, fontSize = 14.sp)
            Spacer(Modifier.height(6.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Chip("${if (f.type == "PREVIEW") "Preview" else "Forecast"} · ${f.tradeDate}")
                Chip("Confidence ${f.confidence?.toInt() ?: "—"}/100")
                Chip("Latest: ${now?.type} ${now?.runIst?.takeLast(5)}")
                f.vix?.let { Chip("VIX ${it.fmt()}") }
            }
        }
        items(Entry.INDEX_KEYS) { (k, name) -> IndexCard(name, f.indices[k], now?.indices?.get(k)) }
        item {
            Panel {
                SectionTitle("Drivers")
                (now?.drivers?.ifEmpty { null } ?: f.drivers).forEach { d -> DriverRow(d.direction, d.weight, d.factor, d.url) }
            }
        }
        item {
            Panel {
                SectionTitle("Guardrails")
                val g = now ?: f
                Meta("${g.staleRejected} stale or wrong-year items rejected · ${g.conflicts} source conflicts")
                g.checks.forEach { c -> Text("${if (c.pass) "✓" else "!"} ${c.id} · ${c.detail ?: ""}", color = if (c.pass) Ink else Warn, fontSize = 14.sp) }
            }
        }
        item {
            Panel {
                SectionTitle("Schedule (IST, trading days)")
                Meta("08:35 forecast · 10:12–15:12 hourly · 16:03 scored vs actual. Weekends and NSE holidays are skipped. Rambo notifies you when a new run lands.")
                Meta("Analysis only. Not investment advice.")
            }
        }
    }
}

@Composable
fun Chip(t: String) {
    Text(t, color = Ink, fontSize = 12.sp, modifier = Modifier
        .border(1.dp, Line, RoundedCornerShape(50))
        .padding(horizontal = 10.dp, vertical = 4.dp))
}

@Composable
fun DriverRow(direction: String, weight: String, factor: String, url: String?) {
    val uri = LocalUriHandler.current
    val col = when (direction) { "+" -> Up; "-" -> Down; else -> Line }
    Row(Modifier.fillMaxWidth().clickable(enabled = url?.startsWith("https://") == true) { runCatching { uri.openUri(url!!) } }) {
        Box(Modifier.width(3.dp).height(38.dp).background(col))
        Spacer(Modifier.width(8.dp))
        Text(buildString { append(direction); append(' '); append(weight); append(" · "); append(factor) }, fontSize = 14.sp)
    }
}

@Composable
fun IndexCard(name: String, f: Idx?, now: Idx?) {
    if (f == null) return
    val cur = now?.current
    val curPct = if (cur != null && f.prevClose != null) (cur - f.prevClose) / f.prevClose * 100 else null
    Panel {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(name, fontSize = 18.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
            Meta("P(up) ${((f.probUp ?: 0.5) * 100).toInt()}% · ${now?.status ?: f.bias ?: ""}", statusColor(now?.status).takeIf { now?.status != null } ?: Dim)
        }
        Row(verticalAlignment = Alignment.Bottom) {
            Text(f.predClose.fmt(), color = biasColor(f.bias), fontSize = 28.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.width(10.dp))
            Meta("call ${f.predPct.pct()} · prev ${f.prevClose.fmt()}")
        }
        if (cur != null) Text("${if (now?.actualClose != null) "Close" else "Live"} ${cur.fmt()} (${curPct.pct()})", color = if ((curPct ?: 0.0) >= 0) Up else Down, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
        RangeBar(f, cur)
        Row { Meta(f.rangeLow.fmt(0)); Spacer(Modifier.weight(1f)); Meta("grey prev · cyan call · colour live"); Spacer(Modifier.weight(1f)); Meta(f.rangeHigh.fmt(0)) }
    }
}

@Composable
fun RangeBar(f: Idx, cur: Double?) {
    val lo0 = f.rangeLow ?: return
    val hi0 = f.rangeHigh ?: return
    val pc = f.prevClose ?: return
    var lo = min(lo0, pc); var hi = max(hi0, pc)
    if (cur != null) { lo = min(lo, cur); hi = max(hi, cur) }
    val pad = (hi - lo) * 0.08
    val L = lo - pad; val H = hi + pad
    Canvas(Modifier.fillMaxWidth().height(30.dp)) {
        fun x(v: Double) = ((v - L) / (H - L)).toFloat() * size.width
        drawRoundRect(Color(0xFF0D1B28), cornerRadius = CornerRadius(12f, 12f))
        drawRoundRect(Cyan.copy(alpha = 0.22f), topLeft = Offset(x(lo0), size.height * 0.28f), size = Size(x(hi0) - x(lo0), size.height * 0.44f), cornerRadius = CornerRadius(8f, 8f))
        fun mark(v: Double?, c: Color, w: Float) { if (v != null) drawRect(c, topLeft = Offset(x(v) - w / 2, 2f), size = Size(w, size.height - 4f)) }
        mark(pc, Dim, 5f)
        mark(f.predClose, Cyan, 5f)
        if (cur != null) mark(cur, if (cur >= pc) Up else Down, 8f)
    }
}

/* ---------------- Agents ---------------- */

@Composable
fun AgentsScreen(vm: MainViewModel) {
    val e = vm.ui.latest
    LazyColumn(Modifier.fillMaxSize(), contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            SectionTitle("Agent network · mp-a2a/1")
            Meta(if (e != null) "Replaying ${e.type} run of ${e.runIst} IST" else "Waiting for the first run")
        }
        item {
            Panel { AgentNetwork(e, Modifier.fillMaxWidth().height(360.dp)) }
        }
        item {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Meta("● ok", Up); Meta("● degraded", Warn); Meta("● failed", Down); Meta("● idle", Idle); Meta("● message", Cyan)
            }
        }
        items(e?.agents ?: emptyList()) { a ->
            Panel {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(10.dp).background(statusColor(a.status), RoundedCornerShape(50)))
                    Spacer(Modifier.width(8.dp))
                    Text("${a.id} · ${a.role ?: ""}", fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    Meta("${a.status} · ${a.artifacts} items · conf ${a.confidence?.toInt() ?: "—"}")
                }
                a.notes?.let { Meta(it) }
            }
        }
        if (e != null && e.messages.isNotEmpty()) item {
            Panel {
                SectionTitle("Message log")
                e.messages.forEach { m -> Meta("${m.from} → ${m.to} · ${m.task ?: ""} · ${m.status ?: ""}", Ink) }
            }
        }
    }
}

/* ---------------- Ask ---------------- */

private val PRESETS = listOf(
    "Give me today's briefing in four sentences.",
    "Which drivers matter most for Bank Nifty and why?",
    "How reliable is this forecast? What data was missing?",
    "How accurate have the forecasts been so far?"
)

@Composable
fun AskScreen(vm: MainViewModel, onMic: () -> Unit) {
    var text by remember { mutableStateOf("") }
    val list = rememberLazyListState()
    LaunchedEffect(vm.chat.size, vm.thinking) { if (vm.chat.isNotEmpty()) list.animateScrollToItem(vm.chat.size) }
    Column(Modifier.fillMaxSize().imePadding().padding(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                SectionTitle("Ask Rambo")
                Meta("Answers come only from what the agents filed to the ledger.")
            }
            if (vm.chat.isNotEmpty()) TextButton(onClick = { vm.clearChat() }) { Text("Clear") }
        }
        if (vm.prefs.apiKey.isBlank()) Meta("Add your Anthropic API key in Settings to ask questions.", Warn)
        LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = list, verticalArrangement = Arrangement.spacedBy(8.dp), contentPadding = androidx.compose.foundation.layout.PaddingValues(vertical = 10.dp)) {
            if (vm.chat.isEmpty()) item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Meta("Try one:")
                    PRESETS.forEach { p -> AssistChip(onClick = { vm.ask(p) }, label = { Text(p, fontSize = 13.sp) }) }
                }
            }
            items(vm.chat.toList()) { t ->
                val mine = t.role == "user"
                Row(Modifier.fillMaxWidth(), horizontalArrangement = if (mine) Arrangement.End else Arrangement.Start) {
                    Text(
                        t.text, fontSize = 15.sp,
                        modifier = Modifier
                            .fillMaxWidth(0.88f)
                            .background(if (mine) Color(0xFF0F2233) else Color(0xFF081A14), RoundedCornerShape(12.dp))
                            .border(1.dp, if (mine) Line else Color(0xFF13392D), RoundedCornerShape(12.dp))
                            .padding(10.dp)
                    )
                }
            }
            if (vm.thinking) item { Meta("Rambo is thinking…", Cyan) }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledIconButton(onClick = onMic, modifier = Modifier.size(52.dp)) {
                Icon(painterResource(R.drawable.ic_mic), contentDescription = "Speak your question")
            }
            OutlinedTextField(
                value = text, onValueChange = { text = it }, modifier = Modifier.weight(1f),
                placeholder = { Text("Ask about today's call…") }, maxLines = 3
            )
            Button(onClick = { vm.ask(text); text = "" }, enabled = !vm.thinking && text.isNotBlank()) { Text("Ask") }
        }
    }
}

/* ---------------- Ledger ---------------- */

@Composable
fun LedgerScreen(vm: MainViewModel) {
    val ui = vm.ui
    LazyColumn(Modifier.fillMaxSize(), contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            SectionTitle("Track record")
            val last = ui.evals.lastOrNull()?.eval
            val r = last?.rolling
            if (last == null || r == null) Meta("No scored day yet. The first evaluation runs at 16:03 IST on the next trading day.")
            else {
                Text("${r.n} scored days · direction hit ${((r.dirHitRate ?: 0.0) * 100).toInt()}% · mean close error ${r.maeClosePct.fmt()}% · range coverage ${((r.rangeCoverage ?: 0.0) * 100).toInt()}%", fontSize = 15.sp)
                last.lesson?.let { Meta("Latest lesson: $it") }
            }
            Spacer(Modifier.height(8.dp))
            SectionTitle("Ledger")
            Meta("Source: github.com/${vm.prefs.repo}")
        }
        items(ui.rows) { r ->
            Panel {
                Row {
                    Text("${r.tradeDate} · ${r.type}", fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    Meta(r.runIst.takeLast(5) + (r.grade?.let { " · $it" } ?: ""))
                }
                Meta("Nifty call ${r.niftyPred.fmt()}" + (r.niftyNow?.let { " · now/close ${it.fmt()}" } ?: ""), Ink)
                r.summary?.let { Meta(it) }
            }
        }
    }
}

/* ---------------- Settings ---------------- */

@Composable
fun SettingsScreen(vm: MainViewModel) {
    val p = vm.prefs
    var key by remember { mutableStateOf(p.apiKey) }
    var repo by remember { mutableStateOf(p.repo) }
    var model by remember { mutableStateOf(p.model) }
    var speak by remember { mutableStateOf(p.speakAnswers) }
    var notify by remember { mutableStateOf(p.notify) }
    var saved by remember { mutableStateOf(false) }
    LazyColumn(Modifier.fillMaxSize().imePadding(), contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Panel {
                SectionTitle("Claude backend")
                Meta("Rambo answers through the Anthropic API. The key is stored encrypted on this phone only and is sent only to api.anthropic.com.")
                OutlinedTextField(key, { key = it; saved = false }, Modifier.fillMaxWidth(), label = { Text("Anthropic API key") },
                    singleLine = true, visualTransformation = PasswordVisualTransformation())
                Prefs.MODELS.forEach { (id, label) ->
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth().clickable { model = id; saved = false }) {
                        RadioButton(selected = model == id, onClick = { model = id; saved = false }); Text(label)
                    }
                }
            }
        }
        item {
            Panel {
                SectionTitle("Voice and alerts")
                Row(verticalAlignment = Alignment.CenterVertically) { Text("Speak Rambo's answers", Modifier.weight(1f)); Switch(speak, { speak = it; saved = false }) }
                Row(verticalAlignment = Alignment.CenterVertically) { Text("Notify on each new run", Modifier.weight(1f)); Switch(notify, { notify = it; saved = false }) }
                Meta("Checks the ledger every 15 minutes on weekdays from 08:30 to 17:00 IST.")
            }
        }
        item {
            Panel {
                SectionTitle("Ledger source")
                OutlinedTextField(repo, { repo = it; saved = false }, Modifier.fillMaxWidth(), label = { Text("GitHub repo (owner/name)") }, singleLine = true)
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                Button(onClick = {
                    p.apiKey = key; p.repo = repo; p.model = model; p.speakAnswers = speak; p.notify = notify
                    saved = true; vm.refresh()
                }) { Text("Save") }
                OutlinedButton(onClick = { vm.ask("Give me a one-sentence status check.") }) { Text("Test Claude") }
                if (saved) Meta("Saved", Up)
            }
        }
        item { Meta("Rambo is a personal tool. Analysis only, not investment advice.") }
    }
}
