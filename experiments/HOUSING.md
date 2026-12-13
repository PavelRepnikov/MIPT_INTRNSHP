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
