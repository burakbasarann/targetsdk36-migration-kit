# targetSdk 36 Migration Kit

Tooling and field notes for moving an Android app to **target API 36 (Android 16)** before Google Play's deadline.

From **31 August 2026**, new apps and all app updates must target API 36 to be accepted by Play. Existing listings must target at least API 35 to stay visible to new users on newer devices. An extension can be requested until 1 November 2026.

This repo exists because the bump itself is one line, and everything expensive happens afterwards. The point is to find out *what will break* before you change that line.

```
python tools/api36_audit.py /path/to/your/project
```

```
API 36 migration audit
project: /work/legacy-app

summary: high: 11  medium: 5  low: 5  info: 2

[HIGH] SDK_TARGET_LOW  targetSdk is 33, Google Play requires 36
        at app/build.gradle.kts:10
        From 31 Aug 2026 new apps and updates must target Android 16 (API 36).
        fix: Set targetSdk = 36 and compileSdk = 36, then work through the
             behaviour findings below.

[HIGH] FGS_TYPE_MISSING  Service without foregroundServiceType: .SyncService
        at app/src/main/AndroidManifest.xml:18
        Since API 34 every foreground service needs a declared type. Starting
        one without a matching type throws MissingForegroundServiceTypeException
        at runtime.
        fix: Add android:foregroundServiceType="..." plus the matching
             FOREGROUND_SERVICE_* permission.

[HIGH] NATIVE_16KB  Native code present - 16 KB page size support is required
        Misaligned ELF segments crash at load time on 16 KB devices, and the
        failure does not reproduce on a 4 KB emulator.
...
```

---

## What's here

| Path | What it is |
|---|---|
| `tools/api36_audit.py` | Static auditor. Finds API 36 blockers in a project without building it. No dependencies, Python 3.8+. |
| `tools/check_so_alignment.sh` | Verifies every native library in an APK/AAB is aligned for 16 KB pages. The check that catches the bug you cannot reproduce locally. |
| `CHECKLIST.md` | The migration checklist, in the order that wastes the least time. Paste it into your PR. |
| `docs/` | One file per behaviour change, with the symptom you will actually observe. |
| `samples/legacy-app/` | A deliberately broken project. Run the auditor against it to see every finding fire. |

---

## Usage

```bash
# human-readable report
python tools/api36_audit.py .

# machine-readable, for dashboards or diffing between commits
python tools/api36_audit.py . --json

# CI gate: non-zero exit if anything high severity remains
python tools/api36_audit.py . --fail-on high

# native libraries in the artifact Play will actually receive
./tools/check_so_alignment.sh app/build/outputs/bundle/release/app-release.aab
```

Try it against the sample first, so you know what a full report looks like:

```bash
python tools/api36_audit.py samples/legacy-app
```

### In CI

```yaml
- name: API 36 audit
  run: python tools/api36_audit.py . --fail-on high

- name: Native page-size check
  run: ./tools/check_so_alignment.sh app/build/outputs/bundle/release/app-release.aab
```

---

## What the auditor checks

**Toolchain** — `targetSdk`, `compileSdk`, `minSdk`, AGP version, Gradle wrapper version. You cannot compile against 36 on an old AGP, and that is usually the first hour of the migration.

**Foreground services** — services with no `foregroundServiceType`, types declared without their matching `FOREGROUND_SERVICE_*` permission, and `specialUse` (which Play asks you to justify in writing).

**Manifest hygiene** — components with an intent filter and no `android:exported`, `SCHEDULE_EXACT_ALARM`, `MANAGE_EXTERNAL_STORAGE`, orientation locks that API 36 ignores on large screens.

**Edge-to-edge** — `windowOptOutEdgeToEdgeEnforcement` anywhere in your resources. That opt-out stops working when you target 36.

**Native code** — presence of `.so` files or a native build, which triggers the 16 KB page size requirement.

**Source patterns** — `setStatusBarColor`/`setNavigationBarColor` (no-ops from API 35), `startForeground()` without a type, `setImportantWhileForeground()`, `onBackPressed()` overrides under predictive back, `getExternalStorageDirectory()`, `registerReceiver()` without an export flag.

### What it does not do

It is a static text auditor, not a compiler. It will not find behaviour that only appears at runtime, it cannot see inside third-party AARs, and it does not know about your convention plugins. Every finding is a *place to look*, and `info` findings are reminders rather than defects. A clean report is not a substitute for building the app and running it on an Android 16 device.

---

## Behaviour changes worth reading before you start

- [Foreground service types](docs/01-foreground-services.md) — the most common cause of a crash-on-launch after the bump
- [Edge-to-edge enforcement](docs/02-edge-to-edge.md) — why your bottom bar is suddenly under the navigation bar
- [16 KB page size](docs/03-16kb-page-size.md) — the failure that does not reproduce on your machine
- [Permissions, intents and receivers](docs/04-permissions-and-intents.md)
- [Build, R8 and release](docs/05-build-and-r8.md)

Google's own pages are the authority and should be read alongside these:
[Play target API requirements](https://support.google.com/googleplay/android-developer/answer/11926878),
[Android 16 behaviour changes](https://developer.android.com/about/versions/16/behavior-changes-16),
[16 KB page sizes](https://developer.android.com/guide/practices/page-sizes).

---

## Want it done rather than doing it yourself

If you would rather hand the migration over, I do it as a fixed-scope package:

**[Migrate your Android app to target API 36](https://www.upwork.com/services/product/development-it-migrate-your-android-app-to-target-api-36-for-google-play-compliance-2090082454389827014)** — from $200, 2 day delivery.

Same auditor, same 16 KB alignment check, plus the fixes as a pull request, a signed AAB, and a written report of every change. The baseline audit comes first, before any code moves — so you see what is actually wrong before committing to the rest.

---

## Why I wrote this

I work on Android payment terminals, where a bad release is not a bad review — it is a terminal in a shop that cannot take a card. Most of my time goes on the paths nobody demos: the decline, the timeout, the device-specific failure. Play deadline migrations have the same shape. The bump is trivial; the behaviour changes are where the money goes.

Built by [Burak Başaran](https://github.com/burakbasarann). Corrections and additional findings are welcome — open an issue with the manifest or Gradle snippet that fooled it.

MIT licensed.
