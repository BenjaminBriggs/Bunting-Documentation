# Overrides, Debug UI & Testing

Tools for forcing flag values while you develop: local overrides, the built-in SwiftUI debug views, and the preview factory for previews and tests. None of this touches the backend; everything here is local to the device.

## Local overrides

An override replaces a flag's value on this device. It takes precedence over every variant and default (see [evaluation precedence](../../concepts/bucketing-and-evaluation.md)), and it applies even before a configuration has loaded. All override methods are synchronous:

```swift
// Set an override
Bunting.shared.setOverride("store/use_new_paywall_design", value: true)

// Clear one override (setOverride(key, value: nil) does the same)
Bunting.shared.clearOverride("store/use_new_paywall_design")

// Clear all overrides
Bunting.shared.clearAllOverrides()

// Inspect what is set
let overrides: [String: OverrideValue] = Bunting.shared.getAllOverrides()
```

!!! warning "Known issue"
    Overrides saved on an earlier launch load in the background after `configure`, after the cached configuration. Changing overrides from code before that load finishes, for example right after `configure` in your app's `init`, wipes the saved ones: setting an override saves only the new one to `UserDefaults` and the saved ones are then never loaded, and clearing one (`clearOverride`, or `setOverride` with `nil`) saves an empty set. **Workaround:** don't clear overrides from code at launch. If you set overrides there, set every override you depend on, and don't rely on overrides saved from `BuntingDebugView` in the same build.

The value's Swift type must match the accessor that reads the flag:

| Flag type | Pass a |
|---|---|
| `bool` | `Bool` |
| `int` | `Int` |
| `double` | `Double` (write `1.0`, not `1`) |
| `string` | `String` |
| `date` | `Date` |
| `json` | `String` holding the JSON text |

An override whose type doesn't match is ignored, and the flag evaluates normally. A value of any other type (an array, for example) isn't stored, and it isn't a no-op either: `setOverride` treats it like `nil`, deleting any existing override for that key, in memory and in `UserDefaults`, and it still fires [`didChangeOverride(flagKey:value:)`](advanced.md#observe-lifecycle-events) with the value you passed.

Overrides are saved to `UserDefaults.standard` under the key `bunting.overrides`, so they survive relaunches. Overrides are not reflected in the [config fingerprint](advanced.md#config-fingerprint).

!!! note "Number overrides after a relaunch"
    Overrides are restored from `UserDefaults` by inspecting each stored number. An `int` override of `0` or `1`, or a `double` override with a whole-number value such as `2.0`, comes back as a different type after the app relaunches, and then no longer applies. Set it again after relaunching.

!!! warning
    The SDK has no access control for overrides or the debug UI. Gate them behind your own build flags or entitlement checks; see [Gate behind DEBUG builds](#gate-behind-debug-builds).

### When views pick up an override

An override applies from the next read, but setting or clearing one doesn't re-render anything. `Bunting` keeps its overrides out of observation, so `setOverride`, `clearOverride` and `clearAllOverrides` change no property SwiftUI tracks. A view that is already on screen shows the new value the next time SwiftUI re-renders it for another reason, such as appearing again or a change to other state it reads.

`BuntingDebugView` reloads its own flag list after each override change, so the debug view itself is up to date at once; the rest of your UI isn't. If a screen must update immediately, re-render it yourself, for example by changing your own observable state from [`didChangeOverride(flagKey:value:)`](advanced.md#observe-lifecycle-events).

### Test each branch of an experiment

To check every experience an A/B test or rollout can produce before you ship, override the flag with each value in turn:

```swift
#if DEBUG
Bunting.shared.setOverride("onboarding/flow_type", value: "streamlined_onboarding")
// ...exercise the streamlined flow...
Bunting.shared.setOverride("onboarding/flow_type", value: "classic_onboarding")
// ...exercise the classic flow...
Bunting.shared.clearOverride("onboarding/flow_type")
#endif
```

To see which bucket the device itself lands in, reset its identity instead; see [Device identity](advanced.md#device-identity).

## BuntingInfoView

A read-only screen: a searchable list of every flag in the loaded configuration, grouped by namespace, with its current value. An info button opens a details sheet with the environment, config version, publish date, signature status, config source (fetched, cache or seed), the [config fingerprint](advanced.md#config-fingerprint) with a copy button (on iOS, macOS and visionOS), the last successful fetch time, the ETag and the device's local ID. Pull to refresh re-reads the SDK's current state; it doesn't start a fetch.

```swift
import SwiftUI
import Bunting

struct SettingsView: View {
    var body: some View {
        NavigationStack {
            BuntingInfoView()
        }
    }
}
```

It changes nothing, so it is reasonable to expose in an internal settings screen.

## BuntingDebugView

Everything in `BuntingInfoView`, plus:

- per-flag override controls, with an indicator on overridden flags;
- **Clear all** overrides, with a confirmation;
- in the details sheet: an environment picker (it calls [`setEnvironment(_:)`](advanced.md#switch-environment-at-runtime)), **Reset Identity** with a confirmation, and a refresh button that calls `refresh()` (still subject to `min_interval_seconds`).

```swift
import SwiftUI
import Bunting

struct DebugMenuView: View {
    var body: some View {
        NavigationStack {
            BuntingDebugView()
        }
    }
}
```

Both views list flags from the configuration that is loaded at runtime, so they work without codegen. They read the instance from `@Environment(\.bunting)`.

The details sheet both views open is public as `BuntingDetailsSheet`, for a debug screen of your own; you pass it the values to show and the actions to offer. Its parameters are in the API reference (DocC) in the package.

## Gate behind DEBUG builds

Render the debug UI behind a build flag so it never ships to production users. A toolbar button that presents it as a sheet:

```swift
struct ContentView: View {
    @State private var showingDebugPanel = false

    var body: some View {
        NavigationStack {
            MainView()
                #if DEBUG
                .toolbar {
                    ToolbarItem {
                        Button("Flags") { showingDebugPanel = true }
                    }
                }
                .sheet(isPresented: $showingDebugPanel) {
                    NavigationStack { BuntingDebugView() }
                }
                #endif
        }
    }
}
```

## SwiftUI previews

`Bunting.preview(...)` creates a self-contained instance that never touches the network, Keychain, `UserDefaults` or disk. Build a configuration in memory and inject it into the environment:

```swift
#Preview {
    MyFeatureView()
        .environment(\.bunting, .preview(
            configuration: BuntingConfiguration(
                configVersion: "2026-01-01.1",
                flags: [
                    "feature/new_design": Flag(
                        type: .boolean,
                        description: nil,
                        development: EnvironmentConfig(default: .boolean(true), variants: []),
                        beta: EnvironmentConfig(default: .boolean(true), variants: []),
                        production: EnvironmentConfig(default: .boolean(false), variants: [])
                    )
                ]
            ),
            overrides: ["feature/other": .bool(true)]
        ))
}
```

The full signature is `preview(configuration:environment:context:overrides:localID:customAttributes:)`; every parameter has a default, and `environment` defaults to `.development`. On a preview instance:

- `refresh()` does nothing;
- overrides live in memory only;
- `resetIdentity()` picks a new identity in memory and never throws;
- test and rollout bucketing is deterministic, because `localID` defaults to a fixed UUID (pass your own to explore other buckets);
- `configSource` is `.seed` when you pass a configuration, and `signatureVerified` is `false`.

`BuntingInfoView` and `BuntingDebugView` read `\.bunting`, so the same injection previews the debug UI with realistic data.

!!! note
    Previews that reach `Bunting.shared` directly don't crash. The Xcode Previews host bundle never contains your `BuntingConfig.plist`, so `shared` logs an error and serves call-site defaults; the preview renders the unconfigured state.

## Unit tests

`Bunting.preview(...)` works in unit tests too: pass the instance to the code under test and you get deterministic evaluation with no I/O.

For code that reads `Bunting.shared`, overrides are the simplest lever. They persist in `UserDefaults`, so clear them when the test finishes:

```swift
Bunting.shared.setOverride("feature/new_design", value: true)
// ...exercise the code under test...
Bunting.shared.clearAllOverrides()
```

## Logs

The SDK writes to the unified logging system under the subsystem `com.bunting.sdk`. The `core` category covers configuration and the device identity (Keychain) errors; `config` covers loading the cached config and the bundled seed, including a cache that fails signature re-verification, each entry the decoder skips, and a downloaded config the decoder rejects. Network failures and downloaded configs that fail signature verification aren't logged; they reach you only through the events delegate. Filter Xcode's console or Console.app by the subsystem, or stream it on a Mac:

```bash
log stream --level info --predicate 'subsystem == "com.bunting.sdk"'
```

For fetch results and the other lifecycle events, implement [`BuntingEventsDelegate`](advanced.md#observe-lifecycle-events).

## Example apps

The SDK repository has two example apps:

- [`Example/`](https://github.com/BenjaminBriggs/Bunting-Swift/tree/main/Example): an iOS app showing configuration, typed accessors and `@BuntingFlag`, manual refresh, and both debug views, running from a bundled seed.
- [`ExampleLocal/`](https://github.com/BenjaminBriggs/Bunting-Swift/tree/main/ExampleLocal): a harness that fetches, verifies and evaluates real configs published by an admin running on your machine.

Each folder's README explains how to run it.

## Next steps

- [Events, Identity & Advanced](advanced.md): override change events, identity resets, the config fingerprint
- [Reading Flags](reading-flags.md): how reads resolve once overrides are cleared
- [Troubleshooting](../../reference/troubleshooting.md): flags stuck on defaults, signature failures, stale configs
