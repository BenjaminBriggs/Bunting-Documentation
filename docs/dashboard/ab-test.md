# Run an A/B Test

An A/B test shows different versions of a feature to different groups of users at the same time, so you can measure which version performs better. In Bunting, a test splits your users into named **groups** (for example, "Control" and "Treatment"), and each group receives a different value for a flag. Users are assigned to a group automatically and stay in that group for the life of the test.

If you just want to release one feature to a growing percentage of users, without comparing groups, use a [gradual rollout](gradual-rollout.md) instead. A test is for measuring outcomes per group; a rollout is for safely turning something on.

!!! note
    Bunting decides which group each user is in and serves that group's values. It doesn't collect analytics. To measure results, your app reports the user's group to your own analytics tool.

## Create the test

Create a test: hover over **Tests** in the sidebar and click **new**. While no test is active, the **Tests** screen also shows a **+ Create test** button. The form asks for:

- **Test name**: what the test is about. Bunting derives the test's key from the name (lowercase, with spaces and punctuation turned into underscores). The key can't be changed after the test is created.
- **Groups**: between 2 and 5 groups, each with a name and a share of users. A new test starts with "Treatment" and "Control" at 50% each. Groups are split evenly unless you turn on **Adjust split** and set the percentages yourself; **Even split** resets them. The shares must total exactly 100%, and group names must be unique.
- **Audience**: **Everyone**, or **Only matching users**. With "Only matching users" you add conditions (platform, app version, country, language and so on), and only users matching **all** of them are enrolled. Everyone else isn't in the test and sees the flag's normal value.
- **Hypothesis** (optional): what you expect to happen. Write down the metric you're watching and who owns the test.
- **Group** (optional): a label that organizes the Tests list, the same as for flags.

!!! warning "Known issue"
    A test name that gives a one-character key (for example "A") saves, but from then on validating and publishing the app fail with a server error until you delete the test. This is the same problem as [flag keys](create-a-flag.md#step-2-name-your-flag).

Creating a test doesn't change anything on its own. The test needs to be attached to at least one flag.

## Attach the test to a flag

Attaching happens on the **Flags** screen, one flag and one [environment](environments.md) at a time:

1. Expand the flag's card and find the column for the environment you want, such as production.
2. Click the **+** next to **Tests & Rollouts**, open the **Tests** tab and pick your test.
3. Set the flag value each group should get. For example, "Control" gets the current value and "Treatment" gets the new one. Every group needs a value.
4. Click **Add test**.

Repeat for every flag and environment the test should drive. One test can drive many flags, so a single experiment can change several parts of the app together for the same users.

To change a group's value later, click the test's chip in that column. The dashboard allows one active test or rollout per flag per environment, so the **+** disappears while one is attached.

!!! warning
    There is no way to detach a test from a flag. A test stays attached to its flags until you complete, abandon or delete the test. Plan which flags a test drives before you attach it.

## Publish

Nothing you do on the Tests or Flags screens affects real users until you publish. Publishing packages up your changes, signs them, and makes them available to apps. See [Publish Your Changes](publishing.md).

## Why every user always sees the same group

Group assignment in Bunting is **deterministic**: it isn't a fresh coin flip each time the app opens. Each device has a stable identity, and each test has its own randomization key (a "salt") that Bunting generates when you create the test. Combining the two always gives the device the same position, and each group owns a fixed range of positions. So:

- The same device lands in the same group every session, every day, for the whole test.
- Group assignment works even when the device is offline; no server is consulted.
- Because each test has its own salt, being in the treatment group of one test says nothing about which group a device gets in another test.

This matters for trustworthy results: if users flickered between experiences, you couldn't attribute any change in behavior to a specific group. For the technical detail, see [Bucketing & Evaluation](../concepts/bucketing-and-evaluation.md).

## Editing a running test

You can edit a test's name, groups, split and audience on its edit screen at any time, but changes mid-test affect your results:

- **Changing the split** moves users between groups. Treat it as restarting the experiment.
- **Renaming a group** keeps its values on every flag.
- **Adding a group** gives it no values. Users in the new group get the flag's normal value until you click the test's chip on each flag and set the new group's value.
- **Removing a group** discards its values.

Changes to the audience apply on the next publish, like everything else.

## Finishing a test

A test is either active or finished. There are two ways to finish one: from the test's **⋮** menu on the Tests screen (**Complete (pick winner)…** or **Abandon (revert)…**), or with the **Complete…** and **Abandon…** buttons on its edit screen. Both ask you to confirm first.

- **Complete**: you're keeping the outcome. You pick the **winning group**, and Bunting writes that group's values into every attached flag. If the test enrolls everyone, the winner's value becomes the flag's default in each environment where the group sets one. If the test has audience conditions, it's replaced by a targeting rule with the same conditions, so only users who were eligible for the test get the winner's value.
- **Abandon**: you're discarding the test. Nothing is kept, and its users go back to what each flag serves without the test, usually the default value.

Either action archives the test, and a finished test can't be restarted. Finished tests stay on the Tests screen as history and are left out of future publishes. Like any other edit, completing or abandoning only reaches users on your next [publish](publishing.md).

!!! note
    Complete refuses (and changes nothing) when writing the winner into a flag would give users a different result than the test does today: for example, when another active test or rollout on the same flag and environment would start receiving those users. It also refuses when an attached flag is archived. The message lists the flags and environments that blocked it.

### Declaring a winner

When one group has won, choose **Complete**, pick the winning group, confirm, and [publish](publishing.md). You don't need to change the flag's default by hand.

If you want extra caution, abandon the test and give the winning value to a [gradual rollout](gradual-rollout.md) instead of switching everyone over at once.

### Removing a test

**Delete** on a test's edit screen removes the test entirely, along with its values on every flag. Users go back to the flags' normal values on your next publish.

!!! note
    A finished test still opens in an editable form (**Edit test** from its menu), and saving succeeds. Those edits have no effect: finished tests are never published.

## Best practices

- **Match your split to your traffic.** Smaller apps should use large groups (such as 50/50) so each group gathers enough users to draw a conclusion.
- **Use the audience to limit exposure.** The dashboard's split always covers 100% of the users who match the audience. To test with fewer users, narrow the audience (one platform, one country, a minimum app version), or add a group that keeps the current experience.
- **Keep a holdout for long-running tests.** A holdout is a group deliberately kept on the original experience for the duration, giving you a clean baseline for long-term effects. In Bunting, it's simply a group whose values match the current experience; you can test several treatments (up to 4) against it.
- **Try it in development first.** Attach the test in the development column and verify each group looks right in development builds before attaching it in production.
- **Don't peek and stop early.** Give each group enough time and users to reach a meaningful result before completing the test.

## Related pages

- [Flags & Variants](../concepts/flags-and-variants.md): how tests fit with targeting rules and defaults
- [Run a Gradual Rollout](gradual-rollout.md)
- [Publish Your Changes](publishing.md)
- [Bucketing & Evaluation](../concepts/bucketing-and-evaluation.md)
