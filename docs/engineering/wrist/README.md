# Can camera feedback improve autonomous peg insertion?

[Read the paper](pilot.pdf) · [Explore the searches](index.html) · [Results and next experiments](RESULTS.md) · [Reproduce the study](REPRODUCTION.md) · [Original assignment report](../../studies/report/final.pdf)

**One search accounts for the advantage.** DeepSeek generated and revised programs for the Panda in ManiSkill. In one method, placement revisions showed the coding agent the difference between the camera estimate and the position predicted from pickup, or a reason the measurement was unavailable. The robot's sensors and control API stayed the same in all methods. Across 40 matched groups, mean success with wrist feedback exceeded that of phase-only edits by **0.44 percentage points**. The paired 95% interval runs from −0.70 to +1.58. Both approaches solved at least one new layout in the same five groups. The result is inconclusive.

| Ten proposals per search | Native wins on 45 new starts × 40 searches | Success | Searches with at least one win |
|---|---:|---:|---:|
| B · Phase-only edits | 10 / 1,800 | 0.56% | 5 / 40 |
| W · Wrist feedback in placement edits | 18 / 1,800 | 1.00% | 5 / 40 |
| E · Fresh program draws | 20 / 1,800 | 1.11% | 10 / 40 |

**Choosing among four searches helped in this pool.** We chose edits if one of the first three programs reached placement on at least two starts and fresh drafts otherwise. In a later [transfer experiment](index.html?spend=4#deployment), choosing one program by validation from four such searches reached 5.26% expected success on 128 new starts, compared with 3.19% for the same mix assigned at random. Two groups supplied 91% of the difference. The [median selection](planning/README.md) won only once in 128 starts, both under this rule and with four fresh searches. This check held the programs fixed, so the estimate does not describe uncertainty over fresh model draws.

**The camera can also reveal when the peg stops.** On the [recorded validation starts](progress/RESULTS.md), tracking the tip in consecutive frames detected 485 of 705 episodes with limited forward movement, compared with 309 using tool travel. This retrospective warning would have reached 15 of 40 groups on the first placement edit. DeepSeek never saw this warning.

These are separate development results. The [earlier multi-task study](../../studies/report/results/README.md) remains closed. Both studies involved rare successes. Neither establishes that the search reliably solves peg insertion.

## Follow one discovery

Extract the review copy or use the checkout. Open the links in a local browser. All interactive views work offline. The videos need the adjacent `videos` directory.

1. In [repetition 17, slot 6](index.html?rep=17&arm=wrist&slot=6#search), compare the first pair of edits that received different evidence. The two searches had the same parent. The wrist estimate was readable on six of its eight search starts.
2. Follow the [selected revision in slot 9](index.html?rep=17&arm=wrist&slot=9#proposal). It adjusts the target while advancing. Compare the search measurements, code and validation choices. It won 11 of the 45 assessment starts.
3. Inspect [the tracker intervention](index.html?film=full-only#replay). The two variants share the same starting layout. Move to the first unequal command and step through the peg's distance to the scoring region. [The reverse outcome](index.html?film=hidden-only#replay) shows a case where reading the estimate hurt.
4. In [repetition 18](index.html?rep=18&arm=wrist&slot=7#proposal), the model computes a corrected position but sends the ordinary one. In [repetition 38](index.html?pair=wrist-fresh&rep=38&arm=fresh&slot=9#search), fresh draws found useful tracker code after both editing methods exhausted their slots on incomplete proposals.

## How to read the other comparisons

| Question | Decision or diagnostic | What the observations can tell us |
|---|---|---|
| Did the prompt improve discovery? | [Registered W minus B](PROTOCOL.md) | Compare all 40 search pairs, including searches without a placement edit. |
| Did the code act on the estimate? | [Selected programs](../../../engineering/wrist/probe/results/programs.csv) and [full eligible archive](archive/PLAN.md) | On 32 separate starts, hide only the return of a direct tracker call during placement. |
| Did validation overlook useful programs? | [Screening](screening/PLAN.md) | Compare choices on the first 20 diagnostic starts and score them on the remaining 12. |
| When should the agent invest in edits? | [Founder decision](allocation/PLAN.md) | Apply a fixed threshold to the first three programs. Compare the result to the same mix of edit and fresh searches. |
| Can extra search budget help? | [One to eight independent searches](index.html?k=4#budget) | Use the original validation scores to deploy one program. The estimates reuse the same 40 groups. |
| Does combining the two decisions transfer? | [New layouts](index.html?spend=4#deployment) | Evaluate the previously selected programs on 128 new starts. This follow-up holds generation fixed. |

The [chronology](REPRODUCTION.md#how-collection-was-ordered) distinguishes the original pilot, analyses fixed during collection and later questions. The [collection notes](NOTES.md) document incomplete programs and a correction to the code ancestry analysis.

## Check the evidence

At the repository root, `python -m wrist.check` recomputes the primary comparison from the published tables with NumPy and SciPy. The [full audit](REPRODUCTION.md) restores the original sealed records and reconstructs the decisions. It needs no model key. Re-executing the programs requires the separate simulator environment.

* The [registration](registration.json), [proposal log](../../../engineering/wrist/results/slots.csv), [searches](results/runs.csv), [checkpoints](../../../engineering/wrist/results/checkpoints.csv), [selections](../../../engineering/wrist/selection.json) and [assessment rows](results/trials.csv) give every denominator.
* The [first different requests](../../../engineering/wrist/detail/results/first.csv), [placement authors](../../../engineering/wrist/detail/results/paths.csv), [sensor observations](../../../engineering/wrist/results/samples.csv) and [changed commands](../../../engineering/wrist/results/motions.csv) explain how the prompt could affect an outcome.
* The [trajectory replay](geometry/PLAN.md), [check of public progress warnings](progress/RESULTS.md), [program and observer checks](replication/PLAN.md), [illustration rule](EXAMPLES.md) and [repair audit](retries/README.md) distinguish physical behavior, reproducibility and proposals for future improvements.
