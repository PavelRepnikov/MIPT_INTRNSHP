# Can a clean installation reproduce the held-out results?

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Every one of the 8,256 assessment comparisons matched.** We installed the locked dependencies in a new clone and used four GPU workers in place of eight. Each of the 86 distinct selected programs ran on all 86 original assessment layouts. All 7,396 executions finished, including the cases where the controller itself raised an exception. We checked 734,563 commands. No assessment outcome, selection or estimate changed.

| Expected insertion success | Original | First replay | Clean installation |
|---|---:|---:|---:|
| Founder rule | 0.7752% | 0.7752% | 0.7752% |
| Same number of edits assigned at random | 0.9125% | 0.9125% | 0.9125% |
| Always generate fresh programs | 0.5572% | 0.5572% | 0.5572% |

There were 30 successful positions, representing 26 distinct program and layout pairs. Ten programs appeared in both branches of a founder set. In set 41, both branches selected the same program and each recorded its four successes. The [registered comparison](../RESULTS.md) keeps the original branch probabilities and weights the 12 groups equally. Replaying a trajectory adds no independent searches or layouts.

A [subsequent inspection](inspection/README.md) traced all 63 selected-program exceptions to six programs. They occurred exclusively on 21 layouts where the default visual target estimate was absent at reset. One shared validation layout accounted for most of our ability to detect those six earlier.

## What was checked

The [replay plan](PLAN.md) and [project-based checker](../../../../engineering/quartet/verification/check_assessment.py) preceded this additional run. We cloned the Git bundle for `1c5ca2fd6af88a5afd5313c8a328a127cba26be2`, installed the locked Python 3.12 environment from the local cache and restored the original journals. On 17 December 2026 the assessment ran from 18:00:34 to 18:51:50 UTC (51 min 15 s including an audit of all three stages). The workers accumulated 3.05 hours of execution time. All controllers ran inside the isolated evaluator on the original RTX 3060 Ti. No model was contacted.

The [results](../../../../engineering/quartet/verification/results/summary.json) and [comparison table](../../../../engineering/quartet/verification/results/comparisons.csv) cover every selected branch and layout. The [compressed reruns](../../../../engineering/quartet/verification/results/test.json.xz) preserve lossless differences from the original records. Each reconstructed execution must match its full digest. We compare command streams, state hashes, effective reset observations, outcomes and diagnostics. Clocks and metadata about rounding the reset image can differ. The first use of each rerun carries its new duration.

This checks the combination of a new installation and a different worker count on one machine. It cannot establish portability across hardware or repeatability of a stochastic provider. The new run and inspection were outside the discovery budget.

## Reproduce the checks

From the repository root in a **full Git checkout**, the following readers use Python 3.10 or later with the standard library, including `lzma`. They read the original compressed journals directly and treat generated programs as data. The review and focused ZIPs omit those journals. The separate `assessment.zip` includes its own copy and instructions.

```sh
python3 -I -S quartet/verification/verify_raw.py
python3 -I -S quartet/verification/reset_audit.py
```

The [independent reader](../../../../engineering/quartet/verification/verify_raw.py) checks all eight parts, per-member hashes, stage receipts, program bytes and call counts. It reconstructs the recorded 192 search leaders, 96 validation decisions, three deployment distributions and two paired estimates using the saved progress reports and trial outcomes. It checks all 18,472 comparisons in the [first replay](../../../../engineering/quartet/replay/results/summary.json) and 8,256 in this one. The [inspection reader](../../../../engineering/quartet/verification/reset_audit.py) recomputes exceptions from the original records and checks the published tables using stored reset measurements.

With the [locked installation](../../../DEVELOPMENT.md#install), regenerate camera measurements from the public frames and check the new replay using the original project implementation. These checks require no GPU or API key. The full audit also reconstructs the logged code from replies and verifies the order of Git commitments.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m quartet.verification.reset_audit --measure
uv run --locked --offline python -m quartet.release --full
uv run --locked --offline python quartet/verification/check_assessment.py
```

For new physical executions, use the [original plan](PLAN.md) after restoring the full checkout. In the archived instructions, replace `../assessment/check_assessment.py` with `quartet/verification/check_assessment.py` when using the in-tree checker. Choose new output locations. See the [reproduction guide](../REPRODUCTION.md) for all other stages.
