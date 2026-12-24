# What happened after a repair?

This is a supplementary analysis plan for [peg-recovery-v1](PROTOCOL.md). It was written during parent collection, before inspecting live parent outcomes or generating repairs. It leaves the registered comparison, budget, gate, seeds and prompts unchanged. Treat these descriptions as exploratory. No additional hypothesis tests are planned.

## Distinguish progress from fault avoidance

Count observations on the same initial conditions for the parent and each revision. Keep both the proposed code and the version that would actually be used under the frozen rule. Show missing outcomes separately. An invalid reply has no motion measurements. Falling back to a parent reuses that parent's exact outcome.

* Split parent outcomes into controller fault, success, completed failure and missing. Split the new outcomes the same way. On starts with a parent fault, distinguish continued faults, observed clean failures and successful insertions. Record a change of exception class separately.
* For an observed clean outcome following a fault, count accepted commands up to the parent's fault. Count identical prefixes of commands and simulator state hashes, including the reset. A continuation requires at least one original command, matching commands and state hashes through that point, and at least one more command from the new controller. Report zero-command parent faults separately. A changed trajectory can succeed without being a continuation.
* Check how often the revision ever attained a grasp, lift or aperture milestone on these starts. Distinguish milestones already present before the fault from new ones. Count episodes with no nonzero arm command (the first six components), and those that lasted all 100 commands. Neither duration nor movement proves a successful repair.
* Among adopted revisions with complete assessment data, count how many never grasped or never lifted on any start. Report how many of those parents had previously reached the same milestone on the assessment starts. Also count net improvements and regressions in native insertions.

Use the evaluator's [existing post-action checks](../../../src/evaluator/simulator.py). Proximity is within 6 cm of the peg center. A lift requires a grasp and a center more than 3 cm above resting height. The aperture check uses the peg head coordinates relative to the opening, with x at least minus half the peg length and both transverse coordinates within the hole radius. Only the simulator's native success defines an insertion. The milestone order is unconstrained. No milestone or state hash is available to the policy or model.

## Where the diagnostics generalize

Recompute availability on the saved public first frame of each assessment layout, with [the same helpers](../../../engineering/recovery/panels.py) as in the survey. Report the breakdown by availability of the default target, including whether the alternate fit existed when the default was absent. Compare faults, successful insertions and cleared faults within strata. These flags say nothing about later frames, the accuracy of the estimates or which helper the program actually used.

Tabulate eligible parents by original suggestion, diagnostic panel, presence of any diagnostic insertion and fault type. Show paired effects after omitting each whole diagnostic panel's parents in turn. Report separately how often an accepted revision passed the gate when its parent had any diagnostic win to protect, and when it had none. Count changed, rejected proposals that would have gained or lost net successes on assessment. Such hindsight comparisons cannot be used to replace a deployment decision.

## Illustrations and repetition

Use the [registered example order](PROTOCOL.md) for context. For each of the three conditions also record the first adopted revision to gain an insertion and the first to lose one, irrespective of how the parent failed on that start. Record the first rejected proposal to gain net insertions and its first additional win. Use pair order, then assessment order within the pair. Report absent categories and avoid repeating identical examples. Show parent and child on exactly the same start, with their original stopping points.

Verify saved assessment trajectories in fresh isolated executions. Also check the challenge executions as a separate diagnostic where possible. Record disagreements at the level of outcome, commands, state hashes and milestones, retain the original registered estimates, and recompute the comparison with repeated outcomes and the **original** decisions. Repeated trials do not enlarge the sample.
## What success preservation can establish

This clarification was added while the parent requests were in progress, before inspecting their outcomes or making any edit requests. It concerns interpretation only. It adds no gate, model calls, parameter choices or confirmatory tests.

Use the same held-out starts for both members of a parent–revision pair. Require both outcome vectors to be complete for the following program counts. Report the full denominators so that a lack of faults to repair is distinguishable from a failed repair.

1. Count parents with any held-out controller fault. Among them count parents that also inserted on at least one other held-out start.
2. Count deployed revisions that remove every held-out fault and keep every original insertion. Split by whether any original insertion existed. Only the group with at least one original insertion provides positive evidence of preserving an existing ability.
3. Separately count revisions that turn any previously faulting start into an insertion, and how often that coincides with complete fault removal and no loss of insertions. Count distinct parent programs as well as episodes. Report which phase definitions changed, including the number of revisions that changed all four. Whole-program replacements leave the cause of an improvement uncertain.
4. Among all original fault starts that now run to a clean outcome, count continuations that issue no further nonzero arm command. Check only commands after the identical prefix. Changes in gripper position, residual dynamics and sensor uncertainty mean a zero arm command does not prove a motionless robot.

Show runnable proposals and the revisions actually used under the registered rule separately. Do not select among versions using assessment outcomes. These counts do not measure performance on other tasks or model releases.
