# Can the robot switch in one uninterrupted run?

This supplemental check tests the implementation of the [planned comparison](PLAN.md) on the same starts. Its specification was added during the numerical search, before selecting a movement and before collecting any transfer outcomes. A rehearsal on the old validation layout 460240031 compared moves 1, 2 and 31 after command 69. All three sandbox executions reproduced the original branching implementation exactly. That layout has no role in the new comparison.

## What will run

Package each of the 20 original programs with the **same** selected movement and a camera observer. The [compiler](../../../engineering/rewind/deploy.py) assembles Python text. The existing sandbox alone executes the result. It supplies robot observations from the start, using the same matched reset image as the assessment. The program has no access to the evaluator, the seed, recordings, scores, future frames or a branch index. The sensor observer starts at reset. Each original action is also recorded in the worker at the same precision used by the evaluator. Immediately before choosing the next action, check the most recent five actions, the five resulting frames and the frame before those actions. The first alert decides whether to switch. A tool-only alert permanently disables the switch. When the measured tip qualifies by command 80, use the fixed continuation for the remainder of the episode.

## Check

After completing the registered assessment, run all 20 programs on the same 64 scenes once each. Keep the 100-command horizon and the evaluator's normal sandbox limits. Include the observer in the worker's computation budget. Compare the digest of each entire episode, ignoring only elapsed and policy time. The reference is the selected branch on a triggered start and the unchanged original otherwise. Report **all** mismatches, including errors and timeouts. Do not select, repair or rerank movements using these executions. They are implementation checks on existing layouts and add zero independent data points to the reported intervals.

The [verification driver](../../../engineering/rewind/forward.py) saves program digests and per-episode digests in `forward.json`. The audit can compare them to the complete archived trajectories without a GPU. A successful comparison establishes equivalence on this measured panel. It cannot certify every possible sensor stream or physical robot.
