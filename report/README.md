# Development report

[Read the paper](development.pdf) · [First 30 searches](../experiments/NUMERIC.md) · [Next 48 searches](../experiments/EXPLORATION.md#paired-results) · [Videos and tables](../experiments/results/)

This is a draft research report for the [MIPT assignment](../test_task_evolve%20%283%29.pdf). It separates [autonomous DeepSeek search](../docs/RESULTS.md) from [controlled changes to one generated controller](../experiments/HOUSING.md), [numerical evolution](../experiments/NUMERIC.md) and [single edits](../experiments/EDITS.md). All experiments used development layouts. The [study protocol](../docs/PROTOCOL.md) describes the remaining independent searches and final evaluation.

## Verify the numbers without simulation

```bash
uv run --locked python -m report.verify
```

The [verification script](verify.py) ranks the published search trajectories, reconstructs the distinct-behavior archive, redraws each parent and checks the editable phase against per-layout evidence. It regenerates each numerical proposal from the published settings and random streams. It checks the source hashes, checkpoint winners, charged budgets, action counts and IK counts. It requires identical action hashes and outcomes for repeats of a program on the same layout. It recomputes the validation curves, mean differences and paired bootstrap intervals from the CSVs.

This checks consistency of the published records. It cannot establish that the simulator observations were correct or independently reproduce sensor diagnoses from scalar summaries. The full [journal audit and physics replay](../experiments/README.md#use-the-research-record) cover different levels of evidence.

## Replay distinct trajectories

The [replay tool](replay.py) rebuilds the numerical controllers and evaluates them in the [isolated simulator](../README.md#install). The first command checks the published tables and prints the required episode count without loading the simulator. The next two run a short check and then finish the remaining episodes.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m report.replay
uv run --locked python -m report.replay --output runs/numeric-check --stop-after 4
uv run --locked python -m report.replay --output runs/numeric-check --resume
```

Each distinct pair of controller and scene runs once. During the original searches and scoring, every allocation ran separately. We collapsed repeats for this verification only after checking that the recorded trajectories agreed. Across both numerical comparisons **5,304 assignments reduce to 896 distinct pairs**, covering 71 programs and 87,047 actions. The [interrupted forward run](../experiments/EXPLORATION.md#technical-interruption-before-any-scoring) is checked separately.

The [reference digests](../experiments/results/peg-trajectories.json) cover every command and physical state hash, reset observations delivered to the controller, native outcomes, phase traces, diagnoses and IK counts. They exclude timing and the raw capture fields used to check sparse RGB rounding. A different GPU or simulator stack can change a digest. A mismatch stops the check and leaves the episode in the output directory. Resuming verifies completed episodes before starting the simulator.

With the original local journals, `uv run --locked python -m report.replay --journals runs/experiments` checks every assignment against the corresponding reference. A fresh checkout needs only the committed files for the three commands above. Verification runs are extra computation and contribute no additional samples to the estimates.

## Rebuild the PDF

Use the [project environment](../README.md#install) and put [Tectonic](https://tectonic-typesetting.github.io/) on PATH. The recorded build used Tectonic 0.17.0. From the repository root run

```bash
uv run --locked python -m report.build
```

The build downloads the [ICML 2025 style archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip), checks its SHA-256 digest and unpacks four style files in a temporary directory. Tectonic fetches and caches its own TeX packages and fonts on first use. Supply the same archive with `--style path/to/icml2025.zip` to reuse a local copy. With those dependencies cached, the build runs offline. Use `--output runs/paper.pdf` for a separate PDF. The paper uses the template for formatting only.

The [article](study.tex) contains the text and interpretations. The [builder](build.py) checks the per-seed research counts against the [paired comparison](../experiments/results/peg-paired.json) and writes the numerical tables. It extracts the final frames from the three grip videos. The [figure code](figures.py) reads checkpoint records and the frozen single-edit design and results. These steps require no simulator, GPU or model key.

## Reconstruct the costs

The [cost table](../experiments/results/peg-costs.json) records the original machine's timings. The figure and table inputs in Git suffice to render the paper. To extract costs from a fresh reproduction, first complete the [five local experiments](../experiments/README.md), the [four-program comparison](../experiments/HOUSING.md) and the [single edits](../experiments/EDITS.md) using the same output names. Then run

```bash
uv run --locked python -m report.costs --runs runs > runs/peg-costs.json
```

Expect wall times to vary. The [interruption record](../experiments/EDITS.md#interruption-and-treatment-before-continuation) explains the one missing observation in our first panel. Its 271 completed assignments and one interrupted assignment consumed the 272 slots. We report the separate full verification on its own row. A fresh complete run will have one single-edit row. Other diagnostic replays, video capture and software tests are outside the cost table.

On the original machine `uv run --locked python -m report.edits` checks all 271 observations against the verification using the local `runs/peg-edits`, `runs/peg-edits-continuation` and `runs/peg-edits-verification` journals. The checks cover resets, outcomes, all recorded actions and all physical state hashes. The committed summary keeps one digest per program. The [reproduction commands](../experiments/EDITS.md#reproduction) use the frozen plan to regenerate the complete panel directly.
