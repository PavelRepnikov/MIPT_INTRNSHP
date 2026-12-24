# How close did a repaired program get?

**Post-result diagnostic.** We specified this measurement after reading the primary assessment and its milestone counts. All 725 starts where context cleared a fault ended at the horizon. Of these, 364 involved a lift and 65 met the [evaluator's aperture check](../../../src/evaluator/simulator.py). The latter allows a shallower approach than the native success rule. Neither measure establishes how close a trajectory was to insertion.

Use the published assessment recordings only. For each of the three feedback conditions include every matched start where applying the recorded decision changed a parent controller fault to a clean outcome. Include the two original trajectories, from the parent and the deployed revision. Also include every observed native insertion in the four original candidate columns, including rejected proposals. For a revision insertion, include the parent trajectory on that same start. Deduplicate identical record addresses. The original arms can share starts. Do not pool them into extra independent observations.

## Measurement

Replay recorded actions with the original reset frame and simulator. Use the existing [recording checker](../../../src/evaluator/recording.py) to match the public reset, layout, commands, all state hashes, termination and progress milestones. Run no candidate programs or model calls. No measurements from this diagnostic may change selection or any endpoint.

Use the existing [distance to the native success set](../../../studies/report/approach.py) at each post-action step. In the opening coordinate frame, the three violations in metres are

* The positive part of `−0.015 − x` for the peg head's depth.
* The positive parts of `abs(y) − r` and `abs(z) − r` for lateral and vertical alignment, with the simulator's hole radius `r`.

Take the Euclidean length of the three violations and convert to millimetres. Verify that zero distance agrees with native success at each step. This distance describes the peg head alone. It cannot establish that the peg fits along its length or that a collision-free motion is possible. Count steps meeting the native depth condition and the transverse conditions separately, then check whether they coincided. Keep the first minimum in case of a tie. Use the unrounded numbers for comparisons.

## Comparisons

* For each condition report how many cleared starts got closer, stayed tied or got farther from the success set. Compare the best step of the parent with the best of the revision both over its full duration and through the same number of accepted commands as the parent. Exclude empty or incomplete matched prefixes from those comparisons. Report zero-command original faults separately. A longer episode allows more chances to improve.
* Report the number with any depth match, any transverse match, both at different times, or neither. For the 65 context recoveries meeting the aperture check, report the smallest remaining depth shortfall **while aligned inside the aperture**, as well as overall closest approach. Keep the number of distinct programs visible. Isolate the same counts for continuations that repeated the entire original action and state prefix.
* Verify every original insertion and give the first minimum's command index. On the two gains from the rejected masked proposal, report the parent gaps as an illustration. These wins came from parent misses. They are outside the cleared-fault analysis.

These are selected, observational trajectories. An improvement after a failure can reflect merely having more actions available. No further significance tests or parameter fitting are planned.
