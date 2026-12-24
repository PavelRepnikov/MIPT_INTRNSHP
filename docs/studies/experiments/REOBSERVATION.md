# Measuring the opening again after pickup

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

## Development finding and prediction

On the second [numerical study](EXPLORATION.md) scoring panel, no selected program inserted the peg on layout 20. Sixteen distinct selected programs all grasped and lifted it. The reset RGB-D estimate returned a peg and a fixture face but no opening center. Without a target, the controller has no pre-placement waypoint. We inspected the public reset observations from the three local grids and four numerical experiments, including their common layouts. We saw 15 missing opening estimates among 88 distinct layouts. All 15 had usable peg and fixture face estimates.

The hypothesis is that some of those views improve when the robot has moved from its initial pose. A second observation might recover a missing target. The robot might still occlude the fixture, and a new fit could be inaccurate. Estimating a target is only an intermediate step toward insertion.

## Fixed comparison before any new trials

1. Use the already [published example](../../DEVELOPMENT.md#try-a-selected-peg-controller), forward start, clearance seed 804, proposal 3. Its grip is at 55% of the estimated peg half length behind center and its axial shortfall is zero. Keep the unmodified program as the baseline. This choice predates the second numerical study.
2. Change only the transport function. On the first transport tick, if the original target is missing and a face and peg size are available, attempt one new opening measurement from the current public base-camera depth frame. Reuse the reset estimate of the fixed face, the original peg dimensions and the existing four-edge support checks. Preserve the missing value if the fit fails. No extra movement, camera, time step or change to the original search records.
3. Score both frozen programs once each on the same 112 development layouts. Use 0–3, 16–59 and 64–127. Exclude 4–15 and 60–63 for the proposed collection and branch scoring panels. This costs 224 local simulator episodes with the normal 100-command horizon and zero model requests. Include the 88 layouts inspected above and 24 layouts used in earlier ablations. None is a final test layout.
4. Compare native success across all matched layouts. Report gains, losses and the number of changed command histories. Separately report results for the 15 previously observed missing targets, other missing targets and layouts with an initial target. Check that the latter retain identical commands and physical state hashes. Keep failures even when there is no change. Inspect whether scene 20 is recovered. An interrupted attempt stays charged.
5. Freeze both program hashes and the code before simulation. Do not select variants by the new results. This is a human-proposed, post-hoc repair on reused development data. It cannot provide an independent generalization estimate or change the earlier comparisons.

The 15 inspected layouts with missing opening estimates were 20, 29, 31, 37, 66, 70, 75, 80, 81, 88, 92, 93, 95, 103 and 111.

## Interruption and treatment

The [first attempt](../../../studies/experiments/results/peg-reobserve-interruption.json) stopped with exit code 143 during the second controller on layout 92. The cause is unknown. The journal contains 112 baseline and 76 modified episodes. We saw partial results including the baseline total and a new success on layout 81. We copied the 188 records and the attempt marker before resuming.

We charged the missing assignment and ran only the 35 untouched slots with `--resume --keep-missing`. We recorded that decision in `49b2146` before continuing and committed the [original results](../../../studies/experiments/results/peg-reobserve-observed.json) before starting a separate verification. The interrupted run's timing estimate uses the checkpoint, the time from the checkpoint to the attempt marker, and the continuation.

## Results

The original program solved **83 of 112**. The second look solved **84 of 111 observed trials**. It gained layout 81 and lost none among the 111 complete pairs. The baseline failed on the missing layout. Across all 112 assignments the gain is bounded by **one to two insertions**, or **0.89 to 1.79 percentage points**. The extra reading did not recover layout 20.

The separate [224-episode verification](../../../studies/experiments/results/peg-reobserve.json) matched all 223 observations, including 21,300 commands and 21,523 physical state hashes. Its additional trial on layout 92 failed. The table shows the complete verification. The original observation remains missing.

| Initial measurement | Layouts | Original successes | Second look successes | Changed action histories |
|---|---:|---:|---:|---:|
| Opening found | 95 | 83 | 83 | 0 |
| Known missing opening | 15 | 0 | 1 | 1 |
| Other missing opening | 2 | 0 | 0 | 1 |
| Total | 112 | 83 | 84 | 2 |

Commands first differed at tick 46 on layouts 81 and 118. Only layout 81 succeeded. On all 95 layouts where the original estimate was available, commands and physical state hashes matched exactly. An additional view at this point in the trajectory rarely helped. In particular, the reset view of layout 20 showed the lower part of the opening. This motivated a separate [test of a square fit](SQUARE.md).

The original 224 slots cost about 241.41 active seconds, including the missing attempt. The verification used 21,400 commands and 238.96 seconds. It adds no independent samples. Both runs used revision `733b2ab` with zero model calls. On the original machine, `uv run --locked python -m report.opening` checks the snapshot, continuation and verification journals.

## Reproduce the comparison

The [design](../../../benchmarks/peg_reobserve.json) records both policy hashes. The [runner](../../../benchmarks/peg_reobserve.py) reconstructs the baseline, checks that only transport changed and measures each initial target from the public observation. The [sensor helper](../../../src/evaluator/vision/peg.py) uses the same depth and edge checks at both times. It receives no task seed, object state or scoring data. The earlier prompt templates stay unchanged.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m benchmarks.peg_reobserve --output runs/peg-reobserve \
  --reference experiments/results/peg-reobserve.json
uv run --locked python -m benchmarks.peg_reobserve --output runs/peg-reobserve --resume
uv run --locked python -m benchmarks.peg_reobserve --export runs/peg-retry.py
```

The export works without simulation. The first run requires the normal isolated evaluator and uses no API key. The resume command checks a completed run or continues any untouched work. The [interrupted-panel rules](EDITS.md#reproduction) apply. The branch labeled `retry` retries a camera measurement inside one policy call. Each assigned episode executes at most once.
