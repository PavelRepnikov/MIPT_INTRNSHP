# Give the agent evidence of changing grip error

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Diagnostic plan](README.md) · [Prototype](../../../../studies/report/entry_feedback.py) · [48 example additions](../../../../studies/report/feedback/results/examples.json) · [All results](../../../../studies/report/feedback/results/summary.json)

**A correction learned from the other starts helped. The current wrist image was substantially more accurate.** We measured the peg tip relative to the opening before the first placement command on the original search starts. The median error was 6.47 mm using the grip at pickup, 4.98 mm with a constant correction learned from other starts, and 1.52 mm with the wrist image. These are position errors. The experiment makes no new observation of insertion success.

## Why this matters for search

The [earlier prompt](../../../../src/search/model.py) already describes the tracker and reports the nearest measured target offset. It does not show the discrepancy between the rigid pickup estimate and the wrist fit at the same instant just before placement. A coding agent that sees one miss may add a fixed offset. The adjustment can vary between otherwise similar attempts, even before the placement code begins.

For example, the first parent in the archive entered placement after 61 commands on all eight starts. The estimated change in vertical tip position ranged from −37.4 to −0.7 mm. The lateral change ranged from −4.4 to +1.4 mm. Both estimates use the same measured opening. The [prototype](../../../../studies/report/entry_feedback.py) takes typed public observations and adds the following text to a **local copy** of a placement request.

> Before the first placement command, in the previous trial order, each bracket gives [elapsed steps, change in Y, change in Z] or a missing reason. Signed changes in mm are the peg tip from the wrist image minus the tip from the pickup grip assumed rigid, along the measured opening's Y and Z axes. Both are estimates. A difference is not a target or a command. [61 -3.2 -1.2] [61 -4.4 -5.2] [61 +1.4 -0.7] [61 +0.2 -37.4] [61 -0.9 -4.3] [61 -0.6 -0.8] [61 -0.8 -4.1] [61 +0.8 -8.2]

An occlusion appears as a missing reason such as `[48 occluded]`. It never becomes a zero correction. The JSON file retains job and slot identifiers outside the text to locate the source proposal. The prompt addition contains no run IDs, reset IDs, absolute positions, private poses, labels of which measurement is better, or instructions for how to move.

## Comparing the predictions

For each of 48 placement parents, hold one start out of the calibration. Estimate a two-dimensional adjustment from the coordinate-wise median of wrist minus rigid across the other measured starts of the same program. Add this to the rigid prediction on the omitted start. Only after constructing all three predictions does the [scorer](../../../../studies/report/feedback_check.py) read the physical tip offset. This holds a start out of the offset estimate. The programs themselves come from searches using all eight starts.

| Prediction | Median error | Within 3 mm | Mean error with equal search weights |
|---|---:|---:|---:|
| Unchanged pickup grip | 6.47 mm | 80 / 259 | 10.71 mm |
| Constant learned from other starts | 4.98 mm | 106 / 259 | 8.53 mm |
| Current wrist image | 1.52 mm | 253 / 259 | 1.54 mm |

The image was closer than the fixed adjustment in 229 comparisons, worse in 30, with a median paired decrease of 3.66 mm. It also had a lower mean error in all 19 [comparable searches](../../../../studies/report/feedback/results/searches.csv) after averaging starts within parents and parents within a search. These searches represent only 19 of 30 phase-only repetitions. Ten never requested a placement mutation. One provided no usable comparison. Across 384 parent and layout pairs, 53 had unverified transport, 53 had an occluded fit and 19 lacked an observed grip. The 259 measurable observations covered 46 of 48 parents.

| Search start in panel order | Pairs | Image closer | Rigid median, mm | Constant median, mm | Wrist median, mm |
|---|---:|---:|---:|---:|---:|
| 1 | 32 | 26 | 3.03 | 5.05 | 2.12 |
| 2 | 31 | 29 | 7.73 | 6.00 | 1.32 |
| 3 | 37 | 33 | 4.39 | 10.23 | 1.33 |
| 4 | 15 | 15 | 32.44 | 19.24 | 1.26 |
| 5 | 39 | 35 | 11.12 | 5.22 | 0.78 |
| 6 | 43 | 37 | 4.98 | 3.33 | 1.77 |
| 7 | 34 | 26 | 3.69 | 1.94 | 1.72 |
| 8 | 28 | 28 | 15.47 | 3.85 | 1.42 |

Requiring at least **three other measured starts** retained 235 comparisons in 38 parents and 17 searches. Median errors were 5.85, 4.11 and 1.51 mm respectively. The image beat the fixed adjustment 207 times and lost 28. The direction held in all 17 search means. The same eight layouts, shared pickups and related programs recur. [Original sensitivity checks](../PEG_RESULTS.md) show how often the action histories recur. Stronger calibration methods and programs generated from new prompts remain untested.

## Can this fit into a real request?

We reconstructed the 110 phase-only placement mutation requests and inserted just the additional observation block before the signature instruction. Removing the block reproduced each request body byte for byte. The original model settings, output token limit and remaining contents were unchanged. Added length ranged from 471 to 539 bytes, with a median of 485. All 110 [hypothetical requests](../../../../studies/report/feedback/results/bytes.csv) fit the study's 65,536-byte cap. The largest was 30,422 bytes. These counts do not estimate completion length, API cost or generation quality.

No message was sent and no controller, study request or result changed. A new search should compare the same mutation permissions and budgets with and without this evidence. In particular, count how often a model both preserves pickup and discovers a useful correction in an independent search. Blindly applying the reported difference would conflate an estimate of where the tip is with the action needed to seat it.

## Reproduce the comparison

The first command uses the published data. The second additionally checks the 110 serialized request bodies after [restoring the main journal](../REPRODUCTION.md). Both operate offline.

```bash
uv run --locked python -m report.feedback_check --verify
uv run --locked python -m report.feedback_check --verify --journal
```

[All omitted-start errors](../../../../studies/report/feedback/results/comparisons.csv) · [Source measurements](../../../../studies/report/results/peg-signal/samples.json) · [Checks of the information boundary](../../../../tests/test_entry_feedback.py)
