# MimicGen Three Piece Assembly D2

> [Current setup](../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Research question.** Can a coding agent locate, reorient and assemble two parts when the first placement creates the target for the second? All three wooden parts start at new positions and angles. A slightly crooked insert can jam the cap. A planner must recover from occlusion and avoid disturbing the insert when releasing the cap.

| Base camera at development reset 17 | Wrist camera at the same instant |
|---|---|
| ![Square ring to the left, fin in front and cap behind it](figures/assembly-base.png) | ![The wrist camera sees only part of the ring and fin](figures/assembly-wrist.png) |

## Why this task

D2 removes the region constraints that make the earlier variants easier. Its three parts have the same finish. The 102 mm foot fits inside a 114 mm opening. The second placement requires a 34 mm fin to enter a 40 mm slot, leaving 3 mm per side. The cap has a square top, so its slot can be ambiguous by 90 degrees from above.

In [Mandlekar et al., Table I.1](https://proceedings.mlr.press/v229/mandlekar23a/mandlekar23a.pdf#page=26), the image policy trained with operator A's source demonstrations achieved 82.0%, 62.7% and 13.3% on D0, D1 and D2. With operator B the D2 result was 5.3%. D2 was the hardest of the reported image tasks in that table. Those are imitation learning results. This project uses no demonstrations and makes no direct performance comparison with them.

## What runs here

The [D2 environment](../../src/evaluator/mimicgen/d2.py) is a port of [MimicGen's task](https://github.com/NVlabs/mimicgen/blob/c0fbff22ba40060f05a917a80817f3f5c20731e7/mimicgen/envs/robosuite/three_piece_assembly.py), [composite object](https://github.com/NVlabs/mimicgen/blob/c0fbff22ba40060f05a917a80817f3f5c20731e7/mimicgen/models/robosuite/objects/composite/box_pattern_object.py) and [full camera](https://github.com/NVlabs/mimicgen/blob/c0fbff22ba40060f05a917a80817f3f5c20731e7/mimicgen/envs/robosuite/single_arm_env_mg.py) to the repository's robosuite 1.5.2 and MuJoCo stack. The [NVIDIA license](../../src/evaluator/mimicgen/LICENSE) applies to that port and limits its use to non-commercial research or evaluation. No extra asset download is needed for normal use.

- The Panda has 1,000 actions at 20 Hz. Both RGB-D views are 256 × 256. The [shared adapter](../../src/evaluator/osc.py) converts joints, camera calibration and metric depths to the same table frame as ToolHang. The adapter uses single-sample rendering, the robosuite 1.5 manipulation base class, full physics stepping and seeded placement samplers. A seed here need not reproduce a scene on the original robotics stack.
- Each center is sampled in the same 44 × 44 cm square with rejection of overlapping placements. The ring rotates by up to 45° either way. Each movable piece has a 180° yaw range. The heavy base can move.
- **Scoring** follows the upstream sparse predicate. The insert center must be within 20 mm of the ring center in the horizontal plane. The cap center must be within 20 mm of the insert horizontally and within 20 mm of a height 80 mm above the ring center. Each inequality is strict. Neither part may be grasped according to robosuite. All checks must pass at the same step. The scorer does not check yaw, the insert height or sustained seating. Inspect replays before interpreting a score as a stable physical assembly.
- **Search** receives the native binary outcome, sensor measurements and public progress estimates. Private reference poses, contacts, first-piece completion and subsequent loss never enter candidate inputs or repair prompts. The [vision helpers](../../src/evaluator/vision/assembly.py) fit the top surfaces of upright parts and infer slot direction from visible material below the cap. The [observer](../../src/search/repair/tracking.py) requires two views of a released, aligned insert with the hand away before monitoring cap pickup. These estimates can miss progress. Only joint success counts.
- **Scope** is development only. The manager supports unrestricted and phase-only edits. Clearance-based comparisons need a separate model of the slot and the already placed insert. The three original split allocations and the primary two-task comparison are unchanged.

## Check the evidence

Run from the [installed environment](../DEVELOPMENT.md#install). Neither command needs an API key.

```bash
uv run --locked python -m benchmarks.check_assembly
uv run --locked python -m pytest -q -o addopts= tests/test_assembly.py tests/test_hard_tasks.py
```

The [reset audit](../../benchmarks/assembly-audit.json) covers development seeds 0–31. Each part had 32 distinct poses. The maximum absolute forward kinematics error was 1.83 × 10⁻⁷ per matrix element. The largest local inverse kinematics residual was 0.029 mm, rounded up. The following errors condition on returned fits. Yaw accounts for the square ring's quarter-turn symmetry and each part's half-turn symmetry.

| Part | Centers returned | Median / max center error (mm) | Axes returned | Median / max yaw error (°) |
|---|---:|---:|---:|---:|
| Base | 32/32 | 0.19 / 0.99 | 32/32 | 0.25 / 0.57 |
| Insert | 31/32 | 0.09 / 0.55 | 31/32 | 0.35 / 0.99 |
| Cap | 32/32 | 0.34 / 2.13 | 30/32 | 0.35 / 1.36 |

The insert fit was missing on seed 12. The slot axis was ambiguous on seeds 1 and 19. These measurements use ideal simulated depth on layouts inspected during development. They say little about accuracy after contact or on a physical camera.

An optional [upstream comparison](../../benchmarks/compare_assembly.py) checks the source file hashes before loading the reference task. It runs both implementations on the same installed robosuite, adapting the removed single-arm base class and sampler RNG. Five seeds matched on 13 model arrays, robot and object joint trajectories, rewards and 25 public observations each, including both RGB-D views on seed 17. All 2,500 position fixtures agreed on both completion predicates. These are isolated predicate tests, with 353 positive fixtures. They carry no search credit.

```bash
git clone --filter=blob:none --no-checkout https://github.com/NVlabs/mimicgen.git runs/mimicgen
git -C runs/mimicgen checkout c0fbff22ba40060f05a917a80817f3f5c20731e7 -- LICENSE mimicgen/envs/robosuite mimicgen/models/robosuite/objects/composite
uv run --locked python -m benchmarks.compare_assembly runs/mimicgen
```

## Autonomous integration trial

The [frozen probe](../../studies/experiments/configs/assembly-probe.json) ran locally at project revision `e915d9e` with `deepseek-flash`. The [verified journal](../../studies/experiments/results/discovery/assembly-probe.tar.xz) contains all three replies, including the first one that hit the 4,096-token limit. The second founder and its mutation each ran on both search layouts. The mutation won the sensor-based tie-break 398 to 395 after both scored zero. It also scored 0/2 on validation and 0/2 on the research panel.

Across **ten assigned episodes**, two assignments were consumed by the truncated reply. All eight executions reached the 1,000-action horizon. The evaluator measured the tool within 60 mm of the insert on all eight. None established a two-pad grasp, lifted the insert or completed the assembly. The [selected program replay on layout 2](../studies/experiments/results/discovery/assembly-2.mp4) illustrates the pickup failure. The camera fit at reset alone cannot close this gap.

Three calls used 8,260 input and 10,894 output tokens. Active time was 146.8 s. An independent replay in a clean checkout without credentials reproduced all eight executions, with 8,000 actions and 8,008 state hashes in the audited trajectory records. The additional replay is excluded from discovery cost.

To read the original costs and responses offline, follow the [journal instructions](../studies/report/README.md#autonomous-discovery-journals).

### Original design

The [probe](../../studies/experiments/configs/assembly-probe.json) asks for two independent founders and one further proposal. Rank on two layouts, validate on two others and evaluate the selected program on two further development layouts. Report invalid proposals, reach, grasp, lift and joint success. The small panel tests the pipeline and cannot establish a success rate. There is no supplied controller.

```bash
uv run --locked python -m experiments plan experiments/configs/assembly-probe.json
```

The next block can bill up to three DeepSeek requests, with at most 12,288 generated tokens and ten assigned episodes.

```bash
uv run --locked python -m experiments run experiments/configs/assembly-probe.json --live
uv run --locked python -m experiments verify runs/experiments/assembly-probe --audit
```

## First placement in autonomous search

In [Step 7](../studies/experiments/OBJECTS.md#three-piece-assembly-d2) we ran three new six-proposal searches without supplied code or trajectories. In search 801 one generated edit of `grasp` released the insert above the ring and later lifted the cap on development scene 23. A descendant repeated the first placement on that same layout. The cap tipped onto its side in the first execution. Neither completed the second placement. [Watch the first execution](../studies/experiments/results/discovery/assembly-801-5-23.mp4) from reset. The left pane is an evaluator view. Only the two right views went to the controller, together with depth, calibration and proprioception.

Reconstruct this episode from its [journal](../../studies/experiments/results/discovery/object-discovery.tar.xz) on a GPU with no API key. The command checks the program execution against the archived actions and state hashes, then renders those actions at 20 Hz. Use a new video path.

```bash
mkdir -p runs
uv run --locked python -m report.recheck experiments/results/discovery/object-discovery.tar.xz \
  --job ThreePieceAssembly_D2/801/phase --slot 5 --scene 23 --video runs/d2-insert.mp4
```

## Did the insert fit inside the ring?

[Step through the four recordings and compare measurements at each command](../studies/experiments/results/discovery/assembly.html). Open the HTML page beside the movies in a checkout.

**Once in four recorded cases.** This is a follow-up on every Step 7 episode that passed the first-piece check. All came from one search. The difference matters because the native check tests release and horizontal position alone. When the check first passed, even the lowest corner of the insert foot was **24.9–52.5 mm above** the rim. Only on validation layout 4 did the foot subsequently fit laterally and remain below the rim. No program completed the assembly.

Each link opens the entire episode, with one reset frame and one frame per command. Positive heights are above the rim. The last column counts commands where the first-piece check passed, the foot fit laterally and its highest point lay between the ring's bottom and its rim.

| Panel and layout | Proposal | First check | Lowest point then (mm) | Highest point at 1,000 (mm) | Steps fitting below rim |
|---|---:|---:|---:|---:|---:|
| [Search 23](../studies/experiments/results/discovery/assembly-801-5-23.mp4) | 5 | 236 | +24.9 | +24.8 | 0 |
| [Search 23](../studies/experiments/results/discovery/assembly-801-6-23.mp4) | 6 | 246 | +25.2 | +31.5 | 0 |
| [Validation 4](../studies/experiments/results/discovery/assembly-801-5-4.mp4) | 5 | 236 | +52.5 | −4.0 | 762 |
| [Validation 5](../studies/experiments/results/discovery/assembly-801-5-5.mp4) | 5 | 236 | +34.1 | +39.0 | 0 |

**The same program on two new layouts.** In validation, both first checks passed at 11.80 seconds. On layout 4 the highest point dropped below the rim at command 239 and stayed there through 1,000. From command 260 the foot had 3.44 mm of side clearance and its top was 4.01 mm below the rim. On layout 5 the center moved 21.42 mm from the ring center at command 241, outside the 20 mm tolerance. The check passed again at command 242 with a 17.09 mm offset. Even at the end the foot extended 17.09 mm beyond the opening laterally and its top was 38.98 mm above the rim.

**How we checked.** The [replay code](../../studies/report/assembly.py) checks the collision boxes and expresses all eight corners of the 102 × 102 × 34 mm foot in the moving ring frame. Side clearance equals half the opening (57 mm) minus the largest absolute horizontal coordinate of any corner. Relative to the rim, the ring extends down 38 mm. We measured the center distance separately in world coordinates to match the scorer.

**Contact matters.** On layout 4 the lowest point passed 8.17 mm below the nominal lower plane on impact. The residual overlap was about 0.011 mm by command 260. If we also require every point to stay on or above that plane with zero tolerance, **no step** meets all conditions. A fit below the rim therefore says little about physical stability outside simulation. This diagnostic uses private state in replay only. Search, selection and the benchmark score are unchanged.

[Inspect all 4,000 measurements](../studies/experiments/results/discovery/assembly-fit.csv) or [replay all four cases](../studies/report/README.md#checking-first-placements-in-three-piece-assembly-d2). The replays check 4,004 state hashes including the resets.
