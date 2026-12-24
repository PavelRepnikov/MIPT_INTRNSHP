# When should a search reconsider the grip?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

## Motivation and scope

The [six-proposal comparison](NUMERIC.md#paired-results) showed that random redirection outperformed the strict clearance rule on average. In particular, random search sometimes corrected the depth first and then changed grip on a parent that already solved some layouts. The [single-edit comparison](EDITS.md) suggests a different pattern on the two unchanged starts. The predicted first choice beats either fixed edit permission on average. We saw the original 271 complete single-edit trials before proposing this iteration. Its separate verification was still underway when we committed the plan.

This experiment tests a revision motivated by those observations. It uses the two previously engineered starts, the same controller family, and a new development scoring panel. There are no independent language model proposals. This is exploratory engineering and leaves the four planned autonomous conditions unchanged.

## Registered revision

Use the usual earliest repeated failure rule. Preserve its permission whenever the selected phase is not placement. On an eligible placement decision use the following three methods.

- **Clearance** switches to grasp only on a strict majority of at least two votes for robust blockage with a reachable alternative.
- **Random** switches with probability 0.5 independently of diagnosis.
- **Adaptive** applies clearance if the selected parent solved **zero** search layouts. If that parent has **at least one** native success, use the same random decision as the random control for that seed and proposal slot. This depends on the selected parent, so revisiting an unsuccessful ancestor returns to clearance. Retries reuse their original permission.

The hypothesis is that the rule can choose a useful first repair while allowing later grip changes after a partial solution. A solved layout does not establish that a grip is good for every other layout. Random redirection could still win if early votes are unreliable or diverse early paths help.

## Budget and comparison

- Freeze both configurations, seeds **901–908**, implementation and analysis before running either start. Use the same deterministic edit menu, independent proposal and parent random streams, six proposals, five archive entries, and three validation checkpoints as the [previous experiment](NUMERIC.md). Draw no language model replies.
- Reuse the eight search layouts 0, 1, 2, 3, 17, 23, 42, 43 and validation layouts 36–39. Score each selected program on layouts **16, 18, 19, 20, 21, 22, 40, 41**, separate from the previous numerical scoring and single-edit panels. Use neither the previous scoring records nor the new scoring panel for proposal feedback. Preserve the final test split.
- Run 2 starts × 3 methods × 8 seeds × (48 search + 12 validation + 8 research) = **3,264 development episodes**. Each run has the same search and diagnostic budget. Record actual costs, interventions and failures. Include all seeds and keep the original random stream. No between-start changes or early stopping based on scores.
- The primary comparison is **adaptive minus random** in research success. The secondary comparison is adaptive minus clearance. Give both starts equal weight within each seed. Report paired wins, ties, losses and descriptive 95% bootstrap intervals over eight complete seeds. Include normalized best validation area, the first edit per seed and how often the adaptive rule used a coin after partial success. Identify repeated controllers and identical trajectories where applicable.
- These starts and the hypothesis were chosen using development results. No result here establishes efficacy of the rule on independently generated programs or in the other tasks. A loss, tie or interval that crosses zero must remain visible.

## Paired results

**The revision tied random redirection.** Both solved 97 of 128 research assignments, compared with 102 for clearance. The adaptive rule selected programs with higher validation success than either control. Its advantage on those four layouts did not transfer to the eight research layouts. The method remains an exploratory variant. These results do not justify promoting it over the original rule.

We committed the [analysis plan](#budget-and-comparison) at `a688d55`, code and designs at `4668ac0` and [interruption protocol](#technical-interruption-before-any-scoring) at `b810462`. The [paired analysis](../../../studies/experiments/results/peg-adaptive-paired.json) uses the complete forward verification and the short run. The same scores result if we substitute the budget-constrained original forward run.

| Start | Method | Research successes | Validation success | Normalized validation area |
|---|---|---:|---:|---:|
| Forward | Random | 45/64 | 53.13% | 0.250 |
| Forward | Clearance | 46/64 | 56.25% | 0.375 |
| Forward | Adaptive | 45/64 | 62.50% | 0.391 |
| Short | Random | 52/64 | 43.75% | 0.201 |
| Short | Clearance | 56/64 | 25.00% | 0.167 |
| Short | Adaptive | 52/64 | 50.00% | 0.229 |

| Adaptive minus control | Research difference | 95% interval | Paired seeds won / tied / lost | Change in normalized area |
|---|---:|---:|---:|---:|
| Random, both starts | 0.00 pp | [−3.91, +3.13] | 2 / 5 / 1 | +0.085 |
| Clearance, both starts | −3.91 pp | [−7.03, −0.78] | 0 / 4 / 4 | +0.039 |
| Random, forward | 0.00 pp | [−4.69, +4.69] | 1 / 6 / 1 | +0.141 |
| Clearance, forward | −1.56 pp | [−4.69, 0.00] | 0 / 7 / 1 | +0.016 |
| Random, short | 0.00 pp | [−4.69, +4.69] | 1 / 6 / 1 | +0.029 |
| Clearance, short | −6.25 pp | [−10.94, −1.56] | 0 / 4 / 4 | +0.063 |

All intervals resample complete search seeds 10,000 times and hold the layouts fixed. Both starts have equal weight within a seed. In the table below each score counts insertions out of eight. Each first random choice is shared across starts. Both adaptive and clearance always chose grasp first from the forward start and placement first from the short start.

| Seed | Random first edit | Forward random | Forward clearance | Forward adaptive | Short random | Short clearance | Short adaptive |
|---:|---|---:|---:|---:|---:|---:|---:|
| 901 | Grasp | 6 | 6 | 6 | 6 | 7 | 6 |
| 902 | Placement | 6 | 6 | 6 | 7 | 7 | 7 |
| 903 | Grasp | 6 | 6 | 6 | 6 | 7 | 7 |
| 904 | Grasp | 2 | 2 | 2 | 7 | 7 | 7 |
| 905 | Placement | 6 | 6 | 6 | 7 | 7 | 7 |
| 906 | Placement | 7 | 7 | 6 | 7 | 7 | 6 |
| 907 | Placement | 6 | 6 | 6 | 6 | 7 | 6 |
| 908 | Placement | 6 | 7 | 7 | 6 | 7 | 6 |

**What changed inside the searches?** Adaptive used a coin after partial success on 23 of 39 eligible forward decisions and 25 of 40 short decisions. It chose grasp on 10 and 11 of those draws respectively. Including the clearance decisions, adaptive changed grip on 26 of 39 eligible forward edits and 11 of 40 short edits. Strict clearance changed grip on 17 of 39 and 0 of 40. Random did so on 19 of 39 and 20 of 40.

The adaptive and random conditions generated the same proposal in 25 of 48 matched forward slots and 27 of 48 short slots. Three full search paths coincided, forward seeds 903 and 904 and short seed 908. Across all methods the 48 selections yielded 16 distinct controllers. The 2,304 search trials covered 480 distinct program and layout pairs. Of 960 scoring trials, 208 pairs were distinct, 128 in research and 80 in validation. Repeated pairs agreed on commands and outcomes. All 88 unsuccessful research trials reached the time limit.

### Sensitivity to the layout

We examined layout differences after scoring. Each cell below counts successes across 16 assignments, eight seeds and two starts.

| Method | 16 | 18 | 19 | 20 | 21 | 22 | 40 | 41 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Random | 7 | 14 | 15 | 0 | 15 | 16 | 15 | 15 |
| Clearance | 10 | 16 | 15 | 0 | 15 | 16 | 15 | 15 |
| Adaptive | 5 | 16 | 15 | 0 | 15 | 16 | 15 | 15 |

**One layout accounts for all five losses against clearance.** On layout 16 the adaptive selections lost one insertion from the forward start and four from the short start. In all five cases, adaptive preferred a program scoring 3/4 on validation over the clearance selection scoring 1/4. The other seven layouts gave identical outcomes for every matched adaptive and clearance pair. This concentration is invisible in an interval over seeds alone. Comparing percentages across the two studies also mixes changes in seeds and scoring layouts.

The [layout sensitivity check](../report/README.md#sensitivity-to-layout-choice) also explains the tie with random. Adaptive trailed random by 12.5 percentage points on layout 16 and led by 12.5 on layout 18. Their mean differences on each of the other six layouts were zero. Across the eight panels formed by dropping one layout, the adaptive difference ranged from −1.79 to +1.79 points.

Layout 20 defeated every selected controller. All 16 distinct programs lifted the peg, but none reached the opening. The initial RGB-D observation produced a fixture face estimate without an opening center. This finding motivated a separate [measurement after pickup](REOBSERVATION.md) and a [lower-edge estimate at reset](SQUARE.md#matched-results).

### Records and costs

| Start | Records |
|---|---|
| Forward | [Search trials](../../../studies/experiments/results/peg-adaptive-forward-search.csv) · [Lineages](../../../studies/experiments/results/peg-adaptive-forward-lineage.csv) · [Decisions](../../../studies/experiments/results/peg-adaptive-forward-decisions.csv) · [Checkpoints](../../../studies/experiments/results/peg-adaptive-forward-checkpoints.csv) · [Scoring](../../../studies/experiments/results/peg-adaptive-forward-panels.csv) · [Runs](../../../studies/experiments/results/peg-adaptive-forward-runs.csv) |
| Short | [Search trials](../../../studies/experiments/results/peg-adaptive-short-search.csv) · [Lineages](../../../studies/experiments/results/peg-adaptive-short-lineage.csv) · [Decisions](../../../studies/experiments/results/peg-adaptive-short-decisions.csv) · [Checkpoints](../../../studies/experiments/results/peg-adaptive-short-checkpoints.csv) · [Scoring](../../../studies/experiments/results/peg-adaptive-short-panels.csv) · [Runs](../../../studies/experiments/results/peg-adaptive-short-runs.csv) |

The two complete runs used **3,264 episodes, 318,717 commands and 4,976 alternative IK solves** in 3,862.61 active seconds. Diagnostics took 287.87 seconds. The [additional original run](#original-forward-record) brings the total for this comparison and its verification to 4,896 charged slots, 4,895 complete episodes and 477,965 recorded commands. No new model requests were made. See the [interactive dashboard](results/development.html) or the [offline verifier](../report/README.md#verify-the-numbers-without-simulation).

![Forward start validation, search and research results](figures/peg-adaptive-forward.svg)

![Short start validation, search and research results](figures/peg-adaptive-short.svg)

## Reproduction

Use a fresh output directory for each run. Both experiments require the local simulator and no API key. Finish both before interpreting the paired results.

```bash
export OPENBLAS_NUM_THREADS=1
for start in forward short
do
  uv run --locked python -m experiments plan "experiments/configs/peg-adaptive-$start.json"
  uv run --locked python -m experiments run "experiments/configs/peg-adaptive-$start.json"
  uv run --locked python -m experiments verify "runs/experiments/peg-adaptive-$start" --audit
done
uv run --locked python -m experiments paired \
  runs/experiments/peg-adaptive-forward runs/experiments/peg-adaptive-short \
  --method adaptive
```

## Technical interruption before any scoring

The first process for the forward start exited with status 143. The [attempt record](../../../studies/experiments/results/peg-adaptive-interruption.json) captures the job, policy and original evidence digest. It contains 887 completed search trials and an attempt marker for the 888th. The process stopped in adaptive seed 907, slot 3, scene 43. No validation or research episode had begun. A copy of the interrupted journals was retained before resuming.

We will preserve that charge and finish the original run under the manager's interruption rule. A partial candidate cannot enter the archive. We will not fill its missing observation from a matching execution. The original run will remain visible and will not be pooled as an extra repetition.

The paired estimator requires a complete ledger. Before observing any scores, we specify one technical verification of the **entire forward configuration**, at an additional cost of 1,632 local slots. Run the same code, configurations and seeds. Use the complete forward run and the planned short run for the fully observed comparison. Also report the original budget-constrained result and compare it with the verification for every job. Check all available actions before the interruption and investigate any later divergence outside the affected job. No independent samples are gained. The short configuration and all decision rules stay unchanged.

### Original forward record

The [original searches](../../../studies/experiments/results/interrupted/peg-adaptive-forward-search.csv) retain the seven measured scenes and one blank observation from the interrupted proposal. Its status excludes all eight from archive selection. All 24 jobs finished scoring. The run used **1,632 assigned episodes, 1,631 complete observations, 159,248 recorded actions and 4,238 recorded alternative IK calls**. The first attempt took about 1,077.47 seconds to its last marker. The continuation took 833.09 active seconds. The estimated total of 1,910.56 seconds excludes the pause and any unmeasured time after the last marker.

The original [runs](../../../studies/experiments/results/interrupted/peg-adaptive-forward-runs.csv), [lineages](../../../studies/experiments/results/interrupted/peg-adaptive-forward-lineage.csv), [decisions](../../../studies/experiments/results/interrupted/peg-adaptive-forward-decisions.csv), [checkpoints](../../../studies/experiments/results/interrupted/peg-adaptive-forward-checkpoints.csv) and [scoring panels](../../../studies/experiments/results/interrupted/peg-adaptive-forward-panels.csv) are stored separately. The [offline checks](../../../studies/report/verify.py) reconstruct the selections from these tables and check the incident against the recorded slot order and action count.

### Technical comparison

The [recovery audit](../../../studies/experiments/results/peg-adaptive-recovery.json) compared the resumed run with a complete forward execution. All 887 episodes preceding the stop matched, covering 86,770 actions and 87,657 physical state hashes. The verification reached the same policy for the interrupted assignment. There was no imputation.

Excluding proposal three in adaptive seed 907 changed the parent chosen for proposals four and five. Proposal four still produced the same program. Proposal five produced a different one, changing eight search trajectories. All **1,623 other recorded episodes** matched in the two runs, including their 158,448 actions, 160,071 physical state hashes and controller inputs. Twelve raw reset captures differed in rounding on two RGB channels each, within the [reset rule](../../../src/search/resets.py). In all 24 jobs, the selected checkpoint, controller, validation rate, normalized area and research rate were identical. The budget-constrained comparison therefore has the same selected-program scores as the complete comparison.

[Recompute the selections offline](../report/README.md#verify-the-numbers-without-simulation) from both sets of tables. The command `uv run --locked python -m report.repeat` additionally checks the full local journals, including the snapshot taken before resuming the interrupted run. It requires the original machine's `runs/interrupted/attempt-907`, `runs/interrupted/peg-adaptive-forward` and `runs/experiments/peg-adaptive-forward` directories.
