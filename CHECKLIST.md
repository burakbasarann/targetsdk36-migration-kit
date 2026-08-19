# API 36 migration checklist

Ordered so that each step unblocks the next. Copy into your PR description and tick as you go.

## 0. Before touching targetSdk
- [ ] `python tools/api36_audit.py .` and save the report — this is your baseline
- [ ] Note the current crash-free rate, so you can tell a migration regression from background noise
- [ ] Confirm you can build and install the app *as it is today*
- [ ] Find out whether any third-party AAR ships native code (`unzip -l` your release APK, look for `lib/*/*.so`)

## 1. Toolchain
- [ ] AGP >= 8.9
- [ ] Gradle wrapper >= 8.11
- [ ] Kotlin plugin compatible with the new AGP
- [ ] `compileSdk = 36`
- [ ] Build succeeds with `compileSdk = 36` while `targetSdk` is still old
      (compile errors and behaviour changes are separate problems — solve them separately)

## 2. Now bump the target
- [ ] `targetSdk = 36`
- [ ] Build, install, launch. Fix whatever crashes on launch before reading further.

## 3. Foreground services
- [ ] Every `<service>` used as a foreground service declares `android:foregroundServiceType`
- [ ] Each type has its matching `FOREGROUND_SERVICE_*` permission
- [ ] `startForeground()` passes the type where the API expects it
- [ ] `specialUse` is either replaced with a real type, or has a written justification ready for Play review
- [ ] Tested: service started from background, from a boot receiver, and while the screen is off

## 4. Edge-to-edge
- [ ] `windowOptOutEdgeToEdgeEnforcement` removed
- [ ] Root layouts consume insets (`WindowInsetsCompat` / `Modifier.safeDrawingPadding()`)
- [ ] Bottom navigation, FABs, snackbars and the last item of every scrolling list are reachable
- [ ] `setStatusBarColor` / `setNavigationBarColor` calls removed and replaced with a drawn scrim
- [ ] Checked in both light and dark theme, and with a 3-button navigation bar

## 5. Native code (skip if you ship none)
- [ ] Built with NDK r28+, or `-Wl,-z,max-page-size=16384`
- [ ] `./tools/check_so_alignment.sh <release .aab>` passes
- [ ] Third-party prebuilt `.so` files replaced with 16 KB-aligned vendor builds
- [ ] Smoke-tested on a 16 KB page size device or emulator image

## 6. Permissions, intents, receivers
- [ ] Components with an intent filter declare `android:exported` explicitly
- [ ] `registerReceiver()` passes `RECEIVER_EXPORTED` or `RECEIVER_NOT_EXPORTED`
- [ ] `SCHEDULE_EXACT_ALARM` is justified, swapped for `USE_EXACT_ALARM`, or replaced with WorkManager
- [ ] `MANAGE_EXTERNAL_STORAGE` removed, or the Play policy declaration is filed
- [ ] Manifest receivers no longer rely on ordered-broadcast priority

## 7. Layout and lifecycle
- [ ] Orientation and resizability locks reviewed — API 36 ignores them above 600dp
- [ ] Predictive back verified, or `android:enableOnBackInvokedCallback="false"` set deliberately with a reason
- [ ] `onBackPressed()` overrides migrated to `OnBackPressedDispatcher`

## 8. Release
- [ ] R8 enabled for release, and the `mapping.txt` for this build is archived
      (without it your first post-migration crash report is unreadable)
- [ ] Full regression pass on Android 13, 15 and 16
- [ ] Internal testing track upload accepted by Play
- [ ] Staged rollout, with crash-free rate compared against the baseline from step 0

## 9. After release
- [ ] `python tools/api36_audit.py . --fail-on high` wired into CI so this does not silently regress
- [ ] `check_so_alignment.sh` wired into the release job
