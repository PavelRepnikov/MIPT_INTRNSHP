# Can joint search discover a better grasp and approach?

This is a prospective follow-up to the [stall recovery experiment](../rewind/README.md) on ManiSkill 3 PegInsertionSide-v1. We want more completed insertions on layouts the search has never seen.

We will answer two questions separately.

1. With the same proposals and simulator budget, does changing several stages together improve the success rate of the controller a search returns?
2. Can a larger search using the joint results produce one robot controller that beats our [previous strongest development controller](../../studies/experiments/SQUARE.md)?

The second question gives the search extra resources and access to a strong starting point. Its answer cannot establish the advantage of any search method.

## What the robot can change

A prior search and subsequent engineering supplied an existing Panda program, a square opening estimator and [move 22](../rewind/README.md). Previously we observed that [a clearance grip and a late wrist measurement](../../studies/experiments/HOUSING.md) could succeed together when either edit alone failed. Those observations informed this design. We supply the motion structure, bounds, defaults, vision helpers, recovery rule and choice of task. A model selects integer settings representing a strategy. Deterministic numerical mutations then explore nearby programs. No person chooses a winner or edits a proposal.

The [compiler](../../../engineering/joint/policy.py) has three groups of settings.

| Stage | Choices |
|---|---|
| Grasp | Pinch 20–78% of the measured half length toward the rear. A 0–74 mm minimum can increase the offset, capped at 80% of half length. Adjust grip height by up to 2 mm. |
| Approach | Stop 24–68 mm before the opening. Use a waypoint 36–92 mm above that pose. Carry for 9–16 commands, settle for 10–22 and ramp inward for 7–16. Aim the center between 8 mm short of the front face and 14 mm inside. |
| Alignment | Keep the closure estimate or take one or two new wrist RGB-D readings. Schedule the first 3–8 commands before the end of settling and the second two commands before it. Keep the latest accepted fit. Adjust the opening target laterally and vertically by up to 2.5 mm each. |

The initial policy pinches 30% back with no additional minimum, uses the original approach and skips the late fit. The previous strong controller used 55% and one fit with seven commands of lead. Every search entrant includes the same fallback. It can replace the rest of the trajectory after a qualifying camera warning by command 80. Some approaches may leave no opportunity to use it.

All policies use the existing sandbox, calibrated public cameras, joint measurements and permitted geometry. Each attempt starts at reset and has 100 commands. Only native success counts, including on command 100. A timeout, invalid action or program error is a loss. Private tip coordinates check the recorded success flag. Camera and peg contact forces and a second observer are for test diagnostics only. None of these diagnostics or layout identifiers go to the optimizer, model or robot.

## Equal-budget searches

Draw ten independent search groups. Within a group share 16 screening layouts and 32 further validation layouts across three methods. Give each method 19 positions including the initial policy. Rank by more wins, fewer policy faults, fewer total commands on winning runs, then earlier position. Send the three highest ranked distinct source files to validation. Use the same ranking on validation alone to choose one. That spends **400 assigned episodes per method per group**.

The [fixed prompts](../../../engineering/joint/ideas.py) ask DeepSeek for three alternative strategies per group. The prompts emphasize clearance, timing and slip respectively. The two model-assisted methods get the exact same answers. Refuse out-of-range values, non-integers, extra fields, duplicate keys and incomplete or invalid answers. Fill such positions with a preset numerical draw shared by both methods. Never execute model text. Keep repeated proposals and charge their positions.

| Method | Positions 1–9 after the common start | Positions 10–18 |
|---|---|---|
| Joint | For each complete proposal, test it and two nearby changes across all three stages. | Mutate all three stages together. |
| One stage at a time | Install the same proposal one stage at a time from the initial policy in a seeded random order. Keep the intermediate changes through the third position even if they did poorly. | Change one stage per position in three independently shuffled rounds. |
| Numerical only | Use three seeded, domain-informed random draws in place of the model proposals. Apply the same two nearby changes per draw as in joint search. | Mutate all three stages together. |

For the first two nearby changes use the best result so far in that proposal's family. For the last nine positions sample from the three best distinct sources with weights 3, 2 and 1. Mutate one setting within each chosen stage. Use smaller changes for the second nearby change and the last three positions. [The algorithm](../../../engineering/joint/evolution.py) specifies all distributions and tie breaks. This compares two complete ways of spending a fixed budget. Their schedules differ in how many positions remain for local improvement and how often identical programs recur. It cannot isolate a single change in mutation size.

## Selecting one controller with extra resources

Evaluate all ten joint validation choices and the prior controller with fallback on the same 32 new tuning layouts. Ask for four further DeepSeek proposals, each using only the settings, win counts, number of attempts and commands on wins from that eleven-entry pool. Each gets five nearby mutations of its best result so far. Make 16 further numerical mutations, four from the prior controller and twelve sampled from the top three. Use smaller changes in the final eight. That gives 51 tuning positions including the initial pool.

On 64 new confirmation layouts, evaluate the nine best distinct challengers and the prior controller with fallback. Choose the top challenger on confirmation alone and commit it **before opening the test panel**, even if it trails the prior controller. Exact copies of the prior controller with fallback cannot win this selection. The [stage driver](../../../engineering/joint/experiment.py) implements the complete procedure. No change to a selected policy is allowed after testing begins.

## Tests and interpretation

The first 128 of 512 new test layouts are shared by all 30 validation choices. The primary method comparison is the paired difference in completion rate between joint and one-stage search. Also compare joint against numerical search. Report success counts per group, gains, losses and ties. Use 10,000 seeded percentile bootstrap draws resampling search groups and layout columns independently while keeping methods paired. All groups see the same layout columns. Ten independent searches give limited precision.

Use all 512 for the selected controller, the previous strong controller with and without fallback, the initial policy, the earlier generated program 1116-10, and the earlier P08 with move 22. The primary practical reference is the previous strong controller as published, without fallback. Compare with its wrapped version to check the effect of giving the prior controller the same fallback.

Also test five changes to the selected controller one at a time or in combination.

- Restore the initial grasp.
- Restore the initial approach.
- Remove late wrist fits while retaining the chosen opening corrections.
- Restore the initial grasp and remove late fits together.
- Disable move 22.

Estimate the grasp-by-refit interaction by subtracting the first and third success rates from the selected rate and adding the fourth. Report paired gains and losses and [95% bootstrap intervals](../../../engineering/joint/stats.py) over layouts for fixed policies. These intervals describe sampling variability on this simulator and are unadjusted for the exploratory comparisons. They do not measure replication across deployments, hardware or tasks. If a practical interval overlaps zero, report the uncertainty. A high score by itself cannot show that the model, joint edits or recovery helped.

## Accounting and reproducibility

| Phase | Assigned episodes | Maximum new requests |
|---|---:|---:|
| Initial strategies | 0 | 30 |
| Ten searches for each of three methods, including validation | 12,000 | 0 |
| Extra tuning and confirmation | 2,272 | 4 |
| Shared tests | 9,472 | 0 |
| Total | 23,744 | 34 |

The [registration](../../../engineering/joint/design.py) draws 1,088 unique seeds after excluding earlier panels, including unused recovery reserves. Check for duplicate physical layouts against the archived exclusions and within this experiment. Prior rehearsals use old layouts 20 and 37. Physical reset hashes must agree. Each controller receives the identical reference sensor frame under the evaluator's existing sparse RGB rounding allowance. A repeated source on an identical layout within a stage reuses its first complete record. Report assigned attempts and actual executions separately.

Use DeepSeek Flash with thinking disabled and a 640-token completion cap. A completed call, a failed request and a lost reservation each spend one slot. Save the prompt and the limited response fields returned by the existing client. Stop on provider failure before making more requests. Resumption never repeats a reserved request. The [runner](../../../engineering/joint/runner.py) also writes an intent before each simulator execution. Only an interrupted attempt without a recorded outcome can be repeated. Record interruptions, timing, observed token use, policy errors and execution counts.

Commit the plan and code, the registration, the first responses, the validation selections, the deployment choice, then the assessment in that order. Evidence must reconstruct the proposals, episode counts, decisions and paired comparisons without an API key or simulator. Further analyses after the assessment will be labeled exploratory.
