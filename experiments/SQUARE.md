# Estimating a partially hidden square opening

## Why try another measurement?

The [second look after pickup](REOBSERVATION.md) recovered only one observed success. At reset on layout 20, foreground depth samples from the robot cover the upper edge of the opening. The narrower visible band includes a lower edge and spans most of the opening's width. A square with a known size can sometimes be located from that evidence alone.

All 17 development layouts without a reset target have at most one sample supporting the upper edge at the center suggested by the visible points. We inspected those counts, the depth image on layout 20 and the incomplete results of [the earlier comparison](results/peg-reobserve-observed.json) before specifying this experiment. We have already used the layouts. This is a human-designed engineering check.

## Design before rollout

- Keep the same original clearance controller from seed 804. Change only `perceive`. If the four-edge check at reset fails, try one square fit on that same frame. Use the existing estimate of fixture pose, half the measured peg thickness and the public task clearance of 3 mm per side. Keep the original grasp, wrist refit and motion commands. Do not combine this with the extra reading after pickup.
- Infer height from the visible transition between the face and the inside of the opening at its lower edge. Use horizontal evidence to estimate the lateral center. Require a sufficiently wide and supported opening, compatible dimensions and a lower edge with evidence on both sides of the depth transition. Abstain on ambiguous fits. Freeze the estimator and both controller hashes before measuring native success.
- Check the geometry separately by hiding the upper part of synthetic openings with known centers. Use these synthetic cases to catch signs, scaling and acceptance of invalid inputs. Use only public inputs to the estimated policy. No solver receives the scene ID or the true center in simulation.
- Run the two programs once each on the same 112 development layouts as the earlier comparison. Charge 224 simulator episodes and zero API calls. Keep the original 100-command horizon and the original [interruption rules](EDITS.md#reproduction).
- Compare native success on all 112 layouts, report wins and losses and separately describe the 17 missing targets. For all 95 initial targets require identical commands and physical states. Check layout 20 whether or not it succeeds. Report how many targets are inferred and how many lead to insertion. A new measurement and a successful insertion are different outcomes.

The earlier studies stay frozen. These results cannot establish autonomous discovery or performance on new scenes.

## Frozen estimator

The [implementation](../evaluator/vision/peg.py) projects the same depth rays onto the estimated face as the existing four-edge test. Write `s` for the peg half thickness plus 3 mm. At least 32 rays must pass through the face. Their horizontal span must lie between `2s − 7 mm` and `2s` and their visible height between 6 mm and `2s`.

1. Find samples on the lower lip within 6 mm below the lowest passing ray. Exclude 3 mm at each lateral extreme. Require three lip points spanning at least `s`. Estimate the bottom halfway between the highest supporting sample and the lowest passing ray. Raise it by `s` to obtain the center height.
2. The leftmost and rightmost passing rays bound the lateral center. If they have coordinates `a` and `b`, the center belongs to `[b − s, a + s]`. Tighten this interval with samples on the side walls. Require three samples along at least one vertical edge. Reject an empty interval or one wider than 4 mm. Use its midpoint.
3. Reject the fit if a passing ray is above the inferred opening or if the front surface contradicts the inferred interior. Keep the missing target on rejection.

The [tests](../tests/test_peg_square.py) use a synthetic calibrated depth camera with a 3 mm sampling interval at the face. They cover three radii, three center positions and two fractions of visible height. All 18 centers were within 1.51 mm per coordinate, half a pixel plus rounding tolerance. The four-edge check abstained in all 18 cases. Additional tests remove side evidence, hide the lip, inject contradictory returns and vary the assumed dimensions. These idealized tests do not reproduce the errors of fitting a real face.

## Reproduce the comparison

The [design](../benchmarks/peg_square.json) records both controller hashes. The runner uses `retry` for the modified program in each comparison. Here it estimates the opening on the original frame and leaves transport unchanged. Use separate output paths for the two comparisons.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m benchmarks.peg_reobserve --square --output runs/peg-square --stop-after 112
uv run --locked python -m benchmarks.peg_reobserve --square --output runs/peg-square --resume
uv run --locked python -m benchmarks.peg_reobserve --square --export runs/peg-square.py
```

The first command pauses after the original controller. The second completes the remaining 112 episodes. The final command exports the modified controller without running the simulator. The episode limit is absolute. A later stop inside the second controller would therefore use a value between 113 and 223.
