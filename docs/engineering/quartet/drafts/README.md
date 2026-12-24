# Which complete programs would a shorter target put at risk?

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Twelve of the 16 drafts that inserted a peg during search used over 3,000 output tokens.** We initially proposed a soft target near the median reply length to prevent the model from running out of space. The long replies include most of the rare discoveries. Our first choice for a new experiment is now a reminder to finish all four functions within the existing limit, leaving the model free to decide how much code it needs.

This is an **exploratory follow-up** to the [replication paper](../quartets.pdf). The [analysis plan](PLAN.md) records which outcomes we knew at commit `5bb8601`. In particular we had already seen the length pattern in the pilot and replication. The original study is an earlier, public comparison. These counts change no registered decisions, controllers or scores. Neither proposed message has been sent.

## What counts as a discovery?

A draft is a reply to a request for a complete program, before any revisions. A discovery here means that an eligible draft achieved at least one native insertion on its eight **search** starts. A draft can win multiple starts. A search set can have multiple discoveries. We never use validation, deployment or held-out performance to classify drafts.

Each of the 118 search sets had a branch that spent ten slots on fresh programs. We used the fresh branch's executions even when another branch made the original request. We located one original provider call per slot, matched the request hash to a reconstructed body and slot, and checked the cyclic order against the seed. The 219 replies borrowed from another branch all matched on program identity, token counts, status, trial count and wins.

| Study | Sets | Calls | Shared from another branch | Eligible | Discoveries | Winning trials | Sets with a discovery |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Original](../../../studies/report/results/registered/proposals.csv) | 30 | 300 | 69 | 242 | 1 | 1 | 1 |
| [Camera pilot](../../../../engineering/wrist/results/slots.csv) | 40 | 400 | 78 | 301 | 6 | 8 | 6 |
| [Allocation replication](../../../../engineering/quartet/results/slots.csv) | 48 | 480 | 72 | 359 | 9 | 11 | 8 |
| **Archive** | **118** | **1,180** | **219** | **902** | **16** | **20** | **15** |

All 249 invalid replies and 29 programs that faulted on every start remain in the denominator. No slot in this subset had missing length, duplicate status or interrupted status. The three experiments used different layouts and ran at different times. The final row describes the contents of the archive.

## Where the successful drafts fall

Each cell gives **discoveries / eligible drafts / calls**. The first two columns exclude replies at the hard limit. All 217 replies with exactly 4,096 tokens were invalid.

| Study | At most 3,000 | 3,001 to 4,095 | 4,096 |
|---|---:|---:|---:|
| Original | 1 / 158 / 164 | 0 / 84 / 94 | 0 / 0 / 42 |
| Camera pilot | 1 / 166 / 175 | 5 / 135 / 145 | 0 / 0 / 80 |
| Allocation replication | 2 / 220 / 232 | 7 / 139 / 153 | 0 / 0 / 95 |
| **Archive** | **4 / 544 / 571** | **12 / 358 / 392** | **0 / 0 / 217** |

The earlier study's only discovery used 2,505 tokens. The later studies account for all 12 longer discoveries. The 358 eligible long drafts supplied 15 of 20 winning trials. The 544 eligible shorter drafts supplied five. Even among replies to the white-end suggestion, the counts were 10 discoveries in 121 eligible longer drafts and four in 187 shorter ones.

DeepSeek chose how long each reply would be. Program structure, approach and verbosity can all affect length. A model asked to aim for 3,000 tokens could rewrite the same plan more concisely. We cannot estimate how many wins would survive or how many incomplete programs would become useful.

## Which instructions preceded the discoveries?

The [three suggestions](../../../../src/search/population.py) come bundled with different advice. The balanced suggestion emphasizes a small turn at pickup and a compact schedule. The white-end suggestion asks the model to compare jaw orientations and allow time for settling. The third leaves grip choice open and suggests feedback transitions with time limits. We checked which instruction the model received. We did not infer where it actually grasped.

| All ten slots, by suggestion | Calls | Eligible | Discoveries | Winning trials | Sets with a discovery |
|---|---:|---:|---:|---:|---:|
| Balanced grip | 392 | 294 | 2 | 2 | 2 |
| Grip toward white end | 394 | 308 | 14 | 18 | 14 |
| Choose independently | 394 | 300 | 0 | 0 | 0 |

For equal opportunities within each set, we then kept only the first three cycles, slots 1–9. This gives each suggestion exactly three chances per set. One white-end discovery in [replication set 12](../index.html?group=3&position=7&slot=10#search) falls outside these cycles.

| First nine slots | Calls per suggestion | Sets with a balanced discovery | Sets with a white-end discovery | Sets with an independent discovery |
|---|---:|---:|---:|---:|
| Original | 90 | 0 | 1 | 0 |
| Camera pilot | 120 | 0 | 6 | 0 |
| Allocation replication | 144 | 2 | 6 | 0 |
| **Archive** | **354** | **2** | **13** | **0** |

For each pair below a set ties when both suggestions produced a discovery or neither did. Set 11 of the replication had a discovery under both the balanced and white-end suggestions. It counts only once in the 15 sets with a discovery.

| White-end compared with | White-end only | Other only | Both | Neither | Tied sets |
|---|---:|---:|---:|---:|---:|
| Balanced | 12 | 1 | 1 | 104 | 105 |
| Independent | 13 | 0 | 0 | 105 | 105 |

The suggestions rotated by seed and slot. Time, order and the other advice can matter. The comparisons are descriptive and were motivated by earlier observations. They support balancing the suggestions in a new test. They cannot establish that the white-end grip causes more insertions.

## One change to test

The [initial proposal](../NEXT.md) suggested a soft target of 3,000 tokens. We would now compare each original request with one that appends just this reminder.

> The reply limit is 4,096 tokens. Leave space to finish all four functions, including place. Keep comments brief and retain the control logic you need.

The [offline check](../../../../engineering/quartet/prompt_audit.py) adds 154 bytes per serialized request. The new bodies use 9,238, 9,238 and 9,314 bytes of the 65,536 available. The [hashes and breakdowns](../../../../engineering/quartet/drafts/summary.json) include both message versions. The model still writes all four functions and controls every movement. No successful example goes into the prompt.

* Retain the [408-pair design](../NEXT.md#a-possible-matched-test), with 136 pairs per suggestion and 68 in each order. Randomize order within these quotas and interleave suggestions. Use the same model settings in both conditions. Cap requests at 816, generated tokens at 3,342,336 and assigned simulator positions at 19,584.
* Measure eligibility on eight fresh screening starts. Count every charged request. Freeze all proposals before testing on 16 further unseen starts per proposal. Report native success per assigned position, the fraction with any win, and the number of different programs supplying those wins.
* Treat this as a test of drafting reliability. A gain in eligibility alone cannot justify switching the discovery system. Keep the existing generator until a separate, adequately powered comparison confirms an improvement on new layouts at matched cost.

**Why a second test could be necessary.** Consider a hypothetical discovery probability rising from 1% to 2% on a fixed screening panel. With independent replies and independent pairs, the [exact paired calculation](../../../../engineering/quartet/drafting.py) gives only a 13.9% chance of rejecting in the positive direction with a two-sided 5% sign test at 408 pairs. Even a rise from 2% to 4% gives 30.9%. Dependence within pairs, provider drift and different prompt-specific rates can change these illustrations. They describe screening sensitivity. They give no estimate of the reminder's effect.

## Reproduce the comparison offline

The [call table](../../../../engineering/quartet/drafts/calls.csv) has one line per provider request. `job` identifies the fresh execution, `provider_arm` the source of the reply and `execution_differs` a discrepancy in status, attempts or native wins. The [summary](../../../../engineering/quartet/drafts/summary.json) preserves input file hashes, every study, every suggestion, the length groups, trial totals and paired counts. Run the following in a checkout with the [locked dependencies](../../../DEVELOPMENT.md#install). The first command recalculates both files and compares their bytes.

```sh
uv run --locked --offline python -m quartet.prompt_audit
uv run --locked --offline python -c 'from quartet.drafting import power
for p in (0.01, 0.02):
    print(p, 2*p, power(p, p)["independent"]["probability"])'
uv run --locked --offline python -m pytest -q tests/test_quartet_prompt_audit.py
```
