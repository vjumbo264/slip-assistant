package com.motionsalt.slipassistant

import android.app.Application
import com.motionsalt.slipassistant.data.AppDb
import com.motionsalt.slipassistant.data.Prefs
import com.motionsalt.slipassistant.service.SessionService

class SlipApp : Application() {
    val db by lazy { AppDb.create(this) }
    val prefs by lazy { Prefs(this) }
    override fun onCreate() { super.onCreate(); SessionService.ensureChannel(this) }
}
