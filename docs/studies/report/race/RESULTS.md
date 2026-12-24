# Which generated programs did validation miss?

[Inspect the decisions](index.html) · [Frozen comparison](README.md) · [Assessment scores](results/summary.json) · [Further starts](../portability/RESULTS.md)

**At the same validation cost, a wider screen found 21 more successes in 4,800 paired assessments. Two searches supplied 17 of those gains.** On these layouts, 66 of 120 searches had no successful program for any rule to find. Both conclusions matter for improving the coding agent.

This is a post hoc experiment on all 120 phase-only (B) and fresh-sampling (E) archives from the primary tasks. We kept each archive separate. We fixed the design after the main study and the [leader comparison](../ranking/README.md), before any of the trials here. The original validation and test scores never enter these decisions. No original score changes.

## How much choice did the agent have?

We evaluated all 1,000 eligible proposals, including rejected parents and programs excluded by an archive tie. The 855 distinct task and source pairs required [34,200 executions](results/trials.csv), 4,863,268 commands and 4.27 active hours. No assignment was lost. Each program ran on 40 development starts. Each half had one kit board per shape. Of the 40 board identities, 39 came from the earlier development range. All resets were fresh.

“Any” counts searches with at least one successful program on this panel. “Eight” requires a single program solving at least eight starts, a descriptive 20% marker. The remaining columns count assessment wins over both screening directions. Each row for a single task and method has 30 searches and 1,200 assessments per rule.

| Task and method | Evaluated proposals | Any | Eight | Two | Race | All | Maximum |
|---|---:|---:|---:|---:|---:|---:|---:|
| Peg B | 260 | 4 | 4 | 54 | 63 | 63 | 63 |
| Peg E | 242 | 5 | 0 | 6 | 10 | 12 | 12 |
| Kits B | 263 | 20 | 0 | 22 | 21 | 25 | 49 |
| Kits E | 235 | 25 | 1 | 31 | 40 | 56 | 68 |
| **Both tasks** | **1,000** | **54** | **5** | **113** | **134** | **156** | **192** |

The best program in any archive solved 19 of 40. Among the 54 positive archives, 23 had a best score of just one. **Peg needs more independent discoveries.** Every positive B archive on peg contained a strong program. **Kits also needs better discrimination.** Many more searches produced at least one win, yet the best candidate rarely repeated that success. See the [per-program scores](results/programs.csv) and [archive totals](results/archives.csv).

## Same budget, wider screen

Screen on half X and assess on Y, then reverse roles. Two gives each checkpoint leader 20 screening layouts. Race gives every program four and splits the remainder between the leading two. With ten candidates this leaves no second round. All spends 20 on every program. Maximum picks one program after seeing the entire assessment half. It describes optimistic headroom and cannot be deployed.

| Rule | Screening positions | Assessment rate | Changed choices out of 240 | Gains / losses | Difference from Two in points | Nominal paired 95% interval | Better / tied / worse repetitions |
|---|---:|---:|---:|---:|---:|---:|---:|
| Two | 9,600 | 2.35% | 0 | 0 / 0 | — | — | — |
| Race | 9,600 | 2.79% | 21 | 30 / 9 | +0.44 | −0.12 to +0.99 | 7 / 20 / 3 |
| All | 40,000 | 3.25% | 43 | 53 / 10 | +0.90 | +0.29 to +1.50 | 11 / 17 / 2 |
| Maximum | Hindsight | 4.00% | 52 | 88 / 9 | +1.65 | +1.06 to +2.23 | 24 / 6 / 0 |

Costs count logical screening positions. The [choices table](results/choices.csv) records the exact allocation to each program. The experiment reuses each execution across rules and roles. Average the two directions, tasks and methods within 30 matched repetitions. The interval for Race includes both losses and gains. Its effect ranges from +0.26 to +0.52 points when dropping one repetition at a time. All costs 4.17 times as much as Two. Its effect is for more evaluation as well as a wider pool.

### Where a decision mattered

* [Peg B, repetition 24](index.html?task=PegInsertionSide-v1&method=phase&run=24&screen=X&rule=race&orders=1). Slot 9 revised only placement in slot 7. Both solved three search layouts out of eight. Two chose slot 7 in both directions. Race and All recovered slot 9 in both. On the two assessment halves this gave **16 wins against seven**. Slot 9 would win 72% of possible Race orders on X and 79% on Y.
* [Kits E, repetition 22](index.html?task=ProceduralKits-v1&method=fresh&run=22&screen=X&rule=race&orders=1). Slot 6 beat the checkpoint winner in slot 5 by **ten to two**. These are two independently sampled programs. The advantage of wider validation is available to the baseline too.
* [Kits B, repetition 13](index.html?task=ProceduralKits-v1&method=phase&run=13&screen=Y&rule=race&orders=1). The first four layouts of Y led Race to slot 7. It won once on X against four for the original slot 1. This ten-program archive used up the entire screening budget in the first round. Only 11.6% of orders on Y choose slot 7.

## Does the order of the layouts account for the difference?

We specified the [order sensitivity check](ORDER.md) after seeing the three examples above. For each decision we counted all 4,845 possible first sets of four, then used the paired scores of the finalists to count every remaining admissible screen. The exact mean is a weighted average over [selection probabilities](orders/decisions.csv). It holds every assessment outcome fixed.

| Archives | Choices that can vary | Original Race minus Two | Exact mean across orders |
|---|---:|---:|---:|
| Same checkpoint leader twice | 24 / 128 | +0.391 | +0.317 |
| Different checkpoint leaders | 37 / 112 | +0.491 | +0.516 |
| Peg B | 2 / 60 | +0.750 | +0.563 |
| Peg E | 4 / 60 | +0.333 | +0.233 |
| Kits B | 27 / 60 | −0.083 | +0.037 |
| Kits E | 28 / 60 | +0.750 | +0.807 |
| **All** | **61 / 240** | **+0.438** | **+0.410** |

In [10,000 shared reshuffles](orders/summary.json), Race gained in 9,984, tied in nine and lost in seven. The mean was +0.407 points, median +0.417 and central 95% +0.146 to +0.688. This is variation in the order of the **same starts**. It cannot narrow the uncertainty over future searches. The direction of the small kit B change is sensitive even to this modest perturbation.

We then [fixed all 720 feasible choices](../../../../studies/report/portability/plan.json), including ties and both screening directions, to test transfer to [new development starts](../portability/RESULTS.md). That check uses the original order throughout. The next search experiment should measure both the number of archives with a useful program and how often the validation rule identifies it.

[Offline verification and reconstruction](../REPRODUCTION.md#does-validation-miss-stronger-programs) · [Journal index](../../../../studies/report/race/evidence/development.json) · [Public camera checks](../../../../studies/report/race/targets/summary.csv)
