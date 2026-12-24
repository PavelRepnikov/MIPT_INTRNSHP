# Verify the independent peg allocation experiment

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

This study has ID `peg-quartets-v1`. Run commands from the repository root. None of the verification commands below needs credentials or calls the provider. Keep model replies and programs inside the supplied data readers and the isolated evaluator.

## Recount the results

The [independent calculator](../../../engineering/quartet/check.py) and [CSV reader](../../../engineering/quartet/recount.py) need Python 3.12 with NumPy and SciPy. They work with a portable copy of `quartet/`. No Git history, GPU or simulator is needed for this step.

```sh
python quartet/check.py
```

The calculation checks the [tables](TABLES.md) and four decision receipts. It works forward from search trials to the public eligibility rule, retry and parent selection, eligible leaders, checkpoint choices, allocation probabilities and all assessment contrasts. It recomputes intervals, omissions and the exact fixed-pool comparison. Program text remains inert.

With the [locked installation](../../DEVELOPMENT.md#install), the following checks also cover the original pilot data used for calibration, publication assets, viewer, rendered clip hashes and measurements from the independent replays. Use the complete portable review copy or the Git checkout.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m quartet.release
uv run --locked --offline python -m quartet.calibrate
uv run --locked --offline python -m quartet.regroup
uv run --locked --offline python -m quartet.diagnose --verify
uv run --locked --offline python -m quartet.prompt_audit
uv run --locked --offline python -m pytest -q tests/test_quartet*.py
```

The [calibration](calibration/README.md) uses only the prior experiment. The [descriptive checks](DIAGNOSTICS.md) and [exploratory tie rule](ties/PLAN.md) are separate from the [registered estimates](../../../engineering/quartet/metrics.py).

The [drafting audit](drafts/README.md) uses all three studies' search records. It verifies the prompts, matches one recorded provider request per fresh slot and recalculates both the call table and the per-study counts. The command also reconstructs an unsent reminder locally.

The [grouping sensitivity](../../../engineering/quartet/regroup.json) calculates what changes if only the group membership varies in each observed study. It follows the [post-result plan](FOLLOWUP.md) and checks the earlier estimates and all new original groups. The [small examples](../../../tests/test_quartet_regroup.py) compare the exact formula with every possible partition of eight and twelve founder sets.

## Audit the original generation and simulation journals

Use a full Git checkout with its history and all archive parts. The lightweight ZIP omits the large `.tar.xz` files. The [full verifier](../../../engineering/quartet/release.py) checks their hashes and paths, restores all three stages to `runs/peg-quartets-v1` if absent, or compares an existing copy byte by byte. Use an empty destination or the intact original journal. This is a CPU audit and never executes model programs.

```sh
uv run --locked --offline python -m quartet.release --full
```

This command reconstructs the schedule, source hashes and commit order, checks all reservations, rebuilds requests and programs from the replies, recomputes the original selections and compares the emitted tables and viewer byte for byte. It checks every independent rerun against the original via the stored replay evidence. A reported discrepancy stays in the results.

After restoration, the separate checks below can localize differences.

```sh
uv run --locked --offline python -m quartet verify
uv run --locked --offline python -m quartet audit --stage test
uv run --locked --offline python -m quartet.tiebreak verify
uv run --locked --offline python -m quartet.export quartet/results --verify
uv run --locked --offline python -m quartet.replay verify
uv run --locked --offline python -m quartet.movies
uv run --locked --offline python -m quartet.view --check
uv run --locked --offline python -m report.bundle verify quartet/evidence --against runs/peg-quartets-v1
```

## Verify the additional four-worker replay

In the full Git checkout, the [independent reader](../../../engineering/quartet/verification/verify_raw.py) works directly from the raw archive parts. The [inspection](verification/inspection/README.md) checks reset observations for the selected programs and recomputes exceptions across the three stages. Both standard-library commands below can run before restoration. The third command needs the locked environment to recompute the public estimates from RGB-D frames. The last command requires the restored journal from `quartet.release --full`.

```sh
python3 -I -S quartet/verification/verify_raw.py
python3 -I -S quartet/verification/reset_audit.py
uv run --locked --offline python -m quartet.verification.reset_audit --measure
uv run --locked --offline python quartet/verification/check_assessment.py
```

The [additional assessment](verification/README.md) used the same GPU in a new installation. It is separate from the original replay below. For a smaller standalone copy of the raw peg evidence, extract `assessment.zip` and follow the enclosed guide.

## Check for reused layouts and controllers

The [overlap check](../../../engineering/quartet/overlap.py) compares the physical peg layout in each recorded episode with a representative episode for that scene. It also compares new layouts with the archived peg panels in the original experiment, the camera pilot and eight associated development studies. The [layout digest](../../../src/evaluator/simulator.py) includes the poses of the peg and box, the peg size and the offset and radius of the hole. It excludes robot joint noise. A different seed can still give the same digest. The code counts exact sources seen in the original experiment or pilot, and separately checks for repeated sources and syntax trees across the new groups. It excludes intentional reuse of the first three replies in the second branch.

The first command checks the published digest table and proposal identities in a portable review copy. To recover every comparison digest from the original records, run all three full audits in the same checkout before the last command. Skip any full audit just completed there. We use one completed trace per scene per panel after verifying matched resets. An interruption alone cannot establish geometry. This check covers exact matches in the archived studies. It cannot detect all similar algorithms or establish statistical independence.

```sh
uv run --locked --offline python -m quartet.overlap
uv run --locked --offline python -m quartet.release --full
uv run --locked --offline python -m wrist.release --full
uv run --locked --offline python -m report.release --full
uv run --locked --offline python -m quartet.overlap --journals
```

## Rehearse on archived development replies

The following GPU commands exercise the pause and resume behavior without sampling a model. Use a new directory. All scheduled jobs operate on archived replies and reused development layouts. We use this mode to test the wiring only. The first command deliberately stops after the second proposal.

```sh
uv run --locked --offline python -m quartet rehearse runs/four-practice --stop-after 2
uv run --locked --offline python -m quartet rehearse runs/four-practice
uv run --locked --offline python -m quartet.export runs/four-tables --rehearsal runs/four-practice
uv run --locked --offline python -m quartet.check --rehearsal runs/four-tables
```

## Repeat the physical evaluations

Use the full restored checkout with a compatible Vulkan GPU. This is a substantial additional computation. The [replay procedure](REPLAY.md) runs separately from discovery. It preserves the fixed assessment outcomes even if the second execution differs.

```sh
uv run --locked --offline python -m quartet.replay collect runs/four-copy
uv run --locked --offline python -m quartet.replay --out runs/four-repeat save runs/four-copy
uv run --locked --offline python -m quartet.replay --out runs/four-repeat verify
uv run --locked --offline python -m quartet.movies --render --out runs/four-videos
```

Use `--workers 1` through `--workers 8` after the cache path for the first command. A repeat can resume from that cache. The receipt binds it to a specific set of stage seals. Compare classifications and native status, since clocks and low-level rendering can vary by machine. The movie exporter verifies all states against the recorded commands and writes a new directory.

## Compare the placement command streams

The [post-result plan](FOLLOWUP.md) separates the physical effects of an actual command from an unsent feedback idea. The [comparison](../../../engineering/quartet/placement.py) takes the first command which differs in the common prefix. Its table uses one-based command numbers and keeps a separate category for a change in length. The observer uses recorded controls and images. A [separate comparison](../../../engineering/wrist/advance_scores.py) evaluates its warnings. Neither changes the original agent.

To check the compressed observations and all tables without the GPU, run the first line. After restoring the three quartet journals, the second line also checks every original phase, common state prefix and serialized prompt length.

```sh
uv run --locked --offline python -m quartet.motion verify
uv run --locked --offline python -m quartet.motion verify --journals
```

To reproduce the observations themselves on the original GPU and software configuration, use a clean checkout after the full restoration. The [collector](../../../engineering/quartet/motion.py) reads saved commands only. Each repeated use of a parent starts from the same observation record. A new copy must use a separate output directory. Low-level rendering can affect the measurements on other machines.

```sh
uv run --locked --offline python -m quartet.motion collect runs/four-motion
uv run --locked --offline python -m quartet.motion --out runs/four-readings save runs/four-motion
uv run --locked --offline python -m quartet.motion --out runs/four-readings verify --journals
```

## Rebuild the supplement

Use the locked Matplotlib version, Tectonic 0.17 and a local copy of the [ICML 2025 style archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip). The [builder](../../../engineering/quartet/paper.py) checks the archive hash and uses a fixed date for the PDF. An initially empty Tectonic cache may need a network connection for the TeX bundle. A new copy and a byte check can be produced independently.

```sh
uv run --locked python -m quartet.paper --style /path/to/icml2025.zip --out runs/four-copy.pdf
uv run --locked python -m quartet.paper --style /path/to/icml2025.zip --check
```

## How the evidence was collected

The closed experiment calls DeepSeek only during live search. Reproduction uses the original replies. Drawing new replies would be a different experiment even with the same prompts because the provider is stochastic.

1. Commit the [schedule and analysis](PROTOCOL.md) and then register. The registration fixes 159 source and input hashes, layouts, prompt settings and the resource ceilings.
2. Run the search journal through the final scheduled job. The three initial replies are reserved once per pair. Each branch evaluates them separately. Only this stage has a paid mode.
3. Audit search and use `quartet allocate` to commit the rule decisions before validation. Every validation record depends on the search seal, allocation data and its publication commit.
4. Score the two checkpoints in each branch. The `quartet select` command uses the sealed validation record to calculate all winners and probabilities. Commit those, then freeze and commit the exploratory tie decisions. The assessment journal depends on the primary selection data and its publication commit.
5. Score all branches on the preassigned assessment panel. Seal, audit, export and run the [separate physical checks](../../../engineering/quartet/replay.py).

The [journal](../../../studies/study/ledger.py) writes intent before dispatch. A restart consumes an uncertain reservation. The [dispatch audit](../../../src/collection/verify.py) identifies missing and discarded attempts. No partial proposal can become a leader. The [public observer](../../../engineering/wrist/capture.py), [allocation rule](../../../studies/report/branch_plan.py) and [checkpoint comparison](../../../studies/study/workflow.py) are shared with the earlier experiments.
