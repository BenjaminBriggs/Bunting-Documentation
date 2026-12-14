# Typed Accessors & Gradle Plugin

The `io.github.benjaminbriggs.bunting.codegen` Gradle plugin generates typed flag accessors from the seed config bundled in your app, and adds a `fetchBuntingConfig` task that refreshes that seed from your published endpoint. It is the Android counterpart to the Swift SDK's [`BuntingCodegenPlugin` and `FetchConfigPlugin`](../swift/codegen.md).

## Apply the plugin

The plugin is on the Gradle Plugin Portal, so `gradlePluginPortal()` must be in your `pluginManagement` repositories (see [Installation](installation.md#install)). Apply it to an Android application or library module; in a module without the Android Gradle Plugin it logs a warning and generates nothing.

```kotlin
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("io.github.benjaminbriggs.bunting.codegen") version "1.0.0"
}

buntingCodegen {
    packageName = "com.example.app.flags"   // default: com.bunting.generated
}
```

| Property | Default | Purpose |
|---|---|---|
| `packageName` | `com.bunting.generated` | Package of the generated `BuntingGenerated.kt`. |
| `seedConfig` | `src/main/assets/BuntingConfig.json` | The seed that codegen reads and `fetchBuntingConfig` overwrites. |
| `bootstrapConfig` | `src/main/assets/bunting_config.json` | The bootstrap document `fetchBuntingConfig` reads. |

For each build variant the plugin registers a `generate<Variant>BuntingFlags` task and adds its output to the variant's sources, so the accessors stay in sync with the seed on every build (the task reruns only when its inputs change). The plugin's source is the `bunting-codegen-gradle/` included build in [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android/tree/main/bunting-codegen-gradle).

## Use the generated accessors

Each namespace becomes an extension property on `Bunting`, and each flag a property on it, in camelCase:

```kotlin
import com.bunting.Bunting
import com.example.app.flags.store   // generated extension property

val enabled: Boolean = Bunting.store.useNewPaywallDesign   // "store/use_new_paywall_design"
```

The generated declarations are `public` extension properties in `packageName`, so import them like any other extension. The naming rules:

- Only the first `/` creates a namespace; deeper segments are joined into the property name (`a/b/c` becomes `Bunting.a.bC`). A key without `/` becomes a property directly on `Bunting`.
- Any character other than an ASCII letter or digit separates words, and words are joined in camelCase.
- Kotlin hard keywords (such as `object` or `in`) are wrapped in backticks, and a name that starts with a digit gets a `_` prefix (`2fa_enabled` becomes `Bunting._2faEnabled`).
- A namespace generates a class named after it with a `Flags` suffix (for example `StoreFlags`).

Property types: `bool` is `Boolean`, `string` is `String`, `int` is `Long`, `double` is `Double`, `date` is `java.time.Instant`, and `json` is `ByteArray?`.

Each property calls the matching `Bunting` accessor with the seed's **development** default filled in (for example `Bunting.bool("store/use_new_paywall_design", false)`). So before `Bunting.configure` runs, a generated property returns that default instead of throwing; at runtime the SDK evaluates the configuration it has for the configured environment.

Archived flags are annotated `@Deprecated("Flag archived")`, so call sites warn until you remove them. Archived flags are still served, so reads keep working until the flag is deleted.

## What gets an accessor

Codegen reads defaults by each flag's declared `type`, never by JSON shape, with the same rules the runtime decoder uses (see [Decoding rules](../../reference/config-artifact.md#decoding-rules-v1-contract)). A flag gets **no accessor and a build warning** when:

- the SDK would skip it when decoding: an unknown type, a missing environment, a default in any environment that isn't valid for its type, or `variants` that isn't an array;
- its namespace or name has no ASCII letters or digits;
- its accessor would be hidden by a member of `Bunting` with the same name (`state`, `instance` or `isConfigured`).

Read a skipped flag with the [string-keyed API](reading-flags.md) if you need it.

### Codegen never fails the build over the seed

A missing or invalid seed doesn't break compilation: the plugin generates a fallback file with no accessors, and string-keyed reads keep working. Adding the plugin before the seed exists is safe, and a corrupted seed degrades gracefully instead of blocking CI.

The one exception is two flags whose keys map to the same accessor (for example `dark_mode` and `dark-mode`). The build fails and names both keys, because one accessor would otherwise silently shadow the other. Rename one of the flags in the dashboard.

## Refresh the seed: fetchBuntingConfig

The plugin also registers a `fetchBuntingConfig` task in the `bunting` group. It:

1. Reads the bootstrap document (`bootstrapConfig`).
2. Downloads `config.json` from its endpoint.
3. Verifies the detached JWS (RS256) signature against the bootstrap's public keys.
4. Checks that the payload is a usable seed. It rejects what the SDK's decoder rejects at header level: invalid JSON, a `schema_version` other than 1, a missing `config_version` or `app_identifier`, a `published_at` that isn't a UTC instant, and `flags`, `tests` or `rollouts` that aren't objects. Flags codegen will skip are reported as warnings.
5. Only then overwrites the seed (`seedConfig`), which updates both the codegen input and the config bundled with the app.

On any fetch, verification or validation failure the task fails **without touching the existing seed**. The seed is saved without its signature on purpose: it ships inside the signed app, and the SDK treats it as unverified.

Run it from Android Studio's **Gradle tool window → (module) → Tasks → bunting → fetchBuntingConfig**, or from the command line:

```bash
./gradlew :app:fetchBuntingConfig
```

Run it after you [publish](../../dashboard/publishing.md) flag changes you want to reference in code, and before each release, so the bundled fallback is recent.

## Troubleshooting

Gradle task failures and signature problems are covered in [Troubleshooting](../../reference/troubleshooting.md).

## Next steps

- [Overrides & Debug UI](debugging.md)
- [Differences from the Swift SDK](differences.md)
