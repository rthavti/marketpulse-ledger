package com.rthavti.rambo

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.rthavti.rambo.ai.RamboBrain
import com.rthavti.rambo.ai.Turn
import com.rthavti.rambo.ai.Voice
import com.rthavti.rambo.data.Entry
import com.rthavti.rambo.data.IndexRow
import com.rthavti.rambo.data.LedgerRepo
import com.rthavti.rambo.data.Prefs
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class UiState(
    val loading: Boolean = true,
    val error: String? = null,
    val online: Boolean = true,
    val rows: List<IndexRow> = emptyList(),
    val day: List<Entry> = emptyList(),
    val evals: List<Entry> = emptyList(),
    val lastSync: String? = null
) {
    val forecast: Entry? get() = day.lastOrNull { it.type == "PREMARKET" } ?: day.lastOrNull { it.type == "PREVIEW" } ?: day.lastOrNull()
    val latest: Entry? get() = day.lastOrNull()
}

class MainViewModel(app: Application) : AndroidViewModel(app) {
    val prefs = Prefs(app)
    private val repo = LedgerRepo(prefs)
    private val brain = RamboBrain()
    val voice = Voice(app)

    var ui by mutableStateOf(UiState())
        private set
    val chat = mutableStateListOf<Turn>()
    var thinking by mutableStateOf(false)
        private set

    init { refresh() }

    fun refresh() {
        viewModelScope.launch {
            ui = ui.copy(loading = true, error = null)
            try {
                val (rows, fresh) = repo.index()
                val (day, evals) = repo.latestDay(rows)
                rows.firstOrNull()?.let { prefs.lastSeenKey = it.key }
                ui = UiState(
                    loading = false, online = fresh, rows = rows, day = day, evals = evals,
                    lastSync = SimpleDateFormat("HH:mm", Locale.getDefault()).format(Date())
                )
            } catch (e: Exception) {
                ui = ui.copy(loading = false, error = "Could not reach the ledger: ${e.message}")
            }
        }
    }

    fun ask(question: String) {
        val q = question.trim()
        if (q.isEmpty() || thinking) return
        chat.add(Turn("user", q))
        thinking = true
        viewModelScope.launch {
            val answer = try {
                val sys = brain.systemPrompt(ui.day, ui.evals)
                brain.ask(prefs.apiKey, prefs.model, sys, chat.toList())
            } catch (e: Exception) {
                "⚠ " + (e.message ?: "Something went wrong.")
            }
            chat.add(Turn("assistant", answer))
            thinking = false
            if (prefs.speakAnswers && !answer.startsWith("⚠")) voice.speak(answer)
        }
    }

    fun clearChat() { chat.clear(); voice.stop() }

    override fun onCleared() {
        voice.shutdown()
        super.onCleared()
    }
}
