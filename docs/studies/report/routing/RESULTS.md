# Avoiding a first-command error did not produce a new kit solution

[Plan](README.md) · [Effects by outcome](../../../../studies/report/routing/results/summary.json) · [Paired counts](results/counts.csv) · [Choices](../../../../studies/report/routing/results/choices.csv) · [Individual executions](../../../../studies/report/routing/results/episodes.csv) · [Camera check](../../../../studies/report/routing/targets/summary.csv)

On the 12 development boards without a fitted target, the 23 eligible original programs produced **276 faults in 276 assignments**. Choosing another program from the same search eliminated 274 faults. It also enabled 150 lifts and 22 alignments. No backup seated a piece on any of those assignments.

| Target at reset | Rule | Pairs | Lifts | Aligned | Native wins | Faults |
|---|---|---:|---:|---:|---:|---:|
| Missing | Keep | 276 | 0 | 0 | 0 | 276 |
| Missing | Switch or Replace | 276 | 150 | 22 | 0 | 2 |
| Fitted | Keep or Switch | 1,564 | 1,394 | 373 | 34 | 217 |
| Fitted | Replace | 1,564 | 998 | 272 | 18 | 2 |

Using the backup even when a target was available discarded 33 wins and found 17 others, with one shared win. Keeping the original when the target was available preserved all 34 original wins. A fault reduction can therefore coexist with unchanged success or with fewer successes.

## What changes over all 150 searches?

The [frame warnings](../FRAMES.md) flagged 27 selections. Of those, 23 had a replacement in the same search. Count unchanged searches as paired zeros. Only the 23 affected searches have measured absolute rates here. Reusing the same source from several jobs accounts for the difference between the paired counts and the 39 native wins from 2,400 distinct program and layout executions. The journal closed with no interruptions, 423,088 actions, 1,597 active seconds and zero model requests.

| Difference in percentage points | Native | Nominal paired 95% interval | Faults | Nominal paired 95% interval |
|---|---:|---:|---:|---:|
| Switch minus Keep | 0.000 | [−100, 100] | −2.283 | [−3.858, −0.709] |
| Replace minus Keep | −0.133 | [−0.245, −0.022] | −4.075 | [−7.612, −0.538] |
| Switch minus Replace | +0.133 | [+0.022, +0.245] | +1.792 | [−0.513, +4.096] |

Every repetition tied for native success under Switch and Keep. The full range reflects the specified constant-sample convention. It gives no evidence of equivalence. The 80 development boards lack shapes 11 and 16 and have unequal frequencies for the other 18 shapes.

## Did the image contain a usable socket?

The [post hoc check](../KIT_DIAGNOSIS.md) compares the public measurements with the private board geometry only after fitting. A [coordinate correction](../KIT_AXES.md) was necessary before comparing grid masks. All 68 returned fits agreed with the correct socket grid and had centers within 1.5 mm. Of the 12 missing fits, eight lacked an opening at the correct center in the extracted set. Four included the right grid but the matching step abstained.

Using only the base camera rescued three missing targets but lost 33 good fits. The wrist camera alone recovered none and lost 53. A plausible next experiment is to retry the base view only after the combined estimator abstains. On these images such a rule would supply 71 correct center and grid estimates instead of 68. Try it on other layouts before incorporating the idea in the search. These are measurements of the target alone. Neither a correct loose-piece pose nor a new native success follows from them.
