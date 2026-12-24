# Reconstruct the camera reading, then rerun the programs

**Verification extension, 16 December 2026 UTC.** Specified during generation before viewing the new programs or scores. These checks are independent of selection. They have no model requests, new prompts, replacement trials or new credit. Execute them after the pilot and removal diagnostics have finished.

## Check the signal

Use the [registered replay](../../../../engineering/wrist/recheck.py) on every completed search episode. Reproduce the original reset and actions. Verify the physical state at each tick. Compute the camera and rigid estimates on the frame just before the first placement command, this time using the entire sequence of phase labels to locate that frame. Compare the resulting public reading with both the original decision and its trial. Match missing reasons exactly. Report the number of episodes, actions and matching measurements, and disclose any discrepancy.

Only in this offline check, read the evaluator's actual peg tip in the opening frame. Compute the Euclidean prediction error in Y and Z, in millimeters, for each estimator on the same measurable trials. A third prediction adds the coordinate-wise median camera discrepancy on other measurable starts of the same search slot to the rigid prediction. Require at least one other reading. Report the median errors on the common subset, the fraction improved, and coverage. Repeat with weight one per distinct source and scene using the first occurrence in the registered order. Report the subset of anchor readings included in the extra paragraphs separately, counting a given anchor only once per job. A pooled calibration check on repeated, selected parents cannot measure new-task generalization.

## Check the code

For each distinct (stage, source, layout) with a completed record, execute the original isolated program once more. Keep the approved inputs, reset frame, phase observer and time limits. Compare against **every** corresponding original using the [existing fingerprint](../../../../studies/report/replay.py). It excludes wall times and raw reset rounding. The normalized input, issued actions, physics state sequence, diagnostics and native outcome are included. Count exact matches, differences that satisfy the earlier [prefix rule](../../../../src/collection/amendment.py) for resource limits, unexplained differences and changes in success. Include missing attempts in the accounting. Never rerun a discrepant episode to seek agreement.

Preserve each new execution. Where it has an identical fingerprint to its first original, retain only the varying time and capture fields along with a digest of the complete record. Check that the reconstituted record hashes to that digest. In other cases keep the full record. Report the replay workload separately. The cap is 9,600 action replays and 19,800 policy evaluations before deduplication, excluding illustrative videos. No diagnosis or rerun feeds back into the pilot.
