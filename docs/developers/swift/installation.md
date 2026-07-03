# Installation & Configuration

Everything you need to add the Bunting Swift SDK to an app and configure it correctly. For the shortest path to a first flag read, see the [Swift quickstart](../../getting-started/swift-quickstart.md).

## Requirements

- iOS 18.0+, macOS 15.0+, watchOS 11.0+, tvOS 18.0+, visionOS 2.0+
- Swift 6.0+, Xcode 16+

## Add the package

In Xcode: **File → Add Package Dependencies**, enter the repository URL, and add the `Bunting` library to your target.

Or in `Package.swift`:

```swift
dependencies: [
    .package(url: "https://github.com/BenjaminBriggs/Bunting-Swift.git", from: "1.0.0")
],
targets: [
    .target(name: "MyApp", dependencies: ["Bunting"])
]
```

## Create BuntingConfig.plist

The SDK reads its bootstrap configuration from `BuntingConfig.plist` in your app bundle. The file must be included with **Target Membership** checked; `configure()` throws if it is absent or malformed.

The admin generates this file for you: `GET /api/bootstrap/plist?appIdentifier=<your-app>`. (A platform-neutral JSON equivalent of the same bootstrap document exists at `/api/bootstrap/json` for non-Apple consumers; Apple apps should use the plist.)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>endpoint_url</key>
    <string>https://cdn.example.com/flags/my-app/config.json</string>

    <key>public_keys</key>
    <array>
        <dict>
            <key>kid</key>
            <string>key-2025-01</string>
            <key>pem</key>
            <string>-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA...
-----END PUBLIC KEY-----</string>
        </dict>
    </array>

    <key>fetch_policy</key>
    <dict>
        <key>min_interval_seconds</key>
        <integer>21600</integer>
        <key>hard_ttl_days</key>
        <integer>7</integer>
    </dict>
</dict>
</plist>
```

### Fields

| Key | Type | Purpose |
|---|---|---|
| `endpoint_url` | String | Full URL to the `config.json` artifact (not a directory). The SDK derives the signature URL by appending `.sig` when the `x-bunting-signature` response header is absent. |
| `public_keys` | Array of `{kid, pem}` | RS256 public keys for signature verification. Multiple keys allow zero-downtime rotation; see [Security model](../../concepts/security-model.md). |
| `fetch_policy.min_interval_seconds` | Integer | Minimum time between network fetches. Required, since the SDK has no built-in default. |
| `fetch_policy.hard_ttl_days` | Integer | After this many days, force a full re-fetch even if the ETag is unchanged. |

The admin-generated defaults are `min_interval_seconds: 21600` (6 hours) and `hard_ttl_days: 7`.

## Call configure()

Call `Bunting.configure` once, before any flag reads, in your app's entry point:

```swift
import Bunting

@main
struct MyApp: App {
    init() {
        do {
            try Bunting.configure(environment: .production)
        } catch {
            // BuntingConfig.plist missing or malformed. Treat this as a
            // programmer error; crash in DEBUG, log and continue in RELEASE.
        }
    }

    var body: some Scene {
        WindowGroup { ContentView() }
    }
}
```

Full signature:

```swift
public static func configure(
    environment: BuntingEnvironment,
    context: EvaluationContext? = nil,
    keychainAccessGroup: String? = nil,
    customAttributes: @escaping (String) -> Bool = { _ in false }
) throws
```

After `configure` returns, `Bunting.shared` is available. The SDK loads any cached config from disk in the background and schedules an initial fetch respecting `min_interval_seconds`.

!!! warning "Configure before the first `Bunting.shared` access"
    If you never call `configure`, the first access to `Bunting.shared` auto-creates a production instance. If the plist can't be loaded there (missing target membership, or a host like Xcode Previews), it logs an error and serves call-site defaults with no fetching instead of crashing. Anything that latched the earlier instance (such as the `\.bunting` environment default) won't see the instance `configure` creates later.

## Select an environment

Bunting has three environments: `development`, `beta`, and `production`. Selection is explicit; the SDK does not auto-detect. The common pattern maps environments to build configurations:

```swift
#if DEBUG
try? Bunting.configure(environment: .development)
#elseif BETA
try? Bunting.configure(environment: .beta)
#else
try? Bunting.configure(environment: .production)
#endif
```

Each environment carries its own default values and variants in the config artifact. See [Environments](../../dashboard/environments.md) for how they are managed in the dashboard.

## Custom attributes

`customAttributes` is a synchronous closure the evaluator calls when a flag rule uses a `custom_attribute` condition. Return `true` if the named attribute applies to this user:

```swift
try Bunting.configure(
    environment: .production,
    customAttributes: { attribute in
        switch attribute {
        case "is_premium": return UserDefaults.standard.bool(forKey: "isPremium")
        case "has_active_subscription": return SubscriptionManager.shared.isActive
        default: return false
        }
    }
)
```

The SDK also populates a small set of reserved attributes (currently `manufacturer`, always `"apple"` on Apple platforms) that are checked before your resolver. See [Bucketing and evaluation](../../concepts/bucketing-and-evaluation.md) for how conditions are evaluated.

## Keychain access group

Every device gets a persistent UUID used for deterministic bucketing, stored in the iCloud Keychain and scoped to your team ID by default. To share this identity across multiple apps from the same developer, so that a user enrolled in a rollout in one app is enrolled in the same rollout in another, pass a keychain access group:

```swift
try Bunting.configure(
    environment: .production,
    keychainAccessGroup: "group.com.example.shared"
)
```

See [Events, Identity & Advanced](advanced.md) for the full identity model.

## Next steps

- [Reading Flags](reading-flags.md): accessors for every flag type and SwiftUI patterns
- [Typed Accessors & Plugins](codegen.md): generate strongly-typed accessors from a seed config
- [Security model](../../concepts/security-model.md): how signature verification and key rotation work
