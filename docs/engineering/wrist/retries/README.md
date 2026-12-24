# Which repair attempts were worth another slot?

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Exploratory audit after assessment.** The [previous study](../../../studies/report/REPAIRS.md) suggested switching to another proposal after two unsuccessful retries. We traced the same schedule in the [peg pilot](../PROTOCOL.md). We also checked whether the model could relate each error message to the program displayed in its request. This inspection used recorded messages and code only. It generated no proposals and substituted no outcomes.

## Time spent on incomplete code

Of 764 live requests, 87 stopped at 4,096 generated tokens. These consumed **356,352 of 1,690,954 output tokens (21.1%)**. After charging shared replies to each arm, clipping accounts for 136 of 200 invalid proposals. We checked both the provider's recorded finish reason and the token count. [Usage by operation](../../../../engineering/wrist/retries/results/usage.csv) separates actual requests and shared charges.

| Live request | Sent | Cut off | Fraction |
|---|---:|---:|---:|
| Initial program | 400 | 80 | 20.0% |
| Mutation | 319 | 0 | 0% |
| Repair | 45 | 7 | 15.6% |

All seven clipped repair replies came from repetition 38. B and W had no eligible founder. After the same first three cutoffs E received seven fresh requests, and its ninth slot produced five assessment wins. That contrast shows what happened in one matched group. It cannot determine what a different fourth prompt in B or W would have produced.

## Consecutive repairs

B and W together spent 88 of 560 post-founder slots on repairs. Depth starts at one for the first retry of an invalid, duplicate or failed proposal. Each retry uses the previous attempt as its scheduling parent. The source the model is allowed to edit can be older.

| Depth | Charged slots | Live requests | Output tokens from live requests | Eligible proposals | Slots with an eligible alternative |
|---|---:|---:|---:|---:|---:|
| First | 42 | 22 | 38,066 | 28 | 38 |
| Second | 14 | 7 | 15,133 | 6 | 12 |
| Third through seventh | 32 | 16 | 46,293 | 0 | 22 |

An eligible alternative means at least one earlier program passed evaluation. It might still be ineffective. Four first retries belonged to the code ancestry of a final selection. None of those selections won any of the 45 assessment layouts. No repair appeared on the proposal path to a search win. See [attempts](../../../../engineering/wrist/retries/results/attempts.csv), [counts by depth](../../../../engineering/wrist/retries/results/depths.csv) and [selected code paths](../../../../engineering/wrist/detail/results/paths.csv).

The 32 late attempts came from just four matched groups (29, 36, 37 and 38). Both editing methods used all seven slots on one repair chain in 29, 37 and 38. These searches contribute paired observations. The same bad founder can affect both arms. Later attempts occur only after repeated failures, leaving fewer opportunities for descendants to win. In the earlier study a third retry did solve one kit start.

## Can the model find the failing statement?

The [request builder](../../../../src/search/engine.py) preserves the original reference source when a generated edit fails. The next request includes that source and a short description of the most recently rejected edit. For a runtime fault, that description includes an exception type and the generated program's line number. The displayed source and the failed source may have different line numbers.

Of **13** live requests to repair an execution failure, the displayed parent contained the same stripped statement at that line in **two**. In five requests the failed statement did not occur verbatim anywhere in the user prompt. All 13 also incurred a shared charge. Within each failed program all eight trials reported the same exception type and line. The error location was present in the request in every case. A different line alone does not establish that the model misunderstood it.

* In repetition 29, slot 5 failed in `robot.move` on line 94 with `ValueError`. The next prompt displayed slot 3, where line 94 returned an action. Slot 5 built a frame with columns Z, Y, X. Its determinant was −1. Flipping two columns preserved that sign. The [orientation helper](../../../../src/evaluator/robot.py) rejects such a frame.
* In repetition 37, slot 10 assigned `a` inside the early transport branch and returned `clean(a)` outside that branch. Python starts a new local scope on every callback. The later branch had no value for `a`. The same `UnboundLocalError` had appeared in slot 3. Slot 7 was a duplicate and never ran.

## A prototype for the next comparison

The [offline prototype](../../../../engineering/wrist/retries.py) labels the failed slot and the reference slot separately. It quotes at most 180 characters of the failing source line as data and retains the original final instruction. It reads no exception text or private state. The [26 recorded cases including reuse](../../../../engineering/wrist/retries/results/faults.csv) all fit the original 65,536-byte request limit. The largest proposed request used 25,383 bytes. No model received this change.

A future experiment could first compare the old scheduler to one that leaves a repair chain after two failed retries. When an earlier eligible program exists, return to a different candidate if one is available. If there is no eligible candidate, ask for a fresh program. Keep ten proposal slots. Test the line hint separately to isolate its contribution. Track lost recoveries, valid programs, independent wins and final scores on new starts. The pilot cannot estimate gains from these alternatives.

## Reproduce

After [restoring the sealed evidence](../REPRODUCTION.md#restore-and-audit-every-recorded-decision), run the check at the repository root.

```bash
uv run --locked --offline python -m wrist.retries
```

This reuses the [original retry tracer](../../../../studies/report/repair_chains.py), compares the complete program hashes to the selection records, reads recorded finish reasons and requests, and requires exact table agreement. The portable release check verifies the retry schedule, token counts, source lines and size changes without the journal.
