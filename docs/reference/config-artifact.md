# Config Artifact (config.json)

The config artifact is a single static JSON file that holds every flag, test and rollout for one app in all three environments. The admin publishes it to object storage behind a CDN together with a detached JWS signature; the SDKs fetch it, verify the signature offline, decode it and evaluate every flag locally. This page is the wire contract shared by the admin and both SDKs.

Browsers never receive the artifact. A server evaluates it for each visitor and sends the browser a [browser document](browser-document.md) instead, holding only the values of flags marked available to web.

The contract is defined by code, and this page describes that code:

- The admin's reference decoder, [`src/lib/artifact-decoder.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/artifact-decoder.ts), defines how an artifact decodes.
- The admin's generator, [`src/lib/config-generator.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/config-generator.ts), defines what the admin publishes.
- The SDK evaluators ([Swift](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Evaluation/FlagEvaluator.swift), [Android](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/evaluation/FlagEvaluator.kt)) define how conditions and variants evaluate.
- The conformance bundle in [`conformance/`](https://github.com/BenjaminBriggs/Bunting-Admin/tree/main/conformance) pins all of it; the bundle version each release is certified against is on the [Compatibility](compatibility.md) page.

For the reasoning behind the design see [Bucketing & Evaluation](../concepts/bucketing-and-evaluation.md), [Flags, Variants & Environments](../concepts/flags-and-variants.md) and [Design Decisions](../concepts/design-decisions.md). To change anything on this page, follow [Changing the Wire Contract](../contributing/changing-the-contract.md).

## Location and signature

The admin writes three objects per app to its S3 bucket, under a prefix equal to the app identifier. When each is written and its cache headers are in [Object storage](../developers/admin/production-deployment.md#object-storage-s3).

| Object | Contents |
|---|---|
| `<app_identifier>/config.json` | The live artifact |
| `<app_identifier>/config.json.sig` | The compact detached JWS over the exact bytes of `config.json` (`text/plain`) |
| `<app_identifier>/config-<config_version>.json` | Immutable archive of each published version except the app's initial empty config, byte-identical to that publish's `config.json` |

SDKs fetch the `endpoint_url` from their bootstrap document, which points at the exact `config.json` object (normally `https://<cdn-host>/<app_identifier>/config.json`). The bootstrap's `endpoint_url` must end with `config.json`; the conformance `bootstrap` set pins that rule and the Android SDK enforces it when loading the bootstrap.

**Signature.** The signature is an RS256 detached JWS with an unencoded payload (RFC 7797): the compact form is `<protected header>..<signature>`, and the signing input is the base64url protected header, a `.`, then the raw bytes of `config.json` exactly as uploaded. The header carries `alg`, `kid`, `b64: false` and `crit: ["b64"]`. The [Security Model](../concepts/security-model.md) covers the header checks, key lookup and verification steps.

On a `200` response the SDKs look for the signature in this order:

1. The `x-bunting-signature` response header on the `config.json` response. The admin never sets this header; a CDN can inject it to save one request.
2. The sibling object at `<endpoint_url>.sig`, which must return `200`. Surrounding whitespace is trimmed.

If neither yields a signature, the fetch fails verification.

**Publish order.** The admin uploads `config.json.sig` first and `config.json` second, so a reader that sees the new `config.json` can already fetch its signature. If the publish fails after the signature upload but before `config.json` lands, the admin deletes the signature object. The new signature had already replaced the previous one, so the live `config.json` has no signature until the next successful publish: SDKs that download it in full fail verification and keep their current config. Publish again to fix it. The archive is written last and is best effort: a failed archive write does not fail the publish. The admin also attaches S3 object metadata (`x-bunting-key-id`, `x-bunting-algorithm`, `x-bunting-version`) to `config.json` and the archive; SDKs ignore it.

**The archive.** Nothing in an SDK fetches the archive, and it has no signature object of its own. The admin reads it to [decode config fingerprints](config-fingerprint.md) for past versions.

**Bytes.** The admin serializes the artifact once, as UTF-8 JSON indented with two spaces, and signs and uploads those exact bytes. Consumers must not depend on whitespace or key order, and must verify the signature over the bytes they received, never over a re-serialization.

## Fetch and cache semantics

Both SDKs implement the same fetch policy ([Swift `ConfigStore`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Storage/ConfigStore.swift), [Android `ConfigStore`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/storage/ConfigStore.kt)). The two inputs come from the bootstrap document's `fetch_policy` (see the installation guides for [Swift](../developers/swift/installation.md) and [Android](../developers/android/installation.md)); a new app's fetch policy is `min_interval_seconds: 21600` (6 hours) and `hard_ttl_days: 7` by default. You can change both under **Settings**, or set them at creation with [`POST /api/apps`](admin-api.md#post-apiapps). A change reaches only app builds made with a freshly downloaded bootstrap file.

**Settings** accepts 0.5 to 24 hours between fetches and 1 to 365 days between unconditional downloads. The API (`POST /api/apps`, `PUT /api/apps/{id}`) doesn't check those bounds.

**Minimum interval.** A refresh that starts less than `min_interval_seconds` after the previous fetch attempt does nothing. Every attempt counts, including failed ones. The SDKs save the attempt time to disk with the cache metadata after a successful download or a downloaded artifact they rejected, so in those cases the limit also holds across a relaunch, provided a valid cached config loads at launch (the saved time is read with it).

**Conditional requests.** After a successful `200`, the SDK stores the response's `ETag` and `Last-Modified` headers and sends them back as `If-None-Match` and `If-Modified-Since` on the next fetch. The CDN must pass the ETag through unchanged. A `304 Not Modified` counts as a successful fetch: the active config is current. Any status other than `200` or `304` is a failed fetch.

**On a `200`.** The SDK verifies the signature, then decodes the artifact, then writes the signature and then the config to its cache with atomic writes, then activates the new config. A verification failure or a [rejected header](#header-and-schema-version) leaves the active config and the on-disk cache untouched.

**Hard TTL.** If at least `hard_ttl_days` have passed since the last successful full download (or no download has been recorded yet), the next fetch that the minimum interval allows omits `If-None-Match` and `If-Modified-Since`. The SDK then downloads and re-verifies the whole artifact even if the CDN would have answered `304`. The Swift SDK counts whole days in the device's calendar, which can differ from 24-hour periods around daylight-saving changes; the Android SDK counts elapsed 24-hour periods. The Android SDK also restarts the count when a forced download returns an artifact it rejects; the Swift SDK doesn't.

!!! note "The hard TTL does not expire the cache"
    The hard TTL only turns the next allowed fetch into an unconditional one. It never discards or distrusts the cached config. If fetches keep failing, the SDK keeps serving its last verified config indefinitely.

**At launch.** The SDK loads its cached artifact and re-verifies the cached signature over the cached bytes. A cache that has no signature, fails verification or is rejected by the decoder is deleted, and the SDK falls back to the bundled seed (which is not signature-checked at runtime). The full fallback order is in the [Security Model](../concepts/security-model.md).

## Top-level structure

```json
{
  "schema_version": 1,
  "config_version": "2026-09-23.3",
  "published_at": "2026-09-23T10:44:04.796Z",
  "app_identifier": "com.example.myapp",
  "flags": {},
  "tests": {},
  "rollouts": {}
}
```

| Field | Type | Decoders require | Description |
|---|---|---|---|
| `schema_version` | number | Yes, equal to `1` | Wire-format version. See [Header and schema version](#header-and-schema-version). |
| `config_version` | string | Yes, non-empty | Publish identifier `YYYY-MM-DD.N`. |
| `published_at` | string | Yes, a UTC instant in the [`date` wire format](#typed-values) | When the admin published this artifact. The admin writes `Date#toISOString()` output, for example `2026-09-23T10:44:04.796Z`. |
| `app_identifier` | string | Yes, any string | The user-defined app identifier, independent of bundle ID or package name. SDKs do not compare it with anything; see [Known limitations](#known-limitations). |
| `flags` | object | Yes | Flag definitions keyed by flag key. |
| `tests` | object | No: absent or `null` means none | A/B test definitions keyed by test key. |
| `rollouts` | object | No: absent or `null` means none | Rollout definitions keyed by rollout key. |

The admin always writes all seven fields, including empty `tests` and `rollouts` objects.

**`config_version`.** The admin allocates the version at publish time: the UTC date of the publish, a dot, then a per-app sequence number that starts at 1 each UTC day. Allocation is serialized per app, and a publish that fails before `config.json` is uploaded releases its number. Versions do not sort as strings once `N` reaches 10 (`2026-09-23.10` sorts before `2026-09-23.9`); compare the date, then `N` as a number. SDKs never compare versions. The version also prefixes [config fingerprints](config-fingerprint.md) and names the archive object.

## Keys

Decoders accept any string as a flag, test or rollout key. The admin enforces a stricter rule before it publishes, for flag keys and test and rollout keys alike:

```text
^[a-z][a-z0-9_]*(?:/[a-z][a-z0-9_]*)*$
```

- Lowercase ASCII letters, digits and underscores, in one or more `/`-separated segments.
- Each segment starts with a letter.
- The key does not end with an underscore.
- 2 to 64 characters in total, including any `/` separators.

Examples: `new_picker_enabled`, `store/use_new_paywall_design`, `checkout/v2_button_title`, `button_color_test`.

The `/` separator creates namespaces for the generated accessors; see the codegen guides for [Swift](../developers/swift/codegen.md) and [Android](../developers/android/codegen.md).

## Flags

```json
"flags": {
  "store/use_new_paywall_design": {
    "type": "bool",
    "description": "Enables the new paywall UI",
    "development": { "default": true, "variants": [] },
    "beta": { "default": false, "variants": [] },
    "production": {
      "default": false,
      "variants": [
        { "type": "rollout", "order": 1, "rollout": "paywall_rollout", "value": true }
      ]
    }
  }
}
```

| Field | Required | Description |
|---|---|---|
| `type` | Yes | One of `bool`, `string`, `int`, `double`, `date`, `json`. Every value in the flag decodes by this type; see [Typed values](#typed-values). |
| `description` | No | A string. The admin always writes it, as an empty string when the flag has none. |
| `deprecated` | No | Only the JSON value `true` counts. The admin writes it for archived flags, which stay in the artifact so shipped apps keep resolving them. SDK codegen marks the accessor deprecated, and the SDKs fire `didReadDeprecatedFlag` on first read. |
| `browser` | No | Only the JSON value `true` counts: a server may send this flag's evaluated value to browsers, in a [browser document](browser-document.md). Absent, or any other value, means it may not. The admin writes `"browser": true` for flags marked [available to web](../dashboard/create-a-flag.md#available-to-web) and leaves the key out otherwise. Mobile SDKs ignore it. |
| `development`, `beta`, `production` | Yes | One environment object each. An SDK uses only the object for the environment it was configured with. |

Each environment object:

| Field | Required | Description |
|---|---|---|
| `default` | Yes | The value returned when no variant matches. Must be valid for the flag's type; `null` is never valid. |
| `variants` | No | An array of [variants](#variants). Absent or `null` means none. |

How each type surfaces in the SDKs is covered in [Flags, Variants & Environments](../concepts/flags-and-variants.md#flag-types).

## Variants

Every variant has a `type` and an integer `order`. Variants are evaluated in ascending `order`, and the first one that matches supplies the flag's value. Variants with the same `order` keep their array order.

!!! warning "Only conditional variants have conditions"
    A `conditions` key on a `test` or `rollout` variant is not part of the contract: decoders ignore it, so it restricts nothing. To limit who enters a test or rollout, put the conditions on the [test](#tests) or [rollout](#rollouts) definition, or place a `conditional` variant with a lower `order` in front of it.

### conditional

Matches when every condition in `conditions` matches. A `conditional` variant with no `conditions` key (or `null`) matches every user.

```json
{
  "type": "conditional",
  "order": 1,
  "value": true,
  "conditions": [
    { "type": "region", "operator": "in", "values": ["GB", "IE"] }
  ]
}
```

| Field | Required | Description |
|---|---|---|
| `value` | Yes | The value served on a match, valid for the flag's type. |
| `conditions` | No | An array of [conditions](#conditions). |

### test

Serves a per-group value from a named [test](#tests).

```json
{
  "type": "test",
  "order": 2,
  "test": "button_color_test",
  "values": { "control": false, "blue_theme": true }
}
```

| Field | Required | Description |
|---|---|---|
| `test` | Yes | Key of an entry in `tests`. |
| `values` | Yes | An object mapping group names to values, each valid for the flag's type. A group missing from `values` serves nothing. Keys that name no group are otherwise ignored, but their values are still type-checked: an invalid one makes the whole variant a placeholder that never matches. |

### rollout

Serves `value` to users whose bucket falls inside a named [rollout](#rollouts).

```json
{
  "type": "rollout",
  "order": 3,
  "rollout": "gradual_enable",
  "value": true
}
```

| Field | Required | Description |
|---|---|---|
| `rollout` | Yes | Key of an entry in `rollouts`. |
| `value` | Yes | The value served to users inside the rollout, valid for the flag's type. |

### What the admin emits

For each flag and environment, the admin writes the flag's conditional variants first, with their stored `order` values (the dashboard has no control for changing them). It then appends one variant per test or rollout the flag is assigned to, in test or rollout key order, each with an `order` 10 above the highest so far. A test variant is written only for environments where at least one group has a value, and its `values` holds only the groups that have one. Archived tests and rollouts, and their variants, are left out.

## Conditions

```json
{ "type": "os_version", "operator": "greater_than_or_equal", "values": ["18.0"] }
```

A condition has a `type`, an `operator` and `values`, an array of strings. Conditions appear in `conditional` variants and as entry conditions on tests and rollouts.

**Conditions are AND-only.** A variant, test or rollout matches only if every one of its conditions matches, and an empty list matches. There is no OR within a list; express OR as separate variants.

**A condition on a missing context value never matches**, whatever its operator: with no value to compare, `does_not_equals` and `not_in` fail too. **An empty string counts as missing**, so a condition on an empty value never matches either, and an empty version or build number doesn't compare as 0. On a device only `device_class`, `region` and the reserved `manufacturer` attribute can be missing (see [Context values](#context-values)), but any value can be empty, for example in a context the app builds itself. A server evaluating for a browser often has far less: only the identifier used for [bucketing](#bucketing) is certain, so a condition on `os_version`, say, never matches there. Three sets in the conformance bundle pin this rule:

- `evaluation`, for the values a device can miss.
- `empty_fields`, for an empty value in every version and list condition type with each of its operators, and in `manufacturer`.
- `absent_fields`, one of the [server sets](../contributing/changing-the-contract.md#server-sets), for a missing value in every version and list condition type with each of its operators.

A condition whose type or operator a decoder doesn't recognize, or whose `values` are not all strings, never matches (see [Decoding rules](#decoding-rules-v1-contract)). So does a recognized operator used with a type it doesn't apply to, such as `in` on `os_version` or `custom` on `platform`. That one is decided at evaluation, not by the decoder, and the admin doesn't refuse it at publish. `custom_attribute` conditions accept any recognized operator (see [Custom attribute conditions](#custom-attribute-conditions)).

The admin's condition editor keeps a client-side `id` on each condition; the generator strips it, so `id` never appears in the artifact.

### Version conditions

Types `os_version` and `app_version`. The SDKs compare versions numerically, segment by segment:

1. Each version string becomes the list of its digit runs, so every non-digit character acts as a separator. `18.5.0` is `[18, 5, 0]`, `2.0` is `[2, 0]` and `1.2.3-beta4` is `[1, 2, 3, 4]`. A non-empty string with no digits, such as `unknown`, is the empty list.
2. Two lists compare element by element; missing elements count as 0. So `2.0` equals `2.0.0`, and `10.0` is greater than `9.9`.

| Operator | Matches when the device's version is |
|---|---|
| `equals` | Equal to `values[0]` |
| `does_not_equals` | Not equal to `values[0]` |
| `greater_than` | Greater than `values[0]` |
| `greater_than_or_equal` | Greater than or equal to `values[0]` |
| `less_than` | Less than `values[0]` |
| `less_than_or_equal` | Less than or equal to `values[0]` |
| `between` | From `values[0]` to `values[1]`, inclusive. Requires exactly two values; any other count never matches. |

Values after the first are ignored by the single-value operators. A missing `values[0]` compares as the empty list, that is as `0`.

### Build number conditions

Type `build_number` takes the same seven operators, but compares integers. The SDKs parse the device's build number as an integer and each target value as an integer. An empty build number is missing, so no condition on it matches.

- A target value that is not an integer makes the condition never match, for every operator.
- `between` requires exactly two values, both integers, and is inclusive.

!!! warning "Non-integer build numbers compare as 0"
    A non-empty device build number that is not a plain integer is treated as `0`. iOS allows dotted `CFBundleVersion` values such as `1.2.3`, so on those apps every `build_number` condition compares `0` against its target. On Android, a `versionCode` above 2147483647 is also treated as `0`. This is current behavior and may change in a later contract revision.

### List conditions

Types `platform`, `device_class`, `device_model`, `region` and `language`.

| Operator | Matches when |
|---|---|
| `in` | The device's value is exactly equal to one of `values` |
| `not_in` | The device's value is equal to none of `values` |

Matching is exact and case-sensitive. If the device has no value, or an empty one, both `in` and `not_in` fail. On a device only `device_class` and `region` can have no value.

`platform` values are `ios`, `android`, `macos`, `watchos`, `tvos`, `visionos` and `web`. `device_class` values are `phone`, `tablet`, `desktop`, `tv`, `watch` and `headset`. The two are independent axes: an iPad is `platform: ios` with `device_class: tablet`, and there is no `ipados` platform. The admin refuses to publish any other `platform` or `device_class` value. Its rule builder also offers the group tokens `everything` and `all_apple`; the generator expands them to concrete platforms (`everything` to all seven, `all_apple` to `ios`, `macos`, `watchos`, `tvos` and `visionos`), so tokens never reach the artifact.

### Custom attribute conditions

Type `custom_attribute`. `values[0]` names the attribute; a condition with no values never matches. The admin always writes the operator `custom`. The SDKs require the operator to be one they recognize, but otherwise don't consult it.

- **Reserved attributes** are populated by the SDK, not the app. The only reserved name is `manufacturer`. The condition matches when the device's manufacturer is one of `values[1]` onward. If the SDK has no manufacturer value, or an empty one, the condition fails; the app's resolver is never asked.
- **Any other name** is passed to the custom-attribute resolver the app registered at configure time, which returns true or false. `values[1]` onward are ignored. Without a resolver the condition fails.

```json
{ "type": "custom_attribute", "operator": "custom", "values": ["manufacturer", "samsung", "google"] }
```

### Context values

What each SDK compares conditions against, unless the app supplies its own evaluation context:

| Condition | Swift SDK | Android SDK |
|---|---|---|
| `platform` | `ios` (including Mac Catalyst), `macos`, `watchos`, `tvos`, `visionos` | `android` |
| `device_class` | `phone`, `tablet`, `desktop` (Mac and Mac Catalyst), `tv`, `watch`, `headset`; none for an unrecognized iOS interface idiom | `tv` in television UI mode, `tablet` at a smallest screen width of 600dp or more, otherwise `phone` |
| `os_version` | `major.minor.patch` from `ProcessInfo.operatingSystemVersion`, for example `18.5.0` | `Build.VERSION.RELEASE` normalized to `major.minor.patch`, for example `15.0.0` |
| `app_version` | `CFBundleShortVersionString` | `versionName` |
| `build_number` | `CFBundleVersion` | `versionCode` (`longVersionCode` on API 28 and later) |
| `device_model` | The generic model name: `UIDevice.model` (`iPhone`, `iPad`), `Mac`, `Apple Vision Pro`, or the watch's model name | `Build.MODEL` |
| `region` | The locale's region code, for example `US`; none if unset | The default locale's country, uppercased; none if empty |
| `language` | The locale's language code, for example `en`; `en` if unavailable | The default locale's language, lowercased |
| `manufacturer` (reserved) | `apple` | `Build.MANUFACTURER`, lowercased |

## Tests

```json
"tests": {
  "button_color_test": {
    "name": "Button color experiment",
    "description": "Compare red vs blue CTA",
    "type": "test",
    "salt": "btn_color_v1",
    "conditions": [],
    "groups": [
      { "name": "control", "percentage": 50 },
      { "name": "blue_theme", "percentage": 50 }
    ]
  }
}
```

| Field | Required | Description |
|---|---|---|
| `salt` | Yes | The [bucketing](#bucketing) salt. A test without a string salt is dropped. |
| `conditions` | No | Entry conditions; only users matching all of them are in the test. Absent or `null` means none. |
| `groups` | No | An ordered array of `{ "name", "percentage" }`. Absent or `null` makes a test with no groups, whose variants never match. |
| `name`, `description` | No | Display text. Decoders fall back to the key for a missing `name`. |
| `type` | No | The admin writes `"test"`; decoders ignore it. |

Group names must be non-empty and unique, and each percentage must be an integer from 0 to 100, with the percentages summing to 100 or less. A test that breaks any of these rules is dropped, and every variant that references it never matches.

**Group order is bucket order.** Users are assigned by walking `groups` in array order and accumulating percentages: with groups of 30 and 30, buckets 1 to 30 are the first group, 31 to 60 the second, and 61 to 100 are in no group. Percentages are shares of the users who pass the test's conditions. The admin stores a position for each group and emits groups in that order, so renaming a group never moves users between groups; new groups are appended after the existing ones. Changing a percentage, or removing a group, shifts the ranges of every later group.

**Salts are immutable.** Changing a published salt reassigns every user. The admin generates salts randomly when a test or rollout is created.

## Rollouts

```json
"rollouts": {
  "gradual_enable": {
    "name": "Gradual enable",
    "description": "Enable for 25% of users",
    "type": "rollout",
    "salt": "rollout-salt-v1",
    "conditions": [],
    "percentage": 25
  }
}
```

| Field | Required | Description |
|---|---|---|
| `salt` | Yes | The [bucketing](#bucketing) salt. A rollout without a string salt is dropped. |
| `percentage` | Yes | An integer from 0 to 100. Users whose bucket is less than or equal to it are in the rollout. Any other value drops the rollout. |
| `conditions` | No | Entry conditions, as for tests. |
| `name`, `description`, `type` | No | As for tests; the admin writes `"type": "rollout"`. |

Because membership is `bucket <= percentage`, raising the percentage only adds users and lowering it only removes them. 0 includes nobody and 100 includes everyone who passes the conditions.

## Bucketing

Tests and rollouts place each device in a bucket from 1 to 100:

1. Build the input string `<salt>:<UUID>`: the salt, a colon, then the device's local identifier in canonical uppercase 8-4-4-4-12 form, for example `salt-alpha:AAAAAAAA-0000-4000-8000-000000000001`.
2. Encode it as UTF-8 and compute its SHA-256 digest.
3. Read the first 8 bytes of the digest as an unsigned big-endian 64-bit integer.
4. The bucket is that integer modulo 100, plus 1.

For the example input, the first 8 digest bytes are `c2b6b7b786f87f1c`, which is 14030603687990689564; modulo 100 that is 64, so the bucket is 65. This is the first case in the conformance `bucketing` set.

!!! warning "Uppercase the UUID"
    Both SDKs hash the uppercase form: the Swift SDK uses `UUID.uuidString`, and the Android SDK uppercases Java's lowercase `UUID.toString()`. The admin's `bucketFor` hashes its input verbatim, so any other implementation must uppercase the UUID first. The lowercase input `salt-alpha:aaaaaaaa-0000-4000-8000-000000000001` lands in bucket 9, not 65.

=== "Swift"

    ```swift
    // Sources/Bunting/Evaluation/Bucketing.swift
    let input = "\(salt):\(localID.uuidString)"  // uuidString is uppercase
    let digest = SHA256.hash(data: Data(input.utf8))
    var value: UInt64 = 0
    for byte in digest.prefix(8) { value = (value << 8) | UInt64(byte) }
    return Int((value % 100) + 1)
    ```

=== "Kotlin"

    ```kotlin
    // bunting/src/main/kotlin/com/bunting/evaluation/Bucketing.kt
    val input = "$salt:${localId.toString().uppercase()}"
    val digest = MessageDigest.getInstance("SHA-256").digest(input.toByteArray(Charsets.UTF_8))
    var value = 0L
    for (i in 0 until 8) value = (value shl 8) or (digest[i].toLong() and 0xFF)
    return (value.toULong() % 100UL).toInt() + 1  // unsigned: a signed Long % 100 can go negative
    ```

=== "TypeScript"

    ```typescript
    // src/lib/bucketing.ts (pass the UUID already uppercased)
    const hash = createHash('sha256').update(`${salt}:${localId}`, 'utf8').digest('hex');
    const value = BigInt(`0x${hash.substring(0, 16)}`);
    return Number(value % 100n) + 1;
    ```

A test assigns the first group whose cumulative percentage is greater than or equal to the bucket; a bucket past the total is in no group. A rollout includes the device when the bucket is less than or equal to its percentage. Buckets depend only on the salt and the identifier, never on conditions. How the SDKs create and store the identifier is covered in the advanced guides for [Swift](../developers/swift/advanced.md) and [Android](../developers/android/advanced.md).

## Flag evaluation

Given a decoded artifact, the configured environment, the device context and the local identifier, an SDK resolves a flag as follows:

1. Take the flag's environment object for the configured environment.
2. Sort its variants by `order`, ascending.
3. For each variant in turn:
    - **Unrecognized placeholder** (see [Decoding rules](#decoding-rules-v1-contract)): skip it.
    - **`conditional`**: if every condition matches, return `value`.
    - **`test`**: skip the variant if the test is missing, the test's conditions don't all match, or the test has no groups. Otherwise bucket the device with the test's salt. If the bucket is past the groups' total, or the assigned group has no entry in `values`, skip the variant; otherwise return that entry.
    - **`rollout`**: skip the variant if the rollout is missing or its conditions don't all match. Otherwise bucket the device with the rollout's salt and return `value` if the bucket is less than or equal to `percentage`.
4. If no variant matched, return the environment's `default`.

**A/B remainder.** When a test's groups sum to less than 100, users in the remainder are not in the test. Like users whose group has no value, they fall through to later variants and then the default; they never receive the default directly from the test variant. The [config fingerprint](config-fingerprint.md) records the variant or default they actually landed on.

A flag that is missing from the artifact, or was skipped while decoding, returns the call-site default. Local developer overrides take precedence over all of the above and never appear in the artifact; see [Bucketing & Evaluation](../concepts/bucketing-and-evaluation.md#evaluation-precedence).

## Decoding rules (v1 contract)

SDKs decode `config.json` by these rules. The admin's [reference decoder](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/artifact-decoder.ts) implements them, the Swift ([`ArtifactDecoding.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Models/ArtifactDecoding.swift)) and Android ([`ArtifactDecoder.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/model/ArtifactDecoder.kt)) decoders mirror it rule for rule, and the conformance bundle's `decoding` set pins them.

### Tolerance

**One bad entry never rejects the artifact.**

| What decoders find | What they do |
|---|---|
| A flag that isn't an object, has an unknown `type`, is missing an environment object, has a `default` that isn't valid for its type, or has `variants` that isn't an array | Skip the flag. Its accessors return the call-site default. |
| A variant with an unknown `type`, a missing or invalid `value` (or `values` entry), a `conditions` that isn't an array, or no `test`/`rollout` string | Keep a placeholder that never matches and counts as one [fingerprint](config-fingerprint.md) path |
| A variant that isn't an object or has no integer `order` | Drop it |
| A condition that isn't an object, has an unknown `type` or `operator`, or has `values` that aren't all strings | The condition never matches, so whatever it guards never matches |
| A test with no string `salt`, malformed `groups` or a `conditions` that isn't an array | Drop the test. Variants that reference it never match. |
| A rollout with no string `salt`, a `percentage` that isn't an integer from 0 to 100, or a `conditions` that isn't an array | Drop the rollout. Variants that reference it never match. |
| A variant that references a test or rollout key that doesn't exist | Keep it; it never matches |
| Unknown keys anywhere | Ignore them |

Absent and `null` are treated alike wherever a field is optional. Each SDK logs every skipped, dropped or unrecognized entry once per decode.

### Header and schema version

Only the header is strict. Any of these rejects the whole artifact:

- invalid JSON, or a top level that isn't an object;
- a `schema_version` that isn't the number `1`;
- a `config_version` that is missing, empty or not a string;
- a `published_at` that isn't a valid UTC instant in the [`date` wire format](#typed-values);
- an `app_identifier` that is missing or not a string;
- a `flags` that isn't an object, or a `tests` or `rollouts` that is present, not `null` and not an object.

`schema_version` 1 is the only version any current decoder accepts; breaking changes to the format bump it. What each consumer does with a rejected artifact:

| Consumer | Rejected artifact |
|---|---|
| Admin, at publish | Refuses to publish: the reference decoder must accept the artifact and lose nothing. |
| Swift SDK, fresh download | Keeps the active config and leaves the cache untouched. Reports a failed fetch (`didCompleteFetch(success: false)` with a `ConfigArtifactRejection`) and records the attempt, so the next try waits for the minimum interval. |
| Android SDK, fresh download | The same, with `didCompleteFetch(false, error)` and an `ArtifactRejectedException`. |
| Either SDK, cached artifact at launch | Deletes the cache and falls back to the bundled seed. |
| Either SDK, bundled seed | Ignores the seed; with no cache either, every accessor returns its call-site default. |

### Typed values

**Values decode by the flag's declared type, never by their JSON shape.** The same rules apply to `default`, variant `value` and every entry in a test variant's `values`.

| Type | Wire value |
|---|---|
| `bool` | A JSON boolean. |
| `int` | A JSON number with no fractional part, from -(2^53 - 1) to 2^53 - 1. `2.0` is the int `2`; `2.5` is invalid. |
| `double` | Any finite JSON number. `3` is the double `3.0`. |
| `string` | Any JSON string, verbatim. `"[Beta] Hi"`, `"42"` and `"2026-01-01T00:00:00Z"` stay strings. |
| `date` | A string holding a UTC instant `YYYY-MM-DDTHH:MM:SS[.f]Z` with 0 to 3 fraction digits, on a real calendar date in years 0001 to 9999 (`2026-07-02T10:00:04Z`, `2026-07-02T10:00:04.796Z`). Date-only strings, offsets, `24:00`, leap seconds, impossible dates such as `02-30`, and finer precision are invalid. |
| `json` | A string holding JSON text, verbatim (`"42"` is valid). A raw JSON object or array is invalid. |

Decoders accept any string as a `json` value. The admin additionally refuses to publish a `json` value that doesn't parse as JSON.

### What the admin refuses to publish

Publishing runs the generated artifact through the reference decoder and refuses it if the decoder would reject it or skip, drop or neutralize anything. So every artifact the admin publishes decodes losslessly with the decoder of the same release. Publishing also refuses:

- a flag, test or rollout key that breaks the [key rule](#keys);
- a flag missing a default for any environment;
- a `json` value that isn't valid JSON text;
- a `platform` or `device_class` condition value outside the sets listed under [List conditions](#list-conditions).

The generator writes every `date` value as `Date#toISOString()` output, with three fraction digits. Date values stored before 1.0 as date-only strings become midnight UTC.

An SDK older than the admin may still see entries it doesn't recognize; what it does with them is on the [Compatibility](compatibility.md#compatibility-rules) page.

## Known limitations

- **Older signed artifacts are accepted (replay).** Signatures don't expire, and SDKs neither check that `config_version` increases nor compare `published_at` with anything. Anyone who controls the CDN or bucket can serve any artifact that was ever signed by a key the app trusts, and the SDK accepts it.
- **`app_identifier` is not checked.** The Swift SDK doesn't read the bootstrap's `app_identifier`, and the Android SDK reads it but never compares it with the artifact. The binding between app and artifact rests on keys: if two apps trust the same signing key, each accepts the other's artifact.
- **The hard TTL never expires a cache.** See [Fetch and cache semantics](#fetch-and-cache-semantics).
- **Signature and config can briefly disagree.** `config.json` and `config.json.sig` are separate objects, each cacheable for 300 seconds and served stale for up to a day while a CDN revalidates (`stale-while-revalidate=86400`). A client that fetches while a CDN holds a new copy of one and an old copy of the other fails verification and keeps its current config until its next allowed fetch.
- **The archive is unsigned.** `config-<config_version>.json` has no signature object; it is only for the admin's fingerprint decoding.
- **Non-integer build numbers compare as 0.** See [Build number conditions](#build-number-conditions).
- **The admin's reference evaluator differs in edge cases.** [`src/lib/flag-evaluation.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/flag-evaluation.ts), which generates the bundle's evaluation vectors, handles some condition edge cases differently from the SDKs (`equals` on versions, non-numeric version segments, `build_number`, `between` with more than two values, empty values). The bundle covers none of those cases. The SDK behavior described on this page is the contract.

## Complete example

```json
{
  "schema_version": 1,
  "config_version": "2026-09-23.3",
  "published_at": "2026-09-23T10:44:04.796Z",
  "app_identifier": "com.example.myapp",
  "flags": {
    "checkout/button_title": {
      "type": "string",
      "description": "Purchase CTA copy",
      "development": { "default": "Buy Now (Dev)", "variants": [] },
      "beta": { "default": "Purchase", "variants": [] },
      "production": {
        "default": "Purchase",
        "variants": [
          {
            "type": "test",
            "order": 10,
            "test": "cta_copy_test",
            "values": { "control": "Purchase", "variant_a": "Buy Now", "variant_b": "Get Started" }
          }
        ]
      }
    },
    "checkout/retry_limit": {
      "type": "int",
      "description": "",
      "development": { "default": 5, "variants": [] },
      "beta": { "default": 4, "variants": [] },
      "production": { "default": 3, "variants": [] }
    },
    "layout/home_sections": {
      "type": "json",
      "description": "",
      "development": { "default": "{\"sections\":[\"hero\",\"grid\",\"debug_panel\"]}", "variants": [] },
      "beta": { "default": "{\"sections\":[\"hero\",\"grid\"]}", "variants": [] },
      "production": { "default": "{\"sections\":[\"hero\",\"grid\"]}", "variants": [] }
    },
    "store/use_new_paywall_design": {
      "type": "bool",
      "description": "Enables the redesigned paywall screen",
      "development": { "default": true, "variants": [] },
      "beta": {
        "default": false,
        "variants": [
          {
            "type": "conditional",
            "order": 1,
            "value": true,
            "conditions": [{ "type": "platform", "operator": "in", "values": ["ios", "macos"] }]
          }
        ]
      },
      "production": {
        "default": false,
        "variants": [
          {
            "type": "conditional",
            "order": 1,
            "value": true,
            "conditions": [{ "type": "app_version", "operator": "greater_than_or_equal", "values": ["3.0"] }]
          },
          { "type": "rollout", "order": 11, "rollout": "new_paywall_rollout", "value": true }
        ]
      }
    }
  },
  "tests": {
    "cta_copy_test": {
      "name": "CTA Copy Experiment",
      "type": "test",
      "salt": "cta_v1",
      "conditions": [],
      "groups": [
        { "name": "control", "percentage": 34 },
        { "name": "variant_a", "percentage": 33 },
        { "name": "variant_b", "percentage": 33 }
      ]
    }
  },
  "rollouts": {
    "new_paywall_rollout": {
      "name": "New Paywall Rollout",
      "type": "rollout",
      "salt": "paywall_rollout_v1",
      "conditions": [{ "type": "platform", "operator": "in", "values": ["ios"] }],
      "percentage": 25
    }
  }
}
```

Resolving `store/use_new_paywall_design` in `production`:

1. The conditional variant (order 1) matches any device with an app version of 3.0 or later, which gets `true`.
2. Otherwise the rollout variant (order 11) applies. A non-iOS device fails the rollout's condition and skips it. An iOS device is bucketed with `paywall_rollout_v1:<UUID>` and gets `true` if its bucket is 25 or less.
3. Everyone else gets the default, `false`.
