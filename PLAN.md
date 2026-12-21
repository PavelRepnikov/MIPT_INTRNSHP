# Evolutionary discovery of robot motion planners

## Current priority · Can DeepSeek discover the controller itself?

The [first autonomous discovery pilot](discovery/README.md) is complete. It started with a task description, a calibrated robot interface and an empty program history. DeepSeek chose the algorithm, measurements, hypotheses, variants and whether to reuse ideas. We provided isolation, budgets, matched experiments, selection and independent checks.

- **Done.** Register the design, run 60 calls across four tasks and seal the choices before testing. With the peer archive the selections achieved 20/512 against 4/512 locally. We found no direct evidence of peer adoption. [Read the paper](discovery/discovery.pdf), [open the experiment](discovery/index.html) or [verify the journal](discovery/REPRODUCTION.md).
- **Done.** Check actual command differences, camera calls, overwritten readings, post-contact assembly stability and the CPU usage of selected ToolHang programs. These diagnostics did not enter the pilot prompts. Preserve the strong peg reference as a separate benchmark.
- **Reproduction complete.** Replayed every stored trajectory including the reference. All 2,609,629 state digests matched. Separately [reran the original programs](discovery/REPRODUCTION.md#repeat-the-decisions-from-model-source) on both primary test panels and all pilot successes. Outcomes repeated in 1,062 of 1,062 runs and full trajectories in 1,060. Two workers exited earlier on one failed kit layout.
- **Ready for a new allocation.** Compare two branches with the same peer archive. The lab can use the current run's shared beginning or the [pilot's training winners](discovery/LAB_RU.md#как-начать-с-удачных-опытов-других-задач) from other tasks. Allow free reuse in one. In the other ask the model to name an idea and test it against its own local alternative or explicitly decline. Check attribution against the offered sources, compare executed actions and score fresh layouts. [Preview this design](discovery/index.html#plan) and [repeat both searches](discovery/LAB_RU.md) at a fixed overall budget.
- **New transfer test.** A [comparison of all 40 replies after the split](discovery/TRANSFER_CHECK.md) found continuity within each branch and no qualifying new peer matches. To observe reuse more directly, offer [optional function inclusion](discovery/LIBRARY.md) in one branch. Keep the same full peer example and paired-test instructions in both. Distinguish functions requested, calls verified, commands changed and successes. Count prompt tokens and report every search. This experiment has not consumed a model request.
- **Separate diagnostic question.** Do [additional execution records](discovery/EXECUTION_RU.md) help the model distinguish stale readings from failed motion? Keep peer access fixed, branch only on feedback and repeat with independent generations before claiming a general effect.

The [1,982 successes on 2,048 peg layouts](joint/grip/README.md) remain an **engineering reference**. Keep the controller, its parameter choices and the [later engineering pilots](cross/PILOT.md) out of the model's context. The original study below keeps its own protocol and results.

## Original assignment and subsequent experiments

Plan for the [MIPT assignment](test_task_evolve%20%283%29.pdf). **Steps 1–11 are complete.** The [first autonomous peg insertions](experiments/MECHANISM.md#what-the-model-discovered) came from three independent searches. [Inspect their programs and replays](experiments/results/discovery/insertions/index.html). The [registered study](study/README.md) is exploratory. [Step 10 results](report/results/README.md) are sealed under the [amended collection procedure](collection/README.md). The [final paper](report/final.pdf) and [study explorer](report/results/index.html) report the matched comparisons. See the [preflight review](docs/PREFLIGHT.md), [incident log](study/DEVIATIONS.md) and [earlier recommendations](report/IMPROVEMENTS.md).

**Reading the project.** Start with the [code tour](docs/CODE_TOUR.md) to follow a controller through the evaluator. The [results index](docs/RESULTS.md) separates the main study and the later peg experiments. Each experiment keeps its own protocol and assessment.

**Pickup selection.** The [follow-up search](joint/grip/README.md) found a grip 13 mm closer to the center for large pegs or long reaches. On 2,048 separate layouts it recovered 40 failures and lost nine successes for **1,982 insertions** against 1,951 for the timing winner. [Inspect the learned cutoffs](joint/grip/index.html#layouts), [compare the settings](joint/grip/index.html#fields) or [repeat the checks](joint/grip/REPRODUCTION.md). The next unresolved question is whether the existing camera and joint signals can identify a stalled push in time to intervene. Of the 66 remaining failures, 33 reached the opening without completing insertion.

**Grasp, alignment and timing.** The [joint search](joint/README.md) tried combinations of grasp, approach and alignment. The ten validation winners solved 1,004 of 1,280 attempts, versus 824 with one-stage edits and 970 with numerical proposals. We then selected one challenger with additional tuning, [recovered missing targets](joint/aperture/README.md) and [searched for the right time to push](joint/pace/README.md). On 1,024 independent starts, our validation winner achieved **958 insertions**, compared with 786 for the earlier strong program. [Compare paired videos](joint/index.html), [read the follow-up paper](joint/joint.pdf) or [verify all four experiments](joint/REPRODUCTION.md). The last 66 failures include 56 that defeated all seven programs.

**Recovery during insertion.** We [replayed 40 new stalls](rewind/README.md) from ten independently generated controllers. A numerical search found successful continuations on 16 stalls and one setting that rescued 10. We froze that setting before testing 64 more layouts. Insertions rose from 8 to 83 of 640 starts on the original ten programs and from 3 to 64 of 640 on ten held-back programs. [Watch the matched replays](rewind/index.html), [check the single-choice comparison](rewind/index.html#transfer) or [repeat the experiment](rewind/REPRODUCTION.md).

**Branch-restricted repair.** We [tested the restriction](guard/README.md) twice. On [one earlier edit](guard/case/README.md) it prevented two regressions and retained two gains. On [14 other programs](guard/RESULTS.md) DeepSeek cleared all 701 faults and preserved all 843 wins with identical motion. None of the faults became insertions. [Obtaining another camera view](guard/README.md#why-this-matters-for-autonomous-discovery) motivated the [later camera experiment](joint/aperture/README.md).

**Autonomous failure repair.** The [comparison of diagnostic feedback](recovery/README.md) on 48 programs reduced errors without increasing insertions. In a [separate test of one perception edit](recovery/confirmation/README.md), two errors became wins but one original win was lost. This motivated the branch experiment.

**Independent allocation replication.** We completed the [proposed study](wrist/planning/README.md) with 48 new sets of initial programs, 96 searches and 86 unseen assessment layouts. Offering edits based on early progress produced 0.775% success against 0.912% for an equal number assigned at random. [Read the paper](quartet/quartets.pdf), [trace the generated programs](quartet/index.html) or [check the measurements](quartet/NOTES.md). The [proposed follow-up](quartet/NEXT.md) tests whether fewer replies hit the length limit. We have checked the new prompt offline only.

**After Step 11.** We tested the first recommendation in [120 new peg searches](wrist/README.md). The [supplement](wrist/pilot.pdf) compares camera feedback against phase-only evolution and fresh generation. The [viewer](wrist/index.html) traces code, commands and native wins. The [secondary analyses](wrist/RESULTS.md) separate generation, selection and the effect of spending more calls. No pilot data change the earlier scores.

**Follow-up on Step 8.** On [104 additional development layouts](experiments/TRANSFER.md) the frozen final leaders kept all 20 founder successes and gained 64. One [generated program](experiments/results/transfer/index.html#1116-16) went from 6 to 65 wins. This comparison uses different numbers of requests and leaves the matched-budget hypotheses open.

**Between Steps 6 and 7.** The [fixed-parent experiments](experiments/HOUSING.md#matched-results) found a successful peg insertion strategy. A grip that leaves room for the wrist camera and a fresh estimate of the held object solved 14/16 new development scenes. The terminal check [redirected no parents](experiments/HOUSING.md#what-the-clearance-rule-could-detect). [Pre-placement measurements](experiments/ENTRY.md#results) changed the recommendation on all eight fixed-grip programs in replay. The fifth [independent pilot](experiments/FEASIBILITY.md#fifth-pilot-result) measured 10 possible redirections among 35 eligible mutation decisions.

The [two-start numerical comparison](experiments/NUMERIC.md#paired-results) averaged 77.5% success for clearance, 43.75% for phase only and 90% for random. The [single-edit comparison](experiments/EDITS.md) separates immediate repair from the effect of later mutations. These controlled studies do not count as independent model searches.

The [adaptive revision](experiments/EXPLORATION.md#paired-results) tied random at 75.8% on a new development panel. Clearance reached 79.7%. All five additional successes came from a single layout. The adaptive rule stays outside the registered comparison.

All 16 distinct selected controllers failed when the wrist obscured the opening on layout 20. A [second measurement after pickup](experiments/REOBSERVATION.md#results) yielded one observed gain elsewhere. A [lower-edge estimate at reset](experiments/SQUARE.md#matched-results) recovered ten insertions, including layout 20, raising the same controller from 83 to 93 of 112. Both changes were human proposals on reused development layouts. The independent searches started with fresh language model proposals.

## Research question

When a robot repeatedly fails at placement, can measurements from its cameras and joints tell a coding agent when to change the grasp? A stable grip can put the fingers in the way of the fixture. The same apparent failure can arise from aiming at the wrong opening. Rewriting the grasp in that case risks losing a working pickup.

| Hypothesis | Prediction at matched budgets | Main measurement |
|---|---|---|
| H1 · Generalization, primary | Geometry-guided repair (C) beats phase-only repair (B) on unseen configurations. | Paired difference in native test success, in percentage points, averaged equally over the two ManiSkill tasks. |
| H2 · Efficiency | C discovers successful programs earlier than B. | Difference in normalized area under the best-so-far validation curve against charged search evaluations. |
| H3 · Choice of edit | Changing the grasp helps more on parents the rule flags than on those it leaves at placement. | Difference between the two groups in the advantage of grasp edits over placement edits from the same parent. |
| H4 · Autonomous discovery | Phase-only evolution (B) beats fresh sampling (E) at the same proposal budget. | Paired difference in native test success, with the same task weights as H1. |

Measure ToolHang separately as a cross-simulator replication. Compare C with unrestricted editing (A) and a randomized choice of edit (D) to assess whether enforcing the rule helps and whether geometry identifies useful opportunities.

## Work sequence

| Step | State | Deliverable |
|---|---|---|
| 1. Review prior work | Complete | [Literature review and scope of the contribution](references/REVIEW.md) |
| 2. Build the evaluator | Complete | [Warm-ups, native scores and replay](README.md#local-evaluator-check) |
| 3. Enforce the sensor boundary | Complete | [Isolated execution with RGB-D, proprioception and robot geometry](README.md#worker-boundary) |
| 4. Pilot the hard tasks | Complete | [Three development benchmarks](benchmarks/PILOT.md), including a separately named kit variant |
| 5. Close the search loop | Complete | [Autonomous search, selection, mutation and replay](search/README.md) |
| 6. Implement and pilot repair | Complete | [Three edit permissions and controlled failures](search/REPAIR.md). The search never triggered grasp redirection. |
| 7. Check feasibility | Complete | [Five peg pilots](experiments/FEASIBILITY.md) and [separate searches on the other three tasks](experiments/OBJECTS.md). [Explore proposals](experiments/results/discovery/searches.html) or [verify the journals](report/README.md#autonomous-discovery-journals). |
| 8. Test the mechanism | Complete | [24 independent searches and 18 paired parents](experiments/MECHANISM.md) under a [prospective plan](experiments/MECHANISM_PLAN.md). Neither permission recovered a failed layout. [Compare every edit](experiments/results/discovery/paired/index.html). |
| 9. Preregister the main study | Complete | [Design and code freeze](docs/PROTOCOL.md#step-9-preregistration), [power and cost assessment](study/POWER.md) and [development rehearsal](study/README.md#rehearse-on-development-scenes) for 325 matched-budget searches. |
| 10. Run the main study | Complete | [325 searches, selection receipts, held-out assignments and the three sealed archives](report/results/README.md) for the [five methods at matched budgets](docs/PROTOCOL.md#step-10-autonomous-search). |
| 11. Analyze and report | Complete | [ICML-style report](report/final.pdf), [reproduction guide](report/REPRODUCTION.md), [matched searches](report/results/index.html), [paired peg replays](report/refit/index.html), [validation experiment](report/race/index.html) and [follow-up proposals](report/IMPROVEMENTS.md). |

## Benchmark selection

The warm-ups use cubes that can be placed from above. Even StackPyramid, which needs two placements, leaves the gripper free to approach a broad top face. The selected tasks constrain how the gripper can reach the final pose. They expose different causes of failure. The first three support a clearance comparison. D2 tests progress through a longer assembly.

| Benchmark and task | Added difficulty and native score | What the comparison tests |
|---|---|---|
| ManiSkill 3.0.1 · [PegInsertionSide-v1](https://github.com/haosulab/ManiSkill/blob/v3.0.1/mani_skill/envs/tasks/tabletop/peg_insertion_side.py) · 100 steps | Align the orange end of a peg with an offset horizontal socket. Peg dimensions, hole offset and poses vary. Nominal clearance is 3 mm per side. The native test checks the peg head in the hole frame. | A grip near the leading end can block insertion despite stable transport. Compare grasp redirection against repeated placement edits on matched layouts. |
| ManiSkill 3.0.1 · [ProceduralKits-v1](evaluator/kits.py) · 200 steps | Identify one of 20 loose shapes, choose among three empty recesses, and account for rotational symmetry and 1.5 mm edge clearance. Success requires planar error below 20 mm, symmetry-adjusted yaw error below 4° and object height below 3 mm. | A wrong opening or ambiguous yaw can look like finger interference. Measure whether the rule abstains when the target estimate is uncertain. |
| robosuite 1.5.2 on MuJoCo · [ToolHang](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.2/robosuite/environments/manipulation/tool_hang.py) · 1,000 steps | Reorient and insert a hook frame into a stand, then thread the wrench's larger ring onto the hook and release it. Native success requires the frame to be assembled **and** the wrench to be hanging without gripper contact at the same step. | The first placement creates the target for the second. Distinguish a poor wrench grip from an incorrectly seated or displaced frame. Test the edit rule in another physics engine with a fresh search. |
| MimicGen · [ThreePieceAssembly_D2](benchmarks/ASSEMBLY.md) · 1,000 steps | Locate three red wooden parts with independently sampled poses. Fit the insert into a square ring and release the slotted cap over its fin. Both pieces must satisfy the original position and release checks simultaneously. | A separate development stress test for autonomous discovery. The first placement determines the second target and a square top can hide the slot axis. The clearance rule has no validated model for these parts. |

### Why modify AssemblingKits

The original [asset archive](https://github.com/haosulab/ManiSkill/blob/v3.0.1/mani_skill/utils/assets/data.py) repeatedly timed out amid a [reported host outage](https://github.com/mani-skill/ManiSkill/issues/1489). The assignment permits justified modifications. The [variant](evaluator/kits.py) preserves ManiSkill's [scene sampling, loose-piece placement and native scoring](https://github.com/haosulab/ManiSkill/blob/v3.0.1/mani_skill/envs/tasks/tabletop/assembling_kits.py). It changes the asset catalog to 512 reproducible boards and 20 shapes made from four or five squares. Three pieces are seated and two empty distractors compete with the target. An incorrect match can produce repeated placement failures with a sound grasp. This tests whether the edit rule abstains when it lacks reliable geometry. The regular grid and quarter-turn socket orientations limit how broadly these results generalize. Any later run with the official meshes must be reported separately.

### Why ToolHang

Both operations demand alignment through a small opening. The [native wrench check](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.2/robosuite/environments/manipulation/tool_hang.py#L661-L737) requires the ring center to be less than 6.75 mm from the hook axis (10.5 mm inner radius minus half the 7.5 mm hook thickness). It also checks contact, threading and release. A program must locate the hook again after inserting it, choose a grasp that leaves the ring accessible, then withdraw without dislodging the assembly. This dependency makes ToolHang a stronger test of error attribution than two independent placements onto fixed posts. [Mandlekar et al., `3.1 and Appendix E](https://arxiv.org/abs/2108.03298) identify the multistage rotations and precision as particularly challenging in their manipulation study. Their demonstration results do not establish how our coding agents will perform.

Run the same perception, grasp, transport and placement phases once for the frame and again for the wrench. Tag each failure by object and phase. A wrench-placement failure qualifies for a wrench-grasp edit only when sensor estimates support a stable frame, the correct ring and stable transport. If the frame shifts or becomes occluded, record uncertainty. Keep native stage flags private. Report the fractions of all episodes that reached assembly, lost assembly after reaching it, and achieved joint success. Report completion conditional on reaching assembly with its denominator.

### Feasibility and evaluation gates

- **ManiSkill.** Use the wrist camera and 20 Hz control. The default peg view cropped the white end on six of twelve development resets. A [fixed front camera](evaluator/simulator.py) gives depth support on both ends and the mouth. The kit split separates complete board identities, including the development boards.
- **robosuite.** Use one Panda with the [OSC_POSE controller](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.2/robosuite/controllers/config/robots/default_panda.json) at 20 Hz. Recreate the environment for each seed. The stand starts fixed while the frame and wrench vary by ±2 cm in each horizontal coordinate and ±10° about their respective sampling axes. Audit these variations separately from robot joint noise.
- **Sensor boundary.** Map `agentview` and `robot0_eye_in_hand` to the two worker cameras. Convert depth to meters and invert camera poses for the OpenCV extrinsics. Forward only those images, calibration and the nine joint positions and velocities. Disable object observations and segmentation. Keep contact data, stage flags, object poses and simulator handles in the evaluator.
- **Control adapter.** Recalibrate base and tool transforms and verify FK and IK in MuJoCo. Convert physical deltas to [robosuite's axis-angle convention](https://robosuite.ai/docs/modules/controllers.html) with per-axis scales of 0.05 m and 0.5 rad. Invert the gripper command so the worker retains positive-to-open semantics. Validate motion and replay before comparing generated policies.
- **Scoring.** Use each environment's native success predicate on every step. Stop at first success or the task horizon. For ToolHang, a completed frame alone is partial progress. The two simulator runs use independent searches, identical edit conditions and disjoint split manifests. Report the external comparison separately from the ManiSkill pair.

**Local feasibility check.** The [standalone ToolHang check](benchmarks/check_toolhang.py) used robosuite 1.5.2 and MuJoCo 3.3.7 with two 256 × 256 RGB-D views. Seeds 17 and 23 produced different initial positions for both the frame and the wrench. A fresh seed 17 reproduced every joint position and velocity over 16 commands. Seed 23 reached the native timeout in about six seconds of stepping, excluding setup, policy execution and video. Hard resets sometimes produced invalid depth on a cold start. Creating a fresh environment per seed and reusing its renderer on reset passed three independent cold starts with depth checks on every frame. The [isolated pilot](benchmarks/PILOT.md) provides end-to-end timings and a revised compute estimate.

## Proposed edit rule

The [implementation and development checks](search/REPAIR.md#failure-attribution) specify the measurements, thresholds, alternatives and limits of each proxy. The pilot also checks that a requested phase actually executed before a timeout.

1. For each failed rollout, identify the first failed phase from fixed monitors over gripper width, object motion relative to the wrist, target-relative pose and motion status. Distinguish an uncertain estimate from a failure. Record how many episodes reached each phase. Choose the earliest phase that failed first on at least two distinct configurations. If none qualifies, allow a general mutation.
2. Only consider redirecting an edit when step 1 selected placement. In episodes with stable transport, estimate the transform `G` from the gripper frame into the object frame using RGB-D and forward kinematics. For each plausible desired object pose `T` in the robot base frame, the corresponding held gripper pose is `T × G`. Use the intended last pose before release. Include equivalent orientations for symmetric parts.
3. Use a fixed set of pose perturbations based on development sensor error. Compare signed finger clearance against the estimated fixture for the observed grasp and alternatives generated from the recorded pre-grasp view. For margin `m > 0`, require clearance below `−m` for the observed grasp at every sampled goal. Require a single alternative that has clearance above `m` at some allowed orientation for each perturbation, with inverse kinematics solutions at pickup and placement. Treat slip, uncertain slot identity, missing geometry and solver failure alone as inconclusive. This check assumes a rigid hold. Path feasibility and contact stability still need to be tested by execution.
4. Redirect the edit to grasp selection if at least two distinct configurations support the change and they form a strict majority of all placement-first failures, including inconclusive ones. Otherwise keep the original phase. The model writes the change. The diagnostic never executes an alternative grasp for free.

**Illustrative decision.** A parent fails first at placement on four of eight configurations. On three, the observed grasp would put a finger through the fixture at the desired pose, while a grasp farther back clears it. One view is occluded. With no repeated earlier failure, edit grasp selection (3/4). If only two support the change, edit placement (2/4). These counts illustrate the rule and are not experimental data.

**Development check.** The [handwritten controls](search/REPAIR.md#controlled-placement-failures) produced the two intended decisions. In the [autonomous pilot](search/REPAIR.md#matched-deepseek-pilot), both restricted methods requested the same transport edit. Step 7 found that the rule would have changed ten decisions in the final peg pilot.

## Experiment design

| Condition | Allowed mutation | Status |
|---|---|---|
| A. Unrestricted | DeepSeek may change any of the four functions with the same evidence. | Implemented as `unrestricted` |
| B. Phase-only | Edit the first repeatedly failing phase. | Implemented as `phase` |
| C. Geometry-aware | Follow B and redirect qualifying placement edits to grasp. | Implemented as `clearance` |
| D. Random redirection | Redirect an eligible placement edit independently of the current geometry. | `random` with the [peg estimate](experiments/FEASIBILITY.md#fifth-pilot-result) of 10/35. Use an uncalibrated 1/2 for kits and ToolHang because neither pilot reached an eligible decision. |
| E. Fresh sampling | Spend all ten slots on initial programs. Give no previous code or feedback. | `fresh` in the [registered runner](study/README.md). |

Use the [development designs](experiments/README.md#design-an-iteration) to iterate on the algorithms. Freeze a configuration and hypotheses for each version, reserve separate development scenes for validation and comparison, and record failure analysis and the next hypothesis. The manager keeps the official scene allocation outside these iterations.

All methods use the same public observations, initial programs within a matched group, model settings and budget limits. A–D see the same diagnostics for a common parent. Count rejected proposals, retries, actual simulator calls, tokens, wall time and geometry overhead. Steps 7 and 8 stay inside development seeds 0–127. We committed the [sampling and scoring rules](experiments/MECHANISM_PLAN.md) before the Step 8 collection and [parent predictions](experiments/results/discovery/peg-paired-predictions.json) before requesting the paired edits.

The [scene manifest](benchmarks/splits.json) reserves 8 search, 20 validation and 100 test scenes per task for peg, kits and ToolHang. The [registered schedule](docs/PROTOCOL.md#budget-scenarios) replaces the preliminary three search seeds with 30 matched repetitions for each ManiSkill task and five for ToolHang. Each method gets ten slots, three shared founders and validation after slots five and ten. Freeze all selections together before any test evaluation. The [planning calculations](study/POWER.md) show that rare gains can be missed even with this allocation.

## Submission checklist

- [x] Document the [literature](references/REVIEW.md), [task choices](#benchmark-selection), [sensor boundary](README.md#worker-boundary), [development results and replay commands](docs/RESULTS.md).
- [x] Verify random redirection, paired edits, checkpoint selection and held-out evaluation on development fixtures before committing the main protocol.
- [x] Release [seeds and budgets](study/registration.json), [journals and programs](report/results/README.md), [success and failure videos](report/results/videos/index.json) and verify installation, recorded search decisions, evaluation and replay from a clean checkout.
- [x] Rebuild [figures](report/main_figures.py) from saved records and reconcile [success denominators, charged slots and costs](report/REPRODUCTION.md).
- [x] Produce the [ICML-style PDF](report/final.pdf) with abstract, introduction, related work, method, experiments, discussion, conclusion and appendix. Include a pipeline diagram showing the evaluator boundary, learning curves, baseline and ablation tables, limitations and reproducibility details.
