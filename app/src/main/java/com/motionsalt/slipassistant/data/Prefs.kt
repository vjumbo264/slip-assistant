package com.motionsalt.slipassistant.data

import android.content.Context

class Prefs(ctx: Context) {
    private val sp = ctx.getSharedPreferences("slip_prefs", Context.MODE_PRIVATE)
    var theme: String get() = sp.getString("theme", "dark") ?: "dark"; set(v) = sp.edit().putString("theme", v).apply()
    var onboarded: Boolean get() = sp.getBoolean("onboarded", false); set(v) = sp.edit().putBoolean("onboarded", v).apply()
    var lastUrl: String? get() = sp.getString("url", null); set(v) = sp.edit().putString("url", v).apply()
    var lastToken: String? get() = sp.getString("token", null); set(v) = sp.edit().putString("token", v).apply()
    var workingSlip: String? get() = sp.getString("slip", null); set(v) = sp.edit().putString("slip", v).apply()
    fun clearSession() = sp.edit().remove("url").remove("token").apply()
}
