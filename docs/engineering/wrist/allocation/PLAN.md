# Does the founder rule work in new searches?

**Separate assessment of an earlier rule, 16 December 2026 UTC.** This note follows the registration of the [camera feedback pilot](../PROTOCOL.md) in `b86e6c5`. Generation has started. We have checked collection progress and provider usage. We have not examined the new proposals, observations or scores. Validation and assessment have not begun. The [original rule](../../../studies/report/branch/README.md) was set before the previous transfer panel. Its earlier [peg advantage](../../../studies/report/branch/RESULTS.md) came from two searches. This is a new application to peg with a single validation panel.

## Choices

Use the original rule unchanged. Read only the first three search slots of each of the 40 matched repetitions. Count the number of the eight starts on which the public observer reported reaching placement. An unavailable or failed founder supplies no count. Choose the editing continuation if one founder reaches placement on at least two starts. Otherwise choose the independent sampler E. Two different founders arriving once each are insufficient.

* **Replication.** Choose B versus E using the three B counts.
* **Extension.** Choose W versus E using the three W counts.

Verify identical initial requests and generated programs. Preserve actual differences in execution. Repeat the calculations with E observations as a sensitivity. Also omit repetitions where the two views differ in status, search wins or arrival count. Do not select among these views using validation or assessment. Write both sets of choices and commit them after the search seal and before validation.

Every decision takes one complete existing continuation, including its original recovery attempts, validation rule and selected program. No additional generation or simulation is allowed. No later slot, validation or assessment evidence may be consulted to choose a continuation. The analysis changes no proposals or scores in the pilot.

## Comparison

For each question, estimate the difference between the rule and a uniform assignment of the same number of editing continuations among 40 matched searches. Preserve each pair's 45 assessment starts. If `m` searches receive edits, the random reference uses weight `m/40` on each editing continuation and the rest on E. Report the rule's success rate, the random reference, always editing and always sampling fresh. Show the difference in percentage points. Account for attributed tokens and search attempts as in the earlier study.

Use the [original integer algorithm](../../../../studies/report/branch_eval.py) to count all assignments of that size, including ties. These fractions describe the realized continuations conditional on their mix. They are descriptive. They cannot establish performance under another provider, search panel or budget. Check dependence on individual repetitions by leaving one out and recomputing both rates and the mix. Assign zero to a lost outcome as in the pilot and bound the advantage by allowing any interrupted assessment to be either outcome. The primary feedback comparison in the pilot remains W minus B over all 40 searches.
