# Typed Accessors & Plugins

The Swift package ships two Swift Package Manager plugins:

- **`FetchConfigPlugin`**: a command plugin (verb `fetch-config`) that downloads your app's current `config.json`, verifies its signature, and saves it as `BuntingConfig.json`, the bundled seed.
- **`BuntingCodegenPlugin`**: a build tool plugin that reads that seed at build time and generates typed flag accessors.

Codegen is optional; the [string-keyed API](reading-flags.md) always works. What codegen adds is a compile-time check that every flag you reference still exists with the type you expect, and autocompletion for flag names.

## How the mapping works

| Flag key | Generated accessor |
|---|---|
| `store/use_new_paywall_design` | `Bunting.shared.store.useNewPaywallDesign` |
| `onboarding/show_welcome` | `Bunting.shared.onboarding.showWelcome` |
| `max_retries` | `Bunting.shared.maxRetries` |
| `a/b/c` | `Bunting.shared.a.bC` |
| `3d/touch` | `Bunting.shared._3d.touch` |

The naming rules:

- The first `/` segment becomes a namespace; a key without `/` becomes a property directly on `Bunting`. Deeper segments are flattened into the property name.
- Only ASCII letters and digits survive; every other character separates words, and words are joined in camelCase.
- Swift keywords are wrapped in backticks, and a name that starts with a digit gets a `_` prefix.

For this flag in the seed:

```json
{
  "flags": {
    "store/use_new_paywall_design": {
      "type": "bool",
      "development": { "default": false, "variants": [] },
      "beta": { "default": true, "variants": [] },
      "production": { "default": false, "variants": [] }
    }
  }
}
```

the plugin writes `BuntingGenerated.swift` into its work directory (abridged):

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

What the generated code gives you:

- **Plain synchronous properties.** Each one calls the matching string-keyed accessor with the seed's default filled in; a `json` flag becomes a `JSONData?` (`Data?`) property that calls `jsonData(_:)`. They are main-actor isolated like the rest of `Bunting`'s flag API, so the file compiles in Swift 6 language mode with or without MainActor default isolation.
- **`internal` declarations**, visible only in the target the plugin runs on.
- **`BuntingPaths` descriptors.** The file also extends `BuntingPaths` with a `FlagDescriptor` per flag and an `allFlags` list. Descriptors power the `@BuntingFlag` property wrapper, which reads through `Bunting.shared`:

    ```swift
    @BuntingFlag(\.store.useNewPaywallDesign) private var useNewDesign: Bool
    ```

    The wrapper's projected value is the descriptor itself, so `$useNewDesign.key` is the flag key and `$useNewDesign.defaultValue` the baked-in default.

    `allFlags` lists every generated flag as a `FlagListItem`: its `key`, its `type`, and `makeString`, which renders the current value. Use it for a flag list of your own, on the main actor:

    ```swift
    let paths = BuntingPaths(bunting: Bunting.shared)
    for item in paths.allFlags {
        print("\(item.key) (\(item.type)) = \(item.makeString(Bunting.shared))")
    }
    ```

- **Deprecation warnings.** Archived flags carry a `deprecated` marker in the artifact; their accessors are annotated `@available(*, deprecated, message: "Flag archived")`, so call sites warn until you remove them. `@BuntingFlag` key paths to an archived flag don't warn. Archived flags are still served, so reads keep working until the flag is deleted.

!!! note "Where the baked-in default comes from"
    The default in each generated accessor is the seed's **development** value for that flag, whatever environment the app runs in. Date defaults are baked as `Date(timeIntervalSince1970:)` literals. At runtime the SDK evaluates the configuration it has for the configured environment; the baked default is used only when there is none, or the flag is missing from it.

## Set up codegen

### 1. Add the build plugin

=== "Swift package"

    ```swift
    .target(
        name: "MyApp",
        dependencies: [.product(name: "Bunting", package: "Bunting-Swift")],
        plugins: [.plugin(name: "BuntingCodegenPlugin", package: "Bunting-Swift")]
    )
    ```

=== "Xcode project"

    Select your app target, open **Build Phases → Run Build Tool Plug-ins**, and add `BuntingCodegenPlugin`. Xcode asks you to trust the plugin the first time it runs.

### 2. Fetch the seed config

You need a `BuntingConfig.plist` first; see [Installation & Configuration](installation.md#add-buntingconfigplist).

=== "Swift package"

    From the package directory:

    ```bash
    swift package --allow-writing-to-package-directory --allow-network-connections all fetch-config
    ```

    SwiftPM runs command plugins in a sandbox. The plugin doesn't declare the permissions it needs, so grant them on the command line: network access to download the artifact and its signature, and write access to save `BuntingConfig.json` in the package root. Without `--allow-network-connections`, the fetch fails with "Operation not permitted"; without `--allow-writing-to-package-directory`, the download is verified but the save fails.

=== "Xcode project"

    `swift package` needs a `Package.swift`, so run the `bunting-cli` executable directly from a checkout of the SDK (use the same version your app depends on):

    ```bash
    git clone --branch 1.0.0 https://github.com/BenjaminBriggs/Bunting-Swift
    cd Bunting-Swift
    swift run bunting-cli /path/to/MyApp/BuntingConfig.plist /path/to/MyApp/BuntingConfig.json
    ```

Either way, the config is downloaded from your `endpoint_url`, its signature is verified, it is decoded with the SDK's own decoder, and only then is `BuntingConfig.json` written. Commit the file: it is the codegen input and the SDK's offline seed.

### 3. Bundle the seed in your app

The SDK loads the seed at runtime from the main bundle, as the fallback when there is no verified cache (see the fallback chain in the [security model](../../concepts/security-model.md)). Add `BuntingConfig.json` to your app target with **Target Membership** checked so it is copied into the app bundle. Codegen finds the file on disk independently (see [where it looks](#buntingcodegenplugin)).

### 4. Build

The codegen plugin runs on every build of the target and regenerates the accessors when the seed changes:

```swift
// Instead of a string key:
let enabled = Bunting.shared.bool("store/use_new_paywall_design", default: false)

// Use the typed accessor:
let enabled = Bunting.shared.store.useNewPaywallDesign
```

## FetchConfigPlugin

The command plugin looks for `BuntingConfig.plist` in this order, relative to the package directory:

1. `BuntingConfig.plist`
2. `Resources/BuntingConfig.plist`
3. `Example/BuntingExample/BuntingConfig.plist`

It runs `bunting-cli` with that plist and writes `BuntingConfig.json` to the package root. `bunting-cli` takes the signature from the `x-bunting-signature` response header, or fetches `<endpoint_url>.sig` when the header is absent, and verifies it over the exact downloaded bytes. If the SDK's decoder would reject the artifact, nothing is saved; entries the SDK would skip are printed as warnings.

## BuntingCodegenPlugin

The build plugin looks for `BuntingConfig.json` relative to the package (or Xcode project) directory: first at the root, then in `Resources/`, `Sources/`, `Example/BuntingExample/` and `Example/`, then anywhere inside at most three nested directories, such as `App/Sources/Resources/BuntingConfig.json` (hidden directories are skipped). The first match wins.

### A missing or unusable seed never fails the build

If the seed is missing, isn't valid JSON, or has no `flags` object, the plugin generates a fallback file with an empty `allFlags` list and no flag accessors. The build succeeds, string-keyed reads keep working, and any typed path you reference (an accessor or a `@BuntingFlag` key path) fails to compile until a seed is present.

### Skipped flags

Codegen reads each flag's development `default` by the flag's declared `type`, never by its JSON shape, with the same value rules the runtime uses (see [Decoding rules](../../reference/config-artifact.md#decoding-rules-v1-contract)). A flag is skipped, with a build `warning:` naming it, when:

- its `type` isn't one of `bool`, `string`, `int`, `double`, `date`, `json`;
- its development `default` is missing, `null`, or not valid for the declared type (for example, a `json` default that is a raw object instead of a string);
- it uses the legacy `defaultValue` or `defaultdefault` key instead of `default`;
- its key has no ASCII letters or digits to build a name from.

Skipped flags get no accessor and are listed in the generated file's header comment. The rest of the seed still generates. Read a skipped flag with the string-keyed API if you need it.

### The one build failure

Codegen fails the build only when two generated names collide in the same scope. Distinct keys can map to one identifier (`promo/end_date` and `promo/end/date` both become `promo.endDate`), a root-level flag can clash with a namespace (`store` and `store/...`), and a generated name can't reuse an existing `Bunting` property such as `shared` or `environment`. The tool prints an `error:` naming both keys, because silently dropping one flag would be worse. Rename one of the flags in the dashboard and fetch the seed again.

## Keep the seed current

Fetch the seed again after you [publish](../../dashboard/publishing.md) flag changes you want to reference in code, and before each release, so the bundled fallback is recent. In CI:

```bash
swift package --allow-writing-to-package-directory --allow-network-connections all fetch-config
swift build
```

## Command-line tools

Both plugins wrap executables you can also run yourself (for example, with `swift run` from a checkout).

**`bunting-cli`** fetches, verifies and decodes the config, then writes it:

```bash
bunting-cli /path/to/BuntingConfig.plist [output-path]
```

The output path defaults to `BuntingConfig.json` in the current directory. Exit codes: `1` usage, plist or file-system error; `2` network error; `3` signature missing or invalid; `4` the SDK would reject the config (invalid JSON or header).

**`bunting-codegen`** generates the Swift file from a seed:

```bash
bunting-codegen /path/to/BuntingConfig.json /path/to/BuntingGenerated.swift
```

It exits `0` for a missing or invalid seed (after writing the fallback file) and `1` for a name collision.

## Troubleshooting

Plugin errors, missing typed accessors and signature failures are covered in [Troubleshooting](../../reference/troubleshooting.md).

## Next steps

- [Reading Flags](reading-flags.md): the string-keyed API the generated accessors wrap
- [Config artifact reference](../../reference/config-artifact.md): the format of `BuntingConfig.json`
- Plugin source: [`Plugins/`](https://github.com/BenjaminBriggs/Bunting-Swift/tree/main/Plugins) in Bunting-Swift
