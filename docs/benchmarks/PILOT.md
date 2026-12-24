# Hard-task development pilot

> [Current setup](../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Neither the random control nor the first DeepSeek programs solved a task.** The evaluator reproduced all 48 development episodes across 12,808 executed actions. The useful finding for search is how early progress stopped. None of the three generated programs reached a verified grasp, so these runs cannot test the proposed rule for redirecting placement edits.

## Design

We ran each task on seeds 0, 1, 2, 3, 17, 23, 42 and 43. The [runner](../../benchmarks/pilot.py) checked that each pair started with the same object layout, simulator state, settings and byte-identical public sensor frame. Each attempt used a fresh isolated worker. A second process replayed the actions and checked the state after every step, private milestones and termination. For a failed callback, only the executed prefix is replayable.

The [random policy](../../examples/random_control.py) draws seven independent uniform commands in [−1, 1] each tick. Its fixed random stream restarts on every layout. The [initial proposals](../../benchmarks/initial/) each came from a single DeepSeek Flash request with thinking disabled, temperature 0.2 and a 6,000-token completion cap. No rollouts, example solutions, private layouts or prior failures entered the prompt. The three calls used 2,083 input and 7,068 output tokens in 19.9 seconds. We scored the returned source without repairs.

The [recorded results](../../benchmarks/pilot.json) include settings, per-scene outcomes, digests and timings. The [reproduction commands](../DEVELOPMENT.md#reproduce-the-hard-task-pilot) use the saved source without calling the API. All scores below describe development scenes. No search, validation or test run contributed.

## Results

| Task | Policy | Success | Executed steps | Stop reason | Seconds per episode |
|---|---|---:|---:|---|---:|
| PegInsertionSide | Random | 0/8 | 800 | 8 time limits | 1.23 |
| PegInsertionSide | Initial | 0/8 | 800 | 8 time limits | 1.23 |
| ProceduralKits | Random | 0/8 | 1,600 | 8 time limits | 1.96 |
| ProceduralKits | Initial | 0/8 | 1,600 | 8 time limits | 2.00 |
| ToolHang | Random | 0/8 | 8,000 | 8 time limits | 7.91 |
| ToolHang | Initial | 0/8 | 8 | 8 callback errors | 0.54 |

Elapsed times divide each eight-episode run by eight. They include simulator setup, worker startup, rendering, policy calls and logging. They exclude model calls, verification and video. The six runs took 119.0 seconds on one RTX 3060 Ti.

- **PegInsertionSide.** The generated program brought the tool within 6 cm of the peg center on 3/8 layouts. It computed the peg yaw but never used it to orient the fingers. It also aimed at the orange half, leaving less space near the fixture. The random control reached the proximity threshold on 0/8. Neither policy grasped, lifted or inserted the peg.
- **ProceduralKits.** Neither policy approached within 6 cm of the loose piece. The generated program included all points above 3 cm in its piece estimate, including the robot. It assumed 5 cm socket spacing on a 13 cm grid and selected by distance without testing shape compatibility.
- **ToolHang.** The generated helper `_move_to` read an out-of-scope `obs` on its first call after one hold action. Each episode counted as a failure. The random control passed within 6 cm of the frame origin on 4/8 and the wrench origin on 5/8. Each policy assembled the frame on 0/8, lost assembly on 0/8 and achieved joint success on 0/8. Conditional completion is undefined because no episode reached assembly.

[Milestones](../../src/evaluator/simulator.py) record the first control tick satisfying each condition. A lift requires a simulator-confirmed grasp and a rise of more than 3 cm. Peg entry requires the tip to reach the front plane within the aperture bounds. Kit alignment requires both planar position and symmetry-adjusted yaw. [ToolHang](../../src/evaluator/toolhang.py) checks assembly and hanging independently. Only the evaluator sees this information. Native success is the sole binary score.

## What the pilot changed

The [camera audit](../../benchmarks/audit.py) used 12 development resets per task, covering seeds 0 through 7 plus 17, 23, 42 and 43. It projected known geometry into camera depth or checked unprojected depth near the expected features. These checks measure available depth evidence. They do not measure autonomous localization accuracy.

| Task | Depth support at reset | Largest local IK position residual |
|---|---|---:|
| PegInsertionSide | Both peg ends and the opening in 12/12 base views | 0.046 mm |
| ProceduralKits | Loose piece in 10/12 base views and target recess in 9/12. Both reached 12/12 using either camera. | 0.049 mm |
| ToolHang | Frame grip, socket and wrench ring in 12/12 base views | 0.027 mm |

Each task produced 12 distinct object layouts, excluding joint noise. Peg dimensions and kit board IDs each varied across all 12 resets. In ToolHang the stand stayed fixed while the frame and wrench each took 12 distinct poses.

Across the 36 resets, maximum absolute forward-kinematics matrix error was below 0.000001. The IK test requested a local translation of (20, 10, −25) mm. The [motion tests](../../tests/test_hard_tasks.py) also executed that translation and a 0.08 rad yaw command through the isolated worker. They checked achieved motion within 2 mm and 0.005 rad.

**Camera placement.** The default peg camera cropped the white end in 6/12 resets even with the wrist view available. We moved only the fixed camera to (0, −0.67, 0.33) m with a 0.82 rad field of view. Its pose is part of the episode metadata. On an expanded set of 24 development resets this view had depth support on both ends and the opening in all 24.

**ToolHang rendering.** An exact replay check caught two different reset frames on seed 17. With the robot frozen, four color values across two wrist pixels varied by one level. Depth, joints and calibration stayed fixed. We disabled offscreen multisampling before MuJoCo allocated the framebuffer. All 5,100 repeat renders then produced the same sensor digest. Each of the eight pilot seeds also reproduced its own digest across eight fresh environments. We reran the pilot and the ToolHang control with this setting and kept the exact comparison.

**Kit modification.** The [official host](https://github.com/mani-skill/ManiSkill/issues/1489) timed out. We used [ProceduralKits-v1](../../src/evaluator/kits.py), a separately registered modification of [AssemblingKits](https://github.com/haosulab/ManiSkill/blob/v3.0.1/mani_skill/envs/tasks/tabletop/assembling_kits.py). It inherits episode sampling, loose-piece placement and native success criteria and keeps the 200-step time limit. The generator provides 512 boards, six sockets per board, three pre-seated pieces, 20 possible loose shapes and 1.5 mm edge clearance. Early collision meshes left zero clearance at some inside corners. We corrected the geometry, verified that all 20 aligned pieces dropped into their openings under gravity, and reran the entire pilot. The table contains only the corrected run. No score is claimed for the unavailable original archive.

## Separate controls

These checks use the same eight development resets. Neither control enters the initial-policy results or the search population.

1. The [handwritten lift check](../../examples/lift_peg.py) fits the peg's top face using depth, aligns the jaws and closes around the peg. It grasped and lifted the peg on 8/8 layouts. It stops before insertion. All 368 actions replayed.
2. A diagnostic copy of the ToolHang source passed `obs` explicitly to `_move_to`. This was the only edit. The copy reached 1,000 actions on all eight layouts, with no grasp or assembly. Fixing the scope error alone leaves a perception and control problem.

After reproducing the pilot, run the controls from the repository root.

```bash
uv run --locked python -m evaluator run --tasks PegInsertionSide-v1 \
  --candidate examples/lift_peg.py --seeds 0 1 2 3 17 23 42 43 \
  --max-steps 46 --output runs/peg-lift --video
uv run --locked python -m evaluator replay runs/peg-lift

sed 's/_move_to(/_move_to(obs, /g' runs/pilot/ToolHang/initial.py > runs/toolhang-scope.py
uv run --locked python -m evaluator run --tasks ToolHang \
  --candidate runs/toolhang-scope.py --seeds 0 1 2 3 17 23 42 43 \
  --output runs/toolhang-scope
uv run --locked python -m evaluator replay runs/toolhang-scope
```

## Budget estimate

The [frozen manifest](../../benchmarks/splits.json) reserves scene seeds 0–127 for development. Each task has 8 search, 20 validation and 100 held-out scenes. Seeds are disjoint across tasks and splits. Every kit uses a distinct board identity outside the development boards. Validation includes one example per shape and test includes five. The [allocator](../../benchmarks/splits.py) uses catalog metadata without evaluating any policy.

**Original estimate for three methods and three repetitions.** The initial plan allocated 5,400 attempts to each task. At the observed full-length random-control times, serial evaluation would occupy this machine for about **16.7 hours**. This extrapolation assumes eight-episode batches, no videos and comparable worker costs. Expensive perception, failures, early successes, retries and verification will change the total.

At 1,350 model calls with the pilot's mean token counts, the original projection was 0.94 million input and 3.18 million output tokens. Using [DeepSeek Flash rates](https://api-docs.deepseek.com/quick_start/pricing) checked on 13 December 2026, assuming cache misses, that was roughly USD 2.05 off-peak or USD 4.10 at peak. A scenario with 6,000 input and 6,000 output tokens per call cost USD 6.08–12.15 at those rates.

The [revised scenarios](../PROTOCOL.md#budget-scenarios) add a fourth method and consider more independent searches. Use actual mutation prompts, shared-reply counts and measured run times to budget that study. The [development cost table](../RESULTS.md#development-cost) tracks observed usage separately.

## Implications for search

Check required phase signatures and undefined names before a rollout. Keep failed proposals in the budget. Supply sensor-derived progress for localization and grasping to break ties among zero-success candidates. A single initial program per task and a shared random action stream provide no estimate of the benefit of evolution. The proposed placement-to-grasp edit still needs cases that reliably reach transport.
