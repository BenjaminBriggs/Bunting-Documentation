# Getting Started

Bunting is self-hosted; there is no managed service. You run the admin application, and your apps fetch signed config artifacts from infrastructure you control. Setup happens in a fixed order, because each step produces something the next one needs:

```text
Deploy the admin  →  Create an app + flags  →  Publish  →  Integrate the SDK
```

1. **Deploy the admin.** Stand up the Next.js admin application with its PostgreSQL database and S3-compatible object storage. The first user to sign in is automatically granted the admin role. See [Deploy the Admin](deploy-admin.md).
2. **Create an app and flags.** In the dashboard, register your app (its identifier is a user-defined string, independent of bundle ID) and author flags with per-environment values for development, beta, and production.
3. **Publish.** Publishing validates the configuration, assigns a version (`YYYY-MM-DD.N`), signs the config with a detached JWS (RS256), and uploads `config.json` plus `config.json.sig` to your object storage. See [Publishing](../dashboard/publishing.md).
4. **Integrate the SDK.** Add the Swift or Android SDK to your app along with the bootstrap configuration downloaded from the admin (endpoint URL, embedded public keys, fetch policy). The SDK fetches the artifact, verifies the signature offline, and evaluates flags locally.

## What infrastructure you need

| Component | Role |
|---|---|
| Next.js admin app | Authors and publishes flag configurations |
| PostgreSQL 13+ | Stores apps, flags, tests, rollouts, and publish history |
| S3-compatible object storage | Receives the published `config.json` and `config.json.sig` artifacts |
| CDN in front of storage | Recommended for production; enables caching and can save the second `.sig` request. Raw S3 or MinIO serving is fully supported. |

The admin app, database, and object storage are internal tools: the admin only needs to run when someone is authoring or publishing. End users' devices only ever talk to the CDN (or storage endpoint), and apps keep working from their last-cached config even if the admin is down.

!!! note
    A CDN is not strictly required: when the `x-bunting-signature` response header is absent, the SDK fetches `config.json.sig` directly, so raw S3 and MinIO work without extra configuration. A CDN removes that extra round-trip and enables aggressive caching.

## Quickstarts

- [Deploy the Admin](deploy-admin.md): get the admin running with a database, storage, and authentication
- [Swift quickstart](swift-quickstart.md): add the SDK to an iOS, macOS, watchOS, or tvOS app and read your first flag
- [Android quickstart](android-quickstart.md): add the SDK to an Android app (minSdk 26) and read your first flag

To understand how the pieces fit together first, read [Concepts](../concepts/index.md).
