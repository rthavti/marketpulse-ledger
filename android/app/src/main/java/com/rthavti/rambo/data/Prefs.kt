package com.rthavti.rambo.data

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

class Prefs(context: Context) {
    private val plain: SharedPreferences = context.getSharedPreferences("rambo", Context.MODE_PRIVATE)
    private val secure: SharedPreferences = try {
        val key = MasterKey.Builder(context).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build()
        EncryptedSharedPreferences.create(
            context, "rambo_secure", key,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
        )
    } catch (t: Throwable) {
        context.getSharedPreferences("rambo_secure_fallback", Context.MODE_PRIVATE)
    }

    var apiKey: String
        get() = secure.getString("anthropic_key", "") ?: ""
        set(v) = secure.edit().putString("anthropic_key", v.trim()).apply()

    var model: String
        get() = plain.getString("model", MODELS.first().first) ?: MODELS.first().first
        set(v) = plain.edit().putString("model", v).apply()

    var repo: String
        get() = plain.getString("repo", DEFAULT_REPO) ?: DEFAULT_REPO
        set(v) = plain.edit().putString("repo", v.trim().ifEmpty { DEFAULT_REPO }).apply()

    var speakAnswers: Boolean
        get() = plain.getBoolean("speak", true)
        set(v) = plain.edit().putBoolean("speak", v).apply()

    var notify: Boolean
        get() = plain.getBoolean("notify", true)
        set(v) = plain.edit().putBoolean("notify", v).apply()

    var lastSeenKey: String
        get() = plain.getString("last_seen", "") ?: ""
        set(v) = plain.edit().putString("last_seen", v).apply()

    var cachedIndex: String
        get() = plain.getString("cache_index", "") ?: ""
        set(v) = plain.edit().putString("cache_index", v).apply()

    fun cachedEntry(path: String): String? = plain.getString("cache:$path", null)
    fun cacheEntry(path: String, json: String) = plain.edit().putString("cache:$path", json).apply()

    companion object {
        const val DEFAULT_REPO = "rthavti/marketpulse-ledger"
        val MODELS = listOf(
            "claude-haiku-5-5" to "Haiku 5.5 · fastest, cheapest",
            "claude-sonnet-5-5" to "Sonnet 5.5 · balanced",
            "claude-opus-5-5" to "Opus 5.5 · deepest"
        )
    }
}
