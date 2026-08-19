# Permissions, intents and receivers

Less dramatic than the other pages: mostly Play review friction and quiet breakage rather than crashes.

## android:exported

Any `activity`, `service`, `receiver` or `provider` with an `<intent-filter>` must declare `android:exported`. Required since API 31, but projects carried forward on an old target still hit it at build time.

```xml
<receiver
    android:name=".BootReceiver"
    android:exported="false">
    <intent-filter>
        <action android:name="android.intent.action.BOOT_COMPLETED" />
    </intent-filter>
</receiver>
```

Default to `false`. `true` is a decision: it means another app on the device may invoke this component, and you are now responsible for validating whatever it sends you.

## Runtime-registered receivers

On API 34+ a receiver registered in code for a non-system broadcast needs an explicit export flag, or it throws:

```kotlin
ContextCompat.registerReceiver(
    context,
    receiver,
    IntentFilter("com.example.CUSTOM"),
    ContextCompat.RECEIVER_NOT_EXPORTED,
)
```

Use `RECEIVER_EXPORTED` only for broadcasts that genuinely come from other apps.

## Explicit is the default now

An implicit intent that resolves to a component inside your own app is increasingly blocked. Address your own components directly:

```kotlin
// fragile
context.sendBroadcast(Intent("com.example.ACTION_DONE"))

// durable
context.sendBroadcast(
    Intent("com.example.ACTION_DONE").apply {
        setPackage(context.packageName)
        component = ComponentName(context, ResultReceiver::class.java)
    }
)
```

Worth internalising even where the platform still tolerates the loose form. A broadcast that "works on the emulator and not on the device" is almost always this — plus `FLAG_INCLUDE_STOPPED_PACKAGES` when the receiving app has never been launched since install.

## Ordered broadcast priority

Manifest-declared receivers no longer get to influence ordering through `android:priority`. If your design depended on one receiver seeing a broadcast before another, or on `abortBroadcast()`, that design needs replacing with an explicit sequence you control.

## Exact alarms

`SCHEDULE_EXACT_ALARM` is user-revocable and scrutinised in review.

- The user set an alarm, timer or calendar reminder — `USE_EXACT_ALARM` is the correct, non-revocable declaration.
- Anything else — you almost certainly want `WorkManager`, or `setAndAllowWhileIdle` with a window.

Always check before scheduling:

```kotlin
if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
    !alarmManager.canScheduleExactAlarms()) {
    // fall back; do not assume, and do not crash
}
```

Also note that alarms can be coalesced with others. If exact timing matters, do not rely on `setRepeating` — it is inexact by design on modern platform versions, and two alarms scheduled close together may be delivered as one.

## All-files access

`MANAGE_EXTERNAL_STORAGE` needs a Play policy declaration and is refused for most app categories. `MediaStore`, the Storage Access Framework, or app-specific directories cover nearly every legitimate case.

## Reference

- [Behaviour changes: Android 16](https://developer.android.com/about/versions/16/behavior-changes-16)
- [Schedule exact alarms](https://developer.android.com/develop/background-work/services/alarms/schedule)
