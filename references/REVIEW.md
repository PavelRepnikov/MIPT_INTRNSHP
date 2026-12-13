# Which part of a robot program should evolution repair?

**Recommendation.** Keep the original phase repair idea as an ablation. Test whether a gripper clearance check can tell the search when to revise an earlier grasp after a later insertion fails. Among the assigned papers, **ASPIRE** is closest to the search loop and **RAX** to stage repair. Two further papers narrow the contribution considerably. **GigaEvo-Robotics** compares parent and child on matched scenes. **SCOPE** lets a model revise the prerequisites of a failed stage.

This review covers all 11 [assignment references](README.md) and a targeted search for related work on failure attribution, grasp feasibility and program repair. Page numbers count physical PDF pages, including the FunSearch cover. All results cited here come from prior work. Our [development results](../docs/RESULTS.md) and [proposed comparison with a random redirection control](../docs/PROTOCOL.md#step-10-autonomous-search) are documented separately.

## What should be inherited from program evolution?

| Study and location | How parents are chosen | What changes and what survives | Decision for this project |
|---|---|---|---|
| [9. FunSearch](https://doi.org/10.1038/s41586-023-06924-6), pp. 6, 17–18 | Sample an island, favor clusters with better per-input scores, then prefer shorter programs within a cluster. Periodically reseed weaker islands. | The model completes the next version of a function from ordered examples. A fixed outer program evaluates it and discards invalid outputs. | Keep per-scene outcomes. Two policies that each solve four of eight scenes might solve disjoint sets. |
| [8. AlphaEvolve](https://arxiv.org/abs/2506.13131v1), §§2.1–2.5, pp. 4–8 | Sample previous solutions from a database inspired by MAP-Elites and islands. Multiple scores can bring different solutions into context. | Edit designated blocks using search/replace or regenerate a block. Optional evaluation stages reject weak proposals early. | Keep scoring, sensing and monitoring outside the mutable code. Check edit boundaries before spending rollouts. |
| [2. GigaEvo](https://arxiv.org/abs/2511.17592v1), §§2–3, pp. 2–4 | In the single-island design, archive elites by fitness and validity, then sample in proportion to fitness. Multiple islands can exchange elites. | Diffs or rewrites use metrics, errors and analyses of changes along a lineage. A configurable execution graph persists intermediate outputs. | Log parent, patch and paired outcome changes. Raw fitness weighting needs a fallback when all policies score zero. |
| [3. ShinkaEvolve](https://arxiv.org/abs/2509.19349v1), §§3.1–3.3, pp. 3–5 | Rank-based sampling or a mix of fitness and preference for parents with fewer children. Top and random programs supply examples. | Diffs, rewrites and crossover preserve protected regions. Embeddings and a model can screen near-duplicates. Relative gains guide model selection. | Use one fixed model and rank sampling across conditions. A tiny change in grasp offset can change contact completely, so retain small edits. |

These approaches already support selective editing and diverse search. The open design decision here is how **physical evidence chooses the editable function**. For the small pilot, use one archive and record distinct outcomes before adding islands, model routing or a learned novelty filter.

## What do embodied agents observe, repair and reuse?

| Study and location | Input and execution evidence | Revision and reuse | Implication |
|---|---|---|---|
| [4. Code as Policies](https://arxiv.org/abs/2209.07753v4), pp. 3–6 | Language, examples and perception APIs expose detections and object geometry. Generated code can read new observations while acting. | Recursively synthesize missing helpers and compose them with control primitives. | Separate feedback inside a running controller from feedback used to change its source between trials. Give every method the same helper APIs. |
| [11. Voyager](https://arxiv.org/abs/2305.16291v2), §§2.1–2.3, pp. 3–6 | Minecraft state, progress messages, execution errors and a separate model's critique. | Refine code until verified or out of attempts. Retrieve executable skills by description similarity as the curriculum advances. | Use the simulator's success check and isolate each search archive. Minecraft's explicit state is a poor proxy for noisy robot sensing. |
| [7. Eureka](https://arxiv.org/abs/2310.12931v2), Algorithm 1 and §§3.2–3.3, pp. 4–5 | Environment variables and task text inform reward generation. Policy training yields fitness and reward component histories. | Mutate the previous batch's best reward function using those histories. The trained policy acts. | Borrow component summaries for diagnosis. Evolve executable controllers directly and keep simulator variables out of prompts. |
| [6. ASPIRE](https://arxiv.org/abs/2607.00272v2), §§2.1–2.3, pp. 4–7, Fig. 11, p. 22 | Primitive inputs, returns, planner status, images and overlays reveal failed operations. The radio example changes the navigation approach after repeated planning errors. | Top programs and failure traces condition a population of repairs on debug seeds. Repeated symptoms across trials support skill proposals. A verifier checks proposed reusable fixes. | Trace feedback, repeated failures, localized fixes and evolutionary search all have precedent. Include unrestricted trace-guided evolution as a strong baseline. |
| [1. RAX](https://arxiv.org/abs/2610.22496v1), §§3.1–3.4, pp. 9–12, App. C, pp. 38–39, Table 18, p. 53 | RGB-D, calibration and platform-dependent feedback support scene fitting, kinematic checks and stage tests. | The agent turns exploration into modular code, revises skills from stage failures, and stores skills with evidence of unattended success. | Follow its fully automated evaluation mode with a frozen program and no retries. Its real peg demonstration involved supervision (p. 72), so it gives no autonomous ManiSkill baseline. |
| [5. RAPID](https://arxiv.org/abs/2609.30249v1), §§III–V, pp. 3–5, §VI-C, p. 7 | The main method infers phase predicates from a demonstration and tests object-relative programs in reconstructed scenes and variants. Its LIBERO-Pro experiment also explores without demonstrations. | Verify and freeze reusable trajectory optimization primitives. Revise their composition using relations computed at phase boundaries. | A phase can pass its own predicate while leaving the next phase a poor starting state. Check that transition explicitly. |

### Evidence that changes the experiment

- **A scalar-only comparison would be too easy to misinterpret.** [ASPIRE §3.8](https://arxiv.org/abs/2607.00272v2) reports LIBERO-Pro macro-average success of 14% for its base system, 62% with the execution engine and 72% with search added. The engine includes validation and debugging. Those numbers do not isolate the effect of an edit restriction.
- **Generalization depends on what gets verified.** [RAPID Table II](https://arxiv.org/abs/2609.30249v1) reports 53.2% average success without synthesized variants and 75.9% with them on eight nonprehensile tasks. Its Python agent baseline went from 14.6% to 12.6% with variants. Keep the program representation and trial batches matched.
- **Search variance matters.** [ASPIRE Table 25](https://arxiv.org/abs/2607.00272v2) reports 0%, 100% and 0% on one drawer task across independent runs. Report every search seed. More test scenes for one chosen program cannot measure variability in program discovery.

## How narrow is the remaining novelty claim?

### Closest work beyond the assignment

| Study | Direct overlap | What the experiment should isolate |
|---|---|---|
| [GigaEvo-Robotics, §§3.1–3.4 and Fig. 7](https://arxiv.org/html/2612.02290v2), first posted [1 December 2026](https://arxiv.org/abs/2612.02290), after the brief | A coding agent mutates a controller using filtered rollout evidence. Selection accounts for regressions on matched scenes. One camera grasp leaves the bottom free for tripod mounting. | Even a grasp chosen to leave clearance for later work has precedent. Test the rule that turns a **comparison between grasps across failed scenes** into permission to edit one function. |
| [SCOPE, §§3.1–3.3](https://arxiv.org/html/2610.23128v1) | A graph tracks prerequisites and unresolved checks. The model can trace a failed lift to grasping and choose a local edit, stage redesign or new strategy. Stateful replay checks past successes. | Give the unrestricted baseline explicit permission to investigate earlier decisions and change several phases. Compare model judgment with a fixed physical test. Rerun children from reset to measure actual regressions. |

These are design precedents. The planned controls use one common search implementation and do not reproduce the full systems.

### Other limits on the claim

Additional primary sources checked on 2026-12-13 cover related approaches.

1. [HyCodePolicy](https://arxiv.org/html/2508.02629v1) already combines symbolic logs and visual observations to localize faults and constrain repairs with a grammar and subgoal templates. Restricting code edits alone is established.
2. [Chen et al., Fig. 6 and Tables 2–3](https://arxiv.org/html/2611.09030v1) explicitly study failures whose causes occur earlier. Skill feedback raised Tool Hanging success from 7% to 90% compared with episode feedback, but Syringe Packing fell from 90% to 50%. All conditions should see the same object-relative evidence.
3. [Sung et al.](https://proceedings.mlr.press/v205/sung23a.html) learn which earlier action to revisit when planning reaches a dead end. Their search changes a plan for an instance. Here a mutation changes a Python function reused across instances.
4. [Liu et al.](https://arxiv.org/abs/2512.18922) use waypoint inverse kinematics and collision checks to train a ranking of grasp and placement candidates. Grasp-dependent feasibility is established. We propose using it after execution to assign the next code edit.
5. [Aphale and Singh](https://arxiv.org/abs/2611.06863) found similar recovery estimates with matched feedback, mismatched feedback and static guidance in their retry study. Control for extra samples and hints by giving the same geometric report to every method.
6. [Choi et al.](https://arxiv.org/abs/2612.12095) rehearse future grasps and placements in a digital twin and search alternative sequences before acting. Our diagnostic uses a bounded set of geometric checks on recorded observations between trials. Any extra simulation would have to count against the rollout budget.

**Candidate contribution.** Across randomized rollouts of one parent, compare predicted finger clearance for the observed grasp and an alternative at the same intended placement. When repeated evidence implicates the grasp, restrict the next mutation to grasp selection even though the first observed failure was later. Evaluate whether this decision helps compared with both unrestricted editing and always repairing the observed failed phase. I found no direct test of that combination in the sources above. A wider search could still uncover one.

## ManiSkill3 feasibility and evaluation risks

[10. ManiSkill3](https://arxiv.org/abs/2410.00425v2) describes parallel visual simulation, controllers and replay with per-environment randomization (pp. 3–6). Tables II–III on p. 23 provide a useful warning. With 1,000 demonstrations, ACT and diffusion policy achieved 80% and 81% RGB success on StackCube, respectively, and both scored 0% on PegInsertionSide. With state inputs the latter scores were 43% and 66%. These are imitation results. They motivate checking visibility and pose error before attributing a plateau to program search.

The following checks use the [task catalog](https://maniskill.readthedocs.io/en/latest/tasks/table_top_gripper/) and upstream source as read on 2026-12-13. Verify them against the installed revision during the pilot.

| Risk | Evidence and consequence |
|---|---|
| Sensor leakage | The [observation guide](https://maniskill.readthedocs.io/en/latest/user_guide/concepts/observation.html) includes `agent` and task-specific `extra` alongside visual data. Construct a fresh message with only RGB, depth, camera calibration and measured joint/gripper signals. Keep raw observations, `info`, reward, state, identifiers and simulator segmentation private. |
| Repeated layouts | The [RNG guide](https://maniskill.readthedocs.io/en/latest/user_guide/concepts/rng.html) distinguishes scene loading from episode initialization. Both task constructors below default to zero periodic reconfiguration with multiple environments. Specify reconfiguration and per-environment seeds, then audit geometry variation and replay in the evaluator. Different seeds alone do not demonstrate different geometry. |
| PegInsertionSide-v1 | The [source](https://github.com/haosulab/ManiSkill/blob/main/mani_skill/envs/tasks/tabletop/peg_insertion_side.py) varies peg dimensions and hole offset at scene load, with 3 mm nominal clearance per side. The description conflicts about the target end. The implementation uses the positive local x head, colored orange, and tests its position in the hole frame. Verify with a labeled evaluator replay. Estimate the opening from sensors. |
| AssemblingKits-v1 | The [source](https://github.com/haosulab/ManiSkill/blob/main/mani_skill/envs/tasks/tabletop/assembling_kits.py) requires separate assets and checks planar position, symmetry-aware rotation and height. It offers sparse or no reward. A wrong slot or ambiguous orientation may dominate. Treat this as a test of when the grasp rule should abstain. |

**Decision before a full run.** Measure how often a policy reaches stable transport, how often the check can distinguish grasps, and whether mistaken upstream edits lose solved scenes. If the check never changes an edit, the two restricted conditions are effectively identical. Revisit the benchmark or sensing design on development scenes before spending the main budget.
