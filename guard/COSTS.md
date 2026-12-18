# Collection and verification costs

Two registered experiments used **60,672 original controller executions**, 5,874,843 commands and 20,591.46 active seconds (5.72 hours) on a single NVIDIA GeForce RTX 3060 Ti. The [fixed program](case/README.md) took 2.19 hours. [New proposals](RESULTS.md) took 3.53 hours, including 308 sensor-only survey resets. All 112 requests returned. The original runs had no interrupted attempts, replacements or lost outcomes.

## Original collection

| Stage | Assigned positions | Executed episodes | Commands | State hashes | Active seconds | Git receipt |
|---|---:|---:|---:|---:|---:|---|
| Fixed assessment | 24,576 | 24,576 | 2,367,804 | 2,392,380 | 7,875.28 | [897837d](case/assessment.json) |
| Survey | 308 resets | 0 | 0 | — | 48.77 | [54a72cb](panels.json) |
| Parent screen | 984 | 984 | 92,668 | 93,652 | 364.01 | [151574e](pairs.json) |
| Candidate scoring | 1,344 | 1,112 | 103,062 | 104,174 | 790.74 | [a022ea7](deployment.json) |
| Main assessment | 47,600 | 34,000 | 3,311,309 | 3,345,309 | 11,512.67 | [471d358](assessment.json) |

Active time uses the journal timers. It excludes time between stages and the verification work below. Each completed episode contributes a reset state and a state after every command. There were eight collection workers. Summing individual episode elapsed times would count overlapping work.

* **Model.** The 56 pairs used DeepSeek Flash with thinking disabled, temperature 0.5 and at most 4,096 generated tokens per call. Each instruction used 404,636 prompt tokens. Output used 33,771 tokens under Open and 36,224 under Focused. Across both, that is 809,272 input tokens, 69,995 output tokens, 2,980,904 request bytes and 265.55 provider seconds inside candidate scoring. We report tokens as recorded by the provider. No monetary cost was inferred.
* **Scoring.** The 11 unchanged Open replies consumed eight starts each in two selection rules, while the seven unchanged Focused replies consumed eight each. This accounts for all 232 unused positions. The other 94 replies generated 139 candidate executions of eight starts each. [The prefix table](progress.csv) charges the actual requests and evaluations by rule. Open and Wrapped share calls.
* **Held-out comparison.** Eleven programs required four distinct executables and three required two. Sharing byte-identical policies within each parent saved 13,600 physical trials (28.57% of assignments). Every rule still had 9,520 positions. No saved trial bought extra layouts or model calls. The [physical assessment table](results/test.csv.xz) has one entry per execution. The [deployment map](deployment.json) identifies the policy digest assigned to each rule.
* **Reset equality.** Eight fixed assessments, one revision execution and 49 main assessments had one RGB channel differ by one level on a fresh render. The registered comparison permits up to eight such roundings and no differences to depth, joints or calibration. All controllers received exactly the saved bytes. The survey, main assessment and fixed assessment shared no physical layouts. The historical control group is deliberately reused from the earlier studies.

## What did a more reliable controller cost?

| Rule | Actions over 9,520 assignments | Additional actions vs original | Total policy seconds |
|---|---:|---:|---:|
| Original | 892,958 | — | 2,360.47 |
| Open | 930,249 | 37,291 | 2,485.64 |
| Post | 930,249 | 37,291 | 2,651.88 |
| Wrapped | 930,249 | 37,291 | 2,651.88 |
| Focused | 940,431 | 47,473 | 2,705.22 |

These rows include shared observations and should never be summed for an experiment total. Eliminating errors often means acting longer. Focused used **5.32% more commands** than the originals for the same insertions. The comparison between Post and its assigned source used 7,480 separately executed pairs with the same motions. Median policy time changed by +23.59 ms per episode, with a mean of +24.78 ms. For the fixed case, the median change was +0.024 ms and the mean was −0.125 ms. Each guard invokes the estimator once. Differences in block order and machine load also affect these observations.

## Separate work

The key-free rehearsal ran eight survey resets, eight parent trials, 48 revision trials and 24 assessment trials. It used 5,545 commands and 61.01 active seconds. It included a controlled pause and resume. No rehearsal record contributed to either experiment.
