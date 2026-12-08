package com.motionsalt.slipassistant.core

const val HOUR_MS = 3_600_000L
const val WARN_FIRST_MS = 8 * HOUR_MS
const val WARN_SECOND_MS = 10 * HOUR_MS

object SessionClock {
    fun elapsed(startedMs: Long, nowMs: Long): Long = (nowMs - startedMs).coerceAtLeast(0)
    /** 0 = no warning, 1 = about 8 hours, 2 = about 10 hours. */
    fun warningLevel(elapsedMs: Long): Int = when { elapsedMs >= WARN_SECOND_MS -> 2; elapsedMs >= WARN_FIRST_MS -> 1; else -> 0 }
    fun format(elapsedMs: Long): String {
        val m = elapsedMs / 60_000
        return if (m >= 60) "${m / 60} h ${m % 60} min" else "$m min"
    }
    fun warningText(level: Int): String? = when (level) {
        1 -> "Your session has been running for about 8 hours. Colab may end it soon. Finish what you are doing."
        2 -> "About 10 hours so far. The session can end any time now. Save your codes."
        else -> null
    }
    const val CONNECT_NOTICE = "Colab sessions end after a few hours (up to about 12 hours on the free plan). When you're done, tap Disconnect to free the GPU. It also lets go by itself after 30 minutes without chatting."
}
