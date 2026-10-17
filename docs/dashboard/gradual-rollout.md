# Run a Gradual Rollout

A gradual rollout releases a feature to a small percentage of your users first, then to more and more of them as your confidence grows. Instead of switching everyone over at once, you start at, say, 1%, watch for problems, and ramp up from there. If something goes wrong, you can pull the feature back instantly, without shipping an app update.

A rollout answers one question per user: in or out. There are no named groups and nothing to compare. If you want to measure which of two versions performs better, use an [A/B test](ab-test.md) instead. A rollout is for safely turning something on; a test is for measuring outcomes per group.

## Create the rollout

Rollouts are created and managed on the **Rollouts** screen in the dashboard sidebar. When you create a rollout, you decide:

- **A name**, so your team knows which feature it controls. Include the feature and time period (for example, "New checkout (Q3 2026)") rather than something vague like "rollout 1".
- **A starting percentage**: the share of users, from 0 to 100, who will receive the feature.
- **Entry conditions** (optional): rules that decide who is eligible at all, such as only users on a particular platform, app version, region, or language. Users who do not meet the conditions never receive the rollout value, regardless of the percentage.

Creating a rollout does nothing on its own; it needs to be attached to one or more [feature flags](create-a-flag.md). This is done from the **Flags** screen, not the Rollouts screen: on a flag's row, attach the rollout and choose the value that users inside the rollout should receive. Everyone else gets the flag's normal value. One rollout can drive as many flags as you assign it to.

## The percentage control

The heart of a rollout is its percentage. On the **Rollouts** screen, each rollout has a slider. Moving it saves the new percentage immediately, and unlike a test's traffic split, you can adjust it as often as you like.

!!! note
    The slider saves your change straight away, but real users see nothing until you publish. Ramping a rollout is always two steps: move the slider, then [publish](publishing.md). After a publish, apps pick up the change the next time they check for a new configuration.

## Users don't flip in and out

Rollout membership in Bunting is **deterministic**: it is not a fresh lottery each time the app opens or each time you move the slider. Behind the scenes, every device is given a stable number between 1 and 100, calculated from the device's identity and a hidden randomisation key that belongs to the rollout. That number never changes, and a user is "in" whenever their number is at or below the current percentage. This means:

- A user whose number is 7 is in the rollout at 10%, still in at 25%, still in at 50%, and so on. Raising the percentage only ever **adds** users; nobody who has the feature loses it as the rollout grows.
- The same user gets the same answer every session, even offline; no server is consulted.
- Lowering the percentage removes the most recently added users first; the earliest users are the last to leave.

For the full technical detail, see [Bucketing and evaluation](../concepts/bucketing-and-evaluation.md).

## The 1-5-25-50-100 strategy

A common, safe progression for a typical feature:

| Stage | Percentage | What to watch for |
|---|---|---|
| Day 1 | 1% | Basic functionality: crashes, critical bugs, error rates |
| Day 3 | 5% | Stable metrics, performance under higher load, first user feedback |
| Week 1 | 25% | Behaviour at meaningful scale, edge cases, backend load |
| Week 2 | 50% | Compare metrics between users with and without the feature |
| Week 3 | 100% | Everyone has the feature; watch for universal-adoption issues |

Give each stage enough time (at least a day or two) before ramping further, and remember each step needs a [publish](publishing.md) to take effect.

### Aggressive variant

For low-risk changes such as small interface tweaks, you can move much faster: 10% on day one, 50% on day two, 100% on day three.

### Conservative variant

For high-risk features or changes to critical infrastructure, stretch the schedule out: start at 1%, then 5% after the first week, and step through 10%, 25%, 50%, and 75% week by week before reaching 100% around week six.

## Abandoning vs completing

A rollout ends in one of two ways, using the controls on the rollout's edit screen. Both ask you to confirm first, and both take effect for real users on your next [publish](publishing.md):

- **Abandon**: the emergency exit. Nothing is kept: users go back to what each flag serves without the rollout, usually its default value, and the rollout is archived at 0%. Use this the moment a problem appears; combined with a publish, it withdraws the feature without an app update. If you prefer a softer landing, you can also step the slider back down gradually before abandoning.
- **Complete**: the happy ending. Bunting bakes the rollout's value into every attached flag and archives the rollout at 100%. Without entry conditions, the value becomes the flag's default in each environment where the rollout sets one. With entry conditions, the rollout is replaced by a conditional variant with the same conditions, in the same position. You do not need to set the default or detach the rollout by hand.

Complete refuses (and changes nothing) when baking the value would give users a different result than the rollout at 100%, for example when another active test or rollout on the same flag and environment would start receiving users. The error lists the flags and environments that blocked it.

Archived rollouts are frozen: they stay visible in your history but are excluded from future publishes.

## Best practices

- **Decide your rollback triggers before you start.** Agree in advance what would make you abandon (a rise in crashes, errors, or a drop in a key metric) so the decision is easy under pressure.
- **Document the plan.** Use the flag or rollout description to record the intended schedule and who owns it.
- **Try both states in development first.** Every flag has separate values per [environment](environments.md), so you can verify the feature both on and off in development builds before production users are involved.
- **Don't rush the early stages.** Small percentages exist to catch problems while they affect few people; wait for enough usage at each stage before moving on.
- **Keep the old experience available** until the rollout has been stable at 100% for a while; it is your rollback path.

## Related pages

- [Publish your changes](publishing.md)
- [Run an A/B test](ab-test.md)
- [Create a feature flag](create-a-flag.md)
- [Bucketing and evaluation](../concepts/bucketing-and-evaluation.md)
