# Bunting

![Bunting logotype](assets/logotype.png){ width="360" }

Bunting is a self-hosted, open-source feature flag and rollout system for Apple platforms (iOS, macOS, watchOS, tvOS and visionOS) and Android. Flags are distributed as a **static, signed JSON artifact** served from your own storage or CDN. Apps fetch the artifact, verify its detached JWS (RS256) signature **offline**, and evaluate every flag **locally**. There is no server in the evaluation path, so flag reads work without a network connection and cost nothing per read, however many devices you have.

## The three components

| Component | What it does |
|---|---|
| [Web admin](https://github.com/BenjaminBriggs/Bunting-Admin) | Next.js dashboard that authors flags, A/B tests, and gradual rollouts; validates, versions (`YYYY-MM-DD.N`), signs, and publishes the config artifact to S3-compatible storage |
| [Swift SDK](https://github.com/BenjaminBriggs/Bunting-Swift) | Client SDK for iOS 18+, macOS 15+, watchOS 11+, tvOS 18+, and visionOS 2+, with an SPM codegen plugin for strongly-typed flag access |
| [Android SDK](https://github.com/BenjaminBriggs/Bunting-Android) | Kotlin client SDK for Android (minSdk 26), with Compose debug screens and a Gradle codegen plugin for strongly-typed flag access |

## Highlights

- **Offline-first**: local evaluation with signed artifact verification; a fallback chain (last verified download, then disk cache, then bundled seed, then code defaults) means flag reads never fail
- **Strongly-typed**: generated accessors for type-safe flag access, with resilient fallback when the seed config is missing
- **Secure**: detached JWS signature verification (RS256) using public keys embedded in the app; every app ships trusting a standby key, so the signing key can be rotated
- **Privacy-preserving**: deterministic bucketing with a device-local UUID that is never transmitted
- **Multi-environment**: separate values for development, beta and production in a single flag definition
- **A/B tests and gradual rollouts**: deterministic, sticky assignment with targeting by platform, version, locale and custom attributes
- **Config fingerprint**: a compact code recording how every flag resolved on a device; paste it into the admin to see a user's flag values for support and bug reports
- **Debug UI**: built-in override and inspection tools in both SDKs

## Where to go

<div class="grid cards" markdown>

-   **Getting started**

    ---

    Deploy the admin, create your first flag, publish it, and read it from an app.

    [Getting Started](getting-started/index.md)

-   **Using the dashboard**

    ---

    Create flags, run A/B tests and gradual rollouts, and publish changes without writing any code.

    [Using the Dashboard](dashboard/index.md)

-   **Developer guides**

    ---

    Integrate the Swift or Android SDK, set up codegen, and run the admin yourself.

    [Developer Guides](developers/index.md)

-   **How it works**

    ---

    The architecture, the domain model, the security model and the reasoning behind them.

    [Concepts](concepts/index.md)

</div>
