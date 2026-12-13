# Evolutionary discovery of robot motion planners

Plan for the [MIPT assignment](test_task_evolve%20%283%29.pdf). The [literature review](references/REVIEW.md) and [warm-up evaluator](README.md#local-evaluator-check) are complete. **Next up is isolation for generated policies.** Benchmark tasks, thresholds and budgets remain provisional until the hard-task pilot.

## Goal and hypothesis

Build an agent that autonomously evolves executable robot control programs. Measure whether the discovered programs solve two challenging tasks on unseen initial configurations and how much search they require.

An insertion can fail because the fingers hit the fixture. The grasp may have passed every lift and transport check. Repeatedly rewriting insertion code leaves that grasp unchanged. Conversely, changing a good grasp in response to a poorly localized opening can break previously successful trials.

**Primary hypothesis.** At matched simulator and model budgets, using repeated evidence of finger interference to redirect selected edits from insertion to grasp selection increases held-out success over always editing the first repeatedly failing phase. The expected benefit is largest on tasks where grasp location constrains placement. A second comparison asks whether enforcing this rule improves on a model free to edit any function with the same evidence.

## Work sequence

1. **Check novelty — complete.** [The evidence review](references/REVIEW.md) compares all 11 references and eight additional studies. ASPIRE already evolves programs from traces, RAX revises failed skills and RAPID verifies reusable phases. GigaEvo-Robotics and SCOPE further narrow the question to how goal geometry determines which function evolution may change.
2. **Build the evaluator — complete.** The [evaluator](evaluator/) runs StackCube-v1 and StackPyramid-v1 with locked packages, seeded reconfiguration, calibrated RGB-D, native success and time limits. It records settings, robot asset hash, private initial layout and state digests, actions, outcomes, timings and optional video. [Integration tests](tests/test_maniskill.py) verify geometry variation, repeatability, native success and timeouts. Smoke and handwritten RGB-D checks replayed 2,032 actions across 16 episodes. Both warm-ups stay outside the final benchmark.
3. **Enforce the sensor boundary.** Give generated programs calibrated RGB-D, proprioception and a narrow API for perception, IK, gripper commands and motion. Estimate poses from depth and known geometry. Keep simulator handles, object poses, segmentation IDs and full state inside the evaluator. Run candidates in isolated workers with resource limits and no network. Test that observation payloads, prompts and runtime calls cannot expose privileged state. Keep privileged diagnostics offline.
4. **Pilot the hard tasks.** Start with two [documented ManiSkill environments](https://maniskill.readthedocs.io/en/latest/tasks/table_top_gripper/). Confirm reset diversity, visible targets, measurable intermediate progress and affordable throughput on development seeds. Record random and initial generated policy performance. Reject trivial or unobservable tasks before freezing the protocol.
   - **PegInsertionSide-v1** requires maintaining grasp and alignment during lateral insertion. Compare estimated pre-insertion alignment and actual completion to diagnose late failures.
   - **AssemblingKits-v1** adds shape matching and orientation ambiguity. Check whether the program selects the correct opening before attempting placement. This tests early perception failures as well as late motion errors.
5. **Close the search loop.** Generate Python policies with named functions for perception, grasp selection, transport and placement. Keep the driver, monitors and generic primitives fixed. Rank candidates by native success count, breaking ties by bounded sensor-derived progress. Retain distinct elites, sample parents by rank and log per-scene outcomes. Save source, lineage, prompts, model settings, failures, seeds, tokens, elapsed time and checkpoints. Verify a resumed run can replay an elite.
6. **Test which function to repair.** Implement the rule below. Enforce the allowed edit in the patch validator. Keep signatures, shared helpers and all other functions immutable for a restricted edit. Execute each child from reset so earlier changes can affect every downstream phase.

## Proposed edit rule

1. For each failed rollout, identify the first failed phase from fixed monitors over gripper width, object motion relative to the wrist, target-relative pose and motion status. Distinguish an uncertain estimate from a failure. Record how many episodes reached each phase. Choose the earliest phase that failed first on at least two distinct configurations. If none qualifies, allow a general mutation.
2. Only consider redirecting an edit when step 1 selected placement. In episodes with stable transport, estimate the transform `G` from the gripper frame into the object frame using RGB-D and forward kinematics. For each plausible desired object pose `T` in the robot base frame, the corresponding held gripper pose is `T × G`. Use the intended last pose before release. Include equivalent orientations for symmetric parts.
3. Use a fixed set of pose perturbations based on development sensor error. Compare signed finger clearance against the estimated fixture for the observed grasp and alternatives generated from the recorded pre-grasp view. For margin `m > 0`, require clearance below `−m` for the observed grasp at every sampled goal. Require a single alternative that has clearance above `m` at some allowed orientation for each perturbation, with inverse kinematics solutions at pickup and placement. Treat slip, uncertain slot identity, missing geometry and solver failure alone as inconclusive. This check assumes a rigid hold. Path feasibility and contact stability still need to be tested by execution.
4. Redirect the edit to grasp selection if at least two distinct configurations support the change and they form a strict majority of all placement-first failures, including inconclusive ones. Otherwise keep the original phase. The model writes the change. The diagnostic never executes an alternative grasp for free.

**Illustrative decision.** A parent fails first at placement on four of eight configurations. On three, the observed grasp would put a finger through the fixture at the desired pose, while a grasp farther back clears it. One view is occluded. With no repeated earlier failure, edit grasp selection (3/4). If only two support the change, edit placement (2/4). These counts illustrate the rule and are not experimental data.

**Pilot check.** On development scenes, compare a grasp deliberately shifted toward the fixture with a clear grasp followed by a lateral placement error. Inspect the predicted edit, abstentions and evaluator-only replay. Freeze perturbations, clearance margin, alternative set and thresholds before the main runs. If the check cannot distinguish these cases or never redirects natural failures, revise the design before claiming a test of the hypothesis.

## Experiment design

Use DeepSeek for code generation and repair. Keep `DEEPSEEK_API_KEY` in the local `.env` (see [the template](.env.example)). Only the search process should receive the key. Exclude it from candidate workers, prompts and logs. Record the model ID and generation settings for each run.

| Condition | Allowed mutation | What the comparison measures |
|---|---|---|
| A. Unrestricted baseline | Ask the model to inspect earlier causes and choose a local edit, a change to an earlier function or a broader rewrite | Whether enforcing the proposed rule helps beyond giving the same evidence to a coding agent |
| B. Phase-only ablation | First repeatedly failing phase | Whether redirecting edits upstream adds value |
| C. Proposed method | Same as B, with the clearance rule above | Primary comparison C − B and secondary comparison C − A |

- All three receive the same diagnostic fields, including alternative clearance estimates. Match code structure, model, initial population, proposal format, selection, simulator slots, call and token caps. Record geometry computation time and solver calls in every condition. Only the edit permission changes. Conditions B and C both permit general edits when no phase qualifies. The former scalar-only baseline is optional outside the three-condition budget.
- Start with 50 candidate slots × 8 fixed randomized search configurations per run, including initialization. Pair three search seeds per task across methods. This gives 7,200 search slots across two tasks and three conditions. Charge invalid candidates their slots and log actual simulator calls separately. Count retries and elite checks within budget.
- Every ten candidates score the incumbent on 20 fixed validation configurations. Select one program per run using validation success, breaking ties by lower cost. Evaluate it once on 100 disjoint test configurations. This adds 1,800 validation and 1,800 test episodes. Freeze split manifests before the main runs and keep test results out of prompts and selection.
- Time a pilot and estimate GPU-hours and model spend before committing to 10,800 total slots. If necessary reduce candidate counts uniformly and document uncertainty. Preserve the baseline, ablation and held-out split.
- Report native test success by task and search seed, paired differences in percentage points and their equal-weight mean across tasks and seeds. With three search seeds treat inference as exploratory. A nonpositive mean C − B fails to support the primary hypothesis. A positive C − B with C ≤ A leaves no observed advantage over unrestricted repair.
- Plot best-so-far validation success against cumulative evaluations and tokens. Log the fraction of proposals redirected, parent failures recovered and parent successes lost on the same scenes. Report counts and denominators, including invalid proposals. Use these as diagnostics since search histories diverge. Include wall time, compute, failure categories and representative successful and failed videos.

## Submission checklist

- [ ] GitHub-ready repository with installation, search, evaluation and replay commands verified from a clean checkout. Include pinned dependencies, seed manifests, budgets, logs, discovered programs and videos.
- [ ] ICML-style PDF with abstract, introduction, related work, method, experiments, discussion, conclusion and appendix. Include a pipeline diagram showing the evaluator boundary, learning curves, baseline and ablation tables, limitations and reproducibility details.
- [ ] Rebuild figures from saved logs and reconcile reported success counts and costs with raw records.
