# Release Notes

Each product release groups versions of the admin and the two SDKs that are certified against the same conformance bundle (see [Compatibility](compatibility.md)). This page summarizes each release; every change is listed in each component's changelog:

- Admin: [CHANGELOG.md](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/CHANGELOG.md), with upgrade steps in [Upgrading](../developers/admin/upgrading.md#version-notes)
- Swift SDK: [CHANGELOG.md](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/CHANGELOG.md)
- Android SDK: [CHANGELOG.md](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/CHANGELOG.md)

## 1.0

!!! note "Release candidate"
    The 1.0 components are release candidates: they are on each repository's `main` but not yet tagged.

The first stable release: admin 1.0.0, Swift SDK 1.0.0 and Android SDK 1.0.0, all implementing `schema_version` 1 and certified against conformance bundle `2026-12-19.1`.

**The v1 wire contract.** The admin's reference decoder defines how every SDK reads a config ([Decoding rules](config-artifact.md#decoding-rules-v1-contract)). One bad entry no longer rejects a whole config: an unknown flag type skips that flag, an unknown condition never matches, and only a bad header rejects the artifact. Values decode by the flag's declared type. A user in an A/B test's remainder falls through to the next variant or the default. A condition on a missing or empty context value never matches, whatever its operator ([Conditions](config-artifact.md#conditions)).

**Admin.**

- Ships as the container image `ghcr.io/benjaminbriggs/bunting-admin` with a deploy bundle (Caddy for HTTPS, nightly and off-host database backups) and a Render blueprint. See [Production Deployment](../developers/admin/production-deployment.md).
- Publishing refuses anything an SDK wouldn't decode losslessly.
- Signing keys have active, standby and retired states, are encrypted at rest with AWS KMS or AES-256-GCM, and can be exported and imported. See [Signing Keys & Security Operations](../developers/admin/key-management.md).
- Sign-in through OpenID Connect, Google, GitHub or Microsoft, or an authenticating reverse proxy, with `ADMIN` and `DEVELOPER` roles. See [Authentication & Access Control](../developers/admin/authentication.md).
- Completing a test or rollout keeps what users were getting; abandoning it removes it.
- An **Available to web** setting on each flag, off by default, marks the flags a server may send to browsers in a [browser document](browser-document.md). Apps ignore it.
- Upgrading from an earlier build: read the [1.0.0 version notes](../developers/admin/upgrading.md#100).

**Swift SDK.**

- Supports iOS, macOS, watchOS, tvOS and visionOS, with `device_class` targeting and the reserved `manufacturer` attribute.
- `Bunting.preview(...)` for SwiftUI previews and tests, without network, Keychain or disk access.
- The debug views show the config fingerprint, the last fetch time and the cached ETag.

**Android SDK.**

- The first release, at feature parity with the Swift SDK: published to Maven Central as `io.github.benjaminbriggs:*`, with the codegen plugin `io.github.benjaminbriggs.bunting.codegen` on the Gradle Plugin Portal.
- Compose Info and Debug screens, and `bunting-cli` on each GitHub release.
