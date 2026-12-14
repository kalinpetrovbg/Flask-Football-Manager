# PythonManager Android
A Trusted Web Activity (TWA) using the existing HTTPS deployment. Android 8+ (API 26), target Android 16 (API 36). No separate backend.

## Install from the browser
Open https://pythonmanager.duckdns.org/ on Android and use Install app / Add to Home screen. The PWA runs standalone once the server update is deployed. Internet is required.

## Build
Use JDK 17, Android SDK 36, Build Tools 35.0.0 or newer, Gradle 8.13 and Python with Pillow. From the repository root:

```sh
python -m pip install 'Pillow>=11.3,<13'
python android/generate_icon.py
gradle -p android :app:assembleDebug :app:bundleRelease
```

Debug APK: android/app/build/outputs/apk/debug/app-debug.apk.
Release bundle: android/app/build/outputs/bundle/release/app-release.aab (unsigned unless signing is configured).
CI artifacts are available under the Android build job in GitHub Actions. Debug APKs use a temporary debug certificate and are for testing, not distribution. Different debug keys may require uninstalling an earlier APK.

## Full-screen verification and release signing
TWA requires Digital Asset Links. Until the installed certificate is trusted, the browser may display a URL bar. Use a private release/upload key (never commit it). For local release builds set ANDROID_KEYSTORE_PATH, ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS and ANDROID_KEY_PASSWORD in your environment. The build workflow optionally uses matching GitHub secrets plus ANDROID_KEYSTORE_BASE64 (base64 keystore file) instead of a local path. Set the server environment variable ANDROID_SHA256_CERT_FINGERPRINTS to the installed app signing certificate SHA-256 fingerprint (colon-separated hexadecimal). Multiple fingerprints may be comma-separated. Use the Play App Signing certificate for a Play-distributed app, not merely the upload certificate. Restart the Flask service after changing configuration and verify https://pythonmanager.duckdns.org/.well-known/assetlinks.json returns the correct package and fingerprint. Debug fingerprints are not trusted automatically. The APK/AAB is not a Play Store listing; developer account, signing, privacy/data safety disclosures, app review and rights to club assets must be handled before publication.

## Test
Check login, lineup, full match, tournaments, multiplayer, offline notice and Android back navigation on a real device. Web updates are served by the existing application; Android binary changes require a new package. Push notifications are not implemented.
