# Run an A/B Test

An A/B test shows different versions of a feature to different groups of users at the same time, so you can measure which version performs better. In Bunting, a test splits your users into named **groups** (for example, "control" and "treatment"), and each group receives a different value for a flag. Users are assigned to a group automatically and stay in that group for the life of the test.

If you just want to release one feature to a growing percentage of users, without comparing groups, use a [gradual rollout](gradual-rollout.md) instead. A test is for measuring outcomes per group; a rollout is for safely turning something on.

## Create the test

Tests are created and managed on the **Tests** screen in the dashboard sidebar. When you create a test, you decide:

- **A name** for the test, so your team knows what it is measuring.
- **The groups and their traffic split**: each group gets a percentage of users, and the percentages must add up to 100. A simple test is a 50/50 split between "control" (the current experience) and one treatment group. You can also create more than two groups to test several versions at once.
- **Entry conditions** (optional): rules that decide who is eligible for the test at all, such as only users on a particular platform, app version, region, or language. Users who do not meet the conditions are left out of the test entirely and see the flag's normal value.

!!! warning
    The traffic percentages are fixed when the test is created and cannot be edited afterward. Changing the split mid-test would move users between groups and invalidate your results, so decide your split before you create the test. Entry conditions and group descriptions can still be edited later.

## Attach the test to a flag

Creating a test does not change anything on its own; the test needs to be attached to one or more [feature flags](create-a-flag.md). This is done from the **Flags** screen, not the Tests screen: on a flag's row, attach the test and choose which flag value each group should receive. For example, the "control" group gets the old value and the "treatment" group gets the new one.

One test can drive as many flags as you assign it to, so a single experiment can change several parts of the app together for the same group of users.

## Publish

Nothing you do on the Tests or Flags screens affects real users until you publish. Publishing packages up your changes, signs them, and makes them available to apps. See [Publish your changes](publishing.md).

## Why every user always sees the same variant

Group assignment in Bunting is **deterministic**: it is not a fresh coin flip each time the app opens. Behind the scenes, every device is given a stable number between 1 and 100, calculated from the device's identity and a hidden randomisation key that belongs to the test. That number never changes, and each test group owns a fixed range of numbers. So:

- The same user lands in the same group every session, every day, for the whole test.
- Group assignment works even when the device is offline; no server is consulted.
- Each test has its own randomisation key, so being in the treatment group of one test says nothing about which group a user gets in another test.

This matters for trustworthy results: if users flickered between experiences, you could not attribute any change in behaviour to a specific variant. For the full technical detail, see [Bucketing and evaluation](../concepts/bucketing-and-evaluation.md).

## Test lifecycle

A test is either active, paused, or archived. To finish a test, use the lifecycle controls on the Tests screen:

- **Complete (100%)**: use this when the test is done and you are keeping the change.
- **Cancel (0%)**: use this to stop the test and return everyone to the normal experience.

Either action archives the test. Archived tests are frozen: they remain visible in your history, but they are excluded from future publishes.

### Declaring a winner

When one variant has won, make it the flag's everyday value rather than leaving the test running forever:

1. Set the flag's **default value** to the winning value on the Flags screen.
2. Detach the test from the flag and complete it.
3. [Publish](publishing.md) the change.

If you want extra caution, you can hand the winning value to a [gradual rollout](gradual-rollout.md) instead of switching everyone over at once.

## Best practices

- **Match your split to your traffic.** Smaller apps should use large groups (such as 50/50) so each group gathers enough users to draw a conclusion. High-traffic apps can afford to expose only a small slice (for example, 10% control and 10% treatment), leaving the remaining users out of the experiment entirely.
- **Keep a holdout for long-running tests.** A holdout is a small group deliberately kept on the original experience for the duration. It gives you a clean baseline to measure long-term effects against.
- **Write down your hypothesis.** Use the test and flag descriptions to record what you expect to happen, when the test started, and who owns it; future-you will thank present-you.
- **Try it in development first.** Every flag has separate values per [environment](environments.md), so you can verify both variants look right in development builds before the test touches production users.
- **Don't peek and stop early.** Give each variant enough time and users to reach a meaningful result before completing the test.

## Related pages

- [Publish your changes](publishing.md)
- [Run a gradual rollout](gradual-rollout.md)
- [Create a feature flag](create-a-flag.md)
- [Bucketing and evaluation](../concepts/bucketing-and-evaluation.md)
