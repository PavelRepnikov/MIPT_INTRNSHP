# How much can the study tell us?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Decision on 14 December 2026.** Use 30 matched repetitions on each ManiSkill task, five for ToolHang, ten proposals per method and two checkpoints. Treat all inferences as **exploratory**. Effects concentrated in a few searches are hard to detect, and skew can make nominal 95% intervals much too narrow. The [planning rule](PLANNING.md) and useful gain of five percentage points were committed at `41815d5` before calculating power.

[Simulation table](../../../studies/study/planning/power.csv) · [Development measurements and costs](../../../studies/study/planning/planning.json) · [Computation](../../../studies/study/power.py) · [Study protocol](../../PROTOCOL.md#step-9-preregistration)

## What do we know about variability?

There is no direct estimate for independent, autonomous geometry-guided (C) and phase-only (B) searches on these panels. The [planning code](../../../studies/study/pilots.py) reconstructs the following development comparisons. A difference is in percentage points and each row includes ties. SD is the sample standard deviation across paired units.

| Comparison | Paired units | Zeros | Mean | SD |
|---|---:|---:|---:|---:|
| [Short numerical start](../../../studies/experiments/results/peg-short-runs.csv), C − B | 5 | 5 | 0.00 | 0.00 |
| [Forward numerical start](../../../studies/experiments/results/peg-forward-runs.csv), C − B | 5 | 0 | +67.50 | 16.77 |
| [Sibling edits](../../../studies/experiments/results/discovery/paired/parents.csv), grasp − placement | 18 | 17 | +0.69 | 2.95 |
| [Frozen peg leaders](../../../studies/experiments/results/transfer/leaders.csv), ten − five proposals | 24 | 21 | +2.56 | 11.56 |

The numerical starts share an ancestor. The sibling experiment measures one edit, aggregated here across the two flag groups for planning only. The last row compares different budgets. Its signed values include +56.73 in a single search. Pooling these samples as direct C − B trials would misstate the precision. The five-point threshold means one extra successful trial in twenty for the same evaluation budget.

[Step 7](../experiments/FEASIBILITY.md#fifth-pilot-result) gave 10 flags in 35 eligible peg decisions, concentrated in 2/12 searches. [Step 8](../experiments/MECHANISM.md) gave 25/104 across 4/24 searches. Both have a search-level incidence of 1/6. A flag can lead to proposals with equal outcomes. [Kits and ToolHang](../experiments/OBJECTS.md#results) supplied zero eligible decisions among 12 and 11 fresh mutations respectively. There is no estimate of the flag probability conditional on eligibility for these tasks.

## Are twenty validation scenes informative?

In Step 8 all 24 searches tied at zero on four validation layouts. We can check how often a different sample would have tied under the [supplementary outcomes](../experiments/TRANSFER.md). The leaders after five and ten requests differed in nine searches. In six of those, neither program succeeded. In the other three, the later program retained every earlier win and added `g` wins. Drawing `m` of the 104 development layouts uniformly without replacement, a tie has probability `choose(104 − g, m) / choose(104, m)`.

| Search | Additional wins | Tie at 4 | Tie at 20 |
|---|---:|---:|---:|
| 1112 | 3 | 88.8% | 52.3% |
| 1116 | 59 | 3.2% | less than 0.000001% |
| 1122 | 2 | 92.4% | 65.1% |

Twenty layouts should expose a large improvement on this distribution. Small changes remain difficult to distinguish. We therefore change the draft tie rule to prefer the later available checkpoint. This gives both evolution and independent sampling the full budget when validation is silent. It can also retain a regression. The calculation uses development data, and no score in Step 8 changes.

## How often could we detect the useful gain?

![Probability of detecting a positive five-point gain with nine or thirty matched repetitions](planning/sensitivity.svg)

We used 20,000 simulated studies per cell, with independent repetitions and tasks. A divergence is a search-level opportunity for the two methods to have different scores. On a divergent task, draw the magnitude in points from a binomial with 100 trials and probability `m`. Assign one sign to the whole difference. Otherwise the task difference is zero. For task probabilities `qP` and `qK` and desired average effect `d` in points, take the positive sign with probability `(1 + d / (50 m (qP + qK))) / 2`. Average the two task differences within each repetition. This model varies the frequency, size and direction of changes. It assumes conditional net gains or losses, and supplies no estimate of how many individual scenes switch in both directions.

The table reports the probability that the lower endpoint of the two-sided paired interval is above zero for a true five-point gain. The last columns measure two-sided false rejections under a symmetric zero effect and coverage at five points, both with 30 repetitions.

| Scenario | qP | qK | m | Detect at 9 | Detect at 30 | Null rejection | Coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| Variable outcomes | 1/3 | 1/6 | 50% | 10.7% | 33.1% | 5.1% | 95.0% |
| Rare peg gains | 1/6 | 0 | 60% | 4.8% | 75.7% | 5.0% | 91.5% |
| Moderate changes | 1/2 | 1/4 | 20% | 38.4% | 91.1% | 5.1% | 95.1% |
| Frequent changes | 4/5 | 4/5 | 10% | 63.2% | 99.2% | 5.1% | 94.5% |

In the rare peg case, every divergence helps at the five-point target. Detection still falls short of 80%. In the variable case even 60 repetitions reach only 59.2%. [All 60 cells](../../../studies/study/planning/power.csv) include gains of 0, 2.5 and 5 points, plus sensitivity at 60 and 120 repetitions outside the budget. The maximum Monte Carlo standard error of a proportion over 20,000 studies is 0.36 percentage points. For a separate percentile bootstrap check, we used 2,000 studies per cell with 2,000 resamples each. Its maximum simulation standard error across studies is 1.12 points. All simulations use NumPy's default generator with seed components `2026121410`, the repetition count and the scenario index, adding `1` for bootstrap draws.

### Failure cases

- **No divergence.** An all-zero experiment provides no estimate of between-search variability. Use the full feasible range as the paired interval and report the degenerate empirical bootstrap. Count no rejection.
- **Skew under a true null.** Give half the peg searches a change, with a 10% chance of a gain averaging 60 points and a 90% chance of a loss averaging 60/9 points. Magnitudes use the same binomial construction. Kits ties. With 30 repetitions the paired procedure excludes zero 21.25% of the time, mostly on the negative side. The bootstrap also misses its target, covering 78.45%.
- **Observed concentration.** Resample the 24 ten-minus-five differences above as the peg distribution, setting kits to zero. At 30 repetitions the paired interval covers the resulting mean of +1.28 points 74.0% of the time. The bootstrap covers 73.2%. A new study may easily miss an unusual winning lineage.

We use the [paired mean calculation](https://www.itl.nist.gov/div898/handbook/prc/section3/prc311.htm) descriptively. To show how much depends on the distributional assumptions, we also give a conservative bound from [Hoeffding's inequality, Theorem 2.2](https://people.eecs.berkeley.edu/~bartlett/courses/281b-sp08/13.pdf#page=2) for independent differences between −100 and +100. The half-width is `200 × sqrt(log(40) / (2n))` points, clipped at the feasible endpoints. At 30 repetitions this is about 49.6 points. None of these methods removes dependence due to changes in the provider over time.

## Compute and depth

The [upper draft budget](../../PROTOCOL.md#budget-scenarios) permits 72,000 assignments and 6,000 attributed proposals. We reserved five ToolHang groups and fit the maximum equal count of primary task groups. Five methods share three founders. Count each shared request against every participating method and bill it once. Each remaining slot can require a separate request. Every program is evaluated independently across methods.

| Per method | Repetitions per primary task | Searches | Attributed slots | Maximum calls | Assigned episodes | Serial estimate |
|---|---:|---:|---:|---:|---:|---:|
| 10 slots, validate twice | 30 | 325 | 3,250 | 2,470 | 71,500 | 50.85 h |
| 50 slots, validate five times | 9 | 115 | 5,750 | 5,474 | 69,000 | 78.51 h |

We prefer more independent starting populations given the concentration of observed gains. The short design also preserves the peg calibration procedure. Ten slots may leave too few chances to solve multi-stage tasks. The simulations hold the effect distribution fixed to compare precision. They cannot say whether longer searches would discover better programs.

The [timing calculation](../../../studies/study/pilots.py) reads saved request latencies, search times and scoring records from the [Step 8 cohort](../../../studies/experiments/results/discovery/peg-mechanism.tar.xz) and [object pilots](../../../studies/experiments/results/discovery/object-discovery.tar.xz). The search estimate subtracts generation time and divides remaining search time by executed episodes. For scoring use the larger of measured scoring time and [random pilot time](../../../benchmarks/pilot.json) per episode. Scale to all assigned episodes and the maximum request count. Recorded times per request were 5.93, 4.64 and 5.29 seconds for pegs, kits and ToolHang. The projection omits redos for verification, plots, videos, downtime and the cost of checking large journals. It is a planning estimate on one GPU, with no monetary prediction.

Recompute the evidence locally without opening an environment or contacting a model.

```bash
uv run --locked python -m study.power
```
