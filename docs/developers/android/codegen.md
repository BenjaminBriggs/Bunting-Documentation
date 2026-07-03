# Typed Accessors & Gradle Plugin

The `com.bunting.codegen` Gradle plugin generates strongly-typed flag accessors from the seed config bundled in your app, and provides a task to refresh that seed from your published endpoint. It is the Android counterpart to the Swift SDK's codegen and `FetchConfigPlugin` plugins.

## Apply the plugin

```kotlin
plugins { id("com.bunting.codegen") }

buntingCodegen {
    packageName = "com.example.app.flags"   // default: com.bunting.generated
    // seedConfig defaults to src/main/assets/BuntingConfig.json
}
```

!!! warning "TODO"
    The plugin is not published to a plugin portal or Maven repository; it lives as an included build (`bunting-codegen-gradle/`) in the [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android) repository.

## Use the generated accessors

Flag keys normalize to `namespace/snake_case`; codegen turns each namespace into a nested accessor and each key into camelCase:

```kotlin
// "store/use_new_paywall_design" becomes:
Bunting.store.useNewPaywallDesign
```

(The Swift equivalent is `Bunting.shared.store.useNewPaywallDesign`.)

Generated type mappings differ from Swift in three cases: `int` surfaces as `Long`, `date` as `java.time.Instant`, `json` as `ByteArray?`. See [Differences from the Swift SDK](differences.md).

## Codegen never fails the build

A missing or invalid seed config does not break compilation: the plugin generates a fallback file, and [string-based access](reading-flags.md) keeps working. This means adding the plugin is safe before the seed exists, and a corrupted seed degrades gracefully rather than blocking CI.

## Refresh the seed: fetchBuntingConfig

The plugin also registers a `fetchBuntingConfig` task. It:

1. Reads the module's bootstrap file (`assets/bunting_config.json`).
2. Downloads `config.json` from the endpoint.
3. Verifies the detached JWS RS256 signature offline.
4. Only then overwrites the seed (`assets/BuntingConfig.json`), which refreshes both the codegen input and the config bundled with the app.

On any fetch or verification failure the task fails **without touching the existing seed**.

Run it from Android Studio's **Gradle tool window → (module) → Tasks → bunting → fetchBuntingConfig**, or from the command line:

```bash
./gradlew :app:fetchBuntingConfig
```

Run it after [publishing](../../dashboard/publishing.md) whenever you want the app's bundled defaults to match the latest published config.

## Next steps

- [Overrides & debug UI](debugging.md)
- [Differences from the Swift SDK](differences.md)
