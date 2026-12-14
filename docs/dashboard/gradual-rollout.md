# Run a Gradual Rollout

A gradual rollout releases a feature to a small percentage of your users first, then to more and more of them as your confidence grows. Instead of switching everyone over at once, you start small, watch for problems, and ramp up from there. If something goes wrong, you can pull the feature back without shipping an app update.

A rollout answers one question per user: in or out. There are no named groups and nothing to compare. If you want to measure which of two versions performs better, use an [A/B test](ab-test.md) instead. A rollout is for safely turning something on; a test is for measuring outcomes per group.

## Create the rollout

Create a rollout: hover over **Rollouts** in the sidebar and click **new**. While no rollout is active, the **Rollouts** screen also shows a **Create rollout** button. The form asks for:

- **Rollout name**: which feature it controls. Include the feature and time period (for example, "New checkout Q3 2026") rather than something vague like "rollout 1". Bunting derives the rollout's key from the name, the same way it does for flags, and the key can't be changed afterward.
- **Rollout percentage**: the share of users, from 0 to 100, who get the rollout's value. New rollouts start at 10%.
- **Audience**: **Everyone**, or **Only matching users**. With "Only matching users" you add conditions (platform, app version, country, language and so on), and only users matching **all** of them can be in the rollout. Everyone else never gets the rollout value, whatever the percentage.
- **Description** (optional): record the intended schedule and who owns the rollout.
- **Group** (optional): a label that organizes the Rollouts list.

!!! warning "Known issue"
    A rollout name that gives a one-character key, or a key longer than 64 characters, saves, but from then on validating and publishing the app fail with a server error until you delete the rollout. This is the same problem as [flag keys](create-a-flag.md#step-2-name-your-flag).

## Attach the rollout to a flag

Creating a rollout does nothing on its own; it needs to be attached to at least one [feature flag](create-a-flag.md). Attaching happens on the **Flags** screen, one flag and one [environment](environments.md) at a time:

1. Expand the flag's card and find the column for the environment you want, such as production.
2. Click the **+** next to **Tests & Rollouts**, open the **Rollouts** tab and pick your rollout.
3. Set the value users inside the rollout should get. Everyone else gets the flag's normal value.
4. Click **Add rollout**.

One rollout can drive many flags and environments. To change the value later, click the rollout's chip in that column. The dashboard allows one active test or rollout per flag per environment, so the **+** disappears while one is attached.

!!! warning
    There is no way to detach a rollout from a flag. It stays attached until you complete, abandon or delete the rollout.

## The percentage control

The heart of a rollout is its percentage. A rollout has **one** percentage, shared by every flag and environment it's attached to. Raising it raises the share in all of them at once.

On the **Rollouts** screen, each rollout has a slider that moves in steps of 5%. Releasing the slider saves the new percentage straight away. For a percentage that isn't a multiple of 5, such as 1%, open the rollout's edit screen (**Edit rollout** from its **⋮** menu) and type the number. Only whole percentages are possible.

!!! note
    The slider saves your change straight away, but real users see nothing until you publish. Ramping a rollout is always two steps: move the slider, then [publish](publishing.md). After a publish, apps pick up the change the next time they check for a new configuration.

## Users don't flip in and out

Rollout membership in Bunting is **deterministic**: it isn't a fresh lottery each time the app opens or each time you move the slider. Each device has a stable identity, and each rollout has its own randomization key (a "salt") that Bunting generates when you create it. Together they give each device a fixed position, and a device is in the rollout whenever its position falls inside the current percentage. This means:

- Raising the percentage only ever **adds** users. Nobody who has the feature loses it as the rollout grows.
- Lowering the percentage removes the most recently added users first.
- The same device gets the same answer every session, even offline; no server is consulted.

For the technical detail, see [Bucketing & Evaluation](../concepts/bucketing-and-evaluation.md).

## The 1-5-25-50-100 strategy

A common, safe progression for a typical feature:

| Stage | Percentage | What to watch for |
|---|---|---|
| Day 1 | 1% | Basic functionality: crashes, critical bugs, error rates |
| Day 3 | 5% | Stable metrics, performance under higher load, first user feedback |
| Week 1 | 25% | Behavior at meaningful scale, edge cases, backend load |
| Week 2 | 50% | Compare metrics between users with and without the feature |
| Week 3 | 100% | Everyone has the feature; watch for universal-adoption issues |

Give each stage enough time (at least a day or two) before ramping further, and remember each step needs a [publish](publishing.md) to take effect. Apps also only check for a new configuration every few hours, so allow for that before judging a stage.

### Aggressive variant

For low-risk changes such as small interface tweaks, you can move much faster: 10% on day one, 50% on day two, 100% on day three.

### Conservative variant

For high-risk features or changes to critical infrastructure, stretch the schedule out: start at 1%, then 5% after the first week, and step through 10%, 25%, 50% and 75% week by week before reaching 100% around week six.

### Other patterns

- **Escape hatch**: attach a rollout that holds a feature at 100% while you watch it in the wild. If anything goes wrong, abandon it and publish.
- **Staged by app version**: give the rollout an audience condition such as "App Version is greater than or equal to 2.0" so only builds that contain the feature can get it.

## Finishing a rollout

A rollout ends in one of two ways: from its **⋮** menu on the Rollouts screen (**Complete (keep value)…** or **Abandon (revert)…**), or with the **Complete…** and **Abandon…** buttons on its edit screen. Both ask you to confirm first, and both reach real users on your next [publish](publishing.md):

- **Abandon**: the emergency exit. Nothing is kept: users go back to what each flag serves without the rollout, usually its default value, and the rollout is archived at 0%. Use this the moment a problem appears; with a publish, it withdraws the feature without an app update. For a softer landing, step the slider back down before abandoning.
- **Complete**: the happy ending. Bunting writes the rollout's value into every attached flag and archives the rollout at 100%. If the rollout's audience is everyone, the value becomes the flag's default in each environment where the rollout sets one. If it has audience conditions, it's replaced by a targeting rule with the same conditions. You don't need to change the default by hand.

Complete refuses (and changes nothing) when writing the value into a flag would give users a different result than the rollout at 100%: for example, when another active test or rollout on the same flag and environment would start receiving users. It also refuses when an attached flag is archived. The message lists the flags and environments that blocked it.

A finished rollout can't be restarted. It stays on the Rollouts screen as history, showing the percentage it finished at, and is left out of future publishes. **Delete** on the edit screen removes a rollout entirely, along with its values on every flag.

!!! note
    A finished rollout's edit screen is still reachable by its address and still saves. Those edits have no effect: finished rollouts are never published.

## Best practices

- **Decide your rollback triggers before you start.** Agree in advance what would make you abandon (a rise in crashes or errors, or a drop in a key metric) so the decision is easy under pressure.
- **Document the plan.** Use the rollout's description to record the intended schedule and who owns it.
- **Try both states in development first.** Attach the rollout in the development column and verify the feature both on and off in development builds before production users are involved.
- **Don't rush the early stages.** Small percentages exist to catch problems while they affect few people; wait for enough usage at each stage before moving on.
- **Keep the old experience available** until the rollout has been stable at 100% for a while; it's your rollback path.

## Related pages

- [Flags & Variants](../concepts/flags-and-variants.md): how rollouts fit with targeting rules and defaults
- [Run an A/B Test](ab-test.md)
- [Publish Your Changes](publishing.md)
- [Bucketing & Evaluation](../concepts/bucketing-and-evaluation.md)
