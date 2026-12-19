# Browser Document

Browsers never receive the [config artifact](config-artifact.md). A server you run (or an edge function in front of it) fetches and verifies the artifact, evaluates it for each visitor, and sends the browser a browser document instead: the evaluated values of the flags marked available to web, and nothing else. Apps are unaffected: they still download the full artifact and evaluate it on the device. The admin never builds or serves browser documents, so it stays out of the read path.

This page is the format 1 contract between a server that produces a browser document and a browser client that reads it. Why browsers are handled differently from apps is in [Design Decisions](../concepts/design-decisions.md#dd-004-no-server-side-flag-evaluation).

The contract is defined by code, and this page describes that code:

- The admin's reference implementation, [`src/lib/browser-document.ts`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/browser-document.ts): `buildBrowserDocument` produces a document, `readBrowserDocument` applies the consumer rules, and `BROWSER_DOCUMENT_SCHEMA` is the JSON Schema for what producers send.
- The conformance bundle's [server sets](../contributing/changing-the-contract.md#server-sets) pin both sides; see [Schema and conformance](#schema-and-conformance).

!!! note "Not a secret"
    The browser document limits what a page hands to every visitor. It doesn't make the artifact confidential: `config.json` stays on public HTTPS for your apps, as the [Security Model](../concepts/security-model.md#what-the-signing-model-does-not-protect) describes.

## Example

The [complete example artifact](config-artifact.md#complete-example) with `checkout/button_title`, `checkout/retry_limit` and `layout/home_sections` marked available to web, evaluated in `production` for a visitor in the `variant_a` group of `cta_copy_test`:

```json
{
  "format": 1,
  "app_identifier": "com.example.myapp",
  "environment": "production",
  "config_version": "2026-09-23.3",
  "flags": {
    "checkout/button_title": { "type": "string", "value": "Buy Now", "test": "cta_copy_test", "group": "variant_a" },
    "checkout/retry_limit": { "type": "int", "value": 3 },
    "layout/home_sections": { "type": "json", "value": "{\"sections\":[\"hero\",\"grid\"]}" }
  }
}
```

`store/use_new_paywall_design` isn't available to web, so the document leaves it out entirely.

## Fields

| Field | Type | Description |
|---|---|---|
| `format` | number | Always `1`. |
| `app_identifier` | string | The artifact's `app_identifier`. |
| `environment` | string | The environment the server evaluated: `development`, `beta` or `production`. |
| `config_version` | string | The `config_version` of the artifact the values came from. |
| `flags` | object | One [flag entry](#flag-entries) per flag available to web, keyed by flag key. An empty object when there are none. |
| `debug` | object | Only when the producer runs with debugging on. See [Debug information](#debug-information). |

### Flag entries

| Field | Type | Description |
|---|---|---|
| `type` | string | The flag's type from the artifact: `bool`, `string`, `int`, `double`, `date` or `json`. |
| `value` | depends on `type` | The flag's evaluated value, in the artifact's wire encoding. See [Value encoding](#value-encoding). |
| `test` | string | The key of the test that decided the value. Present only when a test decided it, and then always with `group`. |
| `group` | string | The test group the visitor is in. Present exactly when `test` is. |

A test decides a value only when the visitor passes the test's conditions, lands in one of its groups, and the flag's test variant has a value for that group. A visitor in the test's remainder, or in a group without a value, falls through to a later variant or the default, as in [Flag evaluation](config-artifact.md#flag-evaluation), and that flag's entry has no `test` or `group`. Rollouts, conditional variants and defaults add nothing beyond `type` and `value`.

## Producer rules

A server builds a document for one visitor and one environment:

1. **Decode the artifact.** Fetch `config.json`, verify its signature and decode it by the [decoding rules](config-artifact.md#decoding-rules-v1-contract), as an SDK does. Build from the decoded artifact, so a flag the decoder skipped never appears.
2. **Include only flags with `"browser": true`.** Leave every other flag out, key and all. Only the JSON value `true` counts, as for the artifact's [`browser` key](config-artifact.md#flags).
3. **Evaluate each flag** by [Flag evaluation](config-artifact.md#flag-evaluation) for the environment and the visitor's context. Leave out any context value the server doesn't have: a condition on a missing value [never matches](config-artifact.md#conditions), whatever its operator.
4. **Write the flags in code-point order of their keys.** Consumers don't rely on the order, but it keeps a server's output stable.
5. **Add `test` and `group`** only to entries whose value a test decided.
6. **Add `debug`** only when debugging is on.

A producer writes exactly the fields on this page and nothing else; the [schema](#schema-and-conformance) allows no others.

## Value encoding

Values use the artifact's [typed values](config-artifact.md#typed-values) encoding, unchanged. In particular, a `date` value is a string holding a UTC instant (`"2026-07-02T00:00:00.123Z"`), and a `json` value is a string holding JSON text (`"{\"sections\":[\"hero\",\"grid\"]}"`), never a parsed object or array. A `double` with no fractional part may be written as a whole number (`2`).

A producer copies each evaluated value as it is: it doesn't parse `json` values or convert dates.

## Debug information

With debugging on, a producer adds `debug`:

| Field | Type | Description |
|---|---|---|
| `reasons` | object | For each flag in `flags`, the path that decided its value, labeled as in the conformance bundle: `<environment> default`, `conditional variant (order N)`, `test "<test>" group "<group>"` or `rollout "<rollout>"`. |
| `fingerprint` | string | The visitor's [config fingerprint](config-fingerprint.md), computed over every flag in the artifact. |

!!! warning "Debug is for development"
    The fingerprint covers every flag in the artifact, not only those available to web, so it carries information about flags the document otherwise leaves out. Turn debugging on only in development, never for production traffic.

## Consumer rules

A browser client reading a document:

- **Rejects the whole document** only when it isn't a JSON object, its `format` isn't the number `1` (a missing `format`, or the string `"1"`, is rejected too), or its `flags` isn't an object. A rejected document has no readable flags. Nothing else is checked: `app_identifier`, `environment` and `config_version` don't affect reading.
- **Ignores keys it doesn't know**, at every level: in the document, in each flag entry and in `debug`. A `debug` block changes nothing about what reads.
- **Reads each flag independently.** A flag entry is readable when it is an object, its `type` is one of the six types, and its `value` is valid for that type by the artifact's [typed values](config-artifact.md#typed-values) rules. Anything else makes that flag unreadable: reads of it return the caller's fallback, and every other flag still reads. For example, `"true"` for a `bool`, `1.5` for an `int`, `"2.5"` for a `double`, `2026-02-30T00:00:00Z` or an offset such as `+01:00` for a `date`, a JSON object for a `json` flag, a missing `value`, and an unknown `type` all make a flag unreadable.

Consumers are deliberately more tolerant than the schema producers are held to.

## Schema and conformance

The admin generates both with the rest of the [conformance bundle](https://github.com/BenjaminBriggs/Bunting-Admin/tree/main/conformance):

- [`browser-document.schema.json`](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/conformance/browser-document.schema.json) is the JSON Schema (draft 2020-12) for what producers send. It allows exactly the fields on this page, requires `test` and `group` together, and checks each value against its `type`, including the `date` pattern. It can't check that a calendar date exists; consumers do.
- The `browser_document` server set pins the producer side (the document for each case's context, environment and debug setting) and the consumer side (which documents a client accepts, and which flags it can read). The `absent_fields` server set pins the [missing context value rule](config-artifact.md#conditions).

How a runner uses each set is in the bundle's [README](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/conformance/README.md). Only SDKs that evaluate on a server for browsers run the server sets.

## Compatibility

Because consumers ignore keys they don't know, a later producer can add optional fields without breaking clients that read format 1. A change that such a client would misread needs a new `format`, which it rejects. Either is a contract change and follows [Changing the Wire Contract](../contributing/changing-the-contract.md).
