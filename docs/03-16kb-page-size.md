# 16 KB page size

**Symptom:** the app works on every device you own, and on a specific class of newer device it dies instantly at startup:

```
java.lang.UnsatisfiedLinkError: dlopen failed:
    "/data/app/~~.../lib/arm64/libfoo.so" is not 16 KB aligned
```

Or nothing that clear — just an immediate native abort in a tombstone, with no Java frame you recognise.

**This is the one you cannot reproduce locally**, because your emulator and your test phones use 4 KB pages. It reaches production because it passed everything.

## What changed

Android is moving to 16 KB memory pages. Apps with native code that target API 36 must load correctly on those devices. A shared library whose `LOAD` segments are aligned to 4 KB (`2**12`) cannot be mapped when the page size is 16 KB, and the loader refuses it.

Java/Kotlin-only apps are unaffected — but "Java-only" is a claim to verify, not assume. Third-party AARs ship native code all the time: image loaders, crypto, database engines, analytics, ML, video, React Native and Flutter bridges.

## Find out whether it applies to you

Look at the artifact Play receives, not the source tree:

```bash
unzip -l app-release.aab | grep '\.so$'
```

Then check alignment:

```bash
./tools/check_so_alignment.sh app/build/outputs/bundle/release/app-release.aab
```

Manually, per library:

```bash
llvm-readelf --program-headers libfoo.so | grep LOAD
```

You want the alignment column to read `2**14` (16384). `2**12` (4096) is the broken case.

## Fixing your own libraries

NDK **r28 and newer** aligns to 16 KB by default. That is the whole fix, if you can move.

On an older NDK, pass the flag:

```gradle
externalNativeBuild {
    cmake {
        arguments += listOf("-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON")
        cppFlags += "-Wl,-z,max-page-size=16384"
    }
}
```

If your own C/C++ assumes a page size anywhere, stop hardcoding 4096 and ask at runtime:

```c
long page = sysconf(_SC_PAGESIZE);
```

## Fixing libraries you did not build

You cannot. A prebuilt `.so` from a vendor has to be replaced with a 16 KB-aligned build from that vendor. Practical order of attack:

1. Update the dependency — most active projects have shipped aligned builds already.
2. If the project is dormant, look for a fork or an open issue.
3. If neither exists, you have a real decision to make: drop the dependency, or do not ship to 16 KB devices.

Find this out in week one. It is a product decision with a lead time, not a build flag.

## Testing it for real

Static alignment checks are necessary but not sufficient. Boot a 16 KB image:

- Android Studio's device manager offers a 16 KB page size system image for recent API levels.
- Some Pixel developer builds can be switched into 16 KB mode.

Then run a real session, not just the launcher screen. Native libraries are often loaded lazily, on the screen that actually uses them.

## Reference

- [Support 16 KB page sizes](https://developer.android.com/guide/practices/page-sizes)
