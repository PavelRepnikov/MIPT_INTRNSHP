# Does the frame stay in the gripper?

**Post hoc diagnostic, 15 December 2026 UTC.** This plan follows inspection of the original [search episodes](results/diagnostics/search_trials.csv), before collecting these replay measurements. It uses no test or validation score, new candidate, model call or policy action. It changes no recorded outcome. The task is native robosuite ToolHang.

## Motivation and scope

None of the 2,500 assigned test episodes assembled the frame. In search, 177 episodes recorded a native frame lift. Of those, the [sensor observer](../../../src/search/repair/tracking.py) reported `no_retained_lift` in 176 and `missed_pickup_region` in one. In 154 episodes its final frame geometry reported `stand_unseen`. A single tick of contact and a sustained grip are different events. A mistake in the observer could obscure progress even when assembly fails.

Include **every** ToolHang search record with `frame_lifted`. Group by physical stream, driver trace and recorded diagnosis. The 177 records contain 57 distinct streams from 12 program sources across eight search layouts. Report both counts so repeats of a shared program cannot masquerade as independent evidence. Findings are conditional on a lift. They cannot establish a false-positive rate for a relaxed observer.

## Measurements fixed for the replay

1. Replay the saved actions and original driver tags. Require the registered public reset, layout, all state hashes, milestones, terminal outcome and original public diagnosis. Report any mismatch. Stop if a stream fails those checks. Do not query a policy. Read native positions only to evaluate the measurements after actions are fixed.
2. On each physical tick use the original private criterion of two-sided grasp and frame height more than 30 mm above reset. Measure the longest uninterrupted run, counts of at least six ticks (0.30 s) and at least twenty (1 s), and the smallest Euclidean distance from the frame tip to the top of the stand tube during lifted ticks. Count streams passing within 70 mm, the approximate region used by the public observer. This is separate from the native assembly predicate.
3. Compute the tube opening from the upper centers of the four physical wall boxes. Cross-check with the rotated offset of the tube on the stand. The central stand site omits the 45 mm lateral offset. Express all positions in tabletop coordinates.
4. Follow the unmodified public observer through approach, gripper closure, a check of the predicted lifted pose and acceptance by the image test. Record how often the check is reached **during a native lift**. Compare the predicted tip to the physical tip at those checks. The public grip estimate requires six steady near-pickup ticks and can be missed even with sustained contact. Preserve all failures.
5. Probe the existing rim estimator at reset and every ten commands up to 100. Count whether it returns a position at reset, at step 10, or at least once in those 11 views. Report how many first returns lie within 5 mm of the true rim at the same tick. This is a measurement diagnostic. A public estimate within 5 mm does not imply the piece fits. The observer normally refreshes the frame at step ten if a grip is absent, and a new fit can replace a usable older estimate.

The trajectories are fixed. No change in control, feedback, evolution or assembly success can be inferred from these retrospective measurements alone.
