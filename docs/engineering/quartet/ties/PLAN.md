# When validation ties, can the search scores help?

**Exploratory analysis specified during generation, 17 December 2026 UTC.** The [primary registration](../PROTOCOL.md) remains unchanged. We have reviewed operational counts, timing and resource use only. The [previous pilot](../../wrist/RESULTS.md) found sparse validation successes. A tie can leave several candidates with the same deployment probability even when one already solved some search starts. Search wins are available for free but may overstate generalization because the agent has optimized on those starts.

## One decision

For each quartet, take the four candidates that the founder rule would consider. Use exactly the [registered](../../../../engineering/quartet/registration.json) checkpoint selections, including the later-checkpoint convention and score −1 for an empty selection. Keep the programs with the highest validation score. Among them, keep those with the most native wins **for the selected program** on its eight search starts. Average uniformly across remaining tied searches. Give empty selections a search score of −1, retaining every quartet. Never select by assessment performance. No changes to the earlier checkpoint competition, search rule, group membership, prompts or budget are allowed.

Calculate the scores and probabilities from the search and validation seals and commit the [implementation](../../../../engineering/quartet/tiebreak.py) and a separate decision record before assessment. This uses the same fixed programs. It costs no further provider calls or trials.

## One exploratory comparison

Subtract the original founder rule with uniform validation ties. Use the same denominators and paired group estimates as the registered analysis. Report the two mean rates, the paired difference and nominal interval, the number of validation ties, how many groups change their deployment probabilities, win/tie/loss counts, and the result without each group. When no group changes, say so. A change in one group cannot establish that the tie rule transfers. Do not select among alternative tie procedures or change any other method. This diagnostic shares programs and layouts with the primary analysis.
