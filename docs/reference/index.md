# Reference

Normative specifications and lookup material. For explanations of *why* the system works this way, see the [Concepts](../concepts/index.md) section.

- **[Config artifact (config.json)](config-artifact.md)**: the signed JSON format the admin publishes and both SDKs consume, covering top-level fields, flags, variants, conditions, tests, rollouts, and the bucketing algorithm.
- **[Config fingerprint](config-fingerprint.md)**: the compact `<config_version>.<HEX>` code that captures a client's exact resolved flag configuration, including its bit layout and decode procedure.
- **[Admin API](admin-api.md)**: the REST API behind the admin dashboard, covering authentication, the error envelope, and the endpoint groups for apps, flags, tests, rollouts, config publishing, keys, users, and activity.
- **[Troubleshooting](troubleshooting.md)**: symptom-organized fixes for admin deployment, publishing and signing failures, and SDK-side plugin and verification errors on Swift and Android.
