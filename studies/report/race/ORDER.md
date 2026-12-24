# Does the validation result depend on which layouts come first?

**Post hoc sensitivity plan, 16 December 2026 UTC.** We specified the analysis below after the [wider validation study](README.md) finished and before evaluating any other order. Its original 40-assignment Race chose a different slot from Two in 21 of 240 decisions and gained a net 21 native successes in 4,800 assessment assignments. Peg B repetition 24 and kits E repetition 22 contributed 17 of those net gains. The small number of decisive jobs makes the first four layouts worth checking. Both screening halves and both assessment halves remain fixed. We will not choose or publish a preferred ordering.

## Scope

* Use every one of the 120 development archives, the two directions of screening, all programs and precisely the same 40-assignment rule. Reproduce the original selections from the saved outcomes. The two checkpoint leaders agree in 64 archives. Report the result separately for these and the 56 archives with two different leaders. Screening the same program twice uses the same outcome bits under the original accounting.
* Randomize **only the order** of the 20 screening layouts. Keep each program's result on a particular layout fixed. Preserve the same ordered layouts for all candidates. For Two and All this cannot change the choice since they use the entire panel. No assessment bit can change a screening decision. No new model calls, robot executions, screening rules or hyperparameter search.
* Report how much the expected assessment score changes for Race relative to Two. Report both the original and the order-averaged difference in percentage points over all 4,800 assessments and separately by task and method. Count decisions where at least two candidates have nonzero selection probability. Retain all unchanged decisions and archives with no wins. Show individual probabilities and the expected score by archive and fold.

## Exact expectation

Enumerate the 4,845 unordered first sets of four for each decision. Identify the two finalists from these scores and the frozen priority. For a pool of size $K$, the rest of the rule uses the same $20-2K$ layouts from the remaining 16 for both finalists. The difference in their scores can change by +1, 0 or −1 on a layout. Count the number of ways to draw each combination of these three types without replacement by multiplying binomial coefficients. Resolve ties by the frozen priority among the finalists. Normalize by the number of admissible selections of the two sets. The order within either set has no effect. This gives the exact probability of selecting each slot under a uniform random ordering. Use linearity to aggregate expected wins. Do not assume independence among programs, jobs or folds.

## Dispersion over shared orders

For 10,000 draws use NumPy's default generator with seed `2026121601`. In registered task order and then X and Y order, draw 10,000 permutations of 20 positions per task and half. Each draw uses one common permutation for every repetition and method in that task and direction. Keep the two 20-layout sets distinct. Compare the simulated mean to the exact answer. Report the median and central 95% of the simulated differences using NumPy's default percentile interpolation and count positive, zero and negative differences. These are descriptive ranges over orderings of the original panels. They provide no sampling interval for future searches or new layouts.

The point is to assess sensitivity to the original sequence while keeping the validation allocation fixed. The original effect, uncertainty and comparison remain the primary development result.
