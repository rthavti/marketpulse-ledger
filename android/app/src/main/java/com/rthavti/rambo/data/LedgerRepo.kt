package com.rthavti.rambo.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

class LedgerRepo(private val prefs: Prefs) {

    private fun base() = "https://raw.githubusercontent.com/${prefs.repo}/main/"

    private fun get(url: String): String {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 15000
        c.readTimeout = 20000
        c.setRequestProperty("Cache-Control", "no-cache")
        c.setRequestProperty("User-Agent", "Rambo-Android")
        try {
            val code = c.responseCode
            if (code != 200) throw IllegalStateException("HTTP $code for ${url.substringAfter(".com/")}")
            return c.inputStream.bufferedReader().use { it.readText() }
        } finally {
            c.disconnect()
        }
    }

    /** Newest first. Falls back to the cached copy when offline. */
    suspend fun index(): Pair<List<IndexRow>, Boolean> = withContext(Dispatchers.IO) {
        try {
            val t = get(base() + "ledger/index.json?t=" + System.currentTimeMillis() / 60000)
            prefs.cachedIndex = t
            parseIndex(t) to true
        } catch (e: Exception) {
            val c = prefs.cachedIndex
            if (c.isNotEmpty()) parseIndex(c) to false else throw e
        }
    }

    suspend fun entry(path: String): Entry = withContext(Dispatchers.IO) {
        val text = prefs.cachedEntry(path) ?: try {
            get(base() + path).also { prefs.cacheEntry(path, it) }
        } catch (e: Exception) {
            throw e
        }
        Entry.parse(JSONObject(text))
    }

    /** All entries for the newest trade date, oldest first, plus recent EOD entries for the track record. */
    suspend fun latestDay(rows: List<IndexRow>): Pair<List<Entry>, List<Entry>> {
        if (rows.isEmpty()) return emptyList<Entry>() to emptyList()
        val day = rows.first().tradeDate
        val dayEntries = rows.filter { it.tradeDate == day }.take(12).reversed().mapNotNull { runCatching { entry(it.path) }.getOrNull() }
        val evals = rows.filter { it.type == "EOD" }.take(20).reversed().mapNotNull { runCatching { entry(it.path) }.getOrNull() }
        return dayEntries to evals
    }
}
