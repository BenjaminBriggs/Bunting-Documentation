# Events, Identity & Advanced

Custom attributes, observability hooks, the device identity, runtime environment switching, the config fingerprint, auto-refresh, and how the SDK fetches, stores and memoizes. For setup, see [Installation & Configuration](installation.md).

## Custom attributes

The `customAttributes` parameter of `Bunting.configure` answers `custom_attribute` conditions in your flag rules. The evaluator calls it synchronously with the attribute name; return `true` if the attribute applies to the current user:

```kotlin
Bunting.configure(
    this,
    BuntingEnvironment.PRODUCTION,
    customAttributes = { attribute ->
        when (attribute) {
            "is_premium" -> prefs.getBoolean("isPremium", false)
            "beta_tester" -> prefs.getBoolean("isBetaTester", false)
            else -> false
        }
    },
)
```

Things to know about the resolver:

- It runs on whichever thread reads the flag, and flags can be read from any thread, so keep it fast and thread-safe.
- Evaluation results are memoized, and the cache key does not include what your resolver returned. When an attribute's answer changes, call `Bunting.instance.refresh()` so dependent flags are evaluated again; see [Memoization](#memoization). That doesn't make `Bunting.state` emit unless something in it changed, so UI that re-reads flags only when `state` changes won't update: keep the attribute in state your UI observes too, so it reads the flag again.
- `manufacturer` is a reserved attribute the SDK fills in itself, from `Build.MANUFACTURER` in lower case. Conditions on reserved names never reach your resolver.

How `custom_attribute` conditions are written in the artifact is in the [config artifact reference](../../reference/config-artifact.md).

## Observe lifecycle events

Implement `BuntingEventsListener` and assign it to the client. Every method has a default empty implementation, so override only the ones you need:

```kotlin
import android.util.Log
import com.bunting.Bunting
import com.bunting.BuntingEventsListener

Bunting.instance.eventsListener = object : BuntingEventsListener {
    override fun didCompleteFetch(success: Boolean, error: Throwable?) {
        if (!success) Log.w("Bunting", "Config fetch failed", error)
    }

    override fun didReadDeprecatedFlag(flagKey: String) {
        Log.w("Bunting", "Still reading archived flag $flagKey")
    }
}
```

!!! warning "The client holds the listener strongly"
    `eventsListener` is a plain property, not a weak reference. The client keeps the listener, and everything it captures, alive. Set it to `null` when its owner goes away; don't capture an `Activity` in a listener that outlives it.

| Method | Called when |
|---|---|
| `didStartFetch(url)` | A network fetch of `config.json` starts. It is followed by one `didCompleteFetch`, except in two cases where none arrives for that fetch: writing the downloaded config or the cache metadata to disk fails, or the response has no `x-bunting-signature` header and the request for the `.sig` file fails with a network error. |
| `didCompleteFetch(success, error)` | That fetch ends. A `304 Not Modified` counts as success. Network errors, non-200 responses, a missing or invalid signature and artifacts the decoder rejects report `false`. |
| `didVerifySignature(success)` | A fetched artifact's signature was checked, or no signature could be found for it. |
| `didLoadCachedConfig(version)` | A configuration became active from the disk cache or from the bundled seed. |
| `didFallbackToDefault(flagKey)` | A read returned the caller's default because no configuration is loaded (every such read) or the key isn't in it (only when the result isn't already memoized, so once per key until the cache clears). |
| `didChangeOverride(flagKey, value)` | An override was set or cleared (`value` is `null` when cleared). `clearAllOverrides()` calls it once per cleared key. |
| `didReadDeprecatedFlag(flagKey)` | An archived flag was read; at most once per key per loaded config version. |

Methods are called synchronously on the thread that triggered the event: fetch and load events on the coroutine that runs the fetch: the `scope` passed to `configure` for the initial load and automatic refreshes (the main thread with the default `MainScope()`), or your own coroutine when you call `refresh()`, read events on the reading thread, and override events on the caller's thread. Events that happen before you set the listener aren't replayed; with the default scope, the initial load starts after `Application.onCreate` returns, so a listener set right after `configure` sees it.

The listener reports SDK lifecycle, not flag evaluations. Bunting has no exposure tracking: to analyze an experiment, log the value you read alongside your own analytics events.

## Device identity

Each install gets a random UUID, its `localId`, which bucketing for tests and rollouts hashes with each test's or rollout's salt (see [Bucketing & Evaluation](../../concepts/bucketing-and-evaluation.md)). It is never sent to any server.

```kotlin
val id: UUID = Bunting.instance.localId
```

The SDK reads it, or creates and saves it, synchronously inside `configure`, so it is available before the first flag read. It lives in `identity.json` in the app's files directory. Uninstalling the app deletes it, unless Android backup restores it; see [Android backup](#android-backup). There is no equivalent of the Swift SDK's shared Keychain access group, so every app has its own identity.

### Reset identity

`resetIdentity()` is a suspend function. It saves a new UUID, clears the memoization cache and republishes `Bunting.state`, so the device may land in different test groups and rollouts:

```kotlin
scope.launch { Bunting.instance.resetIdentity() }
```

The **Reset identity** action in [`BuntingDebugScreen`](debugging.md#the-two-screens) calls it for you.

## Switch environment at runtime

`setEnvironment` changes the environment flags are evaluated against, for example from a QA menu:

```kotlin
Bunting.instance.setEnvironment(BuntingEnvironment.BETA)
```

It is synchronous, clears the memoization cache and republishes `Bunting.state`. It is not saved: the next launch uses whatever you pass to `configure`. The environment switcher in `BuntingDebugScreen` uses the same call.

## Config fingerprint

`userFingerprint` is a compact `<config_version>.<HEX>` string recording which resolution path every flag took for the active environment and this device. It is `null` until a configuration has loaded.

```kotlin
Bunting.instance.userFingerprint?.let { fingerprint ->
    Log.i("Bunting", "config fingerprint: $fingerprint")
}
```

Attach it to support tickets, logs or analytics events. To decode one, paste it into the dashboard's **Settings → Decode Fingerprint** tab (or send it to `POST /api/config/decode`); you get each flag's value and the reason it resolved that way. Local overrides are not included. The format is in the [config fingerprint reference](../../reference/config-fingerprint.md). Both debug screens show it with a copy button.

## Auto-refresh

With `autoRefreshOnForeground = true` (the default), `configure` registers an observer on `ProcessLifecycleOwner` that launches `refresh()` on `scope` each time the app process comes to the foreground. There is no periodic refresh while the app stays in the foreground.

To control refreshes yourself, pass `autoRefreshOnForeground = false` and call `Bunting.instance.refresh()` when you choose. Either way, `refresh()` is rate-limited by `min_interval_seconds`.

## Fetching and caching

After `configure`, the client loads the cached configuration from disk, re-verifying its signature over the exact cached bytes; if there is no usable cache it loads the bundled seed. It then fetches. The order in which these sources are preferred is the fallback chain described in the [security model](../../concepts/security-model.md).

Each fetch follows [Fetch and cache semantics](../../reference/config-artifact.md#fetch-and-cache-semantics): the minimum interval, conditional requests and the hard TTL, where the signature comes from, and verify, then decode, then cache. The Android SDK uses `HttpURLConnection` with caching off and 15-second connect and read timeouts, on `Dispatchers.IO`.

Entries the decoder skips or drops, and rejected artifacts, are logged through `java.util.logging` under `com.bunting.storage.ConfigStore`.

## Where the SDK stores data

Everything lives in the app's private files directory (`context.filesDir`):

| File | Contents |
|---|---|
| `identity.json` | The device identity (`local_id`). |
| `overrides.json` | Local overrides. |
| `Bunting/config_v1.json` | The last verified configuration. |
| `Bunting/config_v1.json.sig` | Its detached signature, written before the config so an interrupted write fails re-verification instead of leaving an unverified config. |
| `Bunting/metadata.json` | ETag, Last-Modified and fetch times. |

Each file is written to a `.tmp` sibling and then renamed into place. A cached config that fails re-verification or decoding at launch is deleted.

### Android backup

The SDK's library manifest declares no backup rules, so whether these files are backed up is decided entirely by your app's manifest. Android's Auto Backup includes the files directory by default. If your app allows backup, a reinstall, or a new device restored from a backup, can receive these files, which means:

- the restored device keeps the same identity, and so the same test groups and rollout buckets;
- the cached config comes back too, and is re-verified at launch like any cache;
- overrides set on the old device come back as well.

If you want each install to get a fresh identity, or don't want overrides restored, exclude those files. On Android 12 and later (`targetSdk` 31+), `android:allowBackup="false"` stops cloud backup but not device-to-device transfer, so exclude them with data extraction rules:

```xml
<!-- res/xml/data_extraction_rules.xml (Android 12 and later) -->
<data-extraction-rules>
    <cloud-backup>
        <exclude domain="file" path="identity.json" />
        <exclude domain="file" path="overrides.json" />
    </cloud-backup>
    <device-transfer>
        <exclude domain="file" path="identity.json" />
        <exclude domain="file" path="overrides.json" />
    </device-transfer>
</data-extraction-rules>
```

```xml
<!-- res/xml/backup_rules.xml (Android 11 and earlier) -->
<full-backup-content>
    <exclude domain="file" path="identity.json" />
    <exclude domain="file" path="overrides.json" />
</full-backup-content>
```

Reference both from the `<application>` element with `android:dataExtractionRules="@xml/data_extraction_rules"` and `android:fullBackupContent="@xml/backup_rules"`.

## Memoization

Evaluated values are cached in memory per flag key, environment, evaluation context, override state and config version, so repeated reads of the same flag skip evaluation. The cache is cleared:

- entirely by `refresh()` (even when the rate limit skipped the network request), `setEnvironment` and `resetIdentity()`;
- by any override change (`setOverride`, `clearOverride`, `clearAllOverrides()`), because the override state is part of every key;
- implicitly when a new config version loads.

The call-site `default` isn't part of the cache key, which causes a [known issue](reading-flags.md#what-a-read-returns) for flags missing from the configuration.

The evaluation context (platform, OS version, app version and build, device model and class, region and language) is captured once when the client is created; a locale change while the app runs isn't seen until the next launch.

## Decode an artifact yourself

`ArtifactDecoder.decode(text)` runs the SDK's decoder on the text of a `config.json`. It returns a `DecodeResult` with the `configuration`, the list of `issues` (each a `DecodeIssue` for an entry that was skipped, dropped or will never match) and `isLossless`, or throws `ArtifactRejectedException` when the header is invalid. The rules it applies are in [Decoding rules](../../reference/config-artifact.md#decoding-rules-v1-contract).

To check a downloaded artifact's signature yourself, `JwsVerifier.verifyDetached(jws, payload, publicKeys)` from `bunting-verify` (package `com.bunting.verify`) verifies the detached JWS over the exact `config.json` bytes against a list of `PublicKeyInfo(kid, pem)`, and normally throws a `JwsVerificationException` if it doesn't verify (an `IllegalArgumentException` for a malformed header). `SignatureTransport.HEADER_NAME` is the signature header, and `SignatureTransport.sigUrl(configUrl)` the sibling `.sig` URL; [Location and signature](../../reference/config-artifact.md#location-and-signature) describes both.

## v1 limitations

- **No real-time updates.** Distribution is polling, rate-limited by `min_interval_seconds`.
- **No built-in analytics or exposure tracking.**
- **No server-side evaluation.** Everything is evaluated on the device.
- **One identity per app.** Apps can't share a bucketing identity.

The reasoning behind these choices is in [Design Decisions](../../concepts/design-decisions.md).
