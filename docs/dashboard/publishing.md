# Publish Your Changes

Nothing you do in the dashboard affects real users until you publish. Creating flags, editing values, moving a rollout slider, attaching a test: all of it is saved in the dashboard, but it only accumulates as **pending changes**. Publishing is the deliberate step that turns those pending changes into a new configuration that apps can download. If a publish fails, or you never press the button, your apps carry on exactly as before.

A single publish carries the values for all three [environments](environments.md) (development, beta, and production) in one configuration. Each app build only ever reads the values for its own environment, so editing a development value never changes what production users see, even after you publish.

## Review pending changes

The **Releases** item in the dashboard sidebar shows a badge with the number of pending changes for the current app. The **Publish** screen shows you everything before you commit to it:

- **The full diff**: every difference between what is in the dashboard now and what was last published, grouped into Flags, Tests, and Rollouts, and marked as Added, Modified, or Removed.
- **Validation results**: any problems found in your configuration (see below).
- **The next version number**, calculated automatically.
- **A changelog field**: a short, required note describing what this release changes and why.

The publish button is enabled only when there are pending changes, no blocking validation errors remain, and you have written a changelog.

## Validation errors and what they mean

Before allowing a publish, Bunting checks your configuration and splits the results into two categories.

**Blocking errors** stop the publish until you fix them, because they would produce a configuration apps cannot use correctly:

- **Invalid JSON**: a flag of the json type has a default or variant value that is not valid JSON.
- **Missing default values**: a flag has no default for one of the three environments, so apps would have nothing to fall back on.
- **Invalid flag keys**: a flag's key does not follow the naming rules.
- **Type mismatches**: a flag's value does not match its declared type, for example a number stored in a true/false flag.

**Warnings** are shown for awareness but do not block publishing:

- **Unreachable rules**: a targeting rule that can never apply, because an earlier rule always matches the same users first.
- **Long flag descriptions.**
- **Archived flags still in the configuration**: they ship marked as deprecated so developers are warned; delete them once no app version still reads them.

## Publish

When you publish, Bunting takes the current state of your flags, tests, and rollouts, assigns it a version number, **signs** it, and uploads it to your storage. Signing simply means the configuration carries a tamper-proof seal that every app checks before trusting it, so your apps will only ever act on configurations that genuinely came from your dashboard.

After a successful publish, apps pick up the new configuration the next time they check for updates. This is periodic, not instant, so allow some time for a change to reach everyone.

!!! note
    There is no undo or rollback button. To revert a release, edit the flags back to their previous values and publish again; the history on the Releases screen shows you exactly what changed, so you can see what to restore.

## Version numbers

Every release gets a version in the form **YYYY-MM-DD.N**: the date of the publish, plus a counter. The counter starts at 1 each day and counts up for further publishes on the same day. For example, the second publish on 3 July 2026 is `2026-07-03.2`. Versions are assigned automatically; you never choose them.

## Viewing history

The **Releases** screen lists every published version for the current app, newest first. Each entry shows:

- The version number.
- The changelog written at publish time.
- Who published it and when.
- A **View Changes** expander listing each flag that was added, modified, or removed in that release.

Every publish is recorded permanently, so you always have an audit trail of what changed, when, and by whom. The Releases screen also offers **Download Latest Config**, which downloads the most recently published configuration file if you ever need to inspect it.

## Related pages

- [Understand environments](environments.md)
- [Create a feature flag](create-a-flag.md)
- [Run an A/B test](ab-test.md)
- [Run a gradual rollout](gradual-rollout.md)
