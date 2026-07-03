# Overrides, Debug UI & Testing

Tools for forcing flag values during development: local overrides, the built-in SwiftUI debug views, and the preview/testing factory. None of this touches the backend; everything here is device-local.

## Local overrides

Overrides bypass evaluation entirely and take highest precedence over every variant and default. They are persisted to `UserDefaults` (so they survive app relaunches) and are intended for development and QA only.

All override methods are **synchronous**:

```swift
// Set an override
Bunting.shared.setOverride("store/use_new_paywall_design", value: true)

// Clear one override
Bunting.shared.clearOverride("store/use_new_paywall_design")

// Clear all overrides
Bunting.shared.clearAllOverrides()
```

Because `Bunting` is `@Observable`, any SwiftUI view reading an overridden flag re-renders immediately when the override changes.

!!! warning
    The SDK provides no access control for overrides or the debug UI, so gate them with your own build flags or entitlement checks (see [Gate behind DEBUG builds](#gate-behind-debug-builds)).

## BuntingInfoView

A read-only SwiftUI view showing the current environment, config version, `publishedAt`, last fetch time, ETag, signature verification status, config source (fetched/cache/seed), and the device identity, with pull-to-refresh support. Safe to expose in a settings screen if you want configuration visibility without override controls:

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

## BuntingDebugView

An interactive panel with everything in `BuntingInfoView` plus:

- Per-flag display grouped by namespace, with set/clear override controls
- Manual refresh trigger
- Clear all overrides (with confirmation)
- Reset identity (with confirmation), which is useful for landing in a different rollout bucket; see [Events, Identity & Advanced](advanced.md)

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

## Gate behind DEBUG builds

Render the debug UI behind a build flag so it never ships to production users:

```swift
#if DEBUG
.sheet(isPresented: $showDebug) {
    NavigationStack { BuntingDebugView() }
}
#endif
```

A common pattern is a toolbar button that presents the panel as a sheet:

```swift
#if DEBUG
NavigationStack {
    YourMainView()
        .toolbar {
            ToolbarItem {
                Button("Flags") { showingDebugPanel = true }
            }
        }
        .sheet(isPresented: $showingDebugPanel) {
            NavigationStack { BuntingDebugView() }
        }
}
#endif
```

## SwiftUI previews

`Bunting.preview(...)` creates a self-contained instance that never touches the network, Keychain, UserDefaults, or disk. Build a configuration in memory and inject it into the environment:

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

On a preview instance:

- `refresh()` is a no-op
- Overrides live in memory only
- Test/rollout bucketing is deterministic (a fixed default `localID`)

`BuntingInfoView` and `BuntingDebugView` read `\.bunting` from the environment, so the same injection previews the debug UI with realistic data.

!!! note
    Previews that reach `Bunting.shared` directly do not crash. The host bundle in Xcode Previews never contains your `BuntingConfig.plist`, so `shared` logs an error and serves call-site defaults; the preview renders the unconfigured state instead of killing the preview agent.

## Unit tests

The same `Bunting.preview(...)` factory works in unit tests to exercise code that takes a `Bunting` instance, with no I/O and deterministic bucketing.

For code that reads `Bunting.shared`, overrides give a simple test pattern:

```swift
// In your test setup
Bunting.shared.setOverride("feature/new_design", value: true)

// Run your tests

// Clean up
Bunting.shared.clearAllOverrides()
```

## Example app

A complete iOS demo app lives in the `Example/` directory of the SDK repo, demonstrating configuration, reading all six flag types, the debug panel with overrides, configuration inspection, and identity management, including how to test different rollout buckets by resetting identity and how to run against a local admin instance.

See the walkthrough at [BenjaminBriggs/Bunting-Swift → Example](https://github.com/BenjaminBriggs/Bunting-Swift/tree/main/Example).

## Next steps

- [Events, Identity & Advanced](advanced.md): override change events, identity resets, config fingerprint
- [Reading Flags](reading-flags.md): how reads resolve once overrides are cleared
- [Troubleshooting](../../reference/troubleshooting.md): flags stuck on defaults, signature failures, stale configs
