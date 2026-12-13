# Which single change helps?

## Development design

The [numerical search](NUMERIC.md) mixes the effects of choosing a function, sampling its parameter and selecting parents over several rounds. On the forward start the first two searches already showed that different grip choices can solve different numbers of search scenes. This exploratory follow-up was proposed during the forward searches, before scoring them and before running the short start.

Hold the two initial controllers fixed. Enumerate **every** permitted single numerical change of `grasp` and `place` in the registered search space. Each function has eight other values. Start each edit from its original parent. Keep all other functions byte-identical through the same edit validator. Run the two unchanged parents and their 32 children on the [eight specified development scenes](../benchmarks/peg_edits.json), 52–59. Randomize program order before scoring. Match physical and sensor resets for all 34 executions per scene.

The budget is 272 simulator calls and zero model requests. Two pairs of children reach the same parameter combination from opposite directions. Charge both executions and verify matching action and outcome hashes. No child score can affect the inclusion, order or ranking of another child.

## Predictions before scoring

For each start, take the public search feedback on the first program from the phase-only run with seed 801. Verify identical first-program inputs and feedback across methods and seeds. Use the existing [pre-placement rule](ENTRY.md) to choose between grasp and placement. If the phase is ineligible, record this and keep the case in the enumeration. Freeze the evidence digest, predictions, program hashes and evaluation order before evaluating any child.

**Primary measurement.** For each parent compute the proportion of native successes over 8 edits × 8 scenes for the grasp branch `G` and the placement branch `P`. Report `G − P`, wins recovered from the original failure and original successes lost by each branch. The prediction is a positive difference for forward and a negative one for short. Report the difference between the two parents' contrasts. This is the entire finite menu of edits. There is only one program at each starting point, with one shared generated ancestor. Do not estimate uncertainty across independent parent programs.

**Secondary engineering check.** Test whether the same measurements can suggest a value. When a grasp change is indicated, count the certified reachable replacements in the camera-aware evidence across the placement failures. Use the most frequent of the registered rear fractions, breaking ties by smallest change in grip and then smaller fraction. The clearance solver stops at its first certified offset per trial, so these counts favor earlier candidates. When placement is indicated and the program stops short, aim the peg center at the opening with zero shortfall. Abstain when neither option applies. Report the specified child's success and compare with its branch mean. These rules use previous engineering experience and have only two opportunities to act.

All panel outcomes are exploratory. Keep these eight scenes out of further proposal feedback. This check can demonstrate a mechanism on two controlled starts. The [Step 8 experiment](../docs/PROTOCOL.md#step-8-paired-edits) still requires independently generated parents and new language model edits.

## Additional one-edit comparison

We inspected the numerical search logs before scoring these single edits. The five random-control seeds all drew placement on their first decision. Each seed reuses the draw across starts. To separate the choice of function from this small sample of random draws, compute the **exact expectation for one edit** under uniform sampling from the eight other values. This secondary analysis adds no proposals. Preserve the primary measurements and all original random runs.

If both parents are eligible, average the two parents equally. Phase only has expected success `mean(P)`. Clearance uses each parent's predicted branch rate. A control that independently changes grasp with probability `p` scores `p × mean(G) + (1 − p) × mean(P)`. Report `p = 0.5` and the always-grasp endpoint. The two endpoints bound every such fixed-probability control. Report the two preselected parameter values separately. If either parent is ineligible, leave this comparison undefined.

This expectation measures the proposed child on these eight layouts with one edit. It excludes selection, later edits and the option to keep the parent. It cannot replace the six-proposal comparison.

## Reproduction

The [freeze step](../benchmarks/peg_edits.py) reads the initial search measurements from [both numerical experiments](README.md#evolve-parameters-without-a-key), selects the two predictions and saves the full menu. It runs offline. The scoring step requires the simulator. Each execution starts from a matched reset and the program order is fixed before scoring.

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

## Interruption and treatment before continuation

The [frozen plan](results/peg-edits-plan.json) at `e08864f` recommends a rear fraction of 0.75 for forward (five votes in eight placement failures) and zero shortfall for short (no votes in eight). The first process ended with status 143 after 80 completed episodes and 7,871 recorded commands. The [interruption record](results/peg-edits-interruption.json) pins the original evidence digest, the attempt marker and elapsed time to the last marker. We do not know the exact termination time or cause.

The missing result is the forward placement child with 0.05 shortfall on layout 52, assignment 81. Preserve it as missing. Keep the 80 completed episodes, reuse the physical and public reset references and run only the 191 later assignments, in order, from the frozen source. The original 272 charged slots will then contain 271 measured outcomes. Report the range from assigning failure and success to the missing outcome. It affects one placement child, neither preselected child.

Run a separate full verification of all 272 assignments, with its own compute cost. Compare every available original command sequence, reset, state hash and native outcome with the verification. Report the verification separately. It supplies no additional independent samples. Any disagreement must be investigated before combining or interpreting results.
