package com.rthavti.rambo.ai

import android.content.Context
import android.speech.tts.TextToSpeech
import java.util.Locale

/** Text-to-speech for Rambo's answers, Indian English voice when available. */
class Voice(context: Context) : TextToSpeech.OnInitListener {
    private var ready = false
    private val tts = TextToSpeech(context.applicationContext, this)

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            val r = tts.setLanguage(Locale("en", "IN"))
            if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) tts.setLanguage(Locale.UK)
            tts.setSpeechRate(1.0f)
            tts.setPitch(0.9f)
            ready = true
        }
    }

    fun speak(text: String) {
        if (ready) tts.speak(text.take(3900), TextToSpeech.QUEUE_FLUSH, null, "rambo")
    }

    fun stop() { if (ready) tts.stop() }
    fun shutdown() = tts.shutdown()
}
