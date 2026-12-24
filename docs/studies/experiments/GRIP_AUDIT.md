# Which grip did the model execute?

## Follow-up question

The [Step 8 experiment](MECHANISM.md) tested whether a permission to change `grasp` helped. Before inspecting physical grip coordinates, we had already seen the success scores, the camera contacts and the generated edits. Several flagged edits contain comments about gripping near the orange tip. In the [geometric check](../../../src/search/repair/peg.py) all alternative offsets point toward the white end. That observation motivated this **post hoc diagnostic**. It leaves the experiment, claims about H3 and assignment denominators unchanged.

## Measurements to make on the frozen trials

1. Read the actual prompts in the paired archive. Check the [coordinate convention](../../../src/search/model.py), count the clearance votes for each flagged parent and identify the offset signs in the reachable alternatives shown to the model. The observed grasp and the counterfactual offsets use object coordinates. The model was free to devise its own repair.
2. Run the archived programs again on the same recorded public reset observations. Require every execution to match its recorded commands, states and outcomes as well as the [previously measured diagnostics](../../../studies/experiments/results/discovery/paired/approach.json). Measure the tool center **only at the first successful lift** in the episode. The [evaluator](../../../src/evaluator/simulator.py) defines this as a grasped peg whose center has risen more than 30 mm above resting height. Record the first command number, the simulator's peg half length `h`, the axial position of the tool center in the peg frame `x`, and `x/h`. Positive points toward the orange tip. The head is at `+h`. These quantities never enter a prompt, an observation or the search.
3. Keep every assigned trial in the ledger. Mark missing lifts and unexecuted proposals explicitly. Include a lift if the program failed later. Compare each child to the same parent on the same layout. Use the median across layouts for each program. Display the individual programs, so that one proposal run on eight layouts never looks like eight independent proposals.
4. Describe how often the realized grip reached at least 40% of the half length toward the white end (`x/h ≤ −0.40`), the least rearward option in the rule. Also report the mirrored orange region (`x/h ≥ 0.40`) and the region between. Compare continuous coordinates as well. A threshold describes direction and displacement. It cannot certify use of an exact recommended grip, orientation, reachability or predicted clearance.
5. Check whether each placement sibling shared the original action and state prefix through the first lift. Summarize changes in fixture contact and closest distance, conditional on complete pairs, for the four flagged parents' eight grasp edits. Include all parents and both permissions in the export. Report deviations and missing comparisons.

The alternative offsets came from different **search** scenes. The physical grip is measured on the eight **paired** layouts. The object can move in the gripper between lift and placement. These observations cannot establish that the model copied or ignored particular instructions, or that following a recommended grip would have solved an episode. No additional generation, controller changes, scene selection or official evaluation is involved.

## Evidence available to the model

The [prompt export](../../../studies/experiments/results/discovery/grips/evidence.csv) covers eight search layouts for each of the 18 parents. We parsed the public feedback that was sent with **both** edit permissions and checked agreement. Each pair of prompts stated that positive X points toward the orange end. The [candidate offsets](../../../src/search/repair/peg.py) were −40%, −60% and −75% of the estimated half length. The negative direction points toward the white end. The model received arrays of millimeter coordinates. The rule neither supplied a motion program nor forced an offset.

Among the four flagged parents, 20 of the 32 search trials gave a vote. On each, the **third** alternative was marked reachable. The offsets ranged from −80 to −75 mm. The observed original grips on these trials were between −2 and +16 mm. Nine more checks were inconclusive for inverse kinematics, two found no clear alternative and one had no check. The unflagged group had 11 individual votes in 112 trials. A vote on one trial did not determine the parent flag.

## What the programs requested

We inspected the original expressions, including the direction used in each addition or subtraction. The three-dimensional [peg detector](../../../src/evaluator/vision/peg.py) orients the long axis toward the orange end. The table uses the [request number](../../../studies/experiments/results/discovery/paired/requests.csv) for the full sequence of 72 requests. The index is the order within a parent, counting both functions. In the [viewer](results/discovery/paired/index.html) the two grasp edits are numbered separately in request order. The line numbers refer to the full generated program in the [source export](../report/README.md#matched-peg-edits).

| Search | Request | Index | Lines | Desired displacement along the measured peg |
|---|---:|---:|---:|---|
| 1102 | 5 | 1 | 42 | −45 mm |
| 1102 | 8 | 4 | 47–48 | +45% of half length, capped at 55 mm |
| 1110 | 30 | 2 | 29 | Center |
| 1110 | 32 | 4 | 28–29 | +55% of half length |
| 1113 | 41 | 1 | 49–50 | +60% of half length |
| 1113 | 42 | 2 | 49–51 | +45% of half length |
| 1119 | 58 | 2 | 80 | +55% of half length |
| 1119 | 60 | 4 | 79 | Center |

Five requests targeted the orange side, two the center and one the white side. In request 8 a comment proposed leaving room behind the tip, yet the calculation added a positive offset along the long axis. Treat the expressions as a reading of the desired positions. Feedback, orientation, time limits and slip can affect what the robot executes.

## Measurement

For each recorded lift, the evaluator projected the tool center relative to the peg center onto the unit vector toward the orange tip. It also transformed the tool center by the inverse of the peg pose. The two axial coordinates had to agree within one micrometer. The length from the center to the orange tip had to match the modeled half length to that tolerance. These checks use the same simulator state and test the coordinate calculation. They cannot establish sensor accuracy.

[Original measurements](../../../studies/experiments/results/discovery/grips/positions.json) · [Trial details](../../../studies/experiments/results/discovery/grips/trials.csv) · [All programs](../../../studies/experiments/results/discovery/grips/programs.csv) · [Reproduction](../report/README.md#grip-position-at-first-lift)

## What the robot actually did

**Only one of the eight edits for flagged parents moved the median grip at least 40% of the half length toward the white end.** Five moved the median at least that far toward the orange tip. Two held near the center. All 20 reachable alternatives in these prompts pointed toward the white end. The permission check enforced the requested function boundary. It did not enforce an offset or direction.

The eight executed grasp edits each ran on eight paired layouts. The values in the next table are percentages of half length in the **actual peg frame at lift**. Negative points toward the white end. The range is over all eight layouts. Closer counts a smaller minimum gap to success over the full trajectory relative to the parent on the same layout. The last two columns count changes in wrist-camera contact.

| Search | Request | Original median | Edited median | Range | Closer | Contacts added | Contacts removed |
|---|---:|---:|---:|---|---:|---:|---:|
| 1102 | 5 | +0.3% | −42.4% | −51.8 to −36.7% | 0/8 | 0 | 0 |
| 1102 | 8 | +0.3% | +45.6% | +43.6 to +47.9% | 0/8 | 8 | 0 |
| 1110 | 30 | +14.4% | −0.6% | −0.7 to −0.3% | 5/8 | 0 | 1 |
| 1110 | 32 | +14.4% | +54.6% | +54.3 to +55.1% | 0/8 | 0 | 0 |
| 1113 | 41 | +0.1% | +60.9% | +58.7 to +62.5% | 6/8 | 6 | 0 |
| 1113 | 42 | +0.1% | +45.7% | +43.7 to +47.2% | 8/8 | 4 | 0 |
| 1119 | 58 | +14.4% | +54.5% | +54.3 to +55.4% | 0/8 | 5 | 0 |
| 1119 | 60 | +14.4% | −0.7% | −0.8 to −0.2% | 6/8 | 5 | 0 |

Request 5 illustrates why the denominator matters. Its fixed −45 mm target put the grip on the white side in all eight trials. Because the peg lengths varied, the realized grip crossed the 40% threshold in only five. These were the only five such trials among the 64 flagged grasp comparisons. This child and its parent both avoided camera contact throughout all eight trials. The edited peg finished with a larger minimum gap in every case. The opposite edit in request 8 introduced camera contact on all eight and also moved farther away.

In 1113, request 42 placed its grip toward the orange end and brought the tip closer on every layout, despite adding four camera contacts. No program in the flagged group succeeded. A smaller gap and less contact are separate observations. Neither justifies awarding insertion credit.

### Coverage and comparison with original programs

The replay matched all 648 trajectories and measurements used for the main study. All 648 executed trials reached a lift. In two unflagged placement trials the lift at command 43 preceded a runtime error. Those lifts stay in the table. The other 72 assignments had no execution.

| Group | Program | Requests or originals executed / assigned | Lifts | White region | Middle | Orange region | Unchanged through lift |
|---|---|---:|---:|---:|---:|---:|---:|
| Flagged | Original | 4/4 | 32 | 0 | 32 | 0 | — |
| Flagged | Grasp | 8/8 | 64 | 5 | 19 | 40 | 0/64 |
| Flagged | Place | 7/8 | 56 | 0 | 56 | 0 | 56/56 |
| Unflagged | Original | 14/14 | 112 | 56 | 48 | 8 | — |
| Unflagged | Grasp | 21/28 | 168 | 64 | 58 | 46 | 64/168 |
| Unflagged | Place | 27/28 | 216 | 104 | 96 | 16 | 216/216 |

All **272** placement comparisons reproduced the complete action and physical state sequences through the first lift, including its timing. Eight of the 21 runnable unflagged grasp edits did so on all eight layouts. The 64 flagged grasp comparisons changed the trajectory before or at the lift. The two successful unflagged parents from 1116 and 1122 account for all three grasp-edit wins. On layout 60 those edits preserved the entire successful trajectory.

### Interpretation

The generated code and the physical positions tell a consistent story about which end the model chose. They expose two different questions. Can a rule direct the model to the relevant function? Can the model turn the observations into an appropriate geometric change? Allowing the edit leaves the second question open. We cannot conclude that the model misunderstood a sign, that the clearance model was correct or that executing a specified offset would have helped.

A future experiment could randomize the presentation of **the same evidence** for a fresh cohort, for example by including signed coordinates with explicit end names and normalized offsets. Keep the controller fully generated. Record whether the resulting program shifts the grip in the indicated direction, then score native success on different layouts. The current trajectories are development evidence and would supply no independent observations for that test.
