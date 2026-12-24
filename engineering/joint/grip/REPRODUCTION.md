# Reproduce the pickup experiment

> [Current setup](../../../docs/REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Study design](PLAN.md) · [One-setting comparisons](ablation/PLAN.md) · [Earlier studies](../REPRODUCTION.md)

Use the repository root for the commands below, even when reading the copy in `docs/`. The registration links this experiment to the previously selected [push timing controller](../pace/README.md). Neither the pickup search nor its diagnostics request model responses.

## Recount insertions with the standard library

The first command works in the extracted review package and the full checkout. The second requires the larger evidence package or the full checkout. Use Python 3.12.

```sh
python3 -I -S joint/check.py --route --aperture --pace --grip
python3 -I -S joint/check.py --route --aperture --pace --grip --raw
```

The pickup check reconstructs the matched failures and successes, the seven retained candidates, the threshold search and the validation choice. It checks which branch runs first, the execution counts and the paired outcomes. It also recomputes which test layouts belong in the [four field comparisons](ablation/PLAN.md). The full numerical audit below recomputes mutations and uncertainty intervals.

With `--raw` the checker streams the archived simulator records. It recounts native insertions from tip coordinates, checks the exact start frames and compares actions and state histories with those of the selected branches run independently. On the field comparisons it matches every original start and checks unchanged settings against the corresponding full trajectory. It does not execute controller code.

## Reconstruct the choices from the journals

This section needs the complete repository and its Git history. Follow the [installation instructions](../../../docs/DEVELOPMENT.md#install) once. A restored journal includes saved images, actions and physical state fingerprints. Use new paths outside the study directories.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
work=$(mktemp -d)
uv run --locked --offline python -m joint.grip verify
uv run --locked --offline python -m joint.evidence --grip verify
uv run --locked --offline python -m joint.evidence --ablate verify
uv run --locked --offline python -m joint.evidence --grip restore "$work/grip"
uv run --locked --offline python -m joint.evidence --ablate restore "$work/fields"
uv run --locked --offline python -m joint.grip audit --root "$work/grip"
uv run --locked --offline python -m joint.grip.ablate audit \
    --root "$work/fields" --primary "$work/grip"
```

Restoration verifies the archive and rebuilds the study in panel order. The audits additionally check Git ancestry. The last command independently links the restored field comparison to the exact reference frames and trajectories in the restored pickup test. The commands require neither rendering nor model access. The original journal, if present, can also be compared byte by byte with `joint.evidence --grip verify --against runs/peg-joint-grip-v1` and `joint.evidence --ablate verify --against runs/peg-joint-grip-ablation-v1`.

## Run the validation choice on example layouts

Export any of `preferred`, `parent`, `fixed`, `single`, `double` or `prior`. The preferred export follows the committed validation decision even if another program scores higher on test. The file is a complete candidate for the existing sandbox. Seeds 20 and 37 are examples outside the new panels. A local render may differ from the saved frames. Keep the evaluator output separate from the study counts.

```sh
uv run --locked --offline python -m joint.grip deploy --program preferred \
    --out "$work/pickup.py"
uv run --locked --offline python -m evaluator run --tasks PegInsertionSide-v1 \
    --seeds 20 37 --candidate "$work/pickup.py" --output "$work/example" --video
uv run --locked --offline python -m evaluator replay "$work/example"
```

## Rebuild figures, tables and movies

Use the restored journals above. These checks reproduce the data tables, verify clip identity and timing and compare the offline page with its source. The PDF check uses Tectonic, its local cache and a local copy of the ICML 2025 archive verified by the [report builder](../../../studies/report/build.py).

```sh
uv run --locked --offline python -m joint.grip.publish --root "$work/grip" --verify
uv run --locked --offline python -m joint.grip.movies --root "$work/grip" --verify
uv run --locked --offline python -m joint.grip.view --verify
uv run --locked --offline python -m joint.grip.paper --check --only-cached \
    --style /path/to/icml2025.zip
```

For an independent physics replay, use a simulator-capable machine. The first command repeats the five checkpoints on each edited layout with the timing controller and the two-test controller. It checks every action and state in the original trajectories. The second renders new copies of the representative videos. Local rendering and video encoding can change MP4 bytes even when physics matches. Private simulator measurements for the grip analysis never reach either program.

```sh
uv run --locked --offline python -m joint.grip.carry \
    --root "$work/grip" --workers 2 --verify
uv run --locked --offline python -m joint.grip.movies \
    --root "$work/grip" --out "$work/pickup-movies"
```

## How this run was collected

The original order was pickup registration, mining and search, field comparison registration during screening, committed validation decision, test, then field comparisons. The commands `joint.grip collect search` and `joint.grip collect assessment` use the registered panels and refuse to replace a completed record. The `joint.grip.ablate collect` command requires both the earlier test and the diagnostic registration. The stages are closed. To study a new idea, choose fresh panels and commit a separate design. All published test layouts are now development evidence for future work.
