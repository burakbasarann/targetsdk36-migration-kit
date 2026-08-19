package com.example.legacy

import android.app.Notification
import android.app.Service
import android.content.Intent
import android.os.IBinder

class SyncService : Service() {
    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val notification = Notification()
        startForeground(1, notification)
        return START_STICKY
    }
}
