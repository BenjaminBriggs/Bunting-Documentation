# Events, Identity & Advanced

Observability hooks, the device identity model, the config fingerprint, and a summary of the SDK's internals for readers who want to know what happens under the hood.

## Observe lifecycle events

Implement `BuntingEventsDelegate` to receive non-PII lifecycle diagnostics and route them into your own logging or analytics:

```swift
import Bunting
import OSLog

final class BuntingObserver: BuntingEventsDelegate {
    private let logger = Logger(subsystem: "com.example.app", category: "bunting")

    func didStartFetch(url: URL) {
        logger.info("Fetching config from \(url)")
    }

    func didCompleteFetch(success: Bool, error: Error?) {
        if success == false {
            logger.error("Config fetch failed: \(error?.localizedDescription ?? "unknown")")
        }
    }

    func didVerifySignature(success: Bool) {
        logger.info("Signature verification: \(success ? "passed" : "failed")")
    }

    func didLoadCachedConfig(version: String) {
        logger.info("Loaded cached config \(version)")
    }

    func didChangeOverride(flagKey: String, value: Any?) {
        logger.debug("Override \(flagKey): \(value.map { "\($0)" } ?? "cleared")")
    }
}

// Assign after configure:
Bunting.shared.eventsDelegate = BuntingObserver()
```

All delegate methods are optional:

| Method | Fires when |
|---|---|
| `didStartFetch(url:)` | A config fetch is initiated |
| `didCompleteFetch(success:error:)` | The fetch completes (success or failure) |
| `didVerifySignature(success:)` | Signature verification produces a result |
| `didLoadCachedConfig(version:)` | A cached config is loaded from disk |
| `didChangeOverride(flagKey:value:)` | A local override is set or cleared |
| `didReadDeprecatedFlag(flagKey:)` | A deprecated (archived) flag is read for the first time for a given config |

## Device identity

Every device gets a persistent UUID (the `localID`) stored in the iCloud Keychain:

- **Survives reinstall** via iCloud Keychain sync
- **Never transmitted** to any server
- **Used only** for local deterministic bucketing in rollout and test variants
- **Scoped to your team ID** by default; pass `keychainAccessGroup` at configure time to share the identity across your apps (see [Installation & Configuration](installation.md))

Read it synchronously:

```swift
let id: UUID = Bunting.shared.localID
```

### Reset identity

`resetIdentity()` is `async`. It generates a new UUID, invalidates the memoization cache, and may change which rollouts and test groups the device is enrolled in:

```swift
try await Bunting.shared.resetIdentity()
```

How the ID feeds into bucket assignment is covered in [Bucketing and evaluation](../../concepts/bucketing-and-evaluation.md).

## Config fingerprint

`Bunting.shared.userFingerprint` returns a compact `<config_version>.<HEX>` string capturing exactly which resolution path every flag took for the active environment and this device. It is synchronous and returns `nil` until a configuration and the device identity have loaded:

```swift
if let fingerprint = Bunting.shared.userFingerprint {
    // Attach to a support ticket, log line, analytics event, or whatever you want.
    logger.info("config fingerprint: \(fingerprint)")
}
```

Paste the string into the Bunting admin (or `POST /api/config/decode`) to recover each flag's resolved value and the reason it resolved that way, without re-running evaluation. The fingerprint reflects the published artifact's resolution for this client; local developer overrides are not included. See the [config fingerprint reference](../../reference/config-fingerprint.md) for the format.

## Status properties

All synchronous:

```swift
let version   = Bunting.shared.configVersion      // "2025-01-15.1"
let published = Bunting.shared.publishedAt        // Date?
let verified  = Bunting.shared.signatureVerified  // Bool
let source    = Bunting.shared.configSource       // ConfigSource?: .fetched, .cache, or .seed; nil until loaded
```

`signatureVerified` is `true` only when the active config's JWS was cryptographically verified in the current process: a fresh fetch, or a disk cache successfully re-verified on load. The bundled seed reports `false`: its integrity is established by `bunting-cli` at seed-download time plus the app bundle's code signature. Use `configSource` to distinguish where the active config came from. See [Security model](../../concepts/security-model.md) for the verification flow.

## Architecture at a glance

`Bunting` is a `@MainActor` `@Observable` class; flag reads work from in-memory snapshots primed at startup, so there is no actor hop at read time. The internal components:

| Component | Role |
|---|---|
| `ConfigStore` (actor) | Fetching, signature verification, ETag caching, hard TTL, rate limiting, atomic disk writes |
| `OverridesStore` (actor) | Developer overrides persisted to `UserDefaults` |
| `BuntingIdentity` (actor) | Keychain-backed device UUID |
| `FlagEvaluator` | Stateless condition and flag evaluation engine |
| `MemoizationCache` | In-memory cache keyed by flag + environment + context hash; invalidated on config refresh or override change |

### Fallback chain

The SDK never serves an unverified config and never returns an uninitialised value. When a config is unavailable, it falls back in order:

1. **Verified fetched config**: freshly fetched and signature-verified in this process
2. **Last-known-good cache**: persisted to Application Support; its detached JWS is re-verified over the exact cached bytes on every load, and a missing or invalid signature deletes the cache
3. **Bundled seed** (`BuntingConfig.json`): the file committed alongside your code (see [Typed Accessors & Plugins](codegen.md))
4. **Call-site or codegen defaults**

For the evaluation order within a loaded config (overrides, variants, environment defaults), see [Bucketing and evaluation](../../concepts/bucketing-and-evaluation.md) rather than duplicating it here.

## Performance

- **Flag lookup:** under 2µs memoized (hot path), under 100µs cold (cache miss plus full evaluation)
- **Config parse:** under 25ms for 5,000 flags
- **Memory:** under 5MB typical

The memoization cache is invalidated entirely on config refresh, environment switch, or `clearAllOverrides()`, and per-flag on `setOverride` / `clearOverride`.

## v1 limitations

- **No real-time updates**: distribution is polling-based, rate-limited by `min_interval_seconds`
- **No built-in analytics or exposure tracking**
- **No server-side evaluation**: all evaluation happens locally in the SDK
- **Apple platforms only** for this SDK; for Android, see the [Android SDK guides](../android/installation.md)

The reasoning behind these choices is covered in [Design decisions](../../concepts/design-decisions.md).

## Full API reference

For complete API symbols, DocC documentation, and component internals, see [BenjaminBriggs/Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift). Generate the DocC reference locally with:

```bash
swift package generate-documentation --target Bunting
```
