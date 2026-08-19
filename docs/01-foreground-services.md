# Foreground service types

**Symptom:** the app installs and launches fine, then dies the moment some background work starts. Logcat shows:

```
java.lang.RuntimeException: Unable to start service ...
Caused by: android.app.MissingForegroundServiceTypeException:
    Starting FGS without a type
```

Or, subtler: the service starts, runs for a while, and then is killed with no exception at all.

## What changed

Since API 34 every foreground service must declare **what kind of work it does**, in the manifest, and hold the matching permission. Targeting 36 does not introduce the rule — it removes your remaining grace.

Two things must line up:

```xml
<uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
<uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC" />

<service
    android:name=".SyncService"
    android:foregroundServiceType="dataSync"
    android:exported="false" />
```

| Type | Permission |
|---|---|
| `camera` | `FOREGROUND_SERVICE_CAMERA` |
| `connectedDevice` | `FOREGROUND_SERVICE_CONNECTED_DEVICE` |
| `dataSync` | `FOREGROUND_SERVICE_DATA_SYNC` |
| `health` | `FOREGROUND_SERVICE_HEALTH` |
| `location` | `FOREGROUND_SERVICE_LOCATION` |
| `mediaPlayback` | `FOREGROUND_SERVICE_MEDIA_PLAYBACK` |
| `mediaProcessing` | `FOREGROUND_SERVICE_MEDIA_PROCESSING` |
| `mediaProjection` | `FOREGROUND_SERVICE_MEDIA_PROJECTION` |
| `microphone` | `FOREGROUND_SERVICE_MICROPHONE` |
| `phoneCall` | `FOREGROUND_SERVICE_PHONE_CALL` |
| `remoteMessaging` | `FOREGROUND_SERVICE_REMOTE_MESSAGING` |
| `shortService` | none |
| `specialUse` | `FOREGROUND_SERVICE_SPECIAL_USE` |
| `systemExempted` | `FOREGROUND_SERVICE_SYSTEM_EXEMPTED` |

A service may declare several types with `|`. It then needs every corresponding permission.

## The `specialUse` trap

`specialUse` looks like the easy way out and it is the slowest. Play asks you to justify it in review, in writing, and rejects it when a real type would have fitted. If you use it, declare the subtype:

```xml
<service android:name=".OddJobService"
    android:foregroundServiceType="specialUse"
    android:exported="false">
    <property
        android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
        android:value="Long-running settlement reconciliation with a payment host" />
</service>
```

## `dataSync` is capped

`dataSync` foreground services have a **cumulative daily runtime budget** on newer platform versions. When the budget is spent the service is stopped and further starts are refused. If your work is genuinely long-running and periodic, `WorkManager` with an expedited or periodic request is the durable answer, not a longer-lived service.

`shortService` gets a few minutes and cannot be extended. It exists for finish-this-one-thing work, and it cannot be a `dataSync` substitute.

## What to test, not just read

- Start the service **from the background** — the failure mode is different from a foreground start.
- Start it from `BOOT_COMPLETED`. Boot is the most restricted moment in the lifecycle.
- Start it with the screen off. On some OEM builds this is a separate code path, and on POS-style hardware it is where I have seen polling loops silently stop.
- Leave it running long enough to hit the `dataSync` budget, if that is your type.

## Reference

- [Foreground service types are required](https://developer.android.com/about/versions/14/changes/fgs-types-required)
- [Foreground services overview](https://developer.android.com/develop/background-work/services/fgs)
