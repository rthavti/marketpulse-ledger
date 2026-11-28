package com.rthavti.rambo.work

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.rthavti.rambo.MainActivity
import com.rthavti.rambo.R
import com.rthavti.rambo.data.LedgerRepo
import com.rthavti.rambo.data.Prefs
import java.util.Calendar
import java.util.TimeZone
import java.util.concurrent.TimeUnit

/** Checks the ledger every 15 minutes during IST market hours and notifies on each new agent run. */
class SyncWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {

    override suspend fun doWork(): Result {
        val prefs = Prefs(applicationContext)
        if (!prefs.notify) return Result.success()
        val ist = Calendar.getInstance(TimeZone.getTimeZone("Asia/Kolkata"))
        val dow = ist.get(Calendar.DAY_OF_WEEK)
        val minutes = ist.get(Calendar.HOUR_OF_DAY) * 60 + ist.get(Calendar.MINUTE)
        if (dow == Calendar.SATURDAY || dow == Calendar.SUNDAY || minutes < 8 * 60 + 30 || minutes > 17 * 60) return Result.success()
        return try {
            val (rows, fresh) = LedgerRepo(prefs).index()
            val newest = rows.firstOrNull() ?: return Result.success()
            if (fresh && newest.key != prefs.lastSeenKey) {
                if (prefs.lastSeenKey.isNotEmpty()) notifyRun(applicationContext, newest.type, newest.runIst, newest.summary ?: "New MarketPulse entry")
                prefs.lastSeenKey = newest.key
            }
            Result.success()
        } catch (e: Exception) {
            Result.retry()
        }
    }

    companion object {
        const val CHANNEL = "rambo_runs"

        fun schedule(context: Context) {
            val req = PeriodicWorkRequestBuilder<SyncWorker>(15, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork("rambo-sync", ExistingPeriodicWorkPolicy.KEEP, req)
        }

        fun createChannel(context: Context) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                val ch = NotificationChannel(CHANNEL, "Rambo market runs", NotificationManager.IMPORTANCE_HIGH)
                ch.description = "Forecast at 08:35, hourly checks and the 16:03 evaluation"
                context.getSystemService(NotificationManager::class.java).createNotificationChannel(ch)
            }
        }

        fun notifyRun(context: Context, type: String, runIst: String, text: String) {
            if (Build.VERSION.SDK_INT >= 33 &&
                ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
            val title = when (type) {
                "PREMARKET" -> "Rambo · today's forecast"
                "HOURLY" -> "Rambo · ${runIst.takeLast(5)} check"
                "EOD" -> "Rambo · prediction vs actual"
                "PREVIEW" -> "Rambo · preview"
                else -> "Rambo · alert"
            }
            val pi = PendingIntent.getActivity(
                context, 0, Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
            )
            val n = NotificationCompat.Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_rambo)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(NotificationCompat.BigTextStyle().bigText(text))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .build()
            NotificationManagerCompat.from(context).notify((type + runIst).hashCode(), n)
        }
    }
}
