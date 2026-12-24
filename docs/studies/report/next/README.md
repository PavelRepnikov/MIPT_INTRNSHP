# How many searches and how many starts?

**Post hoc design calculation, 16 December 2026 UTC.** We specified the comparison below after seeing the [peg intervention](../refit/RESULTS.md), [public calibration check](../feedback/RESULTS.md) and original study outcomes. We will use the complete **development** panel for the original selected peg programs. No registered test layouts or new experiments enter this calculation. Its purpose is to understand where variability came from and to estimate the cost of changing the allocation. It cannot predict how well a new prompt will work.

## What to compare in a new pilot

Keep three fresh founders, ten proposal slots and the same public APIs for each method. Compare phase-only edits, the same permission with [signed tip discrepancies](../../../../studies/report/entry_feedback.py) in placement feedback, and fresh samples. Keep validation fixed at two checkpoints of 20 starts each to isolate the feedback. Reserve a later study for changing the screen. The proposed primary contrast would be feedback minus phase-only success per search on unseen peg layouts. Include zero-win, failed and interrupted searches. Fresh sampling gives the opportunity cost of revision.

Measure whether an observation was available, whether the generated code made a different correction, whether it preserved pickup and whether the selected program succeeded. Never tell the model simulator poses or which public measurement was closer to truth. Use new programs, seeds and reserved layouts. The decision to run a new study, any payment and the final registration are separate. No collection is triggered here.

## Data for the design calculation

Use the [recorded trials](../refit/results/trials.csv) to form two matrices of paired percentage point differences, one for **phase minus fresh** and one for **phase with the held-peg estimate minus the same code with that estimate hidden**. Each has 30 rows of matched repetitions and 108 columns of common development starts. Keep every selected program and all ties. Count the one missing execution as a failure. Also show the consequence of scoring that execution as a win. Because it belongs to a fresh program it cannot change the comparison between two phase versions.

These matrices describe the variation of two measured contrasts. Neither is an effect estimate for the proposed feedback. Repetitions share the original generation conditions, and starts were part of earlier development.

## Variance under repeated draws from these matrices

For a fixed matrix, imagine sampling $m$ whole rows with replacement and, independently, $n$ whole columns with replacement. Keep the same columns across programs, and keep each paired difference intact. Decompose each cell into the grand mean, its row mean minus the grand mean, its column mean minus the grand mean and the residual. Define $V_R$, $V_C$ and $V_I$ as the respective mean squares of the last three components over the finite matrix. Use population denominators.

The variance of the mean of the sampled submatrix is

$$
V_R/m + V_C/n + V_I/(mn).
$$

The row and column terms are orthogonal. The residual has mean zero within every row and column, so two draws sharing only a row or only a column have zero residual covariance. Only terms sharing both draw indices contribute the last variance. This is exact under the stated empirical model. It omits possible new kinds of search, model drift, dependencies between repetitions and uncertainty about the original distribution. It is not a forecast of coverage, statistical power or sample size for an unseen intervention.

## Show separate simulation and request budgets

Each arm has 80 search opportunities, 40 validation assignments and $n$ final evaluation starts per repetition. With three methods and three shared founders, charge $30m$ proposal slots, at most $24m$ distinct requests and $3m(120+n)$ simulator assignments. This is a ceiling on requests under those sharing rules. Reusing additional identical requests could lower actual usage.

Compare 30 repetitions and 100 starts with **40 and 45**, keeping 19,800 simulator assignments fixed. Also show 20 and 210, and 50 and 12 under the same cap. Report the standard deviation of each empirical mean, contributions of the three terms, and the change in request ceilings. Repeat the main 40-versus-30 comparison omitting one whole search pair at a time. Show how the answer changes when varying just one budget. No single result fixes the next sample size. Keep the [original power and coverage cautions](../../study/POWER.md) in view.
