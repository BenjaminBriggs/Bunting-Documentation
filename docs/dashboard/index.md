# Using the Dashboard

The Bunting dashboard is where you create feature flags, run A/B tests and gradual rollouts, and publish changes to your apps. This page tours each area and defines the words used throughout these guides. You don't need to write code to use it.

## What the dashboard does

Bunting lets you change how your app behaves without shipping an app update. You make changes in the dashboard, then **publish** them. Publishing packages your changes into a signed configuration file that your apps download. Nothing you edit reaches a live app until you publish, so you can prepare several changes safely and release them together. See [Publish Your Changes](publishing.md).

## The main areas

The sidebar has five areas: **Flags**, **Tests**, **Rollouts**, **Releases** and **Settings**. Flags, Tests and Rollouts each have a **new** shortcut for creating an item straight away.

### Flags

A **feature flag** is a named switch or setting that your app reads while it runs (for example, "show the new paywall design: yes or no"). Flags are the basic building block; tests and rollouts attach to them.

The Flags screen lists every flag for the current app, with a search box (press `/` to jump to it). Each flag is a card:

- **Collapsed**, the card shows the flag's value in production, beta and development. A percentage means a rollout is attached in that environment, an **A/B** badge means a test is attached, and a small number next to a value counts its targeting rules.
- **Expanded** (click the card), it shows one column per [environment](environments.md). Each column has three parts: **Tests & Rollouts**, **Variants** (targeting rules) and **Default**.
- The **⋮** menu holds **Edit** (**View** for an archived flag), **Archive** (only once the flag has been published) or **Unarchive**, and **Delete**. Delete stays disabled until a published flag has been archived and that archive published; its tooltip says which step is missing.

If you give flags a **group** label, the list is organized by group. Archived flags sit in their own section at the bottom, collapsed by default. Flags that are [available to web](create-a-flag.md#available-to-web) are marked, and a filter shows only those flags or only the others.

Start here: [Create a Feature Flag](create-a-flag.md) and [Turn a Feature On or Off](kill-switch.md).

### Tests

An **A/B test** splits users into named groups so you can compare how each group behaves: for example, half see the current design ("control") and half see a new one. You create a test on the Tests screen, then attach it to flags from the Flags screen. When you have your answer, you **complete** the test (keep the winning group's values) or **abandon** it (discard it). See [Run an A/B Test](ab-test.md).

### Rollouts

A **rollout** gives a feature to a growing percentage of users: 5%, then 25%, then everyone. There are no groups to compare; each user is simply in or out. Each rollout card on the Rollouts screen has a slider for its percentage. You finish a rollout by completing it (keep the value for everyone) or abandoning it (take the feature back). See [Run a Gradual Rollout](gradual-rollout.md).

### Releases

The Releases screen lists your 10 most recent publishes. Every publish is recorded with its version number, who published it and when, the changelog, and which flags, tests and rollouts changed. When there are unpublished changes, a badge on **Releases** in the sidebar shows how many, and the screen shows a **Review & publish** button that opens the Publish screen. See [Publish Your Changes](publishing.md).

### Settings

Settings has three tabs for the current app:

- **Settings**: the app's name and identifier, its artifact URL, and its **fetch policy** (how often installed apps check for a new configuration, and after how many days they force a full download). Everyone sees the app's **Signing keys**; only admins can change them, and only admins see the link to **User Management** and **Delete application**.
- **SDK Integration**: downloads `BuntingConfig.plist`, the file Apple apps need to connect to Bunting. There is no button for Android's equivalent, `bunting_config.json`, yet; while signed in, open `/api/bootstrap/json?appIdentifier=<your app identifier>` on your dashboard's address to download it.
- **Decode Fingerprint**: paste a [config fingerprint](../reference/config-fingerprint.md) from a user's device (for example `2026-06-17.2.1A46`) to see the config version and environment that device was on, and the value every flag resolved to for it.

!!! note
    The setup steps and code sample on the SDK Integration tab are out of date: they mention CocoaPods, Carthage and a `start()` call that the SDKs don't have. Follow the [Swift quickstart](../getting-started/swift-quickstart.md) or [Android quickstart](../getting-started/android-quickstart.md) instead.

## Working with more than one app

One dashboard can manage several apps. The app selector at the top of the sidebar switches the **active app**, and every screen (flags, tests, rollouts, releases, settings) then shows only that app's data. Flags, tests and rollouts each belong to exactly one app.

To add an app, choose **Add Application** in the app selector, or **New Application** on the dashboard home. A short guided setup asks for the app's name and suggests an identifier based on it, then shows a summary to confirm. The identifier is a string you choose (it doesn't have to match a bundle ID or package name), and it can't be changed after the app is created, because shipped apps find their configuration through it. Creating an app also publishes an empty first configuration, which appears in Releases as "Initial application configuration".

The dashboard home shows totals across all your apps and a card for each app with its number of flags and of tests and rollouts, and when its settings last changed. Clicking a card opens that app's flags.

!!! warning "Known issue"
    The tests and rollouts count, on each card, in the totals and under the app selector, always shows 0. The **Tests** and **Rollouts** screens list them correctly.

## Who can do what

Every dashboard user has one of two roles:

- **ADMIN**: full access, including publishing, editing and deleting apps, signing keys, and user management.
- **DEVELOPER**: day-to-day work on flags, tests and rollouts, and creating apps. Developers can't publish, edit or delete apps, manage signing keys, or manage users.

The first person to sign in to a fresh installation becomes an ADMIN. Admins grant access on **User Management** (Settings), by individual email address or by a whole email domain. A user who has already signed in can't be removed there, and their role can't be changed there either (the role selector has no lasting effect); only pending invitations can be removed. Changing a signed-in user's role goes through the access-list API. See [Authentication & Access Control](../developers/admin/authentication.md) for the details.

## Where to go next

- [Create a Feature Flag](create-a-flag.md): your first flag, step by step
- [Turn a Feature On or Off](kill-switch.md): the quick on/off recipe
- [Run an A/B Test](ab-test.md): compare two or more experiences
- [Run a Gradual Rollout](gradual-rollout.md): release to a growing percentage
- [Publish Your Changes](publishing.md): how changes reach your apps
- [Understand Environments](environments.md): development, beta and production
