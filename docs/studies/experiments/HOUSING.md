# A grip that leaves room for the wrist camera

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

## Development plan

The [insertion experiment](ATTACHMENT.md#results-from-the-second-comparison) exposed an omission in the collision model. The Panda's camera housing projects past its fingers. A program can insert the peg tip and run out of clearance before reaching the required depth. Moving the grip back along the peg provides more space. A longer lever also increases the risk of slippage.

This exploratory comparison continues from **ramp slot 2** of the same single generated controller. The [frozen design](../../../studies/experiments/configs/peg-housing.json) charges another 184 development episodes. All hypotheses, engineering changes and analyses here belong to development. The Step 6 results remain attached to their original finger model.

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

The [design](../../../studies/experiments/configs/peg-housing.json) was committed at `b0d598c` and implemented at `a059943`. Both arms completed all 184 episodes, totaling 18,193 actions in 216.14 seconds. The common starting point reproduced the 800 actions of the previous ramp slot 2. All eight program pairs differed only in the grasp definition. See the [complete grid](../../../studies/experiments/results/peg-housing.csv).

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

Freeze [four existing program hashes](../../../benchmarks/peg_factorial.json) from slots 1 and 5 in each arm. Slot 1 uses the closure transform. Slot 5 refits the grasp from the wrist view. Both use the unshifted target and zero setback. Require that a within-slot pair differ only in `grasp` and a within-grip pair only in `transport`.

Run all four programs once each on the same 16 development layouts 112–127, disjoint from the three local sweeps. Charge 64 simulator attempts, no model calls and no changes to any controller. Require the exact same initial sensor and physical state within each scene. Report every native success and failure. Do not select or tune a program on these layouts.

The main descriptive comparison is housing minus fixed grip at slot 5. Also show the grip difference at slot 1 and each within-grip refit difference. Report paired wins, losses and ties for each. The difference between the two grip effects describes their interaction with refitting. This is a follow-up chosen after seeing the earlier development results. It cannot provide uncertainty across independent searches or replace the preregistered evaluation.

## Matched results

**The camera-aware grip with a wrist refit solved 14/16 layouts.** Each other combination solved 0/16. The [four hashes and design](../../../benchmarks/peg_factorial.json) were committed at `18b8865` before running [the evaluator](../../../benchmarks/peg_factorial.py) at `e760a45`. All four programs started each scene with the same physical state and sensor hashes.

| Grip | Closure estimate only | Refit before placement | Refit difference |
|---|---:|---:|---:|
| Fixed | 0/16 | 0/16 | 0 percentage points |
| Housing | 0/16 | **14/16** | +87.5 percentage points |
| Grip difference | 0 percentage points | +87.5 percentage points | |

Changing the grip with refitting enabled produced 14 wins, no losses and two ties on failure. Adding the refit to the housing grip gave the same contrast. The remaining two contrasts each gave 16 ties on failure. The interaction was +87.5 percentage points. All four failed on layouts 117 and 118. The [result file](../../../studies/experiments/results/peg-factorial.json) includes the complete set of solved scenes, program identities, action counts and trajectory digests.

The four-way check took 64 episodes, 6,316 actions and 71.02 seconds. Together with the [first two comparisons](ATTACHMENT.md) and this grip search, that gives 616 development episodes and 61,295 actions without new model calls. Diagnostic replays, videos and verification runs are separate. All variants descend from **one generated parent**. These measurements establish a behavior of these programs on these layouts. The frequency with which an independent search could find this combination remains unknown.

### Watch the selected programs

The examples use the first success and first failure of the selected housing program on the earlier research panel. Each video re-executes the saved program and checks the recorded actions and physics.

| Layout | Fixed, slot 1 | Housing with refit, slot 5 |
|---|---|---|
| 96 | [Timeout, 100 actions](results/peg-housing-fixed-96.mp4) | [Insertion, 94 actions](results/peg-housing-housing-96.mp4) |
| 97 | | [Timeout, 100 actions](results/peg-housing-housing-97.mp4) |

## What the clearance rule could detect

After selection, replay all 128 search trials from the grip comparison. Recompute the public diagnosis with the wrist camera body included in each goal and alternative grasp test. Verify the original execution, arrival diagnosis and stability flags. Count actual fixture contacts separately in the private evaluator. These observations never entered the controller, proposals or rankings.

| Search evidence | [Fixed](../../../studies/experiments/results/peg-housing-fixed.json) | [Housing](../../../studies/experiments/results/peg-housing-housing.json) |
|---|---:|---:|
| Executed placement | 64/64 | 64/64 |
| Camera touched the fixture | 45/64 | 0/64 |
| Camera contact preceded any peg contact | 18/64 | 0/64 |
| Stable failed hold at the end | 29/64 | 0/45 |
| Failure with measured slip / missing view | 16 / 19 | 31 / 14 |
| Grasp votes from fingers alone | 0 | 0 |
| Grasp votes including camera | 22 | 0 |
| Additional inverse kinematics solves | 308 | 0 |
| Parents redirected by either rule | 0/8 | 0/8 |

On the fixed grip, 16 of the 22 camera votes coincided with actual camera contact. The geometric test asks whether the gripper fits at the **intended final pose**. A controller can stop short or miss the opening entirely. A contact alone cannot establish that a different grip would succeed.

The fixed slots received 0, 1, 4, 3, 4, 3, 4 and 3 votes out of eight placement failures each. The [strict majority rule](../../src/search/REPAIR.md#failure-attribution) needs five. It would leave all edits at placement, even with the new geometry. The large result for a hand-designed change therefore gives no evidence yet that the automated rule can choose it.

The [timing comparison](ENTRY.md#results) tests the same rule with two measurements just before placement. The extended references below include both timings.

## Reproduce the checks

Use a fresh output directory for each run. These commands need a working simulator and no API key. The four-program check reconstructs its inputs directly. Use `--resume` on an interrupted check to reuse completed, verified episodes.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m benchmarks.peg_factorial \
  --output runs/peg-factorial --reference experiments/results/peg-factorial.json

uv run --locked python -m experiments run experiments/configs/peg-housing.json
root=runs/experiments/peg-housing
uv run --locked python -m experiments verify "$root"
for method in fixed housing
do
  uv run --locked python -m benchmarks.peg_alignment "$root" \
    --method "$method" --slots 1 2 3 4 5 6 7 8 --placement-entry \
    --reference "experiments/results/peg-housing-$method.json"
done
uv run --locked python -m experiments replay "$root" \
  --job PegInsertionSide-v1/202601/housing --scene 96 --video runs/housing-96.mp4
```
