# Reproduce the autonomous repair test

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

Use the repository root as the working directory. Analysis, verification and video checks make no provider requests. The [study protocol](PROTOCOL.md) defines the primary comparison. The [additional checks](DIAGNOSTICS.md) describe exploratory measures of motion and the [replay plan](REPLAY.md) specifies how independent executions are compared.

## Review all four studies with one command

From the repository root or the parent of the extracted `recovery` folder, use Python 3.12. This check needs no installed packages.

```sh
python3 -I -S recovery/review.py
```

The [review command](../../../engineering/recovery/review.py) verifies the four plans against their registrations and runs seven standalone checks. It shows the two main contrasts and the outcome of the selected case. Use `--verbose` to print the individual analyses. To recompute the resampling intervals, use `python3 -I recovery/review.py --intervals` with NumPy and SciPy installed.

The combined review ZIP also has a `SHA256SUMS` list for the extracted files. This detects local changes to a listed file. Verify the ZIP digest separately against the copy supplied with the release. The original protocols are included verbatim. Links to implementation files, earlier studies and complete replay journals refer to the full checkout.

## Check the numbers without installing a simulator

Python 3.12 with the standard library is enough for the first command. It checks hashes, randomization, model settings, exact prompt differences, a common assessment panel, the gate, counts and the exact paired test. It never imports generated programs. The second command reads the raw archive parts directly, checks the trial records, reconstructs the ordered hashes and binds them to the published receipts without extracting the files.

```sh
python3 -I -S recovery/check.py
python3 -I -S recovery/rawcheck.py
```

To check all nine raw stage journals from a full checkout or the standalone archive of the whole `recovery` folder, add the following command. No packages, Git history, GPU or model key are needed for this check.

```sh
python3 -I -S recovery/rawcheck.py --all-studies
```

The additional five checks cover every unique recorded job in phase screening, transfer screening and the three follow-up assessments. The reader verifies the program digests and recorded trial order, pairs each run with its worker output and public reset, checks the exported outcomes and motion digests where available, and recomputes the original journal seals. Transfer validation includes the copied reset bytes in its ordered records. The two screening commit identifiers are explicit inputs to the assessment chains. A full checkout additionally verifies those commits against Git history. Neither operation executes a stored program.

To check how close the recovered motions came to insertion, run the [independent distance checker](../../../engineering/recovery/distance_check.py) in a full checkout or the combined review ZIP. It projects each saved 3D peg head position to the closest point in the native success region. It verifies the first successful command, aperture entry, matched prefixes and distance summaries. The full journal audit separately checks the original record digests. The positions supplied for this diagnostic cannot enter a model request.

```sh
python3 -I -S recovery/distance_check.py
```

The [phase follow-up](subsets/REPRODUCTION.md), [preservation check](transfer/REPRODUCTION.md) and [fixed-program replication](confirmation/REPRODUCTION.md) each have an independent checker and a separate simulator budget. The combined review package includes all four studies.

The compact review ZIP contains the assessment check and the necessary data, including all requests and responses. It omits the large raw archives used by `rawcheck.py`. Open `recovery/index.html` to browse the embedded records. Keep `videos/`, `transfer/videos/` and `confirmation/videos/` in place to play the synchronized clips.

Add NumPy and SciPy to recompute all intervals. The independent computation uses resampling frequencies. The original implementation indexes the paired matrices directly. The [tests](../../../tests/test_recovery_check.py) compare them with repeated values, missing observations and asymmetric sample sizes.

```sh
python3 -I recovery/check.py --intervals
```

## Reconstruct the complete study

Use a full Git checkout with its history. On Linux, install the locked Python environment once. The initial sync needs the dependency cache or network access. The remaining commands use the local environment. A fresh checkout does not need a provider key. For prerequisites see the [project guide](../../DEVELOPMENT.md).

```sh
uv sync --locked
uv run --locked --offline python -m recovery.release --with-confirmation
uv run --locked --offline python -m recovery.release --with-confirmation --full
```

The first verification command checks the exported study, viewer, video files and replication inventory. Use `--with-subsets` for the phase experiment, `--with-transfer` to add the preservation study or `--with-confirmation` for all three follow-ups. The full command above restores missing journals under `runs/peg-recovery-v1/`, `runs/peg-phase-subsets-v1/`, `runs/peg-repair-transfer-v1/` and `runs/peg-repair-case-v1/`. An existing journal must match exactly. It verifies the archive indexes against the committed receipts and checks every member before writing it to a new staging directory. A restore refuses to overwrite an existing destination.

Full verification reconstructs the source and Git chronology, proposals, acceptance decisions, challenge outcomes, blinded test assignments and trial aggregates. It regenerates the analysis, independently expands and compares repeated trajectories, checks the clip sources and lengths, then rebuilds the viewer. This is a CPU audit. It never runs the generated robot programs. Reserve several GiB for the restored journal and temporary files.

The following commands isolate each check. After a successful full reconstruction they can run independently.

```sh
uv run --locked --offline python -m recovery verify
uv run --locked --offline python -m recovery.evidence verify --against runs/peg-recovery-v1
uv run --locked --offline python -m recovery audit test
uv run --locked --offline python -m recovery.export --verify
uv run --locked --offline python -m recovery.locations --verify
uv run --locked --offline python -m recovery.replay verify
uv run --locked --offline python -m recovery.geometry --verify
uv run --locked --offline python -m recovery.movies --verify
uv run --locked --offline python -m recovery.view --verify
uv run --locked --offline python -m pytest -q tests/test_recovery*.py
```

The registration binds the code, hardware, provider settings, random streams, independent seed lists and observation rules. Each stage receipt links the ordered records and stage summary. Survey, parent selection and deployment must already have been committed when audited by later stages. Git history supplies those boundaries. A file-only snapshot supports the standalone checks.

## Try the repair process with archived responses

For a small local rehearsal, use a checkout with the locked dependencies, Linux isolation and a working simulator GPU. The rehearsal substitutes archived source bytes for provider replies. It exercises prompt construction, validation, an unchanged reply, a truncated proposal and a rejected revision that would lose a win. Choose a new directory under `runs/`. These trials are separate from all reported studies.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
demo=runs/my-repair-rehearsal
for stage in survey parents repairs test
do
  uv run --locked --offline python -m recovery rehearse "$stage" "$demo" || exit 1
done
uv run --locked --offline python -m recovery rehearse test "$demo" --audit
uv run --locked --offline python -m recovery.export --rehearsal "$demo" --output "$demo-tables"
python3 -I -S recovery/check.py --rehearsal "$demo" --results "$demo-tables"
uv run --locked --offline python -m recovery.view --rehearsal "$demo" --results "$demo-tables" --output "$demo.html"
```

Open `runs/my-repair-rehearsal.html` to inspect the paired examples. To exercise resumption, run the parents or repairs step with `--stop-after 1` before its normal invocation. Repeating that step without the option checks the durable prefix and continues from the next slot.

## Re-execute the saved programs

This optional check actually uses the GPU for rendering and Linux isolation for each candidate. It requires the restored journal, ManiSkill assets and the registered environment. It uses no provider access. Run on a suitable workstation with an idle GPU. Avoid sharing the GPU with other evaluations during timing checks. Run one coordinator and keep the cache and output separate from the published evidence.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY PYTHONPATH
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m recovery.replay collect --workers 4 --cache runs/my-repair-repeat
uv run --locked --offline python -m recovery.replay save --cache runs/my-repair-repeat --output runs/my-repair-results
uv run --locked --offline python -m recovery.replay verify --output runs/my-repair-results
```

Reuse the same cache and worker count if interrupted. An uncertain attempt stays missing. The save operation needs a new output directory. Review `summary.json` and `comparisons.csv` there. Each repeat checks all matching originals, and a fallback uses the repeated parent once. See [the replay specification](REPLAY.md) for what counts as an exact match.

## Recheck approach distances

The [post-result measurement](GEOMETRY.md) covers every observed parent fault that a deployed revision cleared, every original native success and the corresponding parent attempts. It uses stored commands only. The CPU verification command above checks each stored position series against the sealed episode identity and the times of the aperture milestone and native success. It reconstructs the pairing, equal-command comparisons and distance tables.

To reconstruct the coordinates in the simulator, restore the study and run a separate action replay on an idle GPU. Use the same environment variables as for the independent repeat.

```sh
uv run --locked --offline python -m recovery.geometry --workers 4 --cache runs/my-approach-cache --output runs/my-approach
cmp recovery/geometry/episodes.csv runs/my-approach/episodes.csv
cmp recovery/geometry/pairs.csv runs/my-approach/pairs.csv
cmp recovery/geometry/trajectories.json.xz runs/my-approach/trajectories.json.xz
```

Each playback checks the reset observation, actions, state hashes and termination of the original record. The episode and pair tables use millimetres. The position series stores metres. The replay clock is separate.

## Rebuild the report and review ZIP

The [report builder](../../../engineering/recovery/paper.py) requires Tectonic 0.17, the locked plotting stack and the [ICML 2025 archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip). It checks the archive against the project's pinned SHA-256 and uses a fixed date. The first Tectonic run may need to populate its own TeX cache. The byte check assumes the same fonts, tools and TeX bundle. Supply the path to the archive through `STYLE`.

```sh
uv run --locked --offline python -m recovery.paper --style "$STYLE" --check
uv run --locked --offline python -m recovery.paper --style "$STYLE" --out runs/repair-copy.pdf --plots runs/repair-plots
uv run --locked --offline python -m recovery.release --with-confirmation --review runs/repair-review.zip
```

The [ZIP builder](../../../engineering/recovery/release.py) writes a new file from an explicit list of checked records. The combined package includes the report, protocols, human-readable summaries, portable checkers, tables, standalone viewer, accepted source text for the clips and synchronized videos. Leave the raw archives and replay packets in the full checkout.

## What is reproducible?

A new live call can yield different code even for the same prompt. The experiment preserves the actual responses, including invalid or truncated ones. Do not send new requests to reconstruct a published result. The collection CLI requires a separate live flag and refuses to collect an already published stage. The rehearsal is a test of the harness using older archived programs. Its measurements and replies do not enter the live comparison.
