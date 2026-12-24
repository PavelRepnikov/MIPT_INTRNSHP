# How often does a search get stuck on one proposal?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

This is a post hoc audit of the [search proposals](results/registered/proposals.csv). It uses search scores only. The [trace](../../../studies/report/results/repairs/attempts.csv) has one row per charged repair and the [summary](../../../studies/report/results/repairs/summary.csv) separates attempts from model requests.

## What counts as a repair?

After the three founders, the [scheduler](../../../src/search/population.py) gives priority to the previous slot if it was invalid, a duplicate or failed in the policy on every layout. Repair consumes the next proposal slot. Another such result triggers another repair. A failed edit keeps its original anchor and edit permission. An interrupted simulation does not trigger a retry. The fresh control never retries.

There were 260 editing searches and 1,820 slots after initialization. **302 slots went to repair**, comprising 163 live requests and 139 uses of shared responses. They formed 182 sequences in 136 searches. Every retry had at least one earlier program eligible for the archive. Eligibility requires an evaluated program and does not guarantee a successful pickup.

| Task | Repair slots / available | Evaluated repairs | Search wins | Searches using all seven slots on one repair sequence |
|---|---:|---:|---:|---:|
| Peg insertion | 145 / 840 | 76 | 1 | 4 / 120 |
| Procedural kits | 109 / 840 | 71 | 9 | 0 / 120 |
| ToolHang | 48 / 140 | 11 | 0 | 5 / 20 |

The nine longest sequences came from **three matched groups**. In peg repetition 13, all four editing methods spent the remaining budget on incomplete answers after founder 3 reached the output cap. In ToolHang repetition 3, all four methods kept failing inside the policy. In ToolHang repetition 5, unrestricted editing produced one duplicate and six policy failures. The same scheduler and shared starting populations can cause several methods to stall together.

## What did later retries produce?

| Consecutive attempt | Slots | Live requests | Evaluated | Search wins | On a winning proposal path |
|---|---:|---:|---:|---:|---:|
| First | 182 | 101 | 127 | 5 | 14 |
| Second | 47 | 28 | 23 | 4 | 4 |
| Third | 22 | 13 | 3 | 1 | 1 |
| Fourth through seventh | 51 | 21 | 5 | 0 | 0 |

An evaluated repair can have zero wins. A slot on a winning path either won on at least one search layout or was an ancestor of such a proposal. We follow parent links including rejected attempts. This records how proposals were reached. The final source need not contain code from the failed attempt. Wins count successful search episodes and can include multiple layouts for one program. Shared responses give dependent observations.

The 73 slots beyond two retries include 25 of the 140 ToolHang opportunities. There is also a cost to abandoning a repair. In kit repetition 21 the third retry by phase-only editing became a working program with a search win. No change to a later decision can be scored from these data. Searches reaching a fourth attempt have already failed three times, and there are fewer remaining slots in which a useful descendant could appear.

**Next development comparison.** After two consecutive unsuccessful repairs, sample an eligible parent from the existing archive and request a new edit. Fall back to an independent proposal if the archive is empty. Compare against the original scheduler at ten slots with the same founders. Count independent searches finding a native win, lost recoveries, distinct action histories and the score of the finally selected program on new layouts. Treat the threshold as a hypothesis suggested by this audit.

## Reproduce

From the repository root, the [audit](../../../studies/report/repair_chains.py) checks schedule order, parent links, trigger statuses, available alternatives and both published tables without a simulator.

```bash
uv run --locked python -m report.repair_chains --verify
```
