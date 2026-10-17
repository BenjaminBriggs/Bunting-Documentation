# Typed Accessors & Plugins

The Swift SDK ships two Swift Package Manager plugins. Both work with Swift packages and Xcode projects:

- **FetchConfigPlugin**: a command plugin that downloads and verifies your current config, saving it as `BuntingConfig.json`
- **BuntingCodegenPlugin**: a build tool plugin that generates strongly-typed flag accessors from that file at build time

Codegen is optional (the string-keyed API always works), but it catches renamed or removed flags at compile time and gives you Xcode autocomplete for every flag.

## How the mapping works

`/` segments become nested namespace types; `snake_case` becomes `camelCase`; the seed default is encoded as the Swift default:

| JSON key | Swift accessor |
|---|---|
| `store/use_new_paywall_design` | `Bunting.shared.store.useNewPaywallDesign` |
| `onboarding/show_welcome` | `Bunting.shared.onboarding.showWelcome` |
| `max_retries` | `Bunting.shared.maxRetries` |

Generated properties are **synchronous**, with no `await`. Given this flag definition:

```json
{
  "flags": {
    "store/use_new_paywall_design": {
      "type": "bool",
      "default": false
    }
  }
}
```

the plugin generates (abridged) into `BuntingGenerated.swift` in the plugin work directory:

```swift
extension Bunting {
    /// Namespace for 'store' flags
    var store: StoreNamespace {
        StoreNamespace(self)
    }

    @MainActor
    struct StoreNamespace {
        private let _bunting: Bunting

        init(_ bunting: Bunting) {
            self._bunting = bunting
        }

        /// Flag key: `store/use_new_paywall_design`
        /// Type: `bool`
        var useNewPaywallDesign: Bool {
            _bunting.bool("store/use_new_paywall_design", default: false)
        }
    }
}
```

The accessors are main-actor isolated like the rest of `Bunting`'s flag API, so the generated file compiles in Swift 6 language mode whether or not your target uses MainActor default isolation. Generated declarations are `internal` to the target the plugin runs on. Alongside the accessors, the file extends `BuntingPaths` with a descriptor for each flag and an `allFlags` list for debug UI.

Generated accessors call the same underlying `bool(_:default:)` / `jsonData(_:)` methods with the seed default already supplied.

!!! note "Where the baked-in default comes from"
    The default in each generated accessor is the seed's **development** environment value for that flag, not the environment the app runs in. Date flags bake a `Date(timeIntervalSince1970:)` literal. These compile-time defaults are a last resort: at runtime the SDK always evaluates against the fetched config for the configured environment, and they are used only when no config (fetched, cached, or seed) is available at all.

Archived flags carry a `deprecated` marker in the artifact. Their generated accessors are annotated `@available(*, deprecated, message: "Flag archived")`, producing a compiler warning so you can clean up call sites. Archived flags are still served, so reads keep working until the flag is deleted.

## Set up codegen

**Step 1:** Add the plugin to your app target in `Package.swift` (or the Xcode target's Build Phases):

```swift
.target(
    name: "MyApp",
    dependencies: ["Bunting"],
    plugins: [.plugin(name: "BuntingCodegenPlugin", package: "Bunting-Swift")]
)
```

**Step 2:** Fetch a seed `BuntingConfig.json` using the command plugin. In Xcode, right-click your package → **Bunting** → **Fetch Config**, or from the command line:

```bash
swift package plugin fetch-config
```

This downloads the current artifact from your `endpoint_url`, verifies its signature, and writes `BuntingConfig.json` only after verification succeeds. Commit this file: it is both the codegen seed and the SDK's last-resort offline fallback.

**Step 3:** Build. The codegen plugin runs automatically and generates the typed accessors from the seed.

## FetchConfigPlugin (command plugin)

Requires a `BuntingConfig.plist` in your project (see [Installation & Configuration](installation.md)). What it does:

1. Locates your `BuntingConfig.plist`
2. Fetches `config.json` from the configured endpoint
3. Reads the compact JWS from the `x-bunting-signature` response header; if absent, fetches `<endpoint>.sig`
4. Verifies the RS256 signature over the exact fetched bytes
5. Saves the verified config to `BuntingConfig.json` (only written after verification succeeds)

## BuntingCodegenPlugin (build tool plugin)

Runs automatically during builds. `BuntingConfig.json` is optional: a missing or unusable seed **never fails your build**. If the file is missing, isn't valid JSON, or has no `flags` object, the plugin generates a minimal fallback with an empty `allFlags` list and no flag-specific accessors, so:

- Builds always succeed
- String-based flag access keeps working
- Typed accessor paths compile only once the seed JSON is present; referencing a non-existent path is a compile error
- The build log notes: `Generated fallback accessors (no config available)`

### Skipped flags

Flag values are read by the flag's declared `type`, never by their JSON shape (the same [decoding rules](../../reference/config-artifact.md#decoding-rules-v1-contract) the runtime uses). A flag the SDK would skip gets **no accessor and a build warning** naming the flag, and is listed in the header comment of the generated file. The rest of the seed still generates. A flag is skipped when:

- its `type` isn't one of `bool`, `string`, `int`, `double`, `date`, `json`
- its development `default` is missing, `null`, or doesn't match the declared type (for example a `date` that is not a UTC instant with at most three fraction digits, or a `json` default that is a raw object instead of a string)

### The one build failure

Codegen fails the build only when two generated names collide. Distinct keys can map to the same Swift identifier (`promo/end_date` and `promo/end/date` both become `promo.endDate`), and a generated property can't reuse the name of an existing `Bunting` property such as `shared` or `environment`. The tool prints an `error:` naming both keys, because silently dropping one flag would be worse than failing. Rename one of the flags in the admin.

## Workflow

### Initial setup

1. Create `BuntingConfig.plist` with your endpoint and public keys
2. Run **Fetch Config**
3. Build (codegen runs automatically)
4. Use typed accessors in your code

### During development

```swift
// Instead of string keys:
let enabled = Bunting.shared.bool("store/use_new_paywall_design", default: false)

// Use typed accessors:
let enabled = Bunting.shared.store.useNewPaywallDesign
```

Re-run **Fetch Config** after publishing flag changes in the admin to pick up new flags.

### Before release

1. Run **Fetch Config** to get the latest flags
2. The downloaded `BuntingConfig.json` becomes your app's seed configuration
3. Bundle it with your app for offline-first support; it is step three of the SDK's fallback cascade (see [Bucketing and evaluation](../../concepts/bucketing-and-evaluation.md))

## CI integration

```bash
# Fetch latest config in your build pipeline
swift package plugin fetch-config

# Build normally; codegen runs automatically
swift build
```

## Underlying tools

The plugins wrap two command-line executables you can also run directly:

### bunting-cli

Fetches configuration, verifies the signature, and writes the output only after verification succeeds.

```bash
bunting-cli /path/to/BuntingConfig.plist [output-path]
```

Exit codes: `1` usage/plist/file-system error, `2` network error, `3` signature missing or failed, `4` config JSON decode failed.

### bunting-codegen

Generates Swift code from a configuration file.

```bash
bunting-codegen /path/to/BuntingConfig.json /path/to/BuntingGenerated.swift
```

## Troubleshooting

### "BuntingConfig.plist not found"

Ensure the plist is in one of these locations:

- Project root
- `Resources/` directory
- `Example/BuntingExample/` directory

### "BuntingConfig.json not found" or invalid config

Your build still succeeds, because the plugin generates the fallback file. To enable typed accessors:

- **Fetch from your backend (recommended):** right-click project → **Bunting** → **Fetch Config**, or `swift package plugin fetch-config`
- **Create manually:** download the config from your Bunting admin and save it as `BuntingConfig.json` in the project root or app target directory

While in fallback mode, use string-based access (`Bunting.shared.bool("my/flag", default: false)`); typed paths won't exist yet.

### A flag has no typed accessor

The flag was skipped. The build log has a `warning:` line naming the flag and the reason; fix the flag in the admin, re-fetch the seed, and rebuild.

### Build fails with a "Swift identifier" error

Two flag keys map to the same Swift name, or a flag maps to the name of an existing `Bunting` property. The `error:` line names both keys. Rename one of the flags.

### Generated code not updating

1. Clean build: **Product → Clean Build Folder** (⇧⌘K)
2. Rebuild

### Signature verification failed

Check that:

- Public keys in `BuntingConfig.plist` match your backend's signing keys
- The backend either injects the compact JWS in the `x-bunting-signature` response header, or serves a sibling `<endpoint>.sig` file at the same path
- The configuration endpoint is accessible

See [Key Management](../admin/key-management.md) for the admin side of signing keys.

## Next steps

- [Reading Flags](reading-flags.md): the string-keyed API the generated accessors wrap
- [Config artifact reference](../../reference/config-artifact.md): the format of `BuntingConfig.json`
- Plugin source and implementation detail: [BenjaminBriggs/Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift)
