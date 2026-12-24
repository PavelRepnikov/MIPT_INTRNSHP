# Reproduce branch-restricted autonomous repair

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

Start in the repository root. Read the [plan](PLAN.md), [population correction](CENSUS.md) and [additional diagnostic questions](DIAGNOSTICS.md) before interpreting the comparisons. The fixed edit and new proposals have entirely separate registrations, samples and results.

## Review both experiments at once

In a full checkout or after unpacking the compact ZIP, run `python3 -I -S guard/review.py` with Python 3.12. This covers the compact checks, geometry and video checksums. The checker uses the four-worker repetitions to reconstruct proposal eligibility, round choices and the fixed-case transitions. It scores the repeated assessment under the original deployment, even if a repeated choice were to differ. With NumPy available, use `python3 -I guard/review.py --intervals`. The [review guide](REVIEW.txt) explains the included files and what requires the complete repository.

With the project environment installed, use `uv run --locked --offline python -m guard.release --full` in the checkout to restore missing journals and perform the full audit below. The same command without `--full` checks the compact tables and Git registrations. Add `--review-zip runs/branch-review.zip` to create the compact package from a clean checkout. Use `--evidence-zip runs/branch-evidence.zip` to include the raw journals, their reader and worker sources. Both options can be combined. Unpack each archive in its own directory. Each includes a `SHA256SUMS` inventory checked by `guard/review.py`.

## Verify the numbers without simulation

Use Python 3.12. The following commands need only the standard library. The first pair reconstructs the registered scores from compact per-execution tables. The last two require the full checkout or the larger evidence ZIP. They stream the complete journal archives without extracting them. They compare the published program bytes, model records, reset frames, actions, state hashes and worker outputs with the original ordered journals. Neither checker executes a generated program.

```sh
python3 -S -m guard.check case
python3 -S -m guard.check main
python3 -S -m guard.details
python3 -S -m guard.trajectory case
python3 -S -m guard.trajectory main
python3 -S -m guard.rawcheck case
python3 -S -m guard.rawcheck main
```

The [compact checker](../../../engineering/guard/check.py) also matches Open and Focused request bodies after removing the two declared scope instructions. It reconstructs the source inserted behind the guard, checks the gate against each individual diagnostic win, accounts for missing positions and confirms the assigned policy hashes. Identical policies in the same assignment share a single observation. The [independent calculation](../../../engineering/guard/independent.py) joins the assignment table to the test records by policy and seed, then includes the zero-effect parent swaps when counting the randomization tail. The fraction must equal the registered calculation that cancels them.

Use `python3 -m guard.check main --intervals` with NumPy installed to recompute the 10,000 draws twice. The second implementation weights parents and layouts by their draw counts. It uses a different batch size. Without this option the check still reconstructs point estimates, exact probabilities, sensitivity analyses and missing-outcome bounds. Fixed-case Wilson intervals use the standard library in either mode.

## Audit the registrations and original journals

For a complete audit use a full Git checkout with the [project dependencies](../../DEVELOPMENT.md#install). Set up the environment with `uv sync --locked --python 3.12`. Once dependencies are available the remaining commands work offline. For GPU jobs use the Linux isolation and Vulkan setup described in the installation instructions. The offline checks do not require a model key.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m guard.case verify
uv run --locked --offline python -m guard verify
uv run --locked --offline python -m guard.check main --intervals
uv run --locked --offline python -m pytest -q tests/test_guard*.py
```

The next block restores the published archives in a **fresh** checkout. Use `guard.evidence case verify --against runs/peg-guard-case-v1` or `guard.evidence main verify --against runs/peg-guard-v1` in place of each restore when the corresponding journal already exists. The reader rejects an existing destination, symbolic links, duplicate members, unexpected paths, mismatched parts or invalid checksums. Reserve space for the raw journals and temporary copies.

```sh
uv run --locked --offline python -m guard.evidence case restore
uv run --locked --offline python -m guard.evidence main restore
uv run --locked --offline python -m guard.case audit
uv run --locked --offline python -m guard audit test
for study in case main
do
  uv run --locked --offline python -m guard.export "$study" --verify || exit 1
  uv run --locked --offline python -m guard.replay "$study" verify || exit 1
  uv run --locked --offline python -m guard.positions "$study" --verify || exit 1
  uv run --locked --offline python -m guard.movies "$study" --verify || exit 1
done
```

The audits read stored results in the original order, bind the simulator configuration, reproduce the prompt bytes and validate the model responses with the original parser. The parser runs in a separate process. The audit never dispatches a provider request or simulator trial. The full audit checks the publication sequence in Git and the exact code that preceded each registration. An exported directory with no history supports the compact checks.

The [post hoc layout counts](../../../engineering/guard/exposure.json) group parents by identical motions on all 680 layouts and record every change in the set of programs succeeding on a layout. Run `python3 -S -m guard.exposure` for these counts. With restored journals, `uv run --locked --offline python -m guard.exposure --full` also recomputes both public target estimates for the first Open-only gain and locates the first different action and state. No new controller runs or private poses are needed.

The [repetition reader](../../../engineering/guard/replay.py) expands each committed four-worker result relative to the original and compares it against every matching execution in its stage. Results include native success, actions, states, milestones and reset images. The [coordinate reader](../../../engineering/guard/trajectory.py) separately checks recorded commands against peg-head positions. The [video checks](../../../engineering/guard/movies.py) require the registered first examples, the source checksums and the correct frame counts. Frame zero shows the common reset. Each following frame advances one command at 20 Hz. A held end frame has no extra command.

## Rehearse the repair loop without a key

Use a fresh directory under `runs/`. This small GPU exercise uses old layouts and archived responses. It includes a controlled pause, an unchanged reply and a truncated reply. It tests recovery from a completed request boundary without consuming a live slot. The demonstration is never combined with either registered experiment.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
demo=runs/my-guard-demo
uv run --locked --offline python -m guard rehearse survey "$demo"
uv run --locked --offline python -m guard rehearse parents "$demo"
uv run --locked --offline python -m guard rehearse repairs "$demo" --stop-after 2
uv run --locked --offline python -m guard rehearse repairs "$demo"
uv run --locked --offline python -m guard rehearse test "$demo"
uv run --locked --offline python -m guard rehearse test "$demo" --audit
uv run --locked --offline python -m guard.export main --rehearsal "$demo"
uv run --locked --offline python -m guard.export main --rehearsal "$demo" --verify
```

## Re-execute the registered sources

To run the expensive GPU repetition, restore the journals first. Run the studies sequentially in a fresh checkout. The command below uses four simulator workers with a fresh isolated controller for each rollout. It writes under `runs/peg-guard-case-v1-repeat` and `runs/peg-guard-v1-repeat`. Reissuing the same command resumes the reserved job list. Each distinct combination of stage, source digest and scene is issued once, even when two diagnostic requests yielded the same program.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m guard.replay case collect
uv run --locked --offline python -m guard.replay main collect
for study in case main
do
  output="runs/my-guard-$study-comparison"
  uv run --locked --offline python -m guard.replay "$study" save --output "$output" || exit 1
  uv run --locked --offline python -m guard.replay "$study" verify --output "$output" || exit 1
done
```

Choose an unused output path for the new comparison. Read the resulting `summary.json` and `comparisons.csv` for the match rates and any differing cases. Omitting `--output` from `verify` checks the published `replication` directory instead. The simulator must reproduce the registered reset configuration. The delivered public observations are exactly the saved bytes, after checking the new physical reset and restricting RGB deviations to at most eight channels by one level. No rounding is allowed in depth, joints or calibration.

## Rebuild the viewer and paper

Restore the two journals first so the builder can read the original reset images. The [viewer builder](../../../engineering/guard/view.py) matches the recordings to their verified trajectories and embeds the measured gaps, tables, code, camera frames and prompt comparisons. Keep the two relative video folders beside the published page, at `videos/` and `case/videos/`. Open the published [viewer](index.html) directly. A copy built under `runs/` needs these same relative assets for movie playback. The verifier checks the original page byte for byte.

```sh
uv run --locked --offline python -m guard.view --verify
uv run --locked --offline python -m guard.view --output runs/branch-copy.html
```

The [paper builder](../../../engineering/guard/paper.py) uses the project plotting dependencies and Tectonic 0.17. Set `STYLE` to a local copy of the [ICML 2025 archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip). The installer checks its pinned SHA-256. Tectonic may need network access to fill its own cache on first use. Matching the published bytes requires the same fonts, TeX bundle and tools. The first command checks the PDF and plots, and the second writes new files to unused paths.

```sh
uv run --locked --offline python -m guard.paper --style "$STYLE" --check
uv run --locked --offline python -m guard.paper --style "$STYLE" --out runs/branch-copy.pdf --plots runs/branch-plots
```

## How collection was separated from verification

The [fixed registration](../../../engineering/guard/case/registration.json) froze three byte strings and 8,192 layouts. The second [registration](../../../engineering/guard/registration.json) froze the other parent sources, allocation, budgets and unseen reserve while that first study was running. Each stage commits its receipt before the next stage can issue work.

| Data boundary | Operation in the collecting checkout | Receipt in Git |
|---|---|---|
| Previously generated change | `guard.case collect` | `guard/case/assessment.json` |
| Historical controls and fresh resets | `guard collect survey` | `guard/panels.json` |
| Diagnostic screens and allocation | `guard collect parents` | `guard/pairs.json` |
| Paid revisions and deployment choices | `guard collect repairs --live` | `guard/deployment.json` |
| Shared unseen layouts | `guard collect test` | `guard/assessment.json` |

Only the fourth operation can issue paid requests. The completed registrations and receipts block new collection in the published checkout. To study new interventions, give the next experiment new identifiers, an independently registered plan and unused starts. Keep old results available as development evidence. Use the rehearsal for testing code changes.
