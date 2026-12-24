# Can a coding agent discover a correction from its own wrist camera?

**Prospective development pilot, 16 December 2026 UTC.** This round follows the [original experiment](../../studies/report/results/README.md) at `9f48366`. Its scores stay closed. The [calibration study](../../studies/report/feedback/RESULTS.md), [paired intervention](../../studies/report/refit/RESULTS.md) and [planning calculation](../../studies/report/next/RESULTS.md) motivated this design. We have seen those results. All proposals, request budgets and search, validation and assessment panels in this pilot are new.

## Research question

The measured grip can change between pickup and placement. If the coding agent sees the discrepancy between the rigid prediction and the current camera fit, will more of its autonomous searches find an insertion program that transfers? A few successful runs could raise the average without making discovery common. We will measure both.

The primary prediction is higher **mean native insertion success** in the feedback arm than in phase-only evolution. A difference of five percentage points would be useful on our previous scale. The pilot estimates changes and tests feasibility. The available data do not establish power for a new prompt. There is one task and one set of shared layouts per stage.

## Comparison

Use the original `PegInsertionSide-v1` environment and a Panda arm with RGB-D, joint sensing and the original helper API. These are three methods in every matched repetition.

| Arm | First three proposals | Seven remaining slots |
|---|---|---|
| B · Phase | Common initial programs | Existing phase-only edits and repairs |
| W · Wrist feedback | Same | Same procedure with a measured discrepancy in placement requests |
| E · Fresh | Same | Independent initialization requests without previous outcomes |

Keep the original DeepSeek model, sampling settings, prompts, isolation, parent ranking, two elites, phase permissions, validation and scoring. No solved program is supplied. The robot API already exposes `robot.track_peg` in all arms. The intervention changes what **the coding agent** sees when deciding how to revise code. It supplies neither a controller nor a new sensor to the executing program.

Each repetition has an independent search seed and model draws. Within a repetition share the exact three founder replies. B and W also share later replies while their full request and history are identical, following the [runtime amendment](../../../src/collection/amendment.py). Each arm is charged its own proposal and eight search opportunities even on a shared reply. E draws independently after the three founders. An earlier interruption or a difference in execution can separate histories. Execution still occurs separately in every arm. Log mismatched decisions and allow only the pre-existing common-prefix exception for time limits.

Use each of the six possible method orders once, shuffled, in each of six blocks of six repetitions. The last four orders form two reversal pairs. Each method precedes each other method exactly 20 times. This reduces bias from changes over collection time. It cannot remove model drift.

## What is observed

During **search only**, the [public observer](../../../engineering/wrist/capture.py) retains the input frame until the corresponding action is accepted. At the first placement command, use the grip and forward kinematics to predict the tip and independently fit it from the wrist image. Project both into the same observed opening frame. Compute the signed difference in millimeters, wrist minus rigid, along the opening's Y and Z axes. Measure this for all arms outside the policy callback time. On failed fits retain a reason. Missing positions never become a zero discrepancy. No action, simulator state, privileged pose, private milestone or layout identifier can enter the extra paragraph.

For every W request permitting only `place`, including a retry, insert the [tested wording](../../../studies/report/entry_feedback.py) before the final function signature. Use all eight observations of the original immutable edit anchor in search order. Even a panel of unavailable readings retains its missing reasons. Keep the existing trial feedback. The [analysis](../../../engineering/wrist/analysis.py) independently removes the paragraph and requires a byte-identical ordinary phase request given that history. All other requests must match the ordinary implementation without removal. A changed history can affect later parents, permissions and replies.

## Schedule and accounting

The [design code](../../../engineering/wrist/protocol.py) draws distinct IDs for the panels and search seeds using seed 2026121607. Exclude 0–127, the original task panels and search seeds, and the later camera cue, wide screening and transfer panels. The method order uses seed 2026121608. Within each stage all methods and repetitions face the same layouts. Every reset is checked for identical physical state and normalized public inputs. Check the original episode limits, worker limits and simulator metadata. Only layouts of the same accepted source can run concurrently in a stage.

| Resource | Allocation | Total |
|---|---|---:|
| Searches | 40 repetitions × 3 methods | 120 |
| Proposal slots | 10 per search | 1,200 |
| Distinct model reservations | At most 3 + 3 × 7 per repetition | 960 |
| Search assignments | 8 per proposal | 9,600 |
| Validation assignments | Leaders at slots 5 and 10 × 20 starts | 4,800 |
| Assessment assignments | 45 starts for each selected program | 5,400 |
| **Main simulator assignments** | **165 per search** | **19,800** |

Limit each request to 65,536 serialized bytes and 4,096 generated tokens. Total completion ceiling is 3,932,160 tokens. Count actual requests and usage separately from attributed charges. Log active time and recorded work. There is no interim success rule, early futility stop or replacement of failed searches. A duplicate, invalid answer, provider failure, oversize request or timeout spends its slot. Resume from the existing journal. Never repeat an uncertain request. If the model or machine changes or collection becomes infeasible, disclose that and retain every completed and missing attempt.

Finish and seal **all** searches before opening validation. Select the most native wins, breaking ties in favor of the later available checkpoint. Commit the 120 choices and stage seals before opening assessment. Count an empty selection as zero. Charge lost simulator attempts and keep the original interruption rules. A partial eight-layout search batch cannot be ranked. Missing or timed-out assessments score zero. Audits and follow-up diagnostics are separate work and cannot replace a score.

## Analysis before viewing outcomes

1. **Primary.** For each of the 40 matched searches compute 100 × (W wins − B wins) / 45. Average the 40 values with equal weight. Report the nominal two-sided 95% paired Student interval on these 40 values, all wins, ties and losses between searches, and the result of leaving out each repetition. On a constant contrast show the full bounded interval as in the original [inference code](../../../studies/study/estimates.py). The 1,800 positions per arm share programs and layouts.
2. **Sensitivity.** Report 10,000 paired resamples of whole repetitions and crossed resamples of whole repetitions and whole starts, using seed 2026121609 and the same weights across arms. Layout resampling scores the existing selections. It cannot account for new histories. Report the bounded range check too. Interpret sparse, concentrated changes cautiously, including when a bootstrap band collapses.
3. **Secondary.** Compare W with E and B with E. For each comparison report differences in the probability of at least one win and at least five wins out of 45. Also integrate best-so-far validation success at 0, 40 and 80 charged search assignments with straight segments and a zero origin. Divide area by 80. Treat all these contrasts as descriptive.
4. **Mechanism.** Report how many searches reach a placement edit, have usable measurements, issue a different placement command, retain lift, gain or lose search wins, keep the child in the archive, and select a program with positive validation and assessment performance. Distinguish an actual changed command from a longer identical prefix. Count direct calls to `robot.track_peg` inside `place` separately from observed benefit. Include failures, zeros and unexposed searches in the primary mean. Do not select a subset after observing an edit.
5. **Decision.** A positive point estimate with an interval spanning zero is inconclusive. An improvement confined to a few searches is a reason to test replication. If exposure is frequent but measured corrections fail to change motion or improve outcomes, examine the generated programs and their paired trials before choosing another prompt. Never use the pilot assessment as a fresh test for an improved agent.

## Separate check of reliance on the camera

Reserve 32 additional, disjoint layouts when registering this study. After sealing assessment, freeze the selected sources for all arms. For every distinct selection with direct `robot.track_peg` calls in `place`, use the original and the [existing removal intervention](../../../studies/report/refit_plan.py) returning `None` after evaluating each such call. Run each distinct source once per layout and reuse its outcomes when selections coincide. The worst case is 7,680 additional assignments, with zero new model calls. Keep the original program in the primary outcome regardless of the diagnostic result.

Report changes in actual commands, lifts, faults, native gains and losses. Programs with no targeted call contribute a structural zero to this removal contrast. Disclose unsupported rewrites separately. Count searches where the original has strictly more probe wins than the masked version. This tests reliance on a specific helper in selected code. It cannot identify what the model would have written under another prompt or cover indirect calls elsewhere. Use no manual motion changes. This analysis and all replays are outside the 19,800 primary assignments.

## Preflight

With archived replies and development IDs, a three-arm rehearsal paused after two proposals, resumed, selected and scored. Replaying all 120 search episodes independently at the known command ticks reproduced 71 measured observations, 21 missing grips, 15 missing openings, six occlusions and seven missing commands. These checks cover 11,790 actions. The fixture bank returns earlier completions regardless of the new wording. It cannot demonstrate efficacy.
