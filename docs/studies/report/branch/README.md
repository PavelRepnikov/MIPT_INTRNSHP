# After three programs, should the agent edit or keep sampling?

**Post hoc question, rule fixed before the new assessment, 16 December 2026 UTC.** We have seen the main scores, the [40-start archive study](../race/README.md), several successful edits and the initial bookkeeping of the shared founders. We have not run the [new 200-start panels](../portability/README.md) or related the following allocation to their outcomes. This check is an additional reading of those same assignments. It changes no program, request, screening rule, frozen choice, test result or simulator budget.

## A decision using only the first three slots

After three common founders, an agent can spend its remaining seven slots continuing from the founders (B, including repairs) or drawing fresh programs without feedback (E). We expect that a repeated arrival at placement gives the agent something useful to refine. If the robot cannot get that far, more independent samples might help it find the earlier skills.

* For each of the 30 matched repetitions of peg and kits, use the three original **phase** founder records. Count how many of the eight search layouts reached `place` according to the [public sensor observer](../../../../src/search/repair/rules.py), separately for each evaluated founder. Treat other statuses as unavailable. Use no other progress, private labels, later proposals or scores.
* If **one founder reached placement at least twice**, use the phase continuation for all seven remaining slots. Otherwise use the fresh continuation. Do not pool isolated arrivals across founders. Two distinct layouts is the same recurrence threshold used to assign a repair. Lock all 60 choices before collecting new assessment outcomes.
* Each choice takes the whole existing trajectory of one method including its original checkpoint leaders. Use both of its frozen **Two** selections and average their outcomes on 200 fresh starts. Each direction costs 40 validation assignments. Using the fixed **Race** selections is a separate sensitivity at the same cost. Exclude All and the infeasible hindsight maximum. Never reselect on any of the new starts.

The first three model replies were shared. Simulations ran separately. Before specifying this rule we knew the third kit founder in repetition 26 had different execution status. Verify the three request hashes, source identifiers and observed status in each pair. Repeat the score using the fresh view of the three arrival counts. Also omit whole matched repetitions where a status, recorded win count or arrival count differs between the two views. Even equal counts need not imply identical feedback. This check cannot simulate a different continuation after changing the founder execution.

## Does the observation help allocate the same number of edits?

The primary comparison is the rule minus assigning the **same number of B continuations uniformly within each task**, independently between tasks. Keep the two directions of each job together. The number of edit opportunities, proposal slots and validation assignments is fixed. Recorded token and execution costs can vary by job. Report attributed search tokens and simulator calls separately.

For one task let $n$ be the number of matched search pairs, $g_i$ the indicator that the rule chose B for pair $i$, and $m$ the sum of these indicators. Let $B_i$ and $E_i$ count native wins summed over both directions, out of 400 positions each. The difference in percentage points is

$$
\frac{100}{400n}\sum_i (g_i - m/n)(B_i-E_i).
$$

Average tasks equally. Count every allocation of $m$ pairs to B within a task by dynamic programming over the integer differences. Combine the two task distributions and report what fraction of these allocations would score below, equal to or above the observed rule. This describes the value of the information on these fixed candidates and starts. There is no randomized assignment to an allocation rule, no population significance test and no claim that these are new search repetitions.

Report the two tasks and the equal-weight average. Also report the alternatives of always taking B, always taking E and the task-specific preference suggested by earlier outcomes (B for peg, E for kits). Retain every tie, failed program and zero-win pair. Follow the [transfer plan](../portability/README.md) on interruptions, with missing scores zero and direct worst-case bounds for the primary difference preserving reuse of a missing execution. Repeat the main calculation leaving out each matched repetition in turn, recomputing the count of B choices and the random expectation. Use no other thresholds or modifications to the rule in this check.

Even a positive result would leave open whether the policy helps in newly generated searches. The evidence comes from existing archives, and we chose the question after seeing which methods tended to work. A separate experiment on independent searches would be needed before adopting the rule.
