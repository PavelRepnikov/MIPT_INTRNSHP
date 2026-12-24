# When should a robot coding agent keep editing?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Read the paper](quartets.pdf) · [Explore the experiment](index.html) · [Detailed results](RESULTS.md) · [Verify the evidence](REPRODUCTION.md)

**The earlier advantage did not replicate.** We asked DeepSeek to write executable programs for side insertion in ManiSkill. The first three programs are the founders. If any one reached placement at least twice in eight trials, the coding agent could spend seven more proposals revising code. Otherwise it wrote seven fresh programs. Four searches competed in validation. The winner had to insert the peg on unseen layouts using camera and joint measurements.

| How we assigned editing opportunities | Expected success on a new start | Founder rule minus comparison, percentage points | Nominal 95% interval |
|---|---:|---:|---:|
| Founder rule | 0.775% | — | — |
| Same number of searches chosen at random | 0.912% | −0.137 | [−0.412, +0.137] |
| Always generate fresh programs | 0.557% | +0.218 | [−0.262, +0.698] |

The primary comparison held the edit count fixed in each of **12 disjoint groups of four**. Ten tied and two favored random assignment. The smaller gain over fresh sampling came from one group. In eight groups even the best of the rule's four finalists won no assessment starts. Discovering useful programs remains the main obstacle. The [uncertainty analysis](RESULTS.md#3-what-the-uncertainty-means) explains why the narrow interval gives little assurance about future searches.

## Inspect the decisions

Open the [explorer](index.html) locally from a checkout or extracted review copy. It includes all 960 proposal slots, generated programs, changes between generations, validation outcomes and 8,256 assessment positions. All interactions work offline.

* In [group 3](index.html?group=3&position=7&slot=10#search), compare the selected program with [a fresh alternative](index.html?group=3&position=5&slot=4#search) that solved five assessment layouts. Changing which two searches received editing could change the winner.
* In [group 7](index.html?basis=secondary&group=7&position=2&slot=9#search), compare the generated placement revision with its parent. [Watch the same program succeed and fail](index.html#replays).
* See how the result changes when [grouping the same programs differently](../../../engineering/quartet/regroup.json) and what [the revisions changed physically](../../../engineering/quartet/motion/summary.json). Both are [post-result checks](FOLLOWUP.md).

## Audit the experiment

| Question | Record |
|---|---|
| What was fixed before generation? | [Protocol](PROTOCOL.md), [registration](../../../engineering/quartet/registration.json), [collection timeline and costs](NOTES.md) |
| Could the decisions use later outcomes? | [Allocation before validation](../../../engineering/quartet/allocation.json), [selection before assessment](../../../engineering/quartet/selection.json), [separate tie decisions](ties/PLAN.md) |
| How can I recompute the comparisons? | [Table definitions](TABLES.md), [data](../../../engineering/quartet/results/), [standalone checker](../../../engineering/quartet/check.py), [sensitivity to rare discoveries](calibration/README.md) |
| Did the simulator reproduce the results? | [Replay plan](REPLAY.md), [15,096 independent reruns](../../../engineering/quartet/replay/results/summary.json), [comparison with all 18,472 original executions](../../../engineering/quartet/replay/results/comparisons.csv) |
| Does the result survive a fresh installation? | [Four-worker replay](verification/README.md) of all 7,396 distinct assessment cases, [independent reader](../../../engineering/quartet/verification/verify_raw.py) and [exception analysis](verification/inspection/README.md) |
| What should change next? | [Discovery and selection diagnostics](DIAGNOSTICS.md), [audit of 1,180 complete-program requests](drafts/README.md) and [initial study proposal](NEXT.md) |

With Python 3.12, NumPy and SciPy installed, run the following from the repository root. This recalculates the study without a key, a GPU or a simulator.

```sh
python quartet/check.py
```

The [reproduction guide](REPRODUCTION.md) covers the portable audit, full journal reconstruction and independent GPU replays. The [original multi-task study](../../studies/report/results/README.md) and [camera feedback pilot](../wrist/README.md) retain their separate scores.
