package com.klippeye.app

import android.app.Activity
import android.content.ContentValues
import android.content.Context
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.webkit.CookieManager
import android.webkit.MimeTypeMap
import android.widget.Toast
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.URL

/** Downloading the Raspberry's files (configuration files, logs) into the phone's Download folder. */
object Downloads {
    private const val CONNECT_TIMEOUT_MS = 5000
    private const val READ_TIMEOUT_MS = 30000
    private const val MAX_FILE_NAME = 120

    /** Downloads `rawUrl` (relative to the dashboard or complete) and saves it in Download as `requestedName`. */
    fun start(activity: Activity, scope: CoroutineScope, currentUrl: String, rawUrl: String?, requestedName: String?) {
        val base = URL(currentUrl)
        val target = try {
            URL(base, rawUrl ?: "")
        } catch (e: Exception) {
            null
        }
        // Only files of the dashboard's own origin (scheme, host and port, app 1.10.0): no blob:, data:, other sites or other services
        if (target == null || !Addresses.sameOrigin(target.toString(), currentUrl)) {
            Toast.makeText(activity, R.string.download_not_supported, Toast.LENGTH_LONG).show()
            return
        }
        val fileName = cleanFileName(if (requestedName.isNullOrBlank()) target.path.substringAfterLast('/') else requestedName)
        Toast.makeText(activity, activity.getString(R.string.download_started, fileName), Toast.LENGTH_SHORT).show()
        scope.launch {
            val outcome = withContext(Dispatchers.IO) { runCatching { saveToDownloads(activity, target, fileName) } }
            outcome.onSuccess { savedAs ->
                Toast.makeText(activity, activity.getString(R.string.download_saved, savedAs), Toast.LENGTH_LONG).show()
            }.onFailure { error ->
                Toast.makeText(activity, activity.getString(R.string.download_failed, error.message ?: error.javaClass.simpleName), Toast.LENGTH_LONG).show()
            }
        }
    }

    /** The name without path separators or characters the phone does not accept in a file name. */
    private fun cleanFileName(raw: String): String {
        val name = raw.replace(Regex("[\\\\/:*?\"<>|\\u0000-\\u001f]"), "_").trim().take(MAX_FILE_NAME)
        return if (name.isEmpty() || name.all { it == '.' }) "download" else name
    }

    private fun saveToDownloads(context: Context, url: URL, fileName: String): String {
        val connection = Certificates.open(context, url)
        connection.connectTimeout = CONNECT_TIMEOUT_MS
        connection.readTimeout = READ_TIMEOUT_MS
        // With the password on (KlippEye 1.2.0) the Raspberry wants the login token: it is the WebView's cookie
        CookieManager.getInstance().getCookie(url.toString())?.let { connection.setRequestProperty("Cookie", it) }
        try {
            val code = connection.responseCode
            if (code !in 200..299) throw IOException("HTTP $code")
            return connection.inputStream.use { input -> writeToDownloads(context, fileName, input) }
        } finally {
            connection.disconnect()
        }
    }

    /**
     * Android 10+: in the public Download folder through MediaStore (no permission); a name already taken becomes
     * "name (1).ext". Before Android 10 the public folder would need a permission: the file goes into the app's own Download
     * folder (Android/data/com.klippeye.app/files/Download). -> where it was saved, to tell the person.
     */
    private fun writeToDownloads(context: Context, fileName: String, input: InputStream): String {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val extension = fileName.substringAfterLast('.', "").lowercase()
            // A type that does not match the extension would make Android add another one (.cfg would become .cfg.txt)
            val mimeType = MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension) ?: "application/octet-stream"
            val values = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
                put(MediaStore.MediaColumns.MIME_TYPE, mimeType)
                put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
            val uri = context.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: throw IOException("Download folder not available")
            try {
                val output = context.contentResolver.openOutputStream(uri) ?: throw IOException("the file cannot be written")
                output.use { input.copyTo(it) }
                context.contentResolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
            } catch (e: Exception) {
                context.contentResolver.delete(uri, null, null) // nothing half-written
                throw e
            }
            val savedName = context.contentResolver.query(uri, arrayOf(MediaStore.MediaColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
                if (cursor.moveToFirst()) cursor.getString(0) else null
            }
            return "Download/" + (savedName ?: fileName)
        }

        val folder = context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: throw IOException("storage not available")
        folder.mkdirs()
        val dot = fileName.lastIndexOf('.')
        val stem = if (dot > 0) fileName.substring(0, dot) else fileName
        val extension = if (dot > 0) fileName.substring(dot) else ""
        var file = File(folder, fileName)
        var copy = 1
        while (file.exists()) {
            file = File(folder, "$stem ($copy)$extension")
            copy++
        }
        FileOutputStream(file).use { input.copyTo(it) }
        return file.absolutePath
    }
}
