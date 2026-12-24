# Before the push

[Watch matched attempts](index.html) · [Read the paper](joint.pdf) · [Review the plan](PLAN.md) · [Reproduce the study](REPRODUCTION.md) · [Check the records](../../../engineering/joint/check.py)

> **Latest follow-up** · On [2,048 new layouts](grip/README.md), choosing the pickup from the first camera view improved the timing winner from 1,951 insertions to **1,982 (96.8%)**. [Inspect the learned pickup](grip/index.html), [read the companion paper](grip/grip.pdf) or [run the chosen controller](grip/REPRODUCTION.md#run-the-validation-choice-on-example-layouts). The earlier results below explain how we reached the timing controller.

The task is to put a long peg through a square opening in 100 commands. The fingers can hold the peg in several places. A grip near the middle can bring the wrist camera housing too close to the fixture. Gripping farther back leaves more room but amplifies small errors in angle at the tip. **We let the search change the grasp, approach and alignment together.**

**The selected program completed 958/1,024 insertions (93.6%)** on an independent test. Our previous strong program completed **786 (76.8%)** on the same starts. We gained 179 wins and lost seven. The improvement was **16.8 percentage points**, with a paired 95% interval of +14.4 to +19.2.

The robot grips the peg 58 mm behind its estimated center and measures it again after lifting. If it cannot find the opening, it tries to infer the square from depth images taken during pickup. Just before the push, it estimates how far the tip is from the intended axis. At **9 mm or more**, it can adjust for up to eight commands and remeasure the peg. [Follow the decision](index.html#timing) or [run the chosen controller](REPRODUCTION.md#export-and-execute-the-chosen-controllers).

| On the same 1,024 fresh layouts | Completed | Rate |
|---|---:|---:|
| Earlier strong program | 786 | 76.8% |
| Joint search and extra tuning, trial 14 | 829 | 81.0% |
| Trial 14 with the opening repair | 897 | 87.6% |
| Add a fixed five-command delay | 943 | 92.1% |
| Instead wait up to five commands using a 3 mm threshold | 943 | 92.1% |
| Use the selected timing rule in place of either delay | **958** | **93.6%** |

These last three programs all start from the same repaired trial 14. Simple delays captured most of the timing improvement. The learned rule added 15 more wins on balance. It changes several things together, including the wrist measurements, the target while waiting and the speed of the push.

We designed this last [timing experiment](pace/README.md) after seeing earlier results and locked our choice on a separate validation set. The test compares fixed programs on one simulated task. The first experiment below answers a different question about search with equal resources.

## Which search should we use?

We ran ten groups on ManiSkill 3 `PegInsertionSide-v1`. Each group started with one program. Each method had 19 positions on 16 layouts. The best three different programs competed on another 32 layouts. That gives every method 400 attempts to select one winner. We tested the 30 winners on the **same 128 new layouts**. The resulting 1,280 attempts per method reuse those layouts across groups.

| Search method | How it spends the budget | Test wins | Success |
|---|---|---:|---:|
| Joint | Try each of three DeepSeek proposals as a whole. Try changes across all three stages. | 1,004 | 78.4% |
| One stage | Build up the same proposals one stage per position. Keep intermediate changes even if they score zero. Continue with single-stage edits. | 824 | 64.4% |
| Numerical | Draw three starting strategies from a distribution we designed using earlier geometry work. Use the same joint mutations. | 970 | 75.8% |

Joint search gained 219 insertions and lost 39 against one-stage search. The difference was **+14.1 percentage points** with a 95% interval of +2.4 to +28.4. Six groups improved, one tied and three got worse.

Compared with numerical search, joint search gained 87 and lost 53. The difference was **+2.7 points** with an interval of −3.4 to +8.8. Each method won five groups. These results leave the added value of DeepSeek uncertain once we supply the program structure and a good numerical search space.

![Screening curves and test results for each search group](plots/search.png)

### What happened inside a search?

Open [group 7 at position 5](index.html?group=7&method=joint&slot=5&screen=1#screenPatterns). Each column in the grid holds a training layout fixed. Green means success.

1. Position 4 tried a complete DeepSeek strategy. It inserted 4 times in 16 attempts. The other method tried the same program in position 6.
2. Position 5 moved the minimum grip offset to 56 mm, increased the gap before insertion and shifted the aim down. It gained nine wins and lost one, reaching 12/16.
3. [Position 13](index.html?group=7&method=joint&slot=13&screen=1#screenPatterns) used a 50 mm minimum, a 45 mm gap and one wrist update. It scored 13/16 on screening and 30/32 on validation. On the new layouts it won 106/128. The one-stage search retained the earlier proposal and won 26/128.

The [paired replay](index.html?case=group-7&measure=peg_n#replays) lets you follow the force on the peg after **First entry**. The [group 10 example](index.html?case=group-10&measure=peg_n#replays) goes the other way.

Groups 6 and 7 contributed 132 of the net 180 gains. Across all groups, the joint and one-stage winners brought the tip into the opening 1,133 and 1,136 times. They then failed to finish 129 and 312 of those attempts, respectively. All 30 programs lifted the peg on every layout. **Finishing the push accounted for most of the difference.**

These observations are exploratory. Each method tests a different schedule of edits. Over the ten searches, joint search tried 190 distinct sets of motions, one-stage search tried 177 and numerical search tried 190. Counting only the different patterns of solved layouts gave 108, 67 and 109. We count within a group and add the counts. Matching on 16 starts says little about what happens elsewhere. See the [screening records](results/screening.csv) and [group diagnostics](results/group_mechanics.csv).

## Which program did we pick?

The equal-budget comparison stops at the 30 validation winners. To select a program to run, we gave joint search more attempts, four new DeepSeek requests and access to our [strongest earlier controller](../../studies/experiments/SQUARE.md). This second experiment cannot tell us which search method is best.

We compared the ten joint winners and the earlier controller with recovery on 32 new layouts. DeepSeek saw the settings and aggregate scores for those 11. Its first new proposal, [trial 11](index.html?trial=11#refinement), scored 28/32. All nine challengers that reached confirmation were that proposal or its descendants.

We [chose trial 14](../../../engineering/joint/refine.json) among the challengers on 64 confirmation layouts. It won 48, one fewer than the earlier program with recovery. We committed to testing the best challenger regardless of the reference score.

- **Grasp** the peg 58 mm behind its estimated center. Both the proposed 31% and the mutated 29% of half length fall below the 58 mm minimum on every accepted measurement. That numerical edit has no effect on the target.
- **Carry** for 16 commands instead of the proposal's 14. Settle for 18. Aim 49 mm short of the opening before driving.
- **Measure** how the peg sits in the fingers again just before command 74. Keep the last estimate if the fit fails. The chosen lateral and vertical corrections are +0.6 mm and +0.8 mm.
- **Push** from command 82 with a 13-command ramp. The [earlier fallback](../rewind/README.md) can take over if a camera warning arrives by command 80.

## Did the selected controller beat the previous one?

[Trial 14](index.html?trial=14#refinement) completed **437/512 (85.4%)**, compared with **404/512 (78.9%)** for the earlier controller. The difference was +6.4 percentage points, with a paired 95% interval of +4.1 to +8.8. It gained 37 insertions and lost four. Watch a [gain](index.html?case=gain#replays), a [loss](index.html?case=loss#replays) and a [shared failure](index.html?case=miss#replays). The initial search program completed 46/512.

### Why test the grip and the wrist update together?

We changed only these two features in four versions of trial 14. They all kept its approach, target corrections and fallback.

| Grip | No late update | One late wrist update | Net change |
|---|---:|---:|---:|
| Initial grasp | 49 | 52 | +3 |
| Selected grasp | 48 | **437** | **+389** |

On **345 layouts** the selected combination was the only one of the four that worked. The wrist update helped much more with the selected grip. The difference between its effects at the two grips was +75.4 percentage points (95% interval +71.5 to +79.3). This interaction concerns the entire grasp setting, which includes pinch height. The prior controller also has a rearward grip and a wrist update. It already solved 310 of those 345 layouts. The comparison with the prior tells us how much better the new recipe performs in practice.

Take [layout 2](index.html?compare=no_refit&layout=2#featurePair). All four versions lifted the peg by command 37. The versions with the initial grip entered the opening on command 87 but never finished. The selected grip without the update missed the opening. The complete program first differed from that version on command 74, entered on 87 and succeeded on 94. The video links keep this layout and the selected controller fixed.

Restoring just the initial approach gave **441/512**. The selected approach gained four and lost eight against that version, a difference of −0.8 points (95% interval −2.1 to +0.6). That leaves its contribution uncertain. We kept the registered choice. Disabling recovery left all 437 wins and 75 misses unchanged. The camera observer registered no qualifying warning by command 80. The selected push normally starts two commands after that deadline. All 512 action sequences and physical states were identical with recovery removed.

### Where did the other 75 attempts end?

On 25 layouts the robot lifted the peg with no target for the opening. Another 23 reached lift with a target and failed to enter. On 19 the tip entered but did not advance far enough. Eight had no recorded grasp. Neither the camera nor the peg pressed against the fixture above one newton through all five final commands in any of these misses. The [opening](aperture/README.md) and [timing](pace/README.md) studies look at different parts of this problem.

[Compare all programs](index.html#compare) · [Paired counts and intervals](results/comparisons.csv) · [Failure diagnostics](results/mechanics.csv)

## Three follow-up questions

1. **Should the first camera view pick a program?** We tried ten controllers on 256 calibration layouts. The learned rule chose between the prior with recovery and another challenger based on measured peg length. On the original 512 test layouts it gained three and lost three against the best fixed choice. Both finished **438/512**. [Inspect the rule](route/README.md).
2. **Can the robot target an opening it initially missed?** The [camera repair](aperture/README.md) raised trial 14 from **437 to 453 wins** on those 512 layouts. The program repeated every command and physical state on all 487 starts that already had a target. On the independent 1,024, the repair added 68 wins relative to trial 14, with no losses. Of those 68, 63 also worked when the edge estimator saw only the first image.
3. **Is the tip ready for insertion?** On [1,024 new starts](pace/README.md), the selected timing rule gained 62 and lost one against the repaired trial 14. It kept the 100-command budget. The paired improvement was **6.0 points** (95% interval +4.6 to +7.4). Of the 66 remaining failures, 56 defeated all seven programs.

## What the robot and the optimizer know

DeepSeek proposed 13 integer settings and a short explanation. The [compiler](../../../engineering/joint/policy.py) put those settings into an existing Python controller. The [optimizer](../../../engineering/joint/evolution.py) varied the settings and ranked programs by completed insertions, then faults, total commands on wins and earlier position. We designed the program family, camera geometry, recovery behavior, permitted ranges and prompts using prior work. People also chose which failure patterns to study. No one edited the generated settings or picked the winners by watching the test.

The isolated controller receives calibrated RGB-D images and joint measurements. It has no access to the simulator, layout identifier, other attempts or score. Each attempt begins from reset. Only native insertion counts. Contact forces and simulator tip coordinates are available to the evaluator for checks and analysis.

The intervals use 10,000 paired bootstrap draws. For search methods we resample groups and layout columns independently. For a fixed program we resample layouts. Intervals are unadjusted. This is one simulated task and ten searches. Generalization to another task or a physical arm remains open.

## Cost

| Experiment | Assigned attempts | Actual simulations | Active minutes¹ |
|---|---:|---:|---:|
| [Search, extra tuning and test](results/cost.csv) | 23,744 | 22,720 | ≥411.8 |
| [Camera selector](route/results/cost.csv) | 4,096 | 3,904 | ≥69.8 |
| [Opening repair](aperture/results/cost.csv) | 1,608 | 1,608 | ≥45.2 |
| [Push timing](pace/results/cost.csv) | 10,240 | 10,240 | ≥186.9 |
| [First-image comparison](aperture/schedule/assessment.json) | 105 | 105 | 1.7 |
| **Total** | **39,793** | **38,577** | **≥715.6** |

¹ Collection time excludes analysis, illustration and verification. We rounded incomplete times down. Interrupted sessions leave lower bounds. The studies reused 1,216 exact duplicate program and layout pairs within stages. We charged each repeated position to its search. Twelve interrupted attempts without complete results were restarted. No recorded program faults occurred. Completed runs used 3,657,964 commands.

The search made **34 DeepSeek Flash requests**. All 34 supplied valid strategies. The logs record 29,278 input tokens, 4,529 output tokens and 36.4 seconds of provider time. All follow-ups ran without further model requests.

The later [pickup test and setting comparisons](grip/results/cost.csv) added 27,340 assignments, 20,684 simulations and 1,962,837 commands. Across both papers the combined totals are **67,133 assignments, 59,261 executions and 5,620,801 commands**, with 28 interrupted attempts restarted, zero recorded program faults and at least 995.4 minutes of active collection. The [separate reproduction exercise](../../../engineering/joint/grip/rehearsal.json), diagnostic replays and tests of the software are outside these totals.

Use the [reproduction guide](REPRODUCTION.md) for a standard-library recount, evidence restoration, individual controller runs and a fresh search without a model key. The [offline viewer](index.html) works from the checkout with the accompanying video and results directories.
