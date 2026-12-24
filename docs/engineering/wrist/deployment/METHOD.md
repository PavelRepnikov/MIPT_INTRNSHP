# Selecting one program from several searches

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Study question](PLAN.md) · [Frozen choices](../../../../engineering/wrist/deployment/plan.json) · [Selection code](../../../../engineering/wrist/mixture.py) · [Tests](../../../../tests/test_wrist_deployment.py)

Each repetition supplies a pair of possible continuations, editing and fresh draws. They begin with the same three initial replies. The [founder rule](../allocation/PLAN.md) takes the editing branch when one of the three programs reaches placement at least twice in its eight trials. Each chosen continuation spends another seven proposals and selects a checkpoint by validation. A group of four such searches supplies four scores out of 20. Deploy one of the top scorers with equal probability among ties. A search with no eligible program scores −1 for ranking and zero in evaluation.

In the recorded experiment we have outcomes for both branches. A deployed pipeline would generate just the chosen one. The primary cost for choosing a program from four searches is **40 proposal slots and 480 assigned simulator positions**. Evaluating a deployment on new layouts is a separate expense. A uniform choice from the top tier affects which source is deployed. It has no effect on how much the four searches cost.

## Inspect a reproducible draw

With the locked environment and restored journals, the following command samples four distinct repetitions and runs the decision once. It checks the original choices and prints only the selected source identity and its location. No simulator or API call is made.

```bash
uv run --locked --offline python -m wrist.deploy pick --seed 2026121612
```

This example draws repetitions 34, 35, 1 and 39. The rule chooses W, E, W and W. All four validation scores are zero. The tie break selects repetition 34, slot 4. This illustrates why running more searches may still leave deployment to chance. The analysis averages over **all** groups and tie outcomes.

## Fixed choices

For a fixed continuation rule, consider a particular candidate with `w` lower-scoring competitors and `t` candidates at its own score including itself. The probability it wins in a uniformly drawn subset of `k` of the `n` searches is

$$
\sum_{j=0}^{k-1} \frac{\binom{t-1}{j}\binom{w}{k-1-j}}{(j+1)\binom{n}{k}}.
$$

The subset must contain this candidate, exactly `j` other ties and `k−1−j` lower scores. Ties divide the probability equally. The code checks this against the separate [score-tier calculation](../../../../engineering/wrist/pooling.py). A missing program may be drawn as a winner only when the entire subset is empty.

## The same mix assigned at random

The reference assigns exactly `m` of the `n` repetitions to edits, uniformly at random. Here `m = 23` and `n = 40`. The group of `k` repetitions is sampled independently of this assignment. Assigning each repetition independently with probability 23/40 would give a different distribution.

Fix one possible winner in one repetition. Let `e` equal one for an edit and zero for fresh. Enumerate the other repetitions with a table of counts. The three indices record the number of other selected searches, how many of those use edits, and how many tie the fixed winner's score. Each repetition can be outside the subset, can supply its fresh program, or can supply its edited program. A score higher than the fixed one makes that branch ineligible. Begin with a single empty assignment.

At the end, for every count `c` with `k−1` other selections, `a` edit branches and `j` ties, add

$$
\frac{c\binom{n-k}{m-e-a}}{(j+1)\binom{n}{k}\binom{n}{m}}
$$

to the fixed winner's probability. The numerator completes the assignment of edit branches outside the drawn subset. Impossible binomial coefficients contribute zero. This includes all 91,390 groups of four and all 88,732,378,800 assignments of 23 edits to 40 repetitions. The tests enumerate every assignment on smaller examples with ties, missing scores and opposing branch rankings.

## From choices to a rate

Use each program's probability to weight its 128 binary outcomes. Sum over all program choices on the same layout, then average the 128 results. Repeated source hashes reuse a single execution per layout. Contributions by repetition sum to the difference between the rule and the random mix. A negative contribution can arise from reducing the chance of deploying a good fresh program. Missing-outcome bounds combine weights by source before taking extremes.

The [analysis](../../../../engineering/wrist/deployment_results.py) also recalculates the exact probabilities after removing a repetition. The remaining panel has 39 groups and its observed allocation determines the new reference count. Dropping repetitions 17 and 38 together leaves 38 groups. This checks dependence on specific discoveries. The percentile interval resamples layouts with all weights fixed. Both calculations are conditional on previously generated programs and a shared validation panel.

## Check all 91,390 groups directly

The [independent enumeration](../../../../engineering/wrist/check_transfer.py) uses only the Python standard library. Run `python -m wrist.check_transfer` from the repository root. The check reads the first three arrival counts, the original validation choices, the frozen probabilities and the 9,984 deployment outcomes. It does not import the probability or selection code.

For each of 91,390 subsets of four, enumerate all 16 possible patterns of edit and fresh continuations. For the founder rule keep exactly the pattern dictated by the arrivals. For the reference weight each pattern with `e` edits by the number of ordered draws of `e` from 23 times that of `4 − e` from 17, divided by the number of ordered draws of four from 40. Divide a tied win using 12 integer units per group so that all splits are exact. Repeat for one search. Compare every probability, including zeros, to its committed fraction. Use those probabilities to reweight the trial outcomes and compare the resulting rates with the published tables.
