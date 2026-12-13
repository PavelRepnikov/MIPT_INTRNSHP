# Evolutionary discovery of robot motion planners

This repository starts with the ManiSkill evaluator for the [MIPT assignment](test_task_evolve%20%283%29.pdf). See the [experiment plan](PLAN.md) and [literature review](references/REVIEW.md) for the proposed search method. StackCube and StackPyramid are warm-ups. Their scores stay separate from the final benchmark.

## Install

Use Linux x86-64 with [uv](https://docs.astral.sh/uv/), Python 3.12 and a CUDA-capable NVIDIA driver with Vulkan support. The [ManiSkill installation guide](https://maniskill.readthedocs.io/en/latest/user_guide/getting_started/installation.html) covers Vulkan setup. The first sync downloads several GB of PyTorch and CUDA libraries.

```bash
uv sync --locked --python 3.12
uv run --locked python -c "import torch; print(torch.__version__, torch.cuda.get_device_name(0))"
vulkaninfo --summary
```

The evaluator needs no LLM credentials and makes no DeepSeek calls. Its simulator, paired camera robot and table assets come from the locked packages. No separate warm-up asset download is needed.

## Run and replay

From the repository root, choose a **new output directory** for each run. Default evaluation uses both tasks with seeds 0 and 1.

```bash
uv run --locked python -m evaluator run --output runs/warmup --video
uv run --locked python -m evaluator replay runs/warmup
uv run --locked python -m evaluator run --policy rgbd-check --seeds 0 1 2 3 4 5 \
  --output runs/rgbd-check --video
uv run --locked python -m evaluator replay runs/rgbd-check
uv run --locked python -m evaluator replay runs/rgbd-check/StackPyramid-v1/0.json \
  --video runs/replay.mp4
```

For a quick check without rendering, use the joint-only path. This mode cannot record video.

```bash
uv run --locked python -m evaluator run --tasks StackCube-v1 --seeds 42 \
  --policy hold --physics-only --max-steps 5 --output runs/physics
uv run --locked python -m evaluator replay runs/physics
```

- `smoke` moves the wrist sideways and back while exercising the fingers. `hold` issues zero arm deltas and opens the gripper. Expect these diagnostic policies to time out on an unstacked scene.
- [`rgbd-check`](evaluator/diagnostic.py) is a handwritten positive control. It estimates the top of each cube from base-camera color and depth, then moves the gripper using wrist-camera calibration and fixed robot geometry. It can miss grasps or dislodge a cube. It stays out of program search and benchmark scores.
- `summary.json` reports successes, attempt counts, stopping reasons, simulator steps and unique layout counts per task. The total wall time includes simulator setup and any video encoding.
- `<task>/<seed>.json` records settings, package versions, seed, outcome, timings, actions and SHA-256 digests. Keep these records on the evaluator side. A failed policy still counts as one attempt.
- `<task>/<seed>.mp4` shows the scene on the left and the base and wrist views on the right. It includes the reset and every executed control step. The recorder verifies the frame count before renaming a `.partial.mp4` file.
- Replay resets the task and executes only saved actions. It checks the initial cube layout, exact simulator state after reset and every action, episode length and native termination flags. A mismatch fails the command. For policy errors it can check only the executed prefix. Exact matches across different hardware or library versions are not assumed.

## Local evaluator check

These are warm-up diagnostics on an RTX 3060 Ti. Each row used a fresh policy per seed. The two policies produced matching initial state digests on their shared seeds. Every action replayed exactly in a separate process.

| Policy | Seeds | StackCube successes | StackPyramid successes | Actions replayed |
|---|---|---:|---:|---:|
| `smoke` | 0, 1 | 0/2 | 0/2 | 600 |
| `rgbd-check` | 0 through 5 | 6/6 | 2/6 | 1,432 |

For examples, inspect StackPyramid seed 0 for a success and seed 1 for a failure where all three cubes finish on the table. The other unsuccessful episodes also reached their native horizons. The RGB-D run took 20.5 seconds including video recording on this machine.

One earlier batch stopped with Vulkan `ErrorDeviceLost`. Running evaluations one at a time completed the full batch and replay. If rendering fails, treat the batch as incomplete. A finished run has a `summary.json`. Individual completed episodes remain replayable, and a new output directory keeps the original evidence intact.

## Evaluation contract

| Setting | Value |
|---|---|
| Simulator | ManiSkill 3.0.1, SAPIEN 3.0.3, one PhysX CPU environment, 100 Hz physics and 20 Hz control |
| Robot and control | `panda_wristcam`, `pd_ee_delta_pose`, 7 normalized actions in [−1, 1] |
| Cameras | GPU rendering, minimal shader, 256 × 256 calibrated RGB-D from base and wrist |
| Reset | Reconfigure at every reset, explicit seed, enhanced determinism |
| Native horizons | StackCube-v1 has 50 steps and StackPyramid-v1 has 250 steps |
| Score | One for native success, zero otherwise. Success wins on the last allowed step even if the simulator also reports truncation. |

A shorter `--max-steps` cap produces `step_limit`. Native time limits produce `truncated`. The evaluator separately reports unsuccessful termination, malformed actions, callback exceptions and per-action timeouts. The default `--policy-timeout` is 5 seconds. Simulator and recording failures propagate so an infrastructure problem cannot silently lower a policy score.

The Python API is [run_episode](evaluator/rollout.py). Construct a new trusted callable for each episode. It receives an [Observation](evaluator/policy.py) with copied joint positions and velocities, RGB, metric depth and OpenCV intrinsics and extrinsics. Return three translation deltas, three rotation commands and one gripper target. Positive gripper commands open the fingers. The evaluator withholds raw task extras, segmentation, ground-truth object poses, rewards, seeds and simulator handles.

**Trusted policies only.** Callbacks run in the evaluator process on the Linux main thread. The timer can interrupt Python code, but a blocked native call may delay it. The sensor allowlist is an API boundary. Generated code still needs an isolated worker with its own resource, filesystem and network restrictions.

## Tests

```bash
uv run --locked python -m pytest -q
uv run --locked python -m pytest -q -m sim
uv run --locked ruff check evaluator tests
```

The first suite exercises scoring, invalid actions, timeouts, observation isolation and replay corruption without opening the simulator. The second runs both real tasks and checks cameras, randomized positions and rotations, replay, video length and native horizons. It verifies native success from unmodified resets using RGB-D and separately tests the scorer with preassembled stacks. Those fixtures never contribute to a run's score.

ManiSkill 3.0.1 emits a warning about the initial articulation pose while constructing StackPyramid. The integration tests check that the reset places the Panda base at its expected table position before the first action.
