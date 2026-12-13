# When should a search reconsider the grip?

## Motivation and scope

The [six-proposal comparison](NUMERIC.md#paired-results) showed that random redirection outperformed the strict clearance rule on average. In particular, random search sometimes corrected the depth first and then changed grip on a parent that already solved some layouts. The [single-edit comparison](EDITS.md) suggests a different pattern on the two unchanged starts. The predicted first choice beats either fixed edit permission on average. We saw the original 271 complete single-edit trials before proposing this next iteration. Its separate verification is in progress.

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

The first process for the forward start exited with status 143. The [attempt record](results/peg-adaptive-interruption.json) captures the job, policy and original evidence digest. It contains 887 completed search trials and an attempt marker for the 888th. The process stopped in adaptive seed 907, slot 3, scene 43. No validation or research episode had begun. A copy of the interrupted journals was retained before resuming.

We will preserve that charge and finish the original run under the manager's interruption rule. A partial candidate cannot enter the archive. We will not fill its missing observation from a matching execution. The original run will remain visible and will not be pooled as an extra repetition.

The paired estimator requires a complete ledger. Before observing any scores, we specify one technical verification of the **entire forward configuration**, at an additional cost of 1,632 local slots. Run the same code, configurations and seeds. Use the complete forward run and the planned short run for the fully observed comparison. Also report the original budget-constrained result and compare it with the verification for every job. Check all available actions before the interruption and investigate any later divergence outside the affected job. No independent samples are gained. The short configuration and all decision rules stay unchanged.

### Original forward record

The [original searches](results/interrupted/peg-adaptive-forward-search.csv) retain the seven measured scenes and one blank observation from the interrupted proposal. Its status excludes all eight from archive selection. All 24 jobs finished scoring. The run used **1,632 assigned episodes, 1,631 complete observations, 159,248 recorded actions and 4,238 recorded alternative IK calls**. The first attempt took about 1,077.47 seconds to its last marker. The continuation took 833.09 active seconds. The estimated total of 1,910.56 seconds excludes the pause and any unmeasured time after the last marker.

The original [runs](results/interrupted/peg-adaptive-forward-runs.csv), [lineages](results/interrupted/peg-adaptive-forward-lineage.csv), [decisions](results/interrupted/peg-adaptive-forward-decisions.csv), [checkpoints](results/interrupted/peg-adaptive-forward-checkpoints.csv) and [scoring panels](results/interrupted/peg-adaptive-forward-panels.csv) are stored separately. The [offline checks](../report/verify.py) reconstruct the selections from these tables and check the incident against the recorded slot order and action count.

### Technical comparison

The [recovery audit](results/peg-adaptive-recovery.json) compared the resumed run with a complete forward execution. All 887 episodes preceding the stop matched, covering 86,770 actions and 87,657 physical state hashes. The verification reached the same policy for the interrupted assignment. There was no imputation.

Excluding proposal three in adaptive seed 907 changed the parent chosen for proposals four and five. Proposal four still produced the same program. Proposal five produced a different one, changing eight search trajectories. All **1,623 other recorded episodes** matched in the two runs, including their 158,448 actions, 160,071 physical state hashes and controller inputs. Twelve raw reset captures differed in rounding on two RGB channels each, within the [reset rule](../search/resets.py). In all 24 jobs, the selected checkpoint, controller, validation rate, normalized area and research rate were identical. The budget-constrained comparison therefore has the same selected-program scores as the complete comparison.

[Recompute the selections offline](../report/README.md#verify-the-numbers-without-simulation) from both sets of tables. The command `uv run --locked python -m report.repeat` additionally checks the full local journals, including the snapshot taken before resuming the interrupted run. It requires the original machine's `runs/interrupted/attempt-907`, `runs/interrupted/peg-adaptive-forward` and `runs/experiments/peg-adaptive-forward` directories.
