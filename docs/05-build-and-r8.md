# Build, R8 and release

The unglamorous half of the migration. Most of the lost time lives here, not in the behaviour changes.

## Order matters

Do these as separate commits, in this order, and build in between:

1. AGP
2. Gradle wrapper
3. Kotlin plugin, then whatever the Kotlin bump forces
4. `compileSdk = 36`
5. `targetSdk = 36`

Steps 1–4 produce **compile** errors. Step 5 produces **runtime** behaviour changes. Doing them in one commit means you cannot tell which category a failure belongs to, and that is the difference between an afternoon and three days.

Minimums for API 36: AGP 8.9+, Gradle 8.11+.

## R8 after a target bump

Bumping the target and dependencies changes what R8 sees. Two things bite.

### Missing keep rules

Libraries that reflect on your classes need keep rules, and a dependency bump can change what needs keeping. The symptom is a release-only `ClassNotFoundException` or `NoSuchMethodException` — or, more insidiously, a model that deserialises into all-null fields because its field names were obfuscated while the JSON keys were not.

```proguard
-keepclassmembers class com.example.model.** { <fields>; }
```

The durable fix for serialisation is to annotate every field with its wire name rather than relying on the field name surviving. A model where some fields are annotated and some are not is the worst case: it works in debug, and in release you get a partially populated object with no error anywhere.

### Heap exhaustion

A larger dependency graph makes R8 need more memory. `assembleRelease` failing inside `minifyReleaseWithR8` with an `OutOfMemoryError` is a Gradle JVM problem, not a code problem:

```properties
# gradle.properties
org.gradle.jvmargs=-Xmx6144m -XX:MaxMetaspaceSize=1024m
```

If you switch branches often and the project's `gradle.properties` keeps reverting, put it in `~/.gradle/gradle.properties` instead — that overrides the project file and survives checkouts.

## Archive the mapping file

```
app/build/outputs/mapping/release/mapping.txt
```

Without the mapping for the exact build users are running, your first post-migration crash report is unreadable. Upload it to Play or Crashlytics, and keep a copy in your CI artifacts. This is the cheapest thing you can do to make the following week survivable.

To read a stack trace you already have:

```bash
retrace mapping.txt obfuscated_trace.txt
```

## Verify before you upload

```bash
./gradlew clean bundleRelease
python tools/api36_audit.py . --fail-on high
./tools/check_so_alignment.sh app/build/outputs/bundle/release/app-release.aab
```

Then install the **release** build on a real device and use it. Debug builds hide R8 problems entirely, which is exactly the class of bug that reaches users.

## Rollout

- Internal testing track first — Play validates the target level at upload, so this catches configuration mistakes for free
- Staged rollout, starting small
- Compare crash-free rate against the pre-migration baseline, not against zero
- Keep the previous version ready to resume rollout on

## Reference

- [Android Gradle Plugin release notes](https://developer.android.com/build/releases/gradle-plugin)
- [Shrink, obfuscate and optimize your app](https://developer.android.com/build/shrink-code)
