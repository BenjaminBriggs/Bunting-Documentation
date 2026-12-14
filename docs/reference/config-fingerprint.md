# Config Fingerprint

A config fingerprint is a short string that records how every flag resolved on one client, for one published config version. Paste it into the admin, which loads the matching artifact, to recover each flag's resolved value and the reason it resolved that way. Nothing about the client's evaluation is replayed.

This page is the encoding contract between producers (the SDKs) and consumers (the admin and any tooling). It builds on the [config artifact](config-artifact.md), which defines the flags, variants and environments a fingerprint indexes. The reference implementation is the admin's [`src/lib/fingerprint.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/fingerprint.ts); the SDK encoders are [`ConfigFingerprint.swift`](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Sources/Bunting/Evaluation/ConfigFingerprint.swift) and [`ConfigFingerprint.kt`](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/bunting/src/main/kotlin/com/bunting/evaluation/ConfigFingerprint.kt).

## Format

```text
<config_version>.<HEX>
```

| Part | Description |
|---|---|
| `config_version` | The artifact's `config_version` (`YYYY-MM-DD.N`), verbatim. It names the exact artifact a decoder must load. |
| `HEX` | The payload bytes, two uppercase hex digits per byte. |

Example: `2026-06-17.2.1A46`. A decoder splits the code at its last `.`.

The payload carries only what varies per client. Flag definitions, variant values and test and rollout values all come from the artifact.

A fingerprint is designed to be:

- **Compact**: safe to emit in telemetry, logs and crash reports at volume.
- **Decodable**: it recovers every flag's resolved value and the reason for it.
- **Reproducible**: decoding yields a `flagKey → value` map that can be loaded into the SDK override store to recreate the client's resolved values in a QA build.
- **Canonical**: two clients with identical resolutions on the same version produce the same code.

## Selectors, not values

The payload records which resolution path each flag took, not the values and not the evaluation inputs:

- Literal values are unbounded for `string` and `json` flags, so the code would stop being short.
- Raw inputs (context attributes and bucket positions) would force the decoder to replicate the SDK's evaluation engine, and would be larger and more sensitive.

A path index already carries the reason: it points at a specific default, variant, test group or rollout whose conditions are in the artifact.

## Payload layout

Bits are packed most significant bit first, in this order:

| Field | Bits | Meaning |
|---|---|---|
| `fmt` | 4 | Fingerprint format version. This page defines `1`. It evolves independently of `schema_version`. |
| `env` | 2 | Environment: `0` development, `1` beta, `2` production. |
| selectors | `ceil(log2(pathCount))` per flag | One path index per flag, flags in ascending key order. |
| padding | 0 to 7 | Zero bits up to the next byte boundary. |
| `crc` | 8 | CRC-8 with polynomial `0x07` and initial value `0x00` (CRC-8/SMBUS), computed over the padded payload bytes. |

A flag with a single path (a default and no variants) contributes 0 bits; two paths take 1 bit, three or four take 2, and so on. Implementations compute the width with integer arithmetic (the number of bits needed to represent `pathCount - 1`) to avoid floating-point rounding at powers of two.

Flag keys are sorted by plain code-unit order, which for the ASCII keys the admin publishes is byte order.

Fixed overhead is 14 bits plus padding. An app with 25 flags averaging 2 bits each produces about 64 bits, or 16 hex characters. Pure-default flags are free.

## Path enumeration

Encoder and decoder derive each flag's path list purely from the artifact, for the encoded environment, so the layout is fixed for a given `config_version`:

```text
paths[0]   = the environment default
paths[1..] = for each variant, in ascending order (ties keep array order):
               conditional              → 1 path
               rollout                  → 1 path
               test                     → 1 path per group of the referenced test,
                                          in that test's groups array order
               unrecognized placeholder → 1 path, never selected
```

- A test variant whose test is missing from the artifact, was dropped by the decoder, or has no groups contributes no paths.
- A rollout variant whose rollout is missing still contributes its one path, which is never selected.
- An unrecognized placeholder (a variant the decoder could not understand) keeps its path so that every later index still agrees between an SDK and the admin.

The selector stored for a flag is the index of the path the client resolved to; a flag that fell through to its default stores `0`.

- Paths are indexed by resolution, not value. Two paths with equal values stay distinct, so decoding recovers the reason too, for example "group `treatment` of test `paywall_q3`".
- A test group's path is selected only when that group has a value in the variant. A client that qualified for a test but landed in the remainder, or in a group without a value, records whatever it actually resolved to: a later variant or the default.

## Producing a fingerprint

Each SDK computes the fingerprint from its decoded config, active environment, device context and local identifier, using the same evaluator that serves flag values. Local developer overrides are not reflected. The value is `nil`/`null` until both a configuration and the device identity have loaded.

=== "Swift"

    ```swift
    if let fingerprint = Bunting.shared.userFingerprint {
        logger.info("config fingerprint: \(fingerprint)")
    }
    ```

=== "Kotlin"

    ```kotlin
    Bunting.instance.userFingerprint?.let { log.info("config fingerprint: $it") }
    ```

Both SDKs' debug screens also show a copyable fingerprint.

## Worked example

Artifact `2026-06-17.2` has one flag, `show_store` (`bool`). Its `production` environment has default `false` and one `conditional` variant that serves `true` when `build_number` is greater than or equal to `1234`. `development` (default `true`) and `beta` (default `false`) have no variants.

Path counts: `development` and `beta` have 1 path each (0 selector bits); `production` has 2 (1 bit).

| Client situation | Resolved value | Code |
|---|---|---|
| development (default) | `true` | `2026-06-17.2.1070` |
| beta (default) | `false` | `2026-06-17.2.146C` |
| production, build number below 1234 (default path) | `false` | `2026-06-17.2.1848` |
| production, build number 1234 or above (conditional matched) | `true` | `2026-06-17.2.1A46` |

Bit by bit for `2026-06-17.2.1A46`:

```text
fmt        = 1            → 0001
env        = production   → 10
show_store = path 1       → 1          (2 paths → 1 bit)
payload bits              = 0001101    (7 bits)
padded to a byte          = 00011010   = 0x1A
crc8(0x1A)                = 0x46
bytes                     = 1A 46      → "1A46"
code                      = 2026-06-17.2.1A46
```

## Decoding

Given a code and the artifact for its version, the admin's decoder:

1. Splits the code at its last `.` into version and hex, and rejects it if the version differs from the artifact's `config_version`.
2. Rejects hex of odd length or with non-hex characters (either letter case is accepted), and payloads shorter than 2 bytes.
3. Removes the last byte and checks it against the CRC-8 of the remaining bytes. A mismatch is rejected before anything else is read.
4. Reads `fmt` and rejects any value other than `1`.
5. Reads `env` and rejects the unused value `3`.
6. For each flag in ascending key order, enumerates its paths, reads that many bits, and rejects the code if the index is out of range or the payload runs out.
7. Rejects the code if 8 or more unread bits remain.

The output is each flag's type, value and reason, plus the environment.

Decoding recovers resolved values, not the client's context or buckets, which are never encoded. Loading the values into the override store reproduces what the client saw, not why its context produced it.

### Failure modes

| Condition | Behavior |
|---|---|
| Transcription error in `HEX` | Usually a CRC-8 mismatch, rejected before any mis-decode. The CRC catches every single-digit error and every swap of adjacent digits; about 1 in 256 other multi-digit errors pass it. |
| Payload shorter or longer than the artifact's layout | Rejected when the difference reaches a whole byte. A difference of a few bits that stays within the zero padding isn't detected. |
| Selector beyond a flag's path count | Rejected. |
| Unknown `config_version` | The artifact can't be found; the decoder says so rather than guessing. |
| Unsupported `fmt` | Rejected rather than guessing the layout. |

## Where to decode

Open **Settings** in the admin and use the **Decode Fingerprint** tab, or call `POST /api/config/decode` (see the [Admin API](admin-api.md)). The admin looks up the artifact in the immutable archive `<app_identifier>/config-<config_version>.json`, falling back to the live `config.json` when its version matches the code. A version that has no archive and is no longer live cannot be decoded: one published before per-version archiving existed, or the app's initial empty config.

## Compatibility

- `fmt` changes only when the bit layout changes, and independently of the config artifact's `schema_version`.
- Fingerprints match between an SDK and the admin only when the SDK understands every type in the artifact. An SDK older than the artifact counts an unrecognized variant as one path (the admin may count more for a type it knows), and leaves flags it skipped out of its selectors entirely, so its codes can fail to decode or decode to the wrong paths. See [Compatibility](compatibility.md).

## Interoperability

A new encoder or decoder must reproduce exactly: the bit-width rule, CRC-8/SMBUS, most-significant-bit-first packing with zero padding before the CRC byte, ascending key order, and path enumeration as above. The conformance bundle's `fingerprint` set (encode cases from given contexts, plus a decode case listing every flag's expected value and reason) and the fingerprint in each accepted `decoding` case are the guard against drift; the worked example above is the minimum hand-checkable set.

Out of scope for format `1`: encoding raw context or per-test bucket positions, replaying bucketing during reproduction, and non-hex encodings. A shorter encoding such as base32 would need a new `fmt`.
