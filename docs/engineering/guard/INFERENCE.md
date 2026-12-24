# How to interpret the repair comparison

The [plan](PLAN.md) fixes the outcomes, denominators, tests and decision rules. This note spells out their consequences while both assessment results remain unseen. The candidate population correction is [documented separately](CENSUS.md).

## What is randomized?

A request pair has two physical positions. One receives the Open instruction and the other the Focused instruction. The schedule uses one fair bit per pair. Fix a parent and condition on whether each of its last three bits is equal to its first bit. Two assignments are still possible with equal probability. Flipping the first bit and reversing all three other bits exchanges the two four-position streams for that parent.

Each stream includes the rule that processes its replies. Open tests the unguarded candidates. Focused always tests the guarded candidates. Each rule uses only its own four replies and the shared original evidence. The test addresses assignment of this **whole procedure**. Any difference can involve changes to the prompt, the allowed executions or which reply survives selection.

For the sharp null, suppose the deployed success score for **each stream** would stay fixed under either assignment. The parent's difference in insertion counts then changes sign under the joint swap. This is stronger than a zero average effect. It also requires that assigning a request cannot affect a different stream, for example through a conversation, a rate limit, a timeout or shared scheduling. Even a stateless API can exhibit such effects. The held-out panel and physical protocol must remain fixed. A later run of a stochastic provider could give different results.

Let `d[i]` denote Focused insertions minus Open insertions across the same `m` layouts for parent `i`. For `n` selected parents, the effect in percentage points is `100 × sum(d) / (n × m)`. Every parent has the same denominator. The reference distribution changes the sign of each parent's entire count independently. The [registered calculation](../../../engineering/guard/metrics.py) counts integer sums by dynamic programming. The [second calculation](../../../engineering/guard/independent.py) explicitly lists sums for each half of the parents and searches the opposite half for both inclusive tails. Its full assignment count is `2^n`.

## Why thousands of trials can still be inconclusive

Suppose `k` parents have a nonzero difference. Each possible sum is repeated `2^(n−k)` times by flips on tied parents. For `k > 0` the smallest possible two-sided probability is `2^(1−k)`. Five informative parents cannot produce a probability below 0.05, even if they all favor the same method. Six could, at 0.03125. When all tie, the probability is one. A tie can also hide exchanged wins and losses on different starts. The paired transitions must accompany the test.

The material target of +0.50 percentage points requires at least `ceil(n × m / 200)` net additional insertions. Reaching that target and rejecting the sharp null are separate observations. A small negative estimate or a wide interval does not establish that the procedures are equivalent. Zero exact motion deviations on protected starts is evidence about implementation on those starts. It does not show generalization to another task or to failures the guard never sees.

## Distinct sources of variation

* **Layouts.** The same set is used for every deployed program. Its members are the second sampling dimension. Counting every method and layout separately as independent would overstate information.
* **Programs.** Programs can share a search seed, ancestor or historical selection process. The descriptive bootstrap resamples whole historical families and a common set of layouts per draw. Repeating a family repeats all its selected members. The denominator varies with the draw. An equal-family estimate and deletion of each parent and family expose concentration. Similarity can still extend across recorded families.
* **Model and selection.** The comparison conditions on one historical population and one set of new replies. Resampling the assessment cannot emulate a new search, prompt, provider, or selection protocol.
* **Execution.** Each distinct deployed byte string runs once per parent and start. A four-worker repetition checks reproducibility of the observed run. It does not add another statistical unit. If a pair shares one missing result, its difference is fixed at zero. For different programs, an unknown win on one side changes the corresponding bound by one insertion.

## What the two controls identify

**Post minus Open** measures executing the same selected reply behind the guard, with no second selection. Differences on missing-target starts would be a routing discrepancy. The guard can rescue original wins, suppress useful changes, or both.

**Wrapped minus Post** measures reselecting among guarded versions of the same four replies. An Open rejection can become a Wrapped adoption even if the underlying reply is unchanged. For example, the only lost diagnostic insertion may have been on a protected start.

**Focused minus Wrapped** contrasts the two generation instructions under the same restriction. Each arm has its own sampled replies. A difference here includes sampling variability. The three descriptive differences sum to Focused minus Open on the same assigned denominator. They share the original data and carry no additional confirmatory tests.

The [fixed case](../../../engineering/guard/case/registration.json) was selected because a previous panel showed a conversion and a regression. Its fresh layouts can test the guard on that one program. They cannot resolve how often new programs will exhibit the same pattern.
