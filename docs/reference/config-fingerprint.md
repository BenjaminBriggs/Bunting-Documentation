# Config Fingerprint

A config fingerprint is a short, standardized string that captures the exact resolved flag configuration a single client has for a given published config version. Paste it into the admin (which loads the matching artifact) to recover every flag's resolved value and the reason it resolved that way; no replay of the client's evaluation is needed.

The full encoding contract lives in the admin repository: [`docs/config-fingerprint-spec.md`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/docs/config-fingerprint-spec.md). Where it references flag, variant, or environment shapes, the [config artifact spec](config-artifact.md) takes precedence.

## Format

```text
<config_version>.<HEX>
```

| Part | Description |
|---|---|
| `config_version` | Existing publish identifier `YYYY-MM-DD.N`, verbatim. |
| `HEX` | Uppercase hex of the payload bitstream. Final partial nibble zero-padded. |

Example: `2026-06-18.1.FF89B283CDA823B`

The `config_version` identifies the exact artifact a decoder must load. The hex payload carries only what varies per client; all flag definitions, variant values, and test/rollout values come from that artifact.

A fingerprint is designed to be:

- **Compact**: safe to emit in telemetry, logs, and crash reports at volume.
- **Decodable**: recovers every flag's resolved value and the reason it resolved that way.
- **Reproducible**: decode to a `flagKey → value` map and load it into the SDK override store to recreate the user's resolved config in a QA/test build.
- **Canonical**: two clients with identical resolved config on the same version produce the **same** code.

## What it encodes: selectors, not values

The payload records **which resolution path each flag took**, not the literal values and not the raw evaluation inputs:

- Literal values would be unbounded for `string`/`json` flags, so the code would stop being short.
- Raw inputs (context attributes plus bucket positions) would force the decoder to replicate the SDK evaluation engine, and would be larger.

A selector index already carries the "why": it points at a specific variant, test group, or rollout whose conditions live in the artifact.

## Payload bitstream

Bits are packed **MSB-first, big-endian**, in this order:

| Field | Bits | Meaning |
|---|---|---|
| `fmt` | 4 | Fingerprint format version. This spec defines `1`. Evolves independently of `schema_version`. |
| `env` | 2 | Environment index: `0`=development, `1`=beta, `2`=production. |
| per-flag | Σ `ceil(log2(pathCount))` | One selector per flag, flags iterated by **key ascending**. |
| `crc` | 8 | CRC-8 (poly `0x07`, init `0x00`) over all preceding bits, zero-padded to whole bytes. |

A flag with a single possible path (a pure default, no variants) contributes **0 bits**. A flag with two paths contributes 1 bit, four paths 2 bits, and so on.

Fixed overhead is `fmt(4) + env(2) + crc(8)` = 14 bits. With ~25 flags averaging 2 bits each, a code is roughly 64 bits ≈ 16 hex characters. Size grows linearly with flag count; pure-default flags are nearly free.

## Per-flag path enumeration

Both encoder and decoder derive each flag's path list **identically and purely from the artifact**, for the encoded `env`. This makes the bit layout stable for a given `config_version`.

For each flag (iterated by key ascending over `flags`), enumerate terminal resolution paths:

```text
paths[0]   = environment default
paths[1..] = for each variant in `order` ascending
             (ties broken by published array index):
               conditional → 1 path  (its value)
               test        → 1 path per group of the *referenced* test
                             (artifact.tests[name].groups order; groups live on the
                             test definition, not on the variant)
               rollout     → 1 path  (the in-rollout value)
```

The selector stored is the index of the terminal path the client actually resolved to. A flag that fell through to its default stores `0`.

Two rules of interpretation:

- Paths are indexed by **resolution path, not value**. Two paths with equal values stay distinct, so decode recovers both the value and the reason (for example "group `treatment` of test `paywall_q3`").
- "Qualified for a test but not bucketed into any group" is **not** a terminal path; the flag records whatever it actually landed on (a later variant or the default). The artifact reveals whether a test existed, so the distinction is recoverable when debugging.

## Worked example

Artifact (`config_version: 2026-06-17.2`) with one flag, `show_store` (`bool`), whose `production` environment has default `false` plus one `conditional` variant returning `true` when `build_number >= 1234`. The other environments have no variants.

Path counts per environment:

- `development`: 1 path (default only) → 0 selector bits
- `beta`: 1 path (default only) → 0 selector bits
- `production`: 2 paths (default `false`, or conditional `true`) → 1 selector bit

Verified codes:

| Client situation | Resolved value | Code |
|---|---|---|
| development (default) | `true` | `2026-06-17.2.1070` |
| beta (default) | `false` | `2026-06-17.2.146C` |
| production, `build_number < 1234` (default path) | `false` | `2026-06-17.2.1848` |
| production, `build_number >= 1234` (conditional matched) | `true` | `2026-06-17.2.1A46` |

Bit-by-bit for `2026-06-17.2.1A46`:

```text
fmt        = 1            → 0001
env        = production=2 → 10
show_store = path 1       → 1         (production has 2 paths → 1 bit)
                            --------
payload bits             = 0001 10 1  = 0001101  (7 bits)
pad to byte              = 00011010   = 0x1A
crc8(0x1A)               = 0x46
bytes                    = 1A 46      → "1A46"
code                     = 2026-06-17.2.1A46
```

## Decoding

Given `config_version` and `HEX`:

1. Fetch the artifact for `config_version`.
2. Hex → bytes → bitstream.
3. Read `fmt`; reject if unsupported.
4. Read `env`.
5. For each flag (key ascending): recompute its path list and bit-width from the artifact, read that many bits, index into the path list → `{ value, reason }`.
6. Read and verify `crc` over the consumed payload bits.

Output: an ordered map `flagKey → { type, value, reason }`, plus the resolved environment.

Decoding yields a `flagKey → value` map. Loading that map into the SDK override store recreates the user's **resolved values**. It does not replay the user's raw context or bucketing, because those are not encoded.

### Failure modes

| Condition | Behavior |
|---|---|
| Transcription error in `HEX` | CRC-8 mismatch → reject before a silent mis-decode. |
| Leftover non-padding bits / short buffer | Code does not match the artifact for that version → reject with an error. |
| Unknown `config_version` | Artifact unavailable → cannot decode; surface explicitly. |
| Unsupported `fmt` | Decoder refuses rather than guessing the layout. |

## Where it surfaces

- **Swift SDK (producer):** `Bunting.shared.userFingerprint` generates the current client's code; the encoder is cross-validated byte-for-byte against the admin's published vectors.
- **Admin (consumer):** owns encoding and decoding. Paste a code in the **Releases** screen, or call [`POST /api/config/decode`](admin-api.md), to get the resolved per-flag values and reasons. Only versions published after per-version archiving was enabled can be decoded.

!!! warning "TODO"
    The Android SDK's public API surface for producing a fingerprint is not documented in the source material.

## Interoperability

Any new encoder or decoder must reproduce four things identically: the bit-width rule (`ceil(log2(pathCount))`), CRC-8 (poly `0x07`, init `0x00`), MSB-first bit packing, and path enumeration (default first, variants by `order` ascending, test groups in array order). Producer and consumer must pack bits identically; a shared set of test vectors (`artifact + env + path indices → code`) is the guard against cross-implementation drift, and the verified codes above are the minimum set.
