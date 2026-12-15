# Verify the autonomous study

Use the [locked installation](../README.md#install) and a full Git checkout with the original history. No command below contacts a model. The first stages can run without a GPU. Simulator replays need the registered hardware and drivers. Generated Python source in any journal is untrusted data. Only the isolated evaluator should run it.

The [preflight review](../docs/PREFLIGHT.md), [registration](../study/registration.json), [collection procedure](../collection/README.md) and [incident history](../study/DEVIATIONS.md) describe what the experiment measures. The amended audit retains the registered journal, decisions and inference. [Amendment 1](../collection/amendment.py) checks differing lengths at runtime limits against the exact common physical trajectory. Running the historical unamended auditor on these data will stop at the second shared founder.

## What can be verified independently?

| Evidence | Check | Limit |
|---|---|---|
| Registration and Git history | Regenerate the schedule, hashes, prompt versions, splits, budgets and source revision. Verify publication order. | Requires the initial commits. A snapshot of the final tree cannot establish timing. |
| Assignment tables | Reconstruct scores, choices, areas, the 40 paired estimates and 10,000 resamples per contrast from CSVs. Check calls, actions and example selection. | The [second calculation](check_main.py) does not reconstruct the execution transcripts. |
| Journal archives | Check the part hashes, file counts, extracted byte hashes and a strict path allowlist. Check every journal entry, accepted source and stage seal and link the selection to its original commit. | This checks recorded evidence. It cannot certify the provider's weights or the physical trajectory independent of replay. |
| Motion replay | Execute the recorded source through the original worker and compare actions and states. Replay the saved actions and verify the outcome before rendering. | A worker that exhausted a time limit can exit at a different action. Each such example is identified. |
| Supplementary ranking | Recompute the alternative choices using only the search record. Check the separate development journal and paired summary. | The choice among frozen programs cannot answer what evolution would have proposed after a different parent choice. |

## Offline statistical check

After publication, `report/results/registered` contains the frozen [tables and plots](../study/tables.py), `report/results/diagnostics` the descriptive analyses and `report/results/videos` the prespecified examples. Run at the repository root.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
uv run --locked python -m study verify --history
uv run --locked python -m report.check_main report/results/registered
uv run --locked python -m report.main_videos report/results/videos --verify report/results/registered
uv run --locked python -m report.bundle verify report/results/evidence
```

The result of `report.check_main` includes every task and the equal-weight mean, five ordered contrasts and two outcomes. It computes the areas directly from two checkpoints, applies the later available tie rule, verifies each recorded test source, and reproduces the matched resampling stream from the seed. [Tests](../tests/test_main_analysis.py) also use known synthetic effects.

## Reconstruct all decisions

Use a fresh checkout for restoration. If the original journal already exists, skip restore and add `--against runs/autonomous-v1` to the archive verification. The [archive tool](bundle.py) refuses to overwrite an existing journal. Each part is a normal tar.xz file. The indexes bind part names and compressed bytes, uncompressed content digests, the collection manifest and the relevant stage seal. Restore to a new directory only. Never invoke paid search again to replace missing evidence.

```bash
uv run --locked python -m report.bundle restore report/results/evidence runs/autonomous-v1
uv run --locked python -m collection.amendment audit
uv run --locked python -m collection.verify
uv run --locked python -m report.diagnostics runs/diagnostics-copy --registered runs/registered-copy
diff -qr report/results/registered runs/registered-copy
diff -qr report/results/diagnostics runs/diagnostics-copy
uv run --locked python -m report.rank_plan verify
```

The [dispatch checker](../collection/verify.py) separately verifies the supplementary reservations and completed episodes. It reports discarded work in interrupted batches. In the main seal, `episodes` counts the serially accepted episode records, including completed trials of a proposal interrupted later. An interrupted proposal cannot enter the archive. A later scene that finished in parallel after the first missing result has no effect on the search. Its physical work is listed in `diagnostics.json` under `incomplete_batches`. No known duration can recover all work inside a failed process.

### Read the diagnostic tables

Join tables on `job` (task, search seed, method) and where appropriate `slot` or `scene`. Read integer scene identifiers as labels. Empty fields can mean unavailable. Do not recode missing events as measured zeros, or treat recurring scene identifiers as independent samples.

| File in `report/results/diagnostics` | Unit and use |
|---|---|
| `lineages.csv` | One row per search. Follow the selected proposal's parent pointers, including rejected edits later repaired. The original founders are slots 1–3. Later independent draws remain distinct from edits. |
| `opportunities.csv` | Every evaluated proposal, including unused parents and final slots. The target follows the registered phase priority. An earlier veto requires at least two placement failures and an earlier qualifying phase. |
| `decisions.csv` | Each fresh mutation, its parent, permission, immediate status and the result after contiguous retries. Retention is membership of the two elites at the end of that attempt. Behavior includes outcomes and action sequences. |
| `search_trials.csv` | All assigned search scenes. Compare the public diagnosis with the first recorded simulator milestones. Times in event columns are action numbers. A blank arrival on an unexecuted proposal is unobserved. |
| `pairs.csv` | Per-task matched searches for each registered contrast. The earliest request, execution or permission difference is descriptive. Histories can differ while the selected source remains identical. Layout wins are paired for the two fixed selections. |
| `test_layouts.csv` | One row per method and test layout, with counts across repetitions. Stage means peg entry, kit alignment or frame assembly. |
| `rejections.csv` and `panel_faults.csv` | Non-evaluated proposals and exceptional validation/test assignments respectively. A file is omitted if it has no rows. |
| `diagnostics.json` | Method summaries, measured costs, public/private label discrepancies, first divergence, runtime exceptions and partial batch records. |

An apparent recovery on eight search layouts can be selection noise. An intervention followed by a selected descendant can have many intermediate edits. A high success rate among the few triggered pairs cannot replace the registered all-pair estimate.

## Verify the separate development comparison

The [frozen ranking plan](ranking/README.md) specifies the hypothesis and denominators. Only pairs with different sources need new simulations. Pairs with identical sources make a structural zero contribution. Their absolute scores are absent. Restoration and auditing are offline and require the original search journal for the sources.

```bash
uv run --locked python -m report.bundle verify report/ranking/evidence --stage development
uv run --locked python -m report.bundle restore report/ranking/evidence runs/leader-check-v1 --development
uv run --locked python -m report.rank_eval export --output runs/leader-results-copy
diff -qr report/ranking/results runs/leader-results-copy
```

## Reproduce the videos

The [renderer](main_videos.py) chooses examples using the registered trial order. It reads the 18 method/task/outcome cells, including missing examples. Video frames consist of a spectator view on the left and the two policy camera views on the right. Every movie has one reset frame plus one per accepted command. The source and a checksum are saved next to it.

```bash
uv run --locked python -m report.main_videos runs/replay-videos
uv run --locked python -m report.main_videos runs/replay-videos --verify report/results/registered
```

The strict replay command `uv run --locked python -m collection.amendment replay --all` requires a full trajectory match even on censored episodes. Its first divergence stops the check. The video's action-only verification always checks every saved state and the native result. Replayed trials never earn credit.

## Original publication commands

These are production commands, separate from verification. Pack a stage only after its seal and audit. Archives never include the local environment, lock files or temporary files. Collect [the additional development pairs](rank_eval.py) only once, after the official estimates are available and the program choices have been frozen.

```bash
uv run --locked python -m report.bundle pack search report/results/evidence
uv run --locked python -m report.bundle pack validation report/results/evidence
uv run --locked python -m report.bundle pack test report/results/evidence
uv run --locked python -m report.diagnostics runs/main-diagnostics --registered runs/main-report --videos runs/main-videos
uv run --locked python -m report.rank_eval run --registered runs/main-report
uv run --locked python -m report.rank_eval export --registered runs/main-report --output runs/leader-results
uv run --locked python -m report.bundle pack development report/ranking/evidence --root runs/leader-check-v1
```

The registration requires a clean checkout before live work. Keep unpublished archives in a separate checkout or ignored working directory until publication. Never let a regenerated figure, video or analysis overwrite the original journals.

## Inspect the original programs

The [reader](explorer.py) uses the [template](explorer.html), registered tables, diagnostic tables, replays, supplementary development results and restored journal. Its local HTML file contains the program text for every retained executable source. It can be opened without a server or a network connection. Keep the videos and linked files beside it. In the paired search view, choose a slot and expand its evidence to see the action outcomes, changes, diagnoses, body and driver. Executable text in the page is displayed as data. Use the existing isolated worker for execution.

Verify the published page after restoring the journal. Drop `--verify` to build a copy in a new results directory.

```bash
uv run --locked python -m report.explorer report/results --ranking report/ranking/results --verify
```

## Did a change to the grasp move the robot's hand?

This [diagnostic replay](peg_edits.py) was specified during search, after the [two initial interruptions](../study/DEVIATIONS.md) and before validation. It uses no test or validation data. Run it after collection on the restored search archive. It cannot change a choice or rescue a failed action.

- Include every eligible peg decision in A, B, C and D. Count a decision once, and use the result of its final consecutive repair attempt if there was one. Preserve repeated parents and rejected proposals. For each scene read the actual reachable offset shown in the parent feedback when that layout voted for a switch.
- Replay distinct recorded action streams for parents and children from complete batches, checking the reset, all state digests, milestones and outcome. No policy or model is queried. Episodes with runtime errors can supply a prior lift but cannot supply a complete distance or contact comparison. Incomplete batches and absent children cannot receive credit for approaching the target.
- Use the [earlier lift measurement](../experiments/GRIP_AUDIT.md) to project the tool center along the peg toward the orange tip at the first simulator-confirmed lift. Divide by the actual half length. For each edit take the median signed change on layouts where both programs lifted. Changes of at least 0.40 half lengths count toward white (negative) or orange (positive). Keep smaller changes and missing paired lifts separate. The direction is descriptive. It cannot show intent, and a directional change can overshoot the proposed location.
- Compare the [minimum distance to native success](approach.py) and [fixture contacts](../benchmarks/repair_pilot.py) on pairs of complete trials. A smaller gap can still be a failure. A lack of contact can mean the robot never got close. Count repeated uses of a parent explicitly. These measurements do not identify a causal effect of permission because histories and eligibility can diverge.

The offline check reconstructs the tables from the saved private measurements. A new measurement requires the original simulation setup. Neither route generates code.

```bash
uv run --locked python -m report.peg_edits report/results/mechanics --verify
uv run --locked python -m report.peg_edits runs/mechanics-copy
diff -qr report/results/mechanics runs/mechanics-copy
```

## Separate missing capability from rare activation

The [program coverage analysis](bottlenecks.py) asks how often a search generated any eligible program, found a repeated lift or arrival, and eventually produced native success. A column maximum always refers to one evaluated program. The best program may differ across columns, so do not sum them or infer a sequence from them. Trial records of proposals that never entered the pool of evaluated programs are excluded here and remain in the full accounting. This extra descriptive calculation was specified while the main search was running. The primary comparison still includes every assigned search.

The `activation` section shows how far a more successful intervention could move the overall C minus B estimate if it were confined to the same set of searches. In the 60 primary task pairs, a five-point gain requires 300 net additional wins. Count the pairs in which the first difference was permission, and separately those in which C ever redirected. For each set, hold B and all other C outcomes fixed. Divide the number of remaining C failures in the set by all 6,000 C assignments. Add that proportion in percentage points to the observed effect to get `upper_total_pp`. The maximum contribution of the set alone (`upper_contribution_pp`) compares perfect C outcomes there with B's actual wins, again using the full denominator. Task-specific bounds use their own denominators.

Perfect performance here is an arithmetic extreme. It assumes neither that a fix is possible nor that activating in different searches would preserve these histories. There is no new controller, selection or statistical test in this calculation.

```bash
uv run --locked python -m report.bottlenecks runs/bottlenecks-copy \
  --registered report/results/registered --diagnostics report/results/diagnostics
diff -qr report/results/bottlenecks runs/bottlenecks-copy
```

## How often does the same code do the same thing twice?

We specified the [repeatability checks](repeatability.py) during search, after the second graphics incident, with no validation or test results. Neither check issues model requests or changes an outcome, program or selection. The checks examine different sources of variation.

1. With the scored journal restored, group **all** recorded executions by stage, task, policy hash and scene. Within each group compare every pair. This includes shared proposals, repeated checkpoint leaders and identical selected programs across methods. Count groups as well as pairs because a policy used by several arms can appear many times. A group is mixed if its native outcomes disagree. Search includes recorded prefixes from interrupted batches. Exclude discarded and missing executions.
2. In a separate serial verification after scoring, replay **one** held-out case per selected program slot, at most 325 runs. Before any validation, fix Python `Random(2026121501)` and shuffle the test layouts once per task in peg, kits, ToolHang order. For repetition `r` use element `r − 1` of that task's shuffled list for all five methods. Never fill in a lost or empty assignment. Run every available selected source separately in the isolated worker, retaining the new traces in `traces.json.xz`. These new measurements are for repeatability only. Never spend the study budget again or replace an earlier score.

Use the [full trajectory comparison](replay.py) excluding recorded times and pre-normalization sensor rounding. Report exact matches, differences that pass [Amendment 1](../collection/amendment.py) and unexplained differences separately. For any disagreement, check whether success changed. The repeated-program comparison sees only programs that recur. The serial check samples one layout from each job. Neither guarantees exact regeneration of hosted replies or reproducibility on different hardware.

```bash
uv run --locked python -m report.repeatability overlap runs/overlap-copy --registered report/results/registered
diff -qr report/results/overlap runs/overlap-copy
uv run --locked python -m report.repeatability verify report/results/serial --registered report/results/registered
```

To execute the serial sample on the GPU, use `uv run --locked python -m report.repeatability serial runs/serial-copy --registered report/results/registered`. Check the classification and native outcomes in `summary.csv`. Elapsed times and worker cutoffs can differ from the published verification.

## How much could missing work matter?

We added a [sensitivity analysis](interruptions.py) during search, after four graphics interruptions and before validation. Keep the primary results and all denominators unchanged. The supplementary table shows extreme values of each comparison under four nested assumptions. It is an accounting check on these samples. None of the ranges is a confidence interval or a prediction of what a retry would achieve.

1. **Test only** lets a lost test trial be either a win or a loss with the original selected code.
2. **Panels** also allows each lost validation trial to vary. Apply the registered tie rule at the extreme win counts for both checkpoints, including the original availability decision. If the source might change, its unknown test rate can lie anywhere in [0, 1]. Keep validation area between its all-lost-as-zero and all-lost-as-wins values.
3. **Direct search** additionally allows the full range of test rate and area for each search with an interrupted proposal because its subsequent history could change.
4. **Matched group** extends that freedom to all methods on the same task and repetition. Common requests can link their histories. Assume all other groups stay fixed, so the range does not account for broader provider drift or dependence on execution order.

The highest possible area here is 0.75 because of the fixed zero origin. We subtract the most favorable right-arm score from the least favorable left-arm score for a lower extreme and reverse this calculation for the upper extreme. Even the widest check leaves ordinary controller faults and time limits scored as observed outside the specified groups. Do not mix the effects of timing variation with missing hardware records.

```bash
uv run --locked python -m report.interruptions runs/interruptions-copy --registered report/results/registered
diff -qr report/results/interruptions runs/interruptions-copy
```

## Do interruptions cluster after changing tasks?

The [dispatch check](dispatch.py) uses a five-batch window chosen after observing graphics interruptions during search. The window and code were recorded before validation. Use it after the full dispatch audit. Sort by the registered job, numeric proposal or checkpoint and within-panel order. This also works when extraction has changed file times. Start the count at one on a task or stage change and after each incomplete batch. Count actual batches of up to eight scenes, skipping proposals without a dispatch. Show how many stretches reached each window and how many batches had no completion receipt. Separately count missing worker records. A receipt can be missing even if all its records are present.

Report validation and test separately. The tasks, episode durations, resets and sequence of layouts differ across stages. An interruption itself creates another early window. Batch fractions are descriptions of this particular machine and schedule. They cannot establish a cause, a per-scene error probability or independence from the policies.

```bash
uv run --locked python -m report.dispatch runs/dispatch-copy
diff -qr report/results/dispatch runs/dispatch-copy
```

## Can two development frames warn about an execution failure?

This [follow-up](frame_check.py) was designed while validation ran. It arose from inspecting the sealed search failures. We saw failures on lines that read the kit yaw symmetry or passed an output field as an input to a ToolHang helper. The comparison is exploratory and retrospective. It uses no official validation or test data, evaluates no physical episode, calls no model and cannot change the measured outcomes.

* Take the first complete eight-layout search batch in scheduled order for each task and distinct executable source hash, including wholly faulty programs. Ignore invalid text, repeated executions of the same source and partial batches. Fix the reference outcomes before probing. Different programs may share most of their code.
* Supply exactly one RGB-D and joint observation from the published development panels in [object discovery](../experiments/OBJECTS.md) and [peg mechanism](../experiments/MECHANISM.md). A fresh isolated worker attempts one command per source and frame. No state transition, reward, layout number or privileged field reaches it. The CLI replaces only the host's episode loop in its own process. It saves the worker status, sanitized exception class and line, source and sensor hashes and elapsed time.
* Compare development layouts 0 and 1 against 0 and the first available layout with an object but **no** fitted target (4 on peg, 5 on kits). The former pair has two visible targets on both tasks. For ToolHang all archived panel frames have a fitted stand, so use only layouts 0 and 1. Run each distinct source-frame pair once. Charge each two-frame rule for its two commands when comparing cost.
* Warn if either command fails. Count programs that failed before their first action on at least one of the eight original search layouts, those with any runtime failure, those with all eight executions faulty and those with a native win. Show how many in each group were flagged. A site match requires the same exception class and source line before the first action. Count warnings without an observed search error and wins that a hard rejection would put at risk. The test only identifies possible runtime problems. It cannot infer whether feedback will repair a program or improve its transfer.

Verify the published records offline with the first command. To execute the probe on the CPU in a fresh directory, use the second. Elapsed times can vary. Neither command starts an environment or reads the selected programs from validation or test.

```bash
uv run --locked python -m report.frame_check report/results/frames --verify
uv run --locked python -m report.frame_check runs/frames-copy
```

### Do the warnings match unseen failures?

The [comparison plan](FRAMES.md) and its command records were frozen before examining test results. The [transfer calculation](frame_transfer.py) only joins tables and looks up the earlier warnings for each source. It reads no image or simulator state. A description by unique source uses the first registered job for that source. The job summary also includes later uses of the same program. Neither view changes the primary denominator.

```bash
uv run --locked python -m report.frame_transfer runs/frame-transfer-copy \
  --registered report/results/registered --diagnostics report/results/diagnostics
diff -qr report/results/frame-transfer runs/frame-transfer-copy
```

## Check the choice of a backup for missing kit targets

The [routing plan](routing/README.md) fixes the 150 job pairs and 80 development boards. The [collector](route_eval.py) shares the development panel runner with the leader comparison and writes a separate archive. It requires the main study's sealed estimates and original program sources. The choice of program on each layout uses the stored RGB-D reset and the [public vision helper](../evaluator/vision/kits.py). Neither approach obtains a second action attempt.

Restore into a clean checkout after the main study. Skip the restore command if `runs/kit-routing-v1` is already present.

```bash
uv run --locked python -m report.route_plan verify
uv run --locked python -m report.bundle verify report/routing/evidence --stage development
uv run --locked python -m report.bundle restore report/routing/evidence runs/kit-routing-v1 --development
uv run --locked python -m report.route_eval export --registered report/results/registered \
  --output runs/route-results-copy
diff -qr report/routing/results runs/route-results-copy
```

For the initial development collection we used `uv run --locked python -m report.route_eval run --registered runs/main-report` followed by the same export command with the original registered and output directories. The publication command is `uv run --locked python -m report.bundle pack development report/routing/evidence --root runs/kit-routing-v1`. No model connection is involved.

## Check every distinct recorded input

The [independent replication](replica.py) extends the overlap and serial checks. We specified it during test collection after the first lost test scene and before examining test outcomes. It is an engineering check using the recorded programs. It does not create another scored sample, grant credit after a timing limit or reconstruct unpublished provider weights.

Within each stage, group the original executions by task, program hash and scene. Preserve all records, even the accepted prefix of an interrupted proposal. Never fill an assignment without a scored record. For each distinct input use a fresh isolated worker and a matched reset. Use the same observer settings for search. Up to eight verifications of the same task and stage can run at once. Compare the resulting trajectory to **every** original record in its group. The number of re-executions is thus smaller than the number of comparisons.

The [fingerprint](replay.py) includes actions, state digests, public input hash, task events, success, failures, policy identity and diagnostics. It excludes elapsed time and the raw capture fields before public frame matching. For differences, separately count exact common prefixes ending at a resource limit under [Amendment 1](../collection/amendment.py), other mismatches and changed native outcomes. Preserve all such comparisons even if another member of the group is an exact match.

The compressed file holds each new fingerprint, input key and number of rounded reset channels. A matching fingerprint refers to the first archived reference. Otherwise the file includes the entire new trial. After restoring the study, verify the release without a simulator.

```bash
uv run --locked python -m report.replica verify report/results/replica --registered report/results/registered
```

To make a new verification on the original machine, use a fresh output directory and keep the registered sources clean. The cache is separate from all scored journals. An interruption can leave an unfinished verification. Resume only missing verification records, retaining all completed differences. Report any infrastructure interruption. The cache timer includes verification overhead and excludes gaps between sessions. Different timing cutoffs can give different comparisons.

```bash
uv run --locked python -m report.replica collect runs/repeat-cache --registered report/results/registered
uv run --locked python -m report.replica export runs/repeat-cache --registered report/results/registered --output runs/repeat-copy
uv run --locked python -m report.replica verify runs/repeat-copy --registered report/results/registered
```
