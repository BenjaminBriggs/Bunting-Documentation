# Concepts

Bunting is a self-hosted feature flag and rollout system for Apple platforms (iOS, macOS, watchOS, tvOS and visionOS) and Android, with no server-side evaluation. All flag decisions happen on the device, using a signed JSON file that the admin publishes to object storage behind a CDN. Once an app holds a verified config, every flag read is a local, synchronous lookup.

This section explains how Bunting works and why it's built that way. Read it if you're evaluating Bunting, integrating an SDK, or operating the admin and want the model behind the how-to guides.

## In one paragraph

People author flags, tests and rollouts in the **admin**. **Publishing** turns the current state into one `config.json` per app, versioned `YYYY-MM-DD.N` and signed with the app's private key. The file and its signature go to **object storage**, served through a **CDN**. Each **SDK** downloads the file now and then, verifies the signature against public keys built into the app, caches it, and evaluates flags locally. If anything goes wrong along the way, the SDK keeps using the last config it trusted. [Architecture](architecture.md) walks through the whole path.

## Key terms

| Term | Meaning |
|---|---|
| **App** | One product in the admin, with a user-chosen **app identifier**. Owns its flags, tests, rollouts, signing keys and published config. |
| **Flag** | A named, typed value the app reads at runtime (`bool`, `string`, `int`, `double`, `date` or `json`). See [Flags, Variants & Environments](flags-and-variants.md). |
| **Environment** | `development`, `beta` or `production`. Every flag has separate values for each, and each app build reads exactly one. |
| **Variant** | A rule in one environment that can override a flag's default. Three kinds: conditional (targeting rule), test and rollout. First match wins. |
| **Condition** | A check against the device's context, such as platform, app version or country. Conditions in a list are ANDed. |
| **Test** | An A/B or multivariate experiment: named groups with percentage allocations, each serving its own values. |
| **Rollout** | A single percentage of users who get a value, ramped up over time. |
| **Salt** | A random string per test or rollout that, combined with the device's identifier, gives each device a stable bucket. See [Bucketing & Evaluation](bucketing-and-evaluation.md). |
| **Config artifact** | The published `config.json`: every flag, test and rollout for one app in all three environments. See the [reference](../reference/config-artifact.md). |
| **Signature** | A detached JWS over the artifact's exact bytes, published as `config.json.sig`. See [Security Model](security-model.md). |
| **Bootstrap file** | `BuntingConfig.plist` (Apple) or `bunting_config.json` (Android), downloaded from the admin and shipped in the app. Holds the config URL, the trusted public keys and the fetch policy. |
| **Seed** | An optional copy of the config bundled in the app, used before the first download and as the input for codegen. |
| **Config fingerprint** | A short code a device can report that records which path every flag took, decodable in the admin. See the [reference](../reference/config-fingerprint.md). |

## In this section

- [Architecture](architecture.md): the end-to-end system, the components in each repository, and the data flow from authoring to evaluation.
- [Flags, Variants & Environments](flags-and-variants.md): the domain model, covering flag types, the environment-first structure, variant kinds, tests and rollouts, and conditions.
- [Bucketing & Evaluation](bucketing-and-evaluation.md): deterministic bucketing, evaluation precedence, and where the config comes from.
- [Security Model](security-model.md): trust boundaries, the threat model, verification, and what signing does and doesn't protect.
- [Design Decisions](design-decisions.md): what was decided, why, and what it costs.

For the exact artifact schema, see the [config artifact reference](../reference/config-artifact.md). For step-by-step guides, see [Using the Dashboard](../dashboard/index.md) and the [developer guides](../developers/index.md).
