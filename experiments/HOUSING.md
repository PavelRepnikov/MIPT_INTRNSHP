# A grip that leaves room for the wrist camera

## Development plan

The [insertion experiment](ATTACHMENT.md#results-from-the-second-comparison) exposed an omission in the collision model. The Panda's camera housing projects past its fingers. A program can insert the peg tip and run out of clearance before reaching the required depth. Moving the grip back along the peg provides more space. A longer lever also increases the risk of slippage.

This exploratory comparison continues from **ramp slot 2** of the same single generated controller. The [frozen design](configs/peg-housing.json) charges another 184 development episodes. All hypotheses, engineering changes and analyses here belong to development. The Step 6 results remain attached to their original finger model.

### Geometry and treatment

Use the public Panda robot description bundled with ManiSkill, `assets/robots/panda/panda_v3.urdf`. In the tool coordinates the camera collision box extends approximately 58 mm along tool +X. The generated top-down grip aligns tool +X with peg +X. To place the peg center at the opening while maintaining that alignment, reserve the nominal overhang plus the existing 5 mm translation perturbation and 3 mm margin. This one-axis estimate assumes a rigid grasp and an upright peg. Rotation, sag and unreachable poses can invalidate it.

- **Fixed** keeps a rear offset of 30% of the RGB-D half length.
- **Housing** requests 66 mm behind the measured center, capped at 80% of the estimated half length. The cap keeps the pinch on the peg.

Vary only this grip rule between each pair. The first fixed variant must reproduce the previous ramp slot 2. Repeat each pair over the original eight search layouts. The primary check is the change in paired native successes over 64 variant–scene pairs. Report wins, losses, ties and each grid row separately.

### Common settings

Both arms use a center-height grip, the recorded pose at closure, eight extra settling steps and a twelve-command insertion ramp. Apply these three binary factors in the same order within each arm, varying final depth fastest.

1. Keep the closure transform or refit it once from the wrist image during the last eight settling steps. For a fit, update both the rotation and translation from tool to peg. A missing measurement keeps the previous transform.
2. Keep the original measured target or apply the same calibrated correction as in the insertion experiment.
3. Aim for the peg center at the near face or 10% of half length farther into the opening.

Use the existing ranking rule. Choose among checkpoints 1, 4 and 8 using validation scenes 32–35. Score that selection once on research scenes 96–111. Keep all failures and earlier ties. Do not select variants by contact data.

### Secondary checks

Check the matched programs and replay the recorded trajectories to count housing contacts on the 128 search episodes after selection. The simulator contact ledger stays in the evaluator. These replays are for diagnostics and are accounted separately. Report grip stability, placement attempts and any native success. A contact reduction without a success gain does not support the primary hypothesis. The design isolates the grip choice within a single program. It does not evaluate autonomous discovery of a new grip or independent search repetitions.

## Results of the paired search

The [design](configs/peg-housing.json) was committed at `b0d598c` and implemented at `a059943`. Both arms completed all 184 episodes, totaling 18,193 actions in 216.14 seconds. The common starting point reproduced the 800 actions of the previous ramp slot 2. All eight program pairs differed only in the grasp definition. See the [complete grid](results/peg-housing.csv).

![Development results for the two grips](figures/peg-housing.svg)

| Outcome | Fixed | Housing |
|---|---:|---:|
| Native search insertions | 0/64 | 19/64 |
| Tip reached opening, private evaluator | 62/64 | 39/64 |
| Validation at checkpoints 1, 4 and 8 | 0/4, 0/4, 0/4 | 0/4, 0/4, 4/4 |
| Selected slot | 1 | 5 |
| Research success on scenes 96–111 | 0/16 | 10/16 |

On the 64 variant–scene pairs there were 19 wins for the housing grip, 0 losses and 45 ties on failure. This is a difference of 29.7 percentage points within this grid. The success counts for housing slots 1–8 were 1, 1, 0, 0, 6, 6, 3 and 2. Reaching the opening more often did not translate into more native insertions.

**Selection confound.** The validation-selected programs differ both in grip and in whether they remeasure the peg. Housing slot 5 uses the wrist refit and fixed slot 1 does not. The 10/16 versus 0/16 comparison measures the result of the complete selection process. The grip effect alone requires the same refit setting in both arms.

## Plan for a matched ablation

Freeze [four existing program hashes](../benchmarks/peg_factorial.json) from slots 1 and 5 in each arm. Slot 1 uses the closure transform. Slot 5 refits the grasp from the wrist view. Both use the unshifted target and zero setback. Require that a within-slot pair differ only in `grasp` and a within-grip pair only in `transport`.

Run all four programs once each on the same 16 development layouts 112–127, disjoint from the three local sweeps. Charge 64 simulator attempts, no model calls and no changes to any controller. Require the exact same initial sensor and physical state within each scene. Report every native success and failure. Do not select or tune a program on these layouts.

The main descriptive comparison is housing minus fixed grip at slot 5. Also show the grip difference at slot 1 and each within-grip refit difference. Report paired wins, losses and ties for each. The difference between the two grip effects describes their interaction with refitting. This is a follow-up chosen after seeing the earlier development results. It cannot provide uncertainty across independent searches or replace the preregistered evaluation.
