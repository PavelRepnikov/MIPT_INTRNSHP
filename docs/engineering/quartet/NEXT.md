# Can a drafting instruction recover lost proposals?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

> **Update after the [three-study audit](drafts/README.md).** We now favor testing a completion reminder without the 3,000-token target. Twelve of 16 drafts that won during search were longer. Both messages remain untested. This page preserves the initial idea and the matched design.

**Proposal for another experiment.** This is an offline feasibility check after the replication. No request was sent, no new layouts were sampled and no improvement is assumed. The [observed waste](../../../engineering/quartet/diagnostics/summary.json) and the [earlier pilot](../wrist/retries/README.md) motivate one change to the instructions for writing a complete program. We would leave the model responsible for every control decision.

## Why this change

The earlier pilot lost 80 of 400 initial replies to the output limit. In the new experiment the corresponding count was **95 of 480**. Every one of those 95 was invalid. All three of the [original prompt variations](../../../src/search/population.py) showed the problem.

| Starting suggestion | Requests | Median output tokens | Cut off | Eligible programs |
|---|---:|---:|---:|---:|
| Balanced grip | 156 | 2,930 | 30 | 119 |
| Grip toward white end | 161 | 3,023 | 34 | 116 |
| Choose independently | 163 | 3,086 | 31 | 124 |

The last recognized function header in the 95 incomplete replies was `place` in 62, `transport` in 19, `grasp` in 8 and `perceive` in 6. This is a line-based count. A header does not prove that the function or the previous code works. Counting the shared founders in both branches yields 121 cutoff slots, or **968 of 1,304 unattempted simulator positions**. This describes the waste. We cannot infer how many proposed replacements would have run.

## One change to test

Append the following to the user message of complete-program requests.

> The reply limit is 4,096 tokens. Aim for at most 3,000 tokens for all four functions together. Keep comments brief and finish all four definitions.

The suggested length is near the historical median for all three variants. The hard limit remains 4,096. The [offline prototype](../../../engineering/quartet/drafting.py) regenerates all three original bodies and checks the published request digests. The extra instruction costs 151 serialized bytes. All resulting bodies fit within 9,311 bytes out of 65,536. The [record](../../../engineering/quartet/drafting.json) contains both sets of hashes. It contains no predicted model replies.

## A possible matched test

* Use 408 independent pairs, 136 for each starting suggestion. Give the model the original request and the variant in separate calls. Randomize the order within each pair, balancing the two orders within each suggestion. Mix the suggestions over time. Use no other feedback or starting code. Hold provider, model settings and evaluator fixed.
* Each program gets the same eight new screening layouts. Define the primary outcome as becoming eligible under the existing complete-program validation and execution checks. Record invalid replies, policy faults and lost attempts as ineligible. Keep every pair. No selection, replacement calls or retries.
* Estimate the paired difference in eligibility and a paired uncertainty interval. Test the direction of discordant pairs using a two-sided exact sign test at 5%. An **eight percentage point** increase would supply about 33 additional eligible programs out of 408. This is a proposed engineering target. A small p-value against zero would not establish an eight-point increase.
* Freeze all programs before examining another 16 new shared starts per proposal. Report native wins per charged position including zeros for missing or ineligible programs. Record the fraction with any win, progress to lift and entrance, cutoff counts and token costs. Compact instructions could increase eligibility while removing useful control logic. Check that trade-off before allowing a change into a new search study.
* This design allows at most 816 requests, 3,342,336 generated tokens and 19,584 assigned positions. Actual token use could exceed this replication's usage since every request asks for a full program. Any live study would need its own registration, model budget, fresh seeds, uncertainty method and decision rule.

### Sensitivity to dependence

Use the observed 359/480 eligibility rate as the baseline for an illustration. Suppose the two replies have eligibility probabilities `p` and `q` and the probability both are eligible is `j`. The chance a pair differs is `d = (p − j) + (q − j)`. With independent, identically distributed pairs, the number of differing pairs is binomial with 408 trials and probability `d`. Given that count, the number favoring the variant is binomial with probability `(q − j) / d` when `d` is positive. We sum the exact probability of a result in the upper 2.5% rejection tail of the two-sided test. With no differences the test never rejects.

| Assumed improvement | Least possible overlap | Independent replies within pairs | Greatest possible overlap |
|---|---:|---:|---:|
| 5 pp | 29.7% | 36.8% | >99.9% |
| 8 pp | 67.6% | 77.6% | >99.9% |
| 10 pp | 87.8% | 93.7% | >99.9% |

The three scenarios set `j` to the lower feasible endpoint, `pq` and the upper feasible endpoint. At the high endpoint every discordant pair favors the new message. The scenarios illustrate dependence on assumptions. They do not predict the response of DeepSeek or give power for the rarer outcome of successful insertion. Variation across prompts and serial provider behavior can violate the model. The [test suite](../../../tests/test_quartet_drafting.py) checks this calculation against exhaustive enumeration on small samples.

## Verify the preview without model access

After installing the locked dependencies, run the first command in any review copy. The second additionally checks the cut-off text against the restored search journal. Both are offline.

```sh
uv run --locked --offline python -m quartet.drafting
uv run --locked --offline python -m quartet.drafting --journals
```
