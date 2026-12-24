# Which generated changes repair a failing program?

**Exploratory follow-up · `peg-phase-subsets-v1`.** We wrote this plan after reading the challenge results of the [matched experiment](../PROTOCOL.md), while its assessment was in progress and before inspecting its assessment results. It changes no primary analysis, allocations or deployments there. Recombination uses additional simulator work in a separate budget. There are no additional model calls or human edits to robot code.

## Why test smaller edits?

In the challenge screen 29 context revisions reduced faults. Twenty of these changed the syntax of every control function. A new program can avoid an exception by changing an earlier decision, stopping before the problematic state or losing a useful behavior. Even seeing the same exception disappear on a new start would leave the role of the function that raised it unclear.

We will ask three questions.

1. Does replacing just the function that reported the exception reduce faults? Do edits to the other functions suffice while leaving this function unchanged?
2. Can a search over **all combinations of the model's changes** achieve at least as many insertions and at most as many faults as the complete revision using fewer changed functions on the same challenges?
3. On a new unfiltered panel, how often does this search improve native insertion, avoid faults or lose abilities relative to the original deployment rule?

The first two questions concern the eight original diagnostic starts. The third concerns a separate set of layouts. The unit is the same parent with one independently generated revision per feedback condition. This measures the potential of recombining those exact functions. A separately prompted one-function edit could behave differently.

## What is allowed to change?

Use all 48 original parents and all 144 revision slots in the order locked in [pairs.json](../../../../engineering/recovery/pairs.json). Use only their programs, challenge outcomes and original gate decisions. No original assessment outcome, intermediate state, privileged milestone, manual guard or donor from another request may influence this experiment. Use the same robot driver, sandbox, 100-command horizon and reset matching as the original. The offending function is the top-level declaration containing the one reported parent exception location on the diagnostic panel. The causal error may be elsewhere.

Use the validator's syntax hashes to identify the changed functions. Assign bits 1, 2, 4 and 8 to `perceive`, `grasp`, `transport` and `place` respectively. Enumerate every submask of the changed functions. Mask zero is the original. The complete mask is the exact accepted revision. Reuse their original challenge measurements. Keep an unavailable slot in the comparison by falling back to its parent.

For a proper nonempty subset, splice those entire function definitions from the accepted revision into the original, in place. Preserve all bytes outside the selected definitions. Run the existing resource-limited validator on the assembled code. Require every function's syntax hash to match its specified donor. Reject invalid assemblies without trying to fix them. A mismatch in shared memory keys can make a syntactically valid combination unusable. Count runtime faults and keep the result. Never execute a generated program outside the evaluator.

## Screening and choices

Use only the original eight challenge starts per parent and the stored public reset observations. For each accepted revision with `k` syntactically changed functions, charge `8 × (2^k − 2)` additional trial positions. There are 494, 430 and 506 proper nonempty combinations for masked, usual and context respectively, totaling 11,440 positions. Test all valid combinations and report all gaps. Within each parent use the pre-existing prompt order and then increasing mask order. Count repeated assemblies in separate proposal slots.

Use the original [gate](../../../../engineering/recovery/feedback.py) throughout. Require eight completed observations, strictly fewer controller faults and preservation of each individual original insertion. Keep the parent if no eligible change qualifies. Compare these four rules per revision.

| Rule | Candidate changes |
|---|---|
| Full | Only the full revision, exactly as decided in [deployment.json](../../../../engineering/recovery/deployment.json) |
| Site | Only the reporting function, if changed |
| Other | All changes outside the reporting function together, if any |
| Subset | Every nonempty submask including the full revision |

For Subset, among candidates passing the gate prefer more insertions, then fewer controller faults, then fewer changed functions, then the lower mask value. This choice uses only task outcomes and function identities. Compare the selected mask to the full change. Separately count any smaller passing alternative matching or exceeding the full revision on both outcomes, whether chosen or not. For full adoptions tabulate Site alone, Other alone, both and neither passing. Distinguish an unchanged reporting function and unavailable trials. Report how often any passing subset omits the reporting function. Passing a gate is a panel-specific property.

## Fresh comparison

Fix all choices in Git before resetting any new scene. Draw 64 unfiltered unique seeds from Python `random.Random(2026121808).randrange(1_000_000, 2**31)`, skipping earlier exclusions and the complete 256-seed reserve of the original experiment. Keep the draw order. Check physical layout hashes against prior studies, all measured survey and original assessment layouts, and one another. A collision invalidates the comparison. Never replace a start. Only fingerprints may be read from the original assessment for this check.

Evaluate the parent and all four deployments per condition on identical starts. This gives 13 assignments per parent and 39,936 assigned positions in total. Execute each distinct byte-identical policy once per parent and scene. Share an execution across assignments that refer to the same policy. Construct the list with parent first, then masked, usual and context, each in Full, Site, Other and Subset order. Retain the first occurrence of each source digest. Shuffle each parent's list with one continuing Python `random.Random(2026121809)` stream in pair order. Preserve all planned positions, interrupted attempts and actual resource costs. Use the existing journal and eight-worker scheduler. Never retry a reserved attempt.

Seal and audit the new journal before comparing any new outcomes. Report insertions and faults per 3,072 assignments per rule and condition, paired gains and losses versus Full and versus the parent, and distinct programs helped or hurt. Separate original faults converted to wins from completed misses. Show grasp and lift outcomes, including the loss of previously attained milestones. Count no change separately at the source, outcome and motion levels. Summarize across parents, and separately for the policies where Subset and Full chose different sources. Include descriptive uncertainty for Subset minus Full with resampling of paired parents and of the common layouts. Suppress degenerate intervals. No new significance tests or stopping rules.

Use a separate signed-off input manifest, store both ordered journals and publish all decisions and trial outcomes. Verify the choices, sources and tables from the journals without provider access. A repeat uses the same reset and isolated evaluator with four workers, one execution per distinct stage, source digest and scene. Retain original measurements in the event of disagreement.

## What this can establish

The site and complement interventions can reveal that a code change is sufficient for the observed screen even if another change also works. A combination can fail from mismatched phase interfaces, and a repair can prevent the reporting function from running. Avoid claims that a line is the root cause or that a motion is preserved merely because the error vanished. There is substantial selection on a small challenge panel. Full uses less simulator work. Even the fresh comparison reuses the same generated programs and cannot estimate variation from new LLM requests.
