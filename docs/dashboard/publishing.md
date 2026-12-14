# Publish Your Changes

Nothing you do in the dashboard affects real users until you publish. Creating flags, editing values, moving a rollout slider, attaching a test, completing a rollout: all of it is saved in the dashboard as **pending changes**. Publishing is the deliberate step that turns them into a new configuration that apps can download. If you never publish, or a publish fails, your apps keep the configuration they already have.

A single publish carries the values for all three [environments](environments.md) (development, beta and production) in one configuration. Each app build only reads the values for its own environment, so editing a development value never changes what production users see, even after you publish.

!!! note
    Only users with the **ADMIN** role can publish. Developers can review pending changes, but the publish itself is refused. See [Who can do what](index.md#who-can-do-what).

## Review pending changes

The dashboard works out pending changes by comparing what it would publish now with the configuration that's currently live. A change you make and then undo doesn't count. The **Releases** item in the sidebar shows a badge with the number of pending changes for the current app, and the Releases screen shows a banner with a **Review & publish** button. That button opens the **Publish configuration** screen, which shows:

- **Validation results**: whether the configuration is safe to publish (see [below](#validation-errors-and-what-they-mean)).
- **Changes to publish**: every difference from the live configuration, grouped into Flags, Tests and Rollouts and tagged as added, modified or removed. **Show diff** reveals the raw differences.
- **Changelog**: a short, required note describing what this release changes and why.
- **Ready to ship**: the new version number, the number of changes and the number of blocking errors.

**Publish config** is enabled only when there are pending changes, no blocking errors remain, and you've written a changelog.

## Validation errors and what they mean

Before allowing a publish, Bunting checks the configuration and blocks the publish if anything would stop your apps from using it. The common cases are:

- **Missing default value**: a flag has no default for one of the three environments.
- **Invalid JSON**: a JSON flag has a default, variant or test group value that isn't valid JSON.
- **Invalid condition value**: a targeting rule or audience uses a platform or device class Bunting doesn't recognize.
- **"SDKs could not use …"** or **"SDKs would reject the whole config …"**: Bunting runs the configuration through the same rules the [apps use to read it](../reference/config-artifact.md#decoding-rules-v1-contract), and refuses anything an app would have to skip or reject. The message names the flag, test or rollout involved.

The validation panel shows the first problem it found and a count of the rest. Fix them and the panel updates. The panel also has room for warnings, but Bunting doesn't currently produce any; if it says "0 warnings", that's expected.

## Publish

When you click **Publish config**, Bunting takes the current state of your flags, tests and rollouts, assigns it a version number, **signs** it, and uploads it to your storage. Signing means the configuration carries a tamper-proof seal that every app checks before trusting it, so your apps only ever act on configurations that genuinely came from your dashboard. See the [Security Model](../concepts/security-model.md) for what signing does and doesn't protect.

After a successful publish, apps pick up the new configuration the next time they check for updates, which by default is at most every 6 hours per app. See [How quickly do apps pick this up?](kill-switch.md#how-quickly-do-apps-pick-this-up).

!!! warning
    There is no undo or rollback, despite what the Releases screen's subtitle says. To revert a release, change the flags, tests and rollouts back to how they were and publish again. The release history shows you exactly what changed, so you can see what to restore. Completing or abandoning a test or rollout can't be undone this way, because finished tests and rollouts can't be restarted: create a new one instead.

## Version numbers

Every release gets a version in the form **YYYY-MM-DD.N**: the date of the publish (in UTC), plus a counter. The counter starts at 1 each day and counts up for further publishes on the same day. For example, the second publish on July 3, 2026 is `2026-07-03.2`. Versions are assigned automatically; you never choose them. The version also starts every [config fingerprint](../reference/config-fingerprint.md), so you can tell which release a device was running.

## Viewing history

The **Releases** screen lists the 10 most recent published versions for the current app, newest first. Each entry shows:

- the version number, with a **LATEST** tag on the newest;
- who published it and when;
- the changelog written at publish time;
- how many flags the release contained;
- a **View N changes** expander listing each flag, test and rollout that was added, modified or removed in that release.

A **Release stats** panel shows the number of releases listed, the number of flags live, and the latest version and when it was published.

Every publish is recorded permanently, so you always have an audit trail of what changed, when, and by whom.

!!! warning "Known issue"
    The screen shows at most 10 releases, and its **total releases** figure counts only those, so it stops at 10. **Workaround:** for the full history, call [`POST /api/config/history`](../reference/admin-api.md#post-apiconfighistory) with a larger `limit`.

!!! note
    Each release's expander has a **Download artifact** button. Whichever release you click it on, it downloads the configuration that is live now, not that release's configuration.

## Related pages

- [Understand Environments](environments.md)
- [Create a Feature Flag](create-a-flag.md)
- [Run an A/B Test](ab-test.md)
- [Run a Gradual Rollout](gradual-rollout.md)
- [Architecture](../concepts/architecture.md): what happens to the configuration after you publish
