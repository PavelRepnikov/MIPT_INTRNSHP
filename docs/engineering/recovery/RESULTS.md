# Which failures did the coding agent repair?

**The additional feedback helped DeepSeek revise code that raised exceptions. In the registered comparison it added no insertions.** On 71 unseen layouts per parent, the context rule removed 725 of 1,660 original controller faults. Every one of those 725 episodes ran for 100 commands and missed the insertion. With ordinary diagnostics the rule removed 207 faults.

This is a prospective development experiment on ManiSkill `PegInsertionSide-v1`. The sample consists of 48 distinct programs drawn from 600 new DeepSeek Flash drafts. Each selected program had raised an exception at a known source location. No human wrote a replacement motion or modified a model response. See the [experiment design](PROTOCOL.md), [collection record](NOTES.md), [interactive viewer](index.html) and [paper](repair.pdf).

## The registered comparison

Every revision saw the same original program, eight diagnostic outcomes and public robot feedback. Ordinary feedback already carries the exception class and line number. Masked removes those two details while retaining the fact that the controller failed. Context appends a copy of the failing source line and flags for which initial camera estimates were available. Each condition got one revision per parent. Requests were randomly ordered. No revision saw another's answer.

The deployment rule required fewer controller faults across the eight challenges and preservation of each existing insertion. A rejected or unavailable revision kept its parent. All choices were [committed](../../../engineering/recovery/deployment.json) before the [assessment starts](../../../engineering/recovery/assessment.json) were opened. The evaluator scored every runnable proposal on those starts, including rejected ones.

| Deployment | Revisions used / 48 | Insertions / 3,408 | Faults / 3,408 | Fault rate | Parents with no fault on any of the 71 starts |
|---|---:|---:|---:|---:|---:|
| Unchanged parent | — | 3 | 1,660 | 48.71% | 0 |
| Masked | 4 | 3 | 1,519 | 44.57% | 4 |
| Ordinary | 4 | 3 | 1,453 | 42.63% | 4 |
| Context | 29 | 3 | 935 | 27.44% | 26 |

**Primary outcome.** Context minus ordinary was **0.00 percentage points** in native insertion. All 48 paired differences were zero and the two-sided exact randomization probability was 1. The sample showed no improvement toward the prespecified +1 point target. Every omission of one parent or one layout left the estimate at zero. There is no informative interval from resampling identical differences. This does not establish equivalence or exclude a practically important effect in another sample.

All four rows contain the same three insertions, on starts 17, 29 and 55 of [pair 12](index.html?pair=12&arm=context&start=17#inspect), draft 201. This parent had five controller faults on other assessment starts. None of its three revisions reduced the two diagnostic faults, so every deployment kept the original. The shared parent outcomes count once in each comparison. The table contains only three distinct winning parent starts.

**Secondary outcome.** The context rule reduced the fault rate by **15.20 percentage points** relative to ordinary feedback. It had fewer faults on 26 parents, tied on 21 and had more on one. The paired Student 95% interval conditional on these layouts was [4.70, 25.70] points. The parent bootstrap gave [5.37, 25.47] and the crossed parent and layout bootstrap gave [5.08, 25.73]. The secondary swap probability was 0.0046, exploratory. There was one confirmatory test, for insertion.

Five parents contributed 71 fewer faults apiece under context. [Pair 41](index.html?pair=41&arm=usual#inspect) went the other way. Its ordinary revision cleared all 71 exceptions. The context revision still faulted on all eight challenges, so the rule kept the parent and all 71 failures. The pairwise contributions are visible in the [assessment figure](plots/assessment.png).

The ordinary rule reduced faults by 1.94 points relative to masked feedback. Two parents favored each side and 44 tied. The crossed 95% interval was [−0.88, 6.72] points. The experiment cannot isolate the effect of availability flags from the repeated error location, source excerpt, their position at the end of the prompt or the additional text.

The unit is the parent, with shared layouts. The three deployments use the same parent results on fallback. No independence across 3,408 episodes is assumed. The registered sign swaps condition on the masked position, assume no interference between requests and target the sharp null for this run. Provider state, caching and variable request duration could weaken that interpretation. The bootstrap resamples a limited set of parents and layouts and keeps deployment fixed. It cannot represent entirely new kinds of solutions.

## Which abilities survived?

All 48 parents faulted at least once on assessment. Every one had a recurrence of its original diagnostic class and source line. That location accounted for 1,657 of 1,660 exceptions. The other three came from draft 296. Among context adoptions, 28 of 29 changed the function reporting the fault, 20 changed all four functions and 22 still contained the same stripped statement text in that function. A statement can remain present behind an added check.

| What happened to each of 1,660 original fault starts? | Masked | Ordinary | Context |
|---|---:|---:|---:|
| Inserted | 0 | 0 | 0 |
| Finished without insertion | 141 | 207 | 725 |
| Faulted again | 1,519 | 1,453 | 935 |
| Missing outcome | 0 | 0 | 0 |

No adopted revision introduced a fault on an originally clean assessment start. Twenty-six context adoptions cleared all observed faults. [Pairs 15](index.html?pair=15&arm=context#inspect), [16](index.html?pair=16&arm=context#inspect) and [26](index.html?pair=26&arm=context#inspect) had one, two and five remaining faults respectively. Pair 15 had passed all eight challenges without another fault.

**No positive example of preserving a known insertion while removing all faults occurred.** None of the 48 parents had inserted on a challenge start. The preservation clause therefore never affected live selection. Of the 48 parents, only pair 12 both inserted and faulted on assessment. Its faults persisted in all three revisions. Reporting the 26 completely repaired context programs as proof of skill preservation would be misleading. Those parents had no original assessment wins to preserve.

## Did the robot do useful work after the error?

We compared accepted commands and complete simulator state hashes, including reset, on the same recorded starts. See the [motion definitions](DIAGNOSTICS.md) and [individual transitions](../../../engineering/recovery/results/changes.csv). The following counts are conditional on clearing a fault, so the sets of starts differ between columns.

| Observed on cleared starts | Masked | Ordinary | Context |
|---|---:|---:|---:|
| Total | 141 | 207 | 725 |
| Original fault before any command | 71 | 71 | 71 |
| Repeated the entire nonempty prefix and continued | 0 | 82 | 433 |
| Of those, no further nonzero arm command | 0 | 11 | 76 |
| No nonzero arm command over the whole episode | 0 | 0 | 82 |
| Grasped at least once | 86 | 93 | 390 |
| Lifted at least once | 77 | 88 | 364 |
| Met the aperture milestone | 0 | 0 | 65 |

The context programs newly reached a grasp on 152 starts and a lift on 143. They lost 11 previously observed grasps and 11 lifts. Of the 65 aperture events, 63 were new. Seven adopted context programs never grasped or lifted on any of their 71 layouts. None of these seven parents had achieved those milestones either. Zero arm commands can coexist with gripper movement and residual motion.

**One recorded continuation.** In [pair 4 on layout 10](index.html?pair=4&arm=context&start=10#inspect), the robot first grasped at command 18 and lifted at 35. After 38 commands the parent indexed an unavailable target matrix on line 114 of transport. The model added another attempt at fitting the opening and fallback code for an absent estimate. It kept the grasp function. All 38 commands and 39 state hashes matched through the error. The revision issued 50 more nonzero arm commands and finished at the 100-command horizon. The public square fit returned a value at reset. That does not establish which estimate the program used later. [Watch the synchronized replay](videos/01-context.mp4).

## How much closer did the peg get?

After seeing the count of aperture events we [specified a measurement](GEOMETRY.md) using the saved commands. All 1,885 distinct trajectories reproduced their recorded states. At each step we measured the peg head’s Euclidean distance to the simulator’s success region in the opening frame. This measures a gap in millimetres. It cannot certify a collision-free approach.

A revision can come closer simply because it has more commands. For a parent with `K` accepted commands, we compared its best distance to the revision’s best over the same `K` commands and then over the entire revision. In each condition 71 original faults occurred before the first command. They have no post-command parent distance. The remaining comparisons below use unrounded distances. The three counts in each cell are closer, tied and farther.

| Cleared starts | Comparable | Through command K | Complete revision | Median change over full run |
|---|---:|---:|---:|---:|
| Masked | 70 | 52 / 8 / 10 | 60 / 7 / 3 | −34.13 mm |
| Ordinary | 136 | 30 / 82 / 24 | 86 / 45 / 5 | approximately 0 mm |
| Context | 654 | 51 / 527 / 76 | 426 / 166 / 62 | −0.35 mm |
| Ordinary continuations | 82 | 0 / 82 / 0 | 37 / 45 / 0 | 0 mm |
| Context continuations | 433 | 0 / 433 / 0 | 286 / 147 / 0 | approximately 0 mm |

The continuation rows are subsets. The parent’s entire nonempty command and state prefix is identical by definition. There were no such masked cases. Counting any decrease can emphasize tiny differences. As a scale check added after seeing these values, 197 of the 433 context continuations improved by more than 1 mm and 158 by more than 10 mm. The median full-run change among the 433 was only −0.00019 mm. These comparisons describe different sets of cleared starts.

| Cleared starts | Programs | Ever deep enough | Ever aligned in both transverse directions | Both at different steps | Neither | Reached aperture |
|---|---:|---:|---:|---:|---:|---:|
| Masked, 141 | 4 | 29 | 19 | 7 | 100 | 0 |
| Ordinary, 207 | 4 | 49 | 25 | 19 | 152 | 0 |
| Context, 725 | 29 | 59 | 175 | 10 | 501 | 65 |
| Ordinary continuations, 82 | 2 | 0 | 0 | 0 | 82 | 0 |
| Context continuations, 433 | 16 | 0 | 97 | 0 | 336 | 57 |

The two “ever” columns overlap. Depth alone can occur far from the opening. The peg never met both native conditions at the same step on a cleared start. Of the 65 context recoveries reaching the shallower aperture criterion, **45 came from one program**, draft 148. Five programs contributed any. The smallest remaining depth shortfall while aligned ranged from 20.97 to 106.29 mm with a median of 81.16 mm. Each of these 65 aligned minimum gaps also equaled the closest overall distance on that trajectory. The 57 continuations reaching the aperture came from four programs. Their aligned gaps had the same range and a median of 80.52 mm.

**Did the horizon cut these approaches short?** As a post-result check, across the 65 aperture events the median first entry was command 63 and the median first closest approach was command 66. Only six were closest for the first time at command 100. Five of those six came from draft 265. Median final distance was 97.98 mm. These timings motivate looking at how programs maintain alignment and advance into the opening. They cannot establish what would happen with more time. The [independent distance checker](../../../engineering/recovery/distance_check.py) recomputes these timing and scale checks.

On [pair 22, start 17](index.html?pair=22&arm=context&start=17#inspect), draft 148 issued 27 commands before its exception. The revision matched the whole prefix, reached the aperture on command 64 and came within 20.97 mm of success on command 66. It finished 23.34 mm short of the success region. In the [pair 4 clip](videos/01-context.mp4), the closest gap improved from 334.76 to 94.90 mm, with the best approach at command 78.

The [trajectory table](../../../engineering/recovery/geometry/episodes.csv) verifies all 14 original insertions, counting even the runnable revisions that deployment discarded. Draft 201 and all three revisions first reached zero gap at commands 77, 77 and 78 on starts 17, 29 and 55. The masked revision of draft 56 inserted at command 93 on both starts 14 and 29. Its parent’s best distances there were 80.92 and 68.18 mm. See the [paired measurements](../../../engineering/recovery/geometry/pairs.csv).

## What the gate left out

The direct proposal analysis keeps empty slots at zero insertions. A missing position contributes no observed fault, so direct fault counts with unequal missingness need care. Missing positions here reflect unchanged syntax. No original or assessment controller execution was interrupted.

| Raw revision | Observed positions | Empty | Insertions | Faults | Old faults now clean misses | New faults |
|---|---:|---:|---:|---:|---:|---:|
| Masked | 3,266 | 142 | 5 | 1,462 | 147 | 25 |
| Ordinary | 2,982 | 426 | 3 | 1,140 | 215 | 50 |
| Context | 3,266 | 142 | 3 | 854 | 725 | 61 |

All three sets of raw revisions retained pair 12's three wins. No raw revision converted a fault into an insertion. The only other wins were from one rejected masked revision in [pair 5](index.html?pair=5&arm=masked&start=14#inspect). Its two diagnostic exceptions persisted. On assessment it had the same five faults as its parent and inserted on two previously clean misses, starts 14 and 29. [On the first of these starts](videos/02-masked.mp4) it inserted on command 93. The result is a retrospective example of motion improvement missed by a reliability criterion. Using these wins to revise the earlier choice would invalidate the comparison.

We selected the examples by [pair and trial order](DIAGNOSTICS.md). No adopted condition gained or lost an insertion. No other rejected proposal had a net gain. All absent categories are listed in the [example index](../../../engineering/recovery/videos/index.json).

## Sensitivity to layouts and parents

| Default estimate at reset | Layouts | Attempts per condition | Original faults | Masked | Ordinary | Context | Insertions in each deployment |
|---|---:|---:|---:|---:|---:|---:|---:|
| Available | 60 | 2,880 | 1,245 | 1,131 | 1,071 | 763 | 3 |
| Only the alternate fit available | 6 | 288 | 193 | 181 | 175 | 79 | 0 |
| Neither fit available | 5 | 240 | 222 | 207 | 207 | 93 | 0 |

The context rule cleared 243 original faults on the 11 starts lacking a default estimate and 482 when that estimate existed. These are presence flags on the initial public observation. They do not measure estimation error. Programs differ in whether they call the helper or remeasure during movement.

| Diagnostic selection | Parents | Ordinary faults | Context faults | Reduction, pp |
|---|---:|---:|---:|---:|
| Any clean diagnostic trial | 31 | 388 | 223 | 7.50 |
| All eight faulted | 17 | 1,065 | 712 | 29.25 |
| Error without a default estimate and clean with one | 28 | 262 | 97 | 8.30 |
| All other parents | 20 | 1,191 | 838 | 24.86 |

The first and second rows partition the sample. The final two rows form a separate split. The 28 qualifying parents in the latter split met the two conditions on different starts. Each parent supplies 71 starts to every column. The primary difference was zero within every row.

Omitting one parent at a time put the fault reduction between 13.40 and 17.65 points. Omitting one layout gave 14.73 to 15.27 points. Removing all parents from each of the four challenge panels in turn gave 16.98, 19.59, 7.38 and 17.55 points. The [tables](TABLES.md) retain every paired difference.

## What repeated?

A separate offline checkout restored the archives and repeated all **17,858 distinct executions** with four workers. [Every comparison](../../../engineering/recovery/replication/comparisons.csv) matched the original outcome, command sequence, simulator state hashes, milestones, diagnostic information and delivered reset frame. Two fresh captures each required a one-level correction to one RGB channel under the existing reset rule. Timings and raw capture records are retained separately. The repeated trials recovered all 134 runnable gate decisions and the full registered analysis exactly. Ten unchanged revisions remained unavailable.

This checks local repeatability with frozen code and public frames. We did not resample the model or vary the simulator, assets or device. See the [collection record](NOTES.md) for costs and the [separate replay procedure](REPLAY.md) for the comparison rule.

## What did the additional experiments establish?

**Smaller changes.** Testing [1,430 combinations of generated functions](subsets/README.md) showed that every one of the 37 originally adopted changes had a smaller alternative that did at least as well on its eight challenges. On 64 further layouts, smaller context changes preserved all five original insertions. Compared with the full changes they cleared 51 more faults, but produced 63 fewer lifts. A single program accounted for 64 lost lifts.

**Preservation.** The original challenges contained no insertion to protect. In a separate [transfer search](transfer/README.md) we found two earlier programs with both validation wins and errors. Of 186 distinct changes that reduced errors for the first, 180 lost its only validation win. The selected context transfer retained all nine observed insertions and cleared all 75 original faults on 512 new starts. No proposal passed validation for the second program. We cannot infer the general value of one donor condition from these two cases.

**Recovery and regression.** We followed up the one phase experiment case in which a selected change both cleared every fault and protected an insertion. On [2,048 previously unused starts](confirmation/README.md), the original program inserted 15 times and faulted 296 times. Perception alone cleared all 296 exceptions, kept 14 wins and added [two insertions after exceptions](confirmation/videos/replication-0754.mp4). The other 294 cleared starts still missed. The [lost insertion](confirmation/videos/replication-1002.mp4) failed the requirement to protect every win. The full rewrite kept only four original wins. These results describe one selected case on new layouts. They tell us little about the chance that another model call produces a repair.

**Implication for the next experiment.** Distinguish recovering the execution, finishing the task on a previously failing start, and retaining a skill that already worked. A future study could select parents with both successes and exceptions on screening, then randomize whether the model may change code outside the failing condition. On new layouts, report each recovered and lost insertion separately. The current [availability comparison](confirmation/README.md#when-did-the-target-estimates-differ) suggests a reason to test this restriction, but another study would have to establish its value.
