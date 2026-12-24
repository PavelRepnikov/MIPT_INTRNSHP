# Which single change helps?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

## Development design

The [numerical search](NUMERIC.md) mixes the effects of choosing a function, sampling its parameter and selecting parents over several rounds. On the forward start the first two searches already showed that different grip choices can solve different numbers of search scenes. This exploratory follow-up was proposed during the forward searches, before scoring them and before running the short start.

Hold the two initial controllers fixed. Enumerate **every** permitted single numerical change of `grasp` and `place` in the registered search space. Each function has eight other values. Start each edit from its original parent. Keep all other functions byte-identical through the same edit validator. Run the two unchanged parents and their 32 children on the [eight specified development scenes](../../../benchmarks/peg_edits.json), 52–59. Randomize program order before scoring. Match physical and sensor resets for all 34 executions per scene.

The budget is 272 simulator calls and zero model requests. Two pairs of children reach the same parameter combination from opposite directions. Charge both executions and verify matching action and outcome hashes. No child score can affect the inclusion, order or ranking of another child.

## Predictions before scoring

For each start, take the public search feedback on the first program from the phase-only run with seed 801. Verify identical first-program inputs and feedback across methods and seeds. Use the existing [pre-placement rule](ENTRY.md) to choose between grasp and placement. If the phase is ineligible, record this and keep the case in the enumeration. Freeze the evidence digest, predictions, program hashes and evaluation order before evaluating any child.

**Primary measurement.** For each parent compute the proportion of native successes over 8 edits × 8 scenes for the grasp branch `G` and the placement branch `P`. Report `G − P`, wins recovered from the original failure and original successes lost by each branch. The prediction is a positive difference for forward and a negative one for short. Report the difference between the two parents' contrasts. This is the entire finite menu of edits. There is only one program at each starting point, with one shared generated ancestor. Do not estimate uncertainty across independent parent programs.

**Secondary engineering check.** Test whether the same measurements can suggest a value. When a grasp change is indicated, count the certified reachable replacements in the camera-aware evidence across the placement failures. Use the most frequent of the registered rear fractions, breaking ties by smallest change in grip and then smaller fraction. The clearance solver stops at its first certified offset per trial, so these counts favor earlier candidates. When placement is indicated and the program stops short, aim the peg center at the opening with zero shortfall. Abstain when neither option applies. Report the specified child's success and compare with its branch mean. These rules use previous engineering experience and have only two opportunities to act.

All panel outcomes are exploratory. Keep these eight scenes out of further proposal feedback. This check can demonstrate a mechanism on two controlled starts. The [Step 8 experiment](../../PROTOCOL.md#step-8-paired-edits) still requires independently generated parents and new language model edits.

## Additional one-edit comparison

We inspected the numerical search logs before scoring these single edits. The five random-control seeds all drew placement on their first decision. Each seed reuses the draw across starts. To separate the choice of function from this small sample of random draws, compute the **exact expectation for one edit** under uniform sampling from the eight other values. This secondary analysis adds no proposals. Preserve the primary measurements and all original random runs.

If both parents are eligible, average the two parents equally. Phase only has expected success `mean(P)`. Clearance uses each parent's predicted branch rate. A control that independently changes grasp with probability `p` scores `p × mean(G) + (1 − p) × mean(P)`. Report `p = 0.5` and the always-grasp endpoint. The two endpoints bound every such fixed-probability control. Report the two preselected parameter values separately. If either parent is ineligible, leave this comparison undefined.

This expectation measures the proposed child on these eight layouts with one edit. It excludes selection, later edits and the option to keep the parent. It cannot replace the six-proposal comparison.

## Reproduction

The [freeze step](../../../benchmarks/peg_edits.py) reads the initial search measurements from [both numerical experiments](README.md#evolve-parameters-without-a-key), selects the two predictions and saves the full menu. It runs offline. The scoring step requires the simulator. Each execution starts from a matched reset and the program order is fixed before scoring.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m benchmarks.peg_edits freeze \
  --forward runs/experiments/peg-forward \
  --short runs/experiments/peg-short \
  --output runs/peg-edits-plan.json
uv run --locked python -m benchmarks.peg_edits run \
  --plan runs/peg-edits-plan.json --output runs/peg-edits
```

An interrupted session can reuse completed episodes with `--resume`. An interrupted attempt inside an episode consumes budget and blocks a free retry. Resuming a completed run checks the stored evidence without executing additional trials.

For new runs the [fixed-panel runner](../../../benchmarks/fixed_panel.py) can finish the untouched assignments after a process interruption. Use the same design and checkout with `--resume --keep-missing`. This explicitly preserves the lost assignment, leaves its outcome unknown and writes an `incomplete` summary. One missing result gives two possible sets of contrasts. More than one suppresses contrasts. Saved timing checkpoints carry a `partial_time` flag if a process stopped without finalizing its clock. This option also works for the [four-program comparison](HOUSING.md#reproduce-the-checks). It was added after the original interruption documented below.

## Interruption and treatment before continuation

The [frozen plan](../../../studies/experiments/results/peg-edits-plan.json) at `e08864f` recommends a rear fraction of 0.75 for forward (five votes in eight placement failures) and zero shortfall for short (no votes in eight). The first process ended with status 143 after 80 completed episodes and 7,871 recorded commands. The [interruption record](../../../studies/experiments/results/peg-edits-interruption.json) pins the original evidence digest, the attempt marker and elapsed time to the last marker. We do not know the exact termination time or cause.

The missing result is the forward placement child with 0.05 shortfall on layout 52, assignment 81. Preserve it as missing. Keep the 80 completed episodes, reuse the physical and public reset references and run only the 191 later assignments, in order, from the frozen source. The original 272 charged slots will then contain 271 measured outcomes. Report the range from assigning failure and success to the missing outcome. It affects one placement child, neither preselected child.

Run a separate full verification of all 272 assignments, with its own compute cost. Compare every available original command sequence, reset, state hash and native outcome with the verification. Report the verification separately. It supplies no additional independent samples. Any disagreement must be investigated before combining or interpreting results.

## Results of the original assignments

Both unchanged parents failed on all eight layouts. Of 272 assignments, [271 completed](../../../studies/experiments/results/peg-edits-observed.json). They contain 26,591 commands and 26,862 state hashes. The interval to the last attempt marker and the completed continuation together account for approximately 293.04 seconds. There were no model requests.

| Starting controller | Grasp successes | Placement successes | G − P, percentage points | Preselected edit |
|---|---:|---:|---:|---|
| Forward grip | 45/64 | 0/63 observed, one missing | +68.75 to +70.31 | Grip 0.75, 6/8 |
| Short stroke | 0/64 | 42/64 | −65.63 | Shortfall 0, 6/8 |

All successes recovered parent failures and no original successes were lost. Counting the missing observation as either a failure or a success yields a difference of **134.38 to 135.94 percentage points** between the two G − P contrasts. A difference of differences can exceed 100 points. This range describes one missing outcome and has no sampling interpretation.

The forward choice exceeded its branch mean by 4.69 points. The short choice exceeded its mean by 9.38 points. The clearance check chose 0.75 because it was the first reachable replacement in all five positive diagnoses. There were stronger alternatives on this panel. Moving 0.50 or 0.55 half lengths back solved 8/8. Seven of the eight short-stroke placement edits solved exactly 6/8.

### Expected success of a single child

| Rule | Expected success, both starts equally weighted |
|---|---:|
| Always edit placement | 32.81–33.59% |
| Equal probability of grasp and placement | 33.98–34.38% |
| Always edit grasp | 35.16% |
| Choose the function using clearance | **67.97%** |

The test picked the better branch for both parents. It beats every fixed probability of changing the grip on this single-edit measure. The [six-proposal searches](NUMERIC.md#paired-results) on a different panel favored random redirection over clearance. One explanation is that a placement correction changes which future grip edits are useful. The [next experiment](EXPLORATION.md) tests whether using clearance on unsuccessful parents and allowing random exploration after partial success improves search.

## Separate verification

A [complete run](../../../studies/experiments/results/peg-edits.json) of the frozen plan charged a further 272 episodes and recorded 26,691 commands in 292.51 seconds. The [comparison of original journals](../../../studies/report/edits.py) matched all 271 available outcomes, resets, 26,591 commands and 26,862 state hashes. The missing assignment reached the time limit on verification. Its original outcome remains unknown. The two repeated programs were identical in behavior on all eight layouts. The values in [the paper](../report/development.pdf) for the full single-edit grid come from this verification. See the [cost ledger](../../../studies/experiments/results/peg-costs.json) for the two separate rows.

Use the frozen predictions and menu directly for a complete reproduction. This skips the numerical searches. An exact match compares policies, successes, episode counts, action counts, behavior hashes and all aggregate contrasts.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m benchmarks.peg_edits run \
  --plan experiments/results/peg-edits-plan.json \
  --output runs/peg-edits-verification \
  --reference experiments/results/peg-edits.json
```
