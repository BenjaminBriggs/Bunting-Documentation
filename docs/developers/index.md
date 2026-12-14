# Developer Guides

In-depth guides for integrating the Bunting SDKs and operating the admin. If you are setting up for the first time, start with the [quickstarts](../getting-started/index.md); come back here for the full detail.

## Swift SDK

Integrate Bunting into apps for iOS, macOS, watchOS, tvOS and visionOS with Swift Package Manager.

- [Installation & Configuration](swift/installation.md): the package, `BuntingConfig.plist`, `configure()` options, custom attributes
- [Reading Flags](swift/reading-flags.md): synchronous accessors for every flag type, SwiftUI patterns, refresh
- [Typed Accessors & Plugins](swift/codegen.md): the bundled seed config, `FetchConfigPlugin` and `BuntingCodegenPlugin`
- [Overrides, Debug UI & Testing](swift/debugging.md): local overrides, `BuntingInfoView` and `BuntingDebugView`, previews and tests
- [Events, Identity & Advanced](swift/advanced.md): the events delegate, device identity, the config fingerprint, fetching and caching

## Android SDK

Integrate Bunting into Android apps (`minSdk` 26) from Maven Central (`io.github.benjaminbriggs`).

- [Installation & Configuration](android/installation.md): artifacts, `bunting_config.json`, `configure()` options
- [Reading Flags](android/reading-flags.md): accessors for every flag type, `StateFlow`, refresh
- [Typed Accessors & Gradle Plugin](android/codegen.md): generated accessors and `fetchBuntingConfig`
- [Overrides & Debug UI](android/debugging.md): local overrides, `BuntingInfoScreen` and `BuntingDebugScreen`
- [Events, Identity & Advanced](android/advanced.md): custom attributes, the events listener, device identity and backup, fetching and caching
- [Differences from the Swift SDK](android/differences.md): where the two SDKs' APIs and platform behavior differ

## Operating the admin

Run and maintain the Bunting admin, the Next.js application that authors, signs and publishes flag configurations.

- [Local Development](admin/local-development.md)
- [Production Deployment](admin/production-deployment.md)
- [Configuration Reference](admin/configuration.md)
- [Authentication & Access Control](admin/authentication.md)
- [Signing Keys & Security Operations](admin/key-management.md)
- [Upgrading](admin/upgrading.md)

## Background reading

- [Concepts](../concepts/index.md): flags and variants, bucketing and evaluation, the security model, and why Bunting is designed the way it is
- [Reference](../reference/index.md): the config artifact format, config fingerprints, the admin API, and troubleshooting
