# Which generated changes repaired an error?

[Plan](PLAN.md) · [Frozen choices](../../../../engineering/recovery/subsets/choices.json) · [Per-program results](../../../../engineering/recovery/subsets/results/pairs.csv) · [Interactive comparison](../index.html#subsets) · [Independent checks](REPRODUCTION.md)

**All 37 full revisions adopted on the original challenges had a smaller passing combination that did at least as well on both insertion and faults.** These 37 revisions include multiple feedback conditions for some of the same 48 parents. All challenge insertions remained at zero. On 64 new layouts, the smaller context changes preserved all five original insertions, cleared more faults than Full and produced fewer lifts. No original fault became a win. One draft kept its successful trajectory and cleared ten exceptions. We [froze that case for an independent test](../confirmation/PLAN.md).

This is a separate exploratory study. We [specified the procedure](PLAN.md) after seeing that 20 of the 29 adopted context revisions had changed all four functions, before inspecting any original assessment outcomes. The [registration](../../../../engineering/recovery/subsets/registration.json) binds it to the original experiment. It made no additional language model requests and introduced no new robot motion code. It used additional simulator trials.

## What was compared?

Every proposed revision starts from a known parent program. We used the original challenge results for both endpoints. For each intermediate option we swapped in a subset of the changed functions verbatim, kept all other functions in their original locations, validated the result and ran it on the same eight diagnostic starts. The functions share a dictionary and can depend on one another.

**Full** uses the original revision decision. **Site** allows only the function reporting the original exception. **Other** takes the changed functions outside Site together. **Subset** considers every nonempty combination of changed functions, including Full. The rule requires fewer faults and preservation of each individual original insertion. It then prefers more wins, fewer faults, fewer changed functions and the lower numeric mask in that order. A rule keeps the original when no permitted change qualifies.

## The 1,430 new combinations

All 11,440 additional diagnostic trials completed. No combination inserted the peg. The choice therefore depended on fault counts and the tie rules. The 48 original parents faulted 236 times over 384 challenge starts. Values in the last four columns below give adoptions out of 48 followed by deployed fault counts out of 384.

| Feedback | Valid revisions | New combinations | Full | Site | Other | Subset |
|---|---:|---:|---:|---:|---:|---:|
| Masked | 46 | 494 | 4 / 218 | 3 / 218 | 2 / 224 | 5 / 210 |
| Ordinary | 42 | 430 | 4 / 212 | 3 / 212 | 1 / 232 | 6 / 203 |
| Context | 46 | 506 | 29 / 114 | 18 / 148 | 13 / 199 | 30 / 110 |

Of the 30 chosen context combinations, **24 changed one function and six changed two**. Eight took just perception, eight transport, five grasp and three placement. Five took both transport and placement. One took perception and grasp. The other feedback conditions selected four and five single-function changes respectively, plus one two-function change each.

The middle columns below partition the adoptions under Full. “Can omit Site” considers all smaller passing combinations, beyond the single bundle allowed by Other. “New” counts additional adoptions from the original fallbacks.

| Feedback | Full passed | Only Site passed | Only Other passed | Both | Neither | Can omit Site | New |
|---|---:|---:|---:|---:|---:|---:|---:|
| Masked | 4 | 2 | 1 | 0 | 1 | 1 | 1 |
| Ordinary | 4 | 2 | 1 | 0 | 1 | 1 | 2 |
| Context | 29 | 14 | 10 | 3 | 2 | 14 | 1 |

A change outside the reporting function can alter the shared inputs, take the program down a different path, or prevent the error site from running. A passing result says that this combination sufficed on the given starts. It does not identify a unique cause of the exception.

### When the fault moved one command later

After reading the screen, we inspected both context adoptions for which Site and Other each failed. Their parent exceptions occurred in `transport`. Replacing just `transport` moved both failures to `place`. The pair of functions together completed all eight starts, each time without inserting.

| Pair and draft | Two original faults | Just transport on the same starts | Transport and place |
|---|---|---|---|
| [6 · 430](../index.html?pair=6&arm=context#subsets) | `IndexError` at line 189 after 32 commands | `IndexError` at line 250 after 33 commands | Both reached 100 |
| [25 · 549](../index.html?pair=25&arm=context#subsets) | `TypeError` at line 95 after 65 commands | `KeyError` at line 127 after 66 commands | Both reached 100 |

In pair 6 the second failure also attempted to index the target. In pair 25 the placement function requested the absent key `obj_x`. Each example uses the third and fourth challenges in their original order. After restoring the journals, compare the stage `screen`, slots `0430` and `0549`, roles `context04` and `context12`. The paired parent records are in the original experiment. These examples were selected to explain the observed interaction.

The reverse pattern also occurred. [Pair 34](../index.html?pair=34&arm=context#subsets) had four exceptions on the original challenges. Its full context rewrite had six. The placement change alone removed all four and introduced none on the screen. The other three functions taken together had six faults.

## What survived the 64 unseen layouts?

The [choices](../../../../engineering/recovery/subsets/choices.json) were committed in `6b02a3e` before any new reset. All 13 assigned programs per parent shared the same 64 fresh starts. The design has 39,936 assigned positions. It required 9,216 distinct executions because identical program bytes for a parent shared one result per layout. Fifteen parents kept the identical original for every rule and feedback condition. The [assessment receipt](../../../../engineering/recovery/subsets/assessment.json) records the assignments and execution order.

Each row has 3,072 assignments (48 parents × 64 starts). The counts of cleared and new faults use the original parent on that start as the reference. All the cleared faults ended as misses. The one loss in the context Other row came from draft 170. No candidate added an insertion on another start.

| Feedback and rule | Wins | Faults | Cleared | New | Grasps | Lifts |
|---|---:|---:|---:|---:|---:|---:|
| Original | 5 | 1,492 | 0 | 0 | 1,481 | 1,442 |
| Masked Full | 5 | 1,365 | 127 | 0 | 1,514 | 1,471 |
| Masked Site | 5 | 1,359 | 133 | 0 | 1,499 | 1,459 |
| Masked Other | 5 | 1,380 | 112 | 0 | 1,481 | 1,442 |
| Masked Subset | 5 | 1,301 | 191 | 0 | 1,437 | 1,397 |
| Ordinary Full | 5 | 1,306 | 186 | 0 | 1,511 | 1,470 |
| Ordinary Site | 5 | 1,300 | 192 | 0 | 1,499 | 1,459 |
| Ordinary Other | 5 | 1,444 | 48 | 0 | 1,481 | 1,442 |
| Ordinary Subset | 5 | 1,241 | 253 | 2 | 1,439 | 1,399 |
| Context Full | 5 | 840 | 652 | 0 | 1,663 | 1,613 |
| Context Site | 5 | 883 | 609 | 0 | 1,611 | 1,560 |
| Context Other | 4 | 1,364 | 130 | 2 | 1,472 | 1,434 |
| **Context Subset** | **5** | **789** | **703** | **0** | **1,600** | **1,550** |

### Full versus Subset

The next table compares the two choices for a given edit. Only the first three columns after feedback restrict attention to parents whose deployed program bytes differed. Outcomes are terminal categories such as success, truncation or policy error. Motion equality requires matching every accepted command and state hash. The two estimates on the right use **all** 48 parents. They are Subset minus Full in percentage points with descriptive 95% intervals resampling both parents and layouts. Negative differences favor Subset for faults and Full for lifts.

| Feedback | Different programs | Same outcome | Same motion | Faults | Lifts |
|---|---:|---:|---:|---:|---:|
| Masked | 5 | 256/320 | 0/320 | −2.08 [−6.25, 0.00] | −2.41 [−6.87, 0.00] |
| Ordinary | 6 | 315/384 | 128/384 | −2.12 [−6.38, +0.07] | −2.31 [−6.80, +0.13] |
| Context | 30 | 1,865/1,920 | 1,083/1,920 | −1.66 [−5.37, +0.23] | −2.05 [−6.38, +0.26] |

See the [intervals](../../../../engineering/recovery/subsets/results/intervals.json), [paired counts by parent](../../../../engineering/recovery/subsets/results/pairs.csv), [all assignments and restricted comparisons](../../../../engineering/recovery/subsets/results/summary.json) and [episode rows by distinct policy](../../../../engineering/recovery/subsets/results/episodes.csv.xz). The insertion differences were identically zero. There is too little variation here to claim equivalence.

Three parents explain most of the context differences.

* [Pair 34](../index.html?pair=34&arm=context#subsets) reduced 54 faults to one by adopting the placement change. Full had retained its original. The remaining exception came in grasp after 75 commands on a start where the original failed during placement after 73.
* [Pair 20](../index.html?pair=20&arm=context#subsets) went from no faults with Full to two with transport alone. The target indexing failure reappeared inside placement. The other 46 parents had unchanged fault counts, accounting for the net reduction of 51.
* [Pair 37](../index.html?pair=37&arm=context#subsets) lifted on all 64 starts with Full. Both Subset and its parent lifted on none. The transport change alone cleared all five exceptions, leaving 59 other motions identical to the original. Overall Subset lost 67 lifts and gained four against Full. The rule had no incentive to prefer a grasp improvement when neither choice inserted.

### A repair upstream of the exception

Four of the five original wins came from [pair 12](../index.html?pair=12&arm=context#subsets), which kept its original code. The other came from [pair 38, draft 170](../index.html?pair=38&arm=context#subsets). It inserted on start 9 and raised `KeyError` at `target = mem['target0']` in `transport` on ten other starts. Its perception-only change preserved the successful motion exactly, including all 59 commands and 60 state hashes. It continued after all ten original failing prefixes and completed those ten episodes without inserting. Full retained the insertion with 55 commands. Other changed perception, grasp and placement together and lost it.

This result motivated the [2,048-start case study](../confirmation/PLAN.md). The [64-start records](../../../../engineering/recovery/confirmation/example/episodes.csv) and [summary](../../../../engineering/recovery/confirmation/example/summary.json) document the discovery. The replication uses the same programs and excludes these layouts.

## What the simulator work cost

The screen took 44.12 active minutes and 700,790 commands. The assessment took 41.01 active minutes and 795,601 commands. Together the two stages used 20,656 executions. The seven physical insertions in the assessment include shared executions counted once. Adding the wins for all deployed rules would count many of the same trials repeatedly.

A [fresh offline checkout](../../../../engineering/recovery/subsets/replication/manifest.json) repeated the 9,216 assessment executions and 11,288 distinct screen cases with four workers. Some of the 11,440 screen records involved the same program bytes and scene. The [20,656 comparisons](../../../../engineering/recovery/subsets/replication/comparisons.csv) matched on outcome, commands, state hashes, milestones, public input and diagnostics. Seven raw recaptures needed one or two one-level RGB adjustments under the existing reset rule. All delivered reset frames were identical. The [repeated choices](../../../../engineering/recovery/subsets/replication/summary.json) agreed for all 144 revisions.

This verifies local repeatability with a separate cache, the same simulator and the same model replies. The additional 20,504 runs contribute no new assessment layouts.

## How to interpret the comparison

The screen answers a question about recombining these exact model-written changes. It does not estimate what the model would have produced under a request to change one function. Searching many combinations uses more simulator work and gives more opportunities to fit the same eight starts. We use only the fresh panel to assess transfer. Neither the challenge outcomes nor the fresh panel is an independent replication with new model samples.
