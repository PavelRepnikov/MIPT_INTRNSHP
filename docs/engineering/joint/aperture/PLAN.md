# Can a robot find an opening it initially missed?

This is a separate follow-up to the [joint search](../PLAN.md). We have seen its development and confirmation results, including the selected controller. Calibration of the [camera selector](../route/PLAN.md) is in progress. Nobody has started the 512-layout test. The three experiments will use the same test starts and keep their decisions and costs separate.

## Motivation and scope

The ten confirmation programs all missed 13 of the same 64 layouts. Five of those 13 had no opening estimate at reset. On the full 576 development starts, the four-edge check gave an opening on 496. The lower-edge square estimate supplied another 39. In the remaining 41, the camera located the peg and fixture but neither method returned an opening. We saw counts and spans of rays passing through the fitted plane on those 41 layouts. Some views gave no such rays.

We propose an intervention only in that last case. The arm is already moving to grasp the peg. It can observe the fixed fixture along the way without spending any extra commands. A partly visible square also constrains the positions of its hidden edges. Can numerical search discover a measurement rule that converts more of these failures to insertions, while preserving every trajectory for which the parent already had a target?

The motivation and range of estimators come from people. They include knowledge of the peg geometry, the existing [square fit](../../../studies/experiments/SQUARE.md) and what we learned on the development data. Synthetic camera checks led us to center an exact tie in the voting rule. Rehearsals use two old layouts, 20 and 37. The search chooses the rule, timing and corrections using native insertions. There are no additional model calls or changes to the underlying movements.

## What the camera may do

Keep the entire parent source. Append [a measurement routine](../../../../engineering/joint/aperture/fit.py) that runs after the parent's first command only if the peg dimensions and fixture face are available and the target is missing. This check occurs after both of the parent's existing opening estimators. Once a target exists the new code leaves it alone.

All strategies use the base camera and its calibration. They keep the initial measured plane and peg dimensions. The candidate schedules use the images available just before commands 1 alone, 1/14/28/46, 1/7/17/28/36/46 or 1/36/46. Each subsequent image first gets the existing four-edge and lower-edge checks. Stop with the first accepted measurement. Otherwise keep the rays that reach the front surface and those that pass through it. Ignore foreground occluders. Use the combined observations or the frame with the most passing rays. The first target-dependent transport action occurs at command 47 when pickup proceeds normally.

Two fixed alternatives enter every round. Both use the six-image schedule.

1. **Retry** uses only the existing estimators on later frames.
2. **Center** also tries the midpoint of the passing rays' horizontal and vertical extents if all checks fail.

The remaining candidates can estimate the center from the transitions between through-rays and face hits, use bounds on the center of a square consistent with observed edges, or score candidate squares on a 0.5 mm grid by how well they separate the two kinds of ray. The known half width equals the measured peg half width plus 3 mm. The adjustable quantities include the schedule, pooling rule, depth threshold from 1.5 to 8.5 mm, half-width correction up to 0.8 mm and center corrections up to 1.4 mm per axis. The midpoint rule also appears among mutations. Every new estimator can abstain if evidence is inadequate.

## Choice before the test

Filter the 576 public starting frames and reuse the exact 41 unresolved layouts. Shuffle them with a fixed seed and split into 16 screening and 25 validation starts. Recheck each frame and layout against the original journal. The 25 layouts are development data. They helped motivate this extension.

Use the [locked challenger](../../../../engineering/joint/refine.json), trial 14 with recovery, for all search attempts. The [search](../../../../engineering/joint/aperture/run.py) has 24 positions. Try both fixed alternatives, the three square rules under each of two schedules, four seeded draws, then twelve mutations. Sample parents from the three best non-retry candidates with relative weights 3, 2 and 1. Change two settings per mutation. Reject exact repeats. Rank by more wins, fewer faults, fewer total commands on winning attempts, then earlier slot.

Send both fixed alternatives and the best four other distinct candidates to validation. Choose the top result there, even if it is a fixed alternative. Commit its settings and the two compiled program hashes before opening the main test. The [registration](../../../../engineering/joint/aperture/design.py) binds the parents and inputs.

## Tests and interpretation

Run the patched challenger on all 512 test layouts. Compare to the unmodified challenger in the main study. Also apply the same measurement rule to the earlier strong program **without** its recovery wrapper. Compare this second program with the exact earlier program from the main test. Each attempt starts at reset with the same public frame, 100 commands and the native insertion criterion. Controller faults are losses.

The primary contrast is the paired difference for the challenger. Report gains, losses and the same 10,000-draw paired bootstrap interval as the main study. Also count any difference in commands, physics states or outcomes on the starts outside the guard. On starts that qualify, run both fixed alternatives with the challenger and compare completions on that subset. An identical program on the same layout within a stage reuses its record. Record transfer to the earlier controller and the difference between the patched challenger and that original controller as secondary comparisons. An improvement over an unmodified parent alone cannot tell us whether search beat a fixed rule.

Screening and validation cost 24 × 16 + 6 × 25 = **534 assignments**. The two full tests cost 1,024. The two conditional controls add twice the number of eligible test starts. The extension adds **at most 2,582 assignments**, with no new layouts or paid requests. The two unmodified reference runs already count in the main study. Additional development and a shared test panel limit the interpretation of comparisons across studies.
