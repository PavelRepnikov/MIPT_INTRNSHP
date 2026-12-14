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
