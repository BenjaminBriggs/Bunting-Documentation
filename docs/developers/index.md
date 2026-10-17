# Developer Guides

In-depth guides for integrating the Bunting SDKs and operating the admin. If you are setting up for the first time, start with the [quickstarts](../getting-started/index.md); come back here for the full detail.

## Swift SDK

Integrate Bunting into apps for iOS, macOS, watchOS, tvOS, and visionOS.

- [Installation & Configuration](swift/installation.md): SPM, `BuntingConfig.plist`, `configure()` options, environment selection
- [Reading Flags](swift/reading-flags.md): synchronous accessors for every flag type, SwiftUI patterns, manual refresh
- [Typed Accessors & Plugins](swift/codegen.md): `FetchConfigPlugin` and `BuntingCodegenPlugin` for strongly-typed flag access
- [Overrides, Debug UI & Testing](swift/debugging.md): local overrides, `BuntingInfoView`/`BuntingDebugView`, previews and tests
- [Events, Identity & Advanced](swift/advanced.md): observability delegate, device identity, config fingerprint, internals

## Android SDK

Integrate Bunting into Android apps (minSdk 26) from Maven Central (`io.github.benjaminbriggs`).

- [Installation & Configuration](android/installation.md)
- [Reading Flags](android/reading-flags.md)
- [Typed Accessors & Gradle Plugin](android/codegen.md)
- [Overrides & Debug UI](android/debugging.md)
- [Differences from the Swift SDK](android/differences.md)

## Operating the Admin

Run and maintain the Bunting admin, the Next.js application that authors, signs, and publishes flag configurations.

- [Local Development](admin/local-development.md)
- [Production Deployment](admin/production-deployment.md)
- [Authentication & Access Control](admin/authentication.md)
- [Signing Keys & Security Operations](admin/key-management.md)

## Background reading

- [Concepts](../concepts/index.md): flags and variants, bucketing and evaluation, the security model, and why Bunting is designed the way it is
- [Reference](../reference/index.md): the config artifact format, config fingerprints, the admin API, and troubleshooting
