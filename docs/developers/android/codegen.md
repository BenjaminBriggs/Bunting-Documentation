# Typed Accessors & Gradle Plugin

The `io.github.benjaminbriggs.bunting.codegen` Gradle plugin generates strongly-typed flag accessors from the seed config bundled in your app, and provides a task to refresh that seed from your published endpoint. It is the Android counterpart to the Swift SDK's codegen and `FetchConfigPlugin` plugins.

## Apply the plugin

```kotlin
plugins { id("io.github.benjaminbriggs.bunting.codegen") version "1.0.0" }

buntingCodegen {
    packageName = "com.example.app.flags"   // default: com.bunting.generated
    // seedConfig defaults to src/main/assets/BuntingConfig.json
}
```

The plugin is published on the Gradle Plugin Portal, so make sure `gradlePluginPortal()` is in your `pluginManagement` repositories (see [Installation](installation.md#install)). Its source is the `bunting-codegen-gradle/` included build in the [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android) repository.

## Use the generated accessors

Flag keys normalize to `namespace/snake_case`; codegen turns each namespace into a nested accessor and each key into camelCase:

```kotlin
// "store/use_new_paywall_design" becomes:
Bunting.store.useNewPaywallDesign
```

(The Swift equivalent is `Bunting.shared.store.useNewPaywallDesign`.)

Generated type mappings differ from Swift in three cases: `int` surfaces as `Long`, `date` as `java.time.Instant`, `json` as `ByteArray?`. See [Differences from the Swift SDK](differences.md).

## What gets an accessor

Defaults come from the development environment and are read by each flag's declared `type`, never by JSON shape (the same [decoding rules](../../reference/config-artifact.md#decoding-rules-v1-contract) the runtime uses). A flag the SDK would skip when decoding (unknown type, a missing environment, a default in any environment that isn't valid for its type, or `variants` that isn't an array) gets **no accessor and a build warning**. Use [string-based access](reading-flags.md) for it if you need it.

Flag keys that are Kotlin keywords are backticked, and leading digits are prefixed with `_` (`2fa_enabled` becomes `Bunting._2faEnabled`).

Generated accessors read through the `Bunting.bool(...)`-style facade, so before `Bunting.configure` runs they **return the seed's development default** instead of throwing.

## Codegen never fails the build over the seed

A missing or invalid seed config does not break compilation: the plugin generates a fallback file, and string-based access keeps working. Adding the plugin is safe before the seed exists, and a corrupted seed degrades gracefully rather than blocking CI.

The one exception is two flags whose keys map to the same accessor (for example `dark_mode` and `dark-mode`). The build fails and names both keys, because one accessor would otherwise silently shadow the other. Rename one of the flags in the admin.

## Refresh the seed: fetchBuntingConfig

The plugin also registers a `fetchBuntingConfig` task. It:

1. Reads the module's bootstrap file (`assets/bunting_config.json`).
2. Downloads `config.json` from the endpoint.
3. Verifies the detached JWS RS256 signature offline.
4. Checks the payload is a usable seed. It rejects what the SDK's decoder rejects at header level: invalid JSON, a `schema_version` other than 1, a missing `config_version` or `app_identifier`, a `published_at` that isn't a UTC instant, and `flags`, `tests` or `rollouts` that aren't objects. Flags codegen will skip are reported as warnings.
5. Only then overwrites the seed (`assets/BuntingConfig.json`), which refreshes both the codegen input and the config bundled with the app.

On any fetch, verification, or validation failure the task fails **without touching the existing seed**. The seed is saved without its signature on purpose: it ships inside the signed app, and the SDK treats it as unverified.

Run it from Android Studio's **Gradle tool window → (module) → Tasks → bunting → fetchBuntingConfig**, or from the command line:

```bash
./gradlew :app:fetchBuntingConfig
```

Run it after [publishing](../../dashboard/publishing.md) whenever you want the app's bundled defaults to match the latest published config.

## Next steps

- [Overrides & debug UI](debugging.md)
- [Differences from the Swift SDK](differences.md)
