# Evolutionary discovery of robot motion planners

First draft based on [the MIPT assignment](test_task_evolve%20%283%29.pdf). The research question, tasks and budgets below are proposals pending literature review and a compute pilot.

## Goal and hypothesis

Build an agent that autonomously evolves executable robot control programs. Measure whether the discovered programs solve two challenging tasks on unseen initial configurations and how much search they require.

A scalar episode score can hide which motion failed. For example, a program may grasp and transport a peg reliably but approach the socket at the wrong angle. Rewriting the whole program risks losing that grasp. **Hypothesis** — directing mutations to the earliest unreliable motion phase using sensor-derived evidence improves held-out success at fixed cost. Track regressions in previously successful phases to test the proposed explanation.

## Work sequence

1. **Check novelty.** Review [all 11 references](references/README.md). Compare FunSearch, AlphaEvolve, GigaEvo and ShinkaEvolve on selection and mutation. Compare Code as Policies, Voyager, Eureka, ASPIRE, RAX and RAPID on observations, execution feedback and skill reuse. Use ManiSkill3 to check simulation assumptions. Record the closest prior method and revise the hypothesis if the proposed repair already exists.
2. **Build the evaluator first.** Pin ManiSkill, robot, controller, assets and renderer. Run StackCube-v1 then StackPyramid-v1. Verify seeded resets, success flags, timeouts, video and replay. Use a simple smoke policy to check the interface. Exclude these tasks from headline results.
3. **Enforce the sensor boundary.** Give generated programs calibrated RGB-D, proprioception and a narrow API for perception, IK, gripper commands and motion. Estimate poses from depth and known geometry. Keep simulator handles, object poses, segmentation IDs and full state inside the evaluator. Run candidates in isolated workers with resource limits and no network. Test that observation payloads, prompts and runtime calls cannot expose privileged state. Keep privileged diagnostics offline.
4. **Pilot the hard tasks.** Start with two [documented ManiSkill environments](https://maniskill.readthedocs.io/en/latest/tasks/table_top_gripper/). Confirm reset diversity, visible targets, measurable intermediate progress and affordable throughput on development seeds. Record random and initial generated policy performance. Reject trivial or unobservable tasks before freezing the protocol.
   - **PegInsertionSide-v1** requires maintaining grasp and alignment during lateral insertion. Compare estimated pre-insertion alignment and actual completion to diagnose late failures.
   - **AssemblingKits-v1** adds shape matching and orientation ambiguity. Check whether the program selects the correct opening before attempting placement. This tests early perception failures as well as late motion errors.
5. **Close the search loop.** Generate initial Python policies with named phases and shared generic primitives. Validate, execute on common batches, rank by success with bounded progress as a tie-breaker, archive distinct elites and sample parents for mutation. Reevaluate contenders on shared seeds before replacing elites. Save source, lineage, prompts, model settings, failures, seeds, token counts, elapsed time and checkpoints. Verify a resumed run can replay an elite.
6. **Implement phase repair.** Use fixed monitors over gripper width, depth-estimated object motion and target-relative pose changes. Across rollouts, identify the earliest phase with repeated failures among episodes reaching it. Supply the model with that phase's residuals and restrict its patch to that function. For example, a stable grasp followed by lateral offset should trigger an approach adjustment. When evidence is insufficient, permit a general mutation and log the fallback. Check monitor accuracy against offline diagnostic labels on warm-ups.

## Experiment design

- Compare whole-program evolution with scalar feedback, the proposed targeted repair, and an ablation that receives the same phase diagnostics but can edit the whole policy. This separates the benefit of localization from richer feedback.
- Start with 50 candidates × 8 rollout slots per run, including initialization. Use three paired search seeds per task and method. This gives 7,200 search slots across two tasks and three conditions. Charge invalid candidates their slots and log actual simulator calls separately. Match model, primitives, initial population, seed schedules and token caps. Count retries and elite checks within budget.
- Every ten candidates score the incumbent on 20 fixed validation configurations. Select one program per run using validation success, breaking ties by lower cost. Evaluate it once on 100 disjoint test configurations. This adds 1,800 validation and 1,800 test episodes. Freeze split manifests before the main runs and keep test results out of prompts and selection.
- Time a pilot and estimate GPU-hours and model spend before committing to 10,800 total slots. If necessary reduce candidate counts uniformly and document uncertainty. Preserve the baseline, ablation and held-out split.
- Report per-task test success for each search seed, paired differences and seed variability. Plot incumbent validation success against cumulative evaluations and tokens. Include wall time, compute, failure categories and representative successful and failed videos. Investigate flat curves and regressions even if no method solves a task.

## Submission checklist

- [ ] GitHub-ready repository with installation, search, evaluation and replay commands verified from a clean checkout. Include pinned dependencies, seed manifests, budgets, logs, discovered programs and videos.
- [ ] ICML-style PDF with abstract, introduction, related work, method, experiments, discussion, conclusion and appendix. Include a pipeline diagram showing the evaluator boundary, learning curves, baseline and ablation tables, limitations and reproducibility details.
- [ ] Rebuild figures from saved logs and reconcile reported success counts and costs with raw records.
