# Finding the opening during pickup

[Inspect the camera rays](../index.html#opening) · [Plan](PLAN.md) · [Main study](../README.md) · [Reproduction](../REPRODUCTION.md)

Sometimes the arm picked up the peg perfectly but had nowhere to take it. The software could see the peg and the solid face of the fixture. It could not locate the opening.

**The extra opening estimator raised the challenger from 437 to 453 wins out of 512 (88.5%).** It kept every earlier win. The same repair also improved the previous controller.

## What the camera can learn while the arm is busy

The original controller looks for four edges. If that fails, it tries to infer the square from its lower edge and the measured peg width. On 576 development starts those checks supplied 496 and 39 targets, respectively. All 41 remaining starts were already known to be difficult when we designed this follow-up.

**The new code runs only if both checks failed.** The peg and fixture still need usable measurements. The arm is picking up the peg for the first 46 commands. During this time the base camera has several chances to see past the moving arm.

1. Inspect the base images available before commands 1, 7, 17, 28, 36 and 46. Retry the original checks on later images. Stop at the first valid target.
2. If every retry fails, combine the depth readings. Some camera rays stop on the fixture. Others go more than 5 mm beyond its front plane. A transition between the two can locate an edge.
3. Estimate the center using the measured peg half width plus 3 mm of clearance. If the evidence is insufficient, leave the original program in control.

![The final camera measurement on matched layouts](../plots/opening.png)

The green cross marks the target inferred from all available readings. Orange dots represent rays that passed through the front face. Gray dots represent the surface. The [viewer](../index.html#opening) shows each reading separately. The arm receives camera and joint observations throughout.

## What the search found

People designed the possible estimators. On 16 of the 41 starts, numerical search screened 24 programs. It varied when to look, how to combine observations, which geometric rule to use and how much to correct the target. Four finalists joined two fixed comparisons on the other 25 starts.

| Program | Screening | Validation |
|---|---:|---:|
| Retry the original checks only | 5/16 | 8/25 |
| Also try the center of the visible gap | 7/16 | 14/25 |
| Selected edge estimator | 13/16 | 18/25 |

[Slot 2](../../../../engineering/joint/aperture/selection.json) won the tie with slots 9 and 13 on the earlier-position rule. All three had 18 wins and used 1,692 commands on wins. The winner was one of the supplied geometric strategies, with zero adjustment to the square size or center. The study does not show that tuning offsets was necessary.

## What changed on new starts?

| Controller | Original wins | With repair | Gains | Losses | Change in percentage points, 95% interval |
|---|---:|---:|---:|---:|---|
| Challenger | 437 | 453 | 16 | 0 | +3.1 [+1.8, +4.7] |
| Earlier strong program | 404 | 419 | 15 | 0 | +2.9 [+1.6, +4.5] |

The check activated on 25 of 512 layouts. Both originals missed all 25. On the other **487 layouts**, every command, physical state and outcome matched the original for each parent. On the 25 eligible layouts, actions actually changed on 23 for the challenger and 24 for the earlier program. No change came before command 47.

When tested on the challenger, retrying the old checks solved 7/25, the visible center rule solved 13/25, and the selected estimator solved 16/25. The selected rule kept every win from both controls. It added nine wins against retries and three against the visible center, an advantage of +36 points (paired 95% interval +20 to +56) and +12 points (0 to +24) respectively. With only 25 eligible layouts, the advantage over the stronger simple rule remains uncertain.

[Watch the first gain against the visible center](../index.html?case=opening-center-gain#replays). On [layout 115](../index.html?opening=115#rayEvidence), the blue diamond marks the other program's estimate. The two estimates were 17.6 mm apart. On layouts 150 and 161 the differences were 3.3 mm and 8.4 mm. Both versions used the same first 46 commands. The goal position only begins to influence the movement on command 47.

In the 25 selected-controller replays, the original four-edge check recovered 10 targets and led to seven wins. Edge estimation supplied 13 more targets and nine wins. On two layouts neither method obtained a target. See the [camera records](rays.json).

Compared with the unmodified prior controller, the repaired challenger gained 53 and lost four, for **+9.6 points** (95% interval +6.8 to +12.3). This comparison includes the benefits of the extra perception study. That study used 1,608 additional simulations, no new model requests and no extra robot commands per attempt. Four interrupted attempts were restarted. No program faults occurred.

We selected the estimator on trial 14 and applied the exact same measurement rule to the earlier strong program. This tests reuse between two programs on a single simulated task. The [timing study](../pace/README.md) tests both repairs again on independent starts.

On **1,024 independent layouts** the repair raised trial 14 from **829 to 897** wins (+68, −0). This was +6.6 points on all starts (95% interval +5.2 to +8.2). The same rule raised the prior controller from 786 to 842 (+56, −0), a gain of +5.5 points (+4.1 to +6.9). These comparisons keep the original push timing. [Check both contrasts](../pace/results/summary.json).

## Did the extra images help?

The two changes in the repair can be separated. We took [slot 5](../../../../engineering/joint/aperture/selection.json) from the original search. It uses exactly the same edge estimator as slot 2, restricted to the base camera's first image for finding the opening. The later wrist measurement of the peg stays in place. We [specified this check](schedule/PLAN.md) after seeing the original 512 layouts and before the independent test.

| Panel | Eligible | First image only | Look during pickup | Gains | Losses | Change on eligible starts, points (95% interval) |
|---|---:|---:|---:|---:|---:|---|
| Original | 25 | 13 | 16 | 3 | 0 | +12.0 [0, +24.0] |
| Independent | 80 | 63 | 68 | 5 | 0 | +6.25 [+1.25, +12.5] |

On **all 105 pairs**, every command and physics state matched through command 46. The [additional runs](schedule/assessment.json) used 10,044 robot commands, 99.8 seconds of collection time and no additional model calls. The intervals use the same paired bootstrap as the original test. We did not combine the panels.

The two simple alternatives each gave 13 wins on the original panel. **Only ten wins were shared.** On layouts 115, 150 and 161 the first image was enough for the edge estimator, while the visible midpoint failed even with extra images. On layouts [175](../index.html?opening=175#rayEvidence), 365 and 401, the first image gave no target. A later four-edge fit worked with both rules. Combining the shape information and the later images kept all 16 wins.

On the independent panel, four of the five added wins had no target from the first image alone. Layout 724 had an estimate that did not lead to an insertion. The comparison measures the combined effect of retries and pooling. It cannot say which individual image was most useful.

## Evidence

- Read the [measurement code](../../../../engineering/joint/aperture/fit.py), [candidate trials](results/trials.csv) and [paired results](results/test.csv).
- Check the [replayed depth points](rays.json), [summary and intervals](results/summary.json) and [costs](results/cost.csv).
- Run the [repaired challenger](results/selected.py.txt) or the [repaired prior](results/incumbent.py.txt) using the [controller instructions](../REPRODUCTION.md#export-and-execute-the-chosen-controllers).
