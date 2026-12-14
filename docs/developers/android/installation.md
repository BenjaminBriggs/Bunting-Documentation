# Installation & Configuration

The Android SDK fetches your app's signed `config.json`, verifies its detached JWS (RS256) signature on the device, caches it, and evaluates flags locally. It is the Android counterpart to the [Swift SDK](../swift/installation.md); the ways the two differ are listed in [Differences from the Swift SDK](differences.md). For the shortest path to a first flag read, see the [Android quickstart](../../getting-started/android-quickstart.md).

Source: [BenjaminBriggs/Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android).

## Requirements

- Android `minSdk` 26 or higher
- The libraries are compiled to Java 17 bytecode
- The codegen plugin needs the Android Gradle Plugin in the module it is applied to

## Artifacts

The libraries are on Maven Central under the group `io.github.benjaminbriggs`; each artifact ID is the module name. The Kotlin packages are `com.bunting.*`.

| Artifact | Type | Contents |
|---|---|---|
| `bunting-android` | Android library | `Bunting.configure(context, …)`, device context, loading the bootstrap and seed from assets, foreground auto-refresh. Depends on `bunting`. |
| `bunting` | Pure JVM | Models, evaluation, config store, identity, overrides, and the `Bunting` / `BuntingClient` API. Depends on `bunting-verify`. |
| `bunting-verify` | Pure JVM | Detached JWS (RS256) verification. |
| `bunting-debug` | Android library (Compose) | `BuntingInfoScreen` and `BuntingDebugScreen`; see [Overrides & Debug UI](debugging.md). |
| `io.github.benjaminbriggs.bunting.codegen` | Gradle plugin (Plugin Portal) | Typed accessors and the `fetchBuntingConfig` task; see [Typed Accessors & Gradle Plugin](codegen.md). |
| `bunting-cli` | Command-line tool | Not on Maven: each [GitHub release](https://github.com/BenjaminBriggs/Bunting-Android/releases) attaches `bunting-cli-<version>.zip`; see [Command-line tool](#command-line-tool). |

## Install

```kotlin
// settings.gradle.kts
pluginManagement {
    repositories {
        gradlePluginPortal()
        google()
        mavenCentral()
    }
}
dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
    }
}
```

```kotlin
// app/build.gradle.kts
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("io.github.benjaminbriggs.bunting.codegen") version "1.0.0"   // optional: typed accessors
}

dependencies {
    implementation("io.github.benjaminbriggs:bunting-android:1.0.0")   // brings in bunting and bunting-verify
    implementation("io.github.benjaminbriggs:bunting-debug:1.0.0")     // optional: Compose debug screens
}
```

A pure-JVM project (no Android) depends on `io.github.benjaminbriggs:bunting:1.0.0` instead; see [Pure-JVM setup](#pure-jvm-setup).

The SDK's manifest doesn't request network access, so declare it in your app's `AndroidManifest.xml` if it doesn't already:

```xml
<uses-permission android:name="android.permission.INTERNET" />
```

Without it every fetch fails, and the SDK quietly keeps serving its cached config, the bundled seed or your defaults.

## Add the bootstrap files

Put two files in your app module's `src/main/assets/` directory:

- `bunting_config.json` (required): the bootstrap document with the endpoint, public keys and fetch policy.
- `BuntingConfig.json` (optional): a bundled seed config. The SDK uses it until it has a verified cache, and the codegen plugin generates accessors from it. Create or update it with [`fetchBuntingConfig`](codegen.md#refresh-the-seed-fetchbuntingconfig).

Get `bunting_config.json` from the admin: while signed in to the dashboard, open `https://<your-admin>/api/bootstrap/json?appIdentifier=<your-app>`, which downloads the file with every public key the app currently trusts. (The dashboard's **SDK Integration** tab offers only the Apple plist.)

```json
{
  "app_identifier": "my-app",
  "endpoint_url": "https://cdn.example.com/flags/my-app/config.json",
  "public_keys": [
    { "kid": "key-2025-01", "pem": "-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA...\n-----END PUBLIC KEY-----" }
  ],
  "fetch_policy": { "min_interval_seconds": 21600, "hard_ttl_days": 7 }
}
```

| Key | Purpose |
|---|---|
| `app_identifier` | The app's identifier in the admin. Required. |
| `endpoint_url` | Full URL of the `config.json` artifact; it must end with `config.json`. When the `x-bunting-signature` response header is absent, the SDK fetches the signature from this URL with `.sig` appended. Required. |
| `public_keys` | RS256 public keys as `{kid, pem}`. The SDK verifies with the key whose `kid` matches the signature's header, so several can be trusted during a rotation; see the [security model](../../concepts/security-model.md). Required. |
| `fetch_policy.min_interval_seconds` | Minimum seconds between fetch attempts. Required. |
| `fetch_policy.hard_ttl_days` | After this many days without a full download, the next fetch skips the conditional headers and downloads the artifact again. Required. |

The admin sets these per app; the defaults are in [Fetch and cache semantics](../../reference/config-artifact.md#fetch-and-cache-semantics). Runtime fetch behavior is covered in [Events, Identity & Advanced](advanced.md#fetching-and-caching).

## Configure the SDK

Call `configure` once, on the main thread, from `Application.onCreate`:

```kotlin
import android.app.Application
import com.bunting.Bunting
import com.bunting.android.configure
import com.bunting.model.BuntingEnvironment

class MyApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        Bunting.configure(this, BuntingEnvironment.PRODUCTION)
    }
}
```

`configure` is an extension function in `com.bunting.android`, so it needs its own import. The full signature:

```kotlin
fun Bunting.configure(
    context: Context,
    environment: BuntingEnvironment,
    customAttributes: (String) -> Boolean = { false },
    bootstrapAssetName: String = "bunting_config.json",
    seedAssetName: String? = "BuntingConfig.json",
    autoRefreshOnForeground: Boolean = true,
    scope: CoroutineScope = MainScope(),
): BuntingClient
```

| Parameter | Purpose |
|---|---|
| `environment` | `BuntingEnvironment.DEVELOPMENT`, `BETA` or `PRODUCTION`. The SDK never infers one; see [Understand Environments](../../dashboard/environments.md). |
| `customAttributes` | Answers `custom_attribute` conditions; see [Custom attributes](advanced.md#custom-attributes). |
| `bootstrapAssetName` | Asset name of the bootstrap document. |
| `seedAssetName` | Asset name of the bundled seed, or `null` to use no seed. A missing seed asset is fine. |
| `autoRefreshOnForeground` | Refresh each time the app comes to the foreground; see [Auto-refresh](advanced.md#auto-refresh). It registers an observer on `ProcessLifecycleOwner`, which Android allows only on the main thread, so with this on, `configure` throws `IllegalStateException` on any other thread, after it has already installed the client. |
| `scope` | The coroutine scope the initial load and foreground refreshes run on. |

`configure` reads the bootstrap synchronously and throws if the asset is missing, isn't valid JSON, lacks a required field, or has an `endpoint_url` that doesn't end with `config.json`. It returns the `BuntingClient`, which is also available afterwards as `Bunting.instance`. The client then loads the cached config (or the seed) and makes its first fetch on `scope`, subject to `min_interval_seconds`. Calling `configure` again replaces the client.

!!! warning "Known issue"
    Call `configure` once per process. A second call installs a new client for `Bunting` and `Bunting.instance`, but the previous client isn't shut down: with `autoRefreshOnForeground`, its foreground observer stays registered, so it keeps fetching, and because both clients publish to the same `Bunting.state`, its snapshot can replace the new client's. **Workaround:** configure in `Application.onCreate` only. To change environment at runtime, use [`setEnvironment`](advanced.md#switch-environment-at-runtime) instead of configuring again.

Flag reads through `Bunting` before `configure` runs return the default you pass, with a one-time warning in the log. `Bunting.instance` throws `IllegalStateException` until then; check `Bunting.isConfigured` if you need to.

## Pure-JVM setup

Without Android, build a `BuntingOptions` yourself and pass it to `Bunting.configure(options)`. You supply the environment, the bootstrap (a `BootstrapConfig` from `com.bunting.storage`; parse `bunting_config.json` into one with the SDK's JSON settings, `BuntingJson.decodeFromString(BootstrapConfig.serializer(), text)`, where `BuntingJson` is in `com.bunting.model`), a data directory, a `ContextProvider` for the device context (`StaticContextProvider` wraps a fixed `EvaluationContext`), and a coroutine scope; optional parameters cover the custom attributes resolver and a seed loader. There is no foreground auto-refresh. [`BuntingOptions.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/BuntingOptions.kt) has the full signature. `nowMillis` supplies the clock (`System::currentTimeMillis` by default); tests can replace it to step past `min_interval_seconds` without waiting.

On Android you can assemble `BuntingOptions` the same way, for example to choose your own data directory or scope, from the pieces `configure(context, environment)` uses: `AssetBootstrapLoader.load(context, assetName)` parses the bootstrap asset, `AssetBootstrapLoader.loadSeedBytes(context, assetName)` reads the seed (`null` if it's missing), and `AndroidContextProvider(context)` reads the device context. A client configured this way doesn't register the foreground observer, so call `refresh()` yourself.

## Command-line tool

`bunting-cli` fetches your app's published config, verifies its signature and decodes it exactly as the SDK would, then saves it. Use it to check a published config from a terminal or a CI job.

It isn't on Maven Central. Download `bunting-cli-<version>.zip` from the [GitHub release](https://github.com/BenjaminBriggs/Bunting-Android/releases) for your SDK version and unzip it. It needs Java 21 or later, which the launch script finds through `JAVA_HOME` or on your `PATH`. Run it with the app's bootstrap document:

```bash
bunting-cli-<version>/bin/bunting-cli path/to/bunting_config.json [output-path]
```

On Windows, run `bin\bunting-cli.bat` instead. There are no subcommands or options: it takes the bootstrap path and an optional output path.

It reads the endpoint and public keys from the bootstrap document and downloads `config.json`. It takes the signature from the `x-bunting-signature` response header, or fetches `<endpoint_url>.sig` when the header is absent, and verifies it over the exact downloaded bytes. Then it decodes the config, printing a warning for each entry the SDK would skip or that could never match. Only if all of that succeeds does it write the downloaded bytes, unchanged, to the output path (`BuntingConfig.json` in the current directory by default).

| Exit code | Meaning |
|---|---|
| `0` | The config was fetched, verified, decoded and saved. |
| `1` | No arguments, a bootstrap document it couldn't read or parse, or an output file it couldn't write. |
| `2` | A network error fetching `config.json`, or a response other than `200`. |
| `3` | No signature (no header, and the `.sig` request failed or returned nothing), or the signature didn't verify. |
| `4` | The SDK would reject the config: invalid JSON or an invalid header. |

To refresh the seed bundled in your app, use the codegen plugin's [`fetchBuntingConfig`](codegen.md#refresh-the-seed-fetchbuntingconfig) task instead.

## Example apps

The repository has two example apps, both modules of the same Gradle build:

- [`example/`](https://github.com/BenjaminBriggs/Bunting-Android/tree/main/example): a Compose demo of configuration, generated accessors, `Bunting.state` and manual refresh, running from a bundled seed.
- [`example-local/`](https://github.com/BenjaminBriggs/Bunting-Android/tree/main/example-local): a harness that fetches, verifies and evaluates configs published by an admin running on your machine.

Open the repository root in Android Studio (not `example/`, which has no Gradle build of its own), then pick the `example` or `example-local` run configuration.

## Next steps

- [Reading Flags](reading-flags.md)
- [Typed Accessors & Gradle Plugin](codegen.md)
- [Overrides & Debug UI](debugging.md)
- [Events, Identity & Advanced](advanced.md)
- [Differences from the Swift SDK](differences.md)
