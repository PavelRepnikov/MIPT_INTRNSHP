# Is one correction per program enough?

**Post hoc diagnostic and feedback prototype, 16 December 2026 UTC.** We designed this check after the [wrist audit](../PEG_RESULTS.md) and the [whole-archive intervention](../uptake/README.md). These showed smaller errors with a new image and dependence on that estimate in four phase-only searches. The same observations are compatible with a constant error in the original grasp estimate. Could a single adjustment learned from the other starts give the same accuracy? This plan uses the existing 384 search observations only. It adds no robot executions or model requests.

## Compare three predictions

Keep all 48 peg parents in the phase-only searches with a placement mutation. A parent's eight search layouts remain in their original order, across all 110 mutation decisions. Use the existing snapshot immediately before the first executed placement command. The primary comparison includes every case with both measured estimates and at least one other measurable start for the same parent. Never borrow starts from another parent. Count all reasons for missing measurements.

1. **Rigid.** Predict the signed peg-tip position in the measured opening's lateral and vertical axes from the grip and forward kinematics.
2. **Constant.** For the same program, exclude the current layout. Take the coordinate-wise median of wrist minus rigid on all its other measured search layouts. Add that fixed adjustment to the current rigid estimate. The calibration sees no physical reference or outcome.
3. **Wrist.** Predict the same quantities from the current image using the [existing fit](../../../../studies/report/peg_signal.py).

Only after computing the three predictions, evaluate the Euclidean error against the evaluator's recorded true offset. Report median error and counts within 3 mm, the descriptive scale from the earlier audit. Compare wrist with constant within observations by the signs and median of the change in error. Repeat by layout, and by averaging differences first within each parent, then within a search, weighting each parent equally. Include the number of searches in which neither method can be compared. As a sensitivity, require at least three other measured layouts. These reused search starts are dependent and already informed our question. We predict a smaller median error for a new image. A position error does not measure native success.

## Prototype the proposed feedback

Create one concise piece of additional text per parent using only the two public estimates, the tick and an explicit missing reason. Show the signs, axes and units of wrist minus rigid at entry in the order of the eight previous trials. Never pass the evaluator reference, a private label, absolute coordinates, scene identifiers, timings, suggested actions or later results to this component. Use a typed interface with strict validation. Include a test that arbitrarily changing the private reference cannot change the text or the three predictions.

Measure the additional serialized bytes in the original 110 placement requests under the [study byte cap](../../../../studies/study/design.py). Insert the text immediately before the final function signature instruction. Reconstruct the old request size, account for JSON escaping, and verify that the fixed parts, model and token cap are unchanged. Keep hypothetical text and size reports outside the registered journal. Do not send a request, change a prompt in the running harness, modify a controller, or use validation or test trajectories to design the feedback. Future work would compare this information with the same original prompt under a new search budget.
