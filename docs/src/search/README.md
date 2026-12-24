# Evolving robot programs with DeepSeek

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

The first StackCube program to solve a scene solved all six development scenes. It came from three successive mutations of an unsuccessful founder. The same loop failed to lift the peg in 48 attempts. The [code tour](../../CODE_TOUR.md) follows the winning edit from source to action and shows how to read the saved replies without simulation.

This guide covers **one search**. Its [four edit rules](../../../src/search/repair/rules.py) are unrestricted, phase-only, geometry-guided and random redirection. The [registered study](../../studies/report/results/README.md) added a fifth method, fresh sampling, in its [own runner](../../../studies/study/design.py). The [branch experiment](../../engineering/guard/README.md) separately tested when a replacement perception function should run. See the [results by study](../../RESULTS.md).

## Results on development scenes

Both searches used `deepseek-flash` with thinking disabled, temperature 0.5 and a 4,096-token completion limit. Each began with two independent proposals, used search seed 202601 and kept up to five distinct behaviors. No handwritten source, demonstrations or previous pilot programs entered either search. No frozen search, validation or test scenes were used.

| Transcript | Scene seeds | Calls | Episodes | Actions | Input / output tokens | Model / active seconds |
|---|---|---:|---:|---:|---:|---:|
| [StackCube](../../benchmarks/search/stack.json) | 0, 1, 2, 3, 4, 5 | 8 | 48 | 2,332 | 18,886 / 10,364 | 27.4 / 62.2 |
| [PegInsertionSide](../../../benchmarks/search/peg.json) | 0, 1, 2, 3, 17, 23, 42, 43 | 6 | 48 | 4,800 | 18,448 / 15,480 | 42.2 / 97.2 |

Active time on one RTX 3060 Ti includes model requests, simulator setup, evaluation and logging within the search loop. It excludes time paused, verification and video recording. Every proposal in these two runs passed static checks and ran on all its scenes.

| Slot | Stack parent | Stacks / 6 | Stack tie score | Peg parent | Insertions / 8 | Peg tie score |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | — | 0 | 5,400 | — | 0 | 1,128 |
| 2 | — | 0 | 4,200 | — | 0 | 865 |
| 3 | 1 | 0 | 5,400 | 1 | 0 | 862 |
| 4 | 3 | 0 | 5,400 | 2 | 0 | 745 |
| 5 | 4 | **6** | 0 | 3 | 0 | 555 |
| 6 | 5 | **6** | 0 | 1 | 0 | 678 |
| 7 | 2 | 0 | 4,200 | — | — | — |
| 8 | 1 | 0 | 5,400 | — | — | — |

**StackCube.** Compare [slot 4](../../benchmarks/search/stack-4-scene-3.mp4) with [slot 5](../../benchmarks/search/stack-5-scene-3.mp4) on scene 3. Slot 4 carried the cube on all six layouts, then ran out of steps before commanding release. Slot 5 shortened the grasp, transport and placement schedules and lowered the grasp target by 5 mm. Its first command to reopen the gripper came at step 44 on every scene. Native success took 44, 45, 44, 44, 44 and 45 actions respectively. Several changes occurred together, so the improvement cannot be attributed to one edit. Slot 6 had different code but repeated every action and outcome of slot 5. The archive kept slot 5.

**PegInsertionSide.** [Slot 1 on scene 17](../../benchmarks/search/peg-1-scene-17.mp4) shows a failed attempt by the highest-ranked program. It approached likely pickup surfaces on four of eight scenes. No program earned a sustained pinch. An evaluator-only check found two brief grasps on scene 0, in slot 2 at steps 16–21 and slot 4 at steps 21–24. The fingers kept closing. The peg rose at most 0.38 mm and 0.05 mm above its initial height during those intervals. The sensor monitor missed both grasps. Neither resulted in a lift. The search did not get far enough to measure the effect of changing the grasp for insertion clearance.

**Debugging cost.** Two earlier StackCube runs used seven additional calls, 25,523 tokens and 23 simulator episodes. An early validator rejected three redundant NumPy imports. A second run exposed camera names passed in place of camera objects and stopped during its fourth slot when a single RGB channel differed at reset. These incomplete runs were kept separate. Including them, development used 21 calls, 88,701 tokens and 119 search episodes. These counts exclude calibration, tests and replays.

## Reproduce without a key

After [installation](../../DEVELOPMENT.md#install), run from the project root. Use fresh output directories. The two transcripts contain the model replies, request hashes and expected decisions. Run the GPU jobs sequentially.

```bash
uv run --locked python -m search reproduce benchmarks/search/stack.json \
  --output runs/closed-stack --stop-after 3
uv run --locked python -m search resume runs/closed-stack
uv run --locked python -m search replay runs/closed-stack
uv run --locked python -m search export runs/closed-stack --output runs/roundtrip-stack.json
cmp benchmarks/search/stack.json runs/roundtrip-stack.json

uv run --locked python -m search reproduce benchmarks/search/peg.json \
  --output runs/closed-peg --stop-after 2
uv run --locked python -m search resume runs/closed-peg
uv run --locked python -m search replay runs/closed-peg
uv run --locked python -m search export runs/closed-peg --output runs/roundtrip-peg.json
cmp benchmarks/search/peg.json runs/roundtrip-peg.json
```

`reproduce` rebuilds each prompt, verifies its hash, validates the recorded reply and reruns the program in the simulator. Every slot must match the recorded lineage, source identifier, outcomes, monitor reports and action digest. A resumed offline run stays offline. Token totals describe the original requests. No credentials or new model calls are needed.

`replay` checks the top program in two ways. It replays the actions against the saved state hashes and runs the source again in fresh workers. The original searches paused after slots 3 and 2 respectively. In a separate checkout with no key, both resumed searches exported byte-identical transcripts. Comparing the complete episode logs with the live runs also matched all 7,132 actions and 7,228 state hashes including resets. Exact rendering and physics can vary across hardware.

To inspect the winning change and regenerate the videos, use the following commands. The parent video uses the evaluator's action replay for a single episode.

```bash
diff -u runs/closed-stack/slots/0004/program.py runs/closed-stack/slots/0005/program.py
uv run --locked python -m evaluator replay runs/closed-stack/slots/0004/3.json \
  --video runs/closed-stack/parent-3.mp4
uv run --locked python -m search replay runs/closed-stack --scene 3 \
  --video runs/closed-stack/scene-3.mp4
uv run --locked python -m search replay runs/closed-peg --scene 17 \
  --video runs/closed-peg/scene-17.mp4
```

Two [focused tests](../../../tests/test_search.py) can check individual claims without repeating a whole search.

- `uv run --locked python -m pytest -q tests/test_search.py -k saved_search` checks the recorded requests, programs, scores, budgets, lineage and selected slots using the transcripts alone. It needs no GPU.
- `uv run --locked python -m pytest -q -m sim tests/test_search.py -k brief_peg_grasps` executes the two short grasps in ManiSkill and checks their duration, maximum rise and sensor feedback.

## Start a billed search

New runs default to `--condition clearance`. Other choices are `phase`, `unrestricted` and `random`. Random redirection requires `--redirect-probability` in [0, 1]. All four receive the same diagnostic evidence for a given parent. For [Three Piece Assembly D2](../../benchmarks/ASSEMBLY.md), specify `--condition phase` or `--condition unrestricted`. This task has no validated clearance model. For comparisons across conditions and seeds use the [experiment manager](../../studies/experiments/README.md). It shares replies across identical histories, reserves costs and separates development panels.

For development peg searches, `--camera-clearance` includes the [wrist camera housing](REPAIR.md#camera-housing) in the geometry checks and common model instructions. Add `--placement-entry` to measure the hold immediately before placement. Both options are off for the published Step 6 transcripts.

Earlier transcripts reproduce with their original settings. Use the originating checkout for existing private run directories. The two original runs above were created at `51022a4`. The [Step 6 pilot](REPAIR.md#matched-deepseek-pilot) used the code at `7ae0df9`.

Put `DEEPSEEK_API_KEY` in the local ignored `.env` using [the example](../../../.env.example). Both `run` and `resume` on a live run can make billed requests. The following example authorizes up to eight, including the first three. The search seed fixes founder instructions and parent sampling. Live DeepSeek responses can vary.

```bash
uv run --locked python -m search run --task StackCube-v1 --slots 8 \
  --scenes 0 1 2 3 4 5 --search-seed 202601 --output runs/live-stack --stop-after 3
uv run --locked python -m search resume runs/live-stack
uv run --locked python -m search replay runs/live-stack
uv run --locked python -m search export runs/live-stack --output runs/live-stack.json
```

Development runs accept one to eight distinct scenes in 0–127, defaulting to 0–3. To match the peg budget use `--task PegInsertionSide-v1 --slots 6 --scenes 0 1 2 3 17 23 42 43`. For peg insertion, procedural kits and ToolHang, `--split search` selects the exact eight [frozen search scenes](../../../benchmarks/splits.json). The warm-ups and Three Piece Assembly D2 use development scenes only. Validation and test scenes are unavailable to parent selection. Use `--founders`, `--elite-size` and `--max-tokens` to change the initial population, archive capacity and completion cap.

## How selection works

1. **Generate.** The [prompt](../../../src/search/model.py) asks for `perceive`, `grasp`, `transport` and `place`. Each takes `(obs, mem, tick, cycle)` and returns one seven-element action and a boolean. The [fixed driver](../../../src/search/program.py) always executes that action. A true flag advances the phase for the next step and resets its tick counter. Completing placement starts a new cycle. The memory dictionary lasts one episode. The [condition](REPAIR.md#three-edit-conditions) determines which functions may change during mutation.
2. **Check.** A [bounded parser](../../../src/search/_check.py) checks the 18 KiB limit, function signatures, global references, public fields and common helper mistakes. It tolerates a local `import numpy as np` for the preloaded NumPy alias. A syntax-tree digest catches repetitions despite formatting, comments or reordered phases. Static checks cannot guarantee correct execution. Only [isolated workers](../../DEVELOPMENT.md#worker-boundary) run generated source.
3. **Evaluate.** Each scene starts from reset in a fresh worker. The [monitor](../../../src/search/monitor.py) estimates proximity to plausible pickup surfaces from color and depth. It combines finger aperture, forward kinematics and visible material near the raised tool. Prompts can include the parent's functions, native outcomes, step counts, these measurements and bounded diagnostics. Private poses, contacts, stage flags, state hashes and seeds stay out of the model input.
4. **Rank.** By default, sort by native successes, then the sum of progress scores on valid failures, then earlier slot. Each failed trial gets its highest applicable score. A policy error, timeout or invalid action earns zero. The [fourth peg pilot](../../studies/experiments/FEASIBILITY.md#fourth-pilot-plan) enables `--rank-arrivals`. With placement entry enabled this option counts trials reaching `place` in the public diagnosis just after native success and before progress. It uses neither the clearance verdict nor evaluator-only milestones.
5. **Select.** The [archive](../../../src/search/population.py) keeps one representative per sequence of action digests and outcomes across the matched scenes. If there are `k` elites, parent weights run from `k` down to 1. After initialization, an invalid, duplicate or entirely erroring proposal receives a direct repair attempt in the next slot. Each proposal consumes a full slot even when static rejection saves simulation. No extra repair calls occur beyond the slot budget.

| Evidence on an unsuccessful trial | Points |
|---|---:|
| Closest distance to pickup surfaces, in mm | max(0, 200 − distance), or 0 if unavailable |
| Stable partial closure within 45 mm of those surfaces | 400 |
| At least 30 mm of tool rise with evidence of a retained object | 700 |
| Further evidence while raised, with at least 55 mm of horizontal travel from the pinch | 900 |

The monitor can mistake the wrong object for the target or miss brief contact. On development replays it detected all eight lifts by the [handwritten peg control](../../../examples/lift_peg.py). An early version signaled lifts in six of eight random ToolHang trials. Requiring six steady ticks, slow finger motion and visible material between the fingers removed these signals on those eight trials. These checks informed the thresholds. The [phase observer](REPAIR.md#failure-attribution) has separate development checks and leaves this ranking unchanged.

## Checkpoints and recovery

- `manifest.json` fixes the task, budgets, seeds, model, worker limits and a digest of search and evaluator code, the split manifest and dependency lock. Use the same checkout to resume or replay. A directory lock prevents concurrent writers.
- `checkpoint.json` records per-slot ancestry, status, trial summaries, costs, ranked slots and `summary.best_program`. `--stop-after` is an absolute slot number. Resuming a completed search performs no more work.
- `slots/NNNN/` holds request and response JSON, assembled `program.py` for runnable proposals, an attempt marker and separate episode files. These include actions, private diagnostics and state hashes. The compact transcript omits private fields and retains the original generation time and usage. Keep the local run directory for actual elapsed time and exact action replay.
- `starts/<seed>.bin` stores the first real public frame and a digest of the physical reset. The [reset check](../../../src/search/resets.py) requires identical settings, layout, state, joints, depth and calibration. Only at reset it permits up to eight RGB channels to differ by one level each, logs the raw hash and difference count, and supplies the same reference frame to every program. Subsequent observations come directly from the simulator. The original searches needed zero corrections. The clean reproduction corrected one channel twice on StackCube scene 4.
- The [engine](../../../src/search/engine.py) journals the request before contacting DeepSeek. A saved response and completed episodes are reused. If a live request loses its reply, resume charges the slot with unknown usage and never resends it. An interrupted simulation consumes its slot and the partial batch is excluded from selection. Check `charged_scenes`, `simulator_calls` and `steps` separately. Export requires a complete run without interrupted slots.
