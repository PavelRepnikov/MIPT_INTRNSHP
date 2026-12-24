# Do the gains from autonomous search transfer?

**Yes in three searches, with most of the gain coming from one.** The final leaders solved 84 of 2,496 cases on 104 other development layouts. The best starting programs solved 20. The final leaders kept all 20 and gained 64. Search 1116 accounted for 59 of those gains. Its [generated program](results/discovery/insertions/1116-10.py.txt) completed **65/104 insertions**, compared with **6/104** for its [founder](results/discovery/insertions/1116-2.py.txt). The other 21 searches had zero successes at all three stages.

[Compare every program and layout](results/transfer/index.html) · [Frozen schedule](../../../studies/experiments/designs/transfer.json) · [Analysis plan](TRANSFER_PLAN.md) · [Run the audit](../report/README.md#transfer-to-the-other-development-layouts)

## Why run this check?

In [Step 8](MECHANISM.md#what-transferred-to-different-layouts), the best programs on the eight search layouts improved from 2/192 to 7/192. All 24 searches then tied at zero on four validation layouts. The rule advanced the earlier leader every time. The later winners never ran on the original research layouts. The score for the selected programs stays **2/96** there.

We decided on this supplementary check after learning those results. We [fixed the cases and scoring](TRANSFER_PLAN.md) in Git at `f103eeb` before testing other layouts. No fresh DeepSeek call, edit, human repair, choice of winner or change to the original evaluation was allowed. It is an exploratory check of whether the frozen programs work elsewhere. It cannot establish the value of a mutation over another independent sample at equal cost.

## All searches and all remaining development layouts

For each of 24 searches, we compared three snapshots. The **founder** led after three initial requests. The **selected** program won the original validation comparison, always the snapshot after five requests. The **final** program led the archive after ten requests. The [original ranking](../../../src/search/population.py) counts native successes first, then breaks ties by sensor evidence and proposal order. A leader can be an earlier proposal.

We took every development layout outside the search, validation, research and paired-edit panels used in Steps 7 and 8. This gave 104 layouts, from seed 16 through 127 excluding 17, 23, 42, 43 and 60–63. None was an input to these independent searches. Earlier engineering work had used these layouts. No official panels were accessed.

| Snapshot | Lift | Entry | Success | Success rate | Searches with a win | Distinct layouts solved |
|---|---:|---:|---:|---:|---:|---:|
| Best founder | 2,214 | 603 | 20 | 0.80% | 3 | 14 |
| Selected | 2,371 | 606 | 20 | 0.80% | 3 | 14 |
| Final | 2,373 | 661 | 84 | 3.37% | 3 | 72 |

Each row covers 24 × 104 assignments. A layout can be solved by more than one search. The 72 roles used 41 distinct programs. We executed each program once per layout and reused the record for every role it filled. The [program ledger](../../../studies/experiments/results/transfer/leaders.csv) shows all 72 roles. The [execution ledger](results/transfer/episodes.csv) counts each trial only once. The repeated credits in the table are dependent.

| Search | Founder → final proposal | Founder wins | Selected wins | Final wins | Retained | Gained | Lost |
|---|---|---:|---:|---:|---:|---:|---:|
| [1112](results/transfer/index.html#1112-41) | 3 → 6 | 1 | 1 | 4 | 1 | 3 | 0 |
| [1116](results/transfer/index.html#1116-16) | 2 → 10 | 6 | 6 | 65 | 6 | 59 | 0 |
| [1122](results/transfer/index.html#1122-19) | 2 → 10 | 13 | 13 | 15 | 13 | 2 | 0 |
| Other 21 | Various | 0 | 0 | 0 | 0 | 0 | 0 |

Ten searches kept their founder throughout. Fourteen switched from founder to final, of which eleven still achieved zero. Nine final leaders differed from the selected program. The selected and founder policies differ in eight searches, but the two snapshots solved exactly the same search and layout pairs. Thus both comparisons with the final leaders have the same 64 gains, 20 retained wins, no loss and 2,412 failures in common.

## Variation across searches and layouts

The final advantage was **2.56 percentage points**, computed from unrounded counts. For each comparison we resampled whole searches, keeping all 104 layouts together. Then we resampled both searches and layouts with the same layout draw for every search. All paired program identities and outcomes stayed together. The [analysis](../../../studies/report/transfer_stats.py) uses 10,000 draws and seed 20261214.

| Sensitivity analysis | Difference in percentage points |
|---|---:|
| Middle 95% resampling searches | 0.00 to +7.45 |
| Middle 95% resampling both axes | 0.00 to +8.05 |
| Range after dropping each search in turn | +0.21 to +2.68 |
| Range after dropping each layout in turn | +2.51 to +2.59 |

The smallest result comes from dropping 1116. The remaining five gains across 23 searches amount to 5/2,392. The difference is much more sensitive to the set of searches than to any single layout. The trials repeatedly use the same few winning lineages. We have little information about how often an independent search will reproduce an improvement this large.

## The first recovery in each winning search

Before this panel ran we specified the lowest numbered gained and lost layout per original winning search. None lost a layout. In the [viewer](results/transfer/index.html), choose any of the three video pairs and jump to **First change** to inspect the two programs from the same initial state. Numbers are commands at 20 Hz. Runs stop on native success or at 100 commands.

| Search and layout | First different command | Founder | Final |
|---|---:|---|---|
| 1112 on 41 | 80 | [No entry](results/transfer/clips/1112-3-41.mp4) | [Entry at 96, success at 99](results/transfer/clips/1112-6-41.mp4) |
| 1116 on 16 | 76 | [Entry at 83, timed out](results/transfer/clips/1116-2-16.mp4) | [Entry at 90, success at 98](results/transfer/clips/1116-10-16.mp4) |
| 1122 on 19 | 76 | [Entry at 88, timed out](results/transfer/clips/1122-2-19.mp4) | [Entry at 86, success at 96](results/transfer/clips/1122-10-19.mp4) |

A peg head can cross the mouth of the hole without reaching the required depth. In 20 of the 64 gains the founder had already reached entry. The remaining 44 gains included a new entry. Native success concerns the head position and can occur while the robot is still holding the peg. It provides no measurement of retention after release.

## What changed in the generated programs?

This is a **post hoc diagnosis** using the [same recorded actions and public reset frames](../../../studies/experiments/results/transfer/motion.csv). We compared the four function definitions in the restricted parser. For a single changed function, replacing just that function in the original had to reproduce the final source byte for byte. We then compared the action and physical state sequences through the first lift.

**Five of the 14 new leaders differed from the best founder only in `place`.** All three winning searches belong to this set. The five comparisons had 500 matched lifts in 520 pairs and no lift by either program in the other 20. Every one of the 500 had identical commands and physical state hashes through lift. The three winning searches accounted for 309 of those matches. All 20 retained wins involved a change in the command sequence. The two other placement-only changes scored zero throughout.

In search 1116, the founder was followed by [three successive placement edits](MECHANISM.md#how-one-success-grew-to-four) along the winning lineage. The final program attempted to refit the opening, remeasured the held object and gave separate time allowances to approach and insertion. These choices were made by the model using the supplied geometric functions. Several changed together. The panel cannot tell which was necessary or whether an intermediate program would have done equally well.

**Two searches stalled on the same layouts.** We passed the saved public reset observations through the [original detector](../../../src/evaluator/vision/peg.py). It estimated an opening on 87 layouts. On 12 more, enabling the existing square fit at reset returned an estimate. Five yielded neither. The following counts are conditional on that observation, independent of which code actually used it.

| Initial opening estimate | Layouts | Final wins in 1112 | Final wins in 1116 | Final wins in 1122 |
|---|---:|---:|---:|---:|
| Initial fit returned a target | 87 | 4 | 65 | 12 |
| Only the square fit returned a target | 12 | 0 | 0 | 3 |
| Neither returned a target | 5 | 0 | 0 | 0 |

For 1112 and 1116, the 17 missing initial targets were exactly the 17 cases where the final and founder command sequences were identical. Both final programs check for an initial target before requesting a fit in `place`. The [1122 program](results/discovery/insertions/1122-10.py.txt) already tries the square fit in `perceive`. It succeeded on 66, 81 and 103, three of the twelve additional cases. Its founder also solved those three. The model chose where to use the available tools. This comparison across distinct programs cannot isolate the effect of calling one tool.

These observations concern programs selected after an adaptive search. [The separate paired study](MECHANISM.md#did-a-grasp-edit-help-when-recommended) started with the first eligible parent in each search and requested fresh sibling edits. No such edit recovered a failed layout. The transfer gains supply evidence of autonomous discovery, while the proposed clearance flag still lacks evidence of a benefit on independent parents.

## Cost and reproducibility

The [supplemental journal](../../../studies/experiments/results/transfer/trials.tar.xz) contains all 4,264 executions, including 104 successes, 4,160 trials that reached the horizon, 424,569 commands and 428,833 state hashes. The 104 public reset observations matched without rounding differences. The run took 5,146.9 active seconds while other verification work used the same machine. Its cost is separate from the [original live studies](../../../studies/experiments/results/discovery/costs.csv). It consumed no requests or tokens.

We independently [reran all 41 programs](../../../studies/experiments/results/transfer/checks.json) from a clean checkout. All 4,264 executions matched, including every command and physical state hash. A verification process stopped partway through. We checked the completed program records on resume and reran unfinished work. The original data collection ran uninterrupted. Replay time covers completed checks only.

[Reproduce the schedule](TRANSFER_PLAN.md#reproduce-the-schedule) · [Audit and replay the recorded programs](../report/README.md#transfer-to-the-other-development-layouts) · [Inspect all numbers](../../../studies/experiments/results/transfer/summary.json)
