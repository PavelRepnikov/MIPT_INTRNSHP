# Protocol for the first autonomous controller pilot

[Overview](README.md) · [Инструкция по-русски](START_RU.md) · [Task statements](../../PLAN.md#benchmark-selection)

## Question and predictions

Can DeepSeek write, measure and revise an entire robot controller from a blank history? Does giving it experiments from other tasks improve completion on unseen layouts? The earlier [peg result](../../engineering/joint/grip/README.md) is an engineering reference. It used a human-designed controller family. No earlier controller, parameter choices, pilot trajectories or numerical recommendations enter the new search.

**Primary comparison.** We predict higher native completion for `transfer` than `local` on 128 held-out starts for each of four tasks. The comparison removes access to other tasks' experimental reports and programs while keeping the local history, tool contract and target-task budget fixed. Report both per-task differences and their equally weighted mean. Each branch learns its own subsequent history. The effect includes extra context tokens and access to a shared archive. We cannot isolate semantic transfer from extra context or random sampling in this pilot.

**Other questions.** How often do edited controllers retain, gain or lose training wins relative to the shown leader? Do self-designed alternatives change executed commands? Can selection among all alternatives improve on selecting only the primary version from each reply? Does the search find full-task successes after the independent initial draws? These comparisons are descriptive. A lower error rate and a completed task are distinct outcomes.

## Separation of responsibilities

- Humans provide task goals, the Panda interface, calibrated geometry and the existing [sensor estimators](../../../src/evaluator/vision/__init__.py). Estimators use public images and geometric priors. They include task-specific human knowledge. This tests program discovery with that perception interface.
- The [model contract](../../../pilots/discovery/prompts.py) gives no movement schedule, target waypoints, parameter ranges, failure labels, prescribed phases, starting source or list of strategies. The two robot mounts have different calibrated closing axes. We report the measured facts, including the OSC pad reference, to every condition using that mount. We omit the earlier targeted peg correction helper from the advertised interface.
- The model owns all control logic. It writes plain Python functions and may assign module-level names. `act(obs)` is the only required function. Execution starts with empty memory, an experiment index and a numeric logger. Each return supplies all seven action values. There is no human intervention between proposals. Missing or invalid source consumes a request. Humans never correct the program.
- Selection and the public evidence format are fixed in the infrastructure. We log simulator milestones for separate analysis after selection. The model never receives these, simulator rewards, native object poses, seeds, environment handles, internal layout identifiers or assessment results. It does receive the native binary outcome, execution faults and sampled observations on training layouts.
- We retain the existing [isolated evaluator](../../DEVELOPMENT.md#worker-boundary). All proposals are untrusted data. A bounded subprocess parses syntax and names. The isolated Linux worker alone executes the model's source. No access to credentials, other experiments or tools is required inside the worker.

## Model-designed paired experiments

One request produces one program family. The model states a hypothesis, expected result, alternatives, signal definitions, what it learned and any transfer attribution as comments. These are claims. Missing comments do not invalidate runnable code. It can write distinct algorithms or vary any settings using `V`. If it reads `V` we run 0, 1 and 2, otherwise just 0. The host adds only the [index, memory and trace receiver](../../../pilots/discovery/program.py). All versions see the same layout panel with byte-identical starting observations. A duplicated syntax tree in the same history earns no new observations. Identical behavior can still occur across distinct programs and is measured.

`trace(tag, *values)` lets the model decide which sensor-derived quantities to investigate. The last call per step stores an integer tag and up to six finite scalars bounded by 1,024 in magnitude. During training a [second isolated copy](../../../pilots/discovery/probes.py) sees the public input for each accepted action. It returns a predicted action and a numeric report in two ordinary fixed-size packets. No shadow packet goes to the simulator. The host discards the whole measurement sequence if any reproduced command disagrees or if a packet fails validation. These numbers remain untrusted. They cannot change scores or selection. The ordinary worker is authoritative on every panel.

Training feedback includes the first differing action of each alternative from V=0 at absolute tolerance 0.00001 on each coordinate. A shorter prefix counts as different at its end. Also report hand coordinates and finger opening from calibrated forward kinematics, sampled at the beginning, gripper changes and end. The model sees at most ten numeric reports per sampled episode. Long streams prioritize the first and last readings per sampled tag. Coverage of paired gains and losses takes priority over showing every layout. Full episodes remain in the journal. Summary tables include every training outcome.

## Allocation and information flow

We use the full native horizons. All four tasks use a Panda at 20 Hz. The [layout generator](../../../pilots/discovery/design.py) uses seed 2026122091. It rejects seeds below 128 and all seeds in the original [split manifest](../../../benchmarks/splits.json). We also reject every procedural board in those splits or the first 128 starts, and any board already allocated here. We check the assigned board in simulation. The same six training layouts recur across turns and branches. Validation and test starts are disjoint from training and each other. No earlier study is re-scored as part of this allocation.

| Task | Actions | Train | Validation | Test |
|---|---:|---:|---:|---:|
| PegInsertionSide-v1 | 100 | 6 | 16 | 128 |
| ProceduralKits-v1 | 200 | 6 | 16 | 128 |
| ThreePieceAssembly_D2 | 1,000 | 6 | 16 | 128 |
| ToolHang | 1,000 | 6 | 16 | 128 |

The order within each stage is peg, kits, assembly and hanging. We commit a hash of the code, prompts, schedule, machine, evaluator and this document before the first live request. Each later stage requires the preceding decision receipt in Git.

1. **Common beginning.** Two independent draws per task receive identical instructions with no history. Three subsequent calls see their own training evidence. A proposed controller can be rewritten entirely. Store each task's five experiments before opening any transfer path.
2. **Fork.** Both arms begin with the same five families. Each has five further requests and the same simulator allocation. We alternate which arm goes first by turn and task. Neither can see the other's new trials. The 20 initial requests are physically shared. Each independent branch would cost ten requests on the target task.
3. **Validation.** Screen every runnable version on 16 new starts after all generation ends. Freeze six selections per task. The validation set is never fed to a model.
4. **Assessment.** Run each selected policy once per unseen test layout. A repeated selection shares the same execution. Missing selections count as failures. Commit the assessment before interpretation.

The common prompt includes a table of earlier proposals and outcomes. It includes the latest source and sampled measurements on up to four matched starts, plus the leader's source and up to two starts when distinct. Leaders maximize training wins, then minimize execution faults, then favor the later turn and lower V. This recency rule lets iteration continue on all-zero panels. Every accepted program remains eligible for validation.

The transfer prompt additionally includes the leading family, claims and measured outcomes from each other task's **common beginning only**. One of these sources and a sample of its observations are supplied in full, rotating through available tasks in fixed order. With no valid donors, there is nothing to import. The model may adapt or decline an idea. A model citation alone is not evidence that the idea affected a motion. If the serialized body would exceed 112 KiB we retain the outcome table, the latest excerpt with two trials and small donor summaries, and log that compression.

## Selection and analysis

The six pools are the first two independent calls, all five common calls, the common plus local calls, the common plus transfer calls and the latter two pools restricted separately to V=0. For each pool maximize validation wins, minimize validation execution faults, then apply training rank. Restricting the final choice to V=0 leaves the earlier histories intact. It estimates the value of offering alternatives at selection only. Comparing two, five and ten calls changes the generation budget.

Report successes and assignments, paired gains and losses and descriptive 95% Wilson intervals per selected program. For the primary difference and secondary contrasts resample complete paired layout rows within each task independently 10,000 times with NumPy generator seed 2026122092. Use the same draws across contrasts. Report 2.5% and 97.5% quantiles and the mean across tasks. With zero discordant pairs the empirical interval collapses. It cannot establish equivalence. There is **one search fork per task**. Intervals address new layout variation conditional on these controllers. They omit search variability and uncertainty about additional tasks. We make no population-level significance claim.

Plot the best observed training performance by allocated rollout slots and model calls, with held-out results shown separately. Report charged, missing and completed requests, prompt and completion tokens, actual simulations, elapsed time and diagnostic overhead. Classify source changes via syntax trees and trees with numeric constants masked. Audit the selected sources and motion differences before interpreting any discovery. Use the first paired test gain and first loss between transfer and local per task for examples where available. Include first successes or failures otherwise. A deterministic replay must match every executed action, state hash and native outcome before publication. Use simulator-only milestones for post hoc failure analysis.

## Budget and stopping

The pilot uses `deepseek-flash` with thinking disabled, temperature 0.6, at most 6,144 generated tokens per call, no automatic retries and **at most 60 provider requests**. There is one durable reservation per scheduled slot, including interrupted requests. We count the shared archive separately in any cost comparison. The simulator ceilings are 1,080 training assignments, 2,880 validation assignments and 3,072 assessment assignments, before deduplicating identical programs within a stage. Each branch has up to 180 training and 480 validation assignments per task including its common prefix. Training and validation have matched ceilings. A program that crashes may consume fewer actions. Measurements and replay add compute without awarding extra attempts.

Pause safely between jobs if a hardware or service issue arises. Unanswered reservations and interrupted trials count against the budget. A restart can reuse completed evidence. Never buy a replacement call or quietly resample an unfavorable layout. An implementation defect that changes the design requires a recorded deviation. No decision to extend the study depends on an interim success.

Earlier engineering runs and the instrumentation rehearsal are excluded. The latter used 24 eight-action checks on development seeds 0 and 17 with fixed test inputs and no DeepSeek calls. The requested scope is the first pilot. A larger study will require a new allocation and independent model repetitions.
