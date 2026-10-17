# Create a Feature Flag

A feature flag is a named switch or setting your app reads while it runs. This guide walks you through creating one from scratch. If you're new to the dashboard, start with the [dashboard tour](index.md).

## Step 1: open the new-flag form

Go to **Feature Flags** in the sidebar, then choose to create a new flag. Make sure the app selector in the sidebar shows the right app first, because every flag belongs to exactly one app.

## Step 2: name your flag

You give the flag a **display name**: a human-friendly title like "Store: New Paywall". Bunting automatically derives a **key** from it: a short, machine-readable identifier written in lowercase with underscores, such as `store/new_paywall`. The part before the slash is a **namespace**: a grouping prefix that keeps related flags together (everything to do with the store, for example). You can create a namespace by typing a `/` in the name.

!!! warning
    The key and the type are fixed at creation and cannot be edited afterward. Apps ship generated, strongly typed code for both, so changing either would break apps already in the field. Pick a key and type you're happy to keep. The display name, by contrast, can be edited freely later.

## Step 3: pick a type

The type determines what kind of value the flag holds. There are six:

| Type | What it holds | Everyday example |
|---|---|---|
| bool | Yes or no | "Show the new paywall design?" (on or off) |
| string | A piece of text | The headline shown on a promo banner |
| int | A whole number | How many free articles a visitor gets |
| double | A number with a decimal point | A discount multiplier like 0.85 |
| date | A calendar date and time (ISO 8601, UTC) | When a seasonal sale starts |
| json | Structured data for developers | A description of how a screen is laid out |

For simple on/off features, bool is almost always what you want. The json type is the escape hatch for anything more complex; your developers will tell you if they need it.

## Step 4: set the default value

The **default value** is what every user gets unless a more specific rule applies (rules come later; see [Run an A/B Test](ab-test.md) and [Run a Gradual Rollout](gradual-rollout.md)).

When you create a flag, you set a single default that is applied to all three [environments](environments.md): development, beta, and production. After the flag exists, each environment's value is fully independent: on the Feature Flags list you'll see three columns, one per environment, and you can edit each one inline. A common pattern is to keep a new feature switched on in development so the team can work on it, while it stays off in production until you're ready.

## Step 5: save

Save the flag. It now appears on the Feature Flags list, where you can edit its per-environment values, add targeting rules, or attach it to a test or rollout later. You can also add a description to help teammates understand what the flag controls.

## Your change is not live yet

Creating or editing a flag only records a **pending change** in the dashboard; your apps won't see anything until you publish. When you're ready, head to [Publishing changes](publishing.md) to review and release everything you've prepared.
