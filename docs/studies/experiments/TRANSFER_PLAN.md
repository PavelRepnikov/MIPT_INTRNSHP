# Do changes in the search leader carry over to other layouts?

## Scope

This is a **supplementary development check** of the programs that DeepSeek already wrote in [Step 8](MECHANISM.md). We decided on the check after seeing the results, including the three searches with a win and all 24 validation ties. We fixed the cohort, code, measurements and analysis below before collecting the new outcomes. All original Step 7 and Step 8 decisions, assignments, results and charges stand.

The [original validation rule](MECHANISM_PLAN.md) selected the earlier leader every time. We want to know whether the extra requests produced programs that solve more layouts outside search. This is a comparison of prefixes at different budgets within the observed searches. A matched comparison against spending the later calls on more founders would require a separate experiment. This check cannot decide that question, test H3 again or substitute for official evaluation.

## Cases and budget

- Use every one of the 24 searches in the original [collection](../../../studies/experiments/configs/peg-mechanism.json), in order. Fix three roles per search. **Founder** is the archive leader after all three initial replies. **Selected** is the actual program chosen by validation, in these data the leader after five replies. **Final** is the archive leader after ten replies. Use the [unchanged archive ranking](../../../src/search/population.py) including its public tie-breaks, regardless of success. Rebuild the sources from the original replies. Preserve all searches even if a single program fills all roles.
- Use the entire complement of the Step 7 and Step 8 peg layouts within development seeds 0–127. Exclude 0–15, 17, 23, 42, 43 and 60–63. This leaves **104** layouts that the independent searches and paired edits never used. They have been used in earlier engineering experiments. They are outside these programs’ development histories and provide no official test evidence.
- The [frozen schedule](../../../studies/experiments/designs/transfer.json) lists 41 distinct programs for 72 roles. Run each program once per layout and reuse each execution for all its roles. This means **4,264** charged assignments, at most 426,400 commands, **zero model calls**, no source changes, no ranking updates and no feedback to a search. The 7,488 role and layout combinations do not represent that many independent trials.
- Use the [existing panel evaluator](../../../benchmarks/fixed_panel.py), the same isolated worker, 100-command horizon and native success. Supply identical reset observations and physical states on each layout. Check for matching reset and action hashes. Record charged assignments, attempts, episode files, commands, active time and interruptions separately from search and from replays. Termination or a program error without native success earns zero.
- Keep the order and cap if the process stops. Resume with completed trials intact. An attempted execution lacking a durable result stays missing and consumes its assignment. Do not retry it for credit. Report every missing trial, the lower bound on time after an abrupt stop, and the range of possible paired differences over both outcomes for each missing trial. A missing execution shared by two compared roles must contribute the same value to both. Keep it out of estimates that require a complete pair. Do not change the panel after scoring.

## Measurements

Compare **final minus founder** in percentage points of native success, averaging the 104 layouts within each search and the 24 searches equally. Also report **final minus selected** to quantify the effect of using the last checkpoint here. Include successes, retained wins, newly solved layouts and losses for each search. Separate the number of searches with any success from the number of distinct layouts solved. Describe the frequency of unchanged leaders and the results of the three lineages that succeeded during evolution. Count lifts and entries as diagnostics only. A successful role can give multiple credits for the same trajectory, so also identify distinct executions.

If complete, use 10,000 resamples with NumPy `default_rng(20261214)` for each comparison. Draw 24 search indices with replacement, then 104 layout indices with replacement for each draw. Apply identical indices to both roles, using the same layout draw across all searches. Report the 2.5th and 97.5th percentiles over searches with the panel fixed and with both axes resampled. Check sensitivity to omitting one search or one layout at a time. These intervals describe variation in the observed development data. They are especially fragile if few searches contribute any successes.

If incomplete, report the matched counts on observed pairs and bounds on the full comparison in place of complete-panel intervals. For videos, select the first recovered and first lost layout in numerical order for each of the three successful search lineages, comparing final with founder, if such cases exist. Show both programs. Label any other examples as post hoc.

## Reproduce the schedule

No model token is needed. The [runner](../../../studies/report/transfer.py) rebuilds the requests and compares the program identities with the schedule before evaluation. The schedule and file comparison can be run without a simulator after installation.

```bash
mkdir -p runs
uv run --locked python -m report.transfer freeze runs/transfer.json
cmp experiments/designs/transfer.json runs/transfer.json
uv run --locked python -m report.transfer run runs/transfer
```

Use a fresh destination. To pause at an absolute number of charged executions, pass `--stop-after N` to `run`. Pass `--resume` to continue. Add `--keep-missing` if a stopped process left an attempted trial with no episode file. The panel runner charges that attempt and moves on without rescoring it.
