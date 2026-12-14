# Understand Environments

Every flag in Bunting carries three completely separate sets of values, one for each **environment**:

- **Development**: for builds used by your own team while a feature is being built.
- **Beta**: for pre-release builds in the hands of testers.
- **Production**: for the app your real users have installed.

An environment is simply a named audience of app builds. A flag can be on in development, off in beta, and off in production, all at the same time, all under one flag. That's the whole point: you can experiment freely without any risk of the experiment leaking to real users.

## Why every flag has three sets of values

Each environment has its own default value, its own targeting rules, and its own test and rollout values. You set all three defaults when you [create a flag](create-a-flag.md), and they can differ from the start. Editing one environment never touches the others.

On the **Flags** screen, an expanded flag shows the three environments side by side as columns (production, beta, development), so you can see exactly what each audience gets. Targeting rules, tests and rollouts are added to one column at a time.

There is deliberately no "promote to production" button. You set each environment's values explicitly, so a production change is always a decision someone consciously made, never a side effect of finishing work in development. It also means each environment stays readable on its own: development can carry permissive values and internal-tester rules that would make no sense in production.

A test or rollout's own settings are shared across environments: a rollout's **percentage**, a test's split between groups, and the entry conditions of both. A rollout attached to a flag in both beta and production uses the same percentage in both. If you want to ramp beta ahead of production, use a separate rollout for each.

## Which environment does an app read?

Each build of your app is wired to exactly one environment. Your developers chose it when they set up the Bunting SDK: typically their day-to-day builds read development, test builds (TestFlight, internal testing tracks) read beta, and the App Store or Google Play release reads production.

A build reads **only** its own environment's values; the other two are ignored entirely. So when you edit a development value, nothing can change for real users, no matter what you publish.

If you're unsure which environment a particular build reads, ask the developer who set it up. Developers can also see it in the app's Bunting debug screen.

## The safe workflow

The three environments give you a natural promotion path for any change, whether it's a new flag, an [A/B test](ab-test.md), or a [gradual rollout](gradual-rollout.md):

1. **Try it in development.** Set the development value, [publish](publishing.md), and let the team confirm the feature behaves as expected in their builds.
2. **Verify in beta.** Set the beta value the way you intend production to look, publish, and let testers exercise it in a realistic build.
3. **Publish to production.** Only once you're happy, set the production value and publish. Real users see the change from this point on.

One publish carries all three environments' values at once, but because each build only reads its own environment, you control exactly when each audience is affected: you choose when to change each environment's value.

## Related pages

- [Publish Your Changes](publishing.md)
- [Create a Feature Flag](create-a-flag.md)
- [Run an A/B Test](ab-test.md)
- [Run a Gradual Rollout](gradual-rollout.md)
