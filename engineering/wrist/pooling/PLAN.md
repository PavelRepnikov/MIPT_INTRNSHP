# Can validation identify a useful program among independent searches?

**Separate compute analysis, 16 December 2026 UTC.** Proposed during generation, before opening new outcomes. Earlier [peg discoveries](../../../studies/report/uptake/RESULTS.md) were concentrated. Running more independent searches may help to find useful code, but only if a deployable rule can identify it. Use the existing pilot selections and the [32 diagnostic starts](../archive/PLAN.md). This analysis adds no model calls or simulations and has no access to the 45 assessment results.

## Question and decision

For a fixed method, imagine running one, two, four or eight independent ten-slot searches and deploying one program. Each search keeps its own three founders, two validation leaders, within-search tie break and selected program. Pick the selected program with the largest native validation score out of 20. Break ties **uniformly** across tied repetitions. A missing selection ranks below a real zero and contributes zero if the entire group is empty. Do not rank using search success, tracker calls, task state or any held-out result.

Once the 120 single-search choices have been committed and before scoring them, commit each selection's validation score, source and exact probability of being chosen by the rule. No input from assessment or diagnostic trials is available to this decision. This is an analysis of existing selections only. It never replaces one of the registered programs or changes an outcome.

## Exact calculation

Uniformly sample a subset of size `k` without replacement from the 40 matched repetitions. Use the same distribution of subsets in all three methods. In a score tier of `r` tied searches with `w` strictly worse searches, the number of subsets topped by this tier is the number of ways to choose `k` from `w + r` minus the number of ways to choose `k` from `w`. Divide by the total number of subsets and then by `r` to obtain each tied program's weight. Check the formula by enumeration on small archives. A uniform choice from the subset has exactly the single-search mean for any `k`.

Score these frozen weights on **original, unmodified** programs in the separate diagnostic panel. The main descriptive contrast is four searches versus one within each method. Report the mean native success rate, probability the chosen program wins at least once and probability it wins at least five times out of 32. Report the probability that the subset contains such a program as a separate availability check. The latter uses hindsight and does not yield a deployment rule. Report the effect of deleting each repetition, recomputing the weights on the remaining 39. Score interruptions as zero and bound their influence.

Charge `10k` proposal slots and `120k` search and validation assignments to make one selection. Also report expected attributed input and output tokens including all unsuccessful searches in the subset. The diagnostic layouts serve only to measure the result. The mean is conditional on the observed pool, a single validation panel and repeated use of the same diagnostic starts. The many possible subsets do not increase the number of independent searches. These results cannot forecast the best of a new population without further replication.
