# Branch-restricted repair on 14 other programs

**DeepSeek fixed every observed execution error and kept every insertion. It added none.** Focused produced the same 843 insertions as the originals. Unrestricted deployment of the Open perception edits produced 844. The one difference came from an original that ran to the horizon without inserting. All 701 original controller errors became completed misses under Focused.

The [fixed edit](case/README.md) is a different experiment on a deliberately chosen program. Both studies use separate new layouts. No source from that family entered this comparison. The [population correction](CENSUS.md), [screening record](SAMPLE.md), [matched generation results](GENERATION.md) and [choices](../../../engineering/guard/deployment.json) preceded inspection of the [assessment](../../../engineering/guard/assessment.json).

## Main comparison

Fourteen parents from eight historical families shared 680 fresh randomized layouts. Each row has **9,520 assigned starts**. Identical policies for a parent shared one execution. The 47,600 assignments required 34,000 physical trials, all observed.

| Deployment | Edits adopted | Insertions | Rate | Errors | Original wins retained | Same winning motion | Errors converted |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 0 | 843 | 8.855% | 701 | 843 | 843 | 0 |
| Open | 11 | 844 | 8.866% | 122 | 843 | 842 | 0 |
| Post | 11 | 843 | 8.855% | 122 | 843 | 843 | 0 |
| Wrapped | 11 | 843 | 8.855% | 122 | 843 | 843 | 0 |
| Focused | 14 | 843 | 8.855% | 0 | 843 | 843 | 0 |

All errors here were policy exceptions. There were no timeouts, invalid actions or new faults. Every parent had both an insertion and an error. For 14 of 14, Focused met the weaker criterion of clearing every fault while keeping every win. Open, Post and Wrapped met it for 11. **No program in any arm met the stronger criterion** requiring a conversion as well.

Focused and Open both won 843 starts. Only Open won one, only Focused won zero, and both failed 8,676. The effect of Focused minus Open was **−0.0105 percentage points** (pp). This falls short of the [registered](PLAN.md#unseen-starts-and-inference) +0.50 pp material threshold of 48 additional wins. Complete follow-up makes both missing-outcome bounds equal to the estimate.

### How much information supports the estimate?

Thirteen parent differences were zero and one was −1. All 16,384 assignments in the two-sided [randomization test](INFERENCE.md) are as extreme as observed, **p = 1**. The registered algorithm cancels the 13 tied signs, leaving 2 of 2. A second implementation counts all assignments. One informative parent gives no ability to distinguish the methods with this test. The result cannot establish equivalence.

The descriptive 95% interval from 10,000 resamples of whole families crossed with common layouts is **[−0.0679, 0.0000] pp**. Resampling the observed cells cannot invent a Focused-only insertion. The interval does not measure uncertainty across fresh generations. Weighting families equally gives −0.0184 pp. Leaving out one parent gives −0.0113 to 0 pp. Leaving out one family gives −0.0147 to 0 pp. Omitting `main/202704` removes the entire observed difference.

## Which part of the method mattered?

The three component comparisons below use the same assignments. Their point estimates add to the first row. The intervals are descriptive. A constant entry means every draw had the same score.

| First minus second | Change in insertion rate, pp | Change in fault rate, pp | Comparison |
|---|---:|---:|---|
| Focused − Open | −0.011 [−0.068, 0] | −1.282 [−2.612, 0] | Entire procedure |
| Post − Open | −0.011 [−0.068, 0] | 0 constant | Apply the guard to the chosen edit |
| Wrapped − Post | 0 constant | 0 constant | Allow reselection under the guard |
| Focused − Wrapped | 0 constant | −1.282 [−2.612, 0] | Generate for the missing branch with the same guard |

**Applying the guard** prevented no loss and blocked the single gain. Post reproduced the original on all 8,148 starts with a default target and Open on all 1,372 starts without one. In 6,402 protected comparisons Post used a separate executable. The other 1,746 protected positions shared the original because no Open reply qualified. The guard changed no fault count. Open alone had already cleared 579 of 701 errors.

**Reselecting under the guard** never changed the chosen proposal. Post and Wrapped share all their runs. These data cannot tell us how useful the guard would be for selection when candidates lose known wins.

**Generating for the missing branch** cleared 122 further errors relative to Wrapped. All came from three parents for which Open retained the original. The agents made distinct proposals, so this contrast includes the randomness of the replies. Across the 714 square-only assignments, Focused and Wrapped produced identical motions. On 561 of 658 assignments with neither estimate, their motions differed. Neither rule inserted on any of those starts.

## Where did the robot have a chance to improve?

| Reset estimates | Distinct layouts | Layouts solved by any original | Original wins | Original errors | Open wins | Focused wins | Changed Focused motions vs original |
|---|---:|---:|---:|---:|---:|---:|---:|
| Default only | 489 | 251 | 648 | 0 | 648 | 648 | 0 |
| Both | 93 | 54 | 154 | 0 | 155 | 154 | 0 |
| Square only | 51 | 19 | 41 | 101 | 41 | 41 | 101 |
| Neither | 47 | 0 | 0 | 600 | 0 | 0 | 651 |

The last five columns count program and layout pairs. All 8,148 protected Focused motions matched exactly. **802 of 843 wins were protected by construction.** The other 41 were genuine tests of retention on the editable branch, spanning ten parents. The Focused revisions preserved those motions as well. A match requires the same commands, simulator state hashes and outcome.

The 701 faults spanned only 98 distinct layouts. On 25 of the 47 with neither estimate, **all 14** originals raised an exception. Across the 701 starts that originally faulted, Focused lifted a peg on 625 and met the evaluator's aperture criterion on 11. These milestones can occur before the original exception. Aperture entry is weaker than native insertion. In 363 cases the entire original action and state prefix was unchanged before the repair ran longer. In [matched-duration replays](MOTION.md), 137 of the 701 Focused repairs got closer before the original stopped.

### One extra insertion at the final command

[Watch program 21 on layout 456](videos/0021-0456.mp4), scene seed **919140246**, or [inspect the command distances](index.html?study=main&slot=21&layout=456&round=1&arm=open#examples) and [the selected reply](index.html?study=main&slot=21&layout=456&round=1&arm=open#edits). It was the only change in success. The [video index](../../../engineering/guard/videos/index.json) records the three other registered example categories as absent. Both visual estimates were present. In the [original code](videos/0021-parent.py.txt) a successful square fit overwrites the default when the default already exists. The [first Open reply](videos/0021-open.py.txt) tries the square fit only if the default is missing. In the initial observation the default height was 73.794 mm and the square height 73.591 mm. The target frames differed by about 0.203 mm vertically. These are estimates from public RGB-D.

All versions reached the aperture criterion by command 48. Open first differed from the original in command and state at step 29. It inserted at step 100. Every guarded deployment followed the original for all 100 commands and missed by 0.534 mm in depth. [Post](videos/0021-post.py.txt) uses exactly the Open proposal behind the guard, which isolates the cost of the restriction here. The data cannot establish which estimator is generally more accurate.

### How concentrated were these observations?

In a [post hoc check](../../../engineering/guard/exposure.json) we counted each layout once and grouped programs by their **entire** sequence of motions on the 680 starts. Originals 72 and 74 matched each other on every start. So did 76, 90, 93 and 114. Fourteen byte-distinct originals therefore yielded ten distinct motion profiles on this sample. The 582 counted wins from 72 and 74 came from the same 291 layouts. Focused yielded 14 distinct profiles.

Exactly 324 of the 680 layouts had at least one successful program for each method. Programs 74, 22 and 72 already solved layout 456. This count describes coverage of the collection of programs. It does not assume a robot can choose the right program in advance. No extra hypothesis test was run.

## All parents in assessment order

Round numbers identify a selected response. A dash means the original was retained. The missing column counts original wins without a default estimate. Post and Wrapped had the original insertion counts and Open's error counts throughout.

| ID | Family | Open round | Focused round | Original wins | Missing | Open wins | Focused wins | Original errors | Open errors | Focused errors |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 74 | main/202717 | 2 | 1 | 291 | 16 | 291 | 291 | 47 | 0 | 0 |
| 50 | recovery/56 | 1 | 1 | 21 | 1 | 21 | 21 | 47 | 0 | 0 |
| 122 | allocation/706304798 | 2 | 1 | 30 | 1 | 30 | 30 | 28 | 0 | 0 |
| 31 | main/202730 | 4 | 1 | 3 | 0 | 3 | 3 | 94 | 0 | 0 |
| 117 | allocation/706304798 | — | 2 | 29 | 0 | 29 | 29 | 28 | 28 | 0 |
| 22 | wrist/1328193663 | 2 | 1 | 22 | 2 | 22 | 22 | 34 | 0 | 0 |
| 21 | main/202704 | 1 | 2 | 12 | 0 | 13 | 12 | 98 | 0 | 0 |
| 93 | recovery/201 | — | 2 | 32 | 1 | 32 | 32 | 47 | 47 | 0 |
| 90 | recovery/201 | 1 | 1 | 32 | 1 | 32 | 32 | 47 | 0 | 0 |
| 68 | allocation/546583364 | 1 | 1 | 8 | 0 | 8 | 8 | 43 | 0 | 0 |
| 72 | main/202717 | 3 | 1 | 291 | 16 | 291 | 291 | 47 | 0 | 0 |
| 76 | recovery/201 | — | 1 | 32 | 1 | 32 | 32 | 47 | 47 | 0 |
| 54 | main/202717 | 1 | 1 | 8 | 1 | 8 | 8 | 47 | 0 | 0 |
| 114 | recovery/201 | 1 | 1 | 32 | 1 | 32 | 32 | 47 | 0 | 0 |

The [full estimates](../../../engineering/guard/results/summary.json) include per-parent transitions and every omission. Use the [selection curve](../../../engineering/guard/progress.csv), [sources and responses](../../../engineering/guard/results/sources.json.xz), [frames](../../../engineering/guard/results/frames.csv.xz) and [executions](../../../engineering/guard/results/test.csv.xz) with the [offline checker](REPRODUCTION.md).

## Did the same programs reproduce the result?

Yes. From a separate offline checkout we used four workers to rerun all 34,000 unseen trials, 984 screening trials and 1,088 distinct diagnostic trials. These gave **36,096 exact comparisons** against the original executions, including the 24 repeated uses of identical programs on diagnostic starts. The delivered initial observations, commands, state hashes, milestones and outcomes matched throughout.

The repeated results reproduced all 139 evaluated eligibility decisions and all 42 selections across Open, Wrapped and Focused. The other 29 candidate positions were unavailable because the reply made no change. No new request went to DeepSeek. The [comparison table](../../../engineering/guard/replication/comparisons.csv) and [summary](../../../engineering/guard/replication/summary.json) verify these executions on the same machine and layouts. This check leaves variation in newly generated proposals unresolved.
