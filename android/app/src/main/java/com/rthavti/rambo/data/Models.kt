package com.rthavti.rambo.data

import org.json.JSONArray
import org.json.JSONObject

internal fun JSONObject.dbl(key: String): Double? =
    if (!has(key) || isNull(key)) null else optDouble(key).takeIf { !it.isNaN() }

internal fun JSONObject.str(key: String): String? =
    if (!has(key) || isNull(key)) null else optString(key)

internal inline fun <T> JSONArray?.mapObjects(f: (JSONObject) -> T): List<T> {
    if (this == null) return emptyList()
    val out = ArrayList<T>(length())
    for (i in 0 until length()) optJSONObject(i)?.let { out.add(f(it)) }
    return out
}

fun unwrapUrl(u: String?): String? {
    if (u == null) return null
    val m = Regex("google\\.com/url\\?q=([^&]+)").find(u) ?: return u
    return java.net.URLDecoder.decode(m.groupValues[1], "UTF-8")
}

data class IndexRow(
    val type: String, val tradeDate: String, val runIst: String, val path: String,
    val summary: String?, val confidence: Double?, val niftyPred: Double?, val niftyNow: Double?,
    val grade: String?, val score: Double?
) { val key get() = "$tradeDate|$type|$runIst" }

data class Idx(
    val prevClose: Double?, val predOpen: Double?, val predClose: Double?, val rangeLow: Double?,
    val rangeHigh: Double?, val bias: String?, val probUp: Double?, val live: Double?, val liveTs: String?,
    val dayOpen: Double?, val dayHigh: Double?, val dayLow: Double?, val actualClose: Double?, val status: String?
) {
    val current: Double? get() = actualClose ?: live
    val predPct: Double? get() = if (predClose != null && prevClose != null && prevClose != 0.0) (predClose - prevClose) / prevClose * 100 else null
    val curPct: Double? get() { val c = current; return if (c != null && prevClose != null && prevClose != 0.0) (c - prevClose) / prevClose * 100 else null }
}

data class Driver(val factor: String, val theme: String?, val direction: String, val weight: String, val evidence: String?, val url: String?)
data class AgentInfo(val id: String, val role: String?, val status: String, val artifacts: Int, val confidence: Double?, val notes: String?)
data class AgentMsg(val from: String, val to: String, val task: String?, val status: String?)
data class Check(val id: String, val pass: Boolean, val detail: String?)
data class Rolling(val n: Int, val dirHitRate: Double?, val maeClosePct: Double?, val rangeCoverage: Double?)
data class Eval(val score: Double?, val grade: String?, val lesson: String?, val rolling: Rolling?)

data class Entry(
    val type: String, val tradeDate: String, val runIst: String, val indices: Map<String, Idx>,
    val drivers: List<Driver>, val agents: List<AgentInfo>, val messages: List<AgentMsg>,
    val staleRejected: Int, val conflicts: Int, val checks: List<Check>, val confidence: Double?,
    val summary: String?, val eval: Eval?, val vix: Double?, val raw: JSONObject
) {
    companion object {
        val INDEX_KEYS = listOf("NIFTY" to "Nifty 50", "BANKNIFTY" to "Bank Nifty", "SENSEX" to "Sensex")

        fun parse(o: JSONObject): Entry {
            val idx = o.optJSONObject("indices") ?: JSONObject()
            val map = INDEX_KEYS.associate { (k, _) ->
                val j = idx.optJSONObject(k) ?: JSONObject()
                k to Idx(
                    j.dbl("prev_close"), j.dbl("pred_open"), j.dbl("pred_close"), j.dbl("range_low"), j.dbl("range_high"),
                    j.str("bias"), j.dbl("prob_up"), j.dbl("live"), j.str("live_ts_ist"), j.dbl("day_open"),
                    j.dbl("day_high"), j.dbl("day_low"), j.dbl("actual_close"), j.str("status")
                )
            }
            val g = o.optJSONObject("guardrails") ?: JSONObject()
            val ev = o.optJSONObject("eval")
            val eval = ev?.let { e ->
                val r = e.optJSONObject("rolling")
                Eval(e.dbl("score"), e.str("grade"), e.str("lesson"),
                    r?.let { Rolling(it.optInt("n"), it.dbl("dir_hit_rate"), it.dbl("mae_close_pct"), it.dbl("range_coverage")) })
            }
            return Entry(
                type = o.optString("type"), tradeDate = o.optString("trade_date"), runIst = o.optString("run_ist"),
                indices = map,
                drivers = o.optJSONArray("drivers").mapObjects {
                    Driver(it.optString("factor"), it.str("theme"), it.optString("direction", "0"), it.optString("weight", "low"), it.str("evidence"), unwrapUrl(it.str("source_url")))
                },
                agents = o.optJSONArray("agents").mapObjects {
                    AgentInfo(it.optString("id"), it.str("role"), it.optString("status", "idle"), it.optInt("artifacts"), it.dbl("confidence"), it.str("notes"))
                },
                messages = o.optJSONArray("messages").mapObjects {
                    AgentMsg(it.optString("from"), it.optString("to"), it.str("task"), it.str("status"))
                },
                staleRejected = g.optInt("stale_rejected"), conflicts = g.optInt("conflicts"),
                checks = g.optJSONArray("checks").mapObjects { Check(it.optString("id"), it.optBoolean("pass"), it.str("detail")) },
                confidence = o.dbl("confidence"), summary = o.str("summary"), eval = eval,
                vix = o.optJSONObject("flows")?.dbl("india_vix"), raw = o
            )
        }
    }
}

fun parseIndex(text: String): List<IndexRow> =
    JSONObject(text).optJSONArray("entries").mapObjects {
        IndexRow(it.optString("type"), it.optString("trade_date"), it.optString("run_ist"), it.optString("path"),
            it.str("summary"), it.dbl("confidence"), it.dbl("nifty_pred_close"), it.dbl("nifty_now"), it.str("grade"), it.dbl("score"))
    }
