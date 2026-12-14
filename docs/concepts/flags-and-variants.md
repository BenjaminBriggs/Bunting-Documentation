# Flags, Variants & Environments

A flag is the fundamental unit in Bunting. The admin authors flags, and the SDK resolves each one locally on the device. This page covers the domain model: what a flag is, how environments structure it, how the three variant kinds target users, and how tests and rollouts fit in.

For the resolution order on the device and the bucketing math, see [Bucketing & Evaluation](bucketing-and-evaluation.md). For the exact JSON schema, see the [config artifact reference](../reference/config-artifact.md).

## Flags

Each flag has:

- **A key**: a `snake_case` identifier, optionally namespaced with `/` (for example `store/use_new_paywall_design`). The codegen plugins turn namespaces into nested typed accessors ([Swift](../developers/swift/codegen.md), [Android](../developers/android/codegen.md)). Keys are unique per app. The [naming rules](../reference/config-artifact.md#keys) define exactly what's allowed.
- **A type**: determines how the value is stored, validated and exposed to the app. Values decode by this declared type, never by their JSON shape (see the [decoding rules](../reference/config-artifact.md#decoding-rules-v1-contract)).
- **Per-environment configuration**: a default value and an ordered list of variants for each of the three environments.
- **An optional description**, published with the flag.

A flag's key and type can't be changed after creation, because apps ship generated accessors for both. The dashboard also keeps a display name and an optional group label for each flag; neither is published.

### Flag types

| Type | Swift | Kotlin | Notes |
|------|-------|--------|-------|
| `bool` | `Bool` | `Boolean` | True/false gate |
| `string` | `String` | `String` | Arbitrary text |
| `int` | `Int` | `Long` | Whole numbers |
| `double` | `Double` | `Double` | Floating-point numbers |
| `date` | `Date` | `java.time.Instant` | An ISO 8601 UTC instant in the config, parsed by the SDK |
| `json` | `JSONData` (`Data`) | `ByteArray?` | JSON text carried as a string in the config (never a raw object); the SDK hands you the bytes to decode |

Reading a flag is a synchronous local lookup:

=== "Swift"

    ```swift
    // String-based access
    Bunting.shared.bool("store/use_new_paywall_design", default: false)

    // Generated typed accessor
    Bunting.shared.store.useNewPaywallDesign

    // JSON: decode the bytes yourself
    if let data: JSONData = Bunting.shared.jsonData("layout/home_sections") {
        let sections = try? JSONDecoder().decode(HomeSections.self, from: data)
    }
    ```

=== "Kotlin"

    ```kotlin
    // String-based access
    Bunting.bool("store/use_new_paywall_design", default = false)

    // Generated typed accessor
    Bunting.store.useNewPaywallDesign

    // JSON: decode the bytes with the JSON library of your choice
    val data: ByteArray? = Bunting.jsonData("layout/home_sections")
    ```

See [Reading flags on Apple platforms](../developers/swift/reading-flags.md) and [on Android](../developers/android/reading-flags.md) for the full API.

### Flag lifecycle

A flag that has never been published can be deleted straight away. Once a flag has been published, apps may depend on it, so removal takes three steps:

1. **Archive** it. An archived flag is read-only in the dashboard, and it stays in the published config marked `deprecated: true`, so apps compiled against it keep working.
2. **Publish** at least once while it's archived.
3. **Delete** it. The next publish leaves it out of the config.

An archived flag can be unarchived at any time. The dashboard steps are in [Create a Feature Flag](../dashboard/create-a-flag.md#retiring-a-flag).

## Environments

Every flag has three independent environment blocks: `development`, `beta` and `production`. Each block has its own default value and its own ordered list of variants.

The app picks its environment when it configures the SDK:

=== "Swift"

    ```swift
    try Bunting.configure(environment: .production)
    ```

=== "Kotlin"

    ```kotlin
    // Application.onCreate
    Bunting.configure(this, BuntingEnvironment.PRODUCTION)
    ```

All flag reads then use only the matching environment block. The other two blocks are ignored at runtime.

### Why environment-first

The alternative (a single flag value with an "environment condition" baked into a variant) works for simple cases but breaks down:

- Development flags often need a permissive default (`true`) while production keeps the same flag disabled (`false`). A single default can't satisfy both.
- Variants that make sense in development (for example, targeting an internal test group) shouldn't exist in production, where that targeting doesn't apply.
- Environment differences compound across an entire flag set. Keeping them physically separate prevents accidental cross-environment bleed and makes each environment's configuration readable in isolation.

Practically: you can ship a flag with `development.default = true` to iterate fast, `beta.default = false` with a rollout to test gradually, and `production.default = false` with no variants until you're confident; all from a single flag key, all independently controlled, all in one publish. See [Understand Environments](../dashboard/environments.md) for the dashboard workflow.

## Variants

A variant is a rule that can override a flag's default for a subset of users. Variants belong to one environment block and are evaluated in ascending `order`: **first match wins**. Once a variant matches, the remaining variants aren't evaluated.

There are three variant kinds.

### Conditional

Targets users matching conditions. If every condition passes, the variant's value is returned. In the dashboard these are the entries under **Variants** in a flag's environment column, described as a targeting rule.

```json
{
  "type": "conditional",
  "order": 1,
  "conditions": [{ "type": "region", "operator": "in", "values": ["GB", "IE"] }],
  "value": true
}
```

Use conditional variants for OS version gates, platform or device-class targeting, region or language targeting, or custom attribute checks.

### Test

Buckets users deterministically into the named groups of a [test](#tests-and-rollouts-as-top-level-objects) and returns that group's value for this flag.

```json
{
  "type": "test",
  "order": 2,
  "test": "paywall_colors_test",
  "values": { "control": false, "blue_theme": true }
}
```

Use test variants when you need A/B (or multivariate) assignment; a device gets the same group on every session. See [Run an A/B Test](../dashboard/ab-test.md) for the dashboard workflow.

### Rollout

Buckets users deterministically against a [rollout's](#tests-and-rollouts-as-top-level-objects) percentage. If the user is inside the percentage, the variant's value is returned.

```json
{
  "type": "rollout",
  "order": 3,
  "rollout": "new_checkout_flow",
  "value": true
}
```

Use rollout variants for gradual feature exposure, where group identity doesn't matter and you just want a percentage of users to see the feature. See [Run a Gradual Rollout](../dashboard/gradual-rollout.md) for the dashboard workflow.

!!! warning "Only conditional variants carry conditions"
    Test and rollout variants have no conditions of their own. To limit who can enter a test or rollout, give the test or rollout itself entry conditions (its **Audience** in the dashboard), or put a conditional variant in front of it.

### How a value is chosen

For each flag read, the SDK uses the first of these that applies:

1. A local developer override, if one is set on this device.
2. The first matching variant in the environment block, in `order`.
3. The environment's default value.

If the flag isn't in the config at all, the app gets the default passed at the call site. [Bucketing & Evaluation](bucketing-and-evaluation.md#evaluation-precedence) has the full precedence rules, and the [config fallback chain](bucketing-and-evaluation.md#where-the-config-comes-from) covers which config the SDK reads from.

### Variant order in the dashboard

The dashboard decides `order` for you:

- **Targeting rules come first.** A flag's conditional variants, in the order they were added, always come before its tests and rollouts. A new targeting rule goes after the existing ones, and there is no control for reordering them.
- **Tests and rollouts come next**, in key order. The dashboard lets you attach only one active test or rollout per flag per environment.

So in the dashboard, a targeting rule always beats a test or rollout on the same flag, whatever order the flag's card lists them in. If you need a different order, delete the targeting rules and add them again in the order you want.

## Tests and rollouts as top-level objects

Tests and rollouts are defined at the top level of the config (outside flags) and referenced by variants, so one test or rollout can drive variants on several flags.

A **test** defines uniquely named groups with whole-number percentage allocations, plus a `salt` used for bucketing:

- Allocations may add up to **100 or less**. Users in the remainder (above the total) aren't in the test, so they fall through to the next variant or the default. The dashboard's test form currently requires the groups to total exactly 100%, with 2 to 5 groups; the remainder only arises in configs authored another way.
- A user is assigned to at most one group, and that assignment is stable across sessions.
- If the user's group has no value for a flag, the user isn't in the test for that flag and falls through. This happens in the dashboard when you add a group to a running test and haven't yet set its values.

A **rollout** defines a single percentage and a `salt`. Users whose bucket falls inside the percentage get the variant's value; there are no named groups, so a user is either in or out. A rollout has one percentage, shared by every flag and environment it drives.

Both can carry top-level **entry conditions**. A user who doesn't match them is excluded from the test or rollout entirely, and evaluation continues to the next variant or the default.

Both rely on the same deterministic bucketing algorithm. The salt is generated when the test or rollout is created and never changes; see [Bucketing & Evaluation](bucketing-and-evaluation.md).

**Choosing between a test and a rollout:**

- Use a test when you need to measure outcomes per group, compare control and treatment, or assign users to distinct experiences.
- Use a rollout when you want to safely expose a feature to a growing percentage of users without needing group identity.

### Finishing a test or rollout

A test or rollout is active until it's **completed** or **abandoned**, after which it's archived, left out of future configs, and can't be restarted. Completing writes the outcome into the flags (the winning group's value, or the rollout's value) as a new default, or as a conditional variant when the test or rollout had entry conditions. Abandoning discards it, and users go back to what the flag serves without it. The dashboard steps are in [Run an A/B Test](../dashboard/ab-test.md#finishing-a-test) and [Run a Gradual Rollout](../dashboard/gradual-rollout.md#finishing-a-rollout).

## Conditions and targeting

Conditions are predicates evaluated against the device's context at flag-read time. They appear in conditional variants and as entry conditions on tests and rollouts.

**Conditions are AND-only.** A variant, test or rollout matches only if every one of its conditions passes. There is no OR within a list; model OR as separate conditional variants with the same value.

| Condition | What it compares |
|-----------|------------------|
| Platform | The OS family: `ios`, `android`, `macos`, `watchos`, `tvos`, `visionos` (or `web`) |
| Device class | The form factor: `phone`, `tablet`, `desktop`, `tv`, `watch`, `headset` |
| OS version, App version | Version numbers, compared segment by segment |
| Build number | Whole-number build numbers |
| Device model | The device's model name |
| Region, Language | The device locale's country and language codes |
| Custom attribute | A yes/no answer from a resolver your app registers, or the reserved `manufacturer` attribute |

Platform and device class are separate axes: an iPad is platform `ios` with device class `tablet`, not a separate `ipados` platform. Use platform to target an OS family and device class to target a form factor within it. The dashboard also offers **Everything** and **All Apple platforms** as shortcuts, which it expands into the individual platforms when it publishes.

The [conditions reference](../reference/config-artifact.md#conditions) defines every operator, how versions compare, and what value each SDK supplies for each condition.

## Common patterns

### Feature flag with escape hatch

Ramp a feature by percentage, but let beta testers always have it. The targeting rule comes before the rollout, so it wins:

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
    "order": 11,
    "type": "rollout",
    "value": true,
    "rollout": "main_rollout"
  }
]
```

In the dashboard: add a targeting rule with a Custom Attribute condition, then attach the rollout.

### Platform-specific A/B test

Run an A/B test only on iOS by giving the **test** an entry condition. The test variant itself stays plain:

```json
"tests": {
  "ios_design_test": {
    "salt": "…",
    "conditions": [{ "type": "platform", "operator": "in", "values": ["ios"] }],
    "groups": [ … ]
  }
}
```

In the dashboard: set the test's **Audience** to **Only matching users** with a Platform condition. The exact test schema is in the [artifact reference](../reference/config-artifact.md#tests).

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
    "order": 11,
    "type": "rollout",
    "value": true,
    "rollout": "legacy_version_rollout"
  }
]
```

## Best practices

1. **Limit variants**: more than a handful of targeting rules per flag becomes hard to reason about, especially as the dashboard has no way to reorder them.
2. **Document intent**: use flag descriptions and test hypotheses to explain what each rule is for.
3. **Test locally**: use developer overrides to exercise each path ([Swift](../developers/swift/debugging.md), [Android](../developers/android/debugging.md)).
4. **Retire finished flags**: archive, publish and delete flags whose tests and rollouts are done, so the config stays small.

To create flags and variants in the dashboard, start with [Create a Feature Flag](../dashboard/create-a-flag.md); changes take effect after [publishing](../dashboard/publishing.md).
