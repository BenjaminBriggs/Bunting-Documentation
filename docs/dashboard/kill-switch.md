# Turn a Feature On or Off

The simplest and most valuable thing a feature flag can do is act as a remote on/off switch, often called a **kill switch**. If a feature misbehaves in the live app, you can turn it off from the dashboard without waiting for a new app release. This guide shows you how.

This recipe uses a **bool flag**: a flag whose value is simply yes or no. If the feature isn't behind a flag yet, see [Create a Feature Flag](create-a-flag.md) first.

## Turn a feature off in production

1. Go to **Feature Flags** in the sidebar and check the app selector shows the right app.
2. Find the flag that controls the feature. The list shows three columns (production, beta, and development), one per [environment](environments.md).
3. In the **production** column, edit the flag's default value inline and switch it to off. Development and beta are untouched, so your team can keep working with the feature turned on there.
4. Publish. Editing a flag only records a pending change; nothing reaches live apps until you publish. Go to the **Publish** screen, write a short changelog (for example, "Emergency: disabled new checkout"), and publish. See [Publishing changes](publishing.md) for the details.

Turning a feature back on is the same recipe with the switch flipped the other way.

## How quickly do apps pick this up?

Publishing makes the new configuration available immediately, but each installed app only picks it up the next time it checks for updates. An app checks when it is opened or brought back to the foreground, but never more often than its checking interval allows, which by default is at most once every 6 hours. So a change is not instantaneous; it takes effect on each app's next check after you publish.

You can shorten the checking interval for an app under **Settings**, though the default is deliberately conservative to keep your hosting costs low. Apps also keep working normally while offline: they hold on to the last configuration they received, so a user with no connection simply keeps the previous values until they're back online.

!!! note
    Because pickup isn't instant, a kill switch limits how long a problem lasts; it doesn't end it the second you publish. Plan for a window of a few hours before every user has the change.

## Ship risky features behind a flag ahead of time

The kill switch only works if the flag already exists in the version of the app your users have. That's why the pattern is to prepare in advance:

1. Before a risky or significant feature ships, create a bool flag for it and have your developers wrap the feature in it.
2. Keep the flag on in development so the team can build and test, and off in production. Each environment's value is independent, so this needs no juggling.
3. Ship the app update with the feature dark, hidden behind the flag.
4. When you're ready, turn the production value on and publish. If anything goes wrong, turn it off again: no emergency app release, no app-store review wait.

For exposing a feature to only a percentage of users rather than everyone at once, see [Run a Gradual Rollout](gradual-rollout.md).
