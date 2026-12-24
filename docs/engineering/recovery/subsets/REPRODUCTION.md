# Reproduce the phase experiment

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

Run all commands from the repository root. This is a separate, local simulator follow-up to the [autonomous repair test](../PROTOCOL.md). The [plan](PLAN.md) fixes the possible interventions, ranking, fresh scene draw and reporting. No additional language model access is involved.

## Check the tables

The portable checker needs the original experiment's tables, four receipts, registration and location table. Keep the two folders together when unpacking the review ZIP. Use Python 3.12. The second command additionally uses NumPy.

```sh
python3 -I -S recovery/check.py
python3 -I -S recovery/subsets/check.py
python3 -I recovery/subsets/check.py --intervals
```

The [phase checker](../../../../engineering/recovery/subsets/check.py) independently enumerates every allowed mask, checks its parent, challenge outcomes and original endpoint, and recomputes adoption using the number and location of insertions and faults. It expands recorded source sharing into the 13 assigned vectors, checks the shuffled execution order and compares totals to the journals' published counts. It verifies all tables apart from the optional interval check. This check is conditional on the supplied tables. Use the full audit below to reconstruct rows from individual recordings, verify program bytes and validate the seed exclusions.

## Read the evidence

All CSVs have headers. Endpoints and proper combinations appear in different tables so the original executions incur no duplicate cost. A program is identified by its exact byte digest. A pair number gives the order within the 48 parents. A slot identifies the original draft among 600.

| File under `recovery/subsets/` | Meaning |
|---|---|
| `registration.json` | Bound sources, registration date, original receipts, scene list, budgets and streams |
| `choices.json` | Ordered screen receipt, program digests for every mask, passing subsets and all decisions |
| `assessment.json` | New starts, physical hashes, assignment to exact source, execution order, seal and costs |
| `results/screen.csv` | One row per proper nonempty combination. Eight outcomes follow the order of the parent's original challenge panel. Exception classes occur in trial order for `policy_error` only. |
| `results/choices.csv` | One row per parent and feedback condition. Methods ending in `_mask` show the deployed mask, including zero on fallback. `changed_mask` describes the full proposal. |
| `results/episodes.csv.xz` | XZ-compressed CSV, one row per distinct scheduled execution within a parent and start. `name` is the zero-based shuffled position, such as `policy00`. |
| `results/pairs.csv` | For each deployment and parent, comparison with the original and the corresponding Full rule. The original itself has one row. |
| `results/summary.json` | Challenge results and paired counts on the fresh starts, including comparisons restricted to different deployed sources |
| `results/intervals.json` | Subset minus Full in percentage points, paired resampling by parent and crossed resampling of common starts |
| `replication/` | Independent replay inventory, comparisons, checksummed packets and timings |
| `evidence/` | Original execution records, accepted programs, dispatch receipts and public reset frames |

A bit mask selects complete function definitions from a single revision. Add 1 for perception, 2 for grasp, 4 for transport and 8 for placement. For example, 5 copies perception and transport. All other definitions come from the parent. Subset keeps the lower mask after matching on wins, faults and number of changed functions.

**Motion equality** requires identical command arrays and state hashes for the complete episode including the reset. A blank motion field denotes a missing execution. `same_outcome` compares exact stop reasons. Counts of gains and losses require outcomes on both sides. A higher number of faults is worse, so `fault_lost` counts cleared faults and `fault_gained` counts newly introduced faults. A gain in a grasp or lift means the original did not reach that milestone on the same start. It does not imply insertion.

The intervals use 10,000 paired draws with NumPy's default generator, seed 2026121810, all parent indices before all layout indices, and linear quantiles. The writer indexes the original matrices directly. The checker uses multiplicities and matrix products. Both keep deployments fixed. A null interval means both empirical endpoints coincide. The procedure conditions on the one set of generated parents and replies.

## Verify the two journals and repeat records

Use a complete Git checkout with the dependencies in the [locked environment](../REPRODUCTION.md). The combined audit restores both sets of journals if absent and rejects any mismatch in existing ones. It requires several GiB of working space. It runs on CPU without loading a generated program into the host interpreter.

```sh
uv sync --locked
uv run --locked --offline python -m recovery.release --with-subsets --full
```

After restoration, the separate checks are as follows.

```sh
uv run --locked --offline python -m recovery.subsets.evidence verify --against runs/peg-phase-subsets-v1
uv run --locked --offline python -m recovery.subsets audit test
uv run --locked --offline python -m recovery.subsets.export --verify
uv run --locked --offline python -m recovery.subsets.replay verify
```

The audit reconstructs the original challenge decisions, validates each candidate in a bounded parser, compares each assembled source with the specified donors, checks the gate, then reconstructs the fresh measurements. Collection and auditing share code. The portable table checker reimplements the gate independently.

## Run an additional isolated GPU repeat

Use the same workstation prerequisites as the [first repeat](../REPLAY.md). These commands execute the saved programs under the existing isolation boundary. The fresh comparison runs first. New combinations on the challenge starts run second. Original endpoints were checked separately in the main repeat.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY PYTHONPATH
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m recovery.subsets.replay collect --cache runs/my-phase-repeat
uv run --locked --offline python -m recovery.subsets.replay save --cache runs/my-phase-repeat --output runs/my-phase-results
uv run --locked --offline python -m recovery.subsets.replay verify --output runs/my-phase-results
```

The four workers reserve each stage, exact program digest and scene once. If interrupted, use the same cache. A pre-existing reservation leaves a gap. The comparison keeps the original deployment even when a repeated screen would have suggested another one. The screen stability check holds the original endpoints fixed.
