# Measuring a grip before the object moves

## Development plan

This is a fixed-parent engineering experiment separate from [Step 7](../docs/PROTOCOL.md#step-7-feasibility). It uses the [unrestricted DeepSeek edit from Step 6](../benchmarks/repair/unrestricted.json), proposal 3. That proposal is a useful diagnostic because it reached the target region in six of eight layouts and made zero insertions. It ran the placement function for 26 ticks. The earlier founder spent all 100 ticks before placement.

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

Use the [frozen design](configs/peg-attachment.json). Charge 64 search, 12 validation and 16 research episodes per arm. Evaluate slots 1, 4 and 8 by the existing incumbent rule and select the best native validation success rate, breaking ties by the earliest checkpoint. Evaluate that choice on the separate development research scenes. No early stopping or changing the grid after observing results.

### Interpretation

The primary engineering check is the paired change in native success across the 64 common variant–scene pairs. Report wins, losses and ties. Show each variant separately. Also report success of the two validation-selected programs, plus approach to the opening and stable holds as secondary diagnostics. Keep failures in the denominator. The variants share one program and reuse eight development scenes. This supplies one diagnostic comparison with no interval across independent searches. It cannot establish the effectiveness of geometry-guided grasp redirection, calibrate the randomized control, or establish performance on the official test split.

If both arms score zero, inspect which phase failed and whether the sensor evidence was conclusive. Any subsequent revision requires a new configuration and separate accounting.
