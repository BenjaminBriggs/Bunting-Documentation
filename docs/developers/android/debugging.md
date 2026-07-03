# Overrides & Debug UI

The `:bunting-debug` module ships two Compose screens for inspecting and manipulating flags at runtime; they are the Android counterparts to the Swift SDK's `BuntingInfoView` and `BuntingDebugView`.

## The two screens

```kotlin
BuntingInfoScreen()    // read-only: searchable flag list, details sheet, pull-to-refresh
BuntingDebugScreen()   // adds override editing, clear-all, reset identity, environment switch
```

| Screen | Capabilities |
|---|---|
| `BuntingInfoScreen` | Read-only inspector: searchable flag list, per-flag details sheet, pull-to-refresh |
| `BuntingDebugScreen` | Everything above, plus: edit per-flag overrides, clear all overrides, reset identity, switch environment (development / beta / production) |

An override is a local, on-device value that takes precedence over everything in the published config; see [evaluation precedence](../../concepts/bucketing-and-evaluation.md).

Both screens enumerate flags from the loaded configuration at runtime, rather than from a generated `allFlags` list as on Swift; see [Differences from the Swift SDK](differences.md).

## Gate the debug screen

`BuntingDebugScreen` can change what your app does (overrides, environment switch, identity reset), so expose it only in debug builds, for example behind a `BuildConfig.DEBUG` check or by placing the entry point in a debug-only source set.

!!! warning "TODO"
    The README does not document a built-in release-build gate for the debug screens; gating is the integrating app's responsibility as far as the documented behavior goes.

!!! warning "TODO"
    A programmatic override API (the Kotlin equivalent of Swift's `setOverride(...)`) is not documented in the README; the debug screen is the documented way to set overrides.

## Next steps

- [Differences from the Swift SDK](differences.md)
