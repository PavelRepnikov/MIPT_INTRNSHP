# Which observations and decisions reproduce?

**Verification specified during generation before opening any results.** Apply these checks after the [registered assessment](PROTOCOL.md) has been sealed and audited. They are outside the discovery budget, make no model requests, and never replace a trial or change a winner. Preserve all discrepancies.

## Reconstruct the public signal

For every completed search episode, feed the recorded actions to the original simulator. Verify the reset and states and recover the sensor reading just before the first placement command. Use the existing [independent reconstruction](../../../engineering/wrist/recheck.py) to locate the command from phase labels. Check agreement with every original public reading and missing reason. Report the total for all search episodes and the subset of anchor episodes shown in a placement edit.

For calibration only, the offline evaluator can compare these predictions with the true tip in the socket frame. As in the [pilot](../wrist/replication/PLAN.md), compare three predictions on the same starts. Use the rigid estimate, the measured wrist estimate and the rigid estimate plus the median discrepancy on the other measurable starts of the same search slot. Require at least one such other start. Give medians of the transverse errors and counts for the common subset. This calibration check cannot prove the effect of showing feedback to a coding agent.

## Rerun generated programs

For each distinct stage, program and layout with a completed episode, run the exact original bytes once in the isolated evaluator. Compare this execution with **every** corresponding original, retaining repetitions in the table. Include policy faults and timeouts. Omit empty and interrupted positions from replay only. Record the count of distinct reruns separately. Cache each attempt outside the original journal and keep an unfinished reservation as missing on recovery.

Use the existing [fingerprint](../../../studies/report/replay.py) and [comparison](../../../studies/report/repeatability.py). Record the same behavior as exact, a verified timing-censored difference as runtime, any other discrepancy as unexplained, and an unavailable rerun as missing. Check native status changes separately in each direction and stage. The [packed evidence](../../../engineering/wrist/reproduce.py) keeps a reversible difference when possible and a full record otherwise.

## Inspect the motions

Follow the [registered example rule](PROTOCOL.md#calculation-and-illustration-details). A completed non-success includes an executed policy fault. Skip empty and interrupted positions. Keep the two examples on different starts of the same selected program. The movie contains a reset frame and one frame after each command. Verify the trajectory during rendering and keep the exact policy as inert text. The examples illustrate behavior on particular layouts and cannot estimate success.
