# Measuring a grip before the object moves

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

## Development plan

This is a fixed-parent engineering experiment separate from [Step 7](../../PROTOCOL.md#step-7-feasibility). It uses the [unrestricted DeepSeek edit from Step 6](../../../benchmarks/repair/unrestricted.json), proposal 3. That proposal is a useful diagnostic because it reached the target region in six of eight layouts and made zero insertions. It ran the placement function for 26 ticks. The earlier founder spent all 100 ticks before placement.

The edit estimates the object in tool coordinates using the object's initial RGB-D pose and forward kinematics after lift. If a peg rises with the tool, subtracting its initial center from the raised tool position introduces a vertical error close to the lift height. The resulting target for the tool can be much too high. Reusing the last tool pose during closure should reduce this error. It cannot correct slippage or pose estimation error.

### Locked comparison

Keep the recorded controller and vary only three numbers plus the time of the pose measurement. These factors were chosen after reading the generated source. No source from a demonstration or a reference controller enters the experiment.

| Factor | Original setting | Alternative |
|---|---|---|
| Grip location towards the rear, as a fraction of estimated half length | 0.55 | 0.30 |
| Tool height above the measured peg center | Estimated half width plus 4 mm | 0 mm |
| Final center setback from the measured face, as a fraction of half length | 0.50 | 0 |
| Tool pose for the attachment estimate | After lift | Last close command before lift |

Run the full eight numeric combinations in the same order under both measurement choices. Vary setback fastest, then height and then grip location. The first post-lift proposal must exactly reproduce the original generated source and its eight action streams. Every candidate uses the same perception, timing, movement code and isolated worker. The local operator reads only a pinned generated program. Neither arm calls the model.

Use the [frozen design](../../../studies/experiments/configs/peg-attachment.json). Charge 64 search, 12 validation and 16 research episodes per arm. Evaluate slots 1, 4 and 8 by the existing incumbent rule and select the best native validation success rate, breaking ties by the earliest checkpoint. Evaluate that choice on the separate development research scenes. No early stopping or changing the grid after observing results.

### Interpretation

The primary engineering check is the paired change in native success across the 64 common variant–scene pairs. Report wins, losses and ties. Show each variant separately. Also report success of the two validation-selected programs, plus approach to the opening and stable holds as secondary diagnostics. Keep failures in the denominator. The variants share one program and reuse eight development scenes. This supplies one diagnostic comparison with no interval across independent searches. It cannot establish the effectiveness of geometry-guided grasp redirection, calibrate the randomized control, or establish performance on the official test split.

If both arms score zero, inspect which phase failed and whether the sensor evidence was conclusive. Any subsequent revision requires a new configuration and separate accounting.

## Results from the first comparison

The [design](../../../studies/experiments/configs/peg-attachment.json) was committed at `7d9094e` and implemented at `1137eae`. Both sweeps completed all 184 charged episodes together in 213.53 seconds, with 18,400 actions and zero model calls. The [per-variant data](../../../studies/experiments/results/peg-attachment.csv) include all failures.

| Search result over 64 variant–scene pairs | Post-lift | Closure |
|---|---:|---:|
| Carried the object according to the sensor monitor | 64 | 64 |
| Reached placement according to the observer | 25 | 59 |
| Placement failures with evidence of a stable hold | 0 | 2 |
| Tip reached the opening according to the private evaluator | 1 | 15 |
| Native insertions | 0 | 0 |

All 64 pairs tied on failure. Each arm scored 0/12 in validation and 0/16 on its development research panel. All eight policies in both arms received the same carry score, so both search and validation broke ties in favor of the original numeric settings. The placement diagnosis in the closure arm reported 38 possible slips and 19 occlusions. The two remaining placement failures had stable holds and no detected obstruction. **Moving the measurement earlier did not improve native success in this experiment.** Opening entry is a private milestone and never influences the ranking.

The unchanged control matched all 800 actions and 808 state hashes from the eight Step 6 episodes. Across paired variants, all 2,944 commands and 3,008 state hashes through the end of grasp matched. The first possible action change occurred in transport.

### Follow-up measurements

Replay the eight search scenes for closure slots 4 and 8. Both grip at center height and aim for full depth. Only the longitudinal grip position changes. At placement onset, use RGB-D and forward kinematics to estimate the leading tip relative to the measured opening. The grip at 55% of half length produced a median vertical displacement of −18.09 mm. At 30%, it was −3.67 mm with a median lateral displacement of +1.75 mm. These estimates come from the wrist view under a visibility check. They are subject to camera and pose errors. The 16 diagnostic action replays were separate from the comparison.

## Second comparison plan

[Insertion motion](../../../studies/experiments/configs/peg-insertion.json) compares commanding the final target immediately with linear interpolation from the existing pre-insertion target. The ramp reaches the final target on command 12 of the same 17 insertion commands. The simulator still ends at 100 steps or native success. Both arms use the closure estimate, center height and zero final setback from the first comparison.

Pair all eight combinations of the following settings. Vary dwell fastest, then correction and then grip location.

- Move the grip towards the rear by 30% or 15% of half length.
- Keep the measured target unchanged or shift it by −2 mm laterally and +4 mm vertically in its own frame. This exploratory correction rounds the opposite of the median error of closure variant 8 on the development search scenes.
- Keep the original duration of transport or add eight approach commands before insertion. The latter uses time that would otherwise be available for release and retreat.

The first direct variant must reproduce closure variant 8. Compare all 64 variant–scene pairs on native success. Use the same selection and accounting rules, separately score on validation layouts 28–31 and research layouts 80–95, and keep both zero and positive outcomes. The two new arms together cost 184 episode slots and no model calls. The source, motion choices and search scenes are shared across rounds. This is exploratory tuning of the same generated program.

## Results from the second comparison

The second plan was committed at `ddc1855` and implemented at `983cf94`. All 184 episodes ran in 213.68 seconds with 18,386 actions and zero model calls. All 64 search pairs tied on failure. Both methods selected their first variant after the same validation tie. See the [complete grid](../../../studies/experiments/results/peg-insertion.csv).

| Outcome | Direct | Ramp |
|---|---:|---:|
| Native search insertions | 0/64 | 0/64 |
| Tip reached the opening, private evaluator | 33/64 | 58/64 |
| Stable failed holds near the target, sensor observer | 11/64 | 21/64 |
| Validation insertions | 0/12 | 0/12 |
| Selected program on the research panel | 0/16 | 1/16 |

The first direct program reproduced the previous closure variant 8 on all eight layouts. All 4,992 commands and 5,056 state hashes before placement matched within the new pairs.

On development scene 90, [the ramped policy succeeded at action 86](results/peg-insertion-ramp-90.mp4). The [matched direct policy timed out at action 100](results/peg-insertion-direct-90.mp4). Both were verified by running the selected source in a fresh worker and replaying its saved actions. These two examples were chosen after scoring to illustrate the single success. They provide no extra trials. This is a local variation of one DeepSeek controller with manually designed operators. The result does not establish a general advantage or an autonomous solution on the official benchmark split.

### Reproduce the diagnostic evidence

Run the following after [creating both experiments](README.md#local-grip-measurement-check). The first two commands check [attachment](../../../studies/experiments/results/peg-attachment-alignment.json) and [insertion](../../../studies/experiments/results/peg-insertion-alignment.json) measurements. Each replays 16 recorded search trials, verifies the action and state hashes, estimates tip offset from sensor data at placement onset and separately logs the first contacts reported by the simulator. The extra replays check existing evidence and stay outside the search budgets.

```bash
uv run --locked python -m benchmarks.peg_alignment runs/experiments/peg-attachment \
  --reference experiments/results/peg-attachment-alignment.json
uv run --locked python -m benchmarks.peg_alignment runs/experiments/peg-insertion --method ramp \
  --reference experiments/results/peg-insertion-alignment.json
for method in direct ramp
do
  uv run --locked python -m experiments replay runs/experiments/peg-insertion \
    --job PegInsertionSide-v1/202601/$method --scene 90 --video "runs/$method-90.mp4"
done
```

Among ramp variants 4 and 8 the wrist camera housing touched the fixture in 5/8 and 6/8 trials respectively. In four trials the housing touched before the peg. We inspected these variants after observing incomplete insertions. They do not estimate the population frequency of camera contact. The [Step 6 clearance proxy](../../../src/search/repair/clearance.py) evaluates finger geometry only. This suggests an identifiable missing collision body. All contact labels remain evaluator-only.
