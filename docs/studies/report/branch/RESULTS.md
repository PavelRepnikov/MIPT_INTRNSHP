# Which searches should get seven more edits?

[Read the design](README.md) · [Check the founder counts](../../../../studies/report/branch/choices.csv) · [Compare every pair](results/pairs.csv) · [Inspect all estimates](../../../../studies/report/branch/results/summary.json)

**An early placement signal identified a promising allocation on peg insertion.** On the [200 new starts per task](../portability/README.md), spending the seven remaining slots according to this signal scored 3.16%. Randomly assigning the same number of editing continuations within each task would average 2.48%. Simply editing on peg and sampling fresh on kits scored 2.96%. Two peg searches supplied the entire gain over that task preference, offset by three fewer kit wins.

This is a post hoc comparison of **existing** search trajectories. We saw earlier task results before specifying the question. We committed the [rule](README.md) in `4a9dff8` and [all 60 decisions](../../../../studies/report/branch/choices.csv) in `a7bd744` before collecting these new assessments. No outcomes here influenced the original proposal generation, screening or test scores. No new model requests or simulator trials were needed for this analysis.

## Make the decision after the founders

Each matched pair had three initial model replies in common. If **one** phase founder reached placement on at least two of eight search layouts according to the public observer, use the whole B continuation, including its repair attempts. Otherwise use the whole E continuation, which takes seven fresh draws. Unavailable programs carry no evidence of arrival. Two isolated arrivals by different programs do not qualify. Only the first three slots enter the rule.

The rule allocated edits to 22 peg and six kit searches. Its random comparison uses the same counts, chosen independently within each task without seeing the signal. The task preference was suggested by earlier results and uses 30 editing continuations. Always editing uses 60.

Under Two, each continuation takes its original two checkpoint leaders through the fixed 40-assignment validation comparison. Both screening directions are assessed on the same 200 new starts. A choice repeated in both directions counts twice. The 60 search pairs give 24,000 positions per strategy, with shared physical executions. All five alternatives draw from the same sealed [transfer records](../../../../studies/report/portability/results/trials.csv).

| Continuation strategy | Peg / 12,000 | Kits / 12,000 | Combined / 24,000 | Native rate |
|---|---:|---:|---:|---:|
| Always B | 454 | 187 | 641 | 2.67% |
| Always E | 72 | 257 | 329 | 1.37% |
| B on peg and E on kits | 454 | 257 | 711 | 2.96% |
| Same number of B choices, assigned randomly (mean) | 352.13 | 243 | 595.13 | 2.48% |
| **Use the founder observation** | **504** | **254** | **758** | **3.16%** |

### What the signal distinguished

The rows below sum outcomes for both options within the same groups. B and E refer to complete continuations. The observation rule chooses the bold entry.

| Task | One founder arrived twice? | Search pairs | B wins | E wins |
|---|---|---:|---:|---:|
| Peg | Yes | 22 | **454** | 22 |
| Peg | No | 8 | 0 | **50** |
| Kits | Yes | 6 | **79** | 82 |
| Kits | No | 24 | 108 | **175** |

On peg, the rule retained every B success. The fresh samples in repetitions 1 and 5 supplied 16 and 34 wins on the scored positions, respectively. In repetition 5, founders 1 and 3 each arrived **once**. Combining their counts would obscure the lack of a repeatable approach. The rule also missed 20 net wins available from fresh sampling in repetitions 4 and 10. On kits the six pairs assigned to editing did slightly worse than fresh sampling in aggregate. The signal cannot establish which individual edit to make or whether a particular continuation will be successful.

## How unusual is this score for the same mix?

There are 5,852,925 ways to choose 22 peg pairs from 30 and 593,775 ways to choose six kit pairs. We counted all 3,475,320,541,875 combinations exactly by accumulating the integer score differences for subsets of each size. Both directions and all starts of a search move together.

| Screen | Group | Score gain over random, pp | Range omitting one repetition, pp | Random scores below / tied / above the rule |
|---|---|---:|---:|---:|
| Two | Peg | +1.266 | +0.892 to +1.368 | 97.250% / 1.275% / 1.475% |
| Two | Kits | +0.092 | −0.015 to +0.135 | 72.765% / 1.578% / 25.658% |
| Two | Both | +0.679 | +0.499 to +0.740 | 98.356% / 0.114% / 1.530% |
| Race | Peg | +1.412 | +1.049 to +1.549 | 95.178% / 1.275% / 3.547% |
| Race | Kits | +0.248 | +0.131 to +0.288 | 85.278% / 1.193% / 13.528% |
| Race | Both | +0.830 | +0.661 to +0.905 | 98.222% / 0.114% / 1.664% |

These fractions describe the observed tasks, archives and layouts conditional on the fixed count of editing decisions. They are **not a significance test** for independent searches. The ranges recompute the mix separately for each omission. No missing transfer outcomes affect the differences. Both founder views produced the same decisions. In kit repetition 26 a third founder was interrupted in B and evaluated in E. Removing both tasks in that repetition gave +0.716 points under Two and +0.877 under Race.

The alternative Race screen also spends 40 assignments but tests every available program on at least four starts. With Race the founder rule scored 930 of 24,000 (3.875%), compared with 730.73 expected under the same random mix, 739 for B, 430 for E and 878 for the task preference. Reusing the same programs and starts makes these sensitivities dependent.

## Generation cost and the next test

Each comparison accounts for 600 proposal slots and 4,800 search opportunities. These are attributed costs from the archived replies, including the founders once per chosen search. Actual simulator attempts include interrupted calls.

| Strategy | Input tokens | Output tokens | Search attempts |
|---|---:|---:|---:|
| Always B | 2,949,603 | 1,073,588 | 4,311 |
| Always E | 1,011,200 | 1,809,247 | 3,953 |
| Task preference | 2,008,042 | 1,441,636 | 4,089 |
| Random mix, mean | 1,930,529.7 | 1,466,056 | 4,097.1 |
| Founder rule | 1,957,394 | 1,471,744 | 4,088 |

**Test the decision on new, independently generated searches.** The peg result suggests keeping revisions available when an approach repeats and trying new programs when none gets that far. The observed advantage over a task-only decision is just 47 of 24,000 positions, or 0.196 points. The kit result gives little reason to withhold fresh proposals. Keep the validation rule, prompts and budgets matched, and compare the observation policy with both a task preference and an allocation independent of the observation. Changing the feedback at the same time would make the cause of any gain harder to identify.

From the repository root, run `uv run --locked python -m report.branch_plan verify` and `uv run --locked python -m report.branch_eval --verify`. The [small-case tests](../../../../tests/test_branch_eval.py) check the reference distribution by exhaustive enumeration and cover repeated appearances of a missing execution.
