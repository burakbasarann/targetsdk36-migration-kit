package com.example.legacy

import android.app.Activity
import android.content.Intent
import android.content.IntentFilter
import android.os.Bundle
import android.os.Environment

class MainActivity : Activity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = 0
        window.setNavigationBarColor(0)
        registerReceiver(BootReceiver(), IntentFilter("com.example.CUSTOM"))
        val dir = Environment.getExternalStorageDirectory()
        startService(Intent(this, SyncService::class.java))
    }

    override fun onBackPressed() {
        super.onBackPressed()
    }
}
