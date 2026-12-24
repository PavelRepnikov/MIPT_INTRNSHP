# Which starting programs should receive more edits?

**Prospective replication, 17 December 2026 UTC.** This is a new development experiment on ManiSkill's `PegInsertionSide-v1`. We follow the [proposed design](../wrist/planning/README.md) at revision `1ac87ba`. The question is whether a public observation of the three starting programs helps decide which searches to continue by editing. The [earlier pilot](../wrist/RESULTS.md) and its transfer experiment remain closed.

The earlier 5.26% and 3.19% success rates used a fixed collection of programs. Two searches supplied 91% of their difference. We want an estimate on **newly generated programs**. A second change tightens the comparison by fixing the edit count inside each group of four. The comparable historical difference was +1.57 percentage points (pp), based on overlapping groups. The earlier average over all 40 searches gave +2.07 pp. Neither value enters the new estimate.

## Units, task and limits

Draw 12 disjoint groups of four founder sets, 48 new search seeds in all. A founder set consists of three initial DeepSeek replies for one search seed. For each set run both continuations below. This gives eight searches in a group and 96 in total. The independent sampling unit for inference is a **group of four founder sets**. Do not select, reorder, regroup or replace any set based on outcomes.

| Per pair of searches | W · Edit | E · Draw fresh |
|---|---|---|
| First three slots | Three shared replies, each executed separately in both searches | Same |
| Seven remaining slots | Phase-guided edits and repairs with the original wrist observation during placement edits | Seven independent complete programs, with no feedback |
| Search score | Eight starts per slot | Same |
| Validation | Leaders after slots 5 and 10 on 20 common starts each | Same |
| Assessment | One selected program on 86 common starts | Same |

Use the [previous pilot's task, sensors, API, prompts and search policy](../wrist/PROTOCOL.md). The robot is a Panda with calibrated RGB-D and joint sensing. All programs have the same helpers. Native success is the simulator's binary peg insertion event within 100 commands. Ground truth stays in the evaluator. W shows only the existing discrepancy between a fitted and a predicted peg tip at the first placement command, or its missing reason, in edits restricted to placement. Use neither the later movement warning nor the retry-message prototype. Supply no solved controller. Sample the same DeepSeek model with temperature 0.5, thinking disabled, a 4,096-token completion limit and a 65,536-byte body limit.

We exclude the earlier official, development and pilot panels enumerated in the schedule code, including the 128 transfer layouts. Use separate deterministic streams for new layout and search IDs (`2026121701`), order (`2026121702`) and resampling (`2026121703`). Every search faces the same three disjoint panels. The panels never cross stages. Each group has two W-first and two E-first pairs. Use all six such order patterns once per six groups in shuffled order. Within a pair, execute one search and then the other. Share only the three initial replies and never use a reply from another set. Check the original normalized reset observations and physical state within each panel. Reuse of common layouts, serial collection and possible provider drift limit generalization.

| Resource | Ceiling for the comparison |
|---|---:|
| Charged proposal slots | 960 |
| Model requests, 48 × (3 + 7 + 7) | 816 |
| Generated tokens | 3,342,336 |
| Search assignments | 7,680 |
| Validation assignments | 3,840 |
| Assessment assignments | 8,256 |
| All simulator assignments | 19,776 |

Both branches are required to evaluate the counterfactual allocations. Using one rule to deploy a single program costs only four ten-slot searches, 320 search and 160 validation positions before deployment. Report attributed input and output tokens for those four searches and actual provider usage for the experiment. Equal proposal budgets need not imply equal tokens. The fixed schedule is the stopping rule. Do not inspect outcomes to adjust it or spend unused positions. If interrupted, preserve every reservation with the [existing journal](../../../studies/study/ledger.py) and [collection amendment](../../src/collection/README.md). Never retry a charged request or simulator assignment. Stop and document a persistent infrastructure failure or provider mismatch. Report lost attempts. Keep incomplete, invalid, duplicate, failed and empty positions charged. Independent verification replays, rehearsals and illustration renders are separate from discovery and cannot replace scores.

## Lock decisions in order

1. Commit code, this protocol, and then the registration before live generation. Finish all searches. During collection monitor only operations, resource use and errors.
2. **Before validation**, audit the sealed searches. For each founder set, apply the [unchanged arrival rule](../../../studies/report/branch_plan.py) to W's first three programs. An eligible founder counts the starts on which the public observer reported reaching placement. Choose W if **any one** founder reached it on at least two of eight starts, otherwise choose E. Never sum arrivals of different founders. Unavailable or failed founders contribute no count. A placement command alone need not constitute arrival. Store both arms' counts and flag execution differences. Freeze and commit these 48 choices and the search seal before opening validation.
3. Validate both checkpoint leaders in every branch. Choose the most native wins, favoring the later available checkpoint on ties. A checkpoint with no program or no observed trial is unavailable. Use validation score −1 for an empty selection so a real program with zero wins takes precedence. Give an empty selection zero assessment success even if all four choices are empty.
4. **Before assessment**, audit both earlier stages and commit all 96 selections, both stage seals, and the complete deployment probabilities for each rule. No assessment information enters these decisions. For each possible branch assignment take one selection per set, then deploy the one with the most validation wins. Break top-score ties uniformly over sets, including repeated sources. Compute exact probabilities by enumeration, checking them against the [planning implementation](../../../engineering/wrist/plan_search.py). One program is deployed for the whole panel. Never choose by assessment layout.
5. Score all eight branches in each group on the same 86 held-out starts. Empty or interrupted positions, policy faults and timeouts contribute zero. Seal and audit the complete record before inspecting results.

## Estimands

For a fixed group, let `m` be the number of W choices made by the founder rule. Use the same programs and validation scores for every comparison. Integrate over assignments and ties exactly. Each group's weights are integer multiples of 1/144, since every product of an assignment count and a possible tie size divides 144.

* **Primary** compares the founder rule with assigning exactly `m` edits uniformly among those four sets. All combinations are equally likely. Keep groups with `m` equal to zero or four, for which the primary difference must be zero.
* **Secondary** compares the founder rule with choosing the fresh continuation for all four sets. Report always editing and single-search success as context.
* As sensitivity, repeat allocation with the E-side observations of the same founders. Report all mismatches. Describe the frequency of one or more wins and five or more wins in the selected program and in any of the four available candidates. Report the probability of selecting a program with zero assessment wins and the median win count. A missing selection contributes zero. The best observed program among the four is a hindsight diagnostic of selection losses. It can never enter a deployment rule.
* Separate what the allocation gains from which founders receive edits and what it gains from validation. Use the same assignments but average uniformly over the four searches instead of choosing the highest validation score. Decompose the primary difference as this average plus the remaining change from validation. The decomposition is descriptive.

Multiply each of the eight selected programs' binary assessment vectors by its deployment probability. For each rule, sum within each group and average over starts and groups. Report expected native success and paired differences in pp. Count the groups favoring each rule and those tied, with exact comparisons. Never count layout rows, alternative assignments or repeated uses of a source as additional independent discoveries.

## Precision and interpretation

A benefit of **one additional win per 100 starts** is our smallest practically interesting effect at the same proposal and simulator budgets. Aim for a primary 95% interval with half-width at most 1 pp. The earlier planning estimate of standard deviation was 1.05 pp at this budget. The experiment is exploratory and may miss that precision target. Keep the primary and secondary comparisons distinct. Report the estimate relative to zero and +1 pp, without treating a noisy result as evidence of equivalence or selecting another primary result.

Use a two-sided nominal paired Student interval on the 12 group means with 11 degrees of freedom, conditional on the common layouts. With zero sample variance report the interval as unavailable. Provide a distribution-free Hoeffding interval for bounded independent group means in [−100, 100] pp, clipped to those bounds. For sensitivity draw 10,000 paired bootstrap samples of the 12 groups with replacement. Then cross each such draw with a draw of the 86 common assessment starts with replacement. Use NumPy's default generator, the registered seed and linear 2.5% and 97.5% quantiles. Report the two intervals separately. Resampling keeps the actual code and validation scores fixed. Dependence over time and the use of one validation panel remain limitations.

Report all individual group contributions, leave-one-group-out and leave-two-groups-out ranges, and the effect of deleting each assessment layout. For interrupted assessment trials, bound differences by allowing each missing binary outcome to vary over [0,1] with its own signed weight. A missing selection is a design outcome and stays zero. As a finite-pool diagnostic, convolve the equally likely fixed-quota allocation scores across groups, averaging validation ties first. Count the fraction tying or beating the observed rule conditional on these programs. The rule was not randomized. This fraction does not test a population null hypothesis.

Keep the published searches, checkpoints, public arrival evidence, program identities, selections, assessments, token accounting and journal seals. Re-evaluate the evidence from the original replies without new model calls. Any re-execution of recorded policies must use the isolated evaluator and a separate output directory. Disclose discrepancies without changing primary scores.

## Calculation and illustration details

Use the [frozen calculation](../../../engineering/quartet/metrics.py) with integer weights. Generate the 10,000 × 12 index matrix with `Generator.integers` and then the 10,000 × 86 layout index matrix from the same generator. Reuse these draws for every contrast. Take the smallest win count at which cumulative deployment probability reaches one half as the median. For interruption bounds, net the weights of a single observed branch and layout across rules before varying that outcome.

To illustrate outcomes, for each of W and E take the first search in schedule order with positive founder-rule deployment probability and both a success and a completed non-success on assessment. Show its first example of each in panel order. If there is no such deployment, use the same search criterion across all selections of that branch and label the fallback. Omit a pair if neither is possible. Verify replay against the original commands and state before presenting it. Do not select the strongest discovery for the illustration.
