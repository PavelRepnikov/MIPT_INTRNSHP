# Do wider validation choices work on new starts?

[Inspect the decisions](../race/index.html?transfer=1#transfer) · [Frozen design](README.md) · [All 720 choices](results/decisions.csv) · [Paired estimates](../../../../studies/report/portability/results/summary.json) · [Verification](../REPRODUCTION.md#do-the-choices-transfer-to-fresh-starts)

**The gain transferred, but two searches supplied 148 of 199 net additional wins.** At the same screening cost, testing more programs raised native success from 2.02% to 2.44% on further development starts. The difference was +0.415 percentage points with a nominal paired 95% interval of −0.041 to +0.870. Omitting both complete matched repetitions reduced it to +0.114 points. The existing programs leave limited room for improvement through selection alone.

## A second assessment of the same choices

We designed this experiment after seeing the [first comparison](../race/RESULTS.md) and its [sensitivity to order](../race/ORDER.md). Before any of these trials, we committed the [programs, reset IDs and board split](../../../../studies/report/portability/plan.json) in `d18443d`. All 120 original phase and fresh searches contributed equally, including those without a successful proposal. For each search and each direction of screening, we kept the original choice of each of three rules.

* **Two** spends 20 screening assignments on each of the checkpoint leaders.
* **Race** spends four on each available program and splits any remaining assignments between two finalists.
* **All** spends 20 on every available program. It uses 4.17 times the total screening budget of either alternative.

The previous hindsight maximum cannot select a program before seeing the outcomes. We excluded it. Each frozen selection faced 200 further starts. There were two directions per search, giving 400 scored positions even when both directions picked the same program. All rules used the same saved outcome of any given program on any given layout. The [28,600 physical trials](../../../../studies/report/portability/results/trials.csv) covered 52 peg and 91 kit programs. They produced 792 successes in 4,383,725 commands over 4.16 active hours. No assignment was lost. There were no model requests, changes to search or new decisions based on these results.

## How much did the choices matter?

| Rule | Earlier screening positions | Wins / 48,000 | Rate | Gains / losses vs Two | Difference in points | Paired 95% interval | Better / tied / worse |
|---|---:|---:|---:|---:|---:|---:|---:|
| Two | 9,600 | 970 | 2.02% | — | — | — | — |
| Race | 9,600 | 1,169 | 2.44% | 261 / 62 | +0.415 | −0.041 to +0.870 | 10 / 17 / 3 |
| All | 40,000 | 1,307 | 2.72% | 439 / 102 | +0.702 | +0.197 to +1.207 | 16 / 11 / 3 |

The last column counts 30 matched repetitions after averaging both tasks, methods and screening directions. The original 40-start comparison gave Race +0.438 points. The similar estimate here describes new layouts for the same selected programs. The searches and the evidence used to select them are shared across assessments.

| Programs or panel | Positions per rule | Two wins | Race wins | All wins | Race minus Two in points | All minus Two in points |
|---|---:|---:|---:|---:|---:|---:|
| Peg B | 12,000 | 454 | 542 | 542 | +0.733 | +0.733 |
| Peg E | 12,000 | 72 | 94 | 104 | +0.183 | +0.267 |
| Kits B | 12,000 | 187 | 197 | 214 | +0.083 | +0.225 |
| Kits E | 12,000 | 257 | 336 | 447 | +0.658 | +1.583 |
| Kits on new boards only | 12,000 | 209 | 272 | 364 | +0.525 | +1.292 |
| Kits on comparison boards | 12,000 | 235 | 261 | 297 | +0.217 | +0.517 |
| Both tasks without repetitions 22 and 24 | 44,800 | 882 | 933 | 1,071 | +0.114 | +0.422 |

The last three rows are subsets. The first kit half has 20 previously unused board identities. The comparison half has 18 previously used development boards and two more unused ones, because shapes 11 and 16 lacked another familiar board. In each half we used one board per shape with five independent resets. Both halves had new loose-piece starts. Board properties also differ, so a difference between the two gains cannot be attributed to familiarity alone. There remain 251 unused boards, at least seven per shape.

### Where did the gain come from?

* [Peg B, repetition 24](../race/index.html?run=24&transfer=1#transfer). In both directions, the wider screen replaced slot 7 with its placement revision in slot 9. On the 200 starts the revision won 74 times and the original won 30. The same 44 extra wins count in each direction.
* [Kits E, repetition 22](../race/index.html?task=ProceduralKits-v1&method=fresh&run=22&orders=1&rule=race&screen=X&transfer=1#transfer). Slot 6 solved 37 starts against seven for slot 5. Each direction gained 34 and lost four. This contributes 60 net wins.
* [Kits B, repetition 13](../race/index.html?task=ProceduralKits-v1&method=phase&run=13&rule=race&screen=Y&transfer=1#transfer). The Y screen selected slot 7 with 12 wins on the new starts. Two retained slot 1 with 21. Across both directions Race lost nine net wins. This is the largest observed loss among the [120 searches](../../../../studies/report/portability/results/jobs.csv).

We specified the first two cases and the omission of both repetitions in advance of the new starts. The negative example was chosen afterward. Omitting one whole repetition at a time leaves the overall Race difference between +0.239 and +0.448 points. Omitting 22 and 24 together leaves 51 net wins, with a paired interval of −0.027 to +0.255 points. No missing outcomes affect these comparisons.

### Why the uncertainty estimates differ

The nominal paired interval treats searches as the source of variability and fixes the panel. As a sensitivity check, we also resampled whole repetition indices, peg layouts and kit shapes 10,000 times, preserving all ten kit starts for each sampled shape. The central 95% of these draws spanned +0.046 to +0.960 points for Race and +0.235 to +1.340 for All. The empirical draws reuse the same small set of influential searches. Their lower endpoint for Race is positive while the nominal paired interval includes zero. Neither calculation models drawing new programs and repeating the screen from scratch.

### Does selection favor autonomous editing?

B minus E averaged +1.300 points with Two and +1.288 with Race, a change of −0.013 points with interval −0.976 to +0.951. With All the advantage fell to +0.854 points, a change of −0.446 with interval −1.512 to +0.620. The expensive rule particularly helped fresh kit proposals. We found little evidence that the equally priced wider screen favors one method overall.

**For the next study**, use the same validation rule in every arm. Test the screen separately from changing the feedback to the agent. We also [tested an allocation decision](../branch/RESULTS.md) using the common founders and these same trials. The evidence here can establish how well a specific program transferred. Testing how often another search would generate one requires new independent searches.

[Development journal index](../../../../studies/report/portability/evidence/development.json) · [Scores by search](../../../../studies/report/portability/results/jobs.csv) · [What to try next](../IMPROVEMENTS.md)
