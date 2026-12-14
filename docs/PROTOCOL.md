# Study protocol for geometry-guided repair

**Development studies and draft main protocol.** The [early autonomous record](RESULTS.md) ends at Step 6. The [Step 7 pilots](../experiments/FEASIBILITY.md) and [cross-task study](../experiments/OBJECTS.md) used the [experiment manager](../experiments/README.md) to sample independent populations. The [Step 8 results](../experiments/MECHANISM.md) follow a [prospective plan](../experiments/MECHANISM_PLAN.md) for a new cohort and matched edits. The confirmatory comparison and final held-out evaluation remain open.

**Scope of the local studies.** [Camera clearance](../experiments/HOUSING.md) and [measurement before placement](../experiments/ENTRY.md) motivated an opt-in [peg feasibility configuration](../experiments/configs/peg-entry.json). The [numerical study](../experiments/NUMERIC.md), [single-edit experiment](../experiments/EDITS.md) and [adaptive revision](../experiments/EXPLORATION.md#paired-results) test the mechanism on two controlled starts that share a single ancestor. Their rate of intervention cannot calibrate D for independent model searches. The controlled starts count toward none of the Step 8 sampling targets. Report per-layout scores alongside search-seed intervals. One [development contrast](../experiments/EXPLORATION.md#sensitivity-to-the-layout) came entirely from one layout.

[Feasibility](#step-7-feasibility) · [Paired edits](#step-8-paired-edits) · [Preregistration](#step-9-preregistration) · [Budget](#budget-scenarios) · [Main study](#step-10-autonomous-search) · [Analysis](#step-11-analysis-and-report)

Two experiments answer different questions. First, given the **same failed controller**, which function should change? Second, after **complete autonomous searches**, which method discovers controllers that work on new layouts? A useful edit for a rare failure may have little impact on an entire search.

| Hypothesis from the [plan](../PLAN.md#research-question) | Independent observation | Outcome |
|---|---|---|
| H1 · Generalization, primary | One matched group of searches | Native test success of the selected C program minus B, in percentage points |
| H2 · Efficiency, secondary | Same matched group | C minus B in normalized area under the best validation success curve |
| H3 · Choice of edit, mechanism study | One parent from an independent search | How much the grasp edit advantage differs between flagged and unflagged parents |

## Step 7. Feasibility

The [first sampling plan](../experiments/FEASIBILITY_PLAN.md) specifies the independent founders, scenes, decision counts and stopping rule for the live peg study. The [pilot record](../experiments/FEASIBILITY.md) keeps each revision separate. The [other hard tasks](../experiments/OBJECTS.md) have their own sampling plan. Three Piece Assembly D2 measures autonomous assembly progress only. No validated clearance model supports that intervention on D2.

**Peg feasibility decision.** The [fifth pilot](../experiments/FEASIBILITY.md#fifth-pilot-result) gave 35 eligible decisions among 67 fresh mutations. Ten would redirect. The candidate probability for D under these settings is `10/35`. The procedure uses three founders, two elites, the symmetry prompt and arrival ranking. Recheck calibration if the search procedure changes. The first-parent counts of two flagged, six unflagged and four empty searches instead determine the size of the new cohort.

Each iteration uses three disjoint development panels. Search outcomes guide evolution. Validation ranks checkpoints. The research panel scores the selected program and informs the next iteration. Treat all these outcomes as exploratory. The [manager](../experiments/README.md#scene-boundaries) reserves the official search, validation and test configurations for the main study.

The [pilot](../search/REPAIR.md#matched-deepseek-pilot) exposed the immediate risk. The selected parent never ran `place`. B and C both requested a transport edit. A larger run with the same failure pattern could spend its entire budget without testing the proposed decision.

1. **Fix a development budget first.** Record the task list, number of independent searches, proposals per search, founder prompts, scene batches and stopping rule. Start with peg insertion. Check the other tasks separately before extrapolating. Use only development seeds 0–127. Reserve distinct development scenes for scoring the paired edits in Step 8, including separate board identities for kits.
2. **Sample autonomously.** Generate fresh founders for each search. Vary instructions about grip location, orientation and time allocation in a fixed rotation. Keep the same public helpers across runs. Exclude handwritten controllers, demonstrations, test feedback and manual fixes. Run B. For each selected parent also compute C's recommendation on the same recorded evidence without acting on it.
3. **Count opportunities.** For every proposed mutation log the parent identity, task and stage, actual driver counts, stable holds, first failures, uncertainty, votes, both permissions, solver calls and time. A parent is eligible when B selects `place` under the [existing rule](../search/repair/rules.py). A flag means C would instead select `grasp`. An earlier repeated failure takes priority. A retry of a rejected edit stays with its original decision.
4. **Publish the denominators.** Report all searches, searches with an eligible parent, eligible decisions per fresh mutation, flagged decisions per eligible decision, distinct parents in each group and the cost per usable parent. Separate observed interference, inconclusive geometry and missing views. Show the data per task. Keep zero-yield searches in the report.

For each task, estimate the random control probability `p = flagged decisions / eligible decisions` from this pilot. Use the same opportunity definition in D. Count a fresh selection of a previously seen parent as a new decision and report unique-parent counts alongside it. If there are no eligible decisions, `p` is undefined. At `p = 0` or `1` there is no variation in the pilot's choice. The [parent audit](../experiments/README.md#inspect-the-first-eligible-parent) distinguishes this all-decision rate from the first eligible parent used for branching.

**Decision before branching.** Set a minimum number of independent parents per group and a maximum collection cost before sampling. Use observed yields to check whether the planned sample fits that cost. If either group is absent or impractical to collect, report the limitation, investigate sensing, timing or the hypothesis on development data and version any revision. Keep a record of every attempted pilot. Stop short of claiming a comparison the data cannot resolve.

## Step 8. Paired edits

**Completed on development scenes.** [The collection and paired comparison](../experiments/MECHANISM.md) retained the first eligible parent in 18 of 24 searches. Six searches supplied no parent. The [prediction file](../experiments/results/discovery/peg-paired-predictions.json) records the assignment for every search. The [replay guide](../report/README.md#matched-peg-edits) uses the original proposals.

**Evidence for the next design.** Neither edit recovered a failed layout. All four flagged parents scored zero with either permission. The [estimated interaction](../experiments/MECHANISM.md#did-a-grasp-edit-help-when-recommended) was −0.89 percentage points, driven by one unflagged parent. Every validation checkpoint in the new searches scored zero and the earlier program won all ties. Before fixing the main comparison, assess whether validation distinguishes independently generated programs and whether the study can detect a meaningful gain at these success rates. Keep the official panels reserved.

Commit the sampling rule, sample cap, branch size `K`, scoring scenes and analysis **before** generating the paired children. Use new development searches under the fixed Step 7 sampling procedure. Take the first eligible parent from each independent search, including those for which the rule keeps `place`. Record searches with no eligible parent. Freeze the cohort and predictions with `experiments parents --output` before seeing branch outcomes. The [paired-edit runner](../experiments/README.md#compare-edits-from-one-parent) checks both budgets and freezes the prompts and randomized order. Its example uses four searches to illustrate the workflow. The [actual paired design](../experiments/designs/paired-mechanism.json) uses 24 fresh searches based on the [pilot forecast](../experiments/MECHANISM_PLAN.md#size-and-stopping).

```text
Independent search → first eligible parent → record prediction
                                           ├─ K edits to grasp only ─┐
                                           └─ K edits to place only ─┴─ same new scenes
```

- Save the parent source and hash, decision, prompt evidence, sensor reset hashes and prediction. Give both branches identical inputs except the permitted function. Randomize branch order. Each of the `K` proposals starts from the original parent, with no feedback from sibling edits. Check the [edit restriction](../search/program.py).
- Evaluate the parent and all runnable children from reset on the same `M` reserved development scenes. Keep these scenes outside parent selection and prompts. Include invalid, duplicate and failed proposals in the assigned budget. An unusable proposal scores zero for its assigned scenes. Record actual executions separately. Budget up to `(1 + 2K) × M` episodes per parent plus parent collection.
- For each parent `i`, let `Gᵢ` and `Pᵢ` be the fractions of native successes over the `K × M` assigned trials in the grasp and placement branches. Use all proposals. Also report changes from the unchanged parent, failures recovered and successes lost.

**H3 estimate.** Compute `dᵢ = Gᵢ − Pᵢ`. Compare the mean `dᵢ` among flagged parents with the mean among unflagged eligible parents, within task. Weight each parent equally. Include abstentions in the unflagged group and show them separately. Resample whole parents within each group for uncertainty. If a group is empty the contrast is undefined.

Report both group means and their difference. If both means are negative, placement edits scored higher in both groups even when the contrast is positive. A practical recommendation to change the grasp needs an advantage on the flagged parents themselves. Step 8 remains development evidence. Any rule tuned from these outcomes needs a fresh cohort for independent verification.

## Step 9. Preregistration

Use development runs to estimate the spread of **paired search differences**, including runs with zero success or identical decisions. Set the smallest practically useful gain in percentage points before computing power. Simulate the intended analysis over plausible effect sizes, search variation and frequencies of redirection. Choose the repetitions and budget before starting the main experiment. A reasonable planning target is 80% power at a two-sided 5% level for H1. Report sensitivity to the assumptions. If the budget supports only an exploratory study, say so in advance.

The [manifest](../benchmarks/splits.json) contains three proposed search RNG seeds. A search seed controls founder instructions and parent selection. It cannot fix a live DeepSeek response. Even three independent wins out of three on a single task give a minimum two-sided exact sign-test probability of `2 / 2³ = 0.25` under equal win/loss odds with no ties. This illustrates the resolution of a [paired sign test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm). Our primary effect is a mean difference in success rates. More scenes per program improve the estimate for that program while leaving the number of independent searches unchanged. See [Colas et al. on power](https://arxiv.org/abs/1806.08295) and [Agarwal et al. on reporting uncertainty with few runs](https://proceedings.neurips.cc/paper_files/paper/2021/hash/f514cec81cb148559cf475e7426eed5e-Abstract.html).

### Freeze checklist

Publish a dated Git commit with the following fields completed before launching any main search. Preserve later changes as dated deviations with their reasons and the outcomes already seen.

- [ ] Primary contrast, tasks and weights, minimum useful effect, secondary analyses, interpretation of ties, uncertainty method, power assumptions and final number of repetitions.
- [ ] Code revision, dependency lock, hardware and driver versions, simulator settings, sensor inputs, prompts, model identifier and generation settings. Record the model returned by the provider for each call.
- [ ] Scene manifest hash and a separate list of search seeds, independent founder groups, method order, D probabilities and randomization seeds. Keep prior replay inputs intact.
- [ ] Fixed thresholds, alternative grasps, diagnostic rules, allowed edits, fallback behavior, archive and selection rules. Test that D's random draw is independent of the current geometry.
- [ ] Proposal, token, retry, evaluation and compute limits. Define what happens on interrupted requests, missing logs, infrastructure failures, unavailable checkpoints and a run with no runnable policy.
- [ ] Tested commands for search, validation, final selection, single test evaluation, replay and figure generation. Verify on development data that validation and test outcomes cannot enter prompts or parent selection.

### Budget scenarios

Each run has 50 proposal slots including the two founders. Each slot reserves eight search episodes. Validate the incumbent at slots 10, 20, 30, 40 and 50 on 20 scenes. Test the selected program once on 100 scenes. The resulting budget is `400 + 100 + 100 = 600` episode slots per run.

| Scenario across three tasks | Methods | Repetitions per method and task | Searches | Proposal slots | Search / validation / test slots | Total slots | Serial simulation estimate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original planning estimate | 3 | 3 | 27 | 1,350 | 10,800 / 2,700 / 2,700 | 16,200 | 16.7 h |
| Four methods, lower scenario | 4 | 5 | 60 | 3,000 | 24,000 / 6,000 / 6,000 | 36,000 | 37.0 h |
| Four methods, upper scenario | 4 | 10 | 120 | 6,000 | 48,000 / 12,000 / 12,000 | 72,000 | 74.0 h |

These are scenarios for Step 10 alone. The 5- and 10-repetition schedules allow up to 15.6 and 31.2 million control steps at full horizons. The hour estimates multiply each task's [random-policy elapsed seconds per episode](../benchmarks/pilot.json) by its episode slots on one RTX 3060 Ti. They include rendering and worker startup. They omit API latency, additional policy and diagnostic work, Steps 7–8, verification and video. Measure representative search throughput before freezing the budget. A shared reply is charged to each method but billed only once.

## Step 10. Autonomous search

Form a matched group for each task and repetition. Draw two fresh founder replies per group, share them across A–D and reexecute the programs on identical resets. Never carry successful programs across groups. Randomize method order within groups to reduce exposure to service changes. Preserve all responses and their request hashes.

| Method | Permission at a new mutation | Question |
|---|---|---|
| A · Unrestricted | DeepSeek can change any of the four functions. | Does enforcement help beyond giving the same evidence to the model? |
| B · Phase-only | Edit the earliest phase that failed first on at least two distinct scenes. | What happens when we always follow the phase diagnosis? |
| C · Geometry-aware | Follow B, then switch `place` to `grasp` if the [clearance rule](../search/REPAIR.md#clearance-and-reachability) wins at least two votes and a strict majority of all placement failures. | Does repeated evidence of interference help? |
| D · Random redirection | Follow B, then switch `place` to `grasp` with the task's frozen probability `p` from Step 7. | Does geometry help beyond occasionally revisiting a grasp? |

B–D allow general edits when no phase qualifies. D draws once per eligible decision from a separate seeded stream. A retry preserves the original parent and permission. Report the realized rates for C and D. Calibration on development runs does not guarantee equal rates when histories diverge.

### Fairness and selection

- **Common evidence.** Supply the same observations, public helpers, four-function contract, parent diagnostics and clearance estimates. Fix task horizons, model, temperature, completion and input limits, archive size, reset order and selection algorithm. Only the edit permission varies for a common parent. Private simulator milestones and contacts remain evaluator-only.
- **Model variability.** The proposed comparison shares a sampled reply within a group while histories and full requests remain identical at the same slot. Charge its tokens and slot to each method and rerun each policy. Once histories differ, let each search evolve independently. Never share across repetitions. Include groups with no divergence in the primary comparison. [Step 6](RESULTS.md#matched-autonomous-peg-pilot) shared only founders.
- **Failures and costs.** Invalid, duplicate or interrupted proposals consume a slot. Policy errors and timeouts score zero. No free retries or extra elite evaluations. Report charged slots, actual calls, simulator steps, API requests, attributed and billed tokens, diagnostic time, IK calls and wall time. Flag infrastructure failures separately. Recover from the recorded checkpoint under the frozen rule and disclose incomplete groups.
- **Separation.** The [manifest](../benchmarks/splits.json) reserves 8 search, 20 validation and 100 test configurations per task. Only the eight search scenes inform evolution. For kits, board identities are disjoint and validation and test cover each shape equally. Keep validation scores outside the search loop. Freeze the selected program hashes for all groups before opening test results.
- **Selection.** At each checkpoint submit the top [search-ranked](../search/README.md#how-selection-works) program to validation. Select the highest native validation success rate across checkpoints, breaking ties by fewer cumulative proposal slots. Give an empty archive zero for the checkpoint. A search producing no runnable policy receives zero final credit and stays in the denominator. Report unexecuted slots separately. Never select the best seed using test scores.

## Step 11. Analysis and report

**H1.** On each task and repetition compute `100 × (success rate C − success rate B)` percentage points, with each rate expressed as a fraction on the same 100 test scenes. Average the paired differences across repetitions within a task. Give PegInsertionSide and ProceduralKits equal weight in the primary estimate. Report ToolHang separately. Show C − A and C − D as secondary comparisons. An advantage over B alone leaves open whether informed redirection beats random redirection or unrestricted editing.

**H2.** Record best-so-far native validation success as a fraction at 0, 80, 160, 240, 320 and 400 charged search episodes. Set the value at zero to zero. Integrate with the trapezoid rule and divide by 400. Compare C − B with the same pairing and task weights as H1. Also plot actual evaluations and cumulative token counts. Show the underlying checkpoint scores so readers can see when gains occurred.

**Uncertainty.** Show every paired search result. For a proposed 95% interval conditional on the fixed scene panels, draw 10,000 bootstrap samples of repetition IDs with replacement, keeping all methods and tasks for each ID together. Recompute the complete statistic each time and take the 2.5th and 97.5th percentiles. As a sensitivity check, also resample scene IDs within each task, shared across methods and repetitions, stratifying kits by shape. Report unstable or degenerate intervals explicitly. Assess coverage with the Step 9 simulations before choosing the final method.

**Interpretation.** A positive point estimate with an interval spanning zero is inconclusive. A nonpositive estimate does not support improvement. Compare the interval with the prespecified useful gain and report zero-trigger runs. Keep H2, H3 and secondary contrasts separate from the primary claim. A steering rule that rarely acts can have a small overall effect even if it helps individual parents.

### Evidence to release

1. A pipeline diagram showing the isolated worker, feedback boundary, selection and repair decision.
2. Validation curves against simulator use and tokens, plus selected-program test scores and paired differences by task and repetition.
3. The Step 8 branch comparison, counts of eligible parents, flags, abstentions, invalid proposals, recovered failures and lost successes.
4. Per-task failure breakdowns, representative videos and costs. For ToolHang include assembly, subsequent loss, joint completion and completion conditional on assembly. Show the denominator and mark an empty conditional group as undefined.
5. The dated protocol and deviations, manifests, prompts, response records, selected sources and commands to reconstruct tables, plots and replays without new API calls. Keep secrets and private evaluator state outside model inputs and public transcripts.
