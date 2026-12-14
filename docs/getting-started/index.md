# Getting Started

Bunting is self-hosted; there is no managed service. You run the admin application, and your apps fetch signed config artifacts from infrastructure you control. Setup happens in a fixed order, because each step produces something the next one needs:

```text
Deploy the admin  →  Create an app + flags  →  Publish  →  Integrate the SDK
```

1. **Deploy the admin.** Stand up the Next.js admin application with its PostgreSQL database and S3-compatible object storage. The first user to sign in is automatically granted the admin role. See [Deploy the Admin](deploy-admin.md).
2. **Create an app and flags.** In the dashboard, register your app (its identifier is a string you choose, independent of bundle ID or package name) and author flags with per-environment values for development, beta and production. See [Using the Dashboard](../dashboard/index.md).
3. **Publish.** Publishing validates the configuration, assigns a version (`YYYY-MM-DD.N`), signs the config with a detached JWS (RS256), and uploads `config.json` plus `config.json.sig` to your object storage. See [Publish Your Changes](../dashboard/publishing.md).
4. **Integrate the SDK.** Add the Swift or Android SDK to your app along with the bootstrap file downloaded from the admin (`BuntingConfig.plist` or `bunting_config.json`: the config URL, the trusted public keys and the fetch policy). The SDK fetches the artifact, verifies the signature offline, and evaluates flags locally.

## What infrastructure you need

| Component | Role |
|---|---|
| Next.js admin app | Authors and publishes flag configurations |
| PostgreSQL (the bundle runs 17) | Stores apps, flags, tests, rollouts, and publish history |
| S3-compatible object storage | Receives the published `config.json` and `config.json.sig` artifacts |
| CDN in front of storage | The usual way to serve the files publicly over HTTPS, with edge caching. Not required if your bucket can serve anonymous HTTPS reads itself. |

The admin and its database are internal tools: the admin only needs to run when someone is authoring or publishing. End users' devices only ever talk to the CDN (or storage endpoint), and apps keep working from their last-cached config even if the admin is down.

!!! note
    What apps need is anonymous HTTPS access to two files: `config.json` and `config.json.sig`. A bucket that serves public reads works as is; a CDN adds a stable domain and caching, and can optionally attach the signature as a header to save one request. See [CDN and signature delivery](../developers/admin/production-deployment.md#cdn-and-signature-delivery).

## Quickstarts

- [Deploy the Admin](deploy-admin.md): get the admin running with a database, storage, and authentication
- [Swift quickstart](swift-quickstart.md): add the SDK to an iOS, macOS, watchOS, tvOS or visionOS app and read your first flag
- [Android quickstart](android-quickstart.md): add the SDK to an Android app (minSdk 26) and read your first flag

To understand how the pieces fit together first, read [Architecture](../concepts/architecture.md).
