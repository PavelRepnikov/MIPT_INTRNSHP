# How often would we deploy a useful program?

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Transfer experiment](../deployment/PLAN.md) · [Decision probabilities](../../../../engineering/wrist/deployment/plan.json) · [Calculator](../../../../engineering/wrist/plan_search.py) · [Recomputed values](../../../../engineering/wrist/planning/summary.json)

**Exploratory planning after the 128-start study.** The higher mean from the founder rule depends on rare strong programs. With four searches, both the rule and always sampling fresh have a median of **one win in 128** for the selected program. The rule puts more probability on the best program. We need new groups of independent searches to learn how often this happens again.

## Risk in a single deployment

Draw one or four of the original 40 searches without replacement and choose one program by validation, breaking ties uniformly. The founder rule invests in wrist edits when the [public observer](../../../../src/search/repair/tracking.py) sees the peg reach the target region on at least two of eight starts for one founder. A call to the placement function alone is insufficient. Otherwise it continues with fresh draws. The original random reference assigns the same 23 edits uniformly across the entire pool of 40. The number of edits in a particular group of four can differ between methods.

| Search procedure | Mean success | Chance of choosing a program with 0 wins | Median wins out of 128 |
|---|---:|---:|---:|
| One search, founder rule | 1.80% | 75.00% | 0 |
| Four, always edit | 3.56% | 69.85% | 0 |
| Four, always fresh | 2.72% | 48.34% | 1 |
| Four, original random reference | 3.19% | 60.40% | 0 |
| Four, founder rule | 5.26% | 49.11% | 1 |

Sum the [committed probabilities](../deployment/METHOD.md) of all choices with the same number of successes on the [128 layouts](../../../../engineering/wrist/deployment/results/trials.csv). A missing program has zero wins. The medians use the first win count whose cumulative mass reaches one half. Zero wins describes the recorded panel only. It cannot establish that the program would always fail.

The rule deploys the wrist program from group 17 with probability 10%. It solved 35 of 128 starts. The fresh program from group 38 has a 9.23% chance of deployment and solved 18. Together these two selections contribute 4.03 percentage points of the 5.26% mean. A typical selection performs much worse. Report both the average and the distribution in future work.

## A paired design for the next experiment

One independent unit would be **four new sets of founders**. Use both continuations from each set and retain the original branch selection rule. Within each set, share only the three initial replies between W and E. Give each branch its own eight search trials per slot, two validation checkpoints of 20 starts each and a frozen validation winner. Use the same new panels for every group. Hold all assessment starts back until the choices are committed. Score each of the eight selections on the same starts so we can average over ties and possible branch assignments exactly.

We propose two comparisons.

1. **Targeting at fixed spending within each group.** If the rule chooses `m` edits among the four searches, compare it with assigning exactly `m` edits at random to those four. Average uniformly over all such assignments, then over top-scoring ties within each assignment. When all four searches take the same branch the difference is zero. Keep these cases.
2. **Practical alternative.** Compare with four fresh continuations from the same founders. This matches the number of proposals and simulator positions. Token use can differ. Record it for both branches.

The first comparison is new. It matches the number of edits **inside every group of four**. The previously registered comparison matches it across 40. The two questions have different answers. We use the new comparison solely for planning.

For each of the 91,390 possible groups in our existing pool, compute each method's expected score on each start. The counts below compare within a group after averaging all 128 starts. Groups overlap. The signed counts describe the pool and cannot be used as independent trials in a significance test.

| Founder rule minus | Better | Tied | Worse | Mean difference in percentage points |
|---|---:|---:|---:|---:|
| Random assignment within four | 47,190 | 23,862 | 20,338 | +1.57 |
| Always fresh | 25,843 | 39,992 | 25,555 | +2.53 |
| Random within four, omitting 17 and 38 | 31,715 | 21,762 | 20,338 | +0.25 |
| Always fresh, omitting 17 and 38 | 16,704 | 31,556 | 25,555 | +0.02 |

The comparison with fresh has nearly as many wins as losses in the full pool, despite the larger mean gain. Removing groups 17 and 38 reverses that balance. A single high-scoring program does little to resolve uncertainty about the many searches that find nothing.

## What fits the earlier resource ceilings?

A group costs at most 4 × (3 + 7 + 7) = **68 model requests**. There are 80 charged proposal slots and 8 × (120 + `n`) simulator positions for `n` assessment starts. That includes all branches, empty choices and failed attempts. It excludes later diagnostics. Deploying a single chosen branch for each of the four sets would cost less than evaluating this comparison.

Use the earlier ceilings of 960 requests and 19,800 simulator positions as an illustration. For every feasible number of independent groups `b` from 1 through 14, spend the remaining positions on the largest possible common assessment panel. The table shows the modeled standard deviation of each mean contrast in percentage points. The parentheses repeat the calculation without 17 and 38.

| Groups of four | Starts | Request ceiling | Assigned positions | Rule vs random in group | Rule vs fresh |
|---:|---:|---:|---:|---:|---:|
| 10 | 127 | 680 | 19,760 | 1.127 (0.293) | 2.516 (0.499) |
| 11 | 105 | 748 | 19,800 | 1.085 (0.292) | 2.419 (0.501) |
| **12** | **86** | **816** | **19,776** | **1.053 (0.296)** | **2.340 (0.510)** |
| 13 | 70 | 884 | 19,760 | 1.028 (0.303) | 2.279 (0.525) |
| 14 | 56 | 952 | 19,712 | 1.013 (0.314) | 2.236 (0.549) |

**A pilot option is 12 groups, 48 new sets of founders and 86 assessment starts.** This uses 960 charged slots. In each of the four scenarios, divide a design's modeled standard deviation by the smallest achievable for that scenario. The worst excess across scenarios is 4.68% for this design, the lowest among the 14 options. The calculation is sensitive to which scenarios we include. The full pool favors 14 groups. Omitting both exceptional discoveries favors 10 or 11.

**This is a precision illustration.** With 12 groups the modeled spread against always fresh is 2.34 points for a historical difference of 2.53. Without the two groups it is 0.51 points for a difference of 0.02. A similar budget could still be inconclusive. Before a confirmatory experiment, specify the smallest effect of interest, a precision or power target and a separate reserve of new searches and layouts. The calculation uses existing outcomes only. We have yet to choose new seeds or register this proposed comparison.

### How the calculation works

Treat a group of four distinct founder sets as a row and a deployment layout as a column. Each element is the difference of two expected successes in percentage points. The weights include the tie rule and, for the first comparison, assignment uncertainty. All these probabilities are multiples of 1/144, since every possible product of the assignment count and a tie size divides 144.

Draw `b` rows independently with replacement from this finite distribution. Draw `n` columns independently with replacement and use the same columns across all rows. The [earlier calculation](../../../studies/report/next/README.md) decomposes the population variance into variance of row means, variance of column means and the remaining interaction. The variance of the overall mean is

$$
V_\text{groups}/b + V_\text{starts}/n + V_\text{interaction}/(bn).
$$

The row component accounts for 88% and 91% of modeled variance at 12 × 86 in the two full-pool comparisons. Without 17 and 38 the fractions fall to 51% and 48%. The model holds the generation and validation panels, programs, provider behavior and distribution of strong discoveries fixed. The same historical founder set can recur across simulated rows. A real study would require independent draws throughout. This calculation gives neither a confidence interval over new search runs nor evidence that a specific sample size has adequate power.

### Reproduce

From the repository root with the locked environment, the first command verifies the stored estimates and the second evaluates any positive number of groups and starts.

```bash
uv run --locked --offline python -m wrist.plan_search
uv run --locked --offline python -m wrist.plan_search --budget 12 86
```

The [tests](../../../../tests/test_wrist_plan_search.py) compare the decision weights with direct enumeration for all 16 possible founder choices, including ties and empty branches. They also enumerate every paired redraw of small panels and compare its standard deviation with the formula.
