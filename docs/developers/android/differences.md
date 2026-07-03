# Differences from the Swift SDK

The Android SDK mirrors the Swift SDK's behavior (both are certified against the same cross-SDK conformance bundle), but a handful of divergences are deliberate and documented. If you maintain both integrations, these are the rows to know.

| Area | Swift SDK | Android SDK | Practical implication |
|---|---|---|---|
| Identity persistence | Keychain-backed UUID with iCloud sync | Per-install UUID persisted in app storage; no iCloud-Keychain equivalent | Identity does not survive reinstall or sync across devices, so [test and rollout bucketing](../../concepts/bucketing-and-evaluation.md) re-assigns after a reinstall, and a user's Android and Apple devices bucket independently. |
| Storage | Platform storage per Swift SDK | File-backed `KeyValueStore` in app-private `filesDir` with atomic temp-then-rename writes, not DataStore | Same guarantees for these tiny single-process maps with no extra dependency: nothing to configure, but don't expect DataStore in the dependency tree. |
| Threading | Flag accessors are `@MainActor` | Flag accessors are lock-free reads of an atomic snapshot, safe from any thread | You can [read flags](reading-flags.md) from background threads, coroutines, or workers without hopping to the main thread. |
| Events listener lifetime | Delegate reference per Swift SDK | `BuntingClient.eventsListener` is a plain nullable reference, **not** weak | Clear the listener when its lifetime ends (e.g. set it to `null`) or the SDK will keep it (and anything it captures) alive. |
| Debug-UI flag enumeration | Flag list comes from a generated `allFlags` list | Screens enumerate flags from the loaded configuration at runtime | The [debug UI](debugging.md) works without the codegen plugin, and its list always reflects whatever config is currently loaded. |
| Codegen: `int` flags | `Int` | `Long` | Call sites consuming generated int accessors get a `Long`; convert explicitly where an `Int` is required. |
| Codegen: `date` flags | `Date` | `java.time.Instant` | Dates (ISO 8601 in the config) arrive as `Instant`; use `java.time` APIs rather than `java.util.Date`. |
| Codegen: `json` flags | `Data` | `ByteArray?` | JSON payloads are nullable raw bytes; null-check before decoding with your JSON library. |

Codegen on Android also emits namespace classes (for example `StoreFlags`) via string templates; see [Typed accessors & Gradle plugin](codegen.md) for how generation works.

For everything not listed here, behavior is intentionally identical across SDKs; see the [Swift developer guide](../swift/installation.md) and the source repositories ([Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift), [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android)) for API-level detail.
