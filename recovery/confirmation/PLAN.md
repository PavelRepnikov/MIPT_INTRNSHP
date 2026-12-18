# Does the apparent repair on draft 170 repeat on unseen layouts?

**Prospective replication of a post-result case · `peg-repair-case-v1`.** The [main repair study](../PROTOCOL.md) found no adopted revision that preserved a demonstrated success while eliminating faults. Its [phase experiment](../subsets/PLAN.md) exposed one such case on a different set of 64 layouts. This check is motivated by that result. Those 64 layouts and the 71 earlier assessment layouts are development data for this question. We will not include them in the replication. We specified this plan after reading the phase tables, before independent phase replays finished and before running the [historical transfer](../transfer/PLAN.md) screen.

## Fix the case, policies and outcome

In the phase experiment, two parents inserted and had controller faults. Draft 201 kept the original under every rule. Draft 170, pair 38, had one insertion and ten `KeyError` exceptions. Its full context edit and the perception-only combination selected by Subset both preserved the insertion and cleared all ten faults. The combination chosen by Other also cleared all faults but lost that insertion. We choose **only draft 170** and freeze all four distinct programs before observing any of the new starts.

The primary candidate is the perception-only change. Transport reported the exception at `target = mem['target0']`. The modified perception phase attempts to supply that key. The remaining three functions keep their original definitions. On the 64 layouts this combination reproduced the original successful trajectory exactly, including all 59 commands, and matched every nonempty pre-exception prefix before continuing. These observations informed the choice. This replication asks whether the combination preserves a skill when confronted with many more layouts. It does not estimate how often a new model call produces such a repair.

Retrieve the exact four sources bound to the committed phase assignment. Take the original, context Subset (mask 1), context Full (15) and context Other (11). The context Site candidate was a fallback to the original. No new candidate, hand-written change, prompt, ranking or tuning is allowed.

Count a **complete observed repair** for the primary candidate only if all of these conditions hold on the new 2,048 layouts.

1. Both programs have complete observations. The parent both inserts at least once and exhibits at least one of the original `KeyError` exceptions on line 151.
2. The changed program has zero controller faults. Count policy exceptions, invalid actions and policy timeouts.
3. Every parent win remains a win for the changed program on the identical start. A gain elsewhere cannot replace a loss.

A lack of baseline errors, baseline wins or complete observations leaves this criterion unassessable. A remaining fault or a lost insertion fails it if assessable. Report **conversion to native success** separately. In particular, count an original controller fault followed by a clean miss as a cleared fault and a failed insertion. An overall increase in wins is a separate observation.

## One fresh panel

Draw exactly 2,048 seeds in order from Python `random.Random(2026121814).randrange(1_000_000, 2**31)`. Skip all previously excluded seeds, the 256 original reserved survey and test starts, the 64 phase starts and the 512 locked transfer starts. Skip repeats. Check measured physical hashes against all previous panels and one another. A collision invalidates the comparison. Never replace a start. Only identifiers and physical fingerprints from historical transfer may enter this replication.

Use the same ManiSkill build, eight-worker evaluator, public sensor matching, Panda driver, action horizon and fault definitions. Shuffle the four sources once in the order listed above with `random.Random(2026121815)`. Run each source on the same starts in draw order. Reserve 8,192 new simulator positions. Journal each batch before dispatch. Leave uncertain attempts missing, never repeat them to complete the analysis. Commit the assessment and audit the sealed records before inspecting any comparison. Reproduce the distinct executions in a separate cache with four workers. Keep the original data for all estimates.

## Report all outcomes

Give wins, losses, gains, faults, new and cleared faults, conversions, and clean misses after a fault for every candidate. Show whether the successful motions that were retained matched all original commands and physical state hashes exactly. Among cleared starts report how many extended the complete nonempty original command and state prefix. Report any changed outcomes across independent repeats.

Report descriptive 95% Wilson score intervals for observed fault rate, retention among parent wins and conversion among parent fault starts. Condition these intervals on these fixed programs and approximate independent draws of layouts. Omit an interval with no eligible trials. Report incomplete positions separately and leave them out of rates. Do not pool with the earlier panels. These intervals describe layout variation only and have no multiplicity correction. There is one prespecified pass condition and no significance test. Full and Other are descriptive comparisons. No program will be selected or modified with these results.

This is the last new panel for this repair test. All trials use already generated code. No new inference cost is required.
