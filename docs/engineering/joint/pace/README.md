# Can the robot tell when it is ready to push?

[Inspect the estimated tip position](../index.html#timing) · [Plan](PLAN.md) · [Main study](../README.md) · [Reproduction](../REPRODUCTION.md)

We kept the grasp and the [opening repair](../aperture/README.md) fixed. The robot still gets 100 commands. With 19 left, should it start pushing immediately, take a fixed pause, or spend time aligning only when its sensors suggest a problem?

**The strategy selected on validation completed 958/1,024 (93.6%)** on the independent test. Starting the push on schedule completed 897 (87.6%). Both simple waits completed 943 (92.1%). Timing mattered. A fixed delay already captured 46 of the 61 extra insertions on balance.

## Why we tried this

The original challenger, trial 14, had a complete initial measurement on 239 of the 256 [camera calibration layouts](../route/README.md). It succeeded on 215. For each of the 24 misses, we found one unused success with a similar measured peg length and width. We replayed those 48 attempts, checking the recorded physics states and reconstructing the robot's own estimate of the tip.

Just before command 82 the robot calculates the sideways and vertical distances of the tip from the desired axis. We take the larger absolute distance. This is a prediction from the wrist measurement, the peg size and the joint positions. It can be wrong if the peg slips.

| Before command 82 | Misses | Matched successes |
|---|---:|---:|
| Median estimated offset | 30.7 mm | 3.1 mm |
| Offset at least 20 mm | 18/24 | 0/24 |

We examined several thresholds and command times. The numbers above motivated the experiment. We reused these cases for screening, so their scores cannot estimate performance on new layouts.

## How we chose the timing

The controller with the opening repair is called the **parent**. Its usual push begins at command 82. The two fixed comparisons use its 13-command ramp. One waits five commands first. The other waits only while the offset exceeds 3 mm and for at most five commands. If there is no target or recovery has already taken over, the parent retains control.

We gave the search 15 random draws and 18 numerical mutations. A rule could decide when to intervene, whether to take another wrist measurement, how to move while waiting and how quickly to drive. We supplied the decision structure and bounds. There were no additional DeepSeek calls.

All 36 programs tried the 48 development cases. The three controls and the top four generated strategies then faced 192 fresh validation layouts. We recorded the best generated rule and the overall choice **before** the test. [Inspect every trial](results/trials.csv).

[Strategy 9](../../../../engineering/joint/pace/selection.json) won on **184/192 validation layouts**, compared with 176 for the parent and 182 for each simple delay. It came from a numerical draw. The best two mutations in screening scored 36/48 there but scored 174/192 and 175/192 in validation. The validation winner was both the best generated strategy and the best overall. Those two exports are byte-identical.

The strategy leaves the parent alone if the estimated error is under **9 mm**. Otherwise it can use the last 19 commands differently.

1. Try to measure the peg again from the wrist. Keep the last grip estimate if that fails. Shift the aim another +0.8 mm sideways and +0.4 mm vertically.
2. While the larger absolute error exceeds **8.1 mm**, adjust the alignment. Move the waiting target back 1.875 mm per command for up to eight commands, with a lateral and vertical correction gain of 1.5. If still waiting at command 86, try another wrist measurement.
3. Start the push as soon as the error is within tolerance or at command 90, whichever comes first. The target moves inward over ten commands. The robot still has the same 100-command limit.

These are requested targets. The robot can lag behind them. In particular, a 15 mm change to the target does not imply the peg physically moved back by 15 mm.

## Independent test

This follow-up was designed after observing part of the earlier study. Its 1,024 layouts are disjoint from all earlier registered panels. All seven programs tried the same starts. Each layout number here refers to this independent panel.

| Program | Wins | Rate |
|---|---:|---:|
| Prior controller | 786 | 76.8% |
| Prior plus opening repair | 842 | 82.2% |
| Trial 14 | 829 | 81.0% |
| Parent, trial 14 plus opening repair | 897 | 87.6% |
| Parent with a five-command wait | 943 | 92.1% |
| Parent with the simple feedback rule | 943 | 92.1% |
| **Learned timing, strategy 9** | **958** | **93.6%** |

| Learned timing compared with | Gains | Losses | Percentage points, paired 95% interval |
|---|---:|---:|---|
| Parent, primary comparison | 62 | 1 | +6.0 [+4.6, +7.4] |
| Fixed delay | 19 | 4 | +1.5 [+0.6, +2.4] |
| Simple feedback | 18 | 3 | +1.5 [+0.6, +2.3] |
| Prior controller | 179 | 7 | +16.8 [+14.4, +19.2] |
| Prior plus opening repair | 123 | 7 | +11.3 [+9.3, +13.4] |

The paired gains and losses matter. The two waits have identical totals but solve different layouts. They share 941 wins, and each wins two that the other misses. The learned rule beats both by 15 net wins. It also forfeits three or four of their successes. We changed several settings at once, so the extra gain cannot be assigned to any one of the new wrist readings, target adjustments or ramp speed.

The whole timing study used [10,240 simulations and 980,520 commands](results/cost.csv). Active collection time was at least 186.9 minutes. Two interrupted attempts in the search restarted. All 7,168 test attempts completed without a program fault or interruption.

![Insertion rates by estimated offset](../plots/alignment.png)

## What actually changed?

All three timing variants matched the parent's recorded commands and physical states through command 81 in **3,072/3,072** comparisons. The learned rule took over on 137 layouts. It won 100 of them. The other 887 attempts followed the parent throughout. Recovery never took control.

- At **20 mm or more** of estimated error, the parent won 6/102, both simple delays won 52/102 and the learned rule won **68/102**. All 62 gains over the parent were here.
- Below 20 mm the learned rule gained no wins and lost one. Three more starts had no usable target. None of the four versions solved them.
- The robot got a usable wrist estimate on 124 of 137 checks at command 82. When it checked again at command 86 it got 73 of 86. The push began between commands 83 and 90. On 42 attempts the estimated error was still above tolerance when the waiting time ran out. Ten of those pushes worked.

A [separate replay](../../../../engineering/joint/pace/decisions.py) reconstructed the learned motion from the public observations. It matched **all 2,097 commands** from activation through the end of those 137 attempts. The original error uses the parent's aim. Once active, the rule also shifts its desired axis, so some difference between consecutive estimates can come from the target change. Inspect the [recorded readings](decisions.json).

![Estimated offset before the push and physical distance to completing the task](../plots/decisions.png)

**[Layout 91](../index.html?timing=91&decision=85#paceInspect)** was the first gain. The estimated error fell from 25.6 to 5.5 mm. The learned rule waited three commands and pushed at 85. The parent reached the opening at 86 but never finished. The learned rule reached it at 89 and [finished at 94](../index.html?case=pace-drive-gain&step=94#replays).

**[Layout 400](../index.html?timing=400&decision=83#paceInspect)** was the only loss. The estimate was 5.7 mm after a single correction. Both programs entered on command 86. [Only the parent finished](../index.html?case=pace-drive-loss&step=94#replays). Both simple delays solved both examples.

## What still went wrong?

All 66 misses ran out of time. All seven programs missed on 56 of those layouts. The links show the first shared miss of each kind with and without learned timing.

| Last milestone or missing measurement | Misses |
|---|---:|
| [No grasp recorded](../index.html?case=pace-drive-miss-no_grasp#replays) | 9 |
| [Lifted without a target](../index.html?case=pace-drive-miss-missing#replays) | 3 |
| [Lifted with a target but never entered](../index.html?case=pace-drive-miss-no_entry#replays) | 35 |
| [Entered but did not finish](../index.html?case=pace-drive-miss-short#replays) | 19 |

On 23 misses the peg pressed against the fixture above one newton for all five final commands. The camera housing never showed this pattern on a miss. These are measurements from the evaluator. Neither the controller nor the search had access to them.

The wrist measurement before command 74 failed on 28 attempts with a target. **All 28 missed**, including nine with no recorded grasp and 19 that lifted without ever entering.

### Did the peg fall out?

We [replayed the shared pickup](../../../../engineering/joint/pace/retention.py) on all 1,024 layouts. The simulator still detected a grasp on all 19 lifted cases at each of five checkpoints. By command 74 the median gap between the fingers was 45.2 mm. On the nine attempts with no grasp the median gap was zero. In eight of those nine attempts a camera fit still succeeded just after the attempted lift. Seeing a peg does not guarantee that the fingers hold it.

| Before command | Fits accepted on the 19 lifted cases | Median downward tilt in the hand | Median tilt on 958 successes |
|---|---:|---:|---:|
| 46, after lift | 19 | 6.9° | 2.0° |
| 61, during transport | 6 | 15.3° | 3.6° |
| 74, wrist update | 0 | 16.9° | 3.4° |
| 82, timing decision | 0 | 16.9° | 3.4° |

Just before command 82 all 19 tips were between 48.4 and 76.3 mm below the opening, with a median of 53.2 mm. The [wrist estimator](../../../../src/evaluator/vision/peg.py) rejects fitted surface normals inclined by more than about 15.2° from its prediction. That is consistent with the pattern. Other checks in the estimator can also reject a fit.

The [five checkpoints](retention.csv) are an exploratory diagnostic. A fit at each checkpoint uses the original estimate at closure independently. Only the measurement at command 74 is part of the controller's scheduled wrist update. The gap comes from the robot's joints. The grasp flag, angle of the peg relative to the hand, and tip position use private evaluator data. The [next experiment](../grip/PLAN.md) tests whether the search can learn different pickups for larger pegs and long reaches.

The offset and failure breakdowns are exploratory. The primary comparison is learned timing against the parent. The other comparisons help distinguish the effects of timing, a simpler delay and the missing-target repair. Each interval comes from 10,000 paired bootstrap draws over layouts with no adjustment for multiple comparisons. We ran one timing search.

## Evidence

- Read the [controller](../../../../engineering/joint/pace/controller.py), [proposal and selection rules](../../../../engineering/joint/pace/search.py) and [locked choice](../../../../engineering/joint/pace/selection.json).
- Verify the offset from the [development](development.json) and [independent](observations.json) replays. The [replay code](../../../../engineering/joint/pace/probe.py) reconstructs the parent's observations without passing simulator state to a robot.
- Check [paired outcomes](results/test.csv), [the groups in the figure](results/alignment.csv), [intervals](results/summary.json) and [costs](results/cost.csv).
- The [validation choice](results/preferred.py.txt) and [best generated rule](results/learned.py.txt) are executable in the [evaluator sandbox](../REPRODUCTION.md#export-and-execute-the-chosen-controllers). The [fixed wait](results/wait.py.txt) and [simple feedback](results/feedback.py.txt) are available for comparison.
