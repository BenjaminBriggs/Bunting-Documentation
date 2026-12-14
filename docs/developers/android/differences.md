# Differences from the Swift SDK

Both SDKs implement the same wire contract and pass the same cross-SDK conformance bundle, so a given artifact, device context and identity resolve every flag to the same value. The rows below are where their APIs and platform behavior differ. If you maintain both integrations, these are the ones to know.

## API and threading

| Area | Swift SDK | Android SDK |
|---|---|---|
| Entry point | `Bunting.shared`, an `@Observable` instance | The `Bunting` object for reads and `Bunting.instance` (a `BuntingClient`) for everything else |
| Reads before `configure` | `Bunting.shared` creates a production instance on first access | Reads return the caller's default with a one-time warning; `Bunting.instance` throws |
| Threading | Flag accessors are `@MainActor` | Accessors read an atomic snapshot, holding a short internal lock around the memoization cache; safe from any thread |
| Observing changes | `@Observable` properties; override changes aren't observed, so they don't re-render views | `Bunting.state`, a `StateFlow<BuntingState>`, republished on override changes too |
| Waiting for the first load | No API | `awaitInitialLoad()` |
| Bootstrap | `BuntingConfig.plist` in the main bundle | `bunting_config.json` in `assets/`, which also carries `app_identifier` and requires `endpoint_url` to end in `config.json` |
| `int` and `date` values | `Int` and `Date` | `Long` and `java.time.Instant` |
| Override values | `setOverride(_:value:)` takes `Any?` and matches it to the accessor's type | `setOverride` takes an `OverrideValue` and matches it to the flag's declared type when the flag is loaded |
| Previews and tests | `Bunting.preview(...)` builds an in-memory instance | `Bunting.configure(BuntingOptions(...))` with a temporary data directory and a `StaticContextProvider` |

## Identity and storage

| Area | Swift SDK | Android SDK |
|---|---|---|
| Identity storage | A Keychain item, not synced through iCloud Keychain | `identity.json` in the app's files directory |
| Identity across apps | Shared when apps pass the same `keychainAccessGroup` | Each app has its own |
| Identity after reinstall | The Keychain item usually survives deleting the app on iOS | Deleted with the app, unless Android backup restores it ([details](advanced.md#android-backup)) |
| Identity at launch | Read asynchronously; flags return defaults until it loads | Read synchronously inside `configure` |
| Overrides | `UserDefaults` | `overrides.json` in the files directory |
| Config cache | `Application Support/Bunting/` | `Bunting/` in the files directory |

## Events, refresh and debug UI

| Area | Swift SDK | Android SDK |
|---|---|---|
| Events hook | `eventsDelegate` is a **weak** reference; you keep the delegate alive | `eventsListener` is a **strong** reference; set it to `null` when you're done |
| Event thread | Always the main actor | The thread that triggered the event |
| `didFallbackToDefault` | Declared but never called | Called when a read falls back to the caller's default; for a missing key, only on a memoization cache miss |
| Foreground refresh | `willEnterForeground` on iOS, tvOS and visionOS, `willBecomeActive` on macOS, none on watchOS; always on | `ProcessLifecycleOwner` `onStart`; turn off with `autoRefreshOnForeground = false` |
| Info screen pull to refresh | Re-reads the SDK's state without fetching | Calls `refresh()` |
| Debug UI | SwiftUI views reading `@Environment(\.bunting)` | Compose screens taking a `client` parameter |

Both debug UIs list flags from the configuration loaded at runtime, so neither needs codegen.

## Codegen

| Area | Swift SDK | Android SDK |
|---|---|---|
| Tooling | SwiftPM build plugin plus a `fetch-config` command plugin | One Gradle plugin with a `fetchBuntingConfig` task |
| Generated types | `int` as `Int`, `date` as `Date`, `json` as `JSONData?` | `int` as `Long`, `date` as `Instant`, `json` as `ByteArray?` |
| Visibility | `internal` members of the target | `public` extension properties in `packageName`, imported where used |
| Namespace types | `<Name>Namespace` structs | `<Name>Flags` classes |
| Which flags get an accessor | Checks the `type` and the development `default` | Skips anything the runtime decoder would skip, checking every environment |
| A flag named like an SDK member | Fails the build | Skipped with a warning (`state`, `instance`, `isConfigured`) |
| Property wrapper | `@BuntingFlag` with `BuntingPaths` descriptors and an `allFlags` list | None |

For everything else, see the [Swift guides](../swift/installation.md) and the [Android guides](installation.md), and the source repositories ([Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift), [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android)).
