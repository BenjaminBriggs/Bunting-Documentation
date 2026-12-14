# Swift Quickstart

Get a working feature flag in an Apple app in about ten minutes. This assumes a deployed admin with at least one app created. See [Deploy the Admin](deploy-admin.md) if you're not there yet.

**Requirements:** iOS 18+, macOS 15+, watchOS 11+, tvOS 18+ or visionOS 2+; Swift 6 and Xcode 16 or later.

## 1. Add the package

In Xcode, choose **File → Add Package Dependencies**, enter `https://github.com/BenjaminBriggs/Bunting-Swift`, and add the `Bunting` library to your app target.

Or in `Package.swift`:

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

## 2. Add BuntingConfig.plist

The SDK bootstraps from a `BuntingConfig.plist` in your app bundle: the URL of your app's `config.json`, the public keys that verify its signature, and the fetch policy.

Don't write it by hand. In the dashboard, open your app's **Settings**, switch to the **SDK Integration** tab, and download `BuntingConfig.plist`. Add it to your app target with **Target Membership** checked, or `configure` will throw.

## 3. Configure Bunting

Call `Bunting.configure` once, early in the app's lifecycle, with an explicit environment (`.development`, `.beta` or `.production`; Bunting never guesses):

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
            // BuntingConfig.plist is missing or malformed.
        }
    }

    var body: some Scene {
        WindowGroup { ContentView() }
    }
}
```

After `configure` returns, the SDK loads its cached config in the background and fetches the latest one. Every fetched config is signature-verified on the device before it is used; see the [security model](../concepts/security-model.md).

## 4. Read your first flag

Flag reads are synchronous (no `await`). Keys use the `namespace/snake_case` format shown in the dashboard:

```swift
import Bunting
import SwiftUI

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

Because `Bunting` is `@Observable`, views that read `Bunting.shared` re-render when the configuration or the environment changes. Overrides are different: one applies from the next read, but setting it doesn't re-render anything; see [When views pick up an override](../developers/swift/debugging.md#when-views-pick-up-an-override). There are accessors for all six flag types: bool, string, int, double, date and json.

## 5. Two things worth knowing about

- **Codegen:** the `BuntingCodegenPlugin` build plugin turns `store/use_new_paywall_design` into a typed `Bunting.shared.store.useNewPaywallDesign` property; see [Typed Accessors & Plugins](../developers/swift/codegen.md).
- **Debug UI:** put `BuntingDebugView()` in a debug menu for per-flag overrides, environment switching and config inspection; see [Overrides, Debug UI & Testing](../developers/swift/debugging.md).

## Next steps

- [Installation & Configuration](../developers/swift/installation.md): the package, the bootstrap plist and every `configure` option
- [Reading Flags](../developers/swift/reading-flags.md): all flag types, SwiftUI integration, refresh
- [Typed Accessors & Plugins](../developers/swift/codegen.md): generated accessors and the bundled seed config
- [Overrides, Debug UI & Testing](../developers/swift/debugging.md): overrides, debug views, previews
- [Events, Identity & Advanced](../developers/swift/advanced.md): events, identity, fingerprints, caching
- [Bunting-Swift on GitHub](https://github.com/BenjaminBriggs/Bunting-Swift): source, example apps and the DocC API reference
