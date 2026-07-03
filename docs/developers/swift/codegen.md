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

the plugin generates:

```swift
extension Bunting {
    public var store: storeNamespace {
        storeNamespace(bunting: self)
    }

    public struct storeNamespace {
        let bunting: Bunting

        public var useNewPaywallDesign: Bool {
            get {
                bunting.bool("store/use_new_paywall_design", default: false)
            }
        }
    }
}
```

Generated accessors call the same underlying `bool(_:default:)` / `jsonData(_:)` methods with the seed default already supplied.

!!! note "Where the baked-in default comes from"
    The default in each generated accessor is the seed's **development** environment value for that flag, not the environment the app runs in. Date flags bake `Date()` (evaluated at access time) as a placeholder, since a literal date can't be embedded as source. These compile-time defaults are a last resort: at runtime the SDK always evaluates against the fetched config for the configured environment, and they are used only when no config (fetched, cached, or seed) is available at all.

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

Runs automatically during builds. `BuntingConfig.json` is optional: the plugin is designed to **never fail your build**. If the file is missing or invalid, it generates a minimal fallback with an empty `BuntingPaths` structure and no flag-specific accessors, so:

- Builds always succeed
- String-based flag access keeps working
- Typed accessor paths compile only once the seed JSON is present; referencing a non-existent path is a compile error
- The build log notes: `Generated fallback accessors (no config available)`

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
bunting-codegen /path/to/BuntingConfig.json /path/to/output.swift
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
