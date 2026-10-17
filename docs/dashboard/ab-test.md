# Run an A/B Test

An A/B test shows different versions of a feature to different groups of users at the same time, so you can measure which version performs better. In Bunting, a test splits your users into named **groups** (for example, "control" and "treatment"), and each group receives a different value for a flag. Users are assigned to a group automatically and stay in that group for the life of the test.

If you just want to release one feature to a growing percentage of users, without comparing groups, use a [gradual rollout](gradual-rollout.md) instead. A test is for measuring outcomes per group; a rollout is for safely turning something on.

## Create the test

Tests are created and managed on the **Tests** screen in the dashboard sidebar. When you create a test, you decide:

- **A name** for the test, so your team knows what it is measuring.
- **The groups and their traffic split**: each group gets a percentage of users, and the percentages must add up to 100. A simple test is a 50/50 split between "control" (the current experience) and one treatment group. You can also create more than two groups to test several versions at once.
- **Entry conditions** (optional): rules that decide who is eligible for the test at all, such as only users on a particular platform, app version, region, or language. Users who do not meet the conditions are left out of the test entirely and see the flag's normal value.

!!! warning
    You can edit the traffic split after the test is created (on the test's edit screen), but changing it mid-test moves users between groups and muddies your results. Decide your split before you create the test, and treat later edits as a reset of the experiment. The test's key cannot be changed after creation, because flags reference the test by key.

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

A test is either active or finished. There are two ways to finish one, both from the test's edit screen, and both ask you to confirm first:

- **Complete**: you are keeping the outcome. You pick the **winning group**, and Bunting bakes that group's values into every attached flag. Without entry conditions, the winner's value becomes the flag's default in each environment where the group sets one. With entry conditions, the test is replaced by a conditional variant with the same conditions, in the same position. A test needs a winner to be completed.
- **Abandon**: you are discarding the test. Nothing is baked, and its users go back to what each flag serves without the test, usually the flag's default value.

Either action archives the test, and a finished test cannot be restarted. Archived tests stay visible in your history but are excluded from future publishes. Like any other edit, completing or abandoning only takes effect for real users on your next [publish](publishing.md).

!!! note
    Complete refuses (and changes nothing) when baking the winner would give users a different result than the test does today, for example when another active test or rollout on the same flag and environment would start receiving users. The error lists the flags and environments that blocked it.

### Declaring a winner

When one variant has won, choose **Complete**, pick the winning group, confirm, and [publish](publishing.md). You do not need to set the flag's default or detach the test by hand.

If you want extra caution, you can hand the winning value to a [gradual rollout](gradual-rollout.md) instead of switching everyone over at once.

A user who falls outside every group (when the group percentages add up to less than 100), or who is in a group that has no value for a flag, is not in the test for that flag. They get the flag's next variant or its default.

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
