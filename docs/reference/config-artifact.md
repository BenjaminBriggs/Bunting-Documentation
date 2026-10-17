# Config Artifact (config.json)

The config artifact is a single static JSON file that encodes every flag, test, and rollout for one application. The admin publishes it to S3/CDN as a signed, immutable document; the SDKs fetch it, verify the detached JWS (RS256) signature offline, and evaluate all flags locally. This page is the format contract shared by the admin and both SDKs.

For the signing model see [Security model](../concepts/security-model.md); for how evaluation and bucketing work conceptually see [Bucketing and evaluation](../concepts/bucketing-and-evaluation.md). The authoritative copy of this spec (including the full JSON Schema, Draft-07) lives in the admin repository: [`docs/config-artifact-spec.md`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/docs/config-artifact-spec.md).

## Top-level structure

```json
{
  "schema_version": 1,
  "config_version": "2025-09-23.3",
  "published_at": "2025-09-23T10:44:04.796Z",
  "app_identifier": "com.example.myapp",
  "flags": {},
  "tests": {},
  "rollouts": {}
}
```

| Field | Type | Description |
|---|---|---|
| `schema_version` | integer | Schema version. Currently `1`. |
| `config_version` | string | Monotonically increasing publish identifier: `YYYY-MM-DD.N` (N starts at 1 each day). |
| `published_at` | string (ISO 8601) | UTC timestamp of when the admin published this config. |
| `app_identifier` | string | User-defined identifier for the application. Independent of bundle ID. |
| `flags` | object | Feature flag definitions, keyed by flag key. |
| `tests` | object | A/B test definitions referenced by flag variants. |
| `rollouts` | object | Gradual rollout definitions referenced by flag variants. |

The artifact always contains all three collections (`flags`, `tests`, `rollouts`). Any of them may be an empty object, but all must be present.

## Naming rules

All identifiers (keys in `flags`, `tests`, and `rollouts`) must match:

```text
^[a-z_]+$
```

- ASCII lowercase letters and underscores only; no digits, hyphens, spaces, or uppercase.
- No leading or trailing underscores (recommended: `^[a-z](?:[a-z_]*[a-z])?$`).
- Maximum length: 64 characters.
- Flag keys may include a namespace prefix separated by `/` (for example `store/use_new_paywall_design`). Each segment must satisfy the rule above.

Examples: `new_picker_enabled`, `button_color_test`, `beta_users`, `store/use_new_paywall_design`.

## Flags

Each flag has a `type`, an optional `description`, an optional `deprecated` marker, and one environment object for each of `development`, `beta`, and `production`.

Supported types: `bool`, `string`, `int`, `double`, `date`, `json`.

- `date` values are ISO 8601 UTC instants with at most millisecond precision (for example `2026-07-02T00:00:00Z` or `2026-07-02T10:00:04.796Z`). See [Decoding rules](#decoding-rules-v1-contract).
- `json` values are strings holding JSON text, never embedded objects or arrays. Swift exposes the UTF-8 bytes as `Data`; Android exposes them as `ByteArray`.
- `deprecated` (boolean, optional): present and `true` when the flag is archived. The flag is still served so existing clients keep resolving it, but SDK codegen marks the generated accessor deprecated and the runtime fires `didReadDeprecatedFlag(flagKey:)` on read. Omitted (treated as `false`) for active flags.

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
        {
          "type": "rollout",
          "rollout": "new_checkout_flow",
          "value": true,
          "order": 1
        }
      ]
    }
  }
}
```

Each environment object:

| Field | Required | Description |
|---|---|---|
| `default` | yes | Typed fallback value for this environment when no variant matches. |
| `variants` | no | Ordered list of variant rules. Omit or use `[]` for none. |

## Variants

Variants are evaluated in ascending `order`. The first match wins and the flag resolves to that variant's `value`. If no variant matches, the environment `default` is returned.

Three variant types exist.

### conditional

Matches when all listed `conditions` evaluate to `true`.

```json
{
  "type": "conditional",
  "order": 1,
  "value": true,
  "conditions": [
    { "type": "region", "values": ["EU"], "operator": "in" }
  ]
}
```

### test

References a named A/B test in the top-level `tests` collection. The SDK buckets the user and returns the value mapped to their assigned group.

```json
{
  "type": "test",
  "order": 2,
  "test": "button_color_test",
  "values": {
    "control": false,
    "variant_a": true
  }
}
```

### rollout

References a named rollout in the top-level `rollouts` collection. Returns `value` if the user's bucket falls within the rollout percentage.

```json
{
  "type": "rollout",
  "order": 3,
  "rollout": "gradual_enable",
  "value": true
}
```

## Conditions

Conditions appear inside `conditional` variant objects, and as entry conditions on tests and rollouts. All conditions on a variant must pass for it to match (implicit AND).

```json
{
  "type": "<condition_type>",
  "values": ["..."],
  "operator": "<operator>"
}
```

!!! note
    The admin's condition editor carries a client-side `id` for React keys, but the generator strips it before publishing, so `id` does **not** appear in the artifact.

### Number conditions

Types: `os_version`, `app_version`, `build_number`.

Operators: `equals`, `does_not_equals`, `between`, `greater_than_or_equal`, `greater_than`, `less_than`, `less_than_or_equal`.

```json
{
  "type": "os_version",
  "values": ["18.0"],
  "operator": "greater_than_or_equal"
}
```

`os_version` values are wire-formatted as `"major.minor.patch"` (for example `"18.5.0"` on Apple platforms, `"15.0.0"` on Android); comparisons are numeric per dot-separated segment, not lexicographic. `between` takes an inclusive range.

### List conditions

Types: `platform`, `device_class`, `device_model`, `region`, `language`.

Operators: `in`, `not_in`.

`platform` values are lowercase and exact-match: `ios`, `android`, `macos`, `watchos`, `tvos`, `visionos`, `web`. There is no `iPadOS` value; an iPad is `platform: ios` with `device_class: tablet`.

`device_class` is orthogonal to `platform` and describes device form factor: `phone`, `tablet`, `desktop`, `tv`, `watch`, `headset`.

```json
{
  "type": "platform",
  "values": ["ios", "macos"],
  "operator": "in"
}
```

!!! note
    The admin's rule builder also offers `platform` group tokens (`everything`, `all_apple`) as an authoring convenience. These are stored in the admin database as-is but are **never** written to the published artifact: the config generator expands each token to its concrete `platform` values at publish time (`everything` → all seven platforms; `all_apple` → `ios`, `macos`, `watchos`, `tvos`, `visionos`). Artifact validation rejects a raw group token if one somehow reaches a `platform` condition's `values`.

### Custom attribute

Evaluated by the host app via an SDK callback. Uses the `custom` operator; `values[0]` is the attribute name passed to the SDK's custom attribute resolver.

```json
{
  "type": "custom_attribute",
  "values": ["is_premium_user"],
  "operator": "custom"
}
```

One attribute name is reserved and SDK-populated rather than app-supplied: `manufacturer` (for example `apple` on Apple platforms, `samsung`, `google`, ...). A `custom_attribute` condition targeting `manufacturer` is matched against the accepted value(s) in `values[1...]` without any app-side callback.

## Tests

A/B experiments with deterministic user bucketing.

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
| `name` | yes | Human-readable display name. |
| `type` | yes | Always `"test"`. |
| `salt` | yes | Unique, immutable random string. Changing it remaps all users. |
| `conditions` | yes | Entry conditions; only users matching all conditions participate (`[]` when none). |
| `groups` | no | Array of `{ name, percentage }`. Omitted when the test has no groups. Names must be unique and percentages integers summing to 100 or less; a test that breaks this is dropped by the SDK. Users whose bucket is past the last group are in no group. |

`groups` is an ordered array; the SDK walks it in array order, accumulating percentages, and assigns the device to the first group whose cumulative percentage covers its bucket.

## Rollouts

Percentage-based gradual feature exposures.

```json
"rollouts": {
  "gradual_enable": {
    "name": "Gradual enable",
    "description": "Enable for X% of users",
    "type": "rollout",
    "salt": "rollout-salt-v1",
    "conditions": [],
    "percentage": 25
  }
}
```

| Field | Required | Description |
|---|---|---|
| `name` | yes | Human-readable display name. |
| `type` | yes | Always `"rollout"`. |
| `salt` | yes | Unique, immutable random string. |
| `conditions` | yes | Entry conditions (`[]` when none). |
| `percentage` | yes | Integer 0–100. Users with bucket ≤ percentage are included. |

## Bucketing algorithm

Used by both tests and rollouts to assign users to a deterministic bucket (1–100).

**Input string:** `salt:localId`, concatenated with a single colon separator, for example `btn_color_v1:550e8400-e29b-41d4-a716-446655440000`.

1. Encode the input string as UTF-8 bytes.
2. Compute the SHA-256 hash.
3. Take the first 8 bytes of the digest and interpret them as an unsigned big-endian 64-bit integer.
4. `bucket = (value % 100) + 1`, yielding an integer from 1 to 100 inclusive.

**Salts are immutable.** Once a test or rollout is published, its `salt` must never change; doing so remaps all users and breaks experiment continuity. The admin generates salts randomly at creation time.

See [Bucketing and evaluation](../concepts/bucketing-and-evaluation.md) for the rationale and reference implementations.

## Signing and delivery

Config artifacts are signed using JWS with RS256 over the **exact UTF-8 bytes** of `config.json` as stored, with no whitespace normalization. The signature is delivered as a detached JWS string in the `x-bunting-signature` HTTP response header, or as a separate `config.json.sig` file alongside `config.json`. The JWS header must include `alg: RS256` and `kid` for key rotation.

Delivery pattern: `https://<cdn-host>/<appIdentifier>/config.json`, with `config.json.sig` at the same path prefix. Recommended headers: `Cache-Control: max-age=300, stale-while-revalidate=86400`, plus conditional fetches using `ETag`. Versioned copies at `/versions/<config_version>.json` are optional.

On verification failure the SDK falls back to the last-known-good cached config, or the bundled seed if no cache exists. See [Security model](../concepts/security-model.md) for the full verification and key-rotation contract.

## Flag evaluation reference

SDK behaviour when resolving a flag:

1. Select the environment object matching the current runtime environment (`development`, `beta`, or `production`).
2. Sort `variants` by `order` ascending.
3. For each variant:
    - `conditional`: evaluate all `conditions`; if all pass, return `value`.
    - `test`: check the test's conditions, bucket the user, and map the bucket to a group using cumulative percentages. If the user lands in a group and the variant has a value for it, return that value. A user outside every group (the groups sum to under 100), or in a group with no value, falls through to the next variant.
    - `rollout`: bucket the user; if `bucket <= percentage`, return `value`.
4. If no variant matched, return the environment `default`.

Values are decoded by the flag's declared type and bad entries are skipped, never fatal; see [Decoding rules](#decoding-rules-v1-contract).

Developer overrides set through the SDK's override store take precedence over everything above; they never appear in the artifact.

## Decoding rules (v1 contract)

SDKs decode `config.json` by these rules. The admin's `src/lib/artifact-decoder.ts` is the reference implementation, the conformance bundle's `decoding` set pins them, and publish refuses any artifact that would not decode losslessly. Both the Swift and Android SDKs implement the contract.

**One bad entry never rejects the artifact.**

| What SDKs find | What they do |
| --- | --- |
| A flag with an unknown `type`, a missing environment, a `default` that doesn't match the type, or `variants` that isn't an array | Skip that flag. Its accessor returns the call-site default. |
| A variant with an unknown `type`, a missing or mistyped value, or a missing test/rollout reference | Keep a placeholder that never matches and counts as one fingerprint path |
| A variant without an integer `order` | Drop it |
| A condition with an unknown `type` or `operator`, or `values` that aren't all strings | The condition never matches, so whatever it guards never matches |
| A malformed test (bad salt, or groups that aren't uniquely named integer percentages summing to 100 or less) or rollout (percentage not an integer from 0 to 100) | Drop it. Variants that reference it never match. |
| Unknown keys anywhere | Ignore them |

Only the header is strict: invalid JSON, a `schema_version` other than `1`, a missing `config_version` or `app_identifier`, a `published_at` that isn't an ISO 8601 UTC instant, or a `flags`/`tests`/`rollouts` container that isn't an object rejects the artifact, and the SDK keeps its cached or bundled config. Breaking changes bump `schema_version`.

**Values decode by the flag's declared type, never by their JSON shape.**

| Type | Wire value |
| --- | --- |
| `bool` | JSON boolean |
| `int` | JSON number with no fractional part (`2.0` is the int `2`) |
| `double` | Any finite JSON number |
| `string` | Any JSON string, verbatim (`"[Beta] Hi"` and `"2026-01-01T00:00:00Z"` stay strings) |
| `date` | String holding an ISO 8601 UTC instant on a real calendar date in years 0001 to 9999, with 0 to 3 fraction digits (`2026-07-02T10:00:04Z`, `2026-07-02T10:00:04.796Z`). Date-only strings, offsets, `24:00`, leap seconds and finer precision are invalid. |
| `json` | String holding JSON text, verbatim (`"42"` is valid). Never a raw object or array. |

**A/B remainder.** A test variant serves a value only when the test's conditions pass, the user buckets into a group, and that group has a value in the variant. Otherwise (including users in the remainder when group percentages sum to under 100) evaluation moves on to the next variant and then the default. The config fingerprint records the same path.

Fingerprint parity holds only when the SDK knows every type in the artifact: an SDK older than the artifact counts an unrecognized variant as one path, and skipped flags are left out of its fingerprint.

## Complete example

```json
{
  "schema_version": 1,
  "config_version": "2025-09-15.1",
  "published_at": "2025-09-15T14:05:00Z",
  "app_identifier": "com.example.myapp",

  "flags": {
    "store/use_new_paywall_design": {
      "type": "bool",
      "description": "Enables the redesigned paywall screen",
      "development": { "default": true, "variants": [] },
      "beta": { "default": false, "variants": [] },
      "production": {
        "default": false,
        "variants": [
          {
            "type": "rollout",
            "order": 1,
            "rollout": "paywall_rollout",
            "value": true
          }
        ]
      }
    }
  },

  "tests": {
    "button_color_test": {
      "name": "Button color experiment",
      "type": "test",
      "salt": "btn_color_v1",
      "conditions": [],
      "groups": [
        { "name": "control", "percentage": 50 },
        { "name": "blue_theme", "percentage": 50 }
      ]
    }
  },

  "rollouts": {
    "paywall_rollout": {
      "name": "Paywall redesign rollout",
      "type": "rollout",
      "salt": "paywall_v2",
      "conditions": [],
      "percentage": 25
    }
  }
}
```

Walking through `store/use_new_paywall_design` in `production`: the SDK reads the `production` environment object, finds one variant (order 1, type `rollout`), buckets the device against salt `paywall_v2`, and returns `true` if the bucket is ≤ 25; otherwise it returns the default, `false`.
