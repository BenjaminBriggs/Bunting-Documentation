# Bucketing & Evaluation

This page explains the two ideas behind every flag read: deterministic bucketing (how a device lands in an A/B test group or a rollout percentage) and evaluation precedence (which value a flag read returns). The exact algorithms, byte for byte, are in the [config artifact reference](../reference/config-artifact.md#bucketing); this page covers what they mean and why they work this way.

For the domain model (flags, environments and the three variant kinds), see [Flags, Variants & Environments](flags-and-variants.md).

## Deterministic bucketing

Tests and rollouts both need to split users into stable groups without a server deciding who is in which group. Bunting does this with a hash. Each test and rollout has a **salt**, a random string the admin generates when it is created. Each device has a **local ID**, a UUID the SDK creates and stores on the device. The SDK hashes the salt and the local ID together with SHA-256 and reduces the result to a **bucket** from 1 to 100. The [exact steps](../reference/config-artifact.md#bucketing) are part of the wire contract, including one detail that implementations must get right: the UUID is hashed in its uppercase form.

Because the bucket is a pure function of the salt and the local ID:

- A device's assignment never changes for a given test or rollout. It survives app launches, and reinstalls too as long as the local ID survives (on Apple platforms it lives in the keychain; see the advanced guides for [Swift](../developers/swift/advanced.md) and [Android](../developers/android/advanced.md)).
- Tests with different salts produce independent assignments, so being in one test predicts nothing about another.
- No server ever learns which device is in which group. Bucketing happens entirely on the device, and the local ID never leaves it.
- Anyone with the salt and a local ID can reproduce the bucket. The admin's [`bucketFor`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/bucketing.ts) computes the same value, and the conformance bundle's `bucketing` set checks that the SDKs agree with it.

### How buckets are used

- **Rollout:** a device is in the rollout when its bucket is less than or equal to the rollout's percentage. Raising the percentage only adds devices; nobody who was in drops out.
- **Test:** the test's groups divide the range 1 to 100 in order. With groups of 50 and 50, buckets 1 to 50 are the first group and 51 to 100 the second. Group percentages may sum to less than 100; devices in the remainder are not in the test.

A test or rollout can also carry entry conditions. A device that fails them is not in the test or rollout, whatever its bucket.

### Why A/B remainders fall through

When a device is not in a test for a flag (it fails the entry conditions, lands in the remainder, or lands in a group that has no value for this flag), the test variant does not match and evaluation continues with the next variant, then the default. The test never hands out the default itself. This keeps a small test, say 10%, from hijacking the other 90%: they get whatever the rest of the flag's rules say.

### Salt immutability

A salt must never change after a test or rollout is first published. Changing it moves every device to a different bucket, which breaks experiment continuity and invalidates the data collected so far. The admin generates the salt at creation and never changes it.

## Evaluation precedence

When the SDK reads a flag, it takes the first value from this chain, within the environment it was configured with:

### 1. Local override (highest priority)

If a developer override is set (through the debug UI or the SDK's override API), it is returned without looking at the config. Overrides are a development tool and never appear in the published artifact; see the debugging guides for [Swift](../developers/swift/debugging.md) and [Android](../developers/android/debugging.md).

### 2. Variants (first match wins)

The variants for the current environment are tried in ascending `order`, and the first one that matches supplies the value. Once a variant matches, later ones are not evaluated. A variant the SDK could not decode never matches, and one bad entry never rejects the whole config; see the [decoding rules](../reference/config-artifact.md#decoding-rules-v1-contract). The precise rule for each variant kind is in the [flag evaluation reference](../reference/config-artifact.md#flag-evaluation).

### 3. Environment default (lowest priority)

If no variant matched, the environment's `default` is returned. If the flag isn't in the config at all, the read returns the default given at the call site (or compiled into the generated accessor).

### Why first-match-wins

First-match-wins gives authors explicit control over precedence with no hidden merge logic. Put the most specific rules first (internal testers, say), then broader ones (a rollout), and let the default handle everyone else. If two variants could match the same device, the one with the lower `order` wins, which is easy to see and audit.

The alternative, last-match-wins, is harder to reason about, because a catch-all rule placed late would silently override every specific rule before it. With first-match-wins, a rule fires as soon as evaluation reaches it and it matches.

## Where the config comes from

Evaluation always runs against some config. The SDK uses the most recently verified download, then its verified on-disk cache, then the seed bundled with the app, and if none of those exist every read returns its call-site default. The app always gets a value, and evaluation never waits on the network. The [Security Model](security-model.md) explains why a config that fails verification falls back instead of failing, and the [fetch and cache semantics](../reference/config-artifact.md#fetch-and-cache-semantics) explain when the SDK downloads a new one.

## The admin's reference implementations

The admin repository carries reference implementations of bucketing ([`bucketing.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/bucketing.ts)) and evaluation ([`flag-evaluation.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/flag-evaluation.ts)). They exist to generate the conformance vectors that certify the SDKs; the dashboard does not use them to preview evaluation. For the condition edge cases the bundle doesn't cover, the SDKs' behavior is the contract (see [Known limitations](../reference/config-artifact.md#known-limitations)).

## Debugging one device's resolution

To see how one device resolved every flag, capture its **config fingerprint**: a `<config_version>.<HEX>` string recording which path each flag took. Decoded in the admin (**Settings → Decode Fingerprint**), it lists every flag's type and resolved value, without logging the device's context. See the [config fingerprint reference](../reference/config-fingerprint.md).
