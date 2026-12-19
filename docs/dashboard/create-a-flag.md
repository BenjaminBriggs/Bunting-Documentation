# Create a Feature Flag

A feature flag is a named switch or setting your app reads while it runs. This guide walks you through creating one from scratch. If you're new to the dashboard, start with the [dashboard tour](index.md).

## Step 1: Open the new-flag form

Check that the app selector at the top of the sidebar shows the right app, because every flag belongs to exactly one app. Then open the **Create a flag** form: hover over **Flags** in the sidebar and click **new**. (When an app has no flags yet, the Flags screen also shows a **Create Flag** button.)

## Step 2: Name your flag

Give the flag a **display name**: a human-friendly title like "Paywall redesign". As you type, the form shows the **key** Bunting derives from it. The key is the machine-readable identifier your developers use in code. It's the display name in lowercase, with spaces turned into underscores and punctuation removed, so "Paywall redesign" becomes `paywall_redesign`.

To put a flag in a **namespace** (a grouping prefix that keeps related flags together, like everything to do with the store), type a `/` in the name. "store/Paywall redesign" becomes `store/paywall_redesign`. Other punctuation is dropped, so "Store: Paywall redesign" becomes `store_paywall_redesign`, with no namespace.

Keys are unique within an app. The form flags a key that isn't valid as you type; a key that's already in use is rejected when you save.

!!! warning "Known issue"
    The form accepts two kinds of key that publishing rejects: a single character, and a key longer than 64 characters in total (the form only limits each namespace segment, to 50). The flag saves, but from then on validating and publishing the app fail with a server error until you delete it. Keep keys between 2 and 64 characters.

!!! warning
    The key and the type are fixed once the flag is created. Apps ship generated, strongly typed code for both, so changing either would break apps already in the field. Pick a key and type you're happy to keep. The display name, description, group and [web setting](#available-to-web) can be edited at any time.

## Step 3: Pick a type

The type determines what kind of value the flag holds. There are six:

| Type | What it holds | Everyday example |
|---|---|---|
| Boolean | Yes or no | "Show the new paywall design?" (on or off) |
| String | A piece of text | The headline shown on a promo banner |
| Integer | A whole number | How many free articles a visitor gets |
| Double | A number with a decimal point | A discount multiplier like 0.85 |
| Date | A moment in time | When a seasonal sale starts |
| JSON | Structured data for developers | A description of how a screen is laid out |

For simple on/off features, Boolean is almost always what you want. JSON is the escape hatch for anything more complex; your developers will tell you if they need it. Date values are entered in your own time zone and stored as a UTC moment, so every device sees the same instant.

Changing the type while creating a flag resets the default values you've entered.

## Step 4: Set the default values

The **default value** is what users get when nothing more specific applies (no targeting rule matches, and they aren't in a test or rollout for this flag). Each of the three [environments](environments.md) (production, beta and development) has its own default, and you set all three on this form. They can differ from the start: a common pattern is to switch a new feature on in development so the team can work on it, while it stays off in production until you're ready.

## Step 5: Add a description and group (optional)

- **Description**: what the flag controls. It's included in the published configuration.
- **Group**: a label such as "Checkout & Billing" that organizes the Flags list. It's for the dashboard only and is never sent to apps.

The panel beside the form shows the flag as it will be published, so you can check the key, type and defaults before saving.

## Step 6: Create the flag

Click **Create flag**. The flag now appears on the Flags list. From there you can:

- change its defaults: click a **Default** value in an environment column, or choose **Edit** from the **⋮** menu (both open the edit form);
- add a targeting rule in one environment with the **+** next to **Variants** (see [Flags & Variants](../concepts/flags-and-variants.md#conditional));
- attach it to a test or rollout with the **+** next to **Tests & Rollouts** (see [Run an A/B Test](ab-test.md) and [Run a Gradual Rollout](gradual-rollout.md)).

## Available to web

Both the create and edit forms have an **Available to web** setting, off by default. Turn it on only for flags a website needs. Websites never download your configuration the way apps do: your own server works out each visitor's values and sends the browser only the flags that are available to web. A flag with the setting off never reaches a browser, and the setting changes nothing for your apps.

The Flags list marks the flags that are available to web, and can be filtered to show only those, or only the others. For developers, the published flag carries `"browser": true`; see [Browser Document](../reference/browser-document.md).

## Your change is not live yet

Creating or editing a flag only records a **pending change** in the dashboard; your apps won't see anything until you publish. When you're ready, head to [Publish Your Changes](publishing.md) to review and release everything you've prepared.

## Retiring a flag

When a flag is no longer needed, how you remove it depends on whether it has ever been published:

- **Never published**: choose **Delete** from the **⋮** menu. No app has seen it, so it can go straight away.
- **Published**: choose **Archive**, then publish. An archived flag stays in the published configuration, marked as deprecated, so apps still compiled against it keep working, and it's read-only in the dashboard. Once it has been published at least once while archived, **Delete** becomes available. Until then the Delete option is disabled, with a note explaining why.

You can **Unarchive** a flag at any time to make it editable again.
