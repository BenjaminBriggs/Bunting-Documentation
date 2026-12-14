# Events, Identity & Advanced

Observability hooks, the device identity, runtime environment switching, the config fingerprint, and how the SDK fetches, caches and memoizes. For setup, see [Installation & Configuration](installation.md).

## Observe lifecycle events

Implement `BuntingEventsDelegate` to route the SDK's lifecycle events into your own logging or analytics. Every method has a default empty implementation, so implement only the ones you need. The SDK calls them on the main actor.

```swift
import Bunting
import OSLog
import SwiftUI

final class BuntingObserver: BuntingEventsDelegate {
    private let logger = Logger(subsystem: "com.example.app", category: "bunting")

    func didCompleteFetch(success: Bool, error: Error?) {
        if success == false {
            logger.error("Config fetch failed: \(error?.localizedDescription ?? "unknown")")
        }
    }

    func didVerifySignature(success: Bool) {
        logger.info("Signature verification: \(success ? "passed" : "failed")")
    }

    func didReadDeprecatedFlag(flagKey: String) {
        logger.warning("Still reading archived flag \(flagKey)")
    }
}

@main
struct MyApp: App {
    // eventsDelegate is a weak reference: keep the observer alive yourself.
    private let buntingObserver = BuntingObserver()

    init() {
        try? Bunting.configure(environment: .production)
        Bunting.shared.eventsDelegate = buntingObserver
    }

    var body: some Scene {
        WindowGroup { ContentView() }
    }
}
```

!!! warning "`eventsDelegate` is weak"
    `Bunting.shared.eventsDelegate = BuntingObserver()` stores an object nothing else references, so it is released immediately and no events arrive. Hold the observer in something that lives as long as the app.

| Method | Called when |
|---|---|
| `didStartFetch(url:)` | A network fetch of `config.json` starts. It is followed by one `didCompleteFetch`, unless writing the downloaded config or the cache metadata to disk fails; then no `didCompleteFetch` arrives for that fetch. |
| `didCompleteFetch(success:error:)` | That fetch ends. A `304 Not Modified` counts as success. On failure, `error` is the `URLError` for a network failure, `BuntingError.networkError` for a non-200 response, `BuntingError.signatureVerificationFailed` for a missing or invalid signature, or the decoder's error (a `ConfigArtifactRejection`) for an artifact it rejects. |
| `didVerifySignature(success:)` | A fetched artifact's signature was checked or couldn't be found, or a cached artifact failed re-verification at launch. |
| `didLoadCachedConfig(version:)` | A configuration became active from the disk cache or from the bundled seed. |
| `didChangeOverride(flagKey:value:)` | An override was set or cleared (`value` is `nil` when cleared). `clearAllOverrides()` calls it once per cleared key. |
| `didReadDeprecatedFlag(flagKey:)` | An archived flag was read; at most once per key per loaded config version. |
| `didFallbackToDefault(flagKey:)` | Declared by the protocol, but the Swift SDK currently never calls it. |

Events that happen before you assign the delegate are not replayed. The initial cache or seed load starts as soon as `configure` returns, so its `didLoadCachedConfig` can arrive before your delegate is in place.

The delegate reports SDK lifecycle, not flag evaluations. Bunting has no exposure tracking: to analyze an experiment, log the value you read alongside your own analytics events.

## Device identity

Each device gets a random UUID, its `localID`, the first time the SDK runs. Bucketing for tests and rollouts hashes it with each test's or rollout's salt (see [Bucketing & Evaluation](../../concepts/bucketing-and-evaluation.md)); it is never sent to any server.

```swift
let id: UUID = Bunting.shared.localID
```

Where it lives and what that means:

- It is a generic-password Keychain item (service `com.bunting.identity`, account `local_id`), written with after-first-unlock accessibility on iOS, tvOS, watchOS and visionOS.
- The item is **not** synchronizable, so iCloud Keychain does not copy it to the user's other devices. Each device buckets independently.
- It is not stored in the app's container. On iOS, Keychain items usually remain when an app is deleted, so a reinstall typically gets the same ID back; Apple does not guarantee this.
- It is private to your app unless you pass a shared `keychainAccessGroup` to `configure`; see [Keychain access group](installation.md#keychain-access-group).

The ID is read from the Keychain asynchronously after `configure`. Until it loads, `localID` returns a temporary random UUID that is never saved, `cachedLocalID` is `nil`, and flag reads return their defaults. If the Keychain can't be read or written (for example, a missing entitlement), debug builds stop on an assertion, and in release builds flags keep returning their defaults.

### Reset identity

`resetIdentity()` writes a new UUID to the Keychain and clears the memoization cache, so the device may land in different test groups and rollouts:

```swift
try await Bunting.shared.resetIdentity()
```

It throws if the Keychain write fails. The **Reset Identity** button in [`BuntingDebugView`](debugging.md#buntingdebugview) calls it for you.

## Switch environment at runtime

`setEnvironment(_:)` changes the environment flags are evaluated against, for example from a QA menu:

```swift
Bunting.shared.setEnvironment(.beta)
```

It is synchronous, clears the memoization cache, and updates the observable `environment` property, so SwiftUI views re-render. It is not saved: the next launch uses whatever you pass to `configure`. The environment picker in `BuntingDebugView` uses the same call.

## Config fingerprint

`userFingerprint` is a compact `<config_version>.<HEX>` string recording which resolution path every flag took for the active environment and this device. It is synchronous and `nil` until both a configuration and the device identity have loaded.

```swift
if let fingerprint = Bunting.shared.userFingerprint {
    logger.info("config fingerprint: \(fingerprint)")
}
```

Attach it to support tickets, logs or analytics events. To decode one, paste it into the dashboard's **Settings → Decode Fingerprint** tab (or send it to `POST /api/config/decode`); you get each flag's value and the reason it resolved that way. Local overrides are not included. The format is in the [config fingerprint reference](../../reference/config-fingerprint.md). Both debug views show the fingerprint, with a copy button on iOS, macOS and visionOS.

## Status properties

All synchronous and observable:

| Property | Type | Meaning |
|---|---|---|
| `environment` | `BuntingEnvironment` | The environment flags evaluate against. |
| `configuration` | `BuntingConfiguration?` | The active decoded configuration. |
| `configVersion` | `String?` | Its `config_version`, for example `"2025-01-15.1"`. |
| `publishedAt` | `Date?` | Its `published_at`. |
| `configSource` | `ConfigSource?` | `.fetched`, `.cache` or `.seed`; `nil` until a configuration loads. |
| `signatureVerified` | `Bool` | `true` only when the active configuration's signature was verified in this process: a fresh fetch, or a disk cache re-verified at launch. Always `false` for the bundled seed. |
| `lastFetchTime` | `Date?` | When the last successful fetch (including a `304`) completed. In memory only: `nil` after a relaunch until the next fetch. |
| `etag` | `String?` | The ETag of the active configuration, if the server sent one. |
| `localID` | `UUID` | The device identity (see above). |

Why the seed reports `signatureVerified == false` is covered in the [security model](../../concepts/security-model.md).

## Fetching and caching

After `configure`, the SDK loads the cached configuration from disk, re-verifying its signature over the exact cached bytes; if there is no usable cache it loads the bundled seed. It then fetches. The order in which these sources are preferred is the fallback chain described in the [security model](../../concepts/security-model.md).

Each fetch follows [Fetch and cache semantics](../../reference/config-artifact.md#fetch-and-cache-semantics): the minimum interval, conditional requests and the hard TTL, where the signature comes from, and verify, then decode, then cache. The Swift SDK bypasses the HTTP cache (an ephemeral `URLSession` with no URL cache), so only its own conditional requests apply.

The SDK stores its files in a `Bunting` folder in the user's Application Support directory. For iOS and other sandboxed apps, that is inside the app's container. The files are `config_v1.json`, its detached signature `config_v1.json.sig` (written first, so an interrupted write fails re-verification rather than leaving an unverified config), and `metadata.json` (ETag, Last-Modified and fetch times). A cache that fails re-verification or decoding at launch is deleted. Overrides live in `UserDefaults` and the identity in the Keychain, as described above.

!!! warning "Known issue"
    A macOS app without the App Sandbox gets `~/Library/Application Support/Bunting/`, a folder shared by every non-sandboxed app on that Mac that uses Bunting. Two such apps overwrite each other's cache, and each then discards the other's config at launch when its signature doesn't verify, falling back to its bundled seed until its next fetch. **Workaround:** enable the App Sandbox, which gives the app its own container.

## Memoization

Evaluated values are cached in memory per flag key, environment, evaluation context, override state and config version, so repeated reads of the same flag skip evaluation. The cache is cleared:

- entirely by `refresh()` on a configured instance (even when the rate limit skipped the network request), `setEnvironment(_:)`, `clearAllOverrides()` and `resetIdentity()`;
- for one flag by `setOverride` and `clearOverride`;
- implicitly when a new config version loads.

Two things that affect a read are not part of the cache key:

- the call-site `default:`, which causes a [known issue](reading-flags.md#what-a-read-returns) for flags missing from the configuration;
- what your [custom attributes resolver](installation.md#custom-attributes) returned.

When an attribute's answer changes, call `await Bunting.shared.refresh()` so flags that depend on it are evaluated again.

## Decode an artifact yourself

`BuntingConfiguration.decode(artifact:)` runs the SDK's decoder on raw `config.json` bytes. It returns a `DecodeResult` with the `configuration`, the list of `issues` (each a `ConfigDecodingIssue` for an entry that was skipped, dropped or will never match) and `isLossless`, or throws `ConfigArtifactRejection` when the bytes aren't valid JSON or the [header](../../reference/config-artifact.md#header-and-schema-version) is invalid. This is the same decoder the SDK and `bunting-cli` use. The rules it applies are in [Decoding rules](../../reference/config-artifact.md#decoding-rules-v1-contract).

## v1 limitations

- **No real-time updates.** Distribution is polling, rate-limited by `min_interval_seconds`.
- **No built-in analytics or exposure tracking.**
- **No server-side evaluation.** Everything is evaluated on the device.
- **The evaluation context is fixed at `configure` time.** A locale change while the app runs isn't seen until the next launch.
- **Apple platforms only.** This SDK reports `ios`, `macos`, `watchos`, `tvos` or `visionos` as its platform, so conditions on other platforms never match here. For Android, see the [Android SDK guides](../android/installation.md).

The reasoning behind these choices is in [Design Decisions](../../concepts/design-decisions.md).

## API reference

The DocC reference covers every public symbol. Generate it locally from a checkout of [Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift):

```bash
swift package generate-documentation --target Bunting
```
