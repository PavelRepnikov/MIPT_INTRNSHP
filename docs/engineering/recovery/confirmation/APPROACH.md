# How close were the repaired motions to inserting?

This is a post-result measurement of **recorded commands**. We decided to make it after seeing the [paired outcomes](../../../../engineering/recovery/confirmation/results/summary.json), [camera groups](../../../../engineering/recovery/confirmation/sensors/summary.json) and [three changes in success](../../../../engineering/recovery/confirmation/trajectories.json.xz). The original program faulted after lifting on the two starts that became insertions. It also inserted once where the perception change reached the aperture but missed. These observations motivate looking at the distance remaining on the 294 other cleared faults and on the lost win. We have not measured these distances.

## Which recordings?

Take all 2,048 new starts in order. Include all 296 starts with an original controller fault and all 15 with an original insertion. Take all four recorded trajectories on each of these 311 starts. Omit starts selected solely by outcomes of a revision. This excludes the four gains of each larger rewrite on previously clean misses. The [full table](../../../../engineering/recovery/confirmation/results/episodes.csv.xz) retains those outcomes. The earlier discovery layouts play no role.

Use the same [evaluator measurement](../GEOMETRY.md) as in the main experiment. Replay the stored commands against the original public resets. Verify the simulator configuration, physical states, milestones, outcomes and delivered frames. Save the peg head coordinates relative to the opening after each command, the opening radius and the peg half length. Do not execute a generated program or make a model request. No measured quantity is available to the controllers. These observations have no effect on a decision, estimate or test.

## What to report

For every trajectory compute the first command of closest approach to native success. At that command report the distance in millimetres and its depth, lateral and vertical components outside the allowed region. A zero distance must coincide with the recorded native insertion step. Record the first aperture event, any depth match, any transverse match and whether both occurred at different times without success. Verify the identical physical prefix when the perception change continues a faulting motion.

Summarize for each program on the original faults and original wins, with a separate breakdown of faults by initial estimate availability. Give counts reaching the aperture and inserting, and the minimum, median and maximum gap for failures to insert. Report the two conversions and the one regression by start number. Do not infer the cause of an outcome from these distances. The larger rewrites change several functions. Even the perception change can affect several parts of the motion. Comparing an interrupted program to one allowed to run longer also changes the time available to approach the goal.

No new panel, tuned threshold, significance test or change of the [registered pass condition](PLAN.md) is involved.
