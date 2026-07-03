# Understand Environments

Every flag in Bunting carries three completely separate values, one for each **environment**:

- **Development**: for builds used by your own team while a feature is being built.
- **Beta**: for pre-release builds in the hands of testers.
- **Production**: for the app your real users have installed.

An environment is simply a named audience of app builds. A flag can be on in development, off in beta, and off in production, all at the same time, all under one flag. That is the whole point: you can experiment freely without any risk of the experiment leaking to real users.

## Why every flag has three values

When you create a flag, you set one default value and it is applied to all three environments as a starting point. From then on, the three values live independent lives: each environment has its own default value and its own targeting rules, and editing one never touches the others.

There is deliberately no "promote to production" button. You set each environment's value explicitly, so a production change is always a decision someone consciously made, never a side effect of finishing work in development. It also means each environment stays readable on its own: development can carry permissive values and internal-tester rules that would make no sense in production.

On the **Flags** screen, each flag row shows all three environments side by side, so you can see and edit each one's value in place.

## Which environment does an app read?

Each build of your app is wired to exactly one environment. Your developers chose it when they set up the Bunting SDK: their day-to-day development builds read development, test builds read beta, and the App Store or Play Store release reads production.

A build reads **only** its own environment's values; the other two are ignored entirely. So when you edit a development value, nothing can change for real users, no matter what you publish.

If you are unsure which environment a particular build reads, ask the developer who set it up.

## The safe workflow

The three environments give you a natural promotion path for any change, whether it is a new flag, an [A/B test](ab-test.md), or a [gradual rollout](gradual-rollout.md):

1. **Try it in development.** Set the development value, [publish](publishing.md), and let the team confirm the feature behaves as expected in their builds.
2. **Verify in beta.** Set the beta value the way you intend production to look, publish, and let testers exercise it in a realistic build.
3. **Publish to production.** Only once you are happy, set the production value and publish. Real users see the change from this point on.

One publish carries all three environments' values at once, but because each build only reads its own environment, you control exactly when each audience is affected: you choose when to change each environment's value.

## Related pages

- [Publish your changes](publishing.md)
- [Create a feature flag](create-a-flag.md)
- [Run an A/B test](ab-test.md)
- [Run a gradual rollout](gradual-rollout.md)
