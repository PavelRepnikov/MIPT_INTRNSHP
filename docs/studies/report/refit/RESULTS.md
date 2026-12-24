# Which observation changed the insertion?

[Experiment plan](README.md) · [Paired replays](index.html) · [Program scores](results/programs.csv) · [Contrasts](results/summary.json) · [Sealed journal](../../../../studies/report/refit/evidence/development.json)

This development experiment used every selected peg program from phase-only evolution (B) and fresh sampling (E). It followed the main study. We hid specific return values inside the generated `place` function. All other code, including access to the original perception and stored memory, stayed available.

## Native results

Each cell represents 30 searches × 108 development layouts. An identical program on the same layout uses one recorded execution across conditions.

| What was hidden in placement | B wins | E wins | B sequences changed | B wins lost | B wins gained |
|---|---:|---:|---:|---:|---:|
| Nothing | 120 | 39 | 0 | 0 | 0 |
| Held peg | 27 | 39 | 558 | 98 | 5 |
| Opening | 120 | 39 | 60 | 0 | 0 |
| Both | 27 | 39 | 600 | 98 | 5 |

Hiding the held peg left B at 3,021 lifts and 53 faults. Entries dropped from 836 to 721. None of the 98 lost wins became a program error. Eight B selections contained a call affected by this mask. Four had more successes with the estimate, 26 tied and none had fewer. The paired mean for full minus hidden was **+2.87 percentage points**, with nominal 95% interval [−0.26, 6.00]. Leaving out one repetition at a time gave [1.69, 2.97]. The E assignments did not change native outcomes. The B–E difference in dependence therefore had the same estimate and interval.

## A correction that can help or hurt

In repetition 17, [the selected code](videos/a84d40a39191a5b4-0.py.txt) takes wrist measurements on placement ticks 0, 4, 8 and 12. Given a valid fit, it computes the object's pose relative to the gripper from simultaneous estimates. It then recalculates both the pre-insertion target and the insertion target. [The masked version](videos/ba18ec4910e96923-0.py.txt) makes the same call but receives no pose. [The parent](videos/88feafaf3a770067-0.py.txt) has a different placement routine.

| Development layout | Original | Held estimate hidden | First different command | Tip entered on both |
|---|---|---|---:|---:|
| [0](index.html?run=17&layout=0&other=hide_peg) | [Success at 93](videos/a84d40a39191a5b4-0.mp4) | [Horizon at 100](videos/ba18ec4910e96923-0.mp4) | 78 | 88 |
| [57](index.html?run=17&layout=57&other=hide_peg) | [Horizon at 100](videos/a84d40a39191a5b4-57.mp4) | [Success at 93](videos/ba18ec4910e96923-57.mp4) | 78 | 89 |

Both versions lifted at command 41 on both layouts. The same apparent intermediate success preceded opposite outcomes. In all 108 comparisons for this program, **42** layouts succeeded only with the measurement and **two** only without it. The [case rule](CASES.md) also preserves the first comparison, first regressions against the parent and zero-win searches. The viewer highlights the repetition with the most wins lost to the mask. All five edits and 51 verified films are available.

## What the edits changed

The [five parent comparisons](results/parents.csv) went from 25 to 117 wins. Removing the held estimate in both versions reduced the difference to 14 versus 24. Repetitions 7, 17 and 21 gained 18, 48 and 26 net wins with the estimate. Repetition 10 had no successes. In repetition 24 the parent already used the estimate successfully. Its child solved three new layouts and lost three.

The follow-up assigned 8,316 runs across 77 distinct programs and recorded 8,315 in 3,143 active seconds, with zero new model calls. A [GPU interruption](../../study/DEVIATIONS.md) cost one layout for E in repetition 22. All four conditions in that case used one identical source and received the same zero.

The program comparison identifies a dependency on the returned value. It cannot establish the accuracy of the pose, the value of the aperture estimate elsewhere in the program, or how often a new model run can learn an effective correction. A future study should measure whether feedback about changes in the estimated grasp helps new independent searches learn when to use this observation.
