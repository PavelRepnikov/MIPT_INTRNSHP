# More independent searches or more starts per selection?

[Try the budget calculator](results/index.html) · [Read the design](README.md) · [Download all allocations](results/scenarios.csv) · [Inspect the paired data](results/paired.csv)

**Spend some of the final evaluation budget on additional searches if the model budget allows.** For a three-method peg pilot with 19,800 simulation assignments, a useful starting point is 40 matched repetitions and 45 common final starts. Moving from 30 × 100 to 40 × 45 lowered the standard deviation of the paired mean by 8.8% and 7.2% in the two development comparisons. The request ceiling rises by a third. The calculation uses existing programs and makes no model calls.

## What varies across searches?

From the [paired experiment](../refit/RESULTS.md), we can compare the original phase and fresh selections, or compare the phase selection with a copy that cannot read the held-peg estimate during placement. Each comparison uses 30 matched searches evaluated on the same 108 development starts. All differences and standard deviations below are in percentage points.

| Observed comparison | Mean | Positive / tied / negative search pairs | Search share | Start share | Interaction share |
|---|---:|---:|---:|---:|---:|
| Phase minus fresh | +2.50 | 4 / 21 / 5 | 93.5% | 4.1% | 2.5% |
| Available minus hidden estimate | +2.87 | 4 / 26 / 0 | 91.3% | 5.7% | 3.1% |

The shares decompose the variance of the mean when redrawing 30 whole search pairs and 100 whole starts with replacement. Rounding can move the totals slightly above 100%. Independent searches give a new chance of finding a useful program. Additional starts refine our estimate for the same programs. These data have few productive searches. At the reference allocation they account for most of the variability.

## How much precision does each allocation buy?

| Repetitions × starts | Assignments | Max requests | SD of phase minus fresh | SD of available minus hidden |
|---|---:|---:|---:|---:|
| 20 × 210 | 19,800 | 480 | 2.479 | 1.875 |
| 30 × 100 | 19,800 | 720 | 2.066 | 1.575 |
| **40 × 45** | **19,800** | **960** | **1.885** | **1.462** |
| 50 × 12 | 19,800 | 1,200 | 2.089 | 1.706 |
| 30 × 45 | 14,850 | 720 | 2.147 | 1.657 |
| 40 × 100 | 26,400 | 960 | 1.802 | 1.377 |
| 30 × 200 | 28,800 | 720 | 2.032 | 1.540 |

At a fixed 19,800 assignments, 40 × 45 gives the smallest spread **among these four allocations**. Leaving only 12 starts increases the contribution from differences between layouts. If requests are capped at 720, reducing 100 starts to 45 releases 4,950 simulator assignments at a cost of about 0.08 points of SD on either comparison. Doubling the 100 starts would require 9,000 more assignments for roughly 0.03 points less SD.

The 40 × 45 comparison still reduces SD when omitting any one original search pair. The reduction ranges from 0.084 to 0.191 points for phase minus fresh and from 0.046 to 0.131 for estimate access. Treating the one missing fresh execution as a win changes the first mean to +2.47 and the reduction to 0.181. The second comparison is unchanged.

## What this leaves open

These are exact variances under the [finite resampling model](README.md). New prompts could change the distribution of search outcomes, including the fraction of zeros. The calculation does not establish power, optimal sample size, appropriate coverage or the effectiveness of [the proposed feedback](../feedback/RESULTS.md). Use a new development pilot to measure how often a public observation leads to an effective edit. Revisit sample size and uncertainty with those data before registering a separate test.

Verify every row, [variance component](results/summary.json) and the offline page from the repository root with `uv run --locked python -m report.next_budget --verify`. The [tests](../../../../tests/test_next_budget.py) enumerate all paired draws of small matrices, including pure search, pure layout, pure interaction and constant outcomes.
