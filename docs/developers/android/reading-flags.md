# Reading Flags

Once [configured](installation.md), flags read synchronously anywhere in your app. Evaluation is entirely local, with no network round-trip per read. For the evaluation rules themselves (override → variants in order → environment default) see [bucketing and evaluation](../../concepts/bucketing-and-evaluation.md).

## Read by string key

Accessors take the flag key and a default:

```kotlin
Bunting.bool("store/use_new_paywall_design", default = false)
```

Keys are the normalized `namespace/snake_case` identifiers from the dashboard. The supplied default is returned when the flag cannot be resolved. Flag types are bool, string, int, double, date (ISO 8601 UTC instant), and json (a string holding JSON text). Values decode by the declared type, not by JSON shape; see the [decoding rules](../../reference/config-artifact.md#decoding-rules-v1-contract) and [flags and variants](../../concepts/flags-and-variants.md).

!!! warning "TODO"
    The README only shows the `bool` accessor; the accessor signatures for the other flag types are not documented there; see the [source repository](https://github.com/BenjaminBriggs/Bunting-Android) for the full API surface.

For strongly-typed, code-completion-friendly access (`Bunting.store.useNewPaywallDesign`), use the [Gradle codegen plugin](codegen.md).

## Thread safety

Flag accessors are lock-free reads of an atomic snapshot and are safe from any thread. This differs from the Swift SDK, whose accessors are `@MainActor`; see [Differences from the Swift SDK](differences.md).

## Observe state in Compose

`Bunting.state` exposes a `StateFlow<BuntingState>` for Compose and other observability needs:

```kotlin
Bunting.state          // StateFlow<BuntingState>
```

Collect it to recompose when the loaded configuration changes.

## Refresh the config

```kotlin
Bunting.instance.refresh()   // suspend
```

`refresh()` is a suspend function; it also runs automatically when the app returns to the foreground (wired up by `:bunting-android`). Between refreshes, reads serve the cached, signature-verified config, falling back to the bundled seed when nothing has been fetched yet.

!!! warning "TODO"
    An `awaitInitialLoad()`-style API for suspending until the first config is available is not documented in the README.

## Next steps

- [Typed accessors & Gradle plugin](codegen.md)
- [Overrides & debug UI](debugging.md)
