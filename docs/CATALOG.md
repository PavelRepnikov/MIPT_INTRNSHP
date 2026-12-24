# Documentation catalog

[Start here](README.md) · [Search all guides offline](index.html)

The entries below include guides, viewers, reports and their TeX sources. For third-party papers, see the [bibliography](references/README.md).

[Project guide](#project-guide) · [Program search](#program-search) · [Benchmarks](#benchmarks) · [Development experiments](#development-experiments) · [Parallel collection](#parallel-collection) · [Study design](#study-design) · [Main study and follow-ups](#main-study-and-follow-ups) · [Wrist camera feedback](#wrist-camera-feedback) · [Search allocation](#search-allocation) · [Autonomous failure repair](#autonomous-failure-repair) · [Branch-restricted repair](#branch-restricted-repair) · [Recovery during insertion](#recovery-during-insertion) · [Joint grasp and alignment](#joint-grasp-and-alignment) · [Autonomous controller discovery](#autonomous-controller-discovery) · [Cross-task hypotheses](#cross-task-hypotheses) · [Checking motion forecasts](#checking-motion-forecasts) · [Preserving skills during program search](#preserving-skills-during-program-search) · [Comparing robot programs on matched starts](#comparing-robot-programs-on-matched-starts) · [Engineering pilots](#engineering-pilots) · [Literature](#literature)

## Project guide

- [Documentation home](README.md) · `README.md`
- [From a DeepSeek reply to a robot action](CODE_TOUR.md) · `CODE_TOUR.md`
- [Assignment plan and progress](PLAN.md) · `PLAN.md`
- [Before the first official search](PREFLIGHT.md) · `PREFLIGHT.md`
- [Project overview, setup and evaluator](PROJECT.md) · `PROJECT.md`
- [Study protocol for geometry-guided repair](PROTOCOL.md) · `PROTOCOL.md`
- [Project results](RESULTS.md) · `RESULTS.md`
- [Как посмотреть, чему научилась DeepSeek](START_HERE.md) · `START_HERE.md`
- [StackCube · Two programs on layout 3](stackcube.html) · `stackcube.html`
- [MIPT assignment](test_task_evolve%20%283%29.pdf) · `test_task_evolve (3).pdf`

## Program search

- [Evolving robot programs with DeepSeek](search/README.md) · `search/README.md`
- [Which function should change after a failed placement?](search/REPAIR.md) · `search/REPAIR.md`

## Benchmarks

- [MimicGen Three Piece Assembly D2](benchmarks/ASSEMBLY.md) · `benchmarks/ASSEMBLY.md`
- [Hard-task development pilot](benchmarks/PILOT.md) · `benchmarks/PILOT.md`

## Development experiments

- [Research experiment manager](experiments/README.md) · `experiments/README.md`
- [Measuring a grip before the object moves](experiments/ATTACHMENT.md) · `experiments/ATTACHMENT.md`
- [Which single change helps?](experiments/EDITS.md) · `experiments/EDITS.md`
- [When to measure peg clearance](experiments/ENTRY.md) · `experiments/ENTRY.md`
- [When should a search reconsider the grip?](experiments/EXPLORATION.md) · `experiments/EXPLORATION.md`
- [Step 7 · Can autonomous searches supply parents for paired edits?](experiments/FEASIBILITY.md) · `experiments/FEASIBILITY.md`
- [Step 7 sampling plan](experiments/FEASIBILITY_PLAN.md) · `experiments/FEASIBILITY_PLAN.md`
- [Which grip did the model execute?](experiments/GRIP_AUDIT.md) · `experiments/GRIP_AUDIT.md`
- [A grip that leaves room for the wrist camera](experiments/HOUSING.md) · `experiments/HOUSING.md`
- [Can sensor evidence choose the right edit?](experiments/MECHANISM.md) · `experiments/MECHANISM.md`
- [Step 8 · Testing whether a grasp edit helps](experiments/MECHANISM_PLAN.md) · `experiments/MECHANISM_PLAN.md`
- [Do the recommended edits help a local search?](experiments/NUMERIC.md) · `experiments/NUMERIC.md`
- [Step 7 on kits and the two assembly tasks](experiments/OBJECTS.md) · `experiments/OBJECTS.md`
- [Measuring the opening again after pickup](experiments/REOBSERVATION.md) · `experiments/REOBSERVATION.md`
- [Estimating a partially hidden square opening](experiments/SQUARE.md) · `experiments/SQUARE.md`
- [Do the gains from autonomous search transfer?](experiments/TRANSFER.md) · `experiments/TRANSFER.md`
- [Do changes in the search leader carry over to other layouts?](experiments/TRANSFER_PLAN.md) · `experiments/TRANSFER_PLAN.md`
- [Development runs](experiments/results/development.html) · `experiments/results/development.html`
- [Did the insert fit? · Three Piece Assembly D2](experiments/results/discovery/assembly.html) · `experiments/results/discovery/assembly.html`
- [Autonomous discovery runs](experiments/results/discovery/searches.html) · `experiments/results/discovery/searches.html`
- [Peg insertion · Transfer across layouts](experiments/results/transfer/index.html) · `experiments/results/transfer/index.html`
- [Peg insertion · Discovery replay](experiments/results/discovery/insertions/index.html) · `experiments/results/discovery/insertions/index.html`
- [Grasp or placement? · Paired peg edits](experiments/results/discovery/paired/index.html) · `experiments/results/discovery/paired/index.html`

## Parallel collection

- [Collect independent scenes in parallel](collection/README.md) · `collection/README.md`

## Study design

- [Running the registered autonomous study](study/README.md) · `study/README.md`
- [Deviations from the registered study](study/DEVIATIONS.md) · `study/DEVIATIONS.md`
- [Decisions before the Step 9 power calculation](study/PLANNING.md) · `study/PLANNING.md`
- [How much can the study tell us?](study/POWER.md) · `study/POWER.md`

## Main study and follow-ups

- [Which Robot Programs Transfer?](report/README.md) · `report/README.md`
- [After three programs, should the agent edit or keep sampling?](report/branch/README.md) · `report/branch/README.md`
- [Can public feedback distinguish the frame from the wrench?](report/cues/README.md) · `report/cues/README.md`
- [Is one correction per program enough?](report/feedback/README.md) · `report/feedback/README.md`
- [How many searches and how many starts?](report/next/README.md) · `report/next/README.md`
- [Do the selected programs transfer to new starts?](report/portability/README.md) · `report/portability/README.md`
- [Is a stronger program already in the search?](report/race/README.md) · `report/race/README.md`
- [Can sensor evidence pick a better program from the same search?](report/ranking/README.md) · `report/ranking/README.md`
- [Which camera measurement matters at insertion?](report/refit/README.md) · `report/refit/README.md`
- [Registered results and original evidence](report/results/README.md) · `report/results/README.md`
- [Can an autonomous search supply its own backup?](report/routing/README.md) · `report/routing/README.md`
- [Which generated programs benefit from measuring the held peg?](report/uptake/README.md) · `report/uptake/README.md`
- [Which selected programs could fail before moving?](report/FRAMES.md) · `report/FRAMES.md`
- [What to change in the next autonomous search](report/IMPROVEMENTS.md) · `report/IMPROVEMENTS.md`
- [Coordinate correction to the offline camera check](report/KIT_AXES.md) · `report/KIT_AXES.md`
- [Is the missing socket present in the measured geometry?](report/KIT_DIAGNOSIS.md) · `report/KIT_DIAGNOSIS.md`
- [What the wrist image adds at placement](report/PEG_RESULTS.md) · `report/PEG_RESULTS.md`
- [Would a coding agent get useful evidence about the peg at placement?](report/PEG_SIGNAL.md) · `report/PEG_SIGNAL.md`
- [How often does a search get stuck on one proposal?](report/REPAIRS.md) · `report/REPAIRS.md`
- [Verify the autonomous study](report/REPRODUCTION.md) · `report/REPRODUCTION.md`
- [Does the frame stay in the gripper?](report/TOOL_LIFTS.md) · `report/TOOL_LIFTS.md`
- [ToolHang has two separate gaps before assembly](report/TOOL_RESULTS.md) · `report/TOOL_RESULTS.md`
- [When Should a Robot Planner Change Its Grasp?](report/development.pdf) · `report/development.pdf`
- [Which Robot Programs Transfer?](report/final.pdf) · `report/final.pdf`
- [Paper source](report/final.tex) · `report/final.tex`
- [Paper source](report/study.tex) · `report/study.tex`
- [Which searches should get seven more edits?](report/branch/RESULTS.md) · `report/branch/RESULTS.md`
- [Which ToolHang search trajectories are shown?](report/cues/CASES.md) · `report/cues/CASES.md`
- [Can the agent tell when it is carrying the frame?](report/cues/RESULTS.md) · `report/cues/RESULTS.md`
- [Can the robot see what it lifted?](report/cues/index.html) · `report/cues/index.html`
- [Give the agent evidence of changing grip error](report/feedback/RESULTS.md) · `report/feedback/RESULTS.md`
- [More independent searches or more starts per selection?](report/next/RESULTS.md) · `report/next/RESULTS.md`
- [Do wider validation choices work on new starts?](report/portability/RESULTS.md) · `report/portability/RESULTS.md`
- [Does the validation result depend on which layouts come first?](report/race/ORDER.md) · `report/race/ORDER.md`
- [Which generated programs did validation miss?](report/race/RESULTS.md) · `report/race/RESULTS.md`
- [Which robot programs did validation miss?](report/race/index.html) · `report/race/index.html`
- [Which changes should the videos show?](report/refit/CASES.md) · `report/refit/CASES.md`
- [Which observation changed the insertion?](report/refit/RESULTS.md) · `report/refit/RESULTS.md`
- [Peg insertion · A measured pose in the hand](report/refit/index.html) · `report/refit/index.html`
- [Which robot programs transfer? · Paired search results](report/results/index.html) · `report/results/index.html`
- [Avoiding a first-command error did not produce a new kit solution](report/routing/RESULTS.md) · `report/routing/RESULTS.md`
- [Which generated programs used a new estimate of the peg?](report/uptake/RESULTS.md) · `report/uptake/RESULTS.md`
- [How many robot searches and how many starts?](report/next/results/index.html) · `report/next/results/index.html`

## Wrist camera feedback

- [Can camera feedback improve autonomous peg insertion?](wrist/README.md) · `wrist/README.md`
- [How often would we deploy a useful program?](wrist/planning/README.md) · `wrist/planning/README.md`
- [Which repair attempts were worth another slot?](wrist/retries/README.md) · `wrist/retries/README.md`
- [Which runs will be shown?](wrist/EXAMPLES.md) · `wrist/EXAMPLES.md`
- [Recovering a rejected duplicate for the static code count](wrist/EXPORT.md) · `wrist/EXPORT.md`
- [Collection and analysis notes](wrist/NOTES.md) · `wrist/NOTES.md`
- [Can a coding agent discover a correction from its own wrist camera?](wrist/PROTOCOL.md) · `wrist/PROTOCOL.md`
- [Verify the peg feedback pilot](wrist/REPRODUCTION.md) · `wrist/REPRODUCTION.md`
- [What the peg experiments tell us](wrist/RESULTS.md) · `wrist/RESULTS.md`
- [From camera feedback to code · Peg insertion study](wrist/index.html) · `wrist/index.html`
- [Can a Coding Agent Use Camera Feedback to Improve Peg Insertion?](wrist/pilot.pdf) · `wrist/pilot.pdf`
- [Paper source](wrist/pilot.tex) · `wrist/pilot.tex`
- [Does the founder rule work in new searches?](wrist/allocation/PLAN.md) · `wrist/allocation/PLAN.md`
- [Which searches discovered useful corrections before selection?](wrist/archive/PLAN.md) · `wrist/archive/PLAN.md`
- [Selecting one program from several searches](wrist/deployment/METHOD.md) · `wrist/deployment/METHOD.md`
- [Can an editing decision and a validation score work together?](wrist/deployment/PLAN.md) · `wrist/deployment/PLAN.md`
- [Which placement decisions can we attribute to a changed request?](wrist/detail/PLAN.md) · `wrist/detail/PLAN.md`
- [Where did the peg stop?](wrist/geometry/PLAN.md) · `wrist/geometry/PLAN.md`
- [Would the coding agent ever see a useful warning?](wrist/opportunity/PLAN.md) · `wrist/opportunity/PLAN.md`
- [Can validation identify a useful program among independent searches?](wrist/pooling/PLAN.md) · `wrist/pooling/PLAN.md`
- [Can public observations distinguish attempted advance from actual progress?](wrist/progress/PLAN.md) · `wrist/progress/PLAN.md`
- [When an insertion reaches the opening and stops](wrist/progress/RESULTS.md) · `wrist/progress/RESULTS.md`
- [Reconstruct the camera reading, then rerun the programs](wrist/replication/PLAN.md) · `wrist/replication/PLAN.md`
- [Does the same validation budget recognize more discoveries?](wrist/screening/PLAN.md) · `wrist/screening/PLAN.md`
- [Can repeated tip measurements recover movement the tool center misses?](wrist/trajectory/PLAN.md) · `wrist/trajectory/PLAN.md`

## Search allocation

- [When should a robot coding agent keep editing?](quartet/README.md) · `quartet/README.md`
- [Can a narrow interval miss a rare discovery?](quartet/calibration/README.md) · `quartet/calibration/README.md`
- [Which complete programs would a shorter target put at risk?](quartet/drafts/README.md) · `quartet/drafts/README.md`
- [Can a clean installation reproduce the held-out results?](quartet/verification/README.md) · `quartet/verification/README.md`
- [Which selected programs raise exceptions?](quartet/verification/inspection/README.md) · `quartet/verification/inspection/README.md`
- [Which decisions account for the difference?](quartet/DIAGNOSTICS.md) · `quartet/DIAGNOSTICS.md`
- [Two checks after the replication](quartet/FOLLOWUP.md) · `quartet/FOLLOWUP.md`
- [Can a drafting instruction recover lost proposals?](quartet/NEXT.md) · `quartet/NEXT.md`
- [Collection and verification record](quartet/NOTES.md) · `quartet/NOTES.md`
- [Which starting programs should receive more edits?](quartet/PROTOCOL.md) · `quartet/PROTOCOL.md`
- [Which observations and decisions reproduce?](quartet/REPLAY.md) · `quartet/REPLAY.md`
- [Verify the independent peg allocation experiment](quartet/REPRODUCTION.md) · `quartet/REPRODUCTION.md`
- [When should the coding agent keep editing?](quartet/RESULTS.md) · `quartet/RESULTS.md`
- [How to read the quartet data](quartet/TABLES.md) · `quartet/TABLES.md`
- [Which searches should get edits? · Peg insertion](quartet/index.html) · `quartet/index.html`
- [When Should a Robot Coding Agent Keep Editing?](quartet/quartets.pdf) · `quartet/quartets.pdf`
- [Paper source](quartet/quartets.tex) · `quartet/quartets.tex`
- [Which completed drafts would a shorter target put at risk?](quartet/drafts/PLAN.md) · `quartet/drafts/PLAN.md`
- [When validation ties, can the search scores help?](quartet/ties/PLAN.md) · `quartet/ties/PLAN.md`
- [Can a clean installation reproduce all the held-out decisions?](quartet/verification/PLAN.md) · `quartet/verification/PLAN.md`
- [Which selected programs raise exceptions?](quartet/verification/inspection/PLAN.md) · `quartet/verification/inspection/PLAN.md`

## Autonomous failure repair

- [Can DeepSeek repair a failing robot program?](recovery/README.md) · `recovery/README.md`
- [Could the repair keep a successful motion?](recovery/confirmation/README.md) · `recovery/confirmation/README.md`
- [Which generated changes repaired an error?](recovery/subsets/README.md) · `recovery/subsets/README.md`
- [Can a change protect an existing insertion?](recovery/transfer/README.md) · `recovery/transfer/README.md`
- [What happened after a repair?](recovery/DIAGNOSTICS.md) · `recovery/DIAGNOSTICS.md`
- [How close did a repaired program get?](recovery/GEOMETRY.md) · `recovery/GEOMETRY.md`
- [Do the same exceptions recur?](recovery/LOCATIONS.md) · `recovery/LOCATIONS.md`
- [Collection record](recovery/NOTES.md) · `recovery/NOTES.md`
- [Can a coding agent repair robot programs from its own camera observations?](recovery/PROTOCOL.md) · `recovery/PROTOCOL.md`
- [Independent execution check](recovery/REPLAY.md) · `recovery/REPLAY.md`
- [Reproduce the autonomous repair test](recovery/REPRODUCTION.md) · `recovery/REPRODUCTION.md`
- [Which failures did the coding agent repair?](recovery/RESULTS.md) · `recovery/RESULTS.md`
- [Review the autonomous repair archive](recovery/REVIEW.txt) · `recovery/REVIEW.txt`
- [Read the repair data](recovery/TABLES.md) · `recovery/TABLES.md`
- [After the exception · Autonomous robot repair](recovery/index.html) · `recovery/index.html`
- [Can a Coding Agent Repair a Failing Robot Program?](recovery/repair.pdf) · `recovery/repair.pdf`
- [Paper source](recovery/repair.tex) · `recovery/repair.tex`
- [How close were the repaired motions to inserting?](recovery/confirmation/APPROACH.md) · `recovery/confirmation/APPROACH.md`
- [Does the apparent repair on draft 170 repeat on unseen layouts?](recovery/confirmation/PLAN.md) · `recovery/confirmation/PLAN.md`
- [Verify the fixed-program replication](recovery/confirmation/REPRODUCTION.md) · `recovery/confirmation/REPRODUCTION.md`
- [Which target estimates changed?](recovery/confirmation/SENSORS.md) · `recovery/confirmation/SENSORS.md`
- [Which generated changes repair a failing program?](recovery/subsets/PLAN.md) · `recovery/subsets/PLAN.md`
- [Reproduce the phase experiment](recovery/subsets/REPRODUCTION.md) · `recovery/subsets/REPRODUCTION.md`
- [Can an autonomous repair keep a demonstrated skill?](recovery/transfer/PLAN.md) · `recovery/transfer/PLAN.md`
- [Verify the preservation check](recovery/transfer/REPRODUCTION.md) · `recovery/transfer/REPRODUCTION.md`

## Branch-restricted repair

- [Where should a robot repair run?](guard/README.md) · `guard/README.md`
- [A guard protected two insertions in one previously generated program](guard/case/README.md) · `guard/case/README.md`
- [Correction to the estimated historical population](guard/CENSUS.md) · `guard/CENSUS.md`
- [Collection and verification costs](guard/COSTS.md) · `guard/COSTS.md`
- [How much of the repair is mechanical?](guard/DIAGNOSTICS.md) · `guard/DIAGNOSTICS.md`
- [Which changes did the agent actually find?](guard/GENERATION.md) · `guard/GENERATION.md`
- [How to interpret the repair comparison](guard/INFERENCE.md) · `guard/INFERENCE.md`
- [Did the repair change the approach or simply run longer?](guard/MOTION.md) · `guard/MOTION.md`
- [Can a coding agent fix missing targets without disturbing working insertions?](guard/PLAN.md) · `guard/PLAN.md`
- [Reproduce branch-restricted autonomous repair](guard/REPRODUCTION.md) · `guard/REPRODUCTION.md`
- [Branch-restricted repair on 14 other programs](guard/RESULTS.md) · `guard/RESULTS.md`
- [Review the branch restriction archive](guard/REVIEW.txt) · `guard/REVIEW.txt`
- [Which programs entered the paired comparison?](guard/SAMPLE.md) · `guard/SAMPLE.md`
- [Where Should a Robot Repair Run?](guard/branch.pdf) · `guard/branch.pdf`
- [Paper source](guard/branch.tex) · `guard/branch.tex`
- [Where should a robot repair run?](guard/index.html) · `guard/index.html`

## Recovery during insertion

- [Can another movement rescue a stalled peg?](rewind/README.md) · `rewind/README.md`
- [What touches the fixture during the selected movement?](rewind/CONTACTS.md) · `rewind/CONTACTS.md`
- [Can the robot switch in one uninterrupted run?](rewind/FORWARD.md) · `rewind/FORWARD.md`
- [Can another movement rescue a stalled peg?](rewind/PLAN.md) · `rewind/PLAN.md`
- [Reproduce the rewind experiment](rewind/REPRODUCTION.md) · `rewind/REPRODUCTION.md`
- [Does the backward target contribute to the selected movement?](rewind/RETREAT.md) · `rewind/RETREAT.md`
- [Can a stalled peg recover? · Rewind study](rewind/index.html) · `rewind/index.html`
- [Can a Stalled Peg Insertion Recover?](rewind/rewind.pdf) · `rewind/rewind.pdf`
- [Paper source](rewind/rewind.tex) · `rewind/rewind.tex`

## Joint grasp and alignment

- [Before the push](joint/README.md) · `joint/README.md`
- [Finding the opening during pickup](joint/aperture/README.md) · `joint/aperture/README.md`
- [When should the robot change its pickup?](joint/grip/README.md) · `joint/grip/README.md`
- [Can the robot tell when it is ready to push?](joint/pace/README.md) · `joint/pace/README.md`
- [Can the first camera view tell the robot which grip to use?](joint/route/README.md) · `joint/route/README.md`
- [Can joint search discover a better grasp and approach?](joint/PLAN.md) · `joint/PLAN.md`
- [Verify the peg searches or try a new one](joint/REPRODUCTION.md) · `joint/REPRODUCTION.md`
- [REVIEW.txt](joint/REVIEW.txt) · `joint/REVIEW.txt`
- [Before the push · A peg insertion experiment](joint/index.html) · `joint/index.html`
- [Searching Grasp and Alignment Together for Robotic Insertion](joint/joint.pdf) · `joint/joint.pdf`
- [Paper source](joint/joint.tex) · `joint/joint.tex`
- [Can a robot find an opening it initially missed?](joint/aperture/PLAN.md) · `joint/aperture/PLAN.md`
- [Can the search learn when to change the pickup?](joint/grip/PLAN.md) · `joint/grip/PLAN.md`
- [Reproduce the pickup experiment](joint/grip/REPRODUCTION.md) · `joint/grip/REPRODUCTION.md`
- [Learning When to Change the Grip for Peg Insertion](joint/grip/grip.pdf) · `joint/grip/grip.pdf`
- [Paper source](joint/grip/grip.tex) · `joint/grip/grip.tex`
- [Where to grip · Peg insertion](joint/grip/index.html) · `joint/grip/index.html`
- [Can the robot learn when it is ready to push?](joint/pace/PLAN.md) · `joint/pace/PLAN.md`
- [Can an initial camera view select a better insertion strategy?](joint/route/PLAN.md) · `joint/route/PLAN.md`
- [Can we use just the first image to repair a missing target?](joint/aperture/schedule/PLAN.md) · `joint/aperture/schedule/PLAN.md`
- [What changes when one pickup setting returns to its original value?](joint/grip/ablation/PLAN.md) · `joint/grip/ablation/PLAN.md`

## Autonomous controller discovery

- [Can DeepSeek discover a robot controller from scratch?](discovery/README.md) · `discovery/README.md`
- [Does the assembly stay together?](discovery/ASSEMBLY_CHECK.md) · `discovery/ASSEMBLY_CHECK.md`
- [Can repeated misses hide physical progress?](discovery/BLIND_SPOTS.md) · `discovery/BLIND_SPOTS.md`
- [Can the saved controllers produce the same motions again?](discovery/CLOSED_LOOP.md) · `discovery/CLOSED_LOOP.md`
- [Какая строка программы управляла рукой](discovery/EXECUTION_RU.md) · `discovery/EXECUTION_RU.md`
- [Как запустить самостоятельный поиск](discovery/LAB_RU.md) · `discovery/LAB_RU.md`
- [Can a controller use code from a different task?](discovery/LIBRARY.md) · `discovery/LIBRARY.md`
- [Checks on what the agent discovered](discovery/OBSERVATIONS.md) · `discovery/OBSERVATIONS.md`
- [Protocol for the first autonomous controller pilot](discovery/PROTOCOL.md) · `discovery/PROTOCOL.md`
- [Does the program obtain a target after the first image?](discovery/REMEASURE.md) · `discovery/REMEASURE.md`
- [Reproduce the autonomous discovery pilot](discovery/REPRODUCTION.md) · `discovery/REPRODUCTION.md`
- [Which public estimates are available at reset?](discovery/SENSOR_CHECK.md) · `discovery/SENSOR_CHECK.md`
- [Как DeepSeek искала программу управления роботом](discovery/START_RU.md) · `discovery/START_RU.md`
- [Which readings did the model lose?](discovery/TRACE_CHECK.md) · `discovery/TRACE_CHECK.md`
- [Could the literal comparison miss an adaptation?](discovery/TRANSFER_CHECK.md) · `discovery/TRANSFER_CHECK.md`
- [Does Seeing Other Tasks Help a Robot Coding Agent?](discovery/discovery.pdf) · `discovery/discovery.pdf`
- [Paper source](discovery/discovery.tex) · `discovery/discovery.tex`
- [Как DeepSeek ищет программу для робота](discovery/index.html) · `discovery/index.html`

## Cross-task hypotheses

- [Помогает ли перенос гипотез между задачами?](lessons/README.md) · `lessons/README.md`
- [Что DeepSeek придумала сама и где разошлись слова и действия](lessons/OBSERVATIONS_RU.md) · `lessons/OBSERVATIONS_RU.md`
- [Пилот по переносу проверяемых гипотез между задачами](lessons/PROTOCOL.md) · `lessons/PROTOCOL.md`
- [Как проверяются повторы в симуляторе](lessons/REPLAY_RU.md) · `lessons/REPLAY_RU.md`
- [Как воспроизвести исследование переноса из Kits](lessons/REPRODUCTION.md) · `lessons/REPRODUCTION.md`
- [Проверка внезапных остановок программ сборки](lessons/RUNTIME_RU.md) · `lessons/RUNTIME_RU.md`
- [Какая альтернатива остаётся при нулевом счёте](lessons/TIES_RU.md) · `lessons/TIES_RU.md`
- [Чужие гипотезы · Как DeepSeek учится управлять роботом](lessons/index.html) · `lessons/index.html`
- [Can a Robot Coding Agent Transfer a Hypothesis?](lessons/lessons.pdf) · `lessons/lessons.pdf`
- [Paper source](lessons/lessons.tex) · `lessons/lessons.tex`

## Checking motion forecasts

- [Стал ли робот чаще решать задачу после проверки прогноза DeepSeek?](intent/README.md) · `intent/README.md`
- [Влияет ли выбор ядра на остановку программы?](intent/AFFINITY_RU.md) · `intent/AFFINITY_RU.md`
- [Перенос правила выбора на четыре задачи из двух архивов](intent/ARCHIVES_RU.md) · `intent/ARCHIVES_RU.md`
- [Какие условия успеха оставались невыполненными?](intent/CONDITIONS_RU.md) · `intent/CONDITIONS_RU.md`
- [Когда робот опровергает комментарий DeepSeek](intent/OBSERVATIONS_RU.md) · `intent/OBSERVATIONS_RU.md`
- [Предварительный план третьего пилота](intent/PROTOCOL.md) · `intent/PROTOCOL.md`
- [Как проверим движение и воспроизводимость](intent/REPLAY_RU.md) · `intent/REPLAY_RU.md`
- [Как перепроверить опыт с прогнозом движения](intent/REPRODUCTION.md) · `intent/REPRODUCTION.md`
- [Проверка остановок изолированного процесса](intent/RUNTIME_RU.md) · `intent/RUNTIME_RU.md`
- [Можно ли узнать о подъёме предмета по движению руки?](intent/SIGNALS_RU.md) · `intent/SIGNALS_RU.md`
- [Прогноз и движение · DeepSeek в симуляторе](intent/index.html) · `intent/index.html`
- [Does Checking a Robot Program’s Motion Forecast Help It Solve the Task?](intent/intent.pdf) · `intent/intent.pdf`
- [Paper source](intent/intent.tex) · `intent/intent.tex`

## Preserving skills during program search

- [Какую программу стоит дорабатывать после неудачи?](retention/README.md) · `retention/README.md`
- [Как проверять влияние рекомендации](retention/ANALYSIS_RU.md) · `retention/ANALYSIS_RU.md`
- [Что меняется, если показывать родителя со всеми вариантами?](retention/FAMILY_RU.md) · `retention/FAMILY_RU.md`
- [Что из опыта действительно дошло до следующего запроса?](retention/FEEDBACK_RU.md) · `retention/FEEDBACK_RU.md`
- [Как на отбор могла повлиять остановка процесса](retention/INTERRUPTION_RU.md) · `retention/INTERRUPTION_RU.md`
- [Проверка сбоя при отсутствии цели](retention/MISSING_RU.md) · `retention/MISSING_RU.md`
- [Что придумала DeepSeek и что получилось у робота](retention/OBSERVATIONS_RU.md) · `retention/OBSERVATIONS_RU.md`
- [Четвёртый пилот. Что даёт рекомендация сохранить навык](retention/PROTOCOL.md) · `retention/PROTOCOL.md`
- [Можно ли показать парные примеры в том же бюджете?](retention/REPACK_RU.md) · `retention/REPACK_RU.md`
- [Проверка воспроизводимости программ](retention/REPLAY_RU.md) · `retention/REPLAY_RU.md`
- [Как воспроизвести четвёртый пилот](retention/REPRODUCTION.md) · `retention/REPRODUCTION.md`
- [Работает ли предложенная DeepSeek повторная попытка?](retention/RETRY_RU.md) · `retention/RETRY_RU.md`
- [Может ли модель отличить полезное изменение V?](retention/VARIANTS_RU.md) · `retention/VARIANTS_RU.md`
- [Удержание навыка · Четвёртый пилот DeepSeek](retention/index.html) · `retention/index.html`
- [Which Failed Robot Program Should an Agent Revise?](retention/retention.pdf) · `retention/retention.pdf`
- [Paper source](retention/retention.tex) · `retention/retention.tex`

## Comparing robot programs on matched starts

- [Может ли DeepSeek понять, сработала ли её правка?](contrast/README.md) · `contrast/README.md`
- [Что показал пятый пилот](contrast/ANALYSIS_RU.md) · `contrast/ANALYSIS_RU.md`
- [Проверка переноса сведений о подъёме между задачами](contrast/DECODE_RU.md) · `contrast/DECODE_RU.md`
- [Что было видно через десять команд после отметки](contrast/DELAY_RU.md) · `contrast/DELAY_RU.md`
- [Заметит ли самопроверка различие между двумя вариантами одной программы?](contrast/DISCRIMINATION_RU.md) · `contrast/DISCRIMINATION_RU.md`
- [Как честно сравнить показания в разные моменты](contrast/INTERVALS_RU.md) · `contrast/INTERVALS_RU.md`
- [Что DeepSeek поняла правильно и в чём ошиблась](contrast/OBSERVATIONS_RU.md) · `contrast/OBSERVATIONS_RU.md`
- [Можно ли доверить модели выбор V при ничьей?](contrast/PREFERENCE_RU.md) · `contrast/PREFERENCE_RU.md`
- [Пилот 5 · Сравнение примеров на общей сцене](contrast/PROTOCOL.md) · `contrast/PROTOCOL.md`
- [Почему повторное измерение штифта возвращает пустой ответ?](contrast/REFIT_RU.md) · `contrast/REFIT_RU.md`
- [Как проверяем, что случилось с программой](contrast/REPLAY_RU.md) · `contrast/REPLAY_RU.md`
- [Как воспроизвести пятый пилот](contrast/REPRODUCTION.md) · `contrast/REPRODUCTION.md`
- [Что следующая версия агента могла бы узнать об исполнении кода](contrast/TELEMETRY_RU.md) · `contrast/TELEMETRY_RU.md`
- [Можно ли узнать по движению кисти, что поднялась нужная деталь?](contrast/TRANSFER_RU.md) · `contrast/TRANSFER_RU.md`
- [Can a Robot Program Tell When Its Own Edit Worked?](contrast/contrast.pdf) · `contrast/contrast.pdf`
- [Paper source](contrast/contrast.tex) · `contrast/contrast.tex`
- [Что меняют парные примеры? · Пилот 05](contrast/index.html) · `contrast/index.html`

## Engineering pilots

- [Can one controller reach all three tasks?](cross/PILOT.md) · `cross/PILOT.md`

## Literature

- [Assignment bibliography](references/README.md) · `references/README.md`
- [Как передать другой задаче опыт, который можно проверить](references/DISCOVERY_RU.md) · `references/DISCOVERY_RU.md`
- [Which part of a robot program should evolution repair?](references/REVIEW.md) · `references/REVIEW.md`
