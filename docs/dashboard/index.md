# Using the Dashboard

The Bunting dashboard is where you create feature flags, run experiments, and publish changes to your apps. This page gives you a tour of each area and defines the words you'll see throughout the rest of these guides. No technical knowledge is needed to use it.

## What the dashboard does

Bunting lets you change how your app behaves without shipping a new app update. You make changes in the dashboard, then **publish** them. Publishing packages up your changes and makes them available for your apps to pick up. Nothing you edit takes effect in a live app until you publish, which means you can prepare changes safely and release them all at once. See [Publishing changes](publishing.md) for how that works.

## The main areas

The dashboard is organised into five areas, reachable from the sidebar.

### Feature Flags

A **feature flag** is a named switch or setting that your app reads while it runs (for example, "show the new paywall design: yes or no"). Flags are the fundamental building block; everything else in Bunting attaches to them.

On the Feature Flags screen you can create flags, edit their values, and see three columns side by side, one for each **environment**. The environments (development, beta, and production) are separate copies of every flag's settings, so you can try things out before they reach real users. See [Environments](environments.md) for more.

Start here: [Create a Feature Flag](create-a-flag.md) and [Turn a Feature On or Off](kill-switch.md).

### A/B Tests

An **A/B test** splits your users into named groups so you can compare how each group behaves; for example, half see the current design ("control") and half see a new one. Tests move through a lifecycle: you create them, run them, then **complete** them (keep the winning group's values) or **abandon** them (discard the test) once you have your answer. A test's key cannot change after it is created.

See [Run an A/B Test](ab-test.md).

### Rollouts

A **rollout** gradually exposes a feature to a growing percentage of users: say 5%, then 25%, then everyone. Unlike a test, there are no named groups to compare; each user is simply in or out. You can adjust the percentage at any time with a slider, and finish a rollout by completing it (keep the value for everyone) or abandoning it (take the feature back).

See [Run a Gradual Rollout](gradual-rollout.md).

### Releases

The Releases screen is your publish history. Every publish is recorded permanently: the version number, who published and when, the changelog they wrote, and exactly which flags were added, changed, or removed. The badge on this sidebar item shows how many unpublished changes are waiting for the app you're viewing.

### Settings

Per-app configuration lives under Settings: the app's name, how often installed apps check for updates, and the integration file your developers need to connect the app to Bunting. New apps are created under **Settings → Applications**. An app's identifier cannot be changed after it is created. Editing or deleting an app is limited to admins, and deleting one requires typing its identifier and confirming that its signing keys will be deleted too.

## Working with more than one app

A single Bunting dashboard can manage several apps at once. The app selector in the sidebar switches the **active app**; every screen (flags, tests, rollouts, releases, settings) then shows only that app's data. Flags belong to exactly one app, so switching apps never mixes anything up.

The dashboard home page shows an overview across all your apps: how many flags and tests each one has, and when it was last updated. Clicking an app card jumps straight to that app's flags.

## Who can do what

Every dashboard user has one of two roles:

- **ADMIN**: full access, including managing team members.
- **DEVELOPER**: day-to-day access for working with flags, tests, and rollouts. Developers can create apps, but cannot publish, edit or delete apps, or manage signing keys.

The very first person to sign in to a fresh Bunting installation is automatically made an ADMIN. Admins grant access to others on the User Management screen, either by individual email address or by allowing a whole email domain (everyone at your company, for example). Removing a user who has already signed in isn't possible yet; only pending invitations can be removed.

## Where to go next

- [Create a Feature Flag](create-a-flag.md): your first flag, step by step
- [Turn a Feature On or Off](kill-switch.md): the quick on/off recipe
- [Run an A/B Test](ab-test.md): compare two experiences
- [Run a Gradual Rollout](gradual-rollout.md): release to a growing percentage
- [Publishing changes](publishing.md): how changes actually reach your apps
- [Environments](environments.md): development, beta, and production explained
