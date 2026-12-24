# Does the same validation budget recognize more discoveries?

**Secondary analysis specified during generation, 16 December 2026 UTC.** At this point we have monitored timestamps, counts, token use, model identity and collection health. We have not reviewed new programs, measurements or wins. The [earlier comparison](../../../studies/report/portability/RESULTS.md) found a small gain from screening a wider pool. Two searches supplied most of it. The [archive diagnostic](../archive/PLAN.md) can tell us if this pilot misses successes, but choosing the best program after seeing all 32 outcomes cannot recover them in practice.

Apply the earlier [screening rules](../../../../studies/report/race_eval.py) to newly generated searches on peg insertion. Reuse the archive's original-source outcomes. There are no additional model or simulator requests. Do not change any original selections, use any assessment outcomes, or present the result as independent confirmation of the other archive analyses.

## Before validation

After the search seal and the full catalogue, commit the two checkpoint leaders and the complete tie order for each of the 120 searches. Use the existing [priority](../../../../studies/report/race_plan.py) of the late leader first, then the early leader, then descending public rank, retaining each eligible slot once. Preserve all searches, including any with fewer than two eligible proposals or no early leader.

Use one split of the diagnostic starts in their registered order. The **first 20** are for screening. The **last 12** are for evaluation only. Never reverse or optimize this split. It is disjoint from the 45 assessment starts. The pilot validation scores and the chosen slot on that panel have no role here.

## Rules

* **Two** charges 20 positions to each of the two leaders, including repeated leaders. Prefer the later leader on equal wins. An empty checkpoint spends its positions and ranks behind a real program.
* **Race** spends four positions on every eligible program. Take the two best by wins and split the remaining positions evenly between them. Choose by total wins on their common panel. Use the frozen priority to break ties at either step. Each rule has the same 40-position budget per search. If there are fewer than two candidates, the choice is forced and any unused positions remain charged.
* **All** scores all eligible programs on all 20 screening starts with the same tie order. This more expensive comparison costs 20 times the number of eligible programs.

An empty archive earns zero. Use the original recorded outcome for every source and layout, even when reused. Missing scores count as zero. Preserve the number of missing trials. If any occur on the last 12, bound net changes by giving missing positions to one choice at a time, with identical sources constrained to agree. A missing screening outcome can also affect the choice itself.

## Report

For each arm, compare Race to Two over all 40 searches. Show rates, changed choices, paired gains and losses on the same starts, searches with more, equal and fewer wins, and the range from leaving out any one search. Show All separately with its cost. As an order sensitivity, [average Race exactly](../../../../studies/report/race_order.py) over permutations of the 20 screening starts. Only outcomes on those 20 may enter the probabilities. The last 12 measure what selected programs achieve.

The experiment is conditional on a single panel and common source outcomes. In particular an exact repeated leader consumes both shares of the Two budget without fresh execution noise. We have 40 independent generation groups per arm even when considering many possible screening orders. This analysis concerns recognition of discoveries at fixed cost. It does not show that changing the prompt caused them.
