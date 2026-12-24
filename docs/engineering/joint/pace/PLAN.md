# Can the robot learn when it is ready to push?

This follow-up uses an independent test. We have seen the [earlier joint search](../PLAN.md), its 128-layout method comparison and part of the 512-layout controller evaluation. We have also seen the [camera selector's calibration](../route/PLAN.md) and the [opening repair's development results](../aperture/PLAN.md). Nothing in this study can change those experiments. The earlier assessment supplies an exclusion list of physical layouts.

## What led to this test

The joint and one-stage search winners reached the opening 1,133 and 1,136 times on the first 128 layouts across ten groups. Insertion counts differed by 180. Most of the gains came from two groups. That suggested looking more closely at the push. Those comparisons concern different programs from the one we study here.

We reviewed the calibration outcomes of trial 14, the original challenger. Of 256 starts, 17 lacked complete initial camera measurements. Among the remaining 239, the program completed 215 insertions. The 24 failures were still far from the native success region at the time limit. We compared them with 24 successes matched by measured peg size. Replay showed that even with a target, the tip could still be far off axis just before the scheduled push.

For each failure in calibration order, take the nearest unused success by squared length difference plus nine times squared width difference. Use measured dimensions, with ties going to the earlier success. From each replay, predict the tip using the measured peg size, the wrist-to-peg transform used by the controller and forward kinematics. Compare it to the desired axis including the controller's existing lateral and vertical corrections. Use the larger absolute sideways or vertical deviation. Before command 82 this exceeded or equaled 20 mm on 18 failures and no matched successes. We inspected several thresholds and command times. This is exploratory evidence on a selected subset.

## Hypothesis and controls

The hypothesis is that a strategy that adjusts the last part of the approach according to the estimated alignment can increase completed insertions on fresh starts. Keep trial 14's grasp, wrist update and early fallback. Include the already chosen missing-target repair. This is the **parent**. If the repair does nothing on a particular start, the parent retains the original movements.

Do not change any command through 81. After that, if the original controller has no approach target or has already switched to recovery, it retains control. Only public observations and the controller's own estimates can affect the decision. There are no additional model calls or changes to the task, native criterion or 100-command budget.

Use three fixed programs in both rounds of selection.

1. **Parent** starts driving on command 82 with the existing 13-command ramp.
2. **Wait** holds the approach target for five more commands, then uses the same ramp.
3. **Feedback** waits only while the estimated maximum cross-axis error is above 3 mm, for at most five commands. If it is already below the threshold at 82, keep the parent. Use the same ramp.

## Strategy search

The [strategy code](../../../../engineering/joint/pace/controller.py) makes one decision at the start of placement. Below a threshold from 0 to 32 mm, retain the parent. Otherwise it can keep aligning for up to 2–11 commands, starting the drive earlier if the remaining error reaches a tolerance of 0.5–11 mm. The drive takes 7–14 commands. Their sum cannot exceed 19. The search can select the following changes together.

- Request another wrist fit at activation and optionally another halfway through the maximum wait if still aligning. Keep the last accepted estimate if a fit fails.
- While waiting, shift the approach target gradually by up to 20 mm backward or 32 mm forward. Adjust the correction for lateral error using a gain from 0.7 to 2.4, limiting each additional displacement to 30 mm.
- Adjust the cross-axis target by up to 1.6 mm horizontally and vertically. Keep the final commanded depth 4 mm beyond the face for the peg center.

These bounds and the program structure are human choices. [Numerical search](../../../../engineering/joint/pace/search.py) tries 15 independent draws followed by 18 mutations. With probability one third the draw keeps the waypoint, gain and cross-axis corrections unchanged before the duration check. Draw mutation parents with weights 4, 3, 2 and 1 from the best four eligible programs. The feedback control is eligible as a parent. The unmodified parent and unconditional wait are excluded from mutation. Change two fields per mutation. Reject duplicate settings and invalid durations.

Screen the three controls and 33 generated settings on the 48 previously inspected starts. The parent must reproduce all 48 original trajectories. Use the same ranking throughout, by more native insertions, fewer program faults, fewer total commands on wins and earlier position. Program faults count as losses. On **192 fresh validation starts**, test the four best distinct generated programs and all three controls. Select the highest-ranked generated strategy and also record the overall validation winner for deployment. Freeze both choices before testing, even if a fixed control wins. Neither score on the balanced subset estimates population success.

## Independent assessment

Draw **1,024 new starts** disjoint from all earlier registered panels and the new validation set. Test seven programs from reset on every start. Include the three controls and the learned strategy. The other three references are the original trial 14 without opening repair, the earlier strong controller without recovery, and that earlier controller with the same opening repair. Use the existing matched camera frames, reset checks, isolated executions and interruption accounting. Archive all completed trials.

The **primary comparison** is learned strategy minus parent, in percentage points of native success. Report gains and losses and use 10,000 seeded bootstrap draws over paired layouts as in the main study. Compare against both wait controls to distinguish improvements due to a simple delay. Report the two opening-repair contrasts, the earlier reference comparisons and the performance of the overall validation winner as secondary results. The [runner](../../../../engineering/joint/pace/run.py) records the exact contrasts. Additional analyses are exploratory. Intervals are unadjusted. This tests one search on a single simulated task. It cannot establish a general advantage of optimizing timing.

Check that every attempt by each timing variant matches the parent's commands and physical states through command 81 or earlier termination. Count any changes before the first permitted command. Inspect estimated deviation and contact for interpretation only.

| Stage | Assigned episodes |
|---|---:|
| Screening on 48 reused starts | 1,728 |
| Validation on 192 fresh starts | 1,344 |
| Seven programs on 1,024 independent test starts | 7,168 |
| Total | 10,240 |

Record actual simulations separately from assignments. Replays for illustration or analysis do not count as new outcomes.
