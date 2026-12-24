# Collect independent scenes in parallel

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

For [Step 10](../../PROTOCOL.md#step-10-autonomous-search) we added a scheduling layer after [registration](../../../studies/study/registration.json) and before starting any official work. See the [preflight review](../../PREFLIGHT.md) and [deviation log](../../studies/study/DEVIATIONS.md). All conclusions are exploratory. The [first interruption](../../studies/study/DEVIATIONS.md) required [Amendment 1](../../../src/collection/amendment.py) to handle different runtime failure lengths. The original strict shared-decision check still rejects these records. The amended audit retains the registered serial simulator journal, reconstructs all decisions and verifies each permitted difference against both complete trajectories.

The registered runner processes one method, proposal and episode at a time. The [entry point](../../../src/collection/__main__.py) substitutes a [Trials subclass](../../../src/collection/pool.py) for this invocation. The host still processes one proposal at a time. At most eight different scenes of the current immutable policy can execute together. Each worker uses a separate environment, starts a new isolated candidate per scene and calls the existing evaluator. The parent records results in the original panel order. A pool is retired at each Vulkan/EGL change. No look-ahead across proposals, checkpoints, methods, stages or API calls is possible.

The implementation and width are recorded in `dispatch/STAGE/implementation.json`. The seal of each original stage covers the serial journal. Dispatch files are supplementary evidence checked separately. No source in the Step 9 registration changes.

## Throughput on development data

One GeForce RTX 3060 Ti, i9-12900KF, one thread per numerical library. The table gives warm elapsed seconds per episode for full-length archived B policies, including reset, candidate isolation, observation and simulation. The same development scene is repeated here to detect any change in trajectory. Official batches contain different scenes.

| Task | One worker | Four workers | Eight workers | Speedup at eight |
|---|---:|---:|---:|---:|
| PegInsertionSide | 0.9756 | 0.3712 | 0.2699 | 3.61× |
| ProceduralKits | 1.9443 | 0.7246 | 0.5236 | 3.71× |
| ToolHang | 12.2778 | 3.5106 | 2.3770 | 5.17× |

We first ran a batch of eight per task to warm up, then one, four and eight. Each worker ran three episodes per batch for each ManiSkill task and one for ToolHang. All 147 [replay fingerprints](../../../studies/report/replay.py) agreed with the original. Total memory in use at sampled batch boundaries reached 6,583 MiB on the 8 GiB card, including the desktop. Multiplying the eight-worker rates by 33,000, 33,000 and 5,500 assignments respectively gives 10.91 hours of simulation. This estimate excludes startup, diagnostics, waits for slow scenes, partial batches, journal checks and the language model. Use recorded times in the report.

### Check the workflow without a key

After [installation](../../DEVELOPMENT.md#install), use new directories for the two development rehearsals. No command in this block uses the provider or an official scene.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
uv run --locked python -m study rehearse runs/serial-check
uv run --locked python -m collection.bench runs/serial-check
uv run --locked python -m collection rehearse runs/pool-check --stop-after 2
uv run --locked python -m collection rehearse runs/pool-check
uv run --locked python -m study audit --rehearsal runs/pool-check
uv run --locked python -m collection.verify --root runs/pool-check
uv run --locked python -m collection.bench runs/serial-check --compare runs/pool-check
uv run --locked python -m study analyze runs/pool-results --rehearsal runs/pool-check
uv run --locked python -m pytest -q tests/test_collection.py
```

The comparison checks the same file set outside `dispatch`, identical reset references, requests, replies, accepted programs, panel outcomes, decision fields and selection. It compares all 249 recorded episodes, 94,507 actions and 94,756 state hashes in the [rehearsal](../../studies/study/README.md). Wall time, hashes derived from timing and raw sensor rounding can legitimately differ.

The 14 December preflight matched all of the above, including 75 decisions, 67 programs, 19 public reset references and 15 selections. The serial auditor accepted the three seals. The supplementary audit matched 67 search, 30 validation and 15 test batches without an interrupted trial. The rehearsal took 588.95 active seconds and used zero live requests.

## Original collection commands

These are the commands for the **single** registered cohort, including paid requests and a one-time test. For a completed study use the recorded evidence with `collection.amendment audit` and `collection.amendment analyze`. The [registered requirements](../../studies/study/README.md#collect-the-main-study) and selection gate still apply. Keep the same checkout and `runs/autonomous-v1`. A single coordinator holds its lock.

```bash
uv run --locked python -m study verify --history --runtime
uv run --locked python -m collection.amendment search --live
uv run --locked python -m collection.amendment audit --stage search
uv run --locked python -m collection.verify --stage search
uv run --locked python -m collection.amendment validate
uv run --locked python -m collection.amendment audit --stage validation
uv run --locked python -m collection.verify --stage validation
cmp study/selection.json runs/autonomous-v1/selection.json
git add -- study/selection.json
git commit -m "Freeze all 325 selections before held-out evaluation"
uv run --locked python -m study verify --history --runtime
uv run --locked python -m collection.amendment test
uv run --locked python -m collection.amendment audit
uv run --locked python -m collection.verify --stage test
uv run --locked python -m collection.amendment analyze runs/main-report
```

### Interruption accounting

The registered journal reserves the first trial before dispatch. A checksummed batch intent binds the stage, job, folder, schedule slice, policy and current journal head before submitting **any** scene. Each worker writes a result with its intent digest. A completion receipt contains all result digests. The coordinator consumes them in schedule order. The serial auditor reads only the resulting serial journal. The [second check](../../../src/collection/verify.py) reconciles scheduler files against the sealed records. The [tests](../../../tests/test_collection.py) cover interruption before and after the batch reservation, pending bindings, repeated opens, changed files and missing completed results.

On interruption, stop any surviving workers and preserve the directory. Resume on this journal with the `collection.amendment` command for that stage. Reuse durable results under the outstanding intent. An uncertain attempt receives the existing lost-attempt treatment. Missing results from a completed batch stop the run. Search stops accepting a proposal's results at the first missing trial. Any other reserved scenes that finished later are reported separately as discarded compute, with no credit. Validation and test consume the remaining results individually. Never substitute `study` for `collection` to resume an interrupted batch. Report interruptions, including any extra compute, in the deviation log.
