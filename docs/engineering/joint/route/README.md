# Can the first camera view tell the robot which grip to use?

[Trace a camera decision](../index.html#routing) · [Plan](PLAN.md) · [Main study](../README.md) · [Reproduction](../REPRODUCTION.md)

We asked whether a short peg and a long peg might need different movements. We gave the robot the ten programs that had already reached the [joint search confirmation round](../../../../engineering/joint/refine.json). A numerical search could use the initial view to pick one for the entire attempt.

**Both the camera rule and the best fixed program completed 438 of 512 new starts (85.5%).** Choosing from the camera gained three insertions and lost three. This experiment provides no reason to carry the additional selection logic into the next test.

## How the robot chose

We tested every program on exactly the same 256 additional calibration layouts. Each program got one attempt per layout. Using the first camera view, we measured the peg, the two headings, the required turn, the planar travel distance, the opening height and its lateral offset. The [tree search](../../../../engineering/joint/route/tree.py) could use any of the eight measurements. It favored simpler trees when the gains were small.

The final [decision](../../../../engineering/joint/route/selection.json) used one measurement.

| First view | Choice for the entire attempt |
|---|---|
| Peg length at most 216.4 mm | Program 0, the earlier strong controller with recovery |
| Longer peg | Program 9, trial 36 from extra tuning |
| Incomplete measurements | Program 0, because all eight inputs are set to zero |

These are measured lengths rounded to 0.1 mm. On calibration the first branch included 160 layouts, 17 of which had incomplete measurements. The competing **fixed** strategy always used program 9. It had access to the same calibration results and also kept recovery.

| Maximum number of decisions along a path | Wins when fitted on the full panel | Wins on folds excluded from the fit |
|---|---:|---:|
| 0, fixed program | 217/256 | 217/256 |
| 1 | 220/256 | 214/256 |
| 2 | 220/256 | 214/256 |

We chose between depths 1 and 2 using four-fold cross-validation. The fixed program remained the comparison regardless of which depth won. Even with hindsight, choosing among these ten programs could solve only 222 of the calibration layouts. That left five possible gains over the best fixed program on this panel.

## What happened on the 512 test layouts?

| Deployed decision | Test layouts | Camera rule wins | Fixed program wins |
|---|---:|---:|---:|
| Program 0, including 25 incomplete views | 320 | 270 | 270 |
| Program 9, longer measured pegs | 192 | 168 | 168 |
| **Total** | **512** | **438** | **438** |

The 95% paired interval for the difference was −1.0 to +1.0 percentage points. All six changes occurred where the camera chose program 0. See the [first gain on layout 203](../index.html?decision=203#routing) and [first loss on layout 92](../index.html?decision=92#routing). Both programs missed all 25 incomplete views.

For each start we also ran the chosen component directly from the same camera frame and physical reset. **All 512** attempts matched the camera program's commands, states and outcomes. When program 9 was chosen, the fixed and direct runs were the same program and shared one result.

The camera rule won one more layout on balance than the original trial 14, with six gains and five losses. It gained 35 and lost one compared with the earlier strong program. The selector study used 4,096 assigned attempts and 3,904 actual executions including calibration. Three interrupted attempts were restarted. There were no program faults.

The original controller study and this extension share a test panel. Neither used the outcomes to fit the selection rule. Only the comparison with the calibrated fixed program gives both sides the same additional training. This test covers a single rule in one task. We used no more DeepSeek calls.

## Evidence

- [Read the eight camera measurements](../../../../engineering/joint/route/geometry.py) or inspect the [library](results/library.csv).
- Check [calibration](results/calibration.csv), the [decisions on each test layout](results/test.csv), [paired counts and intervals](results/summary.json) and [collection costs](results/cost.csv).
- Compare the [camera program](results/adaptive.py.txt) with the [fixed program](results/fixed.py.txt). The [reproduction guide](../REPRODUCTION.md) shows how to verify their identities.
