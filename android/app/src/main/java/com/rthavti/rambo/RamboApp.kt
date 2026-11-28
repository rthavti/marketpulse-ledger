package com.rthavti.rambo

import android.app.Application
import com.rthavti.rambo.work.SyncWorker

class RamboApp : Application() {
    override fun onCreate() {
        super.onCreate()
        SyncWorker.createChannel(this)
        SyncWorker.schedule(this)
    }
}
