# KlippEye Android app

To install and use the app, see the [user guide, chapter 7](../docs/GUIDE.md#7-the-android-app). This page is for people who
build or change it.

The app is a full-screen window (WebView) on the dashboard that runs on the Raspberry, with the KlippEye icon and splash,
push notifications, file downloads and updates that install from the dashboard. Its version is the number in
[`VERSION`](VERSION).

```
android/
  VERSION                 the version number: the only place the version is set
  build.gradle, settings.gradle, gradle.properties, gradlew, gradle/   the Gradle project (`gradlew` pins Gradle 8.5)
  app/build.gradle        versionName and versionCode come from VERSION; signs when it finds the key (see "Signing")
  app/src/main/java/com/klippeye/app/
      MainActivity.kt     the window, the search for an address, the update
      DashboardBridge.kt  the bridge with the dashboard (KlippEyeApp)
      Downloads.kt        saving the Raspberry's files into Download
      Addresses.kt        the Raspberry's addresses (home network, ZeroTier/VPN)
      Printers.kt         the other printers opened in the app
      Certificates.kt     the Raspberry's own HTTPS certificate (pinning)
      AppUpdate.kt        checks, download and verification of the update's APK (plain Java)
      AppInstaller.kt     installed version, "Install unknown apps" permission, Android's installer
      PushSettings.kt     how the notifications reach this phone (Firebase or ntfy)
      NtfyListenerService.kt   the ntfy listener and the receiver that starts it again after boot
      Notifications.kt, KlippEyeMessagingService.kt   channels and the notifications shown
  app/src/main/res/       icons, splash, colours, themes, texts (values*/strings.xml), file_paths.xml
  app/src/test/           tests of the parts that need no phone (JUnit)
  chiave/klippeye.p12     the signing key, ENCRYPTED (GitHub makes it the first time; see "Signing")
  tools/                  scripts for the icons and for the texts
```

## Name

The internal name is `com.klippeye.app` and the bridge with the dashboard is `KlippEyeApp` (`KlippEyeApp/11` in the user agent).

## Languages

The app's own screens (splash, the "Addresses" window, messages, the names of the notification channels) are in the
app's own thirteen languages and follow the phone's language; English is the default. The texts are written in
`tools/strings_source.py`, which writes `app/src/main/res/values*/strings.xml`:

```
python3 tools/strings_source.py
```

## Version

`VERSION` holds three numbers from 0 to 99 (`1.0.0`, `1.0.1`, `1.2.0`, …). Gradle derives from it:

* `versionName` = the text (`1.0.0`);
* `versionCode` = `major × 10000 + minor × 100 + patch` (`1.0.0` → 10000, `1.2.3` → 10203): it grows with every version, and it is what
  Android compares to know whether an APK is newer.

For a new version **raise the number in `VERSION`**. With a number lower than the published one the workflow stops and says so
(Android never installs an older version over a newer one). A wrong format stops the build with a message.

## How the APK is made

**On GitHub (the normal way).** When something changes in `android/` *and* the number in `VERSION` is new, the workflow
`.github/workflows/app.yml` builds the APK on GitHub's computer, signs it, uploads it to the GitHub release `app-v<version>` (not
marked as the latest release) and commits `apk/version.json` (version, size, SHA-256 fingerprint, signature, the release address).
The Raspberry receives version.json with the normal «Update KlippEye»; the first time a phone asks for the app, the backend downloads
the APK from the release, checks its size and fingerprint and keeps it in `~/printer_data/klippeye/app/`. The backend offers it to the
phone (`/api/app/version`, `/app/KlippEye.apk`) and the dashboard in the app shows «Update the app». A Raspberry without internet
cannot fetch it: the dashboard says why. Until 1.197.0 the APK itself was in `apk/`; a local `apk/KlippEye.apk` is still served first.

To build your own app from a fork (GitHub builds it for free in a public repository):

1. Fork the repository on GitHub and install KlippEye from your fork (`git clone https://github.com/<you>/KlippEye.git ~/klippeye`).
2. Signing key password. Android updates an app only if it is signed with the same key. GitHub creates the key the first time and
   encrypts it with a password you choose: in your repository go to **Settings → Secrets and variables → Actions → New repository
   secret**, name **`KLIPPEYE_CHIAVE_PASSWORD`**, value a long random password (at least 16 characters, on one line; for
   example the output of `openssl rand -base64 24`). Keep it somewhere safe.
3. **Settings → Actions → General → Workflow permissions → Read and write permissions**, so that the workflow can make
   the release and save `apk/version.json`.
4. **Actions → Android app → Run workflow.** After 5 to 10 minutes the app is in the release `app-v<version>` of your
   fork. Update KlippEye from the dashboard and install
   the app from *Settings → Updates → Android app* (uninstall first an app signed with a different key).
5. For a new version of the app, raise the number in `android/VERSION` (for example `1.8.1`); GitHub builds it by itself.

When the workflow stops, it explains why in plain words (a missing secret, a short password, a different key…).

**With Android Studio (to try a change).** *File → Open* and choose this folder (`android`); *Build → Build APK(s)*. Without the key the
APK is a debug one, signed with Android Studio's key: it **cannot** be installed over the one built by GitHub (different signatures),
so the other one must be uninstalled first. `app/google-services.json` (from the Firebase console) is needed only for Firebase notifications;
it must not be committed (it is in `.gitignore`): GitHub's APK uses the secret `GOOGLE_SERVICES_JSON`.

## Signing

Android installs an update only when it is signed with the **same key** as the app it replaces. The key of GitHub's app is
`chiave/klippeye.p12` (PKCS12, alias `klippeye`, RSA 4096, valid 100 years): the workflow makes it the first time and **encrypts it with the
password** in the secret `KLIPPEYE_CHIAVE_PASSWORD` (at least 16 characters). The file is in the (public) repository because every build
needs it: the password is what protects it, so it must be long and random and must never be written in the repository. The folder and the
secret keep their first names: renaming them would break the repositories that already build the app. The workflow gives the password only
to the steps that use it (the one that checks the key and the one that signs the APK: Gradle builds it unsigned, so its dependencies never see the password), the checkout does not leave the token in `.git/config`, and its third-party actions are pinned to a commit.

**The limit of this setup.** Anyone can download the encrypted file, from the repository or from its history, and try passwords on it at
home. A random password of 24 characters or more makes that hopeless; a sentence a person can remember does not. A guessed password
would let whoever guessed it sign an update that phones accept, though the APK still has to reach the phone through the Raspberry.

**Moving the key into a GitHub secret** is the maintainer's decision. It is not done in the code, and it needs
repository secrets only the maintainer can set. Two ways:

1. *Keep the key, change its password.* On a trusted computer, copy `android/chiave/klippeye.p12` and run
   `keytool -importkeystore -srckeystore klippeye.p12 -destkeystore new.p12 -srcstoretype PKCS12 -deststoretype PKCS12
   -srcalias klippeye -destalias klippeye`
   (the old password, then a new random one, the same for the store and the key). Put `new.p12` in `android/chiave/klippeye.p12` and
   write the new password in the secret `KLIPPEYE_CHIAVE_PASSWORD`. Phones keep updating. It does not help against someone who already
   has the old file: it stays in the history with its old password.
2. *A new key that is never in the repository.* Make it with
   `keytool -genkeypair -keystore klippeye.p12 -storetype PKCS12 -alias klippeye -keyalg RSA -keysize 4096 -validity 36500`
   (a random password, the same for the store and the key). Keep the file and the password in a password manager, delete
   `android/chiave/klippeye.p12` from the repository, and change `.github/workflows/app.yml` and `ci/app_ci.py` to write the file from a
   secret (`base64 -w0 klippeye.p12` pasted into it) instead of making and committing it. Every installed app must then be uninstalled and
   installed again, once, and the first run needs «new_key».

* The workflow refuses to publish an APK signed with a key **different** from the published app's (the phones could not update): to
  really change key, delete `chiave/klippeye.p12` and start the workflow by hand with «new_key». The installed apps must then be
  uninstalled and installed again, once.
* To use your own key, put its `.p12` (alias `klippeye`, the same password for the store and the key) in `chiave/klippeye.p12`.
* `app/build.gradle` signs the release build only when it finds the variables `KLIPPEYE_KEYSTORE` (the file's path) and `KLIPPEYE_KEYSTORE_PASSWORD`.

## The app updates itself

The dashboard in the app (Settings → Updates → *Android app*) compares the installed version with the one the backend offers.
The bridge the app gives the page (`window.KlippEyeApp`):

| Call | What it does |
|---|---|
| `appInfo()` | answers `{"version":"1.0.0","code":10000,"canInstall":true}` (`canInstall`: Android already allows «Install unknown apps») |
| `updateApp(path, version, sha256, size, secret)` | downloads `/app/KlippEye.apk` from the backend and opens Android's installer; all values are the backend's, as text |
| `window.klippeyeAppUpdate({stato, ...})` | the answer, called by the app: `scarico` (downloading, `fatto` and `totale` in bytes), `permesso` (waiting for the permission), `installazione` (installer open), `errore` (`messaggio`, in the phone's language) |

The names of the bridge (calls, fields, values) are shared with every dashboard version, old and new: they never change.

From app 1.9.0 every call is refused (it answers `refused` or `{}`) unless the window's page has the origin of the address the app
connected to: same scheme, host and port. A redirect or a link that leaves the dashboard no longer keeps the bridge working. Android gives the
bridge to every frame and does not say which one calls. So from app 1.10.0 the three calls that change where the app goes,
`setCertificate(fingerprint, secret)`, `setAddresses(local, external, secret)` and `switchPrinter(json, secret)`, also need a secret,
and from app 1.10.4 (`KlippEyeApp/11`) every call but `appInfo` takes it as its last argument (`saveUrl`, `getAddresses`, `updateApp`,
`notifySetup`, `notifyState`, `setFullscreen`, …). The dashboard sends it to the other calls only at level 11 and up, so an older app can still
be asked to update. The secret is a random value made once per app process, which the app writes into the dashboard's page as `window.__klippeyeSecret` before
the page's own scripts run (`androidx.webkit`'s document-start script, limited to the dashboard's origin; on an older WebView it is
written when the page starts and finishes loading). A page in a cross-origin frame (the «Web page» camera) cannot read it. A
same-origin frame (the proxied `/webcam` page) can, which is accepted: it is the Raspberry's own page.

What the app checks **before** installing (`AppUpdate.kt`, tested by `AppUpdateTest`):

1. the address is the backend it is connected to (same protocol, address and port) and the path is exactly `/app/KlippEye.apk`;
2. the version is newer than the installed one;
3. the downloaded file has the announced size and SHA-256 fingerprint; a different, cut or bigger file is thrown away (nothing half-written);
4. a file already downloaded and identical (while the permission was being granted, say) is used again;
5. the file is this app (app 1.10.0): the same package name, the announced version and the same signing key as the installed app
   (`AppInstaller.isUpdateOf`). Android itself compares signatures only within one package name, so without this check an APK
   with another name would install as a separate app. A file that fails is deleted and the dashboard says it is damaged.


Then Android always asks to confirm before installing. The «Install unknown apps» permission
(`REQUEST_INSTALL_PACKAGES`) is granted once: the app opens the right Android page and, back from it, goes on by itself.
With Samsung's Auto Blocker on the permission cannot be granted (switch it off first). The downloaded APK is in `cache/updates/` (the only
folder shared with the installer, `res/xml/file_paths.xml`) and is deleted at the next start. After the installation Android closes the
app: open it again from its icon.

A dashboard in another WebView, or in an app whose `appInfo` fails, has no `updateApp`: the «Android app» block offers the APK in the
Download folder, to install by hand.

## The Raspberry's addresses

There are no built-in addresses: at the first start the app asks for the Raspberry's local IP (the same address used to open the printer's
web page in the browser) and, optionally, the external one (ZeroTier, VPN). Then it tries two rounds, local and external in turn (2.5 s
per attempt); the first that answers wins, otherwise it shows «Try again» and «Addresses». The addresses can also be chosen in the
dashboard's Settings menu, which passes them to the app with `setAddresses`. `setAddresses` accepts only private networks (10.x,
172.16-31.x, 192.168.x, 100.64-127.x, `.local`/`.lan` names...; not `localhost`, where another app on the phone could listen): a page
shown in a frame of the dashboard (the «Web page» camera) must not be able to send the app to an outside site.
When the local address stops answering after it was found, the app looks for KlippEye at the external address again before loading
it (app 1.10.0), so a pinned address is never loaded over http.

For each address the app looks for KlippEye in this order: `https://address/` and nothing else when it knows the Raspberry's certificate
(app 1.9.0: an http answer at a pinned address is not the Raspberry); otherwise `http://address/` (without a port: KlippEye 1.94 with nginx)
and `http://address:8085/`, which is always there. If HTTPS is switched off on the Raspberry while the app has its certificate, the app does not
fall back to http by itself: saving the addresses in the app's «Addresses» window forgets the certificates, and the dashboard gives it again
over http if HTTPS is still on. An address counts only when `api/auth/status` answers as KlippEye (a JSON with
`enabled`): another page may be at the address without a port. The other
printers without a written port are looked for the same way.

## HTTPS (`Certificates.kt`)

KlippEye's HTTPS certificate (1.93) is made by the Raspberry and no authority signs it. The dashboard, as soon as it opens in the app,
passes the certificate's SHA-256 fingerprint with `setCertificate` ("" when HTTPS is off); the app remembers it for that address and from
then on opens the dashboard over https accepting **only** that certificate: in the WebView (`onReceivedSslError`), for downloaded files and
for the app's update. Another certificate is refused. The certificate lasts 800 days (KlippEye 1.201.11); when the Raspberry
makes a new one, the app says it changed and «Addresses», saved, accepts it again.

## Links and the back key

* Only the dashboard's pages (same scheme, address and port) stay in the window: a link to another site, to another port of
  the Raspberry such as a plugin's page (app 1.10.4), to a store, to `ntfy://` or `intent://` opens in the right Android app
  (`shouldOverrideUrlLoading`, for the main page only: a camera in a frame stays inside).
* App 1.10.4: when Android kills the WebView's renderer (low memory after hours of video) the app replaces the WebView and loads the
  dashboard again instead of crashing, so the ntfy listener keeps running. In the background the WebView is paused (`onPause`,
  `pauseTimers`), so the page's pollers and the camera stream stop; they start again when the app comes back.
* The phone's back key asks the dashboard first (`window.klippeyeBack()`): it closes the open guide or dialog, goes back to the previous
  page of the menu or step of the guided set-up; only when there is nothing to close does it go back in the WebView or leave the app.
* `allowBackup="false"`: the app's data (addresses, login cookie) do not end up in Google's backups. The WebView does not open the
  phone's own files as pages (`allowFileAccess` off) and no `content://` address (`allowContentAccess` off, app 1.10.0).
  An `intent://` link loses any flags the page wrote into it.

## Choosing and saving files

* **Upload file**: Android's file picker (`onShowFileChooser`, no extra permission).
* **Download**: `window.KlippEyeApp.saveUrl(address, name)` downloads from the dashboard's own origin (same scheme, host
  and port since app 1.10.0; no other sites or services, `blob:`
  or `data:`) and saves in **Download** (Android 10+ through MediaStore, no permission; a name already taken becomes `name (1).ext`).
  Before Android 10 it goes into `Android/data/com.klippeye.app/files/Download`.

## Push notifications

The app has **no topic written inside**: it asks the Raspberry it is connected to how to receive them (`GET /api/notifications/app`,
from the dashboard, bridge `KlippEyeApp.notifySetup`) and the person chooses with the dashboard's guided set-up (Settings →
Notifications → This phone). In `PushSettings.kt` and `NtfyListenerService.kt`:

* **ntfy** (everyone): `NtfyListenerService` is a foreground service (`specialUse`, the ongoing notification «KlippEye is listening» on
  the `ascolto` channel, the least visible) that reads `<server>/<topics>/json` line by line, reconnects by itself (5 s → 60 s, then, with no network at all, it waits for Android to say one is back) and gets
  the missed messages with `since=<last id>` (one topic) or `since=<time of the latest message among them>` (more topics). With more
  printers there is one connection per server and access token, and the position is kept per topic (app 1.10.5). A printer taken out of
  Settings → Your printers is passed to the app with `notifySetup({"forget": [...]})`, and the app drops its topic. It starts again with the phone and after an update (`BootReceiver`). The Android channel
  comes from the ntfy priority (5 alarms, 4 warnings, 3 print: the same table as `KIND_NTFY` in the notifier). A server over plain
  `http://` is used only on a private network (app 1.10.0): elsewhere it must be `https://`, so the access token never crosses the
  internet in clear text.
* **Firebase** (only the installation of whoever maintains the project): the Raspberry gives the Firebase topic **only when it has the
  key** (`service-account.json`); the app subscribes to it and leaves it when it is gone. The topic is a secret one (`klippeye-fb-…`).
  For the maintainer: `google-services.json` of the Firebase project (Android app `com.klippeye.app`) in the secret
  `GOOGLE_SERVICES_JSON`; the service account key of the same project is `~/printer_data/klippeye/service-account.json` on their own
  Raspberry, with `"topic"` in `notifier.json`. Without Firebase the app is built anyway and uses ntfy.
* Bridge (every call also takes the secret as its last argument): `notifySetup(json)`, `notifyState()`, `askNotificationPermission()`, `askBatteryExemption()`, `openNotificationSettings()`;
  the app tells the page with `window.klippeyeNotifyState(state)`.
* Channels (Settings → Apps → KlippEye → Notifications): `allarmi`, `avvisi`, `stampa`, `ascolto`. Their ids are those of the
  notifier and Android keeps the person's settings under them, so they never change; their names follow the phone's language.
  With the app open, Firebase notifications are shown by `KlippEyeMessagingService`.

The preferences the app stores keep the names of its first versions (`ip_locale`, `ricevi`, `argomento`...), so an update keeps
the addresses and the choices of the phone.

## Icon and splash

The KlippEye logo's colours: light violet accent `#b79cff`, background `#040507` with the dark violet `#7a5cff` fading to black (as in
the dashboard), a glass «pill» for the status. The adaptive icon has the logo's dark violet tile as background and the logo on its own
layer above (also the themed version of Android 13+, in one colour); the splash and the notification use the logo without the tile.
The pictures are made again with `python3 tools/make_icons.py` and `python3 tools/make_notification_icon.py` (Pillow and numpy; the logo
is in `frontend/tools/assets/`: `klippeye_g4.svg` and `klippeye_g4_mono.svg` are the sources, `logo_klippeye.png` in colour and
`logo_klippeye_mono.png` in one colour). Colours in `res/values/colors.xml`, themes in `res/values/` and `res/values-v31/`.

## Tests

```
./gradlew testDebugUnitTest
```

`AppUpdateTest` starts a small server that stands in for the backend (also when it goes wrong: damaged, cut or bigger file, 404, 500) and
tests the checks and the download; `AddressesTest` the addresses, the other printers, the certificate fingerprints and how the
notifications arrive. GitHub runs them, and builds the app, on every pull request (the *Tests* workflow).
