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
