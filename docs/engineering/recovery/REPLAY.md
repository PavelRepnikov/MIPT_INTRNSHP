# Independent execution check

This operating plan supplements the [registered repeat](PROTOCOL.md) and the [supplementary measurements](DIAGNOSTICS.md). It was recorded during parent collection before any live revision requests. Verification has its own cost. It never changes eligibility, the adopted revisions or the reported primary endpoint.

## Inputs

* Finish the assessment, commit its receipt and audit the ordered journals. Pack the four stages and commit the exact archive parts, indexes and replay implementation.
* Clone that committed state into a fresh directory without a provider key. Install the locked environment again, using the local dependency cache. Restore the original public reset buffers, requests, programs, executions and dispatch records from the archives. Check the original journal in the new checkout.
* Use the same computer, GPU, evaluator limits and renderer. Run **four** independent worker processes in the fresh checkout. Collection uses eight. This check can detect dependence on process state or scheduling. It cannot establish portability across machines.

## Repeated cases

Run assessment first, then revisions and initial drafts. Start a new process pool for each stage. Execute one instance of each distinct (stage, source byte digest, scene) tuple. Compare against all corresponding original executions. Include rejected but runnable proposals. A deployment that falls back to the original reuses that original's repeated vector. Preserve unavailable and lost positions.

Use read-only resets. The replay must match the initial physical layout, state and delivered camera observation. A recapture may differ by at most eight unit changes in RGB channels. If it is within tolerance, the candidate receives the exact stored frame. Challenge runs include the original observer. Assessment uses the assessment evaluator. Each candidate executes inside the original sandbox. Record a reservation before executing. A worker interruption leaves a gap. Never reissue a reserved case.

## Agreement

The exact fingerprint includes actions, state hashes, outcome, milestones, public inputs at reset and the diagnostic record. Clocks and graphics rounding metadata are stored separately. A difference may meet the earlier [resource interruption criterion](../../../src/collection/amendment.py) only if the physical prefix matches. Record other discrepancies as unexplained. Store complete differing records. Reconstruct and hash every repeat, including records that differ only in timing or capture metadata.

Independently count changes in native success, actions, states, milestones, reset observations and outcome. Check whether repeating the challenge trials would change any gate. Recompute the assessment effects using repeated outcomes and the **original** deployment choices. Keep both analyses available even if they agree.

See [replay.py](../../../engineering/recovery/replay.py) for the execution and comparison logic and [rawcheck.py](../../../engineering/recovery/rawcheck.py) for an independent reader of the original journal. Neither command makes model requests.
