# Can we use just the first image to repair a missing target?

This is a diagnostic ablation of the [opening repair](../PLAN.md). It adds one program on a subset of starts after both the [opening test](../../../../../engineering/joint/aperture/assessment.json) and the [timing test](../../pace/PLAN.md) have finished. It cannot change a choice or enter a search.

## What we have already seen

We know the outcomes on the 512 original test layouts. On the 25 where the initial program could not find the opening, the chosen rule solved 16. The visible midpoint solved 13. Both looked during pickup. In the three extra wins the first image alone gave essentially the same edge-based aim point as the chosen multi-image rule. In contrast, three other wins had no estimate from the initial image alone. We have also seen screening results for an estimator restricted to the first image.

This motivated the check. We have not run either version on the 1,024 independent timing test layouts. We specify this comparison before that test. Analyze the two panels separately. The first is exploratory.

## Exact comparison

Use the original search's [slot 5](../../../../../engineering/joint/aperture/selection.json) with trial 14. It has the same edge rule, depth threshold, square size, zero corrections, grasp, late wrist fit, push and recovery as selected slot 2. Only the image schedule for **finding the opening** changes. Slot 5 uses just the base camera at reset. Slot 2 can also retry during pickup and combine several frames. Both keep taking the same other camera measurements, including the wrist fit.

| Slot | Images before command | Compiled source SHA-256 |
|---|---|---|
| 2 | 1, 7, 17, 28, 36, 46 | `7f4ab8ceab27bfa4453b9c58cb5d011939294e836550a7b2206987aa03e8451c` |
| 5 | 1 | `e03abe2fc61095f602f1e6218c508fcafa016dcf31aabd62113e8dc069f19bf6` |

Use all eligible starts under the [original camera condition](../../../../../engineering/joint/aperture/fit.py). Eligibility requires usable measurements of the fixture and peg and no target from either original check. Identify these starts from the saved public reset frames alone. Keep the original panel order. Reuse the recorded slot 2 runs from the opening test and the unchanged parent in the timing test. Run slot 5 in the same sandbox from those resets with 100 commands. Only native insertions count. Faults are losses. Check the first 46 commands and corresponding physics states on each pair. Report any mismatch.

For each panel give counts of eligible layouts, wins, gains and losses for slot 2 relative to slot 5. Give a paired 95% percentile interval for the conditional difference using the [existing 10,000 bootstrap draws](../../../../../engineering/joint/stats.py). Report these extra executions separately. This isolates the schedule together with its associated retries and pooling. It cannot separate the effects of individual frames. There are no additional proposals, searches or model requests.
