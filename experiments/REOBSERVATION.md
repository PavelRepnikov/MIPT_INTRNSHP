# Measuring the opening again after pickup

## Development finding and prediction

On the second [numerical study](EXPLORATION.md) scoring panel, no selected program inserted the peg on layout 20. Sixteen distinct selected programs all grasped and lifted it. The reset RGB-D estimate returned a peg and a fixture face but no opening center. Without a target, the controller has no pre-placement waypoint. We inspected the public reset observations from the three local grids and four numerical experiments, including their common layouts. We saw 15 missing opening estimates among 88 distinct layouts. All 15 had usable peg and fixture face estimates.

The hypothesis is that some of those views improve when the robot has moved from its initial pose. A second observation might recover a missing target. The robot might still occlude the fixture, and a new fit could be inaccurate. Estimating a target is only an intermediate step toward insertion.

## Fixed comparison before any new trials

1. Use the already [published example](../README.md#try-a-selected-peg-controller), forward start, clearance seed 804, proposal 3. Its grip is at 55% of the estimated peg half length behind center and its axial shortfall is zero. Keep the unmodified program as the baseline. This choice predates the second numerical study.
2. Change only the transport function. On the first transport tick, if the original target is missing and a face and peg size are available, attempt one new opening measurement from the current public base-camera depth frame. Reuse the reset estimate of the fixed face, the original peg dimensions and the existing four-edge support checks. Preserve the missing value if the fit fails. No extra movement, camera, time step or change to the original search records.
3. Score both frozen programs once each on the same 112 development layouts. Use 0–3, 16–59 and 64–127. Exclude 4–15 and 60–63 for the proposed collection and branch scoring panels. This costs 224 local simulator episodes with the normal 100-command horizon and zero model requests. Include the 88 layouts inspected above and 24 layouts used in earlier ablations. None is a final test layout.
4. Compare native success across all matched layouts. Report gains, losses and the number of changed command histories. Separately report results for the 15 previously observed missing targets, other missing targets and layouts with an initial target. Check that the latter retain identical commands and physical state hashes. Keep failures even when there is no change. Inspect whether scene 20 is recovered. An interrupted attempt stays charged.
5. Freeze both program hashes and the code before simulation. Do not select variants by the new results. This is a human-proposed, post-hoc repair on reused development data. It cannot provide an independent generalization estimate or change the earlier comparisons.

The 15 inspected layouts with missing opening estimates were 20, 29, 31, 37, 66, 70, 75, 80, 81, 88, 92, 93, 95, 103 and 111.

## Interruption and treatment

The [first attempt](results/peg-reobserve-interruption.json) stopped with exit code 143 during the second controller on layout 92. The cause is unknown. The journal contains 112 baseline and 76 modified episodes. We saw partial results including the baseline total and a new success on layout 81. We copied the 188 records and the attempt marker before resuming.

We will charge the missing assignment and run only the 35 untouched slots with `--resume --keep-missing`. The primary report will bound the 112-layout contrast under both possible outcomes of layout 92. We will also verify the entire frozen design separately, checking all 223 available histories against the 224 verification episodes. The verification will neither replace the missing observation nor increase the sample size. We will count its compute separately. The interrupted run's timing estimate uses the checkpoint, the time from the checkpoint to the attempt marker, and the continuation.

## Reproduce the comparison

The [design](../benchmarks/peg_reobserve.json) records both policy hashes. The [runner](../benchmarks/peg_reobserve.py) reconstructs the baseline, checks that only transport changed and measures each initial target from the public observation. The [sensor helper](../evaluator/vision/peg.py) uses the same depth and edge checks at both times. It receives no task seed, object state or scoring data. The earlier prompt templates stay unchanged.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m benchmarks.peg_reobserve --output runs/peg-reobserve
uv run --locked python -m benchmarks.peg_reobserve --output runs/peg-reobserve --resume
uv run --locked python -m benchmarks.peg_reobserve --export runs/peg-retry.py
```

The export works without simulation. The first run requires the normal isolated evaluator and uses no API key. The resume command checks a completed run or continues any untouched work. The [interrupted-panel rules](EDITS.md#reproduction) apply. The branch labeled `retry` retries a camera measurement inside one policy call. Each assigned episode executes at most once.
