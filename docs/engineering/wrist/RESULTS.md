# What the peg experiments tell us

[Development paper](pilot.pdf) · [Interactive evidence](index.html) · [Protocol](PROTOCOL.md) · [Audit guide](REPRODUCTION.md) · [Earlier study](../../studies/report/results/README.md)

**DeepSeek discovered a useful correction in one search. The extra feedback did not increase the number of searches with a successful program at assessment.** Wrist feedback gained eight insertions in 1,800 positions over phase editing. One repetition gained ten, two lost one each and the other 37 tied. The [matched comparison](index.html?pair=wrist-phase#outcomes) makes this concentration visible.

## 1. What changed for a new search?

Each of 40 groups began with its own three DeepSeek replies, shared across methods within the group. Phase-only evolution (B) and wrist feedback (W) then revised code. W got the difference between a wrist fit of the peg tip and a rigid pickup prediction when editing placement. Fresh sampling (E) kept requesting complete programs. The [protocol and source hashes](registration.json) precede generation. There were ten proposal slots per search and identical measurement and scoring budgets. A model reply could be reused while the two editing histories agreed. Each search still paid for its slots and ran its own episodes.

| Method | Eligible proposals / 400 | Validation wins / 1,600 | Assessment wins / 1,800 | Rate | Searches winning ≥1 / 40 | Winning ≥5 / 40 |
|---|---:|---:|---:|---:|---:|---:|
| B | 323 | 0 | 10 | 0.56% | 5 | 0 |
| W | 326 | 6 | 18 | 1.00% | 5 | 1 |
| E | 301 | 7 | 20 | 1.11% | 10 | 1 |

The [120 committed selections](../../../engineering/wrist/selection.json) faced the same 45 new layouts. Native success is a binary simulator outcome. Both editing arms in repetition 38 had no eligible program and earned 45 zeros each. [Every assessment position](results/trials.csv) remains in the denominator.

| Difference in mean success | Percentage points | Nominal paired 95% interval | Better / tied / worse searches |
|---|---:|---:|---:|
| **W − B, primary** | **+0.44** | **[−0.70, +1.58]** | **1 / 37 / 2** |
| W − E | −0.11 | [−1.63, +1.41] | 3 / 28 / 9 |
| B − E | −0.56 | [−1.45, +0.34] | 3 / 29 / 8 |

These are differences across 40 matched searches. Treating the 1,800 positions as independent would ignore repeated programs and common layouts. The paired bootstrap for W − B gives [−0.22, +1.67] points. Resampling search groups and layouts together gives [−0.39, +1.94]. Both keep the programs fixed. The conservative bounded interval is [−42.50, +43.39]. With so few nonzero differences the nominal intervals merit caution. Omitting repetition 17 gives −0.11 points. The result is inconclusive, and the point estimate is well below the five-point target. See [all sensitivity estimates](../../../engineering/wrist/results/summary.json).

## 2. Did the signal reach a movement command?

The [first difference](../../../engineering/wrist/detail/results/first.csv) in each of 17 B–W pairs was the new paragraph. The other 23 histories stayed identical throughout. The two requests at each first difference had the same history and source. Deleting the paragraph recovers the B request exactly. After this point, each arm can receive different model draws and revise different parents.

| Event at that first request | B / 17 | W / 17 |
|---|---:|---:|
| Parent has a paired sensor estimate | 16 | 16 |
| Proposal is eligible | 17 | 17 |
| Introduces a direct tracker call into placement | 6 | 8 |
| Changes an actual placement command | 16 | 16 |
| Gains search wins on balance | 1 | 2 |
| Immediately kept in the elite pair | 14 | 14 |
| Supplies the placement function of the selected program | 2 | 2 |

Across all 75 W placement requests, 72 had at least one measurement. The 411 usable entries include repeated parents. Relative to the parent, 65 proposals changed a placement command, six increased search wins and four decreased them. Five selected placement functions came from a request with the paragraph, supplying 15 assessment successes. These are [code paths](../../../engineering/wrist/detail/results/paths.csv) selected by the search. Comparing only the exposed paths would drop many failures and condition on earlier progress.

### Was the tip estimate accurate?

We [replayed the search commands](replication/PLAN.md) and found the original pre-command frame from the recorded phase trace. The public observer reproduced every reading or missing reason. Only the evaluator used the simulated tip for scoring. We measured the Euclidean error in the two coordinates across the opening, in millimeters. The constant correction adds to the pickup prediction the median discrepancy along each axis on the **other** readable starts of that same proposal. This requires at least one other reading.

| Search records | Total | Measured | Comparable for all three | Rigid median | Constant median | Current wrist median | Wrist more accurate than rigid |
|---|---:|---:|---:|---:|---:|---:|---:|
| All search executions | 7,968 | 3,082 | 3,006 | 4.25 | 4.54 | 1.25 | 2,414 / 3,006 |
| Each source and start once | 5,128 | 2,115 | 2,070 | 4.65 | 4.77 | 1.24 | 1,702 / 2,070 |
| Parents used in W feedback | 280 | 186 | 185 | 4.43 | 4.93 | 1.20 | 158 / 185 |

Among the 185 comparable [parent readings](../../../engineering/wrist/replication/results/readings.csv), the current wrist estimate came within 3 mm in **184 cases**. The rigid prediction did so in 69 and the constant correction in 52. This is an error tolerance for a point, independent of how the peg is oriented. A tip estimate that accurate can still accompany a failed insertion. In these data a common offset across layouts was a poor substitute for measuring the peg again.

We counted each of the 35 reference parents once per W job. Reusing these parents explains why 186 readable observations supplied 411 entries in requests. These comparisons use the same eight search layouts and only 16 groups had comparable parent readings. They tell us about the measurement when available. They cannot establish its accuracy on a new task or the effect of showing it to the coding agent.

### A correction that worked and one that never reached the position command

In [repetition 17](index.html?rep=17&arm=wrist&slot=6#search), founder 2 already used the tracker. DeepSeek revised perception at slot 4. In the first placement edit, W had a usable reading on six of eight starts. The [selected lineage](index.html?rep=17&arm=wrist&slot=9#proposal) went from 0 to 0 to 3 to 4 to 5 search wins through slots 2, 4, 6, 7 and 9. The final code advances while correcting 70% of the measured transverse error, capped at 15 mm. It won 5/20 validation and 11/45 assessment starts. The corresponding B selection had 0/20 and 1/45. Both the motion plan and the way it used the measurement changed.

In [repetition 18](index.html?rep=18&arm=wrist&slot=7#proposal), the model assigned a corrected tool position to `corr_pos`. None of its movement calls used that variable. The rotation variable did reach the command. Removing the tracker return changed none of the 32 diagnostic trajectories. Both versions succeeded five times. A source containing a call, a controller acting on the reading and a score improvement are different observations.

### What happened when we hid the estimate?

On 32 disjoint diagnostic layouts we ran each selected program with a direct `robot.track_peg` call in `place` and a version returning `None` after each such call. This changes what the program can use during execution. The original prompt and choice remain fixed. The table covers only targeted selections. The denominator for each version is 32 times the number of such selections. Repeated sources share exact executions.

| Method | Targeted / 40 | Programs changing motion | Original wins | Hidden wins | Original only | Hidden only |
|---|---:|---:|---:|---:|---:|---:|
| B | 6 | 4 | 1 / 192 | 1 / 192 | 0 | 0 |
| W | 7 | 4 | 18 / 224 | 16 / 224 | 3 | 1 |
| E | 6 | 3 | 7 / 192 | 1 / 192 | 6 | 0 |

All three gains in W came from repetition 17 (11 versus eight). In the [first gain](index.html?film=full-only#replay), both programs reached the entrance at command 78. The original advanced another 71.23 mm and succeeded at command 89. The masked version advanced only 1.71 mm. Repetition 33 [lost one win](index.html?film=hidden-only#replay) (two versus three). All six gains in E came from [repetition 38](index.html?pair=wrist-fresh&rep=38&arm=fresh&slot=9#proposal). Seeing the sensor discrepancy during revision was unnecessary for this fresh program to discover how to use the tracker. None of these comparisons had a fault. See the [program scores](../../../engineering/wrist/probe/results/programs.csv) and [paired commands and outcomes](../../../engineering/wrist/probe/results/comparisons.csv).

### Did the peg reach the opening and keep advancing?

We chose the [physical replay](geometry/PLAN.md) after seeing outcomes. It reproduced 422,581 commands across 4,241 distinct trajectories, covering all 5,310 assessment executions and the 960 removal runs. The table counts only assessment failures with recorded actions. Distance is the smallest Euclidean gap from the post-command tip to the native success region anywhere in that episode.

| Method | Failures | Median closest gap | Within 5 mm | Depth larger than transverse shortfall | Entered but failed |
|---|---:|---:|---:|---:|---:|
| B | 1,745 | 101.90 mm | 0 | 1,685 | 388 |
| W | 1,737 | 102.47 mm | 0 | 1,677 | 377 |
| E | 1,780 | 99.01 mm | 7 | 1,736 | 500 |

These [distances](geometry/results/episodes.csv) describe where the tip stopped. They cannot establish why. A peg can stop short because of lateral misalignment, contact, slipping, the program or a late arrival. No partial distance counted as a success.

The [evaluator](../../../src/evaluator/simulator.py) marks entrance when the leading point reaches the front plane within the permitted transverse bounds. Success requires substantial further travel. Among 1,265 failures that entered, the median remaining horizon was 21 commands, the median initial depth shortfall was 85.04 mm and the median maximum further advance was just 1.43 mm. Even among 875 failures with at least ten commands left, 621 advanced at most 5 mm. The median for all 48 successes was 81.81 mm of further travel. See the [entrance rows](../../../engineering/wrist/progress/results/entrances.csv).

In [87 W diagnostic pairs](../../../engineering/wrist/geometry/results/camera.csv) with unequal commands, the original tip was closer to the centerline five commands into the divergence in 50 cases. It was closer to the whole scoring region in just 29. Looking at the best approach at any time gave 50 closer trajectories and 17 farther ones out of all 224 W pairs, including unchanged trajectories. A single measure of alignment can miss a loss of depth. We therefore [tested a possible public warning](progress/RESULTS.md) for commanded advance with little measured motion.

**The best movement measurement tracked the peg itself.** We compared public warnings against the evaluator's limited-travel event on the same five commands. On 9,984 deployment episodes, using the tool's advance gave 89.88% precision and 43.73% coverage. Using the peg tip whenever all six wrist frames had a fit raised them to **93.41% and 68.63%**. We then checked the same rule on 2,020 distinct validation recordings with known outcomes and newly extracted motion. Precision and coverage rose from 88.54% and 43.83% to 92.56% and 68.79%. The [exploratory comparison](progress/RESULTS.md#what-changes-if-the-camera-tracks-movement-directly) counts both gains and losses.

Only 15 of 40 search groups could receive this warning at their first placement edit. The [proposed wording](../../../engineering/wrist/tip_note.py) fit 143 of 153 archived requests, with nothing to report in the remaining ten. Neither the warning nor any private measurement went to DeepSeek. The calculation tests detection and availability. Whether it helps a coding agent remains open.

## 3. Did selection recognize useful code?

The [early and late leaders](../../../engineering/wrist/results/checkpoints.csv) were evaluated on the same 20 validation starts. Every early leader scored zero. There were 73 repeated leaders, 39 zero-score ties between different leaders, six strictly better late leaders and two searches with no program. All 118 real selections therefore came from the late checkpoint. All six selections with positive validation also won at least once on assessment. They supplied 21 of the 48 successes across the three methods. Another 14 selections succeeded at least once despite a zero validation score. This is a description of these panels. The checkpoints were fixed before scoring.

### How much better could selection alone have done?

The [catalogue](archive/PLAN.md) was fixed before validation and includes all 950 eligible proposals. On the 32 diagnostic starts, we ran 618 distinct originals plus 128 distinct versions with the tracker return hidden. The same source on the same layout has one recorded result across every use. The [archive](archive/results/programs.csv) includes all discarded proposals. Count a search once per column if any program in that set met the criterion.

| Method | A founder won | Any proposal won | Either leader won | Selected program won | Any won ≥5 | Selected won ≥5 |
|---|---:|---:|---:|---:|---:|---:|
| B | 2 | 6 | 5 | 5 | 1 | 1 |
| W | 2 | 5 | 5 | 5 | 2 | 2 |
| E | 2 | 10 | 9 | 9 | 1 | 1 |

If we knew all 32 scores before choosing a single program per search, we could raise the total from 13 to 15 for B, 20 to 23 for W and 25 to 28 for E, out of 1,280 each. This is a retrospective upper bound for **these programs and these starts**. It uses information a deployable selector cannot have. W lost one potential win in repetition 32 before validation and two in repetition 33 at validation. For B and E the missed wins occurred before validation. See [all search maxima](../../../engineering/wrist/archive/results/runs.csv).

The same pattern appears in actual dependence on the tracker. Across their whole archives, 18 B searches, 18 W searches and 25 E searches had a direct placement call. Hiding the return changed commands in eight, 11 and seven searches respectively. It reduced the number of successes for at least one proposal in **one B, two W and one E search**. Selection kept a net benefit in zero, one and one of those searches.

In 14 B and 21 W revisions the model added a direct tracker call where the parent had none. Hiding that return changed motion in 10 and 17 of those proposals. **None** had a net gain from the new call on this panel. The beneficial B and W examples occurred after further revision of code that already called the tracker. [W slot 9 in repetition 32](index.html?rep=32&arm=wrist&slot=9#proposal) is a useful counterexample to treating the first attempt as final. Slot 4 introduced tracking and tied its masked version. Slot 9 built on slot 4 and solved two starts against one with the return hidden. It missed both leader checkpoints. These very small counts support examining how the agent revises a measurement, with no causal claim about a new prompt.

### Would broader screening help at fixed cost?

The [screening comparison](screening/PLAN.md) used the first 20 diagnostic starts for selection and the last 12 only for scoring. Two gives 20 positions to each leader. Race gives four to each eligible proposal then divides the remainder between the leading two. Both charge 40 per search. All tests every eligible proposal on all 20.

| Method | Two wins / 480 | Race wins / 480 | Race choices changed | All wins / 480 | All screening positions |
|---|---:|---:|---:|---:|---:|
| B | 0 | 0 | 1 | 1 | 6,460 |
| W | 2 | 2 | 0 | 2 | 6,520 |
| E | 3 | 3 | 0 | 4 | 6,020 |

Each arm spent 1,600 screening positions under Two and Race. Every paired outcome tied. Averaging over all orders of the same 20 screening starts gives Race a difference of +0.04, 0.00 and +0.08 percentage points respectively. All used about four times the budget and gained two successes in total. The [choices](screening/results/choices.csv) and [estimates](../../../engineering/wrist/screening/results/summary.json) share data with the rest of the archive analysis. There are only five Two successes on this small panel.

## 4. How should the agent spend more search budget?

### Decide between editing and fresh generation

We [fixed the rule](allocation/PLAN.md) before viewing the new proposals and [committed the decisions](../../../engineering/wrist/allocation/choices.json) before validation. Invest in editing if **one** of the first three programs reached placement on at least two of eight starts. Otherwise use the fresh continuation. The decision assigned 23 groups to editing and 17 to fresh generation. The three views of the founders agreed.

Placement here is a [public observation](../../../src/search/repair/tracking.py) of the transported peg near the opening. A program can issue a placement command while still far from the opening. In 38 W groups at least one eligible founder issued such commands on two or more starts. Only 23 met the arrival rule. In [repetition 6](index.html?rep=6&arm=wrist&slot=1#search), founders 1 and 3 issued placement commands on six and eight starts respectively, with zero sensor-confirmed arrivals. The rule kept fresh draws. The [command log](../../../engineering/wrist/results/samples.csv) and [sensor counts](../../../engineering/wrist/allocation/choices.json) measure different events.

| Continuations | Rule wins / 1,800 | Rate | Expected rate with a random allocation of 23 edits | Gain in points | Random allocations tying or beating the rule |
|---|---:|---:|---:|---:|---:|
| B or E | 18 | 1.00% | 0.79% | +0.21 | 21.6% |
| W or E | 26 | 1.44% | 1.05% | +0.40 | 18.2% |

Relative to the same mix, omitting any one group left the advantage between +0.05 and +0.28 points for B or E, and between +0.13 and +0.48 for W or E. The [exact allocation counts](../../../engineering/wrist/allocation/results/summary.json) describe all 88,732,378,800 assignments conditional on these observed continuations. They give no new independent searches. Always drawing fresh programs yielded 20 wins. The W-or-E rule gained six against that baseline, while B or E lost two. Treat both rules as hypotheses.

### Spend the budget across independent searches

The [decision](pooling/PLAN.md) takes the program with the most validation wins from a uniform subset of distinct searches, breaking ties uniformly. The [probabilities](../../../engineering/wrist/pooling/weights.json) were frozen before assessment. Rates below use the original programs on all 32 diagnostic starts. The one-search rates differ from the main assessment because the starts differ.

| Method | One | Two | Four | Eight | Four minus one, points | Range omitting one group |
|---|---:|---:|---:|---:|---:|---:|
| B | 1.02% | 1.04% | 1.04% | 1.04% | +0.03 | [0.00, +0.03] |
| W | 1.56% | 2.56% | 4.49% | 8.28% | +2.93 | [+0.45, +3.05] |
| E | 1.95% | 2.51% | 3.61% | 5.77% | +1.66 | [+0.14, +1.80] |

Choosing among four costs 40 proposal slots, 320 search positions and 160 validation positions to deploy one program. Expected charged output tokens were 71,273 for B, 71,433 for W and 124,798 for E. B could only promote a real program over a missing one because all real validation scores tied. Dropping group 17 reduces W's gain to +0.45 points. Dropping group 38 reduces E's gain to +0.14.

For a pool of four W searches there is a 42.7% chance that at least one selected program solves at least one diagnostic start. Choosing by validation yields such a program 25.8% of the time. For E the two figures are 65.6% and 31.0%. The [91,390 possible subsets](pooling/results/budgets.csv) overlap. Their average describes how to spend more calls **in this pool**. The [omissions](../../../engineering/wrist/pooling/results/omissions.csv) show why fresh independent generation is necessary before forecasting a new study.

### Do the two decisions work together on unseen layouts?

This [follow-up](deployment/PLAN.md) was designed **after** the pilot assessment and the selected-program tracker check. We knew that repetitions 17 and 38 were unusually strong. We committed a [new panel and program probabilities](../../../engineering/wrist/deployment/plan.json) before collecting any of its outcomes. The 78 distinct earlier selections ran on 128 new starts, once per source and start. All 9,984 assignments completed. The rule selects one program before seeing a deployment layout. The table shows the expected success rate after averaging over possible decisions.

| Searches | Allocate between | Always edit | Always fresh | Founder rule | Random mix | Rule − mix in points | 95% layout interval |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | B or E | 0.74% | 1.31% | 1.29% | 0.98% | +0.31 | [+0.16, +0.46] |
| 1 | W or E | 1.25% | 1.31% | 1.80% | 1.27% | +0.52 | [+0.36, +0.70] |
| 4 | B or E | 0.76% | 2.72% | 2.62% | 1.62% | +1.00 | [+0.60, +1.43] |
| **4** | **W or E** | **3.56%** | **2.72%** | **5.26%** | **3.19%** | **+2.07** | **[+1.53, +2.62]** |

The bold row is the main comparison in this follow-up. Both rules give 23 of the 40 groups to W and 17 to E. A four-search draw incurs 40 proposal charges and 480 search and validation positions. Expected charged input and output totals were 161,495 and 94,186 tokens under the founder rule versus 159,224 and 94,113 under the matched mix. The rule also exceeded always drawing fresh programs by 2.53 points. Running four fresh searches consumes more generated tokens and fewer input tokens. [Inspect the decision](index.html?spend=4#deployment) or [recompute the probabilities](deployment/METHOD.md).

**Two groups explain 91.4% of the gain.** W in repetition 17 solved 35/128. Its chance of deployment rose from 5.75% to 10.00% under the rule. E in repetition 38 solved 18/128. Its chance rose from 4.06% to 9.23%. The two [contributions](../../../engineering/wrist/deployment/results/contributions.csv) were +1.16 and +0.73 points. Deleting any one group and recomputing the rule left a gain between +1.05 and +2.19 points.

[Omitting both groups](index.html?spend=4&omit=17%2038#deployment) leaves the rule at **1.52%**, the random mix at **1.18%** and always fresh at **1.49%**. The rule's advantage over fresh falls to +0.02 points using unrounded rates. The [omissions](../../../engineering/wrist/deployment/results/omissions.csv) recompute probabilities over the remaining groups. They need not equal the original estimates minus two contributions.

The interval uses 10,000 resamples of the 128 paired starts. It measures uncertainty over layouts **conditional on the existing programs and validation**. It does not cover new founders, new model completions, a different validation panel or the choice of question after the pilot. The improvement transfers to new layouts for the fixed pool. We still need fresh searches to test how often such a pool is discovered.

**A typical choice won once in 128.** The [distribution over deployments](planning/README.md) gives the four-search rule a 49.11% chance of choosing a program with zero wins on these layouts. Four fresh searches gave 48.34%. Both produced a median of one. The two strongest programs supplied 4.03 percentage points of the rule’s 5.26% mean. Against always drawing fresh, the rule wins on average in 25,843 possible groups of four and loses in 25,555.

## 5. What to improve next

**Prioritize independent discovery.** The most promising candidate for a new experiment combines the founder decision with competition among independent searches. Its advantage here depends heavily on two unusually useful programs. Treat the [128-start study](deployment/results/summary.json) as a reason to run that comparison on new code. Keep the primary prompt finding inconclusive.

1. **Replicate the decision with fresh groups.** Generate disjoint groups of four searches, each with its own new model draws. Keep W or E according to the first three programs, then choose by validation. Compare with the same edit frequency assigned randomly and with four fully fresh searches. Match ten slots and 120 screening and search positions per search. Count a group of four as one deployment decision. Our [planning calculation](planning/README.md) finds that 12 groups with 86 assessment starts would fit the previous ceilings. Match the number of edits inside each group. This changes the reference from the one used on the 128 starts. The modeled spread is large enough that even this study may be inconclusive. Set the number of independent groups, new layouts, tie rules, budget and stopping rule before collecting proposals. Measure both the mean native success rate and how often a group contains a transferable winner.
2. **Reduce failed generation in a separate ablation.** The [repair audit](retries/README.md) found that 87 cutoffs consumed 21.1% of all output tokens. After two failed retries the agent spent another 32 slots in four groups and recovered no eligible program. Compare a switch of parent or a fresh draw against continued repair. Separately test showing the exact rejected line with the slot it came from. The offline hint fit every affected request. It has no demonstrated effect on the model.
3. **Measure whether the proposed correction reached the robot.** Compare a parent and its revision on their existing search starts. Give the coding agent the first changed placement command and subsequent signed changes visible from the public camera. Preserve missing readings. A [public estimate of limited travel](progress/RESULTS.md) could also show when a command changed but the peg barely moved. The comparison could expose a computed correction that never affects movement. Keep the choice of correction with the model and the evaluator-only positions out of the prompt.

Reserve new starts for any future comparison. No policy from the favorable groups needs to seed that search. No new request was made for these proposals.

## Work, corrections and verification

There were 764 live requests and 436 shared replies across 1,200 slots. They used 3,372,606 input and 1,690,954 output tokens at the provider. Charging each method for its requests gives 5,153,548 input and 2,675,035 output tokens. The main work took 2.96 active hours including generation. The counts below exclude program reruns and illustrative clips.

| Stage | Assigned | Executed | Commands | Active hours |
|---|---:|---:|---:|---:|
| Generation and search | 9,600 | 7,968 | 751,944 | 2.044 |
| Validation | 4,800 | 4,720 | 470,109 | 0.442 |
| Assessment | 5,400 | 5,310 | 529,369 | 0.471 |
| Tracker check on selected programs | 960 | 960 | 95,505 | 0.095 |
| Remaining archive | 22,912 | 22,912 | 2,263,439 | 2.007 |
| New deployment starts | 9,984 | 9,984 | 993,792 | 0.871 |
| **Total** | **53,656** | **51,854** | **5,104,158** | **5.930** |

The 960 targeted diagnostic runs were reused exactly when scoring the complete archive. No model calls were required after search. Stage time includes active work in the sealed journals. It excludes planning, verification, idle time between stages and rendering.

The [collection notes](NOTES.md) explain why some assignments have no execution. All four duplicate replies were recovered in temporary copies only for code inspection. Each remained rejected. We corrected a supplementary ancestry check after assessment because 35 anchored proposals had permission to change multiple functions. None was in a selected lineage. No new score replaced an original one.

The [independent verification](replication/results/summary.json) replayed all 751,944 search commands, recovering all 7,968 observer records. It then ran each distinct combination of stage, source and start once more in isolation. For repeated cases it compared that single rerun with every original.

| Stage | Isolated reruns | Commands in reruns | Original executions compared | Exact matches |
|---|---:|---:|---:|---:|
| Search | 5,128 | 487,318 | 7,968 | 7,968 |
| Validation | 2,020 | 200,544 | 4,720 | 4,720 |
| Assessment | 3,510 | 349,926 | 5,310 | 5,310 |
| **Total** | **10,658** | **1,037,788** | **17,998** | **17,998** |

Every [execution fingerprint](../../../engineering/wrist/replication/results/comparisons.csv) matched, including normalized inputs, actions, states, diagnostics and native outcome. The fingerprint excludes elapsed times and raw reset rounding. The action and program checks used 4.32 and 6.18 worker-hours respectively, summed over concurrent workers. They verify repeatability on the recorded system. They do not reproduce the model sampling stream or supply any new independent searches.

Run the [verification commands](REPRODUCTION.md) to recover these estimates, including timing, missing positions, common-source reuse and the order in which the commitments and outcomes were published.
