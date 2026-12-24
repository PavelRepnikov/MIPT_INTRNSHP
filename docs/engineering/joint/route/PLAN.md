# Can an initial camera view select a better insertion strategy?

This is a separate, prospective extension to the [joint search](../PLAN.md). We have seen the first group's development results and part of the second group's search. We have no results from either final test. Nothing learned here can change the main study's choices.

**Hypothesis.** Short pegs and low openings may favor different grasp and alignment settings from long pegs and high openings. Can the robot use its own camera at reset to choose a controller that inserts more often than one fixed choice from the same library?

The search supplies the prior controller with recovery and nine distinct challengers from the confirmation panel. Freeze the exact ten programs before collecting any additional development data. Use no new model requests or manual changes to a strategy. Test the selection rule even if it loses during development.

## Extra training

Draw 256 new layouts disjoint from all earlier registered panels including all primary layouts. Verify that physical layouts are distinct during collection. Test each of the ten programs on all 256, for 2,560 assignments. Record native success, faults and command counts as in the main study.

One competitor always runs the best fixed program on those 256 layouts. Select by wins, then fewer errors, fewer total commands on wins and earlier library index. Give the adaptive rule the exact same paired attempts and the [eight measurements](../../../../engineering/joint/route/geometry.py) below from the public reset frame.

| Measurement | Definition |
|---|---|
| Length and width | Estimated full peg dimensions |
| Two headings | Peg axis and fixture inward axis in the horizontal plane |
| Turn | Signed angular difference wrapped into a half-open interval from −180 to 180 degrees |
| Travel | Planar distance from pickup to opening |
| Height | Opening height above the world origin |
| Side | Offset from the fitted fixture center along its lateral axis |

Use tenths of a millimeter or degree. Reuse the program's square fit if the first measurement is missing. Return a fixed vector of zeros when no complete finite measurement is available. The feature code runs unchanged during fitting and in the sandbox. Never give the optimizer the simulator geometry, a test outcome, an execution trace, a force or a scene ID.

## Learning a rule

A leaf is one controller. The [tree search](../../../../engineering/joint/route/tree.py) considers a constant and all combinations of one or two levels of binary splits on the eight measurements. At each node use the last observed value up to each eighth of its sorted samples as a candidate inclusive cutoff. Skip thresholds that leave either side with fewer than one eighth of the full fitting set. Optimize the branches together so the first split need not help on its own.

Choose the best controller within each leaf. Maximize training wins minus one win per 128 training layouts per split. Break ties by fewer splits, fewer errors, then fewer commands on wins. Use the first solution in feature and threshold order for residual ties. The penalty can leave a constant rule.

Compare maximum depths one and two by four-fold cross-validation. Assign the shuffled layouts by position modulo four. Use native held-out wins, then fewer faults and fewer commands on wins, then the shallower depth. Refit on all 256 examples. Commit the learned tree, fixed choice and program hashes **before opening the original 512 test layouts**. Keep even a constant or unfavorable result.

## Testing

Use exactly the initial images and physical resets of the main 512-layout test. The additional assignments on each layout are as follows.

1. Run the compiled adaptive program from reset. It measures the scene, chooses once and retains that program for the entire attempt. All choices share the frozen recovery rule.
2. Run the calibrated fixed controller from reset.
3. Separately select the adaptive rule's leaf from the same public frame and run that unmodified controller directly. Check every command, physical state and native outcome against the deployed selector. Report any mismatch.

The [runner](../../../../engineering/joint/route/run.py) shares a single recorded result when the fixed and directly selected programs are identical. The adaptive program always runs independently. This gives another 1,536 assigned tests and **4,096 total additional assignments**. Reuse the original attempt limits, worker isolation and interruption accounting. Archive all completed trials.

The primary comparison is the paired difference in insertion rate between adaptive and fixed strategies. Report gained and lost insertions, the layout distribution across leaves and a 95% paired percentile interval from the same 10,000 bootstrap draws as the main study. Also compare with the original challenger and prior controller on these same starts. The latter comparisons include additional training and are descriptive. The 512 layouts constitute a shared test panel across both studies. This is one trained decision rule on one simulator task.
