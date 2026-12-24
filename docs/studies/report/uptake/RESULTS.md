# Which generated programs used a new estimate of the peg?

[Original design](README.md) · [Inspect all 60 archives](../race/index.html?run=17&measurement=1#measurement) · [Paired estimates](../../../../studies/report/uptake/results/summary.json) · [Selected-program experiment](../refit/RESULTS.md)

**Both search methods called the tracker during placement in 19 of 30 searches. Only four phase-only searches produced any program with a net gain from the measurement.** All four had already selected a program that benefited. The unselected programs add examples of useful code and regressions within those same lineages. They supply no additional successful lineages on this panel.

We froze all evaluated proposals from the phase-only (B) and fresh-sampling (E) peg archives. Each received the same 40 development starts used in the [validation comparison](../race/RESULTS.md). We compared the recorded program with an otherwise identical one that computes the same direct `robot.track_peg` calls during placement but returns `None`. Earlier observations and the aperture estimate remain available. No manually written insertion, new program request or controller tuning enters the comparison.

## Following the measurement through a search

| Method and counting unit | Total | Call present | Motion changed | Net gain | Gain of at least four |
|---|---:|---:|---:|---:|---:|
| B proposals | 260 | 84 | 64 | 12 | 9 |
| E proposals | 242 | 30 | 6 | 0 | 0 |
| B archives | 30 | 19 | 16 | 4 | 4 |
| E archives | 30 | 19 | 5 | 0 | 0 |
| B originally selected programs | 30 | 8 | 7 | 4 | 4 |
| E originally selected programs | 30 | 5 | 3 | 0 | 0 |

An archive counts once if any program meets the criterion. A net gain means more native wins with the measured position available. It can coexist with losses on individual starts. An unchanged transcript can reflect an unused value, an unexecuted path, an absent estimate or a fallback with the same commands.

The [complete search table](../../../../studies/report/uptake/results/jobs.csv) gives a difference of **+13.33 percentage points** in the chance of observing a beneficial program in B versus E, with a nominal paired interval of +0.42 to +26.24. Increasing the threshold to four net wins leaves the same searches. The difference in the fraction of archives with changed motion was +36.67 points, with an interval of +13.70 to +59.63.

Only four paired searches favor B for the primary diagnostic, with 26 ties and none favoring E. Under a symmetric sign model for the four nonzero pairs, both extreme outcomes together have probability 2/16. This additional check illustrates the fragility of the nominal interval. The equal-weight average over **all** proposals within each search gave +1.04 points for B minus E in the effect of withholding the estimate, expressed as full minus hidden success (−0.01 to +2.09). These are exploratory observations conditional on the original search pool.

### Which programs improved?

| Phase repetition | Slots with a net gain | Original selection | Wins full / hidden for that selection | Another result in the archive |
|---|---|---:|---:|---|
| [7](../race/index.html?run=7&measurement=1#measurement) | 6, 7, 10 | 7 | 14 / 1 | Slot 9 retained the call but lost its only masked win. |
| [17](../race/index.html?run=17&measurement=1#measurement) | 5, 7 | 5 | 19 / 3 | Slot 7 matched the same native counts. |
| [21](../race/index.html?run=21&measurement=1#measurement) | 9, 10 | 9 | 14 / 1 | Slot 10 kept the call but won just three starts with it. |
| [24](../race/index.html?run=24&measurement=1#measurement) | 6, 7, 8, 9, 10 | 7 | 7 / 0 | The slot 9 placement revision won 16 with the measurement and one without it. |

The other 26 phase searches and all 30 fresh searches had zero net change in every proposal. Slots in this table share ancestors. The unit of evidence for discovery is a whole search. In particular, five beneficial programs in repetition 24 represent one search.

## What changed on the robot?

Count only proposals with a direct call in placement. The final row counts shared sources once. Pairs compare the same program and scene with the measurement available and hidden, respectively.

| Group | Assignments | Commands changed | Changed without faults | Native wins | Faults | Lifts | Entries | Full only / hidden only |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 3,360 | 1,558 | 1,545 | 121 / 12 | 146 / 133 | 2,988 / 2,988 | 951 / 772 | 114 / 5 |
| E | 1,200 | 179 | 179 | 4 / 4 | 38 / 38 | 775 / 775 | 211 / 207 | 0 / 0 |
| Distinct sources | 4,320 | 1,679 | 1,666 | 125 / 16 | 146 / 133 | 3,587 / 3,587 | 1,120 / 937 | 114 / 5 |

There were no lost assignments. None of the 114 full-only wins ended in a runtime error when the estimate was withheld. Changed commands alone are insufficient. E changed 179 action sequences without changing a single native outcome.

## What did the model do in the revisions?

The [109 evaluated placement revisions](../../../../studies/report/uptake/results/edits.csv) in B compare each child with its immediate parent on all 40 starts. Repeated edits of one parent count it again. The last column subtracts the change without the estimate from the change with it.

| Call in child | Edits | Searches | Full parent → child | Hidden parent → child | Difference of changes |
|---|---:|---:|---:|---:|---:|
| Introduced | 34 | 14 | 3 → 53 | 3 → 5 | +48 |
| Retained | 34 | 10 | 99 → 68 | 7 → 7 | −31 |
| Removed | 0 | 0 | — | — | — |
| Absent in both | 41 | 14 | 2 → 3 | 2 → 3 | 0 |

Five of 34 edits that introduced the measurement had a positive difference of changes. Of the 34 that kept it, two improved that difference and four made it worse. An edit changes more than one line. The table cannot attribute the entire revision to the call. It suggests two questions for an agent. When does the observation reveal that the grip estimate is wrong? Which earlier wins disappear when the agent changes how it uses a working estimate?

## Evidence and budget

We reused 17,080 original peg runs covering 427 distinct programs. The 108 distinct modified versions required **4,320** additional runs, 428,396 commands and 1,394.8 active seconds. The [ledger](../../../../studies/report/uptake/evidence/development.json) contains the additional executions. The [paired records](../../../../studies/report/uptake/results/pairs.csv) bind each to the original [validation trials](../race/results/trials.csv). The [program table](../../../../studies/report/uptake/results/programs.csv) includes discarded proposals and programs with unchanged code. We verified identical initial observations and physical states along each pair's common commands.

[Reproduce the comparison](../REPRODUCTION.md#does-the-held-peg-estimate-help-outside-the-selected-programs) · [Measure the wrist estimate's accuracy](../PEG_RESULTS.md) · [What to test next](../IMPROVEMENTS.md)
