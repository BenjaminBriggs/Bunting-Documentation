# Android Quickstart

Get a working feature flag in an Android app. This assumes a deployed admin with at least one app created. See [Deploy the Admin](deploy-admin.md) if you're not there yet.

**Requirements:** `minSdk` 26 or higher.

## 1. Add the SDK

The libraries are on Maven Central under the group `io.github.benjaminbriggs`, and the codegen plugin is on the Gradle Plugin Portal. Your app depends on `bunting-android`, which brings in the pure-JVM `bunting` core and `bunting-verify`; `bunting-debug` adds optional Compose debug screens.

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

Your app also needs the `android.permission.INTERNET` permission in its `AndroidManifest.xml`; the SDK doesn't add it for you.

## 2. Add the bootstrap to assets

The SDK bootstraps from `bunting_config.json` in your app's `src/main/assets/`: the URL of your app's `config.json`, the public keys that verify its signature, and the fetch policy.

Don't write it by hand. While signed in to the dashboard, open `https://<your-admin>/api/bootstrap/json?appIdentifier=<your-app>` to download it, and save it as `src/main/assets/bunting_config.json`.

Optionally, add a bundled seed config as `src/main/assets/BuntingConfig.json`. It is the offline fallback until a verified config has been fetched, and the input for codegen; the codegen plugin's `fetchBuntingConfig` task downloads it for you.

## 3. Configure Bunting

Configure once in `Application.onCreate`, with an explicit environment (`DEVELOPMENT`, `BETA` or `PRODUCTION`; Bunting never guesses):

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

Register `MyApplication` with `android:name` on the `<application>` element of your manifest if you haven't already. The SDK then loads its cached config, fetches the latest one, and verifies its signature on the device before using it; see the [security model](../concepts/security-model.md).

## 4. Read your first flag

Flag reads are synchronous and safe from any thread. Keys use the `namespace/snake_case` format shown in the dashboard:

```kotlin
if (Bunting.bool("store/use_new_paywall_design", default = false)) {
    showNewPaywall()
}
```

In Compose, a flag read alone doesn't recompose when a new config loads or an override changes. Collect `Bunting.state`, a `StateFlow<BuntingState>`, and key the read on it so it runs again on every change:

```kotlin
@Composable
fun PaywallEntry() {
    val state by Bunting.state.collectAsState()
    val useNewPaywall = remember(state) {
        Bunting.bool("store/use_new_paywall_design", default = false)
    }
    if (useNewPaywall) NewPaywall() else LegacyPaywall()
}
```

The SDK refreshes each time the app comes to the foreground; to refresh manually, call the suspending `Bunting.instance.refresh()` from a coroutine. See [Observe state](../developers/android/reading-flags.md#observe-state) for the imports and details.

## 5. Two things worth knowing about

- **Codegen:** the `io.github.benjaminbriggs.bunting.codegen` Gradle plugin generates typed accessors from your seed config (`store/use_new_paywall_design` becomes `Bunting.store.useNewPaywallDesign`) and adds a `fetchBuntingConfig` task that refreshes the seed; see [Typed Accessors & Gradle Plugin](../developers/android/codegen.md).
- **Debug UI:** `BuntingInfoScreen()` (a read-only inspector) and `BuntingDebugScreen()` (override editing, environment switching) from `bunting-debug`; see [Overrides & Debug UI](../developers/android/debugging.md).

## Next steps

- [Installation & Configuration](../developers/android/installation.md): artifacts, the bootstrap document and every `configure` option
- [Reading Flags](../developers/android/reading-flags.md): all flag types, `StateFlow`, refresh
- [Typed Accessors & Gradle Plugin](../developers/android/codegen.md): the Gradle plugin and `fetchBuntingConfig`
- [Overrides & Debug UI](../developers/android/debugging.md): overrides and the Compose debug screens
- [Events, Identity & Advanced](../developers/android/advanced.md): events, identity, backup, caching
- [Differences from the Swift SDK](../developers/android/differences.md)
- [Bunting-Android on GitHub](https://github.com/BenjaminBriggs/Bunting-Android): source, example apps and build instructions
