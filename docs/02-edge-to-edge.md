# Edge-to-edge enforcement

**Symptom:** nothing crashes. The app just looks wrong. The bottom navigation bar sits under the system navigation bar, the last row of a list cannot be scrolled into view, a FAB is half off-screen, and the status bar text is unreadable against your header.

This is the change most likely to reach production unnoticed, because no test fails.

## What changed

Apps targeting API 35 already drew edge-to-edge by default, but could opt out:

```xml
<item name="android:windowOptOutEdgeToEdgeEnforcement">true</item>
```

**When you target 36 that opt-out is ignored.** The window is edge-to-edge, permanently. Anything that was relying on the system insets being subtracted for you is now drawing underneath the system bars.

Related: `Window.setStatusBarColor()` and `Window.setNavigationBarColor()` are deprecated and do nothing from API 35. Calls to them are dead code that looks like it works.

## The fix, in Views

Consume the insets on the root, and pass the rest down:

```kotlin
ViewCompat.setOnApplyWindowInsetsListener(binding.root) { view, windowInsets ->
    val bars = windowInsets.getInsets(
        WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()
    )
    view.updatePadding(
        left = bars.left,
        top = bars.top,
        right = bars.right,
        bottom = bars.bottom,
    )
    WindowInsetsCompat.CONSUMED
}
```

For a scrolling list you usually want the content to scroll *under* the bars while remaining reachable, which means padding the list rather than the container:

```kotlin
recyclerView.clipToPadding = false
recyclerView.updatePadding(bottom = bars.bottom)
```

## The fix, in Compose

```kotlin
Scaffold { innerPadding ->
    LazyColumn(
        contentPadding = innerPadding,
        modifier = Modifier.fillMaxSize(),
    ) { /* ... */ }
}
```

`Scaffold` already gives you the insets — the common bug is ignoring `innerPadding` and then wondering why the last item hides behind the navigation bar. When you are not using `Scaffold`, `Modifier.safeDrawingPadding()` is the blunt correct default.

## Drawing your own bar background

Since the colour setters are no-ops, put a scrim behind the system bar area yourself:

```kotlin
Box(
    Modifier
        .fillMaxWidth()
        .windowInsetsTopHeight(WindowInsets.statusBars)
        .background(MaterialTheme.colorScheme.surface.copy(alpha = 0.85f))
)
```

And control the icon colour through the appearance controller rather than the bar colour:

```kotlin
WindowCompat.getInsetsController(window, window.decorView)
    .isAppearanceLightStatusBars = !isDarkTheme
```

## Checklist for review

- Bottom navigation, tab bars, FABs, snackbars — all reachable
- Last item of every scrolling list reachable
- Light theme **and** dark theme
- Gesture navigation **and** 3-button navigation (the 3-button bar is taller — it exposes the bug the gesture bar hides)
- Landscape, where the cutout and navigation bar move to the side
- A device with a display cutout

## Reference

- [Edge-to-edge enforcement in Android 15+](https://developer.android.com/about/versions/15/behavior-changes-15#edge-to-edge)
- [Display content edge-to-edge](https://developer.android.com/develop/ui/views/layout/edge-to-edge)
