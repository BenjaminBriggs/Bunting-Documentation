# Overrides & Debug UI

Tools for forcing flag values while you develop: local overrides, and the two Compose screens in `bunting-debug`. None of this touches the backend; everything here is local to the device.

## Overrides

An override replaces a flag's value on this device. It takes precedence over every variant and default (see [evaluation precedence](../../concepts/bucketing-and-evaluation.md)), and applies even before a configuration has loaded. The override API is on `BuntingClient`:

```kotlin
import com.bunting.Bunting
import com.bunting.storage.OverrideValue

val client = Bunting.instance

// Set an override
client.setOverride("store/use_new_paywall_design", OverrideValue.BoolValue(true))

// Clear one override (setOverride(key, null) does the same)
client.clearOverride("store/use_new_paywall_design")

// Clear all overrides
client.clearAllOverrides()

// Inspect what is set
val overrides: Map<String, OverrideValue> = client.getAllOverrides()
```

Use the `OverrideValue` case that matches the flag's type:

| Flag type | Override value |
|---|---|
| `bool` | `OverrideValue.BoolValue(Boolean)` |
| `int` | `OverrideValue.IntValue(Long)` |
| `double` | `OverrideValue.DoubleValue(Double)` |
| `string` | `OverrideValue.StringValue(String)` |
| `date` | `OverrideValue.DateValue(epochMillis: Long)` |
| `json` | `OverrideValue.StringValue(String)` holding the JSON text |

When the loaded configuration has the flag, the override is matched against the flag's declared type; otherwise against the type of the accessor that reads it. An override of the wrong type is ignored, and the flag evaluates normally.

Overrides are saved to `overrides.json` in the app's files directory, so they survive restarts (see [Where the SDK stores data](advanced.md#where-the-sdk-stores-data)). Each change republishes `Bunting.state` and calls the events listener's `didChangeOverride`. Overrides are not reflected in the [config fingerprint](advanced.md#config-fingerprint).

### Test each branch of an experiment

To check every experience an A/B test or rollout can produce before you ship, override the flag with each value in turn, or reset the device's identity to see which bucket it lands in (see [Reset identity](advanced.md#reset-identity)).

## The two screens

Both screens take an optional `client` (default `Bunting.instance`) and a `modifier`. Because the default is `Bunting.instance`, show them only after `Bunting.configure` has run.

```kotlin
import com.bunting.debug.BuntingDebugScreen
import com.bunting.debug.BuntingInfoScreen

BuntingInfoScreen()    // read-only inspector
BuntingDebugScreen()   // adds override editing and debug actions
```

| Screen | Capabilities |
|---|---|
| `BuntingInfoScreen` | A searchable list of every flag in the loaded configuration, grouped by namespace, with its current value. Pull to refresh calls `refresh()` (still subject to `min_interval_seconds`). A details sheet shows the environment, config version, publish date, signature status, config source, the config fingerprint with a copy button, the last fetch time, the ETag and the local ID. |
| `BuntingDebugScreen` | The same list with a per-flag override editor for each type. Its details sheet adds an environment switcher (development, beta, production), **Refresh**, **Clear all overrides** (with a confirmation) and **Reset identity**. |

Both screens list flags from the configuration loaded at runtime, so they work without the codegen plugin.

## Gate the debug screen

`BuntingDebugScreen` changes what your app does (overrides, environment, identity), and the SDK has no access control for it. Expose it only in debug builds, for example behind a `BuildConfig.DEBUG` check or by placing its entry point in a debug-only source set.

## Next steps

- [Events, Identity & Advanced](advanced.md)
- [Differences from the Swift SDK](differences.md)
