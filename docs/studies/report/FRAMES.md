# Which selected programs could fail before moving?

**Exploratory diagnostic, 15 December 2026 UTC.** Test collection was launched after [selection](../../../studies/study/selection.json) at `b15aa01`. No test outcomes have been examined. The [first-command check](../../../studies/report/frame_check.py) at `0ba1a15` uses archived observations from development. We designed it after observing search errors. Its predictions and the following comparison are being recorded during the test run. This analysis uses only existing assignments, carries no decision threshold, cannot change a choice or score and is outside the [registered estimates](../../PROTOCOL.md#step-11-analysis-and-report).

## Evidence available before looking at test results

[Methods and reproduction](REPRODUCTION.md#can-two-development-frames-warn-about-an-execution-failure) · [Raw commands](../../../studies/report/results/frames/commands.json) · [Per-source comparisons](../../../studies/report/results/frames/comparisons.csv) · [Summary](../../../studies/report/results/frames/summary.csv)

On search, 175 of 666 distinct executable kit programs had at least one error before a first accepted action. Checking the first command on two development observations with fitted targets warned on just two of those programs. Replacing the second frame with one missing a target warned on all 175, with the same exception class and line in each case. Among the 175 were 25 programs with 29 native wins. The warning can justify asking for a repair. Treating every warning as a veto risks losing useful behavior.

## Frozen predictions and comparison

Join the archived command results to all 325 selected job identifiers by task and exact source hash. At each reset a warning means no valid first command was returned. Use both rules from the original check. The first uses scenes 0 and 1. The second uses scene 0 and the first missing target (4 on peg and 5 on kits). For ToolHang use only the first rule. A single warning in a pair flags the program.

* For each task and rule, count selected sources with a runtime error before the first accepted action on **any** of their 100 test layouts. Count how many of these sources were flagged and how many flagged sources have no such error. Check how often the same error class and line appear in the warning and a first-command failure.
* Count later errors and interrupted assignments separately. A device interruption is never a detected program error. Show observed native successes put at risk by discarding a flagged source. No source is actually discarded and no score is recomputed.
* Report one row per selected job. For a distinct-source view use the first test job in registered order for each task and program hash. Keep the assigned view as well. Reused code, common founders and shared layouts make the rows dependent. No null test or interpretation as independent replications is planned.

The target is detection of future faults on these programs. An improvement in native success from feedback would require a new intervention study with new searches and held-out layouts.
