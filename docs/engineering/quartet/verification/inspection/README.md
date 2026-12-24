# Which selected programs raise exceptions?

**All 63 assessment exceptions occurred on the 21 layouts where the default camera helper returned no target at reset.** Across the 96 selected branches, those layouts accounted for 2,016 attempts and zero insertions. The other 65 layouts had 30 insertions in 6,240 attempts and no exceptions. This suggests a way to challenge future programs during search. It does not show that recovering an estimate would solve insertion.

This analysis followed the additional GPU replay. We first saw the exceptions, their source lines and their distribution across layouts. We then wrote an [inspection plan](PLAN.md) before measuring the public images. The results are exploratory. We kept the original programs, selections, groups, scene lists and scores intact.

## What was available to a program?

For each of 114 starts, the [reader](../../../../../engineering/quartet/verification/reset_audit.py) verifies the archived RGB-D observation against the effective reset fingerprint in **every selected execution**. It applies the original public `vision.landmarks(obs, "peg")` helper once per start. The helper estimated a peg and socket face on all 114. Its default opening estimate was sometimes absent. We also checked whether `vision.peg_opening` returned an estimate with its existing `square=True` option. Both measurements use the same initial camera view. The reader needs no simulator state or new trajectories.

| Panel | Default target | Square estimate | Layouts | Attempts | Exceptions | Insertions |
|---|---|---|---:|---:|---:|---:|
| Search | Present | Present | 4 | 384 | 0 | 10 |
| Search | Present | Absent | 3 | 288 | 0 | 7 |
| Search | Absent | Present | 0 | 0 | 0 | 0 |
| Search | Absent | Absent | 1 | 96 | 4 | 0 |
| Validation | Present | Present | 2 | 192 | 0 | 1 |
| Validation | Present | Absent | 12 | 1,152 | 0 | 9 |
| Validation | Absent | Present | 5 | 480 | 5 | 4 |
| Validation | Absent | Absent | 1 | 96 | 6 | 0 |
| Assessment | Present | Present | 14 | 1,344 | 0 | 6 |
| Assessment | Present | Absent | 51 | 4,896 | 0 | 24 |
| Assessment | Absent | Present | 11 | 1,056 | 11 | 0 |
| Assessment | Absent | Absent | 10 | 960 | 52 | 0 |

An alternate fit produced an estimate on 11 of the 21 assessment layouts. We did not measure its accuracy or give any new estimates to the programs. Four validation insertions occurred with no default reset estimate. A missing initial estimate can therefore coexist with successful insertion. Each program can choose its own measurements and can see later frames.

## How many distinct programs were involved?

We traced each of the 96 final choices back to its exact search slot and chosen validation checkpoint. These are selected subsets of the earlier panels. Validation influenced selection, so these rows cannot estimate out-of-sample performance. Ten programs appeared twice. We checked that repeated uses agreed on outcome and any exception class and line before combining them.

| Panel | Selected positions | Insertions | Distinct program and layout pairs | Distinct insertions | Exceptions under either count |
|---|---:|---:|---:|---:|---:|
| Search | 768 | 17 | 688 | 14 | 4 |
| Validation | 1,920 | 14 | 1,720 | 9 | 11 |
| Assessment | 8,256 | 30 | 7,396 | 26 | 63 |

The 26 distinct assessment insertions came from 11 programs. One successful program selected twice accounts for the four extra successes. The 96 branches all saw the same 86 assessment layouts. Shared layouts and ancestry limit what these counts tell us about another search.

## Can validation flag later exceptions?

**One validation layout carried most of the warning.** All six programs that raised assessment exceptions also failed on validation layout `1111263600`, where neither fit returned an estimate. Each showed the same exception class and source line across both stages. Omitting that layout leaves just one of six with an earlier warning. Omitting any of the other 19 leaves all six. This calculation holds the original winners fixed. It cannot say which program a different validation panel would have selected.

| Founder set | Branch and slot | Failing operation | Errors in search / validation / assessment | Assessment insertions |
|---:|---|---|---:|---:|
| 5 | Fresh 4 | Copy target, `AttributeError` | 1 / 1 / 10 | 0 |
| 15 | Fresh 9 | Read missing `target` key | 1 / 1 / 10 | 2 |
| 25 | Fresh 1 | Read missing `target` key | 0 / 1 / 6 | 0 |
| 25 | Editing 9 | Read missing `target` key | 0 / 1 / 6 | 3 |
| 34 | Fresh 9 | Index target, `TypeError` | 1 / 1 / 10 | 0 |
| 48 | Editing 8 | Read missing `half` key | 1 / 6 / 21 | 0 |

Of the 43 assessment `KeyError` events, 22 concerned the target and 21 concerned the peg dimensions. Four programs already raised exceptions on the same search layout. On assessment, six failed together on six layouts, four on another four and just one on each of eleven more. Two affected programs still produced five insertions. Rejecting every program that ever raised an exception could discard useful code.

Applying the original validation and tie probabilities to exceptions gives a **1.066%** expected error rate under the founder rule, **1.260%** under matched random assignment and **0.630%** under fresh generation. These descriptive rates give each group equal weight. The original success comparison still treats a program exception as an unsuccessful attempt.

## What to test next

Test whether DeepSeek can repair failures from its own public traces. Draw new parents and reserve fresh search layouts covering both presence and absence of an initial target. For each eligible parent, compare two equally budgeted revisions. Give one the usual feedback and the other the same feedback plus the exception class, line and public measurement availability. Keep manual motion logic out of both prompts. Preserve the parent, count every proposal and compare both revisions with it on a separate, untouched panel sampled from the original layout distribution.

Measure insertions gained and lost as well as recurrent errors. A motionless revision could avoid every exception while solving nothing. Keep this experiment separate from the proposed writing reminder. No such revisions have been requested.

See the [layout measurements](../../../../../engineering/quartet/verification/inspection/layouts.csv), [failing expressions](../../../../../engineering/quartet/verification/inspection/exceptions.csv), [counts, omission check and weighted rates](../../../../../engineering/quartet/verification/inspection/summary.json) and [verification guide](../README.md). In the layout table `target` and `square` indicate whether each fit produced an estimate. The assessment stage is called `test` in all files.
