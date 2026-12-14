# Turn a Feature On or Off

The simplest and most valuable thing a feature flag can do is act as a remote on/off switch, often called a **kill switch**. If a feature misbehaves in the live app, you can turn it off from the dashboard without waiting for a new app release. This guide shows you how.

This recipe uses a **Boolean flag**: a flag whose value is simply yes or no. If the feature isn't behind a flag yet, see [Create a Feature Flag](create-a-flag.md) first.

## Turn a feature off in production

1. Go to **Flags** in the sidebar and check the app selector shows the right app.
2. Find the flag that controls the feature and click its card to expand it. You'll see three columns (production, beta and development), one per [environment](environments.md).
3. In the **production** column, click the **Default** value. This opens the flag's edit form. Set the production default to off and click **Save changes**. Development and beta are untouched, so your team can keep working with the feature turned on there.
4. Check the rest of the production column (see below). The default only applies to users that nothing else matches.
5. Publish. Editing a flag only records a pending change; nothing reaches live apps until you publish, and only an [ADMIN](index.md#who-can-do-what) can publish, so if you're a developer, ask an admin now. Go to **Releases**, click **Review & publish**, write a short changelog (for example, "Emergency: disabled new checkout"), and publish. See [Publish Your Changes](publishing.md) for the details.

Turning a feature back on is the same recipe with the switch flipped the other way.

### Check variants, tests and rollouts too

A device uses the flag's default only when no targeting rule matches it and it isn't in a test or rollout for that flag. If the production column lists anything under **Variants** or **Tests & Rollouts**, some users may still get the feature after you change the default:

- **Variants** (targeting rules): click the variant to change its value to off, or use its trash icon to delete it.
- **A rollout**: on the **Rollouts** screen, choose **Abandon (revert)** from the rollout's **⋮** menu, or drag its slider to 0%. Either change affects every flag and environment the rollout is attached to, not just this one.
- **A test**: on the **Tests** screen, choose **Abandon (revert)** from the test's **⋮** menu. This ends the test for every flag it's attached to. Alternatively, click the test's chip in the production column and set every group's value for this flag to off.

[Flags & Variants](../concepts/flags-and-variants.md#how-a-value-is-chosen) explains the full order in which these are checked.

## How quickly do apps pick this up?

Publishing makes the new configuration available immediately, but each installed app only picks it up the next time it checks for updates. Apps check when they start up, and also each time they come back to the foreground (on iOS, macOS, tvOS, visionOS and Android; watchOS apps check at startup only). Each app checks no more often than its **minimum interval** allows, which by default is once every 6 hours. So a change isn't instantaneous; it takes effect on each app's next check after you publish.

Apps also keep working normally while offline: they hold on to the last configuration they received, so a user with no connection simply keeps the previous values until they're back online.

!!! note
    Because pickup isn't instant, a kill switch limits how long a problem lasts; it doesn't end it the second you publish. Plan for a window of up to the minimum interval (6 hours by default) before most active users have the change.

The minimum interval is part of each app's **fetch policy**, shown under **Settings**. The fetch policy is built into your app through its connection file (`BuntingConfig.plist` or `bunting_config.json`), so changing it in Settings only affects app builds made with a freshly downloaded file. It doesn't change apps already installed. The interval is deliberately conservative to keep your hosting costs low.

## Ship risky features behind a flag ahead of time

The kill switch only works if the flag already exists in the version of the app your users have. That's why the pattern is to prepare in advance:

1. Before a risky or significant feature ships, create a Boolean flag for it and have your developers wrap the feature in it.
2. Keep the flag on in development so the team can build and test, and off in production. Each environment's value is independent, so this needs no juggling.
3. Ship the app update with the feature dark, hidden behind the flag.
4. When you're ready, turn the production value on and publish. If anything goes wrong, turn it off again: no emergency app release, no app-store review wait.

For exposing a feature to only a percentage of users rather than everyone at once, see [Run a Gradual Rollout](gradual-rollout.md).
