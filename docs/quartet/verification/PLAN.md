# Can a clean installation reproduce all the held-out decisions?

**Additional verification after publication.** We will use the Git bundle for `1c5ca2fd6af88a5afd5313c8a328a127cba26be2`, the same computer, a new locked Python 3.12 environment and four workers. The original replication and its first complete replay used eight workers. No model will be contacted. We will not edit a program, resample layouts, select a winner or change a published score.

The assessment contains 96 selected branches and 86 layouts. Several branches selected the same code. The evaluator will launch each of the 86 different selected programs on each layout once, preserving any failures. This gives 7,396 distinct cases. The checker will compare each with every corresponding original, including repeated uses, for 8,256 comparisons.

We will report command counts, the comparison categories from `quartet/REPLAY.md`, native changes and deployment-weighted success from the new outcomes. In the case of missing reruns the denominator stays fixed and the missing count is reported. The estimates use the original probabilities in `quartet/selection.json` and equal weight across the 12 groups. Changing worker count and installation together tests this reproduction procedure. It cannot isolate either change or establish portability to other drivers or hardware.

## Verify the saved rerun

Use a complete checkout of the specified revision. Extract this folder beside the repository as `assessment`. Start at the repository root with the locked dependencies already installed. No GPU or provider credentials are needed to check the saved data.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m quartet.release --full
uv run --locked --offline python ../assessment/check_assessment.py
```

The first command restores and audits the original data. The second uses `results/test.json.xz` from this extra archive. It combines each saved difference with the original record and checks the full digest of the reconstructed execution. It compares all program, layout, command, state and diagnostic fingerprints, then regenerates `results/comparisons.csv` and `results/summary.json` and checks their bytes. Times and the reset capture metadata are outside the behavior fingerprint. The effective reset observation hash is included. Each original episode appears once in the CSV. Only its first use per rerun carries the new duration.

## Repeat the physical executions

The following additional commands need a compatible GPU, Bubblewrap and the restored checkout. Run them after the previous commands with new output locations. All controllers run inside the project's isolated evaluator. The first command can resume an interrupted cache. Any pending case stays missing.

```sh
uv run --locked --offline python -m quartet.replay collect runs/assessment-copy --stage test --workers 4
uv run --locked --offline python ../assessment/check_assessment.py --cache runs/assessment-copy --out runs/assessment-comparison
uv run --locked --offline python ../assessment/check_assessment.py --out runs/assessment-comparison
```

Check the weighted successes, classifications and discrepancies. Timing measurements and file hashes can differ. The extra rerun is a computational reproducibility check. It uses no new layouts or independent search outcomes.
