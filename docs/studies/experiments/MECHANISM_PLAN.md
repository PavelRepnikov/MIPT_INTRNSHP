# Step 8 · Testing whether a grasp edit helps

## Decision before sampling

**H3.** Among parents for which the phase-only rule B selects placement, the mean native success advantage of a grasp edit over a placement edit is larger when the clearance rule C flags the parent.

Use only PegInsertionSide-v1. The [fifth feasibility pilot](FEASIBILITY.md#fifth-pilot-result) met the [entry criterion](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling). The [checks on other tasks](OBJECTS.md) do not supply a calibration for the peg. None of their episodes or any feasibility parent enters this sample.

### Size and stopping

The pilot yielded two flagged, six unflagged and four empty searches in twelve attempts. Treat those frequencies as three mutually exclusive outcomes in [an independent-draw forecast](../../../studies/report/discovery.py). Choose **24 searches**, the first multiple of three with at least a 90% projected chance of two parents in each group. This preserves complete rotations of the founder instructions. The forecast gives four flagged and twelve unflagged parents on average, a 98.7% chance of at least one of each and a 92.7% chance of at least two of each. Dropping one flagged pilot search before estimating the frequencies reduces the last forecast to 65.5%. These calculations ignore uncertainty in the frequencies, source duplication and possible changes in the model service. They assess feasibility only. Power to detect a difference in native success is unknown.

- Run [the collection](../../../studies/experiments/configs/peg-mechanism.json) once in full, in the declared order, with fresh searches 1100–1123. No extension based on interim parent counts, scores or model replies. The search identifiers determine the founder rotation and randomized parent choices. The simulator uses development scenes only.
- Each search uses three new founders, two elites and ten proposals under the fifth pilot's phase-only procedure, with the same model, prompts, helper functions, edit restrictions, ranking, thresholds and budgets. DeepSeek Flash uses temperature 0.5, thinking disabled and a 4,096-token response limit. Use no manual founder, manual edit, recorded reply, solved trajectory or numerical mutation. Save all proposal statuses. Count an interrupted request without reissuing it.
- Evolve on scenes 0, 1, 2, 3, 17, 23, 42 and 43. Validate the leaders at slots 5 and 10 on 4–7, preferring the earlier checkpoint in a tie. Score that selection on 8–11. The validation and research results have no role in selecting parents for the paired study.
- Use the **first** eligible fresh mutation per search. A retry of a rejected edit stays with its original decision. A parent qualifies when `place` is the earliest phase failing at least twice. C flags this parent when at least two stable grasp votes are a strict majority of all placement failures. Preserve unflagged decisions, including abstentions. Report all searches with no eligible decision and include their costs. Count distinct source hashes in both groups.
- Require an audited collection and at least one distinct source per group before requesting children. If a group is absent, report the yield and leave the interaction undefined. No replacement searches. If a crash prevents a complete audit, retain the charges and document the interruption separately. Never manufacture the missing traces.

### Matched edits

1. Save each parent source, hash, selection evidence, reset hashes and prediction before observing any paired reply. [Freeze](README.md#compare-edits-from-one-parent) the cohort and its requests in a journal. Commit the prediction file with the exact design digest, source and prompt hashes, permission order and zero-yield searches before generating children.
2. Use the [paired design](../../../studies/experiments/designs/paired-mechanism.json) to request **two new edits of `grasp` and two of `place`** per parent. Randomize permission order within the parent using seed 20261214 and its job identifier. The two prompts share the original source and public failure evidence. Only the editable function changes. Both prompts include the same public review, including the `redirect` flag. The experiment measures the effect of enforcing the permission with that information available. The model sees no sibling replies or branch scores. Collect all replies before scoring.
3. Enforce the single-function replacement and whole-program checks. No retries for children. A rejection, duplicate within a parent, failed edit or interrupted batch gets zero successes over all eight assigned trials. Save every attempted and completed trial. Keep separate accounts of unknown token use and interrupted time. Withhold the formal interaction estimate if any batch is interrupted.
4. Score the unchanged parent and each runnable child on the same eight reset scenes 12–15 and 60–63. These development layouts appear in older engineering checks. They are outside both this search and the prompts. No official panels enter this study. A native success at any step up to step 100 counts once.

### Analysis

For each parent, calculate `G` and `P`, the number of successful episodes divided by 16 assigned episodes per permission. Compare each with the unchanged parent rate over eight scenes. Count the number of parent failures recovered and successes lost on the same layouts, pairing the parent with each child. Include unusable proposals in the assigned denominators.

The primary estimate is the mean of `G − P` over flagged parents minus its mean over unflagged parents. Weight every parent equally. Include all unflagged predictions and describe parents with neither a `redirect` nor a `not_blocked` check separately. Report both group rates and both differences. A positive interaction alone does not justify recommending a grasp edit. It must help the flagged group itself.

Use [10,000 bootstrap draws](../../../studies/experiments/branch_stats.py) of whole parents with replacement, separately within each group, and report the 2.5th and 97.5th percentiles when each group has at least two parents. Hold the eight scenes fixed. One parent cannot establish between-parent variability. If there are no native successes, report a floor effect and treat any collapsed interval as uninformative. This is exploratory evidence. No equivalence test or claim of held-out generalization.

As secondary diagnostics report evaluator-only `lifted` and `entered` counts by prediction and permission, including the unchanged parent. A trial counts at most once per milestone. Report outcomes and rejection counts. For each complete, error-free parent and child on the same scene, compare all executed commands. Count exact matches and record the first differing action, numbered from one. Changing source can leave the motion unchanged. These diagnostics never affect selection, scores or H3.

During independent replay after scoring, check how closely peg motion approached the native predicate. At each completed step, take the Euclidean distance of the head in hole coordinates to the native acceptance region (`x ≥ −15 mm` and `|y|, |z| ≤ hole radius`). Take the minimum over the episode. For each edit compare it with the unchanged parent on the same scene. Report the median distance and counts of smaller, equal and larger distances separately by group and permission. Resolve numerical noise by rounding to 0.01 mm first. Also count episodes with any wrist camera or finger contact against the fixture, using the [existing impulse threshold](../../../benchmarks/repair_pilot.py). Require matching trajectory hashes. Restrict these descriptive comparisons to pairs of complete, error-free trajectories and report their denominators. A predicted collision concerns a desired insertion pose. The executed control might never reach that pose.

### Maximum cost

| Stage | Requests | Output tokens | Assigned episodes |
|---|---:|---:|---:|
| Collection | 240 | 983,040 | 2,208 |
| Paired edits | 96 | 393,216 | 960 |
| Combined | 336 | 1,376,256 | 3,168 |

The branch ceilings assume every search contributes one parent. Actual branch cost is four replies and 40 episode assignments per parent. Report all searches, simulator attempts, recorded episodes, actions, token counts and active time. Verification replays use recorded code and incur no model charges. They are separate from discovery.

```bash
uv run --locked python -m experiments plan experiments/configs/peg-mechanism.json
uv run --locked python -m experiments branches plan experiments/designs/paired-mechanism.json
```

Both planning commands are offline. Use the versioned configurations above for this study. The short workflow example elsewhere in the manager documentation has a different budget.
