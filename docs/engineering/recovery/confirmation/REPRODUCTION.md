# Verify the fixed-program replication

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

Read the [case selection and pass condition](PLAN.md) first. The four programs came from one DeepSeek draft and one proposed rewrite. The agent produced the code before we chose this case. This study measures performance of those **fixed programs** on previously unused starts. No step requires another model response.

## Check the observations

Run from the repository root or the directory containing the extracted `recovery` folder. Use a standard Python 3.12 installation.

```sh
python3 -I -S recovery/confirmation/check.py
python3 -I -S recovery/confirmation/trajectories.py
python3 -I -S recovery/confirmation/approach.py
```

Keep the four study folders together. The checker uses the original registration, phase and transfer assessments, the four saved program texts, the case registration and receipt, and the compressed case table. It checks which programs were assigned, common resets, distinct starts, counts and paired outcomes. It computes the decision and the three conditional Wilson intervals for each program from the observed starts. The 64 earlier layouts are absent from this calculation.

In each episode row, `index` is one-based within the panel. `scene` is the reset seed. `layout` identifies the physical start, `reset` identifies the public observation and `policy` identifies the entire source. `motion` hashes the sequence of accepted commands together with every state hash, including the initial state. For a parent that ran for `K` actions, `prefix` uses at most the first `K` actions and `K+1` states. A longer run counts as continuing the same motion only when its prefix matches the entire original motion and `K` is positive. Equality of motion does not require the two programs to have the same internal memory.

The [trajectory check](../../../../engineering/recovery/confirmation/trajectories.py) uses a post-result [extract](../../../../engineering/recovery/confirmation/trajectories.json.xz). The extract contains the original records for all four programs on every layout where the perception change gained or lost a win. The checker identifies these rows from the complete paired table, verifies the record and motion hashes, and counts matching commands and state hashes up to the first difference. Its events are descriptive. A peg reaching the aperture (the `entered` event) can still fail the task.

The [approach check](../../../../engineering/recovery/confirmation/approach.py) uses a separate, [post-result selection](APPROACH.md) based on original outcomes. It rederives the 311 selected starts and the peg head distances from `approach/coordinates.json.xz`. Each row in `approach/episodes.csv` uses the opening coordinate frame, with the three nonnegative shortfalls at the first closest step reported in millimetres. Blank `entered` means the peg never reached the aperture. The step numbers start at one. Summaries of unsuccessful trajectories include interrupted motions due to controller exceptions. The original controller had fewer commands available on those starts.

The compact checker compares the recorded digests. The full audit rederives the digests from the original journals, reconstructs the exact function replacements, verifies the scene generator and checks physical exclusions against the earlier studies. The portable check reads generated code as bytes and never executes it.

## Audit the full evidence

Use a complete local Git history. The initial sync requires an available package cache or network access. The remaining commands are offline.

```sh
uv sync --locked
uv run --locked --offline python -m recovery.release --with-confirmation --full
```

This restores or verifies all four studies and their separate repeats. To check a specific step after restoration, use any of the following commands.

```sh
uv run --locked --offline python -m recovery.confirmation.evidence verify --against runs/peg-repair-case-v1
uv run --locked --offline python -m recovery.confirmation audit
uv run --locked --offline python -m recovery.confirmation.example --verify
uv run --locked --offline python -m recovery.confirmation.export --verify
python3 -I -S recovery/confirmation/trajectories.py --journal runs/peg-repair-case-v1
uv run --locked --offline python -m recovery.confirmation.replay verify
uv run --locked --offline python -m recovery.confirmation.movies --verify
uv run --locked --offline python -m recovery.confirmation.positions --verify
uv run --locked --offline python -m recovery.confirmation.sensors --verify
```

The `example` command reconstructs the earlier 64 starts from the phase study. The `export` command checks the 2,048 new starts. The [video selector](../../../../engineering/recovery/confirmation/example.py) takes the first complete example of each requested event within each panel, merging labels for the same start. It uses only the parent and the perception-only candidate to choose the events. All four programs appear in each comparison. The other two help interpret the change. They cannot change the primary decision.

The [camera diagnostic](SENSORS.md) reads the original public reset buffers in the phase and case journals. It checks every delivered reset digest against the tables, reconstructs the two camera estimates and verifies their translation separation in millimetres. It never advances the simulator. The files `sensors/discovery.csv` and `sensors/replication.csv` join to the corresponding episode tables on start number and scene. Blank separation means the two estimates were unavailable together. The grouped summary uses only the original and the perception-only candidate. It has no role in the decision.

The positions command verifies the selected records and the measurements using a second distance implementation. To reproduce the coordinates with the original simulator and an idle GPU, replay the fixed command streams with the following command. This step checks every recorded physical state. No generated code is run.

```sh
unset DISPLAY WAYLAND_DISPLAY DEEPSEEK_API_KEY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m recovery.confirmation.positions --cache runs/my-case-positions-cache --output runs/my-case-positions
cmp recovery/confirmation/approach/episodes.csv runs/my-case-positions/episodes.csv
```

## Repeat the executions

Use the original simulator configuration and an idle compatible GPU in a restored checkout. Specify a separate cache and output for a new repeat. Use the same cache to resume an interrupted repeat.

```sh
unset DISPLAY WAYLAND_DISPLAY DEEPSEEK_API_KEY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m recovery.confirmation.replay collect --cache runs/my-case-cache
uv run --locked --offline python -m recovery.confirmation.replay save --cache runs/my-case-cache --output runs/my-case-repeat
uv run --locked --offline python -m recovery.confirmation.replay verify --output runs/my-case-repeat
```

The repeat uses four workers and the original starting observations. Its comparisons describe local repeatability. They add no new layouts to the analysis and cannot replace a missing original result. See the [common repeat protocol](../REPLAY.md) for what counts as an exact match.
