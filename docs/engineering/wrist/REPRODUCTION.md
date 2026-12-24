# Verify the peg feedback pilot

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

These instructions cover `peg-feedback-v1`. For the original three-task experiment see the [earlier audit](../../studies/report/REPRODUCTION.md). Run commands at the repository root. None of the audit, video, rehearsal or replication commands below need a model key. Treat model responses as data. Use the isolated evaluator for any execution.

## Check the released tables

A compact copy with the `wrist` directory, Python 3.12, NumPy and SciPy suffices to check the main result. Run `python -m wrist.check` in the directory containing `wrist`. The [reader](../../../engineering/wrist/check.py) reconstructs the native outcome for each selection from the individual episodes, checks both validation checkpoints, and recomputes the paired and crossed estimates. It uses the 40 matched searches as sampling units. It also checks the assignment budget, shared responses and attributed tokens.

With the [locked installation](../../DEVELOPMENT.md#install), run the broader portable checks. These commands do not start a GPU worker.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m wrist.check
uv run --locked --offline python -m wrist.release
```

The [portable audit](../../../engineering/wrist/release.py) checks [diagnostic tables](../../../engineering/wrist/audit_tables.py), [replay fingerprints](../../../engineering/wrist/audit_replays.py), [physical movement summaries](../../../engineering/wrist/advance_tables.py), [deployment probabilities](deployment/METHOD.md), viewer source identities and all video and program hashes. It recalculates how many founder allocations would reach each result under the same spending mix. It verifies the [planning estimates](planning/README.md) using the existing transfer panel. Reconstructing the records behind the fingerprints requires the full audit below.

For a separate deployment check with just the Python standard library, run `python -m wrist.check_transfer`. It enumerates all groups of four and all allocations within each group. It verifies each selection probability and eight decision rates. For a different hypothetical budget with the locked environment, use `python -m wrist.plan_search --budget 12 86`. The two numbers specify independent groups of four searches and shared assessment starts. Neither command makes model requests.

## Restore and audit every recorded decision

Use a full Git checkout with the original history, including the compressed evidence. The portable viewer and lightweight review copy do not contain the raw simulator journals. Use an empty `runs/` directory for a fresh restoration or leave existing journals in place for comparison. The archive reader refuses conflicting data. The four restored pilot journals occupy about 3.5 GiB in addition to the checkout. The full audit reads the archived commands and rerun evidence on CPU. It needs space for temporary files.

```bash
uv run --locked --offline python -m wrist.release --full
```

The [verifier](../../../engineering/wrist/release.py) checks the source hashes and Git chronology. It restores the four journals into the following ignored locations when absent.

| Archive directory | Journal under `runs/` | Contents |
|---|---|---|
| `wrist/evidence` | `peg-feedback-v1` | All model responses, search, validation and assessment |
| `wrist/probe/evidence` | `peg-feedback-removal-v1` | Paired selected programs with and without the tracker return |
| `wrist/archive/evidence` | `peg-feedback-archive-v1` | Remaining eligible originals and transformed sources |
| `wrist/deployment/evidence` | `peg-deployment-v1` | Previously selected programs on 128 new starts |

The full audit checks every stage seal, recomputes requests and decisions from the responses, and compares regenerated tables and the viewer to the released files. It checks the [replay evidence](replication/PLAN.md) against the original records and reconstructs the [example selection](EXAMPLES.md). It reads recorded commands and camera measurements. It neither samples new completions nor runs new physics. A replay can verify what was recorded. It cannot certify the provider's model weights or recreate the sampling stream from a search seed.

For separate checks after restoration, use any of the following.

```bash
uv run --locked --offline python -m wrist verify
uv run --locked --offline python -m wrist audit --stage test
uv run --locked --offline python -m wrist.tabulate wrist/results --verify
uv run --locked --offline python -m wrist.allocate check
uv run --locked --offline python -m wrist.probe check
uv run --locked --offline python -m wrist.census check
uv run --locked --offline python -m wrist.pooling check
uv run --locked --offline python -m wrist.screening check
uv run --locked --offline python -m wrist.deploy check
uv run --locked --offline python -m wrist.reproduce
uv run --locked --offline python -m wrist.retries
uv run --locked --offline python -m wrist.geometry
uv run --locked --offline python -m wrist.advance
uv run --locked --offline python -m wrist.opportunity
uv run --locked --offline python -m wrist.trajectory
uv run --locked --offline python -m wrist.tip_note
uv run --locked --offline python -m wrist.plan_search
uv run --locked --offline python -m wrist.movies
uv run --locked --offline python -m wrist.view --check
```

[Tabulation](../../../engineering/wrist/tabulate.py) implements the documented [duplicate-source contingency](EXPORT.md). A proposal rejected as a duplicate has no scored execution. Its original text is recovered only for static inspection.

## Rehearse on recorded replies

The following example needs the [simulator and sandbox](../../DEVELOPMENT.md#install). It exercises a pause, recovery, both selection checkpoints, scoring and the audit on a small development panel. Use a new directory for the first command. The fixture bank supplies archived responses regardless of the added text. It cannot measure a prompt effect.

```bash
uv run --locked --offline python -m wrist rehearse runs/peg-demo --stop-after 2
uv run --locked --offline python -m wrist rehearse runs/peg-demo
uv run --locked --offline python -m wrist audit --rehearsal runs/peg-demo
uv run --locked --offline python -m wrist.recheck runs/peg-demo-check --rehearsal runs/peg-demo
```

## Re-execute recorded programs

Use the full restored checkout with a clean tree and the registered machine configuration. The new evaluation takes substantial GPU time. Keep a separate cache for each new replication. For a restart use the same cache, which preserves interrupted reservations. Start the results directory only once all stages have finished. The last command renders the deterministic set of illustrative trajectories from the original action records and checks each state.

```bash
uv run --locked --offline python -m wrist verify --runtime
uv run --locked --offline python -m wrist.repeat runs/peg-copy
uv run --locked --offline python -m wrist.recheck runs/peg-copy/observer
uv run --locked --offline python -m wrist.reproduce --save runs/peg-copy --out runs/peg-copy-results
uv run --locked --offline python -m wrist.reproduce --out runs/peg-copy-results
uv run --locked --offline python -m wrist.geometry --replay runs/peg-copy-motion --out runs/peg-copy-geometry
uv run --locked --offline python -m wrist.advance --replay runs/peg-copy-motion-check --out runs/peg-copy-motion-results
uv run --locked --offline python -m wrist.opportunity --replay runs/peg-copy-anchors --out runs/peg-copy-opportunity
uv run --locked --offline python -m wrist.trajectory --replay runs/peg-copy-tip --out runs/peg-copy-tip-results
uv run --locked --offline python -m wrist.movies --render --out runs/peg-copy-videos
```

`wrist.repeat` accepts `--workers 1` through `--workers 8`. The action replay checks the original public observation on the frame before the first placement command. The separate policy rerun executes each distinct stage, source and start once in isolation. The resulting success can differ from an original, including at the runtime limit. Do not feed any rerun back into selection. See the [verification design](replication/PLAN.md) for fingerprints, shared cases and the calibration calculation.

The [repair audit](retries/README.md) is a retrospective check of token limits, failed requests and code line references. Its proposed message is only constructed in memory for inspection.

The [geometric diagnosis](geometry/PLAN.md) is a separate, post hoc replay of the assessment and selected-program removal actions. The original state hashes and normalized reset bind the recorded stream to the measurement. Run `wrist.geometry` without `--replay` to check all tables against the stored measurements. Recomputing positions from physics requires the GPU command above. The video frames share these exact trajectory identifiers.

The [public warning check](progress/PLAN.md) replays the 9,984 deployment records with an observer that sees calibrated frames, joint readings and commands. The scoring code compares its output with private tip positions on the same intervals. `wrist.advance` with no arguments reads the stored measurements and restored journals. With `--replay` it regenerates them using the GPU. Use a distinct cache and an unused output path. The collector checks the physical state at each tick. Compare the resulting tables, since elapsed times will differ across runs.

The [search feasibility check](opportunity/PLAN.md) repeats the public calculation on the eight original starts for each of 66 placement references. `wrist.opportunity` reconstructs the full and placement-only counts with the phase log and the exact size of a possible addition to each archived request. It uses no private pose. The optional physical replay verifies the 528 original episodes. The observation module never calls a model.

The [continuous camera comparison](trajectory/PLAN.md) uses the later diagnosis to propose one change. `wrist.trajectory` reads the stored public and private series separately, checks all original deployment warnings against an independent calculation and compares both travel estimates. Its optional GPU command replays the 2,020 distinct validation recordings, including selections that were discarded. It reuses the saved deployment and search measurements. Never use these additional measures to change an original checkpoint score.

We wrote the [tip warning prototype](../../../engineering/wrist/tip_note.py) after seeing this comparison. It uses only the reference program's public frames, phase labels and commands. The [placement rows](../../../engineering/wrist/trajectory/placements.csv) label whether each interval used continuous camera estimates, tool movement or lacked a qualifying observation. The portable check rebuilds the proposed text and checks the byte limit. In the full audit, `wrist.tip_note` reconstructs these rows from the archived readings and verifies the size of every modified copy against the original request body. It leaves the journals unchanged and never sends the text.

## How collection was ordered

These are the steps that produced the records. The only paid operation was `python -m wrist search --live`. Do not invoke it to restore missing files.

| Before opening | Commitment |
|---|---|
| Generation | [Protocol](PROTOCOL.md), [fixed schedule, hardware and model](registration.json), 960-request ceiling |
| Validation | Audit the search seal, then freeze and commit the [founder choices](allocation/PLAN.md), the [full eligible archive](archive/PLAN.md) and the [screening priority](screening/PLAN.md) |
| Assessment | Validate both checkpoints, commit the 120 selections and then commit the [deployment probabilities](pooling/PLAN.md) |
| Selected-program diagnostics | Seal assessment, then commit the full and hidden source pairs for the 32 diagnostic starts |
| Remaining diagnostics | Seal the previous stage and commit the difference between its source set and the archive |
| New layout transfer | After seeing the pilot, [register the combined deployment rule](deployment/PLAN.md) and wait for the full archive seal before evaluation |
| Replays | Finish both diagnostics before the [sensor and program checks](replication/PLAN.md) |
| Public motion warnings | After viewing deployment outcomes and the [entrance distances](geometry/PLAN.md), specify [what to measure](progress/PLAN.md) before extracting the new signal |
| Warnings during placement edits | Check the [66 references and five consecutive placement commands](opportunity/PLAN.md) separately, using only the search records |
| Five-command tip travel | After seeing the tool-based warnings, [fix the new comparison](trajectory/PLAN.md) and its code before extracting the 20 validation layouts |

For the [fixed-budget check](screening/PLAN.md), the priority starts with the late and early leaders, keeping each slot once. Public rank adds the best representative of each distinct action sequence. Any remaining eligible slots follow in generation order. The first 20 diagnostic starts can inform screening and the remaining 12 measure its consequences.

Use `python -m wrist plan` for the allocation and [protocol.py](../../../engineering/wrist/protocol.py) for the seed exclusion set. The [registration](registration.json) records every actual seed. The [ancestry](detail/PLAN.md), [archive](archive/PLAN.md), [allocation](allocation/PLAN.md), [screening](screening/PLAN.md), [pooling](pooling/PLAN.md) and [replication](replication/PLAN.md) documents identify extensions specified during generation. The original paper and the new development pilot have different panels and estimands. We specified the [combined deployment study](deployment/METHOD.md) after viewing pilot and selected-program results. It holds the programs fixed and has its own new panel and probability estimates.

## Rebuild the supplement

Use the [paper builder](../../../engineering/wrist/paper.py) with the locked Matplotlib version, Tectonic 0.17 and a local copy of the [ICML 2025 archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip). The [style installer](../../../studies/report/build.py) verifies the archive digest before extracting four files. The first TeX run may fetch fonts and packages. A populated TeX cache supports an offline build. The builder fixes the PDF creation time to the registration time for reproducibility.

```bash
uv run --locked python -m wrist.paper --style /path/to/icml2025.zip --out runs/peg-copy.pdf
uv run --locked python -m wrist.paper --style /path/to/icml2025.zip --check
```

The first command requires an unused destination. The second requires byte equality with the released supplement. Different TeX packages, fonts or engine versions can change the bytes even when the data agree.
