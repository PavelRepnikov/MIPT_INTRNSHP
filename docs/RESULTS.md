# Project results

> [Текущая инструкция](REPRODUCE.md) · [Карта папок](STRUCTURE.md) · [Результаты на русском](RESULTS_RU.md)
>
> Examples below use the original experiment paths. From the project root, run `python3 lab.py --prepare` and then `cd .git-local/lab` before using those commands. Return to the main checkout to edit files or commit changes.

[Code tour](CODE_TOUR.md) · [Main paper](studies/report/final.pdf) · [Steps 7–11](#steps-711) · [Steps 1–6](#development-results-through-step-6) · [Main study verification](studies/report/REPRODUCTION.md)

## Which results answer my question?

The original study compared **whole searches** across tasks. Several follow-ups isolated decisions on peg insertion. Five subsequent pilots study autonomous controller discovery, cross-task transfer and the feedback a model uses to revise its programs. Compare methods within a row. The studies use different programs, budgets and layouts.

The [original protocol](PROTOCOL.md), [preflight review](PREFLIGHT.md) and [recommendations after Step 11](studies/report/IMPROVEMENTS.md) describe decisions at the time they were written. Use the rows below to see which ideas were tested and what happened.

| Question | Experiment | What happened |
|---|---|---|
| Did showing the parent and its edits on the same initial layout help? | [Fifth pilot](pilots/contrast/README.md) · [Paper](pilots/contrast/contrast.pdf) · [Ten matched searches](pilots/contrast/index.html#results) | **0/1,280** complete for each rule. Standard and Paired reached 77 and 254 first placements in assembly. With no subsequent loss the counts were 25 and 117. The fixed archive also retained 117. |
| Did measurements at self-checks identify lifts on the other task? | [Diagnostic](pilots/contrast/TRANSFER_RU.md) · [Switch tasks](pilots/contrast/index.html#transfer) | Brier error fell from 0.141 to 0.105 going from assembly to insertion and rose from 0.236 to 0.282 in reverse. No test layouts or additional model calls. |
| Could DeepSeek check the physical effect of an edit? | [Reported observations](pilots/contrast/index.html?case=7&v=D.0&phase=fork&i=3#hand) · [What the model saw](pilots/contrast/TELEMETRY_RU.md) · [Predictions](pilots/contrast/results/forecast.csv) | 15 of 57 testable predictions matched, 42 tied. Only five retained a positive margin on starts where both versions checked. None of the 142 eligible positive reports came with a hand sample at that step or within ten subsequent commands. |
| Did a recommendation to retain a skill help? | [Fourth pilot](pilots/retention/README.md) · [Paper](pilots/retention/retention.pdf) · [Test panels](pilots/retention/index.html#test) | **0/1,280** for each rule. With retention, the peg reached the mouth on 202 vs 40 scenes and the first assembly part was seated on 25 vs 84. Each rule had the same code and evidence available. |
| Were the winning requests different? | [All ten searches](pilots/retention/results/winner_prompts.csv) · [Identical inputs on assembly](pilots/retention/index.html?case=3&repeat=2&metric=next#test) | Five pairs of winners had identical prompts, three received different recommendations in one round, and two came from different rounds. The next-stage contrasts depend strongly on the case. |
| Could the signal reveal a lost skill? | [Paired changes](pilots/retention/results/direction.csv) · [Watch E.0 and G.0](pilots/retention/index.html?clip=14&frame=164#films) | When both lifted but only one advanced, both received H in all 143 training comparisons and all 433 selection comparisons. These counts compare each new variant to its recommended parent. |
| Did the next prompt include both hand samples? | [Read the actual inputs](pilots/retention/index.html?sample=4.1-C.0-E.0-5#feedback) · [Offline alternatives](pilots/retention/results/exposure_groups.csv) | In 100 first- or second-round comparisons both versions lifted but only one advanced. None had both hand samples for that layout in the next prompt. Unsent alternatives covered 13, 26 or 33 such pairs within the original request budgets. No new behavior was evaluated. |
| Did the proposed recovery execute? | [Four angles](pilots/retention/retry/counts.csv) · [Missing target](pilots/retention/faults/counts.csv) · [Walkthrough](pilots/retention/OBSERVATIONS_RU.md) | No second descent on 22 assembly layouts. On 25 selected test layouts with an archived camera-related error, each new winner recovered a target on two. Neither reached the peg opening there. |
| How close were the new policies to solving the full task? | [Peg depth](pilots/retention/index.html?case=5&repeat=2&scene=126&metric=next&step=45#conditions) · [Cap placement](pilots/retention/index.html?case=3&repeat=2&scene=41&metric=next&step=527#conditions) | In the closest aligned frame the peg missed the depth requirement by 9.6 mm. After an ordered cap lift only two trajectories met every other condition except horizontal cap position. The smaller excess was 57.9 mm. |
| Did the selection interruption matter? | [Four repeats](pilots/retention/interruption/summary.json) · [All 81 combinations](pilots/retention/interruption/combinations.csv) | Actual separate repeats would preserve the primary choices and change both protected choices in case 3 run 1. The original assignments count as faults. |
| Did a numeric forecast check improve task completion? | [Third pilot](pilots/intent/README.md) · [Six pairs](pilots/intent/results/pairs.csv) · [Paper](pilots/intent/intent.pdf) | **0/768** in each arm. The same 256 layouts were used in three repeats. All 74 test faults came from one assembly program. |
| Did the code do what DeepSeek predicted? | [Traces](pilots/intent/index.html#forecast) · [Object events](pilots/intent/diagnostics/effects.csv) | Six of 35 measurable forecasts held in training and again on selection layouts. Only one of these changes increased target lifts. |
| Did keeping a successful lift help? | [Lift history](pilots/intent/index.html#liftHistory) · [Tie rules](pilots/intent/index.html#signals) · [Earlier programs](pilots/intent/index.html#archives) | Breaking training ties with hand height and finger opening yielded 128 versus 74 target lifts in 192 selection assignments. Two branches reused the same 16 recordings in the 128 count. No full wins. |
| Which conditions remained unmet? | [Test only](pilots/intent/index.html#conditions) · [Per episode](pilots/intent/conditions/episodes.csv) | None of 768 peg trials reached the required depth. In 51 assembly trials the first cap lift occurred while the first insert placement still held. None met all conditions together. |
| Did repeated execution change the result? | [Replay](pilots/intent/replay/policy.csv) · [Selection](pilots/intent/affinity/choices.csv) · [CPU timing](pilots/intent/AFFINITY_RU.md) | The success indicator agreed in all 4,682 runs. Different stopping times on assembly would have changed one of twelve decisions among the same programs. |
| Did a reviewed hypothesis improve cross-task transfer? | [Second pilot](pilots/lessons/README.md) · [Journal](pilots/lessons/index.html) · [Paper](pilots/lessons/lessons.pdf) | **0/768** with hypotheses and **2/768** with matched factual summaries. The equal-weight difference was −0.26 percentage points over three repeats and two tasks. Both wins were on assembly in the first repeat. |
| Did the model actually test a source idea? | [All 36 opportunities](pilots/lessons/results/transfer.csv) · [Case studies](pilots/lessons/OBSERVATIONS_RU.md) | There were three explicit paired tests. Two changed commands. None gained or lost a completion. In a [claimed 8 mm grasp change](pilots/lessons/index.html?clip=1&frame=10#watch), commands were identical through the first closing signal on all six training starts. |
| Did the test assemblies persist? | [One-second diagnostic](pilots/lessons/replay/settling.csv) · [How to reproduce](pilots/lessons/REPRODUCTION.md) | Both test successes passed 20 checks after removing robot contacts. Four of five successes across all stages passed every check. This additional analysis left task scores unchanged. |
| Can DeepSeek discover a whole controller? | [60-call pilot](pilots/discovery/README.md) · [Journal](pilots/discovery/index.html) · [Paper](pilots/discovery/discovery.pdf) | **20/512** with access to peer examples and **4/512** with only local evidence. Assembly contributed 14 versus 2, kits 6 versus 2. Both missed every peg and ToolHang start. |
| Did the model borrow an idea from another task? | [Sources offered and cited](pilots/discovery/results/reuse.csv) · [Matched effects](pilots/discovery/results/effects.csv) | No response named an offered peer experiment. The observed +3.125 points describe one fork per task. The higher-scoring kit program came from the common history. |
| Did a new code fragment come from the peer? | [Matching rules](pilots/discovery/TRANSFER_CHECK.md) · [Comparisons](pilots/discovery/results/structure.csv) | No qualifying new matches in 120 comparisons per rule, including after normalizing names and numbers. All 40 replies shared literal code with their own training leader. An idea could have been rewritten. |
| Did the model ever measure its target again? | [Kit example](pilots/discovery/index.html?task=kits&arm=transfer&turn=4&v=0&panel=remeasure&scene=117&frame=3#replay) · [All 38 trials](pilots/discovery/movies/remeasure/cases.csv) | Both selected programs found a previously missing target on 13 of 18 verified pairs. One attempt succeeded. The two programs on one other layout could not be verified. |
| Did it test its own alternatives? | [Compare versions](pilots/discovery/results/variants.csv) · [Check actions](pilots/discovery/index.html?task=kits&arm=local&turn=10&v=1&panel=retry&scene=53&frame=30#replay) | On **521/576** paired training starts, commands or duration changed. Restricting final choice to version zero lowered test wins from 20 to 16 with the archive and 4 to 1 locally. |
| Did the simulator reproduce the logged actions? | [Audit](pilots/discovery/REPRODUCTION.md#repeat-every-recorded-trajectory) · [Coverage by stage](pilots/discovery/physics.json) | All 2,609,629 state digests matched across 5,344 pilot episodes and 128 reference episodes. For 886 worker exits this covers the valid command prefix. |
| Did the programs do the same thing on a fresh execution? | [Original Python replay](pilots/discovery/REPRODUCTION.md#repeat-the-decisions-from-model-source) · [Every repeat](pilots/discovery/results/closed_loop.csv) | All 1,062 outcomes agreed, 1,060 runs matched fully and all 62 pilot successes repeated exactly. On one kit layout both programs exited with the same error at earlier steps. |
| Does choosing a pickup by peg size and reach help? | [New test](engineering/joint/grip/README.md) · [Watch the decision](engineering/joint/grip/index.html?mode=double&layout=163&movie=2&step=31#movies) | **1,982/2,048** against 1,951 for the timing controller and 1,639 for the earlier controller. The pickup change gained 40 and lost nine, +1.51 percentage points with a 95% interval of +0.88 to +2.20. |
| Which part of the new pickup mattered? | [Matched restorations](engineering/joint/grip/index.html#fields) · [Underlying trials](engineering/joint/grip/results/ablation.csv) | Across 359 switches, restoring the old grip point cost 33 wins on balance. Restoring lift height cost two. Pinch height and lift duration already matched their original values. |
| Did the earlier work on the grip and push help? | [Timing test](engineering/joint/pace/README.md) · [Watch a gain](engineering/joint/index.html?case=pace-deploy-gain#replays) | **958/1,024**, compared with **786** for the prior. It gained 179 and lost seven. The +16.8 point improvement includes extra search and perception work. |
| Does the learned push add anything over waiting? | [Timing](engineering/joint/index.html#timing) · [1,024 shared layouts](engineering/joint/pace/results/test.csv) | The repaired challenger got 897 wins. A fixed delay and simple feedback each got 943. The selected rule got 958. It improved on the two delays by 15 net wins each. |
| Do extra images help find an opening? | [Opening repair](engineering/joint/aperture/README.md) · [Camera rays](engineering/joint/index.html?opening=115#rayEvidence) | The repair kept every win and added 16 on 512 starts. It added 68 on 1,024 independent starts. The edge estimator with just the first image also got 63 of those 68. |
| Can the first image pick a better program? | [Camera selector](engineering/joint/route/README.md) · [Choice by length](engineering/joint/index.html#routing) | The adaptive and best fixed programs both scored 438/512. The adaptive rule gained three and lost three. |
| Should the search change the grip and alignment together? | [Matched search](engineering/joint/README.md) · [Ten groups × 128 layouts](engineering/joint/index.html#search) | Joint search scored **1,004/1,280**, one-stage search 824 and numerical search 970. The advantage over one-stage edits was +14.1 percentage points. The +2.7 point difference from numerical search was uncertain. |
| Which changes needed each other? | [Grip and wrist ablation](engineering/joint/index.html?compare=no_refit&layout=2#featurePair) · [512 starts](engineering/joint/results/outcomes.csv) | With its selected grip, trial 14 went from 48 to 437 wins when it measured the peg again. With the original grip it went from 49 to 52. Reverting just the approach scored 441. The recovery movement never triggered. |
| Does geometry help the agent choose which function to edit? | [Main study](studies/report/results/README.md) · [325 searches](studies/report/results/index.html) | Geometry changed one edit decision. Geometry and phase-only editing each averaged 2.45% test success across peg and kits. ToolHang was scored separately. |
| Does camera feedback improve placement edits? | [Wrist pilot](engineering/wrist/README.md) · [40 matched groups](engineering/wrist/index.html) | Wrist feedback scored 18/1,800 against 10/1,800 for phase-only editing. One group supplied the difference. |
| Can early progress tell us when to spend more calls editing? | [Allocation replication](engineering/quartet/README.md) · [12 groups of four](engineering/quartet/index.html) | The rule achieved 0.775% expected success against 0.912% for the same number of editing opportunities assigned at random. |
| Can DeepSeek repair programs that raise exceptions? | [Failure repair](engineering/recovery/README.md) · [48 programs](engineering/recovery/index.html) | Extra diagnostic context reduced faults by 15.20 percentage points. All four conditions scored 3/3,408. A [selected edit tested separately](engineering/recovery/confirmation/README.md) gained two insertions and lost one. |
| Can we protect working behavior for that selected edit? | [Fixed case](engineering/guard/case/README.md) · [8,192 new layouts](engineering/guard/index.html?study=case&slot=170&layout=383&clip=2#examples) | Running the edit only when the default target was missing kept all 64 original insertions, prevented two losses and added two wins. |
| Does restricting new repairs help on other programs? | [Branch restriction](engineering/guard/README.md) · [14 programs × 680 layouts](engineering/guard/index.html) | Focused cleared all 701 exceptions and kept all 843 wins with identical motion. Open scored 844 with 122 exceptions. Neither method converted an exception into a win. |
| Can the robot recover once the peg stops advancing? | [Rewind search](engineering/rewind/README.md) · [40 stalls × 32 movements](engineering/rewind/index.html#branches) | Numerical search recovered 16 stalls in total. The selected movement rescued 10. Straight pushing and simple recentering each rescued zero. |
| Does one selected movement help on fresh layouts? | [Transfer](engineering/rewind/README.md#how-we-tested-transfer) · [20 programs × 64 layouts](engineering/rewind/index.html#transfer) | Wins increased from 8 to 83 of 640 on the ten search programs and from 3 to 64 of 640 on ten held-back programs. Seven programs in each group improved. All 11 original wins occurred on starts without a warning. |
| Did the initial retreat explain the gains? | [One target changed](engineering/rewind/README.md#did-the-backward-target-matter) · [Compare trajectories](engineering/rewind/index.html#retreat) | With the same timing and alignment but a zero axial target, held-back programs still achieved 58 wins. The full movement gained 11 and lost five against this version. The 95% interval includes zero. |
| What still goes wrong after the switch? | [Two programs, one layout](engineering/rewind/index.html#contrast) · [Contact measurements](engineering/rewind/README.md#two-programs-one-layout) | In 111 of 173 held-back failures, the camera housing pressed against the fixture for at least the last five samples. Successful attempts end earlier. These observations cannot establish the cause. |

The fixed edit and the branch restriction are [separate experiments](engineering/guard/PLAN.md). The earlier edit motivated the restriction. Its family was excluded from the new comparison. [Check both studies offline](engineering/guard/REPRODUCTION.md) or inspect the [one layout where success differed](engineering/guard/RESULTS.md#one-extra-insertion-at-the-final-command).

The rewind study tests whether sensor-based changes in **motion** can help programs that already got as far as the opening. The [replay](engineering/rewind/index.html?case=2/319086487&move=22#examples) shows the first successful switch. The [early progress diagnostic](engineering/rewind/index.html#patienceTest) explains why rejecting attempts after six commands could hide nine of the 16 recoverable stalls. [Comparing two attempts by the same program](engineering/rewind/README.md#could-the-robot-choose-by-how-far-the-peg-sticks-out) tests whether the length of peg sticking out provides a useful clue.

## Steps 7–11

| Step | Evidence | Finding |
|---|---|---|
| 7 · Feasibility | [Peg pilots](studies/experiments/FEASIBILITY.md) and [object discovery](studies/experiments/OBJECTS.md) | Five peg pilots preceded the independent comparisons. Separate trials tested kits, ToolHang and Three Piece Assembly D2. |
| 8 · Development | [24 independent searches](studies/experiments/MECHANISM.md) and [transfer](studies/experiments/TRANSFER.md) | Three searches produced a peg insertion. One lineage accounted for 59 of 64 additional wins on 104 further development layouts. In a separate comparison of 18 selected parents, neither edit permission recovered a failed layout. |
| 9 · Study design | [Registration](../studies/study/registration.json), [protocol](PROTOCOL.md) and [power](studies/study/POWER.md) | Fix 30 matched repetitions per primary task and five external repetitions. Keep a fresh-sampling control. Treat the results as exploratory. |
| 10 · Collection | [Search proposals](studies/report/results/registered/proposals.csv), [choice receipt](../studies/study/selection.json) and [scored trials](studies/report/results/registered/panels.csv) | Complete 325 searches and 32,500 test assignments. Preserve 10 missing test attempts as losses. See [all deviations](studies/study/DEVIATIONS.md). |
| 11 · Analysis | [Registered estimates](studies/report/results/registered/summary.json), [matched examples](../studies/report/results/videos/index.json) and [follow-up studies](studies/report/IMPROVEMENTS.md) | Geometry and phase methods each averaged 2.45% across the two ManiSkill tasks. Fresh draws averaged 1.40%. The proposed rule changed one decision. None of the 2,500 ToolHang assignments reached assembly. |

The primary comparison is the matched difference across independent searches. Its estimate of zero and the single change of edit permission point to a lack of exposure to the proposed geometry mechanism. The high scores of individual development controllers below are useful feasibility checks. Mixing them into the main study would change both the information given to the coding agent and the sampling budget.

## Development results through Step 6

**Snapshot of code and evidence at `7ae0df9`, 13 December 2026.** DeepSeek evolved a StackCube controller that succeeded on all six warm-up layouts. On the harder tasks, the best observed peg program lifted the object on all eight development layouts. No generated program completed a hard task in the trials through Step 6.

**Later development work.** A [controlled grip and wrist experiment](studies/experiments/HOUSING.md#matched-results) completed 14/16 peg insertions. The [numerical searches](studies/experiments/NUMERIC.md) and [single-edit comparison](studies/experiments/EDITS.md) start from manually designed derivatives of one generated controller. Their results and costs are separate from this snapshot. The [five peg pilots](studies/experiments/FEASIBILITY.md) and [three other tasks](studies/experiments/OBJECTS.md) return to independent DeepSeek searches. The [new Step 8 cohort](studies/experiments/MECHANISM.md) then produced the first autonomous peg insertions and supplied 18 independent parents for paired edits. [Compare the first win](studies/experiments/results/discovery/insertions/1112-6-43.mp4) with [its parent](studies/experiments/results/discovery/insertions/1112-4-43.mp4). The official panels were still reserved at this point.

All results in this historical section use development layouts. The [study protocol](PROTOCOL.md) separates them from the registered panels. The [project plan](PLAN.md) explains the task choices.

[Implementation](#what-was-built) · [Task results](#what-the-robot-did) · [Controls](#sensor-checks-and-handwritten-controls) · [Matched pilot](#matched-autonomous-peg-pilot) · [Costs](#development-cost) · [Verification](#verify-the-evidence)

## What was built

| Step and commit | Implementation | Evidence |
|---|---|---|
| 1 · `6a947f4` | Compared the 11 [assignment references](references/README.md) with eight related studies. The question narrowed to using downstream clearance across scenes to decide which function to edit. | [Literature review and competing approaches](references/REVIEW.md) |
| 2 · `244eb87` | Added seeded ManiSkill resets, calibrated RGB-D, native stopping rules, action recording, videos and state-hash replay. | [Warm-up diagnostics](DEVELOPMENT.md#local-evaluator-check) replayed 2,032 actions in 16 episodes. |
| 3 · `5787577` | Isolated each generated policy in a fresh worker. Exposed cameras, joints and robot helpers. Kept simulator state, private poses, contacts and the model key outside. Added ToolHang to the benchmark design. | [Worker boundary](DEVELOPMENT.md#worker-boundary), [sandbox tests](../tests/test_sandbox.py) and [sensor checks](DEVELOPMENT.md#offline-geometry-check) |
| 4 · `0b2c6be` | Implemented the three hard tasks, including the robosuite adapter and a procedural kit variant. Matched initial layouts and observations across policies. | [Pilot](benchmarks/PILOT.md), [task tests](../tests/test_hard_tasks.py) and [scene allocation](../benchmarks/splits.json) |
| 5 · `51022a4` | Automated proposals, validation, execution, ranking, parent selection, mutation, checkpoint recovery and replay. Kept distinct behaviors and charged rejected edits. | [Search histories](src/search/README.md#results-on-development-scenes) and [saved responses](../benchmarks/search/) |
| 6 · `7ae0df9` | Added sensor-based phase diagnosis, estimates of finger clearance and reachability, and enforcement of edit permissions A–C. | [Rule and limitations](src/search/REPAIR.md), [controls](../benchmarks/repair/controls.json) and [matched pilot](../benchmarks/repair/comparison.json) |

## What the robot did

### Warm-ups and initial hard-task pilot

The handwritten RGB-D check scored 6/6 on StackCube and 2/6 on StackPyramid. Both tasks served as evaluator diagnostics. A separate [isolated example](../examples/stack_cube.py) recovered an occluded pickup with the wrist camera and scored 6/6 on StackCube.

For each hard task, one [initial DeepSeek proposal](../benchmarks/initial/) and one fixed random action stream ran on seeds 0, 1, 2, 3, 17, 23, 42 and 43. The evaluator replayed all [48 episodes](../benchmarks/pilot.json) and 12,808 executed actions, including prefixes before policy errors.

| Task | Random | Initial DeepSeek | What stopped the generated policy |
|---|---:|---:|---|
| PegInsertionSide | 0/8 | 0/8 | It approached on three layouts but failed to align the jaws with the peg. |
| ProceduralKits | 0/8 | 0/8 | It included robot points in the piece estimate and used incorrect socket spacing. |
| ToolHang | 0/8 | 0/8 | An out-of-scope observation caused eight callback errors. A separate manual fix reached timeout without assembly. |

The official AssemblingKits assets were unavailable. [ProceduralKits](../src/evaluator/kits.py) preserves the scoring logic and changes the asset distribution. Scores apply to this variant only. The random action policy checks the evaluator. The later phase-only baseline used the same model and feedback as the geometry method.

### First autonomous searches

| Search | Proposals | Episodes | Result |
|---|---:|---:|---|
| [StackCube](benchmarks/search/stack.json) | 8 | 48 | Both founders scored 0/6. Slot 5 scored 6/6 after three successive mutations. Slot 6 repeated its actions. |
| [PegInsertionSide](../benchmarks/search/peg.json) | 6 | 48 | 0/48 insertions and no lifts. The monitor missed two brief grasps on the same scene. |

The [StackCube parent](benchmarks/search/stack-4-scene-3.mp4) ran out of time before releasing the cube. Its [successful child](benchmarks/search/stack-5-scene-3.mp4) changed timing and grasp height together. The [peg failure](benchmarks/search/peg-1-scene-17.mp4) happened before the clearance rule could matter.

### Sensor checks and handwritten controls

The [calibration audit](../benchmarks/repair/calibration.json) accepted complete reset fits on 58/64 pegs, 53/64 kits and 12/12 ToolHang scenes. It abstained on the remaining layouts. The [error measurements](src/search/REPAIR.md#calibration-on-development-scenes) informed the perturbations. They describe the accepted views only.

The [reference controller](../benchmarks/repair_pilot.py) varied the grip or lateral alignment on the same eight peg scenes. Each scene could cast one vote for changing the grasp. The rule combined those votes into one decision for each controller.

| Handwritten condition and video | Native insertions | Finger contacted the fixture first | Grasp votes / placement failures | Edit selected by C |
|---|---:|---:|---:|---|
| [Forward grip](benchmarks/repair/forward.mp4) | 0/8 | 6/8 | 6/8 | `grasp` |
| [Lateral miss](benchmarks/repair/lateral.mp4) | 0/8 | 0/8 | 0/8 | `place` |
| [Aligned](benchmarks/repair/aligned.mp4) | 6/8 | 0/8 | 0/2 | `place` |

Five forward-grip scenes had both a vote and a finger-first contact. The two sets of six differed on scenes 1 and 2. A prediction at the target pose and the first physical contact measure different events. All six successful insertions came from the handwritten reference. Its code and demonstrations stayed outside the search.

### Matched autonomous peg pilot

The [three conditions](src/search/REPAIR.md#three-edit-conditions) shared two independently generated founders, eight resets and one search seed (`202601`). Each proposed one edit to founder 1. This pilot added the same RGB-D helpers to every condition, so the improvement in lifting since Step 5 cannot be attributed to redirection.

| Condition and transcript | Edit | Charged scene slots | Executions | Native insertions |
|---|---|---:|---:|---:|
| [A · Unrestricted](../benchmarks/repair/unrestricted.json) | Changed all four phases | 24 | 24 | 0/24 |
| [B · Phase-only](../benchmarks/repair/phase.json) | Rejected incomplete source | 24 | 16 | 0/16 |
| [C · Geometry-aware](../benchmarks/repair/clearance.json) | Changed transport | 24 | 24 | 0/24 |

**Counting the evidence.** Nine proposal slots across conditions cost 72 scene slots. One rejection consumed eight slots without simulation. The 64 executions include the two founders evaluated once per condition. Four distinct runnable programs on eight layouts give **32 distinct program–scene pairs**. This is one matched search group.

Founder 1 lifted the peg on 8/8 layouts but spent its 100 actions on perception (2), grasp (58) and transport (40). It never called `place`. B and C sent identical transport requests and received different replies. The [unrestricted edit](benchmarks/repair/autonomous.mp4) reached the opening on scene 0 at step 80. Across the two runnable edits, 12 trials reached placement. Nine had incomplete views and three showed possible slip. None supported a grasp change.

**What changed during debugging.** Phase tags exposed edits to code that had never run. A [replay audit](src/search/REPAIR.md#costs-and-replay-audit) also corrected the interpretation of seven releases after occlusion. The published terminal diagnoses reflect that correction. Prompts, actions, scores and rankings stayed the same. No autonomous edit was redirected, so the pilot cannot establish whether the rule improves success.

## Development cost

These counts cover the reported generation and evaluation runs, including documented debugging attempts. They exclude handwritten checks, calibration, verification replays and tests. Episodes include the 24 random-policy comparisons in Step 4. Shared replies count once in the request and token columns.

| Work | Distinct DeepSeek requests | Input + output tokens | Simulator episodes |
|---|---:|---:|---:|
| [Step 4 · Initial pilot](benchmarks/PILOT.md#design) | 3 | 9,151 | 48 |
| [Step 5 · Published searches](src/search/README.md#results-on-development-scenes) | 14 | 63,178 | 96 |
| Step 5 · Earlier debugging runs | 7 | 25,523 | 23 |
| [Step 6 · Preliminary search, including founders](src/search/REPAIR.md#costs-and-replay-audit) | 4 | 26,267 | 32 |
| Step 6 · Three fresh edits and reevaluation of shared founders | 3 | 22,632 | 64 |
| **Total for these runs** | **31** | **146,751** | **263** |

The per-condition [comparison](../benchmarks/repair/comparison.json) charges the two shared founders to each method for budget parity. Adding those token columns to the preliminary search would count the same replies again. Published transcripts cover the two Step 5 searches and the three Step 6 conditions. The earlier debugging counts come from the linked development reports.

## Verify the evidence

At `7ae0df9`, a separate checkout without an API key reused the locked Python environment on an RTX 3060 Ti. All 201 tests passed with 20 upstream logging deprecation warnings. Both Step 5 transcripts and all three Step 6 transcripts reproduced byte for byte. Comparing runs matched 7,228 and 6,464 simulator state hashes respectively, including resets. Replaying a recorded model reply does not measure variation across fresh generations.

After [installation](DEVELOPMENT.md#install), run these checks from the repository root without a GPU or API key. They validate the split manifest and rebuild the published counts, requests and decisions.

```bash
uv run --locked python -m benchmarks.splits
uv run --locked python -m pytest -q -k 'published_pilot or saved_search or paired_transcripts or control_ledger'
```

The following check uses only tracked files to count unique programs and scene pairs in the matched pilot.

```bash
uv run --locked python - <<'PY'
from pathlib import Path
from search import logs

root = Path("benchmarks/repair")
report = logs.read(root / "comparison.json")
edits, pairs = {}, []
for name, arm in report["arms"].items():
    run = logs.read(root / f"{name}.json")
    edits[name] = run["turns"][-1]
    for turn in run["turns"]:
        decision = turn["decision"]
        if decision["status"] == "evaluated":
            assert len(decision["trials"]) == len(run["config"]["scenes"])
            pairs.extend((decision["policy"], seed) for seed in run["config"]["scenes"])
assert edits["phase"]["request"] == edits["clearance"]["request"]
assert edits["phase"]["generation"]["source"] != edits["clearance"]["generation"]["source"]
print(len(pairs), "executions,", len(set(pairs)), "pairs,", len({p for p, _ in pairs}), "programs")
PY
```

For the full GPU checks, follow the [hard-task pilot](DEVELOPMENT.md#reproduce-the-hard-task-pilot), [Step 5 searches](src/search/README.md#reproduce-without-a-key), [calibration and controls](src/search/REPAIR.md#reproduce-the-checks) and [Step 6 searches](src/search/REPAIR.md#replay-all-three-conditions-without-a-key) in sequence. Use fresh output paths. The repository includes transcripts and summary records. Local per-episode logs under `runs/` are regenerated by those commands.
