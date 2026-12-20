# Can DeepSeek discover a robot controller from scratch?

[Коротко по-русски](START_RU.md) · [Запустить свою серию](LAB_RU.md) · [Pilot protocol](PROTOCOL.md) · [Diagnostic plan](OBSERVATIONS.md) · [Assignment](../test_task_evolve%20%283%29.pdf) · [Engineering reference](../joint/grip/README.md)

**Research question.** When DeepSeek writes an entire robot program, does seeing other tasks' experiments help it solve more new layouts than learning from its own task alone?

The previous **96.8%** result came from 1,982 insertions on 2,048 new peg layouts. People chose the motion family, perception tools and places to intervene. Search found effective settings. That program stays available for engineering comparisons. Neither its code nor its settings seed this experiment. We also stopped the hand-designed [multi-task controller project](../cross/PILOT.md) before registration.

## What changes

| Decision | Who makes it |
|---|---|
| Robot observations, calibrated coordinate system, public perception tools, task description and action limits | Infrastructure |
| Python functions, state, transitions, perception calls, movement and responses to failure | DeepSeek |
| Hypothesis, prediction, measurements to collect and alternative implementations to compare | DeepSeek |
| Common initial states, isolated execution, native success, budget accounting and keeping evidence | Infrastructure |
| Interpretation of earlier attempts, whether to reuse another task's idea and how to implement it | DeepSeek |
| Selection on validation layouts, assessment on sealed layouts, reporting all comparisons | Infrastructure |

The robot receives the usual low-level primitives, RGB-D estimates and joint measurements. The task-specific estimators are existing human engineering. This experiment asks about autonomous **control** discovery given that interface. A credible demonstration of learning perception from raw images would need another design.

## One experiment inside the loop

1. DeepSeek returns a complete Python policy with `act(obs)` as its entry point. Helpers, persistent state and control flow are up to the model.
2. The model can write three related alternatives inside the source. It chooses the code, parameter names, values and sensor quantities to record.
3. Isolated workers run each program on the same training layouts. The simulator scores task completion. Separate diagnostic workers reconstruct the model's measurements from public observations. Their outputs have no path to the robot or its score.
4. DeepSeek receives selected source code, observations, outcomes and matched comparisons. It can replace any part of the controller. Every returned program and rejected attempt goes into the journal.
5. The process repeats within a fixed budget. Evaluation and selection use separate layouts. Model weights stay fixed.

## Pilot scope

The pilot covers peg insertion, procedural kits, Three Piece Assembly D2 and ToolHang. Each task gets five initial requests. Two branches then receive five more requests each. One can draw on the other tasks' initial experiments. The other sees its own history only. This consumes at most **60 live requests**. One fork per task can establish feasibility and expose failures. Replication across independent model searches will be needed to estimate the general effect of transfer.

We judge success by the original simulator checks. A plausible explanation, a different program, a successful intermediate motion and an entire completed task are distinct observations. We'll report them separately.
