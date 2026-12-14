# Reading Flags

How to read flag values from the Swift SDK: the synchronous accessors for each flag type, SwiftUI integration, and refresh behavior.

## Synchronous accessors

Flag reads are synchronous and `@MainActor`-isolated: never `await` a flag read. Each of the six flag types has its own accessor:

```swift
// Bool
let showNewPaywall = Bunting.shared.bool("store/use_new_paywall_design", default: false)

// String
let headline = Bunting.shared.string("onboarding/headline_copy", default: "Welcome")

// Int
let maxUploads = Bunting.shared.int("features/max_upload_size", default: 25)

// Double
let discount = Bunting.shared.double("pricing/intro_discount", default: 0.10)

// Date (an ISO 8601 UTC instant in the artifact)
let deadline = Bunting.shared.date("campaign/end_date", default: .distantFuture)

// JSON (returned as Data; decode it yourself)
if let data = Bunting.shared.jsonData("layout/home_sections") {
    let sections = try? JSONDecoder().decode(HomeSections.self, from: data)
}
```

`Bunting` is a `@MainActor` `@Observable` class that evaluates against in-memory snapshots. The snapshots are updated asynchronously at launch and after each refresh, so a read never waits on the network or the disk.

Flag keys are the `namespace/snake_case` identifiers from the dashboard; see [Flags, Variants & Environments](../../concepts/flags-and-variants.md). For compile-time-checked properties instead of string keys, see [Typed Accessors & Plugins](codegen.md).

### What a read returns

Every accessor except `jsonData` takes a `default:`, and you can't omit it. The accessor returns that default when:

- no configuration has loaded yet (no fetched config, cache or bundled seed), or the device identity hasn't loaded from the Keychain;
- the flag doesn't exist in the active configuration, or the SDK skipped it while decoding;
- the flag has a different type from the accessor (for example, an `int` flag read with `double`).

A local [override](debugging.md#local-overrides) of the matching type wins in every one of these cases. Otherwise the value comes from evaluating the flag for the active environment; the order (override, then variants, then the environment default) is described in [Bucketing & Evaluation](../../concepts/bucketing-and-evaluation.md).

!!! warning "Known issue"
    The SDK [memoizes](advanced.md#memoization) each result under a key that leaves out the call-site default. When a flag is missing from the loaded configuration, the first read caches its `default:`, and later reads of that key with the same accessor get that cached value, not their own default. For example, `int("limits/max_items", default: 10)` followed by `int("limits/max_items", default: 20)` returns `10` both times, until the cache is next cleared. Until this is fixed, pass the same default everywhere you read a key, or read it only through its [generated accessor](codegen.md), which always passes the seed's development default.

`jsonData(_:)` has no default parameter, so its edge cases differ:

| Situation | `jsonData` returns |
|---|---|
| The flag is a `json` flag | Its UTF-8 bytes |
| The flag is missing, or no configuration has loaded | The bytes of `{}` (not `nil`) |
| The key names a flag of another type | `nil` |
| The flag is missing and another accessor already read it (see the known issue above) | `nil` |

Decode defensively: an empty object should decode to your type's fallback, or fail and be handled like `nil`.

## Use flags in SwiftUI

Because `Bunting` is `@Observable`, a view that reads `Bunting.shared` in its `body` re-renders when the configuration or the environment changes:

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

Setting or clearing an override doesn't re-render the view: the override state isn't observed. The view shows the override the next time its `body` runs for another reason; see [When views pick up an override](debugging.md#when-views-pick-up-an-override).

### Via the environment key

`@Environment(\.bunting)` gives views the instance through the SwiftUI environment, which also lets previews and tests inject their own:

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
    The `\.bunting` default value is `Bunting.shared`, captured the first time any view reads it. Configure Bunting before then; see [Installation & Configuration](installation.md#call-configure).

To inject an in-memory instance into previews and tests, see [Overrides, Debug UI & Testing](debugging.md#swiftui-previews).

## Refresh the configuration

The SDK fetches once after `configure`, then calls `refresh()` itself on foreground transitions:

- **iOS, tvOS, visionOS:** on `UIApplication.willEnterForegroundNotification`
- **macOS:** on `NSApplication.willBecomeActiveNotification`
- **watchOS:** no automatic refresh; call `refresh()` yourself where it makes sense.

You can also refresh manually:

```swift
await Bunting.shared.refresh()
```

`refresh()` is `async` and never throws: a failed fetch keeps the current configuration. It is rate-limited by `min_interval_seconds`, so within that interval it makes no network request. On a configured instance it always clears the memoization cache, even when the rate limit skipped the request, which is useful when a [custom attribute](installation.md#custom-attributes) changes. On a [preview instance](debugging.md#swiftui-previews) it does nothing. Reads stay synchronous afterwards; views update through `@Observable` once the new snapshot is applied.

## Synchronous vs async at a glance

| Operation | Sync or async |
|---|---|
| `bool`, `string`, `int`, `double`, `date`, `jsonData` | Synchronous (`@MainActor`) |
| `setOverride`, `clearOverride`, `clearAllOverrides`, `getAllOverrides` | Synchronous |
| `setEnvironment(_:)` | Synchronous |
| `configVersion`, `publishedAt`, `signatureVerified`, `configSource`, `localID`, `userFingerprint` | Synchronous |
| `refresh()` | `async` |
| `resetIdentity()` | `async throws` |
| `Bunting.configure(...)` | Synchronous (`throws`) |

In SwiftUI, flag reads belong in `body` as plain calls; `refresh()` and `resetIdentity()` belong in `.task {}` or a `Task` started from a button action.

## Next steps

- [Typed Accessors & Plugins](codegen.md): replace string keys with generated properties
- [Overrides, Debug UI & Testing](debugging.md): force values locally while developing
- [Bucketing & Evaluation](../../concepts/bucketing-and-evaluation.md): how a read resolves to a value
