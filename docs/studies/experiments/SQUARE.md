# Estimating a partially hidden square opening

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

The same controller solved **93 of 112 development layouts with the new estimate**, compared with **83 of 112** using the original measurement. The change recovered ten insertions and lost none. We designed the change after seeing these layouts. The result describes this one controller on reused data.

## Why try another measurement?

The [second look after pickup](REOBSERVATION.md) recovered only one observed success. At reset on layout 20, foreground depth samples from the robot cover the upper edge of the opening. The narrower visible band includes a lower edge and spans most of the opening's width. A square with a known size can sometimes be located from that evidence alone.

All 17 development layouts without a reset target have at most one sample supporting the upper edge at the center suggested by the visible points. We inspected those counts, the depth image on layout 20 and the incomplete results of [the earlier comparison](../../../studies/experiments/results/peg-reobserve-observed.json) before specifying this experiment. We have already used the layouts. This is a human-designed engineering check.

## Design before rollout

- Keep the same original clearance controller from seed 804. Change only `perceive`. If the four-edge check at reset fails, try one square fit on that same frame. Use the existing estimate of fixture pose, half the measured peg thickness and the public task clearance of 3 mm per side. Keep the original grasp, wrist refit and motion commands. Do not combine this with the extra reading after pickup.
- Infer height from the visible transition between the face and the inside of the opening at its lower edge. Use horizontal evidence to estimate the lateral center. Require a sufficiently wide and supported opening, compatible dimensions and a lower edge with evidence on both sides of the depth transition. Abstain on ambiguous fits. Freeze the estimator and both controller hashes before measuring native success.
- Check the geometry separately by hiding the upper part of synthetic openings with known centers. Use these synthetic cases to catch signs, scaling and acceptance of invalid inputs. Use only public inputs to the estimated policy. No solver receives the scene ID or the true center in simulation.
- Run the two programs once each on the same 112 development layouts as the earlier comparison. Charge 224 simulator episodes and zero API calls. Keep the original 100-command horizon and the original [interruption rules](EDITS.md#reproduction).
- Compare native success on all 112 layouts, report wins and losses and separately describe the 17 missing targets. For all 95 initial targets require identical commands and physical states. Check layout 20 whether or not it succeeds. Report how many targets are inferred and how many lead to insertion. A new measurement and a successful insertion are different outcomes.

The earlier studies stay frozen. These results cannot establish autonomous discovery or performance on new scenes.

## Frozen estimator

The [implementation](../../../src/evaluator/vision/peg.py) projects the same depth rays onto the estimated face as the existing four-edge test. Write `s` for the peg half thickness plus 3 mm. At least 32 rays must pass through the face. Their horizontal span must lie between `2s − 7 mm` and `2s` and their visible height between 6 mm and `2s`.

1. Find samples on the lower lip within 6 mm below the lowest passing ray. Exclude 3 mm at each lateral extreme. Require three lip points spanning at least `s`. Estimate the bottom halfway between the highest supporting sample and the lowest passing ray. Raise it by `s` to obtain the center height.
2. The leftmost and rightmost passing rays bound the lateral center. If they have coordinates `a` and `b`, the center belongs to `[b − s, a + s]`. Tighten this interval with samples on the side walls. Require three samples along at least one vertical edge. Reject an empty interval or one wider than 4 mm. Use its midpoint.
3. Reject the fit if a passing ray is above the inferred opening or if the front surface contradicts the inferred interior. Keep the missing target on rejection.

The [tests](../../../tests/test_peg_square.py) use a synthetic calibrated depth camera with a 3 mm sampling interval at the face. They cover three radii, three center positions and two fractions of visible height. All 18 centers were within 1.51 mm per coordinate, half a pixel plus rounding tolerance. The four-edge check abstained in all 18 cases. Additional tests remove side evidence, hide the lip, inject contradictory returns and vary the assumed dimensions. These idealized tests do not reproduce the errors of fitting a real face.

## Matched results

The [paired records](../../../studies/experiments/results/peg-square.json) contain the source hashes, matched reset fingerprints, native outcomes and digests of the full command and state sequences. All 112 baseline trajectories matched the original controller in the [previous verification](../../../studies/experiments/results/peg-reobserve.json).

| Target available to the modified controller | Layouts | Original successes | Modified successes | Changed action histories |
|---|---:|---:|---:|---:|
| Initial four-edge estimate | 95 | 83 | 83 | 0 |
| New lower-edge estimate | 12 | 0 | 10 | 12 |
| No confident estimate | 5 | 0 | 0 | 0 |
| Total | 112 | 83 | 93 | 12 |

Native success rose from **74.11% to 83.04%**, a gain of **8.93 percentage points**. Layouts 20, 29, 31, 66, 81, 92, 93, 95, 103 and 117 changed from failure to success. Every changed command sequence first diverged at tick 46, the first transport command. The other 100 pairs had identical commands and physical state hashes. The earlier post-pickup observation and this alternative were tested separately against the same original program.

The [milestone table](../../../studies/experiments/results/peg-square-events.csv) distinguishes the 19 remaining failures. All reached a lift. Five had no target. Six had a target but missed entry, including both new estimates on layouts 70 and 118. Eight entered the opening without completing insertion. These categories describe how far the controller got. They cannot establish why a motion failed. Milestones use one-based command counts. Blank cells mean the event never occurred.

We recorded the design in `3cc7002` and froze the estimator, programs and tests in `3b3b828`. Revision `e7cba40` added timing checkpoints and planned pauses before the first rollout. The matched run stopped after 112 episodes, confirmed that resuming at the same limit consumed no episodes, then finished all 224 assignments. It took 242.18 active seconds, 21,346 commands and no model calls. Each program retained the 100-command horizon. No additional image capture or robot motion was required for the estimate.

## Check the measurements offline

The [camera archive](../../../studies/experiments/results/peg-occlusions.npz) contains the robot's public base-camera observations at reset for the 17 previously unresolved layouts. The five numeric arrays are layout IDs, RGB, optical depth in meters, camera intrinsics and the calibrated world-to-camera transform. The IDs index the measurements for analysis. The estimator receives only camera data.

```bash
uv run --locked python -m report.occlusions
```

The [diagnostic script](../../../studies/report/occlusions.py) reconstructs the peg, fits the face and reruns the original measurement and the new estimator. For each layout it prints the number of rays through the opening, the support for the upper edge at the original provisional center and the new lateral coordinate and height in millimeters. The estimator returned 12 centers. It abstained on 37, 75, 80, 88 and 111. Layout 111 had only six rays through the opening. Layout 88 lacked over 10 mm of the expected horizontal span.

On layout 20, 133 rays passed through the fixture, but none supported the upper lip at the provisional center. The new estimate put the center 34.47 mm along the horizontal face axis and 136.37 mm above the table. These are measurements from a calibrated image. No true target coordinates enter the fit.

Watch the [original controller](results/peg-square-original-20.mp4) and the [lower-edge estimate](results/peg-square-retry-20.mp4) on layout 20. Both grasped the peg on command 30 and lifted it on command 37. The original controller ran out of time. With the new estimate the peg entered on command 87 and reached native success on command 94. These milestone times come from the evaluator after execution and stay outside the controller.

## Reproduce the comparison

The [design](../../../benchmarks/peg_square.json) records both controller hashes. The runner uses `retry` for the modified program in each comparison. Here it estimates the opening on the original frame and leaves transport unchanged. Use separate output paths for the two comparisons.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m benchmarks.peg_reobserve --square --output runs/peg-square --stop-after 112
uv run --locked python -m benchmarks.peg_reobserve --square --output runs/peg-square --resume \
  --reference experiments/results/peg-square.json
uv run --locked python -m benchmarks.peg_reobserve --square --export runs/peg-square.py
```

The first command pauses after the original controller. The second completes the remaining 112 episodes. The final command exports the modified controller without running the simulator. The episode limit is absolute. A later stop inside the second controller would therefore use a value between 113 and 223.

After reproducing the run, these commands verify the archived input arrays against the local camera journal, regenerate the milestone table and render both trajectories on layout 20. The replay checks every recorded physical state, the action sequence and the terminal outcome.

```bash
uv run --locked python -m report.occlusions --from-run runs/peg-square
uv run --locked python -m report.opening --events runs/peg-square-events.csv
cmp experiments/results/peg-square-events.csv runs/peg-square-events.csv
uv run --locked python -m report.opening --videos runs/peg-square-videos
```
