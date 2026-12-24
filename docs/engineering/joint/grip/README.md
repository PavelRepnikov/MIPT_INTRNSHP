# When should the robot change its pickup?

[Interactive viewer](index.html) · [Companion paper](grip.pdf) · [Run the program](REPRODUCTION.md#run-the-validation-choice-on-example-layouts) · [Search plan](PLAN.md) · [One-setting comparisons](ablation/PLAN.md) · [Reproduction guide](REPRODUCTION.md) · [Previous timing experiment](../pace/README.md)

**The chosen program completed 1,982 of 2,048 insertions (96.8%).** Giving the robot a second way to pick up the peg reduced failures from 97 to 66 on the same starts. It recovered 40 misses but gave up nine successes. The improvement over the timing controller was **1.51 percentage points** with a paired 95% bootstrap interval of **+0.88 to +2.20**.

The change is simple. On large pegs or long reaches, move the fingers 13 mm closer to the center and lift 8 mm less. Keep everything else. The camera, joint measurements and earlier program were available to the robot. We used the simulator's internal measurements only to study the motion afterwards.

## What did we compare?

| Program | Validation wins / 512 | Test wins / 2,048 | Test rate |
|---|---:|---:|---:|
| Earlier controller from before joint tuning | — | 1,639 | 80.0% |
| Timing winner | 489 | 1,951 | 95.3% |
| Best fixed pickup, identical to the timing winner | 489 | 1,951 | 95.3% |
| Switch by volume | 496 | 1,976 | 96.5% |
| **Switch by volume or reach** | **497** | **1,982** | **96.8%** |

Compared with the earlier controller, the change was **+16.75 points** (95% interval +15.04 to +18.46). That comparison includes joint optimization, camera repair and push timing. We can attribute **+1.51 points** to the pickup rule added on top of the timing winner. The previous timing study scored 93.6% on a different sample. Its 1,024 layouts helped design this follow-up and are excluded from the new panels.

The paired intervals resample complete layouts 10,000 times. They describe variation over layouts for fixed programs. The test does not measure variability across independent search seeds, compare model providers or establish performance on hardware.

## What the camera decides

The robot has 100 commands to pick up a peg, turn it and push it through a square opening in ManiSkill 3. One of the hardest failures begins **before the push**. A long peg can turn in the fingers during transport. The robot may reach the opening with the tip pointing down. Waiting near the opening helps only if the robot can still measure where the peg is.

On the [previous 1,024 layouts](../pace/README.md), 19 failures stood out. The robot had lifted the peg and found the opening, yet could no longer fit the peg in the wrist view. The simulator still detected a grasp in all 19 at each of five checkpoints. Median downward tilt in the hand grew from 6.9° after lift to 16.9° before the usual wrist update. The tip ended up a median 53.2 mm below the opening before the push. In nine other failures the grasp never took. All nine required a long reach.

That earlier test informed this experiment. We supplied two measurements the robot can get from its initial camera image. Estimated volume is a proxy for weight under a common material assumption. Reach is the horizontal distance from the base to the usual grasp point. **The search learned the cutoffs, pickup settings and which rule to use.** It chose the same alternative for both conditions.

| First matching condition | Slot | Grip behind center | Lift above grip |
|---|---:|---:|---:|
| Estimated volume above 460 cm³ | 19 | 45 mm | 92 mm |
| Otherwise, nominal reach above 790 mm | 19 | 45 mm | 92 mm |
| Otherwise | 0 | 58 mm | 100 mm |

The program rounds both measurements to integers before the strict comparisons. The same grip handles a peg that satisfies both conditions. We count such a layout once under volume. Both pickups pinch 0.8 mm above the measured center and request the full lift in one command. Transport, camera updates, the timing rule and fallback are unchanged. A change to pickup can still change every later observation and motion.

## How the robot learned the rule

1. **Find useful examples.** The timing controller solved 976 of 1,024 new starts. The search paired the first 40 failures with 40 similar successes. This deliberately difficult sample exposes both repairs and regressions.
2. **Generate pickups.** The [numerical search](../../../../engineering/joint/grip/search.py) tried 18 draws and 21 mutations. Slot 10 moved the grip to 44 mm and won 59 of 80. Its descendant, slot 19, moved to 45 mm and shortened the lift from 100 to 92 mm. It recovered 22 misses and lost one success for a total of 61. Several edits tied. The [compiler](../../../../engineering/joint/grip/controller.py) embeds the chosen settings in the earlier program descended from a DeepSeek proposal. This stage made no model requests.
3. **Test where a pickup works.** The search kept six edits and the original. It ran all seven on the same 768 calibration layouts. It chose the best fixed pickup and fit both a one-condition and a two-condition rule. The search could choose different edits for different conditions.
4. **Select once.** We compared the four options on 512 new validation layouts. The two-condition rule won 497, gaining 10 and losing two against the timing controller. The [choice](../../../../engineering/joint/grip/selection.json) was committed at `df921f2` before the 2,048-layout test.

### Why use the new grip only sometimes?

Using slot 19 everywhere actually lost 12 insertions on balance during calibration. The camera rule used it only where it had helped. The table comes from the same data used to choose the thresholds, so it explains the decision. Generalization has to be judged on separate layouts.

| Calibration layouts grouped by first match | Starts | Original wins | Always slot 19 | Two-condition rule |
|---|---:|---:|---:|---:|
| Large peg | 126 | 107 | 119 | 119 |
| Long reach only | 6 | 3 | 5 | 5 |
| Neither | 636 | 621 | 595 | 621 |
| **Total** | **768** | **731** | **719** | **745** |

Only six calibration layouts triggered the reach condition alone. On validation, adding reach to volume contributed one net win. The best **fixed** candidate was the original controller. Slot 18 tied its 731 wins but used 14 more commands across successes. Fixed and original therefore have exactly the same code and share runs.

The [registration](../../../../engineering/joint/grip/registration.json) fixes the panels and optimizer. We registered [four pickup comparisons](ablation/PLAN.md) during training after seeing some early screen results and before validation or testing. These comparisons did not choose the deployment program.

## Where did the gains come from?

| First matching condition | Starts | Timing wins | Chosen wins | Gained | Lost |
|---|---:|---:|---:|---:|---:|
| Large peg | 327 | 289 | 314 | 31 | 6 |
| Long reach only | 32 | 17 | 23 | 9 | 3 |
| Neither | 1,689 | 1,645 | 1,645 | 0 | 0 |

The volume condition accounted for 25 of the 31 net gains. The reach condition added six. All nine gains from reach occurred where the timing controller failed to grasp. When we compared the two-condition rule with volume alone, the difference was +0.29 percentage points across the full test, with a 95% interval of −0.05 to +0.63. The added value of reach is still uncertain.

For each conditional program we also ran its chosen pickup directly on each layout. All **4,096** comparisons reproduced the commands, physical states, milestones and outcomes. When neither condition fired, the chosen program reproduced the original motion.

## Did the peg actually tilt less?

Yes. We replayed both programs on all 359 switched layouts. Each replay matched the stored physical states and outcome. Just before command 74, the observer measured the peg's downward angle relative to the hand. It also tried to fit the peg using the calibrated wrist camera.

| First match | Held by both | Median tilt, original → changed | Held with a valid fit, original → changed |
|---|---:|---:|---:|
| Large peg | 327 of 327 | 8.84° → 4.39° | 303 → 326 |
| Long reach only | 18 of 32 | 2.37° → 1.09° | 18 → 30 |

Angles use only layouts where both programs held the peg. The changed pickup reduced tilt in **all 345 paired grasps**. The last column counts all layouts in each group. Of 24 large-peg failures without a wrist fit in the original program, 22 gained both a fit and a successful insertion. This supports the tilt explanation. The experiment did not vary tilt independently of grip position.

- [Layout 54](index.html?mode=double&layout=54&movie=1&step=73#movies) was the first gain. Before command 74, tilt fell from 16.55° to 7.55°. Before command 82, the original pickup left the tip 51.9 mm below the opening center. With the new pickup it was 4.0 mm below the center at the same time. The robot finished on command 94. Either one of the two edits was sufficient on this layout.
- [Layout 163](index.html?mode=double&layout=163&movie=2&step=31#movies) required an 804 mm reach. The original controller never grasped the peg. The new grip grasped it on command 31 and finished on 94. Restoring the original grip point lost this insertion.
- [Layout 188](index.html?mode=double&layout=188&movie=3&step=87#movies) shows a cost. Both programs entered the opening on command 87. The changed pickup reduced tilt from 5.36° to 3.05°, yet only the original completed insertion.

## Which setting helped?

**Grip position made the clearest difference.** The rule switched pickups on 359 layouts. Restoring the original grip distance cost 33 wins on balance. Restoring only the original lift height cost two.

| What ran on those 359 starts | Wins | Complete rule gained | Complete rule lost | Difference in percentage points, paired 95% interval |
|---|---:|---:|---:|---:|
| Complete rule | 337 | — | — | — |
| Restore 58 mm grip distance | 304 | 41 | 8 | +9.19 [+5.57, +12.81] |
| Restore 100 mm lift | 335 | 3 | 1 | +0.56 [−0.56, +1.67] |

Pinch height and lift duration already had their original values. Both restorations compiled to the same unchanged program. One fresh execution per layout checked those two assignments. The trajectories matched the complete rule on all 359 starts. This checks repeatability and tells us little about alternative pinch heights or lift schedules.

### Does moving the grip help at both lift heights?

This exploratory table combines the registered comparisons with the original controller on exactly those same layouts. All cells count successful insertions out of 359.

| Grip behind center | Lift 100 mm | Lift 92 mm |
|---|---:|---:|
| 58 mm | 306 | 304 |
| 45 mm | 335 | 337 |

The closer grip added 29 net wins with the original lift and 33 with the shorter lift. On 35 layouts it succeeded at either height while the original grip failed at both. Eight layouts showed the reverse pattern. The difference between the two grip effects was +1.11 points (95% interval −0.84 to +3.34). This sample gives little evidence of a dependence on lift height. These secondary intervals are unadjusted. The decision to compare all four combinations in one table came after seeing the results.

## Where did the robot still struggle?

| Furthest milestone on failed attempts | Timing winner | Chosen program |
|---|---:|---:|
| No grasp | 14 | 2 |
| Lifted without reaching the opening | 52 | 31 |
| Reached the opening without completing insertion | 31 | 33 |
| **Total** | **97** | **66** |

Each miss appears once. These counts describe the mix of failures for each program. Of the 40 gains, nine followed a missed grasp, 23 followed a lift without entry and eight followed an incomplete insertion. Of the nine losses, two stopped after lifting and seven after entry.

The largest remaining group contains 33 attempts that reached the opening. The peg pressed against the fixture with more than 1 N of force on each of the last five commands in 21 of these cases. No remaining miss triggered the existing recovery warning. Of all 66 failures, 44 occurred where the original pickup was kept, and 51 defeated every program in the comparison. Contact alone cannot establish why progress stopped.

## What did it cost?

| Stage | Assigned | Executed | Commands | Active collection time |
|---|---:|---:|---:|---:|
| Mining, search, calibration and validation | 11,568 | 11,056 | 1,052,748 | ≥136.3 min |
| Test and independent branch checks | 14,336 | 8,551 | 808,254 | 124.8 min |
| Restore individual settings | 1,436 | 1,077 | 101,835 | 18.6 min |
| **Total** | **27,340** | **20,684** | **1,962,837** | **≥279.7 min** |

Identical program and layout pairs run once per stage. Session interruptions during training and a pause during testing left 16 unfinished attempts that had to restart, 12 during search and four during testing. The journal retained all completed outcomes. Time excludes pauses, diagnostic replays, audits and reporting. An interrupted timer makes the total a lower bound. No program faults occurred. These counts exclude the [earlier experiments](../README.md#cost).

## Inspect the evidence

- [Chosen program](results/preferred.py.txt) · [Timing controller](results/parent.py.txt) · [All seven calibration choices](results/regions.csv)
- [Search history](results/trials.csv) · [Training layouts](results/training.csv) · [Validation outcomes](results/validation.csv)
- [All 2,048 layouts](results/test.csv) · [Branch checks](results/branches.csv) · [The 359 switched layouts](results/ablation.csv)
- [Grip checkpoints](carry.csv) · [Stage costs](results/cost.csv) · [Summary and intervals](results/summary.json)
