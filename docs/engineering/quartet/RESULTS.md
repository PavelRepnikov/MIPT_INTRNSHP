# When should the coding agent keep editing?

**The founder rule did not improve insertion success over matched random assignment.** Its choice of which searches to edit produced 0.78% expected success. Assigning the same number of edits at random produced 0.91%. Ten of the twelve groups tied and two favored random assignment. The primary difference was **−0.14 percentage points** (pp). These data give little reason to adopt this rule. With rare discoveries, they also leave considerable uncertainty about another run.

[Study overview](README.md) · [Paper](quartets.pdf) · [Interactive evidence](index.html) · [Protocol](PROTOCOL.md) · [Collection and checks](NOTES.md) · [Reproduction](REPRODUCTION.md)

## 1. The decision we tested

For each set of three initial DeepSeek programs, the Panda attempted side insertion on eight search layouts. We call the three programs **founders**. If one eligible founder reached placement at least twice, the search continued with seven proposals that could edit earlier code (W). Otherwise it drew seven complete new programs (E). We kept each founder's arrival count separate. The [observer](../../../src/search/repair/tracking.py) uses the robot's sensors to estimate progress. The count can differ from the number of times a controller calls its placement function.

Four such searches form a group. Within each search we validate its leaders at slots 5 and 10 on 20 common starts, keeping the later leader on equal scores. We deploy the highest validation scorer among the four finalists. Top ties share the probability equally. Each deployment uses one fixed program for the entire assessment. The outcome is ManiSkill's binary insertion event within 100 commands. Lifting, moving toward the opening or scoring a partial milestone earns no win.

We ran **both branches** for each of 48 new sets. This yielded 96 selected programs, counting repeated selections separately. The [allocation](../../../engineering/quartet/allocation.json) was frozen before validation, and all [selections and deployment probabilities](../../../engineering/quartet/selection.json) before assessment on 86 unseen starts. W and E received the same three initial replies within each pair and executed them separately. Their [founder summaries](../../../engineering/quartet/results/choices.csv) and all 48 decisions agreed. W was assigned to 25 sets and E to 23.

The primary reference randomly assigns exactly the same number of W searches within each group. This holds fixed the amount of editing offered to the group. The number of valid programs, successful edits and tokens can differ. The secondary reference always draws fresh programs. We enumerate possible assignments and ties exactly. All [12 groups](results/groups.csv) receive equal weight.

## 2. What one deployment achieved

| How the four searches continued | Mean on one start | No wins in 86 | At least one win | At least five wins | Median wins |
|---|---:|---:|---:|---:|---:|
| Founder rule | 0.775% | 75.00% | 25.00% | 0.00% | 0 |
| Same number edited at random | 0.912% | 75.52% | 24.48% | 2.78% | 0 |
| Always fresh | 0.557% | 81.25% | 18.75% | 0.00% | 0 |
| Always edit | 0.824% | 77.08% | 22.92% | 0.00% | 0 |

Only three deployed sources contributed to the founder rule's mean. A later fresh draw supplied one success, a placement mutation supplied three and a shared founder supplied four. That gives eight expected wins across 12 × 86 starts. The [8,256 assessment positions](../../../engineering/quartet/results/episodes.csv) cover all possible finalists and contain 30 wins. Taking their unweighted average would answer a different question.

### Where the two comparisons changed

* **[Group 3](index.html?group=3&position=7&slot=10#search) accounts for 91% of the primary shortfall.** The rule chose E, W, W, E. The fourth finalist won twice in validation but once on assessment. The [fresh continuation of the third set](index.html?group=3&position=5&slot=4#search), excluded by the rule, won once at validation and five times at assessment. Two of six random assignments deployed this five-win program. The other four yielded 1, 1, 1 and 0.75 expected wins. Their overall mean was 2.29 against the rule's 1, a difference of −1.50 pp for that group.
* **[Group 6](index.html?group=6&position=6&slot=4#search) supplied the remaining shortfall.** All eight selections had zero validation wins. A repair on the third set won twice at assessment. Random assignment had a 1/4 chance of including it and the tied choice then had a 1/4 chance of selecting it. The rule edited the first set. The difference was −0.15 pp.
* **[Group 7](index.html?basis=secondary&group=7&position=2&slot=9#search) supplied the entire gain over fresh sampling.** The rule chose W four times. Set 25's ninth proposal scored 3/8, 1/20 and 3/86 across the three stages. The fresh continuations all tied at zero in validation. One of them also had three assessment wins. Dividing its chance of selection by four left 0.75 expected wins. The primary comparison was necessarily tied because the edit count was four.
* **[Group 11](index.html?group=11&position=2&slot=3#search) illustrates shared success.** Both branches selected the same founder in set 41. It won 4/20 and 4/86, accounting for half the rule's successes. Every assignment deployed those same bytes.

Groups 1, 2 and 7 have only one possible assignment at their edit counts. Seven further groups tied on the primary comparison despite having multiple assignments. See the [complete assignment list](../../../engineering/quartet/results/assignments.csv) and [program contributions](../../../engineering/quartet/diagnostics/by_source.csv).

## 3. What the uncertainty means

| Rule minus reference | Mean, pp | Rule better / tied / worse | Nominal Student 95% | Resample groups 95% | Resample groups and layouts 95% |
|---|---:|---:|---:|---:|---:|
| Matched random | −0.137 | 0 / 10 / 2 | [−0.412, +0.137] | [−0.388, 0.000] | [−0.577, +0.018] |
| Always fresh | +0.218 | 1 / 11 / 0 | [−0.262, +0.698] | [0.000, +0.654] | [−0.048, +1.017] |

The independent sampling unit is a group of four sets. The paired Student calculation uses 11 degrees of freedom and conditions on the common layouts. We also took 10,000 paired resamples, with the original validation decisions fixed. The [complete estimates](results/summary.json) include all leave-out estimates, the alternative founder observations and exact distributions.

**A narrow interval can be misleading here.** The nominal primary half-width was 0.274 pp, inside the planned 1 pp goal. The interval includes zero and lies below our useful benefit of +1 pp. In a [simulation using the earlier study](calibration/README.md), only 83.43% of defined nominal 95% intervals covered the known panel mean. Among those meeting the width goal only 17.21% covered it. The historical pool had rare strong discoveries which a sample could miss entirely. Those percentages describe the historical simulation only. Our narrow interval provides weak grounds for ruling out an effect in future searches.

| Sensitivity in pp | Omit one group | Omit two groups | Omit one layout | Bounded 95% interval |
|---|---:|---:|---:|---:|
| Matched random | [−0.150, −0.013] | [−0.165, 0.000] | [−0.184, −0.106] | [−78.55, +78.27] |
| Always fresh | [0.000, +0.238] | [0.000, +0.262] | [+0.123, +0.245] | [−78.19, +78.63] |

The last column assumes independent bounded group differences and uses Hoeffding's inequality. It is conservative. Serial generation can induce dependence through provider drift. No assessment assignment was interrupted, so the two interruption bounds meet at the point estimate. Of 1,327,104 possible quota-matched allocations across groups, 497,664 tied the rule and 663,552 beat it after averaging validation ties. This 87.5% fraction describes the observed pool. We did not randomize the rule, so this fraction cannot serve as a population p-value.

## 4. Did the agent discover useful programs or choose the wrong one?

| Method | Pick a finalist uniformly | Pick by validation | Pick the best in hindsight | Any finalist wins ≥1 | Any wins ≥5 |
|---|---:|---:|---:|---:|---:|
| Founder rule | 0.339% | 0.775% | 1.163% | 33.33% | 0.00% |
| Matched random | 0.345% | 0.912% | 1.211% | 33.33% | 4.17% |
| Always fresh | 0.388% | 0.557% | 1.357% | 33.33% | 8.33% |
| Always edit | 0.339% | 0.824% | 1.260% | 41.67% | 0.00% |

**Discovery limited the potential gain.** Among the founder rule's four finalists in each group, only four groups offered even one assessment win. In seven groups, all eight branches scored zero. The best possible choice among the four in hindsight would add 0.388 pp over the rule's actual result. This ceiling concerns the committed branch finalists. It says nothing about unselected proposals that never ran on these 86 starts.

**Selection also mattered.** With uniform selection the primary difference was −0.006 pp. Choosing by validation contributed a further −0.131 pp to the difference. For the fresh reference the corresponding terms were −0.048 and +0.266 pp. This describes the two procedures on the same programs. It does not isolate a causal effect of validation.

At [checkpoint selection](../../../engineering/quartet/results/checkpoints.csv), 94 of 96 searches tied and two favored the later checkpoint. All chose slot 10's leader. In 56 searches the same program led at both checkpoints. At deployment the rule faced eight four-way ties, all at zero. Using search wins to break ties changed the probabilities only in group 1. Its four finalists all scored zero on assessment. The [exploratory rule](ties/PLAN.md) had the same 0.775% success, a difference of zero in every group including all omissions. The Student interval is undefined at zero variance.

### Search efficiency

After the shared founders, 3/48 searches in each branch had at least one eligible winner. At slot 10, E had eight such searches with a mean best score of 2.60% and W had four with 1.82%. Both spent [80 search positions per search](../../../engineering/quartet/diagnostics/discovery.csv). E produced 359 eligible proposals in 480 positions against W's 415. More executable proposals did not ensure more discoveries.

Among [the 25 pairs routed to W](../../../engineering/quartet/diagnostics/routes.csv), W and E selections respectively won 11 and 13 of 2,150 positions. In the 23 pairs routed to E each won 3/1,978. Both branches found at least one held-out win in six searches each, including shared winners. Across both branches only 11 distinct selected sources won, on 15 distinct layouts. The best won five times.

## 5. What changed at the robot?

Under the founder rule, 68.07% of [weighted assessment trials](../../../engineering/quartet/diagnostics/summary.json) recorded lift without entry, and 25.92% recorded entry without success. Another 1.07% ended in a policy fault, 1.38% reached grasp only and 2.79% recorded no grasp. These exclusive categories apply after counting successes first and then faults. They describe events observed by the evaluator. None supplied privileged state to the agent.

**An example of autonomous revision.** In [set 25](index.html?group=7&position=2&slot=9#search) DeepSeek revised the placement function of slot 4. Slot 9 updated the wrist estimate more frequently, attempted to refit the opening, aligned from a 15 mm standoff and included a retreat on large lateral error. The parent had no search wins and the revision had three. Several changes came together, so we cannot credit one change or the wrist message alone.

[The preregistered illustrations](index.html#replays) show one success and one completed failure per branch. The failed examples happen to use the same start, 1858429120. Both lifted the peg by command 22. The fresh program never entered. The edited one reached the entrance at command 45 and used the remaining 55 commands without insertion. On its successful example it entered at command 89 and succeeded two commands later. The films were chosen by schedule order.

### Did the edits change motion?

[After assessment](FOLLOWUP.md) we compared all 157 placement requests in 28 W searches with their actual editable parents. Six replies were invalid. Of the 151 that ran, **132 changed at least one command**, 34 entered the retained population and three became the selected program in their search. Two revisions improved on their parent's search score and four made it worse.

[Across 1,208 matched starts](../../../engineering/quartet/motion/pairs.csv), 913 command streams changed and 295 stayed identical. None changed before placement or differed only in length. The other 48 positions, all from invalid replies, remain in the table. The revisions gained seven wins, lost eight, kept seven and failed alongside their parents on 1,186 starts. A changed trajectory rarely converted a failure to an insertion.

### Could a warning identify where to edit?

We tried an [existing detector](../../../engineering/wrist/tip_note.py) offline. It flags five consecutive placement commands near the estimated opening if three or more request at least 10 mm of forward motion but the observed maximum advance is at most 5 mm. Only the robot's observations, commands and phase labels go into this message. **The coding agent never saw this warning.**

* Across the [432 parent trials](../../../engineering/quartet/motion/samples.csv), 143 produced warnings. True motion in the same interval [confirmed](../../../engineering/wrist/advance_scores.py) 138 (96.5%). This covered 138 of the 203 trials with such a physical event (68.0%). Two more had the event in a different window. No warning occurred on a successful parent trial.
* The [unsent note](../../../engineering/quartet/motion/requests.csv) would have applied to 105 requests in 21 searches. Of these, 99 had a warning confirmed on at least one start. All messages would fit the original byte limit. The [verification record](NOTES.md#placement-analysis) breaks down these readings by source.
* Reusing some parents produced **424 executed comparisons** with a confirmed warning. In 336 the first different command came by the end of the parent's flagged interval. It came later in 19. The other 69 repeated the entire command stream.

| First command change against a confirmed parent warning | Comparisons | Physical event in revision | Reached entrance | Inserted |
|---|---:|---:|---:|---:|
| By the end of the interval | 336 | 284 | 203 | 6 |
| Later | 19 | 19 | 12 | 0 |
| Identical actions | 69 | 69 | 45 | 0 |
| **Total** | **424** | **372** | **260** | **6** |

**A warning disappearing can mean the robot never got close enough.** In 52 cases the physical event disappeared. Half missed the entrance entirely, 20 reached it without success and six inserted. These six gains came from only four parent trials in sets 25 and 41. All eight losses in the full comparison occurred on starts where the parent had no warning. Every request with a gain or a loss had a confirmed warning somewhere on its eight starts. This distinction matters because a revision changes one function used on every start. Using the warning to score an edit would risk rewarding an abandoned approach.

## 6. Could the earlier result come back with different groups?

[The pilot](../wrist/planning/README.md) estimated +1.57 pp against the matched reference by averaging over every possible quartet. Its previously reported +2.07 pp used a different comparison that matched the edit frequency across the entire pool. The new primary result concerns the edit count inside each group.

After seeing these results, we [calculated the effect of grouping](FOLLOWUP.md) on both fixed pools. For a uniform random partition of each pool into disjoint groups of four, the exact mean equals the average over every possible quartet. The [calculator](../../../engineering/quartet/regroup.py) accounts for dependence between the groups in a partition.

| Pool and assessment panel | Possible quartets | Average vs matched | SD from partition | Average vs fresh | SD from partition |
|---|---:|---:|---:|---:|---:|
| Pilot, 40 sets × 128 starts | 91,390 | +1.567 pp | 0.645 pp | +2.534 pp | 0.422 pp |
| Replication, 48 sets × 86 starts | 194,580 | −0.044 pp | 0.119 pp | −0.164 pp | 0.172 pp |

| All possible groups | Better / tied / worse vs matched | Better / tied / worse vs fresh |
|---|---:|---:|
| Pilot | 47,190 / 23,862 / 20,338 | 25,843 / 39,992 / 25,555 |
| Replication | 40,390 / 107,625 / 46,565 | 23,124 / 135,906 / 35,550 |

Averaging over alternative groups moves the primary difference toward zero. It also reverses the positive comparison with fresh sampling. Neither estimate recovers the earlier advantage. The [194,580 groups](../../../engineering/quartet/regroup.json) overlap heavily. They cannot serve as new observations. Different model replies, search panels, validation panels and test layouts can all contribute to the difference between studies.

## 7. What to improve next

**Test whether a reminder helps DeepSeek finish more programs.** In this study, 95 of 480 requests for a complete program hit the output limit. All 95 were invalid. They used 389,120 tokens, 21% of all output. Counting shared replies in both searches, cutoffs consumed 968 of the 1,304 unattempted simulator positions. The [earlier pilot](../wrist/retries/README.md) lost 80 of 400 full-program replies the same way.

The [initial proposal](NEXT.md) in the paper asked for all four functions in about 3,000 tokens under the 4,096-token cap. In a subsequent [audit of 1,180 full-program replies](drafts/README.md), 12 of the 16 drafts that won at least one search trial used more than 3,000 tokens. The model chose those lengths. We cannot predict how many would still work if written more concisely.

We now favor testing a reminder to finish all four functions within the existing limit, leaving the length and control logic to DeepSeek. The proposed study retains the original three suggestions in equal proportions, with 408 new pairs of replies, 816 calls and 19,584 assigned positions. Neither variant has been sent.

The first question is how often a charged proposal yields an eligible program. The second is whether those programs still lift, reach and insert on new layouts. A shorter answer could omit useful control logic. Even a clear increase in eligibility would leave the effect on rare insertions uncertain. We would keep the current allocation rule out of deployment and test the drafting instruction separately before changing the search.

## 8. What a second replay revealed

A [clean installation with four GPU workers](verification/README.md) reproduced all 8,256 assessment comparisons, including every success and exception. The 96 branch choices represent 86 different programs. Their 30 successes came from 26 distinct program and layout pairs.

We then [checked the first camera view on every layout](verification/inspection/README.md). The default helper returned no target on 21 of the 86 assessment layouts. All 63 controller exceptions occurred on these layouts. No program succeeded there. The same six programs raised exceptions in validation, but omitting one validation layout would have left only one of the six with a warning. Two affected programs still produced five assessment successes.

This is an exploratory observation on a shared panel. A separate experiment could give DeepSeek the exception line and the availability of public measurements when asking for a revision. Compare with equally funded ordinary revisions, keep the parent and count insertions gained and lost on new layouts. Eliminating exceptions alone would be insufficient evidence of better manipulation.
