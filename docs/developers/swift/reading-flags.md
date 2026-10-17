# Reading Flags

How to read flag values from the Swift SDK: the synchronous accessors for each flag type, SwiftUI integration, and refresh behaviour.

## Synchronous accessors

Flag reads are **synchronous** and `@MainActor`-isolated. Never `await` a flag read. Bunting supports six flag types: bool, string, int, double, date (ISO 8601), and json. Each has its own accessor:

```swift
// Bool
let showNewPaywall = Bunting.shared.bool("store/use_new_paywall_design", default: false)

// String
let headline = Bunting.shared.string("onboarding/headline_copy", default: "Welcome")

// Int
let maxUploads = Bunting.shared.int("features/max_upload_size", default: 25)

// Double
let discount = Bunting.shared.double("pricing/intro_discount", default: 0.10)

// Date (ISO 8601 UTC instant in the artifact)
let deadline = Bunting.shared.date("campaign/end_date", default: .distantFuture)

// JSON (returned as Data; decode with JSONDecoder)
if let data = Bunting.shared.jsonData("layout/home_sections") {
    let sections = try? JSONDecoder().decode(HomeSections.self, from: data)
}
```

These methods are synchronous because `Bunting` is a `@MainActor` `@Observable` class that works from in-memory snapshots of its underlying actors. Snapshots are updated asynchronously on launch and after each refresh, so reads never block on network I/O.

Flag keys use the `namespace/snake_case` format defined in the admin; see [Flags and variants](../../concepts/flags-and-variants.md). For compile-time-checked accessors instead of string keys, see [Typed Accessors & Plugins](codegen.md).

### Defaults are required

Every accessor takes a `default:` argument (except `jsonData`, which returns an optional). The default is returned when the flag doesn't exist or no config is available at all:

```swift
// Won't compile
let message = Bunting.shared.string("ui/message")

// Correct
let message = Bunting.shared.string("ui/message", default: "Hello")
```

The SDK never returns an uninitialised value: when no fetched, cached, or seed config is available, reads fall back to these call-site defaults. See [Bucketing and evaluation](../../concepts/bucketing-and-evaluation.md) for the full evaluation order and fallback cascade.

## Use flags in SwiftUI

`Bunting` is `@Observable`, so a view reading from `Bunting.shared` in its `body` automatically re-renders when the config refreshes or an override changes:

```swift
struct PaywallView: View {
    var body: some View {
        if Bunting.shared.bool("store/use_new_paywall_design", default: false) {
            NewPaywallView()
        } else {
            LegacyPaywallView()
        }
    }
}
```

### Via the environment key

The `@Environment(\.bunting)` key provides access through the SwiftUI environment, avoiding prop drilling in large view hierarchies:

```swift
struct PaywallView: View {
    @Environment(\.bunting) private var bunting

    var body: some View {
        if bunting.bool("store/use_new_paywall_design", default: false) {
            NewPaywallView()
        }
    }
}
```

!!! note
    The `\.bunting` environment default latches `Bunting.shared` on first read. Configure Bunting before any view reads it; see [Installation & Configuration](installation.md).

For injecting an in-memory instance into previews and tests, see [Overrides, Debug UI & Testing](debugging.md).

## Refresh the configuration

The SDK fetches on launch and automatically calls `refresh()` on foreground transitions:

- **iOS / tvOS / visionOS:** `UIApplication.willEnterForegroundNotification`
- **macOS:** `NSApplication.willBecomeActiveNotification`
- **watchOS:** no automatic observer; call `refresh()` manually where appropriate.

`refresh()` is `async` and rate-limited: if `min_interval_seconds` has not elapsed since the last fetch, it returns immediately without a network call.

```swift
// Await it if you need to know when it completes
await Bunting.shared.refresh()
```

Do not `await` flag reads after a refresh; reads stay synchronous. The `@Observable` conformance re-renders dependent views automatically once the new config snapshot is applied.

## Synchronous vs async at a glance

| Operation | Sync or async |
|---|---|
| `bool/string/int/double/date/jsonData` | Synchronous (`@MainActor`) |
| `setOverride/clearOverride/clearAllOverrides` | Synchronous |
| `configVersion`, `publishedAt`, `signatureVerified`, `configSource`, `localID` | Synchronous |
| `refresh()` | `async` |
| `resetIdentity()` | `async` |
| `Bunting.configure(...)` | Synchronous (throws) |

The distinction matters for SwiftUI: flag reads belong in `body` as plain property accesses; `refresh()` and `resetIdentity()` belong in `.task {}` or `Button` async actions.

## Next steps

- [Typed Accessors & Plugins](codegen.md): replace string keys with generated properties
- [Overrides, Debug UI & Testing](debugging.md): force values locally while developing
- [Bucketing and evaluation](../../concepts/bucketing-and-evaluation.md): how a read resolves to a value
