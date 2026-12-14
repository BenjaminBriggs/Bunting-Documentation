# Reading Flags

Once [configured](installation.md), flags read synchronously from any thread. Evaluation is entirely local, with no network round trip per read. For the evaluation order itself (override, then variants in order, then the environment default), see [Bucketing & Evaluation](../../concepts/bucketing-and-evaluation.md).

## Read by string key

The `Bunting` object has one accessor per flag type:

```kotlin
import com.bunting.Bunting
import java.time.Instant

val showNewPaywall: Boolean = Bunting.bool("store/use_new_paywall_design", default = false)
val headline: String = Bunting.string("onboarding/headline_copy", default = "Welcome")
val maxUploads: Long = Bunting.int("features/max_upload_size", default = 25L)
val discount: Double = Bunting.double("pricing/intro_discount", default = 0.10)
val deadline: Instant = Bunting.date("campaign/end_date", default = Instant.MAX)
val sections: ByteArray? = Bunting.jsonData("layout/home_sections")   // UTF-8 JSON text
```

`int` flags read as `Long` and `date` flags as `java.time.Instant`. `jsonData` returns the JSON text as UTF-8 bytes for you to parse with your JSON library. The same accessors exist on `BuntingClient` (`Bunting.instance.bool(...)` and so on).

Keys are the `namespace/snake_case` identifiers from the dashboard; see [Flags, Variants & Environments](../../concepts/flags-and-variants.md). For generated properties such as `Bunting.store.useNewPaywallDesign`, use the [codegen plugin](codegen.md).

### What a read returns

An accessor returns the default you pass when:

- `Bunting.configure` hasn't run yet (the SDK logs a one-time warning);
- no configuration has loaded yet (no verified cache, fetched config or seed);
- the flag doesn't exist in the active configuration, or the SDK skipped it while decoding;
- the flag has a different type from the accessor (for example, a `string` flag read with `int`).

The one conversion is `double`, which also reads an `int` flag: `double` on an `int` flag returns its value as a `Double`. Every other mismatch returns your default.

Once `configure` has run, a local [override](debugging.md#overrides) takes precedence over all of this, provided you read it with the accessor for the flag's type. Otherwise the value comes from evaluating the flag for the active environment.

!!! warning "Known issue"
    The SDK [memoizes](advanced.md#memoization) each result under a key that leaves out the call-site default. When a flag is missing from the loaded configuration, the first read caches its `default`, and later reads of that key get that cached value, not their own default. For example, `Bunting.int("limits/max_items", default = 10L)` followed by `Bunting.int("limits/max_items", default = 20L)` returns `10` both times, and a `double` read after them returns `10.0`, until the cache is next cleared. Until this is fixed, pass the same default everywhere you read a key, or read it only through its [generated accessor](codegen.md), which always passes the seed's development default.

`jsonData` has no default parameter:

| Situation | `jsonData` returns |
|---|---|
| The flag is a `json` flag | Its UTF-8 bytes |
| The flag is missing, or no configuration has loaded | The bytes of `{}` (not `null`) |
| The key names a flag of another type | `null` |
| The flag is missing and another accessor already read it (see the known issue above) | `null` |
| `Bunting.configure` hasn't run | `null` |

## Thread safety

Reads are safe from any thread, coroutine or worker without switching to the main thread. Each read takes the client's current state from an atomic snapshot, and holds a short internal lock only while it checks or fills the memoization cache; it never waits on the network or the disk. Results are memoized; see [Memoization](advanced.md#memoization).

## Observe state

`Bunting.state` is a `StateFlow<BuntingState>`: one immutable snapshot of the client's observable state, republished whenever the configuration, environment, overrides or identity change. `Bunting.instance.state` is the same flow.

Flag reads themselves aren't observable, so collecting the flow isn't enough: a composable recomposes only when it reads the collected value. Key the flag read on `state` so it runs again each time the state changes:

```kotlin
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import com.bunting.Bunting

@Composable
fun PaywallEntry() {
    val state by Bunting.state.collectAsState()
    // Reading `state` subscribes this composable; the flag is read again on every change.
    val useNewPaywall = remember(state) {
        Bunting.bool("store/use_new_paywall_design", default = false)
    }
    if (useNewPaywall) {
        NewPaywall()
    } else {
        LegacyPaywall()
    }
}
```

`BuntingState` carries `environment`, `configuration`, `configVersion`, `publishedAt`, `signatureVerified`, `configSource` (`FETCHED`, `CACHE` or `SEED`), `lastFetchTimeMillis`, `etag`, `localId` and `overrides`. It is `BuntingState.EMPTY` until `configure` runs.

## Refresh the config

The SDK fetches once after `configure` and, by default, again each time the app comes to the foreground (see [Auto-refresh](advanced.md#auto-refresh)). To refresh manually, call the suspending `refresh()`:

```kotlin
scope.launch {
    Bunting.instance.refresh()
}
```

`refresh()` never throws: a failed fetch keeps the current configuration. It is rate-limited by `min_interval_seconds`, so within that interval it makes no network request. It always clears the memoization cache and sets `Bunting.state` again, but `state` is a `StateFlow`, which emits only a value that differs from the current one: when nothing changed (for example, the rate limit skipped the fetch), collectors see no new value.

### Wait for the first load

`awaitInitialLoad()` suspends until the initial cache or seed load and the first refresh have finished, which is useful before reading flags on a splash screen:

```kotlin
scope.launch {
    Bunting.instance.awaitInitialLoad()
    val enabled = Bunting.bool("store/use_new_paywall_design", default = false)
}
```

## Next steps

- [Typed Accessors & Gradle Plugin](codegen.md)
- [Overrides & Debug UI](debugging.md)
- [Events, Identity & Advanced](advanced.md)
