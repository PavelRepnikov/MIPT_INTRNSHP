# Can DeepSeek discover a robot controller from scratch?

**[Open the experiment](index.html)** · [По-русски](START_RU.md) · [Research paper](discovery.pdf) · [Reproduce the results](REPRODUCTION.md) · [New experiments](LAB_RU.md) · [Pilot protocol](PROTOCOL.md) · [Assignment](../../references/assignment.pdf)

DeepSeek wrote **48 admitted programs with 144 variants** in 60 calls. It started with task descriptions, calibrated RGB-D helpers and an empty history. It chose the algorithms, wrote all control code, proposed measurements and revised its programs after simulation. None of the earlier controllers, numerical recommendations or trajectories entered the search.

The model discovered working programs for Three Piece Assembly D2 and Procedural Kits. Neither branch found a complete peg insertion or ToolHang solution. The [96.8% peg result](../../engineering/joint/grip/README.md) remains an engineering reference. That search had a human-designed controller family and a much larger optimization budget. We stopped the [multi-task engineering pilot](../../engineering/cross/PILOT.md) before registering this study.

## Did other tasks help?

The two branches share five initial calls per task. Each gets five more. The local branch sees only its own task. The other can also see reports and example code from the first five calls on the other three tasks. We select each program on 16 separate validation layouts and compare both choices on the same 128 untouched starts per task.

| Task | Local only | With archive | Only with archive | Only local |
|---|---:|---:|---:|---:|
| Peg insertion | 0/128 | 0/128 | 0 | 0 |
| Procedural Kits | 2/128 | 6/128 | 6 | 2 |
| Three Piece Assembly D2 | 2/128 | 14/128 | 14 | 2 |
| ToolHang | 0/128 | 0/128 | 0 | 0 |
| **Total** | **4/512** | **20/512** | **20** | **4** |

The average difference was **+3.125 percentage points**. The [paired bootstrap interval](results/effects.csv) of +1.37 to +5.08 points describes new layouts for the selected programs. There was one search fork per task. Model sampling and a difference of 88,804 input tokens remain possible explanations.

**We found no direct evidence of strategy transfer.** All 20 responses with peer access credited earlier experiments on their own task. No [qualifying new literal code block](results/reuse.csv) matched the rotating example. Rewriting an idea can escape both checks. In Kits the archive branch selected a shared program written before either continuation. In assembly the winning proposal saw a peg program but credited the preceding assembly program. The successful cases in the two branches were disjoint.

A later [structural comparison](TRANSFER_CHECK.md) matched both continuations against all three possible peer programs at every turn. Across [120 pairs](results/structure.csv), no qualifying new peer fragment appeared under any of three rules, including a rule that ignored local identifiers and numeric magnitudes. Every one of the 40 replies shared literal code with its own training leader. The median longest match was 48 code lines. We did not remove prior code in this last sensitivity check. Reuse of a rewritten strategy remains possible.

The [prompt audit](results/feedback.csv) traces each training trial to later calls. Of 864 training trials, 144 took place on the final turn of their branches. Later requests included outcomes for all 720 earlier trials and detailed public records for 474. Across tasks, the 20 transfer calls carried outcomes for 72 trials and details for 12. Only one of these was a success, [a single kit placement shown six times](index.html?task=kits&turn=5&v=1&i=2#feedback).

## Inspect one discovery

Open the reader from a local checkout. It embeds all original prompts, source text and measurements. It runs with no model key or server. The videos sit next to it in `movies/`. Frame zero shows the reset.

| Question | What the evidence shows |
|---|---|
| [Did another look precede a success?](index.html?task=kits&arm=transfer&turn=4&v=0&panel=remeasure&scene=117&frame=3#replay) | Both kit programs saw a piece but no matching recess twice. On action 3 both got a target and approached the piece. Only the pre-fork program completed placement, on action 128. |
| [Did it invent a new phase?](index.html?task=assembly&arm=transfer&turn=9&v=0&i=3&panel=train&scene=3&frame=89#replay) | Both winning training versions remeasured the insert seven times after lifting it. None of these calls returned an estimate. |
| [Did it change the grasp?](index.html?task=assembly&arm=transfer&turn=9&v=1&i=3#loop) | DeepSeek compared gripping the fin with gripping the foot. The two versions also differed in lowering height. They scored 10 and 14 on the same 128 test starts. |
| [Did it recover from a miss?](index.html?task=kits&arm=local&turn=10&v=1&panel=retry&scene=53&frame=30#replay) | Kits source line 147 reopened the fingers. Both observed retries of the selected version led to a lift. Neither completed placement. |
| [What did a rewrite fix?](index.html?task=peg&turn=3&panel=train&scene=0&frame=43#replay) | A bound on the lift phase let a previously unreachable wrist update execute. Insertion still failed. |
| [Why might diagnosis be wrong?](index.html?task=peg&turn=5&v=0&i=0#signals) | One write replaced another. A pose copied from memory could stay constant even while the object moved. |
| [Did the controller run to completion?](index.html?task=hang&turn=4&v=0&i=0&panel=train&scene=0&frame=518#replay) | Several ToolHang variants lost their worker near the CPU ceiling in a later timing check. The original termination cause is uncertain. |

![Assembly training comparison. T08 and T09 both lifted both objects. Only T09 completed this layout.](plots/assembly.png)

This was the first training win on assembly. The next comparison uses an untouched [test gain](index.html?task=assembly&arm=transfer&turn=9&v=1&panel=test&scene=26&frame=941#replay) and [test loss](index.html?task=assembly&arm=transfer&turn=9&v=1&panel=test&scene=13&frame=472#replay). The benchmark's native success is a geometric test. All 14 test wins of the archive selection survived an extra second with robot contact disabled. Cap height was close to the tolerance limit. The [stability check](ASSEMBLY_CHECK.md) cannot establish mechanical engagement.

In [115 of 116 verified training replays](EXECUTION_RU.md#как-часто-пропадали-данные), the original last-write rule hid every value of at least one tag. We excluded 28 unverified replays. The example below follows the ten entries that reached both subsequent requests. A complete log could still contain a stale estimate.

![Fifth peg program. The peg estimates in the first row were always overwritten, and only two hole estimates appeared in the following requests.](plots/measurements.png)

### Why distinguish the piece from its target?

On [19 of 128 kit test starts](index.html?task=kits#estimates), the public estimator returned a piece pose without a matching recess. It returned a nonempty dictionary. Counting that alone would miss the problem. In a [post-test check](REMEASURE.md) we followed both programs on all 19 starts. Independent observers verified every command and camera field for 18 pairs. On 13 of these starts both programs acquired a target on actions 2 to 7, and immediately left the waiting branch. The local selection lifted 11 pieces and the archive selection lifted 13. Only one placement succeeded. The five other verified pairs waited for 200 actions.

On [the remaining start](index.html?task=kits&turn=4&panel=remeasure&scene=96&frame=1#replay) the camera observers could not verify the programs. Evaluating the existing sensor function separately on all 156 and 157 frames recovered a pose every time and no target. Both programs returned identical commands for their first 155 actions. Neither observation establishes the reason for worker termination. See [the full 38-trial comparison](movies/remeasure/cases.csv) and [the 600 reset estimates](results/estimates.csv). Presence alone says nothing about accuracy.

## Division of work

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

## Budget and checks

We used exactly **60 requests** to `deepseek-flash`. Seven replies contained disallowed imports and five repeated earlier syntax. All 48 admitted programs used the variant index. Training used 864 evaluations and validation 2,304. Six selection rules per task defined 3,072 test assignments. Two empty pools contributed 256 zeros. Of 2,816 assignments with programs, 640 reused an identical selection on the same start. The 2,176 distinct test episodes bring the [pilot total](results/cost.csv) to **5,344**.

Restricting final choice to the model's first variant lowered test scores from 4 to 1 locally and from 20 to 16 with archive access. All variants still contributed to training feedback. Separately, selecting a variant within each family on training alone produced ten switches and zero additional validation wins. See [all pools](results/scores.csv), [variant choices](results/variants.csv) and [individual episodes](results/trials.csv).

The unchanged engineering reference solved **124/128** on the new peg test after the pilot closed. Its original 1,982/2,048 and this check use separate layouts. The comparison with the local branch is the budget-matched control for peer access.

### Can the results be reproduced?

Two follow-up checks ran in the same pinned environment. Neither added new scores or contacted the model.

| What controlled the robot? | Cases | Result |
|---|---|---|
| [Saved actions](physics.json) | 5,344 pilot episodes and 128 engineering-reference episodes | All 2,609,629 state digests matched, including resets. For the 886 worker exits the check ends after the last recorded command. |
| [Original programs](results/closed_loop.csv) | Both primary choices on 512 starts and all 62 pilot successes, with 24 overlaps | All 1,062 outcomes repeated and 1,060 runs matched fully. All 62 successes reproduced their 34,666 actions exactly. |

On [kit scene 97](index.html?task=kits&arm=transfer&turn=4&v=0&panel=remeasure&scene=96&frame=1#replay) both programs again stopped with worker errors. Each matched its saved commands up to the earlier stop. The [comparison](REPRODUCTION.md#repeat-the-decisions-from-model-source) retains the discrepancies and reports two host interruptions during this additional check. Even a perfect rerun of an existing program would leave the reproducibility of a new search open.

Run `python3 -I -S discovery/check.py --replays` from the repository root to recount all selections, test scores and both audit panels. It needs no packages, GPU or model key. The [reproduction guide](REPRODUCTION.md) covers the archives and action-by-action replay. See the [camera audit](OBSERVATIONS.md), [lift comparison](BLIND_SPOTS.md) and [later measurement audit](TRACE_CHECK.md) for what was specified when.

## Next experiment

Keep both branches' access to other tasks fixed. In one branch the model may reuse ideas freely. In the other, ask it to name a relevant peer experiment and implement two versions of its own program, with and without that idea. Allow it to decline. Verify that the source was actually offered, the commands changed, and the difference survived fresh layouts. The [lab](LAB_RU.md) supports this comparison and a separate experiment on feedback quality. Both require a new allocation for any live search. The pilot is closed.

A [second archive option](LAB_RU.md#как-начать-с-удачных-опытов-других-задач), `--archive pilot-wins`, gives both branches the same successful training examples from this pilot. It selects a family for kits and one for assembly from the sealed training decisions, excludes the current task and keeps every prior program out of selection. The assembly program itself had peer access. Account for the 60 earlier calls and possible indirect exposure when reporting this design. The default `--archive prefix` only uses the new run's shared beginning.

To test whether models will use functions from another task, choose [`--mode compare-library`](LAB_RU.md#как-проверить-вызов-заимствованной-функции). Both branches see the same full peer example. In the library branch DeepSeek may ask to include named definitions and decides where to call them. An isolated observer checks entry into exact shared definitions in **both** branches on one sampled training layout. The [protocol](LIBRARY.md) distinguishes a source attribution, an exact definition, a call, a change in commands and a success. The implementation passed a two-task simulation with a mock model. No paid search has used it.

A separate [simulator regression test](../../../tests/test_discovery_library.py) marks every eligible helper in eight unchanged pilot programs. These cover the six training successes and one training example each for Peg and ToolHang. The shadows matched 3,089 commands. At least one helper ran on 2,950 steps. In `hang-prefix-03.1`, `_hook` was defined but never entered during 1,000 actions. This tests the observer. It says nothing about whether past code came from another task.

For an experiment on perception, hold peer access fixed with [`--feedback compare-fields`](LAB_RU.md#как-отделить-положение-предмета-от-положения-цели). Both branches receive ordinary sensor and execution evidence about their own training programs. One also sees how often each requested pose and target field was present and when. Two isolated observers share one replay per sampled version. We check the fields against a fresh computation on the same public frames. We tested the instrumentation on six archived programs from the four tasks and ran a small simulation with a mock model. No real search has used these new reports.

[Repeated searches](LAB_RU.md#как-отличить-удачный-поиск-от-повторяемого-эффекта) share all layout panels and start each model history independently. An overall cap covers the whole group. Selection finishes across all repetitions before any held-out assessment. The report retains individual comparisons and estimates variability at fixed layouts. The current pilot has only one fork per task.
