package com.klippeye.app

import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.content.pm.Signature
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import java.io.File

/**
 * The part of the app's update that talks to Android: the installed version, the "Install unknown apps" permission, the
 * installation itself. The rest (checks, download, fingerprint) is in AppUpdate.kt.
 */
object AppInstaller {
    /** The folder in the app's cache where the APK is downloaded; the same as res/xml/file_paths.xml. */
    private const val FOLDER = "updates"
    /** The folder used up to app 1.7 (it is emptied once, so nothing stays in the cache). */
    private const val OLD_FOLDER = "aggiornamenti"

    fun folder(context: Context): File = File(context.cacheDir, FOLDER)

    fun oldFolder(context: Context): File = File(context.cacheDir, OLD_FOLDER)

    /** The version of the installed app: (name, internal number). */
    fun installed(context: Context): Pair<String, Int> {
        @Suppress("DEPRECATION")
        val info = context.packageManager.getPackageInfo(context.packageName, 0)
        @Suppress("DEPRECATION")
        val code = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) info.longVersionCode.toInt() else info.versionCode
        return Pair(info.versionName ?: "?", code)
    }

    /** From Android 8 each app must be allowed to "Install unknown apps"; before, the permission does not exist. */
    fun canInstall(context: Context): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.O || context.packageManager.canRequestPackageInstalls()

    /** Android's page where "Allow from this source" is switched on for KlippEye. */
    fun permissionIntent(context: Context): Intent =
        Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + context.packageName))

    /**
     * App 1.10.0: the downloaded APK is this app (same package name and signers) at the announced version. Android checks the
     * signature only for the same package: an APK with another name would install as a new app under «Update the app».
     */
    fun isUpdateOf(context: Context, file: File, wantedCode: Int): Boolean {
        val manager = context.packageManager
        // Android 9 and 10 read an archive's certificates only with GET_SIGNATURES in the flags: both are passed from 9 on
        @Suppress("DEPRECATION")
        val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) PackageManager.GET_SIGNING_CERTIFICATES or PackageManager.GET_SIGNATURES else PackageManager.GET_SIGNATURES
        @Suppress("DEPRECATION")
        val archive = manager.getPackageArchiveInfo(file.path, flags) ?: return false
        @Suppress("DEPRECATION")
        val own = manager.getPackageInfo(context.packageName, flags)
        return sameApp(
            archive.packageName ?: "", codeOf(archive), signersOf(archive), context.packageName, wantedCode.toLong(), signersOf(own),
            historyOf(archive),
        )
    }

    /**
     * Pure rule of [isUpdateOf] (tested in AppUpdateTest); signers are SHA-256 fingerprints. No signer read: not the same app.
     * A rotated key (v3 lineage) passes when our signers are in the archive's signing history, as Android itself accepts it.
     */
    fun sameApp(
        archivePackage: String, archiveCode: Long, archiveSigners: Set<String>, ownPackage: String, wantedCode: Long, ownSigners: Set<String>,
        archiveHistory: Set<String> = emptySet(),
    ): Boolean =
        archivePackage == ownPackage && archiveCode == wantedCode && archiveSigners.isNotEmpty() && ownSigners.isNotEmpty() &&
            (archiveSigners == ownSigners || archiveHistory.containsAll(ownSigners))

    /** The signers from signingInfo when Android filled it, otherwise from the old `signatures` field. */
    fun pickSigners(signingInfoSigners: List<String>?, legacySigners: List<String>?): Set<String> =
        (signingInfoSigners ?: legacySigners).orEmpty().toSet()

    @Suppress("DEPRECATION")
    private fun codeOf(info: PackageInfo): Long = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) info.longVersionCode else info.versionCode.toLong()

    private fun fingerprints(signatures: Array<Signature>?): List<String>? = signatures?.map { Certificates.fingerprint(it.toByteArray()) }

    @Suppress("DEPRECATION")
    private fun signersOf(info: PackageInfo): Set<String> {
        val current = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) fingerprints(info.signingInfo?.apkContentsSigners) else null
        return pickSigners(current, fingerprints(info.signatures))
    }

    /** The archive's past and current signing certificates (one signer with a rotated key), empty when there is no history. */
    private fun historyOf(info: PackageInfo): Set<String> {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.P) return emptySet()
        val signing = info.signingInfo ?: return emptySet()
        if (signing.hasMultipleSigners() || !signing.hasPastSigningCertificates()) return emptySet()
        return fingerprints(signing.signingCertificateHistory).orEmpty().toSet()
    }

    /** Opens Android's installer on the downloaded file (the person confirms). */
    fun installIntent(context: Context, file: File): Intent {
        val uri = FileProvider.getUriForFile(context, context.packageName + ".updates", file)
        return Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, AppUpdate.APK_MIME_TYPE)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
}
