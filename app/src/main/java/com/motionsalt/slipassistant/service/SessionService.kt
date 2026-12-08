package com.motionsalt.slipassistant.service

import android.app.*
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.motionsalt.slipassistant.MainActivity
import com.motionsalt.slipassistant.R
import com.motionsalt.slipassistant.core.SessionClock
import kotlinx.coroutines.*

/** Keeps the process alive while a session is live and shows "Connected, time so far" with a Disconnect action. */
class SessionService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var ticker: Job? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_DISCONNECT -> { SessionBus.onDisconnect?.invoke(); stopSelf(); return START_NOT_STICKY }
            ACTION_STOP -> { stopSelf(); return START_NOT_STICKY }
        }
        val started = intent?.getLongExtra(EXTRA_STARTED, System.currentTimeMillis()) ?: System.currentTimeMillis()
        ensureChannel(this)
        val first = build(this, started)
        if (Build.VERSION.SDK_INT >= 29) startForeground(NOTIF_ID, first, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC) else startForeground(NOTIF_ID, first)
        ticker?.cancel()
        ticker = scope.launch {
            while (isActive) {
                delay(60_000)
                (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).notify(NOTIF_ID, build(this@SessionService, started))
            }
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() { scope.cancel(); super.onDestroy() }

    companion object {
        const val CHANNEL = "session"
        const val NOTIF_ID = 17
        const val ACTION_STOP = "stop"
        const val ACTION_DISCONNECT = "disconnect"
        const val EXTRA_STARTED = "started"

        fun ensureChannel(ctx: Context) {
            if (Build.VERSION.SDK_INT >= 26) {
                val nm = ctx.getSystemService(NOTIFICATION_SERVICE) as NotificationManager
                nm.createNotificationChannel(NotificationChannel(CHANNEL, "AI session", NotificationManager.IMPORTANCE_LOW))
            }
        }

        fun build(ctx: Context, startedMs: Long): Notification {
            val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            val disc = PendingIntent.getService(ctx, 1, Intent(ctx, SessionService::class.java).setAction(ACTION_DISCONNECT), PendingIntent.FLAG_IMMUTABLE)
            val elapsed = SessionClock.format(SessionClock.elapsed(startedMs, System.currentTimeMillis()))
            return NotificationCompat.Builder(ctx, CHANNEL).setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentTitle("Connected").setContentText("Time so far: $elapsed").setOngoing(true).setOnlyAlertOnce(true)
                .setContentIntent(open).addAction(0, "Disconnect", disc).build()
        }

        fun start(ctx: Context, startedMs: Long) {
            val i = Intent(ctx, SessionService::class.java).putExtra(EXTRA_STARTED, startedMs)
            try { if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i) } catch (e: Exception) { /* notification is a convenience, never block the chat */ }
        }
        fun stop(ctx: Context) { try { ctx.stopService(Intent(ctx, SessionService::class.java)) } catch (e: Exception) { } }
    }
}

object SessionBus { @Volatile var onDisconnect: (() -> Unit)? = null }
