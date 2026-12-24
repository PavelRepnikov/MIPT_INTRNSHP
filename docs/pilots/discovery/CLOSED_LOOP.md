# Can the saved controllers produce the same motions again?

[Study design](PROTOCOL.md) · [Replay instructions](REPRODUCTION.md) · [Training feedback](results/feedback.csv)

This additional reproducibility check was designed **after the full pilot results were known**. The all-episode physics audit was already running. A replay of saved commands checks the simulator. Here a fresh isolated instance of the original DeepSeek program must choose the commands. No model requests, new scores, changes to the programs or additional candidate selection are permitted by this check.

## Which records qualify

Take the union of the following sets from the sealed pilot, with one run per distinct original record.

- All 1,024 held-out assignments for the eight primary local and archive selections. Include the two execution faults. Keep the same 128 starts for each policy.
- Every recorded native success on any task and at any stage, including the independent draws, training revisions, validation programs and secondary test selections.

There are 62 successful records. Of these 24 are in the primary panel. The union contains 1,062 cases with 605,777 original actions. Exclude the earlier engineered controller and the post-test passive stability checks. Report primary coverage and success coverage separately. Conditioning the latter set on success precludes an unbiased estimate of performance.

## What to repeat

Verify the sealed journal and the original source bytes. Create a fresh sandbox worker per episode. Preserve the simulator settings, observation interface, limits, version index and recorded start. As in the search, pair public frames at reset using the existing sparse RGB rounding allowance. From the first action onwards all observations come from the running simulator. Do not feed saved actions, stored observations from later steps, milestones or known results to the worker. Omit the separate training measurement process. It had no control path during the pilot.

Run each selected case once. Preserve all divergences, worker faults and early terminations. Never repeat a completed case to improve agreement. A system interruption before a complete episode record may be resumed. Never change a program to improve agreement.

## What counts as a match

Compare the exact actions, each physics state digest including reset, the public reset digest, layout, native outcome, terminal flags, error type, horizon and event times. Also check the policy identity, simulator settings, measured hand positions and error diagnostics. Exclude timing, the raw reset capture before pairing and the optional training observer from the equivalence test. Retain the new timing, capture information and a checksum of the new result. Store every nonmatching result in full.

Report record matches and first differences separately from agreement on success. A new termination at a different step is a discrepancy even when both runs fail. Equality refers to this pinned simulator and hardware. Repeating the controllers from saved source does not establish that new DeepSeek calls would rediscover them.
