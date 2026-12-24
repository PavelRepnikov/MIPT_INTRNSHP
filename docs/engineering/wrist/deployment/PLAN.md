# Can an editing decision and a validation score work together?

**Additional development study specified 16 December 2026 UTC, after the pilot assessment.** We have seen the 45-start pilot results, their validation and ancestry, the separate [founder-rule scores](../../../../engineering/wrist/allocation/results/summary.json), and the [selected-program intervention](../../../../engineering/wrist/probe/results/summary.json). The census of the remaining programs is in progress. This new question was motivated by the concentration of wins in repetitions 17 and 38. Both had strong validation scores under different continuations. We have no observations on the new layouts. No result here changes the primary pilot.

## Question

At a budget of **four independent searches**, does the rule for allocating edits to sufficiently advanced founders help validation choose one program for deployment? The comparison is against the same mix of edit and fresh continuations assigned uniformly among repetitions. It asks about these recorded searches, with every assignment tested on the same new starts. It does not create independent evidence about generating new policies.

## Freeze the full decision

Use only the [committed choices from the first three programs](../../../../engineering/wrist/allocation/choices.json) and the [committed validation scores](../../../../engineering/wrist/pooling/weights.json). In a repetition, continue with wrist edits if at least one of the three founders reached placement on at least two of eight starts. Otherwise take the fresh continuation. Each continuation has ten slots including its three founders. It retains its original choice between the two leaders. There are 23 editing and 17 fresh continuations under this rule.

Draw four distinct repetitions uniformly without replacement from 40. Among their four chosen continuations, take the highest validation score and break ties uniformly. Score real programs ahead of missing ones. Keep a zero if all choices are empty. This procedure spends 40 proposal slots, 320 search positions and 160 validation positions to deploy one program. Count attributed input and output tokens including all unsuccessful searches.

**Primary comparison.** Compare expected native success under this procedure with the following reference. Select a uniform set of 23 out of the 40 repetitions to receive wrist edits, giving the other 17 fresh continuations. Choose four repetitions and deploy one selection by the same validation rule. Average both sides over all subsets, allocation draws and tie breaks. This preserves expected spending on both kinds of continuation. Compute the probability of choosing each individual program exactly with integer counts. Test the calculation against enumeration on small inputs. Store the probabilities before collecting outcomes.

**Other comparisons.** Show rates for always using fresh, always using phase, always using wrist, and applying the earlier phase-versus-fresh rule. Include its same-mix reference. Repeat with one search to isolate the effect of validation across searches. No rule sees an assessment score or an intervention result to choose a program. No candidate can be substituted after evaluation.

## New evaluation

Draw 128 starts using Python's `random.Random(2026121612)` and the pilot's integer range. Exclude all IDs excluded by the [pilot](../../../../engineering/wrist/protocol.py), all its search seeds and all its panels including the 32 diagnostic starts. Run each of the 78 distinct non-empty selected source hashes once on each new layout, for 9,984 assignments. Shuffle the source order once with seed 2026121613. Bind all sources, probabilities, seeds, code and order to the committed plan before opening a separate development journal. Use identical public inputs, resets, native success, isolation, limits and interruption rules. Run the new trials after completing the original diagnostics. No new generation, retries, program edits or extra credit. An interrupted assignment costs its position and earns zero. Bound its effect accounting for source reuse.

## Interpretation

Report the paired arithmetic difference in percentage points on all 128 starts. Average over deployment decisions exactly, then resample whole starts 10,000 times with NumPy's default generator and seed 2026121614. Report the 2.5th and 97.5th percentiles. This interval measures **only layout uncertainty** conditional on known searches, observed validation and recorded policies. It is not a confidence interval over new searches.

Repeat after omitting each generation group, recalculating the editing count, reference and probabilities each time. Separately omit both repetitions 17 and 38 because their outsized pilot gains motivated this check. Report each group's contribution to the benefit and the rate against always sampling fresh. The subsets overlap, and most policies seldom succeed. Even a positive transfer result cannot justify a claim that the prompt improves discovery on independent new runs.
