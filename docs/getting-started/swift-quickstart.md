# Swift Quickstart

Get a working feature flag in an Apple app in about ten minutes. This assumes a deployed admin with at least one app created. See [Deploy the Admin](deploy-admin.md) if you're not there yet.

**Requirements:** iOS 18+, macOS 15+, watchOS 11+, tvOS 18+, visionOS 2+; Swift 6, Xcode 16.

## 1. Add the package

In Xcode: **File → Add Package Dependencies**, enter `https://github.com/BenjaminBriggs/Bunting-Swift`, and add the `Bunting` library to your target.

Or in `Package.swift`:

```swift
dependencies: [
    .package(url: "https://github.com/BenjaminBriggs/Bunting-Swift.git", from: "1.0.0")
]
```

## 2. Add BuntingConfig.plist

The SDK bootstraps from a `BuntingConfig.plist` in your app bundle. It contains the CDN endpoint URL for your app's `config.json`, the RS256 public keys for signature verification, and the fetch policy (`min_interval_seconds` and `hard_ttl_days`; both are required, as the SDK has no built-in defaults).

Don't write it by hand; the admin generates it for you at `GET /api/bootstrap/plist?appIdentifier=<your-app>`. Drop the file into your app and make sure **Target Membership** is checked in Xcode, or `configure` will throw.

## 3. Configure Bunting

Call `Bunting.configure` once, early in the app lifecycle, with an explicit environment (`.development`, `.beta`, or `.production`; Bunting does not auto-detect):

```swift
import Bunting
import SwiftUI

@main
struct MyApp: App {
    init() {
        do {
            #if DEBUG
            try Bunting.configure(environment: .development)
            #else
            try Bunting.configure(environment: .production)
            #endif
        } catch {
            // BuntingConfig.plist missing or malformed; fails loudly.
        }
    }

    var body: some Scene {
        WindowGroup { ContentView() }
    }
}
```

After `configure` returns, the SDK loads any cached config in the background and schedules a fetch. Every fetched config is signature-verified offline; on failure the SDK falls back to the last-known-good cache, then the bundled seed. See [bucketing and evaluation](../concepts/bucketing-and-evaluation.md) and the [security model](../concepts/security-model.md).

## 4. Read your first flag

Flag reads are synchronous (no `await`). Keys use the `namespace/snake_case` format from the admin:

```swift
import Bunting

struct ContentView: View {
    var body: some View {
        if Bunting.shared.bool("store/use_new_paywall_design", default: false) {
            NewPaywallView()
        } else {
            LegacyPaywallView()
        }
    }
}
```

Because `Bunting` is `@Observable`, SwiftUI views reading `Bunting.shared` re-render automatically when the config refreshes or an override changes. Accessors exist for all six flag types: bool, string, int, double, date (ISO 8601), and json.

## 5. Two things worth knowing about

- **Codegen**: the `BuntingCodegenPlugin` build plugin turns `store/use_new_paywall_design` into a typed `Bunting.shared.store.useNewPaywallDesign` accessor; see [codegen](../developers/swift/codegen.md).
- **Debug UI**: drop `BuntingDebugView()` into a debug menu for per-flag overrides, manual refresh, and config inspection; see [debugging](../developers/swift/debugging.md).

## Next steps

- [Installation](../developers/swift/installation.md): package setup and bootstrap plist in full detail
- [Reading flags](../developers/swift/reading-flags.md): all flag types, SwiftUI integration, sync vs async
- [Codegen](../developers/swift/codegen.md): strongly-typed accessors and the fetch-config plugin
- [Debugging](../developers/swift/debugging.md): overrides, debug views, previews
- [Advanced](../developers/swift/advanced.md): custom attributes, identity, observability, fingerprints
- [Bunting-Swift on GitHub](https://github.com/BenjaminBriggs/Bunting-Swift): full API reference and example app
