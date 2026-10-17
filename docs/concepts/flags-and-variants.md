# Flags, Variants & Environments

A flag is the fundamental unit in Bunting. The admin authors flags, and the SDK resolves each one locally on-device: developer override first, then variants in order, then the environment default. This page covers the domain model: what a flag is, how environments structure it, and how the three variant kinds target users.

For the resolution algorithm and bucketing math, see [Bucketing & Evaluation](bucketing-and-evaluation.md). For the byte-level JSON schema, see the [config artifact reference](../reference/config-artifact.md).

## Flags

Each flag has:

- **A key**: a namespaced `snake_case` identifier (e.g., `store/use_new_paywall_design`). The `/` separator creates logical namespaces; the codegen plugins use these to generate nested typed accessors ([Swift](../developers/swift/codegen.md), [Android](../developers/android/codegen.md)).
- **A type**: determines how the value is stored, validated, and exposed to the app. Values decode by this declared type, never by their JSON shape (see the [decoding rules](../reference/config-artifact.md#decoding-rules-v1-contract)).

A flag's key and type are immutable after creation, because apps ship generated accessors for both.
- **Per-environment defaults and variants**: every flag carries independent configuration for each of the three environments.

### Flag types

| Type | Swift exposure | Notes |
|------|----------------|-------|
| `bool` | `Bool` | True/false gate |
| `string` | `String` | Arbitrary text values |
| `int` | `Int` | Integer values |
| `double` | `Double` | Floating-point values |
| `date` | `Date` | ISO 8601 UTC instant in the config (at most millisecond precision); parsed by the SDK |
| `json` | `Data` / `JSONData` | JSON text stored as a string in the config (never a raw object); the SDK exposes raw bytes for decoding |

!!! note "Kotlin type mapping"
    On Android, `int` flags surface as `Long`, `date` as `java.time.Instant`, and `json` as `ByteArray?`. See [Reading flags on Android](../developers/android/reading-flags.md).

Reading a flag is a synchronous local lookup:

=== "Swift"

    ```swift
    // String-based access
    Bunting.shared.bool("store/use_new_paywall_design", default: false)

    // Generated typed accessor
    Bunting.shared.store.useNewPaywallDesign
    ```

=== "Kotlin"

    ```kotlin
    // String-based access
    Bunting.bool("store/use_new_paywall_design", default = false)

    // Generated typed accessor
    Bunting.store.useNewPaywallDesign
    ```

The `json` type is the escape hatch for structured payloads. Decode it explicitly:

```swift
if let data: JSONData = Bunting.shared.jsonData("layout/home_sections") {
    let sections = try? JSONDecoder().decode(HomeSections.self, from: data)
}
```

!!! note
    Swift shown; on Android the `json` type surfaces as `ByteArray?` for decoding with the JSON library of your choice. See [Reading flags on Android](../developers/android/reading-flags.md).

## Environments

Every flag has three independent environment blocks: `development`, `beta`, and `production`. Each block has its own default value and its own ordered list of variants.

The SDK is told which environment to use at configure time:

=== "Swift"

    ```swift
    Bunting.configure(environment: .production)
    ```

=== "Kotlin"

    ```kotlin
    // Application.onCreate
    Bunting.configure(this, BuntingEnvironment.PRODUCTION)
    ```

All flag reads for that session then use only the matching environment block. The other two blocks are ignored entirely at runtime.

### Why environment-first

The alternative (a single flag value with an "environment condition" baked into a variant) works for simple cases but breaks down:

- Development flags often need a permissive default (`true`) while production keeps the same flag disabled (`false`). A single default can't satisfy both.
- Variants that make sense in development (e.g., targeting an internal test group) should not exist in production where that targeting doesn't apply.
- Environment differences compound across an entire flag set. Keeping them physically separate prevents accidental cross-environment bleed and makes each environment's configuration readable in isolation.

Practically: you can ship a flag with `development.default = true` to iterate fast, `beta.default = false` with a rollout variant to test gradually, and `production.default = false` with no variants until you're confident; all from a single flag key, all independently controlled, all in one publish. See [Environments](../dashboard/environments.md) for the dashboard workflow.

## Variants

A variant is a rule that can override a flag's default for a subset of users. Variants belong to a specific environment block and are evaluated in ascending `order`: **first match wins**. Once a variant matches, remaining variants are not evaluated.

There are three variant kinds:

### Conditional

Targets users matching one or more conditions. If all conditions pass, the variant's value is returned.

```json
{
  "type": "conditional",
  "order": 1,
  "conditions": [{ "type": "region", "operator": "in", "values": ["GB", "IE"] }],
  "value": true
}
```

Use conditional variants for OS version gates, platform or device-class targeting, region targeting, or custom attribute checks.

### Test

Buckets users deterministically into named groups and returns a per-group value. Backed by a named test object that defines the group percentages.

```json
{
  "type": "test",
  "order": 2,
  "test": "paywall_colors_test",
  "values": { "control": false, "blue_theme": true }
}
```

Use test variants when you need A/B (or multivariate) assignment; the user gets the same group on every session. See [Run an A/B test](../dashboard/ab-test.md) for the dashboard workflow.

### Rollout

Buckets users deterministically against a percentage threshold. If the user's bucket falls within the percentage, the single variant value is returned.

```json
{
  "type": "rollout",
  "order": 3,
  "rollout": "new_checkout_flow",
  "value": true
}
```

Use rollout variants for gradual feature exposure where group identity doesn't matter and you just want X% of users to see the feature. See [Gradual rollouts](../dashboard/gradual-rollout.md) for the dashboard workflow.

## Tests and rollouts as top-level objects

Tests and rollouts are defined at the top level of the config (outside flags) and referenced by variant objects, so one test or rollout can drive variants on several flags.

A **test** defines uniquely named groups with integer percentage allocations that sum to 100 or less, plus a `salt` used for bucketing. A test variant maps each group name to a flag value; a user is assigned to at most one group, and that assignment is stable across sessions. If the percentages sum to under 100, or the user's group has no value for a flag, the user is not in the test for that flag and gets the next variant or the default. Tests can also carry top-level conditions; if those don't pass, the user is excluded from the test entirely and evaluation continues to the next variant or default.

A **rollout** defines a single percentage threshold and a `salt`. Users whose bucket falls within the percentage get the variant's value; there are no named groups, so a user is either in or out.

**Choosing between test and rollout:**

- Use a test when you need to measure outcomes per group, compare control vs. treatment, or assign users to distinct experiences.
- Use a rollout when you want to safely expose a feature to a growing percentage of users without needing group identity.

Both rely on the same deterministic bucketing algorithm and an immutable salt; see [Bucketing & Evaluation](bucketing-and-evaluation.md).

## Conditions and targeting

Conditions are predicates evaluated against device/user context at flag-read time. They appear inside conditional variants, and any variant kind can carry additional conditions: a variant only matches if its own logic passes (test group, rollout percentage) **and** all of its conditions are true.

| Condition | Operators |
|-----------|-----------|
| Platform (`ios`, `macos`, …) | `in` / `not_in` |
| Device class (form factor, e.g. `tablet`) | `in` / `not_in` |
| OS version | Numeric comparisons (`equals`, `greater_than_or_equal`, `between`, …) |
| App version | Numeric comparisons |
| Build number | Numeric comparisons |
| Region (country code from device locale) | `in` / `not_in` |
| Language (language code from device locale) | `in` / `not_in` |
| Device model | `in` / `not_in` |
| Custom attribute | Evaluated by the SDK via a registered callback |

Platform and device class are orthogonal axes: an iPad is `platform: "ios"` with `device_class: "tablet"`, not a separate `"ipados"` platform value. Use platform to target an OS family and device class to target a form factor within it.

All conditions within a single variant must pass for the variant to match (AND). There is no built-in OR across conditions within a variant; model OR logic using multiple variants at consecutive `order` values.

**Example: iOS-only gradual rollout**

```json
{
  "type": "rollout",
  "order": 1,
  "value": true,
  "rollout": "ios_rollout",
  "conditions": [
    { "type": "platform", "operator": "in", "values": ["ios"] }
  ]
}
```

This rollout only applies to iOS users who also qualify for the percentage-based rollout.

## Common patterns

### Feature flag with escape hatch

Enable a feature for a percentage of users, but let beta testers always access it. The specific rule sits at a lower `order`, so it wins:

```json
[
  {
    "order": 1,
    "type": "conditional",
    "value": true,
    "conditions": [
      { "type": "custom_attribute", "operator": "custom", "values": ["beta_tester"] }
    ]
  },
  {
    "order": 2,
    "type": "rollout",
    "value": true,
    "rollout": "main_rollout"
  }
]
```

### Platform-specific A/B test

Run an A/B test only on iOS by attaching a platform condition to the test variant:

```json
[
  {
    "order": 1,
    "type": "test",
    "test": "ios_design_test",
    "values": { "control": "old_design", "variant": "new_design" },
    "conditions": [
      { "type": "platform", "operator": "in", "values": ["ios"] }
    ]
  }
]
```

### Staged rollout by version

Give newer app versions the feature immediately while older versions ramp gradually:

```json
[
  {
    "order": 1,
    "type": "conditional",
    "value": true,
    "conditions": [
      { "type": "app_version", "operator": "greater_than_or_equal", "values": ["2.0.0"] }
    ]
  },
  {
    "order": 2,
    "type": "rollout",
    "value": true,
    "rollout": "legacy_version_rollout"
  }
]
```

## Best practices

1. **Keep order simple**: use increments of 10 (10, 20, 30) to leave room for insertion.
2. **Limit variants**: more than 5 variants per flag becomes hard to reason about.
3. **Document intent**: use clear flag descriptions to explain variant logic.
4. **Test locally**: use developer overrides to exercise each variant path ([Swift](../developers/swift/debugging.md), [Android](../developers/android/debugging.md)).

To create flags and variants in the dashboard, start with [Create a flag](../dashboard/create-a-flag.md); changes take effect after [publishing](../dashboard/publishing.md).
