# Which public estimates are available at reset?

We added this diagnostic after assessing the pilot and observing a repeat stop early on the local kit selection. Both primary policies exited on the same board in the original test. We know their outcomes. This plan precedes the following pass over the stored reset frames and the observation-only examination of this particular failure. It is exploratory.

## Reset frames

Use all 600 distinct public starting frames from the registered splits. Each task contributes six training, sixteen validation and 128 test frames. Check the original physical reset and sensor digests before decoding each archived frame. Apply the existing public `robot.landmarks` interface out of band. Do not execute generated code or supply any result to a search.

- For the peg, request its pose and the estimated opening.
- For kits, request the loose piece and its matching recess.
- For assembly, request the insert and cap and look for the base opening in either result.
- For ToolHang, request frame and wrench poses and the stand socket in the frame result. The wrench helper has no target field with a meaningful position by design.

Report nonempty pose and target counts for each object and whole-frame coverage. A complete frame has every listed pose and the corresponding target. This checks only whether **some estimate** exists. It says nothing about accuracy, object identity, axis visibility, grasp feasibility or whether a particular policy used an estimate. A program can choose different measurements. For the primary test arms also count successes and execution faults on complete and incomplete starts. Do not use any of these categories to change a score.

## One discrepant stop

On zero-based kit test layout 96, seed 474889433, both primary programs exited during the original evaluation. Their source contains a branch that moves the open hand toward a fixed height while an estimate is missing. Compare their original actions. On each saved trajectory, replay the **original commands** and call the public piece estimator on every observed frame, including the final one that preceded the lost reply. Verify exact state hashes and milestones. Count steps with and without a piece pose and target. This separate sensor check cannot change the [closed-loop comparison](CLOSED_LOOP.md). It cannot prove which branch executed, why the process stopped or whether an alternative motion would help.
