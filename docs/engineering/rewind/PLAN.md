# Can another movement rescue a stalled peg?

**Prospective feasibility study, 19 December 2026 UTC.** The previous [wrist study](../wrist/progress/RESULTS.md) and [branch experiment](../guard/MOTION.md) are closed. All proposals below use the original 100-command ManiSkill3 PegInsertionSide-v1 task. No live model requests or new handwritten starting programs.

## Question and prediction

When a controller keeps asking to advance near the opening and the peg barely moves, can a different continuation of the **same physical history** finish the insertion? We predict that some stalls can be recovered, and that rescue will vary across controllers. A second question is whether a single continuation selected on development failures improves insertion on fresh, unfiltered layouts. A best-of-32 result on known failures is an opportunity count. It cannot be the success rate of an autonomous deployment.

The motivating [validation records](../../../engineering/wrist/trajectory/results/validation.csv) were seen before this design. Across 2,020 distinct source and scene pairs, the first updated warning used continuous tip measurements and ended by command 80 in 264 cases across 39 programs. All 264 timed out. In 260 cases the same interval met the evaluator's limited-travel definition. This is a retrospective screen with overlapping programs and scenes. Little tip motion need not imply a collision. Those labels and layouts are excluded from the new comparison.

## Controllers and fresh development failures

Start with the exact bytes of the controllers in the [wrist selection](../../../engineering/wrist/selection.json). Require four or more such timeouts on the old validation panel. Within each independent search seed collapse identical policy digests, retaining the lexicographically first job. Shuffle the 21 eligible search seeds and draw one distinct source per group with Python's seeded generator. The order and bytes are fixed by [design.py](../../../engineering/rewind/design.py). All original programs run inside the existing evaluator sandbox.

Use groups 1–10 for search, 11 as a reserve and 12–21 for assessing transfer to other programs. For each search program take the first four qualifying timeouts in its own ordered stream of up to 128 new development seeds. Stop its stream after four. Replace at most one exhausted group with the reserve and report the entire screen. Halt if fewer than ten sources qualify. All new seeds exclude previous panels through the guard study. Verify new physical layout hashes against prior recorded layouts and across the two new panels. Share the assessment layouts across programs.

Reuse the [public warning](../wrist/trajectory/PLAN.md) unchanged. It uses the estimated opening, a verified hold, camera frames, joint readings and the controller's own actions. Near the mouth, at least three of five commands must request at least 10 mm of inward movement. The maximum measured advance must be at most 5 mm. Require that the first updated warning used a fitted tip on all six consecutive frames and ends at or before command 80. The decision occurs **after** the fifth action. An earlier fallback warning disqualifies the episode. A native terminal event on the warning command ends the attempt. For the development screen only, require the original to time out at command 100. Keep every other outcome in the screen log.

## Rewind and search

For each of 40 timeouts, replay the entire unchanged action stream once as a control. Then run 32 alternatives, giving **1,280 alternative trials plus 40 controls**. Use fresh resets and deterministic replay from step zero. Check the physical layout, initial public input, all actions and every physical state hash through the warning. Recompute the public warning from the prefix alone. The movement code receives no seed, future action, simulator coordinate, contact, reward or terminal label. The first possible change is the command following the warning. Every branch retains the original episode clock, gripper limits and success predicate. No extra commands.

We supply a bounded family of sensor-based continuations and search its parameters. This tests autonomous choice inside a designed family. It does not generate arbitrary new code. The program measures the tip and peg direction in the opening frame, pivots about the tip, keeps the gripper closed and follows a tool target using joint feedback. The first segment can move forward or backward. The second keeps requesting advance along the estimated opening axis. A refit, when requested and available, updates the transverse and angular targets at the switch. A missing refit leaves the first target unchanged. Translation corrections are capped at 40 mm per transverse axis and rotation at ten degrees.

Each case uses the same [motion menu](../../../engineering/rewind/motion.py), fixed before collection. Move 0 keeps the tool orientation and drives straight ahead. Move 1 also corrects the observed transverse and angular errors once with unit gains. Both use an 18 mm forward target increment and no first segment. Moves 2–31 use Latin hypercube sampling with independent shuffled strata per coordinate. There are 15 draws at each scale. The table gives commanded targets, which may differ from actual movement.

| Parameter | Broad | Narrow |
|---|---|---|
| Initial duration | 1–9 commands | 1–9 commands |
| Initial axial shift | −35 to +15 mm | −35 to +15 mm |
| Forward increment | 7–30 mm | 7–30 mm |
| Centering gain | −0.25 to 1.75 | 0.8 to 1.2 |
| Direction gain | −0.35 to 1.45 | 0.6 to 1.25 |
| Side and height biases | ±6 mm | ±3 mm |
| Pitch and yaw biases | ±3° | ±1.2° |
| Attempt a second wrist fit | 8 of 15 | 7 of 15 |

The two simple references measure how much the designed motion family solves by itself. The search uses the 30 numerical draws only. Rank by most native successes on the 40 stalls, then most distinct programs with a win, then fewest total commands after the warning on winning trials, then lowest index. Commit the selected index before opening the assessment. Apply the same rule even with zero wins. No private distance, visual inspection or model feedback enters this choice.

## Endpoints and transfer

**Primary feasibility endpoint** is the number of the 40 stalled cases with at least one native win in the 32 alternatives. Report the count for the numerical draws alone, the number rescued beyond both references, the number of contributing programs and the complete distribution. Report average success for one uniform numerical draw and the selected move's in-sample count. Report early errors or interruptions. The 1,280 outcomes share only 40 histories and ten programs. Do not treat them as independent measurements.

**Transfer endpoint** is the paired change in actual success from applying the single selected move on the first qualifying warning, relative to leaving the controller unchanged. Repeat the comparison against straight and unit correction. Run 64 fresh layouts for each of the ten source programs and ten reserved controllers. Report the two panels separately. The latter tests transfer to other controllers drawn from the same historical eligibility screen. Neither panel estimates behavior of arbitrary robot code.

Apply the trigger to all starts regardless of their eventual outcome, including original wins. If it never fires, all four policies have exactly the original trajectory. When it fires, each intervention gets one attempt from that prefix. No assessment start selects a move. Charge the four methods one logical assignment each and report actual simulator work separately. Count gains and losses and report paired 95% percentile intervals over 10,000 resamples of the 64 shared layouts with controllers fixed. These exploratory intervals omit program-generation uncertainty. Constant contrasts can give degenerate intervals. No claim of superiority follows from a single panel or from the best of 32.

## Audit

Lock the plan, control programs, menu, source digests, seed lists, evaluator and environment in Git before collecting the first new layout. Bind each subsequent stage to the previous receipt. A completed record is reused on resume. An interruption with no committed outcome is recorded and retried on the identical deterministic input. An agent error is a completed attempt. Stop on mismatched prefixes or malformed evidence. Reruns for verification and rendering are separate from discovery.

A rehearsal on previously inspected validation layouts checks reset reproducibility, worker isolation, branch timing and the journal. It does not contribute to any endpoint. Report wall time, executions, commands, and representative successful and failed branches when available. Choose the first case by program ID then scene seed where the selected move wins and the first where it fails. In each, show the original and selected branches. If any numerical draw wins, also show the first winning draw by index. Any later study with DeepSeek requires a separate proposal and fresh layouts.
