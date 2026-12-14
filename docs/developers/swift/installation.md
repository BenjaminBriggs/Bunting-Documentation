# Installation & Configuration

Everything you need to add the Bunting Swift SDK to an app and configure it correctly. For the shortest path to a first flag read, see the [Swift quickstart](../../getting-started/swift-quickstart.md).

## Requirements

- iOS 18.0+, macOS 15.0+, watchOS 11.0+, tvOS 18.0+, visionOS 2.0+
- Swift 6.0+ and Xcode 16+ (the package manifest uses `swift-tools-version: 6.0`)

## Add the package

The package lives at [BenjaminBriggs/Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift). It vends one library (`Bunting`), two plugins (`FetchConfigPlugin` and `BuntingCodegenPlugin`, see [Typed Accessors & Plugins](codegen.md)) and the two executables those plugins run (`bunting-cli` and `bunting-codegen`).

=== "Xcode project"

    Choose **File → Add Package Dependencies**, enter `https://github.com/BenjaminBriggs/Bunting-Swift`, pick **Up to Next Major Version** from `1.0.0`, and add the `Bunting` library to your app target.

=== "Swift package"

    ```swift
    dependencies: [
        .package(url: "https://github.com/BenjaminBriggs/Bunting-Swift", from: "1.0.0")
    ],
    targets: [
        .target(
            name: "MyApp",
            dependencies: [.product(name: "Bunting", package: "Bunting-Swift")]
        )
    ]
    ```

    SwiftPM identifies the package by the last path component of its URL, so product and plugin references use `package: "Bunting-Swift"`. The manifest's own name is `Bunting`, which is not what `package:` expects.

## Add BuntingConfig.plist

The SDK bootstraps from a `BuntingConfig.plist` in your app's main bundle: the URL of your app's `config.json`, the public keys that verify it, and the fetch policy. Add the file to your app target (**Target Membership** checked); `configure()` throws if it is missing or malformed.

Download it from the dashboard: open the app's **Settings**, switch to the **SDK Integration** tab, and click **Download** next to `BuntingConfig.plist`. The same file is served by `GET /api/bootstrap/plist?appIdentifier=<your-app>` to any signed-in dashboard session. It lists every public key the app currently trusts.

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

| Key | Type | Purpose |
|---|---|---|
| `endpoint_url` | String | Full URL of the `config.json` artifact (not a directory). When the `x-bunting-signature` response header is absent, the SDK fetches the signature from this URL with `.sig` appended. |
| `public_keys` | Array of `{kid, pem}` | RS256 public keys. The SDK verifies with the key whose `kid` matches the signature's header, so several keys can be trusted at once during a rotation; see the [security model](../../concepts/security-model.md). |
| `fetch_policy.min_interval_seconds` | Integer | Minimum number of seconds between fetch attempts. Required: the SDK has no built-in default. |
| `fetch_policy.hard_ttl_days` | Integer | After this many days without a full download, the next fetch skips the conditional `If-None-Match` and `If-Modified-Since` headers and downloads the artifact again. Required. |

The admin sets these per app; the defaults are in [Fetch and cache semantics](../../reference/config-artifact.md#fetch-and-cache-semantics). How fetching, caching and rate limiting behave at runtime is covered in [Events, Identity & Advanced](advanced.md#fetching-and-caching).

## Call configure()

Call `Bunting.configure` once, before any flag read, in your app's entry point:

```swift
import Bunting
import SwiftUI

@main
struct MyApp: App {
    init() {
        do {
            try Bunting.configure(environment: .production)
        } catch {
            // BuntingConfig.plist is missing or malformed. Treat this as a
            // programmer error: crash in DEBUG, log and continue in RELEASE.
        }
    }

    var body: some Scene {
        WindowGroup { ContentView() }
    }
}
```

The full signature:

```swift
public static func configure(
    environment: BuntingEnvironment,
    context: EvaluationContext? = nil,
    keychainAccessGroup: String? = nil,
    customAttributes: @escaping EvaluationContext.CustomAttributeResolver = { _ in false }
) throws
```

`configure` throws `BuntingError.invalidConfiguration` when the plist isn't in the main bundle, and a decoding error when it can't be parsed (for example, a missing `fetch_policy` key). Once it returns, `Bunting.shared` is the configured instance: it loads the cached config (or the bundled seed) in the background, then makes its first fetch, subject to `min_interval_seconds`.

!!! warning "Configure before the first `Bunting.shared` access"
    If you never call `configure`, the first access to `Bunting.shared` creates a production instance on its own. If the plist can't be loaded there (missing target membership, or a host like Xcode Previews), it logs an error and serves call-site defaults with no fetching instead of crashing. Calling `configure` later replaces `shared`, but anything that already holds the earlier instance (such as the `\.bunting` SwiftUI environment default, which latches on first read) keeps it.

## Select an environment

Bunting has three environments: `.development`, `.beta` and `.production`. The SDK never infers one; you pass it to `configure`. A common pattern maps them to build configurations:

```swift
#if DEBUG
try Bunting.configure(environment: .development)
#elseif BETA
try Bunting.configure(environment: .beta)
#else
try Bunting.configure(environment: .production)
#endif
```

What each environment is for is covered in [Understand Environments](../../dashboard/environments.md). To switch at runtime (for example, from a QA menu), see [`setEnvironment(_:)`](advanced.md#switch-environment-at-runtime).

## Custom attributes

`customAttributes` answers `custom_attribute` conditions in your flag rules. The evaluator calls it synchronously with the attribute name; return `true` if the attribute applies to the current user:

```swift
try Bunting.configure(
    environment: .production,
    customAttributes: { attribute in
        switch attribute {
        case "is_premium": return UserDefaults.standard.bool(forKey: "isPremium")
        case "beta_tester": return UserDefaults.standard.bool(forKey: "isBetaTester")
        default: return false
        }
    }
)
```

Things to know about the resolver:

- Its type is `EvaluationContext.CustomAttributeResolver`, a `@Sendable (String) -> Bool`, so in Swift 6 it can only capture `Sendable` state. `UserDefaults` lookups and other thread-safe reads work; reading a main-actor-isolated object's state from it does not compile.
- Evaluation results are memoized, and the cache key does not include what your resolver returned. When the answer changes (the user subscribes, say), call `await Bunting.shared.refresh()` to clear the cache; see [Memoization](advanced.md#memoization).
- `manufacturer` is a reserved attribute the SDK fills in itself (always `"apple"` on Apple platforms). Conditions on reserved names never reach your resolver.

How `custom_attribute` conditions are written in the artifact is in the [config artifact reference](../../reference/config-artifact.md).

## Evaluation context

`context` describes the device for platform, version, region and language conditions. When you pass `nil`, the SDK uses `EvaluationContext.current()`, which reads the platform, OS version, device model and form factor, `CFBundleShortVersionString` and `CFBundleVersion` from `Info.plist`, and the current locale's language and region. The context is captured once at `configure` time and doesn't change for the life of the instance.

To override the app version or build number (for example, to test a version-gated rule), pass a context explicitly:

```swift
try Bunting.configure(
    environment: .development,
    context: .current(appVersion: "2.0.0", buildNumber: "200")
)
```

To evaluate as a different device altogether, for example an iPad from a Mac test run, build the context yourself. Use the platform and form-factor values listed in [List conditions](../../reference/config-artifact.md#list-conditions). `reservedAttributes` defaults to empty, so pass `manufacturer` if your rules target it:

```swift
let iPad = EvaluationContext(
    platform: "ios",
    osVersion: "18.2",
    appVersion: "2.0.0",
    buildNumber: "200",
    deviceModel: "iPad",
    region: "US",
    language: "en",
    deviceClass: "tablet",
    reservedAttributes: ["manufacturer": "apple"]
)
try Bunting.configure(environment: .development, context: iPad)
```

## Keychain access group

Each device's bucketing identity is a UUID stored in the Keychain (see [Device identity](advanced.md#device-identity)). By default the item lives in your app's default Keychain access group, so it is private to that app. To give several of your apps the same identity, so that a device lands in the same rollout and test buckets in each, pass an access group that all of them list in their Keychain Sharing entitlement:

```swift
try Bunting.configure(
    environment: .production,
    keychainAccessGroup: "TEAMID.com.example.shared"
)
```

!!! warning
    Set the access group before your first release. The SDK looks for the identity only in the group you pass, so adding a group to an app that already shipped without one gives every existing install a new identity, and devices move to new test and rollout buckets.

## Next steps

- [Reading Flags](reading-flags.md): accessors for every flag type and SwiftUI patterns
- [Typed Accessors & Plugins](codegen.md): bundle a seed config and generate typed accessors
- [Security model](../../concepts/security-model.md): how signature verification and key rotation work
